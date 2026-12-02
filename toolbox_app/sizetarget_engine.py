"""Fit a video, GIF or sound into a size limit (Discord's 10 / 25 / 50 MB, or any size you type): the bit rate is worked
out from the length and the size you want, the file is encoded in two passes so it lands just under the limit, and it
is checked afterwards (a result that is still too big is made smaller again, never handed back as "done").

Two ways to make it fit:
  "length"   keep the whole video and lower the picture size / quality until it fits
  "quality"  keep the picture as it is and cut the end off if the whole thing can't fit
"Audio only" turns a video into a sound file (M4A) that fits.
This is the "Fit under a size limit" part of Lossless compress: it is the one part there that is not lossless, and it
says so. No windows in here, so it can be tested on its own."""
import os
import re
import shutil
import tempfile
from pathlib import Path

from toolbox_app import compress_engine as ce
from toolbox_app.compress_engine import CompressError, _run_ffmpeg
from toolbox_app.core import Cancelled, find_ffmpeg, unique_path

MB = 1024 * 1024
SAFETY = 0.94                    # aim a little under the limit: containers add some, and nobody wants 10.01 MB
OVERHEAD = 0.98                  # what is left for the streams after the container's own bytes
TARGETS = [(10, "10 MB  (Discord, free accounts)"), (25, "25 MB"), (50, "50 MB")]
MODES = [("length", "Keep the whole thing, lower the quality to fit"),
         ("quality", "Keep the quality, cut the end if it doesn't fit")]
VIDEO_EXTS = (".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".wmv", ".flv", ".mpg", ".mpeg", ".ts", ".3gp")
AUDIO_EXTS = (".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".wma")
GIF_EXTS = (".gif",)
ALL_EXTS = VIDEO_EXTS + AUDIO_EXTS + GIF_EXTS
HEIGHTS = (2160, 1440, 1080, 720, 540, 480, 360, 240, 144)
MIN_BPP = 0.045                  # bits per pixel per frame: below this H.264 starts to look like mush
GOOD_BPP = 0.075
GIF_LADDER = ((15, 480), (12, 400), (10, 320), (8, 256), (8, 200), (6, 160), (5, 120))
MIN_SECONDS = 1.0


def human(n):
    return ce.human(n)


# ---------------------------------------------------------------------------------------------- what the file is
def probe(path):
    """{"duration", "width", "height", "fps", "has_video", "has_audio", "size", "kind"} read from ffmpeg's own report.
    kind: video / gif / audio. Raises CompressError when the file can't be read."""
    path = Path(path)
    if not path.is_file():
        raise CompressError("The file is no longer there.")
    code, text = _run_ffmpeg(["-i", str(path)])
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None
    v = re.search(r"Stream #[^\n]*Video:[^\n]*?(\d{2,5})x(\d{2,5})[^\n]*", text)
    width = height = 0
    fps = 0.0
    if v:
        width, height = int(v.group(1)), int(v.group(2))
        f = re.search(r"([\d.]+)\s*fps", v.group(0))
        fps = float(f.group(1)) if f else 25.0
    has_audio = bool(re.search(r"Stream #[^\n]*Audio:", text))
    has_video = bool(v)
    if not dur and not has_video and not has_audio:
        raise CompressError("That doesn't look like a video, a GIF or a sound.")
    if not dur:
        raise CompressError("I can't tell how long that is, so I can't work out a size for it.")
    ext = path.suffix.lower()
    kind = "gif" if ext in GIF_EXTS else "audio" if not has_video or ext in AUDIO_EXTS else "video"
    return {"duration": dur, "width": width, "height": height, "fps": fps or (10.0 if kind == "gif" else 25.0),
            "has_video": kind in ("video", "gif"), "has_audio": has_audio, "size": path.stat().st_size, "kind": kind}


# ---------------------------------------------------------------------------------------------- the maths
def target_bytes(target_mb):
    return int(float(target_mb) * MB)


def budget_bytes(target_mb):
    """What the streams may add up to (a bit under the limit)."""
    return int(float(target_mb) * MB * SAFETY)


def audio_choice(total_kbps, has_audio):
    """How much of the bit rate the sound gets."""
    if not has_audio:
        return 0
    if total_kbps >= 2500:
        return 128
    if total_kbps >= 900:
        return 96
    if total_kbps >= 400:
        return 64
    return 48


def _even(n):
    return max(2, int(n) // 2 * 2)


def quality_label(bpp):
    return "great" if bpp >= 0.10 else "good" if bpp >= GOOD_BPP else "low" if bpp >= MIN_BPP else "poor"


def _scaled(info, height):
    h = min(height, info["height"])
    w = _even(info["width"] * h / info["height"])
    return w, _even(h)


def plan(info, target_mb, mode="length", audio_only=False):
    """Work out how to fit `info` (from probe) under `target_mb`. Returns a dict:
    kind, feasible, note, duration_out, cut (the end is cut off), video_kbps, audio_kbps, width, height, fps, quality,
    bpp, scaled (picture made smaller), budget (bytes the result may be), estimate (bytes it will be, about)."""
    dur = float(info["duration"])
    budget = budget_bytes(target_mb)
    out = {"kind": info["kind"], "feasible": True, "note": "", "duration_out": dur, "cut": False, "video_kbps": 0,
           "audio_kbps": 0, "width": info["width"], "height": info["height"], "fps": info["fps"], "quality": "",
           "bpp": 0.0, "scaled": False, "budget": budget, "estimate": 0, "target_mb": float(target_mb)}
    total_kbps = budget * 8 * OVERHEAD / dur / 1000
    if audio_only or info["kind"] == "audio":
        out["kind"] = "audio"
        out["width"] = out["height"] = 0
        ab = int(min(256 if mode == "length" else 192, total_kbps))
        if ab < 32:
            if mode == "quality":                           # keep a sound that is fine to listen to, cut the end
                ab = 96
                fit = budget * 8 * OVERHEAD / (ab * 1000)
                if fit < MIN_SECONDS:
                    out.update(feasible=False, note="Even a few seconds of sound don't fit in that size.")
                    return out
                out.update(duration_out=fit, cut=True, note=f"Cut to the first {fit:.0f} seconds to fit.")
            else:
                out.update(feasible=False, audio_kbps=ab, note="That is too long for that size: the sound would be "
                           "unusable. Pick a bigger size, or the option that cuts the end.")
                return out
        out["audio_kbps"] = ab
        out["quality"] = "great" if out["audio_kbps"] >= 128 else "good" if out["audio_kbps"] >= 96 else "low"
        out["estimate"] = int(out["audio_kbps"] * 1000 / 8 * out["duration_out"])
        return out

    if info["kind"] == "gif":
        out["fps"] = min(info["fps"], GIF_LADDER[0][0])
        return out                                          # GIFs are fitted by trying sizes (see fit_gif), not by a bit rate

    ab = audio_choice(total_kbps, info["has_audio"])
    out["audio_kbps"] = ab
    fps = info["fps"] or 30.0
    fps_out = min(fps, 30.0)
    if mode == "quality":
        w, h = _scaled(info, 1080)                          # keep the picture (only 4K-and-up comes down to 1080p)
        out["scaled"] = (h != info["height"])
        need_kbps = GOOD_BPP * w * h * fps_out / 1000
        have_kbps = total_kbps - ab
        if have_kbps >= need_kbps:
            vk = have_kbps
        else:                                              # it can't all fit at that quality: keep what does
            vk = need_kbps
            fit = budget * 8 * OVERHEAD / ((vk + ab) * 1000)
            if fit < MIN_SECONDS:
                out.update(feasible=False, note="Not even a few seconds fit at that quality. Pick a bigger size or the "
                           "option that lowers the quality.")
                return out
            out.update(duration_out=fit, cut=True, note=f"Cut to the first {fit:.0f} of {dur:.0f} seconds to keep the quality.")
        out.update(video_kbps=int(vk), width=w, height=h, fps=fps_out)
    else:
        vk = total_kbps - ab
        if vk < 20:
            out.update(feasible=False, note="That is too long for that size. Pick a bigger size, or the option that "
                       "cuts the end.")
            return out
        chosen = None
        for ht in [x for x in HEIGHTS if x <= info["height"]] or [info["height"]]:
            w, h = _scaled(info, ht)
            for f in ([fps_out, 24.0] if fps_out > 24 else [fps_out]):
                if vk * 1000 / (w * h * f) >= MIN_BPP:
                    chosen = (w, h, f)
                    break
            if chosen:
                break
        if chosen is None:                                  # even the smallest picture is starved: use it, and say so
            w, h = _scaled(info, min(HEIGHTS[-1], info["height"]))
            chosen = (w, h, min(fps_out, 24.0))
        w, h, f = chosen
        out.update(video_kbps=int(vk), width=w, height=h, fps=f, scaled=(h != info["height"]))
    out["bpp"] = out["video_kbps"] * 1000 / max(1, out["width"] * out["height"] * out["fps"])
    out["quality"] = quality_label(out["bpp"])
    if out["quality"] == "poor":
        out["note"] = (out["note"] + " " if out["note"] else "") + "It will look rough: that is a lot of video for that size."
    out["estimate"] = int((out["video_kbps"] + out["audio_kbps"]) * 1000 / 8 * out["duration_out"] / OVERHEAD)
    return out


def describe(info, p):
    """The 'before -> after' text the screen shows before anything is encoded."""
    if not p["feasible"]:
        return p["note"]
    if p["kind"] == "audio":
        s = f"Sound: {p['audio_kbps']} kbps (M4A), about {human(p['estimate'])}"
    elif p["kind"] == "gif":
        s = f"GIF: smaller size and fewer frames per second until it fits under {p['target_mb']:g} MB"
    else:
        s = (f"Video {p['width']}x{p['height']} at {p['fps']:g} fps, {p['video_kbps']} kbps"
             + (f", sound {p['audio_kbps']} kbps" if p["audio_kbps"] else "") + f"; about {human(p['estimate'])}"
             + f". Quality: {p['quality']}.")
    before = f"Now: {human(info['size'])}, {info['duration']:.0f} s" + (f", {info['width']}x{info['height']}" if info["width"] else "")
    return before + "   ->   " + s + ("  " + p["note"] if p["note"] else "")


# ---------------------------------------------------------------------------------------------- encoding
def _destination(src, ext, target_mb, where, out_dir):
    label = f"{target_mb:g}MB"
    if where == "folder" and out_dir:
        return unique_path(Path(out_dir), f"{src.stem}_{label}", ext)
    return unique_path(src.parent, f"{src.stem}_{label}", ext)


def _x264_base(p, src, dur_cut):
    args = ["-i", str(src)]
    if dur_cut:
        args += ["-t", f"{p['duration_out']:.3f}"]
    return args


def _vf(info, p):
    parts = []
    if p["width"] != info["width"] or p["height"] != info["height"]:
        parts.append(f"scale={p['width']}:{p['height']}:flags=lanczos")
    if abs(p["fps"] - info["fps"]) > 0.01:
        parts.append(f"fps={p['fps']:g}")
    parts.append("format=yuv420p")
    return ",".join(parts)


def _video_args(info, p, vk):
    return ["-vf", _vf(info, p), "-c:v", "libx264", "-preset", "medium", "-b:v", f"{int(vk)}k",
            "-maxrate", f"{int(vk * 1.5)}k", "-bufsize", f"{int(vk * 2.5)}k"]


def fit_video(src, target_mb, *, mode="length", where="suffix", out_dir=None, progress=None, cancel=None, info=None):
    """Make `src` a video under `target_mb`. Returns {"before","after","dst","status","note","plan"}.
    status: "ok", "skipped" (already under the size) or "failed" (could not be made to fit)."""
    src = Path(src)
    info = info or probe(src)
    if not find_ffmpeg():
        raise CompressError("ffmpeg isn't available, so videos can't be made smaller.")
    result = {"before": info["size"], "after": info["size"], "dst": None, "status": "skipped", "note": "", "plan": None}
    if info["size"] <= budget_bytes(target_mb):
        result["note"] = f"already under {target_mb:g} MB"
        return result
    p = plan(info, target_mb, mode)
    result["plan"] = p
    if not p["feasible"]:
        raise CompressError(p["note"])
    dst = _destination(src, ".mp4", target_mb, where, out_dir)
    dst.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="tbfit_"))
    tmp = dst.with_name(dst.stem + ".tbtmp.mp4")
    log = str(work / "pass")
    dur = p["duration_out"]
    audio = ["-c:a", "aac", "-b:a", f"{p['audio_kbps']}k"] + (["-ac", "1"] if p["audio_kbps"] <= 48 else []) if p["audio_kbps"] \
        else ["-an"]
    try:
        vk = float(p["video_kbps"])
        code, text = _run_ffmpeg(_base_pass(info, p, src, vk, log, 1), dur, (lambda f: progress(f * 0.45)) if progress else None, cancel)
        if code != 0:
            raise CompressError("The video couldn't be read for encoding.")
        size = 0
        for attempt in range(4):
            code, text = _run_ffmpeg(_base_pass(info, p, src, vk, log, 2) + audio + ["-movflags", "+faststart", str(tmp)],
                                     dur, (lambda f, a=attempt: progress(0.45 + f * 0.55 / (1 + a * 0.5))) if progress else None, cancel)
            if code != 0 or not tmp.exists():
                raise CompressError("The video couldn't be encoded.")
            size = tmp.stat().st_size
            if size <= budget_bytes(target_mb) * 1.005:
                break
            vk = max(20.0, vk * (budget_bytes(target_mb) / size) * 0.97)            # too big: lower the bit rate and try again
        if size > target_bytes(target_mb) * 0.995:
            result["status"] = "failed"
            result["note"] = f"still {human(size)} after trying; pick a bigger size or cut the end"
            return result
        os.replace(tmp, dst)
        result.update(status="ok", after=dst.stat().st_size, dst=dst, note=p["note"])
        return result
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _base_pass(info, p, src, vk, log, number):
    args = _x264_base(p, src, p["cut"]) + _video_args(info, p, vk) + ["-pass", str(number), "-passlogfile", log]
    if number == 1:
        args += ["-an", "-f", "null", os.devnull if os.name != "nt" else "NUL"]
    return args


def fit_audio(src, target_mb, *, mode="length", where="suffix", out_dir=None, progress=None, cancel=None, info=None):
    """Make the sound of `src` (a sound file, or a video's sound) an M4A under `target_mb`."""
    src = Path(src)
    info = info or probe(src)
    if not find_ffmpeg():
        raise CompressError("ffmpeg isn't available, so sound can't be made smaller.")
    result = {"before": info["size"], "after": info["size"], "dst": None, "status": "skipped", "note": "", "plan": None}
    if info["kind"] == "audio" and info["size"] <= budget_bytes(target_mb) and src.suffix.lower() in (".m4a", ".mp3", ".aac", ".ogg", ".opus"):
        result["note"] = f"already under {target_mb:g} MB"
        return result
    if not info["has_audio"]:
        raise CompressError("There is no sound in that file.")
    p = plan(info, target_mb, mode, audio_only=True)
    result["plan"] = p
    if not p["feasible"]:
        raise CompressError(p["note"])
    dst = _destination(src, ".m4a", target_mb, where, out_dir)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.stem + ".tbtmp.m4a")
    ab = float(p["audio_kbps"])
    try:
        size = 0
        for attempt in range(4):
            args = ["-i", str(src)] + (["-t", f"{p['duration_out']:.3f}"] if p["cut"] else []) + \
                ["-vn", "-c:a", "aac", "-b:a", f"{int(ab)}k"] + (["-ac", "1"] if ab <= 48 else []) + ["-movflags", "+faststart", str(tmp)]
            code, text = _run_ffmpeg(args, p["duration_out"], (lambda f: progress(f)) if progress else None, cancel)
            if code != 0 or not tmp.exists():
                raise CompressError("The sound couldn't be encoded.")
            size = tmp.stat().st_size
            if size <= budget_bytes(target_mb) * 1.005:
                break
            ab = max(24.0, ab * (budget_bytes(target_mb) / size) * 0.97)
        if size > target_bytes(target_mb) * 0.995:
            result["status"] = "failed"
            result["note"] = f"still {human(size)} after trying; pick a bigger size or cut the end"
            return result
        os.replace(tmp, dst)
        result.update(status="ok", after=dst.stat().st_size, dst=dst, note=p["note"])
        return result
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _gif_try(src, out, fps, width, seconds, cancel):
    vf = (f"fps={fps},scale={width}:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];"
          "[b][p]paletteuse=dither=bayer:bayer_scale=5")
    args = ["-i", str(src)] + (["-t", f"{seconds:.3f}"] if seconds else []) + ["-filter_complex", vf, "-loop", "0", str(out)]
    code, _t = _run_ffmpeg(args, cancel=cancel)
    return out.stat().st_size if code == 0 and out.exists() else None


def fit_gif(src, target_mb, *, mode="length", where="suffix", out_dir=None, progress=None, cancel=None, info=None):
    """Make a GIF under `target_mb` by trying smaller sizes and fewer frames per second ("length"), or by keeping the
    first size and cutting the end ("quality")."""
    src = Path(src)
    info = info or probe(src)
    if not find_ffmpeg():
        raise CompressError("ffmpeg isn't available, so GIFs can't be made smaller.")
    result = {"before": info["size"], "after": info["size"], "dst": None, "status": "skipped", "note": "", "plan": None}
    if info["size"] <= budget_bytes(target_mb):
        result["note"] = f"already under {target_mb:g} MB"
        return result
    limit = budget_bytes(target_mb)
    dst = _destination(src, ".gif", target_mb, where, out_dir)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.stem + ".tbtmp.gif")
    ladder = [(f, w) for f, w in GIF_LADDER if w <= max(info["width"], GIF_LADDER[-1][1])]
    ladder = [(min(f, max(1, round(info["fps"]))), min(w, info["width"] or w)) for f, w in ladder]
    seen, steps = set(), []
    for step in ladder:
        if step not in seen:
            seen.add(step)
            steps.append(step)
    try:
        best = None
        if mode == "quality":
            fps, width = steps[0]
            size = _gif_try(src, tmp, fps, width, None, cancel)
            if size is None:
                raise CompressError("The GIF couldn't be made smaller.")
            if size > limit:
                seconds = max(MIN_SECONDS, info["duration"] * limit / size * 0.9)
                for _ in range(4):
                    size = _gif_try(src, tmp, fps, width, seconds, cancel)
                    if size is not None and size <= limit:
                        break
                    seconds = max(MIN_SECONDS, seconds * 0.7)
                result["note"] = f"cut to the first {seconds:.0f} seconds"
            best = size
        else:
            for n, (fps, width) in enumerate(steps):
                if progress:
                    progress(n / len(steps))
                size = _gif_try(src, tmp, fps, width, None, cancel)
                if size is None:
                    raise CompressError("The GIF couldn't be made smaller.")
                best = size
                result["note"] = f"{width}px wide, {fps} frames per second"
                if size <= limit:
                    break
        if best is None or best > target_bytes(target_mb) * 0.995:
            result["status"] = "failed"
            result["note"] = f"still {human(best or 0)} at the smallest size; pick a bigger size or cut the end"
            return result
        os.replace(tmp, dst)
        result.update(status="ok", after=dst.stat().st_size, dst=dst)
        return result
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def fit(src, target_mb, *, mode="length", audio_only=False, where="suffix", out_dir=None, progress=None, cancel=None):
    """The one call: picks video / GIF / sound by what the file is."""
    src = Path(src)
    info = probe(src)
    opts = dict(mode=mode, where=where, out_dir=out_dir, progress=progress, cancel=cancel, info=info)
    if audio_only or info["kind"] == "audio":
        return fit_audio(src, target_mb, **opts)
    if info["kind"] == "gif":
        return fit_gif(src, target_mb, **opts)
    return fit_video(src, target_mb, **opts)


# ---------------------------------------------------------------------------------------------- before / after picture
def preview(src, target_mb, *, mode="length", cancel=None, workdir=None, width=420):
    """Two pictures of the same moment: the original and what the settings would make of it (a three second sample is
    encoded at the planned bit rate). Returns (before_png, after_png, plan). The caller removes `workdir`."""
    src = Path(src)
    info = probe(src)
    if info["kind"] == "audio":
        raise CompressError("There is no picture to preview in a sound file.")
    workdir = Path(workdir or tempfile.mkdtemp(prefix="tbprev_"))
    workdir.mkdir(parents=True, exist_ok=True)
    p = plan(info, target_mb, mode)
    if info["kind"] == "gif":
        vk = 400
        p = dict(p, width=min(info["width"], 320), height=_even(info["height"] * min(info["width"], 320) / max(1, info["width"])), fps=min(info["fps"], 10), video_kbps=vk)
    if not p["feasible"]:
        raise CompressError(p["note"])
    start = max(0.0, min(info["duration"] / 2, info["duration"] - 3.0))
    before = workdir / "before.png"
    sample = workdir / "sample.mp4"
    after = workdir / "after.png"
    scale = f"scale={width}:-2"
    code, _t = _run_ffmpeg(["-ss", f"{start:.2f}", "-i", str(src), "-frames:v", "1", "-vf", scale, str(before)], cancel=cancel)
    if code != 0 or not before.exists():
        raise CompressError("A picture couldn't be taken from the file.")
    args = ["-ss", f"{start:.2f}", "-i", str(src), "-t", "3", "-an"] + _video_args(info, p, p["video_kbps"] or 400) + [str(sample)]
    code, _t = _run_ffmpeg(args, cancel=cancel)
    if code != 0 or not sample.exists():
        raise CompressError("The sample couldn't be made.")
    code, _t = _run_ffmpeg(["-ss", "1.5", "-i", str(sample), "-frames:v", "1", "-vf", scale, str(after)], cancel=cancel)
    if code != 0 or not after.exists():
        raise CompressError("A picture couldn't be taken from the sample.")
    return before, after, p
