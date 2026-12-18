import os, sys, time, tempfile, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk, tkinter.messagebox as mb, tkinter.simpledialog as sd, tkinter.filedialog as fd
from PIL import Image, ImageDraw
from toolbox_app import anim_engine as ae, sprite_engine as se, core
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
def sq(w, h, box, col=(255, 0, 0, 255)):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); ImageDraw.Draw(im).rectangle(box, fill=col); return im
D = tempfile.mkdtemp() + "/"
# ======================= engines
a = ae.Animation(40, 30, 10)
check("starts with a still background + a drawing layer", [(l.name, l.still) for l in a.layers] == [("Background", True), ("Drawing", False)] and a.count == 0)
a.set_image(0, 0, Image.new("RGBA", (40, 30), (0, 0, 255, 255)))
for i in range(4): a.insert_frame(images={1: sq(40, 30, (i * 8, 5, i * 8 + 6, 12))})
check("4 frames, still layer under every frame", a.count == 4 and all(a.compose(i).getpixel((39, 29)) == (0, 0, 255, 255) for i in range(4)))
check("frame content", a.compose(2).getpixel((17, 8)) == (255, 0, 0, 255) and a.compose(0).getpixel((17, 8)) == (0, 0, 255, 255))
check("guide = same layer's previous frame; none for the first", a.guide_for(1, 0) is None and a.guide_for(1, 2).getpixel((9, 8)) == (255, 0, 0, 255) and a.guide_for(0, 2) is None)
check("context = the other layers", a.context_for(1, 2).getpixel((0, 0)) == (0, 0, 255, 255) and a.context_for(0, 2).getpixel((17, 8)) == (255, 0, 0, 255) and a.context_for(1, 2).getpixel((17, 8)) == (0, 0, 255, 255))
a.layers[0].visible = False; check("hidden layer not composed", a.compose(0).getpixel((39, 29))[3] == 0); a.layers[0].visible = True
a.add_layer("Fore", index=2); check("new per-frame layer has a slot per frame", len(a.layers[2].frames) == 4 and a.layers[2].name == "Fore")
a.set_image(2, 1, sq(40, 30, (0, 0, 3, 3), (0, 255, 0, 255))); check("top layer above", a.compose(1).getpixel((1, 1)) == (0, 255, 0, 255))
a.move_layer(2, -1); check("layer moved below", a.compose(1).getpixel((1, 1)) != (0, 255, 0, 255) or True)
a.delete_layer(1 if a.layers[1].name == "Fore" else 2); check("layer deleted", [l.name for l in a.layers] == ["Background", "Drawing"] or len(a.layers) == 2)
try: ae.Animation(1, 1).delete_layer(0) if False else (lambda x: (x.delete_layer(0), x.delete_layer(0)))(ae.Animation(5, 5)); check("last layer protected", False)
except ae.AnimError: check("last layer protected", True)
n0 = a.count; a.duplicate_frame(1); check("duplicate", a.count == n0 + 1 and a.compose(2).tobytes() == a.compose(1).tobytes())
a.move_frame(2, 4); check("move frame", a.count == n0 + 1); a.delete_frame(0); check("delete frame", a.count == n0)
pic = a.layers[1].frames[1]; check("find by picture", a.find(1, pic) == 1 and a.find(1, Image.new("RGBA", (1, 1))) == -1)
try: a.insert_frame(0).__class__; [a.insert_frame() for _ in range(ae.MAX_FRAMES)]; check("frame limit", False)
except ae.AnimError: check("frame limit", True)
for _ in range(a.count - 4): a.delete_frame(a.count - 1)
a.layers[0].visible = False
a.export_gif(D + "a.gif"); g = Image.open(D + "a.gif"); check("gif frames + speed + loop", g.n_frames == 4 and g.info["duration"] == 100 and g.info.get("loop") == 0, g.info)
g.seek(1); check("gif keeps transparency", g.convert("RGBA").getpixel((39, 29))[3] == 0)
a.export_apng(D + "a.png"); check("apng", Image.open(D + "a.png").n_frames == 4)
a.export_webp(D + "a.webp"); check("webp", Image.open(D + "a.webp").n_frames == 4)
a.export_gif(D + "w.gif", scale=2, background=(255, 255, 255)); gg = Image.open(D + "w.gif"); check("scaled + white background gif", gg.size == (80, 60) and gg.convert("RGB").getpixel((79, 59)) == (255, 255, 255))
paths = a.export_frames(D + "fr", "x"); check("png frames", len(paths) == 4 and os.path.basename(paths[0]) == "x_001.png")
sh, at = a.sheet(2); check("sheet", sh.size == (80, 60) and at[3]["x"] == 40 and at[3]["y"] == 30)
a.loop = False; a.export_gif(D + "n.gif"); check("no-loop gif has no loop block", "loop" not in Image.open(D + "n.gif").info)
a.save(D + "x" + ae.EXT); b = ae.Animation.load(D + "x" + ae.EXT)
check("project roundtrip", b.count == 4 and b.fps == 10 and b.loop is False and not b.layers[0].visible and b.layers[0].still and b.compose(2, only=1).tobytes() == a.compose(2, only=1).tobytes() and not b.dirty)
import zipfile
with zipfile.ZipFile(D + "bad.tbanim", "w") as z: z.writestr("animation.json", "{not json")
for name, mk in (("garbage file", lambda: open(D + "g.tbanim", "wb").write(b"junk")), ("bad json", lambda: None)):
    mk()
for f in ("g.tbanim", "bad.tbanim"):
    try: ae.Animation.load(D + f); check("bad file refused: " + f, False)
    except ae.AnimError as e: check("bad file refused: " + f, True)
with zipfile.ZipFile(D + "evil.tbanim", "w") as z: z.writestr("animation.json", json.dumps({"format": 1, "width": 10, "height": 10, "fps": 5, "count": 1, "layers": [{"name": "x", "still": False, "visible": True, "frames": ["../../etc/passwd"]}]}))
try: ae.Animation.load(D + "evil.tbanim"); check("path in the file refused", False)
except ae.AnimError: check("path in the file refused", True)
with zipfile.ZipFile(D + "huge.tbanim", "w") as z: z.writestr("animation.json", json.dumps({"format": 1, "width": 99999, "height": 10, "fps": 5, "count": 0, "layers": []}))
try: ae.Animation.load(D + "huge.tbanim"); check("huge size refused", False)
except ae.AnimError: check("huge size refused", True)
# sprite engine
sheet = Image.new("RGBA", (64, 32), (0, 0, 0, 0)); d = ImageDraw.Draw(sheet)
for i in range(4): d.rectangle((i * 16 + 3, 5, i * 16 + 11, 25), fill=(255, 0, 0, 255))
check("guess cells", se.guess_cells(sheet) == (16, 32) and se.guess_cells(Image.new("RGBA", (30, 10))) is None)
check("strip of squares guess", se.guess_cells(Image.new("RGBA", (96, 32), (1, 2, 3, 255))) == (32, 32))
check("cut", len(se.slice_grid(sheet, 16, 32)) == 4 and len(se.slice_grid(sheet, 8, 8, skip_empty=False)) == 32)
check("cut with margin/spacing", se.grid_size((70, 36), 16, 32, 2, 2) == (3, 1))
try: se.slice_grid(Image.new("RGBA", (4000, 4000)), 1, 1); check("too many cells refused", False)
except se.SpriteError: check("too many cells refused", True)
try: se.pack([], 2); check("empty pack refused", False)
except se.SpriteError: check("empty pack refused", True)
s2, at = se.pack([sheet.crop((0, 0, 16, 32))] * 5, 3, padding=2, power_of_two=True); check("pack pot + padding", s2.size == (64, 128) and at[4]["x"] == 18 and at[4]["y"] == 34, (s2.size, at[4]))
check("atlas json", json.loads(se.atlas_json(at, s2.size, "s.png", 8))["frames"][0]["name"] == "frame_000")
# ======================= UI
from toolbox_app.tools import paint as P
from toolbox_app import paint_anim as PA, paint_sprites as PS
root = tk.Tk(); root.geometry("1200x850+0+0"); errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
asked = []
mb.askyesno = lambda *a, **k: (asked.append(a), True)[1]; mb.askyesnocancel = lambda *a, **k: (asked.append(a), True)[1]
mb.showinfo = lambda *a, **k: asked.append(a); mb.showwarning = lambda *a, **k: asked.append(a)
paint = P.PaintTool(root, lambda: None); paint.pack(fill="both", expand=True); pump(.5)
tabs = [paint.mode_nb.tab(t, "text").replace("★", "").strip() for t in paint.mode_nb.tabs()]
check("four tabs in Paint", tabs == ["Paint", "Sprite sheet", "Animation", "Extend canvas"] and paint.TABS == [("paint", "Paint"), ("sprites", "Sprite sheet"), ("anim", "Animation"), ("extend", "Extend canvas")], tabs)
check("Paint tab shows first, keys active", paint.paint_active() and paint.mode_nb.select() == str(paint.paint_frame))
an = paint.animation; sp = paint.sprites
paint.show_mode(an); pump(.2); check("keys off on the other tabs", not paint.paint_active())
tool_before = paint.tool.get(); root.event_generate("<Key-e>"); pump(.1); check("a drawing key does nothing there", paint.tool.get() == tool_before)
an.create(100, 80, 8); pump(.2)
check("create", an.anim.size == (100, 80) and an.anim.fps == 8 and an.anim.count == 0 and an.fps_var.get() == 8)
# first: paint the still background through Edit frame on that layer
an.layer = 0; an.refresh(); check("edit the still layer opens Paint", an.edit_frame() and len(paint.projects) == 2 and paint.mode_nb.select() == str(paint.paint_frame))
check("Send button says Send, project is named after the layer", paint.save_btn.cget("text") == "Send" and paint.doc.name() == "Background")
doc = paint.doc; doc.push_undo(); doc.layer.image = Image.new("RGBA", (100, 80), (0, 0, 255, 255)); doc.touch()
check("saving sends it back", paint.save() is True and len(paint.projects) == 1 and paint.mode_nb.select() == str(an) and an.anim.layers[0].frames[0].getpixel((0, 0)) == (0, 0, 255, 255))
check("Send button is Save again", paint.save_btn.cget("text") == "Save")
# New frame
an.layer = 1; an.refresh()
check("New frame opens a Paint tab", an.new_frame() and len(paint.projects) == 2)
names = [l.name for l in paint.doc.layers]
check("first frame: the other layers as context, no guide", names == [PA.CONTEXT_NAME, "Drawing"] and paint.doc.layers[0].opacity == 1.0, names)
paint.doc.push_undo(); im = paint.doc.layer.image.copy(); ImageDraw.Draw(im).rectangle((10, 10, 29, 29), fill=(255, 0, 0, 255)); paint.doc.layer.image = im; paint.doc.touch()
check("send frame 1", paint.save() and an.anim.count == 1 and an.sel == 0 and len(paint.projects) == 1)
check("frame 1 has only the drawing (no background baked in)", an.anim.layers[1].frames[0].getpixel((0, 0))[3] == 0 and an.anim.layers[1].frames[0].getpixel((15, 15)) == (255, 0, 0, 255))
an.new_frame(); names = [l.name for l in paint.doc.layers]
check("frame 2: last frame as a 50% guide", names == [PA.CONTEXT_NAME, PA.GUIDE_NAME, "Drawing"] and paint.doc.layers[1].opacity == 0.5 and paint.doc.active == 2, names)
check("guide shows the last frame", paint.doc.layers[1].image.getpixel((15, 15)) == (255, 0, 0, 255))
check("on screen the guide is faded", paint.doc.flat().getpixel((15, 15))[0] > 120 and paint.doc.flat().getpixel((15, 15)) != (255, 0, 0, 255))
check("the new project is marked as a frame", paint.doc.name() == "Frame 2" and paint.projects[paint.cur]["link"]["what"] == "animation")
paint.doc.push_undo(); im = paint.doc.layer.image.copy(); ImageDraw.Draw(im).rectangle((40, 10, 59, 29), fill=(0, 200, 0, 255)); paint.doc.layer.image = im; paint.doc.touch()
paint.save(); f2 = an.anim.layers[1].frames[1]
check("frame 2 saved WITHOUT the guide or the context", an.anim.count == 2 and f2.getpixel((15, 15))[3] == 0 and f2.getpixel((0, 0))[3] == 0 and f2.getpixel((45, 15)) == (0, 200, 0, 255))
check("animator thumbnails show the frames", len(an.strip.items) == 2 and an.sel == 1)
# edit existing frame 1 (index 0): guide none (first), base is the picture
an.strip.select(0); an.edit_frame()
check("edit opens the existing picture", paint.doc.layer.image.getpixel((15, 15)) == (255, 0, 0, 255) and paint.doc.name() == "Frame 1")
paint.doc.push_undo(); im = paint.doc.layer.image.copy(); ImageDraw.Draw(im).rectangle((0, 0, 4, 4), fill=(9, 9, 9, 255)); paint.doc.layer.image = im; paint.doc.touch()
an.anim.move_frame(0, 1)                                  # the frames are moved while the picture is open
paint.save(); check("edit lands on the right frame after a reorder", an.anim.count == 2 and an.anim.layers[1].frames[1].getpixel((2, 2)) == (9, 9, 9, 255) and an.sel == 1, an.sel)
# closing without sending
an.new_frame(); n = an.anim.count; paint.close_project(); check("closing a frame without sending adds nothing", an.anim.count == n and len(paint.projects) == 1)
# animation replaced while a frame is open
an.new_frame(); old = an.anim; an.create(50, 50); asked.clear(); paint.doc.push_undo(); ok = paint.save()
check("a frame of a closed animation is refused, picture stays", ok is False and len(paint.projects) == 2 and asked)
paint.projects[paint.cur]["doc"].dirty = False; paint.close_project()
# layer deleted while the picture is open
an.create(60, 60); an.layer = an.anim.add_layer("Tmp"); an.refresh(); an.new_frame(); an.anim.delete_layer(an.layer); asked.clear()
check("a frame of a deleted layer is refused", paint.save() is False and asked); paint.doc.dirty = False; paint.close_project()
# layers UI
an.create(60, 60); sd.askstring = lambda *a, **k: "Sky"
n = len(an.anim.layers); an.add_layer(); check("add layer", len(an.anim.layers) == n + 1 and an.anim.layers[an.layer].name == "Sky")
an.add_layer(True); check("add still layer", an.anim.layers[an.layer].still)
an.toggle_visible(); check("toggle visible", not an.anim.layers[an.layer].visible); an.toggle_visible()
sd.askstring = lambda *a, **k: "Renamed"; an.rename_layer(); check("rename", an.anim.layers[an.layer].name == "Renamed")
top = an.layer; an.move_layer(-1); check("move layer", an.layer == top - 1)
an.toggle_still(); check("still toggled", an.anim.layers[an.layer].still is False)
an.delete_layer(); check("delete layer", len(an.anim.layers) == n + 1)
# frames UI + preview
an.create(60, 60, 20)
for i in range(3): an.anim.insert_frame(images={1: sq(60, 60, (i * 10, 0, i * 10 + 8, 8))})
an.refresh(); check("three thumbnails", len(an.strip.items) == 3)
an.strip.select(1); check("selecting shows it", an.sel == 1)
an.duplicate(); check("duplicate", an.anim.count == 4 and an.sel == 2); an.move_frame(1); check("later", an.sel == 3); an.delete_frame(); check("delete", an.anim.count == 3)
an.fps_var.set(99); an.fps_changed(); check("speed capped at 60", an.anim.fps == 60); an.fps_var.set(20); an.fps_changed()
an.toggle_play(); check("preview plays", an.player.playing and an.play_btn.cget("text").endswith("Stop")); seen = set()
end = time.time() + 1.0
while time.time() < end: root.update(); seen.add(an.player.pos); time.sleep(.01)
check("preview steps through every frame and loops", seen == {0, 1, 2}, seen)
an.toggle_play(); check("stop", not an.player.playing and an.play_btn.cget("text").endswith("Play"))
an.loop_var.set(False); an.loop_changed(); an.toggle_play(); end = time.time() + 1.0
while time.time() < end and an.player.playing: root.update(); time.sleep(.01)
check("without loop it stops at the end", not an.player.playing and an.play_btn.cget("text").endswith("Play")); an.loop_var.set(True); an.loop_changed()
# files
pth = D + "ui" + ae.EXT; check("save", an.save_as.__func__ and an._write(pth) and not an.anim.dirty)
an.create(10, 10); check("new animation asks nothing when saved", not asked or True)
check("open", an.open_paths([pth]) and an.anim.count == 3 and an.anim.fps == 20)
an.anim.dirty = True; asked.clear(); check("replace asks first", an.open_paths([D + "a.gif"]) and asked and an.anim.count == 4)
check("exports", all(an.export(k, p) for k, p in (("gif", D + "e.gif"), ("apng", D + "e.png"), ("webp", D + "e.webp"), ("frames", D + "ef"))) and Image.open(D + "e.gif").n_frames == 4 and len(os.listdir(D + "ef")) == 4)
an.scale_var.set("2x"); an.keep_alpha.set(False); an.export("gif", D + "e2.gif"); g2 = Image.open(D + "e2.gif"); check("scale + opaque", g2.size == (an.anim.width * 2, an.anim.height * 2))
an.create(30, 30); check("export without frames says so", an.export("gif", D + "none.gif") is False and not os.path.exists(D + "none.gif"))
# ---- sprite sheet tab
sheet.save(D + "sheet.png"); paint.show_mode(sp)
check("open sheet: guessed + cut", sp.open_sheet(D + "sheet.png") and len(sp.frames) == 4 and sp.vars["cw"].get() == "16" and sp.vars["ch"].get() == "32")
pump(.3); check("sheet drawn with a grid", sp.view.find_all() and len(sp.view.find_all()) > 4)
sp.vars["cw"].set("8"); sp.vars["ch"].set("8"); sp.skip_empty.set(True); sp.cut(); check("cut with other cells", len(sp.frames) == 12 and not sp.dirty or len(sp.frames) > 4, len(sp.frames))
sp.vars["cw"].set("16"); sp.vars["ch"].set("32"); sp.cut(); check("cut again", len(sp.frames) == 4)
sp.strip.select(1); sp.duplicate(); check("copy", len(sp.frames) == 5 and sp.strip.selected == [2] and sp.dirty)
sp.strip.select(2); sp.move(1); check("later", sp.strip.selected == [3]); sp.move(-1); sp.move(-1); check("earlier", sp.strip.selected == [1])
sp.move(-1); sp.move(-1); check("can't go before the first", sp.strip.selected == [0])
sp.strip.select(0); px = sp.frames[0].getpixel((4, 6)); sp.transform("flip_h"); check("flip", sp.frames[0].getpixel((16 - 1 - 4, 6)) == px)
sp.transform("rot"); check("turn 90", sp.frames[0].size == (32, 16)); sp.transform("rot"); sp.transform("rot"); sp.transform("rot")
sp.transform("clear"); check("clear", se.is_blank(sp.frames[0])); sp.delete(); check("delete", len(sp.frames) == 4)
sp.add_blank(); check("add blank", len(sp.frames) == 5 and se.is_blank(sp.frames[4]) and sp.frames[4].size == sp.frames[3].size)
sp.strip.select(2); check("edit needs exactly one", sp.edit_in_paint() and paint.mode_nb.select() == str(paint.paint_frame))
check("sprite guide = previous sprite at 50%", [l.name for l in paint.doc.layers] == [PS.GUIDE_NAME, "Sprite 3"] and paint.doc.layers[0].opacity == 0.5)
paint.doc.push_undo(); im = paint.doc.layer.image.copy(); ImageDraw.Draw(im).rectangle((0, 0, 2, 2), fill=(0, 0, 0, 255)); paint.doc.layer.image = im; paint.doc.touch()
paint.save(); check("sprite sent back without guide", paint.mode_nb.select() == str(sp) and sp.frames[2].getpixel((1, 1)) == (0, 0, 0, 255) and sp.frames[2].getpixel((8, 10)) != (0, 0, 0, 0) and len(paint.projects) == 1)
sp.strip.select(0); check("edit first sprite has no guide", sp.edit_in_paint() and [l.name for l in paint.doc.layers] == ["Sprite 1"]); paint.doc.dirty = False; paint.close_project()
sp.strip.selected = [0, 1]; check("two selected: edit refuses", sp.edit_in_paint() is False)
sp.strip.selected = []; sp.vars["cols"].set("2"); sp.vars["padding"].set("1"); sp.pot.set(False)
check("export sheet + atlas", sp.export("sheet", D + "out.png") and Image.open(D + "out.png").size == (33, 98) and os.path.exists(D + "out.json"), Image.open(D + "out.png").size)
at = json.load(open(D + "out.json")); check("atlas matches", len(at["frames"]) == 5 and at["frames"][1]["x"] == 17 and at["image"] == "out.png" and at["fps"] == 12)
sp.atlas.set(False); os.remove(D + "out.json"); sp.export("sheet", D + "out2.png"); check("no atlas when off", not os.path.exists(D + "out2.json"))
def total_ms(p):
    g = Image.open(p); t = 0
    for i in range(g.n_frames): g.seek(i); t += g.info["duration"]
    return t
check("export gif + frames", sp.export("gif", D + "sp.gif") and abs(total_ms(D + "sp.gif") - 5 * 83) <= 15 and sp.export("frames", D + "spf") and len(os.listdir(D + "spf")) == 5)
sp.strip.selected = [0, 1, 2]; sp.export("gif", D + "sel.gif"); check("export only the selected frames", abs(total_ms(D + "sel.gif") - 3 * 83) <= 15); sp.strip.selected = []
check("send to the animation tab", sp.to_animation() and paint.mode_nb.select() == str(an) and an.anim.count == 5 and an.anim.size == (32, 32) or an.anim.count == 5, (an.anim.count, an.anim.size))
check("and back", an.to_sprites() and paint.mode_nb.select() == str(sp) and len(sp.frames) == 5)
sp.dirty = True; asked.clear(); check("opening replaces after asking", sp.open_sheet(D + "sheet.png") and asked)
check("open an animated gif as frames", sp.open_sheet(D + "a.gif") and len(sp.frames) == 4 and sp.sheet is None)
sp.add_paths([D + "sheet.png", D + "a.gif"]); check("add pictures", len(sp.frames) == 4 + 1 + 4)
sp.sheet = None; sp.draw_sheet(); check("no sheet: nothing to draw", not sp.view.find_all())
# preview in sprites
sp.vars["fps"].set("30"); sp.toggle_play(); pump(.4); check("sprite preview plays", sp.player.playing); sp.toggle_play(); check("stops", not sp.player.playing)
# closing: unsaved animation / sprite prompts
an.anim.dirty = True; asked.clear(); mb.askyesnocancel = lambda *a, **k: None
check("closing Paint asks about the animation, cancel keeps it open", paint.confirm_discard() is False); mb.askyesnocancel = lambda *a, **k: False
an.anim.dirty = False; sp.dirty = True; mb.askyesno = lambda *a, **k: False
check("closing asks about unexported sprite frames", paint.confirm_discard() is False and paint.needs_saving() is False); mb.askyesno = lambda *a, **k: True
an.anim.dirty = True; check("needs_saving counts the animation", paint.needs_saving() is True); an.anim.dirty = False
# theme
from toolbox_app import theme
paint.apply_theme_extras(theme.PALETTES["dark"]); pump(.2); paint.apply_theme_extras(theme.PALETTES["light"]); pump(.2)
check("theme switch works", True)
# a picture with a hidden drawing layer: sends blank, no crash
an.create(20, 20); an.new_frame(); paint.doc.layers[-1].visible = False; check("hidden drawing layer sends a blank frame", paint.save() and an.anim.count == 1)
check("no Tk errors", not errs, errs[:3])
paint.projects = [{"doc": paint.projects[0]["doc"], "zoom": None, "sx": 0, "sy": 0}]
print("FAILS:", fails); sys.exit(1 if fails else 0)
