"""V31: click a time to jump there (video / audio viewer + MP3 player)."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import timejump as tj
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
P = tj.parse_time
check("m:ss", P("1:23") == 83 and P("0:05") == 5 and P("10:00") == 600)
check("h:mm:ss", P("1:02:03") == 3723)
check("plain seconds", P("90") == 90 and P("7.5") == 7.5 and P("7,5") == 7.5)
check("1h2m3s", P("1h2m3s") == 3723 and P("2m") == 120 and P("45s") == 45 and P("1h") == 3600)
check("junk is not a time", all(P(x) is None for x in ("", "abc", "1:2:3:4", "1::2", ":", "h", "-5", "1:xx", None)), [P(x) for x in ("", "abc", "1:2:3:4")])
# the viewer's play bar has the clickable times
import tkinter as tk
from toolbox_app import viewer
src = open(viewer.__file__).read()
check("viewer: both times are buttons named jump", src.count('"jump"))') == 2 and 'name == "jump"' in src)
asked = []
tj.ask = lambda parent, cur, dur: (asked.append((cur, dur)), 42.0)[1]
class V(viewer.Viewer if hasattr(viewer, "Viewer") else object): pass
seen = []
fake = type("F", (), {"root": None, "position": lambda s: 5.0, "duration": lambda s: 100.0, "seek": lambda s, t: seen.append(t)})()
viewer_cls = next(c for c in vars(viewer).values() if isinstance(c, type) and hasattr(c, "jump_to_time"))
viewer_cls.jump_to_time(fake)
check("jump_to_time asks and seeks", asked == [(5.0, 100.0)] and seen == [42.0], (asked, seen))
tj.ask = lambda *a: None; seen.clear(); viewer_cls.jump_to_time(fake)
check("cancel does not seek", not seen)
print("FAILS:", fails); sys.exit(1 if fails else 0)
