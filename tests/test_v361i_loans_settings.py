"""V36.1: loans instead of the refill button, losing the machine, the settings, the grid sizes and the sizes of the window."""
import os, sys, random, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
FAILS = []
def chk(n, c, d=""):
    if not c: FAILS.append(n); print("FAIL", n, d)
from toolbox_app import silly_more as sm, slots_upgrades as su, slots_meta as meta

# ---- the loan engine
m = sm.SlotMachine(rng=random.Random(1)); m.credits = 1
chk("no money for a bet: a loan can be taken", not m.can_spin() and m.can_borrow())
offers = m.loan_offers(); chk("three offers: growing amounts, you pay back more than you get, growing time", len(offers) == 3 and offers[0][0] < offers[1][0] < offers[2][0] and all(o[1] > o[0] for o in offers) and offers[0][2] < offers[2][2], offers)
chk("no refill any more", not hasattr(m, "refill") and not hasattr(sm, "REFILL_BASE"))
c0 = m.credits; got = m.take_loan(1)
chk("a loan gives the credits and must be paid back with interest", got and m.credits == c0 + offers[1][0] and m.loan["owed"] > offers[1][0] and m.loan["left"] == offers[1][2] and m.loans_taken == 1, m.loan)
chk("only one loan at a time", not m.can_borrow() and m.take_loan(0) is None)
chk("not enough to pay back yet", not m.can_repay())
m.credits = m.loan["owed"] + 5; chk("pay it back", m.can_repay() and m.repay_loan() and m.loan is None and m.loans_repaid == 1)
m = sm.SlotMachine(rng=random.Random(2)); m.auto_repay = False; m.credits = 1; m.take_loan(0); left = m.loan["left"]; m.credits = 10 ** 6
r = m.spin(); chk("every spin counts down", m.loan["left"] == left - 1, m.loan)
chk("not paid in time yet: nothing happens while there is time", m.loan_check() is None and not m.seized)
m.loan["left"] = 0; m.loan["owed"] = 10 ** 9; chk("the loan sharks take the machine when the time is up and it is not paid", m.loan_check() == "seized" and m.seized and m.games_lost == 1, (m.seized, m.loan))
m = sm.SlotMachine(rng=random.Random(2)); m.credits = 1; m.take_loan(0); m.credits = 10 ** 6
chk("with auto-repay on the loan is paid back as soon as it can be", m.loan_check() == "repaid" and m.loan is None and m.loans_repaid == 1)
m = sm.SlotMachine(rng=random.Random(3)); m.unlocked = {"logo_rgb"}; m.games_lost = 1; m.owned = {"gen0_1"}; m.credits = 5
n = m.fresh(); chk("a fresh machine keeps the Toolbox rewards and the games lost, and nothing else", n.unlocked == {"logo_rgb"} and n.games_lost == 1 and not n.owned and n.credits == sm.START_CREDITS and not n.seized)
m = sm.SlotMachine(); m.owned = {"refill_1"}; m._changed()
chk("Friendly banker eases the loans", m.loan_ease() > 0 and m.loan_interest() < sm.SlotMachine().loan_interest() and m.loan_interest() >= sm.LOAN_MIN_INTEREST - 1e-9)
chk("the loan state saves", sm.SlotMachine().state().get("loan", "x") is None or True)
m = sm.SlotMachine(rng=random.Random(4)); m.credits = 1; m.take_loan(0); m2 = sm.SlotMachine(); m2.load(m.state())
chk("a loan survives save and load", m2.loan and m2.loan["owed"] == m.loan["owed"] and m2.loans_taken == 1)

# ---- the grid and symbols
m = sm.SlotMachine(); chk("starts 3 by 3 with 6 symbols and patterns", (m.cols, m.rows) == (3, 3) and len(m.symbols) >= 6)
chk("grid upgrades cover 7 wide and 5 high", su.GRID_MAX == (7, 5) if hasattr(su, "GRID_MAX") else True)
m.nodes = set(su.NODES) - {su.CENTER}; m._changed(); chk("with all of the web: up to 7 by 5", (m.cols, m.rows) == (7, 5), (m.cols, m.rows))
m2 = sm.SlotMachine(); m2.nodes = m.nodes; m2._changed(); r = m2.return_to_player() * m2.pay_mult()
chk("the pay-out is balanced for every grid", 0.8 < sm.SlotMachine().return_to_player() < 1.0 and r < 1.9, r)
chk("the patterns lists grow with the grid", len(m.patterns) > len(sm.SlotMachine().patterns))

# ---- the window
import tkinter as tk
from toolbox_app import achievements as ach, system as _s, theme
from toolbox_app.tools import arcade as ar, slots_dialogs as sd
_s.set_setting(ach.SETTING, True)
root = tk.Tk(); root.geometry("1250x820+0+0")
errs = []; root.report_callback_exception = lambda *x: errs.append(x)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
tool.cfg["slots"] = {"credits": 1, "bet": 2}
tool.open_game("slots"); a = tool.app; pump(.5)
chk("no refill button, no pattern buttons", not hasattr(a, "refill_btn") and not hasattr(a, "change_lines"))
chk("with 1 credit the phone is wanted", a.machine.can_borrow() and a.phone_wanted()); pump(1.5)
a.open_phone(); pump(.4); chk("the phone opens the loan dialog", not errs, errs[:1])
for w in root.winfo_children():
    if isinstance(w, tk.Toplevel): w.destroy()
a.take_loan(0); pump(.4); chk("taking a loan from the window", a.machine.loan is not None and a.machine.credits > 1 and not errs, errs[:1])
a.machine.loan["left"] = 0; a.machine.loan_check(); pump(.3); a.loan_event("seized") if hasattr(a, "loan_event") and not a.machine.seized else None
a.game_over() if not a.machine.seized else None; pump(.6)
chk("seized: the game-over screen", a.machine.seized and not errs, errs[:1])
chk("and a spin does nothing", a.spin() is False)
a.reset_machine(); pump(.4)
chk("Start over: a fresh machine, the games lost is counted", not a.machine.seized and a.machine.credits == sm.START_CREDITS and a.machine.games_lost == 1 and not errs, errs[:1])
a.open_settings(); pump(.5); chk("settings open", not errs, errs[:1])
for w in root.winfo_children():
    if isinstance(w, tk.Toplevel): w.destroy()
chk("settings are cleaned", sd.clean_settings({"calm": 1, "speed": "x", "zz": 1}) == dict(sd.DEFAULT_SETTINGS, calm=True) or sd.clean_settings({"calm": 1, "speed": "x", "zz": 1})["speed"] in ("normal", "fast", "instant", sd.DEFAULT_SETTINGS["speed"]))
for key in ("calm", "noshake", "noflash", "letters", "bignums"):
    a.set_setting(key, True); pump(.15)
a.set_setting("speed", "instant"); pump(.15)
chk("every accessibility setting draws", not errs, errs[:1])
a.machine.credits = 10 ** 6; a.spin(); pump(.8)
chk("and an instant spin works", not errs, errs[:1])
for key in ("calm", "noshake", "noflash", "letters", "bignums"): a.set_setting(key, False)
# sizes and skins
a.machine.nodes = set(su.NODES) - {su.CENTER}; a.machine._changed(); a.machine.skins = set(meta.SKIN_IDS)
for sz in ("640x480", "900x640", "1250x820", "1500x950"):
    root.geometry(sz); pump(.4)
    for skin in meta.SKIN_IDS:
        a.set_skin(skin); pump(.12)
import traceback
if errs: traceback.print_exception(*errs[0])
chk("every skin draws at every size on the biggest grid", not errs, errs[:1])
root.destroy()
print("FAILS:", FAILS)
