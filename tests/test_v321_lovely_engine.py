import os, sys, tempfile, zipfile, time, json
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import modmgr_engine as me
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp())
def pkg(ns, name, ver="1.0"): return {"full_name": f"{ns}-{name}", "namespace": ns, "name": name, "version": ver, "dependencies": [], "description": "d", "website": ""}
prof = tmp / "profiles" / "Default"; prof.mkdir(parents=True)
mgr = me.R2Profile(prof); mgr.loader = "lovely"
check("lovely games are supported now", me.loader_supported("lovely") and me.loader_supported("bepinex") and me.loader_supported("") and not me.loader_supported("melonloader"))
# ---- the real Lovely package
e = mgr.install_package(pkg("Thunderstore", "lovely", "0.10.0"), "/home/claude/t/vfix_lovely.zip")
check("Lovely loader: winmm.dll at the top of the profile", (prof / "winmm.dll").is_file() and (prof / "lovely" / "config.toml").is_file())
check("Lovely loader: no readme/icon/manifest clutter, not in mods/", not (prof / "README.md").exists() and not (prof / "manifest.json").exists() and not (prof / "mods").exists(), os.listdir(prof))
check("Lovely loader entry marked", e.get("loader_pkg") is True and not e.get("dirs") and "winmm.dll" in e["files"], e)
# ---- the real Steamodded package
e2 = mgr.install_package(pkg("Steamodded", "Steamodded", "26.1002.0"), "/home/claude/t/vfix_smods.zip")
sm = prof / "mods" / "Steamodded-Steamodded"
check("Steamodded goes in mods/<Owner-Name>/", sm.is_dir() and (sm / "lovely").is_dir() and (sm / "assets").is_dir() and e2["dirs"] == ["mods/Steamodded-Steamodded"], os.listdir(prof))
check("Steamodded is not in BepInEx folders", not (prof / "BepInEx").exists())
inst = {m["id"]: m for m in mgr.installed()}
check("both show as installed and on", inst["Thunderstore-lovely"]["enabled"] and inst["Steamodded-Steamodded"]["enabled"] and not inst["Steamodded-Steamodded"]["missing"])
mgr.set_enabled("Steamodded-Steamodded", False)
check("switching off writes .lovelyignore", (sm / ".lovelyignore").exists() and not {m["id"]: m for m in mgr.installed()}["Steamodded-Steamodded"]["enabled"])
mgr.set_enabled("Steamodded-Steamodded", True)
check("switching on removes it", not (sm / ".lovelyignore").exists())
# ---- a zip wrapped in one more folder
z = tmp / "wrapped.zip"
with zipfile.ZipFile(z, "w") as f:
    f.writestr("manifest.json", "{}"); f.writestr("icon.png", b"x"); f.writestr("README.md", "r")
    f.writestr("CoolMod/main.lua", "x"); f.writestr("CoolMod/CoolMod.json", "{}")
mgr.install_package(pkg("Dev", "CoolMod"), z)
check("a wrapper folder is removed", (prof / "mods" / "Dev-CoolMod" / "main.lua").is_file() and not (prof / "mods" / "Dev-CoolMod" / "CoolMod").exists())
# a mod with a folder named like a lovely root dir is NOT unwrapped
z2 = tmp / "assets_only.zip"
with zipfile.ZipFile(z2, "w") as f:
    f.writestr("manifest.json", "{}"); f.writestr("assets/1x/a.png", "x"); f.writestr("lovely/p.toml", "x")
mgr.install_package(pkg("Dev", "Textures"), z2)
check("a texture pack keeps its folders", (prof / "mods" / "Dev-Textures" / "assets" / "1x" / "a.png").is_file() and (prof / "mods" / "Dev-Textures" / "lovely" / "p.toml").is_file())
mgr.remove("Dev-CoolMod")
check("remove deletes the mod's folder", not (prof / "mods" / "Dev-CoolMod").exists() and mgr.store.get("Dev-CoolMod") is None)
# reinstall = replaces
mgr.install_package(pkg("Dev", "Textures", "2.0"), z2)
check("installing again replaces (one entry)", len([m for m in mgr.store.mods if m["id"] == "Dev-Textures"]) == 1 and mgr.store.get("Dev-Textures")["version"] == "2.0")
# ---- a BepInEx profile still works as before
p2 = tmp / "profiles" / "Bep"; p2.mkdir(parents=True)
b = me.R2Profile(p2); b.loader = "bepinex"
zb = tmp / "bep.zip"
with zipfile.ZipFile(zb, "w") as f: f.writestr("manifest.json", "{}"); f.writestr("plugins/My.dll", "x")
eb = b.install_package(pkg("Me", "My"), zb)
check("BepInEx packages go the BepInEx way", (p2 / "BepInEx" / "plugins" / "Me-My" / "My.dll").is_file() and "dirs" not in eb, eb)

# ================= found mods
p3 = tmp / "profiles" / "Found"; p3.mkdir(parents=True)
f = me.R2Profile(p3); f.loader = "lovely"
(p3 / "mods" / "HandMade").mkdir(parents=True); (p3 / "mods" / "HandMade" / "x.lua").write_text("x")
(p3 / "mods" / "lovely" / "log").mkdir(parents=True); (p3 / "mods" / "lovely" / "log" / "a.log").write_text("x")
appdata = tmp / "AppData" / "Balatro" / "Mods"
(appdata / "Cryptid").mkdir(parents=True); (appdata / "Cryptid" / "main.lua").write_text("c"); (appdata / "Cryptid" / ".lovelyignore").write_text("")
(appdata / "Talisman").mkdir(); (appdata / "Talisman" / "t.lua").write_text("t")
(appdata / "lovely" / "dump").mkdir(parents=True)
check("lovely_default_dirs finds %AppData%/<Game>/Mods", me.lovely_default_dirs(["Balatro", "balatro"], appdata=str(tmp / "AppData")) == [appdata], me.lovely_default_dirs(["Balatro"], appdata=str(tmp / "AppData")))
n = f.adopt_existing([appdata])
ids = {m["id"]: m for m in f.store.mods}
check("found: the hand-made folder and the two default-folder mods, not Lovely's own folder", n == 3 and set(ids) == {"found-HandMade", "found-Cryptid", "found-Talisman"}, set(ids))
check("default-folder mods are COPIED into the profile (the originals stay)", (p3 / "mods" / "Cryptid" / "main.lua").is_file() and (appdata / "Cryptid" / "main.lua").is_file())
li = {m["id"]: m for m in f.installed()}
check("found: names say already installed; a mod that was off stays off", li["found-Cryptid"]["name"] == "Cryptid (already installed)" and not li["found-Cryptid"]["enabled"] and li["found-Talisman"]["enabled"])
check("found again does nothing", f.adopt_existing([appdata]) == 0 and len(f.store.mods) == 3)
f.remove("found-Talisman")
check("a removed found mod is not found again", f.adopt_existing([appdata]) == 0 and not (p3 / "mods" / "Talisman").exists() and (appdata / "Talisman").exists())
f2 = me.R2Profile(p3); f2.loader = "lovely"
check("that is remembered after a restart", f2.adopt_existing([appdata]) == 0 and "Talisman" in f2.store.extra.get("ignored", []))
f2.set_enabled("found-HandMade", False)
check("found mods can be switched off", (p3 / "mods" / "HandMade" / ".lovelyignore").exists())
# managed mods are never 'found'
check("managed mods are not found", mgr.adopt_existing([]) == 0)
# ---- BepInEx found
p4 = tmp / "profiles" / "BepFound"; (p4 / "BepInEx" / "plugins" / "ByHand").mkdir(parents=True)
(p4 / "BepInEx" / "plugins" / "ByHand" / "a.dll").write_text("x"); (p4 / "BepInEx" / "plugins" / "Loose.dll").write_text("x")
(p4 / "BepInEx" / "plugins" / "Off.dll.old").write_text("x"); (p4 / "BepInEx" / "plugins" / "Aut-Mod").mkdir(); (p4 / "BepInEx" / "plugins" / "Aut-Mod" / "m.dll").write_text("x")
(p4 / "BepInEx" / "plugins" / "notes.txt").write_text("x")
(p4 / "mods.yml").write_text(me.dump_mods_yml([{"manifestVersion": 1, "name": "Aut-Mod", "authorName": "Aut", "versionNumber": {"major": 1, "minor": 0, "patch": 0}}]))
bf = me.R2Profile(p4); bf.loader = "bepinex"
n = bf.adopt_existing()
ids = {m["id"]: m for m in bf.installed()}
check("BepInEx found: folder, loose dll, disabled dll; not r2modman's own mod, not a text file", n == 3 and {"found-ByHand", "found-Loose.dll", "found-Off.dll"} <= set(ids) and "found-Aut-Mod" not in ids and "found-notes.txt" not in ids, set(ids))
check("BepInEx found: a disabled dll shows off", not ids["found-Off.dll"]["enabled"] and ids["found-Loose.dll"]["enabled"])
bf.set_enabled("found-Loose.dll", False)
check("BepInEx found: can be switched off (renamed .old)", (p4 / "BepInEx" / "plugins" / "Loose.dll.old").exists())
bf.remove("found-ByHand")
check("BepInEx found: remove deletes it and it stays gone", not (p4 / "BepInEx" / "plugins" / "ByHand").exists() and bf.adopt_existing() == 0 and "found-ByHand" not in {m["id"] for m in bf.store.mods})
check("other loaders: nothing is guessed", (lambda m: (setattr(m, "loader", "melonloader"), m.adopt_existing())[1])(me.R2Profile(p4)) == 0)

# ================= launch preparation
game = tmp / "Balatro"; game.mkdir()
args = me.lovely_prepare_launch(game, prof)
check("launch: loader copied next to the game, no start options", (game / "winmm.dll").is_file() and args == [], args)
(game / "version.dll").write_text("old")
me.lovely_prepare_launch(game, prof)
check("launch: an old version.dll is moved away", not (game / "version.dll").exists() and (game / "version.dll.old").exists())
empty = tmp / "profiles" / "Empty"; empty.mkdir(parents=True); g2 = tmp / "G2"; g2.mkdir()
try: me.lovely_prepare_launch(g2, empty); raised = None
except me.LovelyMissing as e: raised = e
check("launch: no Lovely anywhere -> LovelyMissing (a ModError)", isinstance(raised, me.ModError))
(g2 / "version.dll").write_text("l")
check("launch: a Lovely already in the game folder is enough", me.lovely_prepare_launch(g2, empty) == [] and (g2 / "version.dll").exists())
try: me.lovely_prepare_launch(tmp / "nope", prof); r = None
except me.ModError as e: r = e
check("launch: missing game folder is explained", r is not None)

# ================= Steam
cmds = []
def fake_popen(cmd, **kw): cmds.append((cmd, kw)); return object()
how = me.start_steam_game(2379780, ["--mod-dir", r"C:\Users\a b\mods"], exe=r"C:\Steam\steam.exe", popen=fake_popen)
check("steam.exe -applaunch with the quoted options", how == "steam.exe" and cmds[0][0] == r'"C:\Steam\steam.exe" -applaunch 2379780 --mod-dir "C:\Users\a b\mods"', cmds)
opened = []
how = me.start_steam_game(123, [], exe="", opener=opened.append)
check("no steam.exe -> the steam:// link", how == "link" and opened == ["steam://run/123"], opened)
def bad_popen(cmd, **kw): raise OSError("nope")
opened.clear(); how = me.start_steam_game(123, ["--x", "a b"], exe="x", popen=bad_popen, opener=opened.append)
check("steam.exe can't start -> the link with the options", how == "link" and opened[0].startswith("steam://run/123//--x%20") , opened)
# ================= watching and stopping
class P:
    def __init__(s, pid, exe): s.pid = pid; s.info = {"pid": pid, "exe": exe}; s.t = False; s.k = False
    def terminate(s): s.t = True
    def kill(s): s.k = True
    def children(s, recursive=False): return [PP.kids[s.pid]] if s.pid in PP.kids else []
class PP:
    procs = {}; kids = {}
    @staticmethod
    def process_iter(attrs): return list(PP.procs.values())
    @staticmethod
    def Process(pid):
        if pid not in PP.procs: raise RuntimeError("gone")
        return PP.procs[pid]
    @staticmethod
    def wait_procs(procs, timeout): return ([p for p in procs if p.pid != 99], [p for p in procs if p.pid == 99])
gd = tmp / "SteamGame"; gd.mkdir()
PP.procs = {1: P(1, str(gd / "Game.exe")), 2: P(2, str(tmp / "SteamGameOther" / "x.exe")), 3: P(3, ""), 4: P(4, str(gd / "sub" / "helper.exe"))}
check("game_pids: only programs from inside the folder (not a folder with the same start)", me.game_pids(gd, PP) == [1, 4], me.game_pids(gd, PP))
PP.kids = {1: P(99, "x")}; PP.procs[99] = PP.kids[1]
n = me.kill_pids([1], PP)
check("kill: asks, then forces what stays; children too", PP.procs[1].t and PP.kids[1].t and PP.kids[1].k and not PP.procs[1].k and n == 2, (n,))
check("kill: a pid that is already gone is no problem", me.kill_pids([555], PP) == 0)
class Broken:
    @staticmethod
    def process_iter(a): raise RuntimeError("x")
check("game_pids: can't look -> None", me.game_pids(gd, Broken) is None)
# ---- real psutil on a real program that runs from inside a 'game folder'
import shutil, subprocess
rg = tmp / "RealGame"; rg.mkdir(); exe = rg / "sleeper"; shutil.copy2(shutil.which("sleep"), exe)
pr = subprocess.Popen([str(exe), "60"]); time.sleep(.5)
seen = me.game_pids(rg)
check("real psutil: the program is found by its folder", seen == [pr.pid], seen)
t0 = time.time(); k = me.kill_pids(seen); pr.wait(timeout=5)
check("real psutil: it is stopped", pr.poll() is not None and k >= 1 and time.time() - t0 < 5, (pr.poll(), k))
check("real psutil: afterwards nothing runs from there", me.game_pids(rg) == [])
print("\nFAILS:", fails if fails else "none"); sys.exit(1 if fails else 0)
