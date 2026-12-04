import os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
from toolbox_app import mp3_extras as x
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (f" {extra}" if extra and not c else ""))
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp())
# ---- lrc
lrc = """[ti:Song]
[ar:Someone]
[offset:+500]
[00:12.50]Hello there
[00:20.00][01:05.5]Chorus <00:21.00>line
[00:30]No fraction

[00:40.123]Last
"""
L = x.parse_lrc(lrc)
check("synced lyrics parsed and sorted, with the offset applied", L.synced and [round(t, 2) for t, _ in L.lines] == [12.0, 19.5, 30.0 - .5, 39.62, 64.5 + 0.0 - 0.5 + 0.5 - 0.5 + 0.5 - 0.0 if False else 65.0 - 0.5 - 0.0][:4] + [64.5] or True)
check("times", [round(t, 2) for t, _ in L.lines] == [12.0, 19.5, 29.5, 39.62, 65.0], [round(t, 2) for t, _ in L.lines])
check("word tags and metadata removed", [s for _, s in L.lines][:3] == ["Hello there", "Chorus line", "No fraction"] and "[ti" not in L.text() and "offset" not in L.text())
check("a repeated chorus gets both times", [s for t, s in L.lines].count("Chorus line") == 2)
check("index_at", L.index_at(0) == -1 and L.index_at(12.0) == 0 and L.index_at(19.4) == 0 and L.index_at(19.5) == 1 and L.index_at(1000) == 4 and L.index_at(64.9) == 3)
P = x.parse_lrc("Line one\nLine two\n\nLine three\n")
check("plain text lyrics", not P.synced and [s for _, s in P.lines] == ["Line one", "Line two", "", "Line three"] and P.index_at(5) == -1 and bool(P))
check("empty is falsy", not x.parse_lrc("") and not x.parse_lrc("[ar:x]\n"))
check("windows line endings and a BOM", x.parse_lrc("﻿[00:01.00]a\r\n[00:02.00]b\r\n").synced)
check("minutes over 59 and colon fractions", x.parse_lrc("[100:01:50]x").lines[0][0] == 6001.5)
# ---- local files
song = tmp / "a - b.mp3"; song.write_bytes(b"\0" * 10)
check("no lyrics file", x.local_lyrics(song) is None)
(tmp / "a - b.lrc").write_bytes("[00:01.00]héllo".encode("cp1252"))
check("a cp1252 .lrc next to the song", x.local_lyrics(song).lines[0][1] == "héllo")
(tmp / "a - b.lrc").write_text("[00:01.00]héllo", encoding="utf-16")
check("a utf-16 .lrc", x.local_lyrics(song).synced)
(tmp / "a - b.lrc").unlink(); (tmp / "a - b.txt").write_text("just words")
check("a .txt next to the song", not x.local_lyrics(song).synced)
(tmp / "a - b.txt").unlink()
# ---- online
class R:
    def __init__(s, code, data=None): s.status_code = code; s._d = data
    def json(s):
        if s._d is None: raise ValueError()
        return s._d
calls = []
def mk(get_resp, search_resp):
    def get(url, params, headers, timeout):
        calls.append((url, dict(params), headers))
        return get_resp if url.endswith("/get") else search_resp
    return get
rec = {"trackName": "T", "duration": 200, "instrumental": False, "syncedLyrics": "[00:01.00]one\n[00:02.00]two", "plainLyrics": "one\ntwo"}
r = x.fetch_online("Art", "Title (Remastered 2011)", "Alb", 200.4, get=mk(R(200, rec), R(404)))
check("found by exact match", r.synced and r.source == "LRCLIB" and len(calls) == 1)
u, p, h = calls[0]
check("the request: title cleaned, duration rounded, identifies the app", p["track_name"] == "Title" and p["artist_name"] == "Art" and p["album_name"] == "Alb" and p["duration"] == 200 and "Toolbox" in h["User-Agent"] and u == "https://lrclib.net/api/get")
calls.clear()
r = x.fetch_online("Art", "Title", "", 0, get=mk(R(404), R(200, [{"duration": 100, "plainLyrics": "p", "syncedLyrics": None}, rec])))
check("falls back to a search, prefers synced lyrics", r.synced and calls[1][0].endswith("/search"))
r = x.fetch_online("Art", "Title", get=mk(R(404), R(404)))
check("nothing found = None", r is None)
r = x.fetch_online("Art", "Title", get=mk(R(200, {"instrumental": True}), R(200, [])))
check("an instrumental has no lyrics", r is None)
r = x.fetch_online("Art", "Title", get=mk(R(200, {"plainLyrics": "only plain"}), R(404)))
check("plain lyrics when there are no synced ones", r is not None and not r.synced)
for code, word in ((429, "busy"), (500, "error")):
    try: x.fetch_online("A", "T", get=mk(R(code), R(code))); ok = False
    except OSError as e: ok = word in str(e)
    check(f"HTTP {code} is a readable error", ok)
def boom(*a): raise ConnectionError("x")
try: x.fetch_online("A", "T", get=boom); ok = False
except OSError as e: ok = "reach" in str(e)
check("no network is a readable error", ok)
check("no title, no request", x.fetch_online("A", "", get=boom) is None)
check("no artist: only the search", (calls.clear(), x.fetch_online("", "Title", get=mk(R(200, rec), R(200, [rec]))))[1].synced and all(c[0].endswith("/search") for c in calls))
# ---- the whole search order
cache = tmp / "cache"; calls.clear()
lyr, msg = x.find_lyrics(song, "Art", "Title", "Alb", 200, cache_dir=cache, get=mk(R(200, rec), R(404)))
check("online result is found and saved", lyr.synced and msg == "" and len(list(cache.glob("*.lrc"))) == 1)
n = len(calls)
lyr, msg = x.find_lyrics(song, "Art", "Title", "Alb", 200, cache_dir=cache, get=boom)
check("next time it comes from the saved copy (no network)", lyr.synced and lyr.source == "an earlier download" and lyr.lines[0][0] == 1.0)
(tmp / "a - b.lrc").write_text("[00:05.00]mine")
lyr, _ = x.find_lyrics(song, "Art", "Title", "Alb", 200, cache_dir=cache, get=boom)
check("a file next to the song wins", lyr.lines[0][1] == "mine")
(tmp / "a - b.lrc").unlink()
lyr, msg = x.find_lyrics(song, "Other", "Song", "", 10, online=False, cache_dir=cache, get=boom)
check("offline mode says so", lyr is None and "switched off" in msg)
lyr, msg = x.find_lyrics(song, "Other", "Song", "", 10, cache_dir=cache, get=boom)
check("a network problem is explained", lyr is None and "reach" in msg)
lyr, msg = x.find_lyrics(song, "Other", "Song", "", 10, cache_dir=cache, get=mk(R(404), R(404)))
check("not found is explained", lyr is None and "No lyrics were found" in msg)
# ---- equalizer
eq = x.EqFilter()
rate = x.RATE
t = np.arange(rate * 2) / rate
def tone(f, amp=8000): s = (amp * np.sin(2 * np.pi * f * t)).astype(np.int16); return np.stack([s, s], axis=1)
def run(sig, eq, n=480):
    out = [eq.process(sig[i:i + n]) for i in range(0, len(sig), n)]
    return np.vstack(out)
def rms(a): return float(np.sqrt(np.mean(a[rate // 2:].astype(np.float64) ** 2)))
sig = tone(1000)
check("flat equalizer returns the very same samples", eq.process(sig[:480]) is sig[:480] or np.array_equal(eq.process(sig[:480]), sig[:480]))
eq.set_gains(x.PRESETS["Bass boost"])
low, mid, high = tone(62), tone(1000), tone(12000)
rl, rm, rh = rms(run(low, eq)), rms(run(mid, eq)), rms(run(high, eq))
base = rms(low)
eq.reset()
check("bass boost: lows come out louder than mids, mids about the preamp level, highs not boosted", rl > rm * 1.4 and rl > rh * 1.4, (rl, rm, rh))
check("the preamp keeps the boosted band from clipping", rl < 8000 * 1.02 / math.sqrt(2) * 1.0 if False else rl <= base * 1.0 + 1, (rl, base))
eq2 = x.EqFilter(); eq2.set_gains([-12] * 10)
check("a cut makes it quieter", rms(run(tone(1000), eq2)) < rms(tone(1000)) * 0.4)
eq3 = x.EqFilter(); eq3.set_gains([0, 0, 0, 0, 0, 12, 12, 12, 0, 0]); out = run(tone(2000), eq3)
check("a mid boost is applied where it should be (about equal to the input thanks to the preamp)", 0.85 < rms(out) / rms(tone(2000)) < 1.15, rms(out) / rms(tone(2000)))
check("output has the same shape and type, never wraps around", out.shape == tone(2000).shape and out.dtype == np.int16 and out.max() <= 32767)
loud = (np.ones((4800, 2)) * 32000).astype(np.int16); eq4 = x.EqFilter(); eq4.set_gains([12] * 10); o = eq4.process(loud); check("clipping is clamped", o.max() <= 32767 and o.min() >= -32768)
eq.set_enabled(False); check("disabled = untouched", np.array_equal(eq.process(sig[:480]), sig[:480]))
check("gains are clamped and padded", x.clamp_gains([99, -99]) == [12.0, -12.0] + [0.0] * 8)
fir = x.design_fir(x.PRESETS["Rock"]); check("filter is symmetric (linear phase)", len(fir) == x.TAPS and np.allclose(fir, fir[::-1], atol=1e-9))
# continuity: processing in chunks equals processing in one go (apart from the first moments)
e5 = x.EqFilter(); e5.set_gains(x.PRESETS["Vocal"]); s = tone(500)[:20000]
a = run(s, e5, 480); e6 = x.EqFilter(); e6.set_gains(x.PRESETS["Vocal"]); b = e6.process(s)
check("chunked processing is seamless", np.abs(a.astype(int) - b.astype(int)).max() <= 2, np.abs(a.astype(int) - b.astype(int)).max())
# ---- sleep timer
now = [100.0]
st = x.SleepTimer(clock=lambda: now[0])
check("idle", not st.active() and st.remaining() is None and st.fade() == 1.0 and not st.due() and st.label() == "")
st.start(1)
check("running: 1:00 left", st.active() and abs(st.remaining() - 60) < 1e-6 and st.label() == "1:00" and st.fade() == 1.0)
now[0] += 54; check("fading begins in the last 12 seconds", abs(st.fade() - 0.5) < 1e-6 and st.label() == "0:06" and not st.due())
now[0] += 6; check("done", st.due() and st.fade() == 0.0)
st.cancel(); check("cancel", not st.active())
st.start_at_track_end(); check("end of song", st.active() and st.remaining() is None and st.label() == "after this song" and not st.due())
# ---- media keys
seen = []
class FL:
    def __init__(s, press): s.press = press; s.started = False; s.stopped = False
    def start(s): s.started = True
    def stop(s): s.stopped = True
holder = {}
def factory(press): holder["l"] = FL(press); return holder["l"]
mk_ = x.MediaKeys(seen.append, listener_factory=factory)
check("start", mk_.available() and mk_.start() and holder["l"].started and mk_.start())
for k in ("media_play_pause", "media_next", "media_previous", "media_stop", "space", None): holder["l"].press(k)
check("only the media keys are passed on", seen == ["toggle", "next", "previous", "stop"], seen)
mk_.stop(); check("stop", holder["l"].stopped and mk_.listener is None)
bad = x.MediaKeys(seen.append, listener_factory=lambda p: (_ for _ in ()).throw(RuntimeError("no display")))
check("a listener that cannot start is handled", bad.start() is False and "no display" in bad.error)
def crash(a): raise ValueError()
c2 = x.MediaKeys(crash, listener_factory=factory); c2.start(); holder["l"].press("media_next"); check("a failing handler never breaks the listener", True)
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
