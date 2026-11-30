"""Games started from EmuTool or the RPG Maker launcher: notes, screenshots and the "Toolbox waits in the tray" session.

Notes     DATA_DIR/game_notes.json     {game path: [{"id", "t", "text"}]}   (newest first when listed)
Shots     DATA_DIR/game_shots/<hash of the game path>/<time>.png
Session   While a game runs Toolbox hides in the tray (setting "game_tray", on by default) and the tray menu offers a quick
          note, killing the game, the favorite switch and a screenshot. When the game closes the window comes back exactly
          where it was. Everything here is plain data + callbacks, so it is tested without a screen or a tray."""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from toolbox_app import core

NOTE_MAX = 20000
SHOT_EXTS = (".png",)
INTRO_TEXT = "The toolbox moved here for convenience. To get quick access tools right click me!"
INTRO_TITLE = "Toolbox"


def _key(path):
    return str(path)


# ------------------------------------------------------------------------------------------------ notes
class Notes:
    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else Path(core.DATA_DIR)
        self._lock = threading.RLock()

    @property
    def path(self):
        return self.folder / "game_notes.json"

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save(self, data):
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
            return True
        except OSError:
            return False

    def list(self, game):
        with self._lock:
            rows = [n for n in self._load().get(_key(game), []) if isinstance(n, dict) and n.get("id")]
        return sorted(rows, key=lambda n: -float(n.get("t", 0)))

    def count(self, game):
        return len(self.list(game))

    def add(self, game, text, now=None):
        text = str(text or "").strip()[:NOTE_MAX]
        if not text:
            return None
        with self._lock:
            data = self._load()
            note = {"id": uuid.uuid4().hex[:10], "t": time.time() if now is None else now, "text": text}
            data.setdefault(_key(game), []).append(note)
            return note if self._save(data) else None

    def update(self, game, note_id, text):
        text = str(text or "").strip()[:NOTE_MAX]
        with self._lock:
            data = self._load()
            for n in data.get(_key(game), []):
                if isinstance(n, dict) and n.get("id") == note_id:
                    if not text:
                        return self.delete(game, note_id)
                    n["text"] = text
                    return self._save(data)
        return False

    def delete(self, game, note_id):
        with self._lock:
            data = self._load()
            rows = data.get(_key(game), [])
            keep = [n for n in rows if not (isinstance(n, dict) and n.get("id") == note_id)]
            if len(keep) == len(rows):
                return False
            if keep:
                data[_key(game)] = keep
            else:
                data.pop(_key(game), None)
            return self._save(data)

    def forget_game(self, game):
        with self._lock:
            data = self._load()
            if data.pop(_key(game), None) is not None:
                self._save(data)


# ------------------------------------------------------------------------------------------------ screenshots
class Shots:
    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else Path(core.DATA_DIR) / "game_shots"

    def dir_for(self, game):
        return self.folder / hashlib.sha1(_key(game).encode("utf-8", "ignore")).hexdigest()[:16]

    def list(self, game):
        d = self.dir_for(game)
        try:
            files = [p for p in d.iterdir() if p.suffix.lower() in SHOT_EXTS and p.is_file()]
        except OSError:
            return []
        return sorted(files, key=lambda p: p.name, reverse=True)

    def count(self, game):
        return len(self.list(game))

    def add(self, game, image, now=None):
        """Save a PIL image. Returns the file's Path."""
        d = self.dir_for(game)
        d.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(time.time() if now is None else now))
        path = d / f"{stamp}.png"
        n = 2
        while path.exists():
            path = d / f"{stamp}_{n}.png"
            n += 1
        image.convert("RGB").save(path, "PNG")
        return path

    def delete(self, game, file):
        p = Path(file)
        try:
            if p.parent.resolve() == self.dir_for(game).resolve():
                p.unlink()
                return True
        except OSError:
            pass
        return False

    def forget_game(self, game):
        for p in self.list(game):
            try:
                p.unlink()
            except OSError:
                pass


def capture_screen():
    """A picture of the screen the active window is on (all screens when that can't be told). None when not possible."""
    try:
        from PIL import ImageGrab
    except ImportError:
        return None
    box = None
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32

            class MI(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                            ("dwFlags", wintypes.DWORD)]
            hwnd = user32.GetForegroundWindow()
            mon = user32.MonitorFromWindow(hwnd, 2)               # MONITOR_DEFAULTTONEAREST
            mi = MI()
            mi.cbSize = ctypes.sizeof(MI)
            if mon and user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                r = mi.rcMonitor
                box = (r.left, r.top, r.right, r.bottom)
        except Exception:                                         # noqa: BLE001
            box = None
    try:
        return ImageGrab.grab(bbox=box, all_screens=True) if box else ImageGrab.grab(all_screens=True)
    except Exception:                                             # noqa: BLE001
        try:
            return ImageGrab.grab()
        except Exception:                                         # noqa: BLE001
            return None


# ---- the game's own window (not "whatever is in front": the tray menu you clicked is in front when you ask for it)
def descendants(parent_of, root):
    """All pids below `root` in a {pid: parent pid} map, root included."""
    out, todo = {root}, [root]
    kids = {}
    for pid, par in parent_of.items():
        kids.setdefault(par, []).append(pid)
    while todo:
        for k in kids.get(todo.pop(), ()):
            if k not in out:
                out.add(k)
                todo.append(k)
    return out


def pick_window(windows, pids, title=""):
    """The window that belongs to the game. windows: dicts with hwnd, pid, title, w, h. Prefers the biggest window of
    the game's own processes (NW.js games open it from a child process); then a window titled like the game."""
    usable = [w for w in windows if w.get("w", 0) >= 160 and w.get("h", 0) >= 120]
    mine = [w for w in usable if w.get("pid") in pids]
    if not mine and title:
        t = title.strip().lower()
        mine = [w for w in usable if t and t in (w.get("title") or "").lower()]
    if not mine:
        return None
    return max(mine, key=lambda w: w["w"] * w["h"])


def _blank(img):
    try:
        lo_hi = img.convert("L").getextrema()
    except Exception:                                             # noqa: BLE001
        return True
    return lo_hi[1] - lo_hi[0] < 2


def _win_process_parents():
    import ctypes
    from ctypes import wintypes

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PE)]
    k32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PE)]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    out = {}
    if not snap or snap == ctypes.c_void_p(-1).value:
        return out
    try:
        pe = PE()
        pe.dwSize = ctypes.sizeof(PE)
        ok = k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            out[pe.th32ProcessID] = pe.th32ParentProcessID
            ok = k32.Process32NextW(snap, ctypes.byref(pe))
    finally:
        k32.CloseHandle(snap)
    return out


def _win_windows():
    """Visible, not-minimised top-level windows: [{hwnd, pid, title, w, h, rect}] (client areas, screen coordinates)."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    found = []
    WNDENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        try:
            if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
                return True
            rc = wintypes.RECT()
            u.GetClientRect(hwnd, ctypes.byref(rc))
            pt = wintypes.POINT(0, 0)
            u.ClientToScreen(hwnd, ctypes.byref(pt))
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            buf = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(hwnd, buf, 256)
            found.append({"hwnd": hwnd, "pid": pid.value, "title": buf.value, "w": rc.right - rc.left,
                          "h": rc.bottom - rc.top, "rect": (pt.x, pt.y, pt.x + rc.right - rc.left, pt.y + rc.bottom - rc.top)})
        except Exception:                                         # noqa: BLE001
            pass
        return True
    u.EnumWindows(WNDENUM(cb), 0)
    return found


def _print_window(hwnd, w, h):
    """PrintWindow with PW_RENDERFULLCONTENT: gets the picture of GPU/Chromium windows too, even partly covered."""
    import ctypes
    from ctypes import wintypes
    from PIL import Image
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    u.GetDC.restype = ctypes.c_void_p
    u.GetDC.argtypes = [ctypes.c_void_p]
    u.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    u.PrintWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    g.CreateCompatibleDC.restype = ctypes.c_void_p
    g.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
    g.CreateCompatibleBitmap.restype = ctypes.c_void_p
    g.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    g.SelectObject.restype = ctypes.c_void_p
    g.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    g.DeleteObject.argtypes = [ctypes.c_void_p]
    g.DeleteDC.argtypes = [ctypes.c_void_p]
    g.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                            ctypes.c_void_p, wintypes.UINT]

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]
    src = u.GetDC(hwnd)
    mem = g.CreateCompatibleDC(src)
    bmp = g.CreateCompatibleBitmap(src, w, h)
    old = g.SelectObject(mem, bmp)
    try:
        if not u.PrintWindow(hwnd, mem, 3):                       # PW_CLIENTONLY | PW_RENDERFULLCONTENT
            return None
        bi = BIH()
        bi.biSize, bi.biWidth, bi.biHeight = ctypes.sizeof(BIH), w, -h
        bi.biPlanes, bi.biBitCount = 1, 32
        buf = ctypes.create_string_buffer(w * h * 4)
        if not g.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0):
            return None
        return Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
    finally:
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(hwnd, src)


def capture_game_window(proc=None, title="", grab_screen=None):
    """A picture of the game's window (just the game, no taskbar or menus). None when the window can't be found."""
    if not sys.platform.startswith("win"):
        return None
    try:
        from PIL import ImageGrab
        pids = set()
        if proc is not None:
            try:
                pids = descendants(_win_process_parents(), int(proc.pid))
            except Exception:                                     # noqa: BLE001
                pids = {int(proc.pid)}
        win = pick_window(_win_windows(), pids, title)
        if win is None:
            return None
        img = None
        try:
            img = _print_window(win["hwnd"], win["w"], win["h"])
        except Exception:                                         # noqa: BLE001
            img = None
        if img is None or _blank(img):                            # some windows only show up in a real screen grab
            img = (grab_screen or (lambda b: ImageGrab.grab(bbox=b, all_screens=True)))(win["rect"])
        return img
    except Exception:                                             # noqa: BLE001
        return None


# ------------------------------------------------------------------------------------------------ the session
def kill_process(proc):
    """Stop a game's program and the programs it started. True if it was running."""
    if proc is None:
        return False
    try:
        if proc.poll() is not None:
            return False
    except Exception:                                             # noqa: BLE001
        return False
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10,
                           creationflags=0x08000000)
        else:
            proc.kill()
    except Exception:                                             # noqa: BLE001
        try:
            proc.kill()
        except Exception:                                         # noqa: BLE001
            return False
    return True


class GameSession:
    """One running game: what the tray menu works on."""

    def __init__(self, proc, game, library, on_change=None):
        self.proc = proc
        self.game = game                    # {"path", "title", ...}
        self.library = library              # has is_favorite / set_favorite / cover_file / set_cover
        self.on_change = on_change          # called (main thread) after the favorite or the picture changed
        self.hid_window = False             # did Toolbox hide itself for this game?
        self.started = time.time()
        self.ended = False

    @property
    def path(self):
        return self.game["path"]

    @property
    def title(self):
        return self.game.get("title") or Path(self.path).stem

    def is_favorite(self):
        return bool(self.library.is_favorite(self.path))

    def toggle_favorite(self):
        on = not self.is_favorite()
        self.library.set_favorite(self.path, on)
        self._changed()
        return on

    def _changed(self):
        if self.on_change:
            try:
                self.on_change()
            except Exception:                                     # noqa: BLE001 - the tool may have been closed
                pass

    def kill(self):
        return kill_process(self.proc)

    def running(self):
        try:
            return self.proc is not None and self.proc.poll() is None
        except Exception:                                         # noqa: BLE001
            return False

    def take_screenshot(self, shots=None, grab=None):
        """Save a screenshot for this game. If the game has no picture of its own yet, the screenshot becomes it.
        Returns (path, became_cover) or (None, False)."""
        shots = shots or Shots()
        if grab is not None:
            img = grab()
        else:
            time.sleep(0.15)                  # let the tray menu you clicked disappear first
            img = capture_game_window(self.proc, self.title) or capture_screen()
        if img is None:
            return None, False
        path = shots.add(self.path, img)
        became = False
        try:
            if self.library.cover_file(self.path) is None:
                self.library.set_cover(self.path, path)
                became = True
        except Exception:                                         # noqa: BLE001
            became = False
        self._changed()
        return path, became


def watch(proc, on_end):
    """Call on_end() from a helper thread when `proc` finishes."""
    def run():
        try:
            proc.wait()
        except Exception:                                         # noqa: BLE001
            pass
        try:
            on_end()
        except Exception:                                         # noqa: BLE001
            pass
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t
