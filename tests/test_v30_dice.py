import sys, random
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools import dicetool as D
assert D.shake_offsets(3, 0) == [(0, 0)] * 3
o = D.shake_offsets(50, 5, random.Random(1)); assert len(o) == 50 and all(abs(a) <= 5 and abs(b) <= 5 for a, b in o) and any(a for a, b in o)
root = tk.Tk(); root.geometry("900x600")
t = D.DiceTool(root, lambda: None); t.pack(fill="both", expand=True); root.update()
seen = []
orig = t._draw_dice
def spy():
    seen.append(list(t.shake) if t.shake else None); orig()
t._draw_dice = spy
t.animate = True
t.roll_dice()
import time
end = time.time() + 4
while time.time() < end and (t.busy or time.time() < end - 3.4): root.update(); time.sleep(0.005)
for _ in range(60): root.update(); time.sleep(0.01)
moved = [s for s in seen if s and any(abs(a) > 0.01 or abs(b) > 0.01 for a, b in s)]
print(len(seen), len(moved))
assert len(moved) >= 8, "dice shake while rolling and after landing"
assert t.shake is None and not t.busy
t.animate = False; seen.clear(); t.roll_dice(); root.update()
assert not any(s and any(a or b for a, b in s) for s in seen)
print("ok"); root.destroy()
