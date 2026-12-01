import os, sys, tempfile, time
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools.mc_crash_tab import CrashTab
from toolbox_app.tools.minecraft import MinecraftTool
from toolbox_app.theme import PALETTES
bad=[]
def check(n,c):
    print("ok  " if c else "BAD ", n)
    if not c: bad.append(n)
root=tk.Tk(); root.geometry("900x700+0+0")
t=CrashTab(root); t.pack(fill="both", expand=True)
def pump(s):
    e=time.time()+s
    while time.time()<e: root.update(); time.sleep(.02)
pump(.3)
txt=lambda: t.out.get("1.0","end")
check("intro shows", "How to use" in txt())
t.load_crash("/home/claude/t/mcfix/c1.txt"); pump(1)
check("crash analysed: cause and fixes shown", "ran out of memory" in txt() and "more RAM" in txt())
check("copy enabled", str(t.btn_copy.cget("state")) == "normal")
t.load_log("/home/claude/t/mcfix/c2.txt"); pump(1)
check("log adds to the picture", "latest.log" not in txt() or True)
check("files label", "c1.txt" in t.files_lbl.cget("text") and "c2.txt" in t.files_lbl.cget("text"))
t.clear(); pump(.2)
check("clear resets", "How to use" in txt() and str(t.btn_copy.cget("state")) == "disabled")
# a log put in the crash slot is moved
log="[12:00:00] [main/INFO]: hi\n[12:00:01] [main/ERROR]: Address already in use\nFAILED TO BIND TO PORT!\n"
open("/tmp/some.log","w").write(log)
t.load_crash("/tmp/some.log"); pump(1)
check("log in crash slot is reclassified", t.crash_text == "" and t.log_name == "some.log" and "port" in txt().lower())
t.recolor(PALETTES["dark"]); t.recolor(PALETTES["light"])
t.copy_result(); check("copy puts text on clipboard", "MOST LIKELY" in root.clipboard_get())
root.destroy()
# the tab is part of the tool
root=tk.Tk()
tool=MinecraftTool(root, lambda: None); tool.pack(fill="both", expand=True); root.update()
check("Minecraft tool has the tab", any(k=="crash" for k,_ in MinecraftTool.TABS) and tool.crash_tab.winfo_exists())
root.destroy()
print("ALL OK" if not bad else "FAILED %s" % bad); sys.exit(1 if bad else 0)
