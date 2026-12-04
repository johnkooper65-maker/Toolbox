"""Get what RVC needs from inside Toolbox: the engine (a private Python 3.11 with the `infer_rvc_python` package) and voices
(free community models from Hugging Face). No tkinter in here, and everything that touches the network, the disk or a
program is a plain function, so the steps are tested with fakes.

Where things go (all under the Toolbox data folder, so "Clear user data" removes them and nothing else on the PC is touched):
    rvc/python/      Python 3.11 taken from the NuGet package "python" (python.exe with pip; no installer, no administrator rights)
    rvc/hf/          what the engine downloads for itself (the HuBERT model)
    rvc/rmvpe.pt     the pitch model, downloaded here and checked before it is ever loaded
    rvc/rvc_run.py   the little program that converts one recording (written from RUNNER below)
    rvc/voices/      the voices

Voice files (.pth) are pickles: loading one can run code. Every .pth is therefore read WITHOUT running anything first
(scan_checkpoint) and is refused unless it only holds what a voice model holds.
"""
import io
import json
import os
import pickle
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from toolbox_app import core

NUGET_PYTHON = "https://www.nuget.org/api/v2/package/python/3.11.9"
PACKAGE = "infer_rvc_python"
NUMPY_PIN = "numpy>=1.26,<2"           # some of the engine's packages (pyworld...) are built for numpy 1.x and crash on numpy 2.x
HELPERS = ["setuptools<81", NUMPY_PIN]  # the engine imports pkg_resources, which the plain Python from NuGet does not include
REPAIR_PACKAGES = ["pyworld==0.3.4", "praat-parselmouth>=0.4.2", "faiss-cpu==1.10.0", "soxr==1.1.0"]
ABI_MARKERS = ("dtype size changed", "binary incompatibility", "compiled using numpy 1.x", "numpy.core.multiarray failed to import",
               "_array_api not found", "numpy.core._multiarray_umath failed", "numpy.ndarray size changed", "numpy is not available")
GPU_INDEX = "https://download.pytorch.org/whl/cu121"
RMVPE_URL = "https://huggingface.co/r3gm/sonitranslate_voice_models/resolve/main/rmvpe.pt"
HF = "https://huggingface.co"
USER_AGENT = "Toolbox-RVC/1.0"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_PYTHON_BYTES = 80 * 1024 * 1024
MAX_RMVPE_BYTES = 400 * 1024 * 1024
MAX_VOICE_ZIP = 400 * 1024 * 1024
MAX_VOICE_PTH = 300 * 1024 * 1024
MIN_VOICE = 5 * 1024 * 1024
MAX_UNZIPPED = 1024 * 1024 * 1024
BASE_OVERRIDE = None                    # the tests point this at a temporary folder
PY_REL = "python.exe" if os.name == "nt" else "bin/python"
SECURE_PREFIXES = ("https://",)         # the tests add their own local server


class SetupError(Exception):
    """Something to tell the person in plain words."""


# ================================================================ where things are
def base_dir():
    return Path(BASE_OVERRIDE) if BASE_OVERRIDE else Path(core.DATA_DIR) / "rvc"


def voices_dir():
    return base_dir() / "voices"


def python_path(base=None):
    root = Path(base) if base else base_dir()
    return root / "python" / PY_REL


def runner_path(base=None):
    return (Path(base) if base else base_dir()) / "rvc_run.py"


def rmvpe_path(base=None):
    return (Path(base) if base else base_dir()) / "rmvpe.pt"


def marker_path(base=None):
    return (Path(base) if base else base_dir()) / "engine.json"


def is_installed(base=None):
    return marker_path(base).is_file() and python_path(base).is_file()


def engine_info(base=None):
    try:
        data = json.loads(marker_path(base).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def folder_size(path):
    total = 0
    try:
        for p in Path(path).rglob("*"):
            try:
                if p.is_file():
                    total += p.stat().st_size
            except OSError:
                pass
    except OSError:
        pass
    return total


def child_env(base=None):
    """The environment for the engine's programs: nothing from the person's own Python leaks in, downloads stay in rvc/hf."""
    root = Path(base) if base else base_dir()
    env = dict(os.environ)
    env.update({"PYTHONNOUSERSITE": "1", "PYTHONIOENCODING": "utf-8", "PIP_DISABLE_PIP_VERSION_CHECK": "1",
                "HF_HOME": str(root / "hf"), "HF_HUB_DISABLE_TELEMETRY": "1", "PYTHONUTF8": "1"})
    for k in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
        env.pop(k, None)
    return env


# ================================================================ downloading
def download_file(url, dst, progress=None, cancelled=None, max_bytes=2 * 1024 ** 3, timeout=60):
    """Stream `url` (https only) into `dst`. progress(done, total) with total 0 when unknown."""
    if not str(url).lower().startswith(SECURE_PREFIXES):
        raise SetupError("That is not a secure (https) address, so it was not downloaded.")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r, open(dst, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            if total and total > max_bytes:
                raise SetupError("That file is bigger than expected, so it was not downloaded.")
            done = 0
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                done += len(chunk)
                if done > max_bytes:
                    raise SetupError("That file is bigger than expected, so the download was stopped.")
                if cancelled is not None and cancelled():
                    raise SetupError("Cancelled.")
                f.write(chunk)
                if progress is not None:
                    progress(done, total)
    except urllib.error.HTTPError as e:
        raise SetupError(f"The download was refused ({e.code}).") from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        if isinstance(e, SetupError):
            raise
        raise SetupError(f"Couldn't download that ({getattr(e, 'reason', e)}). Check your internet connection and disk space.") from None
    if dst.stat().st_size < 1024:
        raise SetupError("The download was empty.")
    return dst


def fetch_json(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read(8 * 1024 * 1024).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise SetupError("The voice library says too many searches were made. Wait a minute." if e.code == 429
                         else f"The voice library didn't answer properly ({e.code}).") from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise SetupError(f"Couldn't reach the voice library ({getattr(e, 'reason', e)}). Check your internet connection.") from None
    except ValueError:
        raise SetupError("The voice library sent something unexpected.") from None


# ================================================================ the safety check for voice files
SAFE_GLOBALS = re.compile(
    r"^(torch\.\w*Storage"
    r"|torch\.(Size|device|dtype|Tensor)"
    r"|torch\._utils\._rebuild_(tensor|tensor_v2|parameter|parameter_with_state)"
    r"|torch\.nn\.parameter\.Parameter"
    r"|torch\.storage\._load_from_bytes"
    r"|collections\.OrderedDict"
    r"|numpy\.(core|_core)\.multiarray\.(_reconstruct|scalar)"
    r"|numpy\.(ndarray|dtype)"
    r"|builtins\.(set|frozenset|slice|complex|bytearray))$")


class _Stub:
    """Stands in for torch / numpy objects while a voice file is read for checking: it accepts anything and does nothing."""
    def __init__(self, *args, **kwargs):
        pass

    def __setstate__(self, state):
        pass

    def __call__(self, *args, **kwargs):
        return _Stub()


class _CheckingUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        full = f"{module}.{name}"
        if full == "collections.OrderedDict":
            import collections
            return collections.OrderedDict
        if full in ("builtins.set", "builtins.frozenset", "builtins.slice", "builtins.complex", "builtins.bytearray"):
            return {"set": set, "frozenset": frozenset, "slice": slice, "complex": complex, "bytearray": bytearray}[name]
        if SAFE_GLOBALS.match(full):
            return _Stub
        raise pickle.UnpicklingError(f"it contains a program call ({full}) that a voice model never needs")

    def persistent_load(self, pid):
        return _Stub()


def scan_checkpoint(path):
    """'' when a voice file only holds what a voice model holds (numbers and tensors), else why it is refused.
    The pickle inside is read by an unpickler that cannot call anything: every object it would build is a stand-in, and a
    name outside the short list of tensor / array types stops the reading."""
    path = Path(path)
    try:
        if not zipfile.is_zipfile(path):
            return "this is an old kind of model file that cannot be checked"
        with zipfile.ZipFile(path) as z:
            pickles = [n for n in z.namelist() if n.endswith(".pkl")]
            if not pickles:
                return "this does not look like a voice model"
            for name in pickles:
                if z.getinfo(name).file_size > 64 * 1024 * 1024:
                    return "its header is far too big for a voice model"
                _CheckingUnpickler(io.BytesIO(z.read(name))).load()
    except pickle.UnpicklingError as e:
        return str(e) if "program call" in str(e) else f"it could not be read ({e})"
    except Exception as e:                                                       # noqa: BLE001
        return f"it could not be read ({e})"
    return ""


# ================================================================ the engine
RUNNER = '''# Written by Toolbox. Converts one recording with an RVC voice: rvc_run.py --model M --index I --input IN --output OUT
import argparse
import os
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="")
ap.add_argument("--index", default="")
ap.add_argument("--input", default="")
ap.add_argument("--output", default="")
ap.add_argument("--device", default="cpu")
ap.add_argument("--pitch", type=int, default=0)
ap.add_argument("--rmvpe", default="")
ap.add_argument("--warmup", action="store_true")
a = ap.parse_args()

import numpy as np
import soundfile as sf
from infer_rvc_python import BaseLoader

rm = a.rmvpe if a.rmvpe and os.path.isfile(a.rmvpe) else None
conv = BaseLoader(only_cpu=(a.device != "cuda"), hubert_path=None, rmvpe_path=rm, preload_models=a.warmup)
if a.warmup:
    print("WARMUP-OK")
    sys.exit(0)
conv.apply_conf(tag="voice", file_model=a.model, pitch_algo="rmvpe", pitch_lvl=a.pitch, file_index=a.index or "",
                index_influence=0.66, respiration_median_filtering=3, envelope_ratio=0.25, consonant_breath_protection=0.33)
data, rate = sf.read(a.input, dtype="int16")
out, out_rate = conv.generate_from_cache(audio_data=(data, rate), tag="voice")
sf.write(a.output, np.asarray(out), out_rate)
print("DONE", len(out), out_rate)
'''


def write_runner(base=None):
    path = runner_path(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == RUNNER:
            return path
    except OSError:
        pass
    path.write_text(RUNNER, encoding="utf-8")
    return path


def extract_python(nupkg, dest):
    """The NuGet package is a zip: its tools/ folder is a complete Python. Only that folder is unpacked (into dest, without 'tools/')."""
    dest = Path(dest)
    try:
        with zipfile.ZipFile(nupkg) as z:
            names = [n for n in z.namelist() if n.startswith("tools/") and not n.endswith("/")]
            if not any(n == "tools/python.exe" for n in names):
                raise SetupError("The Python package that was downloaded does not hold python.exe.")
            root = dest.resolve()
            for n in names:
                target = (dest / n[len("tools/"):]).resolve()
                if root != target and root not in target.parents:
                    raise SetupError("The Python package holds a file outside its folder, so it was not unpacked.")
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(n) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out)
    except zipfile.BadZipFile:
        raise SetupError("The Python package that was downloaded is damaged. Try again.") from None
    return dest


def run_program(cmd, on_line=None, cancelled=None, cwd=None, env=None, timeout=3600):
    """Run a program, giving every output line to on_line. (return code, the last 12 non-empty lines). Cancelling stops it."""
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", cwd=cwd, env=env, creationflags=NO_WINDOW)
    except OSError as e:
        raise SetupError(f"A program could not be started ({e}).") from None
    tail = []
    start = time.time()
    import threading
    stop = threading.Event()

    def watch():
        while not stop.wait(0.3):
            if (cancelled is not None and cancelled()) or time.time() - start > timeout:
                try:
                    proc.kill()
                except OSError:
                    pass
                return
    threading.Thread(target=watch, daemon=True).start()
    try:
        for line in proc.stdout:
            line = line.rstrip()
            if line.strip():
                tail.append(line)
                del tail[:-12]
                if on_line is not None:
                    on_line(line)
        proc.wait()
    finally:
        stop.set()
    if cancelled is not None and cancelled():
        raise SetupError("Cancelled.")
    return proc.returncode, tail


def is_numpy_abi_problem(text):
    """True when an error text is the numpy 1.x / 2.x mix-up ("numpy.dtype size changed, may indicate binary incompatibility...")."""
    low = str(text or "").lower()
    return "numpy" in low and any(m in low for m in ABI_MARKERS)


def repair_numpy(py, env, run=run_program, cancelled=None, on_line=None, deep=False):
    """Put numpy back below 2 (what the engine's compiled packages are built for). With deep=True the compiled packages are
    reinstalled as well. True when pip finished without an error."""
    base = [str(py), "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check"]
    cmd = base + (["--force-reinstall", "--no-deps"] + REPAIR_PACKAGES + [NUMPY_PIN] if deep else [NUMPY_PIN])
    rc, _tail = run(cmd, on_line=on_line, cancelled=cancelled, env=env, timeout=1800)
    return rc == 0


def explain_pip_failure(tail):
    text = "\n".join(tail)
    low = text.lower()
    if "no space left" in low or "errno 28" in low or "not enough space" in low:
        return "There is not enough free disk space. The engine needs about 3 GB."
    if "could not find a version" in low or "no matching distribution" in low:
        return "A needed package is not available for this PC (a 64-bit Windows is required)."
    if any(x in low for x in ("failed to establish", "connection", "timed out", "name resolution", "ssl")):
        return "The download was interrupted. Check your internet connection and press Install again; it continues where it stopped."
    if "permission" in low or "access is denied" in low:
        return "Windows refused to write a file (is an antivirus blocking it?). Press Install again."
    last = next((x for x in reversed(tail) if x.strip()), "no message")
    return "The install stopped: " + last[:200]


def install_engine(progress, cancelled=None, gpu=False, base=None, download=download_file, run=run_program, machine_ok=None):
    """Install (or finish installing) the engine. progress(fraction 0..1 or None, text). Raises SetupError."""
    base = Path(base) if base else base_dir()
    cancelled = cancelled or (lambda: False)
    if machine_ok is None:
        machine_ok = (os.name != "nt") or sys.maxsize > 2 ** 32
    if not machine_ok:
        raise SetupError("The voice engine needs a 64-bit Windows.")
    base.mkdir(parents=True, exist_ok=True)
    py = python_path(base)
    env = child_env(base)

    if not py.is_file():
        progress(0.0, "Downloading Python 3.11 (about 17 MB)...")
        tmp = Path(tempfile.mkdtemp(prefix="toolbox_rvc_"))
        try:
            pkg = download(NUGET_PYTHON, tmp / "python.nupkg",
                           progress=lambda d, t: progress(0.08 * (d / t if t else 0.5), "Downloading Python 3.11..."),
                           cancelled=cancelled, max_bytes=MAX_PYTHON_BYTES)
            progress(0.09, "Unpacking Python...")
            if (base / "python").exists():
                shutil.rmtree(base / "python", ignore_errors=True)
            extract_python(pkg, base / "python")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if cancelled():
        raise SetupError("Cancelled.")
    if not py.is_file():
        raise SetupError("Python could not be unpacked.")
    rc, tail = run([str(py), "-c", "import sys; print(sys.version_info[0], sys.version_info[1])"], cancelled=cancelled, env=env, timeout=120)
    if rc != 0 or not tail or tail[-1].split()[:2] != ["3", "11"]:
        raise SetupError("The Python that was unpacked does not start on this PC (" + (tail[-1] if tail else "no message") + ").")
    rc, tail = run([str(py), "-m", "pip", "--version"], cancelled=cancelled, env=env, timeout=120)
    if rc != 0:
        rc, tail = run([str(py), "-m", "ensurepip", "--default-pip"], cancelled=cancelled, env=env, timeout=300)
        if rc != 0:
            raise SetupError("pip, the installer of Python packages, is missing and could not be added.")

    counter = {"n": 0}

    def pip_line_to(lo, hi, label):
        def on_line(line):
            counter["n"] += 1
            frac = lo + (hi - lo) * (1 - 0.97 ** counter["n"])
            low = line.strip()
            if low.startswith("Downloading "):
                progress(frac, label + " " + low[len("Downloading "):][:70])
            elif low.startswith("Collecting "):
                progress(frac, label + " " + low[:70])
            elif low.startswith("Installing collected"):
                progress(frac, "Installing what was downloaded (this takes a few minutes)...")
            else:
                progress(frac, None)
        return on_line

    pip = [str(py), "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check"]
    if gpu:
        progress(0.1, "Downloading the graphics card version of the voice engine (about 2.5 GB)...")
        counter["n"] = 0
        rc, tail = run(pip + ["torch", "torchaudio", "torchvision", "--index-url", GPU_INDEX], on_line=pip_line_to(0.1, 0.55, "Voice engine:"),
                       cancelled=cancelled, env=env)
        if rc != 0:
            raise SetupError(explain_pip_failure(tail))
    progress(0.55 if gpu else 0.1, "Downloading the voice engine (about 1 GB; it continues where it stopped if interrupted)...")
    counter["n"] = 0
    lo, hi = (0.55, 0.9) if gpu else (0.1, 0.9)
    rc, tail = run(pip + HELPERS + [PACKAGE], on_line=pip_line_to(lo, hi, "Voice engine:"), cancelled=cancelled, env=env)
    if rc != 0:
        raise SetupError(explain_pip_failure(tail))

    runner = write_runner(base)
    progress(0.9, "Downloading the pitch model...")
    rm = rmvpe_path(base)
    if not rm.is_file():
        tmp = Path(tempfile.mkdtemp(prefix="toolbox_rvc_"))
        try:
            got = download(RMVPE_URL, tmp / "rmvpe.pt", progress=lambda d, t: progress(0.9 + 0.04 * (d / t if t else 0.5), "Downloading the pitch model..."),
                           cancelled=cancelled, max_bytes=MAX_RMVPE_BYTES)
            why = scan_checkpoint(got)
            if why:
                raise SetupError("The pitch model was refused: " + why + ".")
            shutil.move(str(got), str(rm))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    progress(0.94, "Preparing the engine (the first start downloads one more model)...")
    warm = [str(py), str(runner), "--warmup", "--device", "cpu", "--rmvpe", str(rm)]
    rc, tail = run(warm, cancelled=cancelled, env=env, cwd=str(base), timeout=1800)
    for deep in (False, True):
        if (rc == 0 and any("WARMUP-OK" in x for x in tail)) or not is_numpy_abi_problem("\n".join(tail)):
            break
        progress(0.95, "Fixing a numpy version mix-up inside the engine..." if not deep else "Reinstalling the engine's compiled parts...")
        counter["n"] = 0
        repair_numpy(py, env, run=run, cancelled=cancelled, deep=deep, on_line=pip_line_to(0.95, 0.97, "Repair:"))
        rc, tail = run(warm, cancelled=cancelled, env=env, cwd=str(base), timeout=1800)
    if rc != 0 or not any("WARMUP-OK" in x for x in tail):
        raise SetupError("The engine was installed but does not start: " + (next((x for x in reversed(tail) if x.strip()), "no message"))[:200])
    cuda = False
    if gpu:
        rc, tail = run([str(py), "-c", "import torch; print('CUDA', torch.cuda.is_available())"], cancelled=cancelled, env=env, timeout=300)
        cuda = rc == 0 and any(x.strip() == "CUDA True" for x in tail)
    marker_path(base).write_text(json.dumps({"installed": time.time(), "gpu_build": bool(gpu), "cuda_works": cuda}), encoding="utf-8")
    progress(1.0, "Done." + ("" if not gpu or cuda else " The graphics card was not found, so the processor will be used."))
    return {"gpu_build": bool(gpu), "cuda_works": cuda}


def remove_engine(base=None):
    """Delete the engine (Python, its packages, what it downloaded). The voices stay."""
    base = Path(base) if base else base_dir()
    for name in ("python", "hf"):
        shutil.rmtree(base / name, ignore_errors=True)
    for name in ("engine.json", "rvc_run.py", "rmvpe.pt"):
        try:
            (base / name).unlink()
        except OSError:
            pass


# ================================================================ voices
OnlineVoice = namedtuple("OnlineVoice", "repo file name size author index")
SKIP_FILE = re.compile(r"(^|/)([GD]_\d+\.pth|rmvpe|hubert|contentvec|pretrained|f0[GD]|vocoder)", re.I)


def _safe_name(text, fallback="voice"):
    text = re.sub(r"[^\w.\- ]+", "_", str(text)).strip(" ._")
    return text[:80] or fallback


def _voices_of_repo(repo, info):
    out = []
    sibs = [s for s in info.get("siblings") or [] if isinstance(s, dict) and s.get("rfilename")]
    indexes = {os.path.dirname(s["rfilename"]): s["rfilename"] for s in sibs if s["rfilename"].lower().endswith(".index")}
    for s in sibs:
        name, size = s["rfilename"], int(s.get("size") or 0)
        low = name.lower()
        if SKIP_FILE.search(name):
            continue
        if low.endswith(".zip") and MIN_VOICE <= size <= MAX_VOICE_ZIP:
            out.append(OnlineVoice(repo, name, Path(name).stem, size, repo.split("/")[0], ""))
        elif low.endswith(".pth") and MIN_VOICE <= size <= MAX_VOICE_PTH:
            out.append(OnlineVoice(repo, name, Path(name).stem, size, repo.split("/")[0], indexes.get(os.path.dirname(name), "")))
    return out[:25]


def search_voices(query, repos=12, limit=120, get_json=fetch_json):
    """Voices on Hugging Face matching some words: [OnlineVoice]. Each voice is a .zip or .pth file of a public model page."""
    q = " ".join(str(query or "").split())[:60]
    url = f"{HF}/api/models?" + urllib.parse.urlencode({"search": (q + " rvc").strip(), "limit": repos, "sort": "downloads", "direction": -1})
    found = get_json(url)
    if not isinstance(found, list):
        raise SetupError("The voice library sent something unexpected.")
    ids = [str(m.get("id") or m.get("modelId") or "") for m in found if isinstance(m, dict)]
    ids = [i for i in ids if re.fullmatch(r"[\w.\-]+/[\w.\-]+", i)]

    def one(repo):
        try:
            return _voices_of_repo(repo, get_json(f"{HF}/api/models/{repo}?blobs=true"))
        except SetupError:
            return []
    with ThreadPoolExecutor(max_workers=6) as pool:
        lists = list(pool.map(one, ids))
    out = [v for lst in lists for v in lst]
    return out[:limit]


def _url(repo, file):
    return f"{HF}/{repo}/resolve/main/{urllib.parse.quote(file)}"


def download_voice(voice, dest_root=None, progress=None, cancelled=None, download=download_file):
    """Download one voice into the voices folder (a .zip is unpacked: only its .pth and .index files are kept).
    Returns the list of .pth files that were added. Every .pth is checked (scan_checkpoint) and a refused one is deleted."""
    root = Path(dest_root) if dest_root else voices_dir()
    folder = root / _safe_name(voice.repo.replace("/", "_")) / _safe_name(Path(voice.file).stem)
    folder.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="toolbox_voice_"))
    added = []
    try:
        if voice.file.lower().endswith(".zip"):
            zpath = download(_url(voice.repo, voice.file), tmp / "v.zip", progress=progress, cancelled=cancelled, max_bytes=MAX_VOICE_ZIP)
            try:
                with zipfile.ZipFile(zpath) as z:
                    members = [i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith((".pth", ".index"))
                               and not SKIP_FILE.search(i.filename) and not os.path.basename(i.filename).startswith(".")]
                    if sum(i.file_size for i in members) > MAX_UNZIPPED:
                        raise SetupError("That voice is far bigger than a voice should be, so it was not unpacked.")
                    for i in members:
                        target = folder / _safe_name(os.path.basename(i.filename), "file")
                        with z.open(i) as src, open(target, "wb") as out:
                            shutil.copyfileobj(src, out)
                        if target.suffix.lower() == ".pth":
                            added.append(target)
            except zipfile.BadZipFile:
                raise SetupError("The voice file is damaged. Try another or again later.") from None
        else:
            got = download(_url(voice.repo, voice.file), tmp / "v.pth", progress=progress, cancelled=cancelled, max_bytes=MAX_VOICE_PTH)
            target = folder / _safe_name(os.path.basename(voice.file), "voice.pth")
            shutil.move(str(got), str(target))
            added.append(target)
            if voice.index:
                try:
                    idx = download(_url(voice.repo, voice.index), tmp / "v.index", cancelled=cancelled, max_bytes=MAX_VOICE_PTH)
                    shutil.move(str(idx), str(folder / _safe_name(os.path.basename(voice.index), "voice.index")))
                except SetupError:
                    pass                                            # a voice works without its index (a little less like the original)
        if not added:
            raise SetupError("There was no voice model (.pth) in that download.")
        refused = []
        for p in list(added):
            why = scan_checkpoint(p)
            if why:
                refused.append((p, why))
                added.remove(p)
                try:
                    p.unlink()
                except OSError:
                    pass
        if refused and not added:
            raise SetupError("This voice was refused and deleted: " + refused[0][1] + ". Voice files can hide programs; Toolbox only keeps plain ones.")
        return added
    except BaseException:
        if not added:
            shutil.rmtree(folder, ignore_errors=True)
            try:
                folder.parent.rmdir()                       # the repo's folder too, when nothing else is in it
            except OSError:
                pass
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
