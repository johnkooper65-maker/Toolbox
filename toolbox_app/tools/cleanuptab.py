"""The 'Cleanup' tab of Explorer Tools: clears the leftovers Windows keeps and never tidies up (temporary files, old
Windows Update downloads, crash dumps, error reports, thumbnail caches). Press Scan to see how much each kind holds,
tick what you want gone and press Clean. Scanning removes nothing, and cleaning only touches the ticked kinds, asks
first, leaves files that were changed recently or are in use, and never follows links."""
import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from toolbox_app import cleanup_engine as ce
from toolbox_app import resizer, theme
from toolbox_app.core import load_config, log_error, save_config
from toolbox_app.dupe_engine import format_size

SETTINGS_KEY = "cleanup"
CHECK_ON, CHECK_OFF = "☑", "☐"


def _card(parent, expand=False):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="both" if expand else "x", expand=expand, padx=6, pady=(8, 0))
    inner = tk.Frame(card)
    inner.pack(fill="both" if expand else "x", expand=expand, padx=12, pady=10)
    return inner


class CleanupTab(tk.Frame):
    """Own frame with its own message queue so it can live inside another tool's notebook."""
    TITLE = "Cleanup"
    # the parts that touch the disk or ask the person: tests replace these
    scanner = staticmethod(ce.scan)
    cleaner = staticmethod(ce.clean)
    admin_check = staticmethod(ce.is_admin)
    elevator = staticmethod(ce.run_elevated)          # (ids) -> (exit code, result): cleans in a helper with administrator rights
    can_elevate = staticmethod(lambda: sys.platform == "win32")
    bin_size = staticmethod(ce.recycle_bin_size)
    bin_emptier = staticmethod(ce.empty_recycle_bin)
    confirm = staticmethod(lambda title, text, parent: messagebox.askyesno(title, text, parent=parent, icon="warning",
                                                                             default="no"))

    def __init__(self, parent):
        super().__init__(parent)
        self.q = queue.Queue()
        self.alive = True
        self.keep_alive = False
        self._after_id = None
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.cats = ce.categories()
        known = {c.id for c in self.cats}
        saved = self.cfg.get("ticked")
        self.ticked = {c.id for c in self.cats if c.recommended} if not isinstance(saved, list) else \
            {i for i in saved if i in known}
        self.found = {}                          # category id -> scan info
        self.busy = False
        self.cancel = None
        self.lead = ""                           # what the last cleaning said: shown in front of the result of the next scan
        self.admin = bool(type(self).admin_check())

        top = _card(self)
        tk.Label(top, text="Clear the leftovers Windows keeps and never tidies up. Press Scan to see how much there is. "
                           "Scanning removes nothing.", anchor="w", justify="left", wraplength=640).pack(fill="x")
        row = tk.Frame(top)
        row.pack(fill="x", pady=(8, 0))
        self.scan_btn = tk.Button(row, text="Scan", width=10, command=self.toggle_scan)
        self.scan_btn.pack(side="left")
        self.clean_btn = tk.Button(row, text="Clean ticked items...", command=self.clean_ticked, state="disabled")
        self.clean_btn.pack(side="left", padx=8)
        self.admin_btn = tk.Button(row, text="Clean as administrator...", command=self.clean_as_admin, state="disabled")
        self.admin_btn.pack(side="left")
        self.status = tk.Label(row, text="", anchor="w", fg="#888888")
        self.status.pack(side="left", padx=8, fill="x", expand=True)

        box = _card(self, expand=True)
        frame = tk.Frame(box)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=("files", "size", "note"), show="tree headings", height=8,
                                 selectmode="browse")
        self.tree.heading("#0", text="Leftovers")
        self.tree.column("#0", width=290, anchor="w")
        for col, text, w, a in (("files", "Files", 70, "e"), ("size", "Size", 90, "e"), ("note", "", 230, "w")):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor=a, stretch=(col == "note"))
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sy.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self.on_click)
        self.tree.bind("<space>", lambda e: self.toggle_selected())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_desc())
        resizer.make_resizable(self.tree, key="explorer.cleanup_list", min_size=(200, 100))
        self.desc = tk.Label(box, text="", anchor="w", justify="left", wraplength=640, fg="#888888")
        self.desc.pack(fill="x", pady=(6, 0))
        self.admin_note = tk.Label(box, text="", anchor="w", justify="left", wraplength=640)
        self.admin_note.pack(fill="x", pady=(4, 0))

        self.bin_card = _card(self)
        brow = tk.Frame(self.bin_card)
        brow.pack(fill="x")
        self.bin_label = tk.Label(brow, text="Recycle Bin", anchor="w")
        self.bin_label.pack(side="left", fill="x", expand=True)
        self.bin_btn = tk.Button(brow, text="Empty Recycle Bin...", command=self.empty_bin)
        self.bin_btn.pack(side="right")
        self.fill_tree()
        self.refresh_bin()
        self.start_polling()

    # ---------------------------------------------------------------- plumbing
    def start_polling(self):
        self._after_id = self.after(100, self._poll)

    def _poll(self):
        if not self.alive:
            return
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                break
            try:
                self.handle_message(msg)
            except Exception:                                  # noqa: BLE001
                log_error()
        try:
            self._after_id = self.after(100, self._poll)
        except tk.TclError:
            pass

    def post(self, *msg):
        self.q.put(msg)

    def drain(self):
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                return
            self.handle_message(msg)

    def handle_message(self, msg):
        if msg and msg[0] == "progress" and self.busy:
            _k, cid, files, size = msg
            cat = next((c for c in self.cats if c.id == cid), None)
            self.say(f"{cat.name if cat else cid}: {files:,} files, {format_size(size)}")

    def background(self, work, done):
        box = {}

        def runner():
            try:
                box["result"] = work()
            except Exception as e:                             # noqa: BLE001 - handed to done()
                box["error"] = e
            box["finished"] = True

        threading.Thread(target=runner, daemon=True).start()

        def poll():
            try:
                if not box.get("finished"):
                    if self.alive:
                        self.after(25, poll)
                    return
                if not self.alive or not self.winfo_exists():
                    return
                done(box.get("result"), box.get("error"))
            except tk.TclError:
                pass
            except Exception:                                  # noqa: BLE001
                log_error()

        self.after(25, poll)

    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else (theme.LAST_PAL.get("muted") or "#888888"))

    def save(self):
        try:
            save_config({SETTINGS_KEY: {"ticked": sorted(self.ticked)}})
        except Exception:                                      # noqa: BLE001
            pass

    # ---------------------------------------------------------------- the list
    def fill_tree(self):
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for c in self.cats:
            info = self.found.get(c.id)
            files = size = note = ""
            if info is not None:
                if info["missing"]:
                    note = "Nothing here"
                elif info["needs_admin"]:
                    files, size = f"{info['files']:,}", format_size(info["bytes"])
                    note = "Needs administrator rights"
                else:
                    files, size = f"{info['files']:,}", format_size(info["bytes"])
                    if info["skipped_recent"]:
                        note = f"{info['skipped_recent']} recent files stay"
            elif c.admin and not self.admin:
                note = "Needs administrator rights"
            mark = CHECK_ON if c.id in self.ticked else CHECK_OFF
            self.tree.insert("", "end", iid=c.id, text=f"  {mark}  {c.name}", values=(files, size, note))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])
        self.update_buttons()
        self.show_desc()

    def on_click(self, e):
        iid = self.tree.identify_row(e.y)
        if iid and self.tree.identify_region(e.x, e.y) in ("tree", "cell") and e.x < 52:
            self.toggle(iid)

    def toggle_selected(self):
        sel = self.tree.selection()
        if sel:
            self.toggle(sel[0])
        return "break"

    def toggle(self, cid):
        if cid in self.ticked:
            self.ticked.discard(cid)
        else:
            self.ticked.add(cid)
        self.save()
        self.fill_tree()

    def show_desc(self):
        sel = self.tree.selection()
        cat = next((c for c in self.cats if sel and c.id == sel[0]), None)
        self.desc.config(text=cat.desc if cat else "Click the box in front of a line to tick or untick it.")
        needs = any(c.admin for c in self.cats)
        self.admin_note.config(text="" if self.admin or not needs else
                               "Lines marked \"Needs administrator rights\" are skipped by \"Clean ticked items\". Use \"Clean as "
                               "administrator...\" to clean them too: Windows asks for permission first, and Toolbox itself "
                               "keeps running as normal.")

    def update_buttons(self):
        can = (not self.busy) and bool(self.runnable())
        self.clean_btn.config(state="normal" if can else "disabled")
        if self.admin or not type(self).can_elevate():             # already administrator (or not Windows): nothing to ask for
            self.admin_btn.config(state="disabled", text="Running as administrator" if self.admin else
                                  "Clean as administrator...")
        else:
            self.admin_btn.config(text="Clean as administrator...",
                                  state="normal" if (not self.busy and self.runnable_admin()) else "disabled")

    def runnable_admin(self):
        """Like runnable(), but for the helper that has administrator rights: the lines that need them count too."""
        return [c for c in self.cats if c.id in self.ticked and self.found.get(c.id) is not None
                and not self.found[c.id]["missing"] and self.found[c.id]["files"] > 0]

    def runnable(self):
        """The ticked categories that were found, hold something and can be cleaned now."""
        out = []
        for c in self.cats:
            info = self.found.get(c.id)
            if c.id not in self.ticked or info is None or info["missing"] or info["files"] <= 0:
                continue
            if c.admin and not self.admin:
                continue
            out.append(c)
        return out

    # ---------------------------------------------------------------- scanning
    def toggle_scan(self):
        if self.busy:
            if self.cancel is not None:
                self.cancel.set()
            self.say("Stopping...")
            return False
        return self.start_scan()

    def start_scan(self):
        if self.busy or not self.alive:
            return False
        self.busy = True
        cancel = self.cancel = threading.Event()
        self.admin = bool(type(self).admin_check())
        self.scan_btn.config(text="Stop")
        self.update_buttons()
        self.say("Looking...")

        def work():
            return type(self).scanner(cancel=cancel, progress=lambda cid, f, b: self.post("progress", cid, f, b),
                                      admin=self.admin)

        def done(result, error):
            self.drain()
            self.busy = False
            self.scan_btn.config(text="Scan")
            if isinstance(error, ce.Cancelled) or cancel.is_set():
                self.say("Stopped.")
                self.update_buttons()
                return
            if error is not None:
                log_error()
                self.say("The scan stopped because of a problem.", True)
                self.update_buttons()
                return
            self.found = result
            self.fill_tree()
            total = sum(i["bytes"] for c in self.cats for i in [result.get(c.id)] if i and not i["needs_admin"])
            lead, self.lead = (self.lead + " ") if self.lead else "", ""
            self.say(f"{lead}{format_size(total)} of leftovers found that can be cleared now.")

        self.background(work, done)
        return True

    # ---------------------------------------------------------------- cleaning
    def clean_ticked(self):
        todo = self.runnable()
        if self.busy or not todo:
            self.say("Scan first, then tick what you want cleared.", True)
            return False
        total = sum(self.found[c.id]["bytes"] for c in todo)
        lines = "\n".join(f"  - {c.name}: {format_size(self.found[c.id]['bytes'])}" for c in todo)
        if not type(self).confirm("Clean up", f"Delete these leftovers ({format_size(total)} in all)?\n\n{lines}\n\n"
                                  "Files changed recently or in use are left alone. This does not use the Recycle Bin.", self):
            return False
        self.busy = True
        cancel = self.cancel = threading.Event()
        self.scan_btn.config(text="Stop")
        self.update_buttons()
        self.say("Cleaning...")
        ids = [c.id for c in todo]

        def work():
            return type(self).cleaner(ids, cancel=cancel, admin=self.admin,
                                      progress=lambda cid, n, b: self.post("progress", cid, n, b))

        def done(result, error):
            self.drain()
            self.busy = False
            self.scan_btn.config(text="Scan")
            if isinstance(error, ce.Cancelled):
                self.say("Stopped. What was already removed stays removed.")
            elif error is not None:
                log_error()
                self.say("The cleanup stopped because of a problem.", True)
            else:
                msg = f"Freed {format_size(result['freed'])} ({result['removed']:,} files)."
                if result["skipped"]:
                    msg += f" {result['skipped']:,} files stayed (recent or in use)."
                self.say(msg)
                self.lead = msg
            self.start_scan()                                  # show what is left

        self.background(work, done)
        return True

    def clean_as_admin(self):
        """Clean the ticked items, the ones that need administrator rights included: Windows asks for permission and a
        helper does the cleaning, while Toolbox stays as it is."""
        todo = self.runnable_admin()
        if self.busy or self.admin or not type(self).can_elevate():
            return False
        if not todo:
            self.say("Scan first, then tick what you want cleared.", True)
            return False
        total = sum(self.found[c.id]["bytes"] for c in todo)
        lines = "\n".join(f"  - {c.name}: {format_size(self.found[c.id]['bytes'])}" for c in todo)
        if not type(self).confirm("Clean as administrator",
                                  f"Delete these leftovers ({format_size(total)} in all), with administrator permission?"
                                  f"\n\n{lines}\n\nWindows will ask you to allow it first. Files changed recently or in use "
                                  "are left alone. This does not use the Recycle Bin.", self):
            return False
        self.busy = True
        self.cancel = None
        self.scan_btn.config(state="disabled")
        self.update_buttons()
        self.say("Waiting for administrator permission...")
        ids = [c.id for c in todo]

        def work():
            return type(self).elevator(ids)

        def done(result, error):
            self.busy = False
            self.scan_btn.config(state="normal", text="Scan")
            declined = error is not None and type(error).__name__ == "ElevationDeclined"
            problem = False
            if declined:
                msg = "Cancelled, nothing was deleted."
            elif error is not None:
                msg = str(error) if str(error) else "The cleanup could not be started as administrator."
                problem = True
                log_error()
            else:
                code, res = result if result else (ce.EXIT_FAILED, None)
                if code != ce.EXIT_OK:
                    msg = ce.ELEVATED_MESSAGES.get(code, "The cleanup could not be done as administrator.")
                    problem = True
                elif res:
                    msg = f"Freed {format_size(res.get('freed', 0))} ({res.get('removed', 0):,} files) as administrator."
                    if res.get("skipped"):
                        msg += f" {res['skipped']:,} files stayed (recent or in use)."
                else:
                    msg = "Cleaned as administrator."
            self.say(msg, problem)
            self.lead = msg                                    # shown in front of the result of the scan below
            self.start_scan()                                  # show what is left (the message above stays in front of it)

        self.background(work, done)
        return True

    # ---------------------------------------------------------------- the Recycle Bin
    def refresh_bin(self):
        info = type(self).bin_size()
        if info is None:
            self.bin_label.config(text="Recycle Bin")
            self.bin_btn.config(state="disabled" if self._not_windows() else "normal")
            return
        items, size = info
        self.bin_label.config(text=f"Recycle Bin: {items:,} items, {format_size(size)}")
        self.bin_btn.config(state="normal" if items else "disabled")

    @staticmethod
    def _not_windows():
        import os
        return os.name != "nt"

    def empty_bin(self):
        info = type(self).bin_size()
        what = f"{info[0]:,} items ({format_size(info[1])})" if info else "everything in it"
        if not type(self).confirm("Empty Recycle Bin", f"Permanently delete {what} from the Recycle Bin?\n\n"
                                  "This can't be undone.", self):
            return False
        ok = type(self).bin_emptier()
        self.refresh_bin()
        self.say("The Recycle Bin is empty." if ok else "The Recycle Bin could not be emptied.", not ok)
        return ok

    # ---------------------------------------------------------------- housekeeping
    def leave(self):
        if self.busy and not self.keep_alive and self.cancel is not None:
            self.cancel.set()

    def destroy(self):
        self.alive = False
        if self.cancel is not None:
            self.cancel.set()
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
        super().destroy()
