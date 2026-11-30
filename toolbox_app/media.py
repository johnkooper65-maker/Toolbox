"""Video / GIF helpers built on ffmpeg: turning a video or GIF into an animated background or icon,
and playing a video as the (looping, silent) menu background."""
import subprocess
import sys
import threading
import time
from pathlib import Path

from toolbox_app.core import find_ffmpeg

VIDEO_EXT = {".mp4", ".m4v", ".mov", ".webm", ".mkv"}
ANIMATED_EXT = VIDEO_EXT | {".gif"}
NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0   # don't flash a console window
BACKGROUND_MAX_SECONDS = 60        # longer videos are cut to this
BACKGROUND_MAX_WIDTH = 1280
PLAY_FPS = 20


def is_animated_file(path):
    return Path(str(path)).suffix.lower() in ANIMATED_EXT


def _need_ffmpeg():
    ff = find_ffmpeg()
    if not ff:
        raise RuntimeError("Videos and GIF backgrounds need ffmpeg. Run build.bat (or "
                           "'py -m pip install imageio-ffmpeg') and start the Toolbox again.")
    return ff


def _last_error_line(stderr):
    lines = [ln.strip() for ln in (stderr or "").splitlines() if ln.strip()]
    return lines[-1] if lines else "ffmpeg failed"


def make_background_video(src, dest):
    """Re-encode a video or GIF as a small silent MP4 (audio removed, capped length/size)."""
    ff = _need_ffmpeg()
    vf = f"fps=24,scale='trunc(min({BACKGROUND_MAX_WIDTH},iw)/2)*2':-2"
    cmd = [ff, "-y", "-v", "error", "-t", str(BACKGROUND_MAX_SECONDS), "-i", str(src), "-an",
           "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(dest)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=900,
                           creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Converting the video took too long.") from None
    if r.returncode != 0 or not Path(dest).exists():
        raise RuntimeError("Couldn't read that video: " + _last_error_line(r.stderr))
    return str(dest)


def video_to_icon_frames(src, size=128, fps=12, seconds=6):
    """The first few seconds of a video, center-cropped square. Returns (PIL frames, delays_ms)."""
    from PIL import Image
    ff = _need_ffmpeg()
    vf = f"fps={fps},crop=min(iw\\,ih):min(iw\\,ih),scale={size}:{size}:flags=lanczos"
    cmd = [ff, "-v", "error", "-t", str(seconds), "-i", str(src), "-an", "-vf", vf,
           "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=300, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Reading the video took too long.") from None
    n = size * size * 3
    count = len(r.stdout) // n
    if count == 0:
        raise RuntimeError("Couldn't read that video: " + _last_error_line(r.stderr.decode("utf-8", "replace")))
    frames = [Image.frombytes("RGB", (size, size), r.stdout[i * n:(i + 1) * n]).convert("RGBA")
              for i in range(count)]
    return frames, [round(1000 / fps)] * count


class VideoPlayer:
    """Plays a video in a loop through an ffmpeg process, scaled/cropped to cover w x h.
    A background thread paces the frames; the UI asks for the newest one with take()."""

    def __init__(self):
        self.proc = None
        self.path = None
        self.size = None
        self.failed = False
        self._lock = threading.Lock()
        self._gen = 0
        self._frame = None
        self._seq = 0
        self._taken = 0

    @property
    def active(self):
        return self.proc is not None

    def start(self, path, w, h):
        self.stop()
        self.path, self.size, self.failed = str(path), (w, h), False
        ff = find_ffmpeg()
        if not ff:
            self.failed = True
            return
        vf = (f"fps={PLAY_FPS},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}")
        cmd = [ff, "-v", "error", "-stream_loop", "-1", "-i", self.path, "-an", "-vf", vf,
               "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
        try:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except OSError:
            self.proc = None
            self.failed = True
            return
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._frame, self._seq, self._taken = None, 0, 0
        threading.Thread(target=self._read, args=(self.proc, w, h, gen), daemon=True).start()

    def _read(self, proc, w, h, gen):
        n = w * h * 3
        step = 1.0 / PLAY_FPS
        due = time.perf_counter()
        got = 0
        while True:
            try:
                data = proc.stdout.read(n)
            except (OSError, ValueError):
                break
            if len(data) < n:
                break
            with self._lock:
                if gen != self._gen:
                    return
                self._frame = (w, h, data)
                self._seq += 1
            got += 1
            due += step
            wait = due - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
            else:
                due = time.perf_counter()
        with self._lock:
            if gen == self._gen and got == 0:
                self.failed = True

    def take(self):
        """The newest frame as (w, h, rgb bytes) if there is one we haven't shown yet, else None."""
        with self._lock:
            if self._frame is None or self._seq == self._taken:
                return None
            self._taken = self._seq
            return self._frame

    def stop(self):
        with self._lock:
            self._gen += 1
            self._frame = None
        proc, self.proc = self.proc, None
        if proc is not None:
            try:
                proc.kill()
            except OSError:
                pass
            try:
                proc.wait(timeout=2)
            except Exception:                      # noqa: BLE001
                pass
            try:
                proc.stdout.close()
            except Exception:                      # noqa: BLE001
                pass
