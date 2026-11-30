import os, sys, tempfile, time, socket
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import filedialog
from pathlib import Path
from toolbox_app.tools import explorertools as et
from toolbox_app import lock_engine as le, system, launcher
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)

# ---------- fake winreg
class Key:
    def __init__(s, store, path): s.store, s.path = store, path
    def __enter__(s): return s
    def __exit__(s, *a): return False
class FakeW:
    HKEY_CURRENT_USER = "HKCU"; REG_SZ = 1
    def __init__(s): s.keys = {}
    def CreateKey(s, hive, path): s.keys.setdefault(path.lower(), {}); return Key(s, path)
    def OpenKey(s, hive, path, *a):
        if path.lower() not in s.keys: raise FileNotFoundError(path)
        return Key(s, path)
    def SetValueEx(s, k, name, _r, t, v): s.keys[k.path.lower()][name] = v
    def QueryValueEx(s, k, name):
        d = s.keys[k.path.lower()]
        if name not in d: raise FileNotFoundError(name)
        return d[name], 1
    def DeleteKey(s, hive, path):
        pre = path.lower() + "\\"
        if path.lower() not in s.keys: raise FileNotFoundError(path)
        if any(p.startswith(pre) for p in s.keys): raise OSError("has subkeys")
        del s.keys[path.lower()]
w = FakeW(); notes = []
check("no association at first", system.lock_assoc_state(w) == "none")
check("turning it on", system.set_lock_assoc(True, w, lambda: notes.append(1)) == "ours" and system.lock_assoc_state(w) == "ours" and notes == [1])
cmd = w.keys["software\\classes\\toolbox.lockedfile\\shell\\open\\command"][""]
check("command opens the file through Toolbox", cmd.endswith('--open-locked "%1"') and cmd.startswith('"'), cmd)
check("only the current user's classes are touched", all(k.startswith("software\\classes\\") for k in w.keys) and len(w.keys) == 6)
w.keys["software\\classes\\toolbox.lockedfile\\shell\\open\\command"][""] = '"C:\\Old\\Toolbox.exe" --open-locked "%1"'
check("an old command is noticed", system.lock_assoc_state(w) == "stale")
check("pressing it again repairs it", system.set_lock_assoc(True, w, lambda: None) == "ours")
check("turning it off removes only our keys", system.set_lock_assoc(False, w, lambda: None) == "none" and not w.keys)
w2 = FakeW(); w2.keys["software\\classes\\.tbxlock"] = {"": "SomeOther.File"}
check("another program's file type is reported", system.lock_assoc_state(w2) == "other")
try: system.set_lock_assoc(False, w2, lambda: None); ok = False
except OSError: ok = True
check("and never removed", ok and w2.keys["software\\classes\\.tbxlock"][""] == "SomeOther.File")
check("taking over an 'other' file type works", system.set_lock_assoc(True, w2, lambda: None) == "ours")
if not system.IS_WIN:
    try: system.set_lock_assoc(True); ok = False
    except OSError: ok = True
    check("off Windows it says so", ok and system.lock_assoc_state() == "none")

# ---------- launcher arguments
check("--open-locked", launcher.locked_file_arg(["main.py", "--open-locked", "a/b.tbxlock"]) == os.path.abspath("a/b.tbxlock"))
check("bare file as Windows passes it", launcher.locked_file_arg(["Toolbox.exe", "C:\\x\\Secret.TBXLOCK"]) == os.path.abspath("C:\\x\\Secret.TBXLOCK"))
check("not a lock file", launcher.locked_file_arg(["main.py", "--open-locked", "a.txt"]) is None and launcher.locked_file_arg(["main.py"]) is None and launcher.locked_file_arg(["main.py", "--autostart"]) is None)
check("flag without file", launcher.locked_file_arg(["main.py", "--open-locked"]) is None)
class Stub:
    def __init__(s, ok=True, tool=None): s.ok, s.tool, s.opened = ok, tool, []
    def open_by_id(s, i): s.opened.append(i); return s.ok
class FakeTool:
    TITLE = "Explorer Tools"
    def __init__(s): s.got = []
    def open_locked(s, p): s.got.append(p); return True
ft = FakeTool(); st = Stub(True, ft)
check("launcher opens Explorer Tools then hands over the path", launcher.Launcher.open_locked_file(st, "C:\\a.tbxlock") is True and st.opened == ["Explorer Tools"] and ft.got == ["C:\\a.tbxlock"])
check("tool that cannot be opened -> False", launcher.Launcher.open_locked_file(Stub(False, ft), "x.tbxlock") is False)
class Other: TITLE = "Something"
check("another tool on screen -> False", launcher.Launcher.open_locked_file(Stub(True, Other()), "x.tbxlock") is False)

# ---------- a second copy passes the file to the first
system.PORT = 47000 + os.getpid() % 900
while True:
    try:
        probe = socket.socket(); probe.bind(("127.0.0.1", system.PORT)); probe.close(); break
    except OSError: system.PORT += 1
first = system.become_only_instance(wake=True)
long_path = "C:\\" + "folder\\" * 30 + "Secret.tbxlock"
second = system.become_only_instance(lock_path=long_path)
got = None
end = time.time() + 3
while time.time() < end and got is None:
    try: got = system.requests.get(timeout=.2)
    except Exception: pass
check("first copy runs, second hands over and stops", first is True and second is False)
check("the whole path arrives", got == "openlock:" + long_path, got)

# ---------- the tool
root = tk.Tk(); root.geometry("1000x950")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=15):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
T = Path(tempfile.mkdtemp()); (T / "a.txt").write_text("secret data")
state = {"v": "none"}; calls = []
et.ExplorerTools.assoc_state = staticmethod(lambda: state["v"])
def aset(on): calls.append(on); state["v"] = "ours" if on else "none"
et.ExplorerTools.assoc_set = staticmethod(aset)
et.ExplorerTools.confirm = staticmethod(lambda *a, **k: True)
et.ExplorerTools.remover = staticmethod(lambda p: None)
tool = et.ExplorerTools(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
tool.notebook.select(tool._tab_frames["encryptor"]); pump(.1)
check("two clear choices", tool.lock_radio.cget("text").startswith("Lock") and "Open a locked file" in tool.open_radio.cget("text") and tool.e_mode_var.get() == "lock")
all_text = []
def walk(wd):
    try: all_text.append(wd.cget("text"))
    except tk.TclError: pass
    for c in wd.winfo_children(): walk(c)
walk(tool)
how = [t for t in all_text if "Type the password it was locked with" in t]
check("the how-to is on the tab", len(how) == 1 and "Unlock" in how[0] and "double-click" in how[0] and "friend" in how[0])
check("the Lock button at first", tool.e_btn.cget("text") == "Lock" and tool.e_file_btn.cget("text") == "File..." and str(tool.e_folder_btn.cget("state")) == "normal")
# lock a file
tool.e_path.set(str(T / "a.txt")); tool.e_pw.set("Correct-Horse-9"); tool.e_pw2.set("Correct-Horse-9")
check("lock starts", tool.run_crypto() and until(lambda: not tool.working))
locked = str(T / "a.txt.tbxlock") if (T / "a.txt.tbxlock").exists() else tool.e_path.get()
check("locked file made and path switched to it", locked.endswith(".tbxlock") and os.path.exists(locked) and tool.e_path.get() == locked and tool.e_btn.cget("text") == "Unlock" and tool.e_mode_var.get() == "open", tool.e_status.cget("text"))
tool.remove_var.set(False)
os.remove(str(T / "a.txt")) if (T / "a.txt").exists() else None
# opening it with the wrong password
tool.e_pw.set("nope"); tool.run_crypto(); until(lambda: not tool.working)
check("wrong password is explained", "password" in tool.e_status.cget("text").lower() and not (T / "a.txt").exists(), tool.e_status.cget("text"))
# the open radio with a normal path clears it; with nothing it stays open
tool.e_path.set(""); tool.e_mode_var.set("open"); tool._e_radio()
check("open mode: button, file picker label, folder button off", tool.e_btn.cget("text") == "Unlock" and tool.e_file_btn.cget("text") == "Find .tbxlock file..." and str(tool.e_folder_btn.cget("state")) == "disabled")
check("open mode with nothing chosen asks for the locked file", tool.run_crypto() is False and "locked file" in tool.e_status.cget("text"))
seen = []
filedialog.askopenfilename = lambda **k: (seen.append(k), locked)[1]
tool._e_pick_file()
check("the file picker is filtered to .tbxlock", seen and any("tbxlock" in str(t) for t in seen[0]["filetypes"]) and tool.e_path.get() == os.path.normpath(locked))
tool.e_pw.set("Correct-Horse-9")
check("opens it", tool.run_crypto() and until(lambda: not tool.working) and (T / "a.txt").read_text() == "secret data", tool.e_status.cget("text"))
# radio contradicting the path
tool.e_path.set(str(T / "a.txt")); check("a normal file flips to lock", tool.e_mode_var.get() == "lock")
tool.e_mode_var.set("open"); tool._e_radio(); check("choosing Open drops a path that is not a locked file", tool.e_path.get() == "" and tool.unlocking())
tool.e_mode_var.set("lock"); tool.e_path.set(""); tool._e_radio()
check("choosing Lock again", not tool.unlocking() and tool.e_btn.cget("text") == "Lock")
# open_locked (double-click)
check("open_locked fills in the path and asks for the password", tool.open_locked(locked) and tool.e_path.get() == os.path.normpath(locked) and tool.unlocking() and "password" in tool.e_status.cget("text") and tool.e_pw.get() == "")
check("encryptor tab was selected", tool.notebook.select() == str(tool._tab_frames["encryptor"]))
check("open_locked refuses missing / wrong files", tool.open_locked(str(T / "nope.tbxlock")) is False and tool.open_locked(str(T / "a.txt")) is False)
# association button
tool.refresh_assoc()
check("button offers to set it up", "default to open .tbxlock" in tool.assoc_btn.cget("text") and "Optional" in tool.assoc_label.cget("text"))
check("setting it up", tool.toggle_assoc() and calls == [True] and "Stop" in tool.assoc_btn.cget("text") and "On:" in tool.assoc_label.cget("text"))
check("and removing it", tool.toggle_assoc() and calls == [True, False] and "Stop" not in tool.assoc_btn.cget("text"))
state["v"] = "stale"; tool.refresh_assoc(); check("stale state offers a fix", "Fix" in tool.assoc_btn.cget("text") and "older" in tool.assoc_label.cget("text"))
state["v"] = "other"; tool.refresh_assoc(); check("another program: explained", "Another program" in tool.assoc_label.cget("text"))
def boom(on): raise OSError("Another program has .tbxlock files, so Toolbox leaves them alone.")
et.ExplorerTools.assoc_set = staticmethod(boom)
check("a refusal is shown, not raised", tool.toggle_assoc() is False and "leaves them alone" in tool.e_status.cget("text"))
def boom2(on): raise RuntimeError("x")
et.ExplorerTools.assoc_set = staticmethod(boom2)
check("any other failure is shown too", tool.toggle_assoc() is False and "would not change" in tool.e_status.cget("text"))
def bad_state(): raise RuntimeError("x")
et.ExplorerTools.assoc_state = staticmethod(bad_state)
tool.refresh_assoc(); check("a failing state check does not break the tab", tool._assoc == "none")
tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
