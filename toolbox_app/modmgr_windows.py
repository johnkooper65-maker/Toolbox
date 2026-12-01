"""The two windows of the 32.3 mod manager: Profiles (named sets of switched-on mods) and Clean up (stray files, missing and
duplicate mods). They belong to one tab of the mod manager and work through it."""
import tkinter as tk
from tkinter import messagebox, ttk

from toolbox_app import modmgr_engine as me
from toolbox_app import modmgr_extras as mx
from toolbox_app import theme


class ProfilesWindow(tk.Toplevel):
    """Save which mods are switched on (and the options picked) under a name, and switch to a saved set in one click."""

    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab
        self.mgr = tab.current_manager()
        self.title("Profiles")
        self.geometry("460x420")
        self.minsize(380, 320)
        self.transient(tab.winfo_toplevel())
        self.bind("<Escape>", lambda e: self.destroy())
        tk.Label(self, anchor="w", justify="left", wraplength=420,
                 text="A profile remembers which mods are switched on and which options are picked. Switch to a profile to get "
                      "exactly that set back in one click. Mods installed after a profile was saved are left as they are.").pack(
            fill="x", padx=12, pady=(10, 6))
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=12)
        self.list = tk.Listbox(box, exportselection=False, activestyle="none", height=8)
        ys = ttk.Scrollbar(box, orient="vertical", command=self.list.yview)
        self.list.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self.list.pack(side="left", fill="both", expand=True)
        self.list.bind("<<ListboxSelect>>", lambda e: self.pick())
        self.list.bind("<Double-1>", lambda e: self.switch())
        self.info = tk.Label(self, text="", anchor="w", justify="left", wraplength=420)
        self.info.pack(fill="x", padx=12, pady=(6, 0))
        row = tk.Frame(self)
        row.pack(fill="x", padx=12, pady=(6, 0))
        self.switch_btn = tk.Button(row, text="Switch to this profile", command=self.switch, state="disabled")
        self.switch_btn.pack(side="left")
        self.delete_btn = tk.Button(row, text="Delete", command=self.delete, state="disabled")
        self.delete_btn.pack(side="left", padx=6)
        self.start_btn = tk.Button(row, text="Switch and start the game", command=self.switch_and_start, state="disabled")
        if tab.can_start_game():
            self.start_btn.pack(side="left")
        share = tk.Frame(self)
        share.pack(fill="x", padx=12, pady=(6, 0))
        self.copy_btn = tk.Button(share, text="Copy as a code", command=self.copy_code, state="disabled")
        self.copy_btn.pack(side="left")
        tk.Button(share, text="Add a profile from a code...", command=self.import_code).pack(side="left", padx=6)
        new = tk.Frame(self)
        new.pack(fill="x", padx=12, pady=(10, 0))
        tk.Label(new, text="Save the mods as it is now, under the name:").pack(side="left")
        self.name = tk.StringVar()
        self.entry = tk.Entry(new, textvariable=self.name, width=18)
        self.entry.pack(side="left", padx=6)
        self.entry.bind("<Return>", lambda e: self.save())
        tk.Button(new, text="Save", command=self.save).pack(side="left")
        self.msg = tk.Label(self, text="", anchor="w", justify="left", wraplength=420)
        self.msg.pack(fill="x", padx=12, pady=(8, 0))
        tk.Button(self, text="Close", command=self.destroy).pack(side="right", padx=12, pady=10)
        self.names = []
        self.fill()
        if theme.LAST_PAL:
            theme.apply_theme_tree(self, theme.LAST_PAL)

    def say(self, text, bad=False):
        self.msg.configure(text=text, fg="#d9534f" if bad else (theme.LAST_PAL or {}).get("fg", "black"))

    def fill(self, select=None):
        self.names = mx.profile_names(self.mgr) if self.mgr is not None else []
        self.list.delete(0, "end")
        for n in self.names:
            i = mx.profile_info(self.mgr, n)
            self.list.insert("end", f"{n}   ({i['on']} of {i['count']} on)")
        if select in self.names:
            self.list.selection_set(self.names.index(select))
        self.pick()

    def current(self):
        sel = self.list.curselection()
        return self.names[sel[0]] if sel else None

    def pick(self):
        n = self.current()
        self.switch_btn.configure(state="normal" if n else "disabled")
        self.delete_btn.configure(state="normal" if n else "disabled")
        self.start_btn.configure(state="normal" if n else "disabled")
        self.copy_btn.configure(state="normal" if n else "disabled")
        if n:
            i = mx.profile_info(self.mgr, n)
            self.info.configure(text=f"{i['count']} mod{'s' if i['count'] != 1 else ''}, {i['on']} switched on.")
        else:
            self.info.configure(text="No profile picked." if self.names else "No profile saved yet.")

    def save(self):
        if self.mgr is None:
            return
        try:
            name = mx.save_profile(self.mgr, self.name.get())
        except me.ModError as e:
            self.say(str(e), True)
            return
        me.mm_log(f"profile saved: {name}")
        self.name.set("")
        self.fill(name)
        self.say(f"Saved the profile \"{name}\".")

    def switch(self):
        """Returns True when the profile was applied without a failure."""
        n = self.current()
        if not n or self.mgr is None or self.tab.refuse_busy():
            return False
        try:
            rep = mx.apply_profile(self.mgr, n)
        except me.ModError as e:
            self.say(str(e), True)
            return False
        text = mx.profile_report_text(n, rep)
        self.tab.refresh_installed()
        self.tab.say(text, bool(rep["failed"]))
        self.say(text, bool(rep["failed"]))
        return not rep["failed"]

    def switch_and_start(self):
        """Switch to the profile and start the game in one step (nothing is started when a mod could not be switched)."""
        n = self.current()
        if not n or self.mgr is None:
            return
        if self.tab.run_state != "idle":
            self.say(f"{self.tab.run_name} is already being started or running. Close the game first, then switch.", True)
            return
        if self.switch():
            me.mm_log(f"profile {n!r}: starting the game")
            self.tab.start_game()
            self.say(self.tab.status_text())

    def copy_code(self):
        n = self.current()
        if not n or self.mgr is None:
            return
        try:
            code = mx.profile_to_code(self.mgr, n)
        except me.ModError as e:
            self.say(str(e), True)
            return
        self.clipboard_clear()
        self.clipboard_append(code)
        self.say(f"The code of \"{n}\" is copied. Send it to someone: they press \"Add a profile from a code\" and paste it. "
                 "The code holds which mods are on, not the mods themselves.")

    def import_code(self):
        from tkinter import simpledialog
        if self.mgr is None:
            return
        code = simpledialog.askstring("Add a profile from a code", "Paste the profile code:", parent=self)
        if not code:
            return
        try:
            name = mx.profile_from_code(self.mgr, code)
        except me.ModError as e:
            self.say(str(e), True)
            return
        me.mm_log(f"profile added from a code: {name}")
        self.fill(name)
        self.say(f"Added the profile \"{name}\". Mods in it that you do not have are listed when you switch to it.")

    def delete(self):
        n = self.current()
        if not n or self.mgr is None:
            return
        if not messagebox.askyesno("Delete profile", f"Delete the profile \"{n}\"? The mods themselves stay as they are.", parent=self):
            return
        try:
            mx.delete_profile(self.mgr, n)
        except me.ModError as e:
            self.say(str(e), True)
            return
        self.fill()
        self.say(f"Deleted \"{n}\".")


class CleanupWindow(tk.Toplevel):
    """Files in the mod folder that no mod in the list owns, mods whose files are gone, and mods installed twice."""
    KINDS = {"orphan": "Stray file", "missing": "Files gone", "duplicate": "Twice"}

    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab
        self.mgr = tab.current_manager()
        self.title("Clean up")
        self.geometry("720x460")
        self.minsize(520, 320)
        self.transient(tab.winfo_toplevel())
        self.bind("<Escape>", lambda e: self.destroy())
        self.head = tk.Label(self, anchor="w", justify="left", wraplength=680)
        self.head.pack(fill="x", padx=12, pady=(10, 6))
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=12)
        self.tree = ttk.Treeview(box, columns=("kind", "name", "detail"), show="headings", selectmode="browse", height=10)
        for col, text, w in (("kind", "What", 90), ("name", "Name", 250), ("detail", "Details", 330)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor="w")
        ys = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.pick())
        row = tk.Frame(self)
        row.pack(fill="x", padx=12, pady=(8, 0))
        self.act_btn = tk.Button(row, text="Fix this", command=self.act, state="disabled")
        self.act_btn.pack(side="left")
        tk.Button(row, text="Look again", command=self.scan).pack(side="left", padx=6)
        self.msg = tk.Label(self, text="", anchor="w", justify="left", wraplength=680)
        self.msg.pack(fill="x", padx=12, pady=(8, 0))
        tk.Button(self, text="Close", command=self.destroy).pack(side="right", padx=12, pady=10)
        self.items = []
        if theme.LAST_PAL:
            theme.apply_theme_tree(self, theme.LAST_PAL)
        self.scan()

    def say(self, text):
        self.msg.configure(text=text)

    def scan(self):
        self.tree.delete(*self.tree.get_children())
        self.items = []
        if self.mgr is None:
            self.head.configure(text="Pick the game first.")
            return
        try:
            self.items = mx.findings(self.mgr)
        except (me.ModError, OSError) as e:
            self.head.configure(text=f"The folder could not be read: {e}")
            return
        for i, f in enumerate(self.items):
            self.tree.insert("", "end", iid=str(i), values=(self.KINDS.get(f["kind"], f["kind"]), f["title"], f["detail"]))
        self.head.configure(text=(f"{len(self.items)} thing{'s' if len(self.items) != 1 else ''} found." if self.items else
                                  "Nothing to clean up: every file in the mod folder belongs to a mod in the list, no mod has lost its files "
                                  "and none is installed twice.")
                            + ("" if not self.items else " Pick one to see what can be done."))
        self.pick()

    def current(self):
        sel = self.tree.selection()
        return self.items[int(sel[0])] if sel else None

    LABELS = {"orphan": "Move the file out of the mod folder", "missing": "Remove it from the list",
              "duplicate": "Remove this copy (a backup is kept)"}

    def pick(self):
        f = self.current()
        self.act_btn.configure(state="normal" if f else "disabled", text=self.LABELS.get(f["kind"], "Fix this") if f else "Fix this")

    def act(self):
        f = self.current()
        if not f or self.mgr is None or self.tab.refuse_busy():
            return
        try:
            if f["kind"] == "orphan":
                dest = mx.quarantine(self.mgr, f["path"])
                text = f"{f['title']} was moved to {dest.parent}. Nothing was deleted."
            elif f["kind"] == "missing":
                self.mgr.remove(f["id"], quiet=True)
                text = f"{f['title']} was taken off the list."
            else:
                if not messagebox.askyesno("Remove this copy", f"Remove {f['title']}? A backup is kept, so \"Go back\" can bring it back.", parent=self):
                    return
                mx.backup_mod(self.mgr, f["id"], "before removing", force=True)
                self.mgr.remove(f["id"], quiet=True)
                text = f"{f['title']} was removed."
        except (me.ModError, OSError, TypeError) as e:
            self.say(str(e))
            return
        me.mm_log(f"clean-up: {text}")
        self.tab.refresh_installed()
        self.scan()
        self.say(text)


class BackupsWindow(tk.Toplevel):
    """The earlier versions the Toolbox keeps when a mod is updated: what they take up, and freeing it."""

    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab
        self.mgr = tab.current_manager()
        self.title("Kept versions")
        self.geometry("640x500")
        self.minsize(500, 360)
        self.transient(tab.winfo_toplevel())
        self.bind("<Escape>", lambda e: self.destroy())
        self.head = tk.Label(self, anchor="w", justify="left", wraplength=600)
        self.head.pack(fill="x", padx=12, pady=(10, 6))
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=12)
        self.tree = ttk.Treeview(box, columns=("name", "n", "size"), show="headings", selectmode="browse", height=6)
        for col, text, w, a in (("name", "Mod", 380, "w"), ("n", "Versions", 70, "e"), ("size", "Size", 110, "e")):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor=a)
        ys = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.pick_mod())
        box2 = tk.Frame(self)
        box2.pack(fill="both", expand=True, padx=12, pady=(6, 0))
        self.ver = ttk.Treeview(box2, columns=("when", "version", "why", "size"), show="headings", selectmode="browse", height=4)
        for col, text, w, a in (("when", "Kept on", 140, "w"), ("version", "Version", 90, "w"), ("why", "Why", 220, "w"), ("size", "Size", 90, "e")):
            self.ver.heading(col, text=text)
            self.ver.column(col, width=w, anchor=a)
        ys2 = ttk.Scrollbar(box2, orient="vertical", command=self.ver.yview)
        self.ver.configure(yscrollcommand=ys2.set)
        ys2.pack(side="right", fill="y")
        self.ver.pack(side="left", fill="both", expand=True)
        self.ver.bind("<<TreeviewSelect>>", lambda e: self.pick_version())
        row = tk.Frame(self)
        row.pack(fill="x", padx=12, pady=(8, 0))
        self.put_btn = tk.Button(row, text="Put this version back", command=self.put_back, state="disabled")
        self.put_btn.pack(side="left")
        self.del_btn = tk.Button(row, text="Delete this version", command=self.delete_version, state="disabled")
        self.del_btn.pack(side="left", padx=6)
        self.del_mod_btn = tk.Button(row, text="Delete all of this mod's", command=self.delete_mod, state="disabled")
        self.del_mod_btn.pack(side="left")
        self.del_all_btn = tk.Button(row, text="Delete all kept versions", command=self.delete_all)
        self.del_all_btn.pack(side="right")
        self.msg = tk.Label(self, text="", anchor="w", justify="left", wraplength=600)
        self.msg.pack(fill="x", padx=12, pady=(8, 0))
        tk.Button(self, text="Close", command=self.destroy).pack(side="right", padx=12, pady=10)
        self.rows = []
        self.versions = []
        if theme.LAST_PAL:
            theme.apply_theme_tree(self, theme.LAST_PAL)
        self.scan()

    def say(self, text, bad=False):
        self.msg.configure(text=text, fg="#d9534f" if bad else (theme.LAST_PAL or {}).get("fg", "black"))

    @staticmethod
    def free_text(path):
        import shutil
        from pathlib import Path
        p = Path(path)
        while not p.exists() and p != p.parent:
            p = p.parent
        try:
            return me.human_size(shutil.disk_usage(p).free)
        except OSError:
            return ""

    def scan(self, select=None):
        self.tree.delete(*self.tree.get_children())
        self.rows = mx.backup_overview(self.mgr) if self.mgr is not None else []
        for i, r in enumerate(self.rows):
            self.tree.insert("", "end", iid=str(i), values=(r["name"] + ("" if r["installed"] else "  (removed)"), len(r["backups"]), me.human_size(r["size"])))
        total = sum(r["size"] for r in self.rows)
        free = self.free_text(mx.backup_base(self.mgr)) if self.mgr is not None else ""
        if not self.rows:
            self.head.configure(text="No earlier versions are kept for this game. When a mod is updated and \"Keep the old version\" is ticked, "
                                     "the old one is kept here so it can be put back.")
        else:
            self.head.configure(text=f"{sum(len(r['backups']) for r in self.rows)} kept version{'s' if sum(len(r['backups']) for r in self.rows) != 1 else ''} of "
                                     f"{len(self.rows)} mod{'s' if len(self.rows) != 1 else ''}, up to {me.human_size(total)} on the disk"
                                     + (f" ({free} free)." if free else ".") + " Big files that did not change are shared with the installed mod, so the real "
                                     "cost is often less.")
        for i, r in enumerate(self.rows):
            if select is not None and str(r["id"]) == str(select):
                self.tree.selection_set(str(i))
        self.pick_mod()
        self.del_all_btn.configure(state="normal" if self.rows else "disabled")

    def current_row(self):
        sel = self.tree.selection()
        return self.rows[int(sel[0])] if sel else None

    def current_version(self):
        sel = self.ver.selection()
        return self.versions[int(sel[0])] if sel else None

    def pick_mod(self):
        r = self.current_row()
        self.ver.delete(*self.ver.get_children())
        self.versions = r["backups"] if r else []
        for i, b in enumerate(self.versions):
            self.ver.insert("", "end", iid=str(i), values=(_when(b["when"]), b["version"] or "?", b["reason"] or "", me.human_size(b["size"])))
        self.del_mod_btn.configure(state="normal" if r else "disabled")
        self.pick_version()

    def pick_version(self):
        on = self.current_version() is not None
        self.put_btn.configure(state="normal" if on else "disabled")
        self.del_btn.configure(state="normal" if on else "disabled")

    def put_back(self):
        r, b = self.current_row(), self.current_version()
        if not r or not b or self.mgr is None or self.tab.refuse_busy():
            return
        try:
            entry = mx.restore_backup(self.mgr, r["id"], b)
        except (me.ModError, OSError) as e:
            self.say(str(e), True)
            return
        me.mm_log(f"kept version put back: {r['name']} {b['version']}")
        self.tab.refresh_installed()
        self.scan(r["id"])
        self.say(f"{entry.get('name', r['name'])} is back at version {b['version'] or 'the kept one'}. The version that was installed is kept too.")

    def delete_version(self):
        r, b = self.current_row(), self.current_version()
        if not r or not b or self.mgr is None or self.tab.refuse_busy():
            return
        mx.delete_backup(b)
        self.scan(r["id"])
        self.say(f"Deleted one kept version of {r['name']}, {me.human_size(b['size'])}.")

    def delete_mod(self):
        r = self.current_row()
        if not r or self.mgr is None or self.tab.refuse_busy():
            return
        if not messagebox.askyesno("Delete kept versions", f"Delete the {len(r['backups'])} kept version{'s' if len(r['backups']) != 1 else ''} of {r['name']}? "
                                   "The installed mod is not touched.", parent=self):
            return
        mx.forget_backups(self.mgr, r["id"])
        self.scan()
        self.say(f"Deleted the kept versions of {r['name']}, {me.human_size(r['size'])}.")

    def delete_all(self):
        if self.mgr is None or not self.rows or self.tab.refuse_busy():
            return
        total = sum(r["size"] for r in self.rows)
        if not messagebox.askyesno("Delete all kept versions", f"Delete every kept version of this game (up to {me.human_size(total)})? The installed mods "
                                   "are not touched, but nothing can be put back afterwards.", parent=self):
            return
        freed = mx.delete_all_backups(self.mgr)
        self.scan()
        self.say(f"Deleted all kept versions, {me.human_size(freed)}.")


def _when(ts):
    import time
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(int(ts)))
    except (OverflowError, OSError, ValueError):
        return "?"


class LoadOrderWindow(tk.Toplevel):
    """Deadlock reads its mods from pak01_dir.vpk ... pak99_dir.vpk, and where two mods change the same thing the lower number wins.
    This window puts the mods in the order the person wants, by renaming the files (every change is journalled, so it can be
    finished or undone if something cuts it short)."""

    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab
        self.mgr = tab.current_manager()
        self.title("Load order")
        self.geometry("520x480")
        self.minsize(420, 340)
        self.transient(tab.winfo_toplevel())
        self.bind("<Escape>", lambda e: self.destroy())
        tk.Label(self, anchor="w", justify="left", wraplength=480,
                 text="The mod at the top wins when two mods change the same thing (for example two skins for the same hero). "
                      "Move mods up or down, then press Apply. Mods that are switched off keep their place.").pack(fill="x", padx=12, pady=(10, 6))
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=12)
        self.tree = ttk.Treeview(box, columns=("pos", "name", "slot", "on"), show="headings", selectmode="browse", height=12)
        for col, text, w, a in (("pos", "#", 40, "e"), ("name", "Mod", 290, "w"), ("slot", "File now", 100, "w"), ("on", "On", 40, "center")):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor=a)
        ys = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.pick())
        row = tk.Frame(self)
        row.pack(fill="x", padx=12, pady=(8, 0))
        self.up_btn = tk.Button(row, text="Move up", command=lambda: self.move(-1), state="disabled")
        self.up_btn.pack(side="left")
        self.down_btn = tk.Button(row, text="Move down", command=lambda: self.move(1), state="disabled")
        self.down_btn.pack(side="left", padx=6)
        self.top_btn = tk.Button(row, text="To the top", command=self.to_top, state="disabled")
        self.top_btn.pack(side="left")
        row2 = tk.Frame(self)
        row2.pack(fill="x", padx=12, pady=(6, 0))
        self.apply_btn = tk.Button(row2, text="Apply", command=self.apply, state="disabled")
        self.apply_btn.pack(side="left")
        self.undo_btn = tk.Button(row2, text="Undo the last change", command=self.undo, state="disabled")
        self.undo_btn.pack(side="left", padx=6)
        self.msg = tk.Label(self, text="", anchor="w", justify="left", wraplength=480)
        self.msg.pack(fill="x", padx=12, pady=(8, 0))
        tk.Button(self, text="Close", command=self.destroy).pack(side="right", padx=12, pady=10)
        self.rows = []
        self.order = []
        if theme.LAST_PAL:
            theme.apply_theme_tree(self, theme.LAST_PAL)
        self.load()

    def say(self, text, bad=False):
        self.msg.configure(text=text, fg="#d9534f" if bad else (theme.LAST_PAL or {}).get("fg", "black"))

    def load(self, select=None):
        try:
            if self.mgr is not None:
                mx.recover_order(self.mgr)
            self.rows = {r["id"]: r for r in mx.load_order(self.mgr)} if self.mgr is not None else {}
        except (me.ModError, OSError) as e:
            self.rows = {}
            self.say(str(e), True)
        self.order = list(self.rows)
        self.show(select)
        if not self.rows and not self.msg.cget("text"):
            self.say("There are no mods to put in order yet.")

    def show(self, select=None):
        self.tree.delete(*self.tree.get_children())
        for i, mod_id in enumerate(self.order):
            r = self.rows[mod_id]
            self.tree.insert("", "end", iid=str(mod_id), values=(i + 1, r["name"], ", ".join(r["files"]), "yes" if r["enabled"] else "no"))
        if select in self.order:
            self.tree.selection_set(str(select))
            self.tree.see(str(select))
        self.pick()

    def current(self):
        sel = self.tree.selection()
        return sel[0] if sel else None

    def pick(self):
        cur = self.current()
        i = self.order.index(cur) if cur in self.order else -1
        self.up_btn.configure(state="normal" if i > 0 else "disabled")
        self.top_btn.configure(state="normal" if i > 0 else "disabled")
        self.down_btn.configure(state="normal" if 0 <= i < len(self.order) - 1 else "disabled")
        changed = self.order != sorted(self.rows, key=lambda k: (min(self.rows[k]["slots"]), self.rows[k]["name"].lower()))
        self.apply_btn.configure(state="normal" if changed else "disabled")
        self.undo_btn.configure(state="normal" if self.mgr is not None and mx.can_undo_order(self.mgr) else "disabled")

    def move(self, d):
        cur = self.current()
        if cur not in self.order:
            return
        i = self.order.index(cur)
        j = i + d
        if 0 <= j < len(self.order):
            self.order[i], self.order[j] = self.order[j], self.order[i]
            self.show(cur)

    def to_top(self):
        cur = self.current()
        if cur in self.order and self.order[0] != cur:
            self.order.remove(cur)
            self.order.insert(0, cur)
            self.show(cur)

    def blocked(self):
        if self.tab.run_state != "idle":
            self.say(f"{self.tab.run_name} is running or being started. Close the game first: its files cannot be renamed while it runs.", True)
            return True
        if self.mgr is not None and me.game_pids(self.mgr.root):                # the game started from Steam, not from here
            self.say("The game is running. Close it first: its files cannot be renamed while it runs.", True)
            return True
        return self.tab.refuse_busy()

    def apply(self):
        if self.mgr is None or self.blocked():
            return
        try:
            n = mx.apply_order(self.mgr, self.order)
        except (me.ModError, OSError) as e:
            self.say(str(e), True)
            self.load(self.current())
            return
        self.tab.refresh_installed()
        self.load(self.current())
        self.say(f"The order is changed ({n} file{'s' if n != 1 else ''} renamed). Undo brings the old order back." if n else "That is the order already.")

    def undo(self):
        if self.mgr is None or self.blocked():
            return
        try:
            n = mx.undo_order(self.mgr)
        except (me.ModError, OSError) as e:
            self.say(str(e), True)
            self.pick()
            return
        self.tab.refresh_installed()
        self.load(self.current())
        self.say(f"Went back to the earlier order ({n} file{'s' if n != 1 else ''} renamed).")
