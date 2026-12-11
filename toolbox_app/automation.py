"""The Automation Hub engine (no windows): one trigger/action system that Workflow, the Event Scheduler and Macros share.

A rule says WHEN something happens (a trigger) and WHAT to do then (a chain of actions):

    rule = {"id", "name", "enabled", "trigger": {"type", "params"}, "actions": [{"type", "params"}], "last": {...}}

Triggers (when): at a time of day, every few minutes, a new file in a folder, a USB stick / drive plugged in, a program
starting or closing, a hotkey, a Discord message, someone starting a Steam game, a Toolbox tool finishing a job, or only
when pressed by hand. Actions (what): the Workflow blocks (move, copy, rename, convert, compress, upscale, zip, scan ...),
and the hub's own: add the files of a folder, play a sound, play a Soundboard sound, show a notification, run a macro,
run a workflow, run an Event Scheduler task, run another rule. Files travel from one action to the next, like in Workflow.
Tools can add actions with register_action(); every action honours the dry run (nothing is changed, the log says what
would happen).

Everything that touches the PC (processes, drives, hotkeys, sound, the network) is a replaceable function in this file, so
the engine can be tested anywhere. The window is tools/automation.py; the background runner is Hub (started by the launcher).
Rules live in DATA_DIR/automation.json, the activity log in DATA_DIR/automation_log.json."""
import fnmatch
import json
import os
import queue
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import uuid
from pathlib import Path

from toolbox_app import core
from toolbox_app import workflow_engine as we

MAX_RULES = 100
MAX_ACTIONS = 12
LOG_KEEP = 300
LINES_KEEP = 40
TICK_MS = 3000
NET_POLL_SECONDS = 30
USER_AGENT = "ToolboxApp (https://github.com/johnkooper65-maker/Toolbox; automation)"
LOCK = threading.RLock()

TRIGGERS = {}
TRIGGER_ORDER = []
ACTIONS = {}
ACTION_ORDER = []

_p = we._p


# ================================================================== registering triggers and actions
def trigger(tid, name, desc, params=(), push=False, needs=(), sample=None):
    """Register a trigger. poll triggers: fn(state, params, now) -> [event dicts] (called every few seconds); `push` triggers are
    fed by emit(). `sample(params)` -> an example event for the dry run."""
    def deco(fn):
        TRIGGERS[tid] = {"id": tid, "name": name, "desc": desc, "params": list(params), "push": push, "needs": list(needs),
                         "fn": fn, "sample": sample}
        if tid not in TRIGGER_ORDER:
            TRIGGER_ORDER.append(tid)
        return fn
    return deco


def register_action(aid, name, cat, desc, fn, params=(), needs=(), tool=""):
    """Add an action (also for tools and plugins). fn(ctx, items, params, event) -> list of files (or None = the same files).
    ctx is a workflow_engine.Ctx: use ctx.done("...") for a change (it says 'would' in a dry run), ctx.dry, ctx.log, ctx.check()."""
    ACTIONS[aid] = {"id": aid, "name": name, "cat": cat, "desc": desc, "params": list(params), "needs": list(needs), "fn": fn, "tool": tool}
    if aid not in ACTION_ORDER:
        ACTION_ORDER.append(aid)
    return ACTIONS[aid]


def unregister_action(aid):
    ACTIONS.pop(aid, None)
    if aid in ACTION_ORDER:
        ACTION_ORDER.remove(aid)


def action(aid, name, cat, desc, params=(), needs=(), tool=""):
    def deco(fn):
        register_action(aid, name, cat, desc, fn, params, needs, tool)
        return fn
    return deco


# ================================================================== the PC (replaceable in tests)
def default_processes():
    """The lower-case names of the running programs."""
    try:
        import psutil
        return {str(p.info.get("name") or "").lower() for p in psutil.process_iter(["name"]) if p.info.get("name")}
    except Exception:                                           # noqa: BLE001 - no psutil: ask the system
        pass
    names = set()
    if sys.platform == "win32":
        import subprocess
        try:
            out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=15,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            for line in out.splitlines():
                m = re.match(r'^"([^"]+)"', line)
                if m:
                    names.add(m.group(1).lower())
        except Exception:                                       # noqa: BLE001
            pass
        return names
    try:
        for pid in os.listdir("/proc"):
            if pid.isdigit():
                try:
                    names.add(Path(f"/proc/{pid}/comm").read_text().strip().lower())
                except OSError:
                    continue
    except OSError:
        pass
    return names


def default_drives():
    """{root: (label, removable)} of the drives that are connected now."""
    out = {}
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        mask = k.GetLogicalDrives()
        for i in range(26):
            if not mask & (1 << i):
                continue
            root = f"{chr(65 + i)}:\\"
            kind = k.GetDriveTypeW(root)
            if kind not in (2, 3, 5):                           # removable, fixed (USB hard disks say "fixed"), CD
                continue
            label = ctypes.create_unicode_buffer(261)
            try:
                k.GetVolumeInformationW(root, label, 260, None, None, None, None, 0)
            except Exception:                                   # noqa: BLE001
                pass
            out[root] = (label.value, kind == 2)
        return out
    try:
        for line in Path("/proc/mounts").read_text().splitlines():
            parts = line.split()
            if len(parts) > 1:
                mp = parts[1].replace("\\040", " ")
                if mp.startswith(("/media/", "/run/media/", "/mnt/")):
                    out[mp] = (os.path.basename(mp), True)
    except OSError:
        pass
    return out


def http_json(url, headers=None, timeout=20):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read(4 * 1024 * 1024).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"The site answered with an error ({e.code}).") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RuntimeError("Could not reach the site.") from e


def default_play_file(path):
    """Play a sound file. wav = in the program; other kinds open in the default player."""
    if sys.platform == "win32":
        if str(path).lower().endswith(".wav"):
            import winsound
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_NODEFAULT)
        else:
            os.startfile(str(path))                             # noqa: S606 - the person's own sound file
        return
    import shutil
    import subprocess
    for player in ("paplay", "aplay", "afplay", "play"):
        exe = shutil.which(player)
        if exe:
            subprocess.run([exe, str(path)], timeout=120, check=False)
            return
    raise RuntimeError("No sound player was found on this computer.")


def default_beep():
    if sys.platform == "win32":
        import winsound
        winsound.MessageBeep()
    else:
        sys.stdout.write("\a")


class HotkeyBackend:
    """Global hotkeys through pynput. set(combos, callback): the callback gets the combo text when one is pressed."""
    def __init__(self):
        self.listener = None
        self.combos = ()
        self.problem = ""

    def set(self, combos, callback):
        combos = tuple(sorted(combos))
        if combos == self.combos and (self.listener is not None or not combos):
            return
        self.stop()
        self.combos = combos
        self.problem = ""
        if not combos:
            return
        try:
            from pynput import keyboard
            table = {to_pynput(c): (lambda c=c: callback(c)) for c in combos}
            self.listener = keyboard.GlobalHotKeys(table)
            self.listener.daemon = True
            self.listener.start()
        except Exception as e:                                  # noqa: BLE001 - no pynput, or the OS does not allow it
            self.listener = None
            self.problem = "Hotkeys need the pynput package and a desktop that allows them." if isinstance(e, ImportError) else f"Hotkeys do not work here: {e}"

    def stop(self):
        if self.listener is not None:
            try:
                self.listener.stop()
            except Exception:                                   # noqa: BLE001
                pass
        self.listener = None


processes_now = default_processes
drives_now = default_drives
play_file = default_play_file
beep = default_beep


# ================================================================== small helpers
MODS = ("ctrl", "alt", "shift", "win")


def parse_hotkey(text):
    """'Ctrl + Alt + H' -> 'ctrl+alt+h' (None when it is not a usable hotkey: needs one key, and a modifier unless it is F1-F24)."""
    parts = [x.strip().lower() for x in re.split(r"[+\s]+", str(text or "")) if x.strip()]
    parts = [{"control": "ctrl", "cmd": "win", "super": "win", "windows": "win", "option": "alt", "return": "enter", "esc": "esc"}.get(x, x) for x in parts]
    mods = [m for m in MODS if m in parts]
    keys = [x for x in parts if x not in MODS]
    if len(keys) != 1 or len(set(parts)) != len(parts):
        return None
    k = keys[0]
    if not (len(k) == 1 and k.isalnum() or re.fullmatch(r"f([1-9]|1\d|2[0-4])", k) or k in ("space", "enter", "esc", "tab", "home", "end", "insert", "delete", "pageup", "pagedown", "up", "down", "left", "right")):
        return None
    if not mods and not re.fullmatch(r"f([1-9]|1\d|2[0-4])", k):
        return None
    return "+".join(mods + [k])


def to_pynput(combo):
    out = []
    for part in combo.split("+"):
        if part == "win":
            part = "cmd"
        if len(part) == 1:
            out.append(part)
        else:
            out.append(f"<{part}>")
    return "+".join(out)


def clean_text(v, limit=500):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(v if v is not None else ""))[:limit]


def event_vars(event):
    now = time.localtime()
    files = [str(f) for f in (event.get("files") or [])]
    base = {"date": time.strftime("%Y-%m-%d", now), "time": time.strftime("%H-%M-%S", now), "year": time.strftime("%Y", now),
            "month": time.strftime("%m", now), "count": len(files), "first": files[0] if files else "",
            "names": ", ".join(os.path.basename(f) for f in files[:5]), "trigger": event.get("type", "")}
    base.update({k: v for k, v in (event.get("vars") or {}).items()})
    return base


def expand(text, event):
    """{drive} {program} {message} {game} {tool} {count} {date} ... in a text; a word that is not one of them stays as it is
    (so {name} {n} of a rename pattern still reach the action that knows them)."""
    data = event_vars(event)
    return re.sub(r"\{(\w+)\}", lambda m: str(data[m.group(1)]) if m.group(1) in data else m.group(0), str(text))


def expand_params(spec, params, event):
    out = {}
    for p in spec["params"]:
        v = params.get(p["key"], p["default"])
        out[p["key"]] = expand(v, event) if isinstance(v, str) and p["kind"] in ("text", "folder", "file") else v
    return out


def default_params(specs):
    return {p["key"]: (list(p["default"]) if isinstance(p["default"], list) else p["default"]) for p in specs}


def new_id():
    return "r" + uuid.uuid4().hex[:10]


# ================================================================== the triggers
DAYS = we.DAY_CHOICES


def _sample(**kw):
    return lambda params: dict(kw)


@trigger("manual", "Only when I press Run", "Never starts by itself: use Run now (or another rule's \"Run a rule\" action).",
         sample=lambda p: {"type": "manual", "files": [], "vars": {}})
def t_manual(state, params, now):
    return []


@trigger("at_time", "At a set time", "Every day, on weekdays or on one day of the week, at a time (while Toolbox is open).",
         params=[_p("time", "Time (24 hour clock)", "text", "08:00"), _p("days", "On", "choice", "Every day", DAYS)],
         needs=["time"], sample=lambda p: {"type": "at_time", "files": [], "vars": {"clock": str(p.get("time", ""))}})
def t_at_time(state, params, now):
    hm = we.parse_hhmm(params.get("time"))
    if hm is None:
        return []
    lt = time.localtime(now)
    today = time.strftime("%Y-%m-%d", lt)
    reached = (lt.tm_hour, lt.tm_min) >= hm
    if "fired" not in state:                                     # a time that passed before Toolbox looked is not run late
        state["fired"] = today if reached else ""
    if reached and state["fired"] != today and we.day_matches(params.get("days"), lt.tm_wday):
        state["fired"] = today
        return [{"type": "at_time", "files": [], "vars": {"clock": time.strftime("%H:%M", lt)}}]
    return []


@trigger("every", "Every few minutes", "Starts again and again (while Toolbox is open).",
         params=[_p("minutes", "Every (minutes)", "number", 30)], sample=lambda p: {"type": "every", "files": [], "vars": {}})
def t_every(state, params, now):
    mins = max(1.0, we.as_float(params.get("minutes"), 30))
    last = state.setdefault("last", now)
    if now - last >= mins * 60:
        state["last"] = now
        return [{"type": "every", "files": [], "vars": {}}]
    return []


def _watch_sample(params):
    folder = str(params.get("folder") or "")
    files = []
    try:
        pats = [x.strip().lower() for x in str(params.get("pattern") or "*").split(";") if x.strip()] or ["*"]
        names = [n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n)) and any(fnmatch.fnmatch(n.lower(), p) for p in pats)]
        files = [os.path.join(folder, n) for n in sorted(names, key=lambda n: -os.path.getmtime(os.path.join(folder, n)))[:3]]
    except OSError:
        pass
    return {"type": "new_file", "files": files, "vars": {"folder": folder}}


@trigger("new_file", "A new file in a folder", "Starts when a finished file lands in a folder. The new files go to the actions.",
         params=[_p("folder", "Folder", "folder"), _p("pattern", "Only names like", "text", "*", hint="* = anything, e.g. *.png;*.jpg")],
         needs=["folder"], sample=_watch_sample)
def t_new_file(state, params, now):
    folder, pattern = str(params.get("folder") or ""), str(params.get("pattern") or "*")
    if not folder:
        return []
    w = state.get("watch")
    if w is None or (w.folder, w.pattern) != (folder, pattern):
        w = state["watch"] = we.Watch(folder, pattern)
    ready = w.poll()
    return [{"type": "new_file", "files": ready, "vars": {"folder": folder}}] if ready else []


def _drive_kind_ok(params, removable):
    return removable or not str(params.get("kind") or "").startswith("Only removable")


@trigger("usb", "A drive is plugged in", "Starts when a USB stick, SD card or external disk appears. {drive} is its letter, {label} its name.",
         params=[_p("kind", "Which drives", "choice", "Any new drive", ["Any new drive", "Only removable (USB sticks, SD cards)"]),
                 _p("label", "Only a drive named", "text", "", hint="empty = any")],
         sample=lambda p: {"type": "usb", "files": [], "vars": {"drive": "E:\\", "label": "USB DRIVE"}})
def t_usb(state, params, now):
    cur = dict(drives_now())
    prev = state.get("drives")
    state["drives"] = set(cur)
    if prev is None:                                             # what is plugged in already is not "new"
        return []
    out = []
    want = str(params.get("label") or "").strip().lower()
    for root in sorted(set(cur) - prev):
        label, removable = cur[root]
        if _drive_kind_ok(params, removable) and (not want or want == str(label).lower()):
            out.append({"type": "usb", "files": [], "vars": {"drive": root, "label": label}})
    return out


def _prog_match(want, names):
    want = str(want or "").strip().lower()
    if not want:
        return False
    return want in names or (want + ".exe") in names


def _prog_trigger(kind):
    def fn(state, params, now):
        want = str(params.get("program") or "").strip().lower()
        if not want:
            return []
        names = {str(n).lower() for n in processes_now()}
        running = _prog_match(want, names)
        prev = state.get("running")
        state["running"] = running
        if prev is None:                                         # what is running already is not "starting"
            return []
        if kind == "start" and running and not prev or kind == "close" and prev and not running:
            return [{"type": "program_" + kind, "files": [], "vars": {"program": want}}]
        return []
    return fn


for _kind, _name, _desc in (("start", "A program starts", "Starts when a program begins running (type its name, e.g. notepad.exe)."),
                            ("close", "A program closes", "Starts when a program that was running stops (type its name, e.g. notepad.exe).")):
    trigger("program_" + _kind, _name, _desc, params=[_p("program", "Program name", "text", "", hint="e.g. steam.exe or notepad")],
            needs=["program"], sample=lambda p, k=_kind: {"type": "program_" + k, "files": [], "vars": {"program": str(p.get("program") or "program.exe")}})(_prog_trigger(_kind))


@trigger("hotkey", "A hotkey is pressed", "Works anywhere on the PC while Toolbox is open. Use a modifier (Ctrl, Alt, Shift, Win) and a key.",
         params=[_p("keys", "Keys", "text", "ctrl+alt+h", hint="e.g. ctrl+alt+h or f9")], push=True, needs=["keys"],
         sample=lambda p: {"type": "hotkey", "files": [], "vars": {"keys": str(p.get("keys") or "")}})
def t_hotkey(state, params, now):
    return []


def _net_due(state, now):
    if now < state.get("next", 0):
        return False
    state["next"] = now + NET_POLL_SECONDS
    return True


@trigger("discord_message", "A Discord message arrives", "Starts for each new message in a Discord channel your bot can read "
         "(bot token in Settings > Your data). {message} {author} {channel} are filled in.",
         params=[_p("channel", "Channel ID", "text", "", hint="right-click the channel in Discord (developer mode) > Copy ID"),
                 _p("contains", "Only messages with", "text", "", hint="empty = every message")],
         needs=["channel"], sample=lambda p: {"type": "discord_message", "files": [], "vars": {"message": "Example message", "author": "Someone",
                                                                                              "channel": str(p.get("channel") or "")}})
def t_discord(state, params, now):
    chan = str(params.get("channel") or "").strip()
    if not chan.isdigit() or not _net_due(state, now):
        return []
    token = str(core.load_config().get("discord_token", "") or "").strip()
    if not token:
        state["problem"] = "Add your Discord bot token in Settings > Your data first."
        return []
    state.pop("problem", None)
    last = state.get("last")
    url = f"https://discord.com/api/v10/channels/{chan}/messages?limit=10" + (f"&after={last}" if last else "")
    data = http_json(url, {"Authorization": "Bot " + token})
    msgs = [m for m in (data if isinstance(data, list) else []) if isinstance(m, dict) and str(m.get("id", "")).isdigit()]
    if not msgs:
        return []
    msgs.sort(key=lambda m: int(m["id"]))
    state["last"] = msgs[-1]["id"]
    if last is None:                                             # the first look only learns where the channel is
        return []
    want = str(params.get("contains") or "").strip().lower()
    return [{"type": "discord_message", "files": [], "vars": {"message": clean_text(m.get("content", ""), 400), "channel": chan,
                                                               "author": clean_text((m.get("author") or {}).get("username", ""), 60)}}
            for m in msgs[-5:] if not want or want in str(m.get("content", "")).lower()]


@trigger("steam_playing", "Someone starts a Steam game", "Starts when you (or a friend) begin playing a game on Steam "
         "(Steam Web API key in Settings > Your data; the profile must be public). {game} and {person} are filled in.",
         params=[_p("steam_id", "Steam ID (the long number)", "text", ""), _p("game", "Only a game named", "text", "", hint="empty = any game")],
         needs=["steam_id"], sample=lambda p: {"type": "steam_playing", "files": [], "vars": {"game": "Example Game", "person": "Someone"}})
def t_steam(state, params, now):
    sid = str(params.get("steam_id") or "").strip()
    if not re.fullmatch(r"\d{17}", sid) or not _net_due(state, now):
        return []
    key = str(core.load_config().get("steam_web_key", "") or "").strip()
    if not key:
        state["problem"] = "Add your Steam Web API key in Settings > Your data first."
        return []
    state.pop("problem", None)
    data = http_json("https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/?" + urllib.parse.urlencode({"key": key, "steamids": sid}))
    players = ((data or {}).get("response") or {}).get("players") or []
    if not players:
        return []
    game, person = clean_text(players[0].get("gameextrainfo", ""), 100), clean_text(players[0].get("personaname", ""), 60)
    prev = state.get("game")
    state["game"] = game
    want = str(params.get("game") or "").strip().lower()
    if prev is None or not game or game == prev or (want and want not in game.lower()):
        return []
    return [{"type": "steam_playing", "files": [], "vars": {"game": game, "person": person}}]


@trigger("tool_done", "A Toolbox tool finishes a job", "Starts when a download, conversion or other background job of a tool finishes. "
         "{tool} {job} {status} are filled in; the result file (if the job made one) goes to the actions.",
         params=[_p("tool", "Which tool", "text", "", hint="empty = any tool, e.g. Converter"),
                 _p("only_ok", "Only when it worked", "bool", True)], push=True,
         sample=lambda p: {"type": "tool_done", "files": [], "vars": {"tool": str(p.get("tool") or "Converter"), "job": "Example job", "status": "done"}})
def t_tool_done(state, params, now):
    return []


def push_match(rule_trigger, event):
    """Does a pushed event (hotkey / tool_done) belong to a rule's trigger?"""
    t, p = rule_trigger["type"], rule_trigger["params"]
    if t != event.get("type"):
        return False
    if t == "hotkey":
        return parse_hotkey(p.get("keys")) == event.get("vars", {}).get("keys")
    if t == "tool_done":
        want = str(p.get("tool") or "").strip().lower()
        if want and want not in str(event["vars"].get("tool", "")).lower():
            return False
        return not (p.get("only_ok", True) and event["vars"].get("status") != "done")
    return True


# ================================================================== the actions: Workflow blocks, shared
TOOL_BLOCKS = {"convert": "Converter", "compress": "Compressor", "upscale": "AI Upscaler", "sheet": "Video tools"}
SKIP_BLOCKS = {"notify"}                                          # the hub has its own (it knows the event's words)
BLOCK_PREFIX = "wf:"


def _norm(got, block):
    if isinstance(got, dict):
        return list(got.get(block["outs"][0], []))
    return list(got or [])


def _block_action(bid):
    block = we.BLOCKS[bid]

    def run(ctx, items, params, event):
        return _norm(block["fn"](ctx, items, params), block)
    return run


def register_block_actions():
    for bid in we.ORDER:
        b = we.BLOCKS[bid]
        if b["trigger"] or bid in SKIP_BLOCKS:
            continue
        tool = TOOL_BLOCKS.get(bid, "")
        register_action(BLOCK_PREFIX + bid, (tool + ": " if tool else "") + b["name"], tool or b["cat"], b["desc"],
                        _block_action(bid), params=b["params"], needs=b["needs"], tool=tool)


@action("gather", "Add the files of a folder", "Files", "Adds the files of a folder (or of a plugged-in drive: {drive}) to the files the next actions work on.",
        params=[_p("folder", "Folder", "folder", "{drive}"), _p("pattern", "Only names like", "text", "*", hint="* = anything, e.g. *.jpg"),
                _p("sub", "Include subfolders", "bool", False)], needs=["folder"])
def a_gather(ctx, items, p, event):
    ctx.check()
    if ctx.dry and not os.path.isdir(str(p.get("folder") or "")):
        ctx.log(f"({p.get('folder')} is not there now, so the preview cannot list it)")
        return list(items)
    found = we.b_folder(ctx, [], p)
    ctx.log(f"{len(found)} file{'s' if len(found) != 1 else ''} found in {p.get('folder')}")
    out, seen = list(items), set(items)
    for f in found:
        if f not in seen:
            out.append(f)
    return out


@action("notify", "Show a notification", "Actions", "A Windows notification. You can use {count} {names} {drive} {program} {game} {message} {tool} ...",
        params=[_p("title", "Title", "text", "Automation"), _p("text", "Text", "text", "{trigger} happened")])
def a_notify(ctx, items, p, event):
    title, text = clean_text(p.get("title") or "Automation", 120), clean_text(p.get("text") or "", 300)
    ctx.done(f"show notification: {title} - {text}")
    if not ctx.dry:
        fn = ctx.hooks.get("notify")
        if fn is None:
            from toolbox_app import notify as nt
            fn = lambda t, b: nt.send(t, b)                      # noqa: E731
        fn(title, text)
    return list(items)


@action("play_sound", "Play a sound", "Actions", "Plays a sound file (wav plays in the program; other kinds open in your player). "
        "Leave it empty for the system beep.", params=[_p("file", "Sound file", "file", "")])
def a_play_sound(ctx, items, p, event):
    path = str(p.get("file") or "").strip()
    if path and not os.path.isfile(path):
        raise ValueError("The sound file is not there: " + path)
    ctx.done(f"play {os.path.basename(path)}" if path else "play the system beep")
    if not ctx.dry:
        (play_file(path) if path else beep())
    return list(items)


def soundboard_file(name):
    """The file of a Soundboard sound by name (None when there is none)."""
    from toolbox_app import soundboard_engine as se
    lib = se.Library()
    want = str(name or "").strip().lower()
    it = next((i for i in lib.items if i["name"].lower() == want), None) or next((i for i in lib.items if want and want in i["name"].lower()), None)
    return (lib.folder / it["file"]) if it else None


@action("soundboard", "Soundboard: play a sound", "Soundboard", "Plays one of the sounds in your Soundboard library.",
        params=[_p("name", "Sound name", "text", "")], needs=["name"], tool="Soundboard")
def a_soundboard(ctx, items, p, event):
    path = soundboard_file(p.get("name"))
    if path is None or not Path(path).is_file():
        raise ValueError(f"The Soundboard has no sound named {p.get('name')}.")
    ctx.done(f"play the Soundboard sound {p.get('name')}")
    if not ctx.dry:
        play_file(str(path))
    return list(items)


def default_run_macro(name, cancel):
    cfg = core.load_config().get("macros")
    from toolbox_app import macros as mc
    items = [m for m in (mc.clean_macro(x) for x in ((cfg or {}).get("items") or [])) if m] if isinstance(cfg, dict) else []
    want = str(name or "").strip().lower()
    macro = next((m for m in items if m["name"].lower() == want), None)
    if macro is None:
        raise ValueError(f"There is no macro named {name}.")
    try:
        from toolbox_app.tools import autoinput as ai
        player = mc.Player(ai.keyboard.Controller(), ai.mouse.Controller(), ai.key_from_id,
                           {"left": ai.mouse.Button.left, "right": ai.mouse.Button.right, "middle": ai.mouse.Button.middle})
    except Exception as e:                                       # noqa: BLE001 - no pynput / the OS does not let us send input
        raise ValueError("Macros need the pynput package and a desktop that allows sending keys: " + str(e)) from e
    return player.run(macro["steps"], cancel)


run_macro = default_run_macro


def macro_names():
    cfg = core.load_config().get("macros")
    if not isinstance(cfg, dict):
        return []
    from toolbox_app import macros as mc
    return [m["name"] for m in (mc.clean_macro(x) for x in (cfg.get("items") or [])) if m]


@action("run_macro", "Macros: run a macro", "Macros", "Plays one of your macros (key presses, clicks, text) once.",
        params=[_p("name", "Macro name", "text", "")], needs=["name"], tool="Macros")
def a_run_macro(ctx, items, p, event):
    name = str(p.get("name") or "").strip()
    if name.lower() not in [n.lower() for n in macro_names()]:
        raise ValueError(f"There is no macro named {name}.")
    ctx.done(f"run the macro {name}")
    if not ctx.dry:
        out = run_macro(name, ctx.cancel)
        if out == "stopped" and ctx.cancel.is_set():
            raise we.Stop()
    return list(items)


def workflow_by_name(name):
    want = str(name or "").strip().lower()
    return next((w for w in we.load_all() if w["name"].lower() == want or w["id"] == name), None)


@action("run_workflow", "Workflow: run a workflow", "Workflow", "Runs one of your workflows. The files of this rule go to its \"New file in a folder\" start block (a workflow without one starts without them).",
        params=[_p("name", "Workflow name", "text", "")], needs=["name"], tool="Workflow")
def a_run_workflow(ctx, items, p, event):
    wf = workflow_by_name(p.get("name"))
    if wf is None:
        raise ValueError(f"There is no workflow named {p.get('name')}.")
    starts = [n for n in wf["nodes"] if we.BLOCKS.get(n["type"], {}).get("trigger")]
    watch = [n for n in starts if n["type"] == "watch"]
    ctx.log(f"workflow {wf['name']}:")
    if items and not watch:
        ctx.log("  (this workflow has no \"New file in a folder\" start block, so it starts without these files)")
    first = (watch or starts or [None])[0]
    res = we.run(wf, dry=ctx.dry, log=lambda t: ctx.log("  " + t), cancel=ctx.cancel, hooks=ctx.hooks,
                 start_node=first["id"] if first else None, start_items=list(items))
    if res.get("stopped"):
        raise we.Stop()
    if not res.get("ok"):
        raise ValueError(f"The workflow {wf['name']} had a problem.")
    ctx.changes += res.get("changes", 0)
    return list(items)


def default_scheduler():
    from toolbox_app import sched_engine
    return sched_engine.Scheduler()


scheduler_factory = default_scheduler


@action("run_task", "Event Scheduler: run a task", "Event Scheduler", "Starts one of the Windows scheduled tasks now (the ones the Event Scheduler lists).",
        params=[_p("name", "Task name", "text", "")], needs=["name"], tool="Event Scheduler")
def a_run_task(ctx, items, p, event):
    name = str(p.get("name") or "").strip()
    sch = scheduler_factory()
    task = next((t for t in sch.list() if t["name"].lower() == name.lower() or t["path"].lower() == name.lower()), None)
    if task is None:
        raise ValueError(f"The Event Scheduler has no task named {name}.")
    ctx.done(f"start the scheduled task {task['name']}")
    if not ctx.dry:
        sch.run_now(task["path"])
    return list(items)


@action("run_rule", "Run another rule", "Hub", "Runs another rule of the hub with the same files (at most 3 rules deep).",
        params=[_p("name", "Rule name", "text", "")], needs=["name"])
def a_run_rule(ctx, items, p, event):
    hub = ctx.state.get("hub")
    rules = hub.rules() if hub else load_rules()
    rule = next((r for r in rules if r["name"].lower() == str(p.get("name") or "").strip().lower()), None)
    if rule is None:
        raise ValueError(f"There is no rule named {p.get('name')}.")
    depth = int(ctx.state.get("depth", 0))
    if depth >= 3:
        raise ValueError("Rules call each other too deeply.")
    ctx.log(f"rule {rule['name']}:")
    res = execute(rule, dict(event, files=list(items)), dry=ctx.dry, cancel=ctx.cancel, hooks=ctx.hooks, depth=depth + 1, hub=hub,
                  log=lambda t: ctx.log("  " + t))
    if not res["ok"]:
        raise ValueError(f"The rule {rule['name']} had a problem.")
    ctx.changes += res["changes"]
    return list(items)


@action("open_file", "Open a file or program", "Actions", "Opens a file (or starts a program) the way double-clicking it does.",
        params=[_p("path", "File or program", "file", "")], needs=["path"])
def a_open_file(ctx, items, p, event):
    path = str(p.get("path") or "").strip()
    if not os.path.exists(path):
        raise ValueError("It is not there: " + path)
    ctx.done(f"open {path}")
    if not ctx.dry:
        if sys.platform == "win32":
            os.startfile(path)                                   # noqa: S606 - the person's own choice
        else:
            import subprocess
            subprocess.Popen(["xdg-open", path])
    return list(items)


register_block_actions()


# ================================================================== rules: clean, check, store
def trigger_spec(rule_or_t):
    t = rule_or_t["trigger"]["type"] if "trigger" in rule_or_t else rule_or_t["type"]
    return TRIGGERS.get(t)


def _clean_params(specs, raw):
    raw = raw if isinstance(raw, dict) else {}
    out = default_params(specs)
    for p in specs:
        if p["key"] not in raw:
            continue
        v, kind = raw[p["key"]], p["kind"]
        if kind == "bool":
            out[p["key"]] = bool(v)
        elif kind == "number":
            out[p["key"]] = v if isinstance(v, (int, float)) and not isinstance(v, bool) else clean_text(v, 20)
        elif kind == "files":
            out[p["key"]] = [clean_text(x, 500) for x in v[:200]] if isinstance(v, list) else []
        elif kind == "choice":
            out[p["key"]] = clean_text(v, 80) if (not p["options"] or str(v) in p["options"]) else p["default"]
        else:
            out[p["key"]] = clean_text(v, 500)
    extra = {k: v for k, v in raw.items() if k not in out and isinstance(k, str) and isinstance(v, (str, int, float, bool))}
    out.update({k: (clean_text(v, 500) if isinstance(v, str) else v) for k, v in extra.items()})          # (a parameter this version does not know is kept)
    return out


def clean_rule(raw):
    if not isinstance(raw, dict):
        return None
    t = raw.get("trigger") if isinstance(raw.get("trigger"), dict) else {}
    ttype = clean_text(t.get("type") or "manual", 40)
    tspec = TRIGGERS.get(ttype)
    acts = []
    for a in (raw.get("actions") if isinstance(raw.get("actions"), list) else [])[:MAX_ACTIONS]:
        if not isinstance(a, dict) or not a.get("type"):
            continue
        atype = clean_text(a["type"], 60)
        spec = ACTIONS.get(atype)
        acts.append({"type": atype, "params": _clean_params(spec["params"], a.get("params")) if spec else
                     {k: v for k, v in (a.get("params") or {}).items() if isinstance(v, (str, int, float, bool))}})
    last = raw.get("last") if isinstance(raw.get("last"), dict) else None
    return {"id": clean_text(raw.get("id") or new_id(), 40), "name": clean_text(raw.get("name") or "New rule", 60).strip() or "New rule",
            "enabled": bool(raw.get("enabled", True)),
            "trigger": {"type": ttype, "params": _clean_params(tspec["params"], t.get("params")) if tspec else
                        {k: v for k, v in (t.get("params") or {}).items() if isinstance(v, (str, int, float, bool))}},
            "actions": acts, "last": last, "created": float(raw.get("created") or time.time())}


def new_rule(name="New rule", ttype="manual", actions=()):
    spec = TRIGGERS[ttype]
    return clean_rule({"id": new_id(), "name": name, "enabled": False, "trigger": {"type": ttype, "params": default_params(spec["params"])},
                       "actions": [{"type": a, "params": default_params(ACTIONS[a]["params"])} if isinstance(a, str) else a for a in actions]})


def store_path():
    return core.DATA_DIR / "automation.json"


def log_path():
    return core.DATA_DIR / "automation_log.json"


def _read(path, key):
    with LOCK:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
    items = data.get(key) if isinstance(data, dict) else None
    return items if isinstance(items, list) else []


def _write(path, key, items):
    with LOCK:
        try:
            core.DATA_DIR.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({key: items}, indent=1), encoding="utf-8")
            os.replace(tmp, path)
            return True
        except OSError:
            return False


def load_rules():
    out, seen = [], set()
    for raw in _read(store_path(), "rules")[:MAX_RULES]:
        r = clean_rule(raw)
        if r and r["id"] not in seen:
            seen.add(r["id"])
            out.append(r)
    return out


def save_rules(rules):
    return _write(store_path(), "rules", [clean_rule(r) for r in rules][:MAX_RULES])


def save_rule(rule):
    with LOCK:
        rules = load_rules()
        r = clean_rule(rule)
        for i, old in enumerate(rules):
            if old["id"] == r["id"]:
                rules[i] = r
                break
        else:
            rules.append(r)
        return save_rules(rules)


def delete_rule(rid):
    with LOCK:
        return save_rules([r for r in load_rules() if r["id"] != rid])


def unique_name(name, taken):
    base, n, out = (name or "New rule")[:56], 2, name or "New rule"
    low = {t.lower() for t in taken}
    while out.lower() in low:
        out = f"{base} {n}"
        n += 1
    return out


def problems(rule):
    """[text] what stops a rule from working (empty = fine)."""
    out = []
    t = rule["trigger"]
    spec = TRIGGERS.get(t["type"])
    if spec is None:
        out.append(f"The trigger \"{t['type']}\" is not known to this version.")
    else:
        for key in spec["needs"]:
            if not str(t["params"].get(key) or "").strip():
                out.append(f"{spec['name']}: fill in \"{next((p['label'] for p in spec['params'] if p['key'] == key), key)}\".")
        if t["type"] == "at_time" and we.parse_hhmm(t["params"].get("time")) is None:
            out.append("At a set time: the time must look like 08:30.")
        if t["type"] == "hotkey" and t["params"].get("keys") and parse_hotkey(t["params"].get("keys")) is None:
            out.append("The hotkey is not usable: use for example ctrl+alt+h, or one of F1-F24.")
        if t["type"] == "discord_message" and str(t["params"].get("channel") or "").strip() and not str(t["params"]["channel"]).strip().isdigit():
            out.append("A Discord channel ID is a long number.")
        if t["type"] == "steam_playing" and str(t["params"].get("steam_id") or "").strip() and not re.fullmatch(r"\d{17}", str(t["params"]["steam_id"]).strip()):
            out.append("A Steam ID is a number with 17 digits.")
    if not rule["actions"]:
        out.append("Add at least one action.")
    for i, a in enumerate(rule["actions"], 1):
        s = ACTIONS.get(a["type"])
        if s is None:
            out.append(f"Action {i}: \"{a['type']}\" is not known to this version.")
            continue
        for key in s["needs"]:
            v = a["params"].get(key)
            if not (v if isinstance(v, (list, int, float)) and not isinstance(v, bool) else str(v or "").strip()):
                out.append(f"Action {i} ({s['name']}): fill in \"{next((p['label'] for p in s['params'] if p['key'] == key), key)}\".")
    return out


# ================================================================== the activity log
def load_log():
    return [e for e in _read(log_path(), "entries") if isinstance(e, dict)]


def add_log(entry):
    with LOCK:
        items = load_log()
        items.append(entry)
        return _write(log_path(), "entries", items[-LOG_KEEP:])


def clear_log():
    return _write(log_path(), "entries", [])


# ================================================================== running a rule
def execute(rule, event, dry=False, log=None, cancel=None, hooks=None, depth=0, hub=None):
    """Run the actions of a rule for an event. Returns {"ok", "changes", "lines", "problem"}. The files go from one action to the next;
    the chain stops at the first action that fails (so nothing is moved on after a failed conversion)."""
    lines = []

    def say(text):
        lines.append(str(text))
        if log:
            log(str(text))
    ctx = we.Ctx(dry=dry, log=say, cancel=cancel, hooks=hooks)
    ctx.state["depth"] = depth
    ctx.state["hub"] = hub
    items = [str(f) for f in (event.get("files") or [])]
    bad = problems(rule)
    if bad:
        for b in bad:
            say("Problem: " + b)
        return {"ok": False, "changes": 0, "lines": lines, "problem": bad[0]}
    ok, problem = True, ""
    try:
        for i, a in enumerate(rule["actions"], 1):
            ctx.check()
            spec = ACTIONS[a["type"]]
            say(f"{i}. {spec['name']} ({len(items)} file{'s' if len(items) != 1 else ''} in)")
            try:
                got = spec["fn"](ctx, items, expand_params(spec, a["params"], event), event)
            except we.Stop:
                raise
            except Exception as exc:                             # noqa: BLE001 - one broken action must not crash the app
                ok, problem = False, str(exc) or exc.__class__.__name__
                say("   Problem: " + problem + (" (the next actions were not run)" if i < len(rule["actions"]) else ""))
                break
            items = [str(x) for x in (got if got is not None else items)]
    except we.Stop:
        say("Stopped.")
        return {"ok": False, "changes": ctx.changes, "lines": lines, "problem": "Stopped.", "stopped": True}
    say(("Done" if ok else "Stopped by a problem") + f": {ctx.changes} change{'s' if ctx.changes != 1 else ''}.")
    return {"ok": ok, "changes": ctx.changes, "lines": lines, "problem": problem}


def sample_event(rule):
    """An example event of the rule's trigger (real files of the folder for 'a new file', so the preview names them)."""
    spec = TRIGGERS.get(rule["trigger"]["type"])
    if spec and spec["sample"]:
        try:
            return spec["sample"](rule["trigger"]["params"])
        except Exception:                                        # noqa: BLE001
            pass
    return {"type": rule["trigger"]["type"], "files": [], "vars": {}}


def preview(rule, event=None, hooks=None):
    """The dry run: what the rule would do for an event (an example one when none is given). Nothing is changed."""
    event = event or sample_event(rule)
    head = [f"Dry run for \"{rule['name']}\" (nothing is changed)."]
    if rule["trigger"]["type"] in ("new_file",) and not event.get("files"):
        head.append("There is no file in that folder to try it on, so the file actions have nothing to show. Put a file there and run it again.")
    res = execute(rule, event, dry=True, hooks=hooks)
    return {"ok": res["ok"], "lines": head + res["lines"], "changes": res["changes"]}


# ================================================================== the background runner
class Hub:
    """Looks at the triggers of the enabled rules every few seconds (while Toolbox is open) and runs the actions in a worker thread.
    `root` is a Tk widget for after() (None: the caller calls check_now() and drain() itself, like the tests)."""

    def __init__(self, root=None, tick_ms=TICK_MS, hooks=None, hotkeys=None):
        self.root = root
        self.tick_ms = tick_ms
        self.ui_hooks = hooks or {}                              # "open_tool" runs on the main thread (drain), "notify" may run anywhere
        self.ui_calls = queue.Queue()
        self.hooks = {"notify": self.ui_hooks.get("notify"),
                      "open_tool": lambda eid, path: self.ui_calls.put((eid, path))}
        if self.hooks["notify"] is None:
            del self.hooks["notify"]
        self.hotkeys = hotkeys if hotkeys is not None else HotkeyBackend()
        self.running = False
        self.state = {}                                          # rule id -> {trigger state}
        self.pushed = queue.Queue()
        self.jobs = queue.Queue()
        self.results = queue.Queue()
        self.listeners = []                                      # fn(entry) on the main thread
        self.busy = False
        self.paused = False
        self._timer = None
        self._lock = threading.RLock()
        self._rules = None
        self.cancel = threading.Event()

    # ---- rules (cached; the window calls reload() after it saved)
    def rules(self):
        with self._lock:
            if self._rules is None:
                self._rules = load_rules()
            return list(self._rules)

    def reload(self):
        with self._lock:
            self._rules = None
        return self.rules()

    def rule(self, rid):
        return next((r for r in self.rules() if r["id"] == rid), None)

    # ---- start / stop
    def start(self):
        if self.running:
            return
        self.running = True
        self._schedule()

    def stop(self):
        self.running = False
        self.cancel.set()
        try:
            if self._timer and self.root is not None:
                self.root.after_cancel(self._timer)
        except Exception:                                        # noqa: BLE001
            pass
        self._timer = None
        try:
            self.hotkeys.stop()
        except Exception:                                        # noqa: BLE001
            pass

    def _schedule(self):
        if self.root is None:
            return
        try:
            self._timer = self.root.after(self.tick_ms, self._tick)
        except Exception:                                        # noqa: BLE001
            self._timer = None

    def _tick(self):
        self._timer = None
        if not self.running:
            return
        try:
            self.check_now()
            self.drain()
        except Exception:                                        # noqa: BLE001 - a hiccup must never stop the hub
            core.log_error()
        self._schedule()

    # ---- push events (hotkeys, tool jobs)
    def emit(self, event):
        """Thread-safe: a pushed event {"type", "files", "vars"} (a hotkey, a tool that finished a job)."""
        self.pushed.put(event)

    def _hotkey_pressed(self, combo):
        self.emit({"type": "hotkey", "files": [], "vars": {"keys": combo}})

    def sync_hotkeys(self, rules):
        combos = {parse_hotkey(r["trigger"]["params"].get("keys")) for r in rules if r["enabled"] and r["trigger"]["type"] == "hotkey"}
        combos.discard(None)
        try:
            self.hotkeys.set(combos if not self.paused else (), self._hotkey_pressed)
        except Exception:                                        # noqa: BLE001
            core.log_error()

    # ---- looking for work
    def check_now(self, now=None):
        """Look at the triggers of every enabled rule; queue what has to run. Returns the number of runs queued."""
        now = time.time() if now is None else now
        rules = self.rules()
        live, queued = set(), 0
        self.sync_hotkeys(rules)
        if self.paused:
            while True:                                          # (nothing runs while the hub is paused; pushed events are dropped)
                try:
                    self.pushed.get_nowait()
                except queue.Empty:
                    return 0
        for r in rules:
            if not r["enabled"]:
                continue
            live.add(r["id"])
            spec = TRIGGERS.get(r["trigger"]["type"])
            if spec is None or spec["push"] or problems(r):
                continue
            st = self.state.setdefault(r["id"], {})
            try:
                events = spec["fn"](st, r["trigger"]["params"], now)
            except Exception as exc:                             # noqa: BLE001 - a site that is down must not stop the other rules
                msg = str(exc) or exc.__class__.__name__
                if st.get("last_error") != msg:
                    st["last_error"] = msg
                    self.results.put(self._entry(r, {"type": r["trigger"]["type"]}, {"ok": False, "changes": 0, "lines": ["Could not look: " + msg], "problem": msg}, skipped=True))
                continue
            st.pop("last_error", None)
            if st.get("problem") and not st.get("told"):
                st["told"] = True
                self.results.put(self._entry(r, {"type": r["trigger"]["type"]}, {"ok": False, "changes": 0, "lines": [st["problem"]], "problem": st["problem"]}, skipped=True))
            for ev in events:
                self.jobs.put((r, ev))
                queued += 1
        while True:
            try:
                ev = self.pushed.get_nowait()
            except queue.Empty:
                break
            for r in rules:
                if r["enabled"] and TRIGGERS.get(r["trigger"]["type"], {}).get("push") and not problems(r) and push_match(r["trigger"], ev):
                    self.jobs.put((r, ev))
                    queued += 1
        for rid in [k for k in self.state if k not in live]:
            del self.state[rid]
        if queued:
            self._work()
        return queued

    def run_now(self, rule, event=None):
        """Queue a run of a rule by hand (the Run now button)."""
        self.jobs.put((rule, event or dict(sample_event(rule), manual=True)))
        self._work()

    def _work(self):
        with self._lock:
            if self.busy:
                return
            self.busy = True
        threading.Thread(target=self._worker, daemon=True).start()

    def _entry(self, rule, event, res, skipped=False):
        return {"when": time.time(), "rule_id": rule["id"], "rule": rule["name"], "trigger": event.get("type", ""), "ok": bool(res["ok"]),
                "changes": res.get("changes", 0), "lines": res["lines"][-LINES_KEEP:], "problem": res.get("problem", ""), "noted": bool(skipped)}

    def _worker(self):
        try:
            while True:
                try:
                    rule, ev = self.jobs.get_nowait()
                except queue.Empty:
                    break
                if self.cancel.is_set():
                    break
                try:
                    res = execute(rule, ev, dry=False, hooks=self.hooks, cancel=self.cancel, hub=self)
                except Exception as exc:                         # noqa: BLE001
                    res = {"ok": False, "changes": 0, "lines": [f"Problem: {exc}"], "problem": str(exc)}
                self.results.put(self._entry(rule, ev, res))
        finally:
            with self._lock:
                self.busy = False

    def wait_idle(self, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            if not self.busy and self.jobs.empty():
                return True
            time.sleep(0.02)
        return False

    def drain(self):
        """Main thread: write the finished runs into the activity log and the rules, and tell whoever listens."""
        n = 0
        while True:
            try:
                eid, path = self.ui_calls.get_nowait()
            except queue.Empty:
                break
            try:
                fn = self.ui_hooks.get("open_tool")
                if fn:
                    fn(eid, path)
            except Exception:                                    # noqa: BLE001
                core.log_error()
        while True:
            try:
                entry = self.results.get_nowait()
            except queue.Empty:
                return n
            add_log(entry)
            n += 1
            if not entry.get("noted"):
                with LOCK:
                    rules = load_rules()
                    for r in rules:
                        if r["id"] == entry["rule_id"]:
                            r["last"] = {"when": entry["when"], "ok": entry["ok"], "text": entry["problem"] or f"{entry['changes']} change(s)"}
                    save_rules(rules)
                self.reload()
            for fn in list(self.listeners):
                try:
                    fn(entry)
                except Exception:                                # noqa: BLE001
                    core.log_error()


# ================================================================== the one Hub of the running Toolbox, and what tools call
def open_hub_with(widget, action_id, params=None, name=""):
    """Used by the "Run when..." buttons of other tools. False when there is no launcher to open the hub with."""
    host = getattr(widget.winfo_toplevel(), "toolbox_launcher", None)
    fn = getattr(host, "open_automation_with", None)
    return bool(fn and fn(action_id, params or {}, name))



HUB = None


def set_hub(hub):
    global HUB
    HUB = hub


def emit_tool_done(tool, job, status, result_path=""):
    """A tool finished a background job (called by the job queue). Does nothing when no hub is running."""
    hub = HUB
    if hub is None or not hub.running:
        return
    files = [result_path] if result_path and os.path.isfile(str(result_path)) else []
    hub.emit({"type": "tool_done", "files": files, "vars": {"tool": str(tool), "job": str(job), "status": str(status)}})
