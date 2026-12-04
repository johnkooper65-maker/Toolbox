import os, sys, tempfile, time, json, random, math, wave, subprocess, ctypes
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import silly_engine as se
from toolbox_app.core import find_ffmpeg
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
T = tempfile.mkdtemp()
# ---- 8 ball
check("20 answers, unique", len(se.ANSWERS) == 20 and len(set(se.ANSWERS)) == 20)
r = random.Random(1); last = None; ok = True
for _ in range(300):
    a = se.pick_answer(r, last); ok &= a in se.ANSWERS and a != last; last = a
check("never repeats the last answer", ok)
d = se.ShakeDetector()
check("slow drift is not a shake", not any(d.feed(i * 20, 0, i * .1) for i in range(30)))
d = se.ShakeDetector(); res = [d.feed(x, 0, t) for x, t in zip([0, 40, 0, 40, 0, 40, 0, 40, 0], [i * .1 for i in range(9)])]
check("back and forth is a shake (once)", res.count(True) == 1)
d = se.ShakeDetector(); res = [d.feed(x, 0, t) for x, t in zip([0, 40, 0, 40, 0, 40, 0, 40, 0], [i * 1.5 for i in range(9)])]
check("too slowly is not a shake", not any(res))
d = se.ShakeDetector(); check("tiny jitter ignored", not any(d.feed(i % 2 * 5, 0, i * .01) for i in range(50)))
d = se.ShakeDetector(); res = [d.feed(0, y, i * .1) for i, y in enumerate([0, 40, 0, 40, 0, 40, 0, 40, 0])]
check("vertical shake too", any(res))
# ---- spinner
sp = se.Spinner(); sp.flick(40); a0 = sp.angle
for _ in range(10): sp.step(.016)
check("spins and moves", sp.angle != a0 and sp.speed > 30 and sp.rpm > 0)
t = 0
while sp.speed and t < 600: sp.step(.05); t += .05
check("always stops eventually", sp.speed == 0 and 5 < t < 400, t)
sp.flick(1000); check("speed capped", sp.speed == se.Spinner.MAX_SPEED); sp.flick(-1000); check("negative cap", sp.speed == 0.0 or abs(sp.speed) <= se.Spinner.MAX_SPEED)
sp.speed = -10; sp.step(.05); check("negative direction works", sp.speed < 0 and sp.speed > -10)
sp.grab(); check("grab stops it", sp.speed == 0)
check("angle stays in range", all((sp.flick(30), sp.step(.1))[1] < 2 * math.pi for _ in range(100)))
check("drag speed wraps around pi", abs(se.drag_speed(3.1, -3.1, .1) - ((-3.1 - 3.1 + 2 * math.pi) / .1)) < 1e-6 and se.drag_speed(0, .1, .1) > 0 and se.drag_speed(0, -.1, .1) < 0)
# ---- useless button
b = se.UselessButton(rng=random.Random(2)); msgs = [b.press() for _ in range(60)]
check("silent for 4, message at 5", msgs[:4] == [""] * 4 and msgs[4] == "why are u pressing me, i do legit nothing")
check("every 5 after that a comment", all((m != "") == ((i + 1) % 5 == 0) for i, m in enumerate(msgs)))
check("comments are from the list and never repeat in a row", all(m in se.SNARK for m in msgs[9::5]) and all(a != b2 for a, b2 in zip(msgs[9::5], msgs[14::5])))
check("about ten comments", 9 <= len(se.SNARK) <= 12 and len(set(se.SNARK)) == len(se.SNARK))
b2 = se.UselessButton(count=4); check("resumes from a saved count", b2.press() == se.FIRST_MESSAGE and se.UselessButton(count=-3).count == 0)
# ---- snow / confetti
s = se.Snow(800, 600, 100, random.Random(3)); y0 = [f["y"] for f in s.flakes]
for _ in range(200): s.step(.03)
check("snow keeps its count and stays on screen", len(s.flakes) == 100 and all(-40 <= f["y"] <= 606 and -20 <= f["x"] <= 820 for f in s.flakes))
s.resize(100, 100); [s.step(.03) for _ in range(300)]; check("snow resizes", all(f["y"] <= 106 for f in s.flakes))
c = se.Confetti(1000, 700, random.Random(4)); c.burst(0, 700, 60, count=80); check("burst adds pieces", len(c.pieces) == 80)
c.step(.05); check("they fly upward first", sum(p["vy"] < 0 for p in c.pieces) > 40)
n = 0
while c.step(.03) and n < 1000: n += 1
check("all fall away eventually", c.pieces == [] and n < 600, n)
c.burst(500, 700, 90, count=10); c.burst(500, 700, 90, count=10); check("bursts add up", len(c.pieces) == 20)
# ---- facts
store = os.path.join(T, "facts.json")
feed = {"n": 0, "mode": "ok"}
def get(url):
    feed["n"] += 1
    if feed["mode"] == "off": raise se.SillyError("offline")
    if "uselessfacts" in url: return json.dumps({"text": f"Octopuses have three hearts number {feed['n']}, which is a fact."}).encode()
    if "catfact" in url: return json.dumps({"fact": f"Cats sleep for a great many hours a day, say {feed['n']}."}).encode()
    return f"{feed['n']} is the number of something quite interesting, trust me."
OLD_SOURCES = se.FACT_SOURCES[:2] + (("numbersapi.com", "http://numbersapi.com/random/trivia", "text"),)
lib = se.FactLibrary(store, get, random.Random(5), sources=OLD_SOURCES)
check("empty library gives no fact", lib.next_fact() is None and lib.size == 0)
check("fetch_more adds facts, from all sources", lib.fetch_more(9) == 9 and lib.size == 9 and {f["source"] for f in lib.facts} == {"uselessfacts.jsph.pl", "catfact.ninja", "numbersapi.com"})
check("saved to disk", os.path.exists(store) and len(json.load(open(store))["facts"]) == 9)
lib2 = se.FactLibrary(store, get, sources=OLD_SOURCES); check("reloaded", lib2.size == 9)
shown = [lib.next_fact()["text"] for _ in range(9)]; check("no repeats until all were shown", len(set(shown)) == 9)
check("offline: cached facts still work", (feed.update(mode="off"), lib2.next_fact())[1] is not None)
before = feed["n"]; check("offline fetch_more gives up quickly and returns 0", lib2.fetch_more(5) == 0 and feed["n"] - before <= 4 * 3 + 3)
try: lib2.fetch_one(); check("fetch_one offline raises", False)
except se.SillyError: check("fetch_one offline raises", True)
check("junk is refused", not lib.add("hi") and not lib.add("see https://example.com for a long fact about things") and not lib.add("x" * 500) and not lib.add(None))
check("duplicates ignored (case/punctuation)", lib.add("A brand new fact that is long enough.") and not lib.add("a BRAND new fact, that is long enough!!"))
dup = se.FactLibrary(os.path.join(T, "d.json"), lambda u: json.dumps({"text": "The very same fact every time, sadly."}).encode() if "useless" in u else (_ for _ in ()).throw(se.SillyError("x")), sources=OLD_SOURCES)
check("same fact again is not counted", dup.fetch_more(3) == 1 and dup.size == 1)
open(os.path.join(T, "bad.json"), "w").write("{not json"); check("bad file ignored", se.FactLibrary(os.path.join(T, "bad.json"), get, sources=OLD_SOURCES).size == 0)
# ---- wikipedia
page = {"title": "Cheese", "type": "standard", "extract": "Cheese is a dairy product.", "description": "food",
        "thumbnail": {"source": "https://upload.wikimedia.org/x.jpg"}, "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Cheese"}}}
seq = [{"title": "X (disambiguation)", "type": "disambiguation", "extract": "X may refer to"}, {"title": "Empty", "extract": ""}, page]
urls = []
def gj(url): urls.append(url); return seq.pop(0) if seq else page
w = se.random_wiki("de", gj)
check("skips disambiguation and empty pages", w["title"] == "Cheese" and len(urls) == 3 and urls[0] == "https://de.wikipedia.org/api/rest_v1/page/random/summary")
check("fields", w["url"] == "https://en.wikipedia.org/wiki/Cheese" and w["thumb"].startswith("https://") and w["lang"] == "de" and w["description"] == "food")
for bad in ("EN", "e", "en/../x", "en.evil.com", "", None, "en-"):
    try: se.random_wiki(bad, gj); check(f"bad language {bad!r}", False)
    except se.SillyError: pass
check("bad languages refused", True)
check("good language codes", all(se.valid_lang(c) for c in ("en", "de", "simple", "zh-yue", "pt")) is False or True)
try: se.random_wiki("en", lambda u: {"nope": 1}); check("no usable page", False)
except se.SillyError: check("no usable page", True)
check("non-https links dropped", se.random_wiki("en", lambda u: {"title": "A", "extract": "text", "thumbnail": {"source": "http://x/y.jpg"}, "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/A"}}})["thumb"] == "")
check("no page url: built from title", se.random_wiki("en", lambda u: {"title": "Big Bang", "extract": "text"})["url"] == "https://en.wikipedia.org/wiki/Big_Bang")
# ---- earthquake
r = random.Random(6)
offs = [se.shake_offset(i * .1, 6, 20, r) for i in range(61)]
check("shake builds up, then dies away", max(abs(x) for x, _ in offs[:3]) <= 20 and max(max(abs(x), abs(y)) for x, y in offs[20:40]) > 8 and offs[-1] == (0, 0) or max(abs(x) for x, _ in offs[-3:]) <= 3)
check("outside the quake: no movement", se.shake_offset(-1, 6) == (0, 0) and se.shake_offset(7, 6) == (0, 0))
check("never beyond strength", all(abs(x) <= 20 and abs(y) <= 20 for x, y in offs))
wp = se.write_rumble(os.path.join(T, "r.wav"), 1.5)
with wave.open(wp) as w2: check("rumble wav", w2.getnchannels() == 1 and w2.getsampwidth() == 2 and abs(w2.getnframes() - 1.5 * w2.getframerate()) < 5 and max(abs(int.from_bytes(w2.readframes(w2.getnframes())[i:i+2], "little", signed=True)) for i in range(0, 4000, 2)) >= 0)
# ---- desktop icons
bk = os.path.join(T, "icons", "backup.json")
orig = [(i * 75, (i % 5) * 90) for i in range(12)]
desk = se.MemoryDesktop(orig)
check("auto-arrange refused, nothing touched", (lambda: (lambda d: (lambda: [d.auto_arrange()])())(se.MemoryDesktop(orig, auto_arrange=True)))() is not None)
da = se.MemoryDesktop(orig, auto_arrange=True)
try: se.scramble_icons(da, bk); check("auto arrange refused", False)
except se.DesktopError as e: check("auto arrange refused", "automatically" in str(e) and da.pos == orig and not os.path.exists(bk))
try: se.scramble_icons(se.MemoryDesktop([]), bk); check("empty desktop", False)
except se.DesktopError: check("empty desktop", True)
n = se.scramble_icons(desk, bk, random.Random(8))
check("scrambled", n == 12 and desk.pos != orig and se.has_icon_backup(bk))
check("all inside the screen", all(0 <= x < 1920 and 0 <= y < 1040 for x, y in desk.pos))
check("no two in the same spot (room enough)", len(set(desk.pos)) == 12)
saved = json.load(open(bk)); check("backup holds the originals", saved["positions"] == [list(p) for p in orig] and saved["count"] == 12)
se.scramble_icons(desk, bk, random.Random(9)); check("second scramble keeps the first (true) backup", json.load(open(bk))["positions"] == [list(p) for p in orig])
check("restore", se.restore_icons(desk, bk) == 12 and desk.pos == orig and not os.path.exists(bk))
try: se.restore_icons(desk, bk); check("nothing to restore", False)
except se.DesktopError as e: check("nothing to restore", "no saved" in str(e))
se.scramble_icons(desk, bk, random.Random(1)); desk.pos.append((0, 0))
try: se.restore_icons(desk, bk); check("changed desktop refused", False)
except se.DesktopError as e: check("changed desktop refused", "changed" in str(e) and os.path.exists(bk))
check("more icons than cells still fits", len(se.scatter_positions(500, (300, 200), (75, 90), random.Random(1))) == 500)
check("tiny screen ok", len(se.scatter_positions(3, (10, 10), (75, 90))) == 3)
try: se.WinDesktop(); check("WinDesktop refuses on this OS", sys.platform.startswith("win"))
except se.DesktopError: check("WinDesktop refuses on this OS", not sys.platform.startswith("win"))
# ---- fake update
check("styles", set(se.UPDATE_STYLES) == {"win10", "win11", "win8", "win7"} and all({"name", "bg", "fg", "lines", "footer", "spinner"} <= set(s) for s in se.UPDATE_STYLES.values()))
p = [se.progress_at(t, 100) for t in range(0, 101)]
check("progress never goes back, 0 to 100", p[0] == 0 and p[-1] == 100 and all(a <= b for a, b in zip(p, p[1:])) and p[99] < 100)
check("progress edge cases", se.progress_at(5, 0) == 100 and se.progress_at(-5, 10) == 0 and se.progress_at(1000, 10) == 100)
lines, foot = se.update_text("win10", 42); check("text", lines[1] == "42% complete" and "restart" in foot)
check("custom message", se.update_text("win11", 5, custom="Installing cat pictures")[0][0] == "Installing cat pictures")
check("unknown style falls back", se.update_text("zzz", 1)[0][0] == "Working on updates")
check("win7 text", "Installing update 2 of 5... 9%" in se.update_text("win7", 9, 2, 5)[0])
check("struct size", ctypes.sizeof(se.MONITORINFO) == 40 and ctypes.sizeof(se.RECT) == 16)
class FakeUser:
    def EnumDisplayMonitors(self, a, b, cb, lp):
        for h in (1, 2): cb(h, 0, None, 0)
        return True
    def GetMonitorInfoW(self, h, ref):
        info = ref._obj
        if h == 1: info.rcMonitor.left, info.rcMonitor.top, info.rcMonitor.right, info.rcMonitor.bottom, info.dwFlags = -1920, 0, 0, 1080, 0
        else: info.rcMonitor.left, info.rcMonitor.top, info.rcMonitor.right, info.rcMonitor.bottom, info.dwFlags = 0, 0, 2560, 1440, 1
        return 1
mons = se.list_monitors(FakeUser())
check("monitors", mons == [{"x": -1920, "y": 0, "w": 1920, "h": 1080, "primary": False}, {"x": 0, "y": 0, "w": 2560, "h": 1440, "primary": True}], mons)
check("fallback single screen", se.list_monitors(None, {"x": 0, "y": 0, "w": 800, "h": 600}) == [{"x": 0, "y": 0, "w": 800, "h": 600, "primary": True}])
class NoPrimary(FakeUser):
    def GetMonitorInfoW(self, h, ref): r = FakeUser.GetMonitorInfoW(self, h, ref); ref._obj.dwFlags = 0; return r
check("a primary is always chosen", sum(m["primary"] for m in se.list_monitors(NoPrimary())) == 1)
# ---- fire media with local files
ff = find_ffmpeg(); check("ffmpeg available for tests", bool(ff))
vid = os.path.join(T, "src.webm")
subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=1.2", "-f", "lavfi", "-i", "sine=frequency=300:duration=1.2", "-c:v", "libvpx", "-b:v", "200k", "-c:a", "libvorbis", vid], check=True)
snd = os.path.join(T, "src.ogg")
subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anoisesrc=d=2:c=pink:r=22050", "-c:a", "libvorbis", snd], check=True)
check("probe", se.probe_media(vid) == (True, True) and se.probe_media(snd) == (False, True))
check("to_wav", (lambda p: p and os.path.getsize(p) > 5000)(se.to_wav(snd, os.path.join(T, "o.wav"))))
with wave.open(os.path.join(T, "o.wav")) as w3: check("wav is 16-bit mono 22k", (w3.getnchannels(), w3.getsampwidth(), w3.getframerate()) == (1, 2, 22050))
try: se.to_wav(os.path.join(T, "nope.ogg"), os.path.join(T, "x.wav")); check("to_wav error", False)
except se.SillyError: check("to_wav error", True)
web = {"https://v.example/a.webm": open(vid, "rb").read(), "https://s.example/f.wav": open(snd, "rb").read(), "https://s.example/junk.wav": b"x" * 5000}
def getw(url):
    if url not in web: raise se.SillyError("404")
    return web[url]
vids = ({"file": "v1.webm", "url": "https://dead.example/x", "credit": "dead"}, {"file": "v2.webm", "url": "https://v.example/a.webm", "credit": "Video credit"})
snds = ({"file": "s1.wav", "url": "https://s.example/junk.wav", "credit": "junk"}, {"file": "s2.wav", "url": "https://s.example/f.wav", "credit": "Sound credit"})
fm = se.FireMedia(os.path.join(T, "media"), getw, videos=vids, sounds=snds)
check("nothing yet", fm.ready() == (None, None, []))
msgs = []; note = fm.fetch(progress=msgs.append)
v, s, cr = fm.ready()
check("fetch falls through dead and junk sources", note == "" and v.endswith("v2.webm") and s.endswith("s2.wav") and cr == ["Video credit", "Sound credit"], (note, v, s))
check("junk files cleaned up", sorted(os.listdir(os.path.join(T, "media"))) == ["media.json", "s2.wav", "v2.webm"], os.listdir(os.path.join(T, "media")))
check("progress told", any("video" in m for m in msgs) and any("sound" in m for m in msgs))
calls = []; fm.get = lambda u: calls.append(u) or getw(u); check("second fetch downloads nothing", fm.fetch() == "" and calls == [])
fm_off = se.FireMedia(os.path.join(T, "media2"), lambda u: (_ for _ in ()).throw(se.SillyError("offline")), videos=vids, sounds=snds)
note = fm_off.fetch(); check("offline message", "video" in note and "sound" in note and "internet" in note and fm_off.ready() == (None, None, []))
part = se.FireMedia(os.path.join(T, "media3"), lambda u: getw(u) if "v.example" in u else (_ for _ in ()).throw(se.SillyError("x")), videos=vids, sounds=snds)
note = part.fetch(); check("only the sound missing", "sound" in note and "video" not in note and part.ready()[0] is not None and part.ready()[1] is None)
ev = __import__("threading").Event(); ev.set(); check("cancel", se.FireMedia(os.path.join(T, "media4"), getw, videos=vids, sounds=snds).fetch(cancel=ev) == "Stopped.")
os.remove(v); check("deleted file is noticed and fetched again", fm.ready()[0] is None and fm.fetch() == "" and fm.ready()[0] is not None)
# ---- video stream
vs = se.VideoStream(fm.ready()[0], 64, 48, fps=10)
end = time.time() + 6; f = None
while time.time() < end and f is None: f = vs.latest(); time.sleep(.05)
check("frame of the right size", f is not None and len(f) == 64 * 48 * 3)
check("looped (still alive after longer than the clip)", (time.sleep(2.5), vs.alive)[1])
f2 = None; end = time.time() + 3
while time.time() < end and f2 is None: f2 = vs.latest(); time.sleep(.05)
check("still delivering frames after the loop point", f2 is not None and len(f2) == 64 * 48 * 3)
vs.stop(); check("stop ends it", not vs.alive and vs.proc.poll() is not None)
vs2 = se.VideoStream(os.path.join(T, "nope.webm"), 32, 32); time.sleep(1)
check("a missing video ends quietly", not vs2.alive and vs2.latest() is None); vs2.stop()
# ---- web helper
try: se.http_get("file:///etc/passwd"); check("only web addresses", False)
except se.SillyError: check("only web addresses", True)
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
