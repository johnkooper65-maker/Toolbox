"""Network Tools: Connections (every TCP/UDP connection and the program that owns it), Devices (what is on your
local network: IP address, MAC address and name) and the Speed test."""
import csv
import io
import threading
import tkinter as tk

from toolbox_app import dpi
from tkinter import messagebox, ttk

from toolbox_app import net_engine as ne
from toolbox_app import notify, theme
from toolbox_app.core import BaseTool, load_config, save_config
from toolbox_app.theme import PALETTES
from toolbox_app.tools.speedtest import SpeedTestTab

SETTINGS_KEY = "nettools"
REFRESH_MS = 3000
COLUMNS = (("process", "Program", 160, "w"), ("pid", "PID", 60, "e"), ("proto", "Type", 50, "center"),
           ("laddr", "Local address", 140, "w"), ("lport", "Port", 55, "e"), ("raddr", "Remote address", 150, "w"),
           ("rport", "Port", 55, "e"), ("state", "State", 100, "w"))


def cfg_alert(cfg):
    return cfg.get("watch_alert", True)


def _card(parent):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", padx=6, pady=(8, 0))
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=12, pady=10)
    return inner


class NetworkTool(BaseTool):
    TITLE = "Network Tools"
    TABS = [("connections", "Connections"), ("devices", "Devices"), ("speedtest", "Speed test")]
    list_connections = staticmethod(ne.list_connections)       # tests replace these
    find_devices = staticmethod(ne.find_devices)
    end_process = staticmethod(ne.end_process)
    program_path = staticmethod(ne.program_path)
    block_program = staticmethod(ne.block_program)
    unblock_program = staticmethod(ne.unblock_program)
    alert = staticmethod(notify.send)
    confirm = staticmethod(lambda title, text, parent=None: messagebox.askyesno(title, text, parent=parent))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        cfg = cfg if isinstance(cfg, dict) else {}
        self.rows = []                      # every connection from the last read
        self.shown = {}                     # tree iid -> row
        self.sort_col, self.sort_rev = cfg.get("sort") if cfg.get("sort") in [c[0] for c in COLUMNS] else "process", \
            bool(cfg.get("sort_rev", False))
        self.reading = False
        self._auto = None
        self.scanning = False
        self.scan_cancel = None
        self.devices = []
        self.pal = None
        self.cfg = cfg
        self.watch = ne.clean_watch(cfg.get("watch"))
        blocked = cfg.get("blocked")
        self.blocked = {str(k): str(v) for k, v in blocked.items()} if isinstance(blocked, dict) else {}
        self.active_watch = set()           # watched programs that already had an internet connection on the last look
        self.alerts_seen = 0
        self._build_ui()
        self.start_polling()
        self.after(100, self.refresh)

    def apply_theme_extras(self, pal):
        self.pal = pal
        self.speed_tab.apply_theme_extras(pal)

    @property
    def running(self):
        """A speed test is under way (the launcher then keeps the tool instead of closing it when nobody looks)."""
        tab = getattr(self, "speed_tab", None)
        return bool(tab is not None and tab.running)

    # ---------------------------------------------------------------- layout
    def _build_ui(self):
        nb = ttk.Notebook(self.body)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        conn, dev = tk.Frame(nb), tk.Frame(nb)
        nb.add(conn, text="  Connections  ")
        nb.add(dev, text="  Devices  ")
        self.speed_tab = SpeedTestTab(nb)
        nb.add(self.speed_tab, text="  Speed test  ")
        self.notebook = nb
        self.register_tabs(nb, [("connections", conn), ("devices", dev), ("speedtest", self.speed_tab)])
        self._build_connections(conn)
        self._build_devices(dev)

    def _build_connections(self, tab):
        card = _card(tab)
        top = tk.Frame(card)
        top.pack(fill="x")
        tk.Label(top, text="Filter").pack(side="left")
        self.filter_var = tk.StringVar()
        e = tk.Entry(top, textvariable=self.filter_var, width=24)
        e.pack(side="left", padx=6)
        self.filter_var.trace_add("write", lambda *a: self.apply_filter())
        self.tcp_var = tk.BooleanVar(value=bool(self.cfg.get("tcp", True)))
        self.udp_var = tk.BooleanVar(value=bool(self.cfg.get("udp", True)))
        self.listen_var = tk.BooleanVar(value=bool(self.cfg.get("hide_listening", False)))
        self.local_var = tk.BooleanVar(value=bool(self.cfg.get("hide_local", False)))
        self.auto_var = tk.BooleanVar(value=bool(self.cfg.get("auto", False)))
        for text, var in (("TCP", self.tcp_var), ("UDP", self.udp_var), ("Hide idle", self.listen_var),
                          ("Hide local", self.local_var)):
            tk.Checkbutton(top, text=text, variable=var, command=self.apply_filter).pack(side="left", padx=(6, 0))
        row = tk.Frame(card)
        row.pack(fill="x", pady=(6, 0))
        tk.Button(row, text="Refresh", command=self.refresh).pack(side="left")
        tk.Checkbutton(row, text="Keep refreshing", variable=self.auto_var, command=self.toggle_auto).pack(side="left", padx=8)
        self.count_label = tk.Label(row, text="", fg="#888888")
        self.count_label.pack(side="left", padx=8)
        tk.Button(row, text="Copy", command=self.copy_selected).pack(side="right")
        self.end_btn = tk.Button(row, text="Close this program", command=self.end_selected)
        self.end_btn.pack(side="right", padx=6)
        wrow = tk.Frame(card)
        wrow.pack(fill="x", pady=(6, 0))
        self.watch_alert_var = tk.BooleanVar(value=bool(cfg_alert(self.cfg)))
        tk.Checkbutton(wrow, text="Alert me when a watched program goes online", variable=self.watch_alert_var,
                       command=self.toggle_watch_alert).pack(side="left")
        self.block_btn = tk.Button(wrow, text="Block this program", command=self.block_selected)
        self.block_btn.pack(side="right")
        self.blocked_btn = tk.Button(wrow, text="Blocked...", command=self.show_blocked)
        self.blocked_btn.pack(side="right", padx=6)
        self.watch_btn = tk.Button(wrow, text="Watch this program", command=self.watch_selected)
        self.watch_btn.pack(side="right")
        self.watch_label = tk.Label(card, text="", anchor="w", justify="left", wraplength=640, fg="#888888")
        self.watch_label.pack(fill="x", pady=(2, 0))
        frame = tk.Frame(card)
        frame.pack(fill="both", expand=True, pady=(8, 0))
        self.tree = ttk.Treeview(frame, columns=[c[0] for c in COLUMNS], show="headings", height=16, selectmode="browse")
        for col, text, w, anchor in COLUMNS:
            self.tree.heading(col, text=text, command=lambda c=col: self.sort_by(c))
            self.tree.column(col, width=w, anchor=anchor, stretch=col in ("process", "raddr"))
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sy.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        self.conn_status = tk.Label(card, text="", anchor="w", justify="left", wraplength=640)
        self.conn_status.pack(fill="x", pady=(6, 0))
        self.tree.tag_configure("outside", foreground="#e8a33d")
        self.tree.tag_configure("watched", foreground="#ff5c5c")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._update_watch_button())
        self._mark_sort()
        self._show_watch_label()
        if self.auto_var.get() or self._watching():
            self._auto = self.after(REFRESH_MS, self._auto_tick)

    def _build_devices(self, tab):
        card = _card(tab)
        tk.Label(card, text="Find the devices on your home or office network.", anchor="w").pack(fill="x")
        row = tk.Frame(card)
        row.pack(fill="x", pady=(8, 0))
        self.scan_btn = tk.Button(row, text="Scan network", width=14, command=self.toggle_scan)
        self.scan_btn.pack(side="left")
        self.scan_progress = ttk.Progressbar(row, mode="determinate", maximum=100, length=200)
        self.scan_progress.pack(side="left", padx=10)
        tk.Button(row, text="Copy list", command=self.copy_devices).pack(side="right")
        self.scan_label = tk.Label(card, text="", anchor="w", fg="#888888", wraplength=640, justify="left")
        self.scan_label.pack(fill="x", pady=(6, 0))
        frame = tk.Frame(card)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        self.dev_tree = ttk.Treeview(frame, columns=("ip", "mac", "host", "note"), show="headings", height=14,
                                     selectmode="browse")
        for col, text, w in (("ip", "IP address", 130), ("mac", "MAC address", 150), ("host", "Name", 260), ("note", "", 80)):
            self.dev_tree.heading(col, text=text)
            self.dev_tree.column(col, width=w, anchor="w")
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.dev_tree.yview)
        self.dev_tree.configure(yscrollcommand=sy.set)
        self.dev_tree.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        tk.Label(card, text="Devices that are asleep or that ignore ping may not show up. Scanning only looks at your "
                            "own network.", fg="#888888", anchor="w", justify="left", wraplength=640).pack(fill="x", pady=(6, 0))

    # ---------------------------------------------------------------- connections
    def say(self, text, problem=False):
        self.conn_status.config(text=text, fg="#d9534f" if problem else self.title_label.cget("fg"))

    def refresh(self):
        if self.reading or not self.alive:
            return False
        self.reading = True

        def done(rows, error):
            self.reading = False
            if error is not None:
                self.say(str(error) if isinstance(error, ne.NetError) else "The list of connections could not be read.", True)
                return
            self.rows = rows
            self.apply_filter()
            self.check_watch()

        self.background(type(self).list_connections, done)
        return True

    def toggle_auto(self):
        self.save()
        self._ensure_timer()

    def _ensure_timer(self):
        if (self.auto_var.get() or self._watching()) and self._auto is None and self.alive:
            self._auto = self.after(REFRESH_MS, self._auto_tick)

    def _auto_tick(self):
        self._auto = None
        if not self.alive or not (self.auto_var.get() or self._watching()):
            return
        # a watched program is looked for even while this tool is hidden in the background
        if self.winfo_ismapped() or self._watching():
            self.refresh()
        self._auto = self.after(REFRESH_MS, self._auto_tick)

    # ---------------------------------------------------------------- watch list
    def _watching(self):
        return bool(self.watch) and bool(self.watch_alert_var.get())

    def _show_watch_label(self):
        if not self.watch:
            text = "Watch list is empty. Pick a program in the list and press \"Watch this program\"; it turns red when it goes online."
        else:
            text = "Watching: " + ", ".join(self.watch) + ("" if self.watch_alert_var.get() else "  (alerts are off)")
        self.watch_label.config(text=text)
        self._update_watch_button()

    def _update_watch_button(self):
        r = self.selected_row()
        on = bool(r) and ne.program_key(r["process"]) in {ne.program_key(n) for n in self.watch}
        self.watch_btn.config(text="Stop watching" if on else "Watch this program")

    def toggle_watch_alert(self):
        self.save()
        self._show_watch_label()
        self._ensure_timer()

    def watch_selected(self):
        r = self.selected_row()
        if not r or not r["pid"] or r["process"].startswith("("):
            self.say("Pick a connection in the list first.")
            return False
        key = ne.program_key(r["process"])
        if key in {ne.program_key(n) for n in self.watch}:
            self.watch = [n for n in self.watch if ne.program_key(n) != key]
            self.active_watch.discard(key)
            self.say(f"No longer watching {r['process']}.")
        else:
            if len(self.watch) >= ne.MAX_WATCH:
                self.say(f"The watch list is full ({ne.MAX_WATCH} programs).", True)
                return False
            self.watch = ne.clean_watch(self.watch + [r["process"]])
            # it may be online right now: that is not a new event, so don't announce it
            self.active_watch.add(key)
            self.say(f"Watching {r['process']}. You will be told when it goes online.")
        self.save()
        self._show_watch_label()
        self.apply_filter(keep_message=True)
        self._ensure_timer()
        return True

    def check_watch(self):
        """Called after every read of the connection list: announce watched programs that just went online."""
        if not self.watch:
            return []
        fresh = ne.watch_alerts(self.rows, self.watch, self.active_watch)
        if not fresh or not self.watch_alert_var.get():
            return []
        for name, ip, port in fresh:
            self.alerts_seen += 1
            text = f"{name} opened an internet connection ({ip}:{port})."
            self.say("⚠ " + text, True)
            try:
                self.bell()
            except Exception:                               # noqa: BLE001
                pass
            try:
                type(self).alert("Toolbox: program went online", text)
            except Exception:                               # noqa: BLE001 - a notification is never worth an error
                pass
        return fresh

    # ---------------------------------------------------------------- firewall
    def block_selected(self):
        r = self.selected_row()
        if not r:
            self.say("Pick a connection in the list first.")
            return False
        path = type(self).program_path(r["pid"])
        if not path:
            self.say("Windows would not say where that program is, so it can't be blocked from here.", True)
            return False
        if not ne.can_block(path):
            self.say("That program belongs to Windows itself (or to Toolbox) and can't be blocked from here.", True)
            return False
        if not type(self).confirm("Block this program", f"Block {r['process']} from the internet?\n\n{path}\n\n"
                                  "Toolbox adds a rule to the Windows Firewall that stops it from connecting out or "
                                  "accepting connections. Programs that are already connected may keep their current "
                                  "connection until they are closed. You can undo this with \"Blocked...\".", parent=self):
            return False
        self._change_firewall(path, r["process"], block=True)
        return True

    def _change_firewall(self, path, name, block, as_admin=False):
        fn = type(self).block_program if block else type(self).unblock_program

        def work():
            return fn(path, as_admin=as_admin)

        def done(ok, error):
            if error is not None:
                self.say(str(error) if isinstance(error, ne.NetError) else "The firewall could not be changed.", True)
                return
            if ok is False:                                   # Windows wants an administrator
                if type(self).confirm("Administrator permission needed", "Windows only lets an administrator change the "
                                      "firewall. Toolbox can ask Windows for that permission now. Continue?", parent=self):
                    self._change_firewall(path, name, block, as_admin=True)
                else:
                    self.say("Nothing was changed.")
                return
            if block:
                self.blocked[path] = name
                self.say(f"{name} is blocked in the Windows Firewall.")
            else:
                self.blocked.pop(path, None)
                self.say(f"{name} is no longer blocked.")
            self.save()

        self.background(work, done)

    def show_blocked(self):
        BlockedDialog(self)

    def unblock(self, path):
        self._change_firewall(path, self.blocked.get(path, path), block=False)

    def visible_rows(self):
        out = [r for r in self.rows if ne.matches(r, self.filter_var.get(), self.tcp_var.get(), self.udp_var.get(),
                                                  self.listen_var.get(), self.local_var.get())]
        out.sort(key=lambda r: ne.sort_key(r, self.sort_col), reverse=self.sort_rev)
        return out

    def apply_filter(self, keep_message=False):
        keep = self.tree.selection()[0] if self.tree.selection() else None
        rows = self.visible_rows()
        self.tree.delete(*self.tree.get_children())
        self.shown = {}
        seen = {}
        watch_keys = {ne.program_key(n) for n in self.watch}
        for r in rows:
            rid = ne.row_id(r)
            n = seen.get(rid, 0)
            seen[rid] = n + 1
            iid = rid if n == 0 else f"{rid}#{n}"
            self.shown[iid] = r
            outside = bool(r["raddr"]) and not ne.is_private(r["raddr"])
            watched = outside and ne.program_key(r["process"]) in watch_keys
            self.tree.insert("", "end", iid=iid, tags=("watched",) if watched else ("outside",) if outside else (),
                             values=(r["process"], r["pid"] or "", r["proto"], r["laddr"], r["lport"] or "", r["raddr"],
                                     r["rport"] or "", r["state"]))
        if keep and self.tree.exists(keep):
            self.tree.selection_set(keep)
        n_out = sum(1 for r in rows if r["raddr"] and not ne.is_private(r["raddr"]))
        n_watch = sum(1 for r in rows if ne.program_key(r["process"]) in watch_keys and ne.is_internet(r))
        self.count_label.config(text=f"{len(rows)} connections ({n_out} to the internet, in orange"
                                + (f"; {n_watch} from watched programs, in red)" if self.watch else ")")
                                if rows else "No connections match")
        if not keep_message:
            self.say("")

    def sort_by(self, col):
        if col == self.sort_col:
            self.sort_rev = not self.sort_rev
        else:
            self.sort_col, self.sort_rev = col, False
        self._mark_sort()
        self.apply_filter()
        self.save()

    def _mark_sort(self):
        for col, text, _w, _a in COLUMNS:
            arrow = (" ▼" if self.sort_rev else " ▲") if col == self.sort_col else ""
            self.tree.heading(col, text=text + arrow)

    def selected_row(self):
        sel = self.tree.selection()
        return self.shown.get(sel[0]) if sel else None

    def copy_selected(self):
        r = self.selected_row()
        if not r:
            self.say("Pick a connection in the list first.")
            return False
        text = f"{r['process']} (pid {r['pid']}) {r['proto']} {r['laddr']}:{r['lport']} -> {r['raddr']}:{r['rport']} {r['state']}"
        self.clipboard_clear()
        self.clipboard_append(text.strip())
        self.say("Copied.")
        return True

    def end_selected(self):
        r = self.selected_row()
        if not r:
            self.say("Pick a connection in the list first.")
            return False
        if not ne.can_end(r["pid"]):
            self.say("That one belongs to Windows itself (or to Toolbox) and can't be closed from here.", True)
            return False
        if not messagebox.askyesno("Close this program", f"Close {r['process']} (pid {r['pid']})?\n\nAnything you have not saved "
                                   "in it will be lost.", parent=self):
            return False
        try:
            type(self).end_process(r["pid"])
        except ne.NetError as e:
            self.say(str(e), True)
            return False
        self.say(f"Closed {r['process']}.")
        self.refresh()
        return True

    # ---------------------------------------------------------------- devices
    def toggle_scan(self):
        if self.scanning:
            if self.scan_cancel is not None:
                self.scan_cancel.set()
            self.scan_label.config(text="Stopping...")
            return
        self.start_scan()

    def start_scan(self):
        if self.scanning or not self.alive:
            return False
        self.scanning = True
        cancel = self.scan_cancel = threading.Event()
        self.scan_btn.config(text="Stop")
        self.scan_progress.config(value=0)
        self.scan_label.config(text="Looking for devices... this takes about half a minute.", fg=self.title_label.cget("fg"))

        def progress(done, total):
            self.post("scan", done, total)

        def work():
            return type(self).find_devices(cancel=cancel, progress=progress)

        def done(result, error):
            self.scanning = False
            self.scan_btn.config(text="Scan network")
            self.scan_progress.config(value=0)
            if error is not None:
                self.scan_label.config(text=str(error) if isinstance(error, ne.NetError) else "The scan could not be finished.",
                                       fg="#d9534f" if "Stopped" not in str(error) else self.title_label.cget("fg"))
                return
            self.devices = result["devices"]
            self.dev_tree.delete(*self.dev_tree.get_children())
            for i, d in enumerate(self.devices):
                self.dev_tree.insert("", "end", iid=str(i), values=(d["ip"], d["mac"], d["host"], "this PC" if d["you"] else ""))
            self.scan_label.config(text=f"Found {len(self.devices)} devices on {result['network']}.",
                                   fg=self.title_label.cget("fg"))

        self.background(work, done)
        return True

    def handle_message(self, msg):
        if msg[0] == "scan" and self.scanning:
            _k, done, total = msg
            self.scan_progress.config(value=100.0 * done / max(1, total))

    def copy_devices(self):
        if not self.devices:
            self.scan_label.config(text="Scan the network first.")
            return False
        buf = io.StringIO()
        w = csv.writer(buf, delimiter="\t", lineterminator="\n")
        w.writerow(["IP address", "MAC address", "Name"])
        for d in self.devices:
            w.writerow([d["ip"], d["mac"], d["host"]])
        self.clipboard_clear()
        self.clipboard_append(buf.getvalue())
        self.scan_label.config(text="List copied. You can paste it into a spreadsheet.")
        return True

    # ---------------------------------------------------------------- saving
    def save(self):
        try:
            save_config({SETTINGS_KEY: {"watch": list(self.watch), "watch_alert": bool(self.watch_alert_var.get()),
                                        "blocked": dict(self.blocked),
                                        "sort": self.sort_col, "sort_rev": self.sort_rev, "tcp": bool(self.tcp_var.get()),
                                        "udp": bool(self.udp_var.get()), "hide_listening": bool(self.listen_var.get()),
                                        "hide_local": bool(self.local_var.get()), "auto": bool(self.auto_var.get())}})
        except Exception:                                   # noqa: BLE001
            pass

    def go_back(self):
        if self.scan_cancel is not None:
            self.scan_cancel.set()
        self.speed_tab.keep_alive = self.keep_alive
        self.speed_tab.leave()
        self.save()
        super().go_back()

    def destroy(self):
        if self.scan_cancel is not None:
            self.scan_cancel.set()
        self.save()
        super().destroy()


class BlockedDialog(tk.Toplevel):
    """The programs Toolbox has blocked in the firewall, with a button to let one back through."""

    def __init__(self, tool):
        super().__init__(tool)
        self.tool = tool
        self.title("Blocked programs")
        self.transient(tool.winfo_toplevel())
        self.geometry(f"{dpi.px(560)}x{dpi.px(300)}")
        tk.Label(self, text="Programs Toolbox has blocked in the Windows Firewall:", anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        self.listbox = tk.Listbox(self, activestyle="none")
        self.listbox.pack(fill="both", expand=True, padx=12)
        self.paths = sorted(tool.blocked)
        for p in self.paths:
            self.listbox.insert("end", f"{tool.blocked[p]}   -   {p}")
        if not self.paths:
            self.listbox.insert("end", "Nothing is blocked.")
        row = tk.Frame(self)
        row.pack(fill="x", padx=12, pady=10)
        tk.Button(row, text="Close", command=self.destroy).pack(side="right")
        self.unblock_btn = tk.Button(row, text="Unblock", command=self.unblock_selected)
        self.unblock_btn.pack(side="right", padx=6)
        theme.apply_theme_tree(self, getattr(tool, "pal", None) or PALETTES["dark"])

    def unblock_selected(self):
        sel = self.listbox.curselection()
        if not sel or not self.paths:
            return False
        self.tool.unblock(self.paths[sel[0]])
        self.destroy()
        return True
