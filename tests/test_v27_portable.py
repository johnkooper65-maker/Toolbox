import json, os, sys, tempfile, time, subprocess
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
from toolbox_app import portable as pt

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

def world():
    T = Path(tempfile.mkdtemp())
    home, base = T / "home", T / "usb"
    (home / ".toolbox_data" / "icons").mkdir(parents=True)
    base.mkdir()
    rd = home / ".toolbox_data"
    (rd / "icons" / "a.png").write_bytes(b"PNGA")
    (rd / "big.bin").write_bytes(os.urandom(1000))
    (rd / "emu.json").write_text(json.dumps({"cover": str(rd / "icons" / "a.png"), "n": 1}))
    cfg = {"theme": "dark", "background": str(rd / "bg.png"), "settings": {"autostart": True, "tray": False},
           "updates": {"x": 1}, "paint": {"ref_opacity": 40}}
    (home / ".toolbox_config.json").write_text(json.dumps(cfg))
    return T, home, base, rd

# ---- resolve without the switch
T, home, base, rd = world()
loc = pt.resolve(base, home)
check("off: regular place", not loc.portable and loc.data_dir == rd and loc.config_path == home / ".toolbox_config.json")
check("off: nothing is created next to the program", not (base / pt.FOLDER).exists())

# ---- switch on: copy, not move
rep = pt.enable(base, home)
pdata, pcfg = pt.portable_paths(base)
check("flag is set", pt.flag_on(base))
check("files copied", (pdata / "icons" / "a.png").read_bytes() == b"PNGA" and (pdata / "big.bin").exists())
check("originals still there", (rd / "icons" / "a.png").exists() and (rd / "big.bin").exists() and (home / ".toolbox_config.json").exists())
check("report counts", rep.files >= 3 and rep.settings >= 3, (rep.files, rep.settings))
pc = json.loads(pcfg.read_text())
check("settings copied", pc["theme"] == "dark" and pc["paint"]["ref_opacity"] == 40)
check("paths into the data folder rewritten (config)", pc["background"] == str(pdata / "bg.png"), pc["background"])
check("paths rewritten (data json)", json.loads((pdata / "emu.json").read_text())["cover"] == str(pdata / "icons" / "a.png"))
check("regular json untouched", json.loads((rd / "emu.json").read_text())["cover"] == str(rd / "icons" / "a.png"))
check("copy keeps file times", abs((pdata / "big.bin").stat().st_mtime - (rd / "big.bin").stat().st_mtime) < 2)
loc = pt.resolve(base, home)
check("on: portable place", loc.portable and loc.data_dir == pdata and loc.config_path == pcfg)
check("pending restart logic", pt.pending_restart(False, base) and not pt.pending_restart(True, base))

# ---- enable again does not overwrite portable data that is already there
(pdata / "big.bin").write_bytes(b"CHANGED-IN-PORTABLE")
pt.enable(base, home)
check("enable keeps what is already portable", (pdata / "big.bin").read_bytes() == b"CHANGED-IN-PORTABLE")

# ---- work in portable mode, then switch off: changes come back, nothing is deleted
time.sleep(2.2)
(pdata / "big.bin").write_bytes(b"CHANGED-IN-PORTABLE-2")        # changed file
(pdata / "new.txt").write_text("hello")                           # new file
(pdata / "icons" / "b.png").write_bytes(b"PNGB")                  # new file in a subfolder
(pdata / "emu.json").write_text(json.dumps({"cover": str(pdata / "icons" / "b.png"), "n": 2}))
pc = json.loads(pcfg.read_text()); pc["theme"] = "light"; pc["new_key"] = {"a": str(pdata / "icons" / "b.png")}
pc["settings"]["tray"] = True; pc["settings"]["autostart"] = False
pcfg.write_text(json.dumps(pc))
(rd / "only_here.txt").write_text("regular only")
rep = pt.disable(base, home)
check("flag removed", not pt.flag_on(base))
check("changed file copied back", (rd / "big.bin").read_bytes() == b"CHANGED-IN-PORTABLE-2")
check("new files copied back", (rd / "new.txt").read_text() == "hello" and (rd / "icons" / "b.png").read_bytes() == b"PNGB")
check("json paths point at the user folder again", json.loads((rd / "emu.json").read_text()) == {"cover": str(rd / "icons" / "b.png"), "n": 2})
rc = json.loads((home / ".toolbox_config.json").read_text())
check("changed setting copied back", rc["theme"] == "light")
check("new setting copied back with rewritten path", rc["new_key"]["a"] == str(rd / "icons" / "b.png"), rc.get("new_key"))
check("tool setting inside 'settings' copied", rc["settings"]["tray"] is True)
check("per-installation setting not copied", rc["settings"]["autostart"] is True)
check("bookkeeping kept", rc["updates"] == {"x": 1})
check("files only on the PC are kept", (rd / "only_here.txt").read_text() == "regular only")
check("portable copy is still there", (pdata / "new.txt").exists() and pcfg.exists())
check("report says what was copied", rep.files >= 4 and rep.settings >= 2 and "Copied back" in rep.text("Copied back"), (rep.files, rep.settings))
rep2 = pt.disable(base, home)
check("switching off again copies nothing", not rep2 and rep2.text() == "Everything was already the same.", (rep2.files, rep2.settings))

# ---- unchanged data is not copied back; a newer file on the PC is not overwritten by an older portable one
T, home, base, rd = world()
pt.enable(base, home); pdata, pcfg = pt.portable_paths(base)
rep = pt.disable(base, home)
check("nothing changed -> nothing copied back", not rep, (rep.files, rep.settings))
pt.enable(base, home)
time.sleep(2.2)
(rd / "big.bin").write_bytes(b"NEWER-ON-PC")
rep = pt.disable(base, home)
check("a newer file on the PC wins over an older portable one", (rd / "big.bin").read_bytes() == b"NEWER-ON-PC" and rep.kept >= 1, rep.kept)

# ---- changes while running: switch on during a regular run, off during a portable run
T, home, base, rd = world()
pt.enable(base, home); pdata, pcfg = pt.portable_paths(base)
time.sleep(1.1)
(rd / "late.txt").write_text("written after the switch")
(rd / "icons" / "a.png").write_bytes(b"PNGA-2")
cfgp = home / ".toolbox_config.json"; c = json.loads(cfgp.read_text()); c["theme"] = "blue"; cfgp.write_text(json.dumps(c))
r = pt.finish(False, rd, cfgp, base, home)
check("finish (turned on while running): late files go over", (pdata / "late.txt").read_text() == "written after the switch" and (pdata / "icons" / "a.png").read_bytes() == b"PNGA-2")
check("finish: settings go over", json.loads(pcfg.read_text())["theme"] == "blue")
check("finish with nothing to do", pt.finish(True, pdata, pcfg, base, home) is None)
time.sleep(2.2)
pt.disable(base, home)
(pdata / "late2.txt").write_text("portable run kept writing")
r = pt.finish(True, pdata, pcfg, base, home)
check("finish (turned off while running): late files come back", (rd / "late2.txt").read_text() == "portable run kept writing")
check("finish when off and running regular", pt.finish(False, rd, cfgp, base, home) is None)

# ---- USB gets another drive letter / folder: paths follow
T, home, base, rd = world()
pt.enable(base, home); pdata, pcfg = pt.portable_paths(base)
moved = T / "usb_other_pc"
os.rename(base, moved)
loc = pt.resolve(moved, home)
npd, npc = pt.portable_paths(moved)
c = json.loads(npc.read_text())
check("moved: settings follow the new location", c["background"] == str(npd / "bg.png"), c["background"])
check("moved: data files follow", json.loads((npd / "emu.json").read_text())["cover"] == str(npd / "icons" / "a.png"))
check("moved: state remembers", json.loads((npd / pt.STATE_NAME).read_text())["data_dir"] == str(npd))

# ---- rebase_value details
check("rebase only whole folder names", pt.rebase_value("/a/b/cd/x", "/a/b/c", "/z") == "/a/b/cd/x")
check("rebase exact folder", pt.rebase_value("/a/b/c", "/a/b/c", "/z") == "/z")
check("rebase windows paths and case", pt.rebase_value("C:\\Users\\Me\\.toolbox_data\\icons\\a.png", "c:/users/me/.toolbox_data", "E:\\Toolbox\\ToolboxData\\data") == "E:\\Toolbox\\ToolboxData\\data\\icons\\a.png")
check("rebase nested", pt.rebase_value({"k": ["/a/b/c/x", 3, None]}, "/a/b/c", "/z") == {"k": ["/z/x", 3, None]})

# ---- not writable
T, home, base, rd = world()
ro = T / "readonly"; ro.mkdir(); os.chmod(ro, 0o500)
if hasattr(os, "geteuid") and os.geteuid() != 0:
    try:
        pt.enable(ro, home); check("read-only place refuses", False)
    except pt.PortableError as e:
        check("read-only place refuses", "USB" in str(e) and not pt.flag_on(ro))
else:
    check("read-only place refuses (skipped as root)", True)
(base / pt.FLAG_NAME).write_text("{}")
os.chmod(ro, 0o700)
import shutil; shutil.rmtree(ro, ignore_errors=True)

# ---- core picks the portable place at import (fresh interpreter)
T, home, base, rd = world()
pt.enable(base, home)
code = ("import sys; sys.path.insert(0, '/home/claude/stage/toolbox')\n"
        "from toolbox_app import core\n"
        "print(core.PORTABLE, core.DATA_DIR, core.CONFIG_PATH)\n"
        "core.save_config({'zz': 1}); print(core.load_config().get('zz'))\n")
env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), TOOLBOX_PORTABLE_DIR=str(base), DISPLAY=":99")
out = subprocess.run(["/usr/bin/python3.12", "-c", code], env=env, capture_output=True, text=True).stdout.split("\n")
pdata, pcfg = pt.portable_paths(base)
check("core: portable place", out[0] == f"True {pdata} {pcfg}", out)
check("core: saving goes next to the program", out[1] == "1" and json.loads(pcfg.read_text()).get("zz") == 1 and "zz" not in json.loads((home / ".toolbox_config.json").read_text()))
pt.disable(base, home)
out = subprocess.run(["/usr/bin/python3.12", "-c", code], env=env, capture_output=True, text=True).stdout.split("\n")
check("core: switch off -> user folder", out[0].startswith("False ") and str(home) in out[0], out)

print("ALL OK" if not fails else "FAILS: %s" % fails)
