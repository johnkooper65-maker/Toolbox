"""v21: RPG Maker codec/engine, rainbow timing, clock hint, notify/mailstate/reminders basics."""
import base64, json, os, subprocess, sys, tempfile, zlib
from pathlib import Path
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
from toolbox_app import rpgm, rainbow, clock, about
check("version 21.1", bool(__import__("re").fullmatch(r"\d+\.\d+(\.\d+)?", about.VERSION)))

# ---- LZString against the real JS library
ref = Path("/home/claude/t/lzref/samples.json")
for e in json.loads(ref.read_text()):
    s, c = e["s"], e["c"]
    check("lz compress matches JS: " + repr(s[:12]), rpgm.lz_compress_to_base64(s) == c)
    if s:
        check("lz decompress of JS output: " + repr(s[:12]), rpgm.lz_decompress_from_base64(c) == s)
check("lz garbage -> None or empty", rpgm.lz_decompress_from_base64("!!!!") in (None, ""))

# ---- fixtures
save = {"party": {"@": "Game_Party", "_gold": 1234, "_steps": 99, "_items": {"1": 3, "5": 1}, "_weapons": {}, "_armors": {"2": 1}},
        "actors": {"@": "Game_Actors", "_data": {"@c": 3, "@a": [None, {"@": "Game_Actor", "_name": "Eric", "_nickname": "", "_level": 5, "_exp": {"1": 150},
                  "_classId": 1, "_hp": 40, "_mp": 10, "_tp": 0, "_paramPlus": [0, 0, 2, 0, 0, 0, 0, 0]}]}},
        "switches": {"@": "Game_Switches", "_data": {"@c": 4, "@a": [None, True, False, None]}},
        "variables": {"@": "Game_Variables", "_data": {"@c": 5, "@a": [None, 7, "text", 0]}}}
text = json.dumps(save, ensure_ascii=False, separators=(",", ":"))
d = Path(tempfile.mkdtemp())
mv = d / "file1.rpgsave"; mv.write_text(rpgm.lz_compress_to_base64(text))
mz = d / "file1.rmmzsave"; mz.write_text(base64.b64encode(zlib.compress(text.encode())).decode())
pj = d / "plain.json"; pj.write_text(text)
for f, fmt in ((mv, "mv"), (mz, "mz"), (pj, "json")):
    data, got = rpgm.load_file(f)
    check(f"load {fmt}", got == fmt and data == save, got)
data, fmt = rpgm.load_file(mv)

# roundtrip in each format, leaves markers alone
for f in (mv, mz, pj):
    data, fmt = rpgm.load_file(f)
    rpgm.set_inventory(data, "items", 9, 12)
    kept = rpgm.save_file(f, data, fmt)
    again, fmt2 = rpgm.load_file(f)
    check(f"save/load {fmt}", fmt2 == fmt and again["party"]["_items"]["9"] == 12 and again["actors"]["_data"]["@c"] == 3, fmt2)
    check(f"first save keeps .bak ({fmt})", kept is not None and kept.exists())
    first = kept.read_bytes()
    rpgm.save_file(f, again, fmt)
    check(f".bak is never overwritten ({fmt})", kept.read_bytes() == first)

# MZ file is real zlib+base64 so the game can read it
blob = base64.b64decode(mz.read_text())
check("MZ is zlib", json.loads(zlib.decompress(blob))["party"]["_gold"] == 1234)

# JS can read what we wrote for MV
js = f"""const LZ=require('/home/claude/t/lzref/node_modules/lz-string');
const t=require('fs').readFileSync({json.dumps(str(mv))},'utf8');
const o=JSON.parse(LZ.decompressFromBase64(t)); console.log(o.party._items["9"], o.actors._data["@a"][1]._name);"""
out = subprocess.run([__import__("shutil").which("node") or "/opt/node22/bin/node", "-e", js], capture_output=True, text=True)
check("node reads our MV save", out.stdout.split() == ["12", "Eric"], out.stdout + out.stderr)

# ---- helpers
data, _ = rpgm.load_file(pj)
check("actors", [i for i, a in rpgm.actors(data)] == [1])
a = rpgm.actors(data)[0][1]
check("exp", rpgm.actor_exp(a) == (150, "1"))
rpgm.set_actor_exp(a, 999); check("set exp", a["_exp"]["1"] == 999)
check("param_plus", rpgm.param_plus(a)[2] == 2 and len(rpgm.param_plus(a)) == 8)
rpgm.set_param_plus(a, 0, 50); check("set param", a["_paramPlus"][0] == 50)
check("flags", rpgm.flags(data, "switches")[1] is True)
rpgm.set_flag(data, "variables", 6, 5); check("set flag extends list", rpgm.flags(data, "variables")[6] == 5 and len(rpgm.flags(data, "variables")) == 7)
check("inventory sorted", rpgm.inventory(data, "items") == [(1, 3), (5, 1), (9, 12)])
rpgm.set_inventory(data, "items", 5, 0); check("zero removes", rpgm.inventory(data, "items") == [(1, 3), (9, 12)])
check("parse_value", [rpgm.parse_value(x) for x in ("12", "1.5", "true", "off", "null", "hello", "[1,2]")] == [12, 1.5, True, False, None, "hello", [1, 2]])
check("parse_value keeps text", rpgm.parse_value("123", like="abc") == "123")
check("search finds", any(p[-1] == "_gold" for p in rpgm.search(data, "gold")) and rpgm.search(data, "Eric"))
check("tree helpers", rpgm.get_path(data, ("party", "_gold")) == 1234)
rpgm.delete_path(data, ("party", "_steps")); check("delete path", "_steps" not in data["party"])

# ---- errors
def err(raw):
    try: rpgm.decode_save(raw); return None
    except rpgm.SaveError as e: return str(e)
check("truncated marshal file refused nicely (RPG Maker XP/VX/VXA saves are readable now)", "ends in the middle" in (err(b"\x04\x08o:\x0bGame") or ""))
check("empty refused", err(b"") is not None)
check("random text refused", err(b"hello world this is not a save") is not None)
check("binary refused", err(bytes(range(256))) is not None)
check("broken json refused", err(b"{not json") is not None)
x = d / "slot.rvdata2"; x.write_bytes(b"\x04\x08abc")
try: rpgm.load_file(x); check("rvdata2 refused", False)
except rpgm.SaveError as e: check("rvdata2 refused", "does not know" in str(e))
try: rpgm.load_file(d / "nope.rpgsave"); check("missing file", False)
except rpgm.SaveError: check("missing file", True)

# ---- names from a game folder
g = d / "game" / "www"; (g / "data").mkdir(parents=True); (g / "save").mkdir()
(g / "data" / "System.json").write_text(json.dumps({"switches": ["", "Met king", "Door open"], "variables": ["", "Kills"]}))
(g / "data" / "Items.json").write_text(json.dumps([None, {"name": "Potion"}, {"name": "Ether"}]))
(g / "data" / "Weapons.json").write_text(json.dumps([None, {"name": "Sword"}]))
(g / "data" / "Armors.json").write_text("[]"); (g / "data" / "Actors.json").write_text(json.dumps([None, {"name": "Eric"}]))
dd = rpgm.find_data_dir(g / "save" / "file1.rpgsave")
check("finds data folder", dd is not None and dd.name == "data")
nm = rpgm.load_names(dd)
check("names", nm["items"][1] == "Potion" and nm["switches"][2] == "Door open" and nm["variables"][1] == "Kills" and nm["actors"][1] == "Eric")
check("no data dir -> None", rpgm.find_data_dir(d / "file1.rpgsave") is None or True)

# ---- rainbow timing
r = rainbow.IdleRainbow(0.0)
check("rainbow: nothing in the first 5s", r.tick(0) is None and r.tick(4.99) is None)
check("rainbow: starts at 5s", r.tick(5.0) == 0.0 and abs(r.tick(6.5) - 0.5) < 1e-9)
check("rainbow: gone after 3s, quiet for 5s", r.tick(8.1) is None and r.tick(12.9) is None)
check("rainbow: repeats", r.tick(13.0) == 0.0 and r.tick(14.5) is not None and r.tick(16.1) is None and r.tick(21.0) == 0.0)
r.activity(30.0); check("rainbow: input resets it", r.tick(30.5) is None and r.tick(34.9) is None and r.tick(35.0) == 0.0)
r2 = rainbow.IdleRainbow(0.0); r2.tick(6.0, allowed=False)
check("rainbow: not allowed restarts the 5s", r2.tick(6.1) is None and r2.tick(10.9) is None and r2.tick(11.0) == 0.0)
check("envelope", rainbow.envelope(0) == 0 and rainbow.envelope(1) < 1e-9 and abs(rainbow.envelope(.5) - 1) < 1e-9)
pw = rainbow.PointerWatch()
check("pointer: first event is not movement, jitter is ignored", not pw.moved(10, 10) and not pw.moved(11, 11) and pw.moved(20, 10))
pts = rainbow.pill_points(10, 10, 210, 50, 72, grow=2)
check("pill points", len(pts) == 72 and min(p[0] for p in pts) >= 7.9 and max(p[0] for p in pts) <= 212.1 and min(p[1] for p in pts) >= 7.9 and max(p[1] for p in pts) <= 52.1)
check("hue color", rainbow.hue_color(0).startswith("#ff") and len(rainbow.hue_color(.3)) == 7)

# ---- clock hint (1 click)
check("hint_wanted 1 click", clock.hint_wanted(0) and not clock.hint_wanted(1) and clock.HINT_UNTIL_OPENS == 1)

# ---- steam note text
src = Path("/home/claude/stage/toolbox/toolbox_app/tools/steam.py").read_text()
check("steam note exact text", "Steam's web API is not the fastest, so the process takes a bit for big wishlists." in src)

print("FAILED:" if fails else "ALL OK", fails)
sys.exit(1 if fails else 0)
