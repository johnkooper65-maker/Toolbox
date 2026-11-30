"""SFTP: browse a server next to your own computer and move files between them (like FileZilla)."""
import os
import posixpath
import queue
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, simpledialog, ttk

from toolbox_app import jobs
from toolbox_app import sftp_engine as se
from toolbox_app.core import BaseTool, Cancelled, bind_delete, load_config, log_error, save_config

paramiko = se.paramiko

SETTINGS_KEY = "sftp"
UP = ".."


def _when(ts):
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else ""
    except (OverflowError, OSError, ValueError):
        return ""


def _clock(seconds):
    seconds = int(max(0, seconds))
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}" if seconds >= 3600 else \
        f"{seconds // 60}:{seconds % 60:02d}"


class Pane:
    """One file list (this computer or the server) with its path bar."""

    def __init__(self, tool, parent, title, remote):
        self.tool, self.remote = tool, remote
        self.path, self.entries = "", []
        self.frame = tk.Frame(parent)
        tk.Label(self.frame, text=title, font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        bar = tk.Frame(self.frame)
        bar.pack(fill="x", pady=(2, 4))
        self.up_btn = tk.Button(bar, text="↑", width=3, command=self.go_up)
        self.up_btn.pack(side="left")
        self.path_var = tk.StringVar()
        self.entry = tk.Entry(bar, textvariable=self.path_var)
        self.entry.pack(side="left", fill="x", expand=True, padx=4)
        self.entry.bind("<Return>", lambda e: self.go(self.path_var.get()))
        self.go_btn = tk.Button(bar, text="Go", width=4, command=lambda: self.go(self.path_var.get()))
        self.go_btn.pack(side="left")
        self.refresh_btn = tk.Button(bar, text="↻", width=3, command=self.refresh)
        self.refresh_btn.pack(side="left", padx=(4, 0))
        box = tk.Frame(self.frame)
        box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(box, columns=("name", "size", "date"), show="headings", height=11,
                                 selectmode="extended")
        for col, text, width in (("name", "Name", 170), ("size", "Size", 70), ("date", "Modified", 130)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="e" if col == "size" else "w", stretch=col == "name")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", self.on_double)
        self.tree.bind("<F5>", lambda e: self.refresh())
        self.tree.bind("<BackSpace>", lambda e: self.go_up())
        self.buttons = tk.Frame(self.frame)
        self.buttons.pack(fill="x", pady=(4, 0))

    # ---- navigation
    def join(self, name):
        if self.remote:
            return posixpath.join(self.path, name)
        return str(Path(self.path) / name) if self.path else name

    def parent_of(self, path):
        if self.remote:
            return posixpath.dirname(path.rstrip("/")) or "/"
        p = Path(path)
        return "" if p.parent == p and os.name == "nt" else str(p.parent)

    def go_up(self):
        if self.path or self.remote:
            self.go(self.parent_of(self.path))

    def go(self, path):
        self.tool.list_pane(self, path)

    def refresh(self):
        self.go(self.path)

    def show(self, path, entries):
        self.path, self.entries = path, list(entries)
        self.path_var.set(path)
        self.tree.delete(*self.tree.get_children())
        if self.path and self.path != "/":
            self.tree.insert("", "end", iid=UP, values=("▸ ..", "", ""))
        for i, e in enumerate(self.entries):
            self.tree.insert("", "end", iid=str(i), values=(("▸ " if e.is_dir else "    ") + e.name,
                                                           "" if e.is_dir else se.human(e.size), _when(e.mtime)))

    def selected(self):
        """[Entry] currently selected (without the '..' row)."""
        out = []
        for iid in self.tree.selection():
            if iid != UP and iid.isdigit() and int(iid) < len(self.entries):
                out.append(self.entries[int(iid)])
        return out

    def on_double(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        if iid == UP:
            self.go_up()
            return
        e = self.entries[int(iid)]
        if e.is_dir:
            self.go(self.join(e.name))
        else:
            self.tool.transfer_from(self, [e])


class SftpTool(BaseTool):
    TITLE = "File servers"
    TABS = [("sftp", "SFTP"), ("server", "Local file server")]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.sites = [s for s in self.cfg.get("sites", []) if isinstance(s, dict) and s.get("host")]
        self.session = None
        self.connecting = False
        self.xfer = False                     # a transfer is running
        self.op_lock = threading.Lock()       # one browse/edit command at a time on the main channel
        self._t0 = self._last = None
        self._speed_pts = []
        self.tabs = ttk.Notebook(self.body)
        self.tabs.pack(fill="both", expand=True)
        b = tk.Frame(self.tabs)
        from toolbox_app.tools.fileserver_tab import FileServerTab
        self.server_tab = FileServerTab(self.tabs, self)
        self.tabs.add(b, text="  SFTP  ")
        self.tabs.add(self.server_tab, text="  Local file server  ")
        self.register_tabs(self.tabs, [("sftp", b), ("server", self.server_tab)])

        # --- connection
        con = tk.Frame(b)
        con.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(con, text="Saved servers:").grid(row=0, column=0, sticky="w")
        self.site_var = tk.StringVar()
        self.site_box = ttk.Combobox(con, textvariable=self.site_var, state="readonly", width=32)
        self.site_box.grid(row=0, column=1, columnspan=3, sticky="w", padx=6)
        self.site_box.bind("<<ComboboxSelected>>", lambda e: self.pick_site())
        bind_delete(self.site_box, self.remove_site_key)    # a read-only box, so Delete removes the saved server
        self.save_btn = tk.Button(con, text="Save this server", command=self.save_site)
        self.save_btn.grid(row=0, column=4, sticky="w")
        self.forget_btn = tk.Button(con, text="Remove", command=self.remove_site)
        self.forget_btn.grid(row=0, column=5, sticky="w", padx=6)
        self.host_var, self.port_var = tk.StringVar(), tk.StringVar(value="22")
        self.user_var, self.pw_var, self.key_var = tk.StringVar(), tk.StringVar(), tk.StringVar()
        tk.Label(con, text="Server:").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.host_entry = tk.Entry(con, textvariable=self.host_var, width=28)
        self.host_entry.grid(row=1, column=1, sticky="w", padx=6, pady=(8, 0))
        tk.Label(con, text="Port:").grid(row=1, column=2, sticky="e", pady=(8, 0))
        self.port_entry = tk.Entry(con, textvariable=self.port_var, width=6)
        self.port_entry.grid(row=1, column=3, sticky="w", padx=6, pady=(8, 0))
        tk.Label(con, text="User name:").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.user_entry = tk.Entry(con, textvariable=self.user_var, width=28)
        self.user_entry.grid(row=2, column=1, sticky="w", padx=6, pady=(6, 0))
        self.pw_label = tk.Label(con, text="Password:")
        self.pw_label.grid(row=2, column=2, sticky="e", pady=(6, 0))
        self.pw_entry = tk.Entry(con, textvariable=self.pw_var, show="•", width=24)
        self.pw_entry.grid(row=2, column=3, columnspan=2, sticky="w", padx=6, pady=(6, 0))
        self.pw_entry.bind("<Return>", lambda e: self.connect())
        tk.Label(con, text="Key file:").grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.key_entry = tk.Entry(con, textvariable=self.key_var, width=28)
        self.key_entry.grid(row=3, column=1, sticky="w", padx=6, pady=(6, 0))
        self.key_btn = tk.Button(con, text="Browse...", command=self.pick_key)
        self.key_btn.grid(row=3, column=2, columnspan=2, sticky="w", padx=6, pady=(6, 0))
        self.key_var.trace_add("write", lambda *a: self.update_state())
        self.conn_btn = tk.Button(con, text="Connect", width=12, font=("Segoe UI", 10, "bold"), command=self.connect)
        self.conn_btn.grid(row=3, column=4, sticky="w", pady=(6, 0))
        self.disc_btn = tk.Button(con, text="Disconnect", width=11, command=self.disconnect)
        self.disc_btn.grid(row=3, column=5, sticky="w", padx=6, pady=(6, 0))
        self.conn_label = tk.Label(b, text="Not connected.", anchor="w", fg="#444444")
        self.conn_label.pack(fill="x", padx=10, pady=(6, 0))
        self.hint = tk.Label(b, anchor="w", justify="left", wraplength=700, fg="#444444",
                             text="Your password is never saved. With a key file, the password box holds the key's passphrase "
                                  "(leave it empty if the key has none).")
        self.hint.pack(fill="x", padx=10)

        # --- the two panes
        panes = tk.Frame(b)
        panes.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        panes.columnconfigure(0, weight=1, uniform="p")
        panes.columnconfigure(1, weight=1, uniform="p")
        self.local = Pane(self, panes, "Your computer", remote=False)
        self.remote = Pane(self, panes, "Server", remote=True)
        self.local.frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.remote.frame.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        panes.rowconfigure(0, weight=1)
        self.local_btns = [
            tk.Button(self.local.buttons, text="New folder", command=lambda: self.new_folder(self.local)),
            tk.Button(self.local.buttons, text="Rename", command=lambda: self.rename(self.local))]
        self.up_btn = tk.Button(self.local.buttons, text="Upload selected →", font=("Segoe UI", 9, "bold"),
                                command=lambda: self.transfer_from(self.local, self.local.selected()))
        self.remote_btns = [
            tk.Button(self.remote.buttons, text="New folder", command=lambda: self.new_folder(self.remote)),
            tk.Button(self.remote.buttons, text="Rename", command=lambda: self.rename(self.remote)),
            tk.Button(self.remote.buttons, text="Delete", command=self.delete_remote)]
        self.down_btn = tk.Button(self.remote.buttons, text="← Download selected", font=("Segoe UI", 9, "bold"),
                                  command=lambda: self.transfer_from(self.remote, self.remote.selected()))
        for w in self.local_btns:
            w.pack(side="left", padx=(0, 4))
        self.up_btn.pack(side="right")
        for w in self.remote_btns:
            w.pack(side="left", padx=(0, 4))
        self.down_btn.pack(side="right")
        self.remote.tree.bind("<Delete>", lambda e: self.delete_remote())

        # --- transfer
        opt = tk.Frame(b)
        opt.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(opt, text="If a file already exists:").pack(side="left")
        saved = self.cfg.get("policy") if self.cfg.get("policy") in dict(se.POLICIES) else "rename"
        self.policy_var = tk.StringVar(value=dict(se.POLICIES)[saved])
        self.policy_box = ttk.Combobox(opt, textvariable=self.policy_var, state="readonly", width=28,
                                       values=[t for _, t in se.POLICIES])
        self.policy_box.pack(side="left", padx=6)
        self.cancel_btn = tk.Button(opt, text="Cancel transfer", state="disabled", command=self.cancel_transfer)
        self.cancel_btn.pack(side="right")
        self.progress = ttk.Progressbar(b, maximum=100)
        self.progress.pack(fill="x", padx=10, pady=(8, 0))
        self.status = tk.Label(b, text="Ready.", anchor="w", fg="#444444")
        self.status.pack(fill="x", padx=10, pady=(2, 4))
        self.log = scrolledtext.ScrolledText(b, height=5, wrap="word", state="disabled", font=("Segoe UI", 9))
        self.log.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.refresh_sites()
        last = self.cfg.get("last")
        if last and last in [s["name"] for s in self.sites]:
            self.site_var.set(last)
            self.pick_site()
        start = self.cfg.get("local")
        self.list_pane(self.local, start if start and Path(start).is_dir() else str(Path.home()))
        self.update_state()
        self.start_polling()

    # ---------- helpers ----------
    def write(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.config(state="disabled")
        self.log.see("end")

    def policy(self):
        for key, text in se.POLICIES:
            if text == self.policy_var.get():
                return key
        return "rename"

    @property
    def connected(self):
        return self.session is not None and not self.connecting

    def update_state(self):
        conn = self.connected
        idle = not self.connecting
        for w in (self.host_entry, self.port_entry, self.user_entry, self.key_entry, self.key_btn,
                  self.site_box, self.save_btn, self.forget_btn):
            if w is self.site_box:
                w.config(state="readonly" if idle and not conn else "disabled")
            else:
                w.config(state="normal" if idle and not conn else "disabled")
        self.pw_entry.config(state="normal" if idle and not conn else "disabled")
        self.pw_label.config(text="Passphrase:" if self.key_var.get().strip() else "Password:")
        self.conn_btn.config(state="normal" if idle and not conn else "disabled")
        self.disc_btn.config(state="normal" if conn else "disabled")
        ready = "normal" if conn and not self.xfer else "disabled"
        for w in self.remote_btns + [self.down_btn]:
            w.config(state=ready)
        for w in self.local_btns + [self.up_btn]:
            w.config(state="normal" if not self.xfer else "disabled")
        if not conn:
            self.up_btn.config(state="disabled")
        self.remote.refresh_btn.config(state="normal" if conn else "disabled")
        self.remote.go_btn.config(state="normal" if conn else "disabled")
        self.remote.up_btn.config(state="normal" if conn else "disabled")
        self.cancel_btn.config(state="normal" if self.xfer else "disabled")
        self.policy_box.config(state="disabled" if self.xfer else "readonly")

    def save_settings(self):
        save_config({SETTINGS_KEY: {"sites": self.sites, "last": self.site_var.get(),
                                    "policy": self.policy(), "local": self.local.path or str(Path.home())}})

    # ---------- saved servers ----------
    def refresh_sites(self):
        self.site_box.config(values=[s["name"] for s in self.sites])

    def pick_site(self):
        s = next((x for x in self.sites if x["name"] == self.site_var.get()), None)
        if s:
            self.host_var.set(s["host"])
            self.port_var.set(str(s.get("port", 22)))
            self.user_var.set(s.get("user", ""))
            self.key_var.set(s.get("key", ""))
            self.pw_var.set("")

    def save_site(self):
        host, user = self.host_var.get().strip(), self.user_var.get().strip()
        if not host:
            messagebox.showinfo("SFTP", "Type the server's address first.", parent=self)
            return
        try:
            port = int(self.port_var.get())
        except ValueError:
            port = 22
        name = f"{user}@{host}" if user else host
        if port != 22:
            name += f":{port}"
        site = {"name": name, "host": host, "port": port, "user": user, "key": self.key_var.get().strip()}
        self.sites = [s for s in self.sites if s["name"] != name] + [site]
        self.sites.sort(key=lambda s: s["name"].lower())
        self.refresh_sites()
        self.site_var.set(name)
        self.save_settings()
        self.write(f"Saved \"{name}\" (without the password).")

    def remove_site_key(self):
        name = self.site_var.get()
        if name and messagebox.askyesno("Remove server", f"Remove the saved server \"{name}\"?", parent=self):
            self.remove_site()

    def remove_site(self):
        name = self.site_var.get()
        if not name:
            return
        self.sites = [s for s in self.sites if s["name"] != name]
        self.site_var.set("")
        self.refresh_sites()
        self.save_settings()

    def pick_key(self):
        path = filedialog.askopenfilename(parent=self, title="Your private key file",
                                          initialdir=str(Path.home() / ".ssh") if (Path.home() / ".ssh").is_dir() else None)
        if path:
            self.key_var.set(path)

    # ---------- connect / disconnect ----------
    def connect(self):
        if self.session or self.connecting:
            return
        args = dict(host=self.host_var.get(), user=self.user_var.get(), port=self.port_var.get(),
                    key_file=self.key_var.get().strip())
        secret = self.pw_var.get()
        if args["key_file"]:
            args["passphrase"], args["password"] = secret, ""
        else:
            args["password"], args["passphrase"] = secret, ""
        self.connecting = True
        self.conn_label.config(text=f"Connecting to {args['host'].strip()}...")
        self.update_state()
        self.save_settings()

        def confirm(host, port, keytype, fp):
            reply = queue.Queue()
            self.post("ask_key", host, port, keytype, fp, reply)
            while self.alive and not self.cancel.is_set():
                try:
                    return reply.get(timeout=0.3)
                except queue.Empty:
                    continue
            return False

        def work():
            sess = se.Session()
            try:
                home = sess.connect(confirm=confirm, **args)
                self.post("conn_ok", sess, home, args["host"].strip(), args["user"].strip())
            except se.HostKeyChanged as exc:
                self.post("conn_fail", str(exc), exc)
            except se.SftpError as exc:
                self.post("conn_fail", str(exc), None)
            except Exception as exc:          # noqa: BLE001
                log_error()
                self.post("conn_fail", f"Couldn't connect ({exc.__class__.__name__}: {exc}).", None)

        threading.Thread(target=work, daemon=True).start()

    def disconnect(self):
        if self.xfer:
            self.cancel_transfer()
        sess, self.session = self.session, None
        if sess:
            threading.Thread(target=sess.close, daemon=True).start()
        self.remote.show("", [])
        self.conn_label.config(text="Not connected.")
        self.pw_var.set("")
        self.update_state()

    def lost(self, why=""):
        if self.session is None:
            return
        sess, self.session = self.session, None
        threading.Thread(target=sess.close, daemon=True).start()
        self.conn_label.config(text="The connection was lost.")
        self.write("The connection to the server was lost." + (f" ({why})" if why else ""))
        self.update_state()

    # ---------- listing ----------
    def list_pane(self, pane, path):
        if not pane.remote:
            try:
                p, ents = se.local_list(path)
            except se.SftpError as exc:
                self.status.config(text=str(exc))
                return
            pane.show(p, ents)
            return
        sess = self.session
        if not sess:
            return

        def work():
            with self.op_lock:
                try:
                    p, ents = sess.listdir(path or ".")
                    self.post("remote_list", sess, p, ents)
                except se.SftpError as exc:
                    if sess.connected:
                        self.post("remote_err", sess, str(exc))
                    else:
                        self.post("lost", sess, "")
                except (paramiko.SSHException, EOFError, OSError) as exc:
                    self.post("lost", sess, str(exc))

        threading.Thread(target=work, daemon=True).start()

    # ---------- edit commands ----------
    def _op(self, label, fn, then_refresh=True):
        sess = self.session

        def work():
            with self.op_lock:
                try:
                    fn(sess)
                    self.post("op_done", sess, label, then_refresh)
                except se.SftpError as exc:
                    if sess.connected:
                        self.post("op_fail", str(exc))
                    else:
                        self.post("lost", sess, "")
                except (paramiko.SSHException, EOFError) as exc:
                    self.post("lost", sess, str(exc))
                except OSError as exc:
                    self.post("op_fail", f"{label}: {exc.strerror or exc}")

        threading.Thread(target=work, daemon=True).start()

    def new_folder(self, pane):
        if pane.remote and not self.connected:
            return
        name = simpledialog.askstring("New folder", "Name of the new folder:", parent=self)
        name = (name or "").strip()
        if not name:
            return
        if "/" in name or "\\" in name:
            messagebox.showinfo("New folder", "A folder name can't contain / or \\.", parent=self)
            return
        if pane.remote:
            self._op(f"Created folder {name}", lambda s: s.mkdir(pane.join(name)))
        else:
            try:
                Path(pane.join(name)).mkdir()
            except OSError as exc:
                messagebox.showinfo("New folder", f"Couldn't create it ({exc.strerror or exc}).", parent=self)
                return
            pane.refresh()

    def rename(self, pane):
        sel = pane.selected()
        if len(sel) != 1:
            messagebox.showinfo("Rename", "Select one file or folder to rename.", parent=self)
            return
        old = sel[0]
        name = simpledialog.askstring("Rename", f"New name for {old.name}:", initialvalue=old.name, parent=self)
        name = (name or "").strip()
        if not name or name == old.name:
            return
        if "/" in name or "\\" in name:
            messagebox.showinfo("Rename", "A name can't contain / or \\.", parent=self)
            return
        if pane.remote:
            self._op(f"Renamed {old.name} to {name}", lambda s: s.rename(pane.join(old.name), pane.join(name)))
        else:
            try:
                target = Path(pane.join(name))
                if target.exists():
                    raise OSError(0, "something with that name already exists")
                Path(pane.join(old.name)).rename(target)
            except OSError as exc:
                messagebox.showinfo("Rename", f"Couldn't rename it ({exc.strerror or exc}).", parent=self)
                return
            pane.refresh()

    def delete_remote(self):
        if not self.connected or self.xfer:
            return
        sel = self.remote.selected()
        if not sel:
            return
        names = ", ".join(e.name for e in sel[:3]) + (f" and {len(sel) - 3} more" if len(sel) > 3 else "")
        folders = any(e.is_dir for e in sel)
        if not messagebox.askyesno("Delete on the server",
                                   f"Delete {names} from the server?" + ("\nFolders are deleted with everything inside them."
                                                                      if folders else "") + "\nThis can't be undone.",
                                   icon="warning", parent=self):
            return
        paths = [(self.remote.join(e.name), e.is_dir) for e in sel]

        def run(s):
            for p, is_dir in paths:
                s.delete(p, is_dir)

        self._op(f"Deleted {names}", run)

    # ---------- transfers ----------
    def transfer_from(self, pane, entries):
        if self.xfer:
            return
        if not self.connected:
            messagebox.showinfo("SFTP", "Connect to a server first.", parent=self)
            return
        if not entries:
            messagebox.showinfo("SFTP", "Select the files or folders to send first.", parent=self)
            return
        if not pane.remote:
            if not self.remote.path:
                return
            sources = [Path(pane.join(e.name)) for e in entries]
            dest = self.remote.path
            job = lambda sess: se.upload(sess, sources, dest, policy, self._on_file, self._on_bytes, self.cancel)  # noqa: E731
            verb = "Uploading"
        else:
            if not self.local.path:
                messagebox.showinfo("SFTP", "Open a folder on your computer first (not the list of drives).", parent=self)
                return
            chosen = [(pane.join(e.name), e) for e in entries]
            dest = self.local.path
            job = lambda sess: se.download(sess, chosen, dest, policy, self._on_file, self._on_bytes, self.cancel)  # noqa: E731
            verb = "Downloading"
        policy = self.policy()
        self.save_settings()
        self.cancel.clear()
        self.xfer, self._verb = True, verb
        self._t0, self._speed_pts, self._file = time.time(), [], ("", 0, 0)
        self.progress.config(value=0)
        self.status.config(text=f"{verb}...")
        self.update_state()
        sess = self.session
        names = [e.name for e in entries]

        def work():
            try:
                result = job(sess)
                self.post("xfer_done", verb, result, dest)
            except Cancelled:
                self.post("xfer_cancel")
                self.post("cancelled")
            except se.SftpError as exc:
                self.post("xfer_fail", str(exc), sess)
                self.post("failed", str(exc))
            except (paramiko.SSHException, EOFError, OSError) as exc:
                self.post("xfer_fail", f"The transfer stopped: {exc}", sess)
                self.post("failed", f"The transfer stopped: {exc}")
            except Exception as exc:          # noqa: BLE001
                log_error()
                self.post("xfer_fail", f"{exc.__class__.__name__}: {exc}", sess)
                self.post("failed", f"{exc.__class__.__name__}: {exc}")
            finally:
                if not self.alive:            # the tool page was closed while this went on: the connection ends with it
                    sess.close()

        self.start_job(jobs.title_for("Upload" if verb == "Uploading" else "Download", names), work,
                       result_path=dest if pane.remote else "")

    def _on_file(self, name, i, n, size):
        self.post("xfer_file", name, i, n, size)
        self.post("status", f"{self._verb} {i} of {n}: {name}")

    def _on_bytes(self, done, total):
        self.post("xfer_bytes", done, total)
        self.post("progress", done, total)

    def cancel_transfer(self):
        self.cancel.set()
        self.status.config(text="Stopping...")

    # ---------- messages from the workers ----------
    def handle_message(self, msg):
        kind = msg[0]
        if kind == "ask_key":
            _, host, port, keytype, fp, reply = msg
            ok = messagebox.askyesno(
                "New server",
                f"You have never connected to {host} before.\n\nIts identity ({keytype}) is:\n\n{fp}\n\n"
                "If you can check this against what the server's owner gave you, do that first. "
                "Connect and remember this server?", parent=self)
            reply.put(bool(ok))
        elif kind == "conn_ok":
            _, sess, home, host, user = msg
            self.connecting = False
            if not self.alive:
                sess.close()
                return
            self.session = sess
            self.conn_label.config(text=f"Connected to {user}@{host}")
            self.write(f"Connected to {host}.")
            self.update_state()
            self.list_pane(self.remote, home)
        elif kind == "conn_fail":
            self.connecting = False
            self.conn_label.config(text="Not connected.")
            self.write(msg[1].splitlines()[0])
            self.update_state()
            if msg[2] is not None:
                if messagebox.askyesno("The server's identity changed", msg[1] + "\n\nForget the saved identity so you can "
                                       "check the new one and connect again?", icon="warning", parent=self):
                    se.forget_host(msg[2].host, msg[2].port)
                    self.write("The saved identity was forgotten. Click Connect to check the new one.")
            else:
                messagebox.showinfo("SFTP", msg[1], parent=self)
        elif kind == "remote_list":
            _, sess, path, ents = msg
            if sess is self.session:
                self.remote.show(path, ents)
        elif kind == "remote_err":
            if msg[1] is self.session:
                self.status.config(text=msg[2])
                self.remote.path_var.set(self.remote.path)
        elif kind == "lost":
            if msg[1] is self.session:
                self.lost(msg[2])
        elif kind == "op_done":
            _, sess, label, refresh = msg
            if sess is self.session:
                self.status.config(text=label + ".")
                self.write(label + ".")
                if refresh:
                    self.remote.refresh()
        elif kind == "op_fail":
            self.status.config(text=msg[1])
            self.write(msg[1])
            messagebox.showinfo("SFTP", msg[1], parent=self)
        elif kind == "xfer_file":
            _, name, i, n, size = msg
            self._file = (name, i, n)
            self._show_progress(None, None)
        elif kind == "xfer_bytes":
            self._show_progress(msg[1], msg[2])
        elif kind == "xfer_done":
            _, verb, r, dest = msg
            self.xfer = False
            self.progress.config(value=100 if r["files"] or not r["failed"] else 0)
            bits = [f"{r['files']} file{'s' if r['files'] != 1 else ''} ({se.human(r['bytes'])})"]
            if r["skipped"]:
                bits.append(f"{r['skipped']} skipped")
            if r["failed"]:
                bits.append(f"{len(r['failed'])} failed")
            text = ("Uploaded " if verb == "Uploading" else "Downloaded ") + ", ".join(bits) + "."
            self.status.config(text=text)
            self.write(text)
            for name, why in r["failed"][:20]:
                self.write(f"  {name}: {why}")
            self.update_state()
            if verb == "Uploading":
                self.remote.refresh()
            else:
                self.local.refresh()
        elif kind == "xfer_cancel":
            self.xfer = False
            self.progress.config(value=0)
            self.status.config(text="Transfer cancelled.")
            self.write("Transfer cancelled.")
            self.update_state()
            self.remote.refresh()
            self.local.refresh()
        elif kind == "xfer_fail":
            self.xfer = False
            self.progress.config(value=0)
            self.status.config(text=msg[1])
            self.write(msg[1])
            self.update_state()
            if not (msg[2] and msg[2].connected):
                self.lost()

    def _show_progress(self, done, total):
        if done is not None:
            now = time.time()
            self._speed_pts.append((now, done))
            self._speed_pts = [p for p in self._speed_pts if now - p[0] <= 5]
            self.progress.config(value=100 * done / total if total else 0)
            self._last = (done, total)
        done, total = getattr(self, "_last", (0, 0)) if self.xfer else (0, 0)
        name, i, n = self._file
        text = f"{self._verb} {i} of {n}: {name}"
        if len(self._speed_pts) >= 2:
            (t1, d1), (t2, d2) = self._speed_pts[0], self._speed_pts[-1]
            speed = (d2 - d1) / max(0.001, t2 - t1)
            if speed > 0:
                text += f"  -  {se.human(speed)}/s"
                if total > done:
                    text += f", about {_clock((total - done) / speed)} left"
        self.status.config(text=text)

    def destroy(self):
        sess, self.session = self.session, None
        if sess and not (self.xfer and jobs.QUEUE.live_for(self)):     # a running transfer closes it itself when it ends
            threading.Thread(target=sess.close, daemon=True).start()
        super().destroy()
