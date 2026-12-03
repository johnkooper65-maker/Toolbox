"""V31: tools that became tabs keep working under their old id; the Slideshow creator's tab tiles."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, registry
from toolbox_app.core import save_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x800+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
pump(.8)
check("the old id opens the Image tools on the contact sheet tab", app.open_by_id("Video Contact Sheet") is True and app._opened_tool.TITLE == "Image tools" and app._opened_tool.selected_tab_id() == "contactsheet")
app.show_menu(); pump(.3)
check("opening the old Slideshow creator id starts on the Slideshow tab of the Image tools", app.open_by_id("Slideshow Maker") and app._opened_tool.TITLE == "Image tools" and app._opened_tool.selected_tab_id() == "slideshow", app._opened_tool.selected_tab_id())
app.show_menu(); pump(.3)
names = [e["name"] for e in registry.expand_tab_entries(registry.TOOLS)]
check("as separate tiles the two tabs are listed, the old tool isn't", "Video Contact Sheet" in names and "Slideshow creator" in names)
check("the menu has no second Contact Sheet tool", sum(1 for e in registry.TOOLS if "Contact" in e["name"]) == 0)
check("an unknown id is still refused", app.open_by_id("No such tool") is False)
root.destroy(); print("FAILS:", fails); sys.exit(1 if fails else 0)
