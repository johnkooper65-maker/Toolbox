import sys
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import sfx34, arcade_audio
fails = []
def check(n, c):
    if not c: fails.append(n)
# pretend to be Windows; the first two ways fail, the third works
sys.platform = "win32"
calls = []
def bad(w): calls.append("mem"); raise OSError("no")
def bad2(w): calls.append("file"); raise OSError("no")
def ok(w): calls.append("ps")
sfx34.METHODS.update({"mem": bad, "file": bad2, "ps": ok})
w = arcade_audio.get("menu_pick")
check("wav", w and w[:4] == b"RIFF")
check("falls through", sfx34.play(w) is True and calls == ["mem", "file", "ps"])
calls.clear()
check("remembers", sfx34.play(w) and calls == ["ps"])
sfx34.METHODS["mem"] = lambda w: calls.append("mem")
calls.clear(); sfx34._GOOD[0] = None
check("first way used when it works", sfx34.play(w) and calls == ["mem"])
# all fail
sfx34.METHODS.update({"mem": bad, "file": bad2, "ps": bad}); sfx34._GOOD[0] = None
check("all fail -> False, no crash", sfx34.play(w) is False)
# repair writes files
import tempfile, os
d = tempfile.mkdtemp(); sfx34.sound_dir = lambda: d
sfx34.METHODS["file"] = lambda w: None
ok_, text = arcade_audio.repair()
check("repair ok", ok_ and "Sound fixed" in text)
check("files written", len(os.listdir(os.path.join(d, "arcade"))) >= 30)
sys.platform = "linux"
check("off windows: no play", sfx34.play(w) is False)
check("off windows: repair says so", arcade_audio.repair()[0] is False)
print("FAILS:", fails)
