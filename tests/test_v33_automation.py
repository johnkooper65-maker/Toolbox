import os, sys, tempfile, time, json, threading
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from PIL import Image
from toolbox_app import automation as au, workflow_engine as we, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)

D = Path(tempfile.mkdtemp())
SRC, DST = D / "in", D / "out"
SRC.mkdir(); DST.mkdir()

# ---- registry
for t in ("manual", "at_time", "every", "new_file", "usb", "program_start", "program_close", "hotkey", "discord_message", "steam_playing", "tool_done"):
    check("trigger exists: " + t, t in au.TRIGGERS)
for a in ("wf:move", "wf:copy", "wf:convert", "wf:compress", "wf:upscale", "wf:zip", "wf:scan", "gather", "notify", "play_sound", "soundboard",
          "run_macro", "run_workflow", "run_task", "run_rule", "open_file"):
    check("action exists: " + a, a in au.ACTIONS)
check("start blocks are not actions", not any(a in au.ACTIONS for a in ("wf:start", "wf:pick", "wf:watch", "wf:at_time", "wf:notify")))
check("tool actions are labelled by tool", au.ACTIONS["wf:convert"]["name"].startswith("Converter") and au.ACTIONS["wf:convert"]["tool"] == "Converter")

# ---- hotkeys
check("parse hotkey", au.parse_hotkey("Ctrl + Alt + H") == "ctrl+alt+h" and au.parse_hotkey("f9") == "f9" and au.parse_hotkey("Control+shift+F12") == "ctrl+shift+f12")
check("bad hotkeys", all(au.parse_hotkey(x) is None for x in ("", "h", "ctrl", "ctrl+a+b", "ctrl+ctrl+a", "ctrl+f25", "ctrl+??")))
check("to pynput", au.to_pynput("ctrl+alt+h") == "<ctrl>+<alt>+h" and au.to_pynput("win+f9") == "<cmd>+<f9>")

# ---- expand
ev = {"type": "usb", "files": [str(SRC / "a.txt"), str(SRC / "b.txt")], "vars": {"drive": "E:\\", "label": "STICK"}}
check("expand known and unknown", au.expand("{drive} {label} {count} {name} {n}", ev) == "E:\\ STICK 2 {name} {n}", au.expand("{drive} {label} {count} {name} {n}", ev))
check("expand names", au.expand("{names}", ev) == "a.txt, b.txt")

# ---- rules: clean / problems / store
r = au.new_rule("Test", "new_file", ["wf:move"])
check("new rule is off and complete", r["enabled"] is False and r["trigger"]["params"]["pattern"] == "*" and r["actions"][0]["params"]["dest"] == "")
check("problems: empty folder and dest", len(au.problems(r)) == 2, au.problems(r))
r["trigger"]["params"]["folder"] = str(SRC); r["actions"][0]["params"]["dest"] = str(DST)
check("no problems when filled", au.problems(r) == [], au.problems(r))
check("problems: no actions", any("at least one" in x for x in au.problems(au.new_rule("x", "manual"))))
bad = au.clean_rule({"id": "z", "name": "  ", "trigger": {"type": "nope", "params": {"a": 1}}, "actions": [{"type": "ghost", "params": {"q": "w"}}, "junk", {}]})
check("unknown trigger/action kept, flagged", len(au.problems(bad)) == 2 and bad["name"] == "New rule" and bad["actions"][0]["type"] == "ghost", au.problems(bad))
check("too many actions cut", len(au.clean_rule({"actions": [{"type": "notify"}] * 40})["actions"]) == au.MAX_ACTIONS)
check("choice param falls back", au.clean_rule({"trigger": {"type": "at_time", "params": {"days": "Whenever"}}})["trigger"]["params"]["days"] == "Every day")
check("clean_rule rejects non-dict", au.clean_rule("x") is None)
check("save/load", au.save_rule(r) and [x["id"] for x in au.load_rules()] == [r["id"]])
r2 = dict(r, name="Edited"); au.save_rule(r2)
check("save replaces same id", len(au.load_rules()) == 1 and au.load_rules()[0]["name"] == "Edited")
check("unique name", au.unique_name("Edited", ["edited"]) == "Edited 2")
au.delete_rule(r["id"])
check("delete", au.load_rules() == [])
au.store_path().write_text("{broken", encoding="utf-8")
check("broken store = empty", au.load_rules() == [])
au.store_path().write_text(json.dumps({"rules": [{"id": "same", "actions": []}, {"id": "same"}, 5]}), encoding="utf-8")
check("duplicate ids / junk dropped", len(au.load_rules()) == 1)
au.store_path().unlink()

# ---- executing: files travel through the chain, dry run changes nothing
(SRC / "a.txt").write_text("A"); (SRC / "b.txt").write_text("B")
rule = au.clean_rule({"name": "Move", "trigger": {"type": "new_file", "params": {"folder": str(SRC)}},
                      "actions": [{"type": "wf:move", "params": {"dest": str(DST)}}, {"type": "notify", "params": {"title": "Moved", "text": "{count} files: {names}"}}]})
ev = {"type": "new_file", "files": [str(SRC / "a.txt"), str(SRC / "b.txt")], "vars": {}}
told = []
pv = au.preview(rule, ev, hooks={"notify": lambda t, b: told.append((t, b))})
check("dry run: ok, nothing moved, nothing notified", pv["ok"] and (SRC / "a.txt").exists() and not list(DST.iterdir()) and not told, pv)
check("dry run says would", any("would" in l for l in pv["lines"]) and any("Moved - 2 files: a.txt, b.txt" in l for l in pv["lines"]), pv["lines"])
res = au.execute(rule, ev, hooks={"notify": lambda t, b: told.append((t, b))})
check("real run moves and notifies", res["ok"] and (DST / "a.txt").exists() and not (SRC / "a.txt").exists() and told == [("Moved", "2 files: a.txt, b.txt")], (res, told))
check("run counts changes", res["changes"] >= 3, res["changes"])

# a failing action stops the chain
rule_bad = au.clean_rule({"name": "Bad", "trigger": {"type": "manual", "params": {}},
                          "actions": [{"type": "play_sound", "params": {"file": str(D / "missing.wav")}}, {"type": "notify", "params": {"title": "never"}}]})
told.clear()
res = au.execute(rule_bad, {"type": "manual", "files": [], "vars": {}}, hooks={"notify": lambda t, b: told.append(t)})
check("failing action stops the chain", not res["ok"] and not told and "not there" in res["problem"], res)
res = au.execute(au.new_rule("empty", "manual"), {"type": "manual", "files": [], "vars": {}})
check("rule with problems does not run", not res["ok"] and res["changes"] == 0)

# cancel
cancel = threading.Event(); cancel.set()
res = au.execute(rule, ev, cancel=cancel)
check("stop button", res.get("stopped") and not res["ok"])

# gather
for n in ("x1.jpg", "x2.jpg", "y.txt"): (D / "drive").mkdir(exist_ok=True); (D / "drive" / n).write_text("1")
g = au.clean_rule({"name": "G", "trigger": {"type": "usb", "params": {}}, "actions": [{"type": "gather", "params": {"folder": "{drive}", "pattern": "*.jpg"}},
                                                                                       {"type": "wf:copy", "params": {"dest": str(D / "copied")}}]})
res = au.execute(g, {"type": "usb", "files": [], "vars": {"drive": str(D / "drive")}})
check("gather {drive} then copy", res["ok"] and sorted(os.listdir(D / "copied")) == ["x1.jpg", "x2.jpg"], res)
pv = au.preview(g)
check("preview of a usb rule without the drive does not crash", pv["ok"] and any("not there now" in l for l in pv["lines"]), pv)
res = au.execute(g, {"type": "usb", "files": [], "vars": {"drive": str(D / "gone")}})
check("gather missing folder (real run) is a problem", not res["ok"])

# filters keep going on the 'match' port
f = au.clean_rule({"name": "F", "trigger": {"type": "manual", "params": {}}, "actions": [
    {"type": "gather", "params": {"folder": str(D / "drive")}}, {"type": "wf:f_ext", "params": {"exts": "jpg"}}, {"type": "wf:copy", "params": {"dest": str(D / "jpgs")}}]})
au.execute(f, {"type": "manual", "files": [], "vars": {}})
check("filter action passes matches", sorted(os.listdir(D / "jpgs")) == ["x1.jpg", "x2.jpg"])

# play sound / beep backends
played = []
au.play_file = lambda p: played.append(p); au.beep = lambda: played.append("beep")
wav = D / "s.wav"; wav.write_bytes(b"RIFF")
for params, want in (({"file": str(wav)}, str(wav)), ({"file": ""}, "beep")):
    au.execute(au.clean_rule({"name": "S", "trigger": {"type": "manual"}, "actions": [{"type": "play_sound", "params": params}]}), {"type": "manual", "files": [], "vars": {}})
check("play sound and beep", played == [str(wav), "beep"], played)
played.clear()
au.preview(au.clean_rule({"name": "S", "trigger": {"type": "manual"}, "actions": [{"type": "play_sound", "params": {"file": str(wav)}}]}))
check("dry run does not play", not played)

# soundboard
from toolbox_app import soundboard_engine as se
lib = se.Library(); lib.folder.mkdir(parents=True, exist_ok=True)
(lib.folder / "air.wav").write_bytes(b"RIFF"); lib.items.append({"id": "i1", "name": "Airhorn", "file": "air.wav", "fav": False, "added": 0, "seconds": 1, "source": "t"})
try: lib.save()
except Exception as e: print("save:", e)
played.clear()
res = au.execute(au.clean_rule({"name": "SB", "trigger": {"type": "manual"}, "actions": [{"type": "soundboard", "params": {"name": "airhorn"}}]}), {"type": "manual", "files": [], "vars": {}})
check("soundboard by name", res["ok"] and played == [str(lib.folder / "air.wav")], (res, played))
res = au.execute(au.clean_rule({"name": "SB", "trigger": {"type": "manual"}, "actions": [{"type": "soundboard", "params": {"name": "nothing"}}]}), {"type": "manual", "files": [], "vars": {}})
check("soundboard unknown name", not res["ok"] and "no sound named" in res["problem"])

# macros
cfg = core.load_config(); cfg["macros"] = {"items": [{"name": "Hello", "steps": [{"t": "wait", "ms": 10}]}]}; core.save_config(cfg)
ran = []
au.run_macro = lambda name, cancel: ran.append(name) or "done"
res = au.execute(au.clean_rule({"name": "M", "trigger": {"type": "manual"}, "actions": [{"type": "run_macro", "params": {"name": "hello"}}]}), {"type": "manual", "files": [], "vars": {}})
check("run macro by name", res["ok"] and ran == ["hello"], (res, ran))
res = au.execute(au.clean_rule({"name": "M", "trigger": {"type": "manual"}, "actions": [{"type": "run_macro", "params": {"name": "zzz"}}]}), {"type": "manual", "files": [], "vars": {}})
check("unknown macro", not res["ok"] and "no macro named" in res["problem"])
ran.clear(); au.preview(au.clean_rule({"name": "M", "trigger": {"type": "manual"}, "actions": [{"type": "run_macro", "params": {"name": "hello"}}]}))
check("dry run does not run macro", not ran)
check("macro_names", au.macro_names() == ["Hello"])

# workflows
wf = we.new_workflow("Tidy"); n = we.new_node("watch"); n["params"]["folder"] = str(D / "drive"); wf["nodes"].append(n)
m = we.new_node("copy"); m["params"]["dest"] = str(D / "wfout"); wf["nodes"].append(m); we.add_edge(wf, n["id"], "out", m["id"])
we.save_all(we.load_all() + [wf])
res = au.execute(au.clean_rule({"name": "W", "trigger": {"type": "new_file", "params": {"folder": str(SRC)}}, "actions": [{"type": "run_workflow", "params": {"name": "tidy"}}]}),
                 {"type": "new_file", "files": [str(DST / "a.txt")], "vars": {}})
check("run workflow with the files", res["ok"] and (D / "wfout" / "a.txt").exists(), res)
res = au.execute(au.clean_rule({"name": "W", "trigger": {"type": "manual"}, "actions": [{"type": "run_workflow", "params": {"name": "nope"}}]}), {"type": "manual", "files": [], "vars": {}})
check("unknown workflow", not res["ok"])

# scheduler task
class FakeSched:
    ran = []
    def list(self): return [{"name": "Backup", "path": "\\Toolbox\\Backup", "enabled": True}]
    def run_now(self, p): FakeSched.ran.append(p)
au.scheduler_factory = FakeSched
res = au.execute(au.clean_rule({"name": "T", "trigger": {"type": "manual"}, "actions": [{"type": "run_task", "params": {"name": "backup"}}]}), {"type": "manual", "files": [], "vars": {}})
check("run scheduled task", res["ok"] and FakeSched.ran == ["\\Toolbox\\Backup"], res)
res = au.execute(au.clean_rule({"name": "T", "trigger": {"type": "manual"}, "actions": [{"type": "run_task", "params": {"name": "zzz"}}]}), {"type": "manual", "files": [], "vars": {}})
check("unknown task", not res["ok"])

# rule calling rule, recursion limit
inner = au.new_rule("Inner", "manual", ["notify"]); inner["actions"][0]["params"]["title"] = "inner ran"
loop = au.new_rule("Loop", "manual", ["run_rule"]); loop["actions"][0]["params"]["name"] = "Loop"
outer = au.new_rule("Outer", "manual", ["run_rule"]); outer["actions"][0]["params"]["name"] = "Inner"
au.save_rules([inner, loop, outer])
told.clear()
res = au.execute(outer, {"type": "manual", "files": [], "vars": {}}, hooks={"notify": lambda t, b: told.append(t)})
check("run another rule", res["ok"] and told == ["inner ran"], res)
res = au.execute(loop, {"type": "manual", "files": [], "vars": {}})
check("rule calling itself stops", not res["ok"] and any("too deeply" in l for l in res["lines"]), res["lines"][-4:])

# ---- triggers
now = 1_700_000_000.0
lt = time.localtime(now); hm = f"{lt.tm_hour:02d}:{lt.tm_min:02d}"
st = {}
check("at_time: already past at start = not run", au.t_at_time(st, {"time": hm, "days": "Every day"}, now) == [])
st = {}
before = now - 3600
check("at_time first look before the time", au.t_at_time(st, {"time": hm, "days": "Every day"}, before) == [])
e = au.t_at_time(st, {"time": hm, "days": "Every day"}, now)
check("at_time fires once", len(e) == 1 and au.t_at_time(st, {"time": hm, "days": "Every day"}, now + 10) == [])
check("at_time bad time", au.t_at_time({}, {"time": "99:99"}, now) == [])
st = {}
au.t_every(st, {"minutes": 5}, now)
check("every: not yet / then yes", au.t_every(st, {"minutes": 5}, now + 200) == [] and len(au.t_every(st, {"minutes": 5}, now + 301)) == 1)

w = {}
(SRC / "n1.png").write_text("x")
check("new_file: first look is silent", au.t_new_file(w, {"folder": str(SRC), "pattern": "*.png"}, now) == [])
(SRC / "n2.png").write_text("data"); (SRC / "n3.txt").write_text("data")
check("new_file: growing file waits", au.t_new_file(w, {"folder": str(SRC), "pattern": "*.png"}, now) == [])
e = au.t_new_file(w, {"folder": str(SRC), "pattern": "*.png"}, now)
check("new_file: finished file arrives, pattern respected", len(e) == 1 and e[0]["files"] == [str(SRC / "n2.png")], e)
check("new_file: no folder", au.t_new_file({}, {"folder": ""}, now) == [])

drives = {"C:\\": ("OS", False)}
au.drives_now = lambda: drives
st = {}
check("usb: first look silent", au.t_usb(st, {}, now) == [])
drives = {"C:\\": ("OS", False), "E:\\": ("STICK", True), "F:\\": ("Disk", False)}
e = au.t_usb(st, {"kind": "Any new drive"}, now)
check("usb: two new drives", [x["vars"]["drive"] for x in e] == ["E:\\", "F:\\"] and e[0]["vars"]["label"] == "STICK", e)
st = {}; drives = {"C:\\": ("OS", False)}; au.t_usb(st, {}, now); drives = {"C:\\": ("OS", False), "E:\\": ("STICK", True), "F:\\": ("Disk", False)}
e = au.t_usb(st, {"kind": "Only removable (USB sticks, SD cards)"}, now)
check("usb: only removable", [x["vars"]["drive"] for x in e] == ["E:\\"])
st = {}; drives = {"C:\\": ("OS", False)}; au.t_usb(st, {}, now); drives = {"C:\\": ("OS", False), "E:\\": ("Stick", True)}
check("usb: label filter", au.t_usb(dict(st), {"label": "other"}, now) == [] and len(au.t_usb(st, {"label": "stick"}, now)) == 1)
st = {}; drives = {"E:\\": ("S", True)}; au.t_usb(st, {}, now); drives = {}; au.t_usb(st, {}, now); drives = {"E:\\": ("S", True)}
check("usb: plugged again = new again", len(au.t_usb(st, {}, now)) == 1)

procs = {"explorer.exe"}
au.processes_now = lambda: procs
ts, tc = au._prog_trigger("start"), au._prog_trigger("close")
s1, s2 = {}, {}
check("program: first look silent", ts(s1, {"program": "notepad"}, now) == [] and tc(s2, {"program": "notepad"}, now) == [])
procs = {"explorer.exe", "notepad.exe"}
e = ts(s1, {"program": "notepad"}, now)
check("program start", len(e) == 1 and e[0]["vars"]["program"] == "notepad" and ts(s1, {"program": "notepad"}, now) == [])
check("program close not yet", tc(s2, {"program": "notepad"}, now) == [])
procs = {"explorer.exe"}
check("program close", len(tc(s2, {"program": "notepad"}, now)) == 1 and tc(s2, {"program": "notepad"}, now) == [])
check("program name empty", ts({}, {"program": ""}, now) == [])

# discord / steam
core.save_config(dict(core.load_config(), discord_token="TOK", steam_web_key="KEY"))
calls = []
msgs = [[{"id": "5", "content": "old", "author": {"username": "ann"}}]]
def fake_http(url, headers=None, timeout=20):
    calls.append((url, headers)); return msgs[0]
au.http_json = fake_http
st = {}
check("discord: first look silent", au.t_discord(st, {"channel": "123"}, now) == [] and calls[0][1]["Authorization"] == "Bot TOK")
check("discord: polls only every 30 s", au.t_discord(st, {"channel": "123"}, now + 5) == [] and len(calls) == 1)
msgs[0] = [{"id": "7", "content": "Hello THERE", "author": {"username": "bob"}}, {"id": "6", "content": "second", "author": {"username": "ann"}}]
e = au.t_discord(st, {"channel": "123"}, now + 40)
check("discord: new messages in order", [x["vars"]["message"] for x in e] == ["second", "Hello THERE"] and "after=5" in calls[-1][0], e)
msgs[0] = [{"id": "8", "content": "ping me", "author": {"username": "bob"}}, {"id": "9", "content": "other", "author": {"username": "bob"}}]
e = au.t_discord(st, {"channel": "123", "contains": "PING"}, now + 80)
check("discord: contains filter", [x["vars"]["message"] for x in e] == ["ping me"])
msgs[0] = []
check("discord: nothing new", au.t_discord(st, {"channel": "123"}, now + 120) == [])
check("discord: bad channel", au.t_discord({}, {"channel": "abc"}, now) == [])
core.save_config(dict(core.load_config(), discord_token=""))
st = {}
check("discord: no token tells", au.t_discord(st, {"channel": "123"}, now) == [] and "bot token" in st["problem"])
core.save_config(dict(core.load_config(), discord_token="TOK"))

player = {"gameextrainfo": "", "personaname": "Joe"}
au.http_json = lambda url, headers=None, timeout=20: {"response": {"players": [dict(player)]}}
st = {}; sid = "7" * 17
check("steam: first look silent", au.t_steam(st, {"steam_id": sid}, now) == [])
player["gameextrainfo"] = "Half-Life"
e = au.t_steam(st, {"steam_id": sid}, now + 40)
check("steam: game started", len(e) == 1 and e[0]["vars"] == {"game": "Half-Life", "person": "Joe"}, e)
check("steam: same game silent", au.t_steam(st, {"steam_id": sid}, now + 80) == [])
player["gameextrainfo"] = "Portal"
check("steam: other game filtered", au.t_steam(st, {"steam_id": sid, "game": "half"}, now + 120) == [])
check("steam: bad id", au.t_steam({}, {"steam_id": "12"}, now) == [])

# raising http errors don't crash the hub (below)
def boom(url, headers=None, timeout=20): raise RuntimeError("Could not reach the site.")

# push matching
tr = {"type": "hotkey", "params": {"keys": "Ctrl+Alt+H"}}
check("push hotkey match", au.push_match(tr, {"type": "hotkey", "vars": {"keys": "ctrl+alt+h"}}) and not au.push_match(tr, {"type": "hotkey", "vars": {"keys": "f9"}}))
td = {"type": "tool_done", "params": {"tool": "convert", "only_ok": True}}
check("push tool_done", au.push_match(td, {"type": "tool_done", "vars": {"tool": "Converter", "status": "done"}}) and not au.push_match(td, {"type": "tool_done", "vars": {"tool": "Compressor", "status": "done"}})
      and not au.push_match(td, {"type": "tool_done", "vars": {"tool": "Converter", "status": "error"}}))
check("push any tool", au.push_match({"type": "tool_done", "params": {"tool": "", "only_ok": False}}, {"type": "tool_done", "vars": {"tool": "x", "status": "error"}}))

# ---- the hub
class FakeKeys:
    combos = None
    def set(self, c, cb): FakeKeys.combos = set(c); FakeKeys.cb = cb
    def stop(self): pass
au.save_rules([])
hub = au.Hub(root=None, hotkeys=FakeKeys())
(D / "watch").mkdir(); (D / "dest").mkdir()
rules = [au.clean_rule({"id": "r1", "name": "Mover", "enabled": True, "trigger": {"type": "new_file", "params": {"folder": str(D / "watch")}},
                        "actions": [{"type": "wf:move", "params": {"dest": str(D / "dest")}}]}),
         au.clean_rule({"id": "r2", "name": "Key", "enabled": True, "trigger": {"type": "hotkey", "params": {"keys": "ctrl+alt+h"}},
                        "actions": [{"type": "notify", "params": {"title": "Pressed", "text": "x"}}]}),
         au.clean_rule({"id": "r3", "name": "Off", "enabled": False, "trigger": {"type": "new_file", "params": {"folder": str(D / "watch")}},
                        "actions": [{"type": "wf:move", "params": {"dest": str(D / "nope")}}]}),
         au.clean_rule({"id": "r4", "name": "Broken", "enabled": True, "trigger": {"type": "new_file", "params": {}}, "actions": []})]
au.save_rules(rules)
hub.hooks["notify"] = lambda t, b: told.append(t)
opened = []
hub.ui_hooks["open_tool"] = lambda e, p: opened.append((e, p))
heard = []
hub.listeners.append(heard.append)
check("hub reads rules", len(hub.rules()) == 4)
check("first check queues nothing", hub.check_now(now) == 0)
check("hotkeys synced (enabled only)", FakeKeys.combos == {"ctrl+alt+h"}, FakeKeys.combos)
(D / "watch" / "z.txt").write_text("zz")
hub.check_now(now + 3)
check("growing: nothing yet", hub.jobs.empty() and not hub.busy)
check("second look queues the run", hub.check_now(now + 6) == 1)
hub.wait_idle()
n = hub.drain()
check("file moved by the hub", (D / "dest" / "z.txt").exists() and not (D / "watch" / "z.txt").exists())
check("drain: activity entry, listener, rule 'last'", n == 1 and heard and heard[0]["rule"] == "Mover" and heard[0]["ok"] and au.load_log()[-1]["rule"] == "Mover"
      and next(r for r in au.load_rules() if r["id"] == "r1")["last"]["ok"] is True, (n, heard))
check("disabled / broken rules never ran", not (D / "nope").exists() and len(au.load_log()) == 1)
told.clear()
FakeKeys.cb("ctrl+alt+h")
hub.check_now(now + 9); hub.wait_idle(); hub.drain()
check("hotkey press runs the rule", told == ["Pressed"] and au.load_log()[-1]["rule"] == "Key" and au.load_log()[-1]["trigger"] == "hotkey", (told, au.load_log()[-1]))
told.clear()
hub.emit({"type": "hotkey", "files": [], "vars": {"keys": "f9"}})
hub.check_now(now + 12); hub.wait_idle(); hub.drain()
check("other hotkey ignored", told == [])
hub.paused = True
FakeKeys.cb("ctrl+alt+h"); hub.check_now(now + 15); hub.wait_idle(); hub.drain()
check("paused: nothing runs and hotkeys released", told == [] and FakeKeys.combos == set())
hub.paused = False; hub.check_now(now + 18)
check("resumed: hotkeys back", FakeKeys.combos == {"ctrl+alt+h"})

# a run that crashes inside an action is logged, hub goes on
register_ok = au.register_action("boom", "Boom", "Test", "x", lambda ctx, items, p, event: 1 / 0)
brk = au.new_rule("Crash", "manual", ["boom", "notify"]); brk["enabled"] = True
au.save_rules(au.load_rules() + [brk]); hub.reload()
told.clear()
hub.run_now(hub.rule(brk["id"])); hub.wait_idle(); hub.drain()
last = au.load_log()[-1]
check("crashing action logged, not raised", last["rule"] == "Crash" and not last["ok"] and "division" in last["problem"] and not told, last)
au.unregister_action("boom")
check("unregister", "boom" not in au.ACTIONS)

# a trigger that raises (site down) is reported once
au.http_json = boom
dr = au.clean_rule({"id": "r9", "name": "Chat", "enabled": True, "trigger": {"type": "discord_message", "params": {"channel": "55"}}, "actions": [{"type": "notify", "params": {}}]})
au.save_rules(au.load_rules() + [dr]); hub.reload()
size = len(au.load_log())
hub.check_now(now + 100); hub.check_now(now + 140); hub.drain()
msgs_ = [e for e in au.load_log()[size:] if e["rule"] == "Chat"]
check("trigger error reported once, hub alive", len(msgs_) == 1 and msgs_[0]["noted"] and "Could not reach" in msgs_[0]["problem"], msgs_)

# tool_done emit
au.set_hub(hub); hub.running = True
tdr = au.clean_rule({"id": "r10", "name": "Done", "enabled": True, "trigger": {"type": "tool_done", "params": {"tool": "Converter"}},
                     "actions": [{"type": "wf:copy", "params": {"dest": str(D / "fin")}}]})
au.save_rules([tdr]); hub.reload()
res_file = D / "result.mp3"; res_file.write_text("r")
au.emit_tool_done("Converter", "song", "done", str(res_file))
hub.check_now(now + 200); hub.wait_idle(); hub.drain()
check("tool finished -> rule runs with the result file", (D / "fin" / "result.mp3").exists())
au.emit_tool_done("Compressor", "x", "done", str(res_file)); au.emit_tool_done("Converter", "x", "error", "")
before = len(au.load_log()); hub.check_now(now + 210); hub.wait_idle(); hub.drain()
check("other tool / failed job ignored", len(au.load_log()) == before)
hub.running = False; au.emit_tool_done("Converter", "x", "done", str(res_file))
check("emit does nothing when the hub is not running", hub.pushed.empty())
au.set_hub(None); au.emit_tool_done("Converter", "x", "done", "")

# log
for i in range(au.LOG_KEEP + 20): au.add_log({"when": i, "rule": "r", "ok": True, "lines": []})
check("log capped", len(au.load_log()) == au.LOG_KEEP)
au.clear_log()
check("log cleared", au.load_log() == [])

# preview of each trigger sample
for tid, spec in au.TRIGGERS.items():
    r_ = au.new_rule("p", tid, ["notify"])
    check("sample event: " + tid, au.sample_event(r_)["type"] == tid)
pn = au.new_rule("N", "new_file", ["wf:copy"]); pn["trigger"]["params"]["folder"] = str(D / "dest"); pn["actions"][0]["params"]["dest"] = str(D / "x")
pv = au.preview(pn)
check("preview new_file uses real files", pv["ok"] and any("z.txt" in l for l in pv["lines"]), pv["lines"])
(D / "empty").mkdir(); pn["trigger"]["params"]["folder"] = str(D / "empty")
check("preview new_file with no files says so", any("no file in that folder" in l for l in au.preview(pn)["lines"]))

hub.hooks["open_tool"]("converter", "x.png"); hub.drain()
check("open_tool hook goes to the main thread on drain", opened == [("converter", "x.png")])

# stop / hotkey backend without pynput
hb = au.HotkeyBackend(); hb.set({"ctrl+alt+h"}, lambda c: None); hb.stop()
check("hotkey backend never raises", True)

print("\nALL OK" if not fails else "\nFAILED: %s" % fails)
sys.exit(1 if fails else 0)
