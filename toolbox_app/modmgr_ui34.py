"""Mod manager 34: the windows for notes, conflicts and what went wrong, and the pieces the tabs share."""
import os
import subprocess
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

from toolbox_app import modmgr_engine as me
from toolbox_app import modmgr_v34 as mv
from toolbox_app import theme

PICTURE_TYPES = [("Pictures", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"), ("All files", "*.*")]


def themed(win):
    if theme.LAST_PAL:
        theme.apply_theme_tree(win, theme.LAST_PAL)


def open_path(path):
    """Open a file with the program Windows uses for it. False when that did not work."""
    try:
        if hasattr(os, "startfile"):
            os.startfile(str(path))                           # noqa: S606 - the person's own picture
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except OSError:
        return False


def show_text(parent, title, text, size="640x420"):
    win = tk.Toplevel(parent)
    win.title(title)
    win.geometry(size)
    box = tk.Frame(win)
    box.pack(fill="both", expand=True, padx=10, pady=(10, 4))
    t = tk.Text(box, wrap="word", relief="flat", padx=6, pady=4)
    sb = ttk.Scrollbar(box, command=t.yview)
    t.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    t.pack(side="left", fill="both", expand=True)
    t.insert("1.0", text)
    t.configure(state="disabled")
    tk.Button(win, text="Close", command=win.destroy).pack(side="right", padx=10, pady=(0, 10))
    themed(win)
    if theme.LAST_PAL:
        t.configure(bg=theme.LAST_PAL["surface"], fg=theme.LAST_PAL["fg"])
    win.bind("<Escape>", lambda e: win.destroy())
    return win, t


class NotesWindow(tk.Toplevel):
    """Your own notes about one mod: a note, tags, stars, your own pictures, and its changelog."""

    def __init__(self, tab, entry):
        super().__init__(tab)
        self.tab, self.entry = tab, dict(entry)
        mgr = tab.current_manager()
        self.key = mv.mod_key(mgr, entry["id"])
        self.notes = mv.Notes()
        data = self.notes.get(self.key)
        self.pictures = list(data["pictures"])
        self.rating = int(data["rating"])
        self.photo = None
        self.title(f"{entry['name']} - my notes")
        self.geometry("720x620")
        self.minsize(560, 480)
        row = tk.Frame(self)
        row.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
        tk.Button(row, text="Save", command=self.save).pack(side="right")
        tk.Button(row, text="Cancel", command=self.destroy).pack(side="right", padx=6)
        self.changelog_btn = tk.Button(row, text="Changelog...", command=self.show_changelog)
        self.changelog_btn.pack(side="left")
        tk.Label(self, text=entry["name"], font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x", padx=12, pady=(12, 0))
        tk.Label(self, text="These notes stay on this PC. They are not part of a modpack.", anchor="w", fg="#888888").pack(fill="x", padx=12)
        top = tk.Frame(self)
        top.pack(fill="x", padx=12, pady=(8, 0))
        tk.Label(top, text="Stars:").pack(side="left")
        self.star_btns = []
        for i in range(1, 6):
            b = tk.Button(top, text="★", width=2, command=lambda i=i: self.set_rating(i))
            b.pack(side="left", padx=(4 if i == 1 else 0, 0))
            self.star_btns.append(b)
        tk.Button(top, text="none", command=lambda: self.set_rating(0)).pack(side="left", padx=6)
        tk.Label(top, text="Tags (separate with commas):").pack(side="left", padx=(16, 4))
        self.tags_var = tk.StringVar(value=", ".join(data["tags"]))
        self.tags_entry = tk.Entry(top, textvariable=self.tags_var)
        self.tags_entry.pack(side="left", fill="x", expand=True)
        known = [t for t in self.notes.all_tags(self.key.rsplit("|", 1)[0]) if t not in data["tags"]]
        self.tag_label = tk.Label(self, text=("Tags you used before: " + ", ".join(known[:12])) if known else "", anchor="w", fg="#888888")
        self.tag_label.pack(fill="x", padx=12)
        tk.Label(self, text="Note:", anchor="w").pack(fill="x", padx=12, pady=(6, 0))
        self.note = tk.Text(self, wrap="word", height=7, relief="flat", padx=6, pady=4)
        self.note.pack(fill="x", padx=12)
        self.note.insert("1.0", data["note"])
        tk.Label(self, text="My pictures (screenshots of how it looks in the game):", anchor="w").pack(fill="x", padx=12, pady=(8, 0))
        mid = tk.Frame(self)
        mid.pack(fill="both", expand=True, padx=12)
        left = tk.Frame(mid)
        left.pack(side="left", fill="y")
        self.listbox = tk.Listbox(left, height=8, width=26, exportselection=False, activestyle="none")
        self.listbox.pack(side="top", fill="y", expand=True)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self.preview())
        self.listbox.bind("<Double-1>", lambda e: self.open_selected())
        bar = tk.Frame(left)
        bar.pack(side="bottom", fill="x", pady=(4, 0))
        tk.Button(bar, text="Add...", command=self.add).pack(side="left")
        tk.Button(bar, text="Remove", command=self.remove).pack(side="left", padx=4)
        tk.Button(bar, text="Open", command=self.open_selected).pack(side="left")
        self.view = tk.Label(mid, text="No picture picked", anchor="center")
        self.view.pack(side="left", fill="both", expand=True, padx=(10, 0))
        self.fill()
        self.paint_stars()
        themed(self)
        self.note.configure(bg=theme.LAST_PAL["surface"], fg=theme.LAST_PAL["fg"], insertbackground=theme.LAST_PAL["fg"]) if theme.LAST_PAL else None
        self.bind("<Escape>", lambda e: self.destroy())

    # ---- stars
    def set_rating(self, n):
        self.rating = n
        self.paint_stars()

    def paint_stars(self):
        for i, b in enumerate(self.star_btns, 1):
            b.configure(text="★" if i <= self.rating else "☆")

    # ---- pictures
    def fill(self):
        self.listbox.delete(0, "end")
        for p in self.pictures:
            self.listbox.insert("end", os.path.basename(p) + ("" if os.path.isfile(p) else "  (missing)"))

    def selected(self):
        sel = self.listbox.curselection()
        return self.pictures[sel[0]] if sel and sel[0] < len(self.pictures) else None

    def add(self):
        for p in filedialog.askopenfilenames(parent=self, title="Pick pictures", filetypes=PICTURE_TYPES):
            if p and p not in self.pictures and len(self.pictures) < 40:
                self.pictures.append(str(p))
        self.fill()

    def remove(self):
        p = self.selected()
        if p:
            self.pictures.remove(p)
            self.fill()
            self.view.configure(image="", text="No picture picked")

    def open_selected(self):
        p = self.selected()
        if p and not open_path(p):
            messagebox.showinfo("My notes", "That picture could not be opened.", parent=self)

    def preview(self):
        p = self.selected()
        self.photo = None
        if not p or not os.path.isfile(p):
            self.view.configure(image="", text="This picture is not there any more.")
            return
        try:
            from PIL import Image, ImageTk
            with Image.open(p) as im:
                im.load()
                im = im.convert("RGB")
                im.thumbnail((380, 260))
                self.photo = ImageTk.PhotoImage(im)
            self.view.configure(image=self.photo, text="")
        except Exception:                                               # noqa: BLE001 - a picture that can't be read is only not shown
            self.view.configure(image="", text="This picture can't be shown here (double-click to open it).")

    # ---- changelog
    def show_changelog(self):
        self.changelog_btn.configure(state="disabled", text="Looking...")
        entry = dict(self.entry)
        self.tab.tool.background(lambda: mv.changelog_for(entry), self.changelog_done)

    def changelog_done(self, text, error):
        try:
            self.changelog_btn.configure(state="normal", text="Changelog...")
        except tk.TclError:
            return
        if error is not None or not text:
            messagebox.showinfo("Changelog", "This mod has no changelog that could be found" + (f" ({error})." if error else "."), parent=self)
            return
        show_text(self, f"{self.entry['name']} - changelog", text)

    # ---- save
    def save(self):
        self.notes.set(self.key, note=self.note.get("1.0", "end").strip(), tags=self.tags_var.get(), rating=self.rating, pictures=self.pictures)
        try:
            self.tab.fill_installed()
        except tk.TclError:
            pass
        self.destroy()


class ConflictsWindow(tk.Toplevel):
    """Which mods change the same thing, and which one wins."""

    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab
        self.title("Mod conflicts")
        self.geometry("760x520")
        self.minsize(600, 420)
        self.found = []
        row = tk.Frame(self)
        row.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
        tk.Button(row, text="Close", command=self.destroy).pack(side="right")
        self.refresh_btn = tk.Button(row, text="Look again", command=self.look)
        self.refresh_btn.pack(side="right", padx=6)
        self.win_btn = tk.Button(row, text="Make the other one win", command=self.make_win, state="disabled")
        self.win_btn.pack(side="left")
        self.off_var = tk.BooleanVar(value=False)
        tk.Checkbutton(row, text="include mods that are switched off", variable=self.off_var, command=self.look).pack(side="left", padx=10)
        self.head = tk.Label(self, text="Looking...", anchor="w", justify="left", wraplength=720)
        self.head.pack(fill="x", padx=12, pady=(12, 4))
        self.tree = ttk.Treeview(self, columns=("win", "lose", "n"), show="headings", height=8, selectmode="browse")
        for col, text, w in (("win", "Wins", 240), ("lose", "Loses", 240), ("n", "Things", 70)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor="w")
        self.tree.pack(fill="x", padx=12)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.picked())
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=12, pady=(8, 0))
        self.text = tk.Text(box, wrap="word", relief="flat", height=8, state="disabled", padx=6, pady=4)
        sb = ttk.Scrollbar(box, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        themed(self)
        if theme.LAST_PAL:
            self.text.configure(bg=theme.LAST_PAL["surface"], fg=theme.LAST_PAL["fg"])
        self.bind("<Escape>", lambda e: self.destroy())
        self.look()

    def manager(self):
        return self.tab.current_manager()

    def look(self):
        mgr = self.manager()
        if mgr is None:
            self.head.configure(text="Pick the game first.")
            return
        include = bool(self.off_var.get())
        self.refresh_btn.configure(state="disabled")
        self.head.configure(text="Looking at what the mods change...")
        self.tab.tool.background(lambda: mv.find_conflicts(mgr, include), self.looked)

    def looked(self, result, error):
        try:
            self.refresh_btn.configure(state="normal")
            self.tree.delete(*self.tree.get_children())
        except tk.TclError:
            return
        if error is not None:
            self.head.configure(text=f"This could not be checked: {error}")
            return
        self.found = result or []
        mgr = self.manager()
        reorder = mgr is not None and mv.can_reorder(mgr)
        if not self.found:
            self.head.configure(text=mv.conflict_text([]))
        else:
            n = len(self.found)
            self.head.configure(text=f"{n} pair{'s' if n != 1 else ''} of mods change the same thing. "
                                     + ("The one that loads first wins; you can change that here." if reorder else "The one installed last wins."))
        for i, c in enumerate(self.found):
            self.tree.insert("", "end", iid=str(i), values=(c["a"].get("name"), c["b"].get("name"), len(c["paths"])))
        self.set_text("")
        self.win_btn.configure(state="disabled")
        if self.found:
            self.tree.selection_set("0")

    def set_text(self, text):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.configure(state="disabled")

    def current(self):
        sel = self.tree.selection()
        return self.found[int(sel[0])] if sel and int(sel[0]) < len(self.found) else None

    def picked(self):
        c = self.current()
        mgr = self.manager()
        if c is None:
            self.win_btn.configure(state="disabled")
            return
        self.set_text("They both change:\n\n" + "\n".join(c["paths"][:200]) + ("\n..." if len(c["paths"]) > 200 else ""))
        ok = mgr is not None and mv.can_reorder(mgr)
        self.win_btn.configure(state="normal" if ok else "disabled", text=f"Make {c['b'].get('name')} win" if ok else "Make the other one win")

    def make_win(self):
        c, mgr = self.current(), self.manager()
        if c is None or mgr is None or self.tab.busy:
            return
        win, lose = str(c["b"]["id"]), str(c["a"]["id"])
        self.win_btn.configure(state="disabled")
        self.tab.say("Changing the order...")

        def done(result, error):
            if error is not None:
                self.tab.say(f"The order could not be changed: {error}", True)
            else:
                self.tab.say(f"{c['b'].get('name')} now wins over {c['a'].get('name')}.")
                self.tab.refresh_installed()
            try:
                self.look()
            except tk.TclError:
                pass
        self.tab.tool.background(lambda: mv.make_winner(mgr, win, lose), done)


class DiagnosisWindow(tk.Toplevel):
    """What the game's log says about why it did not start, and the mods it points at."""

    def __init__(self, tab, findings, log_path, game):
        super().__init__(tab)
        self.tab, self.findings = tab, findings
        self.title(f"{game} did not start well")
        self.geometry("640x460")
        row = tk.Frame(self)
        row.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
        tk.Button(row, text="Close", command=self.destroy).pack(side="right")
        self.sus = [m for m in mv.suspects(findings) if not m.get("foreign")]
        self.off_btn = tk.Button(row, text=f"Switch off {len(self.sus)} suspect mod{'s' if len(self.sus) != 1 else ''}", command=self.switch_off,
                                 state="normal" if self.sus and any(m.get("enabled", True) for m in self.sus) else "disabled")
        self.off_btn.pack(side="left")
        if log_path:
            tk.Button(row, text="Open the log", command=lambda: open_path(log_path)).pack(side="left", padx=6)
        tk.Label(self, text="What the log says", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x", padx=12, pady=(12, 0))
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=12, pady=6)
        t = tk.Text(box, wrap="word", relief="flat", padx=6, pady=4)
        sb = ttk.Scrollbar(box, command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        t.insert("1.0", mv.diagnosis_text(findings))
        t.configure(state="disabled")
        themed(self)
        if theme.LAST_PAL:
            t.configure(bg=theme.LAST_PAL["surface"], fg=theme.LAST_PAL["fg"])
        self.bind("<Escape>", lambda e: self.destroy())

    def switch_off(self):
        mgr = self.tab.current_manager()
        if mgr is None or self.tab.busy:
            return
        ids = [str(m["id"]) for m in self.sus if m.get("enabled", True)]
        self.off_btn.configure(state="disabled")

        def work():
            for i in ids:
                mgr.set_enabled(i, False)
            return len(ids)

        def done(result, error):
            if error is not None:
                self.tab.say(f"Not everything could be switched off: {error}", True)
            else:
                self.tab.say(f"Switched off {result} mod{'s' if result != 1 else ''}. Try starting the game again.")
            self.tab.refresh_installed()
            try:
                self.destroy()
            except tk.TclError:
                pass
        self.tab.tool.background(work, done)


def diagnose_after_run(tab, started, game_name, always=False):
    """Called by the tab when the game stopped soon after it was started or never appeared. Reads the game's log in the background
    and opens the window with what it found (nothing is shown when the log says nothing and the game ran fine)."""
    mgr = tab.current_manager()
    if mgr is None:
        return
    mods = [m for m in mgr.installed() if not m.get("foreign")]

    def work():
        text, path = mv.read_log(mgr, since=started - 5)
        return mv.diagnose(text, mods), path, bool(text)

    def done(result, error):
        if error is not None or not result:
            return
        findings, path, had_log = result
        if not findings and not (always and had_log):
            return
        try:
            DiagnosisWindow(tab, findings, path, game_name)
        except tk.TclError:
            pass
    tab.tool.background(work, done)


def copy_text(widget, text):
    try:
        widget.clipboard_clear()
        widget.clipboard_append(text)
        return True
    except tk.TclError:
        return False
