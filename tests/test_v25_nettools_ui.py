import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app.tools import nettools as nt
from toolbox_app import net_engine as ne, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1000x900")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=5):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
def row(proto, la, lp, ra, rp, st, pid, name): return {"proto": proto, "laddr": la, "lport": lp, "raddr": ra, "rport": rp, "state": st, "pid": pid, "process": name}
DATA = [row("TCP", "192.168.1.5", 50000, "142.250.1.1", 443, "ESTABLISHED", 100, "chrome.exe"),
        row("TCP", "0.0.0.0", 135, "", 0, "LISTEN", 200, "svchost.exe"),
        row("UDP", "::", 5353, "", 0, "", 300, "mdns.exe"),
        row("TCP", "127.0.0.1", 8080, "127.0.0.1", 50001, "ESTABLISHED", 400, "node.exe"),
        row("TCP", "0.0.0.0", 445, "", 0, "LISTEN", 4, "System"),
        row("TCP", "192.168.1.5", 50002, "142.250.1.1", 443, "ESTABLISHED", 100, "chrome.exe"),
        row("TCP", "192.168.1.5", 50002, "142.250.1.1", 443, "ESTABLISHED", 100, "chrome.exe")]   # an exact duplicate
state = {"rows": list(DATA), "fail": None}
def read():
    if state["fail"]: raise state["fail"]
    return list(state["rows"])
nt.NetworkTool.list_connections = staticmethod(read)
ended = []
nt.NetworkTool.end_process = staticmethod(lambda pid: ended.append(pid))
tool = nt.NetworkTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
check("rows loaded, duplicates kept", len(tool.tree.get_children()) == 7 and "7 connections" in tool.count_label.cget("text") and "3 to the internet" in tool.count_label.cget("text"), tool.count_label.cget("text"))
check("default sort by program", [tool.tree.set(i, "process") for i in tool.tree.get_children()][:2] == ["chrome.exe", "chrome.exe"])
check("internet connections tagged", "outside" in tool.tree.item(tool.tree.get_children()[0], "tags") and "outside" not in tool.tree.item(tool.tree.get_children()[-1], "tags"))
tool.filter_var.set("chrome"); check("text filter", len(tool.tree.get_children()) == 3 and "3 connections" in tool.count_label.cget("text"))
tool.filter_var.set("443 chrome"); check("all words must match", len(tool.tree.get_children()) == 3)
tool.filter_var.set("zzz"); check("no match message", tool.count_label.cget("text") == "No connections match")
tool.filter_var.set("")
tool.udp_var.set(False); tool.apply_filter(); check("hide UDP", all(tool.tree.set(i, "proto") == "TCP" for i in tool.tree.get_children()) and len(tool.tree.get_children()) == 6)
tool.udp_var.set(True); tool.listen_var.set(True); tool.apply_filter(); check("hide idle", len(tool.tree.get_children()) == 4)
tool.local_var.set(True); tool.apply_filter(); check("hide local keeps only internet", len(tool.tree.get_children()) == 3)
tool.listen_var.set(False); tool.local_var.set(False); tool.apply_filter()
tool.sort_by("lport"); check("sort by port ascending", [tool.tree.set(i, "lport") for i in tool.tree.get_children()][0] == "135" and "▲" in tool.tree.heading("lport", "text"))
tool.sort_by("lport"); check("click again reverses", tool.sort_rev and "▼" in tool.tree.heading("lport", "text") and tool.tree.set(tool.tree.get_children()[0], "lport") == "50002")
tool.sort_by("pid"); check("sort resets direction on a new column", not tool.sort_rev and "▲" not in tool.tree.heading("lport", "text"))
tool.sort_by("laddr"); check("addresses sort numerically", tool.tree.set(tool.tree.get_children()[0], "laddr") in ("0.0.0.0", "127.0.0.1"))
tool.sort_by("process")
# selection survives refresh
first = tool.tree.get_children()[3]; tool.tree.selection_set(first); sel_row = tool.shown[first]
state["rows"].append(row("TCP", "10.0.0.1", 1, "8.8.8.8", 53, "ESTABLISHED", 500, "zzz.exe")); tool.refresh(); until(lambda: len(tool.tree.get_children()) == 8)
check("selection kept across a refresh", tool.selected_row() == sel_row)
check("refresh ignored while reading", (setattr(tool, "reading", True), tool.refresh())[1] is False and not setattr(tool, "reading", False))
# copy
check("copy selected", tool.copy_selected() and tool.selected_row()["process"] in tool.clipboard_get())
tool.tree.selection_remove(tool.tree.selection()); check("copy with nothing selected", tool.copy_selected() is False)
# end process
yes = [False]; messagebox.askyesno = lambda *a, **k: yes[0]
chrome = next(i for i in tool.tree.get_children() if tool.shown[i]["process"] == "chrome.exe"); tool.tree.selection_set(chrome)
check("close declined", tool.end_selected() is False and not ended)
yes[0] = True; check("close accepted", tool.end_selected() and ended == [100])
sysrow = next(i for i in tool.tree.get_children() if tool.shown[i]["pid"] == 4); tool.tree.selection_set(sysrow)
check("system can't be closed", tool.end_selected() is False and "can't be closed" in tool.conn_status.cget("text") and ended == [100])
def deny(pid): raise ne.NetError("Windows would not let Toolbox close that program.")
nt.NetworkTool.end_process = staticmethod(deny); tool.tree.selection_set(chrome)
check("close failure explained", tool.end_selected() is False and "would not let" in tool.conn_status.cget("text"))
# errors from reading
until(lambda: not tool.reading); state["fail"] = ne.NetError("Windows would not list the connections."); tool.refresh(); until(lambda: "would not list" in tool.conn_status.cget("text"))
check("read error shown, old list kept", "would not list" in tool.conn_status.cget("text") and len(tool.tree.get_children()) == 8, (tool.conn_status.cget("text"), len(tool.tree.get_children())))
until(lambda: not tool.reading); state["fail"] = ValueError("secret"); tool.refresh(); until(lambda: "could not be read" in tool.conn_status.cget("text"))
check("unknown error is generic", "secret" not in tool.conn_status.cget("text")); state["fail"] = None
# auto refresh
tool.auto_var.set(True); tool.toggle_auto(); state["rows"] = [DATA[0]]
check("auto refresh picks up changes", until(lambda: len(tool.tree.get_children()) == 1, 8))
tool.auto_var.set(False); tool.toggle_auto()
# devices
DEV = {"network": "192.168.1.0/24", "me": "192.168.1.5", "devices": [{"ip": "192.168.1.1", "mac": "aa:bb:cc:dd:ee:01", "host": "router", "you": False}, {"ip": "192.168.1.5", "mac": "aa:bb:cc:00:00:05", "host": "MYPC", "you": True}]}
def fake_scan(cancel=None, progress=None):
    for i in range(1, 6):
        if progress: progress(i, 5)
        time.sleep(.05)
    return DEV
nt.NetworkTool.find_devices = staticmethod(fake_scan)
tool.notebook.select(1); pump(.1)
check("copy before scanning", tool.copy_devices() is False and "Scan the network first" in tool.scan_label.cget("text"))
check("scan starts", tool.start_scan() and tool.scanning and tool.scan_btn.cget("text") == "Stop" and tool.start_scan() is False)
check("scan finishes", until(lambda: not tool.scanning) and len(tool.dev_tree.get_children()) == 2 and "Found 2 devices on 192.168.1.0/24" in tool.scan_label.cget("text"))
check("devices shown, this PC marked", tool.dev_tree.item("1", "values")[3] == "this PC" and tool.dev_tree.item("0", "values")[:3] == ("192.168.1.1", "aa:bb:cc:dd:ee:01", "router"))
check("copy list is tab separated", tool.copy_devices() and tool.clipboard_get().splitlines()[0] == "IP address\tMAC address\tName" and "192.168.1.1\taa:bb:cc:dd:ee:01\trouter" in tool.clipboard_get())
def slow_scan(cancel=None, progress=None):
    for i in range(200):
        if cancel.is_set(): raise ne.NetError("Stopped.")
        time.sleep(.02)
    return DEV
nt.NetworkTool.find_devices = staticmethod(slow_scan); tool.toggle_scan(); pump(.2); tool.toggle_scan()
check("stopping a scan", until(lambda: not tool.scanning) and tool.scan_btn.cget("text") == "Scan network" and len(tool.dev_tree.get_children()) == 2)
def no_net(cancel=None, progress=None): raise ne.NetError("This computer does not seem to be connected to a network.")
nt.NetworkTool.find_devices = staticmethod(no_net); tool.start_scan(); until(lambda: not tool.scanning)
check("scan error shown", "not seem to be connected" in tool.scan_label.cget("text"))
def crash(cancel=None, progress=None): raise KeyError("x")
nt.NetworkTool.find_devices = staticmethod(crash); tool.start_scan(); until(lambda: not tool.scanning)
check("unknown scan error is generic", "could not be finished" in tool.scan_label.cget("text"))
nt.NetworkTool.find_devices = staticmethod(slow_scan); tool.start_scan(); pump(.1); ev = tool.scan_cancel
tool.go_back(); pump(.1)
check("leaving cancels a scan", ev.is_set())
saved = core.load_config().get("nettools", {})
check("settings saved", saved.get("sort") == "process" and saved.get("tcp") is True and saved.get("auto") is False, saved)
tool.destroy()
t2 = nt.NetworkTool(root, lambda: None); pump(.2); check("loads again", t2.sort_col == "process"); t2.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
