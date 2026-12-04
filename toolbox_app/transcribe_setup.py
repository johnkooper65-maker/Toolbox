"""Get the speech engine from inside Toolbox: a private Python 3.11 with `faster-whisper` (a fast local Whisper), and the speech
model, which is downloaded the first time it is used. Same idea as the voice engine in rvc_setup.py, and it shares its helpers.

Everything lives in the Toolbox data folder (transcriber/), so "Clear user data" removes it and nothing else on the PC is touched:
    transcriber/python/     Python 3.11 from the NuGet package "python"
    transcriber/models/     the Whisper models that were downloaded
    transcriber/run.py      the little program that does one transcription (transcribe_engine.RUNNER)
"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from toolbox_app import core, rvc_setup
from toolbox_app.rvc_setup import SetupError

PACKAGES = ["faster-whisper"]
BASE_OVERRIDE = None                    # the tests point this at a temporary folder
PY_REL = rvc_setup.PY_REL


def base_dir():
    return Path(BASE_OVERRIDE) if BASE_OVERRIDE else Path(core.DATA_DIR) / "transcriber"


def python_path(base=None):
    return (Path(base) if base else base_dir()) / "python" / PY_REL


def runner_path(base=None):
    return (Path(base) if base else base_dir()) / "run.py"


def models_dir(base=None):
    return (Path(base) if base else base_dir()) / "models"


def marker_path(base=None):
    return (Path(base) if base else base_dir()) / "engine.json"


def is_installed(base=None):
    return marker_path(base).is_file() and python_path(base).is_file()


def child_env(base=None):
    root = Path(base) if base else base_dir()
    env = rvc_setup.child_env(root)
    env["HF_HOME"] = str(root / "hf")
    return env


def write_runner(base=None):
    from toolbox_app.transcribe_engine import RUNNER
    path = runner_path(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == RUNNER:
            return path
    except OSError:
        pass
    path.write_text(RUNNER, encoding="utf-8")
    return path


def model_present(model, base=None):
    """Is this Whisper model already downloaded?"""
    root = models_dir(base) / f"models--Systran--faster-whisper-{model}" / "snapshots"
    try:
        return any((snap / "model.bin").is_file() for snap in root.iterdir())
    except OSError:
        return False


def present_models(base=None):
    from toolbox_app.transcribe_engine import MODELS
    return [m for m, _label, _size in MODELS if model_present(m, base)]


def folder_size(base=None):
    return rvc_setup.folder_size(base if base else base_dir())


def install_engine(progress, cancelled=None, base=None, download=rvc_setup.download_file, run=rvc_setup.run_program, machine_ok=None):
    """Install (or finish installing) the speech engine. progress(fraction 0..1 or None, text). Raises SetupError."""
    base = Path(base) if base else base_dir()
    cancelled = cancelled or (lambda: False)
    if machine_ok is None:
        machine_ok = (os.name != "nt") or sys.maxsize > 2 ** 32
    if not machine_ok:
        raise SetupError("The speech engine needs a 64-bit Windows.")
    base.mkdir(parents=True, exist_ok=True)
    py = python_path(base)
    env = child_env(base)
    if not py.is_file():
        progress(0.0, "Downloading Python 3.11 (about 17 MB)...")
        tmp = Path(tempfile.mkdtemp(prefix="toolbox_tr_"))
        try:
            pkg = download(rvc_setup.NUGET_PYTHON, tmp / "python.nupkg",
                           progress=lambda d, t: progress(0.1 * (d / t if t else 0.5), "Downloading Python 3.11..."),
                           cancelled=cancelled, max_bytes=rvc_setup.MAX_PYTHON_BYTES)
            progress(0.11, "Unpacking Python...")
            if (base / "python").exists():
                shutil.rmtree(base / "python", ignore_errors=True)
            rvc_setup.extract_python(pkg, base / "python")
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

    def on_line(line):
        counter["n"] += 1
        frac = 0.12 + 0.78 * (1 - 0.97 ** counter["n"])
        low = line.strip()
        if low.startswith(("Downloading ", "Collecting ")):
            progress(frac, "Speech engine: " + low.split(" ", 1)[1][:70])
        elif low.startswith("Installing collected"):
            progress(frac, "Installing what was downloaded (a minute or two)...")
        else:
            progress(frac, None)
    progress(0.12, "Downloading the speech engine (about 200 MB)...")
    rc, tail = run([str(py), "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check"] + PACKAGES,
                   on_line=on_line, cancelled=cancelled, env=env, timeout=3600)
    if rc != 0:
        raise SetupError(rvc_setup.explain_pip_failure(tail).replace("about 3 GB", "about 1 GB"))
    runner = write_runner(base)
    progress(0.92, "Checking that the engine starts...")
    rc, tail = run([str(py), str(runner), "--selftest"], cancelled=cancelled, env=env, cwd=str(base), timeout=600)
    if rc != 0 or not any("SELFTEST-OK" in x for x in tail):
        raise SetupError("The engine was installed but does not start: " + (next((x for x in reversed(tail) if x.strip()), "no message"))[:200])
    marker_path(base).write_text(json.dumps({"installed": time.time()}), encoding="utf-8")
    progress(1.0, "Done.")
    return {}


def prepare_model(model, progress, cancelled=None, base=None, run=rvc_setup.run_program):
    """Download a Whisper model now (so the first transcription doesn't have to). progress(text)."""
    base = Path(base) if base else base_dir()
    if not is_installed(base):
        raise SetupError("The speech engine is not installed yet.")
    if model_present(model, base):
        return True
    runner = write_runner(base)
    models_dir(base).mkdir(parents=True, exist_ok=True)
    rc, tail = run([str(python_path(base)), str(runner), "--prepare", "--model", model, "--models", str(models_dir(base))],
                   on_line=lambda line: progress(line[:90]) if line.startswith("STATUS") or "%" in line else None,
                   cancelled=cancelled, env=child_env(base), cwd=str(base), timeout=3600)
    if rc != 0 or not any("MODEL-OK" in x for x in tail):
        from toolbox_app.transcribe_engine import explain_error
        raise SetupError(explain_error(next((x for x in reversed(tail) if x.startswith("ERROR")), "\n".join(tail[-2:]))[6:]))
    return True


def remove_engine(base=None, keep_models=False):
    base = Path(base) if base else base_dir()
    for name in ("python", "hf") + (() if keep_models else ("models",)):
        shutil.rmtree(base / name, ignore_errors=True)
    for name in ("engine.json", "run.py"):
        try:
            (base / name).unlink()
        except OSError:
            pass
