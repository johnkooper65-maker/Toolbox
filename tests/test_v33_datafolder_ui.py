"""33.0: Settings > Your data > Data folder (the card, the dialogs, the copy, the restart offer, going back)."""
import os, sys, time, tempfile, json
T = tempfile.mkdtemp()
home = os.path.join(T, "home"); os.makedirs(home)
base = os.path.join(T, "usb"); os.makedirs(base)
os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; os.environ["TOOLBOX_PORTABLE_DIR"] = base
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, filedialog
from toolbox_app import launcher, killswitch as ks, portable as pt, core
from toolbox_app.core import save_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
shown = []
messagebox.showinfo = lambda *a, **k: shown.append(("info", a))
messagebox.showerror = lambda *a, **k: shown.append(("error", a))
messagebox.showwarning = lambda *a, **k: shown.append(("warning", a))
asked = []
ANSWER = {"yesno": True, "yesnocancel": True}
messagebox.askyesno = lambda *a, **k: (asked.append(("yesno", a)), ANSWER["yesno"])[1]
messagebox.askyesnocancel = lambda *a, **k: (asked.append(("yncancel", a)), ANSWER["yesnocancel"])[1]
PICK = {"dir": ""}
filedialog.askdirectory = lambda **k: PICK["dir"]
save_config({"keys_prompt_done": True, "settings": {"intro": False}, "theme_x": "dark"})
core.DATA_DIR.mkdir(parents=True, exist_ok=True)
(core.DATA_DIR / "mine.txt").write_text("regular")
root = tk.Tk(); root.geometry("1100x850+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def wait(cond, secs=8):
    end = time.time() + secs
    while time.time() < end and not cond(): root.update(); time.sleep(.02)
    return cond()
pump(.5)
app.open_settings(); pump(.4); win = app._settings; win.show_page("data"); pump(.3)
def settle():                                   # the copy ran on a worker thread: wait until the card has answered
    return wait(lambda: str(win.folder_btn.cget("state")) == "normal" and "Copying" not in win.folder_msg.cget("text"))
def find(w, cls, text=None):
    out = []
    for c in w.winfo_children():
        if isinstance(c, cls) and (text is None or str(c.cget("text")) == text): out.append(c)
        out += find(c, cls, text)
    return out
check("the card has its buttons", win.folder_btn.cget("text").startswith("Change folder") and win.folder_reset_btn.cget("text") == "Use the default folder again")
check("'use the default folder again' is off while nothing was picked", str(win.folder_reset_btn.cget("state")) == "disabled")
check("the message names the folder in use", str(core.DATA_DIR) in win.folder_msg.cget("text"), win.folder_msg.cget("text"))
check("no restart button yet", not win.folder_restart.winfo_ismapped())

# ---- a folder without Toolbox data: copy it (no big downloads here, so a plain yes/no is asked)
usb = Path(tempfile.mkdtemp()); PICK["dir"] = str(usb)
win.folder_btn.invoke()
check("copy finished and says so", wait(lambda: "Copied" in win.folder_msg.cget("text")), win.folder_msg.cget("text"))
root_dir = usb / "ToolboxData"
check("data copied into ToolboxData inside the picked folder", (root_dir / "data" / "mine.txt").read_text() == "regular" and (root_dir / "config.json").exists())
check("a plain yes/no was asked, naming the folder", asked and asked[-1][0] == "yesno" and str(root_dir) in asked[-1][1][1], asked[-1:] )
check("the old data is untouched", (core.DATA_DIR / "mine.txt").exists())
check("restart is offered", win.folder_restart.winfo_ismapped() and "Restart Toolbox" in win.folder_msg.cget("text"), win.folder_msg.cget("text"))
check("the choice is saved", pt.custom_root() == root_dir)
check("'use the default folder again' is on now", str(win.folder_reset_btn.cget("state")) == "normal")

# ---- the same folder again
shown.clear(); win.folder_btn.invoke(); pump(.3)
check("picking the same folder says so", shown and shown[-1][0] == "info" and "already" in shown[-1][1][1])
# ---- a folder inside the data folder
(root_dir / "data" / "inner").mkdir(exist_ok=True); PICK["dir"] = str(root_dir / "data" / "inner"); shown.clear(); win.folder_btn.invoke(); pump(.3)
check("a folder inside the current data is refused with a message", shown and shown[-1][0] == "warning" and "outside" in shown[-1][1][1], shown[-1:])
check("... and the choice did not change", pt.custom_root() == root_dir)
# ---- cancel at the question
other = Path(tempfile.mkdtemp()); PICK["dir"] = str(other); ANSWER["yesno"] = False
win.folder_btn.invoke(); pump(.4)
check("saying no changes nothing", pt.custom_root() == root_dir and not (other / "ToolboxData").exists() or not any((other / "ToolboxData").glob("*")), pt.custom_root())
ANSWER["yesno"] = True
# ---- reset to the default folder
(root_dir / "data" / "made_there.txt").write_text("new")
win.folder_reset_btn.invoke()
check("going back reports it", wait(lambda: "Copied back" in win.folder_msg.cget("text") or "Nothing had changed" in win.folder_msg.cget("text")), win.folder_msg.cget("text"))
check("what changed in the folder came back", (core.DATA_DIR / "made_there.txt").read_text() == "new")
check("the choice was forgotten", pt.custom_root() is None)
check("the reset button is off again", str(win.folder_reset_btn.cget("state")) == "disabled")

# ---- big downloads exist: the question has three answers; "No" leaves them out
(core.DATA_DIR / "rvc" / "python").mkdir(parents=True, exist_ok=True); (core.DATA_DIR / "rvc" / "python" / "python.exe").write_text("P" * 2000)
usb2 = Path(tempfile.mkdtemp()); PICK["dir"] = str(usb2); asked.clear(); ANSWER["yesnocancel"] = False
win.folder_btn.invoke()
check("with big downloads the three-way question is asked", wait(lambda: asked and "Copied" in win.folder_msg.cget("text")) and asked[-1][0] == "yncancel", asked[-1:])
r2 = usb2 / "ToolboxData" / "data"
check("'No' left the big downloads out", (r2 / "mine.txt").exists() and not (r2 / "rvc").exists())
win.folder_reset_btn.invoke(); wait(lambda: pt.custom_root() is None); settle()
# Cancel on the three-way question does nothing
usb3 = Path(tempfile.mkdtemp()); PICK["dir"] = str(usb3); ANSWER["yesnocancel"] = None
win.folder_btn.invoke(); pump(.4)
check("Cancel on the three-way question changes nothing", pt.custom_root() is None and not (usb3 / "ToolboxData").exists())
# "Yes" copies them
ANSWER["yesnocancel"] = True; win.folder_btn.invoke()
wait(lambda: pt.custom_root() is not None); settle()
r3 = usb3 / "ToolboxData" / "data"
check("'Yes' copied the big downloads too", (r3 / "rvc" / "python" / "python.exe").exists())
win.folder_reset_btn.invoke(); wait(lambda: pt.custom_root() is None); settle()

# ---- a folder that already holds Toolbox data: the three-way window
theirs = Path(tempfile.mkdtemp()) / "ToolboxData"; (theirs / "data").mkdir(parents=True); (theirs / "data" / "theirs.txt").write_text("T"); (theirs / "config.json").write_text("{}")
PICK["dir"] = str(theirs.parent)
def click_in_dialog(label):
    def go():
        tops = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "Data folder"] + \
               [w for w in win.dlg.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "Data folder"]
        assert tops, "the three-way window did not open"
        b = [x for x in find(tops[0], tk.Button) if str(x.cget("text")) == label][0]
        b.invoke()
    root.after(400, go)
click_in_dialog("Use what is in the folder")
win.folder_btn.invoke(); pump(.6)
check("'use' picks the folder as it is (nothing copied in)", pt.custom_root() == theirs and not (theirs / "data" / "mine.txt").exists())
check("... and says so", "used as it is" in win.folder_msg.cget("text"), win.folder_msg.cget("text"))
win.folder_reset_btn.invoke(); wait(lambda: pt.custom_root() is None); settle()
click_in_dialog("Add what the folder lacks")
win.folder_btn.invoke(); wait(lambda: pt.custom_root() == theirs); settle()
check("'add' copies in what is missing and keeps theirs", (theirs / "data" / "mine.txt").exists() and (theirs / "data" / "theirs.txt").read_text() == "T")
win.folder_reset_btn.invoke(); wait(lambda: pt.custom_root() is None); settle()
def cancel_dialog():
    def go():
        tops = [w for w in win.dlg.winfo_children() if isinstance(w, tk.Toplevel)] + [w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "Data folder"]
        find(tops[0], tk.Button, "Cancel")[0].invoke()
    root.after(400, go)
cancel_dialog(); win.folder_btn.invoke(); pump(.6)
check("Cancel in the three-way window changes nothing", pt.custom_root() is None)

# ---- portable mode on: the buttons are off and a message explains
pt.flag_path(base).write_text("{}")
win.show_folder_status(); pump(.2)
check("portable mode: the change button is off and the card says why", str(win.folder_btn.cget("state")) == "disabled" and "Portable mode is on" in win.folder_msg.cget("text"), win.folder_msg.cget("text"))
shown.clear(); win.change_data_folder()
check("portable mode: the dialog does not open, a note does", shown and shown[-1][0] == "info" and "Portable" in shown[-1][1][1])
pt.flag_path(base).unlink()
print("ALL OK" if not fails else "FAILS: %s" % fails)
sys.exit(1 if fails else 0)
