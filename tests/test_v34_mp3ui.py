import os, sys, tempfile, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
messagebox.showinfo = lambda *a, **k: None; messagebox.showerror = lambda *a, **k: None
from toolbox_app.tools import mp3player as mp
from toolbox_app import mp3_extras as mx
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)

class FakeEq:
    def __init__(s): s.gains = [0] * 10; s.enabled = True
    def set_gains(s, g): s.gains = list(g)
    def set_enabled(s, on): s.enabled = on
class FakePlayer:
    log = []
    def __init__(s):
        s.frames = None; s.on_finished = None; s.on_error = None; s.on_crossfaded = None
        s.playing = False; s.eq = FakeEq(); s.fade = 1.0; s.crossfade = 0; s.duration = 100.0
        s.pos = 0.0; s.prepared = []; s.cancelled = 0; s.seeks = []
    def load(s, p): FakePlayer.log.append(p); s.frames = [1]; s.pos = 0.0
    def play(s): s.playing = True
    def pause(s): s.playing = False
    def stop(s): pass
    def close(s): pass
    def set_volume(s, v): pass
    def position(s): return s.pos
    def seek(s, x): s.seeks.append(x); s.pos = x
    def set_crossfade(s, sec): s.crossfade = sec
    def prepare_next(s, p): s.prepared.append(p)
    def cancel_next(s): s.cancelled += 1
mp.Mp3PlayerTool.player_factory = staticmethod(FakePlayer)
mp.Mp3PlayerTool.problem_check = staticmethod(lambda: None)
# lyrics service replaced by a fake
calls = []
LRC = {"syncedLyrics": "[00:01.00]first line\n[00:05.00]second line\n[00:09.00]third line", "plainLyrics": "first line\nsecond line\nthird line"}
class Resp:
    status_code = 200
    def __init__(s, data): s.data = data
    def json(s): return s.data
def fake_get(url, params, headers, timeout):
    calls.append(url)
    return Resp(LRC if url.endswith("/get") else [LRC])
mp.Mp3PlayerTool.lyrics_get = staticmethod(fake_get)
mp.Mp3PlayerTool.lyrics_cache_dir = os.path.join(home, "lyr")
class FakeListener:
    made = []
    def __init__(s, cb): s.cb = cb; s.started = False; s.stopped = False; FakeListener.made.append(s)
    def start(s): s.started = True
    def stop(s): s.stopped = True
mp.Mp3PlayerTool.media_listener_factory = staticmethod(lambda cb: FakeListener(cb))
mp.Mp3PlayerTool.force_media_keys = True

root = tk.Tk(); root.geometry("1100x800+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
tool = mp.Mp3PlayerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.6)
songs = []
for n in "abcd":
    p = os.path.join(home, n + ".mp3"); open(p, "wb").write(b"\0" * 100); songs.append(p); tool.library.add_file(p)
tool.refresh_grid(); pump(.2)
a, b, c, d = songs
player = tool.player

# ---- buttons exist
check("Lyrics button and More menu exist", tool.lyrics_btn.cget("text") == "Lyrics" and tool.more_btn.cget("text").startswith("More"))
tool._fill_more_menu()
labels = [tool.more_menu.entrycget(i, "label") for i in range(tool.more_menu.index("end") + 1) if tool.more_menu.type(i) in ("command", "cascade")]
check("More menu has the items", any("Equalizer" in l for l in labels) and any("Mini player" in l for l in labels) and "Sleep timer" in labels and "Crossfade" in labels, labels)

# ---- lyrics
tool.play_from_view(a); pump(.5)
check("playing a", FakePlayer.log and FakePlayer.log[-1] == a)
tool.toggle_lyrics_panel(); pump(.8)
check("lyrics panel is shown", tool.lyrics_panel is not None and tool.lyrics_panel.winfo_ismapped())
check("synced lyrics arrived", tool.lyrics_panel.lyrics is not None and tool.lyrics_panel.lyrics.synced, calls)
check("lyrics text is in the panel", "second line" in tool.lyrics_panel.text.get("1.0", "end"))
player.pos = 5.5; pump(.5)
check("the sung line is highlighted", tool.lyrics_panel.current == 1, tool.lyrics_panel.current)
ranges = tool.lyrics_panel.text.tag_ranges("now")
check("now tag sits on line 2", ranges and str(ranges[0]).startswith("2."), ranges)
# click a line -> seeks
tool.lyrics_panel.text.update_idletasks()
x, y, w, h = tool.lyrics_panel.text.bbox("3.0")
class Ev: pass
ev = Ev(); ev.x, ev.y = x + 3, y + 3
tool.lyrics_panel.clicked(ev); pump(.1)
check("clicking a line seeks there", player.seeks and abs(player.seeks[-1] - 9.0) < .01, player.seeks)
# another song: new lookup and stale-result guard
n_calls = len(calls)
tool.play_from_view(b); pump(.8)
check("new song loads its own lyrics", len(calls) > n_calls)
# offline switch
tool.lyrics_panel.online_var.set(False); tool.lyrics_panel.online_changed(); pump(.5)
check("online off is saved", tool.cfg.get("lyrics_online") is False)
tool.toggle_lyrics_panel(); pump(.1)
check("lyrics panel hides", tool.lyrics_panel is None)
tool.cfg["lyrics_online"] = True

# ---- equalizer
w = tool.open_eq(); pump(.3)
check("equalizer window opens", w is not None and w.winfo_exists())
w.set_gains(mx.PRESETS["Bass boost"] if "Bass boost" in mx.PRESETS else list(mx.PRESETS.values())[1], "Bass boost" if "Bass boost" in mx.PRESETS else list(mx.PRESETS)[1])
check("preset reaches the player", player.eq.gains == w.gains() and any(player.eq.gains), player.eq.gains)
saved = tool.cfg.get("eq")
check("eq saved in config", isinstance(saved, dict) and saved["gains"] == w.gains())
w.vars[0].set(3.0); w.slid()
check("moving a slider turns preset to Custom or a match", w.preset_var.get() in list(mx.PRESETS) + ["Custom"] and player.eq.gains[0] == 3.0)
w.on_var.set(False); w.changed()
check("switching off", player.eq.enabled is False)
w.close(); pump(.1)
check("closing forgets window", tool.eq_window is None)
# restore from config on a new tool
tool2 = mp.Mp3PlayerTool(root, lambda: None); pump(.3)
check("eq restored at start", tool2.player.eq.gains[0] == 3.0 and tool2.player.eq.enabled is False, tool2.player.eq.gains)
tool2.destroy(); pump(.1)

# ---- sleep timer
t = [1000.0]
tool.sleep = mx.SleepTimer(clock=lambda: t[0])
tool.set_sleep(1); pump(.1)
check("sleep label shows", tool.sleep_lbl.cget("text").startswith("Sleep:"), tool.sleep_lbl.cget("text"))
check("no fade yet", player.fade == 1.0)
t[0] += 55; pump(.5)
check("fading out near the end", 0 < player.fade < 1.0, player.fade)
player.play(); t[0] += 10; pump(.5)
check("pauses when due", player.playing is False and not tool.sleep.active() and player.fade == 1.0, (player.playing, player.fade))
check("label cleared", tool.sleep_lbl.cget("text") == "")
tool.set_sleep(30); tool.cancel_sleep(); pump(.1)
check("cancel works", not tool.sleep.active() and player.fade == 1.0)
# end of this song
tool.play_from_view(a); pump(.4)
n = len(FakePlayer.log)
tool.sleep_at_track_end(); pump(.1)
check("after this song label", "after this song" in tool.sleep_lbl.cget("text"))
player.playing = False                                  # the real player stops by itself at the end
tool.handle_message(("finished",)); pump(.4)
check("song ending stops everything", len(FakePlayer.log) == n and not tool.sleep.active() and player.playing is False, (len(FakePlayer.log), n))
tool.sleep = mx.SleepTimer()

# ---- crossfade
tool.set_crossfade_seconds(6); pump(.1)
check("crossfade reaches player and config", player.crossfade == 6 and tool.cfg["crossfade"] == 6.0)
tool.play_from_view(a); pump(.5); player.playing = True
player.duration = 100.0; player.pos = 10.0; pump(.5)
check("nothing prepared early", player.prepared == [], player.prepared)
player.pos = 90.0; pump(.5)
expect = tool._peek_next_path()
check("next song prepared near the end", player.prepared and player.prepared[-1] == expect and expect is not None, (player.prepared, expect))
k = len(player.prepared); pump(.5)
check("prepared only once", len(player.prepared) == k)
# queued song takes priority
tool.play_from_view(a); pump(.4); player.playing = True
tool.add_to_queue([d]); player.pos = 95.0; pump(.5)
check("queued song is prepared first", player.prepared[-1] == d, player.prepared[-2:])
# the engine reports the crossfade
tool.handle_message(("crossfaded", d)); pump(.3)
check("crossfaded: queue consumed, now playing d", tool.up_next == [] and tool.now_path == d, (tool.up_next, tool.now_path))
# crossfaded to album song
tool.play_from_view(a); pump(.3)
nxt = tool.queue.peek_next()
tool.handle_message(("crossfaded", nxt)); pump(.2)
check("crossfaded: playlist advanced", tool.queue.current() == nxt and tool.now_path == nxt, (tool.queue.current(), nxt))
tool.set_crossfade_seconds(0); pump(.1)
check("off cancels the prepared song", player.crossfade == 0 and player.cancelled >= 1)

# ---- mini player
tool.play_from_view(a); pump(.4)
tool.toggle_mini(); pump(.3)
check("mini player opens on top", tool.mini is not None and bool(tool.mini.attributes("-topmost")))
check("mini shows the title", tool.mini.title_lbl.cget("text") == "a", tool.mini.title_lbl.cget("text"))
player.playing = True; pump(.4)
check("mini shows pause glyph while playing", tool.mini.play_btn.cget("text") == "⏸")
tool.mini.pos_var.set(40); tool.mini.released(); pump(.1)
check("mini seek", player.seeks[-1] == 40)
tool.toggle_mini(); pump(.1)
check("mini closes", tool.mini is None)

# ---- media keys
check("media keys listener started", FakeListener.made and FakeListener.made[-1].started, len(FakeListener.made))
lst = FakeListener.made[-1]
tool.play_from_view(a); pump(.4); player.playing = True
lst.cb("media_play_pause"); pump(.4)
check("play/pause key pauses", player.playing is False)
lst.cb("media_play_pause"); pump(.4)
check("play/pause key plays", player.playing is True)
before = FakePlayer.log[-1]
lst.cb("media_next"); pump(.4)
check("next key goes on", FakePlayer.log[-1] != before)
lst.cb("media_previous"); pump(.4)
lst.cb("something_else"); pump(.1)
tool.toggle_media_keys(); pump(.1)
check("media keys off is saved and stops listener", tool.cfg["media_keys"] is False and lst.stopped)
tool.toggle_media_keys(); pump(.5)
check("on again starts a listener", tool.cfg["media_keys"] is True and tool.media.listener is not None)

# ---- peek_next
from toolbox_app import mp3_engine as me
pc = me.PlaylistController()
pc.set_tracks([a, b, c]) if hasattr(pc, "set_tracks") else None
# ---- close everything cleanly
tool.toggle_lyrics_panel(); tool.toggle_mini(); tool.open_eq(); pump(.3)
tool.destroy(); pump(.3)
check("no windows left after destroy", not [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)])
check("media listener stopped", FakeListener.made[-1].stopped or tool.media.listener is None)
print("FAILS", fails) if fails else print("ALL OK")
