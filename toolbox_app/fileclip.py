"""Put real files on the Windows clipboard (like Explorer's Copy), so Ctrl+V in any folder pastes them."""
import ctypes
import os
import struct
import subprocess
import time

GMEM_MOVEABLE = 0x0002
GMEM_ZEROINIT = 0x0040
CF_HDROP = 15
DROPEFFECT_COPY = 1
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def hdrop_bytes(paths):
    """The clipboard's file-list block (a DROPFILES header, then each full path as UTF-16 ending in 0, then one more 0)."""
    names = "".join(os.path.normpath(str(p)) + "\0" for p in paths) + "\0"
    return struct.pack("<IiiII", 20, 0, 0, 0, 1) + names.encode("utf-16-le")


def _alloc(user32, kernel32, data):
    h = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, len(data))
    if not h:
        return None
    ptr = kernel32.GlobalLock(h)
    if not ptr:
        kernel32.GlobalFree(h)
        return None
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(h)
    return h


def _set_with_ctypes(paths, hwnd):
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterClipboardFormatW.restype = wintypes.UINT
    drop = _alloc(user32, kernel32, hdrop_bytes(paths))
    effect = _alloc(user32, kernel32, struct.pack("<I", DROPEFFECT_COPY))
    if not drop or not effect:
        return False
    opened = False
    for _ in range(10):                                           # another program may hold the clipboard for a moment
        if user32.OpenClipboard(hwnd):
            opened = True
            break
        time.sleep(0.05)
    if not opened:
        kernel32.GlobalFree(drop)
        kernel32.GlobalFree(effect)
        return False
    try:
        user32.EmptyClipboard()
        ok = bool(user32.SetClipboardData(CF_HDROP, drop))
        if ok:                                                    # the clipboard owns the memory now
            fmt = user32.RegisterClipboardFormatW("Preferred DropEffect")
            if not (fmt and user32.SetClipboardData(fmt, effect)):
                kernel32.GlobalFree(effect)
        else:
            kernel32.GlobalFree(drop)
            kernel32.GlobalFree(effect)
        return ok
    finally:
        user32.CloseClipboard()


def _set_with_powershell(paths):
    quoted = ",".join("'" + os.path.normpath(str(p)).replace("'", "''") + "'" for p in paths)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", f"Set-Clipboard -LiteralPath {quoted}"],
                           capture_output=True, timeout=20, creationflags=NO_WINDOW)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def copy_files(paths, hwnd=0):
    """Copy these existing files / folders to the clipboard. True when it worked (always False off Windows)."""
    paths = [p for p in paths if p and os.path.exists(str(p))]
    if os.name != "nt" or not paths:
        return False
    try:
        if _set_with_ctypes(paths, hwnd):
            return True
    except Exception:                                             # noqa: BLE001 - fall back to PowerShell below
        pass
    return _set_with_powershell(paths)
