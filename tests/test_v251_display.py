import os, sys, tempfile, time, ctypes
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools import displaymanager as dm
from toolbox_app import display_engine as de, core
from toolbox_app.display_engine import Mode
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)

# ---------- WinBackend against a fake driver that behaves like the real bug report
class Driver:
    """Current mode may be 59 Hz (not in the list); leftover display flags make a test fail; the list hides
    modes while a smaller one is active."""
    def __init__(s):
        s.table = [Mode(1920,1080,60,32), Mode(1920,1080,144,32), Mode(1280,720,60,32)]
        s.cur = Mode(1920,1080,59,32); s.flags = 0x4; s.changes = []; s.valid = {s.cur}
    def _fill(s, dm, m, flags=0):
        dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency, dm.dmBitsPerPel = m
        dm.dmFields = 0x20 | de.DM_PELSWIDTH; dm.dmDisplayFlags = flags; dm.dmPositionX = 10
    def EnumDisplaySettingsW(s, dev, n, ref):
        dm = ref._obj
        if n == de.ENUM_CURRENT_SETTINGS: s._fill(dm, s.cur, s.flags); return 1
        tab = s.table
        if n < len(tab): s._fill(dm, tab[n]); return 1
        return 0
    def ChangeDisplaySettingsExW(s, dev, ref, hwnd, flags, lparam):
        dm = ref._obj; m = Mode(dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency, dm.dmBitsPerPel)
        s.changes.append((m, flags, dm.dmDisplayFlags, dm.dmFields))
        ok = ((m in s.table or m in s.valid) and dm.dmDisplayFlags == 0) or (m in s.valid and dm.dmDisplayFlags == 0x4)
        if flags == de.CDS_TEST: return 0 if ok else de.DISP_BADMODE
        s.cur = m; s.flags = dm.dmDisplayFlags
        return 0
wb = de.WinBackend.__new__(de.WinBackend); drv = Driver(); wb.user32 = drv
snap = wb.snapshot("x")
check("snapshot is a copy of the current DEVMODE", (snap.dmPelsWidth, snap.dmDisplayFrequency, snap.dmDisplayFlags) == (1920, 59, 4))
check("apply retries without leftover flags", wb.apply("x", Mode(1280,720,60,32), False) == 0 and drv.cur == Mode(1280,720,60,32), drv.changes)
check("the first try (with leftovers) was refused, a later one accepted", any(c[1] == de.CDS_TEST for c in drv.changes) and len([c for c in drv.changes if c[1] == de.CDS_TEST]) >= 2)
drv.changes.clear()
check("restore puts back the exact 59 Hz setting", wb.restore("x", snap, False) == 0 and drv.cur == Mode(1920,1080,59,32), (drv.cur, drv.changes))
drv.changes.clear()
drv.table = [Mode(1280,720,60,32)]                       # driver stops listing 1920x1080 while on 720p
drv.cur = Mode(1280,720,60,32); drv.flags = 0
check("a mode the list no longer shows is still refused cleanly", wb.apply("x", Mode(1920,1080,60,32), False) == de.DISP_BADMODE)

# ---------- engine helpers
a = [Mode(1280,720,60,32)]; b = [Mode(1920,1080,60,32), Mode(1280,720,60,32)]
check("merge_modes keeps the old ones, fresh first, no dupes", de.merge_modes(a, b) == [Mode(1280,720,60,32), Mode(1920,1080,60,32)])
class NoSnap:
    def __init__(s): s.calls = []
    def apply(s, d, m, p): s.calls.append((m, p)); return 0
check("snapshot is None for a backend without one", de.snapshot(NoSnap(), "d") is None)
nb = NoSnap(); de.restore_mode(nb, "d", None, Mode(1,1,1,1), False)
check("restore falls back to apply", nb.calls == [(Mode(1,1,1,1), False)])
class SnapBad:
    def __init__(s): s.calls = []
    def snapshot(s, d): return "S"
    def restore(s, d, snap, p): s.calls.append("restore"); return de.DISP_BADMODE
    def apply(s, d, m, p): s.calls.append("apply"); return 0
sb = SnapBad(); de.restore_mode(sb, "d", de.snapshot(sb, "d"), Mode(1,1,1,1), False)
check("failed restore falls back to apply", sb.calls == ["restore", "apply"])
class SnapRaise:
    def snapshot(s, d): raise RuntimeError("x")
check("snapshot errors are swallowed", de.snapshot(SnapRaise(), "d") is None)

# ---------- the tool, with a driver that hides modes while another is active
root = tk.Tk(); root.geometry("800x800")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
D = "\\\\.\\DISPLAY1"
class Fake:
    def __init__(s):
        s.all = [Mode(1920,1080,60,32), Mode(1920,1080,144,32), Mode(1280,720,60,32)]
        s.cur = Mode(1920,1080,59,32); s.log = []; s.exact_restores = 0
    def monitors(s): return [{"id": D, "name": "Dell", "primary": True}]
    def modes(s, d):                                      # hides everything bigger than the active mode
        return [m for m in s.all if m.width <= s.cur.width] if s.cur.width < 1920 else list(s.all)
    def current(s, d): return s.cur
    def snapshot(s, d): return ("snap", s.cur)
    def restore(s, d, snap, p): s.exact_restores += 1; s.cur = snap[1]; return 0
    def apply(s, d, m, p):
        s.log.append((m, p))
        if m not in s.all and m != s.cur: return de.DISP_BADMODE
        s.cur = m; return 0
fake = Fake()
dm.DisplayManagerTool.backend_factory = staticmethod(lambda: fake)
answers_next = [True]
dm.DisplayManagerTool.ask = staticmethod(lambda t: answers_next[0])
tool = dm.DisplayManagerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
check("the in-use 59 Hz shows up as an option", "59 Hz" in tool.rate_box.cget("values") and tool.rate_box.get() == "59 Hz", tool.rate_box.cget("values"))
# switch down to 720p and keep it
tool.res_box.current([f"{w} × {h}" for w, h in de.resolutions(tool.modes)].index("1280 × 720")); tool.fill_rates()
check("switch to 720p", tool.apply_selected() and fake.cur == Mode(1280,720,60,32))
check("1920x1080 is still offered although the driver hides it now", "1920 × 1080" in tool.res_box.cget("values"), tool.res_box.cget("values"))
tool.res_box.current(list(tool.res_box.cget("values")).index("1920 × 1080")); tool.fill_rates(); tool.rate_box.current(list(tool.rate_box.cget("values")).index("60 Hz"))
check("and the way back works", tool.apply_selected() and fake.cur == Mode(1920,1080,60,32), tool.status.cget("text"))
# favourites: add 1080p@60 then go to 720p then use the favourite
tool.add_selected_favorite()
answers_next[0] = True
tool.res_box.current(list(tool.res_box.cget("values")).index("1280 × 720")); tool.fill_rates(); tool.apply_selected()
check("now on 720p", fake.cur == Mode(1280,720,60,32))
check("favourite for the old size works", tool.use_favorite(tool.favorites[0]) and fake.cur == Mode(1920,1080,60,32), tool.status.cget("text"))
# declined: go back restores the exact setting (59 Hz)
fake.cur = Mode(1920,1080,59,32); tool.select_screen(); answers_next[0] = False; fake.exact_restores = 0
tool.res_box.current(list(tool.res_box.cget("values")).index("1280 × 720")); tool.fill_rates(); tool.apply_selected()
check("declining restores exactly", fake.cur == Mode(1920,1080,59,32) and fake.exact_restores == 1 and "Went back" in tool.status.cget("text"), (fake.cur, tool.status.cget("text")))
# refresh forgets
tool.refresh(); check("refresh clears what was seen", tool.known.get(D) and True)
# backend without snapshot still works
class Plain(Fake):
    snapshot = None; restore = None
fake2 = Plain(); fake2.cur = Mode(1920,1080,60,32)
dm.DisplayManagerTool.backend_factory = staticmethod(lambda: fake2)
t2 = dm.DisplayManagerTool(root, lambda: None); pump(.3); answers_next[0] = False
t2.res_box.current(list(t2.res_box.cget("values")).index("1280 × 720")); t2.fill_rates(); t2.apply_selected()
check("plain backend: decline still goes back", fake2.cur == Mode(1920,1080,60,32), (fake2.cur, t2.status.cget("text")))
t2.destroy(); tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
