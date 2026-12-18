import os, sys, math
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
from toolbox_app import voice_engine as ve
FAILS = []
def check(n, c, d=""):
    print(("ok   " if c else "FAIL ") + n + (("  " + str(d)) if (d and not c) else ""))
    if not c: FAILS.append(n)

R = ve.RATE
def voice(f, secs=1.5, glide=None):
    t = np.arange(int(R * secs)) / R
    ph = 2 * np.pi * np.cumsum((f if glide is None else glide(t)) * np.ones_like(t)) / R
    return (0.3 * np.sin(ph) + 0.15 * np.sin(2 * ph) + 0.08 * np.sin(3 * ph)).astype(np.float32)
def pitch_of(y):
    return ve.detect_pitch(y[-4096:][-2048:])

# detector
for f in (110, 220, 440, 330.5):
    check(f"detect {f} Hz", abs(ve.detect_pitch(voice(f, .5)[-2048:]) - f) / f < 0.01, ve.detect_pitch(voice(f, .5)[-2048:]))
check("silence has no pitch", ve.detect_pitch(np.zeros(2048)) == 0.0)
check("noise has no pitch", ve.detect_pitch(np.random.RandomState(1).randn(2048) * 0.1) == 0.0)
# snapping
check("snap any note", ve.snap_note(60.4, -1, "") == 60.0 and ve.snap_note(60.6, -1, "") == 61.0)
check("snap C major: C# goes to C or D", ve.snap_note(61.1, 0, "Major") in (60.0, 62.0))
check("snap C major keeps E", ve.snap_note(64.2, 0, "Major") == 64.0)
check("snap pentatonic avoids F", ve.snap_note(65.0, 0, "Major pentatonic") in (64.0, 67.0))
check("snap A minor G", ve.snap_note(67.3, 9, "Minor") == 67.0)

# a slightly sharp A3 is pulled to 220 Hz
f_sharp = 220 * 2 ** (0.35 / 12)
node = ve.make_node("autotune", speed=100)
y = node.process_all(voice(f_sharp)) if hasattr(node, "process_all") else None
ch = ve.VoiceChain([{"fx": "autotune", "p": {"speed": 100}}])
y = ch.process_all(voice(f_sharp))
f = pitch_of(y)
check("hard autotune lands on the note", abs(f - 220) / 220 < 0.006, f)
check("... the sound is the same length and loud enough", len(y) == len(voice(f_sharp)) and np.abs(y[-9600:]).max() > 0.1)
# flat note is raised
f_flat = 261.63 * 2 ** (-0.4 / 12)
f = pitch_of(ve.VoiceChain([{"fx": "autotune", "p": {"speed": 100}}]).process_all(voice(f_flat)))
check("a flat note is raised to C4", abs(f - 261.63) / 261.63 < 0.006, f)
# gentle speed corrects only part way within a short time, hard speed fully
short = voice(f_sharp, .25)
g = pitch_of(ve.VoiceChain([{"fx": "autotune", "p": {"speed": 10}}]).process_all(short))
h = pitch_of(ve.VoiceChain([{"fx": "autotune", "p": {"speed": 100}}]).process_all(short))
check("slow correction is slower than hard", abs(g - 220) > abs(h - 220), (g, h))
# key: C major, a note between C# and D goes to D (or C): it must be a scale note
f_cs = 440 * 2 ** ((61.2 - 69) / 12)
f = pitch_of(ve.VoiceChain([{"fx": "autotune", "p": {"speed": 100, "key": "C", "scale": "Major"}}]).process_all(voice(f_cs)))
midi = 69 + 12 * math.log2(f / 440)
check("in C major the output is a scale note", abs(midi - round(midi)) < 0.1 and round(midi) % 12 in (0, 2, 4, 5, 7, 9, 11), midi)
# amount 0 leaves the pitch alone
f = pitch_of(ve.VoiceChain([{"fx": "autotune", "p": {"speed": 100, "amount": 0}}]).process_all(voice(f_sharp)))
check("amount 0 keeps the original pitch", abs(f - f_sharp) / f_sharp < 0.006, f)
# silence and noise pass through without breaking
ch = ve.VoiceChain([{"fx": "autotune"}])
z = ch.process_all(np.zeros(R // 2, dtype=np.float32))
check("silence stays silent", np.abs(z).max() < 1e-4 and ch.errors == 0)
n = ch.process_all((np.random.RandomState(2).randn(R // 2) * 0.1).astype(np.float32))
check("noise doesn't crash or blow up", ch.errors == 0 and np.isfinite(n).all() and np.abs(n).max() <= 1.0)
# the presets exist, load and run
for name in ("Autotune", "Autotune (hard, pop)"):
    check(f"preset {name} listed", name in ve.preset_names())
    spec = ve.preset_spec(name)
    ch = ve.VoiceChain(spec)
    out = ch.process_all(voice(f_sharp, .6))
    check(f"preset {name} runs", ch.errors == 0 and np.isfinite(out).all() and len(ch.nodes) == len(spec), ch.last_error)
check("the node round-trips through to_spec", ve.VoiceChain(ve.VoiceChain(ve.preset_spec("Autotune")).to_spec()).nodes[0].p["speed"] == 85)
check("a wrong key name falls back", ve.make_node("autotune", key="H").p["key"] == "Any note")
# realtime: 10 ms blocks fast enough (well under realtime on this machine)
import time
ch = ve.VoiceChain(ve.preset_spec("Autotune"))
x = voice(f_sharp, 2.0); t0 = time.time(); ch.process_all(x); el = time.time() - t0
check("faster than real time", el < 1.2, el)
print("FAILS:", FAILS)
