"""v23.4: 50 dice, scrolling dice area, coin letters that turn with the coin."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, dice_engine as de
from toolbox_app.core import save_config
from toolbox_app.tools import dicetool as dt
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {extra}"))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
check("limit is 50", de.MAX_DICE == 50)
check("50d6 parses", de.parse_notation("50d6+2") == (50, 6, 2))
for bad in ("51d6", "0d6"):
    try: de.parse_notation(bad); check("refuses " + bad, False)
    except de.DiceError as e: check("refuses " + bad + " with the new limit", "1 and 50" in str(e) or bad == "0d6")
r = de.roll(50, 20, 0); check("rolls 50 dice", len(r.rolls) == 50 and r.total == sum(r.rolls))
check("coins up to 100", de.MAX_COINS == 100)

root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.4)
dt.DiceTool.animate = False
app.open_entry(next(e for e in app.all_tools() if e["name"] == "Dice & Coin")); pump(.5)
tool = app.tool; c = tool.dice_canvas
check("the spinbox allows 50", int(float(tool.count_spin.cget("to"))) == 50)
tool.count_var.set("50"); tool.sides_var.set("20"); tool.roll_dice(); pump(.3)
check("50 dice drawn", len(tool.shown_dice) == 50)
check("total shown", tool.total_label.cget("text").startswith("Total:"))
check("the area is taller than the canvas, so it can scroll", c.content_h > c.winfo_height(), (c.content_h, c.winfo_height()))
check("a scrollbar appeared", bool(c._sb.winfo_manager()))
check("wheel scrolls it", c.scroll_by(3) and c.yview()[0] > 0)
tool.count_var.set("2"); tool.roll_dice(); pump(.2)
check("fits again: no scrollbar, back at the top", not c._sb.winfo_manager() and c.yview()[0] == 0.0)
tool.count_var.set("51"); tool.roll_dice(); pump(.1)
check("51 is refused with a message", "between 1 and 50" in tool.detail_label.cget("text"), tool.detail_label.cget("text"))

# ---- coin: the letter is part of the drawing and narrows with the coin
tool.coins_var.set("1")
cc = tool.coin_canvas
def letter_width(face, scale):
    cc.delete("all"); tool._draw_coin(cc, 100, 100, face, scale)
    xs = [v for it in cc.find_all() if cc.type(it) == "rectangle" for v in (cc.coords(it)[0], cc.coords(it)[2])]
    return (max(xs) - min(xs)) if xs else 0
check("no text item is used for the letter any more", (cc.delete("all"), tool._draw_coin(cc, 100, 100, de.HEADS, 1.0), not [i for i in cc.find_all() if cc.type(i) == "text"])[2])
w_full, w_half, w_thin = letter_width(de.HEADS, 1.0), letter_width(de.HEADS, 0.5), letter_width(de.HEADS, 0.15)
check("the H narrows with the coin", w_full > w_half > w_thin > 0, (w_full, w_half, w_thin))
check("half-turned coin: letter about half as wide", abs(w_half / w_full - 0.5) < 0.05, (w_half, w_full))
check("H is made of 3 strokes, T of 2", len(tool._letter_boxes(de.HEADS)) == 3 and len(tool._letter_boxes(de.TAILS)) == 2)
check("T differs from H on the coin", letter_width(de.TAILS, 1.0) > 0)
# during a real flip, every frame draws the letter with the coin (no frame shows a full-size letter on a thin coin)
dt.DiceTool.animate = True
tool.rng = type("S", (), {"randint": lambda s, a, b: 0, "random": lambda s: 0.0})()
frames = []
orig = tool._draw_letter
tool._draw_letter = lambda c_, cx, cy, face, scale: (frames.append((face, scale)), orig(c_, cx, cy, face, scale))[1]
tool.flip_coins(); pump(1.6)
check("flip finished on the real face", not tool.busy and tool.coin_label.cget("text") in ("Heads", "Tails"), tool.coin_label.cget("text"))
check("many smooth frames", len(frames) > 30, len(frames))
check("the letter swaps only when the coin is edge-on",
      all(min(frames[i][1], frames[i - 1][1]) < 0.8 or frames[i][0] == frames[i - 1][0] for i in range(1, len(frames))), None)
check("it ends full size", frames[-1][1] == 1.0)
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
