import sys, ctypes
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import display_engine as de
from toolbox_app.display_engine import Mode
fails=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(f" {x}" if x and not c else ""))
    if not c: fails.append(n)
check("DEVMODEW is 220 bytes", ctypes.sizeof(de.DEVMODEW) == de.DEVMODE_SIZE, ctypes.sizeof(de.DEVMODEW))
check("DISPLAY_DEVICEW is 840 bytes (4-aligned)", ctypes.sizeof(de.DISPLAY_DEVICEW) == de.DISPLAY_DEVICE_SIZE, ctypes.sizeof(de.DISPLAY_DEVICEW))
F = de.DEVMODEW
off = lambda n: getattr(F, n).offset
check("field offsets", off("dmFields") == 72 and off("dmPositionX") == 76 and off("dmColor") == 92 and off("dmFormName") == 102
      and off("dmBitsPerPel") == 168 and off("dmPelsWidth") == 172 and off("dmPelsHeight") == 176 and off("dmDisplayFrequency") == 184, [off(n) for n in ("dmFields","dmPositionX","dmColor","dmFormName","dmBitsPerPel","dmPelsWidth","dmPelsHeight","dmDisplayFrequency")])
check("blank sets dmSize", de._blank().dmSize == 220)
dm = de._blank(); dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency, dm.dmBitsPerPel = 1920, 1080, 144, 32
check("mode_of", de._mode_of(dm) == Mode(1920, 1080, 144, 32))
try: de.WinBackend(); ok = False
except de.DisplayError as e: ok = "only works on Windows" in str(e)
if sys.platform != "win32": check("WinBackend refuses off Windows", ok)
modes = [Mode(1920,1080,60,32), Mode(1920,1080,144,32), Mode(1920,1080,60,16), Mode(1920,1080,60,32), Mode(1280,720,60,32),
         Mode(800,600,60,32), Mode(320,200,60,32), Mode(2560,1440,165,32), Mode(2560,1440,60,32), Mode(1920,1200,60,32), Mode(1280,720,1,32)]
c = de.clean_modes(modes)
check("clean: no dupes, no 16-bit, no tiny, sorted", [(m.width, m.height, m.hz) for m in c] == [(2560,1440,165),(2560,1440,60),(1920,1200,60),(1920,1080,144),(1920,1080,60),(1280,720,60),(800,600,60)], c)
check("clean keeps low colour if that is all there is", len(de.clean_modes([Mode(1024,768,60,16), Mode(800,600,60,8)])) == 2)
check("resolutions", de.resolutions(c) == [(2560,1440),(1920,1200),(1920,1080),(1280,720),(800,600)])
check("rates", de.rates_for(c, 1920, 1080) == [144, 60] and de.rates_for(c, 5, 5) == [])
check("find_mode", de.find_mode(c, 1920, 1080, 144) == Mode(1920,1080,144,32) and de.find_mode(c, 1920, 1080, 75) is None)
check("describe/short", de.describe(Mode(1920,1080,144,32)) == "1920 × 1080 @ 144 Hz" and de.short(Mode(1920,1080,144,32)) == "1920×1080 @ 144")
favs = []
check("add favorite once", de.add_favorite(favs, Mode(1920,1080,144,32)) and not de.add_favorite(favs, Mode(1920,1080,144,24)) and len(favs) == 1)
check("valid_favorite", de.valid_favorite(favs[0]) and not de.valid_favorite({"width": "x"}) and not de.valid_favorite(None) and not de.valid_favorite({"width": 10, "height": 10, "hz": 60}) and not de.valid_favorite({"width": 800}))
class B:
    def __init__(s, code): s.code = code; s.calls = []
    def apply(s, dev, mode, persist): s.calls.append((dev, mode, persist)); return s.code
b = B(0); de.apply_mode(b, "D1", c[0], True); check("apply_mode passes through", b.calls == [("D1", c[0], True)])
for code in (de.DISP_BADMODE, de.DISP_RESTART, de.DISP_FAILED, -99):
    try: de.apply_mode(B(code), "D", c[0]); ok = False
    except de.DisplayError as e: ok = len(str(e)) > 10
    check(f"error code {code}", ok)
# ---- WinBackend logic against a fake user32
class FakeUser32:
    def __init__(s):
        s.table = [Mode(1920,1080,60,32), Mode(1920,1080,144,32), Mode(1280,720,60,32)]
        s.cur = Mode(1920,1080,60,32); s.changes = []
    def _fill(s, dm, m):
        dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency, dm.dmBitsPerPel = m
        dm.dmFields = 0x20
    def EnumDisplaySettingsW(s, dev, n, ref):
        dm = ref._obj
        if dev == "bad": return 0
        if n == de.ENUM_CURRENT_SETTINGS: s._fill(dm, s.cur); return 1
        if n < len(s.table): s._fill(dm, s.table[n]); return 1
        return 0
    def ChangeDisplaySettingsExW(s, dev, ref, hwnd, flags, lparam):
        dm = ref._obj; m = Mode(dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency, dm.dmBitsPerPel)
        s.changes.append((dev, m, flags, dm.dmFields))
        if flags == de.CDS_TEST: return 0 if m in s.table else de.DISP_BADMODE
        return 0
    def EnumDisplayDevicesW(s, dev, n, ref, flags):
        dd = ref._obj
        def put(arr, text):
            for i, ch in enumerate(text): arr[i] = ord(ch)
            arr[len(text)] = 0
        if dev is None:
            rows = [("\\\\.\\DISPLAY1", "NVIDIA GPU", 0x5), ("\\\\.\\DISPLAY2", "NVIDIA GPU", 0x1), ("\\\\.\\DISPLAY3", "off", 0x0), ("\\\\.\\DISPLAY4", "mirror", 0x9)]
            if n >= len(rows): return 0
            put(dd.DeviceName, rows[n][0]); put(dd.DeviceString, rows[n][1]); dd.StateFlags = rows[n][2]; return 1
        if n == 0 and dev.endswith("DISPLAY1"): put(dd.DeviceString, "Dell U2723QE"); return 1
        return 0
wb = de.WinBackend.__new__(de.WinBackend); wb.user32 = FakeUser32()
mons = wb.monitors()
check("monitors: attached non-mirror only, with monitor names", mons == [{"id": "\\\\.\\DISPLAY1", "name": "Dell U2723QE", "primary": True}, {"id": "\\\\.\\DISPLAY2", "name": "NVIDIA GPU", "primary": False}], mons)
check("modes enumerated", wb.modes("x") == wb.user32.table)
check("current", wb.current("x") == Mode(1920,1080,60,32))
try: wb.current("bad"); ok = False
except de.DisplayError: ok = True
check("current failure raises", ok)
check("apply tests first then temporary", wb.apply("x", Mode(1920,1080,144,32), False) == 0 and [c[2] for c in wb.user32.changes] == [de.CDS_TEST, 0])
wb.user32.changes.clear()
check("apply persist uses UPDATEREGISTRY", wb.apply("x", Mode(1280,720,60,32), True) == 0 and [c[2] for c in wb.user32.changes] == [de.CDS_TEST, de.CDS_UPDATEREGISTRY])
check("fields include size+rate+bpp and keep position", wb.user32.changes[0][3] & (de.DM_PELSWIDTH|de.DM_PELSHEIGHT|de.DM_DISPLAYFREQUENCY|de.DM_BITSPERPEL|0x20) == (de.DM_PELSWIDTH|de.DM_PELSHEIGHT|de.DM_DISPLAYFREQUENCY|de.DM_BITSPERPEL|0x20))
wb.user32.changes.clear()
check("unsupported mode is refused by the test and never applied", wb.apply("x", Mode(1600,900,60,32), True) == de.DISP_BADMODE and all(c[2] == de.CDS_TEST for c in wb.user32.changes))
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
