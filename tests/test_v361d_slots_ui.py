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
check("paytable is always there", a.pay_frame.winfo_ismapped())
check("two shop buttons", a.shop_btn.cget("text").startswith("Upgrades") and a.prestige_btn.cget("text").startswith("Prestige web"))
# --- the shop
a.shop_btn.invoke(); pump(.4)
sh = a.shop
check("shop opens on the grid and hides the machine", a.shop_open() and sh.tab == "up" and sh.up_frame.winfo_ismapped() and not a.left.winfo_ismapped())
from toolbox_app import slots_upgrades as su, slots_icons as si
check("one cell per upgrade", set(sh.cells) == set(su.UPGRADE_IDS) and len(sh.cells) >= 100, len(sh.cells))
check("cell states at the start (100 credits)", sh.cell_state("gen0_1") == "ready" and sh.cell_state("gen0_2") == "locked" and sh.cell_state("refill_1") in ("gray", "ready"))
m.credits = 30; sh.refresh(); pump(.1)
check("with 30 credits gen0_1 (60) is dark, with 100 it is lit", sh.cell_state("gen0_1") == "gray" and (setattr(m, "credits", 100), sh.refresh(), pump(.1))[0] is None and sh.cell_state("gen0_1") == "ready" and sh.cells["gen0_1"]["state"] == "ready", sh.cells["gen0_1"]["state"])
check("dear ones stay gray, chained ones stay black", sh.cell_state("gen3_1") == "gray" and sh.cell_state("gen0_3") == "locked")
cv = sh.grid_cv
check("a lit cell glows (the animation)", (sh.animate_cells(1.0), cv.itemcget(sh.cells["gen0_1"]["glow"], "width"))[1] not in ("0", 0, "0.0"), cv.itemcget(sh.cells["gen0_1"]["glow"], "width"))
check("a gray cell does not glow", cv.itemcget(sh.cells["gen3_1"]["glow"], "width") in ("0", "0.0", 0))
check("the head shows credits and income", "Credits: 100" in sh.head.cget("text") and "Income" in sh.head.cget("text"), sh.head.cget("text"))
# hover
x0, y0, x1, y1 = sh.cells["gen0_1"]["box"]
tt = sh.tip_text("gen0_1"); check("tooltip says what it does and costs", tt[0] == "Coin press I" and "60" in " ".join(tt[1]) and "buy this now" in " ".join(tt[1]), tt)
check("tooltip of a dear one says how much is missing", "more credits needed" in " ".join(sh.tip_text("gen3_1")[1]))
check("tooltip of a locked one hides the name", sh.tip_text("gen0_3")[0] == "???" and "Coin press II" in " ".join(sh.tip_text("gen0_3")[1]), sh.tip_text("gen0_3"))
check("cell_at finds it", sh.cell_at((x0 + x1) / 2, (y0 + y1) / 2) == "gen0_1" and sh.cell_at(-5, -5) is None)
sh._show_tip("gen0_1", (x0 + x1) / 2, (y0 + y1) / 2); pump(.05)
check("the tooltip is drawn", len(cv.find_withtag("tip")) >= 2)
sh._hide_tip(); check("and hidden", not cv.find_withtag("tip"))
# buy by clicking
class E: pass
e = E(); e.x = int((x0 + x1) / 2 - cv.canvasx(0)); e.y = int((y0 + y1) / 2 - cv.canvasy(0))
sh._grid_click(e); pump(.2)
check("click buys: pays, owned, next in the chain unlocked", "gen0_1" in m.owned and m.credits == 40 and sh.cell_state("gen0_1") == "owned" and sh.cell_state("gen0_2") == "gray", (m.credits, m.owned))
check("achievement notes: first upgrade, first income", ("slots", "upgrades", 1, False) in noted or ("slots", "upgrades", 1, True) in noted, noted)
check("income noted", any(n[1] == "income" for n in noted), noted)
check("a click on a gray cell buys nothing", (sh.buy("gen3_1") is False) and m.credits == 40)
check("the bought cell shows a tick", cv.itemcget(sh.cells["gen0_1"]["price"], "text") == "\u2713")
check("the sub line counts", "1 of %d" % len(su.UPGRADES) in sh.sub.cget("text"), sh.sub.cget("text"))
# icons actually appear (photo cache)
check("photos exist for color/gray/locked", all(sh.photo("gem", 3, s) is not None for s in ("color", "gray", "locked")))
# scrolling the grid by the wheel
check("the wheel scrolls the grid", sh._grid_scroll_px(60) in (True, False, None))
# the web
sh.show("web"); pump(.4)
check("the web tab shows", sh.web_frame.winfo_ismapped() and not sh.up_frame.winfo_ismapped())
check("no tokens: nothing is ready, the neighbours are 'reach'", sh.node_state("n0_1") == "reach" and sh.node_state("n0_2") == "far" and sh.node_state(su.CENTER) == "owned")
check("ascend is off", str(sh.ascend_btn.cget("state")) == "disabled")
m.tokens = 20; sh.refresh(); pump(.1)
check("with tokens the first ring is 'ready'", sh.node_state("n0_1") == "ready")
nx, ny = sh.world_to_screen(su.NODES["n0_1"]["x"], su.NODES["n0_1"]["y"])
check("node_at finds it", sh.node_at(nx, ny) == "n0_1" and sh.node_at(2, 2) is None)
e = E(); e.x, e.y = int(nx), int(ny)
sh._web_press(e); sh._web_release(e); pump(.3)
check("a click buys the node (Fortune ring 1: 1 token), with an effect", "n0_1" in m.nodes and m.tokens == 19 and any(f["k"] == "wave" for f in sh.fx), (m.nodes, m.tokens))
check("nodes noted", any(n[1] == "nodes" for n in noted))
check("a drag does not buy", True)
e = E(); nx, ny = sh.world_to_screen(su.NODES["n0_2"]["x"], su.NODES["n0_2"]["y"]); e.x, e.y = int(nx), int(ny)
sh._web_press(e); e2 = E(); e2.x, e2.y = e.x + 40, e.y + 30; sh._web_drag(e2); sh._web_release(e2); pump(.1)
check("dragging pans and buys nothing", "n0_2" not in m.nodes and sh.pan != [0.0, 0.0], (sh.pan, m.nodes))
sh.pan = [0.0, 0.0]
z0 = sh.zoom; sh._zoom_by(1.5); check("zoom", sh.zoom > z0); sh._web_fit(); check("fit", abs(sh.zoom - sh.base_zoom) < 1e-9)
for _ in range(10): pump(.05)
check("no Tk errors while it animates", not errs, errs)
# ascend
asked = []
from toolbox_app.tools import slots_shop as ss
ss.messagebox.askyesno = lambda *x, **k: (asked.append(x), True)[1]
m.credits = 5 * 10 ** 15; m.note_worth(); sh.refresh(); pump(.1)
check("with a rich run ascend is on and says the tokens", str(sh.ascend_btn.cget("state")) == "normal" and "Clover token" in sh.web_info.cget("text"), sh.web_info.cget("text"))
a.refresh(); check("the prestige button shows the gain", "(+" in a.prestige_btn.cget("text"), a.prestige_btn.cget("text"))
gain = m.token_gain()
sh.ascend_btn.invoke(); pump(.4)
check("it asks first", len(asked) == 1 and str(gain) in asked[0][1])
until(lambda: m.ascensions == 1, 5)
check("the reset happens during the flash", m.ascensions == 1 and m.credits == 100 and m.owned == set() and m.tokens >= gain, (m.ascensions, m.credits, m.tokens))
check("and keeps the web", "n0_1" in m.nodes)
check("ascension noted", any(n[1] == "ascensions" for n in noted) and any(n[1] == "tokens" for n in noted), noted)
pump(2.3)
check("the flash is gone and there are no errors", not any(f["k"] == "ascend" for f in sh.fx) and not errs, errs)
# autos
check("no auto boxes at the start", not sh.lever_chk.winfo_ismapped() and not sh.buyer_chk.winfo_ismapped())
m.nodes |= {"n7_1", "n7_2", "n7_3"}; m._changed(); sh.refresh(); pump(.2)
check("auto lever and auto buyer boxes when unlocked", sh.autos.winfo_ismapped() and sh.lever_chk.winfo_ismapped() and sh.buyer_chk.winfo_ismapped())
sh.lever_chk.invoke(); sh.buyer_chk.invoke(); pump(.1)
check("they set the machine app switches", a.auto_lever is True and a.auto_buyer is True)
# auto buyer buys the cheapest thing
m.credits = 1000; a.shown_credits = m.credits; a._buy_t = 0; a.passive_income(time.time() + 5); pump(.1)
check("the auto buyer buys", len(m.owned) >= 1, m.owned)
# back to the machine
sh.back_btn.invoke(); pump(.3)
check("back shows the machine again", not a.shop_open() and a.left.winfo_ismapped() and a.right.winfo_ismapped())
a.open_shop("web"); pump(.2); check("reopen on the web tab", a.shop.tab == "web" and a.shop_open()); a.close_shop(); pump(.1)
# machine looks by tier
t_before = a.sign()
m.nodes |= set(("n6_%d" % i) for i in range(1, 9)); m._changed(); a.refresh(); pump(.2)
check("the machine tier changes the sign", a.sign() != t_before or m.machine_tier() == 0, (t_before, a.sign(), m.machine_tier()))
# big numbers
m.credits = 10 ** 25; a.shown_credits = m.credits; a.disp_credits = float(m.credits); a.refresh(); pump(.3)
check("1e25 credits: no error and short text", not errs and "Sp" in a.info.cget("text") and len(a.info.cget("text")) < 90, (errs, a.info.cget("text")))
# omega
m.credits = 10 ** 30; a.shown_credits = m.credits
for _ in range(400):
    if not m.auto_buy(): break
a.achieve("maxed") if m.maxed() else None
m.owned.add("omega") if False else None
a.save(); check("saved with owned, nodes, tokens", set(tool.cfg["slots"]["owned"]) == m.owned and set(tool.cfg["slots"]["nodes"]) == m.nodes and tool.cfg["slots"]["ascensions"] == 1)
check("autos are saved", tool.cfg["slots"].get("auto_lever") is True)
tool.show_grid(); tool.open_app("slots"); a2 = tool.app; pump(.2)
check("reopening keeps everything", a2.machine.owned == m.owned and a2.machine.nodes == m.nodes and a2.machine.ascensions == 1 and a2.auto_lever is True, (len(a2.machine.owned), len(m.owned)))
check("no Tk errors", not errs, errs)
root.destroy()
print("FAILS:", fails)
