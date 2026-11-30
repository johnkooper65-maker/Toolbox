import os, sys, tempfile, time, zipfile, subprocess
from pathlib import Path
home = tempfile.mkdtemp(); os.environ["HOME"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/stage/toolbox/installer")
import setup_app as s
work = Path(tempfile.mkdtemp())
payload = work / "payload.zip"
with zipfile.ZipFile(payload, "w") as z:
    z.writestr("Toolbox.exe", "NEW"); z.writestr("lib/a.dll", "NEWLIB"); z.writestr("Uninstall Toolbox.exe", "U")
dest = work / "Toolbox"; (dest / "lib").mkdir(parents=True)
(dest / "Toolbox.exe").write_text("OLD"); (dest / "lib" / "old.dll").write_text("x"); (dest / "mine.txt").write_text("keep")
(dest / s.MANIFEST).write_text("\n".join(["Toolbox.exe", "lib/old.dll", s.MANIFEST]))
s.find_resource = lambda name: payload if name == "payload.zip" else None
made = []; s.make_shortcut = lambda lnk, *a: made.append(Path(lnk).name)
s.register_uninstall = lambda *a: None
# existing shortcut: only the start-menu one
desk = work / "Desktop"; sm = work / "Start"; sm.mkdir(parents=True); desk.mkdir()
s.shortcut_paths = lambda: {"desktop": desk / "Toolbox.lnk", "startmenu": sm / "Toolbox.lnk"}
(sm / "Toolbox.lnk").write_text("x")
launched = []
class FakePopen:
    def __init__(self, args, **kw): launched.append(args)
s.subprocess.Popen = FakePopen
# the old Toolbox "holds" a file for 1.2 s, as if still shutting down
real_remove = s.remove_installed; t0 = time.time(); calls = []
def slow_remove(d):
    calls.append(1)
    if time.time() - t0 < 1.2: raise PermissionError("in use")
    return real_remove(d)
s.remove_installed = slow_remove

app = s.Installer(update_dest=str(dest))
end = time.time() + 8
try:
    while time.time() < end: app.update(); time.sleep(.03)
except Exception: pass          # window destroyed = finished
print("remove attempts:", len(calls))
assert (dest / "Toolbox.exe").read_text() == "NEW" and (dest / "lib" / "a.dll").exists() and not (dest / "lib" / "old.dll").exists()
assert (dest / "mine.txt").read_text() == "keep"
assert made == ["Toolbox.lnk"] and len(made) == 1, made     # only the start-menu shortcut recreated
assert launched and launched[0][0] == str(dest / "Toolbox.exe"), launched
print("update mode OK, relaunched:", launched[0][0] == str(dest / "Toolbox.exe"))

# main() routing
args = []
class FI:
    def __init__(self, update_dest=None): args.append(update_dest)
    def mainloop(self): pass
s.Installer = FI; s.main(["--update", "C:/x"]); assert args == ["C:/x"]; print("routing OK")
