"""One-click install of the free VB-Cable virtual audio cable (what lets Discord, games and calls hear the voice changer as a
microphone). Windows only. The download comes straight from vb-audio.com; the installer is then started with administrator
permission (Windows asks the person first). Everything that touches the network, the disk or Windows is passed in, so
the steps can be tested without any of them."""
import os
import re
import shutil
import sys
import tempfile
import urllib.request
import zipfile

PAGE = "https://vb-audio.com/Cable/"
FALLBACK_ZIP = "https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack46.zip"
ZIP_RE = re.compile(r"https?://download\.vb-audio\.com/Download_CABLE/VBCABLE_Driver_Pack\d+\.zip", re.I)
MAX_ZIP = 20 * 1024 * 1024
INPUT_NAME = "CABLE Input"
OUTPUT_NAME = "CABLE Output"


class InstallError(Exception):
    pass


def is_installed(device_names):
    """True when a device list (names of outputs or inputs) already has the cable."""
    return any(INPUT_NAME.lower() in n.lower() or OUTPUT_NAME.lower() in n.lower() for n in device_names)


def find_download(fetch_text=None):
    """The newest driver pack address from vb-audio's page (falls back to the one known when this was written)."""
    try:
        text = (fetch_text or _fetch_text)(PAGE)
        found = ZIP_RE.findall(text or "")
        if found:
            return sorted(set(found), key=lambda u: int(re.search(r"Pack(\d+)", u).group(1)))[-1]
    except Exception:  # noqa: BLE001 - the page being unreachable is not the end: the direct address usually works
        pass
    return FALLBACK_ZIP


def _fetch_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 Toolbox"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read(2_000_000).decode("utf-8", errors="replace")


def _download(url, dest, progress=None, cancelled=None):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 Toolbox"})
    with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancelled and cancelled():
                raise InstallError("Cancelled.")
            chunk = r.read(64 * 1024)
            if not chunk:
                break
            done += len(chunk)
            if done > MAX_ZIP:
                raise InstallError("The download is bigger than expected, so it was stopped.")
            f.write(chunk)
            if progress and total:
                progress(min(0.9, 0.9 * done / total), "Downloading VB-Cable...")


def pick_setup(folder, is64=None):
    """The setup program inside the unpacked driver pack."""
    is64 = (sys.maxsize > 2 ** 32) if is64 is None else is64
    names = {n.lower(): n for n in os.listdir(folder)}
    for want in (("vbcable_setup_x64.exe", "vbcable_setup.exe") if is64 else ("vbcable_setup.exe",)):
        if want in names:
            return os.path.join(folder, names[want])
    raise InstallError("The download didn't contain the VB-Cable setup program.")


def safe_extract(zip_path, folder):
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            target = os.path.realpath(os.path.join(folder, info.filename))
            if not target.startswith(os.path.realpath(folder) + os.sep) and target != os.path.realpath(folder):
                raise InstallError("The download has an unsafe file name, so it was not used.")
        z.extractall(folder)


def install(progress=None, cancelled=None, download=None, elevate=None, find=None, work_dir=None):
    """Download, unpack and run the VB-Cable installer. Returns a sentence to show. Raises InstallError.

    `download(url, dest, progress, cancelled)`, `elevate(program, args, cwd)` -> exit code, `find()` -> url.
    A restart of Windows is usually needed before the new devices show up; the sentence says so."""
    if sys.platform != "win32" and elevate is None:
        raise InstallError("VB-Cable can only be installed on Windows.")
    progress = progress or (lambda f, t: None)
    work = work_dir or tempfile.mkdtemp(prefix="toolbox_vbcable_")
    try:
        progress(0.02, "Looking for the download...")
        url = (find or find_download)()
        zip_path = os.path.join(work, "vbcable.zip")
        (download or _download)(url, zip_path, progress, cancelled)
        if cancelled and cancelled():
            raise InstallError("Cancelled.")
        progress(0.92, "Unpacking...")
        folder = os.path.join(work, "pack")
        os.makedirs(folder, exist_ok=True)
        try:
            safe_extract(zip_path, folder)
        except zipfile.BadZipFile:
            raise InstallError("The download was damaged. Try again in a moment.") from None
        setup = pick_setup(folder)
        progress(0.95, "Starting the installer - say Yes when Windows asks...")
        code = (elevate or _elevate)(setup, ["-i", "-h"], folder)
        if code is None or code == 1223:
            raise InstallError("Cancelled: Windows needs your permission to install a sound driver.")
        progress(1.0, "Done.")
        if code != 0:
            return ("The VB-Cable installer finished with code %s. If \"CABLE Input\" doesn't show up after restarting Windows, "
                    "run the installer again from the VB-Cable page." % code)
        return "VB-Cable is installed. Restart Windows once, then press \"Refresh the lists\" - \"CABLE Input\" will be there."
    finally:
        if work_dir is None:
            shutil.rmtree(work, ignore_errors=True)


def _elevate(program, args, cwd):
    """Run a program as administrator and wait for it (the Windows 'Yes / No' box appears). Returns its exit code,
    or None when the person said No."""
    import ctypes
    import subprocess

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint32), ("fMask", ctypes.c_ulong), ("hwnd", ctypes.c_void_p),
                    ("lpVerb", ctypes.c_wchar_p), ("lpFile", ctypes.c_wchar_p), ("lpParameters", ctypes.c_wchar_p),
                    ("lpDirectory", ctypes.c_wchar_p), ("nShow", ctypes.c_int), ("hInstApp", ctypes.c_void_p),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", ctypes.c_wchar_p), ("hkeyClass", ctypes.c_void_p),
                    ("dwHotKey", ctypes.c_uint32), ("hIconOrMonitor", ctypes.c_void_p), ("hProcess", ctypes.c_void_p)]

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = ctypes.c_int
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32
    kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    kernel32.GetExitCodeProcess.restype = ctypes.c_int
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
    info.fMask = 0x40 | 0x400
    info.lpVerb = "runas"
    info.lpFile = program
    info.lpParameters = subprocess.list2cmdline(list(args))
    info.lpDirectory = cwd
    info.nShow = 0
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        if ctypes.get_last_error() == 1223:
            return None
        raise InstallError("Windows couldn't start the installer.")
    if not info.hProcess:
        raise InstallError("Windows couldn't start the installer.")
    try:
        if kernel32.WaitForSingleObject(info.hProcess, 180_000) != 0:
            raise InstallError("The installer took too long. Check whether it is waiting for you.")
        code = ctypes.c_uint32(1)
        kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        return int(code.value)
    finally:
        kernel32.CloseHandle(info.hProcess)
