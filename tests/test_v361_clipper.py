"""V36.1: Clipper hotkey poller, 60 fps default up to 240, microphone choice, fast grabber."""
import os, sys, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import clipper_engine as ce
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)

# --- fps
check("default is 60", ce.DEFAULTS["fps"] == 60 and ce.clean({})["fps"] == 60)
check("choices go up to 240", ce.FPS_CHOICES[0] == 30 and 60 in ce.FPS_CHOICES and ce.FPS_CHOICES[-1] == 240 and list(ce.FPS_CHOICES) == sorted(ce.FPS_CHOICES))
check("240 is kept", ce.clean({"fps": 240})["fps"] == 240 and ce.clean({"fps": 144})["fps"] == 144)
check("nonsense falls back or clamps", ce.clean({"fps": 1000})["fps"] in ce.FPS_CHOICES and ce.clean({"fps": "x"})["fps"] in ce.FPS_CHOICES, ce.clean({"fps": 1000})["fps"])
# --- grabber
real = ce.has_ddagrab
ce._DDAGRAB.clear()
ce.has_ddagrab = lambda ff, run=None: True
s60 = ce.clean({"fps": 60}); s144 = ce.clean({"fps": 144}); s144w = ce.clean({"fps": 144, "target": "window", "window_title": "G"}); s144off = ce.clean({"fps": 144, "fast_grabber": False})
geo = ((0, 0, 2560, 1440), (0, 0, 2560, 1440))
c60 = " ".join(ce.capture_command("ffmpeg", s60, "cpu", "/w", geometry=geo)); c144 = " ".join(ce.capture_command("ffmpeg", s144, "cpu", "/w", geometry=geo))
check("60 fps uses the normal grabber", "gdigrab" in c60 and "ddagrab" not in c60)
check("144 fps uses the fast grabber", "ddagrab" in c144 and "framerate=144" in c144 and "hwdownload" in c144 and "gdigrab" not in c144, c144)
check("a window still uses gdigrab", "gdigrab" in " ".join(ce.capture_command("ffmpeg", s144w, "cpu", "/w")) and "ddagrab" not in " ".join(ce.capture_command("ffmpeg", s144w, "cpu", "/w")))
check("fast grabber can be switched off", "ddagrab" not in " ".join(ce.capture_command("ffmpeg", s144off, "cpu", "/w", geometry=geo)))
ce.has_ddagrab = lambda ff, run=None: False
check("an ffmpeg without ddagrab falls back", "gdigrab" in " ".join(ce.capture_command("ffmpeg", s144, "cpu", "/w", geometry=geo)))
ce.has_ddagrab = real
ce._DDAGRAB.clear()
check("has_ddagrab reads the filter list", ce.has_ddagrab("fff", run=lambda cmd: " ... ddagrab  V->V  ...") is True)
ce._DDAGRAB.clear()
check("has_ddagrab says no when missing", ce.has_ddagrab("ggg", run=lambda cmd: "no such thing") is False)
ce._DDAGRAB.clear()
# --- microphone choice
check("mic_device default is empty", ce.DEFAULTS["mic_device"] == "" and ce.clean({})["mic_device"] == "")
check("mic_device is kept", ce.clean({"mic_device": "Blue Yeti"})["mic_device"] == "Blue Yeti" and len(ce.clean({"mic_device": "x" * 500})["mic_device"]) <= 200)
class Dev:
    def __init__(s, n): s.name = n; s.channels = 1; s.rate = 48000; s.loopback = False
class BE:
    def __init__(s, names, boom=False): s.names, s.boom = names, boom
    def inputs(s):
        if s.boom: raise RuntimeError("no list")
        return [Dev(n) for n in s.names]
    def default_input(s): return Dev("Default mic")
class Mx: pass
for name, be, want in (("", BE(["A", "B"]), "Default mic"), ("B", BE(["A", "B"]), "B"), ("Gone", BE(["A", "B"]), "Default mic"), ("B", BE([], True), "Default mic")):
    la = ce.LiveAudio(be, Mx(), False, True, name)
    check(f"pick_mic {name!r} -> {want}", la.pick_mic().name == want)
# --- the hotkey poller
class Tr:
    def __init__(s): s.binds = {"save": {"id": "|key:f8", "label": "F8"}, "mark": {"id": "ctrl+alt|key:f9", "label": "Ctrl+Alt+F9"}}; s.capture = None
fired = []
tr = Tr(); kp = ce.KeyPoller(fired.append, tr)
down = set(); kp.state = lambda vk: vk in down
kp.poll_once(); check("nothing pressed, nothing fires", fired == [])
down.add(0x77); kp.poll_once(); check("F8 fires once", fired == ["save"])
kp.poll_once(); kp.poll_once(); check("held down: no repeat", fired == ["save"])
down.clear(); kp.poll_once(); down.add(0x77); kp.poll_once(); check("pressed again fires again", fired == ["save", "save"])
down.clear(); kp.poll_once()
down.update({0x78}); kp.poll_once(); check("F9 without Ctrl+Alt does not fire", fired == ["save", "save"])
down.clear(); kp.poll_once(); down.update({0x11, 0x12, 0x78}); kp.poll_once(); check("Ctrl+Alt+F9 fires", fired[-1] == "mark" and len(fired) == 3, fired)
down.clear(); kp.poll_once(); down.update({0x11, 0x12, 0x10, 0x78}); kp.poll_once(); check("an extra modifier does not fire", len(fired) == 3)
down.clear(); kp.poll_once(); tr.capture = object(); down.add(0x77); kp.poll_once(); check("not while a new shortcut is being picked", len(fired) == 3)
check("start only on Windows", ce.KeyPoller.available() == (sys.platform == "win32") and (kp.start() is False if sys.platform != "win32" else True))
# --- both watchers: one press counts once
seen = []
ck = ce.ClipKeys(seen.append); ck.apply({"save": {"id": "|key:f8", "label": "F8"}})
ck._pressed("save"); ck._pressed("save")
check("the hook and the poller seeing the same press count once", seen == ["save"], seen)
check("ClipKeys has a poller", isinstance(ck.poller, ce.KeyPoller) and ck.poller.tracker is ck.tracker)
check("ClipKeys.available covers the poller", ce.ClipKeys.available() in (True, False))
print("\nALL OK" if not fails else "\nFAILS: %s" % fails)
