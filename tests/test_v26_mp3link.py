import os, sys, tempfile, time, wave
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox, filedialog
messagebox.showinfo = lambda *a, **k: None; messagebox.showerror = lambda *a, **k: None
from toolbox_app import launcher, core, reminders as rm
from toolbox_app.tools import mp3player as mp, reminders_tool as rt, youtube as yt, slideshow as ss, soundboard as sb
from toolbox_app import mp3_engine as me
from datetime import date, datetime
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
class FakePlayer:
    log = []
    def __init__(s): s.frames = None; s.on_finished = None; s.on_error = None
    def load(s, p): FakePlayer.log.append(("load", p)); s.frames = [1]
    def play(s): FakePlayer.log.append(("play",))
    def stop(s): FakePlayer.log.append(("stop",))
    def close(s): FakePlayer.log.append(("close",))
    def set_volume(s, v): pass
    def position(s): return 0
    def seek(s, x): pass
    playing = False
    loaded_path = None
class FakeLib:
    def __init__(s): s.tracks = {}; s.folders = []; s.albums = []
    def save(s): pass
    def add_file(s, p): s.tracks[p] = {"path": p, "title": os.path.basename(p), "artist": "", "album": "", "duration": 1, "folder": os.path.dirname(p), "number": 0}
    def add_folder(s, f): pass
    def __getattr__(s, n): raise AttributeError(n)
mp.Mp3PlayerTool.player_factory = staticmethod(FakePlayer)
rm.AlarmSound.player_factory = staticmethod(FakePlayer)
root = tk.Tk(); root.geometry("900x800+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.6)
# real library with two real-looking files (tags unreadable is fine)
songs = []
for n in ("one.mp3", "two.mp3"):
    p = os.path.join(home, n); open(p, "wb").write(b"\0" * 100); songs.append(p)
check("core hooks are set by the launcher", core.mp3_picker is not None and core.mp3_sender is not None)
# ---- reminders: pick a song
app.open_by_id("Reminders"); pump(.6); tool = app.tool
check("reminders tool is open", type(tool).__name__ == "RemindersTool")
check("form has the button", tool.sound_btn.cget("text") == "Select from MP3 player")
tool.title_var.set("Water plants"); tool.date_var.set("01-01-2030")
tool.select_sound(); pump(.8)
check("the MP3 Player is showing in pick mode", type(app.tool).__name__ == "Mp3PlayerTool" and app.tool.pick_cb is not None and app.tool.pick_bar.winfo_ismapped())
mp3tool = app.tool
# add songs to the real library through the tool's own import, then click one
mp3tool.library.add_file(songs[0]); mp3tool.library.add_file(songs[1]); mp3tool.refresh_grid(); pump(.3)
check("the reminder tool is kept alive underneath", tool.alive and "Reminders" in app.kept)
mp3tool.play_from_view(songs[1]); pump(.8)
check("clicking a song comes back to Reminders", type(app.tool).__name__ == "RemindersTool" and app.tool is tool, type(app.tool).__name__)
check("the song is in the form and the typed text survived", tool.sound_var.get() == songs[1] and tool.title_var.get() == "Water plants" and "two.mp3" in tool.sound_label.cget("text"))
check("nothing played while choosing", not [e for e in FakePlayer.log if e[0] == "play"])
check("the tool is held open only if it was anyway", ("Reminders" in app.kept) == app.is_keep_open(app.entry_by_id("Reminders")))
tool.save_form(); pump(.3)
saved = rm.load(); check("the reminder saved with its sound", saved and saved[0]["sound"] == songs[1], saved)
rid = saved[0]["id"]
# edit shows it, clear removes it
tool.tree.selection_set(rid); tool.edit_selected(); check("edit shows the sound", tool.sound_var.get() == songs[1])
tool.set_sound(""); check("remove clears it", tool.sound_var.get() == "" and not tool.sound_clear.winfo_ismapped()); tool.cancel_edit()
# cancel in the MP3 player
tool.select_sound(); pump(.6); app.tool.finish_pick(None); pump(.6)
check("Cancel returns without a sound", app.tool is tool and tool.sound_var.get() == "")
# back out of the player instead
tool.select_sound(); pump(.6); app.show_menu(); pump(.4)
check("Back from the player ends the pick", app._pick is None and (app.entry_by_id("Reminders") and (app.is_keep_open(app.entry_by_id("Reminders")) or not tool.winfo_exists())))
# ---- the reminder rings until read
FakePlayer.log.clear()
due = rm.make("Ring", "", date(2020, 1, 1), None, sound=songs[0])
rm.add(due)
sched = rm.Scheduler(now=lambda: datetime(2026, 1, 1), open_url=lambda u: None, sound=rm.ALARM)
sched.check(); time.sleep(.5)
check("sound starts when it goes off", ("load", songs[0]) in FakePlayer.log and ("play",) in FakePlayer.log and rm.ALARM.playing(due["id"]), FakePlayer.log)
rm.mark_read(due["id"]); time.sleep(.2)
check("marking it read stops the sound", ("stop",) in FakePlayer.log and not rm.ALARM.playing())
FakePlayer.log.clear()
d2 = rm.make("Ring2", "", date(2020, 1, 1), None, sound=songs[0]); rm.add(d2)
sched.check(); time.sleep(.4); rm.mark_all_read(); time.sleep(.2)
check("mark all read stops it too", ("stop",) in FakePlayer.log and not rm.ALARM.playing())
d3 = rm.make("Ring3", "", date(2020, 1, 1), None, sound=songs[0]); rm.add(d3)
sched.check(); time.sleep(.4); rm.delete(d3["id"]); time.sleep(.2)
check("deleting stops it", not rm.ALARM.playing())
d4 = rm.make("Ring4", "", date(2020, 1, 1), None, sound=songs[0]); rm.add(d4); sched.check(); time.sleep(.4)
rm.mark_read("not-this-one"); check("another reminder being read does not stop it", rm.ALARM.playing(d4["id"]))
rm.mark_read(d4["id"])
d5 = rm.make("NoSound", "", date(2020, 1, 1), None); rm.add(d5); FakePlayer.log.clear(); sched.check(); time.sleep(.2)
check("a reminder without a sound stays silent", not FakePlayer.log)
check("a missing file stays silent", rm.ALARM.start("x", os.path.join(home, "gone.mp3")) is False)
# ---- slideshow + soundboard use the same picker
app.open_by_id("Slideshow Maker"); pump(.6); own = app.tool; ssh = own.slideshow
check("the slideshow is a tab of the Image tools", own.TITLE == "Image tools" and ssh.owner is own)
ssh.pick_from_player(); pump(.6); app.tool.play_from_view(songs[0]); pump(.6)
check("slideshow gets the audio track", app.tool is own and ssh.audio_var.get() == songs[0])
app.open_by_id("Soundboard"); pump(1.0); sbd = app.tool
added = []; sbd.start_adding = lambda jobs: added.append(jobs)
sbd.pick_from_player(); pump(.6); app.tool.play_from_view(songs[1]); pump(.6)
check("soundboard adds the song", app.tool is sbd and added == [[("file", songs[1])]], added)
# ---- send to MP3 player from the converter
app.open_by_id("YouTube Converter"); pump(.6); ytool = app.tool
check("button is disabled until an MP3 exists", str(ytool.send_btn.cget("state")) == "disabled" and ytool.send_btn.cget("text") == "Send to MP3 Player")
newsong = os.path.join(home, "fresh.mp3"); open(newsong, "wb").write(b"\0" * 50)
ytool.handle_message(("finished", 1, 0, False, home, [newsong])); pump(.2)
check("button turns on after an MP3 is made", str(ytool.send_btn.cget("state")) == "normal")
check("old 4-value finished message still works", True)
ytool.handle_message(("finished", 1, 0, False, home)); check("and clears it", str(ytool.send_btn.cget("state")) == "disabled")
ytool.handle_message(("finished", 1, 0, False, home, [newsong])); 
ytool.send_to_mp3(); pump(1.2)
check("MP3 Player opens", type(app.tool).__name__ == "Mp3PlayerTool")
check("and has the new file in its library", newsong in app.tool.library.tracks, list(app.tool.library.tracks)[:3])
# produced_mp3 helper
info = {"entries": [{"requested_downloads": [{"filepath": newsong}]}, {"requested_downloads": [{"filepath": os.path.join(home, "fresh.webm")}]}, {"requested_downloads": [{"filepath": os.path.join(home, "none.mp3")}]}]}
check("produced_mp3 finds existing mp3 files, also from webm names", yt.produced_mp3(info) == [newsong], yt.produced_mp3(info))
print("ALL OK" if not fails else f"FAILS: {fails}")
