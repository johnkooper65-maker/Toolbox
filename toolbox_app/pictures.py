"""'Surprise me': a random picture from the person's Pictures library, for the menu background.

The Pictures folder is asked from Windows itself (people move it to another drive or into OneDrive), with
the usual places as a fall-back. The picking is plain Python so it can be tested without Windows."""
import os
import random
import sys
from pathlib import Path

PICTURE_EXTS = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".tif", ".tiff"}   # still pictures
MOVING_EXTS = {".gif", ".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"}                # GIFs and videos (menu backgrounds can be these too)
MAX_FILES = 25000          # a huge library is not scanned for ever
MAX_DEPTH = 6
MIN_SHORT_SIDE = 480       # icons, thumbnails and tiny stickers make poor backgrounds
MIN_LONG_SIDE = 720
TRIES = 60                 # how many random files are looked at before settling for a smaller one

_PICTURES_GUID = "33E28130-4E1E-4676-835A-98395C3BC3BB"      # FOLDERID_Pictures
_OFFLINE = 0x1000 | 0x400000      # OFFLINE / RECALL_ON_DATA_ACCESS: a OneDrive file that is not on this PC yet


def _windows_known_folder():
    """The Pictures folder as Windows has it set (library location, redirected, OneDrive...), or None."""
    try:
        import ctypes
        import uuid
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16),
                        ("Data4", ctypes.c_ubyte * 8)]

        u = uuid.UUID(_PICTURES_GUID)
        guid = GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        fn = ctypes.windll.shell32.SHGetKnownFolderPath
        fn.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
        fn.restype = ctypes.c_long
        out = ctypes.c_wchar_p()
        hr = fn(ctypes.byref(guid), 0, None, ctypes.byref(out))
        path = out.value
        try:
            ctypes.windll.ole32.CoTaskMemFree(out)
        except Exception:                                   # noqa: BLE001
            pass
        if hr == 0 and path:
            return path
    except Exception:                                       # noqa: BLE001 - fall back below
        pass
    return None


def _windows_registry_folder():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            value, _kind = winreg.QueryValueEx(key, "My Pictures")
        return os.path.expandvars(value)
    except Exception:                                       # noqa: BLE001
        return None


def _xdg_folder():
    cfg = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "user-dirs.dirs"
    try:
        for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("XDG_PICTURES_DIR="):
                value = line.split("=", 1)[1].strip().strip('"')
                return os.path.expandvars(value.replace("$HOME", str(Path.home())))
    except OSError:
        pass
    return None


def pictures_folder():
    """The person's Pictures folder (the one Windows has selected for the library), or None if none exists."""
    candidates = []
    if sys.platform.startswith("win"):
        candidates += [_windows_known_folder(), _windows_registry_folder()]
    else:
        candidates.append(_xdg_folder())
    home = Path.home()
    candidates += [home / "Pictures", home / "OneDrive" / "Pictures", home / "My Pictures"]
    for c in candidates:
        if c and os.path.isdir(str(c)):
            return Path(c)
    return None


def is_moving(path):
    return os.path.splitext(str(path))[1].lower() in MOVING_EXTS


def list_pictures(folder, limit=MAX_FILES, max_depth=MAX_DEPTH, animated=False):
    """Paths of the still pictures in `folder` and below (hidden folders and not-downloaded OneDrive files skipped).
    With animated=True the GIFs and videos are listed too."""
    wanted = PICTURE_EXTS | MOVING_EXTS if animated else PICTURE_EXTS
    found = []
    base_depth = str(folder).rstrip("\\/").count(os.sep)
    for root, dirs, files in os.walk(str(folder)):
        dirs[:] = [d for d in dirs if not d.startswith((".", "$"))]
        if root.count(os.sep) - base_depth >= max_depth:
            dirs[:] = []
        for name in files:
            if os.path.splitext(name)[1].lower() not in wanted or name.startswith("."):
                continue
            path = os.path.join(root, name)
            try:
                if getattr(os.stat(path), "st_file_attributes", 0) & _OFFLINE:
                    continue                                # opening it would download it first
            except OSError:
                continue
            found.append(path)
            if len(found) >= limit:
                return found
    return found


def _size(path):
    from PIL import Image
    with Image.open(path) as im:
        return im.size


def pick_random(folder=None, rng=None, tries=TRIES, animated=False):
    """A random picture file from the library that is big enough to make a good background; the best readable one
    found if none of the tries is big enough. With animated=True GIFs and videos can be picked too (they are not measured).
    Returns None when there are no pictures at all."""
    folder = folder or pictures_folder()
    if folder is None:
        return None
    rng = rng or random
    files = list_pictures(folder, animated=animated)
    if not files:
        return None
    rng.shuffle(files)
    fallback = None
    for path in files[:tries]:
        if is_moving(path):
            return path
        try:
            w, h = _size(path)
        except Exception:                                   # noqa: BLE001 - damaged / unsupported file
            continue
        if min(w, h) >= MIN_SHORT_SIDE and max(w, h) >= MIN_LONG_SIDE:
            return path
        if fallback is None or w * h > fallback[0]:
            fallback = (w * h, path)
    return fallback[1] if fallback else None
