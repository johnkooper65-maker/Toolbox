"""Display Manager: list a screen's resolutions and refresh rates and switch between them (Windows).

The Windows calls live in WinBackend; everything else works on any backend with the same methods, so it can be
tested with a fake one:
    monitors()                 -> [{"id", "name", "primary"}]
    modes(dev)                 -> [Mode, ...]            every mode the screen supports
    current(dev)               -> Mode
    apply(dev, mode, persist)  -> int result code (0 = worked)
A change is first applied only for this session (persist=False); the tool keeps it (persist=True) once the person
confirms, and goes back to the earlier mode if they don't, so a bad mode can never leave a black screen.
"""
import ctypes
import sys
from collections import namedtuple

Mode = namedtuple("Mode", "width height hz bpp")

DISP_OK, DISP_RESTART, DISP_FAILED, DISP_BADMODE, DISP_NOTUPDATED, DISP_BADFLAGS, DISP_BADPARAM = 0, 1, -1, -2, -3, -4, -5
CDS_UPDATEREGISTRY, CDS_TEST = 0x1, 0x2
DM_BITSPERPEL, DM_PELSWIDTH, DM_PELSHEIGHT, DM_DISPLAYFREQUENCY = 0x40000, 0x80000, 0x100000, 0x400000
DM_POSITION = 0x20
ENUM_CURRENT_SETTINGS = 0xFFFFFFFF
MIN_WIDTH, MIN_HEIGHT = 640, 480

_MESSAGES = {
    DISP_RESTART: "Windows needs a restart before that setting works.",
    DISP_FAILED: "Windows could not switch to that setting.",
    DISP_BADMODE: "This screen does not support that setting.",
    DISP_NOTUPDATED: "Windows could not save that setting.",
    DISP_BADFLAGS: "Windows could not switch to that setting.",
    DISP_BADPARAM: "Windows could not switch to that setting.",
}


class DisplayError(Exception):
    pass


def describe(mode):
    return f"{mode.width} × {mode.height} @ {mode.hz} Hz"


def short(mode):
    return f"{mode.width}×{mode.height} @ {mode.hz}"


def clean_modes(modes):
    """The modes worth showing: 32-bit colour when there is any (else everything), no duplicates, no tiny
    sizes, biggest and fastest first."""
    modes = [m for m in modes if m.width >= MIN_WIDTH and m.height >= MIN_HEIGHT and m.hz >= 2]
    if any(m.bpp >= 32 for m in modes):
        modes = [m for m in modes if m.bpp >= 32]
    seen, out = set(), []
    for m in modes:
        key = (m.width, m.height, m.hz)
        if key not in seen:
            seen.add(key)
            out.append(m)
    out.sort(key=lambda m: (m.width * m.height, m.width, m.hz), reverse=True)
    return out


def resolutions(modes):
    """[(width, height)] biggest first."""
    seen, out = set(), []
    for m in modes:
        if (m.width, m.height) not in seen:
            seen.add((m.width, m.height))
            out.append((m.width, m.height))
    return out


def rates_for(modes, width, height):
    """The refresh rates a resolution offers, fastest first."""
    return sorted({m.hz for m in modes if (m.width, m.height) == (width, height)}, reverse=True)


def find_mode(modes, width, height, hz):
    for m in modes:
        if (m.width, m.height, m.hz) == (width, height, hz):
            return m
    return None


def favorite_key(fav):
    return (fav.get("width"), fav.get("height"), fav.get("hz"))


def valid_favorite(fav):
    try:
        return (isinstance(fav, dict) and int(fav["width"]) >= MIN_WIDTH and int(fav["height"]) >= MIN_HEIGHT
                and int(fav["hz"]) >= 2)
    except (KeyError, TypeError, ValueError):
        return False


def add_favorite(favs, mode):
    fav = {"width": int(mode.width), "height": int(mode.height), "hz": int(mode.hz)}
    if any(favorite_key(f) == favorite_key(fav) for f in favs):
        return False
    favs.append(fav)
    return True


def apply_mode(backend, dev, mode, persist=False):
    """Switch `dev` to `mode`. Raises DisplayError with a plain-words reason if Windows says no."""
    code = backend.apply(dev, mode, persist)
    if code != DISP_OK:
        raise DisplayError(_MESSAGES.get(code, "Windows could not switch to that setting."))


def merge_modes(fresh, known):
    """Modes Windows lists now plus ones it listed earlier this session (some drivers hide modes while a different
    one is active, which made the setting you just left look 'unsupported'). Fresh entries win."""
    return list(fresh) + [m for m in known if m not in fresh]


def snapshot(backend, dev):
    """The exact current setting as the backend remembers it (None when the backend cannot)."""
    fn = getattr(backend, "snapshot", None)
    if fn is None:
        return None
    try:
        return fn(dev)
    except Exception:                                           # noqa: BLE001
        return None


def restore_mode(backend, dev, snap, old, persist=False):
    """Go back to a setting. The exact saved setting is tried first (it is always valid, even when its numbers are
    not in the list, e.g. 59 Hz), then the plain mode."""
    fn = getattr(backend, "restore", None)
    if snap is not None and fn is not None:
        try:
            if fn(dev, snap, persist) == DISP_OK:
                return
        except Exception:                                       # noqa: BLE001
            pass
    apply_mode(backend, dev, old, persist)


# ------------------------------------------------------------------------------------------------ Windows
# WCHAR is always 2 bytes in Windows structs; ctypes' c_wchar is 4 bytes on some systems, so use 16-bit numbers
WCHARS32 = ctypes.c_uint16 * 32
WCHARS128 = ctypes.c_uint16 * 128


def wstr(chars):
    """Text from a WCHAR array (stops at the first 0)."""
    out = []
    for c in chars:
        if c == 0:
            break
        out.append(chr(c))
    return "".join(out)


class DEVMODEW(ctypes.Structure):
    _fields_ = [("dmDeviceName", WCHARS32), ("dmSpecVersion", ctypes.c_ushort),
                ("dmDriverVersion", ctypes.c_ushort), ("dmSize", ctypes.c_ushort), ("dmDriverExtra", ctypes.c_ushort),
                ("dmFields", ctypes.c_uint32),
                ("dmPositionX", ctypes.c_int32), ("dmPositionY", ctypes.c_int32),
                ("dmDisplayOrientation", ctypes.c_uint32), ("dmDisplayFixedOutput", ctypes.c_uint32),
                ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short), ("dmYResolution", ctypes.c_short),
                ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short),
                ("dmFormName", WCHARS32), ("dmLogPixels", ctypes.c_ushort),
                ("dmBitsPerPel", ctypes.c_uint32), ("dmPelsWidth", ctypes.c_uint32), ("dmPelsHeight", ctypes.c_uint32),
                ("dmDisplayFlags", ctypes.c_uint32), ("dmDisplayFrequency", ctypes.c_uint32),
                ("dmICMMethod", ctypes.c_uint32), ("dmICMIntent", ctypes.c_uint32), ("dmMediaType", ctypes.c_uint32),
                ("dmDitherType", ctypes.c_uint32), ("dmReserved1", ctypes.c_uint32), ("dmReserved2", ctypes.c_uint32),
                ("dmPanningWidth", ctypes.c_uint32), ("dmPanningHeight", ctypes.c_uint32)]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_uint32), ("DeviceName", WCHARS32), ("DeviceString", WCHARS128),
                ("StateFlags", ctypes.c_uint32), ("DeviceID", WCHARS128), ("DeviceKey", WCHARS128)]


DEVMODE_SIZE, DISPLAY_DEVICE_SIZE = 220, 840
ATTACHED, PRIMARY, MIRRORING = 0x1, 0x4, 0x8


def _blank():
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    return dm


def _mode_of(dm):
    return Mode(int(dm.dmPelsWidth), int(dm.dmPelsHeight), int(dm.dmDisplayFrequency), int(dm.dmBitsPerPel))


class WinBackend:
    """The real thing. Only works on Windows."""

    def __init__(self):
        if sys.platform != "win32":
            raise DisplayError("The Display Manager only works on Windows.")
        self.user32 = ctypes.windll.user32
        self.user32.EnumDisplaySettingsW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(DEVMODEW)]
        self.user32.EnumDisplaySettingsW.restype = ctypes.c_int
        self.user32.ChangeDisplaySettingsExW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(DEVMODEW), ctypes.c_void_p,
                                                         ctypes.c_uint32, ctypes.c_void_p]
        self.user32.ChangeDisplaySettingsExW.restype = ctypes.c_long
        self.user32.EnumDisplayDevicesW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(DISPLAY_DEVICEW),
                                                    ctypes.c_uint32]
        self.user32.EnumDisplayDevicesW.restype = ctypes.c_int

    def monitors(self):
        out, i = [], 0
        while i < 32:
            dd = DISPLAY_DEVICEW()
            dd.cb = ctypes.sizeof(DISPLAY_DEVICEW)
            if not self.user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
                break
            i += 1
            if dd.StateFlags & ATTACHED and not dd.StateFlags & MIRRORING:
                mon = DISPLAY_DEVICEW()
                mon.cb = ctypes.sizeof(DISPLAY_DEVICEW)
                label = wstr(dd.DeviceString)
                if self.user32.EnumDisplayDevicesW(wstr(dd.DeviceName), 0, ctypes.byref(mon), 0) and wstr(mon.DeviceString):
                    label = wstr(mon.DeviceString)
                out.append({"id": wstr(dd.DeviceName), "name": label, "primary": bool(dd.StateFlags & PRIMARY)})
        return out

    def modes(self, dev):
        out, n = [], 0
        while n < 5000:
            dm = _blank()
            if not self.user32.EnumDisplaySettingsW(dev, n, ctypes.byref(dm)):
                break
            n += 1
            out.append(_mode_of(dm))
        return out

    def current(self, dev):
        dm = _blank()
        if not self.user32.EnumDisplaySettingsW(dev, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
            raise DisplayError("Windows would not tell the current setting of this screen.")
        return _mode_of(dm)

    def _enum_exact(self, dev, mode):
        """The driver's own DEVMODE for this mode, if it lists one."""
        n = 0
        while n < 5000:
            dm = _blank()
            if not self.user32.EnumDisplaySettingsW(dev, n, ctypes.byref(dm)):
                break
            n += 1
            if (int(dm.dmPelsWidth), int(dm.dmPelsHeight), int(dm.dmDisplayFrequency), int(dm.dmBitsPerPel)) == \
                    (int(mode.width), int(mode.height), int(mode.hz), int(mode.bpp)):
                return dm
        return None

    def _try(self, dev, dm, persist):
        test = int(self.user32.ChangeDisplaySettingsExW(dev, ctypes.byref(dm), None, CDS_TEST, None))
        if test != DISP_OK:
            return test
        flags = CDS_UPDATEREGISTRY if persist else 0
        return int(self.user32.ChangeDisplaySettingsExW(dev, ctypes.byref(dm), None, flags, None))

    def snapshot(self, dev):
        dm = _blank()
        if not self.user32.EnumDisplaySettingsW(dev, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
            raise DisplayError("Windows would not tell the current setting of this screen.")
        return dm

    def restore(self, dev, snap, persist):
        """Put back exactly the setting `snapshot` took."""
        return self._try(dev, snap, persist)

    def apply(self, dev, mode, persist):
        cur = _blank()
        if not self.user32.EnumDisplaySettingsW(dev, ENUM_CURRENT_SETTINGS, ctypes.byref(cur)):      # keep position etc.
            return DISP_FAILED
        numbers = DM_PELSWIDTH | DM_PELSHEIGHT | DM_DISPLAYFREQUENCY | DM_BITSPERPEL
        # 1. the current setting with the new numbers
        dm = _blank()
        ctypes.memmove(ctypes.byref(dm), ctypes.byref(cur), ctypes.sizeof(DEVMODEW))
        dm.dmPelsWidth, dm.dmPelsHeight = int(mode.width), int(mode.height)
        dm.dmDisplayFrequency, dm.dmBitsPerPel = int(mode.hz), int(mode.bpp)
        dm.dmFields |= numbers
        first = self._try(dev, dm, persist)
        if first == DISP_OK:
            return first
        # 2. the same, without leftovers of the earlier mode (stretch/centre flags, panning)
        dm2 = _blank()
        dm2.dmPositionX, dm2.dmPositionY = cur.dmPositionX, cur.dmPositionY
        dm2.dmPelsWidth, dm2.dmPelsHeight = int(mode.width), int(mode.height)
        dm2.dmDisplayFrequency, dm2.dmBitsPerPel = int(mode.hz), int(mode.bpp)
        dm2.dmFields = numbers | DM_POSITION
        if self._try(dev, dm2, persist) == DISP_OK:
            return DISP_OK
        # 3. the driver's own entry for that mode
        exact = self._enum_exact(dev, mode)
        if exact is not None:
            exact.dmPositionX, exact.dmPositionY = cur.dmPositionX, cur.dmPositionY
            exact.dmFields |= DM_POSITION
            if self._try(dev, exact, persist) == DISP_OK:
                return DISP_OK
        return first


def default_backend():
    return WinBackend()
