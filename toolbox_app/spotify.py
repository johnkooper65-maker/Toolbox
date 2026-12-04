"""Spotify for the "Now playing" widget: is the Spotify desktop app playing, what, and the buttons for it.

No window code. Spotify's own window shows "Artist - Song" while it plays and just "Spotify" (or "Spotify Free / Premium") when it is
paused or idle, so that is what is read (Windows only; elsewhere Spotify is simply not found). The buttons send Spotify's own
window the media commands (previous / play-pause / next), so they reach Spotify even when another program is also playing
sound. The album picture is looked up by artist and song on Apple's public search (no key needed) and kept in a folder, once.
`windows_fn`, `fetch` and `post` are parameters so tests can replace them."""
import hashlib
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from toolbox_app.core import DATA_DIR

ART_DIR = DATA_DIR / "spotify_art"
IDLE_TITLE = re.compile(r"^Spotify(\s+[A-Za-z]+)?$")
SKIP_TITLES = {"", "Default IME", "MSCTFIME UI", "Advertisement", "Spotify Free", "Spotify Premium", "Spotify"}
WM_APPCOMMAND = 0x0319
CMD = {"prev": 12, "play": 14, "next": 11}
VK = {"prev": 0xB1, "play": 0xB3, "next": 0xB0}
SEARCH = "https://itunes.apple.com/search?"
RETRY_S = 600

_pending, _failed = set(), {}
_proc_cache = {}


# ---------------------------------------------------------------- finding Spotify's windows (Windows)
def _is_spotify_pid(pid):
    if pid in _proc_cache:
        return _proc_cache[pid]
    ok = False
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)                       # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                ok = os.path.basename(buf.value).lower() == "spotify.exe"
            k32.CloseHandle(h)
    except Exception:                                                  # noqa: BLE001 - not Windows, or not allowed
        ok = False
    if len(_proc_cache) > 400:
        _proc_cache.clear()
    _proc_cache[pid] = ok
    return ok


def spotify_windows():
    """[(window handle, title)] of the windows of the Spotify program. [] when it is not running (or not on Windows)."""
    if os.name != "nt":
        return []
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        out = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _lp):
            cls = ctypes.create_unicode_buffer(64)
            u32.GetClassNameW(hwnd, cls, 64)
            if cls.value != "Chrome_WidgetWin_0":
                return True
            pid = wintypes.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not _is_spotify_pid(pid.value):
                return True
            n = u32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(hwnd, buf, n + 1)
            out.append((int(hwnd), buf.value))
            return True
        u32.EnumWindows(proto(cb), 0)
        return out
    except Exception:                                                  # noqa: BLE001
        return []


def parse_title(title):
    """(artist, song) from Spotify's window title 'Artist - Song' (a title with no ' - ' is all song)."""
    title = " ".join(str(title or "").split())
    if " - " in title:
        artist, song = title.split(" - ", 1)
        return artist.strip(), song.strip()
    return "", title


def state(windows_fn=None):
    """{"running", "playing", "title", "artist", "hwnd"}: running = the Spotify program has a window; playing = it shows a song."""
    wins = (windows_fn or spotify_windows)()
    if not wins:
        return {"running": False, "playing": False, "title": "", "artist": "", "hwnd": 0}
    best = None
    for hwnd, title in wins:
        t = " ".join(str(title or "").split())
        if t in SKIP_TITLES or IDLE_TITLE.match(t):
            continue
        best = (hwnd, t)
        break
    if best is None:
        return {"running": True, "playing": False, "title": "", "artist": "", "hwnd": wins[0][0]}
    artist, song = parse_title(best[1])
    return {"running": True, "playing": True, "title": song, "artist": artist, "hwnd": best[0]}


# ---------------------------------------------------------------- the buttons
def send(action, hwnd=0, post=None):
    """previous / play-pause / next for Spotify. Returns True when the command was sent."""
    if action not in CMD or os.name != "nt":
        return False
    try:
        import ctypes
        u32 = ctypes.windll.user32
        if hwnd:
            return bool((post or u32.PostMessageW)(hwnd, WM_APPCOMMAND, hwnd, CMD[action] << 16))
        u32.keybd_event(VK[action], 0, 0, 0)                            # no Spotify window to name: the media key
        u32.keybd_event(VK[action], 0, 2, 0)
        return True
    except Exception:                                                  # noqa: BLE001
        return False


# ---------------------------------------------------------------- the album picture
def art_key(artist, title):
    return hashlib.sha1(f"{artist.strip().lower()}|{title.strip().lower()}".encode("utf-8")).hexdigest()[:24]


def _default_fetch(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "ToolboxApp"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(6 * 1024 * 1024)


def find_art_url(artist, title, fetch=None):
    """The address of a 300 px album picture for a song, or ''."""
    term = f"{artist} {title}".strip()
    if not term:
        return ""
    data = json.loads((fetch or _default_fetch)(SEARCH + urllib.parse.urlencode({"term": term, "media": "music", "entity": "song",
                                                                                 "limit": 5})).decode("utf-8", "replace"))
    want = title.strip().lower()
    rows = [r for r in (data.get("results") or []) if isinstance(r, dict) and r.get("artworkUrl100")]
    pick = next((r for r in rows if str(r.get("trackName", "")).strip().lower() == want), rows[0] if rows else None)
    if not pick:
        return ""
    url = str(pick["artworkUrl100"])
    return re.sub(r"/\d+x\d+(bb)?\.", "/300x300bb.", url) if url.startswith("https://") else ""


def art_path(artist, title, fetch=None, background=True):
    """The picture of this song's album: a file path when it is already kept, else '' (and it is fetched in the background, once)."""
    if not (artist or title):
        return ""
    key = art_key(artist, title)
    path = ART_DIR / f"{key}.jpg"
    if path.is_file():
        return str(path)
    if key in _pending or time.time() - _failed.get(key, 0) < RETRY_S:
        return ""

    def work():
        try:
            url = find_art_url(artist, title, fetch)
            if not url:
                raise ValueError("no picture")
            data = (fetch or _default_fetch)(url)
            if len(data) < 500:
                raise ValueError("no picture")
            ART_DIR.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".part")
            tmp.write_bytes(data)
            os.replace(tmp, path)
        except Exception:                                              # noqa: BLE001 - no picture: try again in a while
            _failed[key] = time.time()
        finally:
            _pending.discard(key)

    _pending.add(key)
    if background:
        threading.Thread(target=work, daemon=True).start()
    else:
        work()
        return str(path) if path.is_file() else ""
    return ""
