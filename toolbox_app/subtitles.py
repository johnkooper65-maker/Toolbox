"""Subtitles for the quick viewer: reading .srt / .vtt / .ass / .ssa / .sub-less text files into cues, finding the
subtitle files that sit next to a video, and looking up which cue to show at a time.  No windows in here."""
import bisect
import re
from pathlib import Path

SUB_EXTS = (".srt", ".vtt", ".ass", ".ssa")
_TAGS = re.compile(r"<[^>]{1,40}>|\{\\[^}]*\}")


def _secs(h, m, s, frac):
    return int(h) * 3600 + int(m) * 60 + int(s) + (int((frac + "000")[:3]) / 1000.0 if frac else 0.0)


def clean(text):
    """One cue's text without formatting codes (<i>, {\\an8}, \\N ...), lines joined with newlines."""
    text = text.replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ")
    text = _TAGS.sub("", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return "\n".join(line.strip() for line in text.strip().splitlines() if line.strip())


_TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})\s*-->\s*(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})")


def parse_srt_vtt(text):
    """SubRip and WebVTT: blocks of an optional id, a 'start --> end' line and the text."""
    cues = []
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
    for block in re.split(r"\n\s*\n", text):
        lines = block.strip("\n").split("\n")
        for i, line in enumerate(lines):
            m = _TIME.search(line)
            if m:
                a = _secs(m.group(1) or 0, m.group(2), m.group(3), m.group(4))
                b = _secs(m.group(5) or 0, m.group(6), m.group(7), m.group(8))
                body = clean("\n".join(lines[i + 1:]))
                if body:
                    cues.append((a, b, body))
                break
    return cues


def _ass_time(s):
    m = re.match(r"\s*(\d+):(\d{1,2}):(\d{2})[.:](\d{1,3})", s)
    if not m:
        return None
    frac = m.group(4)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(frac) / (10 ** len(frac))


def parse_ass(text):
    """Advanced SubStation Alpha: the [Events] section's Dialogue lines (the Format line says where the fields are)."""
    cues = []
    fields = ["layer", "start", "end", "style", "name", "marginl", "marginr", "marginv", "effect", "text"]
    in_events = False
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿").split("\n"):
        line = raw.strip()
        if line.startswith("["):
            in_events = line.lower() == "[events]"
            continue
        if not in_events:
            continue
        low = line.lower()
        if low.startswith("format:"):
            fields = [f.strip().lower() for f in line.split(":", 1)[1].split(",")]
        elif low.startswith("dialogue:"):
            parts = line.split(":", 1)[1].lstrip().split(",", len(fields) - 1)
            if len(parts) < len(fields):
                continue
            row = dict(zip(fields, parts))
            a, b = _ass_time(row.get("start", "")), _ass_time(row.get("end", ""))
            body = clean(row.get("text", ""))
            if a is not None and b is not None and body:
                cues.append((a, b, body))
    return cues


def parse_text(text, ext=""):
    """Cues (start, end, text) sorted by start, from the text of a subtitle file."""
    ext = ext.lower()
    head = text[:400].lower()
    if ext in (".ass", ".ssa") or "[script info]" in head or "[events]" in text[:4000].lower():
        cues = parse_ass(text)
    else:
        cues = parse_srt_vtt(text)
    cues.sort(key=lambda c: (c[0], c[1]))
    return cues


def read_cues(path):
    """Cues from a subtitle file on disk (any usual text encoding)."""
    raw = Path(path).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        text = raw[3:].decode("utf-8", errors="replace")
    elif raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
    return parse_text(text, Path(path).suffix)


def find_sidecars(video_path):
    """Subtitle files next to a video: 'movie.srt', 'movie.en.srt', 'movie.nl.forced.ass' ... -> [(path, label)]."""
    p = Path(video_path)
    out = []
    try:
        names = sorted(f.name for f in p.parent.iterdir() if f.is_file())
    except OSError:
        return out
    stem = p.stem.lower()
    for n in names:
        low = n.lower()
        ext = Path(n).suffix
        if ext.lower() not in SUB_EXTS or not low.startswith(stem):
            continue
        rest = Path(n).stem[len(p.stem):].strip(" ._-")
        out.append((str(p.parent / n), rest or ext[1:].upper()))
    return out


class Track:
    """One subtitle track: a label and its cues (loaded straight away, or on first use by `loader`)."""

    def __init__(self, label, cues=None, loader=None):
        self.label, self._cues, self.loader = label, cues, loader
        self._starts = None
        self.failed = False

    @property
    def loaded(self):
        return self._cues is not None

    def set_cues(self, cues):
        self._cues = sorted(cues, key=lambda c: (c[0], c[1]))
        self._starts = [c[0] for c in self._cues]

    @property
    def cues(self):
        return self._cues or []

    def at(self, t):
        """The text to show at time t (seconds), or ''."""
        if not self._cues:
            return ""
        if self._starts is None:
            self._starts = [c[0] for c in self._cues]
        i = bisect.bisect_right(self._starts, t) - 1
        shown = []
        for j in range(i, max(-1, i - 4), -1):                 # overlapping cues: a few earlier ones may still be on
            a, b, body = self._cues[j]
            if a <= t < b:
                shown.append(body)
        return "\n".join(reversed(shown))


def parse_subtitle_streams(probe_text):
    """Subtitle streams in `ffmpeg -i` output -> [(index among subtitle streams, language, codec, title)] (text kinds only)."""
    out = []
    n = 0
    for line in probe_text.splitlines():
        m = re.search(r"Stream #\d+:\d+(?:\[[^\]]*\])?(?:\((\w+)\))?[^:]*: Subtitle: (\w+)", line)
        if m:
            lang, codec = m.group(1) or "", m.group(2).lower()
            if codec in ("subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text", "microdvd", "subviewer"):
                out.append((n, lang, codec, ""))
            n += 1
    return out
