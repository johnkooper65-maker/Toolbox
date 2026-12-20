"""V36.1: the incremental slot machine in its window (upgrades panel, refill 50, passive income, achievements)."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app.tools import silly as sl
from toolbox_app import silly_more as sm, achievements as ach, system as _sys_
_sys_.set_setting(ach.SETTING, True)
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1300x900+20+20")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def until(f, t=10):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.01)
    return f()
T = tempfile.mkdtemp(); S = sl.SillyTool
S.data_dir = os.path.join(T, "silly"); S.fullscreen = False; S.temp_root = os.path.join(T, "tmp")
os.makedirs(S.data_dir, exist_ok=True)
noted = []
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
tool.note = lambda g, k, v=1, add=False: noted.append((g, k, v, add))
tool.open_app("slots"); a = tool.app; pump(.3)
m = a.machine
check("a new machine starts with 100 credits", m.credits == 100 and "Credits: 100" in a.info.cget("text"), a.info.cget("text"))
check("paytable shows first", a.side_view == "pay" and a.pay_frame.winfo_ismapped())
a.show_side("up"); pump(.1)
check("upgrades panel shows", a.up_frame.winfo_ismapped() and not a.pay_frame.winfo_ismapped())
check("one button per upgrade", set(a.up_buttons) == set(sm.UPGRADE_IDS))
check("nothing affordable above 100", str(a.up_buttons["refill"].cget("state")) == "normal" and str(a.up_buttons["payout"].cget("state")) == "disabled" and str(a.up_buttons["golden"].cget("state")) == "disabled")
check("button text has name, level, price", "Bigger refill" in a.up_buttons["refill"].cget("text") and "0/10" in a.up_buttons["refill"].cget("text") and "80" in a.up_buttons["refill"].cget("text"), a.up_buttons["refill"].cget("text"))
check("the tab shows how many you can afford", "(1)" in a.view_up.cget("text"), a.view_up.cget("text"))
a.up_buttons["refill"].invoke(); pump(.1)
check("buying: pays, levels, text, tab", m.credits == 20 and m.level("refill") == 1 and "level 1" in a.msg.cget("text") and "20" in a.info.cget("text"), (m.credits, a.msg.cget("text")))
check("achievement notes: first upgrade", ("slots", "upgrades", 1, True) in noted, noted)
check("cannot buy what you can't afford", a.buy("payout") is False and m.credits == 20)
# refill
m.credits = 4; a.refresh(); check("out of credits: refill enabled", str(a.refill_btn.cget("state")) == "normal")
a.refill_btn.invoke(); pump(.1)
check("refill adds 75 now (50 + 25 from the upgrade)", m.credits == 79 and "75" in a.msg.cget("text"), (m.credits, a.msg.cget("text")))
check("refill noted", ("slots", "refills", 1, True) in noted)
# passive income while idle
m.credits = 1000; m.up["income"] = 1; a.refresh(); a._idle_t = time.perf_counter() - 2.2
before = m.credits; pump(.4)
check("auto income adds credits when idle", m.credits >= before + 2, (before, m.credits))
check("and shows them", a.shown_credits == m.credits and ("Credits: %d" % m.credits) in a.info.cget("text"))
check("stats show the income", "Income: 1 a second" in a.stats.cget("text"), a.stats.cget("text"))
check("the credit peak is noted", any(n[1] == "peak" for n in noted))
# no income while the reels turn
m.credits = 100000; a.refresh(); a.machine.set_bet(1); a.machine.lines = 1
c0 = m.credits; a.spin(); a._idle_t = time.perf_counter() - 3; pump(.1)
check("no income during a spin", a.spinning is False or m.credits == c0 - m.total_bet() + a.result["win"] + a.result.get("cash", 0), (m.credits, c0))
until(lambda: not a.spinning, 8); pump(.2)
check("bet is noted", any(n[1] == "bet" for n in noted))
# big credits fit on the machine and in the text
m.credits = 1000000000; a.shown_credits = m.credits; a.disp_credits = float(m.credits); a.refresh(); pump(.3)
check("1B credits: no error", not errs, errs)
# buy the last upgrade
a.up_buttons["golden"].invoke(); pump(.1)
check("golden machine bought for 1B", m.level("golden") == 1 and m.credits == 0 and ("slots", "golden", 1, False) in noted, (m.credits, m.up))
check("its button is maxed", "(max)" in a.up_buttons["golden"].cget("text") and str(a.up_buttons["golden"].cget("state")) == "disabled")
check("paytable shows the x2", a.pay_labels["cherry"].cget("text").endswith("= %d" % int(round(sm.PAYOUT["cherry"] * m.bet * 2))), a.pay_labels["cherry"].cget("text"))
a.save(); check("saved with the levels", tool.cfg["slots"]["up"].get("golden") == 1 and tool.cfg["slots"]["refills"] >= 1)
tool.show_grid(); tool.open_app("slots"); a2 = tool.app; pump(.2)
check("reopening shows the upgrades first and keeps the levels", a2.machine.level("golden") == 1 and a2.side_view == "up")
check("no Tk errors", not errs, errs)
root.destroy()
print("FAILS:", fails)
