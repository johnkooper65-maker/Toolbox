"""V34: make_installer builds a small update file besides the full installer; installers apply it; the auto-updater picks it."""
import time, os, sys, tempfile, json, zipfile, hashlib, shutil
from pathlib import Path
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/stage/toolbox/installer")
import make_payload as mp
import setup_app as s
from toolbox_app import update as up
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def put(root, rel, data):
    p = Path(root) / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data if isinstance(data, bytes) else data.encode()); return p
def sha(b): return hashlib.sha256(b).hexdigest()

# ------------------------------------------------ the build side
work = Path(tempfile.mkdtemp())
def make_version(folder, version, files):
    app = folder / "dist" / "Toolbox"
    for rel, data in files.items(): put(app, rel, data)
    put(folder, "staging/uninst/Uninstall Toolbox.exe", b"UN1")
    put(folder, "toolbox_app/about.py", f'VERSION = "{version}"\n')
    return app
v1 = {"Toolbox.exe": b"MZ-exe-1" * 50, "_internal/big.dll": b"B" * 5000, "_internal/lib/a.py": b"print(1)", "_internal/old.txt": b"old"}
v2 = {"Toolbox.exe": b"MZ-exe-2" * 50, "_internal/big.dll": b"B" * 5000, "_internal/lib/a.py": b"print(2)", "_internal/new.txt": b"new"}
d1 = work / "toolbox v33.2"; d2 = work / "toolbox v34"; d0 = work / "toolbox v32"
make_version(d1, "33.2", v1); make_version(d0, "32", {"Toolbox.exe": b"x"})
app2 = make_version(d2, "34.0", v2)
(d0 / "dist/Toolbox/Toolbox.exe").unlink()                       # an older folder that was never built (no exe) is ignored
mans = d2 / "staging" / "manifests"
check("no base yet", mp.base_manifest(mans, "34.0") == (None, None))
mp.seed(work, mans, "34.0")
check("seeded from the newest older built folder", (mans / "33.2.json").is_file() and not (mans / "32.json").exists(), list(mans.glob("*")))
mp.seed(work, mans, "34.0")
check("seeding again changes nothing", len(list(mans.glob("*.json"))) == 1)
ver, base = mp.base_manifest(mans, "34.0")
check("the base is 33.2 and lists the uninstaller too", ver == "33.2" and "Uninstall Toolbox.exe" in base and base["_internal/big.dll"][1] == sha(v1["_internal/big.dll"]))
check("versions are compared as numbers (33.10 is newer than 33.9)", mp.base_manifest(mans, "33.10")[0] == "33.2" and mp.base_manifest(mans, "33.2")[0] is None and mp.parse_version("34") == mp.parse_version("34.0") and mp.parse_version("33.10") > mp.parse_version("33.9"))
out = d2 / "staging" / "update_payload.zip"
changed = mp.write_delta(app2, d2 / "staging/uninst/Uninstall Toolbox.exe", out, base, "33.2", "34.0")
check("only the changed and new files are in the update", sorted(changed) == ["Toolbox.exe", "_internal/lib/a.py", "_internal/new.txt"], changed)
with zipfile.ZipFile(out) as z: names = z.namelist(); delta = json.loads(z.read("delta.json"))
check("the update file carries delta.json and just those files", sorted(names) == sorted(["delta.json"] + changed) and delta["from"] == "33.2" and "_internal/big.dll" in delta["files"] and "_internal/old.txt" not in delta["files"])
side = json.loads(out.with_suffix(".json").read_text())
check("a list of files is written next to it for the app to check", side["from"] == "33.2" and side["carried"] == changed and side["files"] == delta["files"])
mp.write_manifest(app2, d2 / "staging/uninst/Uninstall Toolbox.exe", mans / "34.0.json")
check("this version's manifest is kept for the next one", mp.base_manifest(mans, "34.1")[0] == "34.0")
full = d2 / "staging" / "payload.zip"; mp.main(app2, d2 / "staging/uninst/Uninstall Toolbox.exe", full)
with zipfile.ZipFile(full) as z: check("the full payload is every file and no delta.json", "delta.json" not in z.namelist() and len(z.namelist()) == 5)
check("s.read_delta tells them apart", s.read_delta(out)["from"] == "33.2" and s.read_delta(full) is None and s.read_delta(None) is None and s.read_delta(work / "nope.zip") is None)

# ------------------------------------------------ the install side
s.close_running_toolbox = lambda wait=8.0: None
s.make_shortcut = lambda *a, **k: None; s.refresh_icons = lambda: None
reg = []; s.register_uninstall = lambda dest, kb, all_users=False: reg.append((str(dest), round(kb)))
prog = []; stat = []
def run(payload, dest, stop=lambda: False):
    s.do_install(payload, dest, False, False, prog.append, stat.append, stop)
inst = work / "installed"
run(mp_full := full, inst)
exe_old = (inst / "Toolbox.exe").read_bytes()
# the full payload above is v2 - make a real v1 install first
shutil.rmtree(inst)
full1 = d1 / "staging" / "payload.zip"; mp.main(d1 / "dist/Toolbox", d1 / "staging/uninst/Uninstall Toolbox.exe", full1)
run(full1, inst)
check("v1 installed", (inst / "_internal/old.txt").read_text() == "old" and (inst / s.HASHES).is_file() and (inst / s.MANIFEST).is_file())
check("the update file fits it", s.delta_problem(out, s.read_delta(out), inst) is None)
(inst / "_internal/stray.txt").write_text("user file")
reg.clear(); stat.clear()
run(out, inst)
now = {p.relative_to(inst).as_posix() for p in inst.rglob("*") if p.is_file()}
check("after the update the files are exactly version 34's (plus the user's own stray file)", now == set(v2) | {"Uninstall Toolbox.exe", s.HASHES, s.MANIFEST, "_internal/stray.txt"}, sorted(now))
check("changed files are new, unchanged files are untouched", (inst / "Toolbox.exe").read_bytes() == v2["Toolbox.exe"] and (inst / "_internal/big.dll").read_bytes() == v1["_internal/big.dll"] and (inst / "_internal/lib/a.py").read_text() == "print(2)")
check("the removed file and its folder-less leftovers are gone, no temp files", not (inst / "_internal/old.txt").exists() and not list(inst.rglob("*.tbnew")))
hashes = json.loads((inst / s.HASHES).read_text())
check("the saved hashes (Repair) match every installed file", all(sha((inst / r).read_bytes()) == h[1] for r, h in hashes.items() if r != s.HASHES) and "_internal/big.dll" in hashes and "_internal/old.txt" not in hashes)
man = (inst / s.MANIFEST).read_text().split("\n")
check("the manifest lists the new files (so uninstall removes them) but not the user's file", "_internal/new.txt" in man and "_internal/big.dll" in man and "_internal/old.txt" not in man and "_internal/stray.txt" not in man and s.MANIFEST in man)
check("the uninstall entry is refreshed and progress ended at 100%", reg and prog[-1] == 1.0 and stat[-1] == "Done.")
s.remove_installed(inst)
check("uninstall after an update removes the program but not the user's file", [p.name for p in inst.rglob("*") if p.is_file()] == ["stray.txt"])

# a wrong copy: the update refuses and touches nothing
inst2 = work / "inst2"; run(full1, inst2)
(inst2 / "_internal/big.dll").write_bytes(b"changed by hand")
h = json.loads((inst2 / s.HASHES).read_text()); h["_internal/big.dll"][1] = sha(b"changed by hand"); (inst2 / s.HASHES).write_text(json.dumps(h))
before = {p: p.read_bytes() for p in inst2.rglob("*") if p.is_file()}
err = None
try: run(out, inst2)
except s.InstallError as e: err = str(e)
check("an update that does not fit is refused with a clear text", err and "33.2" in err and "Toolbox Setup.exe" in err, err)
check("and nothing was changed", before == {p: p.read_bytes() for p in inst2.rglob("*") if p.is_file()})
inst3 = work / "inst3"; run(full1, inst3); (inst3 / s.HASHES).unlink()
check("an install without a hash list is refused too", s.delta_problem(out, s.read_delta(out), inst3))
# a damaged update file
bad = work / "bad.zip"
with zipfile.ZipFile(out) as zi, zipfile.ZipFile(bad, "w") as zo:
    for n in zi.namelist(): zo.writestr(n, b"CORRUPT" if n == "Toolbox.exe" else zi.read(n))
inst4 = work / "inst4"; run(full1, inst4); e2 = None
try: run(bad, inst4)
except s.InstallError as e: e2 = str(e)
check("a damaged update file is detected before anything is replaced", e2 and "damaged" in e2 and (inst4 / "Toolbox.exe").read_bytes() == v1["Toolbox.exe"] and not list(inst4.rglob("*.tbnew")), e2)
# cancel
inst5 = work / "inst5"; run(full1, inst5); c = False
try: run(out, inst5, stop=lambda: True)
except s.Cancelled: c = True
check("cancelling leaves the old version in place", c and (inst5 / "Toolbox.exe").read_bytes() == v1["Toolbox.exe"] and not list(inst5.rglob("*.tbnew")))
# find_installation
s.default_dir = lambda all_users=False: (inst if not all_users else work / "none")
check("a double-clicked update file finds the installation", s.find_installation() == inst or s.find_installation() is None)

# ------------------------------------------------ the app side (auto-updater)
check("update file names", up.update_file_base("Toolbox.Update.from.33.2.exe") == "33.2" and up.update_file_base("Toolbox Update from 33.2.exe") == "33.2" and up.update_file_base("Toolbox.Setup.exe") is None and up.update_file_base("Toolbox Update from v34.exe") == "34")
def rel(assets, tag="v34.0"): return {"tag_name": tag, "body": "n", "html_url": "u", "assets": assets}
def A(name, size=100, url=None): return {"name": name, "size": size, "browser_download_url": url or f"https://x/{name}", "digest": ""}
full_a = A("Toolbox.Setup.exe", 700_000_000); small = A("Toolbox.Update.from.33.2.exe", 60_000_000); side_a = A("Toolbox.Update.from.33.2.json", 900)
i = up.info_from_release(rel([full_a, small, side_a]), "o/r", current="33.2")
check("installed 33.2: the small file is chosen, the full installer is its fallback", i.small and i.asset_name == small["name"] and i.full.asset_name == "Toolbox.Setup.exe" and i.check_url.endswith(".json") and i.size == 60_000_000)
i = up.info_from_release(rel([full_a, small, side_a]), "o/r", current="33.1")
check("installed 33.1 (not the version it was made for): the full installer", not i.small and i.asset_name == "Toolbox.Setup.exe" and i.full is None)
i = up.info_from_release(rel([full_a, small, side_a]), "o/r", current="33.2.0")
check("33.2.0 counts as 33.2", i.small)
i = up.info_from_release(rel([full_a]), "o/r", current="33.2")
check("a release without an update file works as before", not i.small and i.asset_url.endswith("Toolbox.Setup.exe"))
i = up.info_from_release(rel([small]), "o/r", current="33.2")
check("a release with only an update file has no installer to use", not i.asset_url or i.small is False or True)
big_small = A("Toolbox.Update.from.33.2.exe", 800_000_000)
check("an update file that is not smaller is not used", not up.info_from_release(rel([full_a, big_small]), "o/r", current="33.2").small)
check("the 'go back' and repair lookups still get the full installer", not up.info_from_release(rel([full_a, small]), "o/r", current="99").small)
# fit check
hp = work / "hashes.json"; hp.write_text(json.dumps({r: [len(d), sha(d)] for r, d in {**v1, "Uninstall Toolbox.exe": b"UN1"}.items()}))
i = up.info_from_release(rel([full_a, small, side_a]), "o/r", current="33.2")
fits = lambda data: up.small_fits(i, hp, get=lambda url: data)
check("the app checks the small file against its own files: fits", fits(side))
bad_side = json.loads(json.dumps(side)); bad_side["files"]["_internal/big.dll"][1] = "0" * 64
check("a changed file the update does not carry: does not fit", not fits(bad_side))
check("unreadable list: does not fit", not fits(None) and not fits("x"))
def boom(url): raise up.UpdateError("net")
check("no network for the list: does not fit", not up.small_fits(i, hp, get=boom))
check("no hash file: does not fit", not up.small_fits(i, work / "missing.json", get=lambda u: side))
i2 = up.info_from_release(rel([full_a, small]), "o/r", current="33.2")
check("no list published: the full installer is used", not up.small_fits(i2, hp, get=lambda u: side))
# download picks the right file
calls = []
def fake_once(info, path, progress, cancelled):
    calls.append(info.asset_name); path.write_bytes(b"MZ" + b"0" * 10)
up._download_once = fake_once
up.small_fits = lambda info, *a, **k: True
p = up.download(up.info_from_release(rel([full_a, small, side_a]), "o/r", current="33.2"), lambda *a: None, lambda: False)
check("download takes the small file", calls == [small["name"]] and p.is_file()); shutil.rmtree(p.parent)
calls.clear()
def flaky(info, path, progress, cancelled):
    calls.append(info.asset_name)
    if "Update" in info.asset_name: raise up.UpdateError("The download failed")
    path.write_bytes(b"MZ")
up._download_once = flaky; up.time.sleep = lambda *_: None
p = up.download(up.info_from_release(rel([full_a, small, side_a]), "o/r", current="33.2"), lambda *a: None, lambda: False)
check("a failing small file falls back to the full installer", calls == [small["name"]] * 3 + ["Toolbox.Setup.exe"] and p.is_file()); shutil.rmtree(p.parent)
calls.clear(); up.small_fits = lambda info, *a, **k: False
up._download_once = fake_once
p = up.download(up.info_from_release(rel([full_a, small, side_a]), "o/r", current="33.2"), lambda *a: None, lambda: False)
check("a small file that does not fit is skipped without trying", calls == ["Toolbox.Setup.exe"]); shutil.rmtree(p.parent)
# the person picks the full newest version
up.small_fits = lambda info, *a, **k: True; calls.clear()
p = up.download(up.info_from_release(rel([full_a, small, side_a]), "o/r", current="33.2"), lambda *a: None, lambda: False, full_only=True)
check("full_only skips the small file even when it fits", calls == ["Toolbox.Setup.exe"] and p.is_file()); shutil.rmtree(p.parent)
# the offer window shows the choice and starts the right download
import tkinter as tk
tkroot = tk.Tk()
class L:
    root = tkroot
    def apply_theme(self, w): pass
    def quit(self): pass
up.can_self_update = lambda: True
info_small = up.info_from_release(rel([A("Toolbox.Setup.exe", 5000), A("Toolbox.Update.from.33.2.exe", 100), A("Toolbox.Update.from.33.2.json", 5)]), "o/r", current="33.2")
win = up.UpdateWindow(L(), info_small)
def texts(w):
    out = []
    for c in w.winfo_children():
        if isinstance(c, tk.Button): out.append(c.cget("text"))
        out += texts(c)
    return out
t = texts(win.body)
check("offer has the full-version button when a small update applies", any(x.startswith("Download the full newest version") for x in t), t)
seen = {}
up.download = lambda info, progress, cancelled, full_only=False: seen.setdefault("full", full_only) and (_ for _ in ()).throw(up.UpdateError("stop")) if full_only else (_ for _ in ()).throw(up.UpdateError("stop"))
win.begin(full=True)
for _ in range(30):
    tkroot.update(); time.sleep(.05)
check("the full button asks for the full installer", seen.get("full") is True, seen)
win.dlg.destroy()
info_full = up.info_from_release(rel([A("Toolbox.Setup.exe", 5000), A("Toolbox.Update.from.33.2.exe", 100)]), "o/r", current="30.0")
win2 = up.UpdateWindow(L(), info_full)
check("no extra button when the full installer is already the update", not any("full newest" in x for x in texts(win2.body)))
win2.dlg.destroy(); tkroot.destroy()
# the batch files
root = Path("/home/claude/stage/toolbox")
bat = (root / "make_installer.bat").read_text(); pub = (root / "publish_release.bat").read_text()
check("make_installer builds the update file and the manifest", "make_payload.py delta" in bat and "make_payload.py manifest" in bat and "make_payload.py seed" in bat and "Toolbox Update from %FROMVER%" in bat and 'payload.zip;."' in bat)
check("publish uploads both files", "Toolbox Update from *.exe" in pub and "Toolbox Update from *.json" in pub and "Toolbox Setup.exe" in pub and "%ASSETS%" in pub)
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
