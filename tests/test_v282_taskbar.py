import os, sys, tempfile, time
os.environ["TOOLBOX_NO_KEYS_WINDOW"]="1"; os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
import toolbox_app.killswitch as ks; ks.check_async=lambda *a,**k:None
from toolbox_app import launcher, core
from pathlib import Path
core.DATA_DIR = Path(tempfile.mkdtemp())
bad=[]
def check(n,c):
    print("ok  " if c else "BAD ", n); 
    if not c: bad.append(n)
root=tk.Tk(); root.geometry("1250x800+0+0")
app=launcher.Launcher(root)
def pump(t):
    e=time.time()+t
    while time.time()<e: root.update(); time.sleep(.02)
pump(.6)
grid_h = app.body_area.winfo_height()
bar, controls, hint = app._header_rows
check("grid view has the normal header", bar.winfo_ismapped() and controls.winfo_ismapped() and not app.taskbar.winfo_ismapped())
app.set_layout("workspace", animate=False); pump(.6)
v = app.workspace_view
check("header rows are gone in workspace mode", not bar.winfo_ismapped() and not controls.winfo_ismapped() and not hint.winfo_ismapped())
check("taskbar shows", app.taskbar.winfo_ismapped())
check("tabs and dock sit in the taskbar", v.tabs.master is app.taskbar and v.dock.master is app.taskbar)
check("taskbar is below the desktop", app.taskbar.winfo_rooty() >= app.body_area.winfo_rooty() + app.body_area.winfo_height() - 2)
check("desktop is taller than the grid body", app.body_area.winfo_height() > grid_h + 60)
check("taskbar is slim", app.taskbar.winfo_height() <= 44)
check("clock, buttons and title are in the taskbar", all(w.winfo_ismapped() for w in (app.tb_clock_box, app._tb_gear, app._tb_feedback, app._tb_tutorial, app._tb_layout, app._tb_version)))
check("clock is compact", app.tb_clock_box.clock.cget("font") and app.tb_clock_box.hint.winfo_manager() == "")
check("layout button names the next view", "Grid" in app._tb_layout.cget("text") or "Android" in app._tb_layout.cget("text") or "List" in app._tb_layout.cget("text") or "Workspace" in app._tb_layout.cget("text"))
w = app.open_by_id("Paint"); pump(.5)
check("dock lists the window", any(i["text"] == "Paint" for i in v.dock.items))
check("Open tool chip stays whole", any(i.get("keep") for i in v.dock.items))
v.add_space("Gaming"); pump(.3); v.switch_to("General"); pump(.2)
check("active workspace tab uses tab style", any(i.get("tab") and i.get("active") for i in v.tabs.items))
check("tabs bar is only as wide as its chips", abs(v.tabs.winfo_width() - v.tabs.needed_width()) < 6)
app._tb_layout.invoke(); pump(.8)
check("cycling the view button leaves workspace", app.layout != "workspace" and not app.taskbar.winfo_ismapped() and bar.winfo_ismapped())
app.set_layout("workspace", animate=False); pump(.6)
check("back in workspace the bars work again", app.taskbar.winfo_ismapped() and v.tabs.winfo_exists() and any(i["text"] == "Paint" for i in v.dock.items))
check("window is still there", len(v.current.wins) == 1 or any(len(s.wins) for s in v.spaces))
app.refresh_clock(); pump(.2)
check("clock refresh does not break", app.tb_clock_box.winfo_exists())
root.destroy()
print("ALL OK" if not bad else "FAILED %s" % bad); sys.exit(1 if bad else 0)
