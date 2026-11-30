import os, sys, tempfile
os.environ["HOME"] = tempfile.mkdtemp(); sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import system
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
class Key:
    def __init__(s, vals): s.v = vals
    def __enter__(s): return s
    def __exit__(s, *a): pass
class FakeReg:
    HKEY_CURRENT_USER = 1; KEY_READ = 1; KEY_SET_VALUE = 2; REG_DWORD = 4
    def __init__(s, entries): s.entries = entries
    def OpenKey(s, base, name="", res=0, acc=0):
        if base == 1: return Key(None)
        return Key(s.entries[name])
    def EnumKey(s, k, i):
        names = list(s.entries)
        if i >= len(names): raise OSError
        return names[i]
    def QueryValueEx(s, k, n):
        if n not in k.v: raise OSError
        return (k.v[n], 1)
    def SetValueEx(s, k, n, r, t, v): k.v[n] = v
r = FakeReg({"1": {"ExecutablePath": "C:\\x\\other.exe", "IsPromoted": 0},
             "2": {"ExecutablePath": "c:\\APP\\Toolbox.exe"},
             "3": {"ExecutablePath": "C:\\app\\toolbox.exe", "IsPromoted": 1}})
import ntpath
exe = "/app/Toolbox.exe"
r.entries = {"1": {"ExecutablePath": "/x/other.exe", "IsPromoted": 0}, "2": {"ExecutablePath": "/APP/toolbox.exe"}, "3": {"ExecutablePath": "/app/Toolbox.exe", "IsPromoted": 1}}
# normcase on linux keeps case: use exact-case entry
r.entries["2"]["ExecutablePath"] = "/app/Toolbox.exe"; r.entries["3"]["IsPromoted"] = 0
n = system.promote_tray_icon(exe=exe, winreg_mod=r)
check("ours promoted (both entries for our exe)", n == 2 and r.entries["2"]["IsPromoted"] == 1 and r.entries["3"]["IsPromoted"] == 1, n)
check("others untouched", r.entries["1"]["IsPromoted"] == 0)
check("second run changes nothing", system.promote_tray_icon(exe=exe, winreg_mod=r) == 0)
class NoReg(FakeReg):
    def OpenKey(s, *a, **k): raise OSError
check("old Windows without the list: no crash", system.promote_tray_icon(exe=exe, winreg_mod=NoReg({})) == 0)
check("not on Windows: nothing", system.promote_tray_icon() == 0)
print("ALL OK" if not fails else fails)
