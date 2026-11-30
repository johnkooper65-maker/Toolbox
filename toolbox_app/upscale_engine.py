"""The brains of the AI Upscaler tool (no windows in here, so it can be tested on its own).

The AI part is Real-ESRGAN, run through its portable "ncnn + Vulkan" program (works on NVIDIA, AMD and Intel
graphics cards, no CUDA or Python AI libraries needed).  It is not shipped inside Toolbox: the first time you
use the tool it is downloaded once (about 40 MB) from the official Real-ESRGAN GitHub release and kept in
Toolbox's data folder.  Without a usable graphics card there is also a "Classic" mode (plain high-quality
resizing + a little sharpening) that works everywhere.
"""
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

import requests
from PIL import Image, ImageFilter

from toolbox_app.core import DATA_DIR, Cancelled

RELEASE = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/"
ARCHIVES = {"win": "realesrgan-ncnn-vulkan-20220424-windows.zip",
            "linux": "realesrgan-ncnn-vulkan-20220424-ubuntu.zip",
            "mac": "realesrgan-ncnn-vulkan-20220424-macos.zip"}
PLATFORM = "win" if sys.platform.startswith("win") else "mac" if sys.platform == "darwin" else "linux"
ENGINE_URL = RELEASE + ARCHIVES[PLATFORM]
EXE_NAME = "realesrgan-ncnn-vulkan.exe" if PLATFORM == "win" else "realesrgan-ncnn-vulkan"
ENGINE_ROOT = DATA_DIR / "engines" / "realesrgan"
LAST_RUN_LOG = DATA_DIR / "upscale_last_run.txt"       # what the engine printed last time (for finding problems)

# key, label shown in the tool, model name inside the engine, scales the model can do by itself
MODELS = [
    ("photo", "Photos & general  (Real-ESRGAN x4 plus)", "realesrgan-x4plus", (4,)),
    ("anime", "Anime & drawings  (x4 plus anime)", "realesrgan-x4plus-anime", (4,)),
    ("fast", "Fast & lighter  (animevideov3)", "realesr-animevideov3", (2, 3, 4)),
]
MODEL_BY_KEY = {m[0]: m for m in MODELS}
SCALES = (2, 3, 4)
FORMATS = ("PNG", "JPG", "WebP")
READ_EXTS = (".png", ".jpg", ".jpeg", ".jfif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif")
ENGINE_READS = (".png", ".jpg", ".jpeg", ".webp")          # anything else is converted to PNG first
MAX_INPUT_PIXELS = 64_000_000
MAX_OUTPUT_PIXELS = 300_000_000
MAX_OUTPUT_SIDE = 32_000


class UpscaleError(Exception):
    """A problem with a message that is fine to show to the user."""


try:                                            # HEIC pictures (iPhone) if the library is there
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:                               # noqa: BLE001 - optional
    pass


# ------------------------------------------------------------------ finding / installing the engine
def _find_exe(folder, depth=2):
    """The engine program inside `folder` (or a sub-folder, like a zip with a top-level directory)."""
    folder = Path(folder)
    if not folder.is_dir():
        return None
    direct = folder / EXE_NAME
    if direct.is_file():
        return direct
    if depth > 0:
        try:
            for sub in sorted(p for p in folder.iterdir() if p.is_dir()):
                hit = _find_exe(sub, depth - 1)
                if hit:
                    return hit
        except OSError:
            pass
    return None


def find_engine(custom=None):
    """Path of the engine program, or None.  Looks in the folder the user chose, then Toolbox's own."""
    for folder in (custom, ENGINE_ROOT):
        if folder:
            hit = _find_exe(folder)
            if hit:
                return hit
    return None


def models_folder(exe):
    return Path(exe).parent / "models"


def models_present(exe):
    """Which model keys have their files in the engine's models folder."""
    folder = models_folder(exe)
    have = []
    for key, _label, name, scales in MODELS:
        names = [name] if scales == (4,) else [f"{name}-x{s}" for s in scales]
        if all((folder / f"{n}.param").is_file() and (folder / f"{n}.bin").is_file() for n in names):
            have.append(key)
    return have


def _safe_extract(zf, target):
    target = Path(target).resolve()
    for member in zf.infolist():
        out = (target / member.filename).resolve()
        if target != out and target not in out.parents:
            raise UpscaleError("The downloaded file looks wrong (unsafe paths in it), so it was not used.")
    zf.extractall(target)


def install_engine(progress=None, cancel=None, url=None, dest=None, session=None):
    """Download and unpack the engine.  progress(done_bytes, total_bytes); `cancel` is a threading.Event."""
    url = url or ENGINE_URL
    dest = Path(dest or ENGINE_ROOT)
    dest.parent.mkdir(parents=True, exist_ok=True)
    zpath = dest.parent / "engine-download.zip.part"
    fresh = dest.parent / "engine-new"
    try:
        try:
            r = (session or requests).get(url, stream=True, timeout=30)
            r.raise_for_status()
        except requests.RequestException as exc:
            raise UpscaleError(f"Couldn't download the AI engine ({exc.__class__.__name__}). Check your "
                               "internet connection and try again.") from exc
        total = int(r.headers.get("content-length") or 0)
        done = 0
        with open(zpath, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        if total and done < total:
            raise UpscaleError("The download was cut short. Please try again.")
        if fresh.exists():
            shutil.rmtree(fresh, ignore_errors=True)
        try:
            with zipfile.ZipFile(zpath) as zf:
                _safe_extract(zf, fresh)
        except zipfile.BadZipFile as exc:
            raise UpscaleError("The downloaded file isn't a valid zip, so it was not used.") from exc
        exe = _find_exe(fresh)
        if exe is None:
            raise UpscaleError("The download didn't contain the AI engine program.")
        if not models_present(exe):
            raise UpscaleError("The download didn't contain the AI models.")
        if PLATFORM != "win":
            exe.chmod(exe.stat().st_mode | 0o111)
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        shutil.move(str(exe.parent), str(dest))
        return _find_exe(dest)
    finally:
        try:
            zpath.unlink()
        except OSError:
            pass
        shutil.rmtree(fresh, ignore_errors=True)


# ------------------------------------------------------------------ running the engine
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)%")


def parse_progress(text):
    """The last 'NN.NN%' in a piece of the engine's output, as 0-100, or None."""
    found = _PERCENT.findall(text)
    if not found:
        return None
    return min(100.0, max(0.0, float(found[-1])))


def build_command(exe, src, dst, model, native_scale, gpu="auto", tile=0, tta=False):
    cmd = [str(exe), "-i", str(src), "-o", str(dst), "-n", model, "-s", str(native_scale),
           "-m", str(models_folder(exe))]
    if str(gpu) != "auto":
        cmd += ["-g", str(gpu)]
    if tile:
        cmd += ["-t", str(int(tile))]
    if tta:
        cmd.append("-x")
    return cmd


def write_run_log(cmd, code, text):
    """Keep what the engine printed (last run only) in the data folder, to help when something looks odd."""
    try:
        LAST_RUN_LOG.parent.mkdir(parents=True, exist_ok=True)
        shown = text if len(text) < 200_000 else text[:100_000] + "\n...\n" + text[-100_000:]
        LAST_RUN_LOG.write_text("command: " + " ".join(str(c) for c in cmd) + f"\nexit code: {code}\n\n" +
                                shown.replace("\r", "\n"), encoding="utf-8")
    except OSError:
        pass


def explain_failure(output):
    low = (output or "").lower()
    if "vkenumeratephysicaldevices" in low or "invalid gpu" in low or "no vulkan" in low \
            or "vulkan-1" in low or "vkcreateinstance" in low:
        return ("The AI engine couldn't find a usable graphics card (it needs Vulkan, which NVIDIA, AMD and "
                "recent Intel graphics drivers provide). Update your graphics driver, or switch to "
                "'Classic resize', which works without one.")
    if "out of memory" in low or "vkallocatememory" in low or "vkqueuesubmit failed" in low:
        return "The graphics card ran out of memory. Try a smaller tile size (Advanced) and run it again."
    tail = [ln.strip() for ln in (output or "").replace("\r", "\n").split("\n") if ln.strip()]
    return "The AI engine stopped with an error" + (f": {tail[-1][:160]}" if tail else ".")


def run_engine(cmd, progress=None, cancel=None):
    """Run the engine; returns (exit code, its output).  Raises Cancelled when `cancel` gets set."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=str(Path(cmd[0]).parent),
                                creationflags=flags)
    except OSError as exc:
        raise UpscaleError(f"The AI engine couldn't start ({exc}). Your antivirus may have blocked it; "
                           "try downloading it again.") from exc
    stop = threading.Event()

    def watch():
        while not stop.wait(0.15):
            if cancel is not None and cancel.is_set():
                try:
                    proc.terminate()
                except OSError:
                    pass
                return

    threading.Thread(target=watch, daemon=True).start()
    out = []
    last = [None]
    try:
        while True:
            chunk = proc.stdout.read1(512) if hasattr(proc.stdout, "read1") else proc.stdout.read(512)
            if not chunk:
                break
            text = chunk.decode("utf-8", "replace")
            out.append(text)
            pct = parse_progress(text)
            if pct is not None and progress and pct != last[0]:       # only real changes reach the window
                last[0] = pct
                progress(pct)
        code = proc.wait()
    finally:
        stop.set()
        if proc.poll() is None:
            proc.kill()
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    return code, "".join(out)


# ------------------------------------------------------------------ pictures
def target_size(size, scale):
    return size[0] * scale, size[1] * scale


def check_sizes(size, scale):
    w, h = size
    if w * h > MAX_INPUT_PIXELS:
        raise UpscaleError(f"This picture is already very big ({w}x{h}).")
    ow, oh = target_size(size, scale)
    if ow * oh > MAX_OUTPUT_PIXELS or max(ow, oh) > MAX_OUTPUT_SIDE:
        raise UpscaleError(f"The result would be {ow}x{oh} pixels, which is too big to save. "
                           "Pick a smaller scale.")


def picture_size(path):
    with Image.open(path) as im:
        return im.size


def classic_upscale(img, scale):
    """Lanczos resize + a gentle unsharp mask: the no-AI fallback."""
    w, h = img.size
    big = img.resize((w * scale, h * scale), Image.LANCZOS)
    if big.mode in ("RGBA", "LA"):
        rgb = big.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.4, percent=70, threshold=2))
        rgb.putalpha(big.getchannel("A"))
        return rgb
    return big.filter(ImageFilter.UnsharpMask(radius=1.4, percent=70, threshold=2))


def save_picture(img, dst, fmt, quality=95):
    fmt = fmt.upper()
    if fmt == "JPG":
        if img.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            bg.paste(rgba, mask=rgba.getchannel("A"))
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")
        img.save(dst, "JPEG", quality=int(quality), subsampling=0, optimize=True)
    elif fmt == "WEBP":
        img.save(dst, "WEBP", quality=int(quality), method=4)
    else:
        img.save(dst, "PNG", optimize=False)


def output_ext(fmt):
    return {"PNG": ".png", "JPG": ".jpg", "WEBP": ".webp"}[fmt.upper()]


def upscale_file(src, dst, *, mode="ai", exe=None, model_key="photo", scale=4, fmt="PNG", quality=95,
                 gpu="auto", tile=0, progress=None, cancel=None):
    """Upscale one picture from `src` to `dst`.  Returns (input size, output size)."""
    src, dst = Path(src), Path(dst)
    Image.MAX_IMAGE_PIXELS = MAX_OUTPUT_PIXELS + 1
    try:
        in_size = picture_size(src)
    except Exception as exc:                    # noqa: BLE001 - PIL raises many kinds
        raise UpscaleError(f"Couldn't open this picture ({exc.__class__.__name__}).") from exc
    check_sizes(in_size, scale)
    out_size = target_size(in_size, scale)
    work = Path(tempfile.mkdtemp(prefix="tb_upscale_"))
    try:
        if mode == "classic":
            with Image.open(src) as im:
                im.load()
                result = classic_upscale(im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB"),
                                         scale)
            if progress:
                progress(100.0)
        else:
            if exe is None:
                raise UpscaleError("The AI engine isn't installed yet.")
            _key, _label, model, native = MODEL_BY_KEY[model_key]
            use = scale if scale in native else max(native)
            feed = src
            if src.suffix.lower() not in ENGINE_READS:          # bmp / tiff / heic ... -> a PNG the engine reads
                feed = work / "input.png"
                with Image.open(src) as im:
                    im.load()
                    im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB").save(feed)
            elif not src.name.isascii():                         # the engine can choke on unusual file names
                feed = work / ("input" + src.suffix.lower())
                shutil.copyfile(src, feed)
            raw = work / "result.png"
            cmd = build_command(exe, feed, raw, model, use, gpu, tile)
            code, text = run_engine(cmd, progress, cancel)
            write_run_log(cmd, code, text)
            if code != 0 or not raw.is_file():
                raise UpscaleError(explain_failure(text[-4000:]))
            with Image.open(raw) as im:
                im.load()
                result = im.copy()
            if result.size != out_size:                          # e.g. a 2x result from a 4x-only model
                result = result.resize(out_size, Image.LANCZOS)
        dst.parent.mkdir(parents=True, exist_ok=True)
        save_picture(result, dst, fmt, quality)
        return in_size, result.size
    finally:
        shutil.rmtree(work, ignore_errors=True)


def list_pictures(folder):
    out = []
    for p in sorted(Path(folder).iterdir(), key=lambda q: q.name.lower()):
        if p.is_file() and p.suffix.lower() in READ_EXTS:
            out.append(p)
    return out


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024

