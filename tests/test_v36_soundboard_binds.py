import os, sys, tempfile, time, wave, struct
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from toolbox_app import soundboard_engine as se, audio_engine as ae, launcher, killswitch as ks
from toolbox_app import soundboard_keys as sk
from toolbox_app.registry import TOOLS
from toolbox_app.core import load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None

# ================================================================ the pure part: combinations
tr = sk.ComboTracker(); got = []
tr.on_sound = got.append
tr.binds = {"a": {"id": sk.combo_id({"ctrl"}, "key:f5"), "label": "Ctrl+F5"}, "b": {"id": sk.combo_id(set(), "vk:65"), "label": "A"}}
check("combo id is stable whatever order the modifiers were pressed", sk.combo_id({"shift", "ctrl", "alt"}, "vk:1") == "ctrl+alt+shift|vk:1" and sk.combo_label({"alt", "ctrl"}, "F5") == "Ctrl+Alt+F5")
tr.press("key", "key:f5", "F5"); check("F5 alone does nothing", got == [])
tr.release("key", "key:f5")
tr.press("mod", "ctrl"); tr.press("key", "key:f5", "F5")
check("Ctrl+F5 plays sound a", got == ["a"])
tr.press("key", "key:f5", "F5"); check("a held key does not repeat", got == ["a"])
tr.release("key", "key:f5"); tr.press("key", "key:f5", "F5"); check("pressing again plays again", got == ["a", "a"])
tr.release("key", "key:f5"); tr.release("mod", "ctrl")
tr.press("key", "vk:65", "A"); check("a bare key works", got[-1] == "b")
tr.release("key", "vk:65"); tr.press("mod", "shift"); tr.press("key", "vk:65", "A")
check("Shift+A is not the bare A", got[-1] == "b" and len(got) == 3)
tr.reset()
cap = []
tr.begin_capture(lambda c, l: cap.append((c, l)))
tr.press("mod", "alt"); tr.press("key", "key:f9", "F9")
check("capture hands over the combination and does not play", cap == [("alt|key:f9", "Alt+F9")] and len(got) == 3 and tr.capture is None)
tr.reset(); cap.clear(); tr.begin_capture(lambda c, l: cap.append((c, l))); tr.press("key", "key:esc", "Esc")
check("Esc on its own cancels", cap == [(None, "")])
tr.reset(); cap.clear(); tr.begin_capture(lambda c, l: cap.append((c, l))); tr.press("mod", "ctrl"); tr.press("key", "key:esc", "Esc")
check("Ctrl+Esc can be a bind", cap == [("ctrl|key:esc", "Ctrl+Esc")])
check("saved binds are cleaned: unknown sounds, junk and duplicates dropped",
      sk.clean_binds({"a": {"id": "|vk:1", "label": "1"}, "gone": {"id": "|vk:2"}, "b": {"id": "|vk:1", "label": "dup"}, "c": "x", "d": {"id": "nobar"}}, {"a", "b", "c", "d"}) == {"a": {"id": "|vk:1", "label": "1"}})
check("clean_binds copes with junk", sk.clean_binds(None, {"a"}) == {} and sk.clean_binds([1], {"a"}) == {})

# ================================================================ the tool
from toolbox_app.tools import soundboard as sbt
class Handle:
    def __init__(self): self.written = []
    def write(self, b): self.written.append(b)
    def close(self): pass
class Fake:
    def __init__(self):
        self.spk = ae.Device(2, "Speakers", 2, 48000); self.mic = ae.Device(10, "Microphone", 1, 48000); self.handles = {}
    def outputs(self): return [self.spk]
    def inputs(self): return [self.mic]
    def default_output(self): return self.spk
    def refresh(self): pass
    def close(self): pass
    def open_playback(self, dev, frames): h = Handle(); self.handles[dev.name] = h; return h
    def open_capture(self, dev, cb, frames): return Handle()
fake = Fake()
work = Path(tempfile.mkdtemp())
sbt.SoundboardTool.backend_factory = staticmethod(lambda: fake)
sbt.SoundboardTool.problem_check = staticmethod(lambda: "")
sbt.SoundboardTool.library_factory = staticmethod(lambda: se.Library(work / "lib"))
def make_wav(name):
    p = work / (name + ".wav")
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
        w.writeframes(struct.pack("<h", 8000) * 4000)
    return p
(work / "lib").mkdir(exist_ok=True)
lib = se.Library(work / "lib")
ids = [lib.add_wav(make_wav(n), n, "test", 0.2)["id"] for n in ("Airhorn", "Boing", "Clap")]
lib.save()

root = tk.Tk(); root.geometry("1000x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
pump(.5)
e = [t for t in TOOLS if t.get("id", t["name"]) == "Soundboard"][0]
app.open_entry(e); pump(.9); t = app.tool
check("the tool is open and knows how to ask the launcher to keep it open", t.keep_open_request is not None and t.keys_mode == "off" and t.binds == {})
check("no keys listened to while nothing is bound", t.global_keys.listener is None)
played = []
t.play_sound = lambda sid: played.append(sid)
menu_items = {}
import toolbox_app.tools.soundboard as sbmod
def labels_for(sid):
    out = []
    class M:
        def add_command(self, label, command): out.append(label)
        def add_separator(self): pass
    sbmod.themed_menu = lambda *a, **k: M()
    sbmod.popup = lambda *a, **k: None
    t.open_menu(sid, 0, 0)
    return out
check("the menu offers 'Set a key...'", "Set a key..." in labels_for(ids[0]))
asked = []
messagebox.askyesno = lambda *a, **k: (asked.append(a), True)[1]
t.start_bind(ids[0]); pump(.2)
check("starting a bind listens to the keyboard and waits", t._capture_sid == ids[0] and t.keys_mode in ("global", "window") and t.tracker.capture is not None, t.keys_mode)
check("the status asks for a key", "Press the key" in t.status.cget("text"))
# a key arrives (as if from the keyboard listener thread)
import threading
def from_thread():
    t.tracker.press("mod", "ctrl"); t.tracker.press("key", "key:f5", "F5")
th = threading.Thread(target=from_thread); th.start(); th.join()
pump(.5, lambda: ids[0] in t.binds)
check("the bind is stored with its label", t.binds.get(ids[0]) == {"id": "ctrl|key:f5", "label": "Ctrl+F5"}, t.binds)
check("the tile shows its key", t.grid_canvas.keys.get(ids[0]) == "Ctrl+F5")
check("the bind is saved", pump(.7, lambda: load_config().get("soundboard", {}).get("binds", {}).get(ids[0], {}).get("label") == "Ctrl+F5"), load_config().get("soundboard"))
check("the keyboard stays on while a bind exists", t.keys_mode != "off" and t.tracker.binds is t.binds)
pump(.5)
check("the 'keep running?' popup came up once", len(asked) == 1 and "running" in asked[0][0].lower() + asked[0][1].lower(), asked)
check("answering yes made the Soundboard 'keep open' for good", app.is_keep_open(e) and t.keep_alive and app.kept.get("Soundboard") is t or app.is_keep_open(e), (app.is_keep_open(e), t.keep_alive))
# pressing the key plays the sound
tr_threads = []
def press_again():
    t.tracker.release("key", "key:f5"); t.tracker.press("key", "key:f5", "F5")
th = threading.Thread(target=press_again); th.start(); th.join()
check("the key plays the sound", pump(.6, lambda: played == [ids[0]]), played)
# hold: not repeating
th = threading.Thread(target=lambda: t.tracker.press("key", "key:f5", "F5")); th.start(); th.join(); pump(.3)
check("a held key does not play again", played == [ids[0]])
t.tracker.release("key", "key:f5"); t.tracker.release("mod", "ctrl")
# typing in the search box: a bare key does not fire
t.start_bind(ids[1]); pump(.1)
th = threading.Thread(target=lambda: t.tracker.press("key", "vk:66", "B")); th.start(); th.join()
pump(.5, lambda: ids[1] in t.binds)
check("a bare key can be bound", t.binds[ids[1]]["id"] == "|vk:66")
t.tracker.release("key", "vk:66")
check("the popup is not asked a second time", len(asked) == 1)
played.clear(); t.search.focus_force(); pump(.2)
th = threading.Thread(target=lambda: t.tracker.press("key", "vk:66", "B")); th.start(); th.join(); pump(.4)
check("a bare key is ignored while typing in the search box", played == [] and t.focus_get() is t.search, (played, t.focus_get()))
t.tracker.release("key", "vk:66"); t.grid_canvas.focus_force(); pump(.2)
th = threading.Thread(target=lambda: t.tracker.press("key", "vk:66", "B")); th.start(); th.join()
check("and plays when you are not typing", pump(.5, lambda: played == [ids[1]]), played)
t.tracker.release("key", "vk:66")
# taking a combination from another sound
t.start_bind(ids[2]); pump(.1)
th = threading.Thread(target=lambda: t.tracker.press("key", "vk:66", "B")); th.start(); th.join()
pump(.5, lambda: ids[2] in t.binds)
check("a combination belongs to one sound: the old one lost it", t.binds[ids[2]]["id"] == "|vk:66" and ids[1] not in t.binds and "before" in t.status.cget("text"), t.status.cget("text"))
t.tracker.release("key", "vk:66")
# cancel with Esc
t.start_bind(ids[1]); pump(.1)
th = threading.Thread(target=lambda: t.tracker.press("key", "key:esc", "Esc")); th.start(); th.join()
pump(.4, lambda: t._capture_sid is None)
check("Esc cancels without changing anything", t._capture_sid is None and ids[1] not in t.binds and "No key" in t.status.cget("text"))
t.tracker.release("key", "key:esc")
# timeout
t.start_bind(ids[1]); pump(.1); t._cancel_capture()
check("cancelling stops the waiting", t._capture_sid is None and t.tracker.capture is None)
# menu now offers change/remove
lab = labels_for(ids[0])
check("the menu offers change / remove once a key is set", any(x.startswith("Change key (Ctrl+F5)") for x in lab) and "Remove key" in lab, lab)
# remove
t.remove_bind(ids[0]); pump(.2)
check("removing a key", ids[0] not in t.binds and ids[0] not in t.grid_canvas.keys and "Key removed" in t.status.cget("text"))
# deleting a sound drops its bind
messagebox.askyesno = lambda *a, **k: True
t.delete_sound(ids[2]); pump(.2)
check("deleting a sound drops its key, and with the last key the keyboard listening stops", t.binds == {} and t.keys_mode == "off" and ids[2] not in t.binds, (t.binds, t.keys_mode))
# window fallback
t.global_keys.start = lambda: False
t.start_bind(ids[0]); pump(.2)
check("without pynput the keys work inside the Toolbox", t.keys_mode == "window", t.keys_mode)
t.tracker.reset()
t.event_generate("<Control_L>", when="now"); root.update()
t._tk_key(type("E", (), {"keysym": "Control_L"})(), True); t._tk_key(type("E", (), {"keysym": "F7"})(), True)
pump(.4, lambda: ids[0] in t.binds)
check("and a bind can be set there (F7 gives key:f7)", t.binds.get(ids[0], {}).get("id") == "ctrl|key:f7" and t.binds[ids[0]]["label"] == "Ctrl+F7", t.binds)
t._tk_key(type("E", (), {"keysym": "F7"})(), False); t._tk_key(type("E", (), {"keysym": "F7"})(), True); played.clear()
check("pressing it plays", pump(.5, lambda: played == [ids[0]]), played)
t._tk_key(type("E", (), {"keysym": "F7"})(), False); t._tk_key(type("E", (), {"keysym": "Control_L"})(), False)
t.stop_keys(); check("stopping removes the window bindings", t.keys_mode == "off")
# going back with 'keep open': the keys stay on; without it they stop
t.global_keys.start = sk.GlobalKeys(t.tracker).start
t.sync_keys()
check("keys are on", t.keys_mode != "off")
kept = t.keep_alive
t.go_back(); pump(.4)
check("leaving a kept tool leaves the keys on", kept and t.alive and t.keys_mode != "off")
# closing it for good stops them
app.drop_kept("Soundboard", ask=False) if hasattr(app, "drop_kept") else None
pump(.4)
check("closing the background tool stops the keyboard listener", t.keys_mode == "off" and t.global_keys.listener is None, (t.keys_mode, t.alive))
# not kept: shutdown stops the keys; and a saved bind is loaded again
t2 = None
app.set_keep_open(e, False) if app.is_keep_open(e) else None
app.open_entry(e); pump(.9); t2 = app.tool
check("a saved bind is loaded when the tool opens again", ids[0] in t2.binds and t2.keys_mode != "off", (t2.binds, t2.keys_mode))
asked.clear(); t2._bg_asked = False
t2.keep_alive = False
t2.go_back(); pump(.4)
check("leaving a tool that is not kept stops the keys", t2.keys_mode == "off" and t2.global_keys.listener is None)
print("FAILS:", fails)
try: root.destroy()
except Exception: pass
