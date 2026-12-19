"""Video trimmer engine: cut a piece out of a video or a GIF with ffmpeg.

Nothing here needs a window, so it can be tested without a screen:
  probe          - length, size, frame rate, sound of a file
  frame_at       - one picture of the file at a moment (the preview)
  build_command  - the ffmpeg command for a trim (fast copy, or exact re-encode; video <-> GIF)
  run_trim       - runs it with progress and cancel
"""
import io
import re
import subprocess
import sys
import threading
from pathlib import Path

from PIL import Image

from toolbox_app.core import Cancelled, find_ffmpeg, unique_path

NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
VIDEO_EXTS = (".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv", ".m4v", ".mpg", ".mpeg", ".ts", ".3gp")
GIF_EXT = ".gif"
OPEN_TYPES = [("Videos and GIFs", " ".join("*" + e for e in VIDEO_EXTS + (GIF_EXT,))),
              ("GIF pictures", "*.gif"), ("All files", "*.*")]
OUT_FORMATS = ["mp4", "mkv", "webm", "mov", "avi", "gif"]
SAME = "same"                                             # "the same format as the file I opened"
QUALITY = [("High", 0), ("Medium", 1), ("Small file", 2)]
MIN_CLIP = 0.05                                           # seconds: the shortest piece that can be saved
EVEN = "scale=trunc(iw/2)*2:trunc(ih/2)*2"                # most video codecs need even sizes


class TrimError(Exception):
    """A problem that is worth showing to the person as it is written."""


class MediaInfo:
    def __init__(self, path, kind, duration, width=0, height=0, fps=None, has_audio=False, loop=None, frames=None):
        self.path, self.kind = str(path), kind            # kind: "video" or "gif"
        self.duration, self.width, self.height = float(duration), int(width), int(height)
        self.fps, self.has_audio = fps, bool(has_audio)
        self.loop = loop                                  # GIF: None = plays once, 0 = forever, n = n more times
        self.frames = frames                              # GIF: number of pictures

    @property
    def ext(self):
        return Path(self.path).suffix.lower()

    @property
    def is_gif(self):
        return self.kind == "gif"


# ------------------------------------------------------------------ times
def format_time(sec, places=2):
    """78.5 -> '1:18.50' (hours only when there are some)."""
    sec = round(max(0.0, float(sec)), places)
    whole = int(sec)
    tail = f"{sec - whole:.{places}f}"[1:] if places else ""
    h, rest = divmod(whole, 3600)
    m, s = divmod(rest, 60)
    return (f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}") + tail


def parse_time(text):
    """'1:18.5' / '78.5' / '0:01:18' / '1m18s' -> seconds, or None when it isn't a time."""
    t = str(text or "").strip().lower().replace(",", ".")
    if not t:
        return None
    m = re.fullmatch(r"(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:(\d+(?:\.\d+)?)s?)?", t)
    if m and any(m.groups()) and any(c in t for c in "hms"):
        return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + float(m.group(3) or 0)
    parts = t.split(":")
    if not 1 <= len(parts) <= 3:
        return None
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return None
    if any(n < 0 for n in nums) or any(n >= 60 for n in nums[1:]):
        return None
    sec = 0.0
    for n in nums:
        sec = sec * 60 + n
    return sec


def clamp_range(start, end, duration):
    """(start, end) inside 0..duration, at least MIN_CLIP long."""
    duration = max(0.0, float(duration))
    start = min(max(0.0, float(start)), max(0.0, duration - MIN_CLIP))
    end = min(max(float(end), start + MIN_CLIP), duration)
    return start, end


# ------------------------------------------------------------------ looking at a file
def parse_probe(text):
    """The facts in what `ffmpeg -i file` prints: {duration, width, height, fps, has_audio, has_video}."""
    out = {"duration": None, "width": 0, "height": 0, "fps": None, "has_audio": False, "has_video": False}
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if m:
        out["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    for line in text.splitlines():
        if "Stream #" not in line:
            continue
        if " Video:" in line and not out["has_video"] and "attached pic" not in line:
            out["has_video"] = True
            sz = re.search(r"[\s,](\d{2,5})x(\d{2,5})[\s,\[]", line + " ")
            if sz:
                out["width"], out["height"] = int(sz.group(1)), int(sz.group(2))
            fps = re.search(r"([\d.]+)\s*fps", line)
            if fps:
                out["fps"] = float(fps.group(1))
        elif " Audio:" in line:
            out["has_audio"] = True
    turn = re.search(r"rotation of (-?[\d.]+) degrees", text) or re.search(r"\brotate\s*:\s*(-?\d+)", text)
    if turn and out["has_video"]:                          # a phone video stored sideways with a 'turn me' note: ffmpeg shows it upright, so the size is the turned one
        try:
            if int(round(float(turn.group(1)))) % 180 == 90:
                out["width"], out["height"] = out["height"], out["width"]
        except ValueError:
            pass
    return out


def _gif_facts(path):
    """(frames, total seconds, loop, width, height) read with Pillow."""
    try:
        with Image.open(path) as im:
            n = getattr(im, "n_frames", 1)
            total = 0.0
            for i in range(n):
                im.seek(i)
                total += max(20, int(im.info.get("duration", 100) or 100)) / 1000.0
            return n, total, im.info.get("loop"), im.width, im.height
    except Exception:                                       # noqa: BLE001 - not a readable GIF
        return None


def probe(path, ffmpeg=None):
    """MediaInfo of a video or GIF. Raises TrimError when it can't be read."""
    p = Path(path)
    if not p.is_file():
        raise TrimError("That file could not be found.")
    is_gif = p.suffix.lower() == GIF_EXT
    info = {}
    ff = ffmpeg or find_ffmpeg()
    if ff:
        r = subprocess.run([ff, "-hide_banner", "-i", str(p)], capture_output=True, text=True, errors="replace",
                           creationflags=NO_WINDOW)
        info = parse_probe(r.stderr)
    if is_gif:
        facts = _gif_facts(p)
        if facts is None and not info.get("has_video"):
            raise TrimError("That GIF could not be opened.")
        frames, total, loop, w, h = facts or (None, None, None, 0, 0)
        duration = info.get("duration") or total
        if not duration:
            raise TrimError("The length of that GIF could not be read.")
        return MediaInfo(p, "gif", duration, info.get("width") or w, info.get("height") or h, info.get("fps"),
                         False, loop, frames)
    if not ff:
        raise TrimError("Trimming needs ffmpeg. Run build.bat again (it installs imageio-ffmpeg).")
    if not info.get("has_video") or not info.get("duration"):
        raise TrimError("That file doesn't look like a video Toolbox can read.")
    return MediaInfo(p, "video", info["duration"], info["width"], info["height"], info["fps"], info["has_audio"])


def frame_at(info, t, max_width=640, ffmpeg=None):
    """A PIL picture of the file at second `t` (for the preview), or None when it can't be made."""
    t = min(max(0.0, float(t)), max(0.0, info.duration - 0.01))
    ff = ffmpeg or find_ffmpeg()
    if ff:
        for back in (0.0, 0.3, 1.5):                        # at the very end there may be no picture: try a bit earlier
            cmd = [ff, "-v", "error", "-nostdin", "-ss", f"{max(0.0, t - back):.3f}", "-i", info.path, "-frames:v", "1",
                   "-vf", f"scale='min({int(max_width)},iw)':-2", "-f", "image2pipe", "-vcodec", "png", "-"]
            try:
                r = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW, timeout=30)
                if r.stdout:
                    return Image.open(io.BytesIO(r.stdout)).convert("RGBA")
            except (OSError, subprocess.SubprocessError, ValueError):
                break
            if t - back <= 0:
                break
    if info.is_gif:                                         # no ffmpeg (or it failed): Pillow knows GIFs
        try:
            with Image.open(info.path) as im:
                at = 0.0
                for i in range(getattr(im, "n_frames", 1)):
                    im.seek(i)
                    dur = max(20, int(im.info.get("duration", 100) or 100)) / 1000.0
                    if at + dur > t or i == getattr(im, "n_frames", 1) - 1:
                        pic = im.convert("RGBA")
                        if pic.width > max_width:
                            pic = pic.resize((int(max_width), max(1, round(pic.height * max_width / pic.width))))
                        return pic
                    at += dur
        except Exception:                                   # noqa: BLE001
            return None
    return None


# ------------------------------------------------------------------ the command
def output_choices(info):
    """[(label, extension)] the trimmed piece can be saved as."""
    same = info.ext.lstrip(".") or "mp4"
    labels = [(f"Same as the original (.{same})", SAME)]
    for ext in OUT_FORMATS:
        if ext != same:
            labels.append((("GIF" if ext == "gif" else ext.upper()) + (" (as an animated picture)" if ext == "gif" else ""), ext))
    return labels


def resolve_format(info, fmt):
    """The real extension (no dot) for a choice from output_choices()."""
    if fmt in (None, "", SAME):
        ext = info.ext.lstrip(".")
        return ext or "mp4"
    return str(fmt).lstrip(".").lower()


def fast_possible(info, fmt):
    """Fast mode copies the pictures as they are: only for a video saved in its own format."""
    return (not info.is_gif) and resolve_format(info, fmt) == info.ext.lstrip(".")


def _video_encode_args(ext, q):
    if ext in ("mp4", "mov", "mkv", "m4v", "ts", "3gp", "flv", "wmv", "mpg", "mpeg"):
        a = ["-vf", EVEN, "-c:v", "libx264", "-preset", "veryfast", "-crf", ("19", "23", "28")[q], "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k"]
        return a + (["-movflags", "+faststart"] if ext in ("mp4", "m4v", "mov") else [])
    if ext == "webm":
        return ["-vf", EVEN, "-c:v", "libvpx-vp9", "-crf", ("28", "33", "40")[q], "-b:v", "0", "-deadline", "good",
                "-cpu-used", "5", "-row-mt", "1", "-pix_fmt", "yuv420p", "-c:a", "libopus", "-b:a", "128k"]
    if ext == "avi":
        return ["-vf", EVEN, "-c:v", "mpeg4", "-q:v", ("3", "5", "8")[q], "-c:a", "libmp3lame", "-q:a", "4"]
    raise TrimError(f"Toolbox can't save .{ext} files.")


def _gif_args(info, q):
    """GIF out: a palette made for these pictures (a GIF keeps its see-through parts, size, timing and looping)."""
    dither = ("sierra2_4a", "bayer:bayer_scale=5", "bayer:bayer_scale=5")[q]
    if info.is_gif:
        pre = "scale=trunc(iw/2):-2:flags=lanczos," if q == 2 else ""          # 'Small file' = half size
        palette, use = "palettegen=reserve_transparent=1", f"paletteuse=dither={dither}:alpha_threshold=128"
        loop = "-1" if info.loop is None else str(info.loop)                    # no loop mark = it plays once
    else:                                                                       # a video: a sensible size and rate
        pre = f"fps=12,scale={(640, 480, 320)[q]}:-2:flags=lanczos,"
        palette, use, loop = "palettegen", f"paletteuse=dither={dither}", "0"
    return ["-an", "-filter_complex", f"[0:v]{pre}split[a][b];[a]{palette}[p];[b][p]{use}", "-loop", loop]


SUBS_FILE = "subs.srt"                  # the name of the clipped subtitles file inside the temporary folder ffmpeg is started in


def build_command(info, start, end, dst, fmt=SAME, mode="exact", quality=1, mute=False, ffmpeg=None, burn_subs=False):
    """The ffmpeg command that saves second `start` to `end` of the file as `dst`.
    mode: 'fast' (copy the pictures: instant, but a video can only start at a keyframe) or 'exact' (re-encode).
    burn_subs: draw the file SUBS_FILE (in the folder the command runs in) into the pictures; needs an exact, non-GIF save."""
    ff = ffmpeg or find_ffmpeg()
    if not ff:
        raise TrimError("Trimming needs ffmpeg. Run build.bat again (it installs imageio-ffmpeg).")
    start, end = clamp_range(start, end, info.duration)
    ext = resolve_format(info, fmt)
    q = max(0, min(2, int(quality)))
    head = [ff, "-y", "-v", "error", "-nostdin", "-progress", "pipe:1", "-nostats",
            "-ss", f"{start:.3f}", "-i", info.path, "-t", f"{end - start:.3f}"]
    if mode == "fast" and fast_possible(info, fmt):
        maps = ["-map", "0:v:0?"] + ([] if mute or not info.has_audio else ["-map", "0:a?"])
        return head + maps + ["-c", "copy", "-avoid_negative_ts", "make_zero", str(dst)]
    if burn_subs and ext == "gif":
        raise TrimError("Subtitles can't be drawn into a GIF.")
    if ext == "gif":
        return head + _gif_args(info, q) + [str(dst)]
    args = _video_encode_args(ext, q)
    if burn_subs:
        from toolbox_app.transcribe_engine import subtitle_filter
        i = args.index("-vf") + 1
        args[i] = args[i] + "," + subtitle_filter(SUBS_FILE)
    if info.is_gif or mute or not info.has_audio:
        args = args + ["-an"]
    return head + args + [str(dst)]


def default_name(info, ext, out_dir):
    """A free path 'name (trimmed).ext' in out_dir."""
    return unique_path(Path(out_dir), Path(info.path).stem + " (trimmed)", "." + ext)


# ------------------------------------------------------------------ running it
def run_trim(cmd, seconds, dst, stop=None, progress=None, cwd=None):
    """Run the command. progress(0..1) is called now and then; `stop` (an Event) cancels (the half file is removed)."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                            creationflags=NO_WINDOW, cwd=cwd)
    err_lines = []
    reader = threading.Thread(target=lambda: err_lines.extend(proc.stderr.read().splitlines()), daemon=True)
    reader.start()
    try:
        for line in proc.stdout:
            if stop is not None and stop.is_set():
                proc.terminate()
                raise Cancelled()
            m = re.match(r"out_time_us=(\d+)", line) or re.match(r"out_time_ms=(\d+)", line)
            if m and seconds and progress is not None:
                progress(min(int(m.group(1)) / 1e6 / seconds, 0.99))
        proc.wait()
    except Cancelled:
        proc.wait()
        Path(dst).unlink(missing_ok=True)
        raise
    finally:
        reader.join(timeout=2)
    if proc.returncode != 0:
        Path(dst).unlink(missing_ok=True)
        msg = [ln for ln in err_lines if ln.strip()]
        raise TrimError("ffmpeg couldn't save this: " + (msg[-1] if msg else "unknown error"))
    if not Path(dst).is_file() or Path(dst).stat().st_size == 0:
        Path(dst).unlink(missing_ok=True)
        raise TrimError("Nothing was saved. Is the piece you chose inside the video?")
    if progress is not None:
        progress(1.0)


def trim(info, start, end, dst, fmt=SAME, mode="exact", quality=1, mute=False, stop=None, progress=None,
         subs=None, subs_mode=""):
    """Save second `start` to `end` of the file as `dst`. Returns the path.
    subs: the video's subtitles (a list of transcribe_engine.Segment) and subs_mode 'burn' (draw them into the pictures, which
    means saving exactly) or 'file' (write a matching .srt next to the saved file, with the times moved to the new start)."""
    start, end = clamp_range(start, end, info.duration)
    burn = bool(subs) and subs_mode == "burn"
    if burn:
        mode = "exact"
        if resolve_format(info, fmt) == "gif":
            raise TrimError("Subtitles can't be drawn into a GIF.")
        from toolbox_app.transcribe_engine import burn_supported
        if not burn_supported():
            raise TrimError("This copy of ffmpeg can't draw subtitles. Choose to save a separate .srt file instead.")
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    folder = None
    try:
        if burn:
            import tempfile
            from toolbox_app.transcribe_engine import clip_segments, to_srt
            folder = Path(tempfile.mkdtemp(prefix="toolbox_trimsubs_"))
            (folder / SUBS_FILE).write_text(to_srt(clip_segments(subs, start, end)), encoding="utf-8")
        cmd = build_command(info, start, end, dst, fmt, mode, quality, mute, burn_subs=burn)
        run_trim(cmd, end - start, dst, stop, progress, cwd=str(folder) if folder else None)
    finally:
        if folder:
            import shutil
            shutil.rmtree(folder, ignore_errors=True)
    if subs and subs_mode == "file":
        from toolbox_app.transcribe_engine import clip_segments, to_srt
        Path(dst).with_suffix(".srt").write_text(to_srt(clip_segments(subs, start, end)), encoding="utf-8-sig")
    return Path(dst)
