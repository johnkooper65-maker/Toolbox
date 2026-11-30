import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
messagebox.showinfo = lambda *a, **k: None; messagebox.showerror = lambda *a, **k: None
from toolbox_app.tools import mp3player as mp
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
class FakePlayer:
    log = []
    def __init__(s): s.frames = None; s.on_finished = None; s.on_error = None; s.playing = False
    def load(s, p): FakePlayer.log.append(p); s.frames = [1]
    def play(s): s.playing = True
    def pause(s): s.playing = False
    def stop(s): pass
    def close(s): pass
    def set_volume(s, v): pass
    def position(s): return 0
    def seek(s, x): pass
mp.Mp3PlayerTool.player_factory = staticmethod(FakePlayer)
mp.Mp3PlayerTool.problem_check = staticmethod(lambda: None)
root = tk.Tk(); root.geometry("1000x800+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
tool = mp.Mp3PlayerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
songs = []
for n in "abcde":
    p = os.path.join(home, n + ".mp3"); open(p, "wb").write(b"\0" * 100); songs.append(p); tool.library.add_file(p)
tool.refresh_grid(); pump(.2)
a, b, c, d, e = songs
check("queue starts empty and hidden", tool.up_next == [] and not tool.queue_shown and tool.queue_btn.cget("text") == "Queue")
check("unknown file is not queued", tool.add_to_queue(["/nope.mp3"]) is False)
r = tool.add_to_queue([c]); pump(.2)
check("add to queue shows the panel", r is True and tool.queue_shown and tool.queue_panel.winfo_ismapped())
check("button counts", tool.queue_btn.cget("text") == "Queue (1)")
tool.add_to_queue([d, e]); tool.add_to_queue([b], front=True); pump(.1)
check("order: play next goes first", tool.up_next == [b, c, d, e], tool.up_next)
check("list shows titles", tool.queue_list.size() == 4 and tool.queue_list.get(0) == "b")
# ---- menus have the new items
class Rec:
    items = []
import toolbox_app.tools.mp3player as mpm
labels = []
orig_popup = mpm.popup
mpm.popup = lambda m, x, y: labels.extend(m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) == "command")
tool._track_menu(a, 10, 10)
check("right-click has Add to queue and Play next", "Add to queue" in labels and "Play next" in labels, labels)
labels.clear(); tool._tracks_menu([a, b], 10, 10)
check("multi right-click has Add to queue", "Add to queue" in labels, labels)
mpm.popup = orig_popup
# ---- playback order: play a (album order a b c d e), queue is b c d e... use a clean queue
tool.clear_queue(); check("clear", tool.up_next == [] and tool.queue_list.size() == 0)
tool.play_from_view(a); pump(.4)
check("playing a", FakePlayer.log[-1] == a and tool.now_path == a)
tool.add_to_queue([e]); tool.add_to_queue([d])
tool.handle_message(("finished",)); pump(.3)
check("song finishing plays the queue first (e)", FakePlayer.log[-1] == e and tool.up_next == [d], FakePlayer.log[-3:])
check("now playing shows the queued song", tool.now_title.cget("text") == "e", tool.now_title.cget("text"))
tool.next_track(); pump(.3)
check("next button takes the queue too (d)", FakePlayer.log[-1] == d and tool.up_next == [], FakePlayer.log[-3:])
tool.handle_message(("finished",)); pump(.3)
check("after the queue the album goes on after a (b)", FakePlayer.log[-1] == b, FakePlayer.log[-3:])
# ---- panel buttons
tool.add_to_queue([c, d, e]); pump(.1)
tool.queue_list.selection_set(2); tool.move_in_queue(-1); pump(.1)
check("move up", tool.up_next == [c, e, d], tool.up_next)
tool.queue_list.selection_clear(0, "end"); tool.queue_list.selection_set(0); tool.move_in_queue(-1)
check("moving the first up does nothing", tool.up_next == [c, e, d])
tool.queue_list.selection_clear(0, "end"); tool.queue_list.selection_set(0); tool.move_in_queue(1)
check("move down", tool.up_next == [e, c, d], tool.up_next)
tool.queue_list.selection_clear(0, "end"); tool.queue_list.selection_set(1); tool.remove_from_queue()
check("remove", tool.up_next == [e, d], tool.up_next)
tool.queue_list.selection_clear(0, "end"); tool.queue_list.selection_set(1); tool.play_queue_item(); pump(.3)
check("double-click plays it now and keeps the rest", FakePlayer.log[-1] == d and tool.up_next == [e], (FakePlayer.log[-2:], tool.up_next))
# ---- repeat one repeats the song that is playing, queued or not
tool.queue.set_repeat("one"); n_before = len(FakePlayer.log)
tool.handle_message(("finished",)); pump(.3)
check("repeat one replays the playing song", FakePlayer.log[-1] == d and tool.up_next == [e] and len(FakePlayer.log) == n_before + 1)
tool.queue.set_repeat("off")
# ---- a song removed from the library leaves the queue
tool.library.remove_track(e); tool.refresh_grid(); pump(.1)
check("removed song leaves the queue", tool.up_next == [] and tool.queue_list.size() == 0)
# ---- nothing playing: play button starts the queue
tool.player.frames = None; tool.add_to_queue([c]); tool.toggle_play(); pump(.3)
check("play with nothing loaded starts the queue", FakePlayer.log[-1] == c and tool.up_next == [])
# ---- queue ends: nothing left
tool.queue.set_list([c], start_path=c); tool.handle_message(("finished",)); pump(.3)
check("end of everything stops", tool.now_path is None)
tool.toggle_queue_panel(); check("panel hides", not tool.queue_shown and not tool.queue_panel.winfo_ismapped())
tool.go_back()
print("\nALL OK" if not fails else "\nFAILS: %s" % fails)
