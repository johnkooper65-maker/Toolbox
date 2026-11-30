import os, sys, tempfile, time, zipfile, threading
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import viewer as V, archive_view as AV, archive_engine as A, fileclip, virtualdrag as VD
V.use_palette()
bad = []
def chk(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: bad.append(n)
D = tempfile.mkdtemp() + "/"
with zipfile.ZipFile(D + "t.zip", "w") as z:
    z.writestr("readme.txt", "hello\n"); z.writestr("docs/a.txt", "AAA"); z.writestr("docs/b.txt", "BBB"); z.writestr("docs/deep/c.txt", "CCC")
    z.writestr("other/d.txt", "DDD"); z.writestr("big.bin", os.urandom(3_000_000))
# pretend we are on Windows with pywin32
calls = {"drag": [], "clip": []}
VD.available = lambda: True
state = {"result": True, "after": None}
def fake_drag(offer):
    calls["drag"].append(offer)
    if state["after"]: state["after"](offer)
    return state["result"]
VD.start_drag = fake_drag
VD.copy_to_clipboard = lambda offer: (calls["clip"].append(offer), True)[1]
VD.clipboard_is_current = lambda: True
root = tk.Tk(); root.geometry("1100x760+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
app = V.Viewer(root, "x")
def pump(s, cond=None):
    e = time.time() + s
    while time.time() < e:
        root.update(); time.sleep(.004)
        if cond and cond(): return True
    return bool(cond and cond())
app.open(D + "t.zip"); v = app.view; pump(5, lambda: v.tree is not None)
extracts = []
orig_extract = v.arc.extract
def counting(*a, **k):
    extracts.append(1); return orig_extract(*a, **k)
v.arc.extract = counting
copied = []; fileclip.copy_files = lambda paths, hwnd=0: (copied.append(list(paths)), True)[1]
def select(names):
    ids = [i for i in v.list.get_children() if v.row_of[i][0] in names]
    v.list.selection_set(ids); pump(.05)
def row_xy(name):
    iid = [i for i in v.list.get_children() if v.row_of[i][0] == name][0]
    x, y, w, h = v.list.bbox(iid); return x + 20, y + h // 2
v.go(""); pump(.3)
chk("virtual drag bindings are on", v.drag_ok and any(t.startswith("ArcVirtualDrag") for t in v.list.bindtags()), v.list.bindtags())

# ---- a drag begins at once, and nothing is unpacked until the drop place asks
select({"readme.txt", "docs"})
pump(.5, lambda: v._ready)                       # let the background preparation finish (the usual case)
chk("selecting got the files ready in the background", len(v._ready) == 1)
n0 = len(extracts)
x, y = row_xy("readme.txt")
seen = {}
def drop(offer):
    seen["rels"] = [i["rel"] for i in offer.items]
    seen["t0"] = time.time()
    seen["paths"] = [offer.path_of(i) for i, it in enumerate(offer.items) if not it["is_dir"]]
    seen["dt"] = time.time() - seen["t0"]
state["after"] = drop
v.list.event_generate("<ButtonPress-1>", x=x, y=y)
v.list.event_generate("<B1-Motion>", x=x + 3, y=y, state=0x100)
chk("a tiny move is not a drag", not calls["drag"])
v.list.event_generate("<B1-Motion>", x=x + 30, y=y + 2, state=0x100)
chk("moving far enough starts the drag", len(calls["drag"]) == 1)
chk("the offer lists the picked files and what is in the folder", sorted(seen["rels"]) == sorted(["readme.txt", "docs", "docs/a.txt", "docs/b.txt", "docs/deep/c.txt"]), seen["rels"])
chk("files were already ready: no second unpacking", len(extracts) == n0, (len(extracts), n0))
chk("and the contents are right", sorted(open(p).read() for p in seen["paths"]) == ["AAA", "BBB", "CCC", "hello\n"])
chk("instant when ready", seen["dt"] < 0.2, seen["dt"])
v.list.event_generate("<ButtonRelease-1>", x=x + 30, y=y)

# ---- drag before anything was prepared: the drop place waits for the unpacking, the window does not
for k in list(v._ready): v._ready.pop(k)
v.go(""); pump(.1); select({"big.bin"})
v._stop_prestage()
if v._pre_job: root.after_cancel(v._pre_job); v._pre_job = None
for k in list(v._ready): v._ready.pop(k)
n0 = len(extracts); calls["drag"].clear(); state["after"] = None
x, y = row_xy("big.bin")
v.list.event_generate("<ButtonPress-1>", x=x, y=y)
v.list.event_generate("<B1-Motion>", x=x + 30, y=y, state=0x100)
chk("drag started without unpacking first", len(calls["drag"]) == 1)
off = calls["drag"][0]
p = off.path_of(0)
chk("asking for the file unpacks it then", os.path.getsize(p) == 3_000_000 and len(extracts) >= n0, p)
chk("it's remembered for the next time", len(v._ready) >= 1)

# ---- the older way takes over when the virtual drag can't run
state["result"] = False; calls["drag"].clear()
try: v.list.drag_source_unregister()            # the real fallback drag is a modal loop; keep only our handlers in this test
except Exception: pass
select({"readme.txt"}); x, y = row_xy("readme.txt")
v.list.event_generate("<ButtonPress-1>", x=x, y=y); v.list.event_generate("<B1-Motion>", x=x + 30, y=y, state=0x100)
chk("failed virtual drag switches itself off", v._vd_off is True and len(calls["drag"]) == 1)
v.list.event_generate("<ButtonRelease-1>", x=x + 30, y=y)
v.list.event_generate("<ButtonPress-1>", x=x, y=y); v.list.event_generate("<B1-Motion>", x=x + 30, y=y, state=0x100)
chk("and is not tried again", len(calls["drag"]) == 1)
v.list.event_generate("<ButtonRelease-1>", x=x + 30, y=y)
v._vd_off = False; state["result"] = True

# ---- Ctrl+C: instant, virtual
for k in list(v._ready): v._ready.pop(k)
select({"docs", "other"}); v._stop_prestage()
if v._pre_job: root.after_cancel(v._pre_job); v._pre_job = None
for k in list(v._ready): v._ready.pop(k)
n0 = len(extracts); calls["clip"].clear()
v.copy_selected()
chk("copy puts virtual files on the clipboard at once", len(calls["clip"]) == 1 and not v.busy and "Copied 2 items" in v.status.cget("text"), v.status.cget("text"))
off = calls["clip"][0]
chk("copy offered both folders' contents", sorted(i["rel"] for i in off.items if not i["is_dir"]) == ["docs/a.txt", "docs/b.txt", "docs/deep/c.txt", "other/d.txt"])
# ---- closing while the copy is still on the clipboard turns it into real files
copied.clear()
v.destroy()
chk("closing hands over real files", copied and sorted(os.path.basename(p) for p in copied[0]) == ["docs", "other"], copied)
chk("and they exist with their contents", copied and open(os.path.join([p for p in copied[0] if p.endswith("docs")][0], "deep", "c.txt")).read() == "CCC")
chk("no stray exceptions", not errs, errs[:2])
print("FAILED:", bad) if bad else print("ALL OK")
root.destroy(); sys.exit(1 if bad else 0)
