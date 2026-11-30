"""Downloads watch: scans new files that appear in a folder (Downloads by default) and warns when one looks suspicious.

It lives in the launcher, so it keeps working while another tool (or only the tray icon) is open. Off by default;
the switch is in Malware Checker. Every few seconds a helper thread looks for files that are new since the switch was
turned on, waits until a file has stopped growing (browsers write downloads in pieces), scans it with
malware_engine.scan_file (Windows Defender, optionally VirusTotal, and Toolbox's own checks) and hands the result to the
main thread. A file that is clearly bad is moved to quarantine (quarantine_engine.py) and, when the Downloads sorter is
on, a clean file is moved into its Images / Videos / Documents / Archives folder (dlsort.py). Nothing is ever deleted.

Settings: config key "downloadwatch" = {"on", "folder", "caution"}.  State (what was already scanned, and the recent
results shown in Malware Checker): DATA_DIR/downloadwatch.json."""
import json
import os
import queue
import threading
import time
import tkinter as tk

from toolbox_app import dpi
from pathlib import Path

from toolbox_app import core, dlsort, malware_engine as me, notify
from toolbox_app import quarantine_engine as qe
from toolbox_app.core import load_config, log_error, save_config

KEY = "downloadwatch"
TICK_MS = 5000
RESULT_MS = 700
SETTLE_SECONDS = 2.0                    # a file changed less than this long ago is still being written
MAX_AUTO_SIZE = 1024 ** 3               # bigger files are listed but not scanned automatically
MAX_PER_ROUND = 25                      # a burst of new files (an extracted archive) is spread over several rounds
HISTORY_MAX = 50
SEEN_MAX = 500
TEMP_EXTS = (".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload", ".!ut", ".aria2", ".temp", ".filepart")
SKIP_NAMES = ("desktop.ini", "thumbs.db")
FOLDER_FILES_MAX = 200


def default_folder():
    return str(Path.home() / "Downloads")


def settings():
    cfg = load_config().get(KEY, {})
    cfg = cfg if isinstance(cfg, dict) else {}
    folder = str(cfg.get("folder") or "").strip() or default_folder()
    return {"on": bool(cfg.get("on", False)), "folder": folder, "caution": bool(cfg.get("caution", False))}


def set_settings(on=None, folder=None, caution=None):
    """Change one or more settings. Turning the watch on records 'now' so old files in the folder are never scanned."""
    cur = settings()
    new = {"on": cur["on"] if on is None else bool(on),
           "folder": cur["folder"] if folder is None else (str(folder).strip() or default_folder()),
           "caution": cur["caution"] if caution is None else bool(caution)}
    if (on and not cur["on"]) or new["folder"] != cur["folder"]:
        state = load_state()
        state["since"] = time.time()
        save_state(state)
    save_config({KEY: new})
    return new


def mark_now():
    """Files already in the folder are never scanned: only those that appear after this moment."""
    state = load_state()
    state["since"] = time.time()
    save_state(state)


def state_path():
    return core.DATA_DIR / "downloadwatch.json"


def load_state():
    try:
        data = json.loads(state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    hist = [h for h in data.get("history", []) if isinstance(h, dict) and h.get("path")]
    seen = data.get("seen", {})
    seen = {str(k): float(v) for k, v in seen.items() if isinstance(v, (int, float))} if isinstance(seen, dict) else {}
    since = data.get("since")
    return {"since": float(since) if isinstance(since, (int, float)) else time.time(), "history": hist[-HISTORY_MAX:],
            "seen": seen}


def save_state(state):
    try:
        core.DATA_DIR.mkdir(parents=True, exist_ok=True)
        seen = dict(list(state.get("seen", {}).items())[-SEEN_MAX:])
        out = {"since": state.get("since", time.time()), "history": state.get("history", [])[-HISTORY_MAX:], "seen": seen}
        tmp = state_path().with_suffix(".tmp")
        tmp.write_text(json.dumps(out), encoding="utf-8")
        os.replace(tmp, state_path())
    except OSError:
        pass


def clear_history():
    state = load_state()
    state["history"] = []
    save_state(state)


def is_ignored(name):
    low = name.lower()
    return low.endswith(TEMP_EXTS) or low in SKIP_NAMES or low.startswith("~$") or name.startswith(".")


def list_new(folder, since):
    """[(path, size, mtime)] for files in `folder` changed after `since` (plus the files inside folders that are new)."""
    found = []
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return found
    for e in entries:
        try:
            if e.is_symlink() or is_ignored(e.name):
                continue
            st = e.stat()
            if e.is_file():
                if st.st_mtime > since:
                    found.append((Path(e.path), st.st_size, st.st_mtime))
            elif e.is_dir() and st.st_mtime > since:
                n = 0
                for root, _dirs, files in os.walk(e.path):
                    for name in files:
                        if is_ignored(name):
                            continue
                        p = Path(root) / name
                        try:
                            fst = p.stat()
                        except OSError:
                            continue
                        if fst.st_mtime > since:
                            found.append((p, fst.st_size, fst.st_mtime))
                        n += 1
                        if n >= FOLDER_FILES_MAX:
                            break
                    if n >= FOLDER_FILES_MAX:
                        break
        except OSError:
            continue
    return found


class Tracker:
    """Decides when a new file is ready: unchanged since the last look, not touched in the last moments, not scanned yet."""

    def __init__(self, seen=None):
        self.pending = {}
        self.seen = dict(seen or {})

    def ready(self, found, now=None):
        now = time.time() if now is None else now
        out, keys = [], set()
        for path, size, mtime in found:
            key = str(path)
            keys.add(key)
            if self.seen.get(key) == mtime:
                continue
            if now - mtime < SETTLE_SECONDS:
                self.pending[key] = (size, mtime)
                continue
            if self.pending.get(key) == (size, mtime):
                out.append((path, size, mtime))
            else:
                self.pending[key] = (size, mtime)
        for key in [k for k in self.pending if k not in keys]:
            del self.pending[key]
        for path, _s, _m in out:
            self.pending.pop(str(path), None)
        out.sort(key=lambda r: r[2])
        return out[:MAX_PER_ROUND]

    def done(self, path, mtime):
        self.seen[str(path)] = mtime


def should_warn(verdict, caution):
    return me.RANK.get(verdict, -1) >= (me.RANK[me.CAUTION] if caution else me.RANK[me.SUSPICIOUS])


def entry_from(res, mtime, warned, act=None):
    entry = {"path": res["path"], "name": res["name"], "size": res.get("size", 0), "verdict": res["verdict"],
             "label": res["label"], "reason": res["reason"], "when": time.time(), "mtime": mtime, "warned": bool(warned)}
    if act and act.get("action"):
        entry["action"] = act["action"]                  # quarantined / sorted / review / quarantine_failed
        for key in ("moved_to", "category", "qid", "error"):
            if act.get(key):
                entry[key] = act[key]
    return entry


def not_scanned_result(path, size, why):
    """What a file gets when it was not scanned at all."""
    return {"path": str(path), "name": Path(path).name, "size": size, "sha256": "", "verdict": me.ERROR,
            "label": "Not scanned", "reason": why, "findings": []}


def act_on(res, folder, sort_cfg=None):
    """What to do with a scanned file: quarantine it when it was detected, sort it into its folder when it is clean (and
    the sorter is on), or put it on the review list when nobody can say it is safe.
    -> {"action": "" | "quarantined" | "sorted" | "review" | "quarantine_failed", "moved_to", "category", "qid", "error"}"""
    out = {"action": ""}
    verdict, path = res["verdict"], Path(res["path"])
    sha = res.get("sha256", "")
    allowed = qe.is_allowed(sha, str(path))
    if qe.detected(verdict) and qe.auto_on() and not allowed:
        try:
            entry = qe.quarantine(res, source="downloads")
        except qe.QuarantineError as e:
            out.update(action="quarantine_failed", error=str(e))
            dlsort_review = dlsort.settings()["on"]
            if dlsort_review:
                dlsort.add_review(res, f"could not be moved to quarantine: {e}")
            return out
        out.update(action="quarantined", moved_to=str(qe.file_of(entry)), qid=entry["id"])
        return out
    sort_cfg = sort_cfg or dlsort.settings()
    if not sort_cfg["on"]:
        return out
    if verdict == me.CLEAN or (allowed and qe.detected(verdict)):
        cat = dlsort.category_of(path.name, sort_cfg)
        if cat is None:
            return out                                   # no rule for this kind of file: it stays where it is
        try:
            dst = dlsort.move_file(path, dlsort.destination_dir(cat, folder, sort_cfg))
        except OSError as e:
            dlsort.add_review(res, f"could not be moved: {e.strerror or e}")
            out.update(action="review", error=str(e))
            return out
        dlsort.record_sorted(path, dst, cat)
        out.update(action="sorted", moved_to=str(dst), category=cat)
        return out
    why = res.get("reason") or res.get("label") or "the scan could not say it is safe"
    dlsort.add_review(res, why)
    out["action"] = "review"
    return out


class Watcher:
    scan_func = staticmethod(me.scan_file)               # tests replace this

    def __init__(self, root, on_warn=None, on_result=None, tick_ms=TICK_MS):
        self.root = root
        self.on_warn = on_warn                           # fn(list of history entries) on the main thread
        self.on_result = on_result
        self.tick_ms = tick_ms
        self.results = queue.Queue()
        self.busy = False
        self.running = False
        self._timer = self._poller = None
        self._tracker = None
        self._limiter = None
        self.listeners = []                              # fn() called on the main thread after new results

    # ---- start / stop
    def start(self):
        if self.running:
            return
        self.running = True
        self._schedule(self.tick_ms)
        self._poll()

    def stop(self):
        self.running = False
        for job in (self._timer, self._poller):
            try:
                if job:
                    self.root.after_cancel(job)
            except Exception:                            # noqa: BLE001
                pass
        self._timer = self._poller = None

    def _schedule(self, ms):
        try:
            self._timer = self.root.after(ms, self._tick)
        except Exception:                                # noqa: BLE001
            self._timer = None

    def _tick(self):
        self._timer = None
        if not self.running:
            return
        try:
            self.check_now()
        except Exception:                                # noqa: BLE001 - a hiccup must never stop the watch
            log_error()
        self._schedule(self.tick_ms)

    def check_now(self):
        """Start one round in a helper thread (does nothing when off, busy, or the folder is missing)."""
        cfg = settings()
        if self.busy or not (cfg["on"] or dlsort.settings()["on"]) or not os.path.isdir(cfg["folder"]):
            return False
        self.busy = True
        threading.Thread(target=self._round, args=(cfg,), daemon=True).start()
        return True

    # ---- the helper thread
    def _options(self):
        cfg = load_config()
        mc = cfg.get("malwarechecker", {})
        mc = mc if isinstance(mc, dict) else {}
        opts = {"defender": bool(mc.get("defender", True)) and bool(me.find_defender()),
                "deep_zip": bool(mc.get("zip", True))}
        key = str(cfg.get("virustotal_key", "") or "").strip()
        if key and mc.get("vt", True):
            opts["vt_key"] = key
        return opts

    def _round(self, cfg):
        out = []
        try:
            state = load_state()
            if self._tracker is None:
                self._tracker = Tracker(state["seen"])
            ready = self._tracker.ready(list_new(cfg["folder"], state["since"]))
            if not ready:
                return
            out = self.process(ready, cfg)
        finally:
            self.results.put(("done", out))
            self.busy = False

    def process(self, ready, cfg):
        """Scan (and act on) files that are ready: [(path, size, mtime)] -> [(result, mtime, action)]."""
        out = []
        sort_cfg = dlsort.settings()
        need_scan = cfg["on"] or (sort_cfg["on"] and sort_cfg["scan"])
        opts = self._options() if need_scan else {}
        if opts.get("vt_key") and self._limiter is None:
            self._limiter = me.VtLimiter()
        for path, size, mtime in ready:
            if not need_scan:
                res = not_scanned_result(path, size, "scanning is switched off in the Downloads sorter")
                res["verdict"] = me.CLEAN                # the person chose to sort without scanning
            elif size > MAX_AUTO_SIZE:
                res = not_scanned_result(path, size, f"larger than {me.human(MAX_AUTO_SIZE)}: scan it yourself in Malware Checker")
            else:
                try:
                    res = self.scan_func(path, limiter=self._limiter, **opts)
                except Exception:                    # noqa: BLE001
                    log_error()
                    if self._tracker is not None:
                        self._tracker.done(path, mtime)      # don't try the same file again every few seconds
                    continue
            try:
                act = act_on(res, cfg["folder"], sort_cfg)
            except Exception:                        # noqa: BLE001 - a file that can't be handled must not stop the round
                log_error()
                act = {"action": ""}
            if self._tracker is not None:
                self._tracker.done(path, mtime)
            out.append((res, mtime, act))
        return out

    def sort_existing(self, folder=None):
        """Scan and sort the files already in the folder (top level only). Returns the batch for deliver(). Runs on the
        calling thread: Toolbox calls it from a helper thread."""
        cfg = settings()
        folder = folder or cfg["folder"]
        found = []
        try:
            for e in os.scandir(folder):
                if e.is_file() and not e.is_symlink() and not is_ignored(e.name):
                    st = e.stat()
                    if time.time() - st.st_mtime >= SETTLE_SECONDS:
                        found.append((Path(e.path), st.st_size, st.st_mtime))
        except OSError:
            return []
        found.sort(key=lambda r: r[2])
        return self.process(found[:200], dict(cfg, folder=folder))

    def existing_count(self, folder=None):
        """How many files sort_existing would look at."""
        folder = folder or settings()["folder"]
        try:
            return sum(1 for e in os.scandir(folder) if e.is_file() and not e.is_symlink() and not is_ignored(e.name))
        except OSError:
            return 0

    # ---- the main thread
    def _poll(self):
        if not self.running:
            return
        try:
            while True:
                try:
                    _k, batch = self.results.get_nowait()
                except queue.Empty:
                    break
                self.deliver(batch)
        except Exception:                                # noqa: BLE001
            log_error()
        try:
            self._poller = self.root.after(RESULT_MS, self._poll)
        except Exception:                                # noqa: BLE001
            self._poller = None

    def deliver(self, batch):
        """Record results in the state file, tell what was sorted, and warn about the suspicious ones.
        Returns the warned entries."""
        if not batch:
            return []
        cfg = settings()
        state = load_state()
        warned, sorted_now = [], []
        for item in batch:
            res, mtime = item[0], item[1]
            act = item[2] if len(item) > 2 else None
            w = should_warn(res["verdict"], cfg["caution"]) or bool(act and act.get("action") in ("quarantined", "quarantine_failed"))
            entry = entry_from(res, mtime, w, act)
            state["history"].append(entry)
            state["seen"][res["path"]] = mtime
            if w:
                warned.append(entry)
            if act and act.get("action") == "sorted":
                sorted_now.append(entry)
        save_state(state)
        for fn in list(self.listeners):
            try:
                fn()
            except Exception:                            # noqa: BLE001
                pass
        if sorted_now:
            first = sorted_now[0]
            body = f"{first['name']} was moved to {first['category']}"
            if len(sorted_now) > 1:
                body = f"{len(sorted_now)} files were sorted, for example {first['name']} to {first['category']}"
            try:
                notify.send("Toolbox: download sorted", body)
            except Exception:                            # noqa: BLE001
                pass
        if warned:
            first = warned[0]
            quarantined = first.get("action") == "quarantined"
            body = f"{first['name']}: {first['label']}" + (f" ({first['reason']})" if first["reason"] else "")
            if quarantined:
                body += " - moved to quarantine"
            if len(warned) > 1:
                body += f" and {len(warned) - 1} more"
            try:
                notify.send("Toolbox: suspicious download", body)
            except Exception:                            # noqa: BLE001
                pass
            if self.on_warn:
                try:
                    self.on_warn(warned)
                except Exception:                        # noqa: BLE001
                    log_error()
        return warned


class WarningWindow(tk.Toplevel):
    """The pop-up that says a new download looks suspicious. New warnings are added to the open window."""

    def __init__(self, root, entries, show_in_folder, open_in_checker, open_quarantine=None):
        super().__init__(root)
        self.show_in_folder = show_in_folder
        self.open_in_checker = open_in_checker
        self.open_quarantine = open_quarantine
        self.entries = []
        self.title("Toolbox: suspicious download")
        self.geometry(f"{dpi.px(560)}x{dpi.px(300)}")
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.head = tk.Label(self, text="", font=("Segoe UI", 11, "bold"), anchor="w", justify="left", wraplength=520)
        self.head.pack(fill="x", padx=14, pady=(12, 4))
        self.listbox = tk.Listbox(self, activestyle="none", height=6)
        self.listbox.pack(fill="both", expand=True, padx=14)
        self.why = tk.Label(self, text="", anchor="w", justify="left", wraplength=520, fg="#888888")
        self.why.pack(fill="x", padx=14, pady=(6, 0))
        row = tk.Frame(self)
        row.pack(fill="x", padx=14, pady=10)
        tk.Button(row, text="Dismiss", command=self.destroy).pack(side="right")
        self.checker_btn = tk.Button(row, text="Open in Malware Checker", command=self.open_checker)
        self.checker_btn.pack(side="right", padx=6)
        self.folder_btn = tk.Button(row, text="Show in folder", command=self.open_folder)
        self.folder_btn.pack(side="right")
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._show_why())
        self.add(entries)

    def add(self, entries):
        for e in entries:
            self.entries.append(e)
            self.listbox.insert("end", f"{e['label']}   -   {e['name']}")
        n = len(self.entries)
        self.head.config(text="Toolbox found something suspicious in your downloads" if n == 1
                         else f"Toolbox found {n} suspicious files in your downloads")
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(n - 1)
        self.listbox.see(n - 1)
        self._show_why()

    def selected(self):
        sel = self.listbox.curselection()
        return self.entries[sel[0]] if sel else None

    def _show_why(self):
        e = self.selected()
        if not e:
            self.why.config(text="")
        elif e.get("action") == "quarantined":
            self.why.config(text=f"{e['path']}\n{e['reason']}\nToolbox moved it to quarantine, where it can't be run. "
                                 "Malware Checker > Quarantine lets you restore it, delete it or look for copies.")
        else:
            self.why.config(text=f"{e['path']}\n{e['reason']}\nDon't open it unless you are sure where it came from.")
        quarantined = bool(e and e.get("action") == "quarantined" and self.open_quarantine)
        self.checker_btn.config(text="Open Quarantine" if quarantined else "Open in Malware Checker")
        self.folder_btn.config(state="disabled" if quarantined else "normal")

    def open_folder(self):
        e = self.selected()
        if e:
            self.show_in_folder(Path(e["path"]).parent)

    def open_checker(self):
        e = self.selected()
        if not e:
            return
        if e.get("action") == "quarantined" and self.open_quarantine:
            self.open_quarantine()
        else:
            self.open_in_checker(e["path"])
