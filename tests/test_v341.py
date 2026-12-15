"""34.1: steady snow, fidget spinner pictures, the browser extension's path, Surprise me (folder, GIF / video), the useless button's
new reactions, the webcam check at start, Spotify detection."""
import os, sys, tempfile, time, json, random, io
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
from PIL import Image
from toolbox_app import launcher, killswitch as ks, menupanels, pictures, silly_engine as se, spotify, camera_engine, system, extfiles, extbridge
from toolbox_app.core import save_config, load_config
from toolbox_app.registry import TOOLS
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
asked = []
messagebox.showinfo = lambda *a, **k: asked.append(a); messagebox.showerror = lambda *a, **k: asked.append(a); messagebox.askyesno = lambda *a, **k: True
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.3, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
T = Path(tempfile.mkdtemp())
app = launcher.Launcher(root); pump(.8)
def g(): return app.grid_widget

# ================================================================== snow stays as it is when the menu is redrawn
app.set_look_setting(snow="always"); pump(.6)
sn = g().snow
check("snow is falling", len(sn.flakes) > 10)
before = [(f[1], f[3], f[4], f[5], f[6]) for f in sn.flakes]
ids = [f[0] for f in sn.flakes]
for _ in range(3):
    app.refresh_grid(); pump(.15)
sn = g().snow
after = [(f[1], f[3], f[4], f[5], f[6]) for f in sn.flakes]
same = sum(1 for a, b in zip(before, after) if abs(a[1] - b[1]) < 1e-6 and abs(a[2] - b[2]) < 1e-6 and a[4] == b[4])
check("a redraw (click, selection) keeps the same flakes (size, speed, drift)", len(after) == len(before) and same == len(before), (same, len(before)))
check("all the flakes are on the canvas again", len(g().canvas.find_withtag("snow")) == len(sn.flakes))
y1 = [f[2] for f in sn.flakes]
g().canvas.delete("snow"); sn.attach()
y2 = [f[2] for f in sn.flakes]
check("flakes the redraw wiped come back at the same place", y1 == y2 and len(g().canvas.find_withtag("snow")) == len(sn.flakes))
before = [f[1] for f in sn.flakes]; app.refresh_grid(); pump(.1)
check("selecting a tile does not scatter the snow", sum(1 for a, f in zip(before, g().snow.flakes) if abs(a - f[1]) < 12) > len(before) * .8)
app.set_look_setting(snow="off"); pump(.3)
check("off removes it", not g().canvas.find_withtag("snow") and not g().snow.flakes)

# ================================================================== Surprise me: folder, GIFs, videos
pic = T / "pics"; pic.mkdir()
Image.new("RGB", (900, 700), (10, 80, 10)).save(pic / "a.jpg")
(pic / "clip.mp4").write_bytes(b"x" * 100); (pic / "anim.gif").write_bytes(b"GIF89a")
check("by default only still pictures are listed", sorted(os.path.basename(p) for p in pictures.list_pictures(pic)) == ["a.jpg"])
check("with moving ones too, GIFs and videos are listed", sorted(os.path.basename(p) for p in pictures.list_pictures(pic, animated=True)) == ["a.jpg", "anim.gif", "clip.mp4"])
moving = T / "moving"; moving.mkdir(); (moving / "clip.mp4").write_bytes(b"x"); (moving / "b.webm").write_bytes(b"x")
check("a folder of videos gives a video (not measured)", os.path.basename(pictures.pick_random(moving, animated=True)) in ("clip.mp4", "b.webm"))
check("still-only picking ignores them", pictures.pick_random(moving) is None)
seen = {os.path.basename(pictures.pick_random(pic, rng=random.Random(i), animated=True)) for i in range(40)}
check("all three kinds can be picked", {"a.jpg", "clip.mp4", "anim.gif"} <= seen, seen)
check("the default folder is Pictures", app.random_folder() == pictures.pictures_folder())
filedialog.askdirectory = lambda **k: str(pic)
check("Change the folder keeps the choice", app.choose_random_folder() is True and load_config()["menu"]["random_folder"] == os.path.normpath(str(pic)) and app.random_folder() == Path(os.path.normpath(str(pic))))
popped = []
launcher.popup = menupanels.popup = lambda m, x, y: popped.append(m)
app.background_menu()
labels = [popped[-1].entrycget(i, "label") for i in range(popped[-1].index("end") + 1)]
check("the menu has 'Change the folder' and 'Go back'", any("Change the folder" in l for l in labels) and any("Go back to my Pictures" in l for l in labels), labels)
picked = []
import toolbox_app.launcher as L
L.store_background = lambda path: (picked.append(path), path)[1]
def _run(parent, text, work, done, theme_fn=None):
    try: res = work()
    except Exception as e: done(None, e); return
    done(res, None)
L.run_task = _run
app.random_background(); pump(.2)
check("Surprise me takes its picture from the chosen folder", picked and os.path.dirname(picked[-1]) == os.path.normpath(str(pic)), picked)
def _picky(path):
    if path.endswith((".mp4", ".gif")): raise RuntimeError("cannot use this one")
    picked.append(path); return path
L.store_background = _picky; picked.clear(); app.custom["random_folder"] = str(pic)
for _ in range(6): app.random_background()
check("a GIF / video that cannot be used is skipped for another pick", picked and all(p.endswith("a.jpg") for p in picked) and len(picked) == 6, picked)
app.reset_random_folder()
check("going back to Pictures", "random_folder" not in load_config()["menu"])
(T / "empty").mkdir(); app.custom["random_folder"] = str(T / "empty"); asked.clear(); app.random_background(); pump(.1)
check("an empty folder says so", asked and "no pictures" in str(asked[-1]).lower(), asked)
app.custom.pop("random_folder", None)

# ================================================================== the webcam check
wc = [e for e in TOOLS if e["name"] == "Webcam Filters"][0]
def in_menu(): return any(launcher.entry_id(e) == "Webcam Filters" for e in app.ordered_tools())
check("the webcam tool is in the menu to begin with", in_menu() and app.webcam_found is None)
t = app.start_webcam_check(lambda: []); t.join(3); pump(.6)
check("no webcam: the tool is taken out of the menu", app.webcam_found is False and not in_menu())
check("it can still be found by id (opening by shortcut)", any(launcher.entry_id(e) == "Webcam Filters" for e in app.tool_entries()))
system.set_setting("webcam_always", True); app.webcam_always_changed(); pump(.3)
check("the setting brings it back", in_menu())
system.set_setting("webcam_always", False); app.webcam_always_changed(); pump(.3)
check("and switching it off takes it away again", not in_menu())
app.webcam_found = None; app.webcam_checked(None); pump(.1)
t = app.start_webcam_check(lambda: ["Integrated Camera"]); t.join(3); pump(.4)
check("a webcam found: the tool stays", app.webcam_found is True and in_menu())
t = app.start_webcam_check(lambda: (_ for _ in ()).throw(camera_engine.CameraError("no ffmpeg"))); t.join(3); pump(.4)
check("when it cannot look, the tool stays (an unknown is not 'none')", app.webcam_found is None and in_menu())
system.set_setting("webcam_always", True)
check("with the setting on nothing is even looked for", app.start_webcam_check(lambda: []) is None)
system.set_setting("webcam_always", False)
from toolbox_app import settings as st
sw = st.SettingsWindow(app) if hasattr(st, "SettingsWindow") else None
if sw is not None:
    pump(.4)
    check("Settings > Content has the switch", hasattr(sw, "webcam_switch"))
    sw.dlg.destroy() if hasattr(sw, "dlg") else None

# ================================================================== Spotify: any window class, Windows' own now playing
W = [(1, "Daft Punk - One More Time")]
st_ = lambda w, sm=None: spotify.state(lambda: list(w), (lambda: sm))
check("a song title is seen", st_(W)["playing"] and st_(W)["title"] == "One More Time")
spotify._title_seen["song"] = False
idle = [(5, "Spotify Premium")]
check("an idle title is not a song", not st_(idle)["playing"] and st_(idle)["running"])
check("... but Windows says it plays: then it plays", st_(idle, {"playing": True, "artist": "Band", "title": "Tune"})["playing"] and st_(idle, {"playing": True, "artist": "Band", "title": "Tune"})["title"] == "Tune")
check("Windows says paused: not playing", not st_(idle, {"playing": False, "artist": "Band", "title": "Tune"})["playing"])
r_ = st_(idle, {"playing": False, "artist": "Band", "title": "Tune"})
check("... and the song that was playing is still named", r_["last_title"] == "Tune" and r_["last_artist"] == "Band" and r_["title"] == "")
check("not running at all", not st_([])["running"])
spotify._title_seen["song"] = True
check("once the title has shown a song it is trusted: paused is paused at once, Windows' (older) answer is not asked",
      not st_(idle, {"playing": True, "artist": "Band", "title": "Tune"})["playing"] and st_(idle)["running"])
spotify._title_seen["song"] = False
main_idle = [(460428, "Spotify Premium"), (198574, ""), (198575, "")]
check("the buttons go to the window with a title, not to an empty helper", st_(main_idle)["hwnd"] == 460428)
class FakeAll:
    rows = [(10, "", "Chrome_WidgetWin_1"), (11, "Artist - Song", "Chrome_WidgetWin_1"), (12, "GDI+ Window (Spotify.exe)", "GDI+ Hook Window Class"),
            (13, "Default IME", "IME"), (14, "Other - Thing", "SomeNewClass"), (15, "Spotify Free", "Chrome_WidgetWin_0")]
real_all = spotify.all_windows
spotify.all_windows = lambda: list(FakeAll.rows)
got = spotify.spotify_windows()
check("any Chrome_WidgetWin class counts, a new class with a song title too, helper windows do not",
      [h for h, _t in got] == [11, 14, 15, 10], got)
check("the window with the song comes first, the untitled helper last", got[0][1] == "Artist - Song" and got[-1][1] == "")
check("the diagnostics line shows what the windows look like, never the song", "Artist" not in spotify.debug_text() or os.name != "nt")
spotify.all_windows = real_all
check("parse the media session answer", spotify.parse_smtc('[{"artist":"A","title":"T","status":"Playing"}]') == {"playing": True, "artist": "A", "title": "T"}
      and spotify.parse_smtc('{"artist":"A","title":"T","status":"Paused"}')["playing"] is False and spotify.parse_smtc("") is None and spotify.parse_smtc("[]") is None)
spotify._smtc.update({"asked": 0.0, "got": 0.0, "data": None, "busy": False})
calls = []
r1 = spotify.smtc_state(runner=lambda: (calls.append(1), {"playing": True, "artist": "A", "title": "T"})[1], now=1000.0)
check("the media session is asked and answered", r1 == {"playing": True, "artist": "A", "title": "T"} and len(calls) == 1)
spotify.smtc_state(runner=lambda: (calls.append(1), None)[1], now=1001.0)
check("it is not asked again within 3 seconds", len(calls) == 1)
r3 = spotify.smtc_state(runner=lambda: (calls.append(1), None)[1], now=1004.0)
check("after that it is asked again, and an answer of 'nothing' is nothing", len(calls) == 2 and r3 is None)
spotify._smtc.update({"asked": 0.0, "got": 0.0, "data": None, "busy": False})
check("off Windows without a runner nothing is asked", spotify.smtc_state() is None or os.name == "nt")

# ================================================================== fidget spinner pictures
from toolbox_app.tools import silly as sl
S = sl.SillyTool; S.data_dir = str(T / "silly"); S.fullscreen = False
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
tool.open_app("spinner"); sp = tool.app; pump(.3)
check("the spinner has a Customize button", sp.custom_btn.winfo_exists())
src = T / "cat.png"; Image.new("RGB", (400, 300), (200, 20, 20)).save(src)
kept = se.prepare_spinner_picture(src, T / "kept" / "p.png")
with Image.open(kept) as im: kimg = im.size
check("the picture is cropped square and kept", kimg == (300, 300))
try: se.prepare_spinner_picture(T / "pics" / "clip.mp4", T / "kept" / "q.png"); check("a non picture is refused", False)
except se.SillyError: check("a non picture is refused", True)
disc = se.spinner_disc(kept, 100)
check("the disc is round (corners clear, middle solid)", disc.getpixel((1, 1))[3] == 0 and disc.getpixel((50, 50))[3] == 255)
check("rotating gives the same size", se.rotate_disc(disc, 1.0).size == (100, 100))
win = sp.customize(); pump(.2)
filedialog.askopenfilename = lambda **k: str(src)
win.customize_parts["choose"](); pump(.2)
check("choosing a picture keeps a copy and remembers it", sp.picture and os.path.isfile(sp.picture) and sp.picture.startswith(str(T / "silly")) and tool.cfg["spinner"]["image"] == sp.picture)
sp.draw(); pump(.1)
check("the spinner draws the picture in the middle (a picture item on the canvas)", sp.canvas.find_all() and any(sp.canvas.type(i) == "image" for i in sp.canvas.find_all()))
win.customize_parts["mode"].set("only"); win.customize_parts["set_mode"](); pump(.2)
imgs = [i for i in sp.canvas.find_all() if sp.canvas.type(i) == "image"]
check("'only the picture': the arms are gone", sp.mode == "only" and imgs and len(sp.canvas.find_all()) <= 3, len(sp.canvas.find_all()))
sp.spin.speed = 20; pump(.5)
check("it keeps turning with the picture", sp.spin.angle != 0 or sp.spin.speed != 0)
from tkinter import colorchooser
colorchooser.askcolor = lambda **k: ((1, 2, 3), "#123456")
win.customize_parts["color"](); pump(.1)
check("a colour can be picked", sp.color == "#123456" and tool.cfg["spinner"]["color"] == "#123456")
win.customize_parts["reset_color"](); check("and reset", sp.color == "")
win.customize_parts["remove"](); pump(.1)
check("removing the picture removes it everywhere", sp.picture == "" and not os.path.exists(os.path.join(tool.data_dir, "spinner_picture.png")) and tool.cfg["spinner"]["image"] == "")
win.destroy()
tool.back = None
tool.destroy() if False else None

# ================================================================== the useless button
B = se.UselessButton(0, rng=random.Random(5))
check("the double click text is gone", not hasattr(se, "DOUBLE_CLICK"))
msgs = {B.hover_message(), B.hover_message(), B.hover_message()}
check("hover messages never repeat back to back", all(B.hover_message() != B.hover_message() for _ in range(20)))
check("new reactions have words", B.wheel_message() and B.middle_message() and B.drag_start_message() and B.drag_drop_message() and B.idle_message() and B.wake_message() and B.long_hold_message())
check("modifiers: ctrl, shift, alt, none", "Ctrl" in B.modifier_message(ctrl=True) and "hift" in B.modifier_message(shift=True) and B.modifier_message(alt=True) and B.modifier_message() == "")
check("the button is not shy at the start", all(B.shy() == "" for _ in range(50)))
B.count = 40
check("later it sometimes slips away", any(B.shy() for _ in range(200)))
B2 = se.UselessButton(0, rng=random.Random(1)); B2.count = 1
check("night messages only in the small hours", B2.night_message(3) and not B2.night_message(14))
B2.count = 5
check("not on a press that already has its own message", B2.night_message(3) == "")
check("more milestones", all(n in se.MILESTONES for n in (7, 20, 111, 365, 666, 1337, 5000)) and len(se.MILESTONES) >= 28)
check("each milestone has a known action", all(m[0] in ("confetti", "toast", "loading", "dodge", "selfdestruct", "rain", "rainbow", "text", "spin", "flip", "blink", "orbit", "bounce", "tiny", "balloon", "ring", "countdown") for m in se.MILESTONES.values()))
tool2 = S(root, lambda: None); tool2.pack(fill="both", expand=True); pump(.3)
tool2.open_app("useless"); u = tool2.app; pump(.4)
check("no double click binding any more", "Double" not in u.btn.bind())
u.msg.config(text=""); u.hover_enter(); u.hover_cancel(); u.hover_say(); pump(.1)
check("hovering says something (a hint now and then)", u.msg.cget("text") in se.HOVER_MESSAGES or u.msg.cget("text") in {t for t, w in se.hint_pool(())}, u.msg.cget("text"))
u.msg.config(text=""); u.wheel(); check("the wheel says something", u.msg.cget("text") in se.WHEEL_MESSAGES)
u.last_wheel = 0; u.msg.config(text=""); u.middle_click(); check("middle click too", u.msg.cget("text") in se.MIDDLE_CLICK)
u.last_wheel = time.time(); u.msg.config(text="x"); u.wheel(); check("the wheel is not answered every notch", u.msg.cget("text") == "x")
# modifier press
class Ev:
    def __init__(s, state=0, x=0, y=0): s.state, s.x_root, s.y_root, s.x, s.y = state, x, y, x, y
u.msg.config(text=""); u.hold_start(Ev(state=0x4)); u.hold_end(); u.press(); pump(.1)
check("a Ctrl press has its own answer", u.msg.cget("text") in se.CTRL_CLICK, u.msg.cget("text"))
u.msg.config(text=""); u.logic.count = 1; u.hold_start(Ev(state=0)); u.hold_end(); u.press(); pump(.1)
check("a plain press says nothing new (apart from a hint now and then)", u.msg.cget("text") in ("", ) or u.msg.cget("text") in se.NIGHT_MESSAGES or u.msg.cget("text") in {t for t, w in se.hint_pool(())}, u.msg.cget("text"))
# drag
n0 = u.logic.count
u.hold_start(Ev(x=500, y=500)); u.drag_motion(Ev(x=520, y=500)); u.drag_motion(Ev(x=600, y=520)); pump(.1)
check("dragging says 'put me down' and moves the button", u._dragged and u.msg.cget("text") in se.DRAG_START)
u.drag_release(); u.press(); pump(.3)
check("the press that ends a drag does not count", u.logic.count == n0 and u.msg.cget("text") in se.DRAG_DROP, u.msg.cget("text"))
pump(.3)
check("afterwards a real press counts again", (u.press(), u.logic.count)[1] == n0 + 1)
# asleep
u.last_act = time.time() - 60; u.idle_tick(); pump(.1)
check("left alone it falls asleep", u.sleeping and u.btn.cget("text") == "zzz..." and u.msg.cget("text") in se.IDLE_MESSAGES)
u.press(); pump(.1)
check("a press wakes it, and the label is back", not u.sleeping and u.btn.cget("text") != "zzz...")
for name in ("dizzy", "flip", "blink"):
    getattr(u, name)()
pump(2.3)
check("dizzy / flip / blink end with the normal button again", u.btn.cget("text") == u.logic.look()[0] and not u.btn.cget("text").startswith("@"))
check("the flipped label is upside down text", u.logic_flipped() and u.logic_flipped() != u.logic.look()[0])
# long hold
u.hold_end(); u.msg.config(text=""); u.hold_tick(59); pump(.2)
check("holding for six seconds gets its own message", u.msg.cget("text") in se.LONG_HOLD_MESSAGES, u.msg.cget("text"))

# ================================================================== the browser extension: copy the path
e = [t for t in TOOLS if t["name"] == "Browser extension"][0]
tool2.destroy()
app.open_entry(e); pump(.8); bx = app.tool
extfiles_calls = []
p1 = bx.copy_path("firefox"); pump(.1)
check("Firefox: the path of the manifest.json is copied", p1.endswith("manifest.json") and os.path.isfile(p1) and bx.clipboard_get() == p1)
check("and shown with what to do", "Load Temporary Add-on" in bx.steps.get("1.0", "end") and p1 in bx.steps.get("1.0", "end"))
p2 = bx.copy_path("chrome", "Brave"); pump(.1)
check("Chrome-type: the folder is copied", os.path.isdir(p2) and os.path.isfile(os.path.join(p2, "manifest.json")) and bx.clipboard_get() == p2 and "Brave" in bx.steps.get("1.0", "end"))
check("the two are different folders", os.path.dirname(p1) != p2)
texts = []
def walk(w):
    for c in w.winfo_children():
        if isinstance(c, tk.Button): texts.append(c.cget("text"))
        walk(c)
walk(bx)
check("the buttons are there", "Copy path (Firefox)" in texts and "Copy path (Chrome, Edge...)" in texts, texts)
print("FAILS", fails) if fails else print("ALL OK")
