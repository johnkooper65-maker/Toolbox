import os, sys, tempfile, time, wave, shutil, zipfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
import tkinter as tk
from pathlib import Path
from toolbox_app import soundboard_engine as se, audio_engine as ae, launcher, killswitch as ks, vbcable, voice_engine as ve
from toolbox_app.registry import TOOLS
from toolbox_app.core import load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
work = Path(tempfile.mkdtemp())

from toolbox_app import soundboard_engine as se2
# ---- the tool
from toolbox_app.tools import soundboard as sbt
class Handle:
    def __init__(self): self.closed = False; self.written = []
    def write(self, b): self.written.append(b)
    def close(self): self.closed = True
class Fake:
    def __init__(self, cable=True):
        self.out_dev = ae.Device(1, "CABLE Input (VB-Audio Virtual Cable)", 2, 48000)
        self.spk = ae.Device(2, "Speakers", 2, 48000)
        self.mic = ae.Device(10, "Microphone", 1, 48000)
        self.handles = {}; self.mic_cb = None; self.mic_h = Handle(); self.cable = cable
    def outputs(self): return [self.spk, self.out_dev] if self.cable else [self.spk]
    def inputs(self): return [self.mic]
    def default_output(self): return self.spk
    def refresh(self): pass
    def close(self): pass
    def open_playback(self, dev, frames): h = Handle(); self.handles[dev.name] = h; return h
    def open_capture(self, dev, cb, frames): self.mic_cb = cb; return self.mic_h
def all_out(h): return np.frombuffer(b"".join(h.written), np.int16).reshape(-1, 2) if h.written else np.zeros((0, 2), np.int16)
fake = Fake(cable=False)
sbt.SoundboardTool.backend_factory = staticmethod(lambda: fake)
sbt.SoundboardTool.problem_check = staticmethod(lambda: "")
sbt.SoundboardTool.library_factory = staticmethod(lambda: se.Library(work / "lib"))

# ================================================================ the voice list: names, favourites, pictures (engine)
st = ve.VoiceState({"user": {"mine": [{"fx": "robot"}]}})
tiles = st.tiles()
check("one tile per voice, built-ins first then the person's own", [t["key"] for t in tiles][:3] == ["Normal (no change)", "Clean mic (gate + noise reduction)", "Podcast voice"] and tiles[-1]["key"] == "★ mine" and tiles[-1]["own"] and not tiles[0]["own"])
check("a tile shows the name without the star", tiles[-1]["name"] == "mine")
check("favourite: set, listed first, unset", st.set_fav("Robot", True) and st.tiles()[0]["key"] == "Robot" and st.tiles()[0]["fav"] and st.is_fav("Robot") and st.set_fav("Robot", False) and st.tiles()[0]["key"] == "Normal (no change)" and "Robot" not in st.meta)
check("two favourites keep their usual order", st.set_fav("Giant", True) and st.set_fav("Alien", True) and [t["key"] for t in st.tiles()[:2]] == ["Giant", "Alien"])
check("unknown voices can't be favourited", st.set_fav("No such", True) is False)
check("renaming a built-in only changes the shown name", st.rename("Robot", "  Beep   Boop ") == "Robot" and st.display_name("Robot") == "Beep Boop" and "Robot" in ve.VOICE_PRESETS)
check("an empty name brings the original back", st.rename("Robot", "") == "Robot" and st.display_name("Robot") == "Robot" and "Robot" not in st.meta)
st.set_fav("★ mine", True); st.set_picture("★ mine", "/x/p.png"); st.preset = "★ mine"
check("renaming your own voice renames it for real, keeping star, picture and selection", st.rename("★ mine", "better") == "★ better" and "better" in st.user and "mine" not in st.user and st.meta["★ better"] == {"fav": True, "picture": "/x/p.png"} and "★ mine" not in st.meta and st.preset == "★ better")
st.user["other"] = [{"fx": "echo"}]
check("a name that is taken, or empty, is refused for your own voices", st.rename("★ better", "other") is None and st.rename("★ better", "  ") is None and "better" in st.user)
check("renaming to the same name changes nothing", st.rename("★ better", "better") == "★ better")
check("pictures: set returns the one it replaced", st.set_picture("Giant", "/a.png") == "" and st.set_picture("Giant", "/b.png") == "/a.png" and st.set_picture("Giant", "") == "/b.png" and "picture" not in st.meta["Giant"])
st.set_picture("Giant", "/c.png"); st.delete_user("★ better")
check("deleting your voice drops its extras", "★ better" not in st.meta and "better" not in st.user)
back = ve.VoiceState(st.to_cfg())
check("favourites, names and pictures survive a save and load", back.meta == st.meta and back.is_fav("Giant") and back.meta["Giant"]["picture"] == "/c.png")
junk = ve.VoiceState({"meta": {"Giant": {"fav": "yes", "name": 5, "picture": 3}, "Ghost": {"fav": True}, "Alien": "x", "Robot": {"fav": True, "name": "  ok  ", "picture": "p" * 900}}})
check("bad saved extras are ignored, unknown voices dropped, long paths cut", list(junk.meta) == ["Robot"] and junk.meta["Robot"]["name"] == "ok" and len(junk.meta["Robot"]["picture"]) == 500, junk.meta)
check("a saved extra for a voice that no longer exists is dropped", "★ better" not in ve.VoiceState({"meta": {"★ better": {"fav": True}}}).meta)

# ================================================================ the Soundboard window
from toolbox_app.tools import voicegrid, voicepage
from PIL import Image
pics = tempfile.mkdtemp(); voicepage.VoicePage.picture_dir = os.path.join(pics, "voices")
asked = {"pic": None, "name": None, "yes": True}
voicepage.VoicePage.ask_picture = staticmethod(lambda **kw: asked["pic"])
voicepage.VoicePage.confirm = staticmethod(lambda *a, **kw: asked["yes"])
voicepage.VoicePage.ask_voice_name = lambda self, key: asked["name"]
root = tk.Tk(); root.geometry("1000x1000+0+0")
app = launcher.Launcher(root)
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
pump(.5)
e = [t for t in TOOLS if t.get("id", t["name"]) == "Soundboard"][0]
app.open_entry(e); pump(.9); t = app.tool; vp = t.voice_page
kids = [w for w in t.body.winfo_children()]
check("the two tabs are the first thing in the tool, at the top", kids[0] is t.notebook and [x[1] for x in t.TABS][:2] == ["Soundboard", "Voice changer"])
check("the output card now lives inside the Soundboard tab", str(t.out_box.winfo_parent()).startswith(str(t.tab_sounds)) and str(t.grid_canvas.winfo_parent()).startswith(str(t.tab_sounds)))
check("nothing of the soundboard sits outside the tabs", all(w is t.notebook for w in kids), kids)
check("the voice tab has its own device pickers sharing the Soundboard's choices", vp.out_box.cget("textvariable") == str(t.out_var) and vp.mic_box.cget("textvariable") == str(t.mic_var))
check("and they list the devices found", "Speakers" in vp.out_box.cget("values") and "Microphone" in vp.mic_box.cget("values"), vp.out_box.cget("values"))
t.notebook.select(t.tab_voice); pump(.5)
check("the voice grid shows every voice", len(vp.grid.tiles) == len(vp.state.all_presets()) and vp.state.preset in vp.grid.tiles and vp.grid.current == "Normal (no change)", (len(vp.grid.tiles), len(vp.state.all_presets())))
def click(key, star=False):
    x, y = vp.grid.tiles[key]
    vp.grid.event_generate("<Button-1>", x=x + (voicegrid.TILE_W - 10 if star else 20), y=y + (10 if star else 20)); pump(.1)
def click_tile_visible(key):
    vp.grid.yview_moveto(0); pump(.05)
    x, y = vp.grid.tiles[key]; top = vp.grid.canvasy(0)
    if y > top + vp.grid.winfo_height() - voicegrid.TILE_H:
        vp.grid.yview_moveto(max(0, (y - 10) / vp.grid._content_h)); pump(.1)
    return vp.grid.tiles[key]
click("Deep voice")
check("clicking a tile uses that voice", vp.state.preset == "Deep voice" and vp.preset_var.get() == "Deep voice" and vp.listbox.size() == 1 and vp.grid.current == "Deep voice")
click("Robot", star=True)
check("clicking a star makes it a favourite and moves it to the front", vp.state.is_fav("Robot") and vp.grid.items[0]["key"] == "Robot" and vp.state.preset == "Deep voice")
pump(.8)
check("the star is remembered in the saved settings", load_config().get("soundboard", {}).get("voice", {}).get("meta", {}).get("Robot") == {"fav": True}, load_config().get("soundboard", {}).get("voice"))
# menu actions
asked["name"] = "Beepy"; check("rename a built-in voice from the menu action", vp.rename_voice("Robot") and vp.state.display_name("Robot") == "Beepy" and any(i["name"] == "Beepy" for i in vp.grid.items))
asked["name"] = None; check("cancelling the name dialog changes nothing", vp.rename_voice("Robot") is False and vp.state.display_name("Robot") == "Beepy")
src = os.path.join(pics, "me.png"); Image.new("RGB", (400, 200), (200, 30, 30)).save(src)
asked["pic"] = src
check("a picture can be chosen for a voice", vp.change_picture("Robot") and os.path.isfile(vp.state.meta["Robot"]["picture"]) and os.path.dirname(vp.state.meta["Robot"]["picture"]) == vp.picture_dir)
im = Image.open(vp.state.meta["Robot"]["picture"]); check("the saved picture is a small square copy", im.size == (voicegrid.PICTURE_SIDE,) * 2)
os.remove(src); pump(.2); vp.refresh_grid(); check("it keeps working after the original is gone", os.path.isfile(vp.state.meta["Robot"]["picture"]) and "Robot" in vp.grid.tiles)
pic1 = vp.state.meta["Robot"]["picture"]; Image.new("RGB", (50, 50), (0, 0, 255)).save(src)
vp.change_picture("Robot"); check("choosing another picture deletes the old copy", pic1 != vp.state.meta["Robot"]["picture"] and not os.path.exists(pic1))
open(src, "wb").write(b"not a picture"); vp.change_picture("Giant")
check("a file that isn't a picture is refused with a message", "Giant" not in vp.state.meta and "picture" in vp.live.cget("text"), vp.live.cget("text"))
asked["pic"] = None; check("cancelling the picture dialog changes nothing", vp.change_picture("Giant") is False)
vp.clear_picture("Robot"); check("going back to the drawn picture deletes the file", "picture" not in vp.state.meta.get("Robot", {}) and not os.listdir(vp.picture_dir))
# the drawn pictures
a, b = voicegrid.cover("Robot"), voicegrid.cover("Cave")
check("each voice has its own drawn picture, the same every time", a.tobytes() != b.tobytes() and voicegrid.cover("Robot") is a and a.size == (voicegrid.TILE_W, voicegrid.PIC_H))
# your own voices
vp.ask_chain_name = lambda: "Mine one"
vp.preset_var.set("Cave"); vp.pick_preset(); vp.save_chain()
check("saving a chain adds a tile for it, selected", "★ Mine one" in vp.grid.tiles and vp.grid.current == "★ Mine one" and vp.grid.items[-1]["own"])
asked["name"] = "Mine two"; check("your own voice can be renamed", vp.rename_voice("★ Mine one") and "★ Mine two" in vp.grid.tiles and "★ Mine one" not in vp.grid.tiles and vp.preset_var.get() == "★ Mine two")
asked["pic"] = os.path.join(pics, "me.png"); Image.new("RGB", (60, 60), (0, 200, 0)).save(asked["pic"]); vp.change_picture("★ Mine two"); mine_pic = vp.state.meta["★ Mine two"]["picture"]
asked["yes"] = False; check("deleting asks first", vp.delete_voice("★ Mine two") is False and "Mine two" in vp.state.user)
asked["yes"] = True; check("deleting removes the voice, its tile and its picture", vp.delete_voice("★ Mine two") and "★ Mine two" not in vp.grid.tiles and not os.path.exists(mine_pic) and vp.preset_var.get() == "Normal (no change)")
check("built-in voices can't be deleted", vp.delete_voice("Robot") is False and "Robot" in vp.grid.tiles)
vp.ask_chain_name = lambda: "Old way"; vp.preset_var.set("Giant"); vp.pick_preset(); vp.save_chain(); vp.delete_chain()
check("the old Delete button still works and the grid follows", "★ Old way" not in vp.grid.tiles and "Old way" not in vp.state.user)
# the right-click menu
built = []
import toolbox_app.tools.voicepage as vpm
vpm.popup = lambda menu, x, y: built.append([menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) == "command"])
vp.open_menu("Giant", 5, 5); vp.state.save_user("Tmp"); vp.open_menu("★ Tmp", 5, 5); vp.state.set_picture("Robot", "x"); vp.open_menu("Robot", 5, 5)
check("the menu offers use, favourite, rename, picture; delete only for your own; reset picture only when there is one",
      built[0] == ["Use this voice", "Add to favorites ★", "Rename...", "Change picture..."] and "Delete this voice..." in built[1] and "Go back to the drawn picture" in built[2] and "Delete this voice..." not in built[2], built)
vp.state.set_picture("Robot", ""); vp.state.delete_user("★ Tmp")
# a right-click really reaches the menu
seen = []; vp.grid.on_menu = lambda k, x, y: seen.append(k)
x, y = vp.grid.tiles["Giant"]; vp.grid.event_generate("<Button-3>", x=x + 30, y=y + 30); pump(.1)
check("right-clicking a tile reaches the menu for that voice", seen == ["Giant"], seen)
# many voices scroll
for i in range(30): vp.state.user["V%02d" % i] = [{"fx": "echo"}]
vp.refresh_grid(); pump(.2)
check("many voices make the grid scroll", vp.grid._content_h > vp.grid.winfo_height() and vp.grid.scroll_by(3) is True)
# the saved state restores
st2 = ve.VoiceState(vp.state.to_cfg()); check("the saved voice list restores with its extras", st2.is_fav("Robot") and st2.display_name("Robot") == "Beepy")
app.show_menu(); pump(.3)
root.destroy()
print("FAILS:", fails); sys.exit(1 if fails else 0)
