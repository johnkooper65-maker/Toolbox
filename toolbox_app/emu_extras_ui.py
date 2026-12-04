"""EmuTool windows: the BIOS / key check and the save-state manager."""
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from toolbox_app import emu_extras as xe
from toolbox_app import theme
from toolbox_app.core import open_folder
from toolbox_app.theme import PALETTES

STATUS_TEXT = {"ok": "Found", "optional": "Not needed", "missing": "MISSING", "damaged": "Check the file"}


class BiosWindow(tk.Toplevel):
    """One line per console: is the BIOS / key file there? Shows where the emulator looks when it is not."""

    def __init__(self, tool):
        super().__init__(tool.winfo_toplevel())
        self.tool = tool
        self.title("BIOS and key files")
        self.geometry("720x460")
        self.transient(tool.winfo_toplevel())
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=14, pady=12)
        tk.Label(body, text="Some emulators can't start games without files from your own console. This only checks "
                            "that they are there - it never downloads them.", wraplength=680, justify="left",
                 anchor="w").pack(fill="x")
        cols = ("console", "status", "needed")
        self.tree = ttk.Treeview(body, columns=cols, show="headings", height=9, selectmode="browse")
        for c, label, w in (("console", "Emulator", 190), ("status", "Status", 110), ("needed", "What it needs", 380)):
            self.tree.heading(c, text=label)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="x", pady=(10, 6))
        self.tree.tag_configure("bad", foreground="#c0392b")
        self.tree.tag_configure("good", foreground="#2e8b57")
        self.tree.bind("<<TreeviewSelect>>", self.selected)
        self.detail = tk.Text(body, height=9, wrap="word", relief="flat", state="disabled", font=("Segoe UI", 10))
        self.detail.pack(fill="both", expand=True)
        row = tk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        self.folder_btn = tk.Button(row, text="Open the folder it looks in", command=self.open_where, state="disabled")
        self.folder_btn.pack(side="left")
        tk.Button(row, text="Check again", command=self.refresh).pack(side="left", padx=8)
        tk.Button(row, text="Close", command=self.destroy).pack(side="right")
        self.reports = []
        theme.apply_theme_tree(self, tool.pal or PALETTES["dark"])
        self.refresh()

    def refresh(self):
        lib = self.tool.library
        reps = {}
        for r in xe.check_emulators(lib):
            reps[(r.console, getattr(r, "emulator", ""))] = r
        for r in xe.check_library(lib):                       # (a game whose emulator isn't named for its console)
            if not any(k[0] == r.console for k in reps):
                r.emulator = r.name
                reps[(r.console, r.name)] = r
        order = {"missing": 0, "damaged": 1, "optional": 2, "ok": 3}
        self.reports = sorted(reps.values(), key=lambda r: (order[r.status], r.name))
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.reports):
            tag = "good" if r.status == "ok" else "bad" if r.status in ("missing", "damaged") else ""
            self.tree.insert("", "end", iid=str(i), values=(f"{r.name} ({getattr(r, 'emulator', r.name)})"
                                                            if getattr(r, "emulator", r.name) != r.name else r.name,
                                                            STATUS_TEXT[r.status], r.needed), tags=(tag,))
        if not self.reports:
            self.set_detail("None of the emulators you added need a BIOS or key file, or none are set up yet.")
        else:
            self.tree.selection_set("0")
            self.selected()

    def set_detail(self, text):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    def current(self):
        sel = self.tree.selection()
        return self.reports[int(sel[0])] if sel else None

    def selected(self, _event=None):
        r = self.current()
        if r is None:
            return
        lines = [f"{r.name}: {STATUS_TEXT[r.status]}", "", f"Needs: {r.needed}"]
        if r.found:
            lines += ["", "Found:"] + [f"  {p}" for p in r.found]
        lines += [f"  Problem: {p}" for p in r.problems]
        if r.status in ("missing", "damaged", "optional"):
            lines += ["", r.hint, "", "Looked in:"] + [f"  {p}" for p in r.searched]
        self.set_detail("\n".join(lines))
        self.folder_btn.configure(state="normal" if r.searched else "disabled")

    def open_where(self):
        r = self.current()
        if r is None:
            return
        for d in r.searched:
            try:
                if d.is_dir():
                    return open_folder(str(d))
            except OSError:
                pass
        for d in r.searched:
            try:
                if d.parent.is_dir():
                    return open_folder(str(d.parent))
            except OSError:
                pass


class StatesWindow(tk.Toplevel):
    """The save states of one game, plus the copies Toolbox keeps of them: back up, restore, delete."""
    confirm = staticmethod(lambda parent, title, text: messagebox.askyesno(title, text, parent=parent))

    def __init__(self, tool, game):
        super().__init__(tool.winfo_toplevel())
        self.tool, self.game = tool, game
        self.title(f"Save states - {game['title']}")
        self.geometry("700x480")
        self.transient(tool.winfo_toplevel())
        self.emulator = tool.library.emulators.get(game.get("emulator"))
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=14, pady=12)
        tk.Label(body, text="States the emulator saved for this game", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        self.states = ttk.Treeview(body, columns=("slot", "when", "size", "file"), show="headings", height=6, selectmode="browse")
        for c, label, w in (("slot", "Slot", 70), ("when", "Saved", 140), ("size", "Size", 80), ("file", "File", 360)):
            self.states.heading(c, text=label)
            self.states.column(c, width=w, anchor="w")
        self.states.pack(fill="x", pady=(4, 6))
        row = tk.Frame(body)
        row.pack(fill="x")
        self.back_btn = tk.Button(row, text="Back up this state", command=self.back_up)
        self.back_btn.pack(side="left")
        self.folder_btn = tk.Button(row, text="Show in folder", command=self.show_state)
        self.folder_btn.pack(side="left", padx=6)
        tk.Label(body, text="Backups kept by Toolbox", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", pady=(14, 0))
        self.backups = ttk.Treeview(body, columns=("orig", "when", "size"), show="headings", height=6, selectmode="browse")
        for c, label, w in (("orig", "Original file", 360), ("when", "Backed up", 160), ("size", "Size", 80)):
            self.backups.heading(c, text=label)
            self.backups.column(c, width=w, anchor="w")
        self.backups.pack(fill="x", pady=(4, 6))
        row2 = tk.Frame(body)
        row2.pack(fill="x")
        self.restore_btn = tk.Button(row2, text="Restore", command=self.restore)
        self.restore_btn.pack(side="left")
        self.delete_btn = tk.Button(row2, text="Delete backup", command=self.delete)
        self.delete_btn.pack(side="left", padx=6)
        tk.Button(row2, text="Close", command=self.destroy).pack(side="right")
        self.msg = tk.Label(body, text="", anchor="w", font=("Segoe UI", 9))
        self.msg.pack(fill="x", pady=(8, 0))
        self.found = []
        self.saved = []
        theme.apply_theme_tree(self, tool.pal or PALETTES["dark"])
        self.refresh()

    def say(self, text):
        self.msg.configure(text=text)

    def refresh(self):
        self.found = xe.find_states(self.game, self.emulator)
        self.states.delete(*self.states.get_children())
        for i, s in enumerate(self.found):
            slot, when, size = s.label()
            self.states.insert("", "end", iid=str(i), values=(slot, when, size, s.path.name))
        self.saved = xe.list_backups(self.game)
        self.backups.delete(*self.backups.get_children())
        for i, (_p, orig, mtime, size) in enumerate(self.saved):
            self.backups.insert("", "end", iid=str(i), values=(orig, time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime)),
                                                                 xe.ee.human_size(size)))
        if not self.found:
            self.say("No save states found for this game yet. Save one in the emulator (its folder is searched for the "
                     "usual places), then press Refresh by reopening this window.")

    def _state(self):
        sel = self.states.selection()
        return self.found[int(sel[0])] if sel else (self.found[0] if len(self.found) == 1 else None)

    def _backup(self):
        sel = self.backups.selection()
        return self.saved[int(sel[0])] if sel else None

    def back_up(self):
        s = self._state()
        if s is None:
            self.say("Pick a state first.")
            return None
        try:
            dest = xe.backup_state(self.game, s)
        except OSError as e:
            self.say(f"Could not back it up: {e}")
            return None
        self.refresh()
        self.say(f"Backed up {s.path.name}.")
        return dest

    def restore(self):
        b = self._backup()
        if b is None:
            self.say("Pick a backup first.")
            return False
        path, orig = b[0], b[1]
        if orig.endswith(".replaced"):                        # a safety copy of a state that was replaced earlier
            orig = orig[:-len(".replaced")]
        match = next((s for s in self.found if s.path.name == orig), None)
        target = match.path if match else (self.found[0].path.with_name(orig) if self.found else None)
        if target is None:
            self.say("There is no state folder to put it in yet - save a state in the emulator first.")
            return False
        replaces = " It replaces the one that is there now (a copy of that one is kept)." if target.exists() else ""
        if not type(self).confirm(self, "Restore", f"Put the backup back as {target.name}?{replaces}\nClose the emulator first."):
            return False
        try:
            xe.restore_backup(path, target)
        except Exception as e:                                # noqa: BLE001
            self.say(f"Could not restore it: {e}")
            return False
        self.refresh()
        self.say(f"Restored {target.name}.")
        return True

    def delete(self):
        b = self._backup()
        if b is None:
            self.say("Pick a backup first.")
            return False
        if not type(self).confirm(self, "Delete backup", f"Delete the backup of {b[1]}? This can't be undone."):
            return False
        ok = xe.delete_backup(b[0])
        self.refresh()
        self.say("Deleted." if ok else "Could not delete it.")
        return ok

    def show_state(self):
        s = self._state()
        if s is not None:
            open_folder(str(s.path.parent))
