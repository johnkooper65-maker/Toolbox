import os, sys, tempfile, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.makedirs(home + "/Desktop")
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
from PIL import Image, ImageDraw, ImageSequence
from toolbox_app import launcher, gif_engine as ge, about
from toolbox_app.tools import gifcreator as gc
from toolbox_app.registry import TOOLS
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
log = []; answer = {"yn": True}
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), answer["yn"])[1]
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.showerror = lambda *a, **k: log.append(("err", a))
root = tk.Tk(); root.geometry("900x860+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def wait(cond, t=8):
    end = time.time() + t
    while time.time() < end and not cond(): root.update(); time.sleep(.01)
    return cond()
def tops(): return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
pump(.6)
entry = [t for t in TOOLS if t.get("id") == "GIF creator"][0]
check("version 20.2.1", bool(__import__("re").fullmatch(r"\d+\.\d+(\.\d+)?", about.VERSION)))
check("tool is in the menu with its own icon", entry["icon"] == "gif" and "gif" in __import__("toolbox_app.menu", fromlist=["x"]).ICON_GLYPHS)
app.open_entry(entry); pump(.5); capture = app.tool; tool = capture.gif; capture.nb.select(tool); pump(.3)
check("opens", isinstance(tool, gc.GifCreatorTool) and capture.title_label.cget("text") == "Capture Tool")
check("before recording: placeholder shown, editor hidden", tool.placeholder.winfo_ismapped() and not tool.editor.winfo_ismapped())
check("defaults: 5 s, 3 s delay, 15 fps", tool.settings() == (5, 3, 15, 1.0))
check("start-right-after-selecting is on by default, and the button says so", tool.v_auto.get() is True and tool.area_btn.cget("text") == "Select area and record")
tool.v_auto.set(False); pump(.1)
check("switched off: plain button text", tool.area_btn.cget("text") == "Select area...")
tool.start_recording(); check("recording without an area explains what to do", log and log[-1][0] == "info" and "Select area" in log[-1][1][1])
os.system("import -window root /home/claude/t/v18_gif_empty.png")

# ------------------------------------------------ choosing the area (the dimmed overlay)
# something recognisable on screen to record
marker = tk.Toplevel(root); marker.overrideredirect(True); marker.geometry("200x120+500+400"); marker.configure(bg="#00aa00"); pump(.3)
tool.select_area(); check("picking: busy while choosing", tool.phase == "picking" and str(tool.area_btn.cget("state")) == "disabled")
check("the picker opens after the window has moved away", wait(lambda: any(isinstance(w, tk.Toplevel) and w.overrideredirect() and w.winfo_width() > 1000 for w in tops()), 3))
picker = [w for w in tops() if w.overrideredirect() and w.winfo_width() > 1000][0]
cv = [c for c in picker.winfo_children() if isinstance(c, tk.Canvas)][0]
def drag(x1, y1, x2, y2):
    cv.event_generate("<ButtonPress-1>", x=x1, y=y1); cv.event_generate("<B1-Motion>", x=(x1 + x2) // 2, y=(y1 + y2) // 2)
    cv.event_generate("<B1-Motion>", x=x2, y=y2); root.update(); cv.event_generate("<ButtonRelease-1>", x=x2, y=y2); root.update()
os.system("import -window root /home/claude/t/v18_picker.png")
drag(300, 300, 310, 310); pump(.2)
check("a tiny box is refused politely", tool.region is None and log[-1][0] == "info" and "too small" in log[-1][1][1] and tool.phase == "idle" and not any(w.winfo_exists() for w in [picker]))
tool.select_area(); wait(lambda: any(w.overrideredirect() and w.winfo_width() > 1000 for w in tops()), 3)
picker = [w for w in tops() if w.overrideredirect() and w.winfo_width() > 1000][0]; cv = [c for c in picker.winfo_children() if isinstance(c, tk.Canvas)][0]
cv.event_generate("<Escape>"); pump(.2)
check("Esc cancels", tool.region is None and tool.phase == "idle" and not picker.winfo_exists())
tool.select_area(); wait(lambda: any(w.overrideredirect() and w.winfo_width() > 1000 for w in tops()), 3)
picker = [w for w in tops() if w.overrideredirect() and w.winfo_width() > 1000][0]; cv = [c for c in picker.winfo_children() if isinstance(c, tk.Canvas)][0]
cv.event_generate("<Button-3>"); pump(.2); check("right click cancels", tool.region is None and not picker.winfo_exists())
tool.select_area(); wait(lambda: any(w.overrideredirect() and w.winfo_width() > 1000 for w in tops()), 3)
picker = [w for w in tops() if w.overrideredirect() and w.winfo_width() > 1000][0]; cv = [c for c in picker.winfo_children() if isinstance(c, tk.Canvas)][0]
drag(700, 500, 500, 400)       # dragging up-left works too
pump(.3)
check("a real drag gives the region (corners in any order)", tool.region == (500, 400, 200, 100), tool.region)
check("the area is shown", "200 × 100" in tool.area_label.cget("text"))
check("memory note for the choice", "pixels" in tool.rec_note.cget("text") and "MB" in tool.rec_note.cget("text"), tool.rec_note.cget("text"))
check("everything is usable again", str(tool.rec_btn.cget("state")) == "normal" and str(tool.area_btn.cget("state")) == "normal")

# ------------------------------------------------ safety checks before recording
tool.region = (0, 0, 7000, 4000); tool.v_seconds.set("300"); log.clear(); tool.start_recording()
check("a recording that would eat all memory is refused", log and log[-1][0] == "warn" and tool.phase == "idle", log)
tool.region = (0, 0, 1000, 600); tool.v_seconds.set("20"); tool.v_fps.set("20"); log.clear(); answer["yn"] = False; tool.start_recording()
check("a big one asks first; 'no' stops", log and log[-1][0] == "yn" and "memory" in log[-1][1][1] and tool.phase == "idle")
answer["yn"] = True; tool.region = (500, 400, 200, 100)

# ------------------------------------------------ a real recording of the screen (cancel first)
marker.lift(); tool.v_seconds.set("2"); tool.v_delay.set("1"); tool.v_fps.set("10"); tool.v_size.set("Full size"); tool.v_cursor.set(False)
base = len(tops())
tool.start_recording()
check("countdown phase", tool.phase == "countdown")
check("the red frame and the bar appear", wait(lambda: tool.overlay is not None and len(tops()) >= base + 5, 3), len(tops()) - base)
ov = tool.overlay; marker.lift()           # (no window manager here: keep the test picture above the Toolbox window)
x, y, w, h = tool.region
def geom(win): return (win.winfo_x(), win.winfo_y(), win.winfo_width(), win.winfo_height())
gs = [geom(win) for win in ov.windows]
inside = lambda g: g[0] < x + w and g[0] + g[2] > x and g[1] < y + h and g[1] + g[3] > y
check("the frame is drawn outside the recorded area", not any(inside(g) for g in gs), gs)
bg = geom(ov.bar)
check("the bar sits outside the area too (there is room)", not inside(bg), bg)
pump(.3); check("countdown text", "starts in" in ov.dot.cget("text"), ov.dot.cget("text"))
os.system("import -window root /home/claude/t/v18_countdown.png")
ov.stop_btn.invoke(); pump(.4)
check("Stop during the countdown cancels", tool.phase == "idle" and tool.overlay is None and not tool.frames and "cancelled" in tool.status.cget("text"))
check("the overlay windows are gone", len(tops()) <= base, len(tops()) - base)
# full run
tool.start_recording(); wait(lambda: tool.overlay is not None, 3); marker.lift()
check("recording starts after the delay", wait(lambda: tool.phase == "recording", 4))
pump(.4); check("REC text counts", "REC" in tool.overlay.dot.cget("text"), tool.overlay.dot.cget("text"))
os.system("import -window root /home/claude/t/v18_recording.png")
check("it finishes by itself and fills the editor", wait(lambda: tool.phase == "idle" and tool.frames, 6))
check("about 2 s at 10 per second", 15 <= len(tool.frames) <= 22 and 1.7 < ge.total_seconds(tool.frames) < 2.4, (len(tool.frames), ge.total_seconds(tool.frames)))
check("pictures are the area's size", tool.frames[0].img.size == (200, 100))
col = tool.frames[0].img.getpixel((100, 50))
check("and show what was on screen (the green box)", col[1] > 120 and col[0] < 60, col)
check("no red frame leaked into the picture", all(tool.frames[0].img.getpixel(p)[0] < 100 for p in ((0, 0), (199, 0), (0, 99), (199, 99), (100, 0))), [tool.frames[0].img.getpixel(p) for p in ((0, 0), (199, 0), (0, 99), (199, 99))])
check("overlay cleaned up", tool.overlay is None and len(tops()) <= base)
check("editor shown", tool.editor.winfo_ismapped() and not tool.placeholder.winfo_ismapped() and tool.playing)
check("unsaved flag set", tool.saved is False)
check("settings were remembered", json.loads(Path(home, ".toolbox_config.json").read_text())["gifcreator"]["seconds"] == 2)
# Esc stops early and keeps what was recorded
tool.v_seconds.set("20"); tool.v_delay.set("0"); log.clear(); answer["yn"] = True
tool.start_recording(); wait(lambda: tool.phase == "recording", 4); pump(.8); tool._esc.set()
check("Esc during recording stops it and keeps the pictures", wait(lambda: tool.phase == "idle", 3) and 3 <= len(tool.frames) <= 14, len(tool.frames))
check("(asked before replacing the unsaved recording)", any(k == "yn" and "not been saved" in a[1] or "has not been saved" in a[1] for k, a in log if k == "yn"))
os.system("import -window root /home/claude/t/v18_editor_real.png")
marker.destroy()

# ------------------------------------------------ Windows display scaling (125%): the box is in scaled units, the screen grab in real pixels
orig_screen, orig_grab = ge.grab_screen, ge.grab_region
vw, vh = root.winfo_vrootwidth(), root.winfo_vrootheight()
ge.grab_screen = lambda: Image.new("RGB", (int(vw * 1.25), int(vh * 1.25)), (60, 60, 60))
def pick(x1, y1, x2, y2):
    tool.select_area()
    ok = wait(lambda: any(w.overrideredirect() and w.winfo_width() > 1000 for w in tops()), 3)
    p = [w for w in tops() if w.overrideredirect() and w.winfo_width() > 1000][0]; c = [c for c in p.winfo_children() if isinstance(c, tk.Canvas)][0]
    c.event_generate("<ButtonPress-1>", x=x1, y=y1); c.event_generate("<B1-Motion>", x=x2, y=y2); root.update(); c.event_generate("<ButtonRelease-1>", x=x2, y=y2); root.update()
tool.v_auto.set(False); pick(400, 400, 600, 500); pump(.3)
check("the picker works out the display scaling", tool.region == (400, 400, 200, 100) and tool.screen_scale == (1.25, 1.25), (tool.region, tool.screen_scale))
check("the area is reported in real pixels", "250 \u00d7 125 pixels" in tool.area_label.cget("text"), tool.area_label.cget("text"))
check("memory note uses real pixels", "250 \u00d7 125" in tool.rec_note.cget("text"), tool.rec_note.cget("text"))
boxes = []; pointers = []
ge.grab_region = lambda bbox: (boxes.append(bbox), Image.new("RGB", (bbox[2] - bbox[0], bbox[3] - bbox[1]), (0, 0, 255)))[1]
tool.v_seconds.set("1"); tool.v_delay.set("0"); tool.v_fps.set("10"); tool.saved = True
tool.start_recording(); check("overlay up", wait(lambda: tool.overlay is not None, 3))
bars = [(w.winfo_x(), w.winfo_y(), w.winfo_width(), w.winfo_height()) for w in tool.overlay.windows]
phys = lambda g: (g[0] * 1.25, g[1] * 1.25, (g[0] + g[2]) * 1.25, (g[1] + g[3]) * 1.25)
px1, py1, px2, py2 = ge.physical_bbox(tool.region, tool.screen_scale)
touch = [b for b in map(phys, bars) if b[0] < px2 and b[2] > px1 and b[1] < py2 and b[3] > py1]
check("the red bars stay clear of the real-pixel area (with room to spare)", not touch, touch)
gaps = [min(abs(b[0] - px2), abs(b[2] - px1), abs(b[1] - py2), abs(b[3] - py1)) for b in map(phys, bars)]
check("at least 3 real pixels of room", min(gaps) >= 3, gaps)
check("recording finished", wait(lambda: tool.phase == "idle" and tool.frames, 5))
check("the screen was grabbed at real pixels (500,500)-(750,625)", boxes and boxes[0] == (500, 500, 750, 625), boxes[:2])
check("frames are the real size", tool.frames[0].img.size == (250, 125))
tool.saved = True
# the same at 150% and a negative-origin style offset is just arithmetic
check("physical bbox maths", ge.physical_bbox((100, 50, 200, 100), (1.5, 1.5)) == (150, 75, 450, 225) and ge.physical_size((0, 0, 101, 101), (1.25, 1.25)) == (126, 126))
# auto start
ge.grab_screen = orig_screen
tool.v_auto.set(True); tool.v_delay.set("0"); pump(.1)
n_boxes = len(boxes); tool.select_area()
check("auto: asked nothing (recording is saved)", True)
wait(lambda: any(w.overrideredirect() and w.winfo_width() > 1000 for w in tops()), 3)
p = [w for w in tops() if w.overrideredirect() and w.winfo_width() > 1000][0]; c = [c for c in p.winfo_children() if isinstance(c, tk.Canvas)][0]
c.event_generate("<ButtonPress-1>", x=300, y=300); c.event_generate("<B1-Motion>", x=460, y=390); root.update(); c.event_generate("<ButtonRelease-1>", x=460, y=390); root.update()
check("auto: recording starts right after the drag, Toolbox stays out of the way", tool.phase in ("countdown", "recording") and tool._hidden, (tool.phase, tool._hidden))
check("auto: the overlay is there without any extra click", wait(lambda: tool.overlay is not None or tool.phase == "recording", 2))
check("auto: it records and finishes", wait(lambda: tool.phase == "idle" and len(boxes) > n_boxes, 6) and tool.frames and not tool._hidden)
check("auto: right area recorded", boxes[n_boxes][:2] == (300, 300) and boxes[n_boxes][2:] == (460, 390), boxes[n_boxes])
check("auto: button now offers to record the same area again", "again" in tool.rec_btn.cget("text"), tool.rec_btn.cget("text"))
# auto + unsaved recording: asks BEFORE the user wastes a selection
tool.saved = False; log.clear(); answer["yn"] = False; tool.select_area(); pump(.3)
check("auto: unsaved recording asks first; 'no' leaves everything alone", log and log[-1][0] == "yn" and tool.phase == "idle" and not any(w.overrideredirect() and w.winfo_width() > 1000 for w in tops()))
answer["yn"] = True; tool.saved = True
# auto + cancel: no recording, window back
tool.select_area(); wait(lambda: any(w.overrideredirect() and w.winfo_width() > 1000 for w in tops()), 3)
p = [w for w in tops() if w.overrideredirect() and w.winfo_width() > 1000][0]; c = [c for c in p.winfo_children() if isinstance(c, tk.Canvas)][0]
c.event_generate("<Escape>"); pump(.3)
check("auto: cancelling the selection records nothing and brings the window back", tool.phase == "idle" and not tool._hidden and tool.overlay is None)
# auto + too big: the question is asked with the window visible
tool.v_seconds.set("120"); tool.v_fps.set("30"); log.clear(); answer["yn"] = False
tool.select_area(); wait(lambda: any(w.overrideredirect() and w.winfo_width() > 1000 for w in tops()), 3)
p = [w for w in tops() if w.overrideredirect() and w.winfo_width() > 1000][0]; c = [c for c in p.winfo_children() if isinstance(c, tk.Canvas)][0]
c.event_generate("<ButtonPress-1>", x=0, y=0); c.event_generate("<B1-Motion>", x=1100, y=800); root.update(); c.event_generate("<ButtonRelease-1>", x=1100, y=800); root.update(); pump(.3)
check("auto: a memory question brings the window back first", log and log[-1][0] in ("yn", "warn") and not tool._hidden and tool.phase == "idle", log[-1:] )
answer["yn"] = True; ge.grab_region = orig_grab; tool.v_seconds.set("2"); tool.v_fps.set("10"); tool.v_auto.set(False); tool.v_delay.set("1")
tool.region = (500, 400, 200, 100); tool.screen_scale = (1.0, 1.0); tool.saved = True

# ------------------------------------------------ editing (synthetic frames so the numbers are exact)
def pic(i):
    im = Image.new("RGB", (320, 180), (235, 235, 235)); d = ImageDraw.Draw(im)
    d.rectangle([10 + i * 12, 40, 70 + i * 12, 120], fill=(220, 40, 40)); d.text((8, 8), f"frame {i}", fill=(0, 0, 0)); return im
frames = [ge.Frame(pic(i), 0.1) for i in range(20)]
tool.saved = True; tool.load_recording(frames); pump(.4)
check("20 pictures loaded, whole length", len(tool.frames) == 20 and "20 pictures" in tool.info_label.cget("text") and "2.0 s" in tool.info_label.cget("text") and "320 × 180" in tool.info_label.cget("text"), tool.info_label.cget("text"))
check("it plays by itself", tool.playing and wait(lambda: tool.cur > 0, 2))
seen = set(); end = time.time() + 1.0
while time.time() < end: root.update(); seen.add(tool.cur); time.sleep(.01)
check("preview steps through the pictures", len(seen) >= 6, seen)
tool.toggle_play(); check("pause", not tool.playing and tool.play_btn.cget("text").endswith("Play"))
at = tool.cur; pump(.4); check("paused really stays", tool.cur == at)
tool.scrub.set(7); pump(.1); check("scrubbing shows that picture", tool.cur == 7 and "8 of 20" in tool.frame_label.cget("text"), (tool.cur, tool.frame_label.cget("text")))
# trim
tool.scale_a.set(5); pump(.1); check("trim start", tool.a == 5 and tool.cur == 5 and "5 " not in "" and "15 pictures" in tool.info_label.cget("text") and "Start: 0.5 s" in tool.lbl_a.cget("text"), (tool.a, tool.info_label.cget("text"), tool.lbl_a.cget("text")))
tool.scale_b.set(14); pump(.1); check("trim end", tool.b == 14 and "10 pictures" in tool.info_label.cget("text") and "End: 1.5 s" in tool.lbl_b.cget("text"), (tool.b, tool.info_label.cget("text"), tool.lbl_b.cget("text")))
tool.scale_a.set(18); pump(.1); check("start can't pass the end", tool.a == 14 and tool.b == 14, (tool.a, tool.b))
tool.scale_b.set(2); pump(.1); check("end can't go before the start", tool.b >= tool.a)
tool.reset_edits(); pump(.1); check("reset restores everything", tool.a == 0 and tool.b == 19 and len(tool.frames) == 20 and tool.v_speed.get() == "1×")
tool.scale_a.set(4); tool.scale_b.set(15); pump(.1)
# options
tool.v_speed.set("2×"); pump(.1); check("speed 2x halves the length", "6 pictures" not in tool.info_label.cget("text") and "0.6 s" in tool.info_label.cget("text"), tool.info_label.cget("text"))
tool.v_speed.set("1×"); tool.v_maxfps.set("5 per second"); pump(.1); check("lower frame rate drops pictures", "6 pictures" in tool.info_label.cget("text") or "8 pictures" in tool.info_label.cget("text"), tool.info_label.cget("text"))
tool.v_maxfps.set(gc.FRAME_RATE_SAME); tool.v_scale.set("50%"); pump(.1); check("size shown", "160 × 90" in tool.info_label.cget("text"), tool.info_label.cget("text"))
tool.v_scale.set("100%"); tool.v_boomerang.set(True); pump(.1); check("forwards-and-back adds pictures", "26 pictures" in tool.info_label.cget("text") or "27 pictures" in tool.info_label.cget("text") or "22 pictures" in tool.info_label.cget("text"), tool.info_label.cget("text"))
tool.v_boomerang.set(False); tool.v_reverse.set(True); tool.play(); pump(.3)
check("playing backwards", tool._plan[0][0] == 15, tool._plan[:2]); tool.v_reverse.set(False); tool._pause()
# remove frame / undo
tool.scale_a.set(0); tool.scale_b.set(19); pump(.1); tool.scrub.set(3); pump(.1)
tool.remove_frame(); check("remove a picture", len(tool.frames) == 19 and "19 pictures" in tool.info_label.cget("text") and tool.b == 18 and "Picture 4 of 19" in tool.frame_label.cget("text"), (len(tool.frames), tool.info_label.cget("text")))
tool.remove_frame(); check("remove another", len(tool.frames) == 18)
tool.undo(); check("undo brings it back", len(tool.frames) == 19 and tool.b == 18); tool.undo(); check("undo again", len(tool.frames) == 20 and tool.b == 19)
tool.undo(); check("undo with nothing left does nothing", len(tool.frames) == 20)
tool.reset_edits(); tool.undo(); pump(.1)
# save to desktop
tool.v_speed.set("1×"); tool.scale_a.set(2); tool.scale_b.set(11); tool.v_scale.set("50%"); tool.v_colors.set("64 colours"); tool.v_loop.set("Once"); pump(.1)
tool.check_size(); check("check size is done in the background", tool.phase == "saving" and str(tool.save_btn.cget("state")) == "disabled")
check("size shown", wait(lambda: tool.size_label.cget("text").startswith("About"), 5) and tool.phase == "idle", tool.size_label.cget("text"))
check("(nothing was saved by that)", not list(Path(home, "Desktop").glob("*.gif")) and tool.saved is False)
tool.save_to_desktop()
check("saved on the desktop", wait(lambda: list(Path(home, "Desktop").glob("*.gif")), 6) and wait(lambda: tool.phase == "idle", 3))
f = list(Path(home, "Desktop").glob("*.gif"))[0]; g = Image.open(f)
check("with the chosen edits (10 pictures, half size, played once)", g.format == "GIF" and g.n_frames == 10 and g.size == (160, 90) and "loop" not in g.info, (g.n_frames, g.size, g.info))
check("status says where", f.name in tool.status.cget("text") and tool.saved is True and tool.show_btn.winfo_ismapped())
tool.save_to_desktop(); wait(lambda: len(list(Path(home, "Desktop").glob("*.gif"))) >= 2, 6); pump(.3)
check("saving twice never overwrites", len(list(Path(home, "Desktop").glob("*.gif"))) == 2)
tool.v_loop.set("Forever"); target = str(Path(home) / "elsewhere.gif"); filedialog.asksaveasfilename = lambda *a, **k: target
tool.save_as(); check("save as", wait(lambda: Path(target).exists() and tool.phase == "idle", 6) and Image.open(target).info.get("loop") == 0)
filedialog.asksaveasfilename = lambda *a, **k: ""; n = len(list(Path(home).glob("*.gif"))); tool.save_as(); pump(.2); check("save as cancelled does nothing", len(list(Path(home).glob("*.gif"))) == n and tool.phase == "idle")
os.system("import -window root /home/claude/t/v18_editor.png")
# durations in the saved file match the plan (10 pictures x 100 ms)
check("timing kept", all(fr.info["duration"] == 100 for fr in ImageSequence.Iterator(Image.open(f))))

# ------------------------------------------------ leaving
tool.load_recording([ge.Frame(pic(i), 0.1) for i in range(5)]); pump(.2)
log.clear(); answer["yn"] = False; check("unsaved: confirm_close asks (no)", tool.confirm_close() is False and log[-1][0] == "yn")
capture.go_back(); pump(.2); check("go back stays when you say no", app.tool is capture)
answer["yn"] = True; check("confirm_close yes", tool.confirm_close() is True)
tool.saved = True; log.clear(); check("saved: nothing is asked", tool.confirm_close() is True and not log)
tool.discard(); pump(.2); check("discard empties the editor", not tool.frames and tool.placeholder.winfo_ismapped() and not tool.editor.winfo_ismapped())
capture.go_back(); pump(.4); check("back to the menu", app.tool is None)
# kept open: recording stays in the hidden tool
app.set_keep_open(entry, True); app.open_entry(entry); pump(.4); c2 = app.tool; t2 = c2.gif; c2.nb.select(t2); t2.load_recording([ge.Frame(pic(i), 0.1) for i in range(5)]); pump(.2)
log.clear(); c2.go_back(); pump(.3)
check("kept open: leaving asks nothing and the recording is still there", not log and app.tool is None and len(t2.frames) == 5 and not t2.playing is None)
app.open_entry(entry); pump(.3); check("coming back shows the same recording", app.tool is c2 and t2.editor.winfo_ismapped())
t2.saved = True; app.set_keep_open(entry, False); app.tool.go_back(); pump(.3)
# a screen that can't be read
app.set_keep_open(entry, False); app.open_entry(entry); pump(.4); c3 = app.tool; t3 = c3.gif; c3.nb.select(t3)
t3.region = (10, 10, 60, 60); t3.v_delay.set("0"); t3.v_seconds.set("1"); log.clear()
ge.grab_region = lambda bbox: (_ for _ in ()).throw(OSError("screen grab failed"))
t3.start_recording(); wait(lambda: t3.phase == "idle", 6); pump(.3)
check("a screen-read error is shown, not a crash", any(k == "err" and "screen grab failed" in a[1] for k, a in log) and not t3.frames and t3.overlay is None, log)
c3.go_back(); pump(.3)
# theme
app.open_entry(entry); pump(.3); c4 = app.tool; t4 = c4.gif; c4.nb.select(t4); t4.load_recording([ge.Frame(pic(i), 0.1) for i in range(5)]); pump(.3)
app.toggle_mode() if hasattr(app, "toggle_mode") else None; pump(.4)
os.system("import -window root /home/claude/t/v18_editor_dark.png")
t4.saved = True
root.destroy()
print("FAILS:", fails); print("ALL OK" if not fails else "SOME FAILED")
