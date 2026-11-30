"""V28: RPG Maker launcher tab + game list in the save editor."""
import os, sys, tempfile, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, filedialog
from PIL import Image
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import rpgm, rpgm_library as rl, launcher, registry
from toolbox_app.tools import rpgm_launcher_tab as lt, rpgm_editor as re_
messagebox.showinfo = lambda *a, **k: None
asked = []
messagebox.askyesno = lambda *a, **k: (asked.append(a), True)[1]
messagebox.showerror = lambda *a, **k: asked.append(("err",) + a)

# ---------------- engine
root_dir = Path(tempfile.mkdtemp())
def make_game(parent_name, sub=None, mv=True, saves=()):
    base = root_dir / parent_name
    gdir = base / sub if sub else base
    (gdir / "www" / "save").mkdir(parents=True, exist_ok=True)
    (gdir / "Game.exe").write_bytes(b"MZ")
    for n, (name, age) in enumerate(saves):
        f = gdir / "www" / "save" / name
        f.write_text(rpgm.encode_save({"party": {"@": "Game_Party", "_gold": 100 + n, "_steps": 1, "_items": {}, "_weapons": {}, "_armors": {}}}, "mv"))
        t = time.time() - age; os.utime(f, (t, t))
    return gdir / "Game.exe"
g1 = make_game("Dragon_Quest_Fan", saves=[("file1.rpgsave", 5000), ("file2.rpgsave", 100), ("config.rpgsave", 10), ("global.rpgsave", 5)])
g2 = make_game("Hero Quest", sub="Game", saves=[])
(g1.parent / "icon").mkdir(); Image.new("RGB", (64, 64), "purple").save(g1.parent / "icon" / "icon.png")
check("name comes from the folder", rl.title_from_folder(g1) == "Dragon Quest Fan" and rl.title_from_folder(g2) == "Hero Quest",
      (rl.title_from_folder(g1), rl.title_from_folder(g2)))
check("generic folders are skipped (windows/www/Game)", rl.title_from_folder(root_dir / "Cool" / "windows" / "Game.exe") == "Cool")
sv = rl.saves_of(g1)
check("saves are newest first, config/global are not saves", [s["name"] for s in sv] == ["file2.rpgsave", "file1.rpgsave"], sv)
check("latest save", rl.latest_save(g1)["name"] == "file2.rpgsave" and rl.latest_save(g2) is None)
mz = make_game("MZ Game", saves=[]); (mz.parent / "save").mkdir(); (mz.parent / "save" / "file3.rmmzsave").write_text("x")
check("MZ saves in <game>/save are found", [s["name"] for s in rl.saves_of(mz)] == ["file3.rmmzsave"])
found = rl.find_games(root_dir)
check("a folder of games is scanned", sorted(found) == sorted(map(str, (g1, g2, mz))), found)
check("the game's own icon is the default picture", rl.default_icon(g1) is not None and rl.default_icon(g2) is None)
lib = rl.Library(folder=Path(tempfile.mkdtemp()))
check("add game", lib.add_game(g1)["title"] == "Dragon Quest Fan" and str(g1) in lib.games)
try: lib.add_game(g1.parent / "icon" / "icon.png"); ok = False
except rl.RpgmError: ok = True
check("only an .exe can be added", ok)
lib.set_title(g1, "  My   Dragons "); check("rename", lib.games[str(g1)]["title"] == "My Dragons" and lib.games[str(g1)]["renamed"])
lib.add_game(g1); check("adding again keeps the new name", lib.games[str(g1)]["title"] == "My Dragons")
lib.reset_title(g1); check("reset name", lib.games[str(g1)]["title"] == "Dragon Quest Fan" and not lib.games[str(g1)].get("renamed"))
lib.set_title(g1, ""); check("empty name = back to the folder's", lib.games[str(g1)]["title"] == "Dragon Quest Fan")
lib.set_favorite(g1, True); check("favorite", lib.is_favorite(g1)); lib.set_favorite(g1, False); check("unfavorite", not lib.is_favorite(g1))
pic = root_dir / "p.png"; Image.new("RGB", (900, 700), "red").save(pic)
cov = lib.set_cover(g1, pic); check("cover kept as a small copy", cov.is_file() and max(Image.open(cov).size) <= 640 and lib.cover_file(g1) == cov and lib.picture_for(g1) == cov)
lib.clear_cover(g1); check("cover removed -> the game's own icon", lib.cover_file(g1) is None and lib.picture_for(g1) == rl.default_icon(g1))
check("add_folder", lib.add_folder(root_dir) == 3 and len(lib.games) == 3)
lib2 = rl.Library(folder=lib.folder); check("saved to disk", len(lib2.games) == 3 and lib2.games[str(g1)]["title"] == "Dragon Quest Fan")
lib.set_favorite(g2, True)
check("favorites first, then A-Z", [g["title"] for g in lib.listing()][0] == "Hero Quest")
check("search", [g["title"] for g in lib.listing(query="mz")] == ["MZ Game"] and [g["title"] for g in lib.listing(favs_only=True)] == ["Hero Quest"])
lib.remove_games([g2, mz]); check("remove keeps the game files", len(lib.games) == 1 and g2.exists())
bad = rl.launch.__wrapped__ if hasattr(rl.launch, "__wrapped__") else None
try: rl.launch(root_dir / "gone.exe"); ok = False
except rl.RpgmError as e: ok = "can't be found" in str(e)
check("launching a missing game is a friendly error", ok)

# ---------------- UI
root = tk.Tk(); root.geometry("1100x850+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
lt.RpgmLauncherTab.library_factory = staticmethod(lambda: rl.Library(folder=Path(tempfile.mkdtemp())))
started = []
class FakeProc:
    def poll(self): return 0
    def wait(self, *a, **k): return 0
lt.RpgmLauncherTab.launcher = staticmethod(lambda exe: (started.append(exe), FakeProc())[1])
app = launcher.Launcher(root); pump(.5)
entry = app.entry_by_id("RPG Maker save editor")
check("renamed to Game launcher", entry["name"] == "Game launcher" and entry["short"] == "Game launcher" and app.title_for(entry) == "Game launcher")
app.open_entry(entry); pump(.6); tool = app.tool
check("launcher is the first tab and is open by default", tool.TABS[0][0] == "launcher" and tool.tabs_nb.select() == str(tool.launcher_tab) and
      [tool.tabs_nb.tab(t, "text").strip() for t in tool.tabs_nb.tabs()] == ["Launcher", "RPG Maker saves", "Ren'Py saves", "Wolf RPG saves"])
lt_ = tool.launcher_tab
check("empty at the start", not lt_.library.games and "No games yet" in lt_.grid_widget.empty_text)
check("panel says so too", not tool.panel.buttons)
check("add a game", lt_.add_game(str(g1)) is not None and len(lt_.library.games) == 1); pump(.3)
check("tile shown", len(lt_.grid_widget.tiles) == 1 and lt_.grid_widget.sections[0]["games"][0]["title"] == "Dragon Quest Fan")
check("game appears in the save editor's list", list(tool.panel.buttons) == [str(g1)])
check("the list button has a picture beside it", len(tool.panel._pics) == 1)
check("add folder", lt_.add_folder(str(root_dir)) == 3 and len(lt_.library.games) == 3); pump(.3)
check("three games in the list", len(tool.panel.buttons) == 3)
# launch
check("launch", lt_.launch_game(lt_.library.games[str(g1)]) and started == [str(g1)])
# favorite, rename, cover
lt_.set_favorites([str(g2)], True); pump(.1)
check("favorite goes first", lt_.grid_widget.sections[0]["games"][0]["path"] == str(g2))
check("rename", lt_.rename_game(str(g1), "My Dragons") and lt_.library.games[str(g1)]["title"] == "My Dragons")
check("panel follows the new name", "My Dragons" in tool.panel.buttons[str(g1)].cget("text"))
check("rename with nothing typed does nothing", lt_.rename_game(str(g1), "  ") is False)
check("change picture", lt_.change_cover(str(g1), str(pic)) and lt_.library.cover_file(str(g1)) is not None)
lt_.reset_cover(str(g1)); check("reset picture", lt_.library.cover_file(str(g1)) is None)
lt_.search_var.set("hero"); pump(.1)
check("search", [g["title"] for g in lt_.grid_widget.sections[0]["games"]] == ["Hero Quest"]); lt_.clear_search()
lt_.toggle_favs_only(); pump(.1); check("favorites only", len(lt_.grid_widget.sections[0]["games"]) == 1); lt_.toggle_favs_only()
lt_.cycle_sort(); check("sort cycles", lt_.sort_mode == "played"); lt_.cycle_sort(); lt_.cycle_sort()
lt_.toggle_layout(); pump(.5); check("list layout", lt_.grid_widget.listing); lt_.toggle_layout(); pump(.5)
# right-click menu is built without errors and has the new entries
labels = []
import toolbox_app.menu as mm
class M:
    def __init__(self): self.items = []
    def add_command(self, label="", **k): self.items.append(label)
    def add_separator(self): pass
    def add_cascade(self, label="", **k): self.items.append(label)
lt.themed_menu = lambda *a, **k: (labels.append(M()), labels[-1])[1]
lt.popup = lambda m, x, y: None
lt_._grid_menu(str(g1), 10, 10)
check("menu has launch/favorite/rename/picture/open in save editor", all(any(w in i for i in labels[0].items) for w in
      ("Launch", "favorites", "Rename", "picture", "save editor", "Delete from Toolbox")), labels[0].items)
# ---- the save editor tab
tool.tabs_nb.select(tool.saves_tab); pump(.3)
check("no save open yet", tool.data is None)
btn = tool.panel.buttons[str(g1)]
btn.invoke(); pump(.5)
check("click a game: its newest save opens", tool.data is not None and tool.path.name == "file2.rpgsave" and tool.panel.expanded == str(g1), (tool.path,))
check("the list of saves is shown", len(tool.panel.save_buttons) == 2 and "latest" in list(tool.panel.save_buttons.values())[0].cget("text"))
check("party loaded from it", tool.gold_var.get() == "101", tool.gold_var.get())
check("the open save is highlighted", "bold" in str(tool.panel.save_buttons[str(g1.parent / "www" / "save" / "file2.rpgsave")].cget("font")))
list(tool.panel.save_buttons.values())[1].invoke(); pump(.4)
check("click another save: that one opens", tool.path.name == "file1.rpgsave" and tool.gold_var.get() == "100")
tool.gold_var.set("555"); tool.apply_party(); pump(.1)
check("unsaved changes are asked about before switching", tool.dirty)
asked.clear(); messagebox.askyesno = lambda *a, **k: (asked.append(a), False)[1]
list(tool.panel.save_buttons.values())[0].invoke(); pump(.2)
check("declined: nothing changed", tool.path.name == "file1.rpgsave" and tool.dirty and asked)
messagebox.askyesno = lambda *a, **k: (asked.append(a), True)[1]
tool.panel.buttons[str(g1)].invoke(); pump(.3)
check("click the game again: the list closes", tool.panel.expanded is None and not tool.panel.save_buttons)
# a game without saves
tool.panel.buttons[str(g2)].invoke(); pump(.3)
check("a game without saves says so", tool.panel.expanded == str(g2) and not tool.panel.save_buttons and tool.path.name == "file1.rpgsave")
# from the Launcher's right-click: "Open in the save editor"
tool.dirty = False
tool.tabs_nb.select(tool.launcher_tab); pump(.1)
check("open_game_saves jumps to the editor with the newest save", tool.open_game_saves(str(g1)) and tool.tabs_nb.select() == str(tool.saves_tab) and tool.path.name == "file2.rpgsave")
# remove a game: the list follows
lt_.remove_from_toolbox([str(g2)], confirm=False); pump(.2)
check("removed game leaves the list", str(g2) not in tool.panel.buttons)
# the right-click 'open this save' still works and shows the editor tab
tool.tabs_nb.select(tool.launcher_tab); pump(.1)
other = g1.parent / "www" / "save" / "file1.rpgsave"
tool.open_file(str(other)); pump(.2)
check("open_file shows the Save editor tab", tool.tabs_nb.select() == str(tool.saves_tab) and tool.path == other)
# tabs as separate tools
entries = registry.expand_tab_entries([entry]) if registry.expand_tab_entries else []
check("per-tab tiles exist for it", len(registry.expand_tab_entries([e for e in registry.TOOLS if e.get('id', e['name']) == 'RPG Maker save editor'])) in (1, 2, 4))
check("tool settings keys include the launcher", "rpgm_launcher" in registry.settings_keys(entry))
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
