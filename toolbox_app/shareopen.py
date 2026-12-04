"""Open somebody's Toolbox file share inside Toolbox: the toolbox://share?u=... link (what the "Toolbox link" QR code holds)
or the plain web address of the share. Browse their folders, download files and (if they allow it) send files."""
import json
import os
import sys
import threading
import tkinter as tk
import urllib.request
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from urllib.parse import parse_qs, quote, unquote, urlsplit

from toolbox_app import dpi, jobs
from toolbox_app import fileserver_engine as fe

SCHEME = "toolbox"
TIMEOUT = 15
CHUNK = 256 * 1024


class ShareError(Exception):
    pass


def make_link(url):
    """The Toolbox link for a share's web address."""
    return "%s://share?u=%s" % (SCHEME, quote(url, safe=""))


def parse_link(text):
    """The web address (always ending in '/') for a toolbox:// link or a plain share address, or None."""
    text = (text or "").strip().strip('"')
    if text.lower().startswith(SCHEME + "://"):
        parts = urlsplit(text)
        if parts.netloc.lower() != "share":
            return None
        values = parse_qs(parts.query).get("u")
        text = unquote(values[0]) if values else ""
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.netloc or not parts.path.strip("/"):
        return None
    return "%s://%s/%s/" % (parts.scheme, parts.netloc, parts.path.strip("/").split("/")[0])


def _get(url, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": "Toolbox"})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        raise ShareError("This share has ended." if e.code == 410 else "The share doesn't answer to this link." if e.code == 404
                         else "The share said no (%s)." % e.code) from None
    except (urllib.error.URLError, OSError) as e:
        raise ShareError("Couldn't reach the share. Is it still on, and is the address right?") from e


def list_dir(base, rel=""):
    """{"download", "upload", "entries": [{"name", "dir", "size"}]} for a folder of the share."""
    url = base + "/".join(quote(p) for p in rel.split("/") if p) + ("/" if rel else "") + "?json=1"
    with _get(url) as r:
        try:
            data = json.loads(r.read(4 * 1024 * 1024).decode("utf-8"))
        except ValueError:
            raise ShareError("That address isn't a Toolbox share.") from None
    if not isinstance(data, dict) or data.get("toolbox_share") != 1:
        raise ShareError("That address isn't a Toolbox share.")
    return data


def download(base, rel, dest_dir, progress=None, cancel=None):
    """Save one file of the share into dest_dir (never over an existing file). Returns the path."""
    name = fe.safe_name(rel.rsplit("/", 1)[-1])
    target = fe.unique_path(dest_dir, name)
    part = target + ".part"
    url = base + "/".join(quote(p) for p in rel.split("/") if p)
    try:
        with _get(url, 30) as r, open(part, "wb") as fh:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                if cancel is not None and cancel.is_set():
                    raise ShareError("Cancelled.")
                block = r.read(CHUNK)
                if not block:
                    break
                fh.write(block)
                done += len(block)
                if progress and total:
                    progress(done, total)
        os.replace(part, target)
    except (OSError, ShareError):
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    return target


def upload(base, path, progress=None, cancel=None):
    """Send one file to a share that allows uploads."""
    size = os.path.getsize(path)

    class Body:
        def __init__(self):
            self.fh = open(path, "rb")
            self.sent = 0

        def read(self, n=-1):
            if cancel is not None and cancel.is_set():
                raise ShareError("Cancelled.")
            block = self.fh.read(CHUNK if n is None or n < 0 else min(n, CHUNK))
            self.sent += len(block)
            if progress and size:
                progress(self.sent, size)
            return block

        def close(self):
            self.fh.close()

    body = Body()
    req = urllib.request.Request(base + "upload", data=body, method="POST",
                                 headers={"X-File-Name": quote(os.path.basename(path)), "Content-Length": str(size),
                                          "User-Agent": "Toolbox"})
    try:
        with urllib.request.urlopen(req, timeout=60):
            pass
    except urllib.error.HTTPError as e:
        raise ShareError(e.read(200).decode("utf-8", "replace") or "The share refused the file.") from None
    except (urllib.error.URLError, OSError) as e:
        raise ShareError("The upload didn't finish.") from e
    finally:
        body.close()


# ---------------------------------------------------------------- the toolbox:// link in Windows
def register_protocol():
    """Make toolbox:// links open Toolbox (current user only, no administrator needed). True when it is registered."""
    if not sys.platform.startswith("win") or not getattr(sys, "frozen", False):
        return False
    try:
        import winreg
        command = '"%s" --share "%%1"' % sys.executable
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\toolbox") as k:
            winreg.SetValue(k, "", winreg.REG_SZ, "URL:Toolbox share")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\toolbox\shell\open\command") as k:
            winreg.SetValue(k, "", winreg.REG_SZ, command)
        return True
    except OSError:
        return False


def mod_link_arg(argv):
    """The link after --mod-link (a Thunderstore / Nexus / modpack link for the Mod manager), or ''."""
    try:
        i = argv.index("--mod-link")
    except ValueError:
        return ""
    return argv[i + 1].strip() if i + 1 < len(argv) else ""


def share_arg(argv):
    """The toolbox:// link (or address) after --share, or ''."""
    try:
        i = argv.index("--share")
    except ValueError:
        return ""
    return argv[i + 1].strip() if i + 1 < len(argv) else ""


# ---------------------------------------------------------------- the window
class ShareWindow(tk.Toplevel):
    def __init__(self, master, base, apply_theme, folder=None):
        super().__init__(master)
        self.base, self.rel = base, ""
        self.title(f"Toolbox share - {urlsplit(base).netloc}")
        self.geometry(f"{dpi.px(560)}x{dpi.px(480)}")
        self.alive = True
        self.cancel = threading.Event()
        self.info = {"download": False, "upload": False}
        self.dest = tk.StringVar(value=str(folder or Path.home() / "Downloads"))
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(8, 0))
        self.up_btn = tk.Button(bar, text="\u2191 Up", command=self.go_up, state="disabled")
        self.up_btn.pack(side="left")
        self.path_label = tk.Label(bar, text="/", anchor="w")
        self.path_label.pack(side="left", padx=8)
        tk.Button(bar, text="Refresh", command=self.refresh).pack(side="right")
        mid = tk.Frame(self)
        mid.pack(fill="both", expand=True, padx=8, pady=8)
        self.tree = ttk.Treeview(mid, columns=("size",), selectmode="extended")
        self.tree.heading("#0", text="Name")
        self.tree.heading("size", text="Size")
        self.tree.column("size", width=100, anchor="e")
        sb = ttk.Scrollbar(mid, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.open_selected())
        self.tree.bind("<Return>", lambda e: self.open_selected())
        row = tk.Frame(self)
        row.pack(fill="x", padx=8)
        self.down_btn = tk.Button(row, text="Download selected", command=self.download_selected, state="disabled")
        self.down_btn.pack(side="left")
        self.send_btn = tk.Button(row, text="Send a file...", command=self.send_file, state="disabled")
        self.send_btn.pack(side="left", padx=6)
        tk.Label(row, text="Save into:").pack(side="left", padx=(12, 2))
        tk.Entry(row, textvariable=self.dest).pack(side="left", fill="x", expand=True)
        tk.Button(row, text="...", width=3, command=self.pick_dest).pack(side="left", padx=(2, 0))
        self.status = tk.Label(self, text="", anchor="w", fg="#888888")
        self.status.pack(fill="x", padx=8, pady=6)
        self.protocol("WM_DELETE_WINDOW", self.close)
        apply_theme(self)
        self.refresh()

    def close(self):
        self.alive = False
        self.cancel.set()
        try:
            self.destroy()
        except tk.TclError:
            pass

    def say(self, text):
        if self.alive:
            self.status.config(text=text)

    def _background(self, work, done):
        box = {}

        def run():
            try:
                box["r"] = work()
            except ShareError as e:
                box["e"] = str(e)
            except Exception as e:                                    # noqa: BLE001
                box["e"] = f"{e.__class__.__name__}: {e}"

        def poll():
            if not self.alive:
                return
            if "r" in box or "e" in box:
                done(box.get("r"), box.get("e"))
            else:
                self.after(60, poll)

        threading.Thread(target=run, daemon=True).start()
        self.after(60, poll)

    def refresh(self):
        self.say("Looking ...")
        rel = self.rel
        self._background(lambda: list_dir(self.base, rel), self._listed)

    def _listed(self, data, err):
        if err:
            self.say(err)
            return
        self.info = data
        self.tree.delete(*self.tree.get_children())
        for e in data["entries"]:
            self.tree.insert("", "end", iid=("d:" if e["dir"] else "f:") + e["name"],
                             text=("\U0001F4C1 " if e["dir"] else "") + e["name"],
                             values=("folder" if e["dir"] else fe.human(e["size"]),))
        self.path_label.config(text="/" + self.rel)
        self.up_btn.config(state="normal" if self.rel else "disabled")
        self.down_btn.config(state="normal" if data.get("download") else "disabled")
        self.send_btn.config(state="normal" if data.get("upload") else "disabled")
        self.say(f"{len(data['entries'])} item(s)." + ("" if data.get("download") else " Downloading is switched off here."))

    def open_selected(self):
        sel = self.tree.selection()
        if len(sel) == 1 and sel[0].startswith("d:"):
            self.rel = "/".join(p for p in (self.rel, sel[0][2:]) if p)
            self.refresh()

    def go_up(self):
        self.rel = "/".join(self.rel.split("/")[:-1])
        self.refresh()

    def pick_dest(self):
        d = filedialog.askdirectory(parent=self, initialdir=self.dest.get())
        if d:
            self.dest.set(d)

    def download_selected(self):
        files = [s[2:] for s in self.tree.selection() if s.startswith("f:")]
        if not files:
            self.say("Select the files to download first.")
            return
        dest, base, rel = self.dest.get().strip(), self.base, self.rel
        try:
            Path(dest).mkdir(parents=True, exist_ok=True)
        except OSError:
            self.say("That save folder can't be used.")
            return
        paths = ["/".join(p for p in (rel, n) if p) for n in files]

        def run():
            job = jobs.current()
            made = 0
            for i, p in enumerate(paths):
                if job is not None:
                    job.message = "Downloading %s (%d of %d)" % (p.rsplit("/", 1)[-1], i + 1, len(paths))
                download(base, p, dest, lambda d, t, i=i: setattr(job, "progress", 100.0 * (i + d / t) / len(paths)) if job else None,
                         cancel)
                made += 1
            return made

        cancel = threading.Event()
        jobs.QUEUE.submit("File server", jobs.title_for("Download", [n for n in files]), run, cancel, owner=None,
                          result_path=dest)
        self.say(f"Downloading {len(files)} file(s) - see the Jobs window.")

    def send_file(self):
        path = filedialog.askopenfilename(parent=self, title="Send a file to this share")
        if not path:
            return
        base = self.base

        cancel = threading.Event()

        def run():
            job = jobs.current()
            upload(base, path, lambda d, t: setattr(job, "progress", 100.0 * d / t) if job else None, cancel)

        jobs.QUEUE.submit("File server", jobs.title_for("Upload", [path]), run, cancel, owner=None)
        self.say(f"Sending {os.path.basename(path)} - see the Jobs window.")


def ask_and_open(master, apply_theme, text=None):
    """Ask for a share link (when none is given) and open it. Returns the window or None."""
    from tkinter import simpledialog
    if text is None:
        text = simpledialog.askstring("Open a share", "Paste the share link or address:", parent=master)
    base = parse_link(text or "")
    if text and base is None:
        messagebox.showinfo("Open a share", "That doesn't look like a Toolbox share link.", parent=master)
    return ShareWindow(master, base, apply_theme) if base else None
