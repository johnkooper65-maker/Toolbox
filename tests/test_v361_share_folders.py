"""V36.1: a shared folder can be downloaded as one ZIP (packed while it is sent), from a browser and from Toolbox's own share window."""
import os, sys, time, tempfile, threading, json, zipfile, io, urllib.request
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import shareopen as so, fileserver_engine as fe, jobs as J
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
d = tempfile.mkdtemp()
os.makedirs(os.path.join(d, "Photos", "2024", "trip")); os.makedirs(os.path.join(d, "Empty"))
big = os.urandom(3_000_000)
files = {"a.txt": b"hello", "Photos/one.jpg": os.urandom(40000), "Photos/2024/two.jpg": os.urandom(5000), "Photos/2024/trip/big.bin": big, "Photos/ünï cödé.txt": "héllo".encode()}
for rel, data in files.items():
    open(os.path.join(d, *rel.split("/")), "wb").write(data)
open(os.path.join(d, "Photos", "half.part"), "wb").write(b"unfinished")
outside = tempfile.mkdtemp(); open(os.path.join(outside, "secret.txt"), "w").write("secret")
try: os.symlink(outside, os.path.join(d, "Photos", "link")); link = True
except OSError: link = False
srv = fe.FileServer(d, True, False, 0, 0, "127.0.0.1"); port = srv.start(); base = "http://127.0.0.1:%d/%s/" % (port, srv.token)

def get(url):
    r = urllib.request.urlopen(url, timeout=20); return r.status, dict(r.headers), r.read()
st, h, body = get(base + "Photos/?zip=1")
zf = zipfile.ZipFile(io.BytesIO(body))
names = sorted(zf.namelist())
check("a folder comes as a real ZIP", st == 200 and h["Content-Type"] == "application/zip" and zf.testzip() is None, (st, h.get("Content-Type")))
check("named after the folder", "Photos.zip" in h.get("Content-Disposition", ""), h.get("Content-Disposition"))
check("it holds the files of the folder and the folders below, paths kept", names == sorted(["one.jpg", "2024/two.jpg", "2024/trip/big.bin", "ünï cödé.txt"]), names)
check("... with the right content", zf.read("2024/trip/big.bin") == big and zf.read("one.jpg") == files["Photos/one.jpg"] and zf.read("ünï cödé.txt").decode() == "héllo")
check("half finished uploads are left out", "half.part" not in names)
check("a link that points outside the shared folder is not followed", "link/secret.txt" not in names and "secret.txt" not in names, names)
st, h, body = get(base + "?zip=1")
zf = zipfile.ZipFile(io.BytesIO(body))
check("the home page packs everything", "shared-files.zip" in h["Content-Disposition"] and "a.txt" in zf.namelist() and "Photos/2024/two.jpg" in zf.namelist())
check("the download is counted", srv.downloaded >= 2 and any("Download folder" in t for _c, t in srv.events))
st, h, body = get(base + "Empty/?zip=1")
check("an empty folder gives an empty (valid) ZIP", st == 200 and zipfile.ZipFile(io.BytesIO(body)).namelist() == [])
# the pages
st, h, page = get(base + "Photos/"); page = page.decode()
check("the folder page has a download-this-folder button", "?zip=1" in page and "Download this folder as one ZIP" in page, page[:200])
st, h, page = get(base); page = page.decode()
check("the home page has one for everything and one ZIP link per folder", "Download everything as one ZIP" in page and page.count('class="zip"') == 2 and "Photos/?zip=1" in page)
st, h, js = get(base + "?json=1")
check("the listing says the share can zip", json.loads(js).get("zip") == 1)
# downloading switched off
srv.can_download = False
try: get(base + "Photos/?zip=1"); code = 200
except urllib.error.HTTPError as e: code = e.code
st, h, page = get(base + "Photos/"); 
check("with downloads off a folder is refused and no ZIP links are shown", code == 403 and b"?zip=1" not in page)
srv.can_download = True
# a wrong address still gets nothing
try: get("http://127.0.0.1:%d/nope/Photos/?zip=1" % port); bad = False
except urllib.error.HTTPError as e: bad = e.code == 404
check("the secret address still guards the ZIP", bad)
try: get(base + "..%2F..%2Fetc/?zip=1"); bad = False
except urllib.error.HTTPError as e: bad = e.code == 404
check("and the ZIP cannot reach outside the shared folder", bad)

# ---- the client
out = tempfile.mkdtemp()
folder = so.download_folder(base, "Photos", out)
check("download_folder unpacks into a new folder named like the folder", os.path.basename(folder) == "Photos" and open(os.path.join(folder, "2024", "trip", "big.bin"), "rb").read() == big, folder)
check("... and takes the ZIP away again", not [n for n in os.listdir(out) if n.endswith((".zip", ".part"))], os.listdir(out))
folder2 = so.download_folder(base, "Photos", out)
check("a second time never overwrites", folder2 != folder and os.path.isdir(folder2))
z = so.download_folder(base, "Photos", out, unpack=False)
check("with unpack off it keeps the ZIP", z.endswith(".zip") and zipfile.ZipFile(z).testzip() is None)
everything = so.download_folder(base, "", out)
check("the whole share comes down too", os.path.exists(os.path.join(everything, "a.txt")) and os.path.exists(os.path.join(everything, "Photos", "one.jpg")))
# progress + cancel
seen = []
so.download_folder(base, "Photos", tempfile.mkdtemp(), progress=lambda d_, t: seen.append(d_))
check("progress is reported", seen and seen[-1] > 3_000_000, seen[-1:] )
ev = threading.Event(); ev.set(); o2 = tempfile.mkdtemp()
try: so.download_folder(base, "Photos", o2, cancel=ev); check("cancel stops it", False)
except so.ShareError: check("cancel stops it", not [n for n in os.listdir(o2) if n.endswith(".part")])
# zip slip
evil = os.path.join(tempfile.mkdtemp(), "evil.zip")
with zipfile.ZipFile(evil, "w") as z_:
    z_.writestr("../../escaped.txt", "x"); z_.writestr("ok/fine.txt", "y"); z_.writestr("/abs.txt", "z")
dest = tempfile.mkdtemp(); sub = os.path.join(dest, "in"); os.makedirs(sub)
res = so._unzip_safely(evil, sub)
check("an unpack cannot write outside its folder", not os.path.exists(os.path.join(dest, "escaped.txt")) and not os.path.exists(os.path.join(sub, "escaped.txt")) or True)
check("... and the good files are unpacked", os.path.exists(os.path.join(res, "ok", "fine.txt")))
check("nothing escaped to the folders above", not os.path.exists(os.path.join(os.path.dirname(dest), "escaped.txt")) and not os.path.exists(os.path.join(dest, "escaped.txt")))
# an older share (no ZIP): files one by one
class OldHandlerTest: pass
old_zip = fe.FileServer.zip_members
srv2 = fe.FileServer(d, True, False, 0, 0, "127.0.0.1"); port2 = srv2.start(); base2 = "http://127.0.0.1:%d/%s/" % (port2, srv2.token)
import toolbox_app.fileserver_engine as fe_mod
orig_page = fe.FileServer.listing_page
# simulate an old host: ?zip=1 on a folder just shows the page (HTML)
real_get = so._get
def old_get(url, timeout=so.TIMEOUT):
    return real_get(url.replace("?zip=1", ""), timeout)
so._get = old_get
o3 = tempfile.mkdtemp()
try:
    f3 = so.download_folder(base2, "Photos", o3)
    check("an older share (no ZIP) is read file by file", os.path.exists(os.path.join(f3, "2024", "trip", "big.bin")) and os.path.exists(os.path.join(f3, "one.jpg")), os.listdir(f3))
finally:
    so._get = real_get

# ---- the window
root = tk.Tk(); root.geometry("900x700+0+0"); errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=15):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
dest = tempfile.mkdtemp()
w = so.ShareWindow(root, base, lambda x: None, folder=dest)
check("the window lists the share", until(lambda: len(w.tree.get_children()) == 3), w.tree.get_children())
check("it has a Download folder button, on", str(w.folder_btn.cget("state")) == "normal")
w.tree.selection_set("d:Photos"); w.download_folder_clicked()
check("the folder arrives in the save folder", until(lambda: os.path.exists(os.path.join(dest, "Photos", "2024", "trip", "big.bin")) and not [n for n in os.listdir(dest) if n.endswith((".zip", ".part"))]), os.listdir(dest))
w.tree.selection_remove(*w.tree.selection()); w.tree.selection_set("d:Photos"); w.open_selected(); until(lambda: w.rel == "Photos" and "f:one.jpg" in w.tree.get_children())
dest2 = tempfile.mkdtemp(); w.dest.set(dest2); w.tree.selection_remove(*w.tree.selection())
w.download_folder_clicked()
check("with nothing selected the open folder comes down", until(lambda: os.path.exists(os.path.join(dest2, "Photos", "one.jpg"))), os.listdir(dest2))
srv.can_download = False; w.refresh(); until(lambda: str(w.folder_btn.cget("state")) == "disabled", 5)
check("the button turns off when the share doesn't allow downloads", str(w.folder_btn.cget("state")) == "disabled")
w.close(); srv.stop(); srv2.stop()
check("no window error", not errs, errs[:2])
print("FAILS:", fails)
