"""V36 Video tools window: the Trim / Edit tabs, the media bin, the timeline, the inspector, the preview, playing, export and saving."""
import os, sys, tempfile, time, subprocess, types
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from PIL import Image
from toolbox_app import video_edit_engine as ve, trim_engine as te, news, theme
from toolbox_app.tools import videotrim as vt, videoedit as vx
from toolbox_app.core import find_ffmpeg
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)
news.reset()
messagebox.askyesno = lambda *a, **k: True
messagebox.showwarning = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
ff = find_ffmpeg(); wd = tempfile.mkdtemp()
def make(name, src, dur, audio=True):
    p = os.path.join(wd, name)
    cmd = [ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"{src}=size=320x180:rate=30"]
    if audio: cmd += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]
    subprocess.run(cmd + ["-t", str(dur), "-c:v", "libx264", "-pix_fmt", "yuv420p"] + (["-c:a", "aac"] if audio else []) + [p], check=True); return p
A, B = make("a.mp4", "testsrc2", 4), make("b.mp4", "smptebars", 3, False)
M = os.path.join(wd, "m.wav"); subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000", "-t", "5", M], check=True)
IMG = os.path.join(wd, "p.png"); Image.new("RGB", (200, 100), "#ff8800").save(IMG)
root = tk.Tk(); root.geometry("1250x900+0+0")
tool = vt.VideoTrimTool(root, lambda: None); tool.pack(fill="both", expand=True)
ed = tool.editor
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=25):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
pump(.6)
theme.apply_theme_tree(tool, theme.PALETTES["dark"]); tool.apply_theme_extras(theme.PALETTES["dark"]); pump(.3)
check("title and tabs", tool.TITLE == "Video tools" and set(tool._tab_frames) == {"trim", "edit"} and tool._tab_text["edit"].startswith("\u2605"), tool._tab_text)
check("the trim tab still works (a file can be opened)", tool.open_file(A) and until(lambda: tool.info is not None) and tool.info.duration > 3)
tool.nb.select(tool.edit_scroll); pump(.4)
check("opening the Edit tab takes its star away", not news.is_new("Video trimmer::edit"))
check("an empty timeline", ed.project.clips == [] and not ed.split_btn["state"] == "normal")
# import + add
ed.import_media([A, B, M, IMG, "/missing.mp4"])
check("the bin lists what was imported (not what is missing)", ed.bin.size() == 4 and len(ed.media) == 4)
ed.bin.selection_clear(0, "end"); ed.bin.selection_set(0); ed.add_selected_media(); pump(.4)
check("a video goes on the timeline", len(ed.project.clips) == 1 and ed.sel == ("clip", 0))
check("the first clip decides the picture size", ed.project.canvas == (1280, 720))
ed.add_media(B); ed.add_media(IMG); pump(.3)
check("more clips go after it", [Path(c.path).name for c in ed.project.clips] == ["a.mp4", "b.mp4", "p.png"], [Path(c.path).name for c in ed.project.clips])
check("blocks are drawn", len([b for b in ed.blocks if b[0] == "clip"]) == 3)
ed.add_media(M); pump(.2)
check("a sound becomes music", len(ed.project.music) == 1 and ed.sel == ("music", 0))
check("the time label", "0:00.00 / " in ed.time_label.cget("text") and ve.format_time(ed.project.duration) in ed.time_label.cget("text"))
until(lambda: ed.frame_photo is not None, 15)
check("a preview picture arrives", ed.frame_photo is not None)
# seeking
ed.seek(1.0); pump(.3)
check("seek moves the playhead", abs(ed.head - 1.0) < 1e-6 and "0:01.00" in ed.time_label.cget("text"))
ed.step(1); check("one frame step", abs(ed.head - (1.0 + 1 / 30.0)) < 1e-6)
# split
ed.seek(2.0)
check("split at the playhead", ed.split_now() and len(ed.project.clips) == 4 and ed.sel == ("clip", 1), ed.sel)
ed.seek(0.0)
check("split off a clip refused with a hint", ed.split_now() is False and "playhead" in ed.status_var.get())
check("undo and redo", ed.undo() and len(ed.project.clips) == 3 and ed.redo() and len(ed.project.clips) == 4 and ed.undo())
# timeline clicks
tl = ed.tl
def ev(x, y): return types.SimpleNamespace(x=x, y=y, x_root=x, y_root=y)
blk = [b for b in ed.blocks if b[0] == "clip"][1]
ed._tl_press(ev((blk[2] + blk[3]) / 2, (blk[4] + blk[5]) / 2)); ed._tl_release(None)
check("clicking a clip selects it and shows the inspector", ed.sel == ("clip", 1) and "speed" in ed.vars and "Clip:" in "".join(w.cget("text") for w in ed.insp_inner.winfo_children() if isinstance(w, tk.Label)))
ed._tl_press(ev(ed._x(1.5), 10)); ed._tl_release(None)
check("clicking the ruler moves the playhead", abs(ed.head - 1.5) < 0.2)
ed._tl_press(ev(ed._x(2.0), ed.rows["v"][0] + 20)); ed._tl_motion(ev(ed._x(2.0), 30)); ed._tl_release(None)
# trimming the right edge of clip 0 (4 s) to 3 s
b0 = [b for b in ed.blocks if b[0] == "clip"][0]
ed._tl_press(ev(b0[3] - 2, (b0[4] + b0[5]) / 2)); check("grabbing the edge", ed._drag["mode"] == "out", ed._drag)
ed._tl_motion(ev(ed._x(3.0), (b0[4] + b0[5]) / 2)); ed._tl_release(None)
check("dragging the edge trims the clip", abs(ed.project.clips[0].end - 3.0) < 0.15, ed.project.clips[0].end)
ed.undo()
# dragging a clip to move it
b0 = [b for b in ed.blocks if b[0] == "clip"][0]; b1 = [b for b in ed.blocks if b[0] == "clip"][1]
ed._tl_press(ev(b0[2] + 40, (b0[4] + b0[5]) / 2)); ed._tl_motion(ev(b1[2] + 40, (b0[4] + b0[5]) / 2)); ed._tl_release(None)
check("dragging a clip over the next one moves it", Path(ed.project.clips[0].path).name == "b.mp4" and ed.project.undo_stack, [Path(c.path).name for c in ed.project.clips])
ed.undo(); pump(.2)
# the inspector changes things
ed.sel = ("clip", 0); ed.refresh_inspector()
ed.vars["speed"].set("2"); ed._spin_done(ed.vars["speed"], lambda v: ed._set(0, "speed", v)); pump(.2)
check("speed from the inspector", ed.project.clips[0].speed == 2.0 and ed.project.clips[0].duration < 2.1)
ed.vars["speed"].set("banana"); ed._spin_done(ed.vars["speed"], lambda v: ed._set(0, "speed", v))
check("a bad number is ignored", ed.project.clips[0].speed == 2.0)
ed._set(0, "speed", 1.0)
ed._set(0, "brightness", 0.2); ed._set(0, "flip", True); ed._set(0, "turn", 90); pump(.2)
check("the timeline shows the effects", "colour" in ed.project.clips[0].effect_text() and "flipped" in ed.project.clips[0].effect_text())
ed._reset_look(0)
check("reset look", ed.project.clips[0].brightness == 0 and not ed.project.clips[0].flip and ed.project.clips[0].turn == 0)
ed.sel = ("clip", 1); ed.refresh_inspector()
check("a later clip has a transition choice", any(w.winfo_class() == "TCombobox" for w in ed.insp_inner.winfo_children() for w in [w] + list(w.winfo_children())))
ed._set(1, "trans_kind", "crossfade"); ed._set(1, "trans_seconds", 1.0)
check("cross-fade shortens the project", ed.project.layout()[1][1] < ed.project.layout()[0][2])
ed._set(1, "trans_kind", "cut")
# text
i = ed.add_text(); pump(.2)
check("a text is added at the playhead", ed.sel == ("text", i) and "text" in ed.vars)
ed.vars["text"].delete("1.0", "end"); ed.vars["text"].insert("1.0", "Hello!"); ed._set_text(i, text="Hello!")
check("text edit", ed.project.texts[i].text == "Hello!")
ed.seek(ed.project.texts[i].start + .1); pump(.3)
vb = ed.view_box
ed._view_press(ev(vb[0] + vb[2] * 0.25, vb[1] + vb[3] * 0.25)); ed._view_release(None)
check("dragging the text in the preview places it", abs(ed.project.texts[i].x - 0.25) < 0.02 and abs(ed.project.texts[i].y - 0.25) < 0.02, (ed.project.texts[i].x, ed.project.texts[i].y))
until(lambda: not ed._frame_busy, 10)
check("the text track has a block", any(b[0] == "text" for b in ed.blocks))
# delete things
ed.sel = ("text", i); check("delete text", ed.delete_selected() and not ed.project.texts)
ed.sel = ("music", 0); ed.refresh_inspector(); ed._set_music(0, volume=0.3)
check("music from the inspector", abs(ed.project.music[0].volume - 0.3) < 1e-6)
# save / open the project
sp = os.path.join(wd, "my.tbxvid")
check("save project", ed.save_project(sp) and os.path.isfile(sp) and not ed.project.dirty)
before = ve.project_key(ed.project)
ed.new_project(); check("new project is empty", not ed.project.clips and not ed.media or not ed.project.clips)
check("open project", ed.open_project(sp) and ve.project_key(ed.project) == before and len(ed.media) >= 3)
# export
ed.project.set_canvas((320, 180), 24)
outp = os.path.join(wd, "out.mp4")
vx.VideoEditor.ask_export = staticmethod(lambda e, name: outp)
check("export starts", ed.export_dialog() and ed.exporting and str(ed.export_btn["state"]) == "disabled")
check("export ends", until(lambda: not ed.exporting, 90) and os.path.isfile(outp) and "Exported" in ed.status_var.get(), ed.status_var.get())
check("the exported video has the project's length", abs(te.probe(outp).duration - ed.project.duration) < 0.5, (te.probe(outp).duration, ed.project.duration))
# play
ed.seek(0.0)
ed.toggle_play(); pump(.1)
check("play prepares a preview first", ed.preparing or ed.playing)
check("then plays", until(lambda: ed.playing, 90) and ed.play_btn.cget("text") == "\u23F8")
pump(1.5)
check("the playhead moves while playing", ed.head > 0.8, ed.head)
ed.toggle_play(); pump(.3)
check("stop", not ed.playing and ed.play_btn.cget("text") == "\u25B6" and ed.play_state is None)
# playing a second time with no changes reuses the preview
key = ed.preview_key
ed.seek(ed.project.duration - 1.5); ed.toggle_play(); pump(.3)
check("no second preview render when nothing changed", ed.playing and ed.preview_key == key)
until(lambda: not ed.playing, 20)
check("it stops at the end", not ed.playing)
# cancel a preview
ed.project.set_prop(0, "speed", 1.5); ed.toggle_play(); ed.toggle_play(); pump(.5)
check("stopping while preparing cancels", not ed.preparing and not ed.playing)
# open_file from the launcher / the Clipper
check("a file sent to the editor goes on the timeline", tool.open_file_in_tab(B, "edit") and ed.project.clips[-1].path == B)
check("needs_saving after changes", tool.needs_saving())
# the project can't export while a file is missing
ed.project.clips[0].path = "/gone.mp4"
check("export refuses missing files", ed.export_dialog() is False)
tool.destroy(); root.destroy()
print("FAILS:", FAILS)
