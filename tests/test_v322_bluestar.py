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
def zipf(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return path
def raises(fn, text=""):
    try: fn()
    except me.ModError as e: return text.lower() in str(e).lower()
    return False

INI = """; a comment
[Main]
Name = Super Sonic Skins
Author = Somebody
Version = 1.2
Description = Pick a colour.

[Config:Color]
Type = SelectOne
Description = Body colour
Options = Red, Blue, Green

[Config:Extra Effects]
Type = SelectMultiple
Options = Neon Underglow, Sparkling Exhaust

[Files]
Models/Red = Color.Red
Models/Blue = Color.Blue
Models/Green = Color.green
Fx/Neon = Extra Effects.Neon Underglow
Fx/Spark = Extra Effects.Sparkling Exhaust
Text/Name.json = Color.Red
"""
F = {"mod.ini": INI, "Thumb.png": "x", "mod.json": "[]", "Text/Name.json": "[]", "Base/Core.pak": "core"}
for n in ("Red", "Blue", "Green"):
    for e in ("pak", "ucas", "utoc"): F[f"Models/{n}.{e}"] = f"{n}{e}"
for n in ("Neon", "Spark"):
    for e in ("pak", "utoc"): F[f"Fx/{n}.{e}"] = f"{n}{e}"

# ---- the parser
info = me.parse_mod_ini("﻿" + INI)
check("parser: main", info["main"]["name"] == "Super Sonic Skins" and info["main"]["version"] == "1.2", info["main"])
check("parser: groups", [g["name"] for g in info["groups"]] == ["Color", "Extra Effects"], info["groups"])
check("parser: types and options", info["groups"][0]["type"] == "SelectOne" and info["groups"][1]["type"] == "SelectMultiple" and info["groups"][0]["options"] == ["Red", "Blue", "Green"])
check("parser: description", info["groups"][0]["description"] == "Body colour")
check("parser: files", ("Models/Red", "Color.Red") in info["files"] and len(info["files"]) == 6, info["files"])
check("parser: junk does not raise", me.parse_mod_ini("[[[\n=\nfoo\n[Config:]\nType=x")["groups"] == [])
check("resolve: case and spaces", me.bs_resolve(info, "Color.green") == [("Color", "Green")] and me.bs_resolve(info, "Extra Effects.Neon Underglow") == [("Extra Effects", "Neon Underglow")])
check("resolve: unknown skipped", me.bs_resolve(info, "Nope.Red, Color.Purple") == [])
check("resolve: several", me.bs_resolve(info, "Color.Red, Extra Effects.Sparkling Exhaust") == [("Color", "Red"), ("Extra Effects", "Sparkling Exhaust")])

# ---- install
cw = tmp / "CW"; (cw / "UNION/Content/Paks").mkdir(parents=True); (cw / "UNION/Content/Paks/pakchunk0.pak").write_text("g")
C = me.CrossWorlds(cw, tmp / "cw.json")
MD = cw / "UNION/Content/Paks/~mods"
e = C.install("bs1", "fallback name", zipf(tmp / "m.zip", F), url="http://u")
check("name/version/author/description from mod.ini", e["name"] == "Super Sonic Skins" and e["version"] == "1.2" and e["author"] == "Somebody" and e["description"] == "Pick a colour.", e)
folder = e["bluestar"]["folder"]
check("own folder", folder == "Super Sonic Skins" and (MD / folder).is_dir(), folder)
live = sorted(p.relative_to(MD / folder).as_posix() for p in (MD / folder).rglob("*") if p.is_file())
check("default: first option of the pick-one group + files without an option", live == ["Base/Core.pak", "Models/Red.pak", "Models/Red.ucas", "Models/Red.utoc"], live)
check("files list matches", sorted(e["files"]) == sorted(f"{folder}/{r}" for r in live), e["files"])
check("the other options are kept aside, not in ~mods", not (MD / folder / "Models/Blue.pak").exists() and (C._stash("bs1") / "Models/Blue.pak").is_file())
check("no .json or ini in ~mods", not list((MD / folder).rglob("*.json")) and not list((MD / folder).rglob("*.ini")))
check("text changes reported", "Name.json" in e.get("note", "") and "mod.json" in e.get("note", ""), e.get("note"))
g = C.option_groups("bs1")
check("option_groups", [x["name"] for x in g] == ["Color", "Extra Effects"] and g[0]["selected"] == ["Red"] and g[1]["selected"] == [], g)
check("listed as enabled", C.installed()[0]["enabled"] and not C.installed()[0]["missing"])

# ---- pick options
C.set_options("bs1", {"Color": ["Blue", "Green"], "Extra Effects": ["Neon Underglow"]})
live = sorted(p.relative_to(MD / folder).as_posix() for p in (MD / folder).rglob("*") if p.is_file())
check("pick-one keeps one option; pick-several adds", live == ["Base/Core.pak", "Fx/Neon.pak", "Fx/Neon.utoc", "Models/Blue.pak", "Models/Blue.ucas", "Models/Blue.utoc"], live)
check("old pick went aside", (C._stash("bs1") / "Models/Red.pak").is_file() and not (MD / folder / "Models/Red.pak").exists())
check("file content intact after moving", (MD / folder / "Models/Blue.pak").read_text() == "Bluepak")
check("selection saved", C.option_groups("bs1")[0]["selected"] == ["Blue"] and C.option_groups("bs1")[1]["selected"] == ["Neon Underglow"])
check("store files follow", sorted(C.store.get("bs1")["files"]) == sorted(f"{folder}/{r}" for r in live))
# survives a reload of the store
C2 = me.CrossWorlds(cw, tmp / "cw.json")
check("persisted", C2.option_groups("bs1")[0]["selected"] == ["Blue"])
# switch off / on with options
C.set_enabled("bs1", False)
check("switch off renames", not (MD / folder / "Models/Blue.pak").exists() and (MD / folder / "Models/Blue.pak.disabled").exists() and not C.installed()[0]["enabled"])
C.set_options("bs1", {"Color": ["Red"]})
check("pick while switched off stays switched off", (MD / folder / "Models/Red.pak.disabled").exists() and not (MD / folder / "Models/Red.pak").exists() and not (MD / folder / "Models/Blue.pak.disabled").exists())
C.set_enabled("bs1", True)
check("switch on again", (MD / folder / "Models/Red.pak").exists() and C.installed()[0]["enabled"])
# nothing picked in a pick-several-only mod / empty selection is fine
C.set_options("bs1", {})
live = sorted(p.relative_to(MD / folder).as_posix() for p in (MD / folder).rglob("*") if p.is_file())
check("empty selection keeps only the base files", live == ["Base/Core.pak"], live)
check("bad pick is cleaned", C.set_options("bs1", {"Color": ["Purple", "Blue", "Red"], "Nope": ["x"]}) == {"Color": ["Blue"]})
# ---- update keeps the picks
C.set_options("bs1", {"Color": ["Green"], "Extra Effects": ["Sparkling Exhaust"]})
e2 = C.install("bs1", "x", zipf(tmp / "m2.zip", F))
check("update keeps the picks", C.option_groups("bs1")[0]["selected"] == ["Green"] and C.option_groups("bs1")[1]["selected"] == ["Sparkling Exhaust"], C.option_groups("bs1"))
check("update: the right files are live", (MD / folder / "Models/Green.pak").exists() and (MD / folder / "Fx/Spark.pak").exists() and not (MD / folder / "Models/Red.pak").exists())
# ---- remove
C.remove("bs1")
check("remove cleans ~mods, the stash and the folder", not (MD / folder).exists() and not C._stash("bs1").exists() and C.installed() == [], os.listdir(MD) if MD.exists() else "")

# ---- mod in a top folder, mod.ini only metadata (no options) and a mod with every file optional
F2 = {"Pack/mod.ini": "[Main]\nName = Plain\n", "Pack/a/Plain_P.pak": "p", "Pack/a/Plain_P.utoc": "u"}
e = C.install("bs2", "n", zipf(tmp / "p.zip", F2))
check("mod.ini without options installs everything", sorted(e["files"]) == ["Plain/a/Plain_P.pak", "Plain/a/Plain_P.utoc"] and C.option_groups("bs2") == [], e["files"])
check("raises for set_options on a plain mod", raises(lambda: C.set_options("bs2", {"x": ["y"]}), "no options"))
C.remove("bs2")
F3 = {"mod.ini": "[Main]\nName = All Optional\n[Config:Skin]\nType = SelectMultiple\nOptions = A, B\n[Files]\nA = Skin.A\nB = Skin.B\n", "A.pak": "a", "B.pak": "b"}
e = C.install("bs3", "n", zipf(tmp / "o.zip", F3))
check("nothing picked: mod is listed, not 'missing'", e["files"] == [] and C.installed()[0]["missing"] is False and C.installed()[0]["enabled"] is True, C.installed())
C.set_options("bs3", {"Skin": ["A", "B"]})
check("pick several", sorted(C.store.get("bs3")["files"]) == ["All Optional/A.pak", "All Optional/B.pak"])
C.remove("bs3")
# ---- refusals
check("LogicMod refused", raises(lambda: C.install("bs4", "n", zipf(tmp / "l.zip", {"mod.ini": "[Main]\nType = LogicMod", "a.pak": "x"})), "LogicMod"))
check("no .pak refused", raises(lambda: C.install("bs5", "n", zipf(tmp / "n.zip", {"mod.ini": "[Main]\nName=x", "a.txt": "x"})), "no .pak"))
check("nothing left behind after a refusal", C.store.mods == [] and not (MD / "x").exists())

# ---- conflicts between mods (flat)
C.install("a", "Mod A", zipf(tmp / "a.zip", {"Same_P.pak": "1"}))
check("conflict is refused with the other mod's name", raises(lambda: C.install("b", "Mod B", zipf(tmp / "b.zip", {"Same_P.pak": "2"})), "Mod A"))
check("the first mod is untouched", (MD / "Same_P.pak").read_text() == "1" and [m["id"] for m in C.store.mods] == ["a"])
e = C.install("a", "Mod A", zipf(tmp / "a2.zip", {"Same_P.pak": "3"}))
check("updating the same mod is fine", (MD / "Same_P.pak").read_text() == "3")
check("conflicts() empty when all is well", C.conflicts() == {})
C.store.mods.append({"id": "x", "name": "Mod X", "files": ["same_p.pak"], "enabled": True})
check("conflicts() lists mods that share a file", C.conflicts() == {"a": ["Mod X"], "x": ["Mod A"]}, C.conflicts())
C.store.mods.pop()
print("FAILS:", ", ".join(fails) or "none")
