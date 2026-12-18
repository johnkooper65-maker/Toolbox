"""Links reaching the launcher: argument parsing, long-link stash, routing to the Mod manager, settings switches, start-up watch."""
import os, sys, tempfile, time, threading
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, modmgr_v34 as mv, notify, shareopen, system, settings, apikeys
from toolbox_app.core import save_config
tmp = Path(tempfile.mkdtemp()); core.DATA_DIR = tmp / "data"; mv.data_dir = lambda: tmp / "data" / "v34"
save_config({"keys_prompt_done": True, "settings": {"intro": False}}); ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
check("--mod-link argument", shareopen.mod_link_arg(["m", "--mod-link", " nxm://a "]) == "nxm://a" and shareopen.mod_link_arg(["m"]) == "" and shareopen.mod_link_arg(["--mod-link"]) == "")
short = "nxm://stardewvalley/mods/1/files/2?key=a&expires=1"
check("short links travel as they are", launcher.stash_long_link(short) == short and not launcher._stash_path().exists())
long = "toolbox://modpack?c=" + "A" * 3000
tok = launcher.stash_long_link(long)
check("long links go through a file", tok == launcher.MODLINK_FILE and launcher._stash_path().read_text() == long)
check("the message to the running copy stays short", len("open:modlink:" + tok) < system.MAX_MESSAGE)
check("taking the stashed link returns it once", launcher.take_stashed_link() == long and launcher.take_stashed_link() == "" and not launcher._stash_path().exists())
check("a missing file gives nothing", launcher.take_stashed_link() == "")
check("nexus key is in the key list (optional)", any(k["cfg"] == "nexus_key" and k.get("optional") and k["secret"] for k in apikeys.KEYS))
root = tk.Tk(); root.geometry("1100x800+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
got = []
from toolbox_app.tools import modmanager as mm
mm.ModManagerTool.handle_link = lambda self, text: (got.append(text), "ok")[1]
check("opening a link opens the Mod manager and hands it over", app.open_mod_link(short) and got == [short])
check("open_by_id with modlink:", app.open_by_id("modlink:" + short) and got[-1] == short)
launcher.stash_long_link(long)
check("a stashed link is read when asked for", app.open_by_id("modlink:" + launcher.MODLINK_FILE) and got[-1] == long)
check("an empty stash does nothing", not app.open_by_id("modlink:" + launcher.MODLINK_FILE))
# switches
calls = []
mv.register_link = lambda scheme, *a, **k: (calls.append(("on", scheme)), True)[1]
mv.unregister_link = lambda scheme, *a, **k: (calls.append(("off", scheme)), True)[1]
check("turning a link switch on registers, off gives back", app.set_mod_link("nxm", True) and app.set_mod_link("ror2mm", False) and calls == [("on", "nxm"), ("off", "ror2mm")])
mv.register_link = lambda *a, **k: False
shown = []
launcher.messagebox.showinfo = lambda *a, **k: shown.append(a)
check("a failed change is explained", app.set_mod_link("nxm", True) is False and shown)
check("watch is on by default and can be turned off", app.mod_watch_enabled() and (app.set_mod_watch(False), not app.mod_watch_enabled())[1])
app.set_mod_watch(True)
# start-up watch
sent, ran = [], threading.Event()
mv.check_watched = lambda **k: [{"name": "Cool", "key": "x", "id": "1"}]
notify.send = lambda title, body="", **k: (sent.append((title, body)), ran.set())[0]
app.mod_watch_start(); check("start-up watch sends one notification", ran.wait(3) and sent[0][0] == "1 mod update found", sent)
sent.clear(); ran.clear(); app.set_mod_watch(False); app.mod_watch_start(); time.sleep(.3)
check("switched off: nothing is looked at", not sent)
# the settings page has the card
app.open_settings(); pump(.6); st = app._settings; st.show_page("tools"); pump(.3)
check("settings: a switch per link and one for the watch", set(st.mod_link_switches) == {"nxm", "ror2mm"} and st.mod_watch_switch is not None)
st.mod_watch_switch.toggle(); pump(.2)
check("toggling the watch switch is saved", app.mod_watch_enabled() is True)
print("ALL OK" if not fails else f"{len(fails)} FAILED: {fails}")
root.destroy(); sys.exit(1 if fails else 0)
