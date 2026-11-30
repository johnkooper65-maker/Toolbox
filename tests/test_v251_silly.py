import os, sys, tempfile, wave, urllib.error, hashlib
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import silly_engine as se
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
# user agent
check("descriptive user agent", se.USER_AGENT.startswith("ToolboxApp/") and "http" in se.USER_AGENT)
# commons urls
u = se.commons_urls("Example.jpg")
check("hashed upload url", u[0] == "https://upload.wikimedia.org/wikipedia/commons/a/a9/Example.jpg" and "Special:FilePath/Example.jpg" in u[1], u)
u = se.commons_urls("A b (c).webm")
check("spaces become underscores, brackets kept", "A_b_(c).webm" in u[0] and "A_b_(c).webm" in u[1], u)
# candidates
check("fire candidates are dicts with credit and addresses", len(se.FIRE_VIDEOS) >= 3 and all(set(("file", "url", "urls", "credit")) <= set(v) and len(v["urls"]) == 2 for v in se.FIRE_VIDEOS))
check("sound candidates", len(se.FIRE_SOUNDS) >= 2 and all(v["credit"] and v["urls"] for v in se.FIRE_SOUNDS))
# reasons
check("reason 404", "404" in se._why(urllib.error.HTTPError("u", 404, "nf", {}, None)))
check("reason offline", "internet" in se._why(urllib.error.URLError(OSError("x"))))
check("reason timeout", "long" in se._why(TimeoutError("timed out")))
# pressed keys
class U:
    def __init__(s, down): s.down = down
    def GetAsyncKeyState(s, vk): return 0x8001 if vk in s.down else 0x0001
check("pressed keys: only held keys, no mouse buttons", se.pressed_keys(U({65, 13, 1, 2})) == {65, 13, 1}.__and__({65, 13}) or se.pressed_keys(U({65, 13, 1, 2})) == {65, 13})
check("nothing held", se.pressed_keys(U(set())) == set())
check("non-windows gives empty set", sys.platform == "win32" or se.pressed_keys() == set())
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
