"""Speech to text with a local Whisper model: subtitle files (.srt / .vtt / text), clipping subtitles to a piece of a video,
burning them into a video with ffmpeg, and the small program that runs inside the speech engine.

Nothing here has windows. The engine itself (a private Python with `faster-whisper`) is installed by transcribe_setup.py."""
import json
import math
import os
import re
import subprocess
from collections import namedtuple
from pathlib import Path

from toolbox_app.core import find_ffmpeg

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
Segment = namedtuple("Segment", "start end text")

# (id for faster-whisper, label, download size)
MODELS = [("tiny", "Tiny - fastest, rougher (75 MB)", "75 MB"),
          ("base", "Base - quick, fine for clear speech (145 MB)", "145 MB"),
          ("small", "Small - good all-round choice (480 MB)", "480 MB"),
          ("medium", "Medium - most accurate, slowest (1.5 GB)", "1.5 GB")]
DEFAULT_MODEL = "small"
LANGUAGES = [("Detect it myself", ""), ("English", "en"), ("Dutch", "nl"), ("German", "de"), ("French", "fr"), ("Spanish", "es"),
             ("Italian", "it"), ("Portuguese", "pt"), ("Polish", "pl"), ("Russian", "ru"), ("Ukrainian", "uk"), ("Turkish", "tr"),
             ("Swedish", "sv"), ("Danish", "da"), ("Norwegian", "no"), ("Arabic", "ar"), ("Hindi", "hi"), ("Japanese", "ja"),
             ("Korean", "ko"), ("Chinese", "zh")]
VIDEO_EXTS = (".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".flv", ".wmv", ".mpg", ".mpeg", ".ts")
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".wma")
MEDIA_EXTS = VIDEO_EXTS + AUDIO_EXTS


class TranscribeError(Exception):
    """Something to tell the person in plain words."""


# ================================================================ subtitle text
def srt_time(seconds):
    ms = max(0, int(round(float(seconds) * 1000)))
    h, rest = divmod(ms, 3_600_000)
    m, rest = divmod(rest, 60_000)
    s, ms = divmod(rest, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def vtt_time(seconds):
    return srt_time(seconds).replace(",", ".")


def to_srt(segments):
    blocks = []
    for n, seg in enumerate((s for s in segments if str(s.text).strip()), 1):
        blocks.append(f"{n}\n{srt_time(seg.start)} --> {srt_time(seg.end)}\n{str(seg.text).strip()}\n")
    return "\n".join(blocks)


def to_vtt(segments):
    out = ["WEBVTT", ""]
    for seg in segments:
        if str(seg.text).strip():
            out += [f"{vtt_time(seg.start)} --> {vtt_time(seg.end)}", str(seg.text).strip(), ""]
    return "\n".join(out)


def to_text(segments, with_times=False):
    lines = []
    for seg in segments:
        t = str(seg.text).strip()
        if t:
            lines.append((f"[{srt_time(seg.start)[:8]}] " if with_times else "") + t)
    return "\n".join(lines)


_TIME = r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
_ARROW = re.compile(_TIME + r"\s*-->\s*" + _TIME)


def _secs(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000.0


def parse_srt(text):
    """Segments from .srt (or .vtt) text. Raises TranscribeError when there is nothing in it that looks like subtitles."""
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
    segs = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        for i, ln in enumerate(lines):
            m = _ARROW.search(ln)
            if m:
                g = m.groups()
                start, end = _secs(*g[:4]), _secs(*g[4:])
                body = "\n".join(x.strip() for x in lines[i + 1:])
                if body and end > start:
                    segs.append(Segment(start, end, body))
                break
    if not segs:
        raise TranscribeError("That doesn't look like a subtitle (.srt) file.")
    return segs


def clip_segments(segments, start, end):
    """The subtitles that fall in the piece start..end of a video, moved so the piece begins at 0 (what a trimmed copy needs)."""
    out = []
    for seg in segments:
        if seg.end <= start or seg.start >= end:
            continue
        out.append(Segment(max(seg.start, start) - start, min(seg.end, end) - start, seg.text))
    return out


def split_long(segments, max_chars=84, max_seconds=7.0):
    """Cut very long subtitles at sentence ends / spaces so each one is easy to read on screen (time shared by length)."""
    out = []
    for seg in segments:
        text = " ".join(str(seg.text).split())
        if len(text) <= max_chars and seg.end - seg.start <= max_seconds * 1.6:
            out.append(Segment(seg.start, seg.end, text))
            continue
        parts, cur = [], ""
        for sentence in re.split(r"(?<=[.!?。！？])\s+", text):
            for word in sentence.split(" "):
                if cur and len(cur) + 1 + len(word) > max_chars:
                    parts.append(cur)
                    cur = word
                else:
                    cur = f"{cur} {word}".strip()
            if cur and len(cur) > max_chars * 0.6 and sentence.rstrip()[-1:] in ".!?。！？":
                parts.append(cur)
                cur = ""
        if cur:
            parts.append(cur)
        total = sum(len(p) for p in parts) or 1
        t = seg.start
        for p in parts:
            d = (seg.end - seg.start) * len(p) / total
            out.append(Segment(t, t + d, p))
            t += d
    return out


def duration_of(segments):
    return max((s.end for s in segments), default=0.0)


# ================================================================ burning subtitles into a video
def filter_path(path):
    """A file path as the ffmpeg 'subtitles' filter wants it (forward slashes; the drive colon and quotes escaped)."""
    p = str(path).replace("\\", "/")
    p = re.sub(r"^([A-Za-z]):", lambda m: m.group(1) + "\\:", p)
    for ch in ("'", ",", "[", "]", ";"):
        p = p.replace(ch, "\\" + ch)
    return p


def subtitle_filter(srt_path, font_size=22, margin=24):
    style = f"FontSize={int(font_size)},Outline=2,Shadow=0,MarginV={int(margin)},PrimaryColour=&H00FFFFFF&,OutlineColour=&H00000000&,BorderStyle=1"
    return f"subtitles='{filter_path(srt_path)}':force_style='{style}'"


def burn_supported(ffmpeg=None):
    """Does this ffmpeg have the 'subtitles' filter (it needs the libass part)?"""
    ff = ffmpeg or find_ffmpeg()
    if not ff:
        return False
    try:
        r = subprocess.run([ff, "-hide_banner", "-filters"], capture_output=True, text=True, errors="replace",
                           creationflags=NO_WINDOW, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(re.search(r"^\s*\S+\s+subtitles\s", r.stdout, re.M))


def burn_command(video, srt_path, dst, ffmpeg=None, font_size=22, has_audio=True):
    ff = ffmpeg or find_ffmpeg()
    if not ff:
        raise TranscribeError("Burning subtitles needs ffmpeg. Run build.bat again (it installs imageio-ffmpeg).")
    cmd = [ff, "-y", "-v", "error", "-nostdin", "-progress", "pipe:1", "-nostats", "-i", str(video),
           "-vf", subtitle_filter(srt_path, font_size), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
    cmd += ["-c:a", "copy"] if has_audio else ["-an"]
    if str(dst).lower().endswith((".mp4", ".m4v", ".mov")):
        cmd += ["-movflags", "+faststart"]
    return cmd + [str(dst)]


def run_ffmpeg_progress(cmd, seconds, dst, progress=None, cancelled=None, cwd=None):
    """Run an ffmpeg command that was made with '-progress pipe:1'. progress(0..1). Removes the half file on error / cancel."""
    import threading
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", creationflags=NO_WINDOW,
                            cwd=cwd)
    errs = []
    t = threading.Thread(target=lambda: errs.extend(proc.stderr.read().splitlines()), daemon=True)
    t.start()
    try:
        for line in proc.stdout:
            if cancelled is not None and cancelled():
                proc.terminate()
                proc.wait()
                Path(dst).unlink(missing_ok=True)
                raise TranscribeError("Cancelled.")
            m = re.match(r"out_time_(?:us|ms)=(\d+)", line)
            if m and seconds and progress is not None:
                progress(min(int(m.group(1)) / 1e6 / seconds, 0.99))
        proc.wait()
    finally:
        t.join(timeout=2)
    if proc.returncode != 0:
        Path(dst).unlink(missing_ok=True)
        msg = [x for x in errs if x.strip()]
        raise TranscribeError("ffmpeg couldn't do that: " + (msg[-1][:200] if msg else "unknown error"))
    if progress is not None:
        progress(1.0)
    return Path(dst)


def burn(video, srt_text, dst, seconds, ffmpeg=None, progress=None, cancelled=None, font_size=22, has_audio=True, tmp_dir=None):
    """Draw the subtitles into a copy of the video. `srt_text` is .srt text."""
    import tempfile
    ff = ffmpeg or find_ffmpeg()
    if not burn_supported(ff):
        raise TranscribeError("This copy of ffmpeg can't draw subtitles. The subtitles file can still be used in a video player.")
    parse_srt(srt_text)
    folder = Path(tempfile.mkdtemp(prefix="toolbox_subs_", dir=tmp_dir))
    try:
        srt = folder / "subs.srt"
        srt.write_text(srt_text, encoding="utf-8")
        cmd = burn_command(video, "subs.srt", dst, ff, font_size, has_audio)       # (relative: nothing in a path to escape)
        return run_ffmpeg_progress(cmd, seconds, dst, progress, cancelled, cwd=str(folder))
    finally:
        import shutil
        shutil.rmtree(folder, ignore_errors=True)


# ================================================================ the program that runs in the speech engine
RUNNER = r'''# Runs inside Toolbox's private speech engine (Python with faster-whisper). Not meant to be started by hand.
import argparse, json, os, sys

def say(*parts):
    print(*parts, flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio")
    ap.add_argument("--model", default="small")
    ap.add_argument("--models", default="models")
    ap.add_argument("--language", default="")
    ap.add_argument("--task", default="transcribe")
    ap.add_argument("--out")
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--threads", type=int, default=0)
    a = ap.parse_args()
    if a.selftest:
        import faster_whisper
        say("SELFTEST-OK", getattr(faster_whisper, "__version__", ""))
        return 0
    from faster_whisper import WhisperModel
    say("STATUS Loading the speech model (the first time it is downloaded)...")
    model = WhisperModel(a.model, device="cpu", compute_type="int8", download_root=a.models, cpu_threads=a.threads or 0)
    if a.prepare:
        say("MODEL-OK")
        return 0
    say("STATUS Listening...")
    segments, info = model.transcribe(a.audio, language=(a.language or None), task=a.task, vad_filter=True, beam_size=5)
    total = float(getattr(info, "duration", 0) or 0)
    out = []
    for seg in segments:
        out.append({"start": float(seg.start), "end": float(seg.end), "text": seg.text.strip()})
        if total:
            say("PROGRESS", round(min(0.99, float(seg.end) / total), 4))
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"language": getattr(info, "language", ""), "duration": total, "segments": out}, f, ensure_ascii=False)
    say("DONE")
    return 0

try:
    sys.exit(main())
except SystemExit:
    raise
except BaseException as e:
    say("ERROR", type(e).__name__ + ": " + str(e)[:300])
    sys.exit(1)
'''


def parse_runner_output(lines):
    """From the runner's output lines: (last progress fraction or None, last status text, error text or '')."""
    frac, status, err = None, "", ""
    for ln in lines:
        ln = ln.strip()
        if ln.startswith("PROGRESS "):
            try:
                frac = float(ln.split()[1])
            except (IndexError, ValueError):
                pass
        elif ln.startswith("STATUS "):
            status = ln[7:]
        elif ln.startswith("ERROR "):
            err = ln[6:]
    return frac, status, err


def explain_error(text):
    low = str(text or "").lower()
    if any(w in low for w in ("connectionerror", "maxretry", "connection", "offline", "name resolution", "timed out", "huggingface")):
        return "The speech model couldn't be downloaded. Check your internet connection and try again."
    if "no space left" in low or "errno 28" in low:
        return "There is not enough free disk space for the speech model."
    if "memoryerror" in low or "out of memory" in low or "bad_alloc" in low:
        return "This computer ran out of memory. Try a smaller model."
    if "invalid data found" in low or "averror" in low or "no such file" in low or "could not open" in low:
        return "That file could not be read as sound or video."
    return "Transcribing stopped: " + str(text)[:200]


def read_result(path):
    """(language, duration, [Segment]) from the runner's result file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        segs = [Segment(float(s["start"]), float(s["end"]), str(s["text"]).strip()) for s in data.get("segments", [])]
    except (OSError, ValueError, KeyError, TypeError):
        raise TranscribeError("The speech engine gave an answer that could not be read.") from None
    return str(data.get("language") or ""), float(data.get("duration") or 0), segs


def transcribe(path, base, model=DEFAULT_MODEL, language="", translate=False, progress=None, cancelled=None, run=None, on_status=None):
    """Turn the speech in a sound or video file into subtitles with the installed engine (transcribe_setup). Returns
    (language, duration, [Segment]). `run` can be replaced (tests)."""
    from toolbox_app import rvc_setup, transcribe_setup as ts
    import tempfile
    run = run or rvc_setup.run_program
    if not Path(path).is_file():
        raise TranscribeError("That file could not be found.")
    if not ts.is_installed(base):
        raise TranscribeError("The speech engine is not installed yet.")
    ts.write_runner(base)
    out_dir = Path(tempfile.mkdtemp(prefix="toolbox_tr_"))
    out = out_dir / "result.json"
    cmd = [str(ts.python_path(base)), str(ts.runner_path(base)), "--audio", str(path), "--model", model, "--models", str(ts.models_dir(base)),
           "--task", "translate" if translate else "transcribe", "--out", str(out)]
    if language:
        cmd += ["--language", language]
    lines = []

    def on_line(line):
        lines.append(line)
        frac, status, _err = parse_runner_output([line])
        if frac is not None and progress is not None:
            progress(frac)
        if status and on_status is not None:
            on_status(status)
    try:
        rc, tail = run(cmd, on_line=on_line, cancelled=cancelled, env=ts.child_env(base), cwd=str(base), timeout=6 * 3600)
        if rc != 0 or not out.is_file():
            _f, _s, err = parse_runner_output(lines)
            raise TranscribeError(explain_error(err or "\n".join(tail[-3:])))
        return read_result(out)
    except rvc_setup.SetupError as e:
        raise TranscribeError(str(e)) from None
    finally:
        import shutil
        shutil.rmtree(out_dir, ignore_errors=True)


# ================================================================ links (YouTube and friends, through yt-dlp as the converter does)
def is_link(text):
    return bool(re.match(r"https?://", str(text or "").strip(), re.I))


def fetch_audio(url, dest_dir, progress=None, cancelled=None, yt=None, options=None):
    """Download the sound of a link with yt-dlp (the same library and options the YouTube converter uses). Returns the file."""
    from toolbox_app import core
    yt = yt or core.yt_dlp
    if yt is None:
        raise TranscribeError("The 'yt-dlp' library is missing, so links can't be opened. Use a file instead.")
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)

    def hook(d):
        if cancelled is not None and cancelled():
            raise core.Cancelled()
        if progress is not None and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                progress(min(1.0, d.get("downloaded_bytes", 0) / total))
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "format": "bestaudio/best",
            "outtmpl": str(dest / "%(title).80s [%(id)s].%(ext)s"), "progress_hooks": [hook], "restrictfilenames": False,
            "windowsfilenames": True}
    opts.update(options if options is not None else core.youtube_options())
    ff = find_ffmpeg()
    if ff:
        opts["ffmpeg_location"] = ff
    try:
        with yt.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            path = ydl.prepare_filename(info)
    except core.Cancelled:
        raise TranscribeError("Cancelled.") from None
    except Exception as e:                                   # noqa: BLE001 - yt-dlp has many error types
        raise TranscribeError(core.explain_youtube_error(str(e))[:300]) from None
    p = Path(path)
    if not p.is_file():
        files = sorted(dest.glob("*"), key=lambda f: f.stat().st_mtime, reverse=True)
        p = files[0] if files else p
    if not p.is_file():
        raise TranscribeError("The link was opened but no sound came back.")
    return p, str((info or {}).get("title") or p.stem)
