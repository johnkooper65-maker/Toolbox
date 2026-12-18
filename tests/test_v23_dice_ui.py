"""v23: Dice & Coin tool end-to-end through the launcher (rolls, advantage, errors, history, animation, coins)."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks
from toolbox_app.core import save_config
from toolbox_app.tools import dicetool as dt

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

class Seq:
    def __init__(self, *vals): self.vals = list(vals)
    def randint(self, a, b): return self.vals.pop(0)

root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.4)

entry = next((e for e in app.all_tools() if e["name"] == "Dice & Coin"), None)
check("tool is in the menu", entry is not None)
check("tool has a description for the hover card", len(entry["desc"]) > 20)
dt.DiceTool.animate = False
app.open_entry(entry); pump(.4)
tool = app.tool
check("opened the DiceTool", isinstance(tool, dt.DiceTool))
check("tabs registered for the kill switch", set(tool._tab_frames) == {"dice", "physical", "coin"})

# ---- dice
tool.rng = Seq(3, 5)
tool.pick_sides(8); tool.count_var.set("2"); tool.mod_var.set("1"); pump(.05)
check("picked die is highlighted", str(tool.die_buttons[8].cget("bg")) == tool.pal["accent"] if tool.pal else True)
check("other dice are not highlighted", tool.die_buttons[6].cget("bg") != tool.die_buttons[8].cget("bg"))
tool.roll_dice(); pump(.05)
check("total shown", tool.total_label.cget("text") == "Total: 9", tool.total_label.cget("text"))
check("breakdown shown", "3 + 5 + 1" in tool.detail_label.cget("text"), tool.detail_label.cget("text"))
check("two dice drawn", len(tool.shown_dice) == 2)
check("history has the roll", tool.dice_log.size() == 1 and "2d8+1" in tool.dice_log.get(0))
check("advantage disabled for 2 dice", all(str(rb.cget("state")) == "disabled" for rb in tool.mode_buttons))

tool.count_var.set("1"); tool.mod_var.set("0"); tool.pick_sides(20); pump(.05)
check("advantage enabled for 1 die", all(str(rb.cget("state")) == "normal" for rb in tool.mode_buttons))
tool.mode_var.set("advantage"); tool.rng = Seq(4, 20); tool.roll_dice(); pump(.05)
check("advantage total", tool.total_label.cget("text") == "Total: 20")
check("natural 20 flagged", "Natural 20" in tool.detail_label.cget("text"), tool.detail_label.cget("text"))
check("dropped die drawn as not kept", [k for (_v, _s, k, _st) in tool.shown_dice] == [False, True], tool.shown_dice)
tool.mode_var.set("normal"); tool.rng = Seq(1); tool.roll_dice(); pump(.05)
check("natural 1 flagged", "Natural 1" in tool.detail_label.cget("text"))
check("history newest first", "1d20: 1" in tool.dice_log.get(0) and tool.dice_log.size() == 3)

tool.text_var.set("3d6+2"); tool.rng = Seq(2, 3, 4); tool.roll_from_text(); pump(.05)
check("typed roll sets the boxes", (tool.count_var.get(), tool.sides_var.get(), tool.mod_var.get()) == ("3", "6", "2"))
check("typed roll total", tool.total_label.cget("text") == "Total: 11")
check("d6 uses pips (6-sided)", all(s == 6 for (_v, s, _k, _st) in tool.shown_dice))
tool.text_var.set("nonsense"); tool.roll_from_text(); pump(.05)
check("bad text gives a friendly message, no crash", "like 2d6+3" in tool.detail_label.cget("text").lower() or "Type a roll" in tool.detail_label.cget("text"), tool.detail_label.cget("text"))
tool.count_var.set("99"); tool.roll_dice(); pump(.05)
check("too many dice -> message", "between 1 and 50" in tool.detail_label.cget("text"), tool.detail_label.cget("text"))
tool.count_var.set("abc"); tool.roll_dice(); pump(.05)
check("non-number -> message", "whole numbers" in tool.detail_label.cget("text"))
tool.count_var.set("1"); tool.sides_var.set("1"); tool.roll_dice(); pump(.05)
check("1-sided die refused", "sides" in tool.detail_label.cget("text"))
tool.sides_var.set("1000"); tool.rng = None; tool.roll_dice(); pump(.05)
check("d1000 works", tool.total_label.cget("text").startswith("Total: "))
tool.clear_dice_history(); check("history cleared", tool.dice_log.size() == 0)

# many dice wrap on a small canvas without crashing
tool.sides_var.set("6"); tool.count_var.set("20"); tool.roll_dice(); pump(.1)
check("20 dice drawn", len(tool.shown_dice) == 20)

# ---- coins
tool.rng = Seq(0, 1, 1)
tool.coins_var.set("3"); tool.flip_coins(); pump(.05)
check("coin result", tool.coin_label.cget("text") == "1 heads, 2 tails", tool.coin_label.cget("text"))
check("three coins drawn", len(tool.shown_coins) == 3)
check("tally counts", "1 heads" in tool.tally_label.cget("text") and "2 tails" in tool.tally_label.cget("text"))
tool.rng = Seq(1); tool.coins_var.set("1"); tool.flip_coins(); pump(.05)
check("single coin shows its side", tool.coin_label.cget("text") == "Tails")
check("tally keeps adding", "3 tails" in tool.tally_label.cget("text"))
check("coin history", tool.coin_log.size() == 2)
tool.reset_tally(); check("tally resets", "0 heads   0 tails" in tool.tally_label.cget("text"))
tool.coins_var.set("150"); tool.flip_coins(); pump(.05)
check("too many coins -> message", "between 1 and 100" in tool.coin_detail.cget("text"))
tool.coins_var.set("x"); tool.flip_coins(); pump(.05)
check("non-number coins -> message", "whole number" in tool.coin_detail.cget("text"))

# ---- animation (the real thing): finishes, ignores double clicks, history only once
dt.DiceTool.animate = True
tool.rng = Seq(5); tool.count_var.set("1"); tool.sides_var.set("6"); tool.mod_var.set("0"); tool.mode_var.set("normal")
tool.clear_dice_history()
tool.roll_dice(); tool.roll_dice(); pump(.05)
check("busy while tumbling, button disabled", tool.busy and str(tool.roll_btn.cget("state")) == "disabled")
pump(1.2)
check("animation finished with the real result", not tool.busy and tool.total_label.cget("text") == "Total: 5", tool.total_label.cget("text"))
check("double click rolled only once", tool.dice_log.size() == 1)
tool.rng = Seq(0); tool.coins_var.set("1"); tool.flip_coins(); pump(.05)
check("coin busy while flipping", tool.busy)
pump(1.6)
check("coin animation finished on the real face", not tool.busy and tool.coin_label.cget("text") == "Heads", tool.coin_label.cget("text"))
# leaving mid-animation must not raise
tool.rng = None; tool.roll_dice(); tool.alive = False; pump(.6)
check("leaving mid-animation is safe", True)

# theme change redraws without error
tool.alive = True; tool.busy = False
app.apply_theme(); pump(.2)
check("theme change ok", True)

print("\nFAILED: %s" % fails if fails else "\nALL OK")
root.destroy()
sys.exit(1 if fails else 0)
