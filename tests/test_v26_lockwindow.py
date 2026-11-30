import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import lock_engine as le, lockwindow as lw, winintegration, settings, launcher
from toolbox_app.core import load_config
from toolbox_app.tools import explorertools as et
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
d = Path(tempfile.mkdtemp()); (d / "secret.txt").write_text("hello"); 
res = le.lock(str(d / "secret.txt"), "hunter22", log_n=10)
locked = res["output"] if isinstance(res, dict) else str(res)
check("a locked file exists", locked.endswith(".tbxlock") and os.path.isfile(locked), locked)
(d / "secret.txt").unlink()
root = tk.Tk()
def pump(t=.3):
    end = time.time() + t
    while time.time() < end:
        try: root.update()
        except tk.TclError: return
        time.sleep(.02)
removed = []
lw.UnlockWindow.remover = staticmethod(lambda p: (removed.append(p), True)[1])
shown = []; lw.UnlockWindow.shower = staticmethod(lambda p: shown.append(p) or True)
win = lw.UnlockWindow(root, locked); pump(.3)
check("window asks only for a password and one tick box", win.entry.winfo_ismapped() and win.remove_box.winfo_ismapped())
check("the tick box starts on", win.remove.get() is True)
check("it names the file", os.path.basename(locked) in win.name_label.cget("text"))
win.unlock(); check("empty password is refused", "password" in win.status.cget("text").lower() and not win.working)
win.pw.set("wrongpass"); win.unlock(); pump(1.5)
check("wrong password: message and nothing opened", "does not match" in win.status.cget("text") and not (d / "secret.txt").exists() and not removed and str(win.go.cget("state")) == "normal", win.status.cget("text"))
win.pw.set("hunter22"); win.remove.set(False); win.unlock(); pump(2)
check("right password opens the file", (d / "secret.txt").read_text() == "hello", win.status.cget("text"))
check("tick off: the locked file is kept", not removed and os.path.isfile(locked))
check("the choice is remembered", load_config()["lockwindow"]["remove"] is False)
check("then it offers to show the file", win.show_btn.winfo_ismapped() and not win.go.winfo_ismapped())
win.show(); pump(.2); check("show opens the folder and closes", shown and shown[-1].endswith("secret.txt"))
# second go, with the tick on
root2 = tk.Tk(); root = root2
(d / "secret.txt").unlink()
win2 = lw.UnlockWindow(root2, locked); pump(.3)
check("remembered choice is used next time", win2.remove.get() is False)
win2.remove.set(True); win2.pw.set("hunter22"); win2.unlock(); pump(2)
check("tick on: the locked file goes to the Recycle Bin", removed == [locked] and "Recycle Bin" in win2.status.cget("text"), win2.status.cget("text"))
win2.close(); 
# missing file
root3 = tk.Tk(); root = root3
win3 = lw.UnlockWindow(root3, str(d / "nothing.tbxlock")); pump(.2)
check("a missing file is explained and cannot be unlocked", "could not be found" in win3.status.cget("text") and str(win3.go.cget("state")) == "disabled")
win3.close()
# the main program uses it for a double-clicked file
import inspect
src = inspect.getsource(launcher.main)
check("double-click goes to the small window only", "lockwindow.run(lock_path)" in src and src.index("lockwindow.run") < src.index("Launcher(root)"))
# the encryptor button text
check("encryptor button text", "Set the Toolbox as the default to open .tbxlock files" in open("/home/claude/stage/toolbox/toolbox_app/tools/explorertools.py").read())
print("ALL OK" if not fails else f"FAILS: {fails}")
