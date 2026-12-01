import os, sys, tempfile, zipfile
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import modmgr_engine as me
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp())
def zipf(name, files):
    p = tmp / name
    with zipfile.ZipFile(p, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return p
INI = "[Main]\nName = Skins\n[Config:Color]\nType = SelectOne\nOptions = Red, Blue\n[Files]\nM/Red = Color.Red\nM/Blue = Color.Blue\n"
SK = {"mod.ini": INI, "M/Red.pak": "r", "M/Blue.pak": "b"}
def new(name):
    cw = tmp / name; p = cw / "UNION/Content/Paks"; p.mkdir(parents=True); (p / "pakchunk0.pak").write_text("g")
    return me.CrossWorlds(cw, tmp / (name + ".json")), p / "~mods"
A, amods = new("A")
A.install("1", "Skins", zipf("s.zip", SK), "1.0", extra={"source": "gamebanana", "gb_id": "111", "file": "s.zip"})
A.set_options("1", {"Color": ["Blue"]})
A.install("2", "Tuner", zipf("t.zip", {"T_P.pak": "p", "T_P.ini": "[t]\nSpeed=1\n"}), "1.0", extra={"source": "gamebanana", "gb_id": "222", "file": "t.zip"})
A.write_config("2", "T_P.ini", "[t]\nSpeed=9\n", A.read_config("2", "T_P.ini")[1])
A.install("3", "Plain", zipf("p.zip", {"P_P.pak": "p"}), "1.0", extra={"source": "gamebanana", "gb_id": "333"})
pack = me.make_pack("crossworlds", "G", A.installed(), "x", "G", mgr=A)
by = {m["id"]: m for m in pack["mods"]}
check("options in the pack", by["111"].get("options") == {"Color": ["Blue"]}, by["111"])
check("settings in the pack", by["222"].get("settings") == {"T_P.ini": "[t]\nSpeed=9\n"}, by["222"])
check("a plain mod has neither", "options" not in by["333"] and "settings" not in by["333"])
check("without a manager nothing extra", all("options" not in m and "settings" not in m for m in me.make_pack("crossworlds", "G", A.installed())["mods"]))
code = me.pack_to_code(pack)
back = me.code_to_pack(code)
check("survives a code round trip", {m["id"]: m.get("options") for m in back["mods"]}["111"] == {"Color": ["Blue"]} and {m["id"]: m.get("settings") for m in back["mods"]}["222"] == {"T_P.ini": "[t]\nSpeed=9\n"})
# an old pack (no extras) still valid
old = {"toolbox_modpack": 1, "kind": "crossworlds", "name": "o", "mods": [{"source": "gamebanana", "id": "5", "name": "x"}]}
check("an old pack is valid", me.validate_pack(old)["mods"][0]["id"] == "5")
# hostile extras
bad = {"toolbox_modpack": 1, "kind": "crossworlds", "name": "o", "mods": [{"source": "gamebanana", "id": "5", "name": "x",
       "options": {"Color": ["Red", 5, None], "g" * 500: ["a"], 7: ["x"]},
       "settings": {"../../evil.ini": "x", "/abs.ini": "x", "ok.ini": "fine", "c:\\win.ini": "x", "big.ini": "y" * (me.PACK_SETTING_MAX + 1), "nul.ini": "a\x00b", "n.ini": 5}}]}
v = me.validate_pack(bad)["mods"][0]
check("hostile settings paths and sizes dropped", v["settings"] == {"ok.ini": "fine"}, v.get("settings"))
check("hostile options cleaned", v["options"]["Color"] == ["Red"] and all(isinstance(k, str) and len(k) <= 80 for k in v["options"]), v["options"])
# install into a second game: fake network
B, bmods = new("B")
me.gb_details = lambda i: {"id": i, "name": {"111": "Skins", "222": "Tuner", "333": "Plain"}[i], "version": "1.0", "url": "u",
                           "files": [{"name": {"111": "s.zip", "222": "t.zip", "333": "p.zip"}[i], "url": "http://x/" + i}]}
def fake_download(url, dest, progress=None):
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    i = url.rsplit("/", 1)[1]
    src = {"111": "s.zip", "222": "t.zip", "333": "p.zip"}[i]
    Path(dest).write_bytes((tmp / src).read_bytes())
me.download = fake_download
rep = me.install_pack(back, B, tmp / "cache")
check("all installed", [r["ok"] for r in rep] == [True, True, True], rep)
check("the options are applied on the other computer", B.option_groups("111")[0]["selected"] == ["Blue"] and (bmods / "Skins/M/Blue.pak").exists() and not (bmods / "Skins/M/Red.pak").exists())
check("the settings are applied", (bmods / "T_P.ini").read_text() == "[t]\nSpeed=9\n", (bmods / "T_P.ini").read_text())
check("the report says so", "options" in rep[0]["message"] and "settings" in rep[1]["message"] and rep[2]["message"] == "installed", rep)
check("the original of the settings is kept (Restore original works)", B.config_original("222", "T_P.ini") == "[t]\nSpeed=1\n", B.config_original("222", "T_P.ini"))
# a pack naming a file that is not the mod's settings is ignored
back2 = me.validate_pack({**old, "mods": [{"source": "gamebanana", "id": "333", "name": "Plain", "settings": {"pakchunk0.pak": "evil", "P_P.pak": "evil", "x.ini": "zzz"}}]})
C, cmods = new("C")
rep = me.install_pack(back2, C, tmp / "cache")
check("settings for files the mod does not have as settings are not written", rep[0]["ok"] and (cmods / "P_P.pak").read_text() == "p" and not (cmods / "x.ini").exists() and rep[0]["message"] == "installed", (rep, os.listdir(cmods)))
print("FAILS:", ", ".join(fails) or "none")
