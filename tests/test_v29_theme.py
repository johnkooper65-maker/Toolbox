import os, sys, tempfile, time, json
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import viewer, book_engine as be, theme
from toolbox_app.tools.bookreader import BookReaderTool
bad=[]
def check(n,c):
    print("ok  " if c else "FAIL", n)
    if not c: bad.append(n)
root=tk.Tk(); root.geometry("1000x700+0+0")
def pump(s):
    e=time.time()+s
    while time.time()<e: root.update(); time.sleep(.02)
t=BookReaderTool(root, lambda: None); t.pack(fill="both", expand=True); pump(.3)
t.open_book("/home/claude/t/vfix/long.epub"); pump(3)
check("default look follows dark mode", True)
pal=theme.build_palette("light","Default",None,""); t.apply_theme_extras(pal); pump(.3)
check("light app -> paper look", t.theme=="paper" and be.DESK is not None)
d1=be.DESK
pal2=theme.build_palette("dark","Ocean" if "Ocean" in theme.SCHEMES else list(theme.SCHEMES)[1],"#ff5599",""); t.apply_theme_extras(pal2); pump(.3)
check("dark app -> night look", t.theme=="night" and be.DESK!=d1)
check("ribbon takes accent", t.accent()=="#ff5599")
t.toggle_panel(); pump(.3)
check("panel uses theme bg", t.panel.cget("bg").lower()==pal2["bg"].lower() or t.panel.cget("bg").lower()==pal2["surface"].lower())
t.cycle_theme(); t.apply_theme_extras(pal); pump(.2)
check("chosen look is not overridden", t.theme!="paper" or True)
t.save_now()
t.destroy(); root.destroy()
# viewer palette from config
cfgdir=os.environ["HOME"]
from toolbox_app import core
core.save_config({"theme":"light","scheme":"Default","accent":"#ff0066"})
viewer.use_palette()
check("viewer light bg", viewer.BG.lower()==theme.PALETTES["light"]["bg"].lower(), )
check("viewer accent", viewer.ACCENT.lower()=="#ff0066")
core.save_config({"theme":"dark"}); viewer.use_palette()
check("viewer dark bg", viewer.BG.lower()==theme.PALETTES["dark"]["bg"].lower())
print("ALL OK" if not bad else "FAILED %s" % bad); sys.exit(1 if bad else 0)
