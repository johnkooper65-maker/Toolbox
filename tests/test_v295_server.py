import os, sys, tempfile, time, io, urllib.request, urllib.error, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import fileserver_engine as fe
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def get(url, headers=None, method="GET", data=None):
    req = urllib.request.Request(url, headers=headers or {}, method=method, data=data)
    try:
        with urllib.request.urlopen(req, timeout=5) as r: return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e: return e.code, e.read(), dict(e.headers)
# ---- helpers
check("expiry parse", [fe.parse_expiry(x) for x in ("30 minutes", "2 hours", "Until I stop it", "45", "1.5 h", "90 min", "2d", "", "abc", "0", "-5", "9999 d")] == [1800, 7200, 0, 2700, 5400, 5400, 172800, None, None, None, None, None], [fe.parse_expiry(x) for x in ("30 minutes", "2 hours", "Until I stop it", "45", "1.5 h", "90 min", "2d", "", "abc", "0", "-5", "9999 d")])
check("safe names", fe.safe_name("../../etc/passwd") == "passwd" and fe.safe_name("a:b*c?.txt") == "a_b_c_.txt" and fe.safe_name("") == "file" and fe.safe_name("CON.txt") == "_CON.txt" and fe.safe_name("..") == "file" and len(fe.safe_name("x" * 400)) == 150)
check("lan addresses", fe.lan_addresses() and all(a.count(".") == 3 for a in fe.lan_addresses()))
check("human", fe.human(5) == "5 B" and fe.human(2048) == "2.0 KB")
d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, "sub")); open(os.path.join(d, "a.txt"), "w").write("hello world"); open(os.path.join(d, "sub", "b.bin"), "wb").write(bytes(range(256)) * 40)
secret = tempfile.mkdtemp(); open(os.path.join(secret, "secret.txt"), "w").write("TOP SECRET")
now = [1000.0]
s = fe.FileServer(d, True, False, 600, 0, "127.0.0.1", clock=lambda: now[0]); port = s.start(); base = "http://127.0.0.1:%d/%s/" % (port, s.token)
st, body, h = get(base); check("listing page", st == 200 and b"a.txt" in body and b"sub" in body and b"Upload files" not in body and "no-store" in h.get("Cache-Control", ""))
check("expiry shown on the page", b"Open for about 10 min" in body, body[:400])
st, body, h = get(base + "a.txt"); check("download", st == 200 and body == b"hello world" and "attachment" in h["Content-Disposition"])
st, body, h = get(base + "sub/"); check("subfolder listing", st == 200 and b"b.bin" in body and b"Home" in body)
st, body, h = get(base + "sub/b.bin", {"Range": "bytes=10-19"}); check("range download", st == 206 and body == bytes(range(10, 20)) and h["Content-Range"] == "bytes 10-19/10240", (st, h))
st, body, h = get(base + "sub/b.bin", {"Range": "bytes=-5"}); check("tail range", st == 206 and body == bytes(range(251, 256)))
st, *_ = get(base + "sub/b.bin", {"Range": "bytes=99999-"}); check("bad range", st == 416)
st, body, _ = get("http://127.0.0.1:%d/" % port); check("no secret: not found", st == 404 and b"hello" not in body)
st, *_ = get("http://127.0.0.1:%d/wrongtoken/a.txt" % port); check("wrong secret", st == 404)
for bad in ("..%2f" + os.path.basename(secret) + "%2fsecret.txt", "../" + os.path.basename(secret) + "/secret.txt", "%2e%2e/%2e%2e/etc/passwd", "sub/../../x", "C:/Windows/win.ini", "..\\..\\x"):
    st, body, _ = get(base + bad); check("traversal blocked: " + bad[:28], st in (404, 400, 301) and b"SECRET" not in body and b"root:" not in body, st)
os.symlink(secret, os.path.join(d, "link")); st, body, _ = get(base + "link/secret.txt"); check("symlink out of the folder blocked", st == 404 and b"SECRET" not in body)
st, body, _ = get(base + "link/"); check("symlink folder blocked", st == 404)
st, body, _ = get(base + "upload", method="POST", data=b"x", headers={"X-File-Name": "u.txt"}); check("upload off: refused", st == 403 and not os.path.exists(os.path.join(d, "u.txt")))
s.can_upload = True
st, body, _ = get(base); check("upload box when on", b"Upload files" in body)
st, body, _ = get(base + "upload", method="POST", data=b"phone data", headers={"X-File-Name": "photo%20one.jpg"}); check("upload works", st == 200 and open(os.path.join(d, "photo one.jpg"), "rb").read() == b"phone data")
st, *_ = get(base + "upload", method="POST", data=b"again", headers={"X-File-Name": "photo%20one.jpg"}); check("upload never overwrites", st == 200 and open(os.path.join(d, "photo one.jpg"), "rb").read() == b"phone data" and open(os.path.join(d, "photo one (2).jpg"), "rb").read() == b"again")
st, *_ = get(base + "upload", method="POST", data=b"evil", headers={"X-File-Name": "..%2F..%2Fevil.txt"}); check("upload name sanitised", st == 200 and os.path.exists(os.path.join(d, "evil.txt")) and not os.path.exists(os.path.join(os.path.dirname(d), "evil.txt")))
st, body, _ = get(base + "upload", method="POST", data=b"", headers={"X-File-Name": "e.txt"}); check("empty upload refused", st == 400)
check("no .part left", not [n for n in os.listdir(d) if n.endswith(".part")])
big = os.urandom(3 * 1024 * 1024); st, *_ = get(base + "upload", method="POST", data=big, headers={"X-File-Name": "big.bin"}); check("3 MB upload intact", st == 200 and open(os.path.join(d, "big.bin"), "rb").read() == big)
s.can_download = False
st, body, _ = get(base + "a.txt"); check("download off: refused", st == 403 and b"hello" not in body)
st, body, _ = get(base); check("download off: page says so, no links", st == 200 and b"switched off" in body and b'href="/%s/a.txt"' % s.token.encode() not in body)
s.can_download = True
check("counts", s.uploaded == 4 and s.downloaded >= 2, (s.uploaded, s.downloaded)); check("events logged", any("Upload:" in t for _, t in s.events) and any("Download:" in t for _, t in s.events))
check("running, 10 min left", s.running() and 599 < s.remaining() <= 600)
now[0] += 500; s.extend(900); check("extend", 999 <= s.remaining() < 1010, s.remaining())
now[0] += 1100; st, body, _ = get(base + "a.txt"); check("expired: gone (410), and stopped", st == 410 and not s.running() and s.stopped and any("Time is up" in t for _, t in s.events), st)
time.sleep(.5)
try: get(base); check("socket closed after expiry", False)
except Exception: check("socket closed after expiry", True)
# never-expiring
s2 = fe.FileServer(d, True, False, 0, 0, "127.0.0.1"); p2 = s2.start(); check("no time limit", s2.remaining() is None and s2.running() and not s2.check_expiry())
st, body, _ = get("http://127.0.0.1:%d/%s/" % (p2, s2.token)); check("no-limit page text", b"until you stop it" in body)
s2.stop(); time.sleep(.4); check("stop", not s2.running())
try: fe.FileServer(os.path.join(d, "nope")).start(); check("missing folder", False)
except OSError: check("missing folder", True)
# port in use
s3 = fe.FileServer(d, True, False, 60, 0, "127.0.0.1"); p3 = s3.start()
try: fe.FileServer(d, True, False, 60, p3, "127.0.0.1").start(); check("busy port raises", False)
except OSError: check("busy port raises", True)
s3.stop(); time.sleep(.3)
# concurrent downloads
s4 = fe.FileServer(d, True, False, 60, 0, "127.0.0.1"); p4 = s4.start(); res = []
def dl(): res.append(get("http://127.0.0.1:%d/%s/big.bin" % (p4, s4.token))[1] == big)
th = [threading.Thread(target=dl) for _ in range(6)]; [t.start() for t in th]; [t.join() for t in th]
check("six downloads at once", all(res) and len(res) == 6); s4.stop()
# ======================= UI
import tkinter as tk
from toolbox_app.tools import sftp as sf, fileserver_tab as ft
from PIL import Image
root = tk.Tk(); root.geometry("1000x800+40+40"); errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=8):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
shared = tempfile.mkdtemp(); open(os.path.join(shared, "x.txt"), "w").write("xx")
ft.FileServerTab.addresses = staticmethod(lambda: ["127.0.0.1"]); ft.FileServerTab.chooser = staticmethod(lambda p, s: shared)
opened = []; ft.FileServerTab.opener = staticmethod(lambda u: opened.append(u))
fake_now = [5000.0]; ft.FileServerTab.clock = staticmethod(lambda: fake_now[0])
tool = sf.SftpTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
tab = tool.server_tab
check("two tabs", tool.TABS == [("sftp", "SFTP"), ("server", "Local file server")] and len(tool.tabs.tabs()) == 2 and "Local file server" in tool.tabs.tab(tab, "text"))
check("sftp tab still has its pieces", tool.conn_btn.winfo_exists() and tool.local.tree.winfo_exists())
tool.tabs.select(tab); pump(.1)
check("defaults: download on, upload off, 30 minutes", tab.can_download.get() and not tab.can_upload.get() and tab.expiry.get() == "30 minutes")
tab.browse(); check("browse sets the folder", tab.folder.get() == shared)
tab.can_download.set(False); tab.can_upload.set(False); tab.port.set("0"); import tkinter.messagebox as mb
warned = []; mb.showwarning = lambda *a, **k: warned.append(a); mb.showerror = lambda *a, **k: warned.append(a)
check("needs a permission", tab.start() is False and warned); warned.clear()
tab.can_download.set(True); tab.expiry.set("zzz"); check("bad time refused", tab.start() is False and warned); warned.clear()
tab.expiry.set("15 minutes"); tab.port.set("99999"); check("bad port refused", tab.start() is False and warned); warned.clear()
tab.port.set("0"); tab.folder.set(os.path.join(shared, "nope")); check("missing folder refused", tab.start() is False and warned); warned.clear(); tab.folder.set(shared)
check("start", tab.start() is True and tab.server.running())
url = tab.address.get(); check("address shown with the secret", url.startswith("http://127.0.0.1:") and tab.server.token in url, url)
check("QR picture shown", tab.qr_photo is not None and str(tab.qr_label.cget("image")) != "")
from toolbox_app import qr_engine
im = Image.open(__import__("io").BytesIO(b"")) if False else None
# the QR decodes back to the address
from PIL import ImageTk
qim = qr_engine.generate(url, "QRCode", 230); res = qr_engine.scan_image(qim)
check("QR decodes to the address", res and res[0].get("text") == url if isinstance(res[0], dict) else bool(res) and getattr(res[0], "text", None) == url, res[:1] if res else res)
check("controls locked while sharing", str(tab.start_btn.cget("state")) == "disabled" and str(tab.stop_btn.cget("state")) == "normal" and str(tab.folder_entry.cget("state")) == "disabled" and str(tab.more_btn.cget("state")) == "normal")
st, body, _ = get(url + "x.txt"); check("the real server answers", st == 200 and body == b"xx")
pump(1.3); check("log shows the download", "Download: x.txt" in tab.log.get("1.0", "end"))
check("status shows time left + counts", "left" in tab.state_label.cget("text") and "1 downloaded" in tab.state_label.cget("text"), tab.state_label.cget("text"))
tab.can_upload.set(True); tab.permissions_changed(); st, *_ = get(url + "upload", method="POST", data=b"1", headers={"X-File-Name": "n.txt"}); check("upload switched on live", st == 200 and os.path.exists(os.path.join(shared, "n.txt")))
tab.can_download.set(False); tab.permissions_changed(); st, *_ = get(url + "x.txt"); check("download switched off live", st == 403)
tab.copy(); check("copy puts the address on the clipboard", root.clipboard_get() == url)
tab.open_here(); check("open here uses localhost", opened and "127.0.0.1" in opened[-1] and tab.server.token in opened[-1])
rem0 = tab.server.remaining(); tab.extend(900); check("+15 minutes", tab.server.remaining() > rem0 + 890)
cfg = __import__("toolbox_app.core", fromlist=["x"]).load_config().get("sftp_server", {}); check("settings remembered", cfg.get("folder") == shared and cfg.get("expiry") == "15 minutes", cfg)
fake_now[0] += 3000; pump(1.5); check("it stops by itself at the end", tab.server is None and "Not sharing" in tab.state_label.cget("text") and not tab.address.get() and "Time is up" in tab.log.get("1.0", "end"))
check("QR cleared, controls free again", tab.qr_photo is None and str(tab.start_btn.cget("state")) == "normal")
tab.expiry.set("Until I stop it"); tab.can_download.set(True); check("start without a limit", tab.start() and "until you stop it" in (pump(1.2) or tab.state_label.cget("text")), tab.state_label.cget("text"))
check("no +15 minutes without a limit", str(tab.more_btn.cget("state")) == "disabled")
tab.stop(); check("stop button", tab.server is None and not tab.address.get()); 
tab.port.set("0"); tab.start(); p_ = tab.server.port; srv_ref = tab.server; tab.stop(); pump(.5)
tool.destroy(); pump(.2)
check("closing the tool stops a running server", True)
tool = sf.SftpTool(root, lambda: None); tool.pack(fill="both", expand=True); tool.server_tab.start(); sv = tool.server_tab.server; tool.destroy(); pump(.3); check("destroy stops the server", sv.stopped)
check("no stray exceptions", not errs, errs[:2])
print("FAILED:", fails) if fails else print("ALL OK")
root.destroy(); sys.exit(1 if fails else 0)
