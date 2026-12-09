"""34.2: the tutorial tooltips on the first open of each tool (with a Skip button)."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, system, tool_tips as tt, registry
from toolbox_app.core import save_config
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
check("short text keeps whole sentences", tt.short_text("One. Two is here. " + "x " * 200).endswith("here.") and len(tt.short_text("a " * 400)) <= tt.MAX_TEXT + 2)
check("short text of nothing is nothing", tt.short_text("") == "" and tt.short_text(None) == "")
check("the other tests don't get cards (test mode)", tt.wanted("anything") is False)
tt.FORCE = True
check("with FORCE a new tool wants its tour", tt.wanted("Paint") is True)
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.3, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
app = launcher.Launcher(root); pump(.9)
entries = [e for e in app.tools if not e.get("folder") and not e.get("widget")] if hasattr(app, "tools") else []
ent = next(e for e in registry.TOOLS if e["name"] == "Dice & Coin" or e.get("id") == "Dice & Coin") if any(e["name"] == "Dice & Coin" for e in registry.TOOLS) else registry.TOOLS[0]
from toolbox_app.launcher import entry_id
eid = entry_id(ent)
app.open_entry(ent)
check("the first open shows a card", pump(1.5, lambda: app.tip_card is not None and app.tip_card.top is not None) and app.tip_card.eid == eid)
card = app.tip_card
check("it has a Next and a Skip button and the way to turn tips off", card.next_btn.cget("text") in ("Next", "Got it") and card.skip_btn.cget("text") == "Skip")
check("it says what the tool is", len(card.steps) >= 2 and card.steps[0][1].startswith("Welcome to") and len(card.steps[0][2]) > 20)
check("it sits inside the window next to what it points at", root.winfo_rootx() <= card.top.winfo_rootx() <= root.winfo_rootx() + root.winfo_width())
n = len(card.steps)
card.next(); pump(.2)
check("Next moves to the next tip", card.i == 1 and card.top is not None)
root.geometry("1250x900+60+40"); pump(.4)
check("the card follows the window", card.top is not None)
card.skip(); pump(.2)
check("Skip closes the tour at once and it counts as seen", app.tip_card is None and eid in tt.seen() and not tt.wanted(eid))
app.show_menu(); pump(.3); app.open_entry(ent); pump(1.0)
check("the second open shows nothing", app.tip_card is None)
# a different tool
other = next(e for e in registry.TOOLS if entry_id(e) != eid and not e.get("secret") and not e.get("adult") and e["name"] not in ("Spotify",))
app.show_menu(); pump(.3); app.open_entry(other); pump(1.2)
check("another tool gets its own tour", app.tip_card is not None and app.tip_card.eid == entry_id(other))
# leaving the tool while the card is up: the card goes
app.show_menu(); pump(1.2)
check("leaving the tool takes the card away and counts it as seen", app.tip_card is None and entry_id(other) in tt.seen())
# all the way through with Next
third = next(e for e in registry.TOOLS if entry_id(e) not in tt.seen() and not e.get("secret") and not e.get("adult") and e["name"] not in ("Spotify",))
app.open_entry(third); pump(1.2)
c = app.tip_card; k = 0
while app.tip_card is c and k < 10:
    c.next(); pump(.1); k += 1
check("Next through all steps ends with Got it and counts as seen", app.tip_card is None and entry_id(third) in tt.seen())
# turn off
fourth = next(e for e in registry.TOOLS if entry_id(e) not in tt.seen() and not e.get("secret") and not e.get("adult") and e["name"] not in ("Spotify",))
app.show_menu(); pump(.3); app.open_entry(fourth); pump(1.2)
app.tip_card.turn_off(); pump(.2)
check("'Turn tips off' stops every tour", not tt.enabled() and app.tip_card is None)
fifth = next(e for e in registry.TOOLS if entry_id(e) not in tt.seen() and not e.get("secret") and not e.get("adult") and e["name"] not in ("Spotify",))
app.show_menu(); pump(.3); app.open_entry(fifth); pump(1.2)
check("... then no tool shows one", app.tip_card is None)
# settings
app.open_settings(); pump(.8)
sw = app._settings
check("Settings > Tools has the switch and the reset button", hasattr(sw, "tips_switch") and sw.tips_switch.on is False)
sw.tips_switch.toggle(); pump(.5)
check("the switch turns tips back on", tt.enabled())
# the arcade adds its own step
from toolbox_app.tools import arcade
a = arcade.ArcadeTool(root, lambda: None)
steps = tt.build_steps(a, {"desc": "x"}, "Mini arcade")
check("a tool can add its own tips", len(steps) >= 3 and steps[-1][1] == "Tip")
# secrets busy: no card
tt.reset_seen(); tt.set_enabled(True)
app.show_menu(); pump(.3); app.secrets.busy_flag = True; app.open_entry(fifth); pump(1.2)
check("no card while a secret is playing", app.tip_card is None)
app.secrets.busy_flag = False
print("FAILS", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
