"""v23.1: the Soundboard and the Audio splitter open without freezing, even when the sound system is slow."""
import os, sys, tempfile, time, wave, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np, tkinter as tk
from tkinter import messagebox
from pathlib import Path
from toolbox_app import launcher, killswitch as ks, audio_engine as ae, soundboard_engine as se
from toolbox_app.core import save_config
from toolbox_app.tools import audiosplit, soundboard as sbt
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

SLOW = {"factory": 0.7, "list": 0.3, "open": 0.4, "refresh": 0.5}
class Handle:
    def __init__(s): s.closed = False; s.written = []
    def write(s, b): s.written.append(b)
    def close(s): s.closed = True
class Fake:
    instances = []
    def __init__(s):
        time.sleep(SLOW["factory"])                 # importing the sound library + starting PortAudio
        s.devs = [ae.Device(1, "Speakers", 2, 48000), ae.Device(2, "Headphones", 2, 48000), ae.Device(3, "CABLE Input", 2, 48000)]
        s.mic = ae.Device(10, "Mic", 1, 48000)
        s.closed = False; s.refreshed = 0; s.main_thread_calls = []; s.handles = []
        s.main = threading.main_thread(); Fake.instances.append(s)
    def _note(s, what):
        s.main_thread_calls.append((what, threading.current_thread() is s.main))
    def refresh(s): s._note("refresh"); time.sleep(SLOW["refresh"]); s.refreshed += 1
    def outputs(s): s._note("outputs"); time.sleep(SLOW["list"]); return list(s.devs)
    def inputs(s): s._note("inputs"); return [s.mic]
    def default_output(s): return s.devs[0]
    def loopback_of(s, d): return ae.Device(d.index + 10, d.name + " [Loopback]", 2, 48000, True)
    def open_playback(s, d, frames):
        s._note("open_playback"); time.sleep(SLOW["open"]); h = Handle(); s.handles.append(h); return h
    def open_capture(s, d, cb, frames): s._note("open_capture"); return Handle()
    def close(s): s.closed = True
audiosplit.AudioSplitTool.backend_factory = staticmethod(lambda: Fake())
audiosplit.AudioSplitTool.problem_check = staticmethod(lambda: (time.sleep(0.3), "")[1])
sbt.SoundboardTool.backend_factory = staticmethod(lambda: Fake())
sbt.SoundboardTool.problem_check = staticmethod(lambda: (time.sleep(0.3), "")[1])
folder = Path(home) / "lib"; folder.mkdir()
lib0 = se.Library(folder)
for i in range(6):
    wv = lib0.new_wav_path()
    with wave.open(str(wv), "wb") as f: f.setnchannels(2); f.setsampwidth(2); f.setframerate(48000); f.writeframes(np.full((4800, 2), 3000, np.int16).tobytes())
    lib0.add_wav(wv, f"Sound {i}", "t", .1); time.sleep(.003)
sbt.SoundboardTool.library_factory = staticmethod(lambda: se.Library(folder))

root = tk.Tk(); root.geometry("1000x850+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
def wait_for(cond, limit=6.0):
    end = time.time() + limit
    while time.time() < end and not cond(): root.update(); time.sleep(.01)
    return cond()
pump(.5)

def longest_stall(seconds, step=.005):
    """The longest time the window did not get a chance to run while we wait `seconds`."""
    worst, last, end = 0.0, time.perf_counter(), time.perf_counter() + seconds
    while time.perf_counter() < end:
        root.update(); now = time.perf_counter(); worst = max(worst, now - last); last = now; time.sleep(step)
    return worst

# ============================================================ Audio splitter
e = next(x for x in app.tool_entries() if x["name"] == "Audio splitter")
t0 = time.perf_counter(); app.open_entry(e); root.update(); opened_in = time.perf_counter() - t0
t = app.tool
check(f"audio splitter opens at once ({opened_in * 1000:.0f} ms, the sound system needs ~1.3 s)", opened_in < 0.25, opened_in)
check("it says what it is doing", "Looking" in t.status.cget("text"), t.status.cget("text"))
check("nothing can be pressed yet", str(t.go_btn.cget("state")) == "disabled" and str(t.src_box.cget("state")) == "disabled")
stall = longest_stall(1.6)
check(f"the window stays responsive while it loads (worst stall {stall * 1000:.0f} ms)", stall < 0.08, stall)
check("the devices arrive", wait_for(lambda: list(t.src_box.cget("values")) == ["Speakers", "Headphones", "CABLE Input"]))
fb = Fake.instances[-1]
check("controls come alive", str(t.go_btn.cget("state")) == "normal" and str(t.src_box.cget("state")) == "readonly" and str(t.refresh_btn.cget("state")) == "normal")
check("first output is the default, second another", t.src_var.get() == "Speakers" and t.dst_var.get() == "Headphones", (t.src_var.get(), t.dst_var.get()))
check("the sound system was only ever asked from the background thread", all(not main for what, main in fb.main_thread_calls if what in ("outputs", "refresh")), fb.main_thread_calls)
check("status invites to pick", "Pick the two outputs" in t.status.cget("text"))
t.refresh_devices()
check("refresh also leaves the window free", str(t.refresh_btn.cget("state")) == "disabled")
stall = longest_stall(.9)
check(f"no stall during refresh ({stall * 1000:.0f} ms)", stall < 0.08, stall)
wait_for(lambda: str(t.refresh_btn.cget("state")) == "normal")
check("refreshed once, list updated", fb.refreshed == 1 and "refreshed" in t.status.cget("text") and t.src_var.get() == "Speakers", (fb.refreshed, t.status.cget("text")))
t.start(); pump(.2)
check("start copying still works", t.router is not None and t.router.running)
t.stop(); pump(.1)
# closing the page while it is still loading closes the sound system again
app.show_menu(); pump(.2)
before = len(Fake.instances)
app.open_entry(e); pump(.15)
t = app.tool
app.show_menu(); t.destroy() if False else None
t.go_back() if False else None
t.shutdown(); t.alive = False
wait_for(lambda: len(Fake.instances) > before, 3); pump(1.5)
check("a sound system opened for a page that was closed meanwhile is closed again", Fake.instances[-1].closed, Fake.instances[-1].closed)
try: t.destroy()
except Exception: pass
app.show_menu(); pump(.3)

# not Windows / no library: explained, no controls
audiosplit.AudioSplitTool.problem_check = staticmethod(lambda: "The audio splitter only works on Windows.")
app.open_entry(e); root.update(); t = app.tool
wait_for(lambda: not t.go_btn.winfo_ismapped(), 3)
texts = []
def walk(w):
    for c in w.winfo_children():
        try: texts.append(str(c.cget("text")))
        except tk.TclError: pass
        walk(c)
walk(t)
check("problem is explained", any("only works on Windows" in x for x in texts))
check("no controls are shown", not t.go_btn.winfo_ismapped() and not t.src_box.winfo_ismapped())
app.show_menu(); pump(.2)
audiosplit.AudioSplitTool.problem_check = staticmethod(lambda: (time.sleep(0.3), "")[1])

# ============================================================ Soundboard
e = next(x for x in app.tool_entries() if x.get("id", x["name"]) == "Soundboard")
before = len(Fake.instances)
t0 = time.perf_counter(); app.open_entry(e); root.update(); opened_in = time.perf_counter() - t0
t = app.tool
check(f"soundboard opens at once ({opened_in * 1000:.0f} ms)", opened_in < 0.3, opened_in)
check("tiles are there immediately", len(t.grid_canvas.tiles) == 6 or (pump(.2) or len(t.grid_canvas.tiles) == 6), len(t.grid_canvas.tiles))
check("summary says it is getting ready", "ready" in t.out_summary.cget("text"), t.out_summary.cget("text"))
sid = t.lib.items[0]["id"]
t.play_sound(sid)                              # clicked before the output is ready
check("a click before it is ready is remembered, not lost", t._pending_play == sid and "moment" in t.status.cget("text"), t.status.cget("text"))
stall = longest_stall(2.2)
check(f"the window stays responsive while devices load and the output opens (worst {stall * 1000:.0f} ms)", stall < 0.08, stall)
check("devices arrive", wait_for(lambda: t.mixer is not None and t.mixer.running, 6))
fb = Fake.instances[-1]
check("open_playback ran off the UI thread", all(not main for what, main in fb.main_thread_calls if what in ("outputs", "open_playback")), fb.main_thread_calls)
pump(.5)
written = np.concatenate([np.frombuffer(b, np.int16) for b in fb.handles[0].written]) if fb.handles and fb.handles[0].written else np.zeros(0)
check("the remembered click played once the output was ready", (written != 0).sum() > 1000, (written != 0).sum())
check("pending cleared", t._pending_play is None)
check("summary names the output", "on Speakers" in t.out_summary.cget("text"), t.out_summary.cget("text"))
# changing the output again: only the newest start counts
t.out_var.set("Headphones"); t.apply_audio()
t.out_var.set("CABLE Input"); t.apply_audio()
check("busy while starting", t._starting)
wait_for(lambda: t.mixer is not None and t.mixer.running and t.mixer.out.name == "CABLE Input", 6)
check("the newest choice is the one running", t.mixer.out.name == "CABLE Input", t.mixer.out.name)
pump(1.0)
opened = [h for h in fb.handles]
check("the superseded mixers were closed again", sum(1 for h in opened if not h.closed) == 1, [h.closed for h in opened])
# a failure to open shows a message
fb.open_playback = lambda d, f: (_ for _ in ()).throw(OSError("in use"))
t.out_var.set("Headphones"); t.apply_audio(); wait_for(lambda: not t._starting, 3); pump(.2)
check("an output that cannot be opened is explained", t.mixer is None and "in use" in t.audio_msg.cget("text"), t.audio_msg.cget("text"))
# refresh
t.refresh_devices(); check("refresh button disabled while reading", str(t.refresh_btn.cget("state")) == "disabled")
stall = longest_stall(.9); wait_for(lambda: str(t.refresh_btn.cget("state")) == "normal", 4)
check(f"refresh does not stall either ({stall * 1000:.0f} ms)", stall < 0.08, stall)
# leaving while loading closes the system
app.show_menu(); pump(.2)
before = len(Fake.instances)
app.open_entry(e); pump(.1); t = app.tool
app.show_menu()
try: t.shutdown() if hasattr(t, "shutdown") else None
except Exception: pass
t.alive = False
wait_for(lambda: len(Fake.instances) > before, 3); pump(2.0)
check("a half-opened soundboard cleans up after itself", Fake.instances[-1].closed)
print("FAILS:", fails); sys.exit(1 if fails else 0)
