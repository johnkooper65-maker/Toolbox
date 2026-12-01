"""Audio splitter engine: take what one sound output plays and play it on a second output as well.

Windows can "listen" to an output (WASAPI loopback: whatever goes to the speakers can be recorded) - that is the source.
The recorded sound is converted (channels, sample rate, volume) and written to the second output.  The library that
does the talking to Windows is PyAudioWPatch; it is only touched in `PawBackend`, everything else works on any
object with the same few methods (so it can be tested without sound hardware)."""
import queue
import threading

import numpy as np

BUFFER_CHOICES = {"Low delay": 60, "Balanced": 140, "Smooth": 300}      # label -> milliseconds of sound kept ready
DEFAULT_BUFFER = "Balanced"
VOLUME_RANGE = (0, 150)                                                  # percent
FRAMES_PER_CHUNK = 480                                                   # about 10 ms at 48 kHz


class AudioError(Exception):
    """Something the person can understand (shown as it is)."""


class Device:
    """One sound output (or its loopback twin).  `key` is its name, which stays the same between runs."""

    def __init__(self, index, name, channels, rate, loopback=False):
        self.index, self.name, self.channels, self.rate, self.loopback = index, name, int(channels), int(rate), loopback

    @property
    def key(self):
        return self.name

    def __repr__(self):
        return f"Device({self.index}, {self.name!r}, {self.channels}ch, {self.rate} Hz{', loopback' if self.loopback else ''})"


# --------------------------------------------------------------------------------------------- converting sound
def remap_channels(x, out_ch):
    """`x` is float32 (frames, in_channels); returns (frames, out_ch): mono is copied to every channel, stereo goes to
    the first two channels of a bigger layout, more channels than wanted are dropped (or mixed down to mono)."""
    in_ch = x.shape[1]
    if in_ch == out_ch:
        return x
    if out_ch == 1:
        return x.mean(axis=1, keepdims=True)
    if in_ch == 1:
        return np.repeat(x, out_ch, axis=1)
    out = np.zeros((x.shape[0], out_ch), dtype=np.float32)
    n = min(in_ch, out_ch)
    out[:, :n] = x[:, :n]
    return out


class Resampler:
    """Linear sample-rate conversion that carries its position over from one chunk to the next (no clicks at the joins)."""

    def __init__(self, in_rate, out_rate):
        self.step = in_rate / float(out_rate)
        self.pos = 0.0
        self.prev = None

    def process(self, x):
        data = x if self.prev is None else np.vstack([self.prev, x])
        last = len(data) - 1
        if len(x) == 0 or self.pos > last:
            return np.zeros((0, x.shape[1]), dtype=np.float32)
        n = int((last - self.pos) // self.step) + 1
        p = self.pos + self.step * np.arange(n)
        i0 = np.minimum(p.astype(np.int64), last)
        i1 = np.minimum(i0 + 1, last)
        frac = (p - i0).astype(np.float32)[:, None]
        out = data[i0] * (1 - frac) + data[i1] * frac
        self.pos = self.pos + n * self.step - last
        self.prev = data[-1:].copy()
        return out.astype(np.float32)


class Converter:
    """int16 bytes from the source -> int16 bytes for the destination (channels, rate, volume)."""

    def __init__(self, in_ch, in_rate, out_ch, out_rate, gain=1.0):
        self.in_ch, self.out_ch, self.gain = in_ch, out_ch, gain
        self.resampler = Resampler(in_rate, out_rate) if int(in_rate) != int(out_rate) else None

    def peak_of(self, data):
        """Loudness of a chunk, 0..1."""
        if not data:
            return 0.0
        return float(np.max(np.abs(np.frombuffer(data, dtype=np.int16).astype(np.int32)))) / 32768.0

    def convert(self, data):
        usable = len(data) - len(data) % (2 * self.in_ch)
        if usable <= 0:
            return b""
        x = np.frombuffer(data[:usable], dtype=np.int16).reshape(-1, self.in_ch).astype(np.float32)
        x = remap_channels(x, self.out_ch)
        if self.resampler is not None:
            x = self.resampler.process(x)
        if self.gain != 1.0:
            x = x * self.gain
        return np.clip(np.rint(x), -32768, 32767).astype(np.int16).tobytes()


# --------------------------------------------------------------------------------------------- the router
class Router:
    """Copies the sound of `source` to `dest` until stop() is called.  `backend` provides:
         loopback_of(device) -> Device | None      the recordable twin of an output
         open_capture(device, on_data, frames)     calls on_data(bytes) with int16 sound; returns a handle with close()
         open_playback(device, frames)             returns a handle with write(bytes) and close()
    """

    def __init__(self, backend, source, dest, volume=1.0, buffer_ms=140):
        self.backend, self.source, self.dest = backend, source, dest
        self.volume = max(0.0, float(volume))
        self.buffer_ms = buffer_ms
        self.error = ""
        self.peak = 0.0
        self.dropped = 0
        self.running = False
        self._stop = threading.Event()
        self._q = queue.Queue()
        self._cap = self._out = None
        self._thread = None
        self._conv = None

    def set_volume(self, volume):
        self.volume = max(0.0, float(volume))
        if self._conv is not None:
            self._conv.gain = self.volume

    def start(self):
        if self.source.key == self.dest.key:
            raise AudioError("Pick two different outputs - copying an output onto itself would only make an echo.")
        loop = self.source if self.source.loopback else self.backend.loopback_of(self.source)
        if loop is None:
            raise AudioError(f"Windows can't record what \"{self.source.name}\" plays (it has no loopback).")
        self._conv = Converter(loop.channels, loop.rate, self.dest.channels, self.dest.rate, self.volume)
        # keep about buffer_ms of sound: more than that waiting means we are falling behind, so the oldest is dropped
        self._max_chunks = max(2, int(self.buffer_ms / 10))
        try:
            self._out = self.backend.open_playback(self.dest, FRAMES_PER_CHUNK)
        except Exception as e:  # noqa: BLE001
            raise AudioError(f"Couldn't open \"{self.dest.name}\" to play on: {e}") from None
        try:
            self._cap = self.backend.open_capture(loop, self._on_data, FRAMES_PER_CHUNK)
        except Exception as e:  # noqa: BLE001
            self._close_handles()
            raise AudioError(f"Couldn't listen to \"{self.source.name}\": {e}") from None
        self.running = True
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _on_data(self, data):
        """Called by the recording side for every bit of sound."""
        if self._stop.is_set():
            return
        while self._q.qsize() >= self._max_chunks:
            try:
                self._q.get_nowait()
                self.dropped += 1
            except queue.Empty:
                break
        self._q.put(bytes(data))

    def _pump(self):
        decay = 0.0
        while not self._stop.is_set():
            try:
                data = self._q.get(timeout=0.1)
            except queue.Empty:
                self.peak *= 0.7
                continue
            self.peak = max(self._conv.peak_of(data), self.peak * 0.85)
            try:
                out = self._conv.convert(data)
                if out:
                    self._out.write(out)
            except Exception as e:  # noqa: BLE001 - e.g. the headphones were unplugged
                if not self._stop.is_set():
                    self.error = f"The sound stopped: {e}"
                break
        self.running = False
        self.peak = 0.0
        self._close_handles()

    def _close_handles(self):
        for handle in (self._cap, self._out):
            if handle is not None:
                try:
                    handle.close()
                except Exception:  # noqa: BLE001
                    pass
        self._cap = self._out = None

    def stop(self):
        self._stop.set()
        self.running = False
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout=2)
        self._close_handles()


# --------------------------------------------------------------------------------------------- Windows (PyAudioWPatch)
def library_problem():
    """'' if the sound library can be used here, else a plain-language reason."""
    import sys
    if not sys.platform.startswith("win"):
        return "The audio splitter only works on Windows."
    try:
        import pyaudiowpatch  # noqa: F401
    except Exception as e:  # noqa: BLE001
        return f"The sound library (PyAudioWPatch) isn't available in this build: {e.__class__.__name__}"
    return ""


class PawBackend:
    """WASAPI outputs and loopback through PyAudioWPatch."""

    def __init__(self, module=None):
        if module is None:
            import pyaudiowpatch as module
        self.pa = module
        self.p = None
        self.refresh()

    def refresh(self):
        """Look at the sound devices again (PortAudio only sees the ones that existed when it started)."""
        if self.p is not None:
            try:
                self.p.terminate()
            except Exception:  # noqa: BLE001
                pass
        self.p = self.pa.PyAudio()
        self._infos = []
        wasapi = self.p.get_host_api_info_by_type(self.pa.paWASAPI)
        self._wasapi_index = wasapi["index"]
        self._default_out = wasapi.get("defaultOutputDevice")
        self._default_in = wasapi.get("defaultInputDevice")
        for i in range(self.p.get_device_count()):
            info = self.p.get_device_info_by_index(i)
            if info.get("hostApi") == self._wasapi_index:
                self._infos.append(info)

    @staticmethod
    def _device(info, loop):
        channels = info["maxInputChannels"] if loop else info["maxOutputChannels"]
        return Device(info["index"], info["name"], channels, info["defaultSampleRate"], loopback=loop)

    def outputs(self):
        return [self._device(i, False) for i in self._infos
                if i.get("maxOutputChannels", 0) > 0 and not i.get("isLoopbackDevice")]

    @staticmethod
    def is_cable(name):
        n = (name or "").lower()
        return "cable output" in n or "cable input" in n or "hi-fi cable" in n or "vb-audio" in n

    def inputs(self):
        """Real microphones / line-ins (not the loopback copies of outputs, and not the virtual cable: listening to the
        cable's own output while sending to its input would send nothing). The default microphone comes first."""
        out = []
        for i in self._infos:
            if i.get("maxInputChannels", 0) > 0 and not i.get("isLoopbackDevice") and not self.is_cable(i["name"]):
                out.append(Device(i["index"], i["name"], min(2, i["maxInputChannels"]), i["defaultSampleRate"]))
        out.sort(key=lambda d: d.index != self._default_in)
        return out

    def default_input(self):
        ins = self.inputs()
        for d in ins:
            if d.index == self._default_in:
                return d
        return ins[0] if ins else None

    def default_output(self):
        for i in self._infos:
            if i["index"] == self._default_out and i.get("maxOutputChannels", 0) > 0:
                return self._device(i, False)
        outs = self.outputs()
        return outs[0] if outs else None

    def loopback_of(self, dev):
        loops = [i for i in self._infos if i.get("isLoopbackDevice") and i.get("maxInputChannels", 0) > 0]
        for i in loops:
            if i["name"] == dev.name + " [Loopback]":
                return self._device(i, True)
        for i in loops:
            if i["name"].replace(" [Loopback]", "") == dev.name:
                return self._device(i, True)
        return None

    def open_capture(self, dev, on_data, frames):
        pa = self.pa

        def callback(in_data, frame_count, time_info, status):
            on_data(in_data)
            return (None, pa.paContinue)
        stream = self.p.open(format=pa.paInt16, channels=dev.channels, rate=dev.rate, frames_per_buffer=frames,
                             input=True, input_device_index=dev.index, stream_callback=callback)
        return _Handle(stream)

    def open_playback(self, dev, frames):
        stream = self.p.open(format=self.pa.paInt16, channels=dev.channels, rate=dev.rate, frames_per_buffer=frames,
                             output=True, output_device_index=dev.index)
        return _Handle(stream)

    def close(self):
        if self.p is not None:
            try:
                self.p.terminate()
            except Exception:  # noqa: BLE001
                pass
            self.p = None


class _Handle:
    def __init__(self, stream):
        self.stream = stream

    def write(self, data):
        self.stream.write(data)

    def latency(self):
        """Seconds between handing sound over and hearing it (what the sound card buffers), or 0 when unknown."""
        try:
            return max(0.0, float(self.stream.get_output_latency()))
        except Exception:  # noqa: BLE001
            return 0.0

    def close(self):
        try:
            self.stream.stop_stream()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.stream.close()
        except Exception:  # noqa: BLE001
            pass
