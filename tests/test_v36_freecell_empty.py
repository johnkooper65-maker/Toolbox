"""36: FreeCell - runs onto an empty column (limited like the original by free cells + empty columns), and the refusal says why."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app import cards_engine as ce
from toolbox_app.tools import arcade as ar
FAILS = []
def check(n, ok, extra=""):
    print(("ok   " if ok else "FAIL ") + n + (" " + str(extra) if not ok and extra else ""))
    if not ok: FAILS.append(n)
root = tk.Tk(); root.geometry("1000x800+0+0")
def pump(t=.05):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
def ev(app, name, gx, gy): app.canvas.event_generate(name, x=int(app.ox + gx * app.k), y=int(app.oy + gy * app.k))
def drag(app, a, b):
    ev(app, "<ButtonPress-1>", *a)
    for t in (0.25, 0.5, 0.75, 1): ev(app, "<B1-Motion>", a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t)
    ev(app, "<ButtonRelease-1>", *b); pump(.4)
c = lambda s, r: s * 13 + r
tool.open_game("freecell"); pump(.5); a = tool.app; g = a.game
def setup(cells_used):
    for col in g.tab: col.clear()
    g.cells[:] = [None] * len(g.cells)
    for i in range(cells_used): g.cells[i] = c(2, 5 + i)
    g.tab[4] = [c(1, 4), c(0, 3), c(1, 2)]                    # 5H 4S 3H
    for i in (0, 1, 2, 5, 6, 7): g.tab[i] = [c(3, 12 - i)]    # the others hold one card, column 3 is empty
    a.draw_now(); pump(.2)
def run_drag():
    src = a.src_rect(("t", 4, 0)); dst = a.dst_rect(("t", 3))
    drag(a, (src[0] + 20, src[1] + 12), (dst[0] + 30, dst[1] + 40))
setup(0); run_drag()
check("with free cells a run moves onto the empty column", g.tab[3] == [c(1, 4), c(0, 3), c(1, 2)] and g.tab[4] == [])
setup(2); check("two free cells: capacity 3", g.capacity(3) == 3); run_drag()
check("a run of three moves with two free cells", len(g.tab[3]) == 3)
setup(3); run_drag()
check("one free cell: only two fit, so three are sent back", g.tab[3] == [] and len(g.tab[4]) == 3)
check("and it says why", "Not enough room for 3 cards" in a.hint.cget("text") and "1 free cell " in a.hint.cget("text") and "move 2 cards" in a.hint.cget("text"), a.hint.cget("text"))
setup(4); run_drag()
check("no free cell: one card at a time", g.tab[3] == [] and "move 1 card." in a.hint.cget("text"), a.hint.cget("text"))
setup(4); src = a.src_rect(("t", 4, 2)); dst = a.dst_rect(("t", 3)); drag(a, (src[0] + 20, src[1] + 12), (dst[0] + 30, dst[1] + 40))
check("the last card alone still goes", g.tab[3] == [c(1, 2)])
setup(4); ev(a, "<ButtonPress-1>", 40, 300)
print("FAILS:", FAILS); root.destroy(); sys.exit(1 if FAILS else 0)
