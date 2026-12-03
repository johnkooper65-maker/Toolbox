"""v23: the Delete key does what the Delete/Remove button does - in the lists and tile grids of every tool that has
one (reminders, temp mail, MP3 player, EmuTool, soundboard, slideshow, macros, SFTP ...), and never inside a text box."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from toolbox_app import launcher, killswitch as ks, reminders as rm
from toolbox_app import emu_engine as ee
from toolbox_app import mp3_engine as me
from toolbox_app.core import save_config, bind_delete, focus_when_idle
from toolbox_app.tools import emutool as et, mp3player as mp, soundboard as sbt, tempmail as tm

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

ks.check_async = lambda *a, **k: None
asked = []
answer = {"yes": True}
messagebox.showinfo = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: None
def fake_askyesno(title, msg, **k):
    asked.append((title, msg)); return answer["yes"]
messagebox.askyesno = fake_askyesno
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)

def press_delete(widget):
    """Give the widget the keyboard focus and press the Delete key, like a person would."""
    widget.focus_force(); root.update()
    widget.event_generate("<KeyPress-Delete>"); root.update()

def entry(name): return next(e for e in app.all_tools() if e["name"] == name)

# ======================================================================= helper itself
box = tk.Listbox(root); box.pack(); hits = []
bind_delete(box, lambda: hits.append(1))
press_delete(box)
check("bind_delete: Delete runs the command", hits == [1])
ent = tk.Entry(root); ent.pack(); ent.insert(0, "hello"); ent.icursor(0)
bind_delete(box, lambda: hits.append(2))
press_delete(ent)
check("a text box is not affected: Delete still deletes a letter", ent.get() == "ello" and hits == [1])
box.destroy(); ent.destroy()

# ======================================================================= Reminders
asked.clear()
app.open_entry(entry("Reminders")); pump(.5)
t = app.tool
r = rm.make("Dentist", "", rm.parse_date("24-12-2099"), None)
rm.add(r)
t.refresh_list(); pump(.1)
check("reminder shows in the list", len(t.tree.get_children()) == 1)
t.tree.selection_set(t.tree.get_children()[0]); pump(.1)
press_delete(t.tree); pump(.1)
check("Reminders: Delete asks first, then removes the reminder", len(asked) == 1 and "Dentist" in asked[0][1] and not t.tree.get_children(), asked)
check("Reminders: it is gone from the saved list too", not [x for x in rm.load() if x["id"] == r["id"]])
# answer "no" keeps it
r2 = rm.make("Keep me", "", rm.parse_date("25-12-2099"), None)
rm.add(r2)
t.refresh_list(); t.tree.selection_set(t.tree.get_children()[0]); pump(.1)
answer["yes"] = False; press_delete(t.tree); answer["yes"] = True
check("Reminders: saying no keeps it", len(t.tree.get_children()) == 1)
# nothing selected: harmless
t.tree.selection_remove(*t.tree.selection()); press_delete(t.tree)
check("Reminders: Delete with nothing selected does nothing", len(t.tree.get_children()) == 1)
app.show_menu(); pump(.1)

# ======================================================================= Temp Mail (a fake mailbox client)
class FakeClient:
    address = "x@y.test"
    def __init__(self): self.deleted = []
    def delete_message(self, mid): self.deleted.append(mid)
tm.TempMailTool.start_session = lambda self: None            # no network in this test
app.open_entry(entry("Temp Mail")); pump(.4)
t = app.tool
t.client = FakeClient()
t.tree.insert("", "end", iid="m1", values=("Shop", "Your code", "10:00"))
t.known.add("m1")
t.tree.selection_set("m1"); pump(.1)
press_delete(t.tree); pump(.4)
check("Temp Mail: Delete removes the selected message", not t.tree.exists("m1"))
check("Temp Mail: and tells the mail server to delete it", t.client.deleted == ["m1"], t.client.deleted)
app.show_menu(); pump(.1)

# ======================================================================= MP3 player
lib_dir = Path(tempfile.mkdtemp())
mp.Mp3PlayerTool.problem_check = staticmethod(lambda: "")
mp.Mp3PlayerTool.library_factory = staticmethod(lambda: me.Library(lib_dir))
music = Path(tempfile.mkdtemp())
import subprocess
def song(name, f):
    p = music / name
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={f}:duration=1", "-c:a", "libmp3lame", str(p)], check=True)
    return p
for n, f in (("Alpha.mp3", 440), ("Beta.mp3", 550), ("Gamma.mp3", 660)):
    song(n, f)
app.open_entry(entry("MP3 Player")); pump(.5)
t = app.tool
t.library.add_folder(music); t.refresh_grid(); t.refresh_folders(); pump(.3)
g = t.grid_widget
check("MP3: three tiles", len(g.tiles) == 3)
paths = {tr["title"]: p for p, tr in t.library.tracks.items()}
def hover_over(grid, path):
    grid._set_hover(path)
# hovering a tile and pressing Delete removes THAT song (after asking)
asked.clear()
hover_over(g, paths["Beta"]); press_delete(g); pump(.2)
check("MP3: Delete on the hovered song asks, then removes it from the library",
      len(asked) == 1 and "Beta" in asked[0][1] and paths["Beta"] not in t.library.tracks and len(g.tiles) == 2, asked)
# clicking selects: the selected tile is what Delete acts on when the pointer is elsewhere
g._set_hover(None)
tile = g.tiles[paths["Gamma"]]
g.event_generate("<Button-1>", x=tile["x"] + 20, y=tile["y"] + 20 - int(g.canvasy(0)))
g.event_generate("<ButtonRelease-1>", x=tile["x"] + 20, y=tile["y"] + 20 - int(g.canvasy(0)))
pump(.2)
check("MP3: a clicked song is marked as selected", g.selected == paths["Gamma"])
g._set_hover(None)
press_delete(g); pump(.2)
check("MP3: Delete with the pointer elsewhere removes the selected song", paths["Gamma"] not in t.library.tracks, list(t.library.tracks))
# in an album a Delete only takes the song out of the album
mp.ask_name = lambda *a, **k: "Mix"
t.new_album(); pump(.2)
aid = t.view[1]
t.library.album_add(aid, [paths["Alpha"]]); t.refresh_grid(); pump(.1)
asked.clear()
hover_over(t.grid_widget, paths["Alpha"]); press_delete(t.grid_widget); pump(.2)
check("MP3: in an album, Delete removes the song from the album only (no question, library keeps it)",
      not asked and paths["Alpha"] in t.library.tracks and not t.grid_widget.tiles, (asked, list(t.grid_widget.tiles)))
# album list: Delete deletes the album (after asking)
t.album_list.selection_clear(0, "end"); t.album_list.selection_set(0); t._album_selected(); pump(.1)
asked.clear()
press_delete(t.album_list); pump(.2)
check("MP3: Delete in the album list deletes the album", len(asked) == 1 and "Mix" in asked[0][1] and not t.library.albums, asked)
# folder list
t.folder_list.selection_set(0); asked.clear()
press_delete(t.folder_list); pump(.2)
check("MP3: Delete in the folder list removes the folder", len(asked) == 1 and t.folder_list.size() == 0 and not t.library.tracks, asked)
app.show_menu(); pump(.1)

# ======================================================================= EmuTool
lib_dir2 = Path(tempfile.mkdtemp())
et.EmuTool.library_factory = staticmethod(lambda: ee.Library(lib_dir2))
et.EmuTool.fetch_art = staticmethod(lambda gid, console: None)
roms = Path(tempfile.mkdtemp()); exe = Path(tempfile.mkdtemp()) / "vba.exe"; exe.write_bytes(b"x")
(roms / "Pokemon.gba").write_bytes(b"x" * 100); (roms / "Zelda.gba").write_bytes(b"x" * 200); (roms / "Metroid.gba").write_bytes(b"x" * 300)
import tkinter.filedialog as fd
fd.askopenfilename = lambda **k: str(exe)
fd.askdirectory = lambda **k: str(roms)
et.EmuTool.chooser = staticmethod(lambda parent, apply_theme: "vba")
app.open_entry(entry("EmuTool")); pump(.5)
t = app.tool
t.add_emulator(); pump(.2); t.add_folder(); pump(.3)
g = t.grid_widget
check("EmuTool: three game tiles", len(g.tiles) == 3, len(g.tiles))
asked.clear()
hover_over(g, str(roms / "Zelda.gba")); press_delete(g); pump(.2)
check("EmuTool: Delete on a hovered game asks and removes it", len(asked) == 1 and "Zelda" in asked[0][1] and str(roms / "Zelda.gba") not in g.tiles, asked)
g._set_hover(None)
tile = g.tiles[str(roms / "Pokemon.gba")]
launched = []
import subprocess as _sp
_sp.Popen = lambda cmd, *a, **k: launched.append(cmd)
g.event_generate("<Button-3>", x=tile["x"] + 20, y=tile["y"] + 20 - int(g.canvasy(0)))   # right-click selects (the menu pops up modally in real life)
root.update()
check("EmuTool: a right-clicked game is the selected one", g.selected == str(roms / "Pokemon.gba"), g.selected)
for w in root.winfo_children():
    if isinstance(w, tk.Menu): w.unpost() if hasattr(w, "unpost") else None
asked.clear()
press_delete(g); pump(.2)
check("EmuTool: Delete with the pointer elsewhere removes the selected game", len(asked) == 1 and "Pokemon" in asked[0][1] and str(roms / "Pokemon.gba") not in g.tiles, asked)
t.folder_list.selection_set(0); asked.clear()
press_delete(t.folder_list); pump(.2)
check("EmuTool: Delete in the folder list removes the imported folder", t.folder_list.size() == 0 and not g.tiles)
t.emu_list.selection_clear(0, "end"); t.emu_list.selection_set(0); t._emulator_selected(); asked.clear()
press_delete(t.emu_list); pump(.2)
check("EmuTool: Delete in the emulator list removes the emulator (after asking)", len(asked) == 1 and t.emu_list.size() == 0 and not t.library.emulators, asked)
app.show_menu(); pump(.1)

# ======================================================================= Soundboard tile grid (stand-alone)
holder = tk.Frame(root); holder.pack(fill="both", expand=True)
killed = []
grid = sbt.TileGrid(holder, lambda s: None, lambda s: None, lambda s, x, y: None)
grid.pack(fill="both", expand=True); grid.on_delete = lambda sid: killed.append(sid)
grid.set_items([{"id": "a1", "name": "Airhorn", "fav": False}, {"id": "b2", "name": "Bruh", "fav": True}]); pump(.3)
grid._set_hover("b2"); press_delete(grid)
check("Soundboard: Delete acts on the hovered sound", killed == ["b2"], killed)
grid._set_hover(None)
tl = grid.tiles["a1"]
grid.event_generate("<Button-1>", x=tl["x"] + 20, y=tl["y"] + 40); pump(.1)
check("Soundboard: a clicked sound is the selected one", grid.selected == "a1")
press_delete(grid)
check("Soundboard: Delete with the pointer elsewhere acts on the selected sound", killed == ["b2", "a1"], killed)
grid._set_hover(None); grid.selected = None; press_delete(grid)
check("Soundboard: nothing hovered or selected -> nothing happens", killed == ["b2", "a1"])
holder.destroy()

# ======================================================================= Slideshow list, macros list, SFTP saved servers, GIF frame
app.open_entry(entry("Image tools")); pump(.5)
app.tool.select_tab("slideshow"); pump(.1)
t = app.tool.slideshow
t.files[:] = ["/a/one.png", "/a/two.png", "/a/three.png"]; t.refresh(); pump(.1)
t.listbox.selection_clear(0, "end"); t.listbox.selection_set(1)
press_delete(t.listbox); pump(.1)
check("Slideshow: Delete removes the selected picture", t.files == ["/a/one.png", "/a/three.png"], t.files)
app.show_menu(); pump(.1)

app.open_entry(entry("Auto Key Presser")); pump(.6)
t = app.tool
m = t.macros
t.nb.select(t.macro_tab); pump(.3)
import toolbox_app.tools.macro_panel as mpn
mpn.ask_name = lambda *a, **k: "Second"
m.new_macro(); pump(.2)
count = len(m.items)
m.listbox.selection_clear(0, "end"); m.listbox.selection_set(count - 1); m._picked(); asked.clear()
press_delete(m.listbox); pump(.2)
check("Macros: Delete in the macro list deletes the macro (after asking)", len(asked) == 1 and len(m.items) == count - 1, (asked, len(m.items), count))
app.show_menu(); pump(.1)

app.open_entry(entry("File servers")); pump(.5)
t = app.tool
t.sites = [{"name": "Home", "host": "h", "port": 22, "user": "u", "key": ""}, {"name": "Work", "host": "w", "port": 22, "user": "u", "key": ""}]
t.refresh_sites(); t.site_var.set("Work"); asked.clear()
press_delete(t.site_box); pump(.2)
check("SFTP: Delete on the saved-servers box removes that server (after asking)", len(asked) == 1 and [s["name"] for s in t.sites] == ["Home"], (asked, t.sites))
app.show_menu(); pump(.1)

# ======================================================================= tools that already had it still work
app.open_entry(entry("File Converter")); pump(.4)
t = app.tool
t.files[:] = ["/a/x.png", "/a/y.png"] if hasattr(t, "files") else []
if hasattr(t, "refresh"): 
    try: t.refresh()
    except Exception: pass
check("File Converter still has its Delete binding", bool(t.listbox.bind("<Delete>")))
app.show_menu(); pump(.1)

print("\nFAILED: %s" % fails if fails else "\nALL OK")
root.destroy()
sys.exit(1 if fails else 0)
