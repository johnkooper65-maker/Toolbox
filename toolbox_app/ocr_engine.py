"""Reads the text in a picture: the Windows built-in reader (no download needed) or Tesseract when that is installed."""
import os
import shutil
import subprocess
import sys
import tempfile

NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
MAX_SIDE = 8000                                   # Windows' reader refuses pictures larger than this
TIMEOUT = 120


class OcrError(Exception):
    pass


_WINDOWS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    $null = $task.Wait(-1)
    $task.Result
}
$file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:TOOLBOX_OCR_IMAGE)) ([Windows.Storage.StorageFile])
$stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Wait-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { throw 'NOLANG' }
$result = Wait-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
($result.Lines | ForEach-Object { $_.Text }) -join "`n"
"""


def _windows():
    return sys.platform.startswith("win")


def tesseract_path():
    return shutil.which("tesseract")


def engines():
    """The readers that can work on this PC, best first: ["windows", "tesseract"]."""
    found = []
    if _windows():
        found.append("windows")
    if tesseract_path():
        found.append("tesseract")
    return found


def missing_message():
    if _windows():
        return "Windows' built-in text reader could not start. Install a language pack in Windows Settings > Time & language."
    return "No text reader is installed. Install Tesseract (it has a free installer) and try again."


def _prepare(im):
    from PIL import Image
    im = im.convert("RGB")
    if max(im.size) > MAX_SIDE:
        s = MAX_SIDE / max(im.size)
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    if max(im.size) < 40 or min(im.size) < 8:
        raise OcrError("That picture is too small to hold readable text.")
    return im


def _run_windows(path):
    env = dict(os.environ, TOOLBOX_OCR_IMAGE=path)
    cmd = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _WINDOWS_SCRIPT]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT, env=env, creationflags=NO_WINDOW,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise OcrError("Windows' text reader did not answer.") from e
    if out.returncode != 0:
        if b"NOLANG" in out.stderr:
            raise OcrError("Windows has no text-reading language installed. Add one in Settings > Time & language > Language.")
        raise OcrError("Windows' text reader failed.")
    return out.stdout.decode("utf-8", "replace")


def _run_tesseract(path, lang):
    cmd = [tesseract_path(), path, "stdout"]
    if lang:
        cmd += ["-l", lang]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise OcrError("Tesseract did not answer.") from e
    if out.returncode != 0:
        raise OcrError("Tesseract could not read this picture" + (f" (language '{lang}' missing?)." if lang else "."))
    return out.stdout.decode("utf-8", "replace")


def clean(text):
    lines = [ln.rstrip() for ln in (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\x0c", "\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    out, blank = [], 0
    for ln in lines:                                # at most one empty line in a row
        blank = blank + 1 if not ln.strip() else 0
        if blank <= 1:
            out.append(ln)
    return "\n".join(out)


def recognize(im, lang="", engine=None):
    """The text in a PIL picture. lang is a Tesseract language code ('eng', 'deu' ...) and ignored by Windows' reader."""
    avail = engines()
    if engine:
        avail = [e for e in avail if e == engine]
    if not avail:
        raise OcrError(missing_message())
    im = _prepare(im)
    fd, path = tempfile.mkstemp(suffix=".png", prefix="toolbox_ocr_")
    os.close(fd)
    try:
        im.save(path)
        last = None
        for e in avail:
            try:
                return clean(_run_windows(path) if e == "windows" else _run_tesseract(path, lang))
            except OcrError as exc:
                last = exc
        raise last
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def pdf_page_text(doc, index, lang="", engine=None, scale=2.5):
    """Text of one PDF page: the page's own text when it has some, otherwise it is read from a picture of the page."""
    try:
        own = doc.doc[index].get_text("text").strip()
    except Exception:                                                  # noqa: BLE001
        own = ""
    if len(own) >= 20:
        return clean(own), False
    return recognize(doc.render(index, scale), lang, engine), True
