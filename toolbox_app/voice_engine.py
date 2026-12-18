"""Voice changer engine: live effects for a microphone, in plain numpy (no extra packages).

Sound goes through a chain of effects, block by block (10 ms at a time), so it works live: pitch, formants, robot, radio, deep
voice, high voice, echo, reverb, distortion, noise reduction, noise gate and a 10-band equalizer. The chain can be any
mix in any order, and chains can be saved as presets. Nothing here opens a sound device: `Mixer.mic_processor` (see
soundboard_engine) hands microphone blocks in and takes the changed blocks out."""
import copy
import math
import threading

import numpy as np

RATE = 48000

# ============================================================================================ small helpers
EPS = 1e-9


def db_to_lin(db):
    return 10.0 ** (db / 20.0)


def lin_to_db(x):
    return 20.0 * math.log10(max(x, 1e-9))


class Smooth:
    """A gentle low-pass for one signal, kept running between blocks (an exponentially decaying FIR, so it is vectorised)."""
    LEN = 32

    def __init__(self, amount=0.5):
        self.tail = np.zeros(self.LEN - 1, dtype=np.float32)
        self.set(amount)

    def reset(self):
        self.tail = np.zeros(self.LEN - 1, dtype=np.float32)

    def set(self, amount):
        a = float(min(max(amount, 0.0), 0.97))
        k = a ** np.arange(self.LEN, dtype=np.float64)
        self.kernel = (k / k.sum()).astype(np.float32)

    def process(self, x):
        if len(x) == 0:
            return x
        z = np.concatenate((self.tail, x))
        y = np.convolve(z, self.kernel, mode="valid")[: len(x)]            # the newest sample gets the biggest weight
        self.tail = z[-(self.LEN - 1):].copy()
        return y.astype(np.float32)


def soft_limit(x, knee=0.8):
    """Keeps the loudest peaks from going over full scale (everything below the knee is untouched)."""
    a = np.abs(x)
    over = a > knee
    if not over.any():
        return x
    y = x.copy()
    room = 1.0 - knee
    y[over] = np.sign(x[over]) * (knee + room * np.tanh((a[over] - knee) / room))
    return y


# ============================================================================================ node base
class Node:
    """One effect. `PARAMS` describes the knobs for the window: ("num", key, label, low, high, default, unit),
    ("choice", key, label, [options], default) or ("bool", key, label, default)."""
    ID = ""
    LABEL = ""
    HELP = ""
    PARAMS = ()
    latency = 0                              # samples this effect delays the sound by

    def __new__(cls, *args, **kwargs):
        node = object.__new__(cls)
        node.lock = threading.RLock()        # the sound thread and the window (a slider) never change an effect at the same moment
        return node

    def __init__(self, **params):
        self.p = {}
        for spec in self.PARAMS:
            self.p[spec[1]] = spec[-1] if spec[0] != "num" else spec[5]
        self.on = True
        self.set(**params)
        self.reset()

    def set(self, **params):
        with self.lock:
            for k, v in params.items():
                if k in self.p:
                    self.p[k] = self._clean(k, v)
            self.update()

    def _clean(self, key, v):
        for spec in self.PARAMS:
            if spec[1] == key:
                if spec[0] == "num":
                    return float(min(max(float(v), spec[3]), spec[4]))
                if spec[0] == "bool":
                    return bool(v)
                return v if v in spec[3] else spec[4]
        return v

    def update(self):
        """Work out whatever the settings need (called after every change)."""

    def process(self, x):
        return x

    def reset(self):
        """Forget the sound heard so far."""

    def to_spec(self):
        return {"fx": self.ID, "on": bool(self.on), "p": dict(self.p)}


# ============================================================================================ spectral base
class SpectralNode(Node):
    """An effect that works on the sound's spectrum (a short-time Fourier transform with 75% overlap)."""
    N = 1024
    HOP = 256
    latency = N

    def __init__(self, **params):
        self._win = np.sqrt(np.hanning(self.N + 1)[:-1]).astype(np.float32)          # periodic sqrt-Hann
        self.bins = self.N // 2 + 1
        self.freqs = np.fft.rfftfreq(self.N, 1.0 / RATE)
        self.reset()
        super().__init__(**params)

    def reset(self):
        self._in = np.zeros(0, dtype=np.float32)
        self._ola = np.zeros(self.N, dtype=np.float32)
        self._out = np.zeros(self.N, dtype=np.float32)                              # first N samples out are silence
        self.reset_state()

    def reset_state(self):
        pass

    def transform(self, spec):
        return spec

    def process(self, x):
        n = len(x)
        buf = np.concatenate((self._in, x.astype(np.float32, copy=False)))
        produced = []
        pos = 0
        while len(buf) - pos >= self.N:
            frame = buf[pos:pos + self.N] * self._win
            spec = self.transform(np.fft.rfft(frame))
            y = np.fft.irfft(spec, self.N).astype(np.float32) * self._win * 0.5
            self._ola += y
            produced.append(self._ola[: self.HOP].copy())
            self._ola = np.concatenate((self._ola[self.HOP:], np.zeros(self.HOP, dtype=np.float32)))
            pos += self.HOP
        self._in = buf[pos:]
        if produced:
            self._out = np.concatenate([self._out] + produced)
        out, self._out = self._out[:n], self._out[n:]
        if len(out) < n:                                                             # cannot happen; be safe anyway
            out = np.concatenate((out, np.zeros(n - len(out), dtype=np.float32)))
        return out


# ============================================================================================ the effects
class Gate(Node):
    ID, LABEL = "gate", "Noise gate"
    HELP = "Silences the microphone when you aren't talking (quiet room noise, fans, keys)."
    PARAMS = (("num", "threshold", "Opens above", -80.0, -10.0, -45.0, "dB"), ("num", "attack", "Opens in", 1.0, 50.0, 3.0, "ms"),
              ("num", "release", "Closes in", 10.0, 800.0, 150.0, "ms"), ("num", "hold", "Stays open for", 0.0, 800.0, 120.0, "ms"),
              ("num", "floor", "When closed, lower by", 10.0, 90.0, 60.0, "dB"))
    SUB = 48                                                                          # 1 ms steps

    def reset(self):
        self.gain = 0.0
        self.hold_left = 0.0
        self.last = 0.0
        self.carry = np.zeros(0, dtype=np.float32)

    def process(self, x):
        p = self.p
        thr = db_to_lin(p["threshold"])
        floor = db_to_lin(-p["floor"])
        att = 1.0 - math.exp(-1.0 / max(p["attack"], 0.5))
        rel = 1.0 - math.exp(-1.0 / max(p["release"], 1.0))
        n = len(x)
        steps = max(1, (n + self.SUB - 1) // self.SUB)
        gains = np.empty(steps + 1, dtype=np.float32)
        gains[0] = self.last
        g = self.gain
        for i in range(steps):
            seg = x[i * self.SUB:(i + 1) * self.SUB]
            level = float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0
            if level > thr:
                self.hold_left = p["hold"]
            elif self.hold_left > 0:
                self.hold_left -= 1.0
            open_now = level > thr or self.hold_left > 0
            target = 1.0 if open_now else 0.0
            g += (target - g) * (att if target > g else rel)
            gains[i + 1] = floor + (1.0 - floor) * g
        self.gain = g
        self.last = float(gains[-1])
        env = np.interp(np.arange(n), np.arange(steps + 1) * self.SUB, gains)
        return (x * env).astype(np.float32)


class Denoise(SpectralNode):
    ID, LABEL = "denoise", "Noise reduction"
    HELP = "Learns the steady background noise (fans, hiss, hum) as you talk and takes it out."
    PARAMS = (("num", "amount", "Strength", 0.0, 100.0, 60.0, "%"),)

    def reset_state(self):
        self.noise = None
        self.avg = None
        self.gain = None

    def update(self):
        a = self.p["amount"] / 100.0
        self.alpha = 1.0 + 3.0 * a
        self.floor = db_to_lin(-(6.0 + 24.0 * a))

    def transform(self, spec):
        power = (spec.real ** 2 + spec.imag ** 2).astype(np.float64)
        if self.noise is None:
            self.noise = power.copy() + 1e-9
            self.avg = power.copy()
            self.gain = np.ones_like(power)
        self.avg = 0.85 * self.avg + 0.15 * power
        self.noise = np.where(self.avg < self.noise, self.avg, self.noise * 1.003 + 1e-12)       # a floor that follows the quiet bits
        snr = self.avg / (self.noise * self.alpha + 1e-12)
        g = np.clip(1.0 - 1.0 / np.maximum(snr, 1e-6), 0.0, 1.0)
        g = np.maximum(np.sqrt(g), self.floor)
        k = np.array([0.25, 0.5, 0.25])
        g = np.convolve(np.pad(g, 1, mode="edge"), k, mode="valid")
        self.gain = 0.5 * self.gain + 0.5 * g
        return spec * self.gain.astype(np.float32)


EQ_BANDS = (31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)


class Equalizer(SpectralNode):
    ID, LABEL = "eq", "Equalizer"
    HELP = "Ten sliders from bass (left) to treble (right). Up is louder, down is quieter."
    PARAMS = tuple(("num", "b%d" % i, ("%d Hz" % f if f < 1000 else "%g kHz" % (f / 1000.0)), -15.0, 15.0, 0.0, "dB")
                   for i, f in enumerate(EQ_BANDS))

    def update(self):
        gains = [self.p["b%d" % i] for i in range(len(EQ_BANDS))]
        centres = np.log2(np.array(EQ_BANDS, dtype=np.float64))
        f = np.maximum(self.freqs, 1.0)
        curve_db = np.interp(np.log2(f), centres, gains)                          # smooth between the sliders, flat past the ends
        self.curve = (10.0 ** (curve_db / 20.0)).astype(np.float32)

    def set_gains(self, gains):
        self.set(**{"b%d" % i: g for i, g in enumerate(gains[:len(EQ_BANDS)])})

    def gains(self):
        return [self.p["b%d" % i] for i in range(len(EQ_BANDS))]

    def transform(self, spec):
        return spec * self.curve


class Formant(SpectralNode):
    ID, LABEL = "formant", "Formant"
    HELP = "Changes the 'size of the throat' without changing the pitch: up sounds smaller / younger, down sounds bigger."
    PARAMS = (("num", "semitones", "Shift", -12.0, 12.0, 0.0, "semitones"),)
    LIFTER = 36

    def update(self):
        self.ratio = 2.0 ** (self.p["semitones"] / 12.0)

    def set_ratio(self, r):
        self.ratio = float(r)

    def transform(self, spec):
        r = self.ratio
        if abs(r - 1.0) < 0.004:
            return spec
        mag = np.abs(spec) + 1e-7
        ceps = np.fft.irfft(np.log(mag), self.N)
        ceps[self.LIFTER:self.N - self.LIFTER] = 0.0                                  # keep only the slow wiggle: the vocal-tract shape
        ceps[0] *= 0.5
        ceps[self.LIFTER] *= 0.5
        env = np.exp(np.fft.rfft(ceps).real)
        idx = np.clip(np.arange(self.bins) / r, 0, self.bins - 1)
        shifted = np.interp(idx, np.arange(self.bins), env)
        gain = np.clip(shifted / (env + 1e-7), 0.05, 12.0)
        return spec * gain.astype(np.float32)


class Pitch(Node):
    ID, LABEL = "pitch", "Pitch"
    HELP = "Raises or lowers your voice (12 semitones = one octave)."
    PARAMS = (("num", "semitones", "Shift", -12.0, 12.0, 0.0, "semitones"),
              ("bool", "keep", "Keep my voice's character (formants)", True))
    W = 1920                                                                           # 40 ms crossfading window
    latency = W // 2

    def __init__(self, **params):
        self._fix = Formant()
        super().__init__(**params)

    def reset(self):
        self.tail = np.zeros(self.W + 8, dtype=np.float32)
        self.phase = 0.0
        self._fix.reset()

    def update(self):
        self.ratio = 2.0 ** (self.p["semitones"] / 12.0)
        self._fix.set_ratio(1.0 / self.ratio)

    def process(self, x):
        if abs(self.p["semitones"]) < 0.02:
            self.tail = np.concatenate((self.tail, x))[-(self.W + 8):]
            return x
        n, W, r = len(x), self.W, self.ratio
        hist = np.concatenate((self.tail, x.astype(np.float32, copy=False)))
        base = len(self.tail)
        t = np.arange(n, dtype=np.float64)
        phi1 = (self.phase + t * (1.0 - r) / W) % 1.0
        phi2 = (phi1 + 0.5) % 1.0
        out = np.zeros(n, dtype=np.float32)
        for phi in (phi1, phi2):
            pos = base + t - (2.0 + phi * (W - 4))
            i0 = np.floor(pos).astype(np.int64)
            fr = (pos - i0).astype(np.float32)
            i0 = np.clip(i0, 0, len(hist) - 2)
            tap = hist[i0] * (1.0 - fr) + hist[i0 + 1] * fr
            out += tap * (0.5 - 0.5 * np.cos(2.0 * np.pi * phi)).astype(np.float32)
        self.phase = float((self.phase + n * (1.0 - r) / W) % 1.0)
        self.tail = hist[-(W + 8):]
        return self._fix.process(out) if self.p["keep"] else out


class Robot(Node):
    ID, LABEL = "robot", "Robot"
    HELP = "A metallic, mechanical voice."
    PARAMS = (("num", "pitch", "Buzz pitch", 20.0, 300.0, 70.0, "Hz"), ("num", "amount", "Amount", 0.0, 100.0, 80.0, "%"),
              ("num", "metal", "Metallic ring", 0.0, 90.0, 55.0, "%"))
    DELAY = 288                                                                        # 6 ms

    def reset(self):
        self.t = 0.0
        self.hist = np.zeros(self.DELAY, dtype=np.float32)

    def process(self, x):
        p = self.p
        n = len(x)
        step = p["pitch"] / RATE
        ph = (self.t + np.arange(n) * step) % 1.0
        self.t = float((self.t + n * step) % 1.0)
        carrier = np.sin(2.0 * np.pi * ph).astype(np.float32)
        a = p["amount"] / 100.0
        y = x * (1.0 - a) + x * carrier * a * 1.4
        fb = p["metal"] / 100.0 * 0.85
        out = np.empty_like(y)
        D, i = self.DELAY, 0
        while i < n:
            m = min(D, n - i)
            seg = y[i:i + m] + fb * self.hist[:m]
            out[i:i + m] = seg
            self.hist = np.concatenate((self.hist[m:], seg))
            i += m
        return (out * (1.0 - 0.45 * fb)).astype(np.float32)


class Radio(SpectralNode):
    ID, LABEL = "radio", "Radio"
    HELP = "Old walkie-talkie / radio sound: thin, crunchy, a little hiss."
    PARAMS = (("num", "low", "Cut below", 100.0, 1200.0, 450.0, "Hz"), ("num", "high", "Cut above", 1500.0, 8000.0, 3200.0, "Hz"),
              ("num", "drive", "Crunch", 0.0, 100.0, 40.0, "%"), ("num", "hiss", "Hiss", 0.0, 100.0, 15.0, "%"))

    def update(self):
        lo, hi = self.p["low"], self.p["high"]
        f = np.maximum(self.freqs, 1.0)
        self.mask = (1.0 / np.sqrt(1.0 + (lo / f) ** 6) / np.sqrt(1.0 + (f / hi) ** 6)).astype(np.float32)
        self._rng = np.random.default_rng(7)

    def transform(self, spec):
        return spec * self.mask

    def process(self, x):
        y = super().process(x)
        d = self.p["drive"] / 100.0
        if d > 0:
            g = 1.0 + 7.0 * d
            y = np.tanh(y * g) / math.tanh(g) * 0.9
        h = self.p["hiss"] / 100.0
        if h > 0:
            noise = self._rng.standard_normal(len(y)).astype(np.float32) * 0.012 * h
            y = y + noise
        return y.astype(np.float32)


class Echo(Node):
    ID, LABEL = "echo", "Echo"
    HELP = "Repeats what you say, fading away."
    PARAMS = (("num", "delay", "Time between echoes", 40.0, 1000.0, 320.0, "ms"), ("num", "feedback", "Repeats", 0.0, 90.0, 40.0, "%"),
              ("num", "mix", "Echo volume", 0.0, 100.0, 45.0, "%"))

    def reset(self):
        self.D = max(1, int(self.p["delay"] / 1000.0 * RATE)) if hasattr(self, "p") else 1
        self.hist = np.zeros(self.D, dtype=np.float32)

    def update(self):
        D = max(1, int(self.p["delay"] / 1000.0 * RATE))
        if getattr(self, "D", None) != D:
            self.D = D
            self.hist = np.zeros(D, dtype=np.float32)

    def process(self, x):
        n, D = len(x), self.D
        fb, mix = self.p["feedback"] / 100.0, self.p["mix"] / 100.0
        out = np.empty_like(x)
        i = 0
        while i < n:
            m = min(D, n - i)
            e = self.hist[:m]
            seg = x[i:i + m]
            out[i:i + m] = seg + mix * e
            self.hist = np.concatenate((self.hist[m:], seg + fb * e))
            i += m
        return out.astype(np.float32)


class Reverb(Node):
    ID, LABEL = "reverb", "Reverb"
    HELP = "Makes you sound like you're in a room, hall or cave."
    PARAMS = (("num", "size", "Room size", 5.0, 100.0, 40.0, "%"), ("num", "damping", "Soften the tail", 0.0, 100.0, 50.0, "%"),
              ("num", "mix", "Reverb volume", 0.0, 100.0, 30.0, "%"))
    COMBS = (1687, 1801, 2053, 2251)
    ALLPASS = (1051, 773)

    def __init__(self, **params):
        self._lp = Smooth(0.5)
        super().__init__(**params)

    def reset(self):
        self.comb_hist = [np.zeros(d, dtype=np.float32) for d in self.COMBS]
        self.ap_x = [np.zeros(d, dtype=np.float32) for d in self.ALLPASS]
        self.ap_y = [np.zeros(d, dtype=np.float32) for d in self.ALLPASS]
        self._lp.reset()

    def update(self):
        size = self.p["size"] / 100.0
        rt60 = 0.25 + 4.5 * size ** 1.3
        self.comb_g = [min(0.93, 10.0 ** (-3.0 * d / (RATE * rt60))) for d in self.COMBS]
        self._lp.set(0.15 + 0.8 * self.p["damping"] / 100.0)

    @staticmethod
    def _slices(n, D):
        i = 0
        while i < n:
            m = min(D, n - i)
            yield i, m
            i += m

    def process(self, x):
        n = len(x)
        wet = np.zeros(n, dtype=np.float32)
        for k, D in enumerate(self.COMBS):
            g, hist = self.comb_g[k], self.comb_hist[k]
            for i, m in self._slices(n, D):
                seg = x[i:i + m] + g * hist[:m]
                wet[i:i + m] += seg
                hist = np.concatenate((hist[m:], seg))
            self.comb_hist[k] = hist
        wet *= 0.25
        for k, D in enumerate(self.ALLPASS):
            gx, gy = self.ap_x[k], self.ap_y[k]
            out = np.empty(n, dtype=np.float32)
            for i, m in self._slices(n, D):
                seg = wet[i:i + m]
                y = -0.5 * seg + gx[:m] + 0.5 * gy[:m]
                out[i:i + m] = y
                gx = np.concatenate((gx[m:], seg))
                gy = np.concatenate((gy[m:], y))
            self.ap_x[k], self.ap_y[k] = gx, gy
            wet = out
        wet = self._lp.process(wet)
        mix = self.p["mix"] / 100.0
        return (x * (1.0 - 0.35 * mix) + wet * mix * 2.2).astype(np.float32)


class Distortion(Node):
    ID, LABEL = "distortion", "Distortion"
    HELP = "From a warm crunch to a full fuzz."
    PARAMS = (("num", "drive", "Drive", 0.0, 40.0, 14.0, "dB"), ("choice", "kind", "Type", ["soft", "hard", "fuzz"], "soft"),
              ("num", "tone", "Tone (low = dull, high = bright)", 0.0, 100.0, 60.0, "%"), ("num", "mix", "Amount", 0.0, 100.0, 100.0, "%"))

    def __init__(self, **params):
        self._lp = Smooth(0.3)
        super().__init__(**params)

    def reset(self):
        self._lp.reset()

    def update(self):
        self._lp.set(0.9 * (1.0 - self.p["tone"] / 100.0))

    def process(self, x):
        g = db_to_lin(self.p["drive"])
        v = x * g
        kind = self.p["kind"]
        if kind == "hard":
            y = np.clip(v, -0.8, 0.8)
        elif kind == "fuzz":
            y = np.tanh(v * 2.0 + 0.35) - math.tanh(0.35)
            y = np.sign(y) * np.sqrt(np.abs(y)) * 0.85
        else:
            y = np.tanh(v)
        y = self._lp.process(y.astype(np.float32)) * (0.7 / max(1.0, g ** 0.25))
        mix = self.p["mix"] / 100.0
        return (x * (1.0 - mix) + y * mix).astype(np.float32)


class Composite(Node):
    """Deep / High voice: a pitch change with matching formant change and a touch of body, as one knob."""
    DIRECTION = -1
    SEMI = 8.0
    FORMANT = 4.0

    def __init__(self, **params):
        self._pitch = Pitch(keep=False)
        self._form = Formant()
        self._body = Equalizer()
        super().__init__(**params)

    def reset(self):
        for n in (self._pitch, self._form, self._body):
            n.reset()

    def update(self):
        a = self.p["amount"] / 100.0
        d = self.DIRECTION
        self._pitch.set(semitones=d * self.SEMI * a)
        self._form.set(semitones=d * self.FORMANT * a)
        low = 4.0 * a * (1 if d < 0 else -0.5)
        high = 3.0 * a * (-0.5 if d < 0 else 1)
        self._body.set_gains([low, low, low * 0.6, 0, 0, 0, 0, high * 0.5, high, high])

    def process(self, x):
        return self._body.process(self._form.process(self._pitch.process(x)))

    @property
    def latency(self):
        return self._pitch.latency + self._form.latency + self._body.latency


class Deep(Composite):
    ID, LABEL = "deep", "Deep voice"
    HELP = "A big, low voice."
    PARAMS = (("num", "amount", "How deep", 0.0, 100.0, 70.0, "%"),)
    DIRECTION, SEMI, FORMANT = -1, 8.0, 4.0


class High(Composite):
    ID, LABEL = "high", "High voice"
    HELP = "A small, high voice."
    PARAMS = (("num", "amount", "How high", 0.0, 100.0, 70.0, "%"),)
    DIRECTION, SEMI, FORMANT = 1, 7.0, 3.0


SCALES = {
    "Chromatic (every note)": (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
    "Major": (0, 2, 4, 5, 7, 9, 11),
    "Minor": (0, 2, 3, 5, 7, 8, 10),
    "Major pentatonic": (0, 2, 4, 7, 9),
    "Minor pentatonic": (0, 3, 5, 7, 10),
    "Blues": (0, 3, 5, 6, 7, 10),
}
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


_WIN_AC = {}


def _window_autocorr(n, size):
    """The autocorrelation of the Hann window itself (the window makes far lags look weaker: dividing by this puts them back)."""
    k = (n, size)
    w = _WIN_AC.get(k)
    if w is None:
        win = np.hanning(n)
        f = np.fft.rfft(win, size)
        w = np.fft.irfft(f * np.conj(f), size)[:n]
        w = np.maximum(w / w[0], 0.05)
        _WIN_AC[k] = w
        if len(_WIN_AC) > 16:
            _WIN_AC.pop(next(iter(_WIN_AC)))
    return w


def detect_pitch(x, rate=RATE, lo=70.0, hi=800.0):
    """The pitch of a short piece of mono sound in Hz, or 0.0 when there is no clear one (silence, noise, a breath).
    Normalised autocorrelation through an FFT (the rumble and the hiss outside the voice are cut first, and the weakening
    that the window gives to the far lags is put back): fast enough to run every 10 ms, and it copes with a quiet laptop microphone."""
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    if n < int(rate / lo) * 2 or float(np.sqrt(np.mean(x * x))) < 0.0008:
        return 0.0
    x = x - x.mean()
    size = 1 << (2 * n - 1).bit_length()
    f = np.fft.rfft(x * np.hanning(n), size)
    freqs = np.fft.rfftfreq(size, 1.0 / rate)
    f = f * ((freqs >= 60.0) & (freqs <= 2200.0))                  # only where a voice is
    ac = np.fft.irfft(f * np.conj(f), size)[:n]
    if ac[0] <= 1e-12:
        return 0.0
    ac = ac / ac[0] / _window_autocorr(n, size)
    lag_lo, lag_hi = int(rate / hi), min(int(rate / lo), n - 2)
    if lag_hi <= lag_lo + 2:
        return 0.0
    seg = ac[lag_lo:lag_hi]
    # the first strong peak (not just the highest: that is often a whole number of periods away)
    best = float(seg.max())
    if best < 0.4:
        return 0.0
    thresh = best * 0.9
    k = int(np.argmax(seg >= thresh))
    while k + 1 < len(seg) and seg[k + 1] >= seg[k]:
        k += 1
    lag = lag_lo + k
    if 1 <= k < len(seg) - 1:                                       # a parabola through the peak for a finer lag
        a, b, c = seg[k - 1], seg[k], seg[k + 1]
        d = a - 2 * b + c
        if abs(d) > 1e-12:
            lag += 0.5 * (a - c) / d
    return float(rate / lag) if lag > 0 else 0.0


def snap_note(midi, key, scale):
    """The note of the scale (a midi number) nearest to `midi`. `key` is 0..11 (C..B) or -1 for 'any note'."""
    if key < 0:
        return float(round(midi))
    allowed = SCALES.get(scale, SCALES["Chromatic (every note)"])
    base = int(math.floor(midi))
    best, best_d = None, 1e9
    for m in range(base - 6, base + 8):
        if (m - key) % 12 in allowed and abs(m - midi) < best_d:
            best, best_d = m, abs(m - midi)
    return float(best if best is not None else round(midi))


class Autotune(Node):
    ID, LABEL = "autotune", "Autotune"
    HELP = "Pulls your singing onto the notes of a key. Fast = the hard, robotic pop effect; slow = a gentle fix."
    PARAMS = (("choice", "key", "Key", ["Any note"] + list(NOTE_NAMES), "Any note"),
              ("choice", "scale", "Scale", list(SCALES), "Chromatic (every note)"),
              ("num", "speed", "Correction speed", 0.0, 100.0, 85.0, "%"),
              ("num", "amount", "How much", 0.0, 100.0, 100.0, "%"),
              ("bool", "keep", "Keep my voice's character (formants)", True))
    WIN = 2048
    latency = Pitch.W // 2

    def __init__(self, **params):
        self._shift = Pitch()
        super().__init__(**params)

    def reset(self):
        self.hist = np.zeros(self.WIN, dtype=np.float32)
        self.cur = 0.0                                   # semitones being applied right now
        self.since_voiced = 99.0
        self.last_f0 = 0.0
        self.note = None                                 # the note being sung (for a display) as a midi number
        self._shift.reset()

    def update(self):
        self._shift.p["keep"] = bool(self.p["keep"])
        self.key_num = -1 if self.p["key"] == "Any note" else NOTE_NAMES.index(self.p["key"])

    def target_shift(self, f0):
        """How many semitones the pitch f0 has to move to land on its note (0 when there is no pitch)."""
        if f0 <= 0:
            return 0.0
        midi = 69.0 + 12.0 * math.log2(f0 / 440.0)
        tgt = snap_note(midi, self.key_num, self.p["scale"])
        self.note = tgt
        return (tgt - midi) * self.p["amount"] / 100.0

    def process(self, x):
        n = len(x)
        self.hist = np.concatenate((self.hist, x.astype(np.float32, copy=False)))[-self.WIN:]
        f0 = detect_pitch(self.hist)
        dt = n / RATE
        if f0 > 0:
            self.since_voiced = 0.0
            self.last_f0 = f0
            want = self.target_shift(f0)
        else:
            self.since_voiced += dt
            want = self.cur if self.since_voiced < 0.08 else 0.0       # hold the note through a tiny gap, then let go
            if self.since_voiced >= 0.08:
                self.note = None
        tau = 0.002 + (1.0 - self.p["speed"] / 100.0) ** 2 * 0.35       # seconds to get most of the way to the note
        self.cur += (1.0 - math.exp(-dt / tau)) * (want - self.cur)
        st = max(-12.0, min(12.0, self.cur))
        if abs(st) < 0.03:                                  # never fully off: the shifter's delay then stays the same (no clicks)
            st = 0.03 if st >= 0 else -0.03
        self._shift.p["semitones"] = st
        self._shift.update()
        return self._shift.process(x)


NODE_TYPES = {c.ID: c for c in (Gate, Denoise, Equalizer, Pitch, Formant, Autotune, Robot, Radio, Deep, High, Echo, Reverb, Distortion)}
ORDER = ("gate", "denoise", "eq", "pitch", "formant", "autotune", "deep", "high", "robot", "radio", "distortion", "echo", "reverb")


def make_node(fx, **params):
    cls = NODE_TYPES.get(fx)
    if cls is None:
        raise KeyError(fx)
    return cls(**params)


# ============================================================================================ the chain
class VoiceChain:
    """An ordered list of effects. `process` takes one block of mono sound (floats, -1..1) and returns the changed block."""

    def __init__(self, spec=None):
        self.lock = threading.Lock()
        self.nodes = []
        self.in_peak = 0.0
        self.out_peak = 0.0
        self.errors = 0                                                              # times an effect failed on a block
        self.last_error = ""
        self.load(spec or [])

    # ---- the chain's makeup
    def load(self, spec):
        nodes = []
        for item in spec:
            try:
                n = make_node(item["fx"], **item.get("p", {}))
            except (KeyError, TypeError):
                continue
            n.on = bool(item.get("on", True))
            nodes.append(n)
        self.nodes = nodes                                                           # replaced in one go: safe while the sound runs

    def to_spec(self):
        return [n.to_spec() for n in self.nodes]

    def add(self, fx, **params):
        n = make_node(fx, **params)
        self.nodes = self.nodes + [n]
        return n

    def remove(self, index):
        nodes = list(self.nodes)
        if 0 <= index < len(nodes):
            del nodes[index]
            self.nodes = nodes

    def move(self, index, d):
        nodes = list(self.nodes)
        j = index + d
        if 0 <= index < len(nodes) and 0 <= j < len(nodes):
            nodes[index], nodes[j] = nodes[j], nodes[index]
            self.nodes = nodes
            return j
        return index

    def find(self, fx):
        for i, n in enumerate(self.nodes):
            if n.ID == fx:
                return i
        return -1

    def active(self):
        return [n for n in self.nodes if n.on]

    def latency_ms(self):
        return 1000.0 * sum(n.latency for n in self.active()) / RATE

    def reset(self):
        for n in self.nodes:
            n.reset()

    # ---- the sound
    def process(self, x):
        x = np.asarray(x, dtype=np.float32)
        self.in_peak = max(float(np.max(np.abs(x))) if len(x) else 0.0, self.in_peak * 0.9)
        nodes = self.nodes
        y = x
        for n in nodes:
            if n.on:
                try:
                    with n.lock:
                        out = n.process(y)
                    if len(out) != len(y) or not np.all(np.isfinite(out)):
                        raise ValueError("the effect gave back broken sound")
                    y = out
                except Exception as e:  # noqa: BLE001 - one effect failing never takes the voice (or the microphone) down:
                    self.errors += 1                 # it forgets what it heard, skips this block and tries again on the next
                    self.last_error = f"{n.ID}: {type(e).__name__}: {e}"[:160]
                    try:
                        with n.lock:
                            n.reset()
                    except Exception:  # noqa: BLE001
                        pass
        if any(n.on for n in nodes):
            y = soft_limit(np.nan_to_num(y, nan=0.0, posinf=1.0, neginf=-1.0))
        self.out_peak = max(float(np.max(np.abs(y))) if len(y) else 0.0, self.out_peak * 0.9)
        return y

    def process_all(self, samples, block=480):
        """The whole of a mono recording through the chain (for tests and 'try it' buttons)."""
        samples = np.asarray(samples, dtype=np.float32)
        out = [self.process(samples[i:i + block]) for i in range(0, len(samples), block)]
        return np.concatenate(out) if out else samples

    # ---- hooking into the soundboard's mixer
    def mic_processor(self):
        """A function for `Mixer.mic_processor`: (n, 2) int16-scaled float frames in, same shape out."""
        def run(frames):
            mono = frames.mean(axis=1) / 32768.0
            y = self.process(mono.astype(np.float32)) * 32768.0
            return np.repeat(y[:, None], frames.shape[1], axis=1).astype(np.float32)
        return run


# ============================================================================================ presets
EQ_PRESETS = {
    "Flat": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "Bass boost": [8, 7, 5, 3, 1, 0, 0, 0, 0, 0],
    "Bass cut": [-10, -8, -5, -2, 0, 0, 0, 0, 0, 0],
    "Treble boost": [0, 0, 0, 0, 0, 1, 3, 5, 7, 8],
    "Treble cut": [0, 0, 0, 0, 0, 0, -3, -6, -9, -12],
    "Vocal clarity": [-6, -4, -2, 0, 1, 3, 5, 4, 2, 0],
    "Warm": [3, 4, 3, 2, 1, 0, -1, -2, -3, -4],
    "Bright": [-2, -1, 0, 0, 0, 1, 3, 5, 6, 6],
    "Podcast": [-8, -5, 1, 3, 2, 1, 3, 4, 1, 0],
    "Broadcast": [-7, -4, 2, 4, 2, 0, 2, 4, 3, 2],
    "Telephone": [-15, -15, -15, -9, 0, 6, 6, 0, -15, -15],
    "Walkie-talkie": [-15, -15, -15, -10, -2, 5, 7, 2, -12, -15],
    "Megaphone": [-15, -15, -12, -6, 3, 8, 8, 3, -6, -15],
    "Muffled": [2, 2, 1, 0, -2, -5, -8, -11, -13, -15],
    "Deep and rich": [7, 6, 5, 3, 1, -1, -2, -3, -4, -5],
    "Smile (bass + treble)": [6, 5, 3, 0, -2, -2, 0, 3, 5, 6],
    "Presence": [0, 0, 0, -1, 0, 2, 5, 6, 3, 1],
    "Reduce muddiness": [0, 0, -2, -5, -3, 0, 1, 1, 0, 0],
    "Reduce harshness": [0, 0, 0, 0, 0, -1, -4, -5, -2, 0],
    "Remove rumble": [-15, -12, -6, -1, 0, 0, 0, 0, 0, 0],
    "Air": [0, 0, 0, 0, 0, 0, 1, 3, 6, 9],
    "Gaming headset": [3, 3, 1, -1, -1, 1, 4, 5, 3, 1],
    "Loudness": [7, 5, 2, 0, -1, -1, 1, 3, 5, 6],
    "Chipmunk": [-15, -15, -12, -6, 0, 3, 6, 9, 10, 9],
    "Monster": [10, 9, 7, 4, 1, -3, -7, -10, -13, -15],
}


def _fx(fx, on=True, **p):
    return {"fx": fx, "on": on, "p": p}


def _eq_fx(name):
    return _fx("eq", **{"b%d" % i: g for i, g in enumerate(EQ_PRESETS[name])})


VOICE_PRESETS = {
    "Normal (no change)": [],
    "Clean mic (gate + noise reduction)": [_fx("gate"), _fx("denoise", amount=60), _eq_fx("Vocal clarity")],
    "Podcast voice": [_fx("gate", threshold=-50), _fx("denoise", amount=45), _eq_fx("Podcast")],
    "Deep voice": [_fx("deep", amount=70)],
    "Very deep voice": [_fx("deep", amount=100), _fx("reverb", size=20, mix=12)],
    "High voice": [_fx("high", amount=70)],
    "Chipmunk": [_fx("pitch", semitones=8, keep=False)],
    "Giant": [_fx("pitch", semitones=-9, keep=False), _fx("reverb", size=55, mix=25)],
    "Robot": [_fx("robot")],
    "Dalek": [_fx("robot", pitch=45, amount=100, metal=70), _fx("distortion", drive=8, kind="hard", mix=40)],
    "Radio": [_fx("radio")],
    "Walkie-talkie": [_fx("radio", low=500, high=2800, drive=60, hiss=25), _fx("gate", threshold=-48)],
    "Telephone": [_eq_fx("Telephone"), _fx("distortion", drive=6, kind="soft", mix=25)],
    "Megaphone": [_eq_fx("Megaphone"), _fx("distortion", drive=14, kind="hard", mix=55), _fx("echo", delay=90, feedback=15, mix=22)],
    "Cave": [_fx("reverb", size=85, damping=40, mix=55), _fx("echo", delay=420, feedback=45, mix=30)],
    "Concert hall": [_fx("reverb", size=70, damping=55, mix=40)],
    "Bathroom": [_fx("reverb", size=18, damping=15, mix=45)],
    "Echo chamber": [_fx("echo", delay=360, feedback=55, mix=55)],
    "Alien": [_fx("pitch", semitones=5, keep=False), _fx("robot", pitch=130, amount=55, metal=70), _fx("echo", delay=120, feedback=35, mix=30)],
    "Demon": [_fx("pitch", semitones=-7, keep=False), _fx("distortion", drive=18, kind="fuzz", tone=40, mix=60), _fx("reverb", size=45, mix=22)],
    "Overdriven": [_fx("distortion", drive=26, kind="fuzz", mix=100)],
    "Autotune": [_fx("autotune", key="Any note", scale="Chromatic (every note)", speed=85, amount=100)],
    "Autotune (hard, pop)": [_fx("autotune", key="Any note", scale="Chromatic (every note)", speed=100, amount=100, keep=True),
                             _fx("reverb", size=25, mix=10)],
    "Underwater": [_eq_fx("Muffled"), _fx("pitch", semitones=-1.5, keep=True), _fx("reverb", size=40, damping=90, mix=35)],
}


def preset_names():
    return list(VOICE_PRESETS)


def preset_spec(name):
    return copy.deepcopy(VOICE_PRESETS[name])


# ============================================================================================ what the window keeps
class VoiceState:
    """Everything the Voice changer tab remembers: on/off, the chain, the person's own saved chains."""
    MAX_USER = 40
    MAX_NAME = 40
    MAX_CHARACTERS = 200
    CHAR_PREFIX = "\u266a "                     # the grid key of a character voice (a voice made by a provider in Character voices)

    def __init__(self, saved=None):
        saved = saved if isinstance(saved, dict) else {}
        spec = saved.get("chain")
        self.chain = VoiceChain(spec if isinstance(spec, list) else [])
        self.enabled = bool(saved.get("enabled", False))
        self.monitor = False                  # hearing yourself is never switched on by itself (on a laptop the microphone would hear the speakers)
        self.preset = saved.get("preset") if isinstance(saved.get("preset"), str) else "Normal (no change)"
        self.eq_preset = saved.get("eq_preset") if saved.get("eq_preset") in EQ_PRESETS else "Flat"
        user = saved.get("user")
        self.user = {}
        if isinstance(user, dict):
            for k, v in list(user.items())[: self.MAX_USER]:
                if isinstance(k, str) and isinstance(v, list):
                    self.user[k[:40]] = [i for i in v if isinstance(i, dict) and i.get("fx") in NODE_TYPES]
        self.characters = {}                     # grid key -> {"provider", "voice", "name"}: character voices kept in the grid
        chars = saved.get("characters")
        if isinstance(chars, dict):
            for k, v in list(chars.items())[: self.MAX_CHARACTERS]:
                if (isinstance(k, str) and k.startswith(self.CHAR_PREFIX) and isinstance(v, dict) and isinstance(v.get("provider"), str)
                        and isinstance(v.get("voice"), str) and v["voice"] and isinstance(v.get("name"), str) and v["name"].strip()):
                    self.characters[k[:80]] = {"provider": v["provider"][:20], "voice": v["voice"][:1000],
                                               "name": " ".join(v["name"].split())[:self.MAX_NAME]}
        self.meta = {}                           # per voice (its key in all_presets): {"fav": True, "name": "...", "picture": "path"}
        meta = saved.get("meta")
        if isinstance(meta, dict):
            known = set(self.all_presets()) | set(self.characters)
            for key, m in meta.items():
                if key in known and isinstance(m, dict):
                    clean = {}
                    if m.get("fav") is True:
                        clean["fav"] = True
                    if isinstance(m.get("name"), str) and m["name"].strip():
                        clean["name"] = " ".join(m["name"].split())[:self.MAX_NAME]
                    if isinstance(m.get("picture"), str) and m["picture"]:
                        clean["picture"] = m["picture"][:500]
                    if clean:
                        self.meta[key] = clean

    def to_cfg(self):
        return {"enabled": self.enabled, "monitor": self.monitor, "chain": self.chain.to_spec(), "preset": self.preset,
                "eq_preset": self.eq_preset, "user": copy.deepcopy(self.user), "meta": copy.deepcopy(self.meta),
                "characters": copy.deepcopy(self.characters)}

    # ---- the grid of voices: favourites, names and pictures
    def display_name(self, key):
        if key in self.characters:
            return self.meta.get(key, {}).get("name") or self.characters[key]["name"]
        name = self.meta.get(key, {}).get("name")
        return name or (key[2:] if key.startswith("★ ") else key)

    def tiles(self):
        """The voices for the grid: [{"key", "name", "fav", "picture", "own"}], favourites first, then the built-in ones, then
        the person's own, each group in its usual order."""
        out = []
        for key in self.all_presets() + list(self.characters):
            m = self.meta.get(key, {})
            out.append({"key": key, "name": self.display_name(key), "fav": bool(m.get("fav")), "picture": m.get("picture", ""),
                        "own": key.startswith("★ ") or key in self.characters, "character": key in self.characters})
        return sorted(out, key=lambda t: not t["fav"])

    def add_character(self, provider, voice, name):
        """Keep a character voice in the grid. Returns its key ('' when it can't be added); adding the same voice again returns the
        key it already has."""
        voice, name = str(voice or ""), " ".join(str(name or "").split())[:self.MAX_NAME]
        if not provider or not voice or not name:
            return ""
        for k, v in self.characters.items():
            if v["provider"] == provider and v["voice"] == voice:
                return k
        if len(self.characters) >= self.MAX_CHARACTERS:
            return ""
        key, n = self.CHAR_PREFIX + name, 2
        while key in self.characters:
            key = f"{self.CHAR_PREFIX}{name} ({n})"
            n += 1
        self.characters[key] = {"provider": provider, "voice": voice, "name": name}
        return key

    def remove_character(self, key):
        if key not in self.characters:
            return False
        del self.characters[key]
        self.meta.pop(key, None)
        return True

    def _set_meta(self, key, field, value):
        if key not in self.all_presets() and key not in self.characters:
            return False
        m = self.meta.setdefault(key, {})
        if value:
            m[field] = value
        else:
            m.pop(field, None)
        if not m:
            del self.meta[key]
        return True

    def set_fav(self, key, fav):
        return self._set_meta(key, "fav", True if fav else None)

    def is_fav(self, key):
        return bool(self.meta.get(key, {}).get("fav"))

    def set_picture(self, key, path):
        """Remember a picture for a voice (an empty path goes back to the drawn one). Returns the picture it replaced."""
        old = self.meta.get(key, {}).get("picture", "")
        return old if self._set_meta(key, "picture", path or None) else None

    def rename(self, key, name):
        """A new name for a voice. For the person's own voices it is the voice's real name (None when it is empty or already
        taken); for the built-in ones only the shown name changes (an empty name brings the old one back)."""
        name = " ".join(str(name).split())[:self.MAX_NAME]
        if key.startswith("★ "):
            old = key[2:]
            if not name or old not in self.user or (name != old and name in self.user):
                return None
            if name != old:
                self.user = {(name if k == old else k): v for k, v in self.user.items()}
                new_key = "★ " + name
                if "★ " + old in self.meta:
                    self.meta[new_key] = self.meta.pop("★ " + old)
                if self.preset == key:
                    self.preset = new_key
            return "★ " + name
        if key in self.characters:
            self._set_meta(key, "name", name if name != self.characters[key]["name"] else None)
            return key
        if key not in VOICE_PRESETS:
            return None
        self._set_meta(key, "name", name if name != key else None)
        return key

    # ---- presets
    def all_presets(self):
        return list(VOICE_PRESETS) + ["★ " + n for n in sorted(self.user, key=str.lower)]

    def load_preset(self, name):
        if name.startswith("★ "):
            spec = self.user.get(name[2:])
            if spec is None:
                return False
        elif name in VOICE_PRESETS:
            spec = preset_spec(name)
        else:
            return False
        self.chain.load(spec)
        self.preset = name
        return True

    def save_user(self, name):
        name = " ".join(str(name).split())[:40]
        if not name:
            return None
        if name not in self.user and len(self.user) >= self.MAX_USER:
            return None
        self.user[name] = self.chain.to_spec()
        self.preset = "★ " + name
        return name

    def delete_user(self, name):
        key = name[2:] if name.startswith("★ ") else name
        if key in self.user:
            del self.user[key]
            self.meta.pop("★ " + key, None)
            if self.preset == "★ " + key:
                self.preset = "Normal (no change)"
            return True
        return False

    # ---- the equalizer (one effect in the chain, made when first needed)
    def eq_node(self, create=False):
        i = self.chain.find("eq")
        if i >= 0:
            return self.chain.nodes[i]
        if not create:
            return None
        node = make_node("eq")
        nodes = list(self.chain.nodes)
        at = 0
        for k, n in enumerate(nodes):
            if n.ID in ("gate", "denoise"):
                at = k + 1
        nodes.insert(at, node)
        self.chain.nodes = nodes
        return node

    def set_eq(self, gains):
        node = self.eq_node(create=True)
        node.set_gains(list(gains))
        return node

    def apply_eq_preset(self, name):
        if name not in EQ_PRESETS:
            return False
        self.eq_preset = name
        if name == "Flat" and self.eq_node() is None:
            return True
        self.set_eq(EQ_PRESETS[name])
        return True
