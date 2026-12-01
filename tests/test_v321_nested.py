import os, sys, tempfile, zipfile, io
os.environ["HOME"] = tempfile.mkdtemp(); sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import modmgr_engine as me
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp())
def zbytes(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, v in files.items(): z.writestr(k, v)
    return b.getvalue()
def zfile(name, files):
    p = tmp / name; p.write_bytes(zbytes(files)); return p
MOD = {"AnimatedHentai/main.lua": "m", "AnimatedHentai/AnimatedHentai.json": "{}", "AnimatedHentai/lovely.toml": "t", "AnimatedHentai/assets/1x/a.png": "p"}
def lovely(archive, name="Animated Hentai"):
    prof = Path(tempfile.mkdtemp()); m = me.R2Profile(prof); m.loader = "lovely"
    e = m.install("ll-1", name, archive, "1.0", "u")
    return prof, e
# A: outer zip = inner zip + readme + preview (the LoversLab way)
A = zfile("A.zip", {"AnimatedHentai v1.2.zip": zbytes(MOD), "READ ME FIRST.txt": "unpack the zip!", "preview.jpg": "x"})
prof, e = lovely(A)
check("A: the zip inside the zip is unpacked and the mod folder is in mods/", (prof / "mods/AnimatedHentai/main.lua").is_file() and e["dirs"] == ["mods/AnimatedHentai"], (e["dirs"], [str(p.relative_to(prof)) for p in prof.rglob("*")][:12]))
check("A: no zip left in the profile and no doubled folder", not list(prof.rglob("*.zip")) and not (prof / "mods/AnimatedHentai/AnimatedHentai").exists())
# B: wrapper folder + readme, no inner archive
B = zfile("B.zip", {"AnimatedHentai v1.2/" + k: v for k, v in MOD.items()} | {"AnimatedHentai v1.2/README.txt": "r", "License.txt": "l"})
prof, e = lovely(B)
check("B: a wrapper folder around the mod folder is looked through", (prof / "mods/AnimatedHentai/main.lua").is_file() and e["dirs"] == ["mods/AnimatedHentai"], e["dirs"])
# C: readme next to the mod folder
C = zfile("C.zip", dict(MOD, **{"README.txt": "r", "preview.png": "x"}))
prof, e = lovely(C)
check("C: a readme/picture next to the mod folder is left out", e["dirs"] == ["mods/AnimatedHentai"] and not (prof / "mods/AnimatedHentai/README.txt").exists() and not list(prof.rglob("preview.png")), (e["dirs"], [str(p.relative_to(prof)) for p in prof.rglob("*")][:10]))
# D: inner zip has the mod files loose
D = zfile("D.zip", {"Mod.zip": zbytes({"main.lua": "m", "mod.json": "{}", "assets/a.png": "p"}), "Instructions.txt": "i"})
prof, e = lovely(D, "Loose Mod")
check("D: loose files in the inner zip become one mod folder", (prof / "mods/Loose Mod/main.lua").is_file() and e["dirs"] == ["mods/Loose Mod"], e["dirs"])
# E: two zips side by side
E = zfile("E.zip", {"Main.zip": zbytes({"Main/main.lua": "m", "Main/a.json": "{}"}), "Extra.zip": zbytes({"Extra/main.lua": "m", "Extra/b.json": "{}"}), "readme.txt": "r"})
prof, e = lovely(E, "Pack")
check("E: two archives side by side give two mod folders", sorted(e["dirs"]) == ["mods/Extra", "mods/Main"], e["dirs"])
# F: a zip in a zip in a zip
F = zfile("F.zip", {"Level2.zip": zbytes({"Level3.zip": zbytes(MOD), "notes.txt": "n"}), "readme.txt": "r"})
prof, e = lovely(F)
check("F: two levels of archives", (prof / "mods/AnimatedHentai/main.lua").is_file(), e["dirs"])
# G: real mod files + a data zip stay as they are
G = zfile("G.zip", {"Cool/main.lua": "m", "Cool/cool.json": "{}", "Cool/data.zip": zbytes({"x": "y"})})
prof, e = lovely(G, "Cool")
check("G: a zip that is part of the mod is NOT unpacked", (prof / "mods/Cool/data.zip").is_file(), [str(p.relative_to(prof)) for p in prof.rglob("*")])
# H: a file called install.lua is a mod file, not a document
H = zfile("H.zip", {"install.lua": "x", "readme.txt": "r", "Other.zip": zbytes({"a": "b"})})
d = Path(tempfile.mkdtemp()); me.extract(H, d)
check("H: install.lua counts as a mod file (so the zip next to it is left alone)", (d / "Other.zip").is_file())
# I: 7z inside zip (LoversLab uses 7z and rar a lot)
import py7zr
sz = tmp / "inner.7z"
with py7zr.SevenZipFile(sz, "w") as z:
    for k, v in MOD.items(): z.writestr(v, k)
I = zfile("I.zip", {"Animated.7z": sz.read_bytes(), "Read me.txt": "r"})
prof, e = lovely(I)
check("I: a .7z inside the zip is unpacked too", (prof / "mods/AnimatedHentai/main.lua").is_file(), e["dirs"])
# J: the same archive straight in (no nesting) still works; the all-archives rule still works
J = zfile("J.zip", {"Only.zip": zbytes(MOD)})
prof, e = lovely(J)
check("J: an archive that holds only an archive still works", (prof / "mods/AnimatedHentai/main.lua").is_file())
# K: BepInEx and Deadlock get it too
B1 = Path(tempfile.mkdtemp()); bm = me.R2Profile(B1); bm.loader = "bepinex"
bm.install("ll-2", "Bep Mod", zfile("K.zip", {"Mod.zip": zbytes({"Cool.dll": "d"}), "readme.txt": "r"}), "1", "u")
check("K: a BepInEx mod in a zip with a readme is unpacked", any(p.name == "Cool.dll" for p in B1.rglob("*")) and not list(B1.rglob("*.zip")))
dl = Path(tempfile.mkdtemp()) / "Deadlock"; (dl / "game/citadel/addons").mkdir(parents=True); (dl / "game/citadel/gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
dd = me.Deadlock(dl, Path(tempfile.mkdtemp()) / "s.json")
dd.install("1", "Skin", zfile("L.zip", {"skin.zip": zbytes({"pak01_dir.vpk": "v"}), "readme.txt": "r"}), "1", "u")
check("L: a Deadlock skin in a zip with a readme is installed", (dl / "game/citadel/addons").glob("pak*_dir.vpk") and any((dl / "game/citadel/addons").glob("pak*_dir.vpk")))
print("\nFAILS:", fails if fails else "none"); sys.exit(1 if fails else 0)
