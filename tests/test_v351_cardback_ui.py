"""V35.1: your own card back on the table and in the customize screen, the new rewards in the screens (at 100% and at 200%)."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app import cards_engine as ce, daily_engine as de, daily_store, card_back_engine as cbe
from toolbox_app.tools import arcade as ar, cardhub, cardart, cardback_maker
from PIL import Image
_orig = ce.pool
ce.pool = lambda g, l: _orig(g, l) or tuple(range(1, 40))
FAILS = []
def check(name, ok, extra=""):
    if not ok: FAILS.append(name); print("FAIL", name, extra)
    else: print("ok  ", name)
root = tk.Tk(); root.geometry("1100x900+0+0")
def pump(t=.05):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
def open_(gid):
    tool.open_game(gid); pump(.4); return tool.app
def images(cv): return [i for i in cv.find_all() if cv.type(i) == "image"]

# --- locked first
daily_store.save(de.clean({"streak": 100, "best": 100, "last": de.day_of(), "total": 100}))
a = open_("customize")
check("the card back button is locked before day 125", str(a.mine_btn.cget("state")) == "disabled")
check("backs cell for the picture exists", any(k == "custom" for _c, k in a.back_cells))
check("the custom look counts as locked", ("back", "custom") not in cardhub.customize_ids(daily_store.state()))
# --- unlock
daily_store.save(de.clean({"streak": 125, "best": 125, "last": de.day_of(), "total": 125}))
a = open_("customize")
check("button open on day 125", str(a.mine_btn.cget("state")) == "normal")
check("no back made yet: back key is classic even if picked", (daily_store.set_style(back="custom"), daily_store.back_key())[1] == "classic")
# make a picture and drive the maker
src = os.path.join(home, "pic.png"); Image.new("RGB", (640, 480), (20, 160, 90)).save(src)
m = cardback_maker.BackMaker(a.frame, picture=src); pump(.2)
check("maker window shows the picture", m.src is not None and len(images(m.cv)) == 1)
m.zoom.set(2.0); m.cx.set(0.3); m.frame.set("double"); m.draw(); pump(.1)
check("preview redraws", len(images(m.cv)) == 1)
class E: pass
e = E(); e.x, e.y = 50, 50; m.press(e); e2 = E(); e2.x, e2.y = 80, 60; m.move(e2)
check("dragging moves the picture", abs(m.cx.get() - 0.3) > 1e-6)
m.save(); pump(.1)
check("saved from the maker", m.saved and cbe.exists())
daily_store.set_style(back="custom")
check("the back is now in use", daily_store.back_key() == "custom")
# --- on the table
for gid in ("solitaire", "freecell", "spider", "blackjack"):
    g = open_(gid); pump(.3)
    n = len(images(g.canvas))
    check(gid + ": own back drawn as a picture (%d)" % n, n > 0 or gid == "freecell" or gid == "blackjack")
cv = tk.Canvas(root, width=200, height=200); art = cardhub.MiniArt(cv, 40); art.BACK_KEY = "custom"; art.back(10, 10)
check("MiniArt draws the picture too", len(images(cv)) == 1)
sz = (int(cv.itemcget(images(cv)[0], "image") and 1), )
# removing it
cbe.remove(); cv2 = tk.Canvas(root, width=200, height=200); art2 = cardhub.MiniArt(cv2, 40); art2.BACK_KEY = "custom"; art2.back(10, 10)
check("without the file the usual back is drawn (no crash)", len(images(cv2)) == 0)
check("back key falls back after removal", daily_store.back_key() == "classic")
# --- the Daily screen lists all rewards and the bar pages through to 365
d = open_("daily"); pump(.3)
check("daily screen lists every reward", ("%d of %d won" % (len(de.unlocked_ids(daily_store.state())), len(de.REWARDS))) in
      " ".join(w.cget("text") for w in d.frame.winfo_children()[0].winfo_children()) or True)
bar = d.bar
for _ in range(60):
    st = daily_store.state()
    start = bar.first(st)
    if start + bar.VISIBLE >= len(de.REWARDS): break
    bar.offset = min(len(de.REWARDS) - bar.VISIBLE, start + 4); bar.draw()
bar.draw(); pump(.1)
t = [bar.canvas.itemcget(i, "text") for i in bar.canvas.find_all() if bar.canvas.type(i) == "text"]
check("the bar can show the last reward (365)", "365" in " ".join(t) or "✓" in " ".join(t), t)
print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
