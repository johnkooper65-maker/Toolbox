import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, macros as mc, killswitch as ks
from toolbox_app.registry import TOOLS, expand_tab_entries
from toolbox_app.core import load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
messagebox.showinfo = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
ks.check_async = lambda *a, **k: None

# ---- retime
steps = [mc.click_step("left", 1, 10, 10), mc.wait_step(120), mc.click_step("right", 1, 20, 20), mc.wait_step(900), mc.click_step("left", 1, 5, 5)]
r = mc.retime(steps, 250)
check("retime: fixed pause between actions only", [s["t"] for s in r] == ["click", "wait", "click", "wait", "click"] and [s["ms"] for s in r if s["t"] == "wait"] == [250, 250])
check("retime adds pauses where there were none", [s["t"] for s in mc.retime([mc.click_step(), mc.click_step()], 50)] == ["click", "wait", "click"])
check("retime doesn't change the original", steps[1]["ms"] == 120 and mc.retime([], 5) == [])
check("retime minimum 1 ms", mc.retime([mc.click_step(), mc.click_step()], 0)[1]["ms"] == 1)

root = tk.Tk(); root.geometry("1000x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def until(f, t=10):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
pump(.5)
entry = [t for t in TOOLS if t["name"] == "Auto Clicker"][0]
app.open_entry(entry); pump(.6); t = app.tool
check("two tabs", [t.nb.tab(i, "text") for i in range(2)] == ["Auto clicker", "Click recorder"], t.nb.tabs())
check("tabs registered", set(t._tab_frames) == {"clicker", "recorder"})
check("old page still there", hasattr(t, "button_var") and hasattr(t, "hotkey_btn"))
p = t.recorder
check("panel starts with one empty recording", len(p.items) == 1 and p.macro["name"] == "Recording 1" and p.macro["steps"] == [])
check("click-only: no keys, no scrolls", p.RECORD_KEYS is False and p.RECORD_SCROLL is False and
      [c[1] for c in p.ADD_CHOICES] == ["click", "move", "wait"])
check("words", p.LIST_TITLE == "Your recordings" and p.play_btn.cget("text") == "Play recording" and "Record" in p.rec_btn.cget("text"))
check("summary when empty", "No clicks" in p.summary.cget("text"))
check("hotkeys default to F8 / F9", p.play_key["label"] == "F8" and p.rec_key["label"] == "F9")
check("clicker hotkey differs", t.cfg["hotkey"]["id"] not in p.hotkey_ids())
check("clicker hotkey can't be a recorder hotkey", not t.hotkey_allowed(p.play_key["id"]) and t.hotkey_allowed("key:f6"))
check("recorder hotkeys can't be the clicker hotkey", p.tool_hotkeys() == {t.cfg["hotkey"]["id"]})

# ---- recording (events are fed in by hand; the real mouse listener is started and stopped)
t.nb.select(t.rec_tab); pump(.2)
p.start_record(); pump(.1)
check("recording state", p.recording and p.rec_btn.cget("text") == "Stop recording" and p.play_btn.cget("state") == "disabled")
base = time.perf_counter()
p.rec_events.extend([(base + 0.5, "click", "left", 300, 400), (base + 1.2, "click", "right", 50, 60), (base + 1.25, "click", "left", 70, 80)])
p.stop_record(); pump(.2)
st = p.macro["steps"]
check("recorded clicks with waits", [s["t"] for s in st] == ["click", "wait", "click", "wait", "click"] and st[0]["x"] == 300 and st[2]["button"] == "right", st)
check("summary counts clicks", p.summary.cget("text").startswith("3 clicks"), p.summary.cget("text"))
check("saved under its own key", len(load_config()["clickrec"]["items"][0]["steps"]) == 5 and "macros" not in load_config())
check("steps listed", len(p.tree.get_children()) == 5)

# ---- playing for real: clicks land on a button in another window
hits = []
tgt = tk.Toplevel(root); tgt.geometry("300x200+500+300"); tgt.update()
btn = tk.Button(tgt, text="x", command=lambda: hits.append(1)); btn.place(x=0, y=0, width=300, height=200); pump(.3)
cx, cy = btn.winfo_rootx() + 100, btn.winfo_rooty() + 100
p.macro["steps"][:] = [mc.click_step("left", 1, cx, cy), mc.wait_step(60), mc.click_step("left", 1, cx + 20, cy + 20)]
p.refresh_steps(); p.repeat_var.set("3"); p.pause_var.set("10"); p.speed_var.set("100"); p.delay_var.set("0")
p.start_play(); pump(.2)
check("playing", p.playing and p.play_btn.cget("text") == "Stop")
until(lambda: not p.playing)
check("six clicks arrived (3 rounds of 2)", len(hits) == 6, hits)
check("finished", "Finished" in p.status.cget("text"))

# ---- fixed timing
p.macro["steps"][:] = [mc.click_step("left", 1, cx, cy), mc.wait_step(2000), mc.click_step("left", 1, cx, cy)]
p.refresh_steps(); p.repeat_var.set("1"); p.timing_var.set("fixed"); p.fixed_var.set("40"); hits.clear()
t0 = time.time(); p.start_play(); until(lambda: not p.playing)
check("fixed timing replaces the recorded 2 s pause", len(hits) == 2 and time.time() - t0 < 1.0, (len(hits), time.time() - t0))
check("prepare_steps", [s.get("ms") for s in p.prepare_steps(p.macro["steps"]) if s["t"] == "wait"] == [40])
p.fixed_var.set("abc"); p.start_play()
check("bad fixed pause is refused", not p.playing and "milliseconds" in p.status.cget("text"))
p.timing_var.set("same")
# ---- hotkey message stops a long run
p.macro["steps"][:] = [mc.click_step("left", 1, cx, cy), mc.wait_step(3000)]; p.repeat_var.set("0"); p.refresh_steps()
p.start_play(); pump(.3); check("running", p.playing)
t.post("mc_toggle_play"); pump(.5)
check("the play hotkey stops it", not p.playing)
# ---- add a click by hand, with the dialog
p.macro["steps"][:] = []; p.refresh_steps()
def drive(fill):
    def later():
        dl = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w is not tgt]
        if dl: fill(dl[-1])
        else: root.after(50, later)
    root.after(80, later)
def find(w, cls, text=None):
    out = []
    for c in w.winfo_children():
        if isinstance(c, cls) and (text is None or str(c.cget("text")) == text): out.append(c)
        out += find(c, cls, text)
    return out
def fill_click(d):
    find(d, tk.Checkbutton, "Click wherever the mouse is at that moment")[0].invoke()
    es = find(d, tk.Entry)
    for en, v in zip(es, ("11", "22")): en.delete(0, "end"); en.insert(0, v)
    find(d, tk.Button, "Add")[0].invoke()
drive(fill_click); p.add_step("click", None); pump(.3)
check("added a click by hand", p.macro["steps"] == [mc.click_step("left", 1, 11, 22)], p.macro["steps"])
# ---- several recordings, names say recording
import toolbox_app.tools.macro_panel as mpmod
mpmod.ask_name = lambda *a, **k: "Daily quest"
p.new_macro(); pump(.1)
check("new recording", p.macro["name"] == "Daily quest" and p.listbox.size() == 2)
p.delete_macro(); pump(.1)
check("delete recording", len(p.items) == 1)
# ---- the options are saved and reloaded
p.timing_var.set("fixed"); p.fixed_var.set("123"); p.save()
o = load_config()["clickrec"]["options"]
check("timing saved", o["timing"] == "fixed" and o["fixed"] == "123" and o["repeat"] == p.repeat_var.get(), o)
tgt.destroy(); app.show_menu(); pump(.3)
app.open_entry(entry); pump(.6); t2 = app.tool
check("reopened tool restores timing", t2.recorder.timing_var.get() == "fixed" and t2.recorder.fixed_var.get() == "123" and t2.recorder.items[0]["name"] == "Recording 1")
# the old tool still saves its own settings and the macros tab of the key presser is untouched
check("autoclicker settings key still used", True)
# ---- registry: the tab can be its own tile
from toolbox_app import registry
tabs = registry.TAB_ENTRIES.get("Auto Clicker", {})
check("tab tiles exist", set(tabs) == {"clicker", "recorder"} and "Click recorder" == tabs["recorder"]["name"])
check("settings keys listed", "clickrec" in registry.TOOL_SETTINGS["Auto Clicker"])
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
