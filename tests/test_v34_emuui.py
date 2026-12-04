import os, sys, tempfile, time
from pathlib import Path
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["APPDATA"] = str(Path(home) / "AppData" / "Roaming")
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
messagebox.showinfo = lambda *a, **k: None; messagebox.showerror = lambda *a, **k: None
from toolbox_app import emu_engine as ee, emu_extras as xe, emu_extras_ui as xui
from toolbox_app.tools import emutool as et
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
H = Path(home)
lib_dir = Path(tempfile.mkdtemp())
et.EmuTool.library_factory = staticmethod(lambda: ee.Library(lib_dir))
xe.STATES_FOLDER = H / "backups"
opened = []
xui.open_folder = lambda p: opened.append(p)
root = tk.Tk(); root.geometry("1200x800+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
tool = et.EmuTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
exe = H / "emu" / "duckstation.exe"; exe.parent.mkdir(parents=True); exe.write_bytes(b"x")
tool.library.add_emulator("duckstation", "DuckStation (PS1)", exe=str(exe), args="-batch --", exts=[".cue"])
game_path = H / "games" / "Crash Bandicoot SLUS-00594.cue"; game_path.parent.mkdir(); game_path.write_bytes(b"x")
tool.library.add_game("duckstation", str(game_path))
tool.refresh_emulators(); tool.refresh_games(); pump(.3)
check("BIOS check button exists", tool.bios_btn.cget("text") == "BIOS check")
# ---- BIOS window
w = tool.open_bios_check(); pump(.3)
check("window lists the PlayStation line as missing", len(w.reports) == 1 and w.reports[0].status == "missing" and w.tree.item("0")["values"][1] == "MISSING", [r.status for r in w.reports])
check("detail explains and lists where it looked", "Looked in:" in w.detail.get("1.0", "end") and "bios" in w.detail.get("1.0", "end"))
check("open folder button enabled", str(w.folder_btn.cget("state")) == "normal")
bios = H / "Documents" / "DuckStation" / "bios"; bios.mkdir(parents=True)
(bios / "scph5501.bin").write_bytes(b"\0" * 512 * 1024)
w.refresh(); pump(.2)
check("after adding the BIOS it is found", w.reports[0].status == "ok" and w.tree.item("0")["values"][1] == "Found")
w.open_where(); check("the folder button opens a folder", opened and Path(opened[-1]).name == "bios", opened)
w.destroy()
# ---- save states
sd = H / "Documents" / "DuckStation" / "savestates"; sd.mkdir(parents=True)
(sd / "SLUS-00594_1.sav").write_bytes(b"A" * 100)
(sd / "SLUS-00594_2.sav").write_bytes(b"B" * 100)
game = tool.library.games[str(game_path)]
labels = []
import toolbox_app.tools.emutool as etm
orig = etm.popup
etm.popup = lambda m, x, y: labels.extend(m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) == "command")
tool._grid_menu(str(game_path), 10, 10); etm.popup = orig
check("game menu shows the states with a count", "Save states... (2)" in labels, labels)
sw = tool.open_states(game); pump(.3)
check("window lists both states", len(sw.found) == 2 and len(sw.states.get_children()) == 2)
sw.states.selection_set("0"); dest = sw.back_up(); pump(.2)
check("back up makes a copy", dest is not None and dest.is_file() and len(sw.saved) == 1 and len(sw.backups.get_children()) == 1, dest)
check("a message says so", "Backed up" in sw.msg.cget("text"))
# change the state, then restore
first = sw.found[0].path
orig_bytes = first.read_bytes(); first.write_bytes(b"CHANGED")
xui.StatesWindow.confirm = staticmethod(lambda parent, title, text: True)
sw.backups.selection_set("0")
check("restore works", sw.restore() is True and first.read_bytes() == orig_bytes)
check("the replaced one is kept", any(p.name.endswith(".replaced") for p in (H / "backups").rglob("*")))
asked = []
xui.StatesWindow.confirm = staticmethod(lambda parent, title, text: asked.append(text) or False)
sw.backups.selection_set("0"); first.write_bytes(b"AGAIN")
check("declining the question changes nothing", sw.restore() is False and first.read_bytes() == b"AGAIN" and asked)
n0 = len(sw.saved)
check("the replaced state shows up as a safety copy", n0 == 2 and any(b[1].endswith(".replaced") for b in sw.saved))
check("delete declined keeps the backup", sw.delete() is False and len(sw.saved) == n0)
xui.StatesWindow.confirm = staticmethod(lambda parent, title, text: True)
sw.backups.selection_set("0")
check("delete removes it", sw.delete() is True and len(sw.saved) == n0 - 1)
sw.states.selection_clear(); check("backing up with nothing picked says so", sw.back_up() is None and "Pick" in sw.msg.cget("text"))
sw.show_state() if sw._state() else None
sw.destroy()
# a game without states
other = H / "games" / "Nothing SLUS-00001.cue"; other.write_bytes(b"x"); tool.library.add_game("duckstation", str(other))
sw2 = tool.open_states(tool.library.games[str(other)]); pump(.2)
check("no states gives a note", sw2.found == [] and "No save states" in sw2.msg.cget("text"))
sw2.destroy()
# emulator menu has the BIOS check
labels.clear(); etm.popup = lambda m, x, y: labels.extend(m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) == "command")
class Ev: x = 5; y = 5; x_root = 10; y_root = 10
tool._emu_ids = ["duckstation"]; tool.emu_list.nearest = lambda y: 0
tool._emulator_menu(Ev()); etm.popup = orig
check("emulator menu has the BIOS check", "Check BIOS / key files..." in labels, labels)
tool.destroy(); pump(.2)
print("FAILS", fails) if fails else print("ALL OK")
