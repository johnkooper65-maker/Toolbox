"""The small windows of the game features: the notes of one game, a quick note, and the game's screenshots."""
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from toolbox_app import dpi, gamesession as gs, theme


def _pal():
    return theme.LAST_PAL or theme.PALETTES["dark"]


def _theme(win):
    try:
        pal = _pal()
        theme.apply_theme_tree(win, pal)
        for w in _canvases(win):                                # plain canvases are not painted by apply_theme_tree
            w.configure(bg=pal["bg"], highlightthickness=0)
    except tk.TclError:
        pass


def _canvases(widget):
    found = [widget] if widget.winfo_class() == "Canvas" and not hasattr(widget, "recolor") else []
    for child in widget.winfo_children():
        found.extend(_canvases(child))
    return found


def _stamp(t):
    return time.strftime("%d %b %Y %H:%M", time.localtime(t or 0))


class NotesWindow(tk.Toplevel):
    """All the notes of one game: a list on the left, the text of the picked note on the right. Saved as you go."""

    def __init__(self, parent, game, notes=None, on_change=None):
        super().__init__(parent)
        self.game = game
        self.notes = notes or gs.Notes()
        self.on_change = on_change
        self.current = None                                     # id of the note shown on the right
        self.title(f"Notes - {game.get('title') or Path(game['path']).stem}")
        self.geometry(f"{dpi.px(720)}x{dpi.px(440)}")
        self.minsize(dpi.px(480), dpi.px(260))
        left = tk.Frame(self)
        left.pack(side="left", fill="y", padx=(10, 4), pady=10)
        self.listbox = tk.Listbox(left, width=26, activestyle="none", exportselection=False)
        self.listbox.pack(fill="y", expand=True)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._pick())
        tk.Button(left, text="New note", command=self.new_note).pack(fill="x", pady=(6, 0))
        tk.Button(left, text="Delete note", command=self.delete_note).pack(fill="x", pady=(4, 0))
        right = tk.Frame(self)
        right.pack(side="left", fill="both", expand=True, padx=(4, 10), pady=10)
        self.when = tk.Label(right, text="", anchor="w", fg="#888888")
        self.when.pack(fill="x")
        self.text = tk.Text(right, wrap="word", undo=True, font=("Segoe UI", 10))
        self.text.pack(fill="both", expand=True, pady=(4, 0))
        self.text.bind("<<Modified>>", self._modified)
        self.status = tk.Label(right, text="", anchor="w", fg="#888888")
        self.status.pack(fill="x", pady=(4, 0))
        self._saving = None
        self._fill()
        _theme(self)

    # ---- the list
    def _fill(self, select=None):
        self.rows = self.notes.list(self.game["path"])
        self.listbox.delete(0, "end")
        for n in self.rows:
            first = n["text"].strip().splitlines()[0] if n["text"].strip() else ""
            self.listbox.insert("end", f"{_stamp(n['t'])}  {first[:40]}")
        if not self.rows:
            self._show(None)
            self.status.config(text="No notes yet. Press New note.")
            return
        idx = 0
        if select:
            idx = next((i for i, n in enumerate(self.rows) if n["id"] == select), 0)
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(idx)
        self._show(self.rows[idx])

    def _show(self, note):
        self.flush()
        self.current = note["id"] if note else None
        self.text.edit_modified(False)
        self.text.delete("1.0", "end")
        if note:
            self.text.insert("1.0", note["text"])
            self.when.config(text=f"Written {_stamp(note['t'])}")
        else:
            self.when.config(text="")
        self.text.edit_modified(False)
        self.text.config(state="normal" if note else "disabled")

    def _pick(self):
        sel = self.listbox.curselection()
        if sel and sel[0] < len(self.rows):
            self._show(self.rows[sel[0]])

    # ---- editing
    def new_note(self):
        self.flush()
        n = self.notes.add(self.game["path"], "New note")
        if n is None:
            return None
        self._fill(select=n["id"])
        self.text.focus_set()
        self.text.tag_add("sel", "1.0", "end")
        self._changed()
        return n["id"]

    def delete_note(self):
        if self.current is None:
            return False
        if not messagebox.askyesno("Delete note", "Delete this note?", parent=self):
            return False
        self._saving = None
        self.notes.delete(self.game["path"], self.current)
        self.current = None
        self._fill()
        self._changed()
        return True

    def _modified(self, _e=None):
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        if self.current is None:
            return
        if self._saving is not None:
            self.after_cancel(self._saving)
        self._saving = self.after(600, self.flush)

    def flush(self):
        """Save the text being edited now."""
        if self._saving is not None:
            try:
                self.after_cancel(self._saving)
            except tk.TclError:
                pass
            self._saving = None
        if self.current is None:
            return
        text = self.text.get("1.0", "end").strip()
        old = next((n for n in self.notes.list(self.game["path"]) if n["id"] == self.current), None)
        if old is None or old["text"] == text:
            return
        self.notes.update(self.game["path"], self.current, text)
        self.status.config(text="Saved.")
        self._changed()
        sel = self.listbox.curselection()
        if sel:                                                 # keep the list line in step with the first line
            first = text.splitlines()[0] if text else ""
            self.listbox.delete(sel[0])
            self.listbox.insert(sel[0], f"{_stamp(old['t'])}  {first[:40]}")
            self.listbox.selection_set(sel[0])

    def _changed(self):
        if self.on_change:
            try:
                self.on_change()
            except Exception:                                   # noqa: BLE001
                pass

    def destroy(self):
        try:
            self.flush()
        except tk.TclError:
            pass
        super().destroy()


class QuickNote(tk.Toplevel):
    """The small box from the tray menu: type, press Save (or Ctrl+Enter)."""

    def __init__(self, parent, game, notes=None, on_saved=None):
        super().__init__(parent)
        self.game = game
        self.notes = notes or gs.Notes()
        self.on_saved = on_saved
        self.saved = False
        self.title(f"Quick note - {game.get('title') or Path(game['path']).stem}")
        self.geometry(f"{dpi.px(420)}x{dpi.px(240)}")
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(self, text="Write a note for this game:", anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        self.text = tk.Text(self, wrap="word", height=6, font=("Segoe UI", 10))
        self.text.pack(fill="both", expand=True, padx=12)
        row = tk.Frame(self)
        row.pack(fill="x", padx=12, pady=10)
        tk.Button(row, text="Save note", font=("Segoe UI", 10, "bold"), command=self.save).pack(side="right")
        tk.Button(row, text="Cancel", command=self.destroy).pack(side="right", padx=6)
        self.bind("<Control-Return>", lambda e: self.save())
        self.bind("<Escape>", lambda e: self.destroy())
        _theme(self)
        self.after(60, self.text.focus_force)

    def save(self):
        text = self.text.get("1.0", "end").strip()
        if not text:
            return False
        if self.notes.add(self.game["path"], text) is None:
            messagebox.showerror("Notes", "The note couldn't be saved.", parent=self)
            return False
        self.saved = True
        if self.on_saved:
            try:
                self.on_saved()
            except Exception:                                   # noqa: BLE001
                pass
        self.destroy()
        return True


class ShotsWindow(tk.Toplevel):
    """The screenshots taken of one game: thumbnails to click. Double-click opens one in your picture viewer."""
    THUMB = 160

    def __init__(self, parent, game, library=None, shots=None, on_change=None, opener=None):
        super().__init__(parent)
        self.game, self.library = game, library
        self.shots = shots or gs.Shots()
        self.on_change = on_change
        self.opener = opener or self._open_default
        self.title(f"Screenshots - {game.get('title') or Path(game['path']).stem}")
        self.geometry(f"{dpi.px(720)}x{dpi.px(480)}")
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=10, pady=(10, 0))
        self.open_btn = tk.Button(bar, text="Open", command=self.open_selected)
        self.open_btn.pack(side="left")
        self.cover_btn = tk.Button(bar, text="Use as the game's picture", command=self.use_as_cover)
        self.cover_btn.pack(side="left", padx=6)
        self.del_btn = tk.Button(bar, text="Delete", command=self.delete_selected)
        self.del_btn.pack(side="left")
        self.count = tk.Label(bar, text="", fg="#888888")
        self.count.pack(side="right")
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=10, pady=10)
        self.canvas = tk.Canvas(box, highlightthickness=0)
        sb = tk.Scrollbar(box, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas)
        self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.selected = None
        self._photos = []
        self.refresh()
        _theme(self)
        self.paint_selection()

    def refresh(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self._photos, self.cells = [], {}
        files = self.shots.list(self.game["path"])
        self.count.config(text=f"{len(files)} screenshot(s)")
        if self.selected not in files:
            self.selected = None
        try:
            from PIL import Image, ImageTk
        except ImportError:
            return
        for i, f in enumerate(files):
            try:
                with Image.open(f) as im:
                    im.thumbnail((self.THUMB, self.THUMB))
                    photo = ImageTk.PhotoImage(im.copy())
            except Exception:                                   # noqa: BLE001
                continue
            self._photos.append(photo)
            cell = tk.Label(self.inner, image=photo, text=f.stem.replace("_", " "), compound="top", padx=4, pady=4,
                            bd=3, relief="flat", font=("Segoe UI", 8))
            cell.grid(row=i // 4, column=i % 4, padx=4, pady=4)
            cell.bind("<Button-1>", lambda e, f=f: self.select(f))
            cell.bind("<Double-Button-1>", lambda e, f=f: (self.select(f), self.open_selected()))
            self.cells[f] = cell
        _theme(self.inner)
        self.paint_selection()
        self._buttons()

    def paint_selection(self):
        """The picked screenshot is framed in the person's accent colour (the other thumbnails keep the window's)."""
        pal = _pal()
        for p, cell in self.cells.items():
            try:
                if p == self.selected:
                    cell.config(bg=pal["accent"], fg=pal["accent_fg"], relief="flat", bd=3)
                else:
                    cell.config(bg=pal["bg"], fg=pal["fg"], relief="flat", bd=3)
            except tk.TclError:
                pass

    def select(self, f):
        self.selected = f
        self.paint_selection()
        self._buttons()

    def _buttons(self):
        state = "normal" if self.selected else "disabled"
        for b in (self.open_btn, self.del_btn):
            b.config(state=state)
        self.cover_btn.config(state="normal" if self.selected and self.library is not None else "disabled")

    @staticmethod
    def _open_default(path):
        import os
        import subprocess
        import sys
        if sys.platform.startswith("win"):
            os.startfile(str(path))                             # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])

    def open_selected(self):
        if self.selected:
            try:
                self.opener(self.selected)
            except Exception as e:                              # noqa: BLE001
                messagebox.showinfo("Screenshots", f"Couldn't open it: {e}", parent=self)

    def use_as_cover(self):
        if not (self.selected and self.library is not None):
            return False
        try:
            self.library.set_cover(self.game["path"], self.selected)
        except Exception as e:                                  # noqa: BLE001
            messagebox.showinfo("Screenshots", str(e), parent=self)
            return False
        if self.on_change:
            self.on_change()
        return True

    def delete_selected(self):
        if not self.selected:
            return False
        if not messagebox.askyesno("Delete screenshot", "Delete this screenshot?", parent=self):
            return False
        self.shots.delete(self.game["path"], self.selected)
        self.selected = None
        self.refresh()
        if self.on_change:
            self.on_change()
        return True
