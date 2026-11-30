import os, sys, time, tempfile, threading, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import shareopen as so, fileserver_engine as fe, jobs as J, qr_engine
from toolbox_app.tools import fileserver_tab as FT
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
# ---- links
u = "http://203.0.113.5:8123/abcDEF123/"
l = so.make_link(u)
check("link made", l.startswith("toolbox://share?u=") and "%3A" in l, l)
check("link parsed back", so.parse_link(l) == u)
check("plain address parsed", so.parse_link("http://192.168.1.4:9000/tok/sub/x") == "http://192.168.1.4:9000/tok/")
check("quotes/space tolerated", so.parse_link('  "%s" ' % l) == u)
check("junk refused", all(so.parse_link(x) is None for x in ("", None, "hello", "ftp://a/b", "http://a/", "toolbox://other?u=x", "toolbox://share", "toolbox://share?u=")))
check("share_arg finds the link", so.share_arg(["x.exe", "--share", l]) == l and so.share_arg(["x.exe"]) == "", so.share_arg(["x.exe", "--share", l]))
# ---- engine + window
d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, "sub")); open(os.path.join(d, "a.txt"), "w").write("hello"); open(os.path.join(d, "sub", "b.bin"), "wb").write(os.urandom(5000))
srv = fe.FileServer(d, True, True, 0, 0, "127.0.0.1"); port = srv.start(); base = "http://127.0.0.1:%d/%s/" % (port, srv.token)
data = so.list_dir(base)
check("listing json", data.get("toolbox_share") == 1 and data["download"] and data["upload"] and {e["name"] for e in data["entries"]} == {"a.txt", "sub"}, data)
check("sub listing", [e["name"] for e in so.list_dir(base, "sub")["entries"]] == ["b.bin"])
try: so.list_dir("http://127.0.0.1:%d/wrongtoken/" % port); check("wrong token refused", False)
except so.ShareError: check("wrong token refused", True)
out = tempfile.mkdtemp()
p = so.download(base, "sub/b.bin", out); check("download", open(p, "rb").read() == open(os.path.join(d, "sub", "b.bin"), "rb").read() and not [n for n in os.listdir(out) if n.endswith(".part")])
p2 = so.download(base, "sub/b.bin", out); check("never overwrites", p2 != p and os.path.exists(p2))
src = os.path.join(tempfile.mkdtemp(), "up.txt"); open(src, "w").write("sent")
so.upload(base, src); check("upload", open(os.path.join(d, "up.txt")).read() == "sent")
ev = threading.Event(); ev.set()
try: so.download(base, "a.txt", out, cancel=ev); check("cancel", False)
except so.ShareError: check("cancel", not [n for n in os.listdir(out) if n.endswith(".part")])
root = tk.Tk(); root.geometry("900x700+0+0"); errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=8):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
w = so.ShareWindow(root, base, lambda x: None, folder=out)
check("window lists", until(lambda: len(w.tree.get_children()) == 3), w.tree.get_children())
w.tree.selection_set("d:sub"); w.open_selected()
check("window opens a folder", until(lambda: w.tree.get_children() == ("f:b.bin",)) and w.rel == "sub")
check("buttons follow the share's permissions", str(w.down_btn.cget("state")) == "normal" and str(w.send_btn.cget("state")) == "normal")
w.tree.selection_set("f:b.bin"); before = set(os.listdir(out)); w.download_selected()
check("download is a job and arrives", until(lambda: len(set(os.listdir(out)) - before) == 1 and not [x for x in J.QUEUE.snapshot(statuses=J.LIVE) if x.tool == "File server"]), os.listdir(out))
done = [x for x in J.QUEUE.snapshot() if x.tool == "File server"]
check("job recorded", done and done[-1].status == "done", [(x.title, x.status) for x in done])
w.go_up(); check("up", until(lambda: len(w.tree.get_children()) == 3) and w.rel == "")
so.filedialog.askopenfilename = lambda **k: src
w.send_file(); check("send is a job and arrives", until(lambda: os.path.exists(os.path.join(d, "up (2).txt"))))
srv.can_download = False; w.refresh(); check("download off shows", until(lambda: str(w.down_btn.cget("state")) == "disabled"))
srv.stop(); pump(.3); w.refresh(); check("ended share says so", until(lambda: "ended" in w.status.cget("text") or "reach" in w.status.cget("text")), w.status.cget("text"))
w.close(); check("window closes", not w.winfo_exists())
shown = []; so.messagebox.showinfo = lambda *a, **k: shown.append(a)
check("bad link: message, no window", so.ask_and_open(root, lambda x: None, "nonsense") is None and shown)
# ---- the tab
folder = tempfile.mkdtemp(); save_config({"keys_prompt_done": True, "settings": {"intro": False}, FT.SETTINGS_KEY: {"folder": folder}})
class Tool(tk.Frame): pass
tool = Tool(root); tool.pack()
FT.FileServerTab.addresses = staticmethod(lambda: ["192.168.1.7"])
reg = []; so.register_protocol = lambda *a, **k: reg.append(1)
tab = FT.FileServerTab(tool, tool); tab.pack(fill="both", expand=True); pump(.2)
tab.folder.set(folder); tab.port.set("0")
check("QR shows the web link by default", tab.qr_mode.get() == FT.QR_MODES[0])
check("starts", tab.start() is True and tab.server.running())
check("Toolbox link button on", str(tab.tb_btn.cget("state")) == "normal")
web = tab.address.get(); check("link is the Toolbox link", tab.toolbox_link() == so.make_link(web) and tab.copy_toolbox_link() and root.clipboard_get() == so.make_link(web))
tab.qr_mode.set(FT.QR_MODES[1]); tab.show_address()
res = qr_engine.scan_image(qr_engine.generate(so.make_link(web), "QRCode", 230))
check("QR holds the Toolbox link when chosen", tab.qr_photo is not None and res)
opened = []; FT.FileServerTab.opener = staticmethod(lambda x: opened.append(x)); tab.open_here()
check("Open here still goes to this PC", opened and opened[0].startswith("http://127.0.0.1:"), opened)
tab.stop(); pump(.3)
check("the Toolbox link registers the toolbox:// protocol", len(reg) >= 1, reg)
check("no Tk errors", not errs, errs[:2])
srv.stop()
print("FAILS:", fails); sys.exit(1 if fails else 0)
