"""E-learning, the newer parts of the screen: pictures and sounds on cards, Anki / shared-deck import, sharing, "From text" and the
typing-speed rounds. `LearnExtras` is mixed into ElearningTool (tools/elearning_tool.py); the rules are in anki_import.py,
deck_media.py, deck_share.py, text_cards.py and typing_round.py."""
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from toolbox_app import anki_import as ai, deck_media as dm, deck_share as ds, dpi, elearning as el, text_cards as tc, typing_round as tr

UI = "Segoe UI"
PICTURE_TYPES = [("Pictures", "*.png *.jpg *.jpeg *.gif *.webp *.bmp"), ("All files", "*.*")]
SOUND_TYPES = [("Sounds", "*.mp3 *.wav *.ogg *.m4a *.flac *.aac *.wma"), ("All files", "*.*")]
IMPORT_TYPES = [("Decks and card lists", "*.apkg *.toolboxdeck *.csv *.tsv *.txt *.json"), ("Anki decks", "*.apkg"),
                ("Toolbox decks", "*.toolboxdeck"), ("All files", "*.*")]
PICTURE_BOX = (380, 230)                    # the biggest picture on a study card (at 100%)


class LearnExtras:
    # ============================================================ pictures and sounds
    def media_path(self, name, deck=None):
        deck = deck or self.deck
        return dm.path_of(self.folder, deck.id, name) if deck is not None and name else None

    def photo_for(self, name, box):
        """A tk image of a card's picture that fits in `box` (kept, so it is not read again for every card)."""
        path = self.media_path(name)
        if not path:
            return None
        key = (path, box)
        cache = self.__dict__.setdefault("_photos", {})
        if key not in cache:
            try:
                from PIL import Image, ImageTk
                im = Image.open(path)
                im.load()
                im.thumbnail((dpi.px(box[0]), dpi.px(box[1])))
                if len(cache) > 24:
                    cache.clear()
                cache[key] = ImageTk.PhotoImage(im.convert("RGBA") if im.mode not in ("RGB", "RGBA") else im)
            except Exception:                                    # noqa: BLE001 - damaged or missing picture: no picture
                return None
        return cache[key]

    def build_study_media(self):
        """The picture of a card and the sound buttons (called once the study screen exists)."""
        self.pic_label = tk.Label(self.face_inner, text="", bd=0)
        self.pic_label._own_bg = True
        self.pic_label.bind("<Button-1>", self.face_click)
        self.sound_btn = tk.Button(self.extra_row, text="Play sound (R)", command=self.replay_sound, state="disabled")
        self.sound_btn.pack(side="left", padx=6)
        self.auto_var = tk.BooleanVar(value=bool(self.cfg.get("autoplay", True)))
        self.auto_check = tk.Checkbutton(self.extra_row, text="Play automatically", variable=self.auto_var, command=self.autoplay_changed)
        self.auto_check.pack(side="left")
        self.bind_keys(self.sound_btn)

    def autoplay_changed(self):
        self.remember(autoplay=bool(self.auto_var.get()))

    def hide_picture(self):
        self.pic_label.pack_forget()
        self.pic_label.image = None

    def show_picture(self, card, before=None, after=None):
        photo = self.photo_for(card.get("img"), PICTURE_BOX)
        if photo is None:
            self.hide_picture()
            return False
        self.pic_label.configure(image=photo, bg=self.pal["surface"])
        self.pic_label.image = photo
        if after is not None:
            self.pic_label.pack(after=after, pady=(10, 0))
        else:
            self.pic_label.pack(before=before, pady=(0, 10))
        return True

    def study_media_show(self, card):
        """After a card's question is on screen: its picture (when the picture is on the question side) and sound (when the sound is)."""
        self.hide_picture()
        text = self.q_label.cget("text")
        if not self.q_label.winfo_manager():
            self.q_label.pack(fill="x", before=self.hint_label)
        if not self.flip and card.get("img"):
            self.show_picture(card, before=self.q_label)
        if not text:
            self.q_label.pack_forget()
        self.sound_btn.config(state="normal" if self.card_sound(card) else "disabled")
        if self.flip:
            self.play_card_sound(card, auto=True)

    def study_media_reveal(self, card):
        if self.flip and card.get("img"):
            self.show_picture(card, after=self.a_label)
        if not self.flip:
            self.play_card_sound(card, auto=True)

    def card_sound(self, card):
        """('file', path) / ('say', text) / None: how a card's sound is played."""
        if card.get("snd") and self.media_path(card["snd"]):
            return ("file", self.media_path(card["snd"]))
        if card.get("say") and card.get("b"):
            return ("say", card["b"])
        return None

    def play_card_sound(self, card, auto=False):
        if auto and not self.auto_var.get():
            return False
        s = self.card_sound(card)
        if s is None:
            return False
        self.sounds_asked = getattr(self, "sounds_asked", 0) + 1
        return dm.PLAYER.play(s[1]) if s[0] == "file" else dm.PLAYER.speak(s[1])

    def replay_sound(self):
        if self.card is not None:
            self.play_card_sound(self.card)

    # ---- the picture / sound / say controls of the card forms
    def media_row(self, parent, state):
        """A row of buttons to pick a card's picture and sound. `state` is {"img", "snd", "say": BooleanVar} and is kept up to date."""
        row = tk.Frame(parent)
        state.setdefault("img", "")
        state.setdefault("snd", "")
        state.setdefault("say", tk.BooleanVar(value=False))
        info = tk.Label(row, text="", fg="#666666", anchor="w")

        def refresh():
            bits = []
            if state["img"]:
                bits.append("picture")
            if state["snd"]:
                bits.append("sound")
            info.config(text=("with " + " and ".join(bits)) if bits else "")
            pic_btn.config(text="Change picture…" if state["img"] else "Add picture…")
            snd_btn.config(text="Change sound…" if state["snd"] else "Add sound…")
            drop_btn.config(state="normal" if (state["img"] or state["snd"]) else "disabled")

        def pick(kind):
            if self.deck is None:
                return
            path = filedialog.askopenfilename(parent=self, title="Pick a picture" if kind == "img" else "Pick a sound",
                                              filetypes=PICTURE_TYPES if kind == "img" else SOUND_TYPES)
            if not path:
                return
            try:
                state[kind] = (dm.add_picture if kind == "img" else dm.add_sound)(self.folder, self.deck.id, path)
            except dm.MediaError as e:
                messagebox.showerror("E-learning", str(e), parent=self)
                return
            refresh()

        def drop():
            state["img"] = state["snd"] = ""
            refresh()
        pic_btn = tk.Button(row, text="Add picture…", command=lambda: pick("img"))
        snd_btn = tk.Button(row, text="Add sound…", command=lambda: pick("snd"))
        drop_btn = tk.Button(row, text="Remove", command=drop)
        say = tk.Checkbutton(row, text="Say the back out loud", variable=state["say"])
        for w in (pic_btn, snd_btn, drop_btn, say):
            w.pack(side="left", padx=(0, 6))
        info.pack(side="left")
        state["refresh"] = refresh
        state["pick"] = pick
        refresh()
        return row

    # ============================================================ import: Anki and shared decks
    def store_media(self, deck, media):
        """Put the pictures and sounds that came with an imported deck into its folder. Returns {old name: stored name}."""
        out = {}
        for name, data in media.items():
            stored = dm.add_bytes(self.folder, deck.id, name, data)
            if stored:
                out[name] = stored
        return out

    def add_imported_deck(self, name, cards, media):
        """Make a deck of imported cards (progress is not taken over: they come in as new). Returns (deck, added, skipped)."""
        deck = el.Deck(name[:80] or "Imported")
        names = self.store_media(deck, media)
        have, added, skipped = set(), 0, 0
        for c in cards:
            if len(deck.cards) >= el.CARD_LIMIT:
                skipped += 1
                continue
            img, snd = names.get(c.get("img", ""), ""), names.get(c.get("snd", ""), "")
            key = (c["f"].casefold(), c["b"].casefold(), img)
            if key in have:
                skipped += 1
                continue
            if deck.add(c["f"], c["b"], c.get("hint", ""), img, snd, bool(c.get("say"))):
                have.add(key)
                added += 1
            else:
                skipped += 1
        return deck, added, skipped

    def keep_deck(self, deck):
        deck.save(self.folder)
        self.decks.append(deck)

    def import_apkg(self, path):
        try:
            decks, info = ai.read_apkg(path)
        except ai.AnkiError as e:
            messagebox.showerror("Import from Anki", str(e), parent=self)
            return None
        made, total, pics, sounds = [], 0, 0, 0
        for d in decks:
            deck, added, _skipped = self.add_imported_deck(d["name"], d["cards"], d["media"])
            if not added:
                dm.delete_deck_media(self.folder, deck.id)
                continue
            self.keep_deck(deck)
            made.append(deck)
            total += added
            pics += sum(1 for c in deck.cards if c.get("img"))
            sounds += sum(1 for c in deck.cards if c.get("snd"))
        if not made:
            messagebox.showinfo("Import from Anki", "No cards were found in that file.", parent=self)
            return None
        self.flush()
        self.refresh_decks(made[0].id)
        lines = ["Added %d deck%s with %d cards." % (len(made), "" if len(made) == 1 else "s", total)]
        if pics or sounds:
            bits = (["%d picture%s" % (pics, "" if pics == 1 else "s")] if pics else []) + (["%d sound%s" % (sounds, "" if sounds == 1 else "s")] if sounds else [])
            lines.append(" and ".join(bits) + " came with them.")
        lines.append("Your progress in Anki does not come over: every card starts as new.")
        if info.get("left_out_pictures"):
            lines.append("%d pictures on the answer side were left out (a card shows one picture, on its front)." % info["left_out_pictures"])
        if info.get("missing_media"):
            lines.append("%d pictures or sounds were missing from the file." % info["missing_media"])
        messagebox.showinfo("Import from Anki", "\n".join(lines), parent=self)
        return made

    def import_toolbox_deck(self, path):
        try:
            name, cards, media = ds.read_file(path)
        except ds.ShareError as e:
            messagebox.showerror("Import", str(e), parent=self)
            return None
        return self.finish_shared(name, cards, media)

    def finish_shared(self, name, cards, media):
        deck, added, skipped = self.add_imported_deck(name, cards, media)
        if not added:
            messagebox.showinfo("Import", "No cards were found.", parent=self)
            return None
        self.keep_deck(deck)
        self.flush()
        self.refresh_decks(deck.id)
        messagebox.showinfo("Import", "Added the deck “%s” with %d cards." % (deck.name, added) + ("\n%d were skipped." % skipped if skipped else ""), parent=self)
        return deck

    # ============================================================ sharing
    def open_share(self):
        d = self.deck
        dlg = self.make_dialog("Share a deck", "600x560")
        self.share_dialog = dlg
        tk.Label(dlg, text="Share “%s”" % d.name if d else "Share a deck", font=(UI, 12, "bold"), anchor="w").pack(fill="x", padx=14, pady=(12, 2))
        tk.Label(dlg, anchor="w", justify="left", wraplength=560,
                 text="Nothing is sent anywhere: you make a file or a code and give it to somebody yourself. Your progress is not shared, "
                      "the other person starts every card as new.").pack(fill="x", padx=14)
        box = tk.LabelFrame(dlg, text=" As a file (with pictures and sounds) ")
        box.pack(fill="x", padx=14, pady=(12, 4))
        self.share_file_msg = tk.Label(box, text="", anchor="w", justify="left", wraplength=540, fg="#666666")
        tk.Button(box, text="Save as a file…", command=self.share_save_file).pack(anchor="w", padx=10, pady=(8, 2))
        self.share_file_msg.pack(fill="x", padx=10, pady=(0, 8))
        box2 = tk.LabelFrame(dlg, text=" As a short code (words only) ")
        box2.pack(fill="x", padx=14, pady=4)
        row = tk.Frame(box2)
        row.pack(fill="x", padx=10, pady=(8, 2))
        tk.Button(row, text="Make a code", command=self.share_make_code).pack(side="left")
        self.copy_code_btn = tk.Button(row, text="Copy the code", command=self.share_copy_code, state="disabled")
        self.copy_code_btn.pack(side="left", padx=6)
        self.code_out = tk.Text(box2, height=4, wrap="char", font=("Consolas", 9))
        self.code_out.pack(fill="x", padx=10, pady=4)
        self.share_code_msg = tk.Label(box2, text="", anchor="w", justify="left", wraplength=540, fg="#666666")
        self.share_code_msg.pack(fill="x", padx=10, pady=(0, 8))
        box3 = tk.LabelFrame(dlg, text=" Get a deck somebody sent you ")
        box3.pack(fill="x", padx=14, pady=(8, 4))
        row3 = tk.Frame(box3)
        row3.pack(fill="x", padx=10, pady=(8, 2))
        tk.Button(row3, text="Open a file…", command=self.import_file).pack(side="left")
        tk.Label(row3, text="  or paste a code and press the button:", anchor="w").pack(side="left")
        self.code_in = tk.Text(box3, height=3, wrap="char", font=("Consolas", 9))
        self.code_in.pack(fill="x", padx=10, pady=4)
        row4 = tk.Frame(box3)
        row4.pack(fill="x", padx=10, pady=(0, 8))
        tk.Button(row4, text="Add the deck from the code", command=self.add_from_code).pack(side="left")
        self.share_get_msg = tk.Label(row4, text="", anchor="w", fg="#666666")
        self.share_get_msg.pack(side="left", padx=8)
        tk.Button(dlg, text="Close", command=dlg.destroy).pack(pady=8)
        dlg.finish()
        return dlg

    def share_save_file(self, path=None):
        d = self.deck
        if d is None or not d.cards:
            self.share_file_msg.config(text="This deck has no cards yet.")
            return None
        if path is None:
            path = filedialog.asksaveasfilename(parent=self.share_dialog, title="Share deck", initialfile=d.name, defaultextension=ds.EXT,
                                                filetypes=[("Toolbox deck", "*" + ds.EXT)])
        if not path:
            return None
        try:
            n, wrote, missing = ds.write_file(d, lambda nm: self.media_path(nm), path)
        except ds.ShareError as e:
            self.share_file_msg.config(text=str(e))
            return None
        text = "Saved %d cards" % n + (" and %d pictures and sounds" % wrote if wrote else "") + "."
        if missing:
            text += " %d pictures or sounds were missing and are left out." % missing
        self.share_file_msg.config(text=text)
        return path

    def share_make_code(self):
        d = self.deck
        try:
            code, info = ds.make_code(d)
        except ds.ShareError as e:
            self.share_code_msg.config(text=str(e))
            return None
        self.code_out.config(state="normal")
        self.code_out.delete("1.0", "end")
        self.code_out.insert("1.0", code)
        self.copy_code_btn.config(state="normal")
        text = "%d cards, %d characters." % (info["cards"], info["characters"])
        if info["dropped"]:
            text += " %d cards have a picture or sound that a code can't carry." % info["dropped"]
        if info["long"]:
            text += " That is long for a message: a file is easier to send."
        if info["cut"]:
            text += " Only the first %d cards fit." % ds.CODE_MAX_CARDS
        self.share_code_msg.config(text=text)
        return code

    def share_copy_code(self):
        code = self.code_out.get("1.0", "end").strip()
        if not code:
            return False
        self.clipboard_clear()
        self.clipboard_append(code)
        self.share_code_msg.config(text="Copied. Paste it in a message.")
        return True

    def add_from_code(self, text=None):
        text = text if text is not None else self.code_in.get("1.0", "end")
        try:
            name, cards = ds.read_code(text)
        except ds.ShareError as e:
            self.share_get_msg.config(text=str(e), fg="#c0392b")
            return None
        deck = self.finish_shared(name, cards, {})
        if deck is not None:
            self.share_get_msg.config(text="Added “%s”." % deck.name, fg="#666666")
        return deck

    # ============================================================ From text
    def build_text(self, tab):
        top = tk.Frame(tab)
        top.pack(fill="x", padx=8, pady=(8, 2))
        tk.Label(top, anchor="w", justify="left", wraplength=640,
                 text="Paste an article or your notes. Toolbox suggests cards from definitions, terms, years and numbers; tick the good ones "
                      "and add them to the deck.").pack(fill="x")
        self.text_in = tk.Text(tab, height=8, wrap="word")
        self.text_in.pack(fill="x", padx=8, pady=4)
        row = tk.Frame(tab)
        row.pack(fill="x", padx=8, pady=2)
        tk.Button(row, text="Suggest cards", font=(UI, 10, "bold"), command=self.suggest).pack(side="left")
        tk.Button(row, text="Paste from the clipboard", command=self.paste_text).pack(side="left", padx=6)
        tk.Label(row, text="Up to").pack(side="left", padx=(10, 2))
        self.sug_limit = tk.StringVar(value="40")
        tk.Spinbox(row, from_=5, to=200, width=4, textvariable=self.sug_limit).pack(side="left")
        tk.Label(row, text="cards").pack(side="left", padx=(2, 0))
        self.text_msg = tk.Label(row, text="", fg="#666666", anchor="w")
        self.text_msg.pack(side="left", padx=10)
        frame = tk.Frame(tab)
        frame.pack(fill="both", expand=True, padx=8, pady=(4, 2))
        self.sug_tree = ttk.Treeview(frame, columns=("take", "kind", "front", "back"), show="headings", selectmode="browse", height=7)
        for col, label, width, anchor in (("take", "Add", 44, "center"), ("kind", "Kind", 140, "w"), ("front", "Front", 270, "w"), ("back", "Back", 230, "w")):
            self.sug_tree.heading(col, text=label)
            self.sug_tree.column(col, width=width, anchor=anchor, stretch=col in ("front", "back"))
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.sug_tree.yview)
        self.sug_tree.configure(yscrollcommand=vsb.set)
        self.sug_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.sug_tree.bind("<Button-1>", self.sug_click)
        self.sug_tree.bind("<space>", lambda e: (self.sug_toggle(self.sug_tree.focus()), "break")[1])
        self.sug_tree.bind("<<TreeviewSelect>>", lambda e: self.sug_selected())
        self.suggestions = {}                         # row id -> {"f", "b", "kind", "source", "take"}
        edit = tk.Frame(tab)
        edit.pack(fill="x", padx=8, pady=2)
        edit.columnconfigure(1, weight=1)
        self.sug_f, self.sug_b = tk.StringVar(), tk.StringVar()
        for r, (label, var) in enumerate((("Front", self.sug_f), ("Back", self.sug_b))):
            tk.Label(edit, text=label, width=6, anchor="w").grid(row=r, column=0, sticky="w", pady=1)
            tk.Entry(edit, textvariable=var).grid(row=r, column=1, sticky="ew", padx=(4, 6), ipady=1)
        tk.Button(edit, text="Update this card", command=self.sug_update).grid(row=0, column=2, rowspan=2, padx=2)
        self.sug_source = tk.Label(tab, text="", fg="#666666", anchor="w", justify="left", wraplength=640)
        self.sug_source.pack(fill="x", padx=10)
        brow = tk.Frame(tab)
        brow.pack(fill="x", padx=8, pady=(4, 8))
        tk.Button(brow, text="Tick all", command=lambda: self.sug_all(True)).pack(side="left")
        tk.Button(brow, text="Tick none", command=lambda: self.sug_all(False)).pack(side="left", padx=6)
        tk.Button(brow, text="Remove the ones I did not tick", command=self.sug_drop_unticked).pack(side="left")
        self.sug_add_btn = tk.Button(brow, text="Add 0 cards to the deck", font=(UI, 10, "bold"), command=self.sug_add, state="disabled")
        self.sug_add_btn.pack(side="right")

    def paste_text(self):
        try:
            text = self.clipboard_get()
        except tk.TclError:
            self.text_msg.config(text="The clipboard has no text.")
            return False
        self.text_in.delete("1.0", "end")
        self.text_in.insert("1.0", text)
        return True

    def suggest(self):
        text = self.text_in.get("1.0", "end")
        try:
            limit = max(1, min(200, int(self.sug_limit.get())))
        except ValueError:
            limit = 40
        have = [(c["f"], c["b"]) for c in self.deck.cards] if self.deck else []
        found = tc.suggest_cards(text, have, limit)
        self.sug_tree.delete(*self.sug_tree.get_children())
        self.suggestions = {}
        for i, s in enumerate(found):
            iid = "s%d" % i
            self.suggestions[iid] = dict(s, take=True)
            self.sug_tree.insert("", "end", iid=iid, values=self.sug_values(iid))
        self.text_msg.config(text=("%d cards suggested. Untick or edit the ones you do not want." % len(found)) if found else
                             "No cards found. Text with definitions (“X is …”), “Term: meaning” lines, years or **bold** terms works best.")
        self.sug_selected()
        self.sug_count()
        return len(found)

    def sug_values(self, iid):
        s = self.suggestions[iid]
        return ("✔" if s["take"] else "", tc.KIND_NAMES.get(s["kind"], s["kind"]), s["f"].replace("\n", " ↵ "), s["b"].replace("\n", " ↵ "))

    def sug_toggle(self, iid):
        if iid in self.suggestions:
            self.suggestions[iid]["take"] = not self.suggestions[iid]["take"]
            self.sug_tree.item(iid, values=self.sug_values(iid))
            self.sug_count()

    def sug_click(self, e):
        if self.sug_tree.identify_region(e.x, e.y) == "cell" and self.sug_tree.identify_column(e.x) == "#1":
            iid = self.sug_tree.identify_row(e.y)
            if iid:
                self.sug_toggle(iid)
                return "break"
        return None

    def sug_all(self, on):
        for iid, s in self.suggestions.items():
            s["take"] = on
            self.sug_tree.item(iid, values=self.sug_values(iid))
        self.sug_count()

    def sug_drop_unticked(self):
        for iid in [i for i, s in self.suggestions.items() if not s["take"]]:
            self.sug_tree.delete(iid)
            del self.suggestions[iid]
        self.sug_selected()
        self.sug_count()

    def sug_selected(self):
        sel = self.sug_tree.selection()
        s = self.suggestions.get(sel[0]) if sel else None
        self.sug_f.set(s["f"] if s else "")
        self.sug_b.set(s["b"] if s else "")
        self.sug_source.config(text=("From the text:  " + s["source"][:300]) if s else "")

    def sug_update(self):
        sel = self.sug_tree.selection()
        if not sel or sel[0] not in self.suggestions:
            return False
        f, b = self.sug_f.get().strip(), self.sug_b.get().strip()
        if not f or not b:
            self.text_msg.config(text="A card needs a front and a back.")
            return False
        self.suggestions[sel[0]].update(f=f, b=b)
        self.sug_tree.item(sel[0], values=self.sug_values(sel[0]))
        return True

    def sug_count(self):
        n = sum(1 for s in self.suggestions.values() if s["take"])
        self.sug_add_btn.config(text="Add %d card%s to the deck" % (n, "" if n == 1 else "s"), state="normal" if n and self.deck else "disabled")
        return n

    def sug_add(self):
        d = self.deck
        if d is None:
            return 0
        taken = [iid for iid, s in self.suggestions.items() if s["take"]]
        added = 0
        for iid in taken:
            s = self.suggestions[iid]
            if len(d.cards) < el.CARD_LIMIT and d.add(s["f"], s["b"]):
                added += 1
            self.sug_tree.delete(iid)
            del self.suggestions[iid]
        if added:
            d.dirty = True
            self.touch()
            self.refresh_cards()
            self.refresh_header()
            if self.card is None:
                self.study_next()
        self.text_msg.config(text="Added %d card%s to “%s”." % (added, "" if added == 1 else "s", d.name))
        self.sug_selected()
        self.sug_count()
        return added

    # ============================================================ typing
    def build_typing(self, tab):
        self.clock = time.monotonic                       # (the tests put a fake clock here)
        self.round = None
        self.typing_job = None
        top = tk.Frame(tab)
        top.pack(fill="x", padx=8, pady=(8, 2))
        tk.Label(top, text="Round").pack(side="left")
        self.type_secs = tk.StringVar(value=str(self.cfg.get("typing_secs", 60)) if self.cfg.get("typing_secs") in tr.SECONDS else "60")
        for s in tr.SECONDS:
            tk.Radiobutton(top, text="%d s" % s, variable=self.type_secs, value=str(s), command=self.typing_config_changed).pack(side="left", padx=2)
        self.type_dir = tk.StringVar(value="back" if self.cfg.get("typing_dir") == "back" else "front")
        tk.Label(top, text="   Type the").pack(side="left")
        tk.Radiobutton(top, text="back", variable=self.type_dir, value="front", command=self.typing_config_changed).pack(side="left")
        tk.Radiobutton(top, text="front", variable=self.type_dir, value="back", command=self.typing_config_changed).pack(side="left")
        self.type_info = tk.Label(tab, text="", fg="#666666", anchor="w", justify="left", wraplength=640)
        self.type_info.pack(fill="x", padx=10)
        self.type_face = tk.Frame(tab)
        self.type_face._card = True
        self.type_face.pack(fill="both", expand=True, padx=10, pady=8)
        inner = tk.Frame(self.type_face)
        inner.pack(expand=True, fill="x", padx=20, pady=16)
        self.type_timer = tk.Label(inner, text="", font=(UI, 26, "bold"))
        self.type_timer.pack()
        self.type_stats = tk.Label(inner, text="", fg="#666666")
        self.type_stats.pack()
        self.type_prompt = tk.Label(inner, text="", font=(UI, 20, "bold"), wraplength=560, justify="center")
        self.type_prompt.pack(fill="x", pady=(10, 2))
        self.type_hint = tk.Label(inner, text="", fg="#888888", font=(UI, 12))
        self.type_hint.pack()
        self.type_var = tk.StringVar()
        self.type_entry = tk.Entry(inner, textvariable=self.type_var, font=(UI, 18), justify="center", state="disabled")
        self.type_entry.pack(fill="x", padx=40, pady=(10, 4), ipady=4)
        self.type_var.trace_add("write", lambda *a: self.typing_changed())
        self.type_entry.bind("<Tab>", lambda e: (self.typing_skip(), "break")[1])
        self.type_entry.bind("<Escape>", lambda e: (self.typing_stop(), "break")[1])
        self.type_note = tk.Label(inner, text="", font=(UI, 11), wraplength=560, justify="center")
        self.type_note.pack(fill="x", pady=(6, 0))
        brow = tk.Frame(tab)
        brow.pack(fill="x", padx=10, pady=(0, 8))
        self.type_start_btn = tk.Button(brow, text="Start a round", font=(UI, 11, "bold"), command=self.typing_start)
        self.type_start_btn.pack(side="left")
        self.type_skip_btn = tk.Button(brow, text="Skip this one  (Tab)", command=self.typing_skip, state="disabled")
        self.type_skip_btn.pack(side="left", padx=6)
        self.type_stop_btn = tk.Button(brow, text="Stop  (Esc)", command=self.typing_stop, state="disabled")
        self.type_stop_btn.pack(side="left")
        self.typing_idle()

    def typing_best(self):
        data = self.cfg.setdefault("typing_best", {})
        return data if isinstance(data, dict) else self.cfg.setdefault("typing_best", {})

    def typing_config_changed(self):
        self.remember(typing_secs=int(self.type_secs.get()), typing_dir=self.type_dir.get())
        if self.round is None:
            self.typing_idle()

    def typing_cards(self):
        return tr.typable(self.deck.cards, self.type_dir.get() == "back") if self.deck else []

    def typing_idle(self, result_text=""):
        """No round is going: say what the deck offers, and the best result so far."""
        self.round = None
        self.type_entry.config(state="disabled")
        self.type_skip_btn.config(state="disabled")
        self.type_stop_btn.config(state="disabled")
        n = len(self.typing_cards())
        d = self.deck
        total = len(d.cards) if d else 0
        best = self.typing_best().get(d.id, {}).get(self.type_secs.get()) if d else None
        lines = []
        if d is None:
            lines.append("Make a deck first.")
        elif not n:
            lines.append("This deck has no cards with a short answer to type. Add some on the Cards tab.")
        else:
            lines.append("%d of the %d cards can be typed (answers up to %d characters). The clock starts with your first letter." % (n, total, tr.MAX_ANSWER))
        if best and best.get("rounds"):
            lines.append("Best for this deck and length: %s words per minute, %d cards. Rounds played: %d." % (best.get("wpm", 0), best.get("cards", 0), best.get("rounds", 0)))
        self.type_info.config(text="\n".join(lines))
        self.type_start_btn.config(state="normal" if n else "disabled")
        if result_text:
            self.type_note.config(text=result_text)
        self.type_timer.config(text="")
        self.type_stats.config(text="")
        if not result_text:
            self.type_prompt.config(text="")
            self.type_hint.config(text="")
            self.type_note.config(text="")

    def typing_start(self):
        cards = self.typing_cards()
        if not cards:
            return False
        flip = self.type_dir.get() == "back"
        self.round = tr.Round(cards, int(self.type_secs.get()), flip)
        self.type_var.set("")
        self.type_entry.config(state="normal")
        self.type_skip_btn.config(state="normal")
        self.type_stop_btn.config(state="normal")
        self.type_start_btn.config(state="disabled")
        self.type_note.config(text="")
        self.typing_show()
        self.type_entry.focus_set()
        self.typing_tick()
        return True

    def typing_show(self):
        r = self.round
        self.type_prompt.config(text=r.prompt)
        self.type_hint.config(text=("" if not r.card.get("hint") or r.flip else r.card["hint"]))
        self.type_entry.config(fg=self.pal["fg"])

    def typing_changed(self):
        r = self.round
        if r is None:
            return
        now = self.clock()
        what = r.type(self.type_var.get(), now)
        if what == "late":
            self.typing_finish()
            return
        if what == "done":
            self.type_var.set("")
            r.last_text = ""
            self.typing_show()
        self.type_entry.config(fg="#e5534b" if r.bad else self.pal["fg"])
        self.typing_stats_line(now)

    def typing_stats_line(self, now):
        r = self.round
        if r is None:
            return
        res = r.result(now)
        self.type_stats.config(text="%d card%s     %s wpm     %d mistake%s" % (r.done, "" if r.done == 1 else "s", res["wpm"] if r.t0 is not None else 0,
                                                                         r.mistakes, "" if r.mistakes == 1 else "s"))

    def typing_tick(self):
        r = self.round
        if r is None:
            return
        now = self.clock()
        left = r.remaining(now) if r.t0 is not None else float(r.seconds)
        self.type_timer.config(text="%d" % (int(left) + (1 if left % 1 else 0)))
        self.typing_stats_line(now)
        if r.finished(now):
            self.typing_finish()
            return
        self.typing_job = self.after(100, self.typing_tick)

    def typing_skip(self):
        r = self.round
        if r is None:
            return
        r.skip(self.clock())
        self.type_var.set("")
        r.last_text = ""
        self.typing_show()

    def typing_stop(self):
        """End the round now (nothing is kept as a record when it is stopped before the time is up)."""
        if self.round is None:
            return
        self.cancel_typing_job()
        self.typing_idle("Stopped.")

    def cancel_typing_job(self):
        if self.typing_job is not None:
            try:
                self.after_cancel(self.typing_job)
            except tk.TclError:
                pass
            self.typing_job = None

    def typing_finish(self):
        r = self.round
        if r is None:
            return None
        self.cancel_typing_job()
        res = r.result(r.t_end if r.t_end is not None else self.clock())
        broke = tr.record_best(self.typing_best(), self.deck.id, r.seconds, res) if self.deck else []
        self.remember()
        slow = sorted(r.history, key=lambda h: -h[2])[:3]
        text = "Time!  %d card%s,  %s words per minute,  %s%% right,  %d mistake%s." % (res["cards"], "" if res["cards"] == 1 else "s", res["wpm"], round(res["accuracy"]),
                                                                                    res["mistakes"], "" if res["mistakes"] == 1 else "s")
        if "wpm" in broke or "cards" in broke:
            text += "\nA new record!"
        if slow and r.done >= 3:
            text += "\nSlowest: " + ",  ".join("%s (%.1f s)" % (a, s) for _p, a, s in slow)
        self.last_typing_result = dict(res, broke=broke)
        self.typing_idle(text)
        self.type_prompt.config(text="")
        self.type_hint.config(text="")
        self.type_start_btn.config(text="Another round")
        return res

    # ============================================================ small shared helpers
    def stop_extras(self):
        try:
            dm.PLAYER.stop()
        except Exception:                                    # noqa: BLE001
            pass
        self.cancel_typing_job() if hasattr(self, "typing_job") else None

    def media_summary(self, deck):
        """'3 pictures, 2 sounds' for a deck (shown in the card list's counter)."""
        pics = sum(1 for c in deck.cards if c.get("img"))
        snds = sum(1 for c in deck.cards if c.get("snd") or c.get("say"))
        bits = []
        if pics:
            bits.append("%d picture%s" % (pics, "" if pics == 1 else "s"))
        if snds:
            bits.append("%d sound%s" % (snds, "" if snds == 1 else "s"))
        return ", ".join(bits)

