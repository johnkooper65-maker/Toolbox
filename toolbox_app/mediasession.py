"""Whatever else is playing on this PC, for the main menu's "Now playing" widget: Windows keeps one "media session" for every program that
plays something (a video in a browser, VLC, Media Player, Apple Music, a game launcher, ...). This asks for that list the way the Windows
volume pop-up does, so the widget can name the song or video and press previous / play-pause / next for it. Spotify has its own, faster
way (spotify.py) and is left out here; the MP3 Player has its own too.

The answer is asked for in the background (a small PowerShell script, at most every few seconds, and only while the widget is on the
menu); state() hands back the answer that is already there. Nothing is played or changed by asking."""
import json
import os
import re
import threading
import time

from toolbox_app.core import DATA_DIR

ART_DIR = DATA_DIR / "media_art"
EVERY_PLAYING, EVERY_IDLE, FRESH = 3.0, 8.0, 7.0
SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait(-1) | Out-Null; $task.Result }
[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime] | Out-Null
$mgr = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
$artDir = $env:TOOLBOX_MEDIA_ART
$out = @()
foreach ($s in $mgr.GetSessions()) {
  try {
    $p = Await ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
    $art = ''
    if ($artDir -and $p.Thumbnail) {
      try {
        $key = [string]$s.SourceAppUserModelId + '|' + [string]$p.Artist + '|' + [string]$p.Title
        $sha = [System.Security.Cryptography.SHA1]::Create()
        $name = ([System.BitConverter]::ToString($sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($key.ToLower()))) -replace '-', '').Substring(0, 24)
        $file = Join-Path $artDir ($name + '.img')
        if (-not (Test-Path $file)) {
          New-Item -ItemType Directory -Force -Path $artDir | Out-Null
          $stream = Await ($p.Thumbnail.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
          $size = [uint32]$stream.Size
          if ($size -gt 0 -and $size -lt 8000000) {
            $reader = New-Object Windows.Storage.Streams.DataReader($stream)
            Await ($reader.LoadAsync($size)) ([uint32]) | Out-Null
            $bytes = New-Object byte[] $size
            $reader.ReadBytes($bytes)
            [System.IO.File]::WriteAllBytes($file, $bytes)
          }
        }
        if (Test-Path $file) { $art = $file }
      } catch { }
    }
    $out += @{ app = [string]$s.SourceAppUserModelId; artist = [string]$p.Artist; title = [string]$p.Title; album = [string]$p.AlbumTitle
               status = [string]$s.GetPlaybackInfo().PlaybackStatus; art = $art }
  } catch { }
}
ConvertTo-Json -Compress -InputObject @($out)
"""
KNOWN = (("spotify", "Spotify"), ("msedge", "Edge"), ("chrome", "Chrome"), ("firefox", "Firefox"), ("brave", "Brave"), ("opera", "Opera"),
         ("vivaldi", "Vivaldi"), ("zunemusic", "Media Player"), ("zunevideo", "Media Player"), ("mediaplayer", "Media Player"),
         ("wmplayer", "Media Player"), ("applemusic", "Apple Music"), ("itunes", "iTunes"), ("vlc", "VLC"), ("mpv", "mpv"),
         ("potplayer", "PotPlayer"), ("musicbee", "MusicBee"), ("foobar", "foobar2000"), ("winamp", "Winamp"), ("aimp", "AIMP"),
         ("tidal", "TIDAL"), ("deezer", "Deezer"), ("amazonmusic", "Amazon Music"), ("discord", "Discord"), ("netflix", "Netflix"),
         ("primevideo", "Prime Video"), ("disney", "Disney+"), ("twitch", "Twitch"), ("plex", "Plex"), ("kodi", "Kodi"),
         ("steam", "Steam"), ("toolbox", "Toolbox"))
_state = {"asked": 0.0, "got": 0.0, "data": None, "busy": False}


def friendly_app(app_id):
    """A readable name for a program's id: 'Chrome' for 'chrome.exe', 'Media Player' for 'Microsoft.ZuneMusic_8wekyb3d8bbwe!Microsoft.ZuneMusic'."""
    low = str(app_id or "").lower()
    for part, name in KNOWN:
        if part in low:
            return name
    base = re.split(r"[!_]", str(app_id or ""))[0].rsplit("\\", 1)[-1]
    base = re.sub(r"\.exe$", "", base, flags=re.I).split(".")[-1]
    base = re.sub(r"[-_]+", " ", base).strip()
    return base[:1].upper() + base[1:] if base else "Media"


def parse(text):
    """The sessions the script printed: a list of {"app", "name", "title", "artist", "album", "playing", "paused", "art"}, playing ones first.
    Spotify's own sessions and sessions with nothing to show are left out."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return []
    if isinstance(data, dict):
        data = [data]
    rows = []
    for row in data if isinstance(data, list) else []:
        if not isinstance(row, dict):
            continue
        app = str(row.get("app") or "")
        title, artist = str(row.get("title") or "").strip(), str(row.get("artist") or "").strip()
        status = str(row.get("status") or "").lower()
        if "spotify" in app.lower() or not (title or artist) or status in ("closed", "stopped"):
            continue
        art = str(row.get("art") or "")
        rows.append({"app": app, "name": friendly_app(app), "title": title, "artist": artist, "album": str(row.get("album") or "").strip(),
                     "playing": status == "playing", "paused": status != "playing", "art": art if art and os.path.isfile(art) else ""})
    rows.sort(key=lambda r: not r["playing"])
    return rows


def _run():
    import subprocess
    env = dict(os.environ, TOOLBOX_MEDIA_ART=str(ART_DIR))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", SCRIPT],
                           capture_output=True, text=True, timeout=12, creationflags=0x08000000, env=env, encoding="utf-8", errors="replace")
        return parse(r.stdout.strip()) if r.returncode == 0 else []
    except Exception:                                                  # noqa: BLE001 - no PowerShell, too slow...
        return []


def sessions(runner=None, now=None):
    """The media sessions as they were last asked for (asked again in the background when they are a few seconds old). [] when none /
    unknown, and always [] off Windows."""
    if runner is None and os.name != "nt":
        return []
    t = time.time() if now is None else now
    data = _state["data"] or []
    every = EVERY_PLAYING if any(r["playing"] for r in data) else EVERY_IDLE
    if not _state["busy"] and t - _state["asked"] >= every:
        _state["asked"], _state["busy"] = t, True

        def work():
            try:
                res = (runner or _run)()
            except Exception:                                          # noqa: BLE001
                res = []
            _state["data"], _state["got"], _state["busy"] = res, time.time() if now is None else now, False
        if runner is not None:
            work()
        else:
            threading.Thread(target=work, daemon=True).start()
        data = _state["data"] or []
    return data if t - _state["got"] <= FRESH else []


def best(runner=None, now=None):
    """The session to show (one that is playing, else a paused one), or None."""
    rows = sessions(runner, now)
    return rows[0] if rows else None


def reset():
    _state.update(asked=0.0, got=0.0, data=None, busy=False)
