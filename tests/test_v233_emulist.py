import os, sys, time, tempfile
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {extra}"))
    if not c: fails.append(n)
from toolbox_app import emu_engine as ee, launcher, core
from toolbox_app.core import save_config, load_config
from toolbox_app.tools import emutool as et
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
messagebox.showinfo = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: None
answers = []
asked = []
def ask(*a, **k):
    asked.append(a[0]); return answers.pop(0) if answers else True
messagebox.askyesno = ask
# --- display_title
dt = et.display_title
check("Track & Field keeps its name", dt("Track & Field") == "Track & Field")
check("Mega Track 2 keeps its name", dt("Mega Track 2") == "Mega Track 2")
check("(Track 01) dropped", dt("Game (Track 01)") == "Game", dt("Game (Track 01)"))
check("[Track 1] dropped", dt("Game [Track 1]") == "Game")
check("disc kept", dt("Final Fantasy VII (Disc 1)") == "Final Fantasy VII (Disc 1)")
check("extension dropped", dt("Game.cue") == "Game" and dt("Game.chd") == "Game")
check("a dot in a real title survives", dt("Dr. Mario") == "Dr. Mario", dt("Dr. Mario"))
check("v1.5 not an extension", dt("Cool Game v1.5") == "Cool Game v1.5")
check("empty falls back", dt("") == "")

tmp = Path(tempfile.mkdtemp()); ee.ART_FOLDER = tmp / "art"
lib_dir = tmp / "lib"; roms = tmp / "roms"; roms.mkdir()
lib = ee.Library(lib_dir)
lib.add_emulator("ps1", "DuckStation", exe=str(tmp / "d.exe"), exts=[".cue", ".bin"])
lib.add_emulator("snes", "Snes9x", exe=str(tmp / "s.exe"), exts=[".sfc"])
# a cue disc with 2 bins
(roms / "Disc Game.bin").write_bytes(b"b" * 20); (roms / "Disc Game2.bin").write_bytes(b"c" * 20)
(roms / "Disc Game.cue").write_text('FILE "Disc Game.bin" BINARY\nFILE "Disc Game2.bin" BINARY\n')
lib.add_game("ps1", str(roms / "Disc Game.cue"))
for n in ("Zelda", "Metroid", "Mario", "Kirby"):
    p = roms / (n + ".sfc"); p.write_bytes(b"x" * 10); lib.add_game("snes", str(p))
lib.save()
check("game_files lists cue + bins", sorted(Path(f).name for f in lib.game_files(roms / "Disc Game.cue")) == ["Disc Game.bin", "Disc Game.cue", "Disc Game2.bin"], lib.game_files(roms / "Disc Game.cue"))
# track siblings
for i in (1, 2):
    (roms / f"Tr (Track {i:02d}).bin").write_bytes(b"t")
(roms / "Tr.cue").write_text("")
check("game_files finds (Track NN) siblings", sorted(Path(f).name for f in lib.game_files(roms / "Tr (Track 01).bin")) == ["Tr (Track 01).bin", "Tr (Track 02).bin"], lib.game_files(roms / "Tr (Track 01).bin"))
lib.set_favorite(str(roms / "Mario.sfc"), True)
check("favorite persists to disk", ee.Library(lib_dir).is_favorite(str(roms / "Mario.sfc")))
check("favorite survives a deferred load", ee.Library(lib_dir, defer=True).is_favorite(str(roms / "Mario.sfc")))
check("favorites sort first", lib.games_for("snes")[0]["title"] == "Mario", [g["title"] for g in lib.games_for("snes")])
lib.set_favorite(str(roms / "Mario.sfc"), False)
check("un-favorite", not ee.Library(lib_dir).is_favorite(str(roms / "Mario.sfc")))

et.EmuTool.library_factory = staticmethod(lambda: ee.Library(lib_dir, defer=True))
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.4)
app.open_entry(next(e for e in app.all_tools() if e["name"] == "EmuTool")); pump(.8)
tool = app.tool; g = tool.grid_widget
tool.show_all_games(); pump(.4)
def listed(): return [x["title"] for s in g.sections for x in s["games"]]
def P(n): return str(roms / n)
check("5 games", len(listed()) == 5, listed())
# --- list layout
check("starts as grid", not g.listing and "List" in tool.layout_btn.cget("text"))
tool.toggle_layout(); pump(1.2)
check("list layout on", g.listing and "Grid" in tool.layout_btn.cget("text"))
check("saved", load_config().get("emutool", {}).get("layout") == "list")
g.relayout(); pump(.2)
ys = sorted(t["y"] for t in g.tiles.values()); xs = {t["x"] for t in g.tiles.values()}
check("rows: one column, stacked", len(xs) == 1 and len(ys) == len(set(ys)) and len(ys) >= 4, (xs, ys))
check("rows are wide", all(t["w"] > 400 for t in g.tiles.values()))
# row click zones
t = g.tiles[P("Zelda.sfc")]
def ev(path, dx, dy=None):
    t = g.tiles[path]; return int(t["x"] + dx), int(t["y"] + (t["h"] // 2 if dy is None else dy) - g.canvasy(0))
acts = []; tool._grid_action = lambda p, z: acts.append((p, z))
g.on_action = tool._grid_action
x, y = ev(P("Zelda.sfc"), t["bx"] - t["x"] + t["bw"] * 2 + 4)
g.event_generate("<ButtonPress-1>", x=x, y=y); pump(.05)
check("row delete button zone", acts and acts[-1] == (P("Zelda.sfc"), "delete"), acts)
x, y = ev(P("Zelda.sfc"), t["bx"] - t["x"] + t["bw"] + 4)
g.event_generate("<ButtonPress-1>", x=x, y=y); pump(.05)
check("row play zone", acts[-1] == (P("Zelda.sfc"), "launch"), acts)
x, y = ev(P("Zelda.sfc"), 20)
g.event_generate("<ButtonPress-1>", x=x, y=y); g.event_generate("<ButtonRelease-1>", x=x, y=y); pump(.05)   # a plain click opens on release (V30: drag-select)
check("row body zone", acts[-1] == (P("Zelda.sfc"), "tile"), acts)
# --- zoom
z0 = g.zoom; h0 = next(iter(g.tiles.values()))["h"]
g.event_generate("<Control-MouseWheel>", delta=120, x=50, y=50); pump(.2)
check("Ctrl+wheel up zooms in", g.zoom > z0, g.zoom)
check("rows got taller", next(iter(g.tiles.values()))["h"] > h0)
g.event_generate("<Control-Button-5>", x=50, y=50); g.event_generate("<Control-Button-5>", x=50, y=50); pump(.2)
check("Ctrl+button5 zooms out", g.zoom < z0 * 1.13, g.zoom)
for _ in range(40): g.event_generate("<Control-MouseWheel>", delta=-120, x=50, y=50)
pump(.2); check("zoom floor", g.zoom == g.ZOOM_MIN, g.zoom)
check("zoom saved", abs(load_config()["emutool"]["zoom"] - g.ZOOM_MIN) < 1e-6, load_config()["emutool"])
# back to grid
tool.toggle_layout(); pump(1.2); g.relayout(); pump(.2)
check("grid again", not g.listing and len({t["x"] for t in g.tiles.values()}) > 1)
g.set_zoom(1.0); pump(.1)
# --- favorites
menus = []
et.popup = lambda m, x, y: menus.append(m)
tool._grid_menu(P("Mario.sfc"), 5, 5)
labels = [menus[-1].entrycget(i, "label") for i in range(menus[-1].index("end") + 1) if menus[-1].type(i) == "command"]
check("single menu has favorites + both deletes", "Add to favorites" in labels and "Delete from Toolbox (keeps it on PC)" in labels and "Delete from PC" in labels, labels)
tool.set_favorites([P("Mario.sfc")], True); pump(.2)
check("favorite listed first in its section", [x["title"] for x in next(s for s in g.sections if "Snes" in s["label"])["games"]][0] == "Mario")
g.relayout(); pump(.1)
check("star drawn", any("★" == g.itemcget(i, "text") for i in g.find_withtag("tile") if g.type(i) == "text"))
tool._grid_menu(P("Mario.sfc"), 5, 5)
labels = [menus[-1].entrycget(i, "label") for i in range(menus[-1].index("end") + 1) if menus[-1].type(i) == "command"]
check("menu now says remove from favorites", "Remove from favorites" in labels, labels)
tool.toggle_favs_only(); pump(.3)
check("favorites-only filter", listed() == ["Mario"], listed())
check("favs-only saved", load_config()["emutool"].get("favs_only") is True)
tool.toggle_favs_only(); pump(.3)
check("filter off", len(listed()) == 5)
# --- multiselect
g.relayout(); pump(.2)
def center(path):
    t = g.tiles[path]; return int(t["x"] + t["w"] / 2), int(t["y"] + t["art"] / 2 - g.canvasy(0))
def ctrl_click(path):
    x, y = center(path); g.event_generate("<Control-Button-1>", x=x, y=y); pump(.05)
ctrl_click(P("Zelda.sfc")); ctrl_click(P("Kirby.sfc"))
check("Ctrl+click selects several", g.chosen == {P("Zelda.sfc"), P("Kirby.sfc")}, g.chosen)
ctrl_click(P("Zelda.sfc"))
check("Ctrl+click toggles off", g.chosen == {P("Kirby.sfc")})
g.focus_force(); root.update(); g.event_generate("<Control-a>"); pump(.1)
check("Ctrl+A selects all", len(g.chosen) == 5)
g.event_generate("<Escape>"); pump(.1)
check("Esc clears", not g.chosen)
ctrl_click(P("Zelda.sfc")); ctrl_click(P("Kirby.sfc"))
x, y = center(P("Kirby.sfc")); g.event_generate("<Button-3>", x=x, y=y, rootx=x, rooty=y); pump(.1)
labels = [menus[-1].entrycget(i, "label") for i in range(menus[-1].index("end") + 1) if menus[-1].type(i) == "command"]
check("multi menu", any("2 games selected" in l for l in labels) and "Delete from PC" in labels and "Delete from Toolbox (keeps them on PC)" in labels, labels)
# --- delete from toolbox keeps files
answers[:] = [True]
tool.delete_from_toolbox([P("Zelda.sfc"), P("Kirby.sfc")]); pump(.2)
check("two removed from library", "Zelda" not in listed() and "Kirby" not in listed() and len(listed()) == 3, listed())
check("files stay on PC", (roms / "Zelda.sfc").exists() and (roms / "Kirby.sfc").exists())
check("saved", len(ee.Library(lib_dir).games) == 3)
# --- delete from PC: double confirm
asked.clear(); answers[:] = [True, False]
r = tool.delete_from_pc([P("Metroid.sfc")]); pump(.1)
check("asked twice", len(asked) == 2, asked)
check("second No stops it", r == [] and (roms / "Metroid.sfc").exists() and "Metroid" in listed())
answers[:] = [False]; asked.clear()
tool.delete_from_pc([P("Metroid.sfc")])
check("first No stops it", len(asked) == 1 and (roms / "Metroid.sfc").exists())
answers[:] = [True, True]; asked.clear()
r = tool.delete_from_pc([P("Metroid.sfc")]); pump(.2)
check("Yes+Yes deletes the file and the entry", r == [P("Metroid.sfc")] and not (roms / "Metroid.sfc").exists() and "Metroid" not in listed(), (r, listed()))
answers[:] = [True, True]
r = tool.delete_from_pc([str(roms / "Disc Game.cue")]); pump(.2)
check("a disc deletes cue + every bin", not any((roms / n).exists() for n in ("Disc Game.cue", "Disc Game.bin", "Disc Game2.bin")), os.listdir(roms))
check("and leaves other games alone", (roms / "Mario.sfc").exists())
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
