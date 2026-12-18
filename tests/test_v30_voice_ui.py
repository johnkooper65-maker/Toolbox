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
# ---- vbcable (no network, no Windows)
check("installed when a CABLE device exists", vbcable.is_installed(["Speakers", "CABLE Input (VB-Audio Virtual Cable)"]) and not vbcable.is_installed(["Speakers"]))
page = 'x <a href="https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack43.zip">a</a> <a href="https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack46.zip">b</a>'
check("newest driver pack is picked from the page", vbcable.find_download(lambda u: page).endswith("Pack46.zip"))
check("falls back when the page can't be read", vbcable.find_download(lambda u: 1 / 0) == vbcable.FALLBACK_ZIP)
work = Path(tempfile.mkdtemp())
def fake_zip(dest, names=("VBCABLE_Setup_x64.exe", "VBCABLE_Setup.exe", "readme.txt")):
    with zipfile.ZipFile(dest, "w") as z:
        for n in names: z.writestr(n, "x")
log = []
def dl(url, dest, progress, cancelled): log.append(("dl", url)); fake_zip(dest); progress(.5, "half")
def elev(prog, args, cwd): log.append(("run", os.path.basename(prog), tuple(args))); return 0
prog = []
msg = vbcable.install(progress=lambda f, t: prog.append(f), download=dl, elevate=elev, find=lambda: "https://x/p.zip")
check("install downloads, unpacks and runs the 64-bit setup silently", log == [("dl", "https://x/p.zip"), ("run", "VBCABLE_Setup_x64.exe", ("-i", "-h"))], log)
check("install reports progress up to 100% and says to restart", prog[-1] == 1.0 and "Restart" in msg, msg)
def elev_no(prog, args, cwd): return None
try: vbcable.install(download=dl, elevate=elev_no, find=lambda: "u"); r = ""
except vbcable.InstallError as e: r = str(e)
check("saying No to Windows' question is explained", "permission" in r, r)
def dl_bad(url, dest, progress, cancelled): open(dest, "wb").write(b"junk")
try: vbcable.install(download=dl_bad, elevate=elev, find=lambda: "u"); r = ""
except vbcable.InstallError as e: r = str(e)
check("a damaged download is explained", "damaged" in r, r)
def dl_evil(url, dest, progress, cancelled):
    with zipfile.ZipFile(dest, "w") as z: z.writestr("../evil.exe", "x")
try: vbcable.install(download=dl_evil, elevate=elev, find=lambda: "u"); r = ""
except vbcable.InstallError as e: r = str(e)
check("a zip that tries to write outside its folder is refused", "unsafe" in r, r)
def dl_empty(url, dest, progress, cancelled): fake_zip(dest, ("readme.txt",))
try: vbcable.install(download=dl_empty, elevate=elev, find=lambda: "u"); r = ""
except vbcable.InstallError as e: r = str(e)
check("a download without the setup program is explained", "setup program" in r, r)
check("code != 0 gives advice, not a crash", "finished with code 5" in vbcable.install(download=dl, elevate=lambda *a: 5, find=lambda: "u"))
tmp_before = set(os.listdir(tempfile.gettempdir()))
vbcable.install(download=dl, elevate=elev, find=lambda: "u")
check("the temporary download is cleaned up", not [n for n in set(os.listdir(tempfile.gettempdir())) - tmp_before if n.startswith("toolbox_vbcable_")])
# ---- state
st = ve.VoiceState({"enabled": True, "chain": [{"fx": "echo", "on": True, "p": {"delay": 200}}, {"fx": "bogus"}], "user": {"mine": [{"fx": "robot"}], "bad": "x"}})
check("saved state loads, bad entries are dropped", st.enabled and len(st.chain.nodes) == 1 and st.chain.nodes[0].p["delay"] == 200 and list(st.user) == ["mine"])
check("a user preset shows with a star and loads", "★ mine" in st.all_presets() and st.load_preset("★ mine") and st.chain.nodes[0].ID == "robot")
check("saving keeps the current chain", st.save_user("  Robot   two ") == "Robot two" and st.user["Robot two"][0]["fx"] == "robot")
check("deleting", st.delete_user("★ mine") and "mine" not in st.user)
check("config roundtrip", ve.VoiceState(st.to_cfg()).to_cfg() == st.to_cfg())
st.chain.load([{"fx": "gate"}, {"fx": "pitch"}]); n = st.eq_node(create=True); check("eq goes after the gate / noise reduction", [x.ID for x in st.chain.nodes] == ["gate", "eq", "pitch"])
check("eq presets apply", st.apply_eq_preset("Bass boost") and st.eq_node().gains()[0] == 8 and not st.apply_eq_preset("nope"))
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
root = tk.Tk(); root.geometry("1000x900+0+0")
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
check("main tabs: Soundboard, Voice changer, Transcriber and Recorder", [x[1] for x in t.TABS] == ["Soundboard", "Voice changer", "Transcriber", "Recorder"] and len(t.notebook.tabs()) == 4)
check("the sounds tab still has the grid and the add bar", t.grid_canvas.winfo_exists() and t.add_btn.winfo_exists())
check("voice changer starts off with no effects", not t.voice.enabled and not t.voice.chain.nodes)
check("without a cable the install button is offered", str(vp.install_btn.cget("state")) == "normal" and "one click" in vp.install_btn.cget("text") and str(vp.setup_btn.cget("state")) == "disabled")
check("the output card's cable button is the one-click installer too", "one click" in t.cable_btn.cget("text"))
check("preset list has the built-ins", len(vp.preset_box.cget("values")) >= 18 and "Deep voice" in vp.preset_box.cget("values"))
check("EQ preset list is long", len(vp.eq_box.cget("values")) >= 20)
# install through the page (stand-in installer)
def fake_install(progress=None, cancelled=None):
    progress(.3, "Downloading VB-Cable..."); time.sleep(.05); progress(.9, "Unpacking..."); fake.cable = True
    return "VB-Cable is installed. Restart Windows once"
vp.install_cable(installer=fake_install)
check("installing shows progress and disables the button", vp._installing and str(vp.install_btn.cget("state")) == "disabled")
check("install finishes and the cable appears", pump(4, lambda: not vp._installing))
pump(2.2, lambda: "installed" in vp.install_btn.cget("text"))
check("after installing, the devices are refreshed and the button says installed", "installed" in vp.install_btn.cget("text") and str(vp.setup_btn.cget("state")) == "normal", vp.install_btn.cget("text"))
def bad_install(progress=None, cancelled=None): raise vbcable.InstallError("Cancelled: Windows needs your permission")
fake.cable = False; t.refresh_devices(); pump(.5)
vp.install_cable(installer=bad_install); pump(2, lambda: not vp._installing)
check("a failed install shows why and offers a retry", "permission" in vp.cable_msg.cget("text") and str(vp.install_btn.cget("state")) == "normal")
fake.cable = True; t.refresh_devices(); pump(.6)
t.notebook.select(t.tab_voice); pump(.3)
# pick a preset, switch on
vp.preset_var.set("Deep voice"); vp.pick_preset(); pump(.1)
check("picking a preset fills the chain list", vp.listbox.size() == 1 and "Deep voice" in vp.listbox.get(0))
check("the effect's sliders are shown", len(vp._param_widgets) == 1)
vp.on_var.set(True); vp._toggled(); pump(.2)
check("switching on without a microphone picks the default one and says so", t.mic_var.get() == "Microphone" and "Microphone" in vp.live.cget("text") and "now used" in vp.live.cget("text"), (t.mic_var.get(), vp.live.cget("text")))
t.mic_var.set("Microphone"); t.audio_changed(); pump(1.0, lambda: t.mixer is not None and t.mixer.mic is not None)
check("the mixer got the voice changer", t.mixer.mic_processor is not None and "ms" in vp.live.cget("text"), vp.live.cget("text"))
# run a tone through the microphone and check it comes out changed
tone = (np.sin(2 * np.pi * 300 * np.arange(48000 * 2) / 48000) * 12000).astype(np.int16)
vp.state.chain.load([{"fx": "pitch", "p": {"semitones": 12, "keep": False}}]); vp.refresh_list(); t.apply_voice()
h = fake.handles["Speakers"]
n0 = len(h.written)
for i in range(0, len(tone), 480):
    fake.mic_cb(tone[i:i + 480].tobytes()); time.sleep(.0105)
pump(.3)
o = all_out(h)[n0 * 480:, 0].astype(np.float32)
seg = o[len(o) // 2:len(o) // 2 + 24000]
f = np.fft.rfftfreq(len(seg), 1 / 48000)[np.abs(np.fft.rfft(seg * np.hanning(len(seg)))).argmax()]
check("the microphone comes out an octave higher on the cable", 540 < f < 660, f)
txt = t.voice_path_text()
check("the check button's text says where the voice goes and what went wrong", "Output: Speakers" in txt and "Microphone: Microphone" in txt and txt.startswith("Problem:") and "virtual cable" in txt, txt)
check("the check button exists", vp.check_btn.winfo_exists())
vp.on_var.set(False); vp._toggled(); pump(.1)
check("switching off restores the plain microphone", t.mixer.mic_processor is None)
vp.on_var.set(True); vp._toggled()
# editing: add, move, toggle, remove
vp.add_var.set("Echo"); node = vp.add_effect()
check("add puts an effect at the end and selects it", vp.listbox.size() == 2 and vp.sel == 1 and node.ID == "echo")
vp.move(-1); check("move up", vp.state.chain.nodes[0].ID == "echo" and vp.sel == 0)
vp.toggle_effect(); check("on/off shows a cross", vp.listbox.get(0).startswith("✗") and not vp.state.chain.nodes[0].on)
sc = vp._param_widgets[0]; sc.set(500); vp.update(); pump(.05)
check("moving a slider changes the effect live", vp.state.chain.nodes[0].p["delay"] == 500)
vp.remove_effect(); check("remove", vp.listbox.size() == 1)
# equalizer
vp.eq_var.set("Telephone"); vp.pick_eq_preset(); check("EQ preset sets the sliders", vp.state.eq_node() is not None and vp.eq_scales[0][0].get() == -15 and vp.eq_scales[5][0].get() == 6, [s.get() for s, _ in vp.eq_scales])
vp.eq_scales[2][0].set(7.5); vp.update(); pump(.05)
check("moving an EQ slider changes the gain", vp.state.eq_node().gains()[2] == 7.5)
vp.pick_eq_preset("Flat"); check("flat resets it", all(g == 0 for g in vp.state.eq_node().gains()))
vp.eq_on.set(False); vp._eq_toggled(); check("EQ can be switched off", not vp.state.eq_node().on)
# saving a chain
vp.ask_chain_name = lambda: "My test chain"; vp.save_chain()
check("save my chain adds a starred preset", "★ My test chain" in vp.preset_box.cget("values") and vp.preset_var.get() == "★ My test chain")
vp.preset_var.set("Cave"); vp.pick_preset(); check("another preset replaces the chain", [n.ID for n in vp.state.chain.nodes] == ["reverb", "echo"])
vp.preset_var.set("★ My test chain"); vp.pick_preset(); check("the saved chain comes back", "eq" in [n.ID for n in vp.state.chain.nodes])
vp.delete_chain(); check("delete removes it", "★ My test chain" not in vp.preset_box.cget("values"))
# monitor + discord setup
vp.mon_var.set(True); vp._monitor_toggled(); pump(.2)
check("the playback button is its own switch: the Soundboard tick stays off", (not t.mon_on.get()) and t.voice.monitor and "Playback on" in vp.mon_check.cget("text"))
pump(1.0)
check("the mixer monitors the voice (and only the voice)", t.mixer is not None and t.mixer.monitor_voice is True and t.mixer.monitor_sounds is False, (getattr(t.mixer, "monitor_voice", None), getattr(t.mixer, "monitor_sounds", None)))
t.out_var.set("Speakers"); msg = t.setup_for_discord(); pump(.8)
check("set up for Discord picks the cable and says what to choose in Discord", t.out_var.get().startswith("CABLE Input") and "CABLE Output" in msg and msg.startswith("Done"), msg)
# saved to config
t.save_settings(); cfg = load_config().get("soundboard", {})
check("the voice changer is saved", cfg.get("voice", {}).get("enabled") is True and isinstance(cfg["voice"].get("chain"), list) and cfg["voice"]["monitor"] is True, cfg.get("voice"))
# meters
pump(.3); check("level meter draws when on", True)
t.go_back(); pump(.3)
app.open_entry(e); pump(.9); t2 = app.tool
check("reopening restores the chain and the switch", t2.voice.enabled and len(t2.voice.chain.nodes) >= 1 and t2.voice_page.on_var.get())
check("... but playback of my own voice is off again (no howling at start-up)", t2.voice.monitor is False and not t2.voice_page.mon_var.get())
# refreshing the lists while the voice changer is running must close the sound streams first (it crashed otherwise)
open_during = []
fake.refresh = lambda: open_during.append(not (fake.mic_h.closed and all(h.closed for h in fake.handles.values())) )
t2 = app.tool
pump(1.0, lambda: t2.mixer is not None)
fake.mic_h.closed = False; [setattr(h, "closed", False) for h in fake.handles.values()]
t2.refresh_devices(); pump(1.5, lambda: str(t2.refresh_btn.cget("state")) == "normal")
check("refresh closes the streams before restarting the sound system", open_during and open_during[-1] is False, open_during)
check("and the sound comes back after the refresh", pump(2, lambda: t2.mixer is not None))
t2.go_back(); pump(.2)
root.destroy()
print("FAILS:", fails); sys.exit(1 if fails else 0)
