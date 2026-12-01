import os, shutil, subprocess, sys, tempfile
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import rpgm, lcf
fails = []
def check(n, c, d=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else d)
    if not c: fails.append(n)
F = "/home/claude/t/fixtures/rgss/"
tmp = tempfile.mkdtemp()
for fn, fmt in (("vxa.rvdata2", "vxa"), ("xp.rxdata", "xp")):
    src = os.path.join(tmp, fn); shutil.copy(F + fn, src)
    data, f = rpgm.load_file(src)
    check(f"{fn}: format detected", f == fmt, f)
    check(f"{fn}: untouched save is written byte for byte", rpgm.encode_legacy(data, f) == open(src, "rb").read())
    check(f"{fn}: gold read", rpgm.get_number(rpgm.party(data), "_gold") == 1234, rpgm.party(data))
    check(f"{fn}: items read", rpgm.inventory(data, "items") == [(1, 3), (5, 9)])
    acts = rpgm.actors(data)
    check(f"{fn}: heroes read", [a["_name"] for _, a in acts][:1] == ["Ältere Ñame"], acts[:1])
    check(f"{fn}: switches/variables", rpgm.flags(data, "switches")[1] is True and rpgm.flags(data, "variables")[4] == 2 ** 40)
    p = rpgm.party(data); p["_gold"] = 999999
    rpgm.set_inventory(data, "items", 9, 42); rpgm.set_inventory(data, "items", 1, 0)
    rpgm.set_flag(data, "switches", 6, True); rpgm.set_flag(data, "variables", 2, 77)
    a = acts[0][1]; a["_level"] = 60; rpgm.set_actor_exp(a, 5555); rpgm.set_param_plus(a, 2, 11)
    a["_name"] = "Zoë"
    out = os.path.join(tmp, "out_" + fn)
    rpgm.save_file(out, data, f)
    check(f"{fn}: first original kept as .bak is not made for a new file", not os.path.exists(out + ".bak"))
    d2, _ = rpgm.load_file(out)
    check(f"{fn}: edits survive", rpgm.get_number(rpgm.party(d2), "_gold") == 999999 and rpgm.inventory(d2, "items") == [(5, 9), (9, 42)]
          and rpgm.flags(d2, "switches")[6] is True and rpgm.flags(d2, "variables")[2] == 77, rpgm.inventory(d2, "items"))
    a2 = rpgm.actors(d2)[0][1]
    check(f"{fn}: hero edits survive", a2["_level"] == 60 and rpgm.actor_exp(a2)[0] == 5555 and rpgm.param_plus(a2)[2] == 11 and a2["_name"] == "Zoë", a2)
    if fmt == "xp":
        pm = rpgm.as_list(rpgm.party(d2)["_actors"])[0]
        check("xp: the party's own copy of the hero is edited too", pm["_level"] == 60 and pm["_name"] == "Zoë", pm)
    # real Ruby can read what was written and sees the edited values
    rb = f'''class Game_Actor; end; class Game_Actors; end; class Game_Party; end; class Game_Switches; end; class Game_Variables; end
class Table; def self._load(s); new; end; end; class Holder; end
f=File.open({out!r},"rb"); objs=[]; (objs << Marshal.load(f)) until f.eof?
puts "RUBY_OK #{{objs.size}}"'''
    r = subprocess.run(["ruby", "-e", rb], capture_output=True, text=True)
    check(f"{fn}: Ruby loads the written file", "RUBY_OK" in r.stdout, r.stderr[-300:])
# 2000 / 2003
raw = lcf.make_sample()
src = os.path.join(tmp, "Save01.lsd"); open(src, "wb").write(raw)
data, f = rpgm.load_file(src)
check("lsd: detected", f == "lsd")
check("lsd: untouched is identical", rpgm.encode_legacy(data, f) == raw)
rpgm.party(data)["_gold"] = 12345; rpgm.set_inventory(data, "items", 12, 3); rpgm.set_flag(data, "switches", 5, True)
a = rpgm.actors(data)[0][1]; a["_level"] = 99; rpgm.set_actor_exp(a, 123456); rpgm.set_param_plus(a, 2, 30)
check("lsd: labels for 2000/2003 stats", rpgm.param_names(a)[2] == "Attack bonus" and len(rpgm.param_names(a)) == 6)
out = os.path.join(tmp, "out.lsd"); rpgm.save_file(out, data, f)
d2, _ = rpgm.load_file(out)
a2 = rpgm.actors(d2)[0][1]
check("lsd: edits survive", rpgm.get_number(rpgm.party(d2), "_gold") == 12345 and (12, 3) in rpgm.inventory(d2, "items")
      and rpgm.flags(d2, "switches")[5] is True and a2["_level"] == 99 and rpgm.actor_exp(a2)[0] == 123456 and rpgm.param_plus(a2)[2] == 30, a2)
check("lsd: backup of the first original", rpgm.save_file(src, data, f) is not None and os.path.exists(src + ".bak"))
# errors are friendly
bad = os.path.join(tmp, "bad.rvdata2"); open(bad, "wb").write(b"\x04\x08[\x07i")
try: rpgm.load_file(bad); check("a cut-off save is refused", False)
except rpgm.SaveError as e: check("a cut-off save is refused with words", "ends" in str(e) or "damaged" in str(e), str(e))
try: rpgm.load_file(os.path.join(tmp, "nope.lsd")); check("missing file", False)
except rpgm.SaveError as e: check("missing file refused", True)
# a game folder: its saves are found and its data names are read
from toolbox_app import gameengines as ge
g = os.path.join(tmp, "game"); os.makedirs(g + "/Data")
for n in ("Game.exe", "Game.ini"): open(os.path.join(g, n), "wb").write(b"x")
shutil.copy(F + "vxa.rvdata2", g + "/Save01.rvdata2"); open(g + "/Data/Actors.rvdata2", "wb").write(b"\x04\x08[\x00")
open(g + "/Save02.lsd", "wb").write(lcf.make_sample())
rb = """module RPG; class Actor; def initialize(n); @name=n; end; end; class System; def initialize; @switches=[nil,'Door open']; @variables=[nil,'Steps']; end; end; end
File.open(ARGV[0]+'/Data/Actors.rvdata2','wb'){|f| Marshal.dump([nil,RPG::Actor.new('Eric'),RPG::Actor.new('Mia')],f)}
File.open(ARGV[0]+'/Data/System.rvdata2','wb'){|f| Marshal.dump(RPG::System.new,f)}"""
subprocess.run(["ruby", "-e", rb, g], check=True)
names = [x["name"] for x in ge.saves_of(g + "/Game.exe")]
check("saves of an old RPG Maker game are found", sorted(names) == ["Save01.rvdata2", "Save02.lsd"], names)
check("an old game is detected as RPG Maker", ge.detect(g + "/Game.exe") == ge.RPGM)
dd = rpgm.find_data_dir(g + "/Save01.rvdata2")
nm = rpgm.load_names(dd) if dd else {}
check("names come from the old data files", nm.get("actors", {}).get(1) == "Eric" and nm.get("switches", {}).get(1) == "Door open" and nm.get("variables", {}).get(1) == "Steps", nm)
shutil.rmtree(tmp)
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
