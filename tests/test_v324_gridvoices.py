"""Character voices as tiles in the voice grid: the state (add, name, favourite, save, load, limits)."""
import os, sys
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import voice_engine as ve
fails = 0
def check(n, c, x=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else "  -> %r" % (x,)))
    fails += 0 if c else 1
s = ve.VoiceState()
base = len(s.tiles())
k = s.add_character("rvc", "C:/v/Mario.pth", "Mario")
check("a character voice gets a key of its own and a tile", k.startswith(ve.VoiceState.CHAR_PREFIX) and len(s.tiles()) == base + 1)
t = [x for x in s.tiles() if x["key"] == k][0]
check("the tile is marked as a character voice and shows its name", t["character"] and t["name"] == "Mario" and not t["fav"])
check("the same voice added again keeps its key", s.add_character("rvc", "C:/v/Mario.pth", "Other") == k and len(s.characters) == 1)
k2 = s.add_character("rvc", "C:/w/Mario.pth", "Mario")
check("another voice with the same name gets a different key", k2 and k2 != k and s.display_name(k2) == "Mario")
check("empty names, ids or services are refused", s.add_character("", "x", "n") == "" and s.add_character("rvc", "", "n") == "" and s.add_character("rvc", "x", "  ") == "")
check("it is not a preset: it can't be loaded as an effect chain", s.load_preset(k) is False and k not in s.all_presets())
s.set_fav(k2, True); s.rename(k, "Super Mario"); s.set_picture(k, "/tmp/p.png")
check("favourite, name and picture work for it", s.tiles()[0]["key"] == k2 and s.display_name(k) == "Super Mario" and s.meta[k]["picture"] == "/tmp/p.png")
check("renaming to the original name brings it back to normal", s.rename(k, "Mario") == k and s.display_name(k) == "Mario")
s.rename(k, "Super Mario")
r = ve.VoiceState(s.to_cfg())
check("it all survives saving and loading", r.characters == s.characters and r.tiles() == s.tiles() and r.meta == s.meta)
bad = s.to_cfg(); bad["characters"] = {"no prefix": {"provider": "rvc", "voice": "x", "name": "n"}, k: {"provider": 3, "voice": "x", "name": "n"}, ve.VoiceState.CHAR_PREFIX + "ok": {"provider": "rvc", "voice": "v", "name": "ok"}, "junk": 5}
r2 = ve.VoiceState(bad)
check("broken saved entries are dropped, good ones kept", list(r2.characters) == [ve.VoiceState.CHAR_PREFIX + "ok"], r2.characters)
check("a favourite mark for a voice that is gone is dropped", all(m in r2.all_presets() or m in r2.characters for m in r2.meta))
check("removing it forgets its name and star", s.remove_character(k) and k not in s.characters and k not in s.meta and not s.remove_character(k))
small = ve.VoiceState()
for i in range(ve.VoiceState.MAX_CHARACTERS + 5): small.add_character("rvc", "v%d" % i, "n%d" % i)
check("there is a limit", len(small.characters) == ve.VoiceState.MAX_CHARACTERS)
check("old saved settings without characters load fine", ve.VoiceState({"preset": "Robot"}).characters == {})
print("ALL OK" if not fails else "FAILS %d" % fails)
sys.exit(1 if fails else 0)
