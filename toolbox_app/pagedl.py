"""The tray menu's "Download video as > MP4 / MP3".

While Toolbox waits in the tray, it notices which video page the person had open in their browser. Right-clicking the
tray icon then offers to download that page. Two things count: a page on one of the well-known video sites (YouTube,
SoundCloud, Pornhub, XHamster, XVideos...) that is in the browser window being used, and any page at all (any site, any
browser, also in a tab or window that is in the background) while it is playing sound or video. Only the address of
such a page is ever kept; every other address is dropped at once, and nothing is sent anywhere except to the site
being downloaded. The switch is Settings > Start-up ("Offer video downloads").

How the page is found (Windows): the active window is a browser and its address bar is read through Windows' own
accessibility interface (UI Automation, via PowerShell), only when the window's title changed. What is playing is asked
from Windows' media controls (the same list as the volume flyout); the title that is playing is then matched with the
browser windows, with the tabs Firefox-type browsers keep in their session file, and with the recent history of
Chrome-type browsers to get the address. The functions that touch Windows are small and are passed into `Reader`, so
the tests drive everything else directly."""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from toolbox_app.core import ANSI_RE, load_config

IS_WIN = sys.platform.startswith("win")
# Chrome, Edge, Firefox, Floorp, Opera / Opera GX and Brave are the ones that are tested for; the rest are the same engines.
BROWSER_EXES = ("chrome.exe", "msedge.exe", "firefox.exe", "floorp.exe", "brave.exe", "opera.exe", "opera_gx.exe",
                "operagx.exe", "vivaldi.exe", "iexplore.exe", "arc.exe", "chromium.exe", "librewolf.exe",
                "waterfox.exe", "zen.exe")
BROWSER_NAMES = ("Google Chrome", "Microsoft Edge", "Mozilla Firefox", "Floorp", "Brave", "Opera GX", "Opera", "Vivaldi",
                 "Chromium", "LibreWolf", "Waterfox", "Zen Browser")
# Firefox-family browsers keep the open tabs in a session file; folders under %APPDATA% (Windows)
FIREFOX_FAMILY = {"firefox.exe": ("Mozilla/Firefox",), "floorp.exe": ("Floorp", "Ablaze/Floorp"),
                  "librewolf.exe": ("LibreWolf",), "waterfox.exe": ("Waterfox",), "zen.exe": ("zen", "Zen")}
KEEP_MINUTES = 30                      # a page seen this long ago is no longer "active"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# name, host endings. The first matching entry names the site.
SITES = (
    ("YouTube", ("youtube.com", "youtu.be", "youtube-nocookie.com")),
    ("SoundCloud", ("soundcloud.com", "snd.sc")),
    ("Pornhub", ("pornhub.com", "pornhub.org", "pornhub.net")),
    ("XHamster", ("xhamster.com", "xhamster.desi", "xhamster2.com", "xhamster3.com", "xhamster.one")),
    ("XVideos", ("xvideos.com", "xvideos.es", "xvideos2.com", "xvideos3.com")),
    ("XNXX", ("xnxx.com", "xnxx.tv")),
    ("RedTube", ("redtube.com",)),
    ("YouPorn", ("youporn.com",)),
    ("SpankBang", ("spankbang.com",)),
    ("Eporner", ("eporner.com",)),
    ("Tube8", ("tube8.com",)),
    ("Vimeo", ("vimeo.com",)),
    ("Dailymotion", ("dailymotion.com", "dai.ly")),
    ("Twitch", ("twitch.tv",)),
    ("TikTok", ("tiktok.com",)),
    ("Bandcamp", ("bandcamp.com",)),
)
ADULT = {"Pornhub", "XHamster", "XVideos", "XNXX", "RedTube", "YouPorn", "SpankBang", "Eporner", "Tube8"}


def site_of(url):
    host = (urlparse(url or "").hostname or "").lower()
    for name, ends in SITES:
        if any(host == e or host.endswith("." + e) for e in ends):
            return name
    return None


def is_video_page(url):
    """True for the address of a single video / track (not a home page, search or feed)."""
    site = site_of(url)
    if site is None:
        return False
    u = urlparse(url)
    host = (u.hostname or "").lower()
    path = u.path or "/"
    segs = [s for s in path.split("/") if s]
    q = parse_qs(u.query)
    if site == "YouTube":
        if host.endswith("youtu.be"):
            return len(segs) >= 1
        return (path.startswith("/watch") and "v" in q) or (segs[:1] in (["shorts"], ["live"], ["embed"]) and len(segs) >= 2)
    if site == "SoundCloud":
        return len(segs) >= 2 and segs[0] not in ("you", "discover", "search", "stream", "feed", "upload", "pages", "charts")
    if site == "Pornhub":
        return path.startswith("/view_video") and "viewkey" in q or path.startswith("/embed/")
    if site == "XHamster":
        return "videos" in segs[:2] and len(segs) >= 2
    if site == "XVideos":
        return bool(segs) and (segs[0].startswith("video") or segs[0] == "embedframe") and len(segs) >= 1 and path != "/video"
    if site == "Twitch":
        return segs[:1] == ["videos"] or (len(segs) >= 3 and segs[1] == "clip") or segs[:1] == ["clip"]
    if site == "TikTok":
        return "video" in segs
    if site == "Bandcamp":
        return "track" in segs or "album" in segs
    if site == "Dailymotion":
        return "video" in segs or host.endswith("dai.ly")
    return len(segs) >= 1                                   # the other sites: any page below the front page


def normalise(url):
    """The browser's address bar often hides 'https://': put it back. '' when it isn't an address."""
    url = (url or "").strip()
    if not url or " " in url:
        return ""
    if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.I):
        url = "https://" + url
    return url if urlparse(url).hostname else ""


def clean_title(title, site):
    """'Song - YouTube - Google Chrome' -> 'Song'."""
    t = (title or "").strip()
    names = "|".join("Microsoft.? ?Edge" if n == "Microsoft Edge" else re.escape(n) for n in BROWSER_NAMES)
    t = re.sub(r"\s+[-–—•|]\s+(" + names + r").*$", "", t, flags=re.I)
    t = re.sub(r"\s+[-–—•|]\s+(YouTube|SoundCloud|Pornhub(\.com)?|xHamster|XVIDEOS(\.COM)?|Vimeo|Twitch)$", "", t, flags=re.I)
    return t.strip() or (site or "")


# ------------------------------------------------------------------ reading the browser (Windows)
UIA_SCRIPT = r"""
Add-Type -AssemblyName UIAutomationClient
$h=[IntPtr]%d
$root=[System.Windows.Automation.AutomationElement]::FromHandle($h)
$cond=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
$edits=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond)
$best=''
foreach($e in $edits){
  try{ $p=$e.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern); $v=$p.Current.Value }catch{ continue }
  if(-not $v){ continue }
  $n=$e.Current.Name
  if($n -match 'address|adres|adresse|indirizzo|direcci|endere|url|location|\u5730\u5740|\u30a2\u30c9\u30ec\u30b9|\uc8fc\uc18c|\u0430\u0434\u0440\u0435\u0441'){ $best=$v; break }
  if(-not $best -and $v -match '^(https?://|[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+(/|$))'){ $best=$v }
}
[Console]::Out.Write($best)
"""


def _window_info(hwnd):
    """(hwnd, process exe name in lower case, window title) of one window. Windows only."""
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)         # PROCESS_QUERY_LIMITED_INFORMATION
    exe = ""
    if handle:
        size = wintypes.DWORD(520)
        path = ctypes.create_unicode_buffer(520)
        if kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)):
            exe = os.path.basename(path.value).lower()
        kernel32.CloseHandle(handle)
    return int(hwnd), exe, buf.value


def foreground_window():
    """(hwnd, process exe name in lower case, window title) of the active window, or None. Windows only."""
    if not IS_WIN:
        return None
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        return _window_info(hwnd) if hwnd else None
    except Exception:                                                   # noqa: BLE001
        return None


def browser_windows():
    """[(hwnd, exe, title)] of every visible browser window, whether or not it is in front. Windows only."""
    if not IS_WIN:
        return []
    found = []
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def each(hwnd, _lparam):
            try:
                if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
                    info = _window_info(hwnd)
                    if info[1] in BROWSER_EXES:
                        found.append(info)
            except Exception:                                           # noqa: BLE001
                pass
            return True
        user32.EnumWindows(proto(each), 0)
    except Exception:                                                   # noqa: BLE001
        return []
    return found


def read_address_bar(hwnd):
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command",
                              UIA_SCRIPT % int(hwnd)], capture_output=True, text=True, timeout=8,
                             creationflags=NO_WINDOW)
        return normalise(out.stdout.strip().splitlines()[0] if out.stdout.strip() else "")
    except Exception:                                                   # noqa: BLE001
        return ""


# ---- Firefox, Floorp, LibreWolf...: the open tabs are in a session file, so no address bar has to be read
def lz4_block_decompress(src):
    """Decompress one raw LZ4 block (Firefox's session files are made of one)."""
    out = bytearray()
    i, n = 0, len(src)
    while i < n:
        token = src[i]
        i += 1
        lit = token >> 4
        if lit == 15:
            while True:
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        out += src[i:i + lit]
        i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        mlen = token & 15
        if mlen == 15:
            while True:
                b = src[i]
                i += 1
                mlen += b
                if b != 255:
                    break
        mlen += 4
        start = len(out) - off
        if off <= 0 or start < 0:
            raise ValueError("bad LZ4 data")
        if off >= mlen:
            out += out[start:start + mlen]
        else:
            for _ in range(mlen):                      # a copy that overlaps itself repeats the pattern
                out.append(out[start])
                start += 1
    return bytes(out)


def read_mozlz4(path):
    """The JSON of a Firefox .jsonlz4 file as a Python object, or None."""
    try:
        raw = Path(path).read_bytes()
        if raw[:8] != b"mozLz40\0":
            return None
        import json
        return json.loads(lz4_block_decompress(raw[12:]).decode("utf-8", "replace"))
    except (OSError, ValueError, IndexError):
        return None


def firefox_session_files(exe, appdata=None):
    """The session files of a Firefox-family browser, newest first (every profile of it)."""
    base = Path(appdata or os.environ.get("APPDATA") or "")
    files = []
    for rel in FIREFOX_FAMILY.get(exe, ()):
        profiles = base / rel / "Profiles"
        if profiles.is_dir():
            files += [f for f in profiles.glob("*/sessionstore-backups/recovery.jsonlz4") if f.is_file()]
    return sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)


def session_pages(data):
    """(url, title) of the tab on screen in every window of a session."""
    out = []
    for win in (data or {}).get("windows", []) if isinstance(data, dict) else []:
        tabs = win.get("tabs") or []
        if not tabs:
            continue
        tab = tabs[min(max(int(win.get("selected", 1) or 1), 1), len(tabs)) - 1]
        entries = tab.get("entries") or []
        if not entries:
            continue
        e = entries[min(max(int(tab.get("index", len(entries)) or len(entries)), 1), len(entries)) - 1]
        if e.get("url"):
            out.append((e["url"], e.get("title") or ""))
    return out


def firefox_session_url(exe, title, appdata=None):
    """The address of the page shown in the active Firefox-family window ('' when it can't be told). With several
    windows open the one whose title matches the window title wins."""
    for f in firefox_session_files(exe, appdata)[:1]:
        pages = session_pages(read_mozlz4(f))
        if not pages:
            return ""
        t = (title or "").strip()
        if t:
            for url, ptitle in pages:
                if ptitle and (t.startswith(ptitle) or ptitle in t):
                    return normalise(url)
            return ""                                       # the file is a little behind: the next look will find it
        return normalise(pages[0][0])
    return ""


# ---- what is playing right now (any site, any browser, also tabs that are in the background)
MEDIA_SCRIPT = r"""
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask=([System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function Await($op,$type){ $t=$asTask.MakeGenericMethod($type).Invoke($null,@($op)); [void]$t.Wait(-1); $t.Result }
$M=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$P=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties,Windows.Media.Control,ContentType=WindowsRuntime]
$mgr=Await ($M::RequestAsync()) $M
$out=@()
foreach($s in $mgr.GetSessions()){
  if([int]$s.GetPlaybackInfo().PlaybackStatus -ne 4){ continue }
  $p=Await ($s.TryGetMediaPropertiesAsync()) $P
  $out+=[pscustomobject]@{title=[string]$p.Title;artist=[string]$p.Artist;app=[string]$s.SourceAppUserModelId}
}
[Console]::Out.Write((ConvertTo-Json -InputObject @($out) -Compress))
"""


def parse_media(text):
    """[{"title", "artist", "app"}] from the script's JSON (one object or a list); sessions without a title are dropped."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return []
    if isinstance(data, dict):
        data = [data]
    out = []
    for item in data if isinstance(data, list) else []:
        if isinstance(item, dict) and str(item.get("title") or "").strip():
            out.append({"title": str(item["title"]).strip(), "artist": str(item.get("artist") or "").strip(),
                        "app": str(item.get("app") or "")})
    return out


def playing_media():
    """What Windows' media controls say is playing right now (Windows 10 1809 or newer); [] when unknown."""
    if not IS_WIN:
        return []
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command",
                              MEDIA_SCRIPT], capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=12, creationflags=NO_WINDOW)
        return parse_media(out.stdout.strip())
    except Exception:                                                   # noqa: BLE001
        return []


def same_title(media, tab):
    """True when a window / tab / history title belongs to the media title that is playing (they often differ by the
    site and browser name that the page adds)."""
    a, b = " ".join((media or "").casefold().split()), " ".join((tab or "").casefold().split())
    if len(a) < 3 or len(b) < 3:
        return False
    return a in b or (len(b) >= 12 and b in a)


# Chrome-type browsers: folder under %LOCALAPPDATA% that holds the profiles ("User Data"), or the profile itself (Opera)
CHROMIUM_FAMILY = {"chrome.exe": ("Google/Chrome/User Data",), "msedge.exe": ("Microsoft/Edge/User Data",),
                   "brave.exe": ("BraveSoftware/Brave-Browser/User Data",), "vivaldi.exe": ("Vivaldi/User Data",),
                   "chromium.exe": ("Chromium/User Data",), "opera.exe": ("Opera Software/Opera Stable",),
                   "opera_gx.exe": ("Opera Software/Opera GX Stable",), "operagx.exe": ("Opera Software/Opera GX Stable",),
                   "arc.exe": ("Arc/User Data",)}
HISTORY_MINUTES = 90


def chromium_history_files(exe, base=None):
    root = Path(base or os.environ.get("LOCALAPPDATA") or "")
    roaming = Path(os.environ.get("APPDATA") or "")
    files = []
    for rel in CHROMIUM_FAMILY.get(exe, ()):
        for top in (root, roaming):
            folder = top / rel
            if folder.is_dir():
                files += [f for f in [folder / "History", *folder.glob("Profile */History"), *folder.glob("Default/History")]
                          if f.is_file()]
    return sorted(set(files), key=lambda f: f.stat().st_mtime, reverse=True)


def chromium_history_url(exe, title, base=None, clock=time.time):
    """The address of the page with this title that a Chrome-type browser visited most recently ('' when none). The
    history file is in use, so a copy of it is read."""
    t = (title or "").strip()
    if len(t) < 3:
        return ""
    since = (int(clock()) - HISTORY_MINUTES * 60 + 11644473600) * 1000000     # Chrome counts microseconds since 1601
    for f in chromium_history_files(exe, base)[:4]:
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(suffix=".sqlite")
            os.close(fd)
            shutil.copyfile(f, tmp)
            con = sqlite3.connect(tmp)
            try:
                rows = con.execute("SELECT url, title FROM urls WHERE last_visit_time > ? ORDER BY last_visit_time DESC "
                                   "LIMIT 200", (since,)).fetchall()
            finally:
                con.close()
        except (OSError, sqlite3.Error):
            continue
        finally:
            if tmp:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        for url, ptitle in rows:
            if same_title(t, ptitle or ""):
                return normalise(url)
    return ""


def session_tabs(data):
    """(url, title) of the page every tab of a Firefox session is on, background tabs too."""
    out = []
    for win in (data or {}).get("windows", []) if isinstance(data, dict) else []:
        for tab in win.get("tabs") or []:
            entries = tab.get("entries") or []
            if not entries:
                continue
            try:
                e = entries[min(max(int(tab.get("index", len(entries)) or len(entries)), 1), len(entries)) - 1]
            except (TypeError, ValueError):
                continue
            if e.get("url"):
                out.append((e["url"], e.get("title") or ""))
    return out


def firefox_tab_url(title, appdata=None):
    """The address of the open tab (in any Firefox-type browser) whose title matches ('' when none)."""
    for exe in FIREFOX_FAMILY:
        for f in firefox_session_files(exe, appdata)[:1]:
            for url, ptitle in session_tabs(read_mozlz4(f)):
                if same_title(title, ptitle):
                    return normalise(url)
    return ""


def page_label(url):
    """The site's name: the well-known name, or the host without 'www.'."""
    host = (urlparse(url or "").hostname or "").lower()
    return site_of(url) or (host[4:] if host.startswith("www.") else host)


def is_playable_page(url):
    """A page that is worth offering while it is playing: a video page of a known site, or any web page."""
    if not url or urlparse(url).scheme not in ("http", "https"):
        return False
    return is_video_page(url) if site_of(url) else bool(urlparse(url).hostname)


class Reader:
    """Looks at the browsers. Calling it returns ("keep", None) when nothing new can be told (the active window isn't a
    browser), ("none", None) when the browser in use is on something that isn't a video page, ("page", {...}) otherwise.
    A page that is playing sound or video wins over everything else, in any browser, in front or behind."""

    MEDIA_EVERY = 6                                                     # seconds between two looks at the media controls
    GIVE_UP = 20                                                        # seconds before a title that had no address is tried again

    def __init__(self, foreground=foreground_window, address=read_address_bar, fallback=None, media=playing_media,
                 windows=browser_windows, history=chromium_history_url, tabs=firefox_tab_url, clock=time.time):
        self.foreground, self.address = foreground, address
        self.fallback = fallback if fallback is not None else firefox_session_url   # (exe, title) -> address or ""
        self.media, self.windows, self.history, self.tabs, self.clock = media, windows, history, tabs, clock
        self._last = None                                               # (hwnd, title) already read
        self._media_at = -1e9
        self._playing = None                                            # ("page", {...}) of what is playing, or None
        self._recent = None                                             # the page that was playing last (kept while paused)
        self._known = {}                                                # media title -> (address or "", when)

    def _address_of(self, window):
        hwnd, exe, title = window
        url = normalise(self.address(hwnd))
        if not url and exe in FIREFOX_FAMILY:
            url = self.fallback(exe, title) or ""
        return url

    def _find_url(self, title):
        """The address of the page that is playing `title`: the window showing it, or a tab in the background."""
        fg = self.foreground()
        wins = sorted(self.windows(), key=lambda w: not (fg and w[0] == fg[0]))
        for w in wins:
            if same_title(title, w[2]):
                url = self._address_of(w)
                if is_playable_page(url):
                    return url
        url = self.tabs(title) or ""
        if is_playable_page(url):
            return url
        for exe in sorted({w[1] for w in wins} & set(CHROMIUM_FAMILY)):
            url = self.history(exe, title) or ""
            if is_playable_page(url):
                return url
        return ""

    def _look_at_media(self):
        now = self.clock()
        playing = [m for m in self.media() or [] if m.get("title")]
        found = None
        for m in playing:
            title = m["title"]
            url, when = self._known.get(title, ("", -1e9))
            if not url and now - when > self.GIVE_UP:
                url = self._find_url(title)
                self._known[title] = (url, now)
            if url:
                site = page_label(url)
                shown = clean_title(title, site)
                found = ("page", {"url": url, "site": site, "title": shown or title, "seen": now, "playing": True})
                break
        for title in [t for t in self._known if t not in {m["title"] for m in playing}]:
            del self._known[title]                                      # stopped: forget it (and any failed try)
        self._playing = found
        if found:
            self._recent = found[1]

    def __call__(self):
        now = self.clock()
        if now - self._media_at >= self.MEDIA_EVERY:
            self._media_at = now
            try:
                self._look_at_media()
            except Exception:                                           # noqa: BLE001
                self._playing = None
        if self._playing:
            return self._playing[0], dict(self._playing[1], seen=now)
        fg = self.foreground()
        if not fg or fg[1] not in BROWSER_EXES:
            return "keep", None
        hwnd, exe, title = fg
        if self._last == (hwnd, title) and self._last_result is not None:
            return self._last_result
        url = self._address_of(fg)                                      # browsers hide the 'https://'
        if url and is_video_page(url):
            site = site_of(url)
            res = ("page", {"url": url, "site": site, "title": clean_title(title, site), "seen": time.time()})
        elif url and self._recent and url == self._recent["url"]:       # paused on the page that was playing
            res = ("page", dict(self._recent, seen=time.time()))
        else:
            res = ("none", None)
        self._last, self._last_result = (hwnd, title), res
        return res

    _last_result = None


class PageWatcher:
    """Remembers the last video page seen in a browser. `poll()` is one look (call it from a helper thread); `page` is
    the page to offer (None when there is none or it is too old). `on_change(page)` is called when that changes."""

    def __init__(self, reader=None, on_change=None, keep_minutes=KEEP_MINUTES, clock=time.time):
        self.reader = reader or Reader()
        self.on_change = on_change
        self.keep = keep_minutes * 60
        self.clock = clock
        self._page = None

    @property
    def page(self):
        p = self._page
        if p and self.clock() - p["seen"] > self.keep:
            return None
        return p

    def poll(self):
        before = self.page and self.page["url"]
        try:
            kind, data = self.reader()
        except Exception:                                               # noqa: BLE001
            return False
        if kind == "page":
            self._page = dict(data, seen=self.clock())
        elif kind == "none":
            self._page = None
        now = self.page and self.page["url"]
        if now != before:
            if self.on_change:
                self.on_change(self.page)
            return True
        return False


# ------------------------------------------------------------------ the download
def destination_for(site):
    cfg = load_config()
    key = "youtube_dest" if site in ("YouTube", "SoundCloud") else "sites_dest"
    saved = cfg.get(key)
    if saved and Path(saved).exists():
        return Path(saved)
    return Path.home() / "Downloads"


def build_options(page_site, dest, ffmpeg, hook, kind, impersonate=False):
    """yt-dlp options for downloading one page as 'mp4' or 'mp3' (the same recipe as the tools' tabs)."""
    from toolbox_app.tools import videosites as vs
    opts = vs.build_options(Path(dest), ffmpeg, hook, kind, "Best available" if kind == "mp4" else "192 kbps (recommended)",
                            False, 0, "None", impersonate)
    if page_site in ("YouTube", "SoundCloud"):
        from toolbox_app.core import youtube_options
        opts.update(youtube_options())
    return opts


def download(page, kind, ytdlp=None, ffmpeg=None, dest=None, cancel=None, progress=None):
    """Download `page` ({"url","site","title"}) as kind 'mp4' / 'mp3'. Runs in the calling (helper) thread.
    Returns (ok, message, folder). Never raises."""
    from toolbox_app import core
    from toolbox_app.tools import videosites as vs
    yt = ytdlp or core.yt_dlp
    if yt is None:
        return False, "The downloader (yt-dlp) isn't available in this build.", None
    ffmpeg = ffmpeg or core.find_ffmpeg()
    if kind == "mp3" and not ffmpeg:
        return False, "MP3 needs ffmpeg, which wasn't found.", None
    dest = Path(dest) if dest else destination_for(page["site"])
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return False, f"Can't use the folder {dest}: {e.strerror or e}", None
    url = page["url"]
    can_imp = vs.impersonation_available()
    last = ""
    for as_browser in ((False, True) if can_imp else (False,)):
        def hook(d):
            if cancel is not None and cancel.is_set():
                raise core.Cancelled()
            if progress is None:
                return
            try:
                if d.get("status") == "downloading":
                    total = d.get("total_bytes") or d.get("total_bytes_estimate")
                    if total:
                        pct = 100.0 * (d.get("downloaded_bytes") or 0) / total
                        progress(min(99.0, pct), f"Downloading {pct:.0f}%")
                elif d.get("status") == "finished":
                    progress(None, "Processing...")
            except Exception:                                            # noqa: BLE001 - a progress report never stops a download
                pass
        opts = build_options(page["site"], dest, ffmpeg, hook, kind, as_browser)
        try:
            with yt.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
            if info is None:
                raise RuntimeError("Nothing could be downloaded from this page.")
            title = info.get("title") or page.get("title") or url
            return True, title, str(dest)
        except Exception as e:                                           # noqa: BLE001 - includes yt-dlp's own errors
            if cancel is not None and cancel.is_set():
                return False, "Cancelled.", None
            lines = ANSI_RE.sub("", str(e)).strip().splitlines()
            last = lines[-1] if lines else "unknown error"
            if not vs.looks_blocked(last):
                break
    return False, vs.explain_error(last, can_imp), None


def run_async(page, kind, on_done, **kw):
    """Download in a helper thread; on_done(ok, message, folder) is called from that thread."""
    def run():
        res = download(page, kind, **kw)
        try:
            on_done(*res)
        except Exception:                                                # noqa: BLE001
            pass
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def run_as_job(page, kind, on_done, tool="Tray download", **kw):
    """Like run_async, but the download is a job of the job queue: the Jobs window lists it with its progress, it can be cancelled
    there, it waits its turn when other jobs are running, and how it ended is remembered. on_done(ok, message, folder) is
    still called (from the job's thread) so the caller can say how it went. Returns the Job."""
    from toolbox_app import jobs
    cancel = threading.Event()
    title = "Download %s: %s" % (kind.upper(), jobs.short(page.get("title") or page["url"], 70))

    def run():
        res = download(page, kind, cancel=cancel, progress=jobs.report, **kw)
        ok, message, folder = res
        job = jobs.current()
        if job is not None:
            if ok:
                job.ok += 1
                job.message = "Saved to %s" % folder
                job.result_path = str(folder or "")
            elif not cancel.is_set():
                job.errors.append(str(message))
                job.error = str(message)
        try:
            on_done(*res)
        except Exception:                                                # noqa: BLE001
            pass
    return jobs.QUEUE.submit(tool, title, run, cancel, owner=None, private=page.get("site") in ADULT, quiet=True)


class PageLoop:
    """Calls watcher.poll() every few seconds in a helper thread, until stop()."""

    def __init__(self, watcher, interval=2.5):
        self.watcher, self.interval = watcher, interval
        self._stop = threading.Event()
        self._thread = None

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.running:
            return False
        self._stop = threading.Event()

        def run(stop=self._stop):
            while not stop.is_set():
                try:
                    self.watcher.poll()
                except Exception:                                        # noqa: BLE001
                    pass
                stop.wait(self.interval)
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self._stop.set()


def menu_items(page):
    """The tray lines for a page: a heading with the site and title, then 'Download video as' with MP4 / MP3.
    SoundCloud and Bandcamp are audio, so they only offer MP3."""
    if not page:
        return []
    site = page["site"]
    kinds = [("MP3", "dl:mp3")] if site in ("SoundCloud", "Bandcamp") else [("MP4", "dl:mp4"), ("MP3", "dl:mp3")]
    return [(f"{site}: {page.get('title') or ''}"[:60], None),
            ("Download track as" if site in ("SoundCloud", "Bandcamp") else "Download video as", kinds)]
