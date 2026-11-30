import os, sys
os.environ["TOOLBOX_NO_KEYS_WINDOW"]="1"; sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import menu, registry
fails=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(f" {x}" if x and not c else "")); 
    if not c: fails.append(n)
from PIL import Image, ImageDraw
for name, fn in menu.ICON_GLYPHS.items():
    im = Image.new("RGB",(96,96),(40,40,40)); d = ImageDraw.Draw(im)
    try: fn(d, 96, (30,30,200)); ok = any(p != (40,40,40) for p in im.getdata())
    except Exception as e: ok=False; print(e)
    check(f"glyph {name} draws", ok)
for e in registry.TOOLS:
    ic = e.get("icon")
    check(f"{e['name']} icon known", ic in menu.ICON_GLYPHS or ic is None or os.path.exists(str(ic)), ic)
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
