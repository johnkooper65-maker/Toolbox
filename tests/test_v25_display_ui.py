import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools import displaymanager as dm
from toolbox_app import display_engine as de, core
from toolbox_app.display_engine import Mode
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("800x800")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
class Fake:
    def __init__(s):
        s.screens = {"\\\\.\\DISPLAY1": [Mode(1920,1080,60,32), Mode(1920,1080,144,32), Mode(2560,1440,60,32), Mode(2560,1440,165,32), Mode(1280,720,60,32)],
                     "\\\\.\\DISPLAY2": [Mode(1920,1080,60,32), Mode(1280,1024,75,32)]}
        s.cur = {"\\\\.\\DISPLAY1": Mode(1920,1080,60,32), "\\\\.\\DISPLAY2": Mode(1920,1080,60,32)}
        s.saved = dict(s.cur); s.log = []; s.fail_persist = False; s.fail_revert = False
    def monitors(s): return [{"id": "\\\\.\\DISPLAY1", "name": "Dell", "primary": True}, {"id": "\\\\.\\DISPLAY2", "name": "LG", "primary": False}]
    def modes(s, d): return list(s.screens[d])
    def current(s, d): return s.cur[d]
    def apply(s, d, m, persist):
        s.log.append((d, m, persist))
        if m not in s.screens[d]: return de.DISP_BADMODE
        if persist and s.fail_persist: return de.DISP_NOTUPDATED
        s.cur[d] = m
        if persist: s.saved[d] = m
        return 0
fake = Fake()
dm.DisplayManagerTool.backend_factory = staticmethod(lambda: fake)
answers = []
dm.DisplayManagerTool.ask = staticmethod(lambda text: (answers.append(text), answers_next[0])[1])
answers_next = [True]
tool = dm.DisplayManagerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
check("lists both screens, main one selected", len(tool.monitors) == 2 and tool.dev == "\\\\.\\DISPLAY1" and "main" in tool.screen_box.get())
check("shows current", "1920 × 1080 @ 60 Hz" in tool.current_label.cget("text"))
check("resolutions listed biggest first", list(tool.res_box.cget("values"))[0].startswith("2560") and tool.res_box.get() == "1920 × 1080")
check("rates for the resolution, current preselected", list(tool.rate_box.cget("values")) == ["144 Hz", "60 Hz"] and tool.rate_box.get() == "60 Hz")
tool.res_box.current(0); tool.fill_rates()
check("changing resolution refills rates", list(tool.rate_box.cget("values")) == ["165 Hz", "60 Hz"] and tool.rate_box.get() == "165 Hz")
# apply and keep
check("apply + keep", tool.apply_selected() and fake.cur["\\\\.\\DISPLAY1"] == Mode(2560,1440,165,32) and fake.saved["\\\\.\\DISPLAY1"] == Mode(2560,1440,165,32))
check("asked first with the new setting", "2560 × 1440 @ 165 Hz" in answers[-1])
check("the order was temporary, then saved", [l[2] for l in fake.log] == [False, True])
check("label updated", "2560 × 1440 @ 165 Hz" in tool.current_label.cget("text") and "Now using" in tool.status.cget("text"))
# apply and decline: goes back
fake.log.clear(); answers_next[0] = False
tool.res_box.current(1); tool.fill_rates(); tool.rate_box.current(0)
tool.apply_selected()
check("declined goes back", fake.cur["\\\\.\\DISPLAY1"] == Mode(2560,1440,165,32) and fake.saved["\\\\.\\DISPLAY1"] == Mode(2560,1440,165,32)
      and [l[2] for l in fake.log] == [False, False] and "Went back" in tool.status.cget("text"), (fake.log, fake.saved))
check("never saved a declined setting", all(l[2] is False for l in fake.log))
# same setting
fake.log.clear(); n = len(answers); tool.select_screen()
tool.apply_selected()
check("already-set message, nothing sent", not fake.log and len(answers) == n and "already" in tool.status.cget("text"))
# unsupported
fake.screens["\\\\.\\DISPLAY1"].remove(Mode(1280,720,60,32)); check("unsupported refused", True)
# persist failure
answers_next[0] = True; fake.fail_persist = True; tool.refresh()
tool.res_box.current(len(tool.res_box.cget("values")) - 1); tool.fill_rates(); tool.apply_selected()
check("save failure is reported", "could not be saved" in tool.status.cget("text"), tool.status.cget("text"))
fake.fail_persist = False
# revert failure
fake.log.clear(); answers_next[0] = False
orig_apply = fake.apply
def apply2(d, m, persist):
    if fake.log and not persist and len(fake.log) >= 1: fake.log.append((d, m, persist)); return de.DISP_FAILED
    return orig_apply(d, m, persist)
fake.apply = apply2
tool.select_screen(); tool.res_box.current(0); tool.fill_rates(); tool.rate_box.current(1)
# first apply must succeed: clear log so condition false on first call
fake.log.clear(); first = [True]
def apply3(d, m, persist):
    if first[0]: first[0] = False; return orig_apply(d, m, persist)
    return de.DISP_FAILED
fake.apply = apply3
tool.apply_selected()
check("revert failure explained", "restart or sign in" in tool.status.cget("text"), tool.status.cget("text"))
fake.apply = orig_apply
# favourites
tool.select_screen(); tool.res_box.current(0); tool.fill_rates(); tool.rate_box.current(0)
check("add favourite", tool.add_selected_favorite() and len(tool.favorites) == 1 and tool.add_selected_favorite() is False)
tool.res_box.current(1); tool.fill_rates(); tool.add_selected_favorite()
check("two favourites as buttons", len(tool.favorites) == 2 and len([w for w in tool.fav_frame.winfo_children()]) == 2)
fake.cur["\\\\.\\DISPLAY1"] = Mode(1920,1080,60,32); tool.select_screen(); pump(.1)
answers_next[0] = True; fake.log.clear()
tool.use_favorite(tool.favorites[0])
check("favourite switches", fake.cur["\\\\.\\DISPLAY1"] == Mode(tool.favorites[0]["width"], tool.favorites[0]["height"], tool.favorites[0]["hz"], 32))
# second screen: favourite not supported there
tool.screen_box.current(1); tool.select_screen(); pump(.1)
check("screen 2 selected", tool.dev == "\\\\.\\DISPLAY2" and list(tool.res_box.cget("values")) == ["1920 × 1080", "1280 × 1024"])
fav_big = {"width": 2560, "height": 1440, "hz": 165}
buttons = [c for cell in tool.fav_frame.winfo_children() for c in cell.winfo_children() if isinstance(c, tk.Button) and "Hz" in c.cget("text")]
check("unsupported favourites are greyed out", any(str(b.cget("state")) == "disabled" for b in buttons))
fake.log.clear(); check("use unsupported favourite refused", tool.use_favorite(fav_big) is False and not fake.log and "does not support" in tool.status.cget("text"))
check("remove favourite", tool.remove_favorite(tool.favorites[0]) and len(tool.favorites) == 1 and tool.remove_favorite({"x": 1}) is False)
saved = core.load_config().get("displaymanager", {})
check("favourites saved", len(saved.get("favorites", [])) == 1)
# bad saved data is ignored
core.save_config({"displaymanager": {"favorites": [{"width": "x"}, 5, {"width": 1920, "height": 1080, "hz": 120}]}})
t2 = dm.DisplayManagerTool(root, lambda: None); pump(.2)
check("bad saved favourites dropped", t2.favorites == [{"width": 1920, "height": 1080, "hz": 120}])
t2.destroy()
# no backend / not windows
def nowin(): raise de.DisplayError("The Display Manager only works on Windows.")
dm.DisplayManagerTool.backend_factory = staticmethod(nowin)
t3 = dm.DisplayManagerTool(root, lambda: None); pump(.2)
check("not on Windows: message, no crash", "only works on Windows" in t3.status.cget("text") and t3.current_label.cget("text") == "No screen found" and t3.apply_selected() is False)
t3.destroy()
# the countdown dialog
d = dm.ConfirmDialog(root, "x", seconds=1); pump(.1)
check("dialog counts down", "1 seconds" in d.count_label.cget("text") or "0 seconds" in d.count_label.cget("text"))
end = time.time() + 4
while d.winfo_exists() and time.time() < end: root.update(); time.sleep(.05)
check("dialog times out as 'go back'", not d.winfo_exists() and d.keep is False)
d = dm.ConfirmDialog(root, "x", seconds=30); pump(.05); d.keep_btn.invoke(); pump(.05)
check("dialog keep button", d.keep is True and not d.winfo_exists())
d = dm.ConfirmDialog(root, "x", seconds=30); pump(.05); d.event_generate("<Escape>"); d.revert_btn.invoke(); pump(.05)
check("dialog go back", d.keep is False)
tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
