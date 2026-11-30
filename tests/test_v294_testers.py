import os, sys, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import about, avatars
avatars.cached = lambda uid: (None, False)
root = tk.Tk(); root.geometry("600x400+0+0")
names = [t[0] for t in about.TESTERS]
ok = names == ["Adam", "Kane", "Kawox"] and about.TESTERS[2][2] == "464844450892611584"
print("ok   " if ok else "FAIL ", "Kawox is a tester with his Discord id")
dlg = about.show_testers(root, lambda w: None)
root.update()
texts = []
def walk(w):
    for c in w.winfo_children():
        walk(c)
        try:
            if isinstance(c, tk.Canvas):
                texts.append("".join(c.itemcget(i, "text") for i in c.find_all() if c.type(i) == "text"))
        except tk.TclError: pass
walk(dlg)
print("texts:", [t for t in texts][:12])
good = "Kawox" in texts and any(t.startswith("Kane/@") for t in texts)
print("ok   " if good else "FAIL ", "Kawox shown without an empty handle")
print("ALL OK" if ok and good else "FAILED")
