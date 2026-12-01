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
        n = self.current()
        if not n or self.mgr is None or self.tab.refuse_busy():
            return
        try:
            rep = mx.apply_profile(self.mgr, n)
        except me.ModError as e:
            self.say(str(e), True)
            return
        text = mx.profile_report_text(n, rep)
        self.tab.refresh_installed()
        self.tab.say(text, bool(rep["failed"]))
        self.say(text, bool(rep["failed"]))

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
