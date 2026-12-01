"""Search an online library of free sound effects (Openverse: openly licensed audio, mostly Freesound) and download one.

No account or key is needed. No tkinter in here; the Soundboard turns a downloaded file into a sound with its usual
convert_to_wav, so a sound found here is added exactly like an mp3 the person chose.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from collections import namedtuple
from pathlib import Path

OPENVERSE = "https://api.openverse.org/v1/audio/"
PAGE_SIZE = 20
SOURCE = "freesound"                      # only this collection: sound effects (without it music tracks come back too)
MAX_BYTES = 40 * 1024 * 1024
USER_AGENT = "Toolbox-SoundSearch/1.0"
LICENSE_INFO = "Sounds come from Openverse, a free library of openly licensed audio (mostly Freesound). Check a sound's license before you share it: most want the creator's name."

SECURE_PREFIXES = ("https://",)            # the automatic tests add their own local server here


def _secure(url):
    return str(url).lower().startswith(SECURE_PREFIXES)


Sound = namedtuple("Sound", "id title creator license seconds url landing filetype attribution")


class SfxError(Exception):
    """Something to tell the person in plain words."""


def _license(item):
    lic = str(item.get("license") or "").strip()
    ver = str(item.get("license_version") or "").strip()
    if not lic:
        return "unknown"
    return ("CC0" if lic.lower() == "cc0" else "CC " + lic.upper()) + (f" {ver}" if ver and lic.lower() != "cc0" else "")


def parse(data):
    """Openverse's JSON -> ([Sound], total). Entries without a downloadable https link are skipped."""
    if not isinstance(data, dict):
        raise SfxError("The sound library sent something unexpected.")
    out = []
    for r in data.get("results") or []:
        if not isinstance(r, dict):
            continue
        url = str(r.get("url") or "")
        if not _secure(url) or r.get("mature"):
            continue
        ms = r.get("duration")
        out.append(Sound(str(r.get("id", "")), str(r.get("title") or "Untitled").strip()[:120] or "Untitled",
                         str(r.get("creator") or "unknown"), _license(r), (float(ms) / 1000.0) if isinstance(ms, (int, float)) else 0.0,
                         url, str(r.get("foreign_landing_url") or ""), str(r.get("filetype") or "").lower(),
                         str(r.get("attribution") or "")))
    return out, int(data.get("result_count") or 0)


def search(query, page=1, page_size=PAGE_SIZE, base=OPENVERSE, timeout=30):
    """([Sound], total hits) for a word or two. Raises SfxError."""
    query = " ".join(str(query or "").split())[:100]
    if not query:
        raise SfxError("Type what you are looking for (for example: door slam, laugh, explosion).")
    url = base + "?" + urllib.parse.urlencode({"q": query, "page": max(1, int(page)), "page_size": page_size, "mature": "false", "source": SOURCE})
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(5 * 1024 * 1024)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise SfxError("The sound library says too many searches were made. Wait a minute and try again.") from None
        raise SfxError(f"The sound library didn't answer properly ({e.code}).") from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise SfxError(f"Couldn't reach the sound library ({getattr(e, 'reason', e)}). Check your internet connection.") from None
    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        raise SfxError("The sound library sent something unexpected.") from None
    return parse(data)


def download(url, folder, timeout=60, cancelled=None):
    """Download one sound file into `folder`; returns its Path. Only https links, at most MAX_BYTES."""
    if not _secure(url):
        raise SfxError("That sound is not on a secure link, so it was not downloaded.")
    ext = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if ext not in (".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".opus"):
        ext = ".mp3"
    dst = Path(folder) / ("sound" + ext)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r, open(dst, "wb") as f:
            total = 0
            while True:
                chunk = r.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_BYTES:
                    raise SfxError("That sound is too big to import (over 40 MB).")
                if cancelled is not None and cancelled():
                    raise SfxError("Cancelled.")
                f.write(chunk)
    except urllib.error.HTTPError as e:
        raise SfxError(f"The sound couldn't be downloaded ({e.code}).") from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise SfxError(f"The sound couldn't be downloaded ({getattr(e, 'reason', e)}).") from None
    if dst.stat().st_size < 200:
        raise SfxError("The download was empty.")
    return dst
