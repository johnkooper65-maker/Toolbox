"""E-learning: flash cards with spaced repetition, quizzes, a card editor with paste / import / export, and your progress.
The rules (scheduling, quizzes, import) are in toolbox_app/elearning.py; this file is what you see and press."""
import json
import os
import random
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from toolbox_app import core, deck_media as dm, elearning as el
from toolbox_app.core import BaseTool, bind_delete, load_config, save_config
from toolbox_app.theme import PALETTES, apply_theme_tree
from toolbox_app.tools.elearning_more import IMPORT_TYPES, LearnExtras

SETTINGS_KEY = "elearning"
UI = "Segoe UI"
SAVE_DELAY_MS = 1500
LIST_LIMIT = 2000                                   # rows the card list shows at once (search to find the rest)
DIRECTIONS = {"Front → back": "front", "Back → front": "back", "Random": "both"}
KINDS = {"Multiple choice": "choice", "Type the answer": "type", "Mixed": "mixed"}


def folder():
    return str(core.DATA_DIR / "elearning")


class Dialog(tk.Toplevel):
    """A small themed window that sits over the tool."""

    def __init__(self, tool, title, size="520x360"):
        super().__init__(tool)
        self.tool = tool
        self.title(title)
        self.transient(tool.winfo_toplevel())
        self.geometry(size)
        self.bind("<Escape>", lambda e: self.destroy())

    def finish(self):
        try:
            apply_theme_tree(self, self.tool.pal)
        except tk.TclError:
            pass


class ElearningTool(LearnExtras, BaseTool):
    TITLE = "E-learning"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.pal = PALETTES["dark"]
        saved = load_config().get(SETTINGS_KEY)
        self.cfg = saved if isinstance(saved, dict) else {}
        self.folder = folder()
        self.decks = el.load_decks(self.folder)
        if not self.decks and not self.cfg.get("seeded"):                      # the first time: one small deck that explains the tool
            sample = el.sample_deck()
            sample.save(self.folder)
            self.decks = [sample]
        self.cfg["seeded"] = True
        self.deck = None
        self.save_job = None
        self.card = None                      # the card being studied
        self.revealed = False
        self.flip = False                     # this card is asked back-to-front
        self.cram = None                      # the cards still to go in cram mode
        self.undo_info = None
        self.session = {"done": 0, "right": 0}
        self.quiz = None
        self.edit_id = None
        b = self.body
        # ---- the deck bar
        bar = tk.Frame(b)
        bar.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(bar, text="Deck", font=(UI, 10, "bold")).pack(side="left")
        self.deck_var = tk.StringVar()
        self.deck_box = ttk.Combobox(bar, textvariable=self.deck_var, state="readonly", width=22)
        self.deck_box.pack(side="left", padx=8)
        self.deck_box.bind("<<ComboboxSelected>>", lambda e: self.pick_deck())
        for text, fn in (("New", self.new_deck), ("Rename", self.rename_deck), ("Delete", self.delete_deck),
                         ("Import…", self.import_file), ("Export…", self.export_file), ("Share…", self.open_share)):
            tk.Button(bar, text=text, command=fn).pack(side="left", padx=2)
        self.deck_info = tk.Label(bar, text="", fg="#666666", anchor="e")
        self.deck_info.pack(side="right")
        # ---- the tabs
        self.nb = ttk.Notebook(b)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        self.tabs = {}
        for key, label in (("study", "Study"), ("quiz", "Quiz"), ("cards", "Cards"), ("text", "From text"), ("typing", "Typing"), ("stats", "Progress")):
            f = tk.Frame(self.nb)
            self.tabs[key] = f
            self.nb.add(f, text=label)
        self.build_study(self.tabs["study"])
        self.build_quiz(self.tabs["quiz"])
        self.build_cards(self.tabs["cards"])
        self.build_text(self.tabs["text"])
        self.build_typing(self.tabs["typing"])
        self.build_stats(self.tabs["stats"])
        self.nb.bind("<<NotebookTabChanged>>", self.tab_changed)
        self.refresh_decks(self.cfg.get("deck"))
        self.tick_job = self.after(30_000, self._tick)

    # ------------------------------------------------------------ small helpers
    def make_dialog(self, title, size="520x360"):
        return Dialog(self, title, size)

    def apply_theme_extras(self, pal):
        self.pal = pal
        self.paint_card()
        if getattr(self, "type_entry", None) is not None:
            try:
                self.type_entry.config(fg=pal["fg"])
            except tk.TclError:
                pass
        self.draw_stats()
        self.paint_quiz_feedback()

    def theme_it(self, widget):
        try:
            apply_theme_tree(widget, self.pal)
        except tk.TclError:
            pass

    def remember(self, **kw):
        self.cfg.update(kw)
        try:
            save_config({SETTINGS_KEY: self.cfg})
        except Exception:                                                  # noqa: BLE001
            pass

    def touch(self):
        """The deck changed: write it soon (not after every key press: a big deck is a big file)."""
        if self.save_job is None and self.deck is not None:
            self.save_job = self.after(SAVE_DELAY_MS, self.flush)

    def flush(self):
        if self.save_job is not None:
            try:
                self.after_cancel(self.save_job)
            except tk.TclError:
                pass
            self.save_job = None
        for d in self.decks:
            if d.dirty:
                try:
                    d.save(self.folder)
                except OSError:
                    pass
                d.dirty = False

    def _tick(self):
        self.tick_job = None
        if not self.alive:
            return
        if self.nb.select() == str(self.tabs["study"]) and self.card is None:
            self.study_next()                                              # a learning card may have come due
        self.tick_job = self.after(30_000, self._tick)

    def tab_changed(self, _e=None):
        which = self.nb.select()
        if which == str(self.tabs["stats"]):
            self.draw_stats()
        elif which == str(self.tabs["study"]):
            if self.card is None:
                self.study_next()
            self.study_focus()
        elif which == str(self.tabs["cards"]):
            self.refresh_cards()
        elif which == str(self.tabs["text"]):
            self.sug_count()
        elif which == str(self.tabs["typing"]):
            if self.round is None:
                self.typing_idle()

    # ------------------------------------------------------------ decks
    def refresh_decks(self, select_id=None):
        self.decks.sort(key=lambda d: (d.name.casefold(), d.id))
        names = [d.name for d in self.decks]
        self.deck_box.configure(values=names)
        target = next((d for d in self.decks if d.id == select_id), None) or (self.decks[0] if self.decks else None)
        self.deck = target
        self.deck_var.set(target.name if target else "")
        self.after_deck_change()

    def pick_deck(self):
        self.flush()
        i = self.deck_box.current()
        if 0 <= i < len(self.decks):
            self.deck = self.decks[i]
            self.after_deck_change()

    def after_deck_change(self):
        self.card, self.cram, self.undo_info = None, None, None
        self.session = {"done": 0, "right": 0}
        self.quiz_reset()
        if getattr(self, "round", None) is not None:
            self.cancel_typing_job()
        if getattr(self, "type_entry", None) is not None:
            self.typing_idle()
            self.type_start_btn.config(text="Start a round")
        if getattr(self, "sug_tree", None) is not None:
            self.sug_count()
        if self.deck is not None:
            self.remember(deck=self.deck.id)
        self.refresh_cards()
        self.refresh_header()
        self.study_next()
        self.draw_stats()

    def refresh_header(self):
        d = self.deck
        if d is None:
            self.deck_info.config(text="No deck yet: press New")
            return
        c = d.counts()
        self.deck_info.config(text=f"{c['total']} cards   Due {c['due']}   New {min(c['new'], d.new_left_today())}")

    def new_deck(self):
        name = simpledialog.askstring("New deck", "Name of the new deck:", parent=self)
        if not name or not name.strip():
            return None
        deck = el.Deck(name.strip()[:80])
        deck.save(self.folder)
        self.decks.append(deck)
        self.flush()
        self.refresh_decks(deck.id)
        self.nb.select(self.tabs["cards"])
        return deck

    def rename_deck(self):
        if self.deck is None:
            return
        name = simpledialog.askstring("Rename deck", "New name:", initialvalue=self.deck.name, parent=self)
        if name and name.strip():
            self.deck.name = name.strip()[:80]
            self.deck.dirty = True
            self.flush()
            self.refresh_decks(self.deck.id)

    def delete_deck(self):
        d = self.deck
        if d is None:
            return
        if not messagebox.askyesno("Delete deck", f"Delete “{d.name}” with its {len(d.cards)} cards and all its progress?\nThis cannot be undone.", parent=self):
            return
        if self.save_job is not None:
            self.flush()
        el.delete_deck(self.folder, d)
        dm.delete_deck_media(self.folder, d.id)
        self.decks = [x for x in self.decks if x is not d]
        self.refresh_decks()

    def import_file(self):
        path = filedialog.askopenfilename(parent=self, title="Import cards or a deck", filetypes=IMPORT_TYPES)
        if not path:
            return None
        return self.import_path(path)

    def import_path(self, path):
        low = path.lower()
        if low.endswith(".apkg"):
            made = self.import_apkg(path)
            return made[0] if made else None
        if low.endswith(".toolboxdeck"):
            return self.import_toolbox_deck(path)
        try:
            with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
                text = f.read(50_000_000)
        except OSError as e:
            messagebox.showerror("Import", f"Could not read the file:\n{e}", parent=self)
            return None
        name = os.path.splitext(os.path.basename(path))[0][:80] or "Imported"
        deck = el.Deck(name)
        if path.lower().endswith(".json"):
            added, skipped = el.import_json(deck, text)
            try:                                                           # a deck's own name, if the file has one
                data = json.loads(text)
                if isinstance(data, dict) and isinstance(data.get("name"), str) and data["name"].strip():
                    deck.name = data["name"].strip()[:80]
            except ValueError:
                pass
        else:
            added, skipped = el.import_text(deck, text)
        if not added:
            messagebox.showinfo("Import", "No cards were found in that file. Each line needs a front and a back, split by a tab, comma, semicolon or similar.", parent=self)
            return None
        deck.save(self.folder)
        self.decks.append(deck)
        self.flush()
        self.refresh_decks(deck.id)
        messagebox.showinfo("Import", f"Added the deck “{deck.name}” with {added} cards." + (f"\n{skipped} lines were skipped." if skipped else ""), parent=self)
        return deck

    def export_file(self):
        if self.deck is None:
            return None
        path = filedialog.asksaveasfilename(parent=self, title="Export deck", initialfile=self.deck.name, defaultextension=".csv",
                                            filetypes=[("CSV (comma)", "*.csv"), ("Text (tab, opens in Anki)", "*.txt"), ("JSON", "*.json")])
        if not path:
            return None
        return self.export_path(path)

    def export_path(self, path):
        low = path.lower()
        text = el.export_json(self.deck) if low.endswith(".json") else el.export_csv(self.deck, "\t" if low.endswith((".txt", ".tsv")) else ",")
        try:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        except OSError as e:
            messagebox.showerror("Export", f"Could not write the file:\n{e}", parent=self)
            return False
        return True

    # ============================================================ STUDY
    def build_study(self, tab):
        top = tk.Frame(tab)
        top.pack(fill="x", padx=8, pady=(8, 2))
        self.mode_var = tk.StringVar(value=self.cfg.get("mode", "spaced") if self.cfg.get("mode") in ("spaced", "cram") else "spaced")
        tk.Radiobutton(top, text="Spaced repetition", variable=self.mode_var, value="spaced", command=self.mode_changed).pack(side="left")
        tk.Radiobutton(top, text="Cram (every card once, no scheduling)", variable=self.mode_var, value="cram", command=self.mode_changed).pack(side="left", padx=10)
        self.dir_var = tk.StringVar(value=next((k for k, v in DIRECTIONS.items() if v == self.cfg.get("dir")), "Front → back"))
        dbox = ttk.Combobox(top, textvariable=self.dir_var, values=list(DIRECTIONS), state="readonly", width=14)
        dbox.pack(side="right")
        dbox.bind("<<ComboboxSelected>>", lambda e: self.direction_changed())
        tk.Label(top, text="Ask").pack(side="right", padx=(0, 6))
        self.study_line = tk.Label(tab, text="", fg="#666666", anchor="w")
        self.study_line.pack(fill="x", padx=10)
        self.face = tk.Frame(tab, takefocus=1)
        self.face._card = True
        self.face.pack(fill="both", expand=True, padx=10, pady=8)
        self.face_inner = tk.Frame(self.face)
        self.face_inner.pack(expand=True, fill="x", padx=20, pady=24)
        self.q_label = tk.Label(self.face_inner, text="", font=(UI, 20, "bold"), justify="center", wraplength=560)
        self.q_label.pack(fill="x")
        self.hint_label = tk.Label(self.face_inner, text="", fg="#666666", font=(UI, 11, "italic"), wraplength=560)
        self.hint_label.pack(fill="x", pady=(6, 0))
        self.line = tk.Frame(self.face_inner, height=1)
        self.line._line = True
        self.a_label = tk.Label(self.face_inner, text="", font=(UI, 18), justify="center", wraplength=560)
        self.face.bind("<Configure>", self.resize_face)
        for w in (self.face, self.face_inner, self.q_label, self.a_label, self.hint_label):
            w.bind("<Button-1>", self.face_click)
        self.rate_row = tk.Frame(tab)
        self.rate_row.pack(fill="x", padx=10, pady=(0, 4))
        self.show_btn = tk.Button(self.rate_row, text="Show answer  (Space)", font=(UI, 11, "bold"), pady=6, command=self.reveal)
        self.rate_btns = []
        for r, name in enumerate(el.RATING_NAMES):
            btn = tk.Button(self.rate_row, text=f"{name}  ({r + 1})", font=(UI, 10, "bold"), pady=5, command=lambda r=r: self.rate(r))
            self.rate_btns.append(btn)
        self.extra_row = tk.Frame(tab)
        self.extra_row.pack(fill="x", padx=10, pady=(0, 8))
        self.hint_btn = tk.Button(self.extra_row, text="Hint (H)", command=self.show_hint)
        self.hint_btn.pack(side="left")
        self.undo_btn = tk.Button(self.extra_row, text="Undo last rating (Backspace)", command=self.undo_rating, state="disabled")
        self.undo_btn.pack(side="left", padx=6)
        self.edit_btn = tk.Button(self.extra_row, text="Edit this card (E)", command=self.edit_current)
        self.edit_btn.pack(side="left")
        self.done_row = tk.Frame(tab)
        self.cram_btn = tk.Button(self.done_row, text="Study everything anyway (cram)", command=self.start_cram)
        self.cram_btn.pack(side="left")
        self.more_btn = tk.Button(self.done_row, text="Study 10 more new cards", command=self.more_new)
        self.more_btn.pack(side="left", padx=6)
        for w in (self.face, self.show_btn, *self.rate_btns, self.hint_btn, self.undo_btn, self.edit_btn):
            self.bind_keys(w)
        self.build_study_media()

    def bind_keys(self, w):
        w.bind("<KeyPress>", self.study_key)

    def study_focus(self):
        try:
            self.face.focus_set()
        except tk.TclError:
            pass

    def resize_face(self, e=None):
        wrap = max(160, self.face.winfo_width() - 90)
        for lab in (self.q_label, self.a_label, self.hint_label):
            lab.configure(wraplength=wrap)

    def mode_changed(self):
        self.remember(mode=self.mode_var.get())
        self.card, self.cram = None, None
        self.study_next()
        self.study_focus()

    def direction_changed(self):
        self.remember(dir=DIRECTIONS.get(self.dir_var.get(), "front"))
        if self.card is not None:
            self.show_card(self.card)
        self.study_focus()

    def study_key(self, e):
        k = e.keysym
        if self.card is None:
            return None
        if k in ("space", "Return", "KP_Enter"):
            if not self.revealed:
                self.reveal()
            else:
                self.rate(el.GOOD)
            return "break"
        if k in ("1", "2", "3", "4") and self.revealed:
            self.rate(int(k) - 1)
            return "break"
        if k in ("h", "H"):
            self.show_hint()
            return "break"
        if k in ("e", "E"):
            self.edit_current()
            return "break"
        if k in ("r", "R"):
            self.replay_sound()
            return "break"
        if k == "BackSpace":
            self.undo_rating()
            return "break"
        return None

    def face_click(self, _e=None):
        self.study_focus()
        if self.card is not None and not self.revealed:
            self.reveal()

    def study_next(self):
        """Pick the next card (or say that there is none)."""
        d = self.deck
        self.card, self.revealed = None, False
        if d is None:
            self.show_message("Make a deck first", "Press New above to start a deck, then add cards on the Cards tab.")
            return
        if not d.cards:
            self.show_message("This deck is empty", "Add cards on the Cards tab (one at a time, or paste a whole list).")
            return
        if self.mode_var.get() == "cram":
            if self.cram is None:
                self.cram = list(d.cards)
                random.shuffle(self.cram)
            card = self.cram.pop(0) if self.cram else None
            if card is None:
                self.cram = None
                self.show_message("That was every card!", f"You went through the whole deck ({self.session['done']} answers this session).", cram_button=False)
                return
        else:
            card = d.next_card()
            if card is None:
                wait = d.wait_seconds()
                c = d.counts()
                if wait is not None and wait <= 20 * 60:
                    self.show_message("Nothing to do right now", f"A card you are still learning comes back in about {max(1, wait // 60)} minute(s).")
                else:
                    self.show_message("All done for today!", f"{self.session['done']} cards this session. {c['young'] + c['mature']} cards are learned, {c['new']} not seen yet.")
                return
        self.card = card
        self.show_card(card)

    def show_message(self, title, text, cram_button=True):
        self.card = None
        self.q_label.config(text=title)
        self.hint_label.config(text=text)
        self.a_label.config(text="")
        self.line.pack_forget()
        self.a_label.pack_forget()
        self.show_btn.pack_forget()
        for b in self.rate_btns:
            b.pack_forget()
        self.extra_row.pack_forget()
        self.done_row.pack(fill="x", padx=10, pady=(0, 8))
        self.hide_picture()
        if not self.q_label.winfo_manager():
            self.q_label.pack(fill="x", before=self.hint_label)
        self.cram_btn.pack_forget()
        self.more_btn.pack_forget()
        if cram_button and self.deck is not None and self.deck.cards:
            self.cram_btn.pack(side="left")
            if self.mode_var.get() == "spaced" and self.deck.counts()["new"] > 0:
                self.more_btn.pack(side="left", padx=6)
        self.study_line.config(text=self.study_summary())
        self.refresh_header()
        self.paint_card()
        self.theme_it(self.done_row)

    def study_summary(self):
        d = self.deck
        if d is None:
            return ""
        c = d.counts()
        left = min(c["new"], d.new_left_today())
        s = self.session
        return f"Due {c['due']}   New {left}   Learning {c['learning']}      This session: {s['done']} answered" + (f", {round(100 * s['right'] / s['done'])}% right" if s["done"] else "")

    def show_card(self, card):
        d = self.dir_var.get()
        mode = DIRECTIONS.get(d, "front")
        self.flip = mode == "back" or (mode == "both" and random.random() < 0.5)
        self.revealed = False
        self.done_row.pack_forget()
        self.extra_row.pack(fill="x", padx=10, pady=(0, 8))
        self.q_label.config(text=card["b"] if self.flip else card["f"])
        self.hint_label.config(text="")
        self.a_label.config(text="")
        self.line.pack_forget()
        self.a_label.pack_forget()
        for b in self.rate_btns:
            b.pack_forget()
        self.show_btn.pack(fill="x")
        self.hint_btn.config(state="normal" if card.get("hint") and not self.flip else "disabled")
        self.undo_btn.config(state="normal" if self.undo_info else "disabled")
        self.study_line.config(text=self.study_summary())
        self.paint_card()
        self.resize_face()
        self.study_media_show(card)
        self.study_focus()

    def reveal(self):
        c = self.card
        if c is None or self.revealed:
            return
        self.revealed = True
        self.a_label.config(text=c["f"] if self.flip else c["b"])
        self.line.pack(fill="x", pady=14)
        self.a_label.pack(fill="x")
        self.show_btn.pack_forget()
        now = time.time()
        for r, btn in enumerate(self.rate_btns):
            if self.mode_var.get() == "spaced":
                btn.config(text=f"{el.RATING_NAMES[r]}  ({r + 1})\n{el.preview(c, r, now)[1]}")
            else:
                btn.config(text=f"{el.RATING_NAMES[r]}  ({r + 1})")
            btn.pack(side="left", fill="x", expand=True, padx=3)
        self.theme_it(self.rate_row)
        self.paint_card()
        self.study_media_reveal(c)
        self.study_focus()

    def show_hint(self):
        c = self.card
        if c is not None and c.get("hint") and not self.flip:
            self.hint_label.config(text=c["hint"])

    def rate(self, rating):
        c, d = self.card, self.deck
        if c is None or not self.revealed:
            return
        before_session = dict(self.session)
        self.session["done"] += 1
        if rating >= el.GOOD:
            self.session["right"] += 1
        if self.mode_var.get() == "spaced":
            import copy
            self.undo_info = {"card": c, "before": copy.deepcopy(c), "log": copy.deepcopy(d.day_log()), "session": before_session}
            d.rate(c, rating)
            d.dirty = True
            self.touch()
        else:
            self.undo_info = None
            if rating == el.AGAIN and self.cram is not None:
                self.cram.append(c)                                    # asked again before the end
        self.study_next()

    def undo_rating(self):
        u = self.undo_info
        if not u or self.deck is None:
            return
        u["card"].clear()
        u["card"].update(u["before"])
        log = self.deck.day_log()
        log.clear()
        log.update(u["log"])
        self.session = dict(u["session"])
        self.undo_info = None
        self.deck.dirty = True
        self.touch()
        self.card = u["card"]
        self.show_card(self.card)

    def start_cram(self):
        self.mode_var.set("cram")
        self.mode_changed()

    def more_new(self):
        d = self.deck
        if d is not None:
            d.day_log()["new"] = max(0, d.day_log().get("new", 0) - 10)
            d.dirty = True
            self.touch()
        self.study_next()

    def edit_current(self):
        if self.card is not None:
            self.open_editor(self.card)

    def paint_card(self):
        pal = self.pal
        try:
            self.face.configure(bg=pal["surface"], highlightbackground=pal["border"], highlightcolor=pal["accent"])
            for w in (self.face_inner,):
                w.configure(bg=pal["surface"])
            for lab in (self.q_label, self.a_label, self.hint_label):
                lab.configure(bg=pal["surface"], fg=pal["fg"] if lab is not self.hint_label else pal["muted"])
            self.a_label.configure(fg=pal["accent"])
            self.line.configure(bg=pal["border"])
        except tk.TclError:
            pass

    # ============================================================ QUIZ
    def build_quiz(self, tab):
        self.quiz_setup = tk.Frame(tab)
        self.quiz_setup.pack(fill="both", expand=True)
        s = self.quiz_setup
        tk.Label(s, text="Test yourself", font=(UI, 12, "bold"), anchor="w").pack(fill="x", padx=12, pady=(12, 4))
        grid = tk.Frame(s)
        grid.pack(fill="x", padx=12)
        self.kind_var = tk.StringVar(value=next((k for k, v in KINDS.items() if v == self.cfg.get("quiz_kind")), "Mixed"))
        self.qdir_var = tk.StringVar(value=next((k for k, v in DIRECTIONS.items() if v == self.cfg.get("quiz_dir")), "Front → back"))
        self.count_var = tk.StringVar(value=str(self.cfg.get("quiz_count", 10)))
        for r, (label, var, values) in enumerate((("Questions", self.kind_var, list(KINDS)), ("Ask", self.qdir_var, list(DIRECTIONS)))):
            tk.Label(grid, text=label, width=12, anchor="w").grid(row=r, column=0, pady=3, sticky="w")
            ttk.Combobox(grid, textvariable=var, values=values, state="readonly", width=20).grid(row=r, column=1, sticky="w")
        tk.Label(grid, text="How many", width=12, anchor="w").grid(row=2, column=0, pady=3, sticky="w")
        tk.Spinbox(grid, from_=1, to=500, textvariable=self.count_var, width=6).grid(row=2, column=1, sticky="w")
        self.quiz_start_btn = tk.Button(s, text="Start the quiz", font=(UI, 11, "bold"), padx=16, pady=4, command=self.start_quiz)
        self.quiz_start_btn.pack(anchor="w", padx=12, pady=(12, 4))
        self.quiz_note = tk.Label(s, text="", fg="#666666", anchor="w", justify="left", wraplength=620)
        self.quiz_note.pack(fill="x", padx=12)
        tk.Label(s, anchor="w", justify="left", wraplength=620, fg="#666666",
                 text="Quizzes are practice: they do not change when the flash cards come back. In multiple choice the wrong answers come from the "
                      "other cards in the deck. When you type, capital letters, accents and punctuation do not matter, and “a / b” "
                      "in the back of a card means either is fine.").pack(fill="x", padx=12, pady=(10, 0))
        # the running quiz
        self.quiz_run = tk.Frame(tab)
        self.quiz_prog = tk.Label(self.quiz_run, text="", anchor="w", fg="#666666")
        self.quiz_prog.pack(fill="x", padx=12, pady=(10, 0))
        self.quiz_q = tk.Label(self.quiz_run, text="", font=(UI, 18, "bold"), wraplength=600, justify="left", anchor="w")
        self.quiz_q.pack(fill="x", padx=12, pady=(8, 8))
        self.quiz_area = tk.Frame(self.quiz_run)
        self.quiz_area.pack(fill="x", padx=12)
        self.quiz_feedback = tk.Label(self.quiz_run, text="", font=(UI, 11, "bold"), anchor="w", wraplength=600, justify="left")
        self.quiz_feedback.pack(fill="x", padx=12, pady=(8, 0))
        row = tk.Frame(self.quiz_run)
        row.pack(fill="x", padx=12, pady=8)
        self.quiz_next = tk.Button(row, text="Next  (Enter)", command=self.quiz_advance)
        self.quiz_next.pack(side="left")
        tk.Button(row, text="Stop the quiz", command=self.quiz_reset).pack(side="right")
        # the result
        self.quiz_done = tk.Frame(tab)
        self.quiz_score = tk.Label(self.quiz_done, text="", font=(UI, 16, "bold"), anchor="w")
        self.quiz_score.pack(fill="x", padx=12, pady=(14, 4))
        self.missed_list = tk.Listbox(self.quiz_done, height=8, activestyle="none")
        self.missed_list.pack(fill="both", expand=True, padx=12, pady=4)
        row = tk.Frame(self.quiz_done)
        row.pack(fill="x", padx=12, pady=8)
        self.retry_btn = tk.Button(row, text="Practise the ones I missed", command=self.quiz_retry)
        self.retry_btn.pack(side="left")
        tk.Button(row, text="New quiz", command=self.quiz_reset).pack(side="left", padx=6)
        self.quiz_entry_var = tk.StringVar()
        self.quiz_buttons = []
        self.quiz_entry = None

    def quiz_reset(self):
        self.quiz = None
        for f in (self.quiz_run, self.quiz_done):
            f.pack_forget()
        self.quiz_setup.pack(fill="both", expand=True)
        d = self.deck
        self.quiz_note.config(text="" if d and d.cards else "Add some cards first (Cards tab).")
        self.quiz_start_btn.config(state="normal" if d and d.cards else "disabled")

    def start_quiz(self, cards=None):
        d = self.deck
        cards = cards if cards is not None else (d.cards if d else [])
        everything = d is not None and cards is d.cards
        cards = [c for c in cards if c["f"]]                       # a card that is only a picture can't be a written question
        if not cards:
            return False
        try:
            n = max(1, min(500, int(self.count_var.get())))
        except ValueError:
            n = 10
        kind, direction = KINDS.get(self.kind_var.get(), "mixed"), DIRECTIONS.get(self.qdir_var.get(), "front")
        self.remember(quiz_kind=kind, quiz_dir=direction, quiz_count=n)
        qs = el.make_quiz(cards, n if everything else len(cards), kind, direction, pool=[c for c in d.cards if c["f"]] if d else cards)
        if not qs:
            return False
        self.quiz = {"qs": qs, "i": 0, "right": 0, "missed": [], "answered": False, "last": ""}
        self.quiz_setup.pack_forget()
        self.quiz_done.pack_forget()
        self.quiz_run.pack(fill="both", expand=True)
        self.quiz_show()
        return True

    def quiz_show(self):
        qz = self.quiz
        q = qz["qs"][qz["i"]]
        qz["answered"] = False
        self.quiz_prog.config(text=f"Question {qz['i'] + 1} of {len(qz['qs'])}      Right so far: {qz['right']}")
        self.quiz_q.config(text=q["q"])
        self.quiz_feedback.config(text="", fg=self.pal["fg"])
        qz["last"] = ""
        self.quiz_next.config(text="Check  (Enter)" if q["kind"] == "type" else "Next  (Enter)", state="disabled" if q["kind"] == "choice" else "normal")
        for w in self.quiz_area.winfo_children():
            w.destroy()
        self.quiz_buttons = []
        self.quiz_entry = None
        if q["kind"] == "choice":
            for i, opt in enumerate(q["options"]):
                btn = tk.Button(self.quiz_area, text=f"{i + 1}.  {opt}", anchor="w", justify="left", padx=10, pady=5, wraplength=560,
                                command=lambda i=i: self.quiz_pick(i))
                btn.pack(fill="x", pady=2)
                self.quiz_buttons.append(btn)
            self.theme_it(self.quiz_area)
            focus = self.quiz_area
        else:
            self.quiz_entry_var.set("")
            self.quiz_entry = tk.Entry(self.quiz_area, textvariable=self.quiz_entry_var, font=(UI, 13))
            self.quiz_entry.pack(fill="x", ipady=4)
            self.theme_it(self.quiz_area)
            focus = self.quiz_entry
            if q.get("hint"):
                tk.Label(self.quiz_area, text="Hint: " + q["hint"], fg="#666666", anchor="w").pack(fill="x", pady=(4, 0))
                self.theme_it(self.quiz_area)
        for w in (self.quiz_run, self.quiz_area, *self.quiz_buttons, *([self.quiz_entry] if self.quiz_entry else []), self.quiz_next):
            w.bind("<KeyPress>", self.quiz_key)
        try:
            focus.focus_set()
        except tk.TclError:
            pass

    def quiz_key(self, e):
        qz = self.quiz
        if not qz:
            return None
        q = qz["qs"][qz["i"]]
        if e.keysym in ("Return", "KP_Enter"):
            self.quiz_advance()
            return "break"
        if q["kind"] == "choice" and not qz["answered"] and e.keysym in ("1", "2", "3", "4"):
            i = int(e.keysym) - 1
            if i < len(q["options"]):
                self.quiz_pick(i)
            return "break"
        return None

    def quiz_pick(self, i):
        qz = self.quiz
        q = qz["qs"][qz["i"]]
        if qz["answered"] or i >= len(q["options"]):
            return
        ok = q["options"][i] == q["a"]
        self.quiz_grade(q, "right" if ok else "wrong", q["options"][i])
        for j, btn in enumerate(self.quiz_buttons):
            btn.config(state="disabled")
            if q["options"][j] == q["a"]:
                btn.config(bg="#2e7d32", fg="#ffffff", disabledforeground="#ffffff")
            elif j == i:
                btn.config(bg="#b3261e", fg="#ffffff", disabledforeground="#ffffff")

    def quiz_grade(self, q, verdict, given=""):
        qz = self.quiz
        qz["answered"] = True
        qz["last"] = verdict
        if verdict in ("right", "close"):
            qz["right"] += 1
        else:
            qz["missed"].append(q)
        text = {"right": "Right!", "close": f"Almost, count it as right. It is: {q['a']}", "wrong": f"Not quite. It is: {q['a']}"}[verdict]
        self.quiz_feedback.config(text=text)
        self.paint_quiz_feedback()
        self.quiz_next.config(text="Next  (Enter)" if qz["i"] + 1 < len(qz["qs"]) else "Finish  (Enter)", state="normal")
        self.quiz_prog.config(text=f"Question {qz['i'] + 1} of {len(qz['qs'])}      Right so far: {qz['right']}")
        try:
            self.quiz_next.focus_set()
        except tk.TclError:
            pass

    def paint_quiz_feedback(self):
        qz = getattr(self, "quiz", None)
        try:
            colour = {"right": "#43a047", "close": "#f9a825", "wrong": "#e53935"}.get(qz["last"], self.pal["fg"]) if qz else self.pal["fg"]
            self.quiz_feedback.config(fg=colour)
        except tk.TclError:
            pass

    def quiz_advance(self):
        qz = self.quiz
        if not qz:
            return
        q = qz["qs"][qz["i"]]
        if not qz["answered"]:
            if q["kind"] == "type":
                given = self.quiz_entry_var.get()
                if not given.strip():
                    return
                self.quiz_grade(q, el.check_answer(given, q["a"]), given)
                if self.quiz_entry is not None:
                    self.quiz_entry.config(state="disabled")
            return
        if qz["i"] + 1 < len(qz["qs"]):
            qz["i"] += 1
            self.quiz_show()
        else:
            self.quiz_finish()

    def quiz_finish(self):
        qz = self.quiz
        total = len(qz["qs"])
        self.quiz_run.pack_forget()
        self.quiz_done.pack(fill="both", expand=True)
        pct = round(100 * qz["right"] / total) if total else 0
        self.quiz_score.config(text=f"{qz['right']} of {total} right  ({pct}%)")
        self.missed_list.delete(0, "end")
        for q in qz["missed"]:
            self.missed_list.insert("end", f"{q['q']}   →   {q['a']}")
        self.retry_btn.config(state="normal" if qz["missed"] else "disabled")
        self.theme_it(self.quiz_done)

    def quiz_retry(self):
        qz = self.quiz
        if not qz or not self.deck:
            return
        ids = {q["id"] for q in qz["missed"]}
        cards = [c for c in self.deck.cards if c["id"] in ids]
        if cards:
            self.start_quiz(cards)

    # ============================================================ CARDS
    def build_cards(self, tab):
        form = tk.Frame(tab)
        form._card = True
        form.pack(fill="x", padx=8, pady=(8, 4))
        inner = tk.Frame(form)
        inner.pack(fill="x", padx=10, pady=8)
        inner.columnconfigure(1, weight=1)
        self.f_var, self.b_var, self.h_var = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.entries = []
        for r, (label, var) in enumerate((("Front", self.f_var), ("Back", self.b_var), ("Hint", self.h_var))):
            tk.Label(inner, text=label, width=6, anchor="w").grid(row=r, column=0, pady=2, sticky="w")
            e = tk.Entry(inner, textvariable=var)
            e.grid(row=r, column=1, sticky="ew", ipady=2, padx=(4, 0))
            e.bind("<Return>", lambda ev, r=r: self.form_enter(r))
            self.entries.append(e)
        self.f_entry = self.entries[0]
        self.new_media = {}
        self.media_row(inner, self.new_media).grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        brow = tk.Frame(inner)
        brow.grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.add_btn = tk.Button(brow, text="Add card", font=(UI, 10, "bold"), command=self.add_card)
        self.add_btn.pack(side="left")
        tk.Button(brow, text="Paste many…", command=self.open_paste).pack(side="left", padx=6)
        self.form_msg = tk.Label(brow, text="", fg="#666666", anchor="w")
        self.form_msg.pack(side="left", padx=8)
        bar = tk.Frame(tab)
        bar.pack(fill="x", padx=8, pady=(6, 2))
        tk.Label(bar, text="Search").pack(side="left")
        self.search_var = tk.StringVar()
        se = tk.Entry(bar, textvariable=self.search_var, width=28)
        se.pack(side="left", padx=6, ipady=2)
        self.search_var.trace_add("write", lambda *a: self.search_soon())
        self.search_job = None
        self.count_label = tk.Label(bar, text="", fg="#666666")
        self.count_label.pack(side="left", padx=8)
        frame = tk.Frame(tab)
        frame.pack(fill="both", expand=True, padx=8)
        self.tree = ttk.Treeview(frame, columns=("front", "back", "status"), show="headings", selectmode="extended", height=9)
        for col, (label, width) in {"front": ("Front", 260), "back": ("Back", 260), "status": ("Next", 90)}.items():
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, anchor="w")
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.edit_selected())
        bind_delete(self.tree, self.delete_selected)
        row = tk.Frame(tab)
        row.pack(fill="x", padx=8, pady=(6, 8))
        tk.Button(row, text="Edit", command=self.edit_selected).pack(side="left")
        tk.Button(row, text="Delete", command=self.delete_selected).pack(side="left", padx=6)
        tk.Button(row, text="Reset progress", command=self.reset_progress).pack(side="right")
        self.npd_var = tk.StringVar(value=str(el.DEFAULT_NEW_PER_DAY))
        tk.Spinbox(row, from_=0, to=1000, width=5, textvariable=self.npd_var, command=self.npd_changed).pack(side="right", padx=(0, 6))
        tk.Label(row, text="New cards per day").pack(side="right")
        self.npd_var.trace_add("write", lambda *a: self.npd_changed())

    def form_enter(self, row):
        if row < 2:
            self.entries[row + 1].focus_set()
        else:
            self.add_card()

    def add_card(self):
        d = self.deck
        if d is None:
            self.form_msg.config(text="Make a deck first.")
            return None
        if len(d.cards) >= el.CARD_LIMIT:
            self.form_msg.config(text="This deck is full.")
            return None
        card = d.add(self.f_var.get(), self.b_var.get(), self.h_var.get(), self.new_media.get("img", ""), self.new_media.get("snd", ""),
                     bool(self.new_media["say"].get()))
        if card is None:
            self.form_msg.config(text="A card needs a back, and a front (or a picture).")
            return None
        for v in (self.f_var, self.b_var, self.h_var):
            v.set("")
        self.new_media["img"] = self.new_media["snd"] = ""
        self.new_media["say"].set(False)
        self.new_media["refresh"]()
        self.form_msg.config(text=f"Added. {len(d.cards)} cards.")
        d.dirty = True
        self.touch()
        self.refresh_cards()
        self.refresh_header()
        self.f_entry.focus_set()
        if self.card is None:
            self.study_next()
        return card

    def search_soon(self):
        if self.search_job is not None:
            try:
                self.after_cancel(self.search_job)
            except tk.TclError:
                pass
        self.search_job = self.after(200, self.refresh_cards)

    def card_status(self, c):
        if c["state"] == "new":
            return "new"
        if c["state"] == "learn":
            return "learning"
        d = c["due"] - el.today()
        return "today" if d <= 0 else f"{int(d)}d"

    def refresh_cards(self):
        self.search_job = None
        for i in self.tree.get_children():
            self.tree.delete(i)
        d = self.deck
        if d is None:
            self.count_label.config(text="")
            return
        self.npd_guard = True
        self.npd_var.set(str(d.new_per_day))
        self.npd_guard = False
        q = el.fold(self.search_var.get())
        shown = 0
        total = 0
        for c in d.cards:
            if q and q not in el.fold(c["f"] + " " + c["b"]):
                continue
            total += 1
            if shown < LIST_LIMIT:
                marks = ("🖼 " if c.get("img") else "") + ("🔊 " if c.get("snd") or c.get("say") else "")
                self.tree.insert("", "end", iid=c["id"], values=(marks + (c["f"] or "(picture)").replace("\n", " ↵ "), c["b"].replace("\n", " ↵ "), self.card_status(c)))
                shown += 1
        extra = self.media_summary(d)
        self.count_label.config(text=f"{total} cards" + (f" ({extra})" if extra else "") + (f" (showing the first {LIST_LIMIT}: search to find the others)" if total > shown else ""))

    def selected_cards(self):
        d = self.deck
        return [c for c in (d.by_id(i) for i in self.tree.selection()) if c] if d else []

    def edit_selected(self):
        sel = self.selected_cards()
        if sel:
            self.open_editor(sel[0])

    def delete_selected(self):
        sel = self.selected_cards()
        if not sel:
            return
        if len(sel) > 1 and not messagebox.askyesno("Delete cards", f"Delete {len(sel)} cards?", parent=self):
            return
        for c in sel:
            self.deck.remove(c["id"])
        if self.card is not None and self.card["id"] in {c["id"] for c in sel}:
            self.card = None
        self.deck.dirty = True
        self.touch()
        self.cram = None
        self.refresh_cards()
        self.refresh_header()
        if self.card is None:
            self.study_next()

    def reset_progress(self):
        d = self.deck
        if d is None or not d.cards:
            return
        if not messagebox.askyesno("Reset progress", f"Make all {len(d.cards)} cards new again? Your cards stay, the schedule starts over.", parent=self):
            return
        d.reset_progress()
        d.dirty = True
        self.touch()
        self.refresh_cards()
        self.refresh_header()
        self.card = None
        self.study_next()

    def npd_changed(self):
        if getattr(self, "npd_guard", False) or self.deck is None:
            return
        try:
            n = max(0, min(1000, int(self.npd_var.get())))
        except ValueError:
            return
        if n != self.deck.new_per_day:
            self.deck.new_per_day = n
            self.deck.dirty = True
            self.touch()
            self.refresh_header()

    def open_editor(self, card):
        dlg = Dialog(self, "Edit card", "560x470")
        boxes = {}
        for label, key, h in (("Front", "f", 4), ("Back", "b", 4), ("Hint", "hint", 2)):
            tk.Label(dlg, text=label, anchor="w").pack(fill="x", padx=12, pady=(8, 0))
            t = tk.Text(dlg, height=h, wrap="word")
            t.pack(fill="x", padx=12)
            t.insert("1.0", card.get(key, ""))
            boxes[key] = t
        media = {"img": card.get("img", ""), "snd": card.get("snd", ""), "say": tk.BooleanVar(value=bool(card.get("say")))}
        tk.Label(dlg, text="Picture and sound", anchor="w").pack(fill="x", padx=12, pady=(8, 0))
        self.media_row(dlg, media).pack(fill="x", padx=12, pady=(2, 0))
        dlg.media = media

        def save():
            f, b = boxes["f"].get("1.0", "end").strip(), boxes["b"].get("1.0", "end").strip()
            if not b or (not f and not media["img"]):
                msg.config(text="A card needs a back, and a front (or a picture).")
                return
            card["f"], card["b"], card["hint"] = f, b, boxes["hint"].get("1.0", "end").strip()
            for key in ("img", "snd"):
                if media[key]:
                    card[key] = media[key]
                else:
                    card.pop(key, None)
            if media["say"].get():
                card["say"] = 1
            else:
                card.pop("say", None)
            self.deck.dirty = True
            self.touch()
            self.refresh_cards()
            if self.card is card:
                self.show_card(card)
            dlg.destroy()
        row = tk.Frame(dlg)
        row.pack(fill="x", padx=12, pady=10)
        tk.Button(row, text="Save", font=(UI, 10, "bold"), command=save).pack(side="left")
        tk.Button(row, text="Cancel", command=dlg.destroy).pack(side="left", padx=6)
        msg = tk.Label(row, text="", fg="#c0392b")
        msg.pack(side="left", padx=8)
        dlg.finish()
        boxes["f"].focus_set()
        dlg.save = save
        dlg.boxes = boxes
        return dlg

    def open_paste(self):
        dlg = Dialog(self, "Paste cards", "620x470")
        tk.Label(dlg, anchor="w", justify="left", wraplength=580,
                 text="One card per line: the front, a separator, the back (and a hint after a second separator). "
                      "Copy them from a spreadsheet (tabs), a CSV file or a list like “hello - bonjour”.").pack(fill="x", padx=12, pady=(10, 4))
        text = tk.Text(dlg, height=14, wrap="none")
        text.pack(fill="both", expand=True, padx=12)
        opts = tk.Frame(dlg)
        opts.pack(fill="x", padx=12, pady=6)
        tk.Label(opts, text="Separator").pack(side="left")
        delim_var = tk.StringVar(value="Auto")
        ttk.Combobox(opts, textvariable=delim_var, values=list(el.DELIMS), state="readonly", width=12).pack(side="left", padx=6)
        header_var = tk.BooleanVar(value=False)
        tk.Checkbutton(opts, text="First line is a header", variable=header_var).pack(side="left", padx=10)
        info = tk.Label(dlg, text="", anchor="w", fg="#666666")
        info.pack(fill="x", padx=12)

        def add():
            if self.deck is None:
                info.config(text="Make a deck first.")
                return
            added, skipped = el.import_text(self.deck, text.get("1.0", "end"), el.DELIMS.get(delim_var.get()), header_var.get())
            if not added:
                info.config(text="Nothing to add: each line needs a front and a back." if not skipped else f"Nothing new: {skipped} lines were duplicates or unusable.")
                return
            self.deck.dirty = True
            self.touch()
            self.refresh_cards()
            self.refresh_header()
            if self.card is None:
                self.study_next()
            self.form_msg.config(text=f"Added {added} cards." + (f" Skipped {skipped}." if skipped else ""))
            dlg.destroy()
        row = tk.Frame(dlg)
        row.pack(fill="x", padx=12, pady=10)
        tk.Button(row, text="Add the cards", font=(UI, 10, "bold"), command=add).pack(side="left")
        tk.Button(row, text="Cancel", command=dlg.destroy).pack(side="left", padx=6)
        dlg.finish()
        text.focus_set()
        dlg.text, dlg.delim_var, dlg.header_var, dlg.add, dlg.info = text, delim_var, header_var, add, info
        return dlg

    # ============================================================ PROGRESS
    def build_stats(self, tab):
        self.stats_text = tk.Label(tab, text="", anchor="w", justify="left", font=(UI, 11))
        self.stats_text.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(tab, text="Cards answered, last 14 days  (right answers in the lighter colour)", fg="#666666", anchor="w").pack(fill="x", padx=12)
        self.hist = tk.Canvas(tab, height=130, highlightthickness=0)
        self.hist._own_bg = True
        self.hist.pack(fill="x", padx=12, pady=(2, 8))
        tk.Label(tab, text="Reviews coming up, next 7 days", fg="#666666", anchor="w").pack(fill="x", padx=12)
        self.fore = tk.Canvas(tab, height=110, highlightthickness=0)
        self.fore._own_bg = True
        self.fore.pack(fill="x", padx=12, pady=(2, 8))
        self.hist.bind("<Configure>", lambda e: self.draw_stats())
        self.fore.bind("<Configure>", lambda e: self.draw_stats())

    def draw_stats(self):
        d = self.deck
        try:
            if d is None:
                self.stats_text.config(text="")
                return
            c = d.counts()
            self.stats_text.config(text=f"{c['total']} cards:  {c['new']} new,  {c['learning']} learning,  {c['young']} young,  {c['mature']} mature (21+ day gaps)\n"
                                        f"Due now: {c['due']}      Streak: {el.streak(self.decks)} day(s) in a row")
            self.bars(self.hist, [(day[5:], n, r) for day, n, r in el.history(d, 14)])
            names = ["Today"] + [el.date.fromordinal(el.today() + i).strftime("%a") for i in range(1, 7)]
            self.bars(self.fore, [(names[i], n, n) for i, n in enumerate(el.forecast(d, 7))])
        except tk.TclError:
            pass

    def bars(self, canvas, data):
        pal = self.pal
        canvas.delete("all")
        w, h = max(100, canvas.winfo_width()), max(60, int(canvas.winfo_height()))
        canvas.configure(bg=pal["surface"])
        top = max([n for _l, n, _r in data] + [1])
        n = len(data)
        slot = (w - 20) / n
        base = h - 18
        for i, (label, total, right) in enumerate(data):
            x0 = 10 + i * slot + slot * 0.18
            x1 = 10 + (i + 1) * slot - slot * 0.18
            hh = (base - 16) * total / top
            if total:
                canvas.create_rectangle(x0, base - hh, x1, base, fill=pal["button_hover"], outline="")
                rh = (base - 16) * right / top
                if right:
                    canvas.create_rectangle(x0, base - rh, x1, base, fill=pal["accent"], outline="")
                canvas.create_text((x0 + x1) / 2, base - hh - 7, text=str(total), fill=pal["fg"], font=(UI, 8))
            canvas.create_text((x0 + x1) / 2, h - 8, text=label, fill=pal["muted"], font=(UI, 8))

    # ============================================================ leaving
    def destroy(self):
        self.stop_extras()
        try:
            self.flush()
        except Exception:                                                  # noqa: BLE001
            pass
        super().destroy()

    def go_back(self):
        self.stop_extras()
        try:
            self.flush()
        except Exception:                                                  # noqa: BLE001
            pass
        super().go_back()
