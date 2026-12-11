"""Kill switch: lets the maintainer switch tools off for everybody.

How it works: the list of switched-off tools lives in `killswitch.json` in the GitHub repo that Toolbox updates
from. Every Toolbox reads that public file at start-up (and every time you return to the home screen). A switched-off tool shows a notice
instead of opening, and is closed if it is running. If the file can't be read (no internet, GitHub down) the last
known state is kept, so a network problem never switches anything off or on by itself.

Changing the file needs write access to the repo (your GitHub login). The admin password only opens the admin
window - it is NOT what protects the switch, so nobody else can publish a change even if they find the password.
"""
import base64
import hashlib
import hmac
import json
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk

from toolbox_app import dpi

from toolbox_app.core import lazy_import
requests = lazy_import("requests", required=True)          # loaded on first use (a background thread asks GitHub), not while Toolbox starts

from toolbox_app.about import UPDATE_REPO
from toolbox_app.core import load_config, save_config

FILE = "killswitch.json"
TAB_SEP = "::"                       # "Minecraft Tools::mapart" switches off just that tab of the tool
CHECK_EVERY_MS = 10 * 60 * 1000      # also re-checked while a tool stays open
MIN_GAP_S = 10                        # but never more often than this (home-screen visits are throttled)
MAX_MESSAGE = 160
ALL_KEY = "*"                        # the whole program is switched off (its message is the reason people see)
results = queue.Queue()                  # ("ok", {id: message}) or ("fail", text)

_PASSWORD_HASH = "e1093116aa710486c9416dc6b10fdc0646c7e29d0dc0fe6e05f128a6cf17fb6c"

# Guessing protection for the secret code window (the admin password and every hidden code go through it):
# LOCK_AFTER wrong codes within LOCK_WINDOW_S seconds close the window for LOCK_FIRST_S seconds, and every further
# lock doubles that time until a correct code is typed. The state is saved in the settings file, so closing and
# reopening Toolbox does not start over.
LOCK_AFTER = 3
LOCK_WINDOW_S = 5 * 60
LOCK_FIRST_S = 30
LOCK_MAX_S = 365 * 24 * 3600         # the doubling stops here (a year), so the numbers stay sane
_LOCK_KEY = "code_lock"


class KillswitchError(Exception):
    pass


# ----------------------------------------------------------------------------- password
def lock_duration(level):
    """Seconds of the `level`-th lock in a row: 30, 60, 120, 240 ... (at most LOCK_MAX_S)."""
    if level <= 0:
        return 0
    return int(min(LOCK_MAX_S, LOCK_FIRST_S * 2 ** min(level - 1, 40)))


def _lock_state():
    """{"fails": [times of the latest wrong codes], "level": locks in a row, "until": when the lock ends}."""
    state = {"fails": [], "level": 0, "until": 0.0}
    raw = load_config().get(_LOCK_KEY)
    if not isinstance(raw, dict):
        return state
    try:
        fails = [float(t) for t in raw.get("fails", []) if isinstance(t, (int, float)) and t == t]
        level = max(0, min(int(raw.get("level", 0)), 60))
        until = float(raw.get("until", 0.0))
    except (TypeError, ValueError):
        return state
    if until != until:
        until = 0.0
    state.update(fails=fails[-LOCK_AFTER:], level=level, until=until)
    return state


def _save_lock_state(state):
    save_config({_LOCK_KEY: {"fails": [float(t) for t in state["fails"]], "level": int(state["level"]),
                             "until": float(state["until"])}})


def reset_lock():
    """A correct code was typed: the wrong tries and the doubling start from nothing."""
    state = _lock_state()
    if state["fails"] or state["level"] or state["until"]:
        _save_lock_state({"fails": [], "level": 0, "until": 0.0})


def locked_seconds(now=None):
    """Whole seconds the code window stays shut (0 when it may open). A clock set back cannot stretch a lock beyond
    its own length."""
    now = time.time() if now is None else now
    state = _lock_state()
    left = state["until"] - now
    if left <= 0:
        return 0
    return int(min(left, lock_duration(state["level"])) + 0.999)


def register_failure(now=None):
    """A wrong code was typed. Returns the seconds the window is now locked for (0 when it is not)."""
    now = time.time() if now is None else now
    state = _lock_state()
    fails = [t for t in state["fails"] if now - LOCK_WINDOW_S < t <= now] + [now]     # only the last 5 minutes count
    if len(fails) >= LOCK_AFTER:
        state["level"] += 1
        state["until"] = now + lock_duration(state["level"])
        fails = []
    state["fails"] = fails
    _save_lock_state(state)
    return locked_seconds(now)


def check_password(text):
    """True if `text` is the admin password. A wrong one counts towards the lock (see LOCK_AFTER); while the window is
    locked nothing is accepted, not even the right password."""
    if locked_seconds():
        return False
    digest = hashlib.sha256(b"toolbox-admin-v1:" + str(text).encode()).hexdigest()
    if hmac.compare_digest(digest, _PASSWORD_HASH):
        reset_lock()
        return True
    register_failure()
    return False


def ask_password(parent, apply_theme):
    """Small themed password prompt. Returns True when the right password was entered. While the window is locked
    (see LOCK_AFTER) it does not open at all."""
    if locked_seconds():
        return False
    top = parent.winfo_toplevel()
    dlg = tk.Toplevel(top)
    dlg.title("Secret code input")
    dlg.transient(top)
    dlg.resizable(False, False)
    body = tk.Frame(dlg)
    body.pack(padx=22, pady=18)
    tk.Label(body, text="Enter the secret code", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
    var = tk.StringVar()
    entry = tk.Entry(body, textvariable=var, show="•", width=26, font=("Segoe UI", 11))
    entry.pack(pady=(10, 4), ipady=3)
    row = tk.Frame(body)
    row.pack(fill="x", pady=(10, 0))
    result = {"ok": False}

    def submit(event=None):
        # A wrong password (or a locked-out prompt) just closes the prompt: no message, nothing else happens.
        from toolbox_app import achievements
        if locked_seconds():
            dlg.destroy()
            return
        if achievements.code_unlocks(var.get()):
            reset_lock()
            if achievements.INSTANCE is not None:
                achievements.INSTANCE.unlock_all()
            dlg.destroy()
            return
        action = achievements.hidden_code(var.get())
        if action:
            reset_lock()
            achievements.run_hidden(action)
            dlg.destroy()
            return
        if check_password(var.get()):
            result["ok"] = True
        dlg.destroy()

    tk.Button(row, text="OK", width=10, font=("Segoe UI", 10, "bold"), command=submit).pack(side="right")
    tk.Button(row, text="Cancel", width=10, command=dlg.destroy).pack(side="right", padx=(0, 8))
    entry.bind("<Return>", submit)
    dlg.bind("<Escape>", lambda e: dlg.destroy())
    apply_theme(dlg)
    dlg.update_idletasks()
    dlg.geometry(f"+{top.winfo_rootx() + max(0, (top.winfo_width() - dlg.winfo_reqwidth()) // 2)}"
                 f"+{top.winfo_rooty() + max(0, (top.winfo_height() - dlg.winfo_reqheight()) // 3)}")
    try:
        dlg.grab_set()
    except tk.TclError:
        pass
    entry.focus_set()
    dlg.wait_window()
    return result["ok"]


# ----------------------------------------------------------------------------- the shared file
def configured():
    return bool(UPDATE_REPO and re.fullmatch(r"[\w.-]+/[\w.-]+", UPDATE_REPO))


def normalise(data):
    """{tool id or 'tool id::tab id': message} from whatever the file contains (anything odd is ignored)."""
    out = {}
    disabled = data.get("disabled") if isinstance(data, dict) else None
    if isinstance(disabled, dict):
        for key, msg in disabled.items():
            if isinstance(key, str) and key:
                out[key[:80]] = (msg if isinstance(msg, str) else "")[:MAX_MESSAGE]
    return out


def closed_text(reason=""):
    """What people read when the whole program is switched off."""
    return "Toolbox has been switched off by the administrator." + (f"\n\n{reason}" if reason else "")


def whole_program_off(disabled):
    """The reason text (possibly '') when the whole program is switched off, else None."""
    if isinstance(disabled, dict) and ALL_KEY in disabled:
        return disabled[ALL_KEY] or ""
    return None


def boot_gate(timeout=4):
    """Asked once when Toolbox starts, before any window: None if it may start, else the reason it is switched off.
    Looks at GitHub for a moment; without internet the last known state counts (so being offline never changes it)."""
    state = None
    if configured():
        try:
            state = _check_once(timeout)
            save_cache(state)
        except Exception:  # noqa: BLE001 - offline / GitHub down: keep the last known state
            state = None
    if state is None:
        state = cached()
    return whole_program_off(state)


def cached():
    data = load_config().get("killswitch")
    return normalise(data if isinstance(data, dict) else {})


def save_cache(disabled):
    save_config({"killswitch": {"disabled": disabled, "checked": int(time.time())}})


def _api(path=""):
    return f"https://api.github.com/repos/{UPDATE_REPO}/contents/{FILE}{path}"


def fetch_remote(timeout=12):
    """(disabled dict, file sha or None). Raises KillswitchError if GitHub can't be reached."""
    try:
        r = requests.get(_api(), headers={"Accept": "application/vnd.github+json", "User-Agent": "Toolbox"},
                         timeout=timeout)
    except requests.RequestException as e:
        raise KillswitchError(f"Couldn't reach GitHub ({e.__class__.__name__}).") from None
    if r.status_code == 404:
        return {}, None                           # no file yet = nothing is switched off
    if r.status_code != 200:
        raise KillswitchError(f"GitHub answered {r.status_code}.")
    try:
        info = r.json()
        data = json.loads(base64.b64decode(info["content"]).decode("utf-8"))
    except (ValueError, KeyError):
        raise KillswitchError("The kill switch file couldn't be read.") from None
    return _not_stale(normalise(data)), info.get("sha")


_lock = threading.Lock()
_state = {"etag": None, "last": None, "started": 0.0, "busy": False, "published": None}
STALE_S = 120        # GitHub may keep answering with the old file for a minute or so after a change


def _not_stale(result):
    """Right after this PC published a change, GitHub can still hand back the OLD file for a while.
    Don't let that undo the change we just made."""
    pub = _state["published"]
    if pub and time.time() - pub[1] < STALE_S and result != pub[0]:
        return dict(pub[0])
    return result


def _check_once(timeout=12):
    """Ask GitHub for killswitch.json. Re-uses the ETag so an unchanged file costs no API quota (304)."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Toolbox"}
    if _state["etag"] and _state["last"] is not None:
        headers["If-None-Match"] = _state["etag"]
    try:
        r = requests.get(_api(), headers=headers, timeout=timeout)
    except requests.RequestException as e:
        raise KillswitchError(f"Couldn't reach GitHub ({e.__class__.__name__}).") from None
    if r.status_code == 304 and _state["last"] is not None:
        return _state["last"]
    if r.status_code == 404:
        _state["etag"], _state["last"] = None, {}
        return {}
    if r.status_code != 200:
        raise KillswitchError(f"GitHub answered {r.status_code}.")
    try:
        data = json.loads(base64.b64decode(r.json()["content"]).decode("utf-8"))
    except (ValueError, KeyError):
        raise KillswitchError("The kill switch file couldn't be read.") from None
    fresh = normalise(data)
    if _not_stale(fresh) is not fresh:
        return _not_stale(fresh)                 # an outdated copy: ignore it, ask again next time
    _state["etag"], _state["last"] = r.headers.get("ETag"), fresh
    return fresh


def check_async(force=False):
    """Look at killswitch.json in the background; the answer lands in `results`.
    Called at start-up and every time the home screen is shown, so it is throttled (MIN_GAP_S)."""
    with _lock:
        now = time.time()
        if _state["busy"] or (not force and now - _state["started"] < MIN_GAP_S):
            return False
        _state["busy"], _state["started"] = True, now

    def work():
        try:
            results.put(("ok", _check_once()))
        except KillswitchError as e:
            results.put(("fail", str(e)))
        except Exception as e:  # noqa: BLE001
            results.put(("fail", str(e)))
        finally:
            _state["busy"] = False
    threading.Thread(target=work, daemon=True).start()
    return True


def gh_token():
    """The token of the GitHub CLI login (`gh auth login`), or ''."""
    exe = shutil.which("gh")
    if not exe:
        return ""
    try:
        flags = 0x08000000 if sys.platform.startswith("win") else 0
        out = subprocess.run([exe, "auth", "token"], capture_output=True, text=True, timeout=20, creationflags=flags)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def publish(disabled, token=""):
    """Write the new state to the repo. Needs write access: a pasted token or the `gh` login."""
    token = (token or "").strip() or gh_token()
    if not token:
        raise KillswitchError("No GitHub login found. Run 'gh auth login' on this PC, or paste a token that can "
                              "write to the repo.")
    _, sha = fetch_remote()
    payload = {"disabled": {k: v for k, v in disabled.items()}, "updated": time.strftime("%Y-%m-%d %H:%M:%S")}
    body = {"message": "Update kill switch", "content": base64.b64encode(
        (json.dumps(payload, indent=2) + "\n").encode()).decode()}
    if sha:
        body["sha"] = sha
    try:
        r = requests.put(_api(), headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "User-Agent": "Toolbox"}, json=body, timeout=20)
    except requests.RequestException as e:
        raise KillswitchError(f"Couldn't reach GitHub ({e.__class__.__name__}).") from None
    if r.status_code in (200, 201):
        _state["published"] = (normalise({"disabled": disabled}), time.time())
        _state["etag"], _state["last"] = None, None
        return
    if r.status_code in (401, 403, 404):
        raise KillswitchError("GitHub refused the change - this login can't write to the repo "
                              f"({r.status_code}).")
    raise KillswitchError(f"GitHub answered {r.status_code}: {r.text[:120]}")


# ----------------------------------------------------------------------------- the admin window
class AdminWindow:
    """Switch tools off / on for everybody. `host` is the Launcher (tools, ids, labels, apply_killswitch)."""

    def __init__(self, host):
        self.host = host
        top = host.root
        self.dlg = dlg = tk.Toplevel(top)
        dlg.title("Toolbox admin")
        dlg.transient(top)
        dlg.minsize(dpi.px(520), dpi.px(420))
        self.q = queue.Queue()
        self.busy = False
        body = tk.Frame(dlg)
        body.pack(fill="both", expand=True, padx=16, pady=14)
        tk.Label(body, text="Kill switch", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text="Tick a tool to switch it off for everyone, or tick just one of its parts (the lines "
                            "underneath, like a single tab) to lock only that. It stops opening (and closes if it is "
                            "running) the next time a Toolbox checks in: at start-up and whenever the home screen is shown. "
                            "Nothing changes for anyone until you press Publish.", anchor="w", justify="left",
                 wraplength=480, fg="#666666", font=("Segoe UI", 9)).pack(fill="x", pady=(2, 8))
        self.rows = {}
        from toolbox_app.scroll import ScrollFrame
        self.scroll = ScrollFrame(body)
        self.scroll.pack(fill="both", expand=True)
        grid = tk.Frame(self.scroll.inner)
        grid.pack(fill="x", padx=(0, 6))
        tk.Label(grid, text="Off", anchor="w", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
        tk.Label(grid, text="Tool  /  part of a tool", anchor="w",
                 font=("Segoe UI", 9, "bold")).grid(row=0, column=1, sticky="w", padx=8)
        tk.Label(grid, text="Message people see (optional)", anchor="w",
                 font=("Segoe UI", 9, "bold")).grid(row=0, column=2, sticky="w")
        current = dict(host.killed)
        row = 1

        # the big one: the whole program (shown first, in its own block)
        allbox = tk.Frame(grid)
        allbox._card = True
        allbox.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(2, 10))
        inner = tk.Frame(allbox)
        inner.pack(fill="x", padx=10, pady=8)
        on_all = tk.BooleanVar(value=ALL_KEY in current)
        msg_all = tk.StringVar(value=current.get(ALL_KEY, ""))
        tk.Checkbutton(inner, text="Switch off the ENTIRE program", variable=on_all,
                       font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(inner, text="When someone starts Toolbox it only shows the reason below and then closes.",
                 anchor="w", justify="left", fg="#666666", font=("Segoe UI", 9)).pack(fill="x")
        tk.Label(inner, text="Reason people see:", anchor="w").pack(fill="x", pady=(6, 0))
        tk.Entry(inner, textvariable=msg_all).pack(fill="x", pady=(1, 0))
        self.rows[ALL_KEY] = (on_all, msg_all)
        row += 1

        def add_row(key, label, indent):
            nonlocal row
            on = tk.BooleanVar(value=key in current)
            msg = tk.StringVar(value=current.get(key, ""))
            tk.Checkbutton(grid, variable=on).grid(row=row, column=0, sticky="w")
            tk.Label(grid, text=label, anchor="w").grid(row=row, column=1, sticky="w", padx=(8 + indent, 8))
            tk.Entry(grid, textvariable=msg, width=36).grid(row=row, column=2, sticky="ew", pady=1)
            self.rows[key] = (on, msg)
            row += 1

        for entry in host.all_tools():
            eid = host.entry_key(entry)
            add_row(eid, host.title_for(entry), 0)
            for tab_id, tab_label in getattr(entry["cls"], "TABS", []):
                add_row(f"{eid}{TAB_SEP}{tab_id}", "\u2514  " + tab_label.strip(), 18)
        grid.grid_columnconfigure(2, weight=1)
        self.scroll.fit_request()
        self.scroll.canvas.configure(height=min(self.scroll.inner.winfo_reqheight(), 400))
        tok = tk.Frame(body)
        tok.pack(fill="x", pady=(10, 0))
        tk.Label(tok, text="GitHub token (leave empty to use this PC's `gh` login):").pack(side="left")
        self.token_var = tk.StringVar()
        tk.Entry(tok, textvariable=self.token_var, show="*", width=22).pack(side="left", padx=6)
        self.status = tk.Label(body, text="", anchor="w", justify="left", wraplength=480, fg="#666666")
        self.status.pack(side="bottom", fill="x", pady=(8, 0))
        btns = tk.Frame(body)
        btns.pack(side="bottom", fill="x", pady=(12, 0))
        self.publish_btn = tk.Button(btns, text="Publish to everyone", font=("Segoe UI", 10, "bold"), padx=12,
                                     command=self.publish)
        self.publish_btn.pack(side="left")
        tk.Button(btns, text="Reload from GitHub", command=self.reload).pack(side="left", padx=8)
        tk.Button(btns, text="Switch everything back on", command=self.clear_all).pack(side="left")
        tk.Button(btns, text="Close", width=8, command=dlg.destroy).pack(side="right")
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        host.apply_theme(dlg)
        dlg.update_idletasks()
        dlg.geometry(f"+{top.winfo_rootx() + 30}+{top.winfo_rooty() + 30}")
        self.after_id = dlg.after(150, self._poll)
        self.set_status("Loading the current state ..." if configured() else
                        "No update repository is set, so there is nobody to publish to.")
        if configured():
            self.reload()

    def set_status(self, text):
        if self.dlg.winfo_exists():
            self.status.config(text=text)

    def _collect(self):
        return {eid: msg.get().strip()[:MAX_MESSAGE] for eid, (on, msg) in self.rows.items() if on.get()}

    def _fill(self, disabled):
        for eid, (on, msg) in self.rows.items():
            on.set(eid in disabled)
            msg.set(disabled.get(eid, ""))

    def clear_all(self):
        self._fill({})
        self.set_status("Everything is ticked back on here. Press Publish to tell everyone.")

    def reload(self):
        self._run("Loading ...", lambda: ("loaded", fetch_remote()[0]))

    def publish(self):
        disabled, token = self._collect(), self.token_var.get()
        if ALL_KEY in disabled and ALL_KEY not in self.host.killed:
            from tkinter import messagebox
            if not messagebox.askyesno("Switch off the entire program",
                                       "This closes Toolbox for EVERYONE the next time it is started.\n\nPublish it?",
                                       parent=self.dlg):
                return

        def work():
            publish(disabled, token)
            return ("published", disabled)
        self._run("Publishing ...", work)

    def _run(self, text, work):
        if self.busy:
            return
        self.busy = True
        self.publish_btn.config(state="disabled")
        self.set_status(text)

        def runner():
            try:
                self.q.put(work())
            except KillswitchError as e:
                self.q.put(("error", str(e)))
            except Exception as e:  # noqa: BLE001
                self.q.put(("error", f"Something went wrong: {e}"))
        threading.Thread(target=runner, daemon=True).start()

    def _poll(self):
        if not self.dlg.winfo_exists():
            return
        try:
            while True:
                kind, data = self.q.get_nowait()
                self.busy = False
                self.publish_btn.config(state="normal")
                if kind == "loaded":
                    self._fill(data)
                    self.host.apply_killswitch(data)
                    self.set_status(f"Loaded. {len(data)} switch(es) on right now." if data
                                    else "Loaded. Nothing is switched off right now.")
                elif kind == "published":
                    self.host.apply_killswitch(data)
                    self.set_status("Published. Everyone's Toolbox will pick it up at its next check "
                                    "(start-up, or the next time they return to the home screen)." if data
                                    else "Published: everything is switched on.")
                else:
                    self.set_status(data)
        except queue.Empty:
            pass
        self.after_id = self.dlg.after(150, self._poll)
