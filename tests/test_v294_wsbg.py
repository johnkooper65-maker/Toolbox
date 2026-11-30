import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import core, launcher, workspace as ws, menu
from PIL import Image
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
messagebox.showinfo = messagebox.showwarning = messagebox.showerror = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
pics = tempfile.mkdtemp()
def pic(name, color, size=(800, 500)):
    p = os.path.join(pics, name); Image.new("RGB", size, color).save(p); return p
red, green, blue = pic("r.png", (200, 30, 30)), pic("g.png", (30, 200, 30)), pic("b.png", (30, 30, 200))
gif = os.path.join(pics, "a.gif"); Image.new("RGB", (60, 40), (250, 250, 0)).save(gif, save_all=True, append_images=[Image.new("RGB", (60, 40), (0, 0, 0))], duration=100, loop=0)
root = tk.Tk(); root.geometry("1300x900+0+0")
def pump(t=.3):
    e = time.time() + t
    while time.time() < e: root.update(); time.sleep(.01)
app = launcher.Launcher(root); pump(.6)
# a menu background exists already in grid view
stored_menu = menu.store_background(red); app.custom["background"] = stored_menu; app._save_custom()
app.set_layout("workspace", animate=False); pump(.8)
v = app.workspace_view
check("first workspace starts with the menu's background", v.spaces[0].bg == stored_menu, v.spaces[0].bg)
check("wallpaper is drawn on the desktop", v.spaces[0].wall.winfo_ismapped() and v.spaces[0].wall_photo is not None)
# new workspace copies the one you are on, and is painted like the rest
sp2 = v.add_space("Gaming"); pump(.5)
check("new workspace copies the previous wallpaper", sp2.bg == stored_menu)
check("and shows it (not white)", sp2.wall.winfo_ismapped() and sp2.wall_photo is not None and v.current is sp2)
pal = app.pal
check("new desk painted with the theme colour", sp2.desk.cget("bg") == pal["surface"] and sp2.wall.cget("bg") == pal["surface"])
# wallpaper in the image really is that colour
from PIL import ImageTk
def sample(sp):
    from PIL import ImageOps
    img = ws._wall_source(sp.bg); return ImageOps.fit(img, (50, 30)).getpixel((5, 5))
check("the picture is the red one", sample(sp2)[0] > 150)
# different wallpaper for workspace 2
v.set_wallpaper(sp2, green); pump(.2)
check("each workspace can have its own wallpaper", sp2.bg != stored_menu and v.spaces[0].bg == stored_menu and sample(sp2)[1] > 150)
sp3 = v.add_space("Media editing"); pump(.4)
check("third copies the one you were on (green)", sp3.bg == sp2.bg)
v.set_wallpaper(sp3, gif); pump(.2)
check("GIF takes its first frame", sp3.bg and sp3.bg != sp2.bg and sample(sp3)[0] > 200)
v.set_wallpaper(v.spaces[0], blue); pump(.2)
first_bg = v.spaces[0].bg
check("the menu still uses that file, so it stays for now", os.path.exists(stored_menu))
check("shared files are kept while in use", os.path.exists(sp2.bg))
# resize repaints
root.geometry("1100x800+0+0"); pump(.7)
check("wallpaper follows the window size", v.current.wall_key[1] > 300 and v.current.wall_key[1:] == (v.current.desk.winfo_width(), v.current.desk.winfo_height()))
# a tool in workspace 2 survives going to grid and back
entry = app.entry_by_id("ASCII Art Generator")
v.switch_to("Gaming"); pump(.3)
win = v.open_entry(entry); pump(.6)
check("tool open in Gaming", len(sp2.wins) == 1)
names_before = [s.name for s in v.spaces]
bgs_before = [s.bg for s in v.spaces]
# --- the grid-view button (accident)
app.set_layout("grid", animate=False); pump(.6)
check("grid view uses the 1st workspace's wallpaper", app.custom.get("background") == first_bg)
check("the menu's old file is gone once nothing uses it", not os.path.exists(stored_menu))
check("menu background loads", app.background_image() is not None)
app.set_layout("workspace", animate=False); pump(.8)
v2 = app.workspace_view
check("same desktop object comes back", v2 is v and v.winfo_ismapped())
check("all workspaces still there", [s.name for s in v.spaces] == names_before and v.current is sp2)
check("every wallpaper kept", [s.bg for s in v.spaces] == bgs_before)
check("tool still open", len(sp2.wins) == 1 and sp2.wins[0].winfo_exists())
check("wallpaper painted again", sp2.wall.winfo_ismapped())
# menu background changes in grid view must not delete workspace wallpapers
app.set_layout("grid", animate=False); pump(.4)
app.remove_background(); pump(.2)
check("removing the menu background keeps workspace wallpaper files", all(os.path.exists(b) for b in bgs_before if b), bgs_before)
# saved + restored
v.save_now()
st = ws.load_state()
check("wallpapers are saved per workspace", [s["bg"] for s in st["spaces"]] == bgs_before and st["bg_init"] is True, st)
# remove / share
app.set_layout("workspace", animate=False); pump(.6)
v.remove_wallpaper(sp3); pump(.2)
check("remove wallpaper -> plain desktop", sp3.bg is None and not sp3.wall.winfo_ismapped())
v.share_wallpaper(sp2); pump(.2)
check("share to every workspace", all(s.bg == sp2.bg for s in v.spaces))
check("unused files cleaned", not os.path.exists(first_bg) and os.path.exists(sp2.bg))
# menus build
from toolbox_app import menu as M
shown = []
M.popup = lambda m, x, y: shown.append(m)
import toolbox_app.workspace as W
v.desktop_menu(10, 10); v._space_menu("Gaming", type("E", (), {"x_root": 5, "y_root": 5})())
check("menus offer the wallpaper entries", len(shown) == 2)
# delete a workspace frees its file
v.set_wallpaper(sp3, blue); pump(.1); b3 = sp3.bg
v.delete_space("Media editing", ask=False); pump(.2)
check("deleting a workspace removes its wallpaper file", not os.path.exists(b3) and os.path.exists(sp2.bg))
# defaults: legacy state w/o bg
check("legacy saved state still loads", ws.clean_state({"active": "A", "spaces": [{"name": "A", "windows": []}]})["spaces"][0]["bg"] is None)
check("bad bg value dropped", ws.clean_state({"spaces": [{"name": "A", "bg": 5}]})["spaces"][0]["bg"] is None)
print("FAILED:", fails) if fails else print("ALL OK")
root.destroy(); sys.exit(1 if fails else 0)
