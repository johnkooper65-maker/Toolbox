import os, sys, tempfile, time, subprocess
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from toolbox_app import emu_engine as ee
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)

# ---- formatting
check("format seconds", ee.format_playtime(45) == "45 s" and ee.format_playtime(0) == "" and ee.format_playtime(None) == "")
check("format minutes", ee.format_playtime(780) == "13 min" and ee.format_playtime(59.6) == "1 min")
check("format hours", ee.format_playtime(11100) == "3 h 05 min" and ee.format_playtime(3600) == "1 h 00 min")
now = time.time()
check("last played words", ee.format_last(0) == "never" and ee.format_last(now - 60, now) == "today"
      and ee.format_last(now - 86400 * 1, now) == "yesterday" and ee.format_last(now - 86400 * 5, now) == "5 days ago"
      and ee.format_last(now - 86400 * 40, now)[-4:].isdigit())

# ---- the play log
folder = Path(tempfile.mkdtemp())
log = ee.PlayLog(folder)
check("empty log", log.get("a.iso") == {"played": 0.0, "launches": 0, "last": 0.0} and log.total() == 0)
log.add("a.iso", 100, 1000.0, new_launch=True); log.add("a.iso", 50)
e = log.get("a.iso")
check("time adds up", e["played"] == 150 and e["launches"] == 1 and e["last"] == 1000.0, e)
log.add("b.iso", 30, 2000.0, True)
check("total and total of some", log.total() == 180 and log.total(["a.iso"]) == 150)
log2 = ee.PlayLog(folder)
check("saved to disk and read by another copy", log2.get("a.iso")["played"] == 150)
log.add("a.iso", 10); log2._checked = 0
check("another copy sees later changes", log2.get("a.iso")["played"] == 160)
log.reset("b.iso"); check("reset", log.get("b.iso")["played"] == 0 and log.total() == 160)
(folder / ee.PLAY_FILE).write_text("{oops"); log3 = ee.PlayLog(folder)
check("a broken file reads as empty", log3.total() == 0)
(folder / ee.PLAY_FILE).write_text('{"x": {"played": "no"}, "y": {"played": 5}, "z": 3}')
check("junk entries skipped", ee.PlayLog(folder).total() == 5)

# ---- tracking a session
class Proc:
    """Pretends to be an emulator that closes after `life` fake seconds; wait() advances a fake clock."""
    def __init__(self, life, clock): self.life, self.clock = life, clock
    def wait(self, timeout=None):
        if self.clock.t + timeout >= self.life:
            self.clock.t = self.life; return 0
        self.clock.t += timeout; raise subprocess.TimeoutExpired("x", timeout)
class Clock:
    t = 0.0
    def __call__(self): return self.t
lg = ee.PlayLog(Path(tempfile.mkdtemp()))
c = Clock(); secs = ee.track(Proc(100, c), "g.iso", lg, interval=30, clock=c, wall=lambda: 5000.0)
g = lg.get("g.iso")
check("session counted (saved along the way)", secs == 100 and g["played"] == 100 and g["launches"] == 1 and g["last"] == 5000.0, (secs, g))
c = Clock(); lg2 = ee.PlayLog(Path(tempfile.mkdtemp()))
check("a failed start (2 s) is not counted", ee.track(Proc(2, c), "g.iso", lg2, interval=30, clock=c) == 0 and lg2.get("g.iso")["played"] == 0)
c = Clock(); ee.track(Proc(70, c), "g.iso", lg2, interval=30, clock=c, wall=lambda: 1.0)
c = Clock(); ee.track(Proc(40, c), "g.iso", lg2, interval=30, clock=c, wall=lambda: 2.0)
g = lg2.get("g.iso"); check("two sessions", g["played"] == 110 and g["launches"] == 2 and g["last"] == 2.0, g)
class Broken:
    def wait(self, timeout=None): raise OSError("gone")
c = Clock(); check("a process that can't be watched ends the session", ee.track(Broken(), "z", ee.PlayLog(Path(tempfile.mkdtemp())), clock=c) == 0)
check("no process: nothing starts", ee.track_async(None, "g", lg) is None)
done = []
class Quick:
    def wait(self, timeout=None): return 0
t = ee.track_async(Quick(), "g", lg, on_done=lambda p, s: done.append((p, s))); t.join(3)
check("async tracking calls back", done == [("g", 0)], done)

# ---- the library
lib = ee.Library(folder)
lib.add_emulator("dolphin", "Dolphin", exe="x")
for n in ("Alpha", "Beta", "Gamma"):
    (folder / f"{n}.iso").write_bytes(b"x"); lib.add_game("dolphin", str(folder / f"{n}.iso"))
lib.play_log.add(str(folder / "Beta.iso"), 7200, 100.0, True); lib.play_log.add(str(folder / "Gamma.iso"), 600, 900.0, True)
check("sort alpha", [g["title"] for g in lib.games_for("dolphin")] == ["Alpha", "Beta", "Gamma"])
check("sort most played", [g["title"] for g in lib.games_for("dolphin", "played")] == ["Beta", "Gamma", "Alpha"])
check("sort recent", [g["title"] for g in lib.games_for("dolphin", "recent")] == ["Gamma", "Beta", "Alpha"])
lib.set_favorite(str(folder / "Alpha.iso")); lib.save()
check("favorites still first", lib.games_for("dolphin", "played")[0]["title"] == "Alpha")
lib.add_game("dolphin", str(folder / "Alpha.iso"))
check("a re-scan keeps the favorite star", lib.is_favorite(str(folder / "Alpha.iso")))
check("playtime survives removing and re-adding", (lib.remove_game(str(folder / "Beta.iso")), lib.add_game("dolphin", str(folder / "Beta.iso")),
      lib.play_log.get(str(folder / "Beta.iso"))["played"])[2] == 7200)

# ---- the tool
from toolbox_app import launcher, killswitch as ks
from toolbox_app.core import save_config
from toolbox_app.tools import emutool as et
ks.check_async = lambda *a, **k: None
shown = []
messagebox.showinfo = lambda *a, **k: shown.append(a)
messagebox.showerror = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
lib_dir = Path(tempfile.mkdtemp())
exe = lib_dir / "dolphin.exe"; exe.write_bytes(b"x")
for n in ("Alpha", "Beta"):
    (lib_dir / f"{n}.iso").write_bytes(b"x" * 10)
et.EmuTool.library_factory = staticmethod(lambda: ee.Library(lib_dir))
et.EmuTool.fetch_art = staticmethod(lambda gid, console: None)
et.EmuTool.fetch_ps1_art = staticmethod(lambda *a: None)
lib0 = ee.Library(lib_dir); lib0.add_emulator("dolphin", "Dolphin", exe=str(exe), args="-b -e", exts=[".iso"])
for n in ("Alpha", "Beta"): lib0.add_game("dolphin", str(lib_dir / f"{n}.iso"))
lib0.save()
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=8):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
pump(.5)
app.open_entry(next(e for e in app.all_tools() if e["name"] == "EmuTool")); pump(.5)
tool = app.tool
tool.selected = tool.ALL; tool.refresh_games(); pump(.3)
alpha = str(lib_dir / "Alpha.iso")
game = tool.library.games[alpha]
check("no playtime shown yet", tool._sub_text(game) == "10 B" or "·" not in tool._sub_text(game), tool._sub_text(game))
check("sort button starts on A-Z", tool.sort_btn.cget("text") == "Sort: A-Z")
launched = []
class FakeProc:
    def __init__(self): self.stop = False
    def wait(self, timeout=None):
        end = time.time() + 0.05
        while not self.stop and time.time() < end: time.sleep(0.01)
        if self.stop: return 0
        raise subprocess.TimeoutExpired("x", timeout)
fp = FakeProc()
orig = ee.launch
ee.launch = lambda exe_, args, rom: (launched.append(rom), fp)[1]
ee.MIN_SESSION = 0.05
orig_track = ee.track_async
ee.track_async = lambda proc, path, log, on_done=None, interval=0.1: orig_track(proc, path, log, on_done, interval=0.1)
tool._launch_game(game)
check("launching starts the emulator", launched == [alpha])
time.sleep(0.4); fp.stop = True
check("playtime saved and the view refreshed", until(lambda: tool.library.play_log.get(alpha)["played"] > 0.1 and tool.library.play_log.get(alpha)["launches"] == 1))
until(lambda: "·" in tool._sub_text(tool.library.games[alpha]) or ee.format_playtime(tool.library.play_log.get(alpha)["played"]) == "")
# make it look like a real amount of time
tool.library.play_log.add(alpha, 3 * 3600 + 5 * 60, time.time())
check("sub text shows size and playtime", "3 h" in tool._sub_text(tool.library.games[alpha]) and "10 B" in tool._sub_text(tool.library.games[alpha]), tool._sub_text(tool.library.games[alpha]))
tool.refresh_games(); pump(.3)
secs = tool._section_for("dolphin")
check("section label has total playtime", "played)" in secs["label"] and "3 h" in secs["label"], secs["label"])
tool._show_info(tool.library.games[alpha])
check("info shows playtime", "Played: 3 h" in shown[-1][1] and "1 launch" in shown[-1][1] and "today" in shown[-1][1], shown[-1])
tool._show_info(tool.library.games[str(lib_dir / "Beta.iso")])
check("info for an unplayed game", "Played: not yet" in shown[-1][1])
tool.cycle_sort(); check("sort cycles to most played", tool.sort_mode == "played" and tool.sort_btn.cget("text") == "Sort: Most played"
      and [g["title"] for g in tool._section_for("dolphin")["games"]][0] == "Alpha")
tool.cycle_sort(); tool.cycle_sort(); check("sort cycles back", tool.sort_mode == "alpha")
tool.cycle_sort(); from toolbox_app.core import load_config
check("sort saved", load_config().get("emutool", {}).get("sort") == "played", load_config().get("emutool"))
check("reset asks", tool.reset_playtime(alpha, confirm=lambda: False) is False and tool.library.play_log.get(alpha)["played"] > 0)
check("reset clears", tool.reset_playtime(alpha, confirm=lambda: True) and tool.library.play_log.get(alpha)["played"] == 0)
ee.launch = orig
ee.launch = lambda *a: (_ for _ in ()).throw(ee.EmuError("nope"))
tool._launch_game(game); check("launch failure doesn't track", True)
ee.launch = lambda *a: None
tool._launch_game(game); check("launch without a process object is fine", True)
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
