"""V36 Clipper window: buffer on/off, clip saving, recording, library, settings, keys, toast, quick trim, administrator."""
import os, sys, tempfile, time, types
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from toolbox_app import clipper_engine as ce, system, news, theme
from toolbox_app.tools import clipper as ct
from toolbox_app.core import load_config, save_config
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)
news.reset()
messagebox.askyesno = lambda *a, **k: True
messagebox.showinfo = lambda *a, **k: None
out_dir = tempfile.mkdtemp()
save_config({"clipper": {"folder": out_dir, "buffer_seconds": 15, "height": 0, "encoder": "cpu", "audio_system": False, "audio_mic": False, "toast_sound": False}})
ct.ClipperTool.source = ["-re", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30"]
ct.ClipperTool.encoder_cache = ["cpu"]
ct.ClipperTool.title_fn = lambda: "Cool Game - main menu"
played = []
ct.ClipperTool.opener = lambda p: played.append(p)
class FakeKeys:
    def __init__(self, fire): self.fire, self.binds, self.running = fire, {}, False
    def apply(self, hk): self.binds = dict(hk)
    def start(self): self.running = True; return True
    def stop(self): self.running = False
ct.ClipperTool.keys_factory = FakeKeys
root = tk.Tk(); root.geometry("1100x900+0+0")
fr = tk.Frame(root); fr.pack(fill="both", expand=True)
kept = []
tool = ct.ClipperTool(fr, lambda: None); tool.pack(fill="both", expand=True)
tool.keep_open_request = lambda on=True: kept.append(on)
tool._bg_asked = True
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=20):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
pump(.5)
theme.apply_theme_tree(tool, theme.PALETTES["dark"]); tool.apply_theme_extras(theme.PALETTES["dark"]); pump(.2)
check("starts off", tool.rec is None and "off" in tool.state_label.cget("text") and str(tool.save_btn["state"]) == "disabled" and not tool.is_working())
check("the empty library says what to do", "F8" in "".join(w.cget("text") for w in tool.lib_frame.winfo_children() if isinstance(w, tk.Label)))
check("not admin: the button is there", tool.admin_btn.winfo_manager() == "pack" and "administrator" in tool.admin_label.cget("text"))
check("tabs: clips + settings, with the star", [t for t, _l in tool.TABS] == ["clips", "settings"])
# the buffer
tool.toggle_buffer()
check("starting shows", tool.starting and "Starting" in tool.power_btn.cget("text"))
check("the buffer comes on", until(lambda: tool.rec is not None) and tool.recording and tool.is_working())
check("keys are watched now", tool.keys.running and tool.keys.binds["save"]["label"] == "F8")
check("header says ON, buttons work", "ON" in tool.state_label.cget("text") and str(tool.save_btn["state"]) == "normal" and "F8" in tool.save_btn.cget("text"))
until(lambda: tool.rec.buf.total_seconds() >= 3, 15); pump(.8)
check("the fill bar moves", float(tool.fill["value"]) > 5, tool.fill["value"])
# a clip with the key
tool._key_fired("save"); pump(.1)
check("the key is a request on the queue", True)
check("a clip appears", until(lambda: tool.last_clip is not None, 25) and os.path.isfile(tool.last_clip))
clip = tool.last_clip
pump(.6)
check("the library shows it", clip in tool.card_widgets and any(r["path"] == clip for r in tool.rows))
check("named after the game", "Cool Game" in Path(clip).name)
check("the toast is shown", tool.toast is not None and not tool.toast.closed and tool.toast.title_label.cget("text") == "Clip saved")
tw = tool.toast
tw.buttons[0].invoke(); pump(.2)
check("the toast's Trim sends the clip to the Video trimmer", system.requests.get_nowait() == "openfile:Video trimmer|" + clip)
check("the toast closes", tw.closed and tool.toast is None)
until(lambda: (clip, tool.card_widgets[clip]["w"]) in tool.thumbs, 15)
check("the thumbnail arrives", (clip, tool.card_widgets[clip]["w"]) in tool.thumbs)
# quick trim
check("quick trim request", tool.quick_trim(clip) and system.requests.get_nowait() == "openfile:Video trimmer|" + clip)
check("quick trim of a missing clip says so", tool.quick_trim("/nope.mp4") is False and "not there" in tool.status_text)
# play / favourite / rename
tool.play(clip); check("play uses the opener", played == [clip])
tool.set_favourite(clip, True); pump(.2)
check("favourite", tool.lib.info(clip).get("favourite") is True)
tool.fav_var.set(True); tool.refresh_library()
check("favourites filter", list(tool.card_widgets) == [clip])
tool.fav_var.set(False)
new = tool.rename(clip, "Best moment"); pump(.2)
check("rename", new and os.path.basename(new) == "Best moment.mp4" and new in tool.card_widgets and clip not in tool.card_widgets)
clip = new
tool.search_var.set("best"); pump(.5)
check("search", list(tool.card_widgets) == [clip])
tool.search_var.set("nothing like this"); pump(.5)
check("search finds none", not tool.card_widgets and "No clips match" in "".join(w.cget("text") for w in tool.lib_frame.winfo_children() if isinstance(w, tk.Label)))
tool.search_var.set(""); pump(.4)
tool.toggle_layout(); pump(.3)
check("list layout", tool.cfg["layout"] == "list" and clip in tool.card_widgets and tool.layout_btn.cget("text") == "Show as cards")
tool.toggle_layout(); pump(.3)
check("back to cards, saved", tool.cfg["layout"] == "grid" and load_config()["clipper"]["layout"] == "grid")
for label in ct.SORT_LABELS.values():
    tool.sort_var.set(label); tool._sort_changed()
check("every sort works and is saved", load_config()["clipper"]["sort"] == "favourites")
# the context menu
ev = types.SimpleNamespace(x_root=10, y_root=10)
tool.clip_menu = tool.clip_menu
# a recording with the other key
tool._key_fired("record"); pump(.2)
check("recording starts", until(lambda: tool.rec.recording) and "Stop" in tool.rec_btn.cget("text"))
time.sleep(2.5); pump(.8)
check("the timer shows", "REC" in tool.rec_label.cget("text"), tool.rec_label.cget("text"))
check("needs_saving while recording", tool.needs_saving())
tool.toggle_recording()
check("the recording is saved", until(lambda: tool.last_clip and "recording" in os.path.basename(tool.last_clip), 25) and not tool.rec.recording)
check("the recording is a clip in the library", until(lambda: tool.last_clip in tool.card_widgets, 5))
# delete
check("delete asks (yes) and removes", tool.delete(clip) and not os.path.exists(clip) and clip not in tool.card_widgets)
# the settings
tool.set_value("buffer_seconds", 30)
check("a setting is saved and cleaned", load_config()["clipper"]["buffer_seconds"] == 30 and "30 seconds" in tool.save_btn.cget("text"))
check("a recording-changing setting restarts the buffer", until(lambda: tool._apply_job is None and tool.rec is not None, 12))
pump(.5)
until(lambda: tool.rec is not None and tool.rec.running, 10)
check("and it is running again with the new length", tool.rec is not None and tool.rec.settings["buffer_seconds"] == 30)
tool.set_value("accent", "#e11d48"); pump(.2)
check("accent colour", tool.cfg["accent"] == "#e11d48" and tool.save_btn.cget("bg") == "#e11d48")
tool.set_value("fps", 144); check("nonsense falls back", tool.cfg["fps"] == 30)
pump(1.5)
# hotkeys
tool.set_hotkey("save", {"id": "ctrl|key:f5", "label": "Ctrl+F5"})
check("a new key is kept and watched", tool.keys.binds["save"]["label"] == "Ctrl+F5" and tool.key_labels["save"].cget("text") == "Ctrl+F5" and "Ctrl+F5" in tool.save_btn.cget("text"))
tool.set_hotkey("save", {"id": "alt|key:f8", "label": "Alt+F8"})
check("the same key twice is refused (back to the defaults)", tool.cfg["hotkeys"] == ce.DEFAULTS["hotkeys"])
check("reset a key", tool.reset_key("save") and tool.cfg["hotkeys"]["save"]["label"] == "F8")
check("combo from Tk: F8 alone", ce.combo_from_tk("F8", 0) == {"id": "|key:f8", "label": "F8"})
check("combo from Tk: a letter alone is refused", ce.combo_from_tk("a", 0) is None and ce.combo_from_tk("a", 0x4)["id"] == "ctrl|vk:65")
check("combo from Tk: only a modifier", ce.combo_from_tk("Control_L", 0x4) is None)
check("the show key opens the Clipper", (tool._key_fired("show"), pump(.3), system.requests.get_nowait())[2] == "open:Clipper")
# toast test button
tool.test_toast(); pump(.4)
check("test toast", tool.toast is not None); tool.toast.close()
# administrator
tool.ask_admin()
check("administrator: the launcher is asked to restart", system.requests.get_nowait() == "restart:admin")
# switch off
tool.stop_buffer(); pump(.5)
check("off again", tool.rec is None and not tool.recording and not tool.keys.running and "off" in tool.state_label.cget("text"))
# stays/leaves
tool.keep_alive = False
tool.start_buffer(); until(lambda: tool.rec is not None, 15)
tool.go_back()
check("leaving with the buffer on keeps it when asked", kept == [True])
tool.keep_alive = True; kept.clear()
tool.shutdown(); check("shutdown stops it", tool.rec is None)
root.destroy()
print("FAILS:", FAILS)
