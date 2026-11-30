"""Lossless compression: make files smaller without changing a single pixel (pictures) or a single byte
(archives).  No windows in here, so it can be tested on its own.

Pictures
  PNG   re-packed with oxipng (a better "zip" step, smarter filters, smaller colour tables when the picture allows)
  JPEG  re-packed with mozjpeg's lossless optimiser (the picture data is untouched; only how it is stored changes)
  BMP / TIFF  become PNG (same pixels, usually far smaller)
  optional: lossless WebP when that is even smaller
  Every result is decoded again and compared with the original pixel by pixel; if anything differs, or it
  isn't smaller, the result is thrown away and the original stays as it is.
GIF   every frame is decoded, saved again in the tightest form (one shared palette when the colours allow it,
      only the changed part of each frame) and compared frame by frame, with the timing; anything that differs
      is thrown away
MP4   stays an MP4, never a ZIP. Lossless: the video and sound streams are copied bit for bit into a tidier file
      (index first, no junk, optionally no metadata) and the streams are compared by checksum afterwards. That
      saves a little, as video that is already compressed can't shrink further without changing it. Optional
      "re-encode": much smaller, looks the same, but NOT bit-exact - it is off unless asked for.
Any files: packed into a ZIP, 7z, TAR, TAR.GZ, TAR.BZ2 or TAR.XZ, then read back and compared with the originals.
"""
import hashlib
import io
import lzma
import os
import re
import struct
import subprocess
import tarfile
import threading
import zipfile
import zlib
from pathlib import Path

from PIL import Image, ImageSequence

from toolbox_app.core import Cancelled, find_ffmpeg, unique_path

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
GIF_EXTS = (".gif",)
VIDEO_EXTS = (".mp4", ".m4v")
MEDIA_EXTS = GIF_EXTS + VIDEO_EXTS

PIC_EXTS = (".png", ".jpg", ".jpeg", ".jfif", ".bmp", ".tif", ".tiff", ".webp")
EFFORTS = [("quick", "Quick"), ("balanced", "Balanced (recommended)"), ("max", "Maximum (slow on big pictures)")]
ARCHIVES = [("zip", "ZIP (opens everywhere)"), ("7z", "7z (small, needs 7-Zip or Toolbox to open)"),
            ("tar", "TAR (no compression)"), ("targz", "TAR.GZ (small, common on Linux / Mac)"),
            ("tarbz2", "TAR.BZ2 (smaller than TAR.GZ)"), ("tarxz", "TAR.XZ (smallest)")]
ARCHIVE_EXT = {"zip": ".zip", "7z": ".7z", "tar": ".tar", "targz": ".tar.gz", "tarbz2": ".tar.bz2", "tarxz": ".tar.xz"}
STORED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp3", ".mp4", ".mkv", ".m4a", ".aac", ".ogg", ".flac",
               ".zip", ".7z", ".rar", ".gz", ".xz", ".bz2", ".docx", ".xlsx", ".pptx", ".heic", ".avif"}

try:
    import oxipng
except Exception:                               # noqa: BLE001 - optional: Pillow does a lesser job instead
    oxipng = None
try:
    import mozjpeg_lossless_optimization as mozjpeg
except Exception:                               # noqa: BLE001
    mozjpeg = None


class CompressError(Exception):
    """A problem with a message that is fine to show to the user."""


def engines():
    """Which helpers are available - shown in the tool."""
    return {"png": oxipng is not None, "jpeg": mozjpeg is not None}


# ------------------------------------------------------------------------------- pictures
def decode_rgba(data):
    with Image.open(io.BytesIO(data)) as im:
        im.load()
        return im.size, im.convert("RGBA").tobytes()


def same_pixels(a, b):
    """True if two encoded pictures decode to exactly the same pixels."""
    (sa, pa), (sb, pb) = decode_rgba(a), decode_rgba(b)
    return sa == sb and pa == pb


def optimize_png(data, effort="balanced", strip=False):
    if oxipng is not None:
        level = {"quick": 2, "balanced": 4, "max": 6}.get(effort, 4)
        kwargs = {"level": level, "strip": oxipng.StripChunks.safe() if strip else oxipng.StripChunks.none()}
        if effort == "max":
            kwargs.update(deflate=oxipng.Deflaters.zopfli(15), fast_evaluation=False, timeout=300)
        return oxipng.optimize_from_memory(data, **kwargs)
    with Image.open(io.BytesIO(data)) as im:                  # fallback: still lossless, just less clever
        im.load()
        out = io.BytesIO()
        info = {} if strip else {k: v for k, v in im.info.items() if k in ("icc_profile", "dpi", "gamma")}
        im.save(out, "PNG", optimize=True, compress_level=9, **info)
        return out.getvalue()


def _jpeg_segments(data):
    """[(marker byte, raw segment bytes incl. marker)] up to the start of the picture data."""
    segs, i = [], 2
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker == 0xDA:                      # start of scan: the rest is picture data
            break
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        segs.append((marker, data[i:i + 2 + length]))
        i += 2 + length
    return segs


def optimize_jpeg(data, strip=False):
    if mozjpeg is None:
        raise CompressError("The JPEG optimiser isn't installed in this copy of Toolbox.")
    if not strip:
        return mozjpeg.optimize(data, mozjpeg.COPY_MARKERS.ALL)
    # drop camera data / comments, but keep the colour profile (removing it would change how colours look)
    icc = [raw for marker, raw in _jpeg_segments(data) if marker == 0xE2 and raw[4:16] == b"ICC_PROFILE\0"]
    out = mozjpeg.optimize(data, mozjpeg.COPY_MARKERS.NONE)
    if not icc:
        return out
    segs = _jpeg_segments(out)
    at = 2 + (len(segs[0][1]) if segs and segs[0][0] == 0xE0 else 0)      # after SOI and the JFIF header
    return out[:at] + b"".join(icc) + out[at:]


def png_from_image(im, effort, keep_meta):
    """A BMP / TIFF (any picture) as an optimised PNG."""
    out = io.BytesIO()
    extra = {}
    if keep_meta:
        if im.info.get("icc_profile"):
            extra["icc_profile"] = im.info["icc_profile"]
        if im.info.get("dpi"):
            extra["dpi"] = im.info["dpi"]
    mode = im.mode if im.mode in ("1", "L", "LA", "P", "RGB", "RGBA", "I;16") else \
        ("RGBA" if "A" in im.getbands() else "RGB")
    im.convert(mode).save(out, "PNG", **extra)
    return optimize_png(out.getvalue(), effort, strip=not keep_meta)


def webp_lossless(im, keep_meta):
    out = io.BytesIO()
    extra = {"icc_profile": im.info["icc_profile"]} if keep_meta and im.info.get("icc_profile") else {}
    im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB").save(
        out, "WEBP", lossless=True, method=6, exact=True, quality=100, **extra)
    return out.getvalue()


def compress_picture(src, *, where="suffix", out_dir=None, effort="balanced", keep_meta=True, webp=False):
    """Compress one picture.  where: 'suffix' (name_min.ext next to it), 'folder' (into out_dir) or
    'replace' (over the original when the format stays the same).
    Returns {"status": "ok" | "nogain" | "skipped", "before", "after", "dst", "note"}.  Raises CompressError."""
    src = Path(src)
    data = src.read_bytes()
    before = len(data)
    try:
        im = Image.open(io.BytesIO(data))
        fmt = im.format
        frames = getattr(im, "n_frames", 1)
        im.load()
    except Exception as exc:                    # noqa: BLE001
        raise CompressError(f"Couldn't open this picture ({exc.__class__.__name__}).") from exc
    result = {"before": before, "after": before, "dst": None, "note": "", "status": "skipped"}
    if frames > 1:
        result["note"] = "animated / multi-page pictures are skipped"
        return result
    if fmt == "WEBP":
        result["note"] = "WebP is already compressed"
        return result
    if fmt not in ("PNG", "JPEG", "BMP", "TIFF"):
        result["note"] = f"{fmt or 'this'} pictures aren't supported"
        return result

    cands = []                                  # (extension, bytes), cheapest tried first
    try:
        if fmt == "PNG":
            cands.append((".png", optimize_png(data, effort, strip=not keep_meta)))
        elif fmt == "JPEG":
            cands.append((src.suffix.lower() if src.suffix.lower() in (".jpg", ".jpeg", ".jfif") else ".jpg",
                          optimize_jpeg(data, strip=not keep_meta)))
        else:
            cands.append((".png", png_from_image(im, effort, keep_meta)))
        if webp and fmt in ("PNG", "BMP", "TIFF"):
            cands.append((".webp", webp_lossless(im, keep_meta)))
    except CompressError:
        raise
    except Exception as exc:                    # noqa: BLE001
        raise CompressError(f"Couldn't compress it ({exc.__class__.__name__}: {exc}).") from exc

    best = None
    for ext, blob in sorted(cands, key=lambda c: len(c[1])):
        if len(blob) >= before:
            continue
        if same_pixels(data, blob):             # the safety net
            best = (ext, blob)
            break
        result["note"] = "a smaller version changed the pixels, so it was not used"
    if best is None:
        result["status"] = "nogain"
        result["note"] = result["note"] or "can't be made smaller without changing it"
        return result
    ext, blob = best
    converted = ext.lower() != src.suffix.lower() and not (ext == ".jpg" and src.suffix.lower() in (".jpeg", ".jfif"))
    if where == "replace" and not converted:
        dst = src
    elif where == "folder" and out_dir:
        dst = unique_path(Path(out_dir), src.stem, ext)
    elif where == "replace":
        dst = unique_path(src.parent, src.stem, ext)            # new file type: the original stays
    else:
        dst = unique_path(src.parent, src.stem + "_min", ext)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tbtmp")
    try:
        tmp.write_bytes(blob)
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            tmp.unlink()
    result.update(status="ok", after=len(blob), dst=dst,
                  note=("new file type, original kept" if converted and where == "replace" else
                        "lossless WebP" if ext == ".webp" else "BMP/TIFF -> PNG" if converted else ""))
    return result



# ------------------------------------------------------------------------------- GIFs and MP4s (kept as GIF / MP4)
def _gif_timeline(data_or_path):
    """[(frame checksum, milliseconds)] of what a GIF shows, with equal frames in a row merged (they look the same
    on screen), plus the size and the loop setting. Transparent pixels all count as the same."""
    src = io.BytesIO(data_or_path) if isinstance(data_or_path, (bytes, bytearray)) else str(data_or_path)
    line = []
    with Image.open(src) as im:
        size, loop = im.size, im.info.get("loop")
        blank = Image.new("RGBA", size, (0, 0, 0, 0))
        for frame in ImageSequence.Iterator(im):
            ms = int(frame.info.get("duration", 100) or 0)
            flat = Image.alpha_composite(blank, frame.convert("RGBA"))
            digest = hashlib.sha1(flat.tobytes()).digest()
            if line and line[-1][0] == digest:
                line[-1] = (digest, line[-1][1] + ms)
            else:
                line.append((digest, ms))
    return line, size, loop


def _gif_shared_palette(frames):
    """One palette for all frames when their colours fit (255 + transparent): every frame is then stored with it, so
    the file needs no per-frame colour tables. None when there are too many colours."""
    colours = set()
    transparent = False
    for fr in frames:
        got = fr.getcolors(maxcolors=65536)
        if got is None:
            return None
        for _n, rgba in got:
            if rgba[3] == 0:
                transparent = True
            else:
                colours.add(rgba[:3] + (255,))
        if len(colours) > 255:
            return None
    return sorted(colours), transparent


def _gif_encode(frames, durations, loop, comment, shared, disposal=1):
    """Save the (RGBA) frames as a GIF in memory."""
    out = io.BytesIO()
    kw = {"save_all": True, "optimize": True, "duration": durations, "disposal": disposal}
    if loop is not None:
        kw["loop"] = loop
    if comment:
        kw["comment"] = comment
    pframes = frames
    if shared is not None:
        colours, transparent = shared
        base = 1 if transparent else 0
        flat = [0, 0, 0] * base + [v for c in colours for v in c[:3]]
        flat += [0] * (768 - len(flat))
        import numpy as np
        keys = np.array([(c[0] << 16) | (c[1] << 8) | c[2] for c in colours], dtype=np.int64)
        order = np.argsort(keys)
        sorted_keys = keys[order]
        slot = (order + base).astype(np.uint8)                 # palette slot of each colour, in key order
        pframes = []
        for fr in frames:
            arr = np.asarray(fr, dtype=np.int64)
            key = (arr[..., 0] << 16) | (arr[..., 1] << 8) | arr[..., 2]
            idx = slot[np.clip(np.searchsorted(sorted_keys, key), 0, len(sorted_keys) - 1)]
            if transparent:
                idx = np.where(arr[..., 3] == 0, 0, idx).astype(np.uint8)
            p = Image.fromarray(idx, "P")
            p.putpalette(flat)
            pframes.append(p)
        if transparent:
            kw["transparency"] = 0
        kw["background"] = 0
    pframes[0].save(out, "GIF", append_images=pframes[1:], **kw)
    return out.getvalue()


def compress_gif(src, *, where="suffix", out_dir=None, keep_meta=True, progress=None, cancel=None):
    """Make a GIF smaller without changing what it shows (every frame and its timing are compared afterwards).
    Returns the same dict as compress_picture."""
    src = Path(src)
    data = src.read_bytes()
    before = len(data)
    result = {"before": before, "after": before, "dst": None, "note": "", "status": "skipped"}
    try:
        want, size, loop = _gif_timeline(data)
        frames, durations, comment = [], [], None
        with Image.open(io.BytesIO(data)) as im:
            comment = im.info.get("comment") if keep_meta else None
            blank = Image.new("RGBA", im.size, (0, 0, 0, 0))
            for fr in ImageSequence.Iterator(im):
                frames.append(Image.alpha_composite(blank, fr.convert("RGBA")))
                durations.append(int(fr.info.get("duration", 100) or 0))
    except Exception as exc:                                   # noqa: BLE001
        raise CompressError(f"Couldn't open this GIF ({exc.__class__.__name__}).") from exc
    if len(frames) * size[0] * size[1] > 400_000_000:
        result["note"] = "too big to check safely"
        return result
    cands = []
    try:
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        shared = _gif_shared_palette(frames) if len(frames) * size[0] * size[1] <= 60_000_000 else None
        see_through = any(fr.getchannel("A").getextrema()[0] < 255 for fr in frames)
        for disposal in ((1, 2) if see_through else (1,)):         # transparent pictures may need "clear first"
            if shared is not None:
                cands.append(_gif_encode(frames, durations, loop, comment, shared, disposal))
            cands.append(_gif_encode(frames, durations, loop, comment, None, disposal))
    except Cancelled:
        raise
    except Exception as exc:                                   # noqa: BLE001
        raise CompressError(f"Couldn't compress it ({exc.__class__.__name__}: {exc}).") from exc
    best = None
    for blob in sorted(cands, key=len):
        if len(blob) >= before:
            continue
        got, gsize, _l = _gif_timeline(blob)
        if got == want and gsize == size:                      # the safety net: same frames, same timing
            best = blob
            break
        result["note"] = "a smaller version changed a frame, so it was not used"
    if best is None:
        result["status"] = "nogain"
        result["note"] = result["note"] or "can't be made smaller without changing it"
        return result
    dst = _destination(src, ".gif", where, out_dir)
    _write_atomic(dst, best)
    result.update(status="ok", after=len(best), dst=dst)
    return result


def _destination(src, ext, where, out_dir):
    if where == "replace" and src.suffix.lower() == ext:
        return src
    if where == "folder" and out_dir:
        return unique_path(Path(out_dir), src.stem, ext)
    if where == "replace":
        return unique_path(src.parent, src.stem, ext)
    return unique_path(src.parent, src.stem + "_min", ext)


def _write_atomic(dst, blob):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tbtmp")
    try:
        tmp.write_bytes(blob)
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _run_ffmpeg(args, duration=None, progress=None, cancel=None):
    """Run ffmpeg; progress(0..1) from its own progress report; kills it when cancel is set. Returns (code, text)."""
    exe = find_ffmpeg()
    if not exe:
        raise CompressError("ffmpeg isn't available, so videos can't be compressed.")
    cmd = [exe, "-hide_banner", "-nostdin", "-y"] + list(args)
    if progress is not None and duration:
        cmd[1:1] = ["-progress", "pipe:2", "-nostats"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                            creationflags=NO_WINDOW)
    err_lines = []

    def read_err():
        for line in proc.stderr:
            err_lines.append(line)
            if progress is not None and duration and line.startswith("out_time_us="):
                try:
                    progress(min(1.0, int(line.split("=")[1]) / 1e6 / duration))
                except (ValueError, ZeroDivisionError):
                    pass

    reader = threading.Thread(target=read_err, daemon=True)
    reader.start()
    out = []
    outer = threading.Thread(target=lambda: out.append(proc.stdout.read()), daemon=True)
    outer.start()
    while proc.poll() is None:
        if cancel is not None and cancel.is_set():
            proc.kill()
            proc.wait()
            raise Cancelled()
        try:
            proc.wait(timeout=0.2)
        except subprocess.TimeoutExpired:
            pass
    reader.join(2)
    outer.join(2)
    return proc.returncode, ("".join(out) + "".join(err_lines[-60:]))


def video_duration(path):
    """Seconds (from ffmpeg's own report), or None."""
    try:
        code, text = _run_ffmpeg(["-i", str(path)])
    except CompressError:
        return None
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def _stream_hashes(path, cancel=None):
    """A checksum of every video / audio / subtitle stream's data (not of the container around them)."""
    code, text = _run_ffmpeg(["-i", str(path), "-map", "0:v?", "-map", "0:a?", "-map", "0:s?", "-c", "copy",
                              "-f", "streamhash", "-hash", "sha256", "-"], cancel=cancel)
    lines = sorted(l.strip() for l in text.splitlines() if re.match(r"^\d+,\w+,\w+=", l.strip()))
    if code != 0 or not lines:
        raise CompressError("Couldn't read the video's streams to check them.")
    return lines


def compress_video(src, *, where="suffix", out_dir=None, effort="balanced", keep_meta=True, reencode=False,
                   progress=None, cancel=None):
    """Make an MP4 smaller and keep it an MP4. Lossless by default (streams copied untouched into a tidier file,
    checked by checksum); reencode=True also tries a visually-lossless re-encode, which is NOT bit-exact.
    Returns the same dict as compress_picture (+ "lossless": bool)."""
    src = Path(src)
    before = src.stat().st_size
    result = {"before": before, "after": before, "dst": None, "note": "", "status": "skipped", "lossless": True}
    if not find_ffmpeg():
        raise CompressError("ffmpeg isn't available, so videos can't be compressed.")
    dur = video_duration(src)
    tmp_a = src.with_name(src.stem + ".tbtmp_a.mp4")
    tmp_b = src.with_name(src.stem + ".tbtmp_b.mp4")
    try:
        meta = [] if keep_meta else ["-map_metadata", "-1", "-map_chapters", "-1"]
        maps = ["-map", "0:v?", "-map", "0:a?", "-map", "0:s?"]
        code, text = _run_ffmpeg(["-i", str(src)] + maps + ["-c", "copy", "-movflags", "+faststart"] + meta +
                                 [str(tmp_a)], dur, (lambda f: progress(f * (0.3 if reencode else 0.9))) if progress else None, cancel)
        best, lossless = None, True
        if code == 0 and tmp_a.exists() and tmp_a.stat().st_size < before:
            if _stream_hashes(tmp_a, cancel) == _stream_hashes(src, cancel):         # the safety net
                best = tmp_a
            else:
                result["note"] = "a smaller version changed the streams, so it was not used"
        if reencode:
            crf = {"quick": "23", "balanced": "20", "max": "18"}.get(effort, "20")
            preset = {"quick": "fast", "balanced": "slow", "max": "slower"}.get(effort, "slow")
            code, text = _run_ffmpeg(["-i", str(src)] + maps + ["-c:v", "libx264", "-preset", preset, "-crf", crf,
                                     "-pix_fmt", "yuv420p", "-c:a", "copy", "-c:s", "mov_text", "-movflags",
                                     "+faststart"] + meta + [str(tmp_b)], dur,
                                     (lambda f: progress(0.3 + f * 0.7)) if progress else None, cancel)
            if code == 0 and tmp_b.exists() and tmp_b.stat().st_size < (best.stat().st_size if best else before) * 0.97:
                got = video_duration(tmp_b)
                if dur is None or got is None or abs(got - dur) < max(0.5, dur * 0.01):
                    best, lossless = tmp_b, False
        if best is None:
            result["status"] = "nogain"
            result["note"] = result["note"] or ("already as small as it gets (re-encoding is off)" if not reencode
                                                else "can't be made smaller")
            return result
        dst = _destination(src, ".mp4" if src.suffix.lower() == ".mp4" else src.suffix.lower(), where, out_dir)
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.replace(best, dst)
        result.update(status="ok", after=dst.stat().st_size, dst=dst, lossless=lossless,
                      note="" if lossless else "re-encoded: looks the same, not bit-exact")
        return result
    finally:
        for t in (tmp_a, tmp_b):
            if t.exists():
                try:
                    t.unlink()
                except OSError:
                    pass


def compress_media(src, **opts):
    """A GIF or an MP4 -> the smaller GIF / MP4 (same kind of file, never zipped)."""
    ext = Path(src).suffix.lower()
    if ext in GIF_EXTS:
        return compress_gif(src, where=opts.get("where", "suffix"), out_dir=opts.get("out_dir"),
                            keep_meta=opts.get("keep_meta", True), progress=opts.get("progress"), cancel=opts.get("cancel"))
    if ext in VIDEO_EXTS:
        return compress_video(src, where=opts.get("where", "suffix"), out_dir=opts.get("out_dir"),
                              effort=opts.get("effort", "balanced"), keep_meta=opts.get("keep_meta", True),
                              reencode=bool(opts.get("reencode")), progress=opts.get("progress"), cancel=opts.get("cancel"))
    raise CompressError(f"{ext or 'This'} files aren't supported here.")


def list_media(folder, recursive=True):
    folder = Path(folder)
    it = folder.rglob("*") if recursive else folder.iterdir()
    return sorted((p for p in it if p.is_file() and p.suffix.lower() in MEDIA_EXTS and not p.name.endswith(".tbtmp")
                   and ".tbtmp_" not in p.name), key=lambda q: str(q).lower())

# ------------------------------------------------------------------------------- archives
def _walk(entries):
    """[(real path, name inside the archive)] for files and folders (kept with their structure)."""
    out = []
    for e in entries:
        e = Path(e)
        if e.is_dir():
            rel = lambda p: str(Path(e.name) / p.relative_to(e)).replace("\\", "/")
            found = False
            for p in sorted(e.rglob("*")):
                if p.is_file():
                    out.append((p, rel(p)))
                    found = True
                elif p.is_dir() and not any(p.iterdir()):
                    out.append((p, rel(p) + "/"))
                    found = True
            if not found:
                out.append((e, e.name + "/"))
        elif e.is_file():
            out.append((e, e.name))
    return out


def _crc(path):
    crc = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            crc = zlib.crc32(chunk, crc)
    return crc & 0xFFFFFFFF


def _sha(fileobj):
    h = hashlib.sha256()
    for chunk in iter(lambda: fileobj.read(1 << 20), b""):
        h.update(chunk)
    return h.digest()


def pack_archive(entries, dest, kind="zip", progress=None, cancel=None):
    """Pack files / folders into `dest` (see ARCHIVE_EXT for the types), then read it back and compare with the originals.
    progress(done, total) counts files.  Returns (file count, original bytes, archive bytes)."""
    dest = Path(dest)
    items = _walk(entries)
    if not items:
        raise CompressError("There is nothing to pack.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tbtmp")
    total = len(items)
    files = [(p, n) for p, n in items if p.is_file()]
    steps = total + len(files)
    try:
        if kind == "zip":
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                for i, (p, name) in enumerate(items):
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    if p.is_dir():
                        z.writestr(name, b"")
                    else:
                        z.write(p, name, zipfile.ZIP_STORED if p.suffix.lower() in STORED_EXTS
                                else zipfile.ZIP_DEFLATED, compresslevel=9)
                    if progress:
                        progress(i + 1, steps)
            with zipfile.ZipFile(tmp) as z:                              # read it back
                bad = z.testzip()
                if bad:
                    raise CompressError(f"The archive failed its check ({bad}).")
                crcs = {i.filename: i.CRC for i in z.infolist()}
                for i, (p, name) in enumerate(files):
                    if crcs.get(name) != _crc(p):
                        raise CompressError(f"The archive doesn't match the original for {name}.")
                    if progress:
                        progress(total + i + 1, steps)
        elif kind == "7z":
            import py7zr
            with py7zr.SevenZipFile(tmp, "w") as z:
                for i, (p, name) in enumerate(items):
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    z.write(str(p), name.rstrip("/"))
                    if progress:
                        progress(i + 1, steps)
            with py7zr.SevenZipFile(tmp) as z:                           # read it back
                if z.testzip() is not None:
                    raise CompressError("The archive failed its check.")
                crcs = {i.filename: i.crc32 for i in z.list() if not i.is_directory}
            for i, (p, name) in enumerate(files):
                if (crcs.get(name) or 0) != _crc(p):
                    raise CompressError(f"The archive doesn't match the original for {name}.")
                if progress:
                    progress(total + i + 1, steps)
        elif kind in ("tar", "targz", "tarbz2", "tarxz"):
            opts = {"tar": ("w", {}), "targz": ("w:gz", {"compresslevel": 9}), "tarbz2": ("w:bz2", {"compresslevel": 9}),
                    "tarxz": ("w:xz", {"preset": 9 | lzma.PRESET_EXTREME})}[kind]
            with tarfile.open(tmp, opts[0], **opts[1]) as t:
                for i, (p, name) in enumerate(items):
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    t.add(str(p), arcname=name.rstrip("/"), recursive=False)
                    if progress:
                        progress(i + 1, steps)
            with tarfile.open(tmp, "r:*") as t:
                members = {m.name: m for m in t.getmembers()}
                for i, (p, name) in enumerate(files):
                    m = members.get(name)
                    if m is None:
                        raise CompressError(f"{name} is missing from the archive.")
                    with open(p, "rb") as src:
                        if _sha(src) != _sha(t.extractfile(m)):
                            raise CompressError(f"The archive doesn't match the original for {name}.")
                    if progress:
                        progress(total + i + 1, steps)
        else:
            raise CompressError(f"Unknown archive type: {kind}")
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return len(files), sum(p.stat().st_size for p, _ in files), dest.stat().st_size


def archive_name(entries, kind):
    first = Path(entries[0])
    stem = first.stem if len(entries) == 1 and first.is_file() else (first.name if len(entries) == 1 else "files")
    return stem + ARCHIVE_EXT.get(kind, ".zip")


def list_pictures(folder, recursive=True):
    folder = Path(folder)
    it = folder.rglob("*") if recursive else folder.iterdir()
    return sorted((p for p in it if p.is_file() and p.suffix.lower() in PIC_EXTS and not p.name.endswith(".tbtmp")),
                  key=lambda q: str(q).lower())


def human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
