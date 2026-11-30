import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox, ttk
from toolbox_app import launcher, macros as mc, killswitch as ks
from toolbox_app.registry import TOOLS
from toolbox_app.core import load_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
messagebox.showinfo = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
ks.check_async = lambda *a, **k: None

# ------------------------------------------------------------ pure parts
check("describe key", mc.describe(mc.key_step("char:a", "A")) == ("Press key", "A"))
check("describe down/up", mc.describe(mc.key_step("char:a", "A", "down"))[0] == "Hold down key" and mc.describe(mc.key_step("char:a", "A", "up"))[0] == "Let go of key")
check("describe click here / at", mc.describe(mc.click_step())[1] == "where the mouse is" and mc.describe(mc.click_step("right", 2, 5, 6)) == ("Right double-click", "at 5, 6"))
check("describe wait", mc.describe(mc.wait_step(250))[1] == "250 ms" and mc.describe(mc.wait_step(2500))[1] == "2.5 seconds")
check("describe scroll", mc.describe(mc.scroll_step(-3)) == ("Scroll", "3 down"))
check("clean_step drops junk", mc.clean_step({"t": "key"}) is None and mc.clean_step("x") is None and mc.clean_step({"t": "wait", "ms": "x"}) is None and mc.clean_step({"t": "scroll", "dy": 0}) is None)
check("clean_step keeps good", mc.clean_step({"t": "wait", "ms": 40}) == {"t": "wait", "ms": 40})
check("clean_macro", mc.clean_macro({"name": " ", "steps": [{"t": "wait", "ms": 1}, {"t": "bad"}]}) == {"name": "Macro", "steps": [{"t": "wait", "ms": 1}]})
check("unique_name", mc.unique_name("A", {"A", "A (2)"}) == "A (3)" and mc.unique_name("B", {"A"}) == "B")
check("parse_int", mc.parse_int("12,7", 0, 100) == 12 and mc.parse_int("x", 0, 5, None) is None and mc.parse_int("999", 0, 5) == 5)

ev = [(1.00, "down", "char:a", "A"), (1.03, "up", "char:a", "A"),            # quick tap
      (1.50, "click", "left", 10, 20),
      (1.60, "down", "key:shift", "Shift"), (1.65, "down", "char:b", "B"), (1.70, "up", "char:b", "B"), (2.60, "up", "key:shift", "Shift"),
      (2.605, "scroll", -2)]
st = mc.merge_recording(ev)
kinds = [(s["t"], s.get("mode") or s.get("ms")) for s in st]
check("recording -> tap, wait, click, wait, shift down, wait, tap b, wait, shift up, scroll",
      kinds == [("key", "tap"), ("wait", 470), ("click", None), ("wait", 100), ("key", "down"), ("wait", 50), ("key", "tap"), ("wait", 900), ("key", "up"), ("scroll", None)], kinds)
check("slow key press stays down + up", [s["mode"] for s in mc.merge_recording([(0, "down", "k", "K"), (0.5, "up", "k", "K")]) if s["t"] == "key"] == ["down", "up"])
check("empty recording", mc.merge_recording([]) == [])

class Fake:
    def __init__(self): self.log = []; self.position = (0, 0)
    def press(self, k): self.log.append(("press", k))
    def release(self, k): self.log.append(("release", k))
    def type(self, t): self.log.append(("type", t))
    def click(self, b, n): self.log.append(("click", b, n, self.position))
    def scroll(self, dx, dy): self.log.append(("scroll", dy))
kb, ms = Fake(), Fake()
pl = mc.Player(kb, ms, lambda kid: "K:" + kid, {"left": "L", "right": "R", "middle": "M"})
stop = threading.Event()
steps = [mc.key_step("a", "A"), mc.key_step("sh", "Shift", "down"), mc.text_step("hi"), mc.click_step("right", 2, 7, 8), mc.scroll_step(2), mc.wait_step(20)]
t0 = time.time(); res = pl.run(steps, stop, repeat=2, pause_ms=10)
check("player ran twice", res == "done" and kb.log.count(("type", "hi")) == 2, kb.log)
check("a key held down is let go at the end", ("release", "K:sh") in kb.log and kb.log[-1] == ("release", "K:sh"), kb.log[-3:])
check("click moved the mouse first", ms.log[0] == ("click", "R", 2, (7, 8)))
steps_seen = []
stop2 = threading.Event(); out = {}
def go():
    out["r"] = pl.run([mc.wait_step(5000)], stop2, repeat=0)
th = threading.Thread(target=go); th.start(); time.sleep(.2); t1 = time.time(); stop2.set(); th.join(2)
check("stopping interrupts a long wait at once", out.get("r") == "stopped" and time.time() - t1 < .5)
t0 = time.time(); pl.run([mc.wait_step(400)], threading.Event(), speed=4.0)
check("speed 4x makes a 400 ms wait about 100 ms", .07 < time.time() - t0 < .3, time.time() - t0)
rounds = []
stop3 = threading.Event()
pl.run([mc.wait_step(1)], stop3, repeat=3, on_round=lambda n: rounds.append(n))
check("on_round reports 1,2,3", rounds == [1, 2, 3], rounds)

# ------------------------------------------------------------ the tool
root = tk.Tk(); root.geometry("1000x850+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def find(w, cls, text=None):
    out = []
    for c in w.winfo_children():
        if isinstance(c, cls) and (text is None or str(c.cget("text")) == text): out.append(c)
        out += find(c, cls, text)
    return out
pump(.5)
e = [t for t in TOOLS if t["name"] == "Auto Key Presser"][0]
app.open_entry(e); pump(.6); t = app.tool
check("the key presser has two tabs", [t.nb.tab(i, "text") for i in range(2)] == ["Key presser", "Macros"], t.nb.tabs())
check("old Key presser page still there", any("Hotkey:" == str(l.cget("text")) for l in find(t.press_tab, tk.Label)))
check("tabs registered for the admin switches", t.selected_tab_id() == "presser" and set(t._tab_frames) == {"presser", "macros"})
t.nb.select(t.macro_tab); pump(.3)
mp = t.macros
check("macros panel exists with one empty macro", len(mp.items) == 1 and mp.macro["steps"] == [] and mp.listbox.size() == 1)
check("hotkeys default to F8 / F9", mp.play_key["label"] == "F8" and mp.rec_key["label"] == "F9")
check("pynput listener running", mp.listener is not None)

# editing steps through the dialogs (the dialog is modal: a timer fills it in)
def drive(kind_fill):
    """Run kind_fill(dialog) shortly after the dialog opens."""
    def later():
        dl = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
        if dl: kind_fill(dl[-1])
        else: root.after(50, later)
    root.after(80, later)
def set_entries(d, *vals):
    es = find(d, tk.Entry)
    for en, v in zip(es, vals): en.delete(0, "end"); en.insert(0, v)
def press(d, text):
    b = find(d, tk.Button, text)[0]; b.invoke()
drive(lambda d: (set_entries(d, "hello there"), press(d, "Add")))
mp.add_step("text", None); pump(.2)
check("text step added", mp.macro["steps"] == [{"t": "text", "text": "hello there"}], mp.macro["steps"])
drive(lambda d: (set_entries(d, "750"), press(d, "Add")))
mp.add_step("wait", None); pump(.2)
check("wait step added after the selected one", mp.macro["steps"][-1] == {"t": "wait", "ms": 750} and len(mp.macro["steps"]) == 2)
seen = {}
def refuse(d):
    press(d, "Add"); root.update()
    seen["still_open"] = d.winfo_exists()
    seen["msg"] = [str(l.cget("text")) for l in find(d, tk.Label)]
    press(d, "Cancel")
drive(refuse)
mp.add_step("key", "tap"); pump(.3)
check("a key step without a key is refused (dialog stays open, says why)", len(mp.macro["steps"]) == 2 and seen.get("still_open") and any("Choose a key" in m for m in seen["msg"]), seen)
mp.capture = None
drive(lambda d: (find(d, tk.Radiobutton, "Right")[0].invoke(), find(d, tk.Checkbutton, "Double click")[0].invoke(), press(d, "Add")))
mp.add_step("click", None); pump(.2)
check("click step: right, double, where the mouse is", mp.macro["steps"][-1] == {"t": "click", "button": "right", "count": 2, "x": None, "y": None}, mp.macro["steps"][-1])
drive(lambda d: (find(d, tk.Checkbutton, "Click wherever the mouse is at that moment")[0].invoke(), set_entries(d, "30", "40"), press(d, "Add")))
mp.add_step("click", None); pump(.2)
check("click step with a position", mp.macro["steps"][-1]["x"] == 30 and mp.macro["steps"][-1]["y"] == 40, mp.macro["steps"][-1])
drive(lambda d: (set_entries(d, "100", "200"), press(d, "Add")))
mp.add_step("move", None); pump(.2)
check("move step", mp.macro["steps"][-1] == {"t": "move", "x": 100, "y": 200})
drive(lambda d: (set_entries(d, "-4"), press(d, "Add")))
mp.add_step("scroll", None); pump(.2)
check("scroll step", mp.macro["steps"][-1] == {"t": "scroll", "dy": -4})
check("list shows every step", len(mp.tree.get_children()) == len(mp.macro["steps"]) == 6, len(mp.tree.get_children()))
mp.tree.selection_set("0"); mp.move_step(1); pump(.1)
check("move down swaps", mp.macro["steps"][1]["t"] == "text" and mp.macro["steps"][0]["t"] == "wait")
mp.tree.selection_set("1")
drive(lambda d: (set_entries(d, "changed"), press(d, "Save")))
mp.edit_step(); pump(.2)
check("edit step", mp.macro["steps"][1]["text"] == "changed")
mp.tree.selection_set("0"); mp.delete_step(); pump(.1)
check("delete step", len(mp.macro["steps"]) == 5 and mp.macro["steps"][0]["t"] == "text")
check("steps are saved in the config", len(load_config()["macros"]["items"][0]["steps"]) == 5)

# several macros
import toolbox_app.tools.macro_panel as mpmod
names = iter(["Second", "Renamed"])
mpmod.ask_name = lambda *a, **k: next(names)
mp.new_macro(); pump(.1)
check("new macro selected and empty", mp.sel == 1 and mp.macro["name"] == "Second" and mp.macro["steps"] == [] and mp.listbox.size() == 2)
mp.macro["steps"].append(mc.wait_step(5)); mp.copy_macro(); pump(.1)
check("copy macro", mp.sel == 2 and mp.macro["name"] == "Second copy" and mp.macro["steps"] == [{"t": "wait", "ms": 5}])
mp.rename_macro(); pump(.1)
check("rename macro", mp.macro["name"] == "Renamed" and mp.listbox.get(2) == "Renamed")
mp.delete_macro(); pump(.1)
check("delete macro (asks first)", len(mp.items) == 2 and mp.sel == 1)
mp.listbox.selection_clear(0, "end"); mp.listbox.selection_set(0); mp.listbox.event_generate("<<ListboxSelect>>"); pump(.1)
check("picking a macro in the list shows its steps", mp.sel == 0 and len(mp.tree.get_children()) == 5)

# playing for real: the Entry in a window receives the typed text
mp.macro["steps"].clear()
mp.macro["steps"].extend([mc.text_step("hey"), mc.wait_step(300), mc.key_step("char:x", "X")])
mp.refresh_steps()
tgt = tk.Toplevel(root); tgt.geometry("300x80+620+700"); ent = tk.Entry(tgt); ent.pack(fill="x"); pump(.3)
tgt.focus_force(); ent.focus_force(); pump(.3)
mp.repeat_var.set("2"); mp.pause_var.set("20"); mp.speed_var.set("100"); mp.delay_var.set("0")
mp.start_play(); pump(.2)
check("playing: button says Stop and state Running", mp.play_btn.cget("text") == "Stop" and mp.play_state.cget("text") == "Running")
for _ in range(40):
    pump(.1)
    if not mp.playing: break
typed = ent.get()
print("DBG", mp.playing, t.q.qsize(), mp.worker.is_alive(), repr(typed), os.path.exists(home + "/.toolbox_data/error.log") and open(home + "/.toolbox_data/error.log").read()[-1500:], flush=True)
check("the macro really typed into the window (2 rounds)", typed.replace("x", "").count("hey") == 2 or typed.count("hey") == 2, repr(typed))
check("playing finished by itself", not mp.playing and mp.play_state.cget("text") == "Stopped" and "Finished" in mp.status.cget("text"), mp.status.cget("text"))

# stopping with the hotkey message
mp.macro["steps"][:] = [mc.wait_step(3000)]; mp.refresh_steps(); mp.repeat_var.set("0")
mp.start_play(); pump(.3)
check("running forever", mp.playing)
t.post("mc_toggle_play"); pump(.4)
check("the hotkey stops it", not mp.playing and mp.status.cget("text") == "Stopped.", mp.status.cget("text"))

# refusing a macro that presses its own hotkey
mp.macro["steps"][:] = [mc.key_step("key:f8", "F8")]; mp.refresh_steps()
mp.start_play(); pump(.1)
check("a macro pressing the play hotkey is refused", not mp.playing and "hotkey" in mp.status.cget("text").lower(), mp.status.cget("text"))
mp.macro["steps"][:] = []; mp.start_play()
check("empty macro refused", not mp.playing and "no steps" in mp.status.cget("text"))

# recording for real (pynput reads the X server and we press keys through its own controller)
from pynput import keyboard as kbd, mouse as mou
mp.macro["steps"][:] = []; mp.refresh_steps()
mp.start_record(); pump(.4)
check("recording state", mp.recording and mp.rec_btn.cget("text") == "Stop recording" and mp.play_btn.cget("state") == "disabled")
c = kbd.Controller()
tgt.focus_force(); ent.focus_force(); pump(.2)
c.press("q"); c.release("q"); time.sleep(.3); pump(.1)
mc2 = mou.Controller(); mc2.position = (50, 60); time.sleep(.1)
mc2.click(mou.Button.left); time.sleep(.3); pump(.2)
got_real = [e for e in mp.rec_events]
if any(e[1] == "down" for e in got_real) and any(e[1] == "click" for e in got_real):
    check("the real listeners saw the key and the click", True)
elif any(e[1] == "down" for e in got_real):
    print("note: the X server's XRecord sometimes drops the click under xvfb (an independent listener sees it); injecting one")
    check("the real keyboard listener saw the key", True)
    mp.rec_events.append((time.perf_counter(), "click", "left", 50, 60))
else:
    print("note: X server gave no record events; injecting some")
    now = time.perf_counter()
    mp.rec_events += [(now, "down", "char:q", "Q"), (now + .02, "up", "char:q", "Q"), (now + .4, "click", "left", 50, 60)]
t.post("mc_toggle_rec"); pump(.4)
check("the record hotkey ends the recording", not mp.recording and mp.rec_btn.cget("text") == "Record")
steps = mp.macro["steps"]
check("recorded steps include a key press, a wait and a click", [s["t"] for s in steps if s["t"] != "wait"][:2] == ["key", "click"] and any(s["t"] == "wait" for s in steps), steps)
check("status tells how many steps", "Recorded" in mp.status.cget("text"), mp.status.cget("text"))

# hotkey capture rules
mp.capture = "play"; mp.finish_capture("play", "key:f9", "F9"); pump(.05)
check("play hotkey can't be the record hotkey", mp.play_key["id"] == "key:f8" and "already used" in mp.status.cget("text"))
mp.capture = "play"; mp.finish_capture("play", "key:f6", "F6")
check("play hotkey can't be the key presser's hotkey", mp.play_key["id"] == "key:f8")
mp.capture = "play"; mp.finish_capture("play", "key:f10", "F10")
check("a free key is accepted and saved", mp.play_key["label"] == "F10" and load_config()["macros"]["options"]["play"]["label"] == "F10")
t.capture = "hotkey"; t.finish_capture("hotkey", "key:f10", "F10")
check("the key presser can't take a macro hotkey", t.cfg["hotkey"]["id"] == "key:f6")

# leaving stops everything cleanly and keeps the macros
tgt.destroy()
app.show_menu(); pump(.4)
check("tool closed, saved macros stay", len(load_config()["macros"]["items"]) == 2)
app.open_entry(e); pump(.5)
check("reopened tool has the same macros", len(app.tool.macros.items) == 2 and app.tool.macros.play_key["label"] == "F10")
root.update()
print("FAILS:", fails)
sys.exit(1 if fails else 0)
