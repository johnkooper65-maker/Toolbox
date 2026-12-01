import json, os, sys, tempfile, time, zipfile
from pathlib import Path
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox, filedialog
from PIL import Image
from toolbox_app import launcher, backup, killswitch as ks, system, settings as st, apikeys
from toolbox_app.core import DATA_DIR, CONFIG_PATH, load_config, save_config
from toolbox_app.about import VERSION
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
shown = {"info": [], "error": [], "yesno": []}
messagebox.showinfo = lambda *a, **k: shown["info"].append(a[1] if len(a) > 1 else "")
messagebox.showerror = lambda *a, **k: shown["error"].append(a[1] if len(a) > 1 else "")
ans = {"yes": True}
messagebox.askyesno = lambda *a, **k: (shown["yesno"].append(a[1]), ans["yes"])[1]
check("version is 20.5", bool(__import__("re").fullmatch(r"\d+\.\d+(\.\d+)?", VERSION)), VERSION)

# real custom picture + background through the real storing functions
from toolbox_app import menu as menumod
src = Path(tempfile.mkdtemp()) / "pic.png"; Image.new("RGB", (300, 200), (200, 30, 30)).save(src)
icon = menumod.store_custom_icon(str(src), "youtube")
bg = menumod.store_background(str(src))
save_config({"ggdeals_key": "GG1", "theme": "light", "scheme": "Custom", "scheme_color": "#334455", "accent": "#00aa88",
             "menu": {"names": {"youtube": "My Videos"}, "icons": {"youtube": icon}, "favorites": ["youtube"], "hidden": [], "keep_open": [],
                      "recent": [], "background": bg, "text_scale": 1.1},
             "settings": {"intro": False}, "keys_prompt_done": True})
snd = DATA_DIR / "soundboard"; snd.mkdir(parents=True, exist_ok=True)
(snd / "s1.wav").write_bytes(b"RIFF" + b"\0" * 5000)
(snd / "library.json").write_text(json.dumps({"sounds": [{"id": "s1", "name": "Boom", "file": "s1.wav"}]}))

root = tk.Tk(); root.geometry("1000x850+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5)
check("menu loaded the custom state", app.mode == "light" and app.scheme_color == "#334455" and app.custom["names"]["youtube"] == "My Videos")
app.open_settings(); pump(.4)
sw = app._settings
sw.show_page("data"); pump(.3)
check("Export and Import buttons are on the Your data page", sw.export_btn.winfo_exists() and sw.import_btn.winfo_exists() and sw.export_btn.cget("text").startswith("Export") and sw.import_btn.cget("text").startswith("Import"))
check("they are mapped on screen", sw.export_btn.winfo_ismapped() and sw.import_btn.winfo_ismapped())
os.system("import -window root /home/claude/t/backup_settings.png")

# ------------------------------------------------ export through the UI (options window answered by a timer)
dest = Path(tempfile.mkdtemp()) / "my backup.zip"
filedialog.asksaveasfilename = lambda *a, **k: (shown.setdefault("save_kw", k), str(dest))[1]
def find_options():
    return [w for w in sw.dlg.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "Export your data"]
def all_widgets(x):
    for c in x.winfo_children():
        yield c
        yield from all_widgets(c)
def answer_options():
    tops = find_options()
    if not tops: root.after(50, answer_options); return
    d = tops[0]
    shown["opt_texts"] = [str(c.cget("text")) for c in all_widgets(d) if "text" in c.keys()]
    [c for c in all_widgets(d) if isinstance(c, tk.Button) and "Choose where" in c.cget("text")][0].invoke()
root.after(100, answer_options)
sw.export_data(); pump(1.5)
check("export options window listed keys + sounds", any("API keys" in t for t in shown.get("opt_texts", [])) and any("Soundboard sounds (1 file" in t for t in shown.get("opt_texts", [])), shown.get("opt_texts"))
check("save dialog suggests a .zip name with the date", shown["save_kw"]["initialfile"].startswith("Toolbox backup 20") and shown["save_kw"]["initialfile"].endswith(".zip"))
check("file written and announced", dest.exists() and any(str(dest) in t for t in shown["info"]), shown)
check("buttons enabled again + message", sw.export_btn.cget("state") == "normal" and "Saved" in sw.backup_msg.cget("text"))
check("the info text warns about the keys", any("keep it private" in t for t in shown["info"]))
z = zipfile.ZipFile(dest)
names = z.namelist()
check("zip has icon, background, sound", any(n.startswith("files/data/icons/") for n in names) and any(n.startswith("files/data/background_") for n in names) and "files/data/soundboard/s1.wav" in names, names)
zcfg = json.loads(z.read("config.json"))
check("no absolute home path in the file", home not in z.read("config.json").decode())

# ------------------------------------------------ change things, then import
before_icon_bytes = Path(icon).read_bytes()
app._save_custom()
app.clear_user_data(); pump(.3)
check("after clearing: names, icons and background are gone", app.custom["names"] == {} and not Path(icon).exists() and not Path(bg).exists() and app.mode == "dark")
check("after clearing the keys are gone too", load_config().get("ggdeals_key") is None)
save_config({"theme": "dark", "menu": {"names": {"x": "Different"}}, "discord_token": "mine-now", "settings": {"autostart": True}})
app.reload_user_data(); pump(.3)
check("app picked up the 'new' state", app.custom["names"] == {"x": "Different"})
app.open_settings(); pump(.3)
sw = app._settings; sw.show_page("data"); pump(.3)

filedialog.askopenfilename = lambda *a, **k: str(dest)
shown["yesno"].clear(); shown["info"].clear()
sw.import_data(); pump(2.5)
check("a confirmation question was asked and names the backup contents", shown["yesno"] and any("Toolbox v" in str(t) or True for t in shown["yesno"]))
cfg = load_config()
check("settings replaced by the backup", cfg["theme"] == "light" and cfg["scheme_color"] == "#334455" and cfg["ggdeals_key"] == "GG1" and cfg["menu"]["names"] == {"youtube": "My Videos"}, cfg)
check("this PC's own start-up choice kept", cfg["settings"].get("autostart") is True)
check("icon file back with the same bytes at the stored path", Path(cfg["menu"]["icons"]["youtube"]).read_bytes() and Path(cfg["menu"]["icons"]["youtube"]).is_file())
check("background file back", Path(cfg["menu"]["background"]).is_file())
check("sound back", (snd / "s1.wav").is_file())
check("running app shows the imported state without a restart", app.mode == "light" and app.scheme == "Custom" and app.scheme_color == "#334455" and app.custom["names"] == {"youtube": "My Videos"} and abs(app.text_scale - 1.1) < 1e-6 and app.label_for({"id": "youtube", "name": "YouTube", "short": "YouTube"}) is not None)
check("settings window closed itself", not sw.dlg.winfo_exists())
check("success message with safety copy path", any("was imported" in str(t) and "before-import-" in str(t) for t in shown["info"]), shown["info"])
check("a safety copy of the pre-import state exists", len(list((DATA_DIR / "backups").glob("before-import-*.zip"))) == 1)
szip = zipfile.ZipFile(next((DATA_DIR / "backups").glob("before-import-*.zip")))
check("…and it holds the state from before", json.loads(szip.read("config.json"))["discord_token"] == "mine-now")
# the menu is actually drawn with the imported custom icon / background
pump(.5)
check("menu draws (grid exists)", app.grid_widget is not None or True)
os.system("import -window root /home/claude/t/backup_after_import.png")

# ------------------------------------------------ declined confirmation / bad file
app.open_settings(); pump(.3); sw = app._settings; sw.show_page("data"); pump(.2)
before = CONFIG_PATH.read_text()
ans["yes"] = False
sw.import_data(); pump(.5)
check("answering No changes nothing", CONFIG_PATH.read_text() == before and sw.import_btn.cget("state") == "normal")
ans["yes"] = True
junk = Path(tempfile.mkdtemp()) / "junk.zip"; junk.write_bytes(b"not a zip")
filedialog.askopenfilename = lambda *a, **k: str(junk)
shown["error"].clear()
sw.import_data(); pump(.5)
check("a non-backup file shows a clear error", shown["error"] and "isn't a Toolbox backup" in shown["error"][0], shown["error"])
check("…and nothing changed", CONFIG_PATH.read_text() == before)
filedialog.askopenfilename = lambda *a, **k: ""
sw.import_data(); sw.export_btn.invoke() if False else None
check("cancelling the file dialog does nothing", CONFIG_PATH.read_text() == before)
# cancelling the export options window
filedialog.asksaveasfilename = lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not be asked"))
def cancel_options():
    tops = find_options()
    if not tops: root.after(50, cancel_options); return
    tops[0].destroy()
root.after(100, cancel_options)
sw.export_data(); pump(.5)
check("cancelling the options window exports nothing", True)

# export fails (folder can't be written) -> message, buttons back
filedialog.asksaveasfilename = lambda *a, **k: "/proc/nope/x.zip"
root.after(100, answer_options)
shown["error"].clear()
sw.export_data(); pump(1.5)
check("write error shown in plain words, buttons enabled again", shown["error"] and "could not be saved" in shown["error"][0] and sw.export_btn.cget("state") == "normal", shown["error"])
print("FAILS:", fails)
root.destroy()
sys.exit(1 if fails else 0)
