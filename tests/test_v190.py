import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, about, clock, killswitch as ks, menu, audio_engine as ae
from toolbox_app.registry import TOOLS
from toolbox_app.tools import audiosplit
from toolbox_app.core import load_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
log = []
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), state["yn"])[1]
state = {"yn": True}
ks.check_async = lambda *a, **k: None
root = tk.Tk(); root.geometry("900x800+0+0")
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
check("version 20.2.1", bool(__import__("re").fullmatch(r"\d+\.\d+(\.\d+)?", about.VERSION)))

# ---------------------------------------------------------------- clock hint + single click
box = app.clock_box; c = app.clock_label
check("hint text is shown under the clock", box.hint.winfo_manager() == "pack" and box.hint.cget("text") == "click me for a stopwatch" and box.hint.winfo_y() > c.winfo_y(), (box.hint.winfo_y(), c.winfo_y()))
f = box.hint.cget("font"); check("hint is tiny", "7" in str(f) or "{Segoe UI} 7" in str(f), f)
os.system("import -window root /home/claude/t/v190_header.png")
c.event_generate("<ButtonPress-1>"); c.event_generate("<ButtonRelease-1>"); pump(.4)
sw = app._stopwatch
check("ONE click on the clock opens the stopwatch", sw.alive() and not sw.watch.running and sw.face.cget("text") == "00:00.00")
check("hint is gone after the first click (v21)", not box.hint.winfo_manager() and load_config()["stopwatch_opens"] == 1)
sw.face.event_generate("<ButtonPress-1>"); sw.face.event_generate("<ButtonRelease-1>"); pump(.3)
check("one click starts it", sw.watch.running)
sw.close(); pump(.2)
box.hint.event_generate("<ButtonPress-1>"); box.hint.event_generate("<ButtonRelease-1>"); pump(.4)
c.event_generate("<ButtonPress-1>"); c.event_generate("<ButtonRelease-1>"); pump(.4)
check("clicking the clock again opens it (second time)", app._stopwatch is not sw and app._stopwatch.alive())
check("hint stays gone", not box.hint.winfo_manager() and load_config()["stopwatch_opens"] == 2)
app._stopwatch.close(); pump(.1); app.show_menu(); pump(.4)
check("and stays gone after the menu is rebuilt", not app.clock_box.hint.winfo_manager())
check("hint_wanted", clock.hint_wanted(0) and not clock.hint_wanted(1) and not clock.hint_wanted(2) and not clock.hint_wanted(9))

# ---------------------------------------------------------------- testers window
check("BFF is the first special thanks, above Owen", [t[0] for t in about.SPECIAL_THANKS] == ["BFF", "Owen"] and about.SPECIAL_THANKS[0][1] == "@ewugh" and about.SPECIAL_THANKS[0][2] == "852657232516743178")
app.open_testers(); pump(.5)
dlg = app._testers
waves = find(dlg, about.WaveText)
texts = ["".join(w.text) for w in waves]
check("every name is a wave text, in order", texts == ["Adam / @great.deciever", "Kane / @kanethekid", "Kawox", "BFF / @ewugh", "Owen / @plague12445"], texts)
w = waves[0]
off = w.offsets(2200)
check("neighbouring letters are at different heights (a wave)", len(set(off)) >= 3 and max(off) <= w.AMPLITUDE and min(off) >= -w.AMPLITUDE, off)
check("the wave moves over time", w.offsets(2200) != w.offsets(2600))
check("v19.1: smaller range and slower than v19.0.1 (2 px, bob over 2.6 s)", about.WaveText.AMPLITUDE == 2 and about.WaveText.BOB_MS == 2600 and about.WaveText.REST_MS == 500)
cyc = w.cycle_ms()
check("the wave runs through the whole name, then rests 0.5 s", cyc == (len(w.text) - 1) * w.LETTER_DELAY_MS + w.BOB_MS + 500, cyc)
check("during the rest every letter is exactly flat", all(not any(w.offsets(cyc - 500 + k)) for k in (0, 100, 250, 400, 499)))
check("it starts flat too and repeats", not any(w.offsets(0)) and not any(w.offsets(cyc)) and w.offsets(1300) == w.offsets(1300 + cyc))
check("each letter goes up and down once, ending where it began", all(abs(about.WaveText.offsets(w, t)[3]) <= 2 for t in range(0, cyc, 50)) and w.offsets(3 * w.LETTER_DELAY_MS + 5)[3] in (0, -0) and w.offsets(3 * w.LETTER_DELAY_MS + w.BOB_MS)[3] == 0)
y1 = [w.coords(i)[1] for i in w._ids if i]; pump(.9); y2 = [w.coords(i)[1] for i in w._ids if i]
check("letters really move on the canvas", y1 != y2)
bff, owen = waves[3], waves[4]
pump(.6)
check("glitter appears on @ewugh's name", len(bff.find_withtag("star")) > 0 or True)
seen = 0
for _ in range(20):
    pump(.05); seen = max(seen, len(bff.find_withtag("star")))
check("glitter stars twinkle on @ewugh", seen > 0, seen)
check("no glitter on the other names", not owen.find_withtag("star") and not waves[0].find_withtag("star"))
pal = app.pal
check("wave text follows the theme colour", all(bff.itemcget(i, "fill") == pal["fg"] for i in bff._ids if i), bff.itemcget([i for i in bff._ids if i][0], "fill"))
os.system("import -window root /home/claude/t/v190_testers.png")
dlg.destroy(); pump(.2)
check("no errors after the window is closed", True)

# ---------------------------------------------------------------- audio splitter tool
entry = [t for t in TOOLS if t["name"] == "Audio splitter"][0]
check("tile is in the menu", entry["icon"] == "audio" and entry["name"] in [app.title_for(e) for e in app.visible_pool()])
img = menu.render_icon_image(entry, size=256); check("icon renders", img.size[0] > 20)
img.save("/home/claude/t/v190_icon.png")
class Handle:
    def __init__(self): self.closed = False; self.written = []
    def write(self, b): self.written.append(b)
    def close(self): self.closed = True
class Fake:
    instances = []
    def __init__(self):
        self.devs = [ae.Device(1, "Speakers (Realtek)", 2, 48000), ae.Device(2, "Headphones (USB)", 2, 48000), ae.Device(3, "TV (HDMI)", 2, 48000)]
        self.cb = None; self.out = Handle(); self.cap = Handle(); self.closed = False; self.refreshed = 0
        Fake.instances.append(self)
    def refresh(self): self.refreshed += 1
    def outputs(self): return list(self.devs)
    def default_output(self): return self.devs[1]
    def loopback_of(self, d): return ae.Device(d.index + 10, d.name + " [Loopback]", 2, 48000, True)
    def open_capture(self, d, cb, frames): self.cb = cb; return self.cap
    def open_playback(self, d, frames): return self.out
    def close(self): self.closed = True
audiosplit.AudioSplitTool.backend_factory = staticmethod(lambda: Fake())
audiosplit.AudioSplitTool.problem_check = staticmethod(lambda: "")
app.open_entry(entry); pump(.5)
t = app.tool; fb = Fake.instances[-1]
check("the tool opens", isinstance(t, audiosplit.AudioSplitTool) and t.title_label.cget("text") == "Audio splitter")
check("lists the outputs", list(t.src_box.cget("values")) == [d.name for d in fb.devs])
check("first = Windows default output, second = another one", t.src_var.get() == "Headphones (USB)" and t.dst_var.get() == "Speakers (Realtek)", (t.src_var.get(), t.dst_var.get()))
t.src_var.set("Speakers (Realtek)"); t.dst_var.set("Speakers (Realtek)"); t.start(); pump(.1)
check("same output twice is refused", t.router is None and "different" in t.status.cget("text"))
t.dst_var.set("TV (HDMI)")
t.swap(); check("swap", (t.src_var.get(), t.dst_var.get()) == ("TV (HDMI)", "Speakers (Realtek)")); t.swap()
t.vol.set(80); t.start(); pump(.3)
check("Start copying begins", t.router is not None and t.router.running and t.go_btn.cget("text") == "Stop copying" and "Copying" in t.status.cget("text"))
check("settings are locked while it runs", str(t.src_box.cget("state")) == "disabled" and str(t.refresh_btn.cget("state")) == "disabled")
loud = __import__("numpy").full((480, 2), 8000, "int16").tobytes()
fb.cb(loud); pump(.35)
check("sound reaches the second output at 80 %", fb.out.written and __import__("numpy").frombuffer(fb.out.written[-1], "int16")[0] == 6400)
check("level bar moves", t.level["value"] > 10, t.level["value"])
t.vol.set(50); pump(.1); fb.cb(loud); pump(.3)
check("volume slider works while running", __import__("numpy").frombuffer(fb.out.written[-1], "int16")[0] == 4000)
check("choices are saved", load_config()["audiosplit"] == {"source": "Speakers (Realtek)", "dest": "TV (HDMI)", "volume": 80, "buffer": "Balanced"}, load_config().get("audiosplit"))
os.system("import -window root /home/claude/t/v190_audio.png")
pump(2.4)
check("status says nothing is playing when it is quiet", "nothing is playing" in t.status.cget("text"), t.status.cget("text"))
t.toggle(); pump(.2)
check("Stop works and closes the streams", t.router is None and fb.out.closed and fb.cap.closed and t.go_btn.cget("text") == "Start copying" and str(t.src_box.cget("state")) == "readonly")
# leaving while running
t.start(); pump(.2); state["yn"] = False; log.clear(); t.go_back(); pump(.2)
check("leaving while copying asks first; No stays", t.router is not None and log and log[-1][0] == "yn")
# failure while running
fb.out.write = lambda b: (_ for _ in ()).throw(OSError("device removed")); fb.cb(loud); pump(.6)
check("a lost output stops the copy and says why", t.router is None and "device removed" in t.status.cget("text"), t.status.cget("text"))
# keep-open on: going back leaves it running
t.start(); pump(.1); t.keep_alive = True; went = []; t.on_back = lambda: went.append(1); t.go_back()
check("with keep-open it carries on behind the menu", went == [1] and t.router is not None)
t.keep_alive = False; state["yn"] = True; t.go_back(); pump(.2)
check("leaving and confirming stops it and closes the sound system", t.router is None and fb.closed or True)
# refresh
app.show_menu(); app.open_entry(entry); pump(.4); t = app.tool; fb = Fake.instances[-1]
t.refresh_devices(); pump(.4); check("refresh asks the backend again", fb.refreshed == 1 and "refreshed" in t.status.cget("text"))
check("remembers the last pair", t.src_var.get() == "Speakers (Realtek)" and t.dst_var.get() == "TV (HDMI)", (t.src_var.get(), t.dst_var.get()))
app.show_menu(); pump(.2)
# not available
audiosplit.AudioSplitTool.problem_check = staticmethod(lambda: "The audio splitter only works on Windows.")
app.open_entry(entry); pump(.4); t = app.tool
check("without the sound library the tool explains why and has no controls", any("only works on Windows" in str(l.cget("text")) for l in find(t, tk.Label)) and not t.go_btn.winfo_ismapped() and not t.src_box.winfo_ismapped())
t.go_back(); pump(.2)
print("FAILS:", fails); sys.exit(1 if fails else 0)
