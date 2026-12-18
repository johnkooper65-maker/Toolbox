import os, sys, math, tempfile, subprocess, time
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
from toolbox_app import recorder_engine as re_, voice_engine as ve, audio_engine as ae, character_engine as ce
FAILS = []
def check(n, c, d=""):
    print(("ok   " if c else "FAIL ") + n + (("  " + str(d)) if (d and not c) else ""))
    if not c: FAILS.append(n)
R = re_.RATE
def sine(f, s, a=0.4): return (a * np.sin(2 * np.pi * f * np.arange(int(R * s)) / R)).astype(np.float32)
def raises(fn):
    try: fn()
    except re_.RecorderError: return True
    return False

p = re_.Project()
i = p.add_track("Take 1", sine(220, 3.0))
check("a track is added", len(p.tracks) == 1 and abs(p.length() - 3.0) < 1e-6 and p.dirty)
# cut / copy / paste / delete
check("copy keeps the track", p.copy(0, 1.0, 2.0) and abs(p.tracks[0].duration - 3.0) < 1e-6 and len(p.clipboard) == R)
check("cut shortens it", p.cut(0, 1.0, 2.0) and abs(p.tracks[0].duration - 2.0) < 1e-6)
check("paste puts it back", p.paste(0, 1.0) and abs(p.tracks[0].duration - 3.0) < 1e-6)
check("delete removes a range", p.delete(0, 0.0, 0.5) and abs(p.tracks[0].duration - 2.5) < 1e-6)
check("an empty selection does nothing", not p.cut(0, 1.0, 1.0) and not p.delete(0, 9.0, 10.0))
check("undo brings the sound back", p.undo() and abs(p.tracks[0].duration - 3.0) < 1e-6)
check("redo repeats the delete", p.redo() and abs(p.tracks[0].duration - 2.5) < 1e-6)
while p.undo(): pass
check("undo all goes back to the start", len(p.tracks) == 0 or abs(p.tracks[0].duration - 3.0) < 1e-6)
p = re_.Project(); p.add_track("A", sine(220, 3.0))
# trim / silence / insert silence / split
check("trim keeps the selection", p.trim_to(0, 1.0, 2.0) and abs(p.tracks[0].duration - 1.0) < 1e-6 and abs(p.tracks[0].offset - 1.0) < 1e-6)
p.undo()
check("silence blanks a range", p.silence(0, 1.0, 2.0) and np.abs(p.tracks[0].data[R:2 * R]).max() == 0 and np.abs(p.tracks[0].data[:R]).max() > 0.3)
p.undo()
check("insert silence lengthens", p.insert_silence(0, 1.0, 0.5) and abs(p.tracks[0].duration - 3.5) < 1e-6)
p.undo()
n = p.split(0, 1.5)
check("split makes two tracks", n == 1 and len(p.tracks) == 2 and abs(p.tracks[0].duration - 1.5) < 1e-6 and abs(p.tracks[1].offset - 1.5) < 1e-6)
check("... that join up to the same length", abs(p.length() - 3.0) < 1e-6)
check("split outside does nothing", p.split(0, 9.0) == -1)
p.undo()
# effects
check("amplify +6 dB doubles", p.amplify(0, None, None, 6.0) > 0 and abs(np.abs(p.tracks[0].data).max() - 0.8) < 0.01)
p.undo()
p.normalize(0, None, None, -1.0)
check("normalize to -1 dB", abs(re_.to_db(np.abs(p.tracks[0].data).max()) + 1.0) < 0.05, re_.to_db(np.abs(p.tracks[0].data).max()))
p.undo()
p.fade_in(0, 0.0, 1.0); d = p.tracks[0].data
check("fade in starts silent and ends full", abs(d[0]) < 1e-3 and np.abs(d[R - 200:R]).max() > 0.35 and np.abs(d[R + 100:R + 300]).max() > 0.39)
p.undo(); p.fade_out(0, 2.0, 3.0); d = p.tracks[0].data
check("fade out ends silent", np.abs(d[-50:]).max() < 0.01 and np.abs(d[:R]).max() > 0.39)
p.undo(); before = p.tracks[0].data.copy(); p.reverse(0, 0.0, 1.0)
check("reverse flips the selection only", np.allclose(p.tracks[0].data[:R], before[:R][::-1]) and np.allclose(p.tracks[0].data[R:], before[R:]))
p.undo()
rng = np.random.RandomState(3)
noisy = (sine(300, 2.0, 0.3) + rng.randn(2 * R).astype(np.float32) * 0.03)
q = re_.Project(); q.add_track("n", noisy)
before = q.stats(0)
q.remove_noise(0, None, None, 80)
check("noise reduction makes it quieter overall", q.stats(0)["rms_db"] < before["rms_db"] - 0.2, (before, q.stats(0)))
check("... same length", len(q.tracks[0].data) == len(noisy))
# speed
q = re_.Project(); q.add_track("s", sine(200, 2.0)); q.change_speed(0, None, None, 2.0)
check("double speed halves the length", abs(q.tracks[0].duration - 1.0) < 0.001)
# cut silence
gap = np.concatenate((sine(300, 1.0), np.zeros(3 * R, dtype=np.float32), sine(300, 1.0)))
q = re_.Project(); q.add_track("g", gap); got = q.cut_silence(0, -45, 0.2)
check("long pauses are shortened", abs(got - 2.8) < 0.1 and abs(q.tracks[0].duration - 2.2) < 0.1, (got, q.tracks[0].duration))
# mixing
m = re_.Project(); m.add_track("a", sine(200, 1.0, 0.3), 0.0); m.add_track("b", sine(400, 1.0, 0.3), 0.5)
mix = m.mixdown()
check("mixdown spans both tracks", abs(len(mix) / R - 1.5) < 0.001)
check("the overlap is louder than either", np.abs(mix[int(.6 * R):int(.9 * R)]).max() > 0.35)
m.set_track(1, mute=True)
check("muted tracks aren't mixed", len(m.mixdown()) == int(1.5 * R) and np.abs(m.mixdown()[R + 10:]).max() == 0.0)
m.set_track(1, mute=False, solo=True)
check("solo plays only that track", np.abs(m.mixdown()[:int(.4 * R)]).max() == 0.0)
m.set_track(1, solo=False, gain=0.0)
check("gain 0 is silent", np.abs(m.mixdown()[R:]).max() == 0.0)
m.set_track(1, gain=1.0)
check("a range of the mix", len(m.mixdown(0.5, 1.0)) == R // 2)
# rename/dup/remove
m.rename_track(0, "Intro"); k = m.duplicate_track(0)
check("rename + duplicate", m.tracks[0].name == "Intro" and m.tracks[k].name == "Intro (copy)" and len(m.tracks) == 3)
check("remove", m.remove_track(k) and len(m.tracks) == 2 and not m.remove_track(9))
# stats
st = m.stats(0)
check("stats", abs(st["peak_db"] - re_.to_db(0.3)) < 0.1 and st["clipped"] == 0 and abs(st["seconds"] - 1.0) < 1e-6)
# peaks
pk = re_.peaks(sine(100, 1.0, 0.5), 50)
check("peaks", len(pk) == 50 and abs(pk.max() - 0.5) < 0.01)
pp = re_.peak_pairs(sine(100, 1.0, 0.5), 20)
check("peak pairs show both sides", pp.shape == (20, 2) and pp[:, 0].min() < -0.4 and pp[:, 1].max() > 0.4)
check("peaks of nothing", len(re_.peaks(np.zeros(0), 10)) == 10)
# voice changer on a track
v = re_.Project(); v.add_track("v", sine(220, 2.0, 0.3))
v.apply_voice(0, None, None, preset="Chipmunk")
chk = ve.detect_pitch(v.tracks[0].data[R:R + 2048])
check("the voice changer changes the track (chipmunk is higher)", chk > 300 and abs(v.tracks[0].duration - 2.0) < 1e-6, chk)
v.undo()
v.apply_voice(0, 0.5, 1.0, preset="Robot")
check("only the selection changes", np.allclose(v.tracks[0].data[:int(.4 * R)], sine(220, 2.0, 0.3)[:int(.4 * R)]) and len(v.tracks[0].data) == 2 * R)
check("an unknown voice is refused", raises(lambda: v.apply_voice(0, None, None, preset="Nope")))
v.undo()
v.apply_voice(0, None, None, preset="Autotune (hard, pop)")
check("autotune works on a track", np.isfinite(v.tracks[0].data).all() and len(v.tracks[0].data) == 2 * R)
# converted copy on a new track
v.undo()
j = v.add_converted(0, None, None, sine(330, 2.0), "Autotune")
check("a converted copy goes on a new track", j == 1 and len(v.tracks) == 2 and v.tracks[1].name == "Track".replace("Track", "v") + " (Autotune)")
# files
tmp = tempfile.mkdtemp()
w = os.path.join(tmp, "x.wav"); re_.write_wav(w, sine(440, 1.0))
got = re_.decode_file(w)
check("wav round trip", abs(len(got) / R - 1.0) < 0.001 and abs(np.abs(got).max() - 0.4) < 0.01)
# a 44.1k stereo wav is resampled
import wave
w2 = os.path.join(tmp, "st.wav")
with wave.open(w2, "wb") as f:
    f.setnchannels(2); f.setsampwidth(2); f.setframerate(44100)
    t = (np.sin(2 * np.pi * 440 * np.arange(44100) / 44100) * 12000).astype("<i2")
    f.writeframes(np.repeat(t[:, None], 2, axis=1).tobytes())
got = re_.decode_file(w2)
check("stereo 44.1k is mono 48k", abs(len(got) - R) <= 2 and abs(ve.detect_pitch(got[:2048]) - 440) < 5, len(got))
check("a missing file is explained", raises(lambda: re_.decode_file(os.path.join(tmp, "no.wav"))))
bad = os.path.join(tmp, "bad.mp3"); open(bad, "wb").write(b"not sound at all")
ff = re_.find_ffmpeg()
check("ffmpeg exists here", bool(ff))
check("a broken file is explained", raises(lambda: re_.decode_file(bad, ff)))
# export formats
e = re_.Project(); e.add_track("e", sine(440, 1.0, 0.5))
for fmt in ("wav", "mp3", "flac", "ogg", "m4a"):
    out = os.path.join(tmp, "out." + fmt)
    try:
        e.export(out); ok = os.path.getsize(out) > 500
        back = re_.decode_file(out, ff)
        ok = ok and abs(len(back) / R - 1.0) < 0.1 and abs(ve.detect_pitch(back[4000:6048]) - 440) < 8
    except Exception as ex:
        ok = False; print(ex)
    check(f"export {fmt} and read it back", ok)
check("export of nothing is refused", raises(lambda: re_.Project().export(os.path.join(tmp, "n.wav"))))
check("an unknown format is refused", raises(lambda: e.export(os.path.join(tmp, "n.xyz"))))
hot = re_.Project(); hot.add_track("h", sine(100, 1.0, 0.9)); hot.add_track("h2", sine(100, 1.0, 0.9))
ho = os.path.join(tmp, "hot.wav"); hot.export(ho)
check("a too-loud mix is brought back, not clipped", np.abs(re_.decode_file(ho)).max() <= 1.0 and np.abs(re_.decode_file(ho)).max() > 0.95)
# project save / open
pj = os.path.join(tmp, "a.tbxaud")
m.save(pj)
b = re_.Project.load(pj)
check("project round trip", [t.name for t in b.tracks] == [t.name for t in m.tracks] and np.allclose(b.tracks[1].data, m.tracks[1].data)
      and abs(b.tracks[1].offset - 0.5) < 1e-9 and not m.dirty)
open(os.path.join(tmp, "junk.tbxaud"), "wb").write(b"zzz")
check("a junk project is refused", raises(lambda: re_.Project.load(os.path.join(tmp, "junk.tbxaud"))))
# recording with a fake backend
class Dev: name, channels, rate, index = "Fake mic", 2, 44100, 1
class Handle:
    def __init__(s): s.closed = False
    def close(s): s.closed = True
    def write(s, d): s.wrote = getattr(s, "wrote", 0) + len(d); time.sleep(0.0)
class Back:
    def __init__(s): s.h = Handle(); s.cb = None; s.played = []
    def open_capture(s, dev, cb, frames): s.cb = cb; return s.h
    def open_playback(s, dev, frames):
        s.out = Handle(); return s.out
b = Back(); rec = re_.Recorder(b, Dev())
rec.start()
tone = (np.sin(2 * np.pi * 440 * np.arange(44100) / 44100) * 9000).astype("<i2")
b.cb(np.repeat(tone[:, None], 2, axis=1).tobytes())
check("recording counts seconds", abs(rec.seconds - 1.0) < 0.01 and rec.level > 0.2)
rec.pause(True); b.cb(np.repeat(tone[:, None], 2, axis=1).tobytes())
check("paused sound is not kept", abs(rec.seconds - 1.0) < 0.01)
rec.pause(False)
data = rec.stop()
check("stop gives the sound at 48 kHz mono", abs(len(data) / R - 1.0) < 0.01 and b.h.closed and abs(ve.detect_pitch(data[:2048]) - 440) < 5)
check("sound after stop is ignored", (b.cb(np.repeat(tone[:, None], 2, axis=1).tobytes()) is None) and rec.seconds == 0)
class Bad(Back):
    def open_capture(s, *a): raise OSError("busy")
check("a microphone that can't open is explained", raises(lambda: re_.Recorder(Bad(), Dev()).start()))
# playing
class Out: name, channels, rate, index = "Fake out", 2, 48000, 2
pl = re_.Player(b, Out()); ended = []
pl.on_end = lambda: ended.append(1)
pl.play(sine(300, 0.5), 0.1)
for _ in range(100):
    if not pl.playing: break
    time.sleep(0.02)
check("playing finishes and says so", not pl.playing and ended and b.out.closed and b.out.wrote > 4 * 48000 * 0.35, getattr(b.out, "wrote", 0))
pl.play(sine(300, 5.0)); time.sleep(0.05); pl.stop()
check("stop ends playing early", not pl.playing and not pl.error)
check("nothing to play from the end", pl.play(sine(300, 0.5), 5.0) is False)
# RVC convert with a fake provider
class FakeRvc:
    def change(self, vid, wav):
        # echo back a wav at 24 kHz, an octave up
        import io, wave as w
        buf = io.BytesIO()
        with w.open(buf, "wb") as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000)
            f.writeframes((np.sin(2 * np.pi * 440 * np.arange(24000) / 24000) * 9000).astype("<i2").tobytes())
        return buf.getvalue(), "audio"
out = re_.rvc_convert(sine(220, 1.0), "voice.pth", FakeRvc())
check("RVC conversion returns 48 kHz mono", abs(len(out) / R - 1.0) < 0.01 and abs(ve.detect_pitch(out[:2048]) - 440) < 6)
class BadRvc:
    def change(self, vid, wav): raise ce.CharError("No engine installed")
check("an RVC problem is explained", raises(lambda: re_.rvc_convert(sine(220, 1.0), "v.pth", BadRvc())))
check("too short for RVC", raises(lambda: re_.rvc_convert(sine(220, 0.05), "v.pth", FakeRvc())))

# a converted version silences the old sound, so only one voice plays
w = re_.Project(); w.add_track("V", sine(220, 3.0))
j = w.add_converted(0, None, None, sine(330, 3.0), "Autotune")
check("converting a whole track mutes the original", w.tracks[0].mute and not w.tracks[j].mute and j == 1)
mx = w.mixdown(); seg = mx[48000:48000 + 4800]
check("the mix then holds only the new version", abs(float(np.sqrt(np.mean(seg ** 2))) - float(np.sqrt(np.mean(sine(330, 3.0)[48000:48000 + 4800] ** 2)))) < 0.01)
w.undo(); check("undo brings back the original unmuted and removes the new track", len(w.tracks) == 1 and not w.tracks[0].mute)
w = re_.Project(); w.add_track("V", sine(220, 3.0))
w.add_converted(0, 1.0, 2.0, sine(330, 1.0), "x")
check("converting a piece silences that piece in the original", np.abs(w.tracks[0].data[48000 + 100:96000 - 100]).max() == 0 and np.abs(w.tracks[0].data[:40000]).max() > 0 and not w.tracks[0].mute)
print("FAILS:", FAILS)
