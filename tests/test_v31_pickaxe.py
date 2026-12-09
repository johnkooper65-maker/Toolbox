import os, sys, tempfile, time, types
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, achievements, killswitch as ks, system, secret_pickaxe as sp
from toolbox_app.core import save_config
core.DATA_DIR = Path(tempfile.mkdtemp()); sp.DATA_DIR = core.DATA_DIR
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)

# ---- pure parts
segs = [len(sp.crack_segments(7, 132, 132, s)) for s in range(0, 11)]
check("the crack grows with every blow", segs[0] == 0 and all(a <= b for a, b in zip(segs, segs[1:])) and segs[10] > segs[1] > 0, segs)
check("same seed, same crack", sp.crack_segments(7, 132, 132, 6) == sp.crack_segments(7, 132, 132, 6) != sp.crack_segments(8, 132, 132, 6))
check("the crack stays inside the tile", all(0 <= v <= 132 for s in sp.crack_segments(3, 132, 132, 10) for p in s for v in p))
cells = sp.shard_cells(1000, 700)
check("the pieces cover the window exactly", sum(w * h for _, _, w, h in cells) == 1000 * 700 and len(cells) > 20)
y, vy, done, bounces, n = 0.0, 0.0, False, 0, 0
prev = 0.0
while not done and n < 2000:
    y, vy, done = sp.fall_step(y, vy, 0.016, 500.0); n += 1
    if prev > 0 and vy < 0: bounces += 1
    prev = vy
check("the pickaxe bounces a few times and then lies still", done and 1 <= bounces <= 6 and y == 500.0, (bounces, n))
check("the sign swings out and settles", abs(sign := sp.sign_angle(0)) > 20 and abs(sp.sign_angle(9)) < 0.5, sp.sign_angle(9))
h, head, tip = sp.pickaxe_shape(-35.0)
check("the pickaxe has a handle and a head", len(h) == 4 and len(head) == 16 and len(tip) == 2)
img = sp.make_avatar(96)
check("a round picture is made without a file", img is not None and img.size == (96, 96) and img.getpixel((0, 0))[3] == 0 and img.getpixel((48, 48))[3] == 255)
from PIL import Image
Image.new("RGB", (40, 60), "#ff0000").save(sp.pfp_path() or os.path.join(core.DATA_DIR, sp.PFP_NAME))
img = sp.make_avatar(50)
check("a picture in the data folder is used", sp.pfp_path() is not None and img.getpixel((25, 25))[:3] == (255, 0, 0))
os.remove(sp.pfp_path())

# ---- the menu
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
app = launcher.Launcher(root); pump(.6)
g = app.grid_widget; S = g.secret
def at_home():
    bb = S.btn_box
    h = g._sb_target(sp.HOME_ANCHOR, opened=False)
    return bb is not None and abs((bb[0] + bb[2]) / 2 - (h[0] + h[2]) / 2) < 2 and abs((bb[1] + bb[3]) / 2 - (h[1] + h[3]) / 2) < 2
check("a new version arms the button at once: it waits behind the bar's default place", S.state() == "button" and S.mode == "idle" and at_home() and sp.HOME_ANCHOR == "b")
check("... and the bar covers it (nothing red is visible)", g._sb["cur"] is not None and g._sb_hit(*[(S.btn_box[0] + S.btn_box[2]) / 2, (S.btn_box[1] + S.btn_box[3]) / 2]))
# a plain Shift/Ctrl+click elsewhere still works as before
box = g._sb["cur"]
bx, by = int((box[0] + box[2]) / 2), int((box[1] + box[3]) / 2)
check("the search bar is where the test thinks", g._sb_hit(bx, by))
# Shift + drag does not trigger anything
g._sb_drag_start(bx, by, False); g._sb_drag_move(bx + 200, by + 300); g._sb_drag_end(bx + 200, by + 300); pump(.5)
check("Shift + drag moves the bar and does not press anything", S.mode == "idle" and at_home())
# a cancelled Ctrl + drag does not either
box = g._sb["cur"]; bx, by = int((box[0] + box[2]) / 2), int((box[1] + box[3]) / 2)
g._sb_drag_start(bx, by, True); g._sb_drag_move(bx + 200, by + 100); g._sb_drag_end(cancel=True); pump(.4)
check("a cancelled Ctrl + drag does not press anything", S.mode == "idle" and at_home())
# Ctrl + drag through the real events
root.update(); c = g.canvas
box = g._sb["cur"]; bx, by = int((box[0] + box[2]) / 2), int((box[1] + box[3]) / 2)
c.event_generate("<ButtonPress-1>", x=bx, y=by, state=0x4)
for k in range(1, 8):
    c.event_generate("<B1-Motion>", x=bx - k * 60, y=by + k * 40, state=0x104); root.update()
anchor_before = app.get_search_anchor() if hasattr(app, "get_search_anchor") else None
c.event_generate("<ButtonRelease-1>", x=bx - 420, y=by + 280, state=0x104); pump(.6)
check("Ctrl + drag on the bar makes the red button appear", S.state() == "button" and bool(S.btn) and S.btn_box is not None, S.state())
check("the bar was moved too", g._sb["cur"] is not None)
# Ctrl + click on a tile is still a selection
g.redraw(); pump(.5)
x1, y1, x2, y2 = g._rects[1]
c.event_generate("<ButtonPress-1>", x=int((x1 + x2) / 2), y=int((y1 + y2) / 2) - int(c.canvasy(0)), state=0x4); c.event_generate("<ButtonRelease-1>", x=int((x1 + x2) / 2), y=int((y1 + y2) / 2), state=0x104); pump(.3)
check("Ctrl + click on a tool still selects it", len(g.selected) == 1, g.selected)
g.clear_selection(); pump(.2)
# a restart: the button is still there
S.mode = "idle"; c.delete("pkbtn"); S.btn = []; S.sync(); pump(.2)
check("the red button is saved", bool(S.btn))
# ---- press it
sp.HITS = 4; sp.HIT_S = 0.12; sp.SCENE_S = 0.5
def press_button():
    b = S.btn_box; g._on_click(types.SimpleNamespace(x=int((b[0] + b[2]) / 2), y=int((b[1] + b[3]) / 2), state=0, x_root=0, y_root=0))
bx0, by0, bx1, by1 = g._sb_target(S.home, opened=False)
check("the home spot is where the bar was when Toolbox opened", S.home == "b", S.home)
cur = g._sb["cur"]
check("the bar has moved away, so the button shows", abs((cur[0] + cur[2]) / 2 - (bx0 + bx1) / 2) > 20 or abs((cur[1] + cur[3]) / 2 - (by0 + by1) / 2) > 20, (cur, (bx0, by0, bx1, by1)))
g.host.set_search_anchor("tl") if hasattr(g.host, "set_search_anchor") else None
g.redraw(); pump(.5)
check("moving the bar again does not move the button", abs((S.btn_box[0] + S.btn_box[2]) / 2 - (bx0 + bx1) / 2) < 2 and abs((S.btn_box[1] + S.btn_box[3]) / 2 - (by0 + by1) / 2) < 2, (S.btn_box, (bx0, by0, bx1, by1)))
check("the red button sits where the bar was lifted from", S.btn_box is not None and abs((S.btn_box[0] + S.btn_box[2]) / 2 - (bx0 + bx1) / 2) < 2 and abs((S.btn_box[1] + S.btn_box[3]) / 2 - (by0 + by1) / 2) < 2, (S.btn_box, system.get_setting("secret_pickaxe_at")))
order = list(c.find_all())
check("it is under the search bar", order.index(c.find_withtag("pkbtn")[0]) < order.index(c.find_withtag("search")[0]))
press_button(); pump(.3)
check("the whole menu is locked", S.locked and str(g.search_entry.cget("state")) == "disabled" and root.grab_current() is S._grab_widget())
check("the pickaxe drops and the button goes", S.mode in ("falling", "resting") and not S.btn and len(S.pk) == 2)
check("it falls from above the menu", S.fall["y"] > -50)
check("it lands on the bottom edge and lies still", pump(5, lambda: S.mode == "resting"), S.mode)
H = g.canvas.winfo_height()
x0, y0, x1_, y1_ = S._resting_box()
check("it lies at the bottom", abs(S.fall["y"] - (H - 8)) < 1.5, (S.fall["y"], H))
# a click elsewhere does nothing special
ev = types.SimpleNamespace(x=5, y=5, state=0, x_root=5, y_root=5)
check("clicking elsewhere leaves it lying (and is swallowed)", S.click(ev) is True and S.mode == "resting")
ev = types.SimpleNamespace(x=int((x0 + x1_) / 2), y=int((y0 + y1_) / 2), state=0, x_root=0, y_root=0)
check("clicking it picks it up", S.click(ev) is True and S.mode == "armed")
pump(.2)
check("the pointer is replaced by the pickaxe", str(c.cget("cursor")) == "none")
# a right click does nothing now: the menu is locked
g._on_context(types.SimpleNamespace(x=5, y=5, x_root=5, y_root=5)); pump(.2)
check("a right click does not undo anything", S.mode == "armed" and str(c.cget("cursor")) == "none")
keys = []; app.root.bind("<Control-k>", lambda e: keys.append(1)); c.event_generate("<Control-k>"); pump(.1)
check("keys are swallowed while it is locked", not keys, keys)
# the time runs out: all undone
sp.LOCK_S = 0.3; S.deadline = time.monotonic() + 0.3
check("without a hit in time everything is undone", pump(3, lambda: S.mode == "idle"), S.mode)
check("... the pointer is normal, the button gone, the lock released", str(c.cget("cursor")) == "" and not S.btn and not c.find_withtag(sp.TAG) and not S.locked and root.grab_current() is None and str(g.search_entry.cget("state")) == "normal" and S.state() == "button" and S.quiet and not S.btn)
check("a timeout is not spent: the next launch has the button again, behind the bar", (lambda n: (n.state() == "button" and not n.quiet and n.btn_box is not None and abs((n.btn_box[0]+n.btn_box[2])/2 - (g._sb_target("b", opened=False)[0]+g._sb_target("b", opened=False)[2])/2) < 2))(sp.PickaxeSecret(g)))
c.delete("pkbtn")
sp.LOCK_S = 30.0
c.event_generate("<Control-k>"); pump(.1)
check("keys work again", keys)
system.set_setting(sp.KEY, "button"); S.quiet = False; S.sync(); pump(.2)
check("the button can come back (RESET)", bool(S.btn))
press_button(); pump(.2)
check("the pickaxe can be dropped again", pump(5, lambda: S.mode == "resting"))
x0, y0, x1_, y1_ = S._resting_box()
S.click(types.SimpleNamespace(x=int((x0 + x1_) / 2), y=int((y0 + y1_) / 2), state=0, x_root=0, y_root=0)); pump(.2)
# a normal tool is not touched while holding it
opened = []; app.open_entry = lambda e: opened.append(e)
j = [k for k, e in enumerate(g.tools) if e.get("id", e["name"]) != sp.TARGET][0]
tx1, ty1, tx2, ty2 = g._rects[j]
ev = types.SimpleNamespace(x=int((tx1 + tx2) / 2), y=int((ty1 + ty2) / 2 - c.canvasy(0)), state=0, x_root=0, y_root=0)
g._on_click(ev); pump(.2)
check("another tool does not open: the menu is locked", len(opened) == 0 and S.mode == "armed")
# ---- the Minecraft tile
m = [k for k, e in enumerate(g.tools) if e.get("id", e["name"]) == sp.TARGET][0]
mx1, my1, mx2, my2 = g._rects[m]
ev = types.SimpleNamespace(x=int((mx1 + mx2) / 2), y=int((my1 + my2) / 2 - c.canvasy(0)), state=0, x_root=0, y_root=0)
if not (0 <= ev.y <= H):
    g.canvas.yview_moveto(0); pump(.3)
    ev.y = int((my1 + my2) / 2 - c.canvasy(0))
g._on_click(ev); pump(.1)
check("the Minecraft tile breaks instead of opening", S.mode == "breaking" and len(opened) == 0, (S.mode, opened))
check("the search box is hidden while it happens", all(c.itemcget(i, "state") == "hidden" for i in c.find_withtag("search")))
check("cracks appear", pump(3, lambda: bool(c.find_withtag("pk_crack"))))
check("the menu falls apart", pump(5, lambda: S.mode == "cells"), S.mode)
check("the code scene shows", pump(8, lambda: S.mode == "scene") and len(S.rain) > 5, S.mode)
check("the code rain is a small number of items", len(c.find_withtag(sp.TAG)) < 140, len(c.find_withtag(sp.TAG)))
check("the name is written below the desk", any(c.type(i) == "text" and c.itemcget(i, "text") == "Predator" for i in c.find_withtag(sp.TAG)))
g._on_click(ev); g._drag_start(ev)
check("clicks are ignored during the scene", opened.__len__() == 0)
import subprocess
subprocess.run(["import", "-window", "root", "/tmp/scene.png"])
check("the thank-you sits under the name inside the window", any(c.type(i) == "text" and c.itemcget(i, "text") == sp.THANKS and c.bbox(i)[3] <= c.winfo_height() for i in c.find_withtag(sp.TAG)))
nonscene = [i for i in c.find_all() if sp.TAG not in c.gettags(i) and c.itemcget(i, "state") != "hidden"]
check("only the scene is drawn: the menu underneath is hidden", not nonscene, len(nonscene))
g.redraw(); pump(.3)
nonscene = [i for i in c.find_all() if sp.TAG not in c.gettags(i) and c.itemcget(i, "state") != "hidden"]
check("... also after the menu redraws itself", not nonscene, len(nonscene))
import statistics
dts = []
for _ in range(25):
    t = time.perf_counter(); S._step(); root.update(); dts.append(time.perf_counter() - t)
check("a scene frame is cheap", statistics.median(dts) < 0.02, statistics.median(dts))
pump(.2)
shot = c.winfo_rootx(), c.winfo_rooty()
check("the hanging sign drops after the scene", pump(4, lambda: S.mode == "sign"), S.mode)
check("the red button is spent for the future", system.get_setting(sp.KEY, "") == "off" and system.get_setting(sp.DONE_KEY, "") == "1" and not S.btn)
check("finishing the hacker scene earns the secret achievement", "pickaxe" in achievements.secrets_found(), achievements.secrets_found())
pump(2.2, lambda: S.sign.get("phase") == "swing")
check("the sign swings", S.sign.get("phase") == "swing")
pump(.3)
sb = S.sign["box"]
ev2 = types.SimpleNamespace(x=int((sb[0] + sb[2]) / 2), y=int((sb[1] + sb[3]) / 2), state=0, x_root=0, y_root=0)
g._on_click(types.SimpleNamespace(x=1200, y=800, state=0, x_root=0, y_root=0)); pump(.1)
check("a click beside the sign does not reset", S.mode == "sign")
g._on_click(ev2); pump(.5)
check("pressing the sign puts everything back", S.mode == "idle" and not c.find_withtag(sp.TAG) and not S.btn)
check("the search box is back", any(c.itemcget(i, "state") != "hidden" for i in c.find_withtag("search")))
check("the tools are drawn again", len(g._rects) > 5)
# ctrl drag again does nothing for the future
box = g._sb["cur"]; bx, by = int((box[0] + box[2]) / 2), int((box[1] + box[3]) / 2)
g._sb_drag_start(bx, by, True); g._sb_drag_move(bx + 10, by + 200); g._sb_drag_end(bx + 10, by + 200); pump(.5)
check("the button stays away afterwards", not S.btn and S.state() == "off")
# RESET in the admin prompt
def type_code(code):
    def go():
        dlg = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
        es = []
        def walk(w):
            for k in w.winfo_children():
                if isinstance(k, tk.Entry): es.append(k)
                walk(k)
        walk(dlg); es[0].insert(0, code); es[0].event_generate("<Return>")
    root.after(250, go)
type_code("RESET"); r = ks.ask_password(root, app.apply_theme); pump(.6)
check("RESET brings the red button back", r is False and S.state() == "button" and bool(S.btn))
# old clients saved "off" after a timeout too: without the done mark the button comes back; with it, it stays away
system.set_setting(sp.KEY, "off"); system.set_setting(sp.DONE_KEY, "")
n = sp.PickaxeSecret(g); c.delete("pkbtn")
check("an old 'off' without the done mark gives the button back", n.state() == "button")
system.set_setting(sp.KEY, "off"); system.set_setting(sp.DONE_KEY, "1")
n = sp.PickaxeSecret(g); c.delete("pkbtn")
check("an encounter that was seen stays spent", n.state() == "off" and not n.btn)
system.set_setting(sp.KEY, "button"); system.set_setting(sp.DONE_KEY, ""); S.sync()
# closing in the middle of the fall does not leave errors
pump(.2); press_button(); pump(.2)
root.destroy()
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
