"""SFTP > Local file server: share a folder with phones and other computers on your network for a little while."""
import os
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from toolbox_app import fileserver_engine as fe
from toolbox_app import jobs, shareopen
from toolbox_app.core import load_config, save_config

SETTINGS_KEY = "sftp_server"
QR_MODES = ("A web link (any phone or PC)", "A Toolbox link (opens Toolbox)")


def clock_text(seconds):
    seconds = int(max(0, seconds))
    if seconds >= 3600:
        return "%d:%02d:%02d" % (seconds // 3600, seconds % 3600 // 60, seconds % 60)
    return "%d:%02d" % (seconds // 60, seconds % 60)


class FileServerTab(tk.Frame):
    """Pick a folder, choose what people may do and for how long, press Start: a web address and a QR code appear."""
    # the parts that touch the network, the screen or the files: tests replace these
    addresses = staticmethod(fe.lan_addresses)
    chooser = staticmethod(lambda parent, start: filedialog.askdirectory(parent=parent, initialdir=start, title="Folder to share"))
    opener = staticmethod(webbrowser.open)
    make_qr = None                                              # set below (needs the QR library only when used)
    clock = staticmethod(time.time)

    def __init__(self, parent, tool):
        super().__init__(parent)
        self.tool = tool
        cfg = load_config().get(SETTINGS_KEY, {})
        cfg = cfg if isinstance(cfg, dict) else {}
        self.server = None
        self._job = None
        self.qr_photo = None
        self._tick_job = None
        self._seen = 0
        default = cfg.get("folder") if cfg.get("folder") and Path(str(cfg.get("folder"))).is_dir() else str(Path.home() / "Downloads")
        self.folder = tk.StringVar(value=default)
        self.can_download = tk.BooleanVar(value=bool(cfg.get("download", True)))
        self.can_upload = tk.BooleanVar(value=bool(cfg.get("upload", False)))
        saved_exp = cfg.get("expiry") if isinstance(cfg.get("expiry"), str) else "30 minutes"
        self.expiry = tk.StringVar(value=saved_exp)
        self.port = tk.StringVar(value=str(cfg.get("port") or fe.DEFAULT_PORT))
        self.address = tk.StringVar(value="")
        self.qr_mode = tk.StringVar(value=QR_MODES[0])
        self.ip_var = tk.StringVar(value="")

        top = tk.Frame(self)
        top.pack(fill="x", padx=10, pady=(10, 0))
        top.columnconfigure(1, weight=1)
        tk.Label(top, text="Folder to share:").grid(row=0, column=0, sticky="w")
        self.folder_entry = tk.Entry(top, textvariable=self.folder)
        self.folder_entry.grid(row=0, column=1, sticky="ew", padx=6)
        self.browse_btn = tk.Button(top, text="Browse...", command=self.browse)
        self.browse_btn.grid(row=0, column=2)
        perms = tk.Frame(top)
        perms.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        tk.Label(perms, text="People on your network can:").pack(side="left")
        tk.Checkbutton(perms, text="Download files and folders (a folder comes as one ZIP)", variable=self.can_download, command=self.permissions_changed).pack(side="left", padx=(8, 0))
        tk.Checkbutton(perms, text="Upload files", variable=self.can_upload, command=self.permissions_changed).pack(side="left", padx=(8, 0))
        opts = tk.Frame(top)
        opts.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        tk.Label(opts, text="Stop sharing after:").pack(side="left")
        self.expiry_box = ttk.Combobox(opts, textvariable=self.expiry, values=[t for t, _ in fe.EXPIRY_CHOICES], width=16)
        self.expiry_box.pack(side="left", padx=6)
        tk.Label(opts, text="Port:").pack(side="left", padx=(12, 0))
        self.port_entry = tk.Entry(opts, textvariable=self.port, width=7)
        self.port_entry.pack(side="left", padx=6)
        self.start_btn = tk.Button(opts, text="Start sharing", width=14, font=("Segoe UI", 10, "bold"), command=self.start)
        self.start_btn.pack(side="left", padx=(14, 4))
        self.stop_btn = tk.Button(opts, text="Stop", width=8, command=self.stop, state="disabled")
        self.stop_btn.pack(side="left")
        self.more_btn = tk.Button(opts, text="+15 minutes", command=lambda: self.extend(900), state="disabled")
        self.more_btn.pack(side="left", padx=6)

        net = tk.Frame(self)
        net.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(net, text="QR code opens:").pack(side="left")
        self.qr_box = ttk.Combobox(net, textvariable=self.qr_mode, values=list(QR_MODES), state="readonly", width=24)
        self.qr_box.pack(side="left", padx=6)
        self.qr_box.bind("<<ComboboxSelected>>", lambda e: self.show_address())
        mid = tk.Frame(self)
        mid.pack(fill="x", padx=10, pady=(12, 0))
        left = tk.Frame(mid)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text="Open this address on your phone or another computer (same Wi-Fi or network):", anchor="w").pack(fill="x")
        row = tk.Frame(left)
        row.pack(fill="x", pady=(4, 0))
        self.addr_entry = tk.Entry(row, textvariable=self.address, state="readonly", font=("Segoe UI", 11))
        self.addr_entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.copy_btn = tk.Button(row, text="Copy", command=self.copy, state="disabled")
        self.copy_btn.pack(side="left", padx=(6, 0))
        self.open_btn = tk.Button(row, text="Open here", command=self.open_here, state="disabled")
        self.open_btn.pack(side="left", padx=(6, 0))
        self.tb_btn = tk.Button(row, text="Copy Toolbox link", command=self.copy_toolbox_link, state="disabled")
        self.tb_btn.pack(side="left", padx=(6, 0))
        self.join_btn = tk.Button(row, text="Open a share...", command=self.join_share)
        self.join_btn.pack(side="left", padx=(6, 0))
        self.ip_row = tk.Frame(left)
        self.ip_box = ttk.Combobox(self.ip_row, textvariable=self.ip_var, state="readonly", width=18)
        tk.Label(self.ip_row, text="Network address to use:").pack(side="left")
        self.ip_box.pack(side="left", padx=6)
        self.ip_box.bind("<<ComboboxSelected>>", lambda e: self.show_address())
        self.state_label = tk.Label(left, text="Not sharing.", anchor="w", font=("Segoe UI", 10, "bold"))
        self.state_label.pack(fill="x", pady=(10, 0))
        self.hint = tk.Label(left, anchor="w", justify="left", wraplength=520, fg="#666666",
                             text="Anyone who has this address can use it until it stops - the address contains a secret that "
                                  "changes every time you start. If Windows asks about the firewall, allow Private networks.")
        self.hint.pack(fill="x", pady=(4, 0))
        self.qr_label = tk.Label(mid, text="The QR code\nshows up here", width=26, height=12, justify="center", fg="#888888")
        self.qr_label.pack(side="right", padx=(12, 0))

        self.log = scrolledtext.ScrolledText(self, height=7, wrap="word", state="disabled", font=("Segoe UI", 9))
        self.log.pack(fill="both", expand=True, padx=10, pady=(10, 10))
        self.update_buttons()

    # ---- settings
    def save(self):
        try:
            save_config({SETTINGS_KEY: {"folder": self.folder.get(), "download": bool(self.can_download.get()),
                                        "upload": bool(self.can_upload.get()), "expiry": self.expiry.get(),
                                        "port": self.port.get()}})
        except Exception:                                        # noqa: BLE001
            pass

    def browse(self):
        pick = type(self).chooser(self, self.folder.get())
        if pick:
            self.folder.set(pick)

    # ---- state
    def update_buttons(self):
        on = self.server is not None and self.server.running()
        for w in (self.folder_entry, self.browse_btn, self.expiry_box, self.port_entry):
            w.config(state="disabled" if on else "normal")
        self.start_btn.config(state="disabled" if on else "normal")
        self.stop_btn.config(state="normal" if on else "disabled")
        self.more_btn.config(state="normal" if on and self.server.expires_at is not None else "disabled")
        for w in (self.copy_btn, self.open_btn, self.tb_btn):
            w.config(state="normal" if on else "disabled")

    def write(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.config(state="disabled")
        self.log.see("end")

    def start(self):
        if self.server is not None and self.server.running():
            return False
        folder = self.folder.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("Local file server", "Pick a folder that exists first.", parent=self)
            return False
        if not (self.can_download.get() or self.can_upload.get()):
            messagebox.showwarning("Local file server", "Switch on at least one of Download or Upload.", parent=self)
            return False
        secs = fe.parse_expiry(self.expiry.get())
        if secs is None:
            messagebox.showwarning("Local file server", "I couldn't read that time. Try something like \"30 minutes\", "
                                                        "\"2 hours\" or \"Until I stop it\".", parent=self)
            return False
        try:
            port = int(self.port.get() or 0)
            if not 0 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Local file server", "The port is a number from 1 to 65535 (or leave it empty).", parent=self)
            return False
        srv = fe.FileServer(folder, self.can_download.get(), self.can_upload.get(), secs, port, clock=type(self).clock)
        try:
            srv.start()
        except OSError:
            if port:                                             # that port is busy: let the system pick a free one
                srv = fe.FileServer(folder, self.can_download.get(), self.can_upload.get(), secs, 0, clock=type(self).clock)
                try:
                    srv.start()
                    self.write("Port %d was busy, so port %d is used instead." % (port, srv.port))
                except OSError:
                    srv = None
            else:
                srv = None
        if srv is None:
            messagebox.showerror("Local file server", "The server could not start. The port may be in use or blocked.", parent=self)
            return False
        self.server = srv
        self._seen = 0
        self._job = jobs.QUEUE.track("SFTP", "Share " + (Path(folder).name or folder), self.stop, result_path=folder)
        self.save()
        self.show_ips()
        self.ip_var.set((type(self).addresses() or ["127.0.0.1"])[0])
        self.show_address()
        self.update_buttons()
        self.write("Sharing %s - %s." % (folder, "no time limit" if secs == 0 else "stops after %s" % self.expiry.get()))
        self.tick()
        return True

    def show_ips(self):
        ips = type(self).addresses()
        values = list(ips)
        self.ip_box.config(values=values)
        if self.ip_var.get() not in values:
            self.ip_var.set(values[0] if values else "")
        if len(values) > 1:
            self.ip_row.pack(fill="x", pady=(6, 0), before=self.state_label)
        else:
            self.ip_row.pack_forget()

    def toolbox_link(self):
        if not self.address.get():
            return ""
        shareopen.register_protocol()                           # so that toolbox:// links open Toolbox on this PC too
        return shareopen.make_link(self.address.get())

    def copy_toolbox_link(self):
        if self.toolbox_link():
            self.clipboard_clear()
            self.clipboard_append(self.toolbox_link())
            self.state_label.config(text="Toolbox link copied.")
            return True
        return False

    def join_share(self):
        from toolbox_app.theme import PALETTES, apply_theme_tree
        return shareopen.ask_and_open(self.winfo_toplevel(), lambda w: apply_theme_tree(w, PALETTES["light"]))

    def show_address(self):
        if self.server is None:
            return
        url = self.server.url((self.ip_var.get() or "127.0.0.1").split(" ")[0])
        self.address.set(url)
        self.draw_qr(self.toolbox_link() if self.qr_mode.get() == QR_MODES[1] else url)

    def draw_qr(self, url):
        try:
            from PIL import ImageTk
            maker = type(self).make_qr
            if maker is None:
                from toolbox_app import qr_engine
                maker = qr_engine.generate
            im = maker(url, "QRCode", 230)
            self.qr_photo = ImageTk.PhotoImage(im)
            self.qr_label.config(image=self.qr_photo, text="", width=im.width, height=im.height)
        except Exception:                                        # noqa: BLE001 - the address still works without the picture
            self.qr_photo = None
            self.qr_label.config(image="", text="(The QR code couldn't be made -\ntype the address instead.)", width=26, height=12)

    def clear_qr(self):
        self.qr_photo = None
        self.qr_label.config(image="", text="The QR code\nshows up here", width=26, height=12)

    def permissions_changed(self):
        if self.server is not None and self.server.running():
            self.server.can_download = bool(self.can_download.get())
            self.server.can_upload = bool(self.can_upload.get())
            self.write("Download is %s, upload is %s." % ("on" if self.server.can_download else "off",
                                                           "on" if self.server.can_upload else "off"))
        self.save()

    def extend(self, seconds):
        if self.server is not None and self.server.running():
            self.server.extend(seconds)
            self.write("Added %d minutes." % (seconds // 60))
            self.refresh_state()

    def copy(self):
        if self.address.get():
            self.clipboard_clear()
            self.clipboard_append(self.address.get())
            self.state_label.config(text="Address copied.")
            return True
        return False

    def open_here(self):
        if self.address.get():
            type(self).opener(self.address.get().replace("//" + (self.ip_var.get() or "").split(" ")[0], "//127.0.0.1", 1))
            return True
        return False

    def stop(self):
        if self.server is not None:
            self.server.stop("Stopped.")
        self.finish()

    def finish(self):
        self.pull_events()
        self.address.set("")
        self.clear_qr()
        self.update_buttons()
        self.state_label.config(text="Not sharing.")
        if self._tick_job is not None:
            try:
                self.after_cancel(self._tick_job)
            except tk.TclError:
                pass
            self._tick_job = None
        self.server = None
        self.show_ips()
        self._end_job()

    def _end_job(self):
        job, self._job = self._job, None
        if job is not None:
            jobs.QUEUE.end_tracked(job, "cancelled" if job.cancel_requested else "done", "Sharing ended.")

    def pull_events(self):
        if self.server is None:
            return
        evs = list(self.server.events)
        for _t, text in evs[self._seen:]:
            if text.startswith("Started") or text == "Stopped.":
                continue
            self.write(text)
        self._seen = len(evs)

    def refresh_state(self):
        srv = self.server
        if srv is None:
            return
        rem = srv.remaining()
        parts = ["Sharing - " + ("until you stop it" if rem is None else clock_text(rem) + " left")]
        parts.append("%d downloaded, %d uploaded" % (srv.downloaded, srv.uploaded))
        self.state_label.config(text="  |  ".join(parts))
        if self._job is not None:
            self._job.message = parts[1]

    def tick(self):
        self._tick_job = None
        srv = self.server
        if srv is None:
            return
        if srv.check_expiry():
            self.pull_events()
            self.write("Time is up - sharing stopped.")
            self.finish()
            return
        self.pull_events()
        self.refresh_state()
        self._tick_job = self.after(1000, self.tick)

    def destroy(self):
        srv, self.server = self.server, None
        if srv is not None:
            srv.stop("Closed.")
        self._end_job()
        if self._tick_job is not None:
            try:
                self.after_cancel(self._tick_job)
            except tk.TclError:
                pass
        super().destroy()
