"""File Unlocker: find out which programs are keeping a file or folder from being deleted, moved or edited, and
close them (politely first, by force if you choose).

Windows' own Restart Manager is asked who is using the file (the same thing Explorer does when it says "The action
can't be completed because the file is open in ..."). Nothing is deleted or changed here: the only thing this can do
is close a program, and it refuses to close Windows itself."""
import ctypes
import os
import re
import subprocess
import sys

MAX_FILES = 3000
BATCH = 300
ERROR_MORE_DATA = 234
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# programs that must never be closed from here (closing them stops or crashes Windows)
CRITICAL_NAMES = {"system", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe",
                  "lsass.exe", "lsm.exe", "system idle process", "memory compression", "dwm.exe", "fontdrvhost.exe",
                  "sihost.exe", "ctfmon.exe", "svchost.exe", "audiodg.exe", "wudfhost.exe"}
APP_KINDS = {0: "app", 1: "app", 2: "app", 3: "service", 4: "explorer", 5: "console", 1000: "critical"}


class UnlockError(Exception):
    pass


# ------------------------------------------------------------------------------------------------ Restart Manager
class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


class RM_UNIQUE_PROCESS(ctypes.Structure):
    _fields_ = [("dwProcessId", ctypes.c_uint32), ("ProcessStartTime", FILETIME)]


class RM_PROCESS_INFO(ctypes.Structure):
    _fields_ = [("Process", RM_UNIQUE_PROCESS), ("strAppName", ctypes.c_uint16 * 256),
                ("strServiceShortName", ctypes.c_uint16 * 64), ("ApplicationType", ctypes.c_int),
                ("AppStatus", ctypes.c_uint32), ("TSSessionId", ctypes.c_uint32), ("bRestartable", ctypes.c_int)]


RM_PROCESS_INFO_SIZE = 668


def _basename(path):
    """File name of a Windows (or any) path."""
    return re.split(r"[\\/]", path or "")[-1]


def _wstr(chars):
    out = []
    for c in chars:
        if c == 0:
            break
        out.append(chr(c))
    return "".join(out)


class WinBackend:
    """Asks Windows' Restart Manager who is using the given files."""

    def __init__(self):
        if sys.platform != "win32":
            raise UnlockError("The File Unlocker only works on Windows.")
        self.rm = ctypes.windll.rstrtmgr
        self.rm.RmStartSession.argtypes = [ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32, ctypes.c_void_p]
        self.rm.RmStartSession.restype = ctypes.c_uint32
        self.rm.RmRegisterResources.argtypes = [ctypes.c_uint32, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint,
                                                ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p]
        self.rm.RmRegisterResources.restype = ctypes.c_uint32
        self.rm.RmGetList.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
                                      ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        self.rm.RmGetList.restype = ctypes.c_uint32
        self.rm.RmEndSession.argtypes = [ctypes.c_uint32]
        self.rm.RmEndSession.restype = ctypes.c_uint32

    def holders(self, paths):
        """[{pid, name, type, restartable}] for programs using any of `paths`."""
        handle = ctypes.c_uint32(0)
        key = (ctypes.c_uint16 * 33)()
        if self.rm.RmStartSession(ctypes.byref(handle), 0, ctypes.cast(key, ctypes.c_void_p)) != 0:
            raise UnlockError("Windows could not start the check.")
        try:
            arr = (ctypes.c_wchar_p * len(paths))(*paths)
            rc = self.rm.RmRegisterResources(handle.value, len(paths), ctypes.cast(arr, ctypes.c_void_p), 0, None, 0, None)
            if rc != 0:
                raise UnlockError("Windows could not check that file.")
            needed, count, reasons = ctypes.c_uint(0), ctypes.c_uint(0), ctypes.c_uint32(0)
            rc = self.rm.RmGetList(handle.value, ctypes.byref(needed), ctypes.byref(count), None, ctypes.byref(reasons))
            for _ in range(6):
                if rc == 0 and needed.value == 0:
                    return []
                if rc not in (0, ERROR_MORE_DATA):
                    raise UnlockError("Windows could not tell which programs are using that file.")
                info = (RM_PROCESS_INFO * max(1, needed.value))()
                count = ctypes.c_uint(needed.value)
                rc = self.rm.RmGetList(handle.value, ctypes.byref(needed), ctypes.byref(count),
                                       ctypes.cast(info, ctypes.c_void_p), ctypes.byref(reasons))
                if rc == 0:
                    return [{"pid": int(i.Process.dwProcessId), "name": _wstr(i.strAppName),
                             "type": int(i.ApplicationType), "restartable": bool(i.bRestartable),
                             "service": _wstr(i.strServiceShortName)} for i in info[:count.value]]
            raise UnlockError("The list of programs kept changing. Try again.")
        finally:
            self.rm.RmEndSession(handle.value)


def default_backend():
    return WinBackend()


# ------------------------------------------------------------------------------------------------ deciding what can be closed
def classify(info):
    kind = APP_KINDS.get(info.get("type"), "app")
    name = (info.get("name") or "").lower()
    return "critical" if kind != "service" and name in CRITICAL_NAMES else kind


def can_close(holder):
    """True when it is fine to offer to close this program."""
    return (holder["kind"] in ("app", "explorer", "console") and holder["pid"] not in (0, 4, os.getpid())
            and holder["name"].lower() not in CRITICAL_NAMES and holder["exe_name"].lower() not in CRITICAL_NAMES)


def why_not(holder):
    if holder["pid"] == os.getpid():
        return "This is Toolbox itself."
    if holder["kind"] == "service":
        return "This is a Windows service. Stop it from the Services app instead."
    if holder["kind"] == "critical" or holder["name"].lower() in CRITICAL_NAMES or holder["exe_name"].lower() in CRITICAL_NAMES:
        return "This is part of Windows. Closing it could crash the computer, so Toolbox won't."
    return ""


def _folder_files(folder):
    files = []
    for dp, _dn, fn in os.walk(folder):
        for f in fn:
            files.append(os.path.join(dp, f))
            if len(files) >= MAX_FILES:
                return files, True
    return files, False


def _psutil(given):
    """None -> the real psutil if it is installed; False -> don't use psutil at all (tests)."""
    if given is False:
        return None
    if given is not None:
        return given
    try:
        import psutil
        return psutil
    except ImportError:
        return None


def find_lockers(path, backend=None, psutil_mod=None):
    """The programs keeping `path` (a file or a folder) in use: [{pid, name, exe, exe_name, kind, note, can_close, why_not}]."""
    path = os.path.abspath(str(path).strip().strip('"'))
    if not os.path.exists(path):
        raise UnlockError("That file or folder was not found.")
    backend = backend or default_backend()
    psutil_mod = _psutil(psutil_mod)
    found, notes, truncated = {}, {}, False
    if os.path.isdir(path):
        files, truncated = _folder_files(path)
        for i in range(0, len(files), BATCH):
            for h in backend.holders(files[i:i + BATCH]):
                found.setdefault(h["pid"], h)
        if psutil_mod is not None:                             # a program whose "current folder" is inside blocks deleting it
            prefix = os.path.normcase(path).rstrip(os.sep) + os.sep
            for p in psutil_mod.process_iter(["pid", "name"]):
                try:
                    cwd = p.cwd()
                except Exception:                              # noqa: BLE001 - access denied, gone
                    continue
                if cwd and (os.path.normcase(cwd).rstrip(os.sep) + os.sep).startswith(prefix):
                    pid = p.info["pid"]
                    found.setdefault(pid, {"pid": pid, "name": p.info.get("name") or "", "type": 0, "restartable": False})
                    notes[pid] = "is using this folder as its working folder"
    else:
        for h in backend.holders([path]):
            found.setdefault(h["pid"], h)
    out = []
    for pid, h in found.items():
        exe = ""
        if psutil_mod is not None:
            try:
                exe = psutil_mod.Process(pid).exe()
            except Exception:                                  # noqa: BLE001
                exe = ""
        holder = {"pid": pid, "name": h.get("name") or _basename(exe) or f"(pid {pid})", "exe": exe,
                  "exe_name": _basename(exe), "kind": classify(h), "note": notes.get(pid, ""),
                  "restartable": bool(h.get("restartable"))}
        holder["can_close"] = can_close(holder)
        holder["why_not"] = "" if holder["can_close"] else why_not(holder)
        out.append(holder)
    out.sort(key=lambda h: (h["name"].lower(), h["pid"]))
    return {"path": path, "holders": out, "truncated": truncated}


# ------------------------------------------------------------------------------------------------ closing
def close_program(holder, force=False, run=subprocess.run, psutil_mod=None, platform=None):
    """Close the program: politely (it may ask to save) or by force. Returns "closed" or "gone"."""
    if not holder.get("can_close") or not can_close(holder):
        raise UnlockError(holder.get("why_not") or "That program can't be closed from here.")
    if (platform or sys.platform) != "win32":
        raise UnlockError("Programs can only be closed on Windows.")
    pid = int(holder["pid"])
    psutil_mod = _psutil(psutil_mod)
    if psutil_mod is not None:                                 # make sure the number still means the same program
        try:
            now = psutil_mod.Process(pid).name()
        except Exception:                                      # noqa: BLE001
            return "gone"
        names = {holder["name"].lower(), holder["exe_name"].lower()}
        if now.lower() not in names and not any(n and (n in now.lower() or now.lower() in n) for n in names):
            raise UnlockError("That program has already closed and its number was given to another one. Scan again.")
    cmd = ["taskkill", "/PID", str(pid)] + (["/F"] if force else [])
    try:
        r = run(cmd, capture_output=True, text=True, timeout=30, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise UnlockError("Windows would not run the close command.") from e
    text = ((getattr(r, "stdout", "") or "") + (getattr(r, "stderr", "") or "")).lower()
    if r.returncode == 0:
        return "closed"
    if r.returncode == 128 or "not found" in text:
        return "gone"
    if "access is denied" in text:
        raise UnlockError("Windows would not let Toolbox close it. Try running Toolbox as administrator.")
    if not force:
        raise UnlockError("That program did not close. It may be waiting for you (a save question), or have no window "
                          "to close. You can try \"Force close\".")
    raise UnlockError("That program could not be closed.")
