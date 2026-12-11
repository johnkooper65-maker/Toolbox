"""Live (experimental) character voice: your microphone is cut into spoken phrases, every phrase is converted by a RVC worker that
keeps the voice loaded, and the converted phrase is played into the output as soon as it is ready.

It is not word-by-word: a phrase is sent when you pause (or after a few seconds of talking), so the delay is about the length of the
phrase plus the conversion time. With a graphics card that is short; on a processor it can be several seconds.

No tkinter in here. Three parts:
    PhraseCutter   follows the microphone sound and returns finished phrases (pure numpy)
    LiveSession    the worker program, the queues in and out, and the numbers (delay, phrases, skipped)
    LIVE_RUNNER    the script of the worker (written to the engine's folder by rvc_setup.write_live_runner)
"""
import collections
import struct
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

from toolbox_app import character_engine as ce

RATE = ce.RATE
WINDOW = RATE // 50                       # 20 ms
MAX_LOG_SECONDS = 180                     # what a live session keeps for "Save as MP3" / "Add to soundboard"
ERROR_MARK = 0xFFFFFFFF


# ================================================================ cutting the microphone into phrases
class PhraseCutter:
    """feed((n, 2) int16 frames at 48 kHz) -> [phrase, ...]; a phrase is an (m, 2) int16 array holding one spoken piece."""

    def __init__(self, hang=0.45, pre=0.25, min_speech=0.30, max_len=7.0, start_windows=3, min_level=250.0, factor=3.5):
        self.hang_w = max(1, int(round(hang / 0.02)))
        self.pre_w = max(0, int(round(pre / 0.02)))
        self.min_w = max(1, int(round(min_speech / 0.02)))
        self.max_w = max(self.min_w + 1, int(round(max_len / 0.02)))
        self.start_w = max(1, start_windows)
        self.min_level, self.factor = float(min_level), float(factor)
        self.floor = 60.0                           # the level of the room when nobody speaks
        self.reset()

    def reset(self):
        self._rest = np.zeros((0, 2), dtype=np.int16)
        self._pre = collections.deque(maxlen=self.pre_w or 1)
        self._loud = 0
        self._cur = None                            # list of windows while a phrase is going on
        self._speech_w = 0
        self._quiet = 0
        self._cand = []                             # the loud windows seen before a phrase has really started

    @property
    def threshold(self):
        return max(self.min_level, self.floor * self.factor)

    def feed(self, frames):
        arr = np.asarray(frames, dtype=np.int16)
        if arr.ndim != 2 or not len(arr):
            return []
        data = np.concatenate([self._rest, arr]) if len(self._rest) else arr
        n = (len(data) // WINDOW) * WINDOW
        self._rest = data[n:]
        out = []
        for i in range(0, n, WINDOW):
            w = data[i:i + WINDOW]
            done = self._window(w)
            if done is not None:
                out.append(done)
        return out

    def _level(self, w):
        return float(np.sqrt(np.mean(w.astype(np.float32) ** 2)))

    def _window(self, w):
        lvl = self._level(w)
        loud = lvl > self.threshold
        if self._cur is None:                       # waiting for somebody to speak
            if loud:
                self._cand.append(w)
                if len(self._cand) >= self.start_w:
                    self._cur = list(self._pre) + self._cand
                    self._speech_w = len(self._cand)
                    self._quiet = 0
                    self._cand, self._pre = [], collections.deque(maxlen=self.pre_w or 1)
                return None
            self.floor = 0.97 * self.floor + 0.03 * max(lvl, 20.0)        # learn the room's noise from the quiet windows
            self.floor = min(self.floor, 2000.0)
            if self._cand:                                                  # a click, not speech: it is just background now
                for c in self._cand:
                    self._pre.append(c)
                self._cand = []
            if self.pre_w:
                self._pre.append(w)
            return None
        self._cur.append(w)
        if loud:
            self._speech_w += 1
            self._quiet = 0
        else:
            self._quiet += 1
        if self._quiet >= self.hang_w or len(self._cur) >= self.max_w:
            return self._finish()
        return None

    def _finish(self):
        cur, speech = self._cur, self._speech_w
        trim = max(0, self._quiet - 8)               # keep about 160 ms of the quiet after the last word
        if trim:
            cur = cur[:len(cur) - trim]
        self._cur, self._speech_w, self._quiet = None, 0, 0
        self._pre = collections.deque(maxlen=self.pre_w or 1)
        if speech < self.min_w:
            return None
        return np.concatenate(cur)

    def flush(self):
        """The microphone was switched off while somebody spoke: the phrase so far (or None)."""
        if self._cur is None:
            return None
        return self._finish()


# ================================================================ the worker
LIVE_RUNNER = '''# Written by Toolbox. A RVC worker that keeps the voice loaded and converts one phrase after another.
# Reads:  4 bytes (big endian length) + a wav file;  length 0 = stop.   Writes: the same, first the word READY.
import argparse
import io
import os
import struct
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="")
ap.add_argument("--index", default="")
ap.add_argument("--device", default="cpu")
ap.add_argument("--pitch", type=int, default=0)
ap.add_argument("--rmvpe", default="")
a = ap.parse_args()

out = os.fdopen(os.dup(1), "wb")          # the real output; whatever the libraries print goes to stderr instead
os.dup2(2, 1)
inp = sys.stdin.buffer


def send(data):
    out.write(struct.pack(">I", len(data)))
    out.write(data)
    out.flush()


def fail(text):
    out.write(struct.pack(">I", 0xFFFFFFFF))
    send(text.encode("utf-8", "replace")[:500])


try:
    import numpy as np
    import soundfile as sf
    from infer_rvc_python import BaseLoader
    rm = a.rmvpe if a.rmvpe and os.path.isfile(a.rmvpe) else None
    conv = BaseLoader(only_cpu=(a.device != "cuda"), hubert_path=None, rmvpe_path=rm, preload_models=True)
    conv.apply_conf(tag="voice", file_model=a.model, pitch_algo="rmvpe", pitch_lvl=a.pitch, file_index=a.index or "",
                    index_influence=0.66, respiration_median_filtering=3, envelope_ratio=0.25, consonant_breath_protection=0.33)
except Exception as e:
    fail("The voice could not be loaded: %s" % e)
    sys.exit(1)
send(b"READY")


def read_exact(n):
    buf = b""
    while len(buf) < n:
        chunk = inp.read(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


while True:
    head = read_exact(4)
    if head is None:
        break
    (n,) = struct.unpack(">I", head)
    if n == 0:
        break
    data = read_exact(n)
    if data is None:
        break
    try:
        audio, rate = sf.read(io.BytesIO(data), dtype="int16")
        res, res_rate = conv.generate_from_cache(audio_data=(audio, rate), tag="voice")
        buf = io.BytesIO()
        sf.write(buf, np.asarray(res), res_rate, format="WAV", subtype="PCM_16")
        send(buf.getvalue())
    except Exception as e:
        fail("This phrase could not be converted: %s" % e)
'''


def live_runner_path(base=None):
    from toolbox_app import rvc_setup
    return (Path(base) if base else rvc_setup.base_dir()) / "rvc_live.py"


def write_live_runner(base=None):
    path = live_runner_path(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == LIVE_RUNNER:
            return path
    except OSError:
        pass
    path.write_text(LIVE_RUNNER, encoding="utf-8")
    return path


def live_command(provider, voice_id, runner=None):
    """The command that starts the worker for one RVC voice (after the same checks as a normal conversion)."""
    from toolbox_app import rvc_setup
    if not Path(voice_id).is_file():
        raise ce.CharError("That voice model file is gone. Search the models again.")
    why = rvc_setup.scan_checkpoint(voice_id)
    if why:
        raise ce.CharError(f"This voice was not used: {why}. Voice files can hide programs, so Toolbox only loads plain ones.")
    problem = provider.check_install()
    if problem:
        raise ce.CharError(problem)
    runner = runner or write_live_runner()
    cmd = [provider.python, str(runner), "--model", str(voice_id), "--device", provider.device(), "--rmvpe", str(rvc_setup.rmvpe_path())]
    idx = provider.index_for(voice_id)
    if idx:
        cmd += ["--index", str(idx)]
    return cmd


class LiveSession:
    """One running worker. `on_frames(frames, seconds_of_delay)` is called (on a helper thread) for every converted phrase;
    `on_problem(text)` when the worker fails. Use .send_phrase(frames) for every phrase from the PhraseCutter."""
    MAX_WAITING = 3                      # phrases waiting for the worker: older ones are dropped so the delay does not grow

    def __init__(self, command, on_frames, on_problem=None, env=None, cwd=None, popen=None):
        self.command, self.env, self.cwd = list(command), env, cwd
        self.on_frames, self.on_problem = on_frames, on_problem or (lambda text: None)
        self.popen = popen or subprocess.Popen
        self.proc = None
        self.ready = threading.Event()
        self.closed = threading.Event()
        self.phrases = self.converted = self.skipped = 0
        self.last_delay = 0.0
        self.stderr_tail = collections.deque(maxlen=12)
        self._q = collections.deque()
        self._cv = threading.Condition()
        self._sent = collections.deque()             # when each phrase in the worker was handed over
        self._threads = []

    # ---- life
    def start(self):
        try:
            self.proc = self.popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   creationflags=ce.NO_WINDOW, env=self.env, cwd=self.cwd)
        except OSError as e:
            raise ce.CharError(f"The voice worker could not be started ({e}).") from None
        for target in (self._read_out, self._read_err, self._write_in):
            t = threading.Thread(target=target, daemon=True)
            t.start()
            self._threads.append(t)
        return self

    def wait_ready(self, timeout=180.0):
        end = time.time() + timeout
        while time.time() < end:
            if self.ready.wait(0.2):
                return True
            if self.closed.is_set():
                return False
        return False

    def stop(self):
        self.closed.set()
        with self._cv:
            self._q.clear()
            self._cv.notify_all()
        p = self.proc
        if p is not None:
            try:
                p.stdin.write(struct.pack(">I", 0))
                p.stdin.flush()
            except Exception:                                    # noqa: BLE001
                pass
            try:
                p.stdin.close()
            except Exception:                                    # noqa: BLE001
                pass
            try:
                p.wait(timeout=3)
            except Exception:                                    # noqa: BLE001
                try:
                    p.kill()
                except Exception:                                # noqa: BLE001
                    pass

    # ---- phrases in
    def send_phrase(self, frames):
        """Queue one phrase; True when it is waiting, False when the worker is not up or the queue was full (the oldest was dropped)."""
        if self.closed.is_set():
            return False
        try:
            wav = ce.frames_to_wav16k(frames)
        except ce.CharError:
            return False
        dropped = False
        with self._cv:
            self._q.append((wav, time.time()))
            while len(self._q) > self.MAX_WAITING:
                self._q.popleft()
                self.skipped += 1
                dropped = True
            self.phrases += 1
            self._cv.notify()
        return not dropped

    def _write_in(self):
        p = self.proc
        while not self.closed.is_set():
            with self._cv:
                while not self._q and not self.closed.is_set():
                    self._cv.wait(0.5)
                if self.closed.is_set():
                    return
                if not self.ready.is_set():                       # the voice is still loading: phrases wait their turn
                    self._cv.wait(0.2)
                    continue
                wav, when = self._q.popleft()
                self._sent.append(when)
            try:
                p.stdin.write(struct.pack(">I", len(wav)) + wav)
                p.stdin.flush()
            except Exception:                                    # noqa: BLE001
                self._died("The voice worker stopped.")
                return

    # ---- results out
    def _read_exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.proc.stdout.read(n - len(buf))
            if not chunk:
                return None
            buf += chunk
        return buf

    def _read_out(self):
        try:
            while not self.closed.is_set():
                head = self._read_exact(4)
                if head is None:
                    break
                (n,) = struct.unpack(">I", head)
                is_err = n == ERROR_MARK
                if is_err:
                    head = self._read_exact(4)
                    if head is None:
                        break
                    (n,) = struct.unpack(">I", head)
                body = self._read_exact(n) if n else b""
                if body is None:
                    break
                if is_err:
                    self.on_problem(body.decode("utf-8", "replace"))
                    if self._sent:
                        self._sent.popleft()
                    continue
                if not self.ready.is_set():
                    if body == b"READY":
                        self.ready.set()
                    continue
                when = self._sent.popleft() if self._sent else time.time()
                self.last_delay = max(0.0, time.time() - when)
                try:
                    frames = ce.decode_reply(body, "audio")
                except ce.CharError:
                    continue
                self.converted += 1
                self.on_frames(frames, self.last_delay)
        finally:
            if not self.closed.is_set():
                self._died("The voice worker stopped" + ((": " + self.stderr_tail[-1][:160]) if self.stderr_tail else "."))

    def _read_err(self):
        try:
            for line in iter(self.proc.stderr.readline, b""):
                text = line.decode("utf-8", "replace").strip()
                if text:
                    self.stderr_tail.append(text)
        except Exception:                                        # noqa: BLE001
            pass

    def _died(self, text):
        if self.closed.is_set():
            return
        self.closed.set()
        with self._cv:
            self._cv.notify_all()
        self.on_problem(text)


# ================================================================ playing the results one after another
class PhraseQueue:
    """Converted phrases wait here and are played one after the other (never on top of each other)."""
    MAX_WAITING = 3

    def __init__(self):
        self._q = collections.deque()
        self.dropped = 0
        self.played = 0

    def add(self, frames):
        self._q.append(frames)
        while len(self._q) > self.MAX_WAITING:
            self._q.popleft()
            self.dropped += 1

    def next(self):
        if not self._q:
            return None
        self.played += 1
        return self._q.popleft()

    def clear(self):
        self._q.clear()

    def __len__(self):
        return len(self._q)


class SessionLog:
    """Everything the live session said, for "Save as MP3" and "Add to soundboard" (short gaps between phrases, at most 3 minutes)."""

    def __init__(self, limit_seconds=MAX_LOG_SECONDS):
        self.limit = int(limit_seconds * RATE)
        self.parts, self.length = [], 0
        self.gap = np.zeros((RATE // 4, 2), dtype=np.int16)

    def add(self, frames):
        if self.length >= self.limit:
            return
        part = frames[: self.limit - self.length]
        self.parts += [part, self.gap]
        self.length += len(part) + len(self.gap)

    def frames(self):
        if not self.parts:
            return None
        return np.concatenate(self.parts[:-1]) if len(self.parts) > 1 else self.parts[0]
