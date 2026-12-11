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
    ok = None
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k32.OpenProcess(0x1000, False, pid)                       # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                ok = os.path.basename(buf.value).lower() == "spotify.exe"
            k32.CloseHandle(h)
    except Exception:                                                  # noqa: BLE001 - not Windows, or not allowed
        ok = None
    if ok is None:                                                     # could not look: ask again next time
        return False
    if len(_proc_cache) > 400:
        _proc_cache.clear()
    _proc_cache[pid] = ok
    return ok


def all_windows():
    """[(window handle, title, class name)] of every top-level window of the Spotify program (hidden ones too, the main
    window of a Spotify that sits in the tray included). [] when it is not running (or not on Windows)."""
    if os.name != "nt":
        return []
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        out = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _lp):
            pid = wintypes.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not _is_spotify_pid(pid.value):
                return True
            cls = ctypes.create_unicode_buffer(128)
            u32.GetClassNameW(hwnd, cls, 128)
            n = u32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(hwnd, buf, n + 1)
            out.append((int(hwnd or 0), buf.value, cls.value))
            return True
        u32.EnumWindows(proto(cb), 0)
        return out
    except Exception:                                                  # noqa: BLE001
        return []


# Windows of Spotify that are never the one with the song in it (the title of these is the name of the window class or a helper)
HELPER_CLASSES = ("GDI+ Hook Window Class", "MSCTFIME UI", "IME", "tooltips_class32", "SystemTray_Main", "Chrome_SystemMessageWindow",
                  "Chrome_RenderWidgetHostHWND", "Intermediate D3D Window")
HELPER_TITLES = ("chrome legacy window", "gdi+ window", "msctfime ui", "default ime", "chrome_systemmessagewindow", "spotify widget", "advertisement")


def spotify_windows():
    """[(window handle, title)] of the windows of the Spotify program that can carry the song. The song is in the title of
    the main window: that is the Chrome_WidgetWin window (whatever its number is in this version of Spotify), and any other
    window whose title looks like 'Artist - Song' is accepted too, so a Spotify that changed its window class still works."""
    wins = []
    for hwnd, title, cls in all_windows():
        low = title.strip().lower()
        if cls in HELPER_CLASSES or low.startswith(HELPER_TITLES):
            continue
        if cls.startswith("Chrome_WidgetWin") or " - " in title:
            wins.append((hwnd, title))
    # the windows that show a song come first, then the ones with a title (the main window: "Spotify Premium"), then the
    # untitled helper windows of the same program: the buttons are sent to the first one
    wins.sort(key=lambda w: 0 if " - " in w[1] else (1 if w[1].strip() else 2))
    return wins


def debug_text():
    """What Spotify's windows look like to the Toolbox (for 'Copy diagnostics' when the widget does not see Spotify)."""
    if os.name != "nt":
        return "Spotify: not checked (not Windows)"
    rows = all_windows()
    if not rows:
        return "Spotify: no window found (not running)"
    def kind(t):                                                       # what the title looks like, not the song itself
        t = " ".join(t.split())
        if not t:
            return "empty"
        if t in SKIP_TITLES or IDLE_TITLE.match(t):
            return "idle title"
        return "song-like title" if " - " in t else f"other title ({len(t)} characters)"
    return "Spotify windows:\n" + "\n".join(f"  [{c}] {kind(t)}" for _h, t, c in rows[:12])


def parse_title(title):
    """(artist, song) from Spotify's window title 'Artist - Song' (a title with no ' - ' is all song)."""
    title = " ".join(str(title or "").split())
    if " - " in title:
        artist, song = title.split(" - ", 1)
        return artist.strip(), song.strip()
    return "", title


# ---------------------------------------------------------------- Windows' own "now playing" (second way to see Spotify)
SMTC_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait(-1) | Out-Null; $task.Result }
[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime] | Out-Null
$mgr = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
$out = @()
foreach ($s in $mgr.GetSessions()) {
  if ($s.SourceAppUserModelId -like '*Spotify*') {
    $p = Await ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
    $out += @{ artist = [string]$p.Artist; title = [string]$p.Title; status = [string]$s.GetPlaybackInfo().PlaybackStatus }
  }
}
ConvertTo-Json -Compress -InputObject @($out)
"""
SMTC_EVERY_PLAYING, SMTC_EVERY_IDLE, SMTC_FRESH = 3.0, 8.0, 6.0
_title_seen = {"song": False}                  # the window title has shown a song at least once: it can be trusted, Windows' answer is not needed
_smtc = {"asked": 0.0, "got": 0.0, "data": None, "busy": False}


def parse_smtc(text):
    """{"playing", "artist", "title"} from what the script printed, or None when Spotify has no session."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None
    if isinstance(data, dict):
        data = [data]
    best = None
    for row in data if isinstance(data, list) else []:
        if not isinstance(row, dict):
            continue
        playing = str(row.get("status", "")).lower() == "playing"
        item = {"playing": playing, "artist": str(row.get("artist") or "").strip(), "title": str(row.get("title") or "").strip()}
        if best is None or (playing and not best["playing"]):
            best = item
    return best


def _run_smtc():
    import subprocess
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", SMTC_SCRIPT],
                           capture_output=True, text=True, timeout=10, creationflags=0x08000000)
        return parse_smtc(r.stdout.strip()) if r.returncode == 0 else None
    except Exception:                                                  # noqa: BLE001 - no PowerShell, too slow...
        return None


def smtc_state(runner=None, now=None):
    """What Windows says Spotify is playing (asked in the background, at most every few seconds; the answer that is already
    there is returned straight away). None when it is not known or too old."""
    if runner is None and os.name != "nt":
        return None
    t = time.time() if now is None else now
    data = _smtc["data"]
    every = SMTC_EVERY_PLAYING if data and data["playing"] else SMTC_EVERY_IDLE
    if not _smtc["busy"] and t - _smtc["asked"] >= every:
        _smtc["asked"], _smtc["busy"] = t, True

        def work():
            try:
                res = (runner or _run_smtc)()
            except Exception:                                          # noqa: BLE001
                res = None
            _smtc["data"], _smtc["got"], _smtc["busy"] = res, time.time() if now is None else now, False
        if runner is not None:
            work()
        else:
            threading.Thread(target=work, daemon=True).start()
        data = _smtc["data"]
    if data and t - _smtc["got"] <= SMTC_FRESH:
        return data
    return None


_last = {"title": "", "artist": ""}               # the song Spotify showed last (kept while it is paused, so the widget can still name it)


def state(windows_fn=None, smtc_fn=None):
    """{"running", "playing", "title", "artist", "hwnd", "last_title", "last_artist"}: running = the Spotify program has a
    window; playing = it shows a song. The song is read from Spotify's window title; when that says nothing (a Spotify that
    keeps its title), Windows' own "now playing" is asked as well. last_* is the song it played most recently, also while paused."""
    wins = (windows_fn or spotify_windows)()
    if not wins:
        _last.update(title="", artist="")
        return {"running": False, "playing": False, "title": "", "artist": "", "hwnd": 0, "last_title": "", "last_artist": ""}
    best = None
    for hwnd, title in wins:
        t = " ".join(str(title or "").split())
        if t in SKIP_TITLES or IDLE_TITLE.match(t):
            continue
        best = (hwnd, t)
        break

    def out(playing, title, artist, hwnd):
        if title or artist:
            _last.update(title=title, artist=artist)
        return {"running": True, "playing": playing, "title": title if playing else "", "artist": artist if playing else "",
                "hwnd": hwnd, "last_title": _last["title"], "last_artist": _last["artist"]}

    if best is None:
        if not _title_seen["song"] or not _last["title"]:
            sm = (smtc_fn or smtc_state)()                  # Windows' own answer: also tells what was playing before the pause
            if sm and (sm.get("title") or sm.get("artist")):
                return out(bool(sm.get("playing")) and not _title_seen["song"], sm.get("title", ""), sm.get("artist", ""), wins[0][0])
        return out(False, "", "", wins[0][0])
    if " - " in best[1]:
        _title_seen["song"] = True
    artist, song = parse_title(best[1])
    return out(True, song, artist, best[0])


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
    import urllib.request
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
