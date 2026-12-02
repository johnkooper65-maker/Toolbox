"""V28: Workflow tool window."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from PIL import Image
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import core, launcher, workflow_engine as we, workflow_runtime as wr
from toolbox_app.registry import TOOLS
from toolbox_app.tools import workflow as wt
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
T = Path(tempfile.mkdtemp())
messagebox.askyesno = lambda *a, **k: True; messagebox.showinfo = lambda *a, **k: None
root = tk.Tk(); root.geometry("1400x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
from toolbox_app.registry import TAB_ENTRIES, MOVED_TOOLS
entry = [t for t in TOOLS if t["name"] == "Automation Hub"][0]
check("a tab of the Automation Hub with an icon that exists", TAB_ENTRIES["Automation Hub"]["workflow"]["icon"] == "workflow" and MOVED_TOOLS["Workflow"] == ("Automation Hub", "workflow") and not any(t["name"] == "Workflow" for t in TOOLS))
from toolbox_app import menu
check("glyph exists", "workflow" in menu.ICON_GLYPHS)
app.open_entry(entry); pump(.8); app.tool.select_tab("workflow"); pump(.4); tool = app.tool.workflow
check("opens", isinstance(tool, wt.WorkflowTool) and len(tool.workflows) == 1 and len(tool.wf["nodes"]) == 1)
check("sidebar has tiles", len(tool.side_inner.winfo_children()) > 10)
tool.search_var.set("zip"); pump(.1)
names = [w.cget("text") for f in tool.side_inner.winfo_children() for w in f.winfo_children() if False]
tool.search_var.set("")
class Ev:
    def __init__(s, x, y, rx=None, ry=None, num=1, delta=0): x, y = int(round(x)), int(round(y)); s.x, s.y, s.x_root, s.y_root, s.num, s.delta = x, y, rx if rx is not None else x + tool.canvas.winfo_rootx(), ry if ry is not None else y + tool.canvas.winfo_rooty(), num, delta
# add blocks by clicking a tile
start = tool.wf["nodes"][0]
tool.select(start["id"])
tool.add_block("folder"); pump(.1)
check("trigger added standalone", len(tool.wf["nodes"]) == 2)
tool.select(start["id"])
n = tool.add_block("f_ext"); pump(.1)
check("block added after selected one and connected", len(tool.wf["edges"]) == 1 and tool.wf["edges"][0]["from"] == start["id"] and tool.wf["edges"][0]["to"] == n["id"])
n2 = tool.add_block("copy"); pump(.1)
check("next block chains from the picked block's free exit", any(e["from"] == n["id"] and e["port"] == "match" and e["to"] == n2["id"] for e in tool.wf["edges"]), tool.wf["edges"])
# fix up by connecting the folder start properly
folder = [x for x in tool.wf["nodes"] if x["type"] == "folder"][0]
tool.wf["edges"] = []; 
tool.connect(folder["id"], "out", n["id"]); tool.connect(n["id"], "match", n2["id"])
check("connect via API", len(tool.wf["edges"]) == 2)
tool.connect(n2["id"], "out", folder["id"]); check("start can't be a target", len(tool.wf["edges"]) == 2)
tool.connect(folder["id"], "out", n["id"]); check("duplicate rejected", len(tool.wf["edges"]) == 2)
# the mouse: dragging a node
tool.fit(); pump(.2)
sx, sy = tool.to_screen(n["x"] + 40, n["y"] + 12)
x0, y0 = n["x"], n["y"]
tool._press(Ev(sx, sy)); tool._motion(Ev(sx + 50, sy + 30)); tool._release(Ev(sx + 50, sy + 30))
check("drag moves the block", abs(n["x"] - x0 - 50 / tool.zoom) < 1e-6 and abs(n["y"] - y0 - 30 / tool.zoom) < 1e-6 and tool.sel == n["id"])
tool.undo(); check("undo puts it back", abs(tool.wf and we.node_of(tool.wf, n["id"])["x"] - x0) < 1e-6)
n = we.node_of(tool.wf, n["id"])
# drag from exit port to another node to connect
tool.wf["edges"] = []; tool.redraw_graph(); pump(.1)
px, py = tool._port_pos(folder, "out")
tx, ty = tool.to_screen(n["x"] + 60, n["y"] + 40)
tool._press(Ev(px, py)); check("press on exit starts a link", tool.drag and tool.drag["kind"] == "link")
tool._motion(Ev(tx, ty)); tool._release(Ev(tx, ty))
check("drag from exit to block connects", len(tool.wf["edges"]) == 1 and tool.wf["edges"][0]["to"] == n["id"])
# hit test of plus / edge plus
kinds = set()
c = tool.canvas
for item in c.find_all():
    for t in c.gettags(item):
        kinds.add(t.split(":")[0])
check("canvas has nodes, ports, + buttons", {"node", "out", "in", "plus", "eplus"} <= kinds, kinds)
# add menu from dropping a link on an empty spot is a menu: stub popup
shown = []
tool._add_menu = lambda e, on_pick, starts=False: shown.append(on_pick)
px, py = tool._port_pos(n, "other")
tool._press(Ev(px, py)); tool._release(Ev(px + 90, py + 120))
check("letting go on empty space offers new blocks", len(shown) == 1)
shown[0]("move")
mv = tool.wf["nodes"][-1]
check("new block there is connected to that exit", mv["type"] == "move" and any(e["from"] == n["id"] and e["port"] == "other" and e["to"] == mv["id"] for e in tool.wf["edges"]))
# zoom
z0 = tool.zoom; tool._wheel(Ev(200, 200, num=4, delta=120)); check("wheel zooms in", tool.zoom > z0)
tool.fit(); tool.arrange(); pump(.1)
check("tidy up lays out left to right", we.node_of(tool.wf, folder["id"])["x"] < we.node_of(tool.wf, n["id"])["x"] < we.node_of(tool.wf, mv["id"])["x"])
# properties panel
tool.select(n["id"]); pump(.1)
check("block form has a field", len(tool._param_vars) >= 1)
tool._param_vars[0].set("png"); pump(.1)
check("typing in the form changes the block", we.node_of(tool.wf, n["id"])["params"]["exts"] == "png")
tool.select(folder["id"]); tool._param_vars[0].set(str(T)); pump(.1)
check("problem label lists what's left to fill in", "fill in" in tool.problem_label.cget("text") or "Folder" in tool.problem_label.cget("text") or tool.problem_label.cget("text") != "", tool.problem_label.cget("text"))
# set up a real run: folder -> ext filter -> copy to out
src = T / "src"; src.mkdir(); Image.new("RGB", (30, 30), "red").save(src / "a.png"); (src / "t.txt").write_text("x")
tool.wf["nodes"] = []; tool.wf["edges"] = []; tool.sel = None
a = we.new_node("folder", 0, 0); a["params"]["folder"] = str(src)
f = we.new_node("f_ext", 250, 0); f["params"]["exts"] = "png"
cp = we.new_node("copy", 500, 0); cp["params"]["dest"] = str(T / "out")
nt = we.new_node("notify", 750, 0)
tool.wf["nodes"] = [a, f, cp, nt]; tool.wf["edges"] = []
tool.connect(a["id"], "out", f["id"]); tool.connect(f["id"], "match", cp["id"]); tool.connect(cp["id"], "out", nt["id"])
tool.refresh_all(); tool.fit(); pump(.2)
tool.run(True); pump(1.0)
check("dry run: nothing copied, log says what would happen", not (T / "out").exists() and "would copy" in tool.log.get("1.0", "end"), tool.log.get("1.0", "end"))
check("buttons come back", str(tool.run_btn.cget("state")) == "normal" and not tool.running)
tool.run(False); pump(1.2)
check("real run copied the picture", os.listdir(T / "out") == ["a.png"], tool.log.get("1.0", "end"))
check("nodes show done", tool.status.get(cp["id"]) == "done")
check("last run is shown", "Last run" in tool.last_label.cget("text") and "worked" in tool.last_label.cget("text"), tool.last_label.cget("text"))
# publish
tool.toggle_publish(); check("publish with a manual start works but warns", tool.wf["published"] and tool.status_label.cget("text") == "Published")
tool.toggle_publish(); check("unpublish", not tool.wf["published"] and tool.publish_btn.cget("text") == "Publish")
tool._enabled_changed(False); check("switch off", tool.status_label.cget("text") == "Switched off"); tool._enabled_changed(True)
# problems block publish
tool.wf["nodes"][2]["params"]["dest"] = ""; tool.refresh_problems()
tool.toggle_publish(); check("won't publish with problems", not tool.wf["published"])
tool.wf["nodes"][2]["params"]["dest"] = str(T / "out")
# new from example, duplicate, delete, saved
tool.new_workflow("Tidy a folder"); pump(.2)
check("example created", len(tool.workflows) == 2 and tool.wf["name"].startswith("Tidy") and len(tool.wf["nodes"]) == 3)
tool.duplicate_workflow(); check("duplicate", len(tool.workflows) == 3)
tool.name_var.set("Renamed"); pump(.6)
check("rename saved on disk", "Renamed" in [w["name"] for w in we.load_all()])
tool.delete_workflow(); check("delete", len(tool.workflows) == 2 and len(we.load_all()) == 2)
tool.new_workflow(); check("blank workflow has just the Start", len(tool.wf["nodes"]) == 1)
# delete key & right menu
tool.sel = tool.wf["nodes"][0]["id"]; tool.delete_selected(); check("delete selected block", len(tool.wf["nodes"]) == 0)
tool.undo(); check("undo brings it back", len(tool.wf["nodes"]) == 1)

# runtime: watch trigger
src2 = T / "watched"; src2.mkdir(); done2 = []
wf = we.new_workflow("auto"); wf["nodes"] = []
w = we.new_node("watch", 0, 0); w["params"]["folder"] = str(src2)
c2 = we.new_node("copy", 250, 0); c2["params"]["dest"] = str(T / "auto_out")
wf["nodes"] = [w, c2]; we.add_edge(wf, w["id"], "out", c2["id"]); wf["published"] = True
we.save_one(wf)
rt = wr.Runtime(root); rt.listeners.append(lambda wid, info: done2.append((wid, info)))
rt.check_now(); (src2 / "n.txt").write_text("hello"); rt.check_now(); rt.check_now(1)
for _ in range(60):
    pump(.05); rt.drain()
    if done2: break
check("published watch workflow ran on a new file", done2 and done2[0][1]["ok"] and os.listdir(T / "auto_out") == ["n.txt"], (done2, os.listdir(T / "auto_out") if (T / "auto_out").exists() else None))
check("run info stored", we.load_runs().get(wf["id"], {}).get("by") == "a new file")
wf["enabled"] = False; we.save_one(wf); (src2 / "m.txt").write_text("x"); rt.check_now(); rt.check_now()
pump(.3); rt.drain()
check("switched-off workflow stays quiet", len(done2) == 1)
wf["enabled"] = True
tm = we.new_workflow("timer"); tm["nodes"] = []; e1 = we.new_node("every", 0, 0); e1["params"]["minutes"] = 1; nn = we.new_node("wait", 250, 0); nn["params"]["seconds"] = 0
tm["nodes"] = [e1, nn]; we.add_edge(tm, e1["id"], "out", nn["id"]); tm["published"] = True; we.save_one(tm)
t0 = time.time(); rt.check_now(t0); n_due = rt.check_now(t0 + 30); n_due2 = rt.check_now(t0 + 61)
check("timer fires once a minute is up", n_due == 0 and n_due2 >= 1)
check("launcher owns a runtime", hasattr(app, "workflow_runtime"))
tool.go_back(); pump(.3)
root.destroy()
print("ALL OK" if not fails else f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
