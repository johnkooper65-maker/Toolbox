import os, sys, tempfile, time, json, subprocess, io, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image
from toolbox_app.tools import silly as sl
from toolbox_app import silly_engine as se, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("900x900+50+50")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=10):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
T = tempfile.mkdtemp()
class Rec:
    def __init__(self): self.log = []; self.playing = None
    def loop(self, p): self.log.append(("loop", p)); self.playing = p
    def once(self, p): self.log.append(("once", p)); self.playing = p
    def stop(self): self.log.append(("stop",)); self.playing = None
rec = Rec()
S = sl.SillyTool
S.sound = rec; S.data_dir = os.path.join(T, "silly"); S.fullscreen = False; S.allow_opaque_overlay = True
keys = {"down": set()}
S.key_state = staticmethod(lambda: set(keys["down"]))
opened = []; S.opener = staticmethod(lambda u: opened.append(u))
S.monitors = staticmethod(lambda fb: [{"x": 0, "y": 0, "w": 1000, "h": 700, "primary": True}, {"x": 1000, "y": 0, "w": 800, "h": 600, "primary": False}])
desk = se.MemoryDesktop([(i * 75, (i % 6) * 90) for i in range(15)]); ORIG = list(desk.pos)
S.desktop_factory = staticmethod(lambda: desk)
n = {"f": 0, "mode": "ok"}
def facts_get(url):
    if n["mode"] == "off": raise se.SillyError("offline")
    n["f"] += 1
    return json.dumps({"text": f"Fact number {n['f']} about the wonderful world of tests."}).encode() if "useless" in url else (json.dumps({"fact": f"Cat fact number {n['f']} about sleeping all day."}).encode() if "cat" in url else f"{n['f']} is a number that has a fun fact attached to it.")
S.facts_get = staticmethod(facts_get)
def png():
    b = io.BytesIO(); Image.new("RGB", (60, 40), (200, 30, 30)).save(b, "PNG"); return b.getvalue()
arts = [{"title": f"Article {i}", "type": "standard", "extract": f"Extract of article {i}.", "description": f"d{i}",
         "thumbnail": {"source": "https://img.example/a.png"}, "content_urls": {"desktop": {"page": f"https://en.wikipedia.org/wiki/A{i}"}}} for i in range(10)]
wcount = {"i": 0, "langs": []}
def wj(url):
    wcount["langs"].append(url.split("//")[1].split(".")[0]); i = wcount["i"]; wcount["i"] += 1; return arts[i % 10]
S.wiki_json = staticmethod(wj); S.wiki_bytes = staticmethod(lambda u: png())
# fire media from local files
ff = core.find_ffmpeg()
vid = os.path.join(T, "v.webm"); snd = os.path.join(T, "s.ogg")
subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x160:rate=10:duration=1", "-c:v", "libvpx", "-b:v", "200k", vid], check=True)
subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anoisesrc=d=1:c=pink:r=22050", "-c:a", "libvorbis", snd], check=True)
web = {"https://m.example/v.webm": open(vid, "rb").read(), "https://m.example/s.wav": open(snd, "rb").read()}
def media_get(u):
    if u not in web: raise se.SillyError("offline")
    return web[u]
S.media_get = staticmethod(media_get)
se.FIRE_VIDEOS = ({"file": "fire.webm", "url": "https://m.example/v.webm", "credit": "Video by Tester, CC0"},)
se.FIRE_SOUNDS = ({"file": "crackle.wav", "url": "https://m.example/s.wav", "credit": "Sound by Tester, CC0"},)
_orig = se.FireMedia.__init__
def fm_init(self, folder, get=se.http_get, ffmpeg=None, videos=None, sounds=None): _orig(self, folder, get, ffmpeg, se.FIRE_VIDEOS, se.FIRE_SOUNDS)
se.FireMedia.__init__ = fm_init

tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
check("grid has every thing (the 18+ one stays hidden)", set(tool.tiles) == {k for k, _n, _d in sl.TILES if k not in sl.ADULT_TILES and k not in sl.SECRET_TILES and k not in sl.FLAG_TILES} and len(tool.tiles) == len(sl.TILES) - 3)
check("grid shown, no back button", not tool.back_btn.winfo_ismapped())
def go(key): tool.open_app(key); pump(.15)
def back(): tool.show_grid(); pump(.1)
# ---- theme
PAL = {"bg": "#101820", "surface": "#1b2733", "fg": "#e6edf3", "muted": "#8aa0b2", "link": "#58a6ff", "accent": "#7bd88f", "accent_fg": "#06210f",
       "accent_hover": "#5ec274", "button": "#2a3a4a", "button_hover": "#35495c", "border": "#3a4d60", "select": "#2f6f9f"}
from toolbox_app import theme as _th
_th.apply_theme_tree(tool, PAL); tool.apply_theme_extras(PAL)
def all_widgets(w):
    yield w
    for c in w.winfo_children(): yield from all_widgets(c)
def bad_bg(w, allowed):
    out = []
    for x in all_widgets(w):
        if x.winfo_class() in ("Frame", "Label", "Canvas", "Button", "Checkbutton"):
            try:
                if getattr(x, "_own_bg", False): continue
                if x["bg"].lower() not in allowed: out.append((x.winfo_class(), x["bg"]))
            except tk.TclError: pass
    return out
ALLOWED = {PAL["bg"], PAL["surface"], PAL["accent"], PAL["button"], PAL["border"]}
check("grid is themed", not bad_bg(tool.content, ALLOWED), bad_bg(tool.content, ALLOWED)[:3])
go("ball"); check("8 ball screen uses the theme (no blinding grey)", not bad_bg(tool.content, ALLOWED) and tool.app.canvas["bg"] == PAL["surface"], bad_bg(tool.content, ALLOWED)[:3])
back(); check("after Back the grid is themed again and the ball is gone", not bad_bg(tool.content, ALLOWED) and not any(isinstance(x, tk.Canvas) and not hasattr(x, "icon") for x in all_widgets(tool.content)), bad_bg(tool.content, ALLOWED)[:3])
go("spinner"); check("spinner canvas matches the theme", tool.app.canvas["bg"] == PAL["surface"])
tool.apply_theme_extras(dict(PAL, surface="#223344")); check("changing theme repaints the open app", tool.app.canvas["bg"] == "#223344")
tool.apply_theme_extras(PAL); back()
# ---- useless button
se.UselessButton.weekday_message = lambda self, d: ""      # (the button comments on Monday, Friday and the weekend: keep the test the same on every day)
go("useless"); a = tool.app
check("back button appears", tool.back_btn.winfo_ismapped())
for i in range(4): a.press()
check("silent first four", a.msg.cget("text") == "" and "4 times" in a.count.cget("text"))
a.press(); check("fifth press", a.msg.cget("text") == se.FIRE_MESSAGE if hasattr(se, "FIRE_MESSAGE") else a.msg.cget("text") == se.FIRST_MESSAGE)
for i in range(5): a.press()
check("tenth press: a comment from the list", a.msg.cget("text") in se.SNARK and "10 times" in a.count.cget("text"))
a.btn.invoke(); pump(.2); check("button pops back up", str(a.btn.cget("relief")) == "raised")
back(); check("count saved", core.load_config().get("silly", {}).get("useless_count") in (10, 11) or tool.cfg.get("useless_count") == 11, tool.cfg)
go("useless"); check("count remembered when reopened", "11 times" in tool.app.count.cget("text")); back()
# ---- 8 ball
go("ball"); a = tool.app
check("starts showing an 8", a.state == "idle" and a.answer == "")
check("shake starts", a.shake() is True and a.state == "shaking" and a.shake() is False)
pump(.3); check("ball moves while shaking", a.offset != (0, 0))
check("answer arrives", until(lambda: a.answer != "", 3) and a.answer in se.ANSWERS and a.state == "fading")
pump(.3); lv1 = a.fade_level(); pump(.5); check("answer fades in", 0 < lv1 < a.fade_level() <= 1.0, (lv1, a.fade_level()))
check("fade ends", until(lambda: a.state == "idle", 3) and a.fade_level() == 1.0)
first = a.answer
class E:
    def __init__(s, x, y): s.x, s.y = x, y
a.press(E(100, 100)); [a.motion(E(100 + (60 if i % 2 else 0), 100)) for i in range(12)]; pump(.1)
check("dragging back and forth shakes it", a.state == "shaking")
until(lambda: a.state != "shaking", 3); a.release(E(0, 0)); pump(.3)
check("a different answer than last time", a.answer != first and a.answer in se.ANSWERS)
back()
# ---- spinner
go("spinner"); a = tool.app
a.spin.flick(30); pump(.3); check("it spins and shows rpm", a.spin.angle != 0 and "rpm" in a.rpm.cget("text") and not a.rpm.cget("text").startswith("0 "), a.rpm.cget("text"))
a.spin.grab(); pump(.1); check("stop button", a.spin.speed == 0)
c = a.W / 2
a.press(E(c + 100, c)); t = [0]
for i in range(6):
    a.motion(E(c + 100 * __import__("math").cos(.15 * (i + 1)), c + 100 * __import__("math").sin(.15 * (i + 1)))); time.sleep(.02)
check("drag turns it", a.spin.angle > 0.5 and a.spin.speed > 0)
a.release(E(0, 0)); pump(.3); check("keeps spinning after release", a.spin.speed > 0 or a.spin.angle != 0)
pump(.1); a.spin.flick(30); pump(.1)
kinds = [a.canvas.type(i) for i in a.canvas.find_all()]
check("spinner is drawn as three arms, three weights with holes and a bearing", kinds.count("line") >= 6 and kinds.count("oval") >= 12 and "polygon" not in kinds, (kinds.count("line"), kinds.count("oval")))
back()
# ---- random facts
go("fact"); a = tool.app
check("first facts fetched", until(lambda: a.current is not None and a.lib.size >= 3, 8) and "Fact number" in a.text.cget("text") + a.current["text"] or a.current is not None, a.text.cget("text"))
until(lambda: not a.fetching, 8)
check("library grows each visit", a.lib.size >= 9, a.lib.size)
t0 = a.current["text"]; a.show(); check("another fact", a.current is not None and "facts in your library" in a.info.cget("text"))
a.copy(); check("copy", tool.clipboard_get() == a.current["text"])
back(); check("saved on leaving", os.path.exists(os.path.join(S.data_dir, "facts.json")))
n["mode"] = "off"; go("fact"); a = tool.app; pump(.3)
check("offline: cached facts still shown", a.current is not None)
back()
os.remove(os.path.join(S.data_dir, "facts.json")); tool._facts = None
go("fact"); a = tool.app; until(lambda: not a.fetching, 5)
check("offline and empty: honest message", a.current is None and "internet" in a.text.cget("text") and "made up" not in a.text.cget("text"))
n["mode"] = "ok"; a.show(); until(lambda: a.current is not None, 6); check("recovers when back online", a.current is not None); back()
# ---- wikipedia
go("wiki"); a = tool.app
check("article shown", until(lambda: a.title.cget("text") == "Article 0", 5) and "Extract of article 0" in a.extract.cget("text") and a.photo is not None and a.pic.cget("image"), a.title.cget("text"))
a.fetch(); check("another", until(lambda: a.title.cget("text") == "Article 1", 5) and str(a.back_btn.cget("state")) == "normal")
check("previous", a.previous() and a.title.cget("text") == "Article 0" and a.previous() is False)
a.fetch(); until(lambda: a.title.cget("text") == "Article 2", 5); check("new article after going back replaces the forward history", len(a.history) == 2)
check("open in browser", a.open_page() and opened[-1] == "https://en.wikipedia.org/wiki/A2")
a.lang.set("de"); a.fetch(); until(lambda: wcount["langs"][-1] == "de", 5); check("language used", wcount["langs"][-1] == "de")
until(lambda: not a.busy, 3)
S.wiki_json = staticmethod(lambda u: (_ for _ in ()).throw(se.SillyError("Couldn't reach the internet.")))
a.fetch(); until(lambda: not a.busy, 3); check("offline message", "internet" in a.status.cget("text") and a.title.cget("text").startswith("Article"))
S.wiki_json = staticmethod(wj); S.wiki_bytes = staticmethod(lambda u: (_ for _ in ()).throw(se.SillyError("x")))
a.fetch(); until(lambda: not a.busy, 3); check("missing picture is fine", a.status.cget("text") == "" and a.photo is None)
S.wiki_bytes = staticmethod(lambda u: png()); back()
check("language remembered", tool.cfg.get("wiki_lang") == "de")
# ---- confetti
go("confetti"); a = tool.app
check("fire", a.fire() is True and a.overlay is not None and len(a.system.pieces) == 240)
pump(.5); check("pieces move and are drawn", a.overlay.canvas.find_all() and a.system.pieces)
a.fire(); check("second fire adds more", len(a.system.pieces) > 200)
check("all settle and the overlay goes away", until(lambda: a.overlay is None, 15) and a.system is None)
a.fire(); back(); check("leaving closes the overlay", a.overlay is None)
# ---- snow
check("snow on", tool.open_app("snow") is True and tool.snow is not None and "ON" in tool.tiles["snow"].cget("text"))
y0 = [tool.snow.canvas.coords(i)[1] for i in tool._snow_ids[:5]]; pump(.5)
y1 = [tool.snow.canvas.coords(i)[1] for i in tool._snow_ids[:5]]; check("flakes fall", y0 != y1)
go("useless"); check("snow keeps falling inside other apps", tool.snow is not None); back(); check("and after coming back, button still says ON", "ON" in tool.tiles["snow"].cget("text"))
check("snow off", tool.open_app("snow") is True and tool.snow is None and tool.tiles["snow"].cget("text") == "Desktop Snowfall")
tool.open_app("snow"); snowwin = tool.snow.win
S.allow_opaque_overlay = False
tool.open_app("snow"); check("toggle off while on", tool.snow is None)
check("no overlay without transparency support, with a message", tool.open_app("snow") is False and tool.snow is None and "needs Windows" in tool.snow_note.cget("text"))
S.allow_opaque_overlay = True
tool.open_app("snow"); tool.show_grid(); check("snow survives going back to the grid", tool.snow is not None)
# ---- quake
sl.QuakeApp.DURATION = 1.0
go("quake"); a = tool.app
check("no restore button yet", not a.restore_btn.winfo_ismapped())
pos0 = (root.winfo_x(), root.winfo_y())
check("accepting starts the shake", a.start() is True and a.shaking and str(a.go.cget("state")) == "disabled")
check("rumble sound played once", any(e[0] == "once" and e[1].endswith("rumble.wav") and os.path.exists(e[1]) for e in rec.log))
check("second start ignored", a.start() is False)
pump(.4); moved = (root.winfo_x(), root.winfo_y()) != pos0 or tool.stage.pack_info()["padx"] != (sl.STAGE_PAD, sl.STAGE_PAD)
check("the window moves", moved)
check("quake ends and everything is back in place", until(lambda: not a.shaking and "threw" in a.status.cget("text"), 6) and (root.winfo_x(), root.winfo_y()) == pos0, a.status.cget("text"))
check("desktop icons shuffled", desk.pos != ORIG and len(desk.pos) == 15)
check("restore button appears", a.restore_btn.winfo_ismapped())
a.restore(); until(lambda: "back where" in a.status.cget("text"), 4)
check("icons restored", desk.pos == ORIG and not a.restore_btn.winfo_ismapped() and "15" in a.status.cget("text"))
a.shuffle_var.set(False); a.start(); until(lambda: not a.shaking, 5); pump(.2)
check("without shuffling the icons stay", desk.pos == ORIG and "over" in a.status.cget("text"))
check("choice remembered", tool.cfg.get("quake_icons") is False)
desk._auto = True; a.shuffle_var.set(True); a.start(); until(lambda: not a.shaking, 5); until(lambda: "automatically" in a.status.cget("text"), 4)
check("auto-arrange explained", "automatically" in a.status.cget("text") and desk.pos == ORIG)
desk._auto = False
back()
# ---- fake update
go("update"); a = tool.app
check("form defaults", a.style_var.get() == "Windows 10 (blue)" and a.minutes.get() == "10")
check("starts: main plus one blackout window", a.start() is True and len(a.wins) == 2 and a.start() is False)
pump(.5); items = a.canvas.find_all()
check("update screen drawn with text", any("Working on updates" in str(a.canvas.itemcget(i, "text")) for i in items if a.canvas.type(i) == "text") and any("complete" in str(a.canvas.itemcget(i, "text")) for i in items if a.canvas.type(i) == "text"))
check("blackout window is black", a.wins[0]["bg"] == "#000000" and a.wins[1]["bg"] == "#0078d7")
a.any_key(); check("a key right at the start doesn't count", a.running_update)
a.started -= 2; a.any_key(); check("any key ends it", not a.running_update and a.wins == [] and "over" in a.status.cget("text"))
keys["down"] = {13}                                      # Enter is still held from clicking the button
a.start(); pump(.2); check("a key already held doesn't end it", a.running_update)
a.started -= 2; pump(.2); check("still going while it stays held", a.running_update)
keys["down"] = set(); pump(.2); check("still going after letting go", a.running_update)
keys["down"] = {65}; pump(.3); check("a new key (seen without focus) ends it", not a.running_update and a.wins == [])
keys["down"] = set()
a.start(); a.main.focus_force(); pump(.3); a.started -= 2
a.main.event_generate("<Key>", keysym="x"); pump(.2); check("a key event on the window ends it too", not a.running_update and a.wins == [])
check("window says any key", "any key" in " ".join(str(w.cget("text")) for w in a.frame.winfo_children() if w.winfo_class() == "Label"))
a.style_var.set("Windows 7 (black)"); a.blackout.set(False); a.percent.set(False); a.custom.set("Installing cat pictures"); a.minutes.set("abc")
a.start(); pump(.3)
txt = [str(a.canvas.itemcget(i, "text")) for i in a.canvas.find_all() if a.canvas.type(i) == "text"]
check("only one window, custom headline, no percent, bad minutes fall back to 10", len(a.wins) == 1 and "Installing cat pictures" in txt and not any("%" in t for t in txt) and a.minutes_value() == 10, txt)
check("settings saved", tool.cfg["update_style"] == "win7" and tool.cfg["update_custom"] == "Installing cat pictures" and tool.cfg["update_percent"] is False and tool.cfg["update_blackout"] is False)
a.dur = 1; pump(.3)
check("finishing shows restarting then closes", until(lambda: any("Restarting" in str(a.canvas.itemcget(i, "text")) for i in a.canvas.find_all() if a.canvas.type(i) == "text") if a.wins else True, 5))
until(lambda: a.wins == [], 6); check("closes itself", a.wins == [])
a.never.set(True); a.minutes.set("1"); a.start(); a.dur = 1; pump(1.5)
check("never-finish stays running at 99", a.running_update and a.wins != [])
a.stop(); a.start(); a.close() if False else None; a.stop()
a.start(); back(); check("leaving the app closes the update windows", a.wins == [] and not [w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w is not snowwin and w.winfo_ismapped() and w.winfo_class() == "Toplevel" and getattr(w, "canvas", None)])
# ---- fireplace
tool.open_app("fireplace"); a = tool.app
check("shows that it is downloading, no fake fire", "Downloading" in a.canvas.itemcget(a.msg, "text") and a.stream is None)
check("downloads the media, starts, plays the real sound", until(lambda: a.stream is not None, 15) and rec.playing and rec.playing.endswith("crackle.wav") and "Tester" in a.credits.cget("text"), a.status.cget("text"))
check("a frame is shown", until(lambda: a.photo is not None, 8))
a.sound_var.set(False); a.sound_changed(); check("sound off", rec.playing is None); a.sound_var.set(True); a.sound_changed(); check("sound on", rec.playing is not None)
back(); check("leaving stops the fire and sound", a.stream is None and rec.playing is None)
go("fireplace"); a = tool.app; check("second time uses the saved files, no download", until(lambda: a.stream is not None, 5)); back()
import shutil
shutil.rmtree(os.path.join(S.data_dir, "fire")); web_backup = dict(web); web.clear()
go("fireplace"); a = tool.app
check("offline first time: says so and offers retry, nothing is faked", until(lambda: a.retry.winfo_ismapped(), 8) and a.stream is None and "could not be lit" in a.canvas.itemcget(a.msg, "text") and "internet" in a.status.cget("text"))
check("no sound plays offline", rec.playing is None)
web.update(web_backup); a.retry.invoke(); check("retry works", until(lambda: a.stream is not None, 15) and not a.retry.winfo_ismapped()); back()
# ---- leaving
(tool.open_app("snow") if tool.snow is None else None); go("useless"); tool.app.press()
snow_win = tool.snow.win; cnt = tool.cfg["useless_count"]
tool.go_back(); pump(.1)
check("go_back closes snow and saves", tool.snow is None and core.load_config()["silly"]["useless_count"] == cnt)
tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
