"""EmuTool: one hub for your emulators and the games you launch with them.

There's no "emulation engine" here - each configured emulator is just a program path plus a game library
(scanned from folders you point at). Launching a game runs "<emulator exe> <its launch args> <rom path>"
as a plain subprocess, exactly like double-clicking the rom in the emulator's own "open" dialog.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path

from toolbox_app.core import DATA_DIR

# file endings that may be left on a game's name (so they are not printed on a cover-less tile)
DISC_EXTENSIONS = frozenset(e.lstrip(".") for e in (
    ".cue .bin .iso .img .chd .pbp .m3u .ecm .mds .mdf .gcm .wbfs .rvz .ciso .nds .srl .gba .gb .gbc .sfc .smc "
    ".nes .z64 .n64 .v64 .zip .7z .rar .xci .nsp .3ds .cia .md .gen .gg .sms .pce .a26 .rom .wad .dol .elf .cso .zso .gz .isz "
    ".smd .32x .sgx .wud .wux .wua .rpx .gcz .nro .gbx .cdi .gdi .pkg").split())
GROUP_VERSION = 2          # bumped when the way discs are grouped changes: older libraries are regrouped once
LIBRARY_FOLDER = DATA_DIR / "emutool"
ART_FOLDER = LIBRARY_FOLDER / "art"

# Matches a disc dumped as one file per CD track, e.g. "Air Combat (Europe) (Track 01)" - these should be
# shown (and launched) as the one game they are, not a tile per track.
TRACK_RE = re.compile(r"^(?P<base>.+?)\s*[\(\[]\s*track\s*0*\d+\s*[\)\]]\s*$", re.IGNORECASE)
# The looser spellings ("Game - Track 01", "Game_Track_01", "Game Track 01") only count when at least two files
# share the name, so a game that simply has "Track" in its title isn't swallowed.
LOOSE_TRACK_RE = re.compile(r"^(?P<base>.+?)[\s_\-]+track[\s_\-]*0*\d+\s*$", re.IGNORECASE)
# File types that actually describe how a multi-track disc's files fit together, in order of preference.
CUE_EXTS = (".cue", ".ccd", ".toc", ".m3u", ".m3u8")

# Presets for the "most known" emulators the person asked for, so adding one is just "pick it, then browse
# to the .exe you already have installed" - no need to know file extensions or command-line flags.
# `args` is extra stuff the emulator needs before the rom path to boot straight into the game
# (only Dolphin needs this: -b -e = "batch mode, execute this file").
KNOWN_EMULATORS = {
    "yuzu": {"label": "Yuzu", "exts": [".nsp", ".xci", ".nro"], "args": ""},
    "dolphin": {"label": "Dolphin", "exts": [".iso", ".gcm", ".rvz", ".wbfs", ".ciso", ".wad"], "args": "-b -e"},
    "vba": {"label": "VisualBoyAdvance", "exts": [".gba", ".gb", ".gbc"], "args": ""},
    "melonds": {"label": "melonDS", "exts": [".nds", ".srl"], "args": ""},
    "snes9x": {"label": "Snes9x", "exts": [".sfc", ".smc"], "args": ""},
    # DuckStation (PlayStation 1). "-batch" = no game list window, quit with the game; "--" = what follows is the
    # disc file. A disc is added as its .cue / .chd / .pbp / .m3u (not the .bin, which the .cue already points at).
    "duckstation": {"label": "DuckStation (PS1)",
                    "exts": [".cue", ".chd", ".pbp", ".m3u", ".iso", ".img", ".ecm", ".mds"], "args": "-batch --"},
    # PCSX2 (PlayStation 2): same command line style as DuckStation ("-batch" = no game list, quit with the game).
    "pcsx2": {"label": "PCSX2 (PS2)", "exts": [".iso", ".chd", ".cso", ".zso", ".gz", ".isz", ".bin", ".elf"],
              "args": "-batch --"},
    # More presets, mostly so a game's console is known (and its box art can be found) without typing anything.
    "rpcs3": {"label": "RPCS3 (PS3)", "exts": [".iso", ".bin"], "args": "--no-gui"},
    "cemu": {"label": "Cemu (Wii U)", "exts": [".wud", ".wux", ".wua", ".rpx"], "args": "-g"},
    "ryujinx": {"label": "Ryujinx (Switch)", "exts": [".nsp", ".xci", ".nro"], "args": ""},
    "mgba": {"label": "mGBA (Game Boy Advance)", "exts": [".gba", ".gb", ".gbc"], "args": ""},
    "project64": {"label": "Project64 (Nintendo 64)", "exts": [".z64", ".n64", ".v64"], "args": ""},
    "redream": {"label": "Redream (Dreamcast)", "exts": [".gdi", ".cdi", ".chd", ".cue"], "args": ""},
}
CUSTOM_LABEL = "Other emulator..."


class EmuError(Exception):
    pass


def clean_exts(exts):
    """Normalize a list/CSV-ish string of extensions to a deduped ['.gba', '.gb', ...] list."""
    if isinstance(exts, str):
        exts = exts.replace(",", " ").split()
    out = []
    for e in exts:
        e = str(e).strip().lower()
        if not e:
            continue
        if not e.startswith("."):
            e = "." + e
        if e not in out:
            out.append(e)
    return out


def scan_folder(folder, exts):
    """Every file under `folder` (recursively) whose extension is in `exts`."""
    folder = Path(folder)
    if not folder.is_dir() or not exts:
        return []
    ext_set = set(exts)
    return sorted((p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in ext_set),
                  key=lambda p: p.name.lower())


def _size(path):
    try:
        return Path(path).stat().st_size
    except OSError:
        return 0


def human_size(num_bytes):
    """3.52 GiB, 540 MiB, etc."""
    size = float(num_bytes or 0)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024 or unit == "TiB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024


def cue_files(cue):
    """The files a .cue sheet lists (the disc's .bin tracks) that really exist next to it."""
    try:
        text = Path(cue).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    base = Path(cue).parent
    out = []
    for a, b in re.findall(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))', text, re.IGNORECASE | re.MULTILINE):
        name = (a or b).replace("\\", "/")
        cand = base / name
        try:
            if cand.is_file() and cand not in out:
                out.append(cand)
        except OSError:
            continue
    return out


def group_tracks(paths):
    """Collapses a disc that is stored as several files into the one file that launches the game.
    * a .cue sheet owns the files it lists, whatever they are called (so a single .bin + .cue is one game too);
    * discs dumped as one file per CD track ("Air Combat (Europe) (Track 01)" ... "(Track 28)") become the .cue
      beside them, or just the first track when there isn't one.
    Returns [(launch_path, title, total_size_bytes)]."""
    paths = [Path(p) for p in paths]
    owned, cue_total = {}, {}
    for p in paths:
        if p.suffix.lower() == ".cue":
            files = cue_files(p)
            if files:
                cue_total[str(p)] = _size(p) + sum(_size(f) for f in files)
                for f in files:
                    owned.setdefault(str(f), p)
    paths = [p for p in paths if str(p) not in owned]
    groups, loose, candidates = {}, {}, []
    for p in paths:
        m = TRACK_RE.match(p.stem)
        if m:
            groups.setdefault((p.parent, m.group("base").strip()), []).append(p)
            continue
        m = LOOSE_TRACK_RE.match(p.stem) if p.suffix.lower() not in CUE_EXTS else None
        if m:
            loose.setdefault((p.parent, m.group("base").strip()), []).append(p)
        else:
            candidates.append(p)
    for key, files in loose.items():
        if len(files) >= 2:
            groups.setdefault(key, []).extend(files)
        else:
            candidates.extend(files)
    # A non-track-suffixed file that happens to be the .cue/.ccd/.toc for one of the groups above (because
    # the user's extension list includes it) belongs to that group's total, not as its own separate entry.
    group_keys = set(groups)
    passthrough, cue_for_group = [], {}
    for p in candidates:
        key = (p.parent, p.stem)
        if key in group_keys and p.suffix.lower() in CUE_EXTS:
            cue_for_group[key] = p
        else:
            passthrough.append(p)
    result, seen = [], set()
    for p in passthrough:
        result.append((p, p.stem, cue_total.get(str(p), _size(p))))
        seen.add(str(p))
    for key, group_paths in groups.items():
        parent, base = key
        total = sum(_size(p) for p in group_paths)
        cue = cue_for_group.get(key) or next(
            (c for ext in CUE_EXTS if (c := parent / f"{base}{ext}").is_file()), None)
        if cue is not None:
            total += _size(cue)
            launch_path = cue
        else:
            launch_path = sorted(group_paths, key=lambda p: p.name.lower())[0]
        if str(launch_path) in seen:
            continue
        result.append((launch_path, base, total))
        seen.add(str(launch_path))
    return sorted(result, key=lambda t: t[1].lower())


def build_command(exe, args, rom_path):
    cmd = [str(exe)]
    if args:
        cmd += shlex.split(args, posix=not sys.platform.startswith("win"))
    cmd.append(str(rom_path))
    return cmd


def launch(exe, args, rom_path):
    """Starts the emulator with the game loaded. Raises EmuError with a message fit to show the user."""
    if not exe or not Path(exe).is_file():
        raise EmuError("That emulator's program file can't be found - set its path again.")
    if not rom_path or not Path(rom_path).is_file():
        raise EmuError("That game file can't be found anymore.")
    try:
        return subprocess.Popen(build_command(exe, args, rom_path))
    except OSError as e:
        raise EmuError(f"Couldn't start the emulator: {e}")


# ------------------------------------------------------------------------------------------------ playtime
PLAY_FILE = "playtime.json"
MIN_SESSION = 5.0               # a launch that ends sooner than this (a failed start) is not counted
TRACK_INTERVAL = 30.0           # time played is saved this often while the emulator is open
SORT_MODES = (("alpha", "A-Z"), ("played", "Most played"), ("recent", "Recently played"))


def format_playtime(seconds):
    """'45 s', '12 min', '3 h 05 min' (empty when never played)."""
    try:
        sec = int(round(float(seconds)))
    except (TypeError, ValueError):
        return ""
    if sec <= 0:
        return ""
    if sec < 60:
        return f"{sec} s"
    if sec < 3600:
        return f"{sec // 60} min"
    return f"{sec // 3600} h {sec % 3600 // 60:02d} min"


def format_last(ts, now=None):
    """'today', 'yesterday', '5 days ago' or a date, for the 'last played' line."""
    if not ts:
        return "never"
    now = time.time() if now is None else now
    import datetime
    days = datetime.date.fromtimestamp(now).toordinal() - datetime.date.fromtimestamp(ts).toordinal()
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 14:
        return f"{days} days ago"
    return time.strftime("%d %b %Y", time.localtime(ts))


class PlayLog:
    """How long each game has been played: {game path: {"played": seconds, "launches": n, "last": time}}.
    Kept in its own file next to the library, so it keeps counting while EmuTool itself is closed and a game that is
    removed and added again keeps its time."""
    _lock = threading.RLock()

    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else LIBRARY_FOLDER
        self._data = None
        self._stamp = 0.0
        self._checked = 0.0

    @property
    def path(self):
        return self.folder / PLAY_FILE

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        out = {}
        for k, v in (data.items() if isinstance(data, dict) else []):
            if isinstance(v, dict) and isinstance(v.get("played"), (int, float)):
                out[str(k)] = {"played": float(v["played"]),
                               "launches": int(v["launches"]) if isinstance(v.get("launches"), int) else 0,
                               "last": float(v["last"]) if isinstance(v.get("last"), (int, float)) else 0.0}
        return out

    def _fresh(self, force=False):
        """The data, re-read when another copy of the file changed (looks at most every two seconds)."""
        now = time.monotonic()
        if self._data is None or force or now - self._checked > 2.0:
            self._checked = now
            try:
                stamp = self.path.stat().st_mtime_ns
            except OSError:
                stamp = 0
            if self._data is None or force or stamp != self._stamp:
                self._data, self._stamp = self._load(), stamp
        return self._data

    def get(self, path):
        with self._lock:
            return dict(self._fresh().get(str(path)) or {"played": 0.0, "launches": 0, "last": 0.0})

    def total(self, paths=None):
        with self._lock:
            data = self._fresh()
            keys = data if paths is None else [str(p) for p in paths]
            return sum(data.get(k, {}).get("played", 0.0) for k in keys)

    def _save(self):
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data), encoding="utf-8")
            os.replace(tmp, self.path)
            self._stamp = self.path.stat().st_mtime_ns
        except OSError:
            pass

    def add(self, path, seconds, started=None, new_launch=False):
        """Adds time played (and one launch when `new_launch`); `started` becomes the 'last played' time."""
        with self._lock:
            data = self._fresh(force=True)
            e = data.setdefault(str(path), {"played": 0.0, "launches": 0, "last": 0.0})
            e["played"] = round(e["played"] + max(0.0, float(seconds)), 1)
            if new_launch:
                e["launches"] += 1
            if started:
                e["last"] = max(e["last"], float(started))
            self._save()
            return dict(e)

    def reset(self, path):
        with self._lock:
            if self._fresh(force=True).pop(str(path), None) is not None:
                self._save()


def track(proc, path, log, interval=TRACK_INTERVAL, clock=time.monotonic, wall=time.time):
    """Waits for the emulator program to close, saving the time played every `interval` seconds on the way.
    Returns the seconds of this session (0 when it was too short to count)."""
    started, t0, credited, counted = wall(), clock(), 0.0, False
    while True:
        try:
            proc.wait(timeout=interval)
            done = True
        except subprocess.TimeoutExpired:
            done = False
        except Exception:                                # noqa: BLE001 - the program is gone or can't be watched
            done = True
        total = clock() - t0
        if total >= MIN_SESSION:
            log.add(path, total - credited, started, new_launch=not counted)
            counted, credited = True, total
        if done:
            return round(credited, 1)


def track_async(proc, path, log, on_done=None, interval=TRACK_INTERVAL):
    """Starts track() on a helper thread (it keeps running when EmuTool is closed). Does nothing without a process."""
    if proc is None or not hasattr(proc, "wait"):
        return None

    def run():
        try:
            secs = track(proc, path, log, interval)
        except Exception:                                # noqa: BLE001
            return
        if on_done:
            try:
                on_done(path, secs)
            except Exception:                            # noqa: BLE001
                pass

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


class Library:
    """Persisted: the emulators you've configured (program path, launch args, rom extensions) and the
    games you've imported for each one."""

    def __init__(self, folder=None, defer=False):
        self.folder = Path(folder) if folder else LIBRARY_FOLDER
        self.emulators = {}        # id -> {"label","exe","args","exts"}
        self.games = {}            # path -> {"path","emulator","title","folder"}
        self.defer = defer         # True: loading never touches the game files; maintenance_plan() does that later
        self.needs_maintenance = False
        self.play_log = PlayLog(self.folder)
        self.load()

    @property
    def index_path(self):
        return self.folder / "library.json"

    @staticmethod
    def _clean_emulator(eid, e):
        return {"label": e.get("label") or eid, "exe": e.get("exe", ""),
                "args": e.get("args", ""), "exts": clean_exts(e.get("exts") or [])}

    def load(self):
        self.emulators, self.games = {}, {}
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        for eid, e in (data.get("emulators") or {}).items():
            self.emulators[eid] = self._clean_emulator(eid, e)
        stale = data.get("grouped", 0) < GROUP_VERSION and bool(data.get("emulators") or data.get("games"))
        for path, g in (data.get("games") or {}).items():
            if not isinstance(g, dict) or g.get("emulator") not in self.emulators:
                continue
            size = g.get("size")
            if not self.defer and not Path(path).is_file():
                continue
            self.games[path] = {"path": path, "emulator": g.get("emulator", ""),
                                "title": g.get("title") or Path(path).stem, "folder": g.get("folder", ""),
                                "size": size if isinstance(size, int) else (0 if self.defer else _size(path))}
            if g.get("favorite"):
                self.games[path]["favorite"] = True
            if isinstance(g.get("cover"), str) and g["cover"]:
                self.games[path]["cover"] = g["cover"]
        if self.defer:
            # A big library on a slow or sleeping drive must not stall the window: checking the files, sizing
            # them and regrouping discs is left to maintenance_plan(), which runs on a worker thread.
            self.needs_maintenance = bool(self.games) or stale
            self._stale_grouping = stale
        elif stale:
            self.regroup()
            self.save()

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        try:
            self.index_path.write_text(json.dumps({"emulators": self.emulators, "games": self.games,
                                                   "grouped": GROUP_VERSION}),
                                       encoding="utf-8")
        except OSError:
            pass

    # ---------------- emulators ----------------
    def add_emulator(self, eid, label, exe="", args="", exts=None):
        self.emulators[eid] = {"label": label, "exe": exe, "args": args, "exts": clean_exts(exts or [])}
        self.save()
        return self.emulators[eid]

    def unique_id(self, base):
        eid, n = base, 2
        while eid in self.emulators:
            eid = f"{base}{n}"
            n += 1
        return eid

    def remove_emulator(self, eid):
        self.emulators.pop(eid, None)
        for path in [p for p, g in self.games.items() if g["emulator"] == eid]:
            self.games.pop(path, None)
        self.save()

    def rename_emulator(self, eid, label):
        if eid in self.emulators:
            self.emulators[eid]["label"] = label
            self.save()

    def set_emulator_path(self, eid, exe):
        if eid in self.emulators:
            self.emulators[eid]["exe"] = exe
            self.save()

    def set_emulator_args(self, eid, args):
        if eid in self.emulators:
            self.emulators[eid]["args"] = args
            self.save()

    def set_emulator_exts(self, eid, exts):
        if eid in self.emulators:
            self.emulators[eid]["exts"] = clean_exts(exts)
            self.save()

    def sorted_emulator_ids(self):
        return sorted(self.emulators, key=lambda eid: self.emulators[eid]["label"].lower())

    # ---------------- games ----------------
    def add_game(self, eid, path, source_folder="", title=None, size=None):
        path = str(path)
        old = self.games.get(path) or {}
        self.games[path] = {"path": path, "emulator": eid, "title": title or wiiu_title(path) or Path(path).stem,
                            "folder": source_folder, "size": size if size is not None else _size(path)}
        for key in ("cover", "favorite"):                         # what the person chose survives a re-scan
            if old.get(key):
                self.games[path][key] = old[key]
        return self.games[path]

    def add_file(self, eid, path):
        self.add_game(eid, path)
        self.save()

    def add_files(self, eid, paths):
        """Adds several picked files at once; the parts of one multi-file disc become one game.
        Returns how many games that made."""
        grouped = group_tracks(paths)
        for path, title, size in grouped:
            self.add_game(eid, path, title=title, size=size)
        self.save()
        return len(grouped)

    def regroup(self):
        """Folds games that were stored one per disc file (older versions, or '+ Add files') into one game per
        disc. Each emulator is handled on its own; a game's folder and title are kept."""
        return self._apply_regroup(self._regroup_plan())

    def _regroup_plan(self, skip=()):
        """The slow half of regroup(): reads the disc files. Touches nothing of the library, so it can run on
        a worker thread. {emulator id: (paths looked at, grouped result)}"""
        by_emu = {}
        for g in list(self.games.values()):
            if g["path"] not in skip:
                by_emu.setdefault(g["emulator"], []).append(g["path"])
        return {eid: (set(paths), group_tracks(paths)) for eid, paths in by_emu.items()}

    def _apply_regroup(self, plan):
        changed = 0
        for eid, (looked_at, grouped) in plan.items():
            games = [g for g in self.games.values() if g["emulator"] == eid]
            keep = {str(path) for path, _t, _s in grouped}
            for path, title, size in grouped:
                g = self.games.get(str(path))
                if g is not None and g["emulator"] == eid:
                    g["size"] = size
                    if g["title"] == Path(path).stem:
                        g["title"] = title
                    continue
                folder = next((x["folder"] for x in games if Path(x["path"]).parent == Path(path).parent), "")
                self.games[str(path)] = {"path": str(path), "emulator": eid, "title": title,
                                         "folder": folder, "size": size}
                changed += 1
            for p in [p for p in looked_at if p not in keep]:
                if p in self.games and self.games[p]["emulator"] == eid:
                    self.games.pop(p)
                    changed += 1
        return changed

    def maintenance_plan(self):
        """Everything a deferred load left undone, worked out WITHOUT changing the library (so it is safe on
        a worker thread): which games' files are gone, how big the unsized ones are, and the disc grouping."""
        missing, sizes = [], {}
        for g in list(self.games.values()):
            if not Path(g["path"]).is_file():
                missing.append(g["path"])
            elif not g.get("size"):
                sizes[g["path"]] = _size(g["path"])
        regroup = self._regroup_plan(skip=set(missing)) if getattr(self, "_stale_grouping", False) else {}
        return {"missing": missing, "sizes": sizes, "regroup": regroup}

    def apply_maintenance(self, plan):
        """The quick half, on the UI thread. Returns True when anything changed."""
        changed = False
        for p in plan.get("missing", []):
            if self.games.pop(p, None) is not None:
                changed = True
        for p, size in plan.get("sizes", {}).items():
            if p in self.games and size:
                self.games[p]["size"] = size
        if plan.get("regroup"):
            changed = bool(self._apply_regroup(plan["regroup"])) or changed
        self._stale_grouping = False
        self.needs_maintenance = False
        self.save()
        return changed

    def add_folder(self, eid, folder):
        """Scans `folder` for files matching that emulator's rom extensions, collapses any multi-track disc
        dumps into one game each, and adds them all. Returns how many games were found."""
        exts = self.emulators.get(eid, {}).get("exts") or []
        found = scan_folder(folder, exts)
        grouped = group_tracks(found)
        for path, title, size in grouped:
            self.add_game(eid, path, source_folder=str(folder), title=title, size=size)
        self.save()
        return len(grouped)

    def folder_scan_plan(self, eid=None):
        """The slow half of "Refresh folders": looks in every added folder (of one emulator, or of all) for games.
        Touches nothing of the library, so it can run on a worker thread. A folder that can't be reached right now
        (a drive that isn't plugged in) is skipped, and so are its games."""
        plan = []
        for e in ([eid] if eid else list(self.emulators)):
            exts = self.emulators.get(e, {}).get("exts") or []
            for folder in self.folders_for(e):
                if os.path.isdir(folder):
                    plan.append({"eid": e, "folder": folder, "found": group_tracks(scan_folder(folder, exts))})
        return plan

    def apply_folder_scan(self, plan):
        """Adds the games a folder scan found that are new, and drops the ones whose file is gone from a folder that
        could be read. Returns (added, removed)."""
        added = removed = 0
        for part in plan:
            have = set()
            for path, title, size in part["found"]:
                have.add(str(path))
                if str(path) not in self.games:
                    self.add_game(part["eid"], path, source_folder=part["folder"], title=title, size=size)
                    added += 1
            for path, g in list(self.games.items()):
                if g["emulator"] == part["eid"] and g["folder"] == part["folder"] and path not in have and not os.path.exists(path):
                    self.games.pop(path, None)
                    removed += 1
        if added or removed:
            self.save()
        return added, removed

    def remove_game(self, path):
        self.games.pop(str(path), None)
        self.save()

    def games_for(self, eid, sort="alpha"):
        items = [g for g in self.games.values() if g["emulator"] == eid]
        if sort == "folder":
            items.sort(key=lambda g: (g["folder"].lower(), g["title"].lower()))
        else:
            items.sort(key=lambda g: g["title"].lower())
            if sort == "played":
                items.sort(key=lambda g: -self.play_log.get(g["path"])["played"])
            elif sort == "recent":
                items.sort(key=lambda g: -self.play_log.get(g["path"])["last"])
        items.sort(key=lambda g: not g.get("favorite"))      # favorites first (the sort is stable)
        return items

    def is_favorite(self, path):
        return bool(self.games.get(str(path), {}).get("favorite"))

    def set_favorite(self, path, on=True):
        g = self.games.get(str(path))
        if g is None:
            return
        if on:
            g["favorite"] = True
        else:
            g.pop("favorite", None)
        self.save()

    def remove_games(self, paths):
        for p in paths:
            self._drop_cover_file(self.games.get(str(p)))
            self.games.pop(str(p), None)
        self.save()

    # ---------------- covers the person picked themselves ----------------
    COVER_MAX = 640

    def _drop_cover_file(self, game):
        name = (game or {}).get("cover")
        if name:
            try:
                (self.folder / "covers" / Path(name).name).unlink()
            except OSError:
                pass

    def cover_file(self, path):
        """The picked cover image of a game (a Path), or None when it has none or the file is gone."""
        name = (self.games.get(str(path)) or {}).get("cover")
        if not name:
            return None
        f = self.folder / "covers" / Path(name).name
        return f if f.is_file() else None

    def set_cover(self, path, image_path):
        """Use `image_path` (any picture) as this game's cover. A resized PNG copy is kept in the library, so the
        original can move or disappear. Raises EmuError with a message fit to show."""
        g = self.games.get(str(path))
        if g is None:
            raise EmuError("That game is not in the library.")
        try:
            from PIL import Image
            with Image.open(image_path) as im:
                im.load()
                im = im.convert("RGBA")
        except Exception as e:                       # noqa: BLE001 - not a picture / unreadable
            raise EmuError(f"That file isn't a picture Toolbox can open ({e.__class__.__name__}).") from None
        im.thumbnail((self.COVER_MAX, self.COVER_MAX))
        import hashlib
        name = hashlib.sha1(str(path).encode("utf-8", "ignore")).hexdigest()[:16] + f"_{time.time_ns()}.png"
        folder = self.folder / "covers"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            im.save(folder / name, "PNG")
        except OSError as e:
            raise EmuError(f"The cover couldn't be saved ({e.strerror or e.__class__.__name__}).") from None
        self._drop_cover_file(g)
        g["cover"] = name
        self.save()
        return folder / name

    def clear_cover(self, path):
        g = self.games.get(str(path))
        if g is not None and g.get("cover"):
            self._drop_cover_file(g)
            g.pop("cover", None)
            self.save()

    def game_files(self, path):
        """Every file that makes up one game: the launch file plus what a .cue lists, the "(Track NN)" files
        beside it, and what an .m3u names. Used when a game is deleted from the PC."""
        path = Path(path)
        found = [path]
        ext = path.suffix.lower()
        if ext == ".cue":
            found += cue_files(path)
        if ext in (".m3u", ".m3u8"):
            try:
                for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        cand = path.parent / line.replace("\\", "/")
                        if cand.is_file():
                            found.append(cand)
                            if cand.suffix.lower() == ".cue":
                                found += cue_files(cand)
            except OSError:
                pass
        # discs dumped as one file per track: the siblings that group_tracks() folded into this game
        base = TRACK_RE.match(path.stem)
        key = (base.group("base").strip() if base else path.stem).lower()
        try:
            for sib in path.parent.iterdir():
                if sib == path or not sib.is_file():
                    continue
                m = TRACK_RE.match(sib.stem)
                if m and m.group("base").strip().lower() == key:
                    found.append(sib)
        except OSError:
            pass
        out, seen = [], set()
        for f in found:
            k = os.path.normcase(str(f))
            if k not in seen:
                seen.add(k)
                out.append(str(f))
        return out

    def folders_for(self, eid):
        seen = []
        for g in self.games.values():
            if g["emulator"] == eid and g["folder"] and g["folder"] not in seen:
                seen.append(g["folder"])
        return sorted(seen)

    def remove_folder(self, eid, folder):
        for path in [p for p, g in self.games.items() if g["emulator"] == eid and g["folder"] == folder]:
            self.games.pop(path, None)
        self.save()

    def total_size_for(self, eid):
        return sum(g.get("size") or 0 for g in self.games.values() if g["emulator"] == eid)


# ------------------------------------------------------------ cover art (best-effort, never raises)
def _ascii_id(head):
    if len(head) >= 6 and all(0x30 <= b < 0x7F for b in head[:6]):
        return head[:6].decode("ascii")
    return None


def gc_wii_game_id(path):
    """The 6-character game id ("RMCE01" for Mario Kart Wii) of a GameCube/Wii disc image - the key GameTDB files its
    cover art under. Read from the disc header of a raw image (.iso/.gcm, at 0), a .wbfs (at 0x200), a .rvz/.wia (the
    copy of the disc header stored at 0x58) and a .ciso (after its 32 KiB header). Other wrappers (.gcz, .wad) are
    compressed or hold no disc, so they have no id here and are looked up by title instead."""
    offsets = {".iso": 0, ".gcm": 0, ".wbfs": 0x200, ".rvz": 0x58, ".wia": 0x58, ".ciso": 0x8000}
    off = offsets.get(Path(path).suffix.lower())
    if off is None:
        return None
    try:
        with open(path, "rb") as f:
            if off == 0x58:
                if f.read(4) not in (b"RVZ\x01", b"WIA\x01"):
                    return None
            elif off == 0x200:
                if f.read(4) != b"WBFS":
                    return None
            f.seek(off)
            head = f.read(6)
    except OSError:
        return None
    gid = _ascii_id(head)
    return gid if gid and gid[:1].isalnum() else None


def wiiu_meta_folder(path):
    """The `meta` folder of an extracted Wii U game (it holds meta.xml and the game's icon), found next to the
    `code` folder the .rpx lives in, or None (a .wud/.wux/.wua is one big file with no loose meta folder)."""
    p = Path(path)
    for folder in [p.parent] + list(p.parents)[:3]:
        meta = folder / "meta"
        if (meta / "meta.xml").is_file() or (meta / "iconTex.tga").is_file():
            return meta
    return None


def wiiu_local_icon(path):
    """The game's own icon (meta/iconTex.tga, falling back to bootTvTex.tga) as a PIL image, no network needed."""
    meta = wiiu_meta_folder(path) if Path(path).suffix.lower() == ".rpx" else None
    if meta is None:
        return None
    from PIL import Image
    for name in ("iconTex.tga", "bootTvTex.tga"):
        f = meta / name
        if f.is_file():
            try:
                with Image.open(f) as im:
                    return im.convert("RGBA")
            except Exception:                         # noqa: BLE001 - a damaged icon is simply not used
                continue
    return None


def wiiu_title(path):
    """The game's name from meta/meta.xml ("Mario Kart 8"): a .rpx is named after the program ("Turbo.rpx"), not the game.
    None when there is no meta.xml or no English name in it."""
    meta = wiiu_meta_folder(path) if Path(path).suffix.lower() == ".rpx" else None
    if meta is None or not (meta / "meta.xml").is_file():
        return None
    try:
        text = (meta / "meta.xml").read_text("utf-8", "ignore")
    except OSError:
        return None
    m = re.search(r"<longname_en[^>]*>(.*?)</longname_en>", text, re.S)
    name = " ".join(m.group(1).split()) if m else ""
    return name or None


def wiiu_game_id(path):
    """GameTDB's id of an extracted Wii U game ("ALCP01"): the 4-letter product code and the last two digits of the
    company code of meta/meta.xml. None when there is no meta.xml."""
    meta = wiiu_meta_folder(path) if Path(path).suffix.lower() == ".rpx" else None
    if meta is None or not (meta / "meta.xml").is_file():
        return None
    try:
        text = (meta / "meta.xml").read_text("utf-8", "ignore")
    except OSError:
        return None
    pc = re.search(r"<product_code[^>]*>\s*WUP-[A-Z]-([A-Z0-9]{4})\s*<", text)
    cc = re.search(r"<company_code[^>]*>\s*0*(\d{1,4})\s*<", text)
    if not pc:
        return None
    return pc.group(1) + (cc.group(1)[-2:].rjust(2, "0") if cc else "01")


# GameTDB keeps covers in one folder per language/region, and a Wii disc's 4th id letter tells the region: an American
# game ("RMCE01") is under US, a European one under EN, and so on. Asking only for EN found nothing for most games.
GAMETDB_REGION_FOLDER = {"E": "US", "P": "EN", "X": "EN", "Y": "EN", "Z": "EN", "J": "JA", "K": "KO", "W": "ZH", "R": "RU",
                         "D": "DE", "F": "FR", "S": "ES", "I": "IT", "H": "NL", "U": "AU", "L": "EN", "M": "EN", "N": "US",
                         "Q": "KO", "T": "KO", "V": "EN"}


def gametdb_folders(game_id):
    first = GAMETDB_REGION_FOLDER.get(str(game_id)[3:4].upper())
    out = [first] if first else []
    for f in ("US", "EN", "JA"):
        if f not in out:
            out.append(f)
    return out


def cached_art_path(game_id):
    return ART_FOLDER / f"{game_id}.png"


def fetch_cover_art(game_id, console, opener=None):
    """Downloads a game's box art from GameTDB (the public art database most Wii/GameCube/Wii U game managers use)
    and caches it under DATA_DIR so it's only ever fetched once. `console` is "wii", "gc" or "wiiu". The region
    folders are tried in order (see gametdb_folders). Returns the cached file's path, or None if it couldn't be
    fetched (no internet, no art for that id, a timeout, anything) - this never raises, since missing art just
    means falling back to a placeholder tile."""
    dest = cached_art_path(game_id)
    if dest.is_file():
        return dest
    import urllib.error
    import urllib.request
    opener = opener or urllib.request.urlopen
    for folder in gametdb_folders(game_id):
        url = f"https://art.gametdb.com/{console}/cover/{folder}/{game_id}.png"
        try:
            with opener(url, timeout=6) as resp:
                data = resp.read()
        except urllib.error.HTTPError:
            continue                                    # this region has no cover: try the next folder
        except Exception:                               # noqa: BLE001 - offline / timeout: no point trying the rest
            return None
        if not data:
            continue
        try:
            ART_FOLDER.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(dest)
            return dest
        except OSError:
            return None
    return None


def nds_icon(path):
    """The small 32x32 icon every Nintendo DS cartridge embeds in its own header - no network needed.
    Returns a PIL Image (RGBA), or None if the file isn't a readable NDS rom."""
    try:
        from PIL import Image
        with open(path, "rb") as f:
            header = f.read(0x70)
            if len(header) < 0x6C:
                return None
            banner_offset = int.from_bytes(header[0x68:0x6C], "little")
            if not banner_offset:
                return None
            f.seek(banner_offset)
            banner = f.read(0x240)
        if len(banner) < 0x240:
            return None
        tile_data = banner[0x20:0x220]
        palette_data = banner[0x220:0x240]
        palette = []
        for i in range(16):
            c = int.from_bytes(palette_data[i * 2:i * 2 + 2], "little")
            palette.append(((c & 0x1F) * 255 // 31, ((c >> 5) & 0x1F) * 255 // 31, ((c >> 10) & 0x1F) * 255 // 31))
        im = Image.new("RGBA", (32, 32))
        for tile_i in range(16):                 # a 4x4 grid of 8x8-pixel, 4-bit-per-pixel tiles
            tx, ty = (tile_i % 4) * 8, (tile_i // 4) * 8
            tile_bytes = tile_data[tile_i * 32:(tile_i + 1) * 32]
            for byte_i, byte in enumerate(tile_bytes):
                px, py = (byte_i % 4) * 2, byte_i // 4
                for nib, shift in ((0, 0), (1, 4)):
                    idx = (byte >> shift) & 0xF
                    color = (0, 0, 0, 0) if idx == 0 else palette[idx] + (255,)
                    im.putpixel((tx + px + nib, ty + py), color)
        return im
    except Exception:           # noqa: BLE001 - a malformed/unexpected rom shouldn't crash the UI
        return None


# ------------------------------------------------------------ which console is a game for?
# id -> display name and the folder names of the libretro thumbnail server (several, the first that has art wins:
# a few systems are filed under more than one name over the years). PS5 has no public box-art collection, so only
# a picture picked by hand (right-click > Change cover) can be used there.
CONSOLES = {
    "ps1": {"name": "PlayStation", "libretro": ["Sony - PlayStation"]},
    "ps2": {"name": "PlayStation 2", "libretro": ["Sony - PlayStation 2"]},
    "ps3": {"name": "PlayStation 3", "libretro": ["Sony - PlayStation 3"]},
    "ps4": {"name": "PlayStation 4", "libretro": ["Sony - PlayStation 4"]},
    "ps5": {"name": "PlayStation 5", "libretro": []},
    "switch": {"name": "Nintendo Switch", "libretro": ["Nintendo - Nintendo Switch", "Nintendo - Switch"]},
    "wiiu": {"name": "Wii U", "libretro": ["Nintendo - Wii U"]},
    "wii": {"name": "Wii", "libretro": ["Nintendo - Wii"]},
    "gc": {"name": "GameCube", "libretro": ["Nintendo - GameCube"]},
    "n64": {"name": "Nintendo 64", "libretro": ["Nintendo - Nintendo 64"]},
    "snes": {"name": "Super Nintendo", "libretro": ["Nintendo - Super Nintendo Entertainment System"]},
    "gb": {"name": "Game Boy", "libretro": ["Nintendo - Game Boy", "Nintendo - Game Boy Color"]},
    "gba": {"name": "Game Boy Advance", "libretro": ["Nintendo - Game Boy Advance"]},
    "nds": {"name": "Nintendo DS", "libretro": ["Nintendo - Nintendo DS"]},
    "turbografx": {"name": "TurboGrafx-16", "libretro": ["NEC - PC Engine - TurboGrafx 16",
                                                         "NEC - PC Engine CD - TurboGrafx-CD",
                                                         "NEC - PC Engine SuperGrafx"]},
    "megadrive": {"name": "Mega Drive / Genesis", "libretro": ["Sega - Mega Drive - Genesis"]},
    "segacd": {"name": "Sega CD / Mega-CD", "libretro": ["Sega - Mega-CD - Sega CD"]},
    "32x": {"name": "Sega 32X", "libretro": ["Sega - 32X"]},
    "saturn": {"name": "Sega Saturn", "libretro": ["Sega - Saturn"]},
    "dreamcast": {"name": "Sega Dreamcast", "libretro": ["Sega - Dreamcast"]},
}
# Words in an emulator's id / label / program name. The order matters (PCSX2 must not be taken for a PS1 emulator).
EMULATOR_WORDS = [
    ("ps2", ("pcsx2", "ps2", "playstation 2", "playstation2")),
    ("ps3", ("rpcs3", "ps3", "playstation 3", "playstation3")),
    ("ps4", ("shadps4", "ps4", "playstation 4", "playstation4", "fpps4")),
    ("ps5", ("ps5", "playstation 5", "playstation5")),
    ("ps1", ("duckstation", "psx", "ps1", "playstation", "epsxe", "pcsx", "xebra")),
    ("switch", ("yuzu", "ryujinx", "suyu", "sudachi", "citron", "switch")),
    ("wiiu", ("cemu", "wiiu", "wii u")),
    ("n64", ("project64", "mupen", "simple64", "n64", "nintendo 64")),
    ("gba", ("mgba", "visualboyadvance", "vba", "gba", "advance")),
    ("gb", ("gambatte", "sameboy", "bgb", "gameboy", "game boy")),
    ("snes", ("snes9x", "bsnes", "higan", "zsnes", "snes", "super nintendo")),
    ("nds", ("melonds", "desmume", "nds", "nintendo ds")),
    ("dreamcast", ("redream", "flycast", "demul", "dreamcast")),
    ("saturn", ("yabause", "kronos", "ymir", "saturn")),
    ("segacd", ("segacd", "mega cd", "mega-cd", "sega cd", "megacd")),
    ("32x", ("32x",)),
    ("megadrive", ("kega", "blastem", "gens", "regen", "megadrive", "mega drive", "genesis")),
    ("turbografx", ("magic engine", "ootake", "turbografx", "tg16", "pc engine", "pce")),
    ("gc", ("gamecube",)),
    ("wii", ("wii",)),
]
# File endings that can only belong to one console (so they win over the emulator's name: VisualBoyAdvance plays
# Game Boy games too). Disc images (.iso .chd .bin ...) are shared by many consoles and are not listed.
EXT_CONSOLE = {".gba": "gba", ".gb": "gb", ".gbc": "gb", ".sfc": "snes", ".smc": "snes", ".swc": "snes",
               ".n64": "n64", ".z64": "n64", ".v64": "n64", ".nsp": "switch", ".xci": "switch", ".nro": "switch",
               ".nca": "switch", ".wud": "wiiu", ".wux": "wiiu", ".wua": "wiiu", ".rpx": "wiiu", ".wbfs": "wii",
               ".wad": "wii", ".rvz": "wii", ".gcm": "gc", ".gcz": "gc", ".md": "megadrive", ".gen": "megadrive",
               ".smd": "megadrive", ".32x": "32x", ".pce": "turbografx", ".sgx": "turbografx", ".nds": "nds",
               ".srl": "nds", ".gdi": "dreamcast", ".cdi": "dreamcast", ".pbp": "ps1", ".pkg": "ps3"}


def emulator_console(eid, emulator):
    """The console an emulator is for (by its id / label / program name), or None for an unknown one."""
    emulator = emulator or {}
    text = f"{eid} {emulator.get('label', '')} {Path(emulator.get('exe', '') or '').stem}".lower()
    if "dolphin" in text:
        return "dolphin"                                    # GameCube AND Wii: decided per game
    for console, words in EMULATOR_WORDS:
        if any(w in text for w in words):
            return console
    return None


def console_of(path, eid, emulator):
    """The console a game is for: its file ending when that is specific, else the emulator's, else words in the
    game's folder names ("PS3", "Dreamcast"...). One of CONSOLES, "dolphin" (GameCube or Wii) or None."""
    ext = Path(str(path)).suffix.lower()
    if ext in EXT_CONSOLE:
        return EXT_CONSOLE[ext]
    found = emulator_console(eid, emulator)
    if found and found != "dolphin":
        return found
    if found == "dolphin":
        gid = gc_wii_game_id(path) if ext in (".iso", ".gcm") else None
        if gid:
            return "wii" if gid[0] in "RSH" else "gc"
        return "dolphin"
    parents = " ".join(Path(str(path)).parts[-4:-1]).lower()
    for console, words in EMULATOR_WORDS:
        if any(re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", parents) for w in words if len(w) > 3):
            return console
    return None


# ------------------------------------------------------------ box art for every console (libretro thumbnails)
LIBRETRO_URL = "https://thumbnails.libretro.com/{system}/Named_Boxarts/{name}.png"
LIBRETRO_INDEX_URLS = ("https://thumbnails.libretro.com/{system}/Named_Boxarts/.index",
                       "https://thumbnails.libretro.com/{system}/Named_Boxarts/")
INDEX_MAX_AGE_S = 30 * 24 * 3600
_TAGS_RE = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_REGION_PREF = ("usa", "world", "europe", "en,", "uk", "australia", "japan")


def art_name_key(title):
    """A title boiled down for comparing: no (USA) / [!] tags, no punctuation, lower case."""
    t = _TAGS_RE.sub("", str(title))
    t = re.sub(r"\bthe\b", " ", t.lower())
    return re.sub(r"[^a-z0-9]+", "", t)


def best_art_match(title, names):
    """The name in `names` (file names without .png, as the libretro server lists them) that is this game's box
    art, or None. An exact name wins; then the same game in the best region; then a close spelling."""
    names = list(names)
    wanted = ps1_title_key(title)
    if wanted in names:
        return wanted
    key = art_name_key(title)
    if not key:
        return None
    def pick(group):
        def rank(n):
            low = n.lower()
            for i, region in enumerate(_REGION_PREF):
                if region in low:
                    return i, len(n)
            return len(_REGION_PREF), len(n)
        return sorted(group, key=rank)[0]
    by_key = {}
    for n in names:
        by_key.setdefault(art_name_key(n), []).append(n)
    if key in by_key:
        return pick(by_key[key])
    import difflib
    close = difflib.get_close_matches(key, list(by_key), n=1, cutoff=0.88)
    return pick(by_key[close[0]]) if close else None


def _index_file(system):
    return ART_FOLDER / ("_index_" + re.sub(r"[^A-Za-z0-9]+", "_", system) + ".json")


def libretro_names(system, opener=None):
    """The list of box-art names the libretro server has for a system. Cached for a month; an old copy is used when
    the server can't be reached. [] when there is nothing at all."""
    import urllib.parse
    import urllib.request
    f = _index_file(system)
    cached = []
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        cached = list(data.get("names") or [])
        if cached and time.time() - float(data.get("time", 0)) < INDEX_MAX_AGE_S:
            return cached
    except (OSError, ValueError, TypeError):
        pass
    opener = opener or urllib.request.urlopen
    for template in LIBRETRO_INDEX_URLS:
        url = template.format(system=urllib.parse.quote(system))
        try:
            with opener(url, timeout=15) as resp:
                text = resp.read().decode("utf-8", "replace")
        except Exception:                                   # noqa: BLE001 - offline / not there: try the next form
            continue
        found = []
        for m in re.finditer(r'href="([^"]+?\.png)"', text, re.I):
            found.append(urllib.parse.unquote(m.group(1)).rsplit("/", 1)[-1][:-4])
        if not found:
            found = [ln.strip().rsplit("/", 1)[-1][:-4] for ln in text.splitlines() if ln.strip().lower().endswith(".png")]
        if found:
            try:
                ART_FOLDER.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps({"time": time.time(), "names": found}), encoding="utf-8")
            except OSError:
                pass
            return found
    return cached


def console_art_key(console, title):
    import hashlib
    return f"c_{console}_" + hashlib.sha1(art_name_key(title).encode("utf-8", "ignore")).hexdigest()[:14]


def fetch_console_cover(key, consoles, title, opener=None):
    """Box art for a game of one of `consoles` (ids from CONSOLES), looked up by its title on the libretro
    thumbnail server and cached under `key`. Never raises; None when there is none. Games nobody has art for are
    remembered for a week, being offline is not."""
    import urllib.error
    import urllib.parse
    import urllib.request
    dest = cached_art_path(key)
    if dest.is_file():
        return dest
    stamp = _load_missing().get(key)
    if stamp and time.time() - stamp < MISSING_RETRY_S:
        return None
    opener = opener or urllib.request.urlopen
    systems = [s for c in consoles for s in CONSOLES.get(c, {}).get("libretro", [])]
    if not systems:
        return None
    offline = False

    def download(system, name):
        nonlocal offline
        url = LIBRETRO_URL.format(system=urllib.parse.quote(system), name=urllib.parse.quote(name))
        try:
            with opener(url, timeout=10) as resp:
                data = resp.read()
        except urllib.error.HTTPError:
            return False
        except Exception:                                   # noqa: BLE001
            offline = True
            return False
        if not data:
            return False
        try:
            ART_FOLDER.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(dest)
        except OSError:
            return False
        return True

    for system in systems:                                  # 1. the exact name, no index needed
        if download(system, ps1_title_key(title)):
            return dest
    for system in systems:                                  # 2. the closest name the server lists
        names = libretro_names(system, opener)
        match = best_art_match(title, names) if names else None
        if match and download(system, match):
            return dest
    if not offline:
        got = _igdb_cover(key, title)                       # last chance: IGDB, when the person has given their keys
        if got is not None:
            return got
        _remember_missing(key)
    return None


def _igdb_cover(key, title):
    try:
        from toolbox_app import emu_extras
        return emu_extras.fetch_igdb_cover(key, title)
    except Exception:                                       # noqa: BLE001 - a cover is never worth an error
        return None


# ------------------------------------------------------------ PlayStation 1 (DuckStation) cover art
PS1_EMULATOR_WORDS = ("duckstation", "psx", "ps1", "playstation", "epsxe", "pcsx")
PS1_ART_URL = "https://raw.githubusercontent.com/xlenore/psx-covers/main/covers/default/{serial}.jpg"
PS2_ART_URL = "https://raw.githubusercontent.com/xlenore/ps2-covers/main/covers/default/{serial}.jpg"
PS1_TITLE_ART_URL = "https://thumbnails.libretro.com/Sony%20-%20PlayStation/Named_Boxarts/{title}.png"
MISSING_ART_FILE = ART_FOLDER / "_missing.json"
MISSING_RETRY_S = 7 * 24 * 3600
_SERIAL_RE = re.compile(r"([A-Z]{4})[-_ ]?(\d{3})\.?(\d{2})(?!\d)")
_NAME_SERIAL_RE = re.compile(r"(?<![A-Za-z])([A-Z]{4})[-_ ]?(\d{3})[._]?(\d{2})(?!\d)")
_BOOT_RE = re.compile(r"^\s*BOOT2?\s*=\s*cdrom\d*:\\?\.?\\?([^;\s]+)", re.IGNORECASE | re.MULTILINE)


def is_ps1_emulator(eid, emulator):
    """True when this emulator is a PlayStation 1 one (by its name or id)."""
    return emulator_console(eid, emulator) == "ps1"


def _format_serial(prefix, a, b):
    return f"{prefix.upper()}-{a}{b}"


def serial_from_name(name):
    """A PS1 serial written in a file name, e.g. "Crash Bandicoot [SCUS-94900].chd" or "SLUS_005.94"."""
    m = _NAME_SERIAL_RE.search(str(name))
    return _format_serial(*m.groups()) if m else None


def _iso_layout(f):
    """(sector size, offset of the data inside a sector) for a disc image, or None if it isn't an ISO9660 disc."""
    for size, off in ((2048, 0), (2352, 16), (2352, 24)):
        try:
            f.seek(16 * size + off)
            head = f.read(6)
        except OSError:
            return None
        if head[1:6] == b"CD001":
            return size, off
    return None


def _read_extent(f, layout, lba, length):
    size, off = layout
    out = bytearray()
    while len(out) < length:
        f.seek(lba * size + off)
        chunk = f.read(min(2048, length - len(out)))
        if not chunk:
            break
        out += chunk
        lba += 1
    return bytes(out)


def disc_serial(image):
    """The game serial ("SLUS-00594") of a PS1 disc image (.bin/.iso/.img, 2048 or raw 2352-byte sectors), read
    from the SYSTEM.CNF file on the disc. None when it isn't a readable PS1 disc."""
    try:
        with open(image, "rb") as f:
            layout = _iso_layout(f)
            if layout is None:
                return None
            pvd = _read_extent(f, layout, 16, 2048)
            root_lba = int.from_bytes(pvd[158:162], "little")
            root_len = int.from_bytes(pvd[166:170], "little")
            if not 0 < root_len <= 1 << 20:
                return None
            data = _read_extent(f, layout, root_lba, root_len)
            pos, files = 0, {}
            while pos < len(data):
                rec = data[pos]
                if rec == 0:                       # records never straddle a sector: skip the padding
                    pos = (pos // 2048 + 1) * 2048
                    continue
                name = data[pos + 33:pos + 33 + data[pos + 32]].decode("ascii", "ignore").split(";")[0].upper()
                files[name] = (int.from_bytes(data[pos + 2:pos + 6], "little"),
                               int.from_bytes(data[pos + 10:pos + 14], "little"))
                pos += rec
            if "SYSTEM.CNF" in files:
                lba, length = files["SYSTEM.CNF"]
                text = _read_extent(f, layout, lba, min(length, 4096)).decode("ascii", "ignore")
                m = _BOOT_RE.search(text)
                if m:
                    mm = _SERIAL_RE.search(m.group(1).upper())
                    if mm:
                        return _format_serial(*mm.groups())
                return None
            for name in files:                     # no SYSTEM.CNF: the boot program's own file name is the serial
                mm = _SERIAL_RE.fullmatch(name)
                if mm:
                    return _format_serial(*mm.groups())
    except (OSError, IndexError, ValueError):
        return None
    return None


def _first_listed_file(path):
    """The first disc file a .cue / .m3u mentions (relative to it), or None."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    base = Path(path).parent
    if Path(path).suffix.lower() == ".cue":
        names = re.findall(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))', text, re.IGNORECASE | re.MULTILINE)
        names = [a or b for a, b in names]
    else:
        names = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    for n in names:
        cand = base / n.replace("\\", "/")
        if cand.is_file():
            return cand
    return None


def ps1_serial(path, _depth=0):
    """Best guess at a PS1 game's serial: from the disc itself when its files can be read (.cue/.bin/.iso/.img,
    first disc of an .m3u), else from the serial written in the file name. None if neither works."""
    path = Path(path)
    ext = path.suffix.lower()
    found = None
    if ext in (".cue", ".m3u", ".m3u8") and _depth < 3:
        inner = _first_listed_file(path)
        if inner is not None:
            found = ps1_serial(inner, _depth + 1)
    elif ext in (".bin", ".iso", ".img"):
        found = disc_serial(path)
    return found or serial_from_name(path.name) or serial_from_name(path.parent.name)


def ps1_title_key(title):
    """File-name-safe version of a game title, the way the libretro thumbnail names write it."""
    return re.sub(r'[&*/:`<>?\\|"]', "_", str(title)).strip()


def ps1_art_key(path, title, console="ps1"):
    """(cache key, serial or None) for a PlayStation 1 / 2 game's cover: the serial when known, else its title."""
    serial = ps1_serial(path)
    if serial:
        return serial, serial
    return f"{console}_" + re.sub(r"[^A-Za-z0-9._()\- ]", "_", ps1_title_key(title))[:80], None


def pcsx2_data_dirs(exe):
    """Folders where PCSX2 keeps its data: next to the program when it is portable, else Documents."""
    dirs = []
    try:
        folder = Path(exe).parent
        if (folder / "portable.ini").is_file() or (folder / "portable.txt").is_file() or (folder / "inis").is_dir():
            dirs.append(folder)
    except (OSError, TypeError, ValueError):
        pass
    dirs.append(Path.home() / "Documents" / "PCSX2")
    dirs.append(Path.home() / "AppData" / "Local" / "PCSX2")
    return dirs


def local_cover(console, exe, serial, title):
    """A cover already in the emulator's own 'covers' folder (DuckStation / PCSX2), or None."""
    if console == "ps2":
        names = [n for n in (serial, title) if n]
        for d in pcsx2_data_dirs(exe):
            for n in names:
                for ext in (".jpg", ".png", ".jpeg"):
                    cand = d / "covers" / f"{n}{ext}"
                    try:
                        if cand.is_file():
                            return cand
                    except OSError:
                        continue
        return None
    return duckstation_cover(exe, serial, title)


def duckstation_data_dirs(exe):
    """Folders where DuckStation keeps its data: next to the program when it is portable, else Documents."""
    dirs = []
    try:
        folder = Path(exe).parent
        if (folder / "portable.txt").is_file() or (folder / "settings.ini").is_file():
            dirs.append(folder)
    except (OSError, TypeError, ValueError):
        pass
    dirs.append(Path.home() / "Documents" / "DuckStation")
    dirs.append(Path.home() / "AppData" / "Local" / "DuckStation")
    return dirs


def duckstation_cover(exe, serial, title):
    """A cover image already in DuckStation's own 'covers' folder (named by serial or by title), or None."""
    names = [n for n in (serial, title) if n]
    for d in duckstation_data_dirs(exe):
        for n in names:
            for ext in (".jpg", ".png", ".jpeg"):
                cand = d / "covers" / f"{n}{ext}"
                try:
                    if cand.is_file():
                        return cand
                except OSError:
                    continue
    return None


def _load_missing():
    try:
        return json.loads(MISSING_ART_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _remember_missing(key):
    import time
    data = _load_missing()
    data[key] = time.time()
    try:
        ART_FOLDER.mkdir(parents=True, exist_ok=True)
        MISSING_ART_FILE.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def fetch_ps1_cover(key, serial, title, opener=None, console="ps1"):
    """Downloads a PS1 game's cover (by serial from the psx-covers collection, else by title from the libretro
    thumbnails) and caches it. Never raises. A game neither source knows is remembered for a week so the
    Toolbox doesn't ask again every time; being offline is not remembered as 'missing'."""
    import time
    import urllib.error
    import urllib.parse
    import urllib.request
    dest = cached_art_path(key)
    if dest.is_file():
        return dest
    stamp = _load_missing().get(key)
    if stamp and time.time() - stamp < MISSING_RETRY_S:
        return None
    opener = opener or urllib.request.urlopen
    urls = []
    if serial:
        urls.append((PS2_ART_URL if console == "ps2" else PS1_ART_URL).format(serial=serial))
    if title:
        system = "Sony%20-%20PlayStation%202" if console == "ps2" else "Sony%20-%20PlayStation"
        urls.append(f"https://thumbnails.libretro.com/{system}/Named_Boxarts/"
                    + urllib.parse.quote(ps1_title_key(title)) + ".png")
    offline = False
    for url in urls:
        try:
            with opener(url, timeout=8) as resp:
                data = resp.read()
            if data:
                ART_FOLDER.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(".tmp")
                tmp.write_bytes(data)
                tmp.replace(dest)
                return dest
        except urllib.error.HTTPError:
            continue                        # that source doesn't have it
        except Exception:                   # noqa: BLE001 - no internet / timeout: try again another day
            offline = True
    if not offline and title and console != "ps1":      # not under that exact name: the closest name the server lists
        got = fetch_console_cover(console_art_key(console, title), [console], title, opener)
        if got is not None:
            try:
                ART_FOLDER.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(got.read_bytes())
                return dest
            except OSError:
                return got
    if not offline:
        got = _igdb_cover(key, title)
        if got is not None:
            return got
        _remember_missing(key)
    return None
