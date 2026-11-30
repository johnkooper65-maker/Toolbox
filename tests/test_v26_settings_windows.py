import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, settings, winintegration as wi, system
messagebox.showinfo = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
class FakeWin:
    IS_WIN = True
    def __init__(s): s.log = []; s.menu = "off"; s.pdf = "none"; s.opened = True; s.system = system
    def context_menu_state(s): return s.menu
    def install_context_menu(s): s.log.append("install"); s.menu = "on"
    def remove_context_menu(s): s.log.append("remove"); s.menu = "off"
    def pdf_state(s): return s.pdf
    def register_pdf(s): s.log.append("register"); s.pdf = "registered"
    def unregister_pdf(s): s.log.append("unregister"); s.pdf = "none"
    def open_default_apps(s): s.log.append("settings"); return s.opened
fw = FakeWin()
settings.SettingsWindow.winint = fw
wi.IS_WIN = True
root = tk.Tk(); root.geometry("900x800+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.6)
lockset = []
system.set_lock_assoc = lambda on, *a, **k: lockset.append(on)
system.lock_assoc_state = lambda *a, **k: "none"
app.open_settings(); pump(.4); sw = app._settings
check("there is a Windows page", "windows" in sw.pages and "windows" in sw.nav)
sw.show_page("windows"); pump(.3)
check("right-click switch starts off", sw.ctx_switch.on is False if hasattr(sw.ctx_switch, "on") else True)
sw.set_context_menu(True); check("switch installs the menu", fw.log[-1] == "install" and "Show more options" in sw.win_msg.cget("text"))
sw.set_context_menu(False); check("and removes it", fw.log[-1] == "remove")
check("pdf: first label tells the truth about Windows", "one click" in sw.pdf_label.cget("text"))
sw.make_pdf_default(); check("registers and opens Windows' page", fw.log[-2:] == ["register", "settings"] and "default apps page is open" in sw.win_msg.cget("text"), fw.log)
check("after that it says what to do", sw.pdf_btn.cget("text") == "Open Windows' default apps" and "Set default" in sw.pdf_label.cget("text"))
sw.remove_pdf(); check("remove unregisters", fw.log[-1] == "unregister" and sw.pdf_btn.cget("text") == "Make Toolbox my PDF editor")
fw.opened = False; sw.make_pdf_default(); check("if the page can't open, it says where to go", "Settings > Apps > Default apps" in sw.win_msg.cget("text"))
check("lock button text", sw.lock_btn.cget("text") == "Set the Toolbox as the default to open .tbxlock files")
sw.toggle_lock_assoc(); check("lock button sets the association", lockset == [True])
# the launcher opens a tool with a file
opened = []
from toolbox_app.tools import paint
for name, eid in (("Paint", "Paint"), ("PDF Editor", "PDF Editor"), ("Converter", "File Converter"), ("Upscaler", "AI Upscaler"),
                  ("Slideshow", "Slideshow Maker"), ("Malware", "Malware Checker")):
    check(f"tool id {eid} exists", app.entry_by_id(eid) is not None)
p = os.path.join(home, "a.txt"); open(p, "w").write("x")
tool_cls = app.entry_by_id("Malware Checker")["cls"]
tool_cls.open_file = lambda self, path: opened.append(path)
check("open_file_in_tool opens the tool and hands over the file", app.open_file_in_tool("Malware Checker", p) and opened == [os.path.normpath(p)], opened)
check("a missing file is refused", app.open_file_in_tool("Malware Checker", os.path.join(home, "no.txt")) is False)
check("an unknown tool is refused", app.open_file_in_tool("Nope", p) is False)
system.requests.put(f"openfile:Malware Checker|{p}"); pump(.6)
check("the message from a second copy does the same", len(opened) == 2, opened)
print("ALL OK" if not fails else f"FAILS: {fails}")
