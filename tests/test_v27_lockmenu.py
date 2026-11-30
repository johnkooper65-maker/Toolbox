import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import winintegration as wi, system, launcher, lockwindow as lw, lock_engine as le
from toolbox_app.core import load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
# fake registry (same idea as test_v26_winint)
class Key:
    def __init__(s, path): s.path = path
    def __enter__(s): return s
    def __exit__(s, *a): return False
class FakeW:
    HKEY_CURRENT_USER = "HKCU"; REG_SZ = 1; REG_NONE = 0; KEY_SET_VALUE = 2
    def __init__(s): s.keys = {}
    def CreateKey(s, hive, path):
        parts = path.lower().split("\\")
        for i in range(1, len(parts) + 1): s.keys.setdefault("\\".join(parts[:i]), {})
        return Key(path)
    def OpenKey(s, hive, path, *a):
        if path.lower() not in s.keys: raise FileNotFoundError(path)
        return Key(path)
    def SetValueEx(s, k, name, _r, t, v): s.keys[k.path.lower()][name] = v
    def QueryValueEx(s, k, name):
        d = s.keys[k.path.lower()]
        if name not in d: raise FileNotFoundError(name)
        return d[name], 1
    def DeleteValue(s, k, name): del s.keys[k.path.lower()][name]
    def EnumKey(s, k, i):
        pre = k.path.lower() + "\\"
        kids = sorted({p[len(pre):].split("\\")[0] for p in s.keys if p.startswith(pre)})
        if i >= len(kids): raise OSError("done")
        return kids[i]
    def DeleteKey(s, hive, path):
        pre = path.lower() + "\\"
        if path.lower() not in s.keys: raise FileNotFoundError(path)
        if any(p.startswith(pre) for p in s.keys): raise OSError("has subkeys")
        del s.keys[path.lower()]
w = FakeW()
check("off first", wi.context_menu_state(w) == "off")
check("install -> on", wi.install_context_menu(w, lambda: None) == "on")
for base in ("*", "directory"):
    k = f"software\\classes\\{base}\\shell\\toolboxlock"
    check(f"lock verb on {base}", w.keys[k][""] == "Lock with password (Toolbox)" and w.keys[k]["ToolboxManaged"] == "1" and w.keys[k]["MultiSelectModel"] == "Single")
    check(f"lock command on {base}", w.keys[k + "\\command"][""].endswith('--lock "%1"') and w.keys[k + "\\command"][""].startswith('"'), w.keys[k + "\\command"][""])
check("only our own part of the registry", all(k == "software" or k.startswith("software\\classes") for k in w.keys))
check("the cascade is still there", "software\\classes\\systemfileassociations\\.png\\shell\\toolbox" in w.keys)
w.keys["software\\classes\\*\\shell\\toolboxlock\\command"][""] = '"C:\\old\\Toolbox.exe" --lock "%1"'
check("an old lock command is noticed", wi.context_menu_state(w) == "stale")
check("installing again repairs it", wi.install_context_menu(w, lambda: None) == "on")
del w.keys["software\\classes\\directory\\shell\\toolboxlock\\command"]; del w.keys["software\\classes\\directory\\shell\\toolboxlock"]
check("a missing lock entry makes it stale, not on", wi.context_menu_state(w) in ("stale", "partial"))
wi.install_context_menu(w, lambda: None)
# a verb of the same name that is not ours is left alone
w.keys["software\\classes\\*\\shell\\toolboxlock"]["ToolboxManaged"] = "0"
wi.remove_context_menu(w, lambda: None)
check("a lock key we did not make is not removed", "software\\classes\\*\\shell\\toolboxlock" in w.keys)
w.keys["software\\classes\\*\\shell\\toolboxlock"]["ToolboxManaged"] = "1"
check("remove takes ours away", wi.remove_context_menu(w, lambda: None) == "off" and not [k for k in w.keys if "toolbox" in k.split("\\shell\\")[-1:][0]])
check("the lock entries are gone", "software\\classes\\directory\\shell\\toolboxlock" not in w.keys and "software\\classes\\*\\shell\\toolboxlock" not in w.keys)
# ---- launcher flag
check("--lock path", launcher.lock_file_arg(["Toolbox.exe", "--lock", "C:\\Docs\\a.txt"]) == os.path.abspath("C:\\Docs\\a.txt"))
check("no flag", launcher.lock_file_arg(["Toolbox.exe"]) is None and launcher.lock_file_arg(["Toolbox.exe", "--lock"]) is None)
import inspect
src = inspect.getsource(launcher.main)
check("main goes to the small window only, before Toolbox starts", "lockwindow.run_lock(new_lock)" in src and src.index("run_lock") < src.index("Launcher(root)"))
# ---- the window
d = Path(tempfile.mkdtemp()); (d / "secret.txt").write_text("hello"); (d / "folder").mkdir(); (d / "folder" / "x.txt").write_text("in folder")
root = tk.Tk()
def pump(t=.3):
    end = time.time() + t
    while time.time() < end:
        try: root.update()
        except tk.TclError: return
        time.sleep(.02)
removed = []; asked = []; answer = [True]; shown = []
lw.LockFileWindow.remover = staticmethod(lambda p: (removed.append(p), True)[1])
lw.LockFileWindow.shower = staticmethod(lambda p: shown.append(p) or True)
lw.LockFileWindow.confirm = staticmethod(lambda t, x, parent: (asked.append(x), answer[0])[1])
orig_lock = le.lock
lw.LockFileWindow.locker = staticmethod(lambda src, pw, **kw: orig_lock(src, pw, log_n=10, **kw))
win = lw.LockFileWindow(root, str(d / "secret.txt")); pump(.3)
check("window asks for password twice and has the tick box", win.entry.winfo_ismapped() and win.entry2.winfo_ismapped() and win.remove_box.winfo_ismapped())
check("tick box starts off", win.remove.get() is False)
check("names the file", "secret.txt" in win.name_label.cget("text"))
win.lock(); check("empty password refused", "password" in win.status.cget("text").lower() and not win.working)
win.pw.set("abc"); win.pw2.set("abc"); win.lock(); check("too short refused", "at least" in win.status.cget("text") and not win.working, win.status.cget("text"))
win.pw.set("hunter22"); win.pw2.set("hunter33"); win.lock(); check("different passwords refused", "not the same" in win.status.cget("text"))
win.pw2.set("hunter22"); pump(.1)
check("strength meter moves", win.strength_label.cget("text") != "" and int(float(win.meter.cget("value"))) >= 1)
win.show_pw.set(True); win._show(); check("show password", str(win.entry.cget("show")) == "")
win.lock(); pump(2)
check("locked file made next to it", (d / "secret.txt.tbxlock").is_file() and "Locked:" in win.status.cget("text"), win.status.cget("text"))
check("the original stays when the tick is off", (d / "secret.txt").exists() and not removed and not asked)
check("password fields cleared", win.pw.get() == "" and win.pw2.get() == "")
check("shows the locked file button", win.show_btn.winfo_ismapped() and not win.go.winfo_ismapped())
res = le.unlock(str(d / "secret.txt.tbxlock"), "hunter22", out_dir=str(d / "out")) if os.path.isdir(d / "out") else None
os.makedirs(d / "out", exist_ok=True)
res = le.unlock(str(d / "secret.txt.tbxlock"), "hunter22", out_dir=str(d / "out"))
check("what it made opens with the password", (Path(res["output"]).read_text() == "hello"))
win.show(); pump(.2); check("show the locked file", shown and shown[-1].endswith(".tbxlock"))
# folder, with the tick on and a declined confirmation first
root2 = tk.Tk(); root = root2
win2 = lw.LockFileWindow(root2, str(d / "folder")); pump(.3)
check("folder is called a folder", "folder" in [c for c in root2.winfo_children()[0].winfo_children()[0].cget("text").lower().split()])
win2.remove.set(True); win2.pw.set("hunter22"); win2.pw2.set("hunter22"); answer[0] = False
win2.lock(); pump(.3)
check("declining the Recycle Bin question locks nothing", not win2.working and not (d / "folder.tbxlock").exists() and "Recycle Bin" in asked[-1])
answer[0] = True; win2.lock(); pump(2)
check("folder locked and the original sent to the Recycle Bin", (d / "folder.tbxlock").is_file() and removed == [str(d / "folder")], (removed, win2.status.cget("text")))
check("the tick choice is remembered for next time", load_config()["lockwindow"]["lock_remove"] is True)
check("the unlock window's own choice is untouched", load_config()["lockwindow"].get("remove", True) in (True,))
win2.close()
# already locked / missing
root3 = tk.Tk(); root = root3
win3 = lw.LockFileWindow(root3, str(d / "secret.txt.tbxlock")); pump(.2)
check("an already locked file is refused", "already locked" in win3.status.cget("text") and str(win3.go.cget("state")) == "disabled")
win3.close()
root4 = tk.Tk(); root = root4
win4 = lw.LockFileWindow(root4, str(d / "gone.txt")); pump(.2)
check("a missing file is explained", "could not be found" in win4.status.cget("text") and str(win4.go.cget("state")) == "disabled")
win4.close()
print("\nALL OK" if not fails else "\nFAILS: %s" % fails)
