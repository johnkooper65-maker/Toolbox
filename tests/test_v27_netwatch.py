import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools import nettools as nt
from toolbox_app import net_engine as ne, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def row(raddr, name, pid, state="ESTABLISHED", rport=443):
    return {"proto": "TCP", "laddr": "192.168.1.5", "lport": 50000 + pid, "raddr": raddr, "rport": rport if raddr else 0,
            "state": state, "pid": pid, "process": name}

# ---- engine
check("key ignores .exe and case", ne.program_key("Chrome.EXE") == "chrome" == ne.program_key("chrome"))
check("clean watch dedupes", ne.clean_watch(["a.exe", "A", " ", "(pid 4)", "b.exe", None]) == ["a.exe", "b.exe"])
check("clean watch not a list", ne.clean_watch("x") == [])
check("clean watch limit", len(ne.clean_watch([f"p{i}" for i in range(80)])) == ne.MAX_WATCH)
rows = [row("8.8.8.8", "chrome.exe", 1), row("192.168.1.9", "chrome.exe", 1), row("", "chrome.exe", 1, "LISTEN"),
        row("1.1.1.1", "game.exe", 2), row("8.8.4.4", "other.exe", 3)]
check("internet row", ne.is_internet(rows[0]) and not ne.is_internet(rows[1]) and not ne.is_internet(rows[2]))
w = ne.watched_rows(rows, ["Chrome.exe", "game"])
check("watched rows", [r["pid"] for r in w] == [1, 2], w)
active = set()
f = ne.watch_alerts(rows, ["chrome.exe", "game.exe"], active)
check("first look announces both", sorted(x[0] for x in f) == ["chrome.exe", "game.exe"] and active == {"chrome", "game"}, f)
check("same look again is quiet", ne.watch_alerts(rows, ["chrome.exe", "game.exe"], active) == [])
check("quiet program leaves the active set", ne.watch_alerts([rows[0]], ["chrome.exe", "game.exe"], active) == [] and active == {"chrome"})
check("announced again after going quiet", [x[0] for x in ne.watch_alerts(rows, ["chrome.exe", "game.exe"], active)] == ["game.exe"])
check("alert has address and port", ne.watch_alerts([row("9.9.9.9", "x.exe", 5, rport=8080)], ["x"], set()) == [("x.exe", "9.9.9.9", 8080)])

check("can_block normal", ne.can_block(r"C:\Program Files\App\app.exe"))
check("can_block not svchost", not ne.can_block(r"C:\Windows\System32\svchost.exe"))
check("can_block not dll / empty", not ne.can_block("a.dll") and not ne.can_block(""))
n1, n2 = ne.rule_name(r"C:\a\x.exe"), ne.rule_name(r"C:\b\x.exe")
check("rule names differ per path and start with the prefix", n1 != n2 and n1.startswith(ne.RULE_PREFIX) and "x.exe" in n1)
check("rule name case-insensitive path", ne.rule_name(r"C:\A\X.EXE").split("(")[-1] == ne.rule_name(r"c:\a\x.exe").split("(")[-1])
sc = ne.block_script(r"C:\it's\a.exe")
check("script quotes apostrophes", "it''s" in sc and "dir=out" in sc and "dir=in" in sc and "action=block" in sc and sc.endswith("exit 0"))
check("unblock script deletes by name", "delete rule" in ne.unblock_script(r"C:\a.exe") and ne.rule_name(r"C:\a.exe") in ne.unblock_script(r"C:\a.exe"))

calls = []
def runner(code, text=""):
    def r(argv):
        calls.append(("plain", argv)); return code, text
    return r
def elev(code):
    def e(argv):
        calls.append(("admin", argv)); return code
    return e
check("block ok", ne.block_program(r"C:\a\app.exe", runner=runner(0)) is True and calls[-1][0] == "plain")
check("block needs admin -> False", ne.block_program(r"C:\a\app.exe", runner=runner(1, "The requested operation requires elevation.")) is False)
check("access denied -> False", ne.unblock_program(r"C:\a\app.exe", runner=runner(1, "Access is denied")) is False)
try:
    ne.block_program(r"C:\a\app.exe", runner=runner(1, "weird")); check("other failure raises", False)
except ne.NetError:
    check("other failure raises", True)
check("block as admin", ne.block_program(r"C:\a\app.exe", as_admin=True, elevator=elev(0)) is True and calls[-1][0] == "admin")
try:
    ne.block_program(r"C:\a\app.exe", as_admin=True, elevator=elev(1)); check("admin failure raises", False)
except ne.NetError:
    check("admin failure raises", True)
try:
    ne.block_program(r"C:\Windows\System32\svchost.exe", runner=runner(0)); check("system program refused", False)
except ne.NetError:
    check("system program refused", True)
check("is_blocked yes", ne.is_blocked(r"C:\a.exe", runner=runner(0, "Rule Name: x\nAction: Block")))
check("is_blocked no", not ne.is_blocked(r"C:\a.exe", runner=runner(1, "No rules match the specified criteria.")))

class P:  # fake psutil
    class Process:
        def __init__(self, pid):
            if pid == 99: raise Exception("gone")
        def exe(self): return r"C:\Apps\game.exe"
check("program path", ne.program_path(5, P) == r"C:\Apps\game.exe" and ne.program_path(99, P) == "" and ne.program_path(0, P) == "")

# ---- UI
root = tk.Tk(); root.geometry("1000x900")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=5):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
state = {"rows": [row("8.8.8.8", "chrome.exe", 1), row("1.1.1.1", "game.exe", 2), row("192.168.1.2", "game.exe", 2)]}
log = {"alerts": [], "fw": [], "ask": [], "answers": []}
nt.NetworkTool.list_connections = staticmethod(lambda: list(state["rows"]))
nt.NetworkTool.program_path = staticmethod(lambda pid: {1: r"C:\Apps\chrome.exe", 2: r"C:\Apps\game.exe", 3: ""}.get(pid, ""))
nt.NetworkTool.alert = staticmethod(lambda t, b="": log["alerts"].append((t, b)))
def fw_block(path, as_admin=False):
    log["fw"].append(("block", path, as_admin))
    if not as_admin and state.get("need_admin"): return False
    return True
def fw_unblock(path, as_admin=False):
    log["fw"].append(("unblock", path, as_admin)); return True
nt.NetworkTool.block_program = staticmethod(fw_block)
nt.NetworkTool.unblock_program = staticmethod(fw_unblock)
def confirm(title, text, parent=None):
    log["ask"].append(title); return log["answers"].pop(0) if log["answers"] else True
nt.NetworkTool.confirm = staticmethod(confirm)

holder = tk.Frame(root); holder.pack(fill="both", expand=True)
t = nt.NetworkTool(holder, lambda: None); t.pack(fill="both", expand=True)
until(lambda: len(t.shown) == 3)
check("rows listed", len(t.shown) == 3)
check("empty watch hint", "empty" in t.watch_label.cget("text"))
iid_game = next(i for i, r in t.shown.items() if r["process"] == "game.exe" and r["raddr"] == "1.1.1.1")
t.tree.selection_set(iid_game); pump(.1)
check("watch button label", t.watch_btn.cget("text") == "Watch this program")
check("watch it", t.watch_selected() and t.watch == ["game.exe"])
check("no alert for an already online program", log["alerts"] == [])
check("button now stops watching", t.watch_btn.cget("text") == "Stop watching")
check("label lists it", "game.exe" in t.watch_label.cget("text"))
check("red tag only on its internet row", t.tree.item(iid_game, "tags") == ("watched",) and
      all("watched" not in t.tree.item(i, "tags") for i, r in t.shown.items() if r["process"] != "game.exe" or r["raddr"] != "1.1.1.1"))
check("count mentions watched", "1 from watched" in t.count_label.cget("text"), t.count_label.cget("text"))

# the program goes quiet, then goes online again -> alert
state["rows"] = [row("8.8.8.8", "chrome.exe", 1)]
t.refresh(); until(lambda: len(t.shown) == 1); pump(.1)
check("quiet: no alert", log["alerts"] == [])
state["rows"] = [row("8.8.8.8", "chrome.exe", 1), row("5.5.5.5", "game.exe", 2, rport=27015)]
t.refresh(); until(lambda: log["alerts"])
check("alert sent", len(log["alerts"]) == 1 and "game.exe" in log["alerts"][0][1] and "5.5.5.5:27015" in log["alerts"][0][1], log["alerts"])
check("status line warns", "game.exe" in t.conn_status.cget("text"))
check("no repeat while it stays online", (t.refresh(), pump(.4), len(log["alerts"]))[2] == 1)
t.watch_alert_var.set(False); t.toggle_watch_alert()
state["rows"] = [row("8.8.8.8", "chrome.exe", 1)]; t.refresh(); until(lambda: len(t.shown) == 1)
state["rows"] = [row("8.8.8.8", "chrome.exe", 1), row("5.5.5.5", "game.exe", 2)]; t.refresh(); until(lambda: len(t.shown) == 2); pump(.2)
check("alerts off: nothing sent", len(log["alerts"]) == 1)
check("alerts off shows in the label", "alerts are off" in t.watch_label.cget("text"))
t.watch_alert_var.set(True); t.toggle_watch_alert()

# stop watching
t.tree.selection_set(next(i for i, r in t.shown.items() if r["process"] == "game.exe")); pump(.1)
check("unwatch", t.watch_selected() and t.watch == [])
t.tree.selection_set(next(i for i, r in t.shown.items() if r["process"] == "game.exe")); t.watch_selected()

# ---- block
t.tree.selection_set(next(i for i, r in t.shown.items() if r["process"] == "chrome.exe")); pump(.1)
log["answers"][:] = [False]
check("declining does nothing", t.block_selected() is False and log["fw"] == [])
log["answers"][:] = [True]
check("block asks and goes", t.block_selected() and until(lambda: log["fw"]) and log["fw"][-1] == ("block", r"C:\Apps\chrome.exe", False))
until(lambda: t.blocked)
check("remembered as blocked", t.blocked == {r"C:\Apps\chrome.exe": "chrome.exe"} and "blocked" in t.conn_status.cget("text"))
# admin needed
state["need_admin"] = True
t.tree.selection_set(next(i for i, r in t.shown.items() if r["process"] == "game.exe")); pump(.1)
log["answers"][:] = [True, True]
t.block_selected(); until(lambda: ("block", r"C:\Apps\game.exe", True) in log["fw"])
check("admin retry after asking", ("block", r"C:\Apps\game.exe", False) in log["fw"] and ("block", r"C:\Apps\game.exe", True) in log["fw"])
until(lambda: r"C:\Apps\game.exe" in t.blocked)
check("blocked after admin", r"C:\Apps\game.exe" in t.blocked)
state["rows"] = [row("8.8.8.8", "chrome.exe", 1), row("5.5.5.5", "game.exe", 2)]
# admin declined
log["fw"].clear(); t.blocked.pop(r"C:\Apps\game.exe")
log["answers"][:] = [True, False]
t.block_selected(); until(lambda: "Nothing was changed" in t.conn_status.cget("text"))
check("admin declined changes nothing", r"C:\Apps\game.exe" not in t.blocked and log["fw"] == [("block", r"C:\Apps\game.exe", False)], log["fw"])
state["need_admin"] = False
# no path / system program
t.tree.selection_set(next(i for i, r in t.shown.items() if r["process"] == "chrome.exe")); pump(.1)
nt.NetworkTool.program_path = staticmethod(lambda pid: "")
check("no path refused", t.block_selected() is False and "where that program is" in t.conn_status.cget("text"))
nt.NetworkTool.program_path = staticmethod(lambda pid: r"C:\Windows\System32\svchost.exe")
check("system program refused in UI", t.block_selected() is False and "Windows itself" in t.conn_status.cget("text"))

# ---- blocked dialog / unblock
log["fw"].clear()
t.show_blocked(); pump(.2)
dlg = [w for w in t.winfo_children() if isinstance(w, nt.BlockedDialog)][0]
check("dialog lists blocked", dlg.listbox.size() == 1 and "chrome.exe" in dlg.listbox.get(0))
dlg.listbox.selection_set(0)
check("unblock", dlg.unblock_selected() and until(lambda: log["fw"]) and log["fw"][-1] == ("unblock", r"C:\Apps\chrome.exe", False))
until(lambda: not t.blocked)
check("no longer remembered", t.blocked == {})

# ---- saved settings
t.save(); cfg = core.load_config()["nettools"]
check("settings saved", cfg["watch"] == ["game.exe"] and cfg["watch_alert"] is True and cfg["blocked"] == {}, cfg)
t.destroy(); pump(.1)
t2 = nt.NetworkTool(tk.Frame(root), lambda: None); t2.pack()
check("watch list loads again", t2.watch == ["game.exe"] and "game.exe" in t2.watch_label.cget("text"))
check("background timer runs while watching", t2._auto is not None)
t2.destroy()
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
