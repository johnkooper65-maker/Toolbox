"""Decryptor: turn text into (and back out of) common ciphers and encodings - Caesar, ROT13, Vigenère, Base64, Morse,
Unicode escapes and many more - and let Toolbox guess what an unknown text is."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from toolbox_app import decrypt_engine as de
from toolbox_app.core import BaseTool, load_config, save_config

SETTINGS_KEY = "decryptor"
LIVE_MS = 180
GUESS_MAX = 20000
PREVIEW = 70


def _card(parent, pady=(10, 0)):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", padx=10, pady=pady)
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=14, pady=10)
    return inner


class DecryptorTool(BaseTool):
    TITLE = "Decryptor"
    ask_save = staticmethod(lambda **kw: filedialog.asksaveasfilename(**kw))
    ask_open = staticmethod(lambda **kw: filedialog.askopenfilename(**kw))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self._live_job = None
        self._guess_token = 0
        self.guesses = []
        self.param_vars, self.param_widgets = {}, []
        self.names = [c.name for c in de.CIPHERS]
        saved = de.cipher_by_name(self.cfg.get("cipher", "")) or de.BY_ID["base64"]
        body = self.body

        top = _card(body)
        row = tk.Frame(top)
        row.pack(fill="x")
        tk.Label(row, text="Cipher").pack(side="left")
        self.cipher_box = ttk.Combobox(row, state="readonly", values=self.names, width=34)
        self.cipher_box.set(saved.name)
        self.cipher_box.pack(side="left", padx=8)
        self.cipher_box.bind("<<ComboboxSelected>>", lambda e: self.cipher_changed())
        self.direction = tk.StringVar(value="decode" if self.cfg.get("direction") != "encode" else "encode")
        self.enc_radio = tk.Radiobutton(row, text="Encrypt / encode", variable=self.direction, value="encode", command=self.changed)
        self.enc_radio.pack(side="left", padx=(16, 4))
        self.dec_radio = tk.Radiobutton(row, text="Decrypt / decode", variable=self.direction, value="decode", command=self.changed)
        self.dec_radio.pack(side="left", padx=4)
        self.param_row = tk.Frame(top)
        self.param_row.pack(fill="x", pady=(6, 0))
        self.help = tk.Label(top, text="", fg="#888888", anchor="w", justify="left", wraplength=640)
        self.help.pack(fill="x", pady=(6, 0))

        io = _card(body)
        tk.Label(io, text="Text", anchor="w").pack(fill="x")
        self.input = self._text(io, 7)
        self.input.bind("<<Modified>>", self._input_modified)
        bar = tk.Frame(io)
        bar.pack(fill="x", pady=6)
        self.run_btn = tk.Button(bar, text="Convert", width=10, command=self.convert)
        self.run_btn.pack(side="left")
        self.swap_btn = tk.Button(bar, text="⇅ Swap (use result as text)", command=self.swap)
        self.swap_btn.pack(side="left", padx=6)
        self.live = tk.BooleanVar(value=self.cfg.get("live", True))
        tk.Checkbutton(bar, text="Convert as I type", variable=self.live, command=self._live_changed).pack(side="left", padx=6)
        tk.Button(bar, text="Paste", command=self.paste).pack(side="right")
        tk.Button(bar, text="Open file...", command=self.open_file).pack(side="right", padx=6)
        tk.Button(bar, text="Clear", command=self.clear).pack(side="right")
        tk.Label(io, text="Result", anchor="w").pack(fill="x")
        self.output = self._text(io, 7)
        bar2 = tk.Frame(io)
        bar2.pack(fill="x", pady=(6, 0))
        self.copy_btn = tk.Button(bar2, text="Copy result", command=self.copy)
        self.copy_btn.pack(side="left")
        tk.Button(bar2, text="Save result...", command=self.save).pack(side="left", padx=6)
        self.status = tk.Label(bar2, text="", anchor="w")
        self.status.pack(side="left", padx=10, fill="x", expand=True)

        gs = _card(body)
        head = tk.Frame(gs)
        head.pack(fill="x")
        tk.Label(head, text="Don't know what it is?", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.guess_btn = tk.Button(head, text="Work it out for me", command=self.guess)
        self.guess_btn.pack(side="left", padx=10)
        self.caesar_btn = tk.Button(head, text="Try every Caesar shift", command=self.caesar_all)
        self.caesar_btn.pack(side="left")
        self.guess_note = tk.Label(gs, text="Tries every cipher that needs no key (and every Caesar shift) and lists the readable results.",
                                   fg="#888888", anchor="w", justify="left", wraplength=640)
        self.guess_note.pack(fill="x", pady=(4, 4))
        cols = ("how", "text", "score")
        self.tree = ttk.Treeview(gs, columns=cols, show="headings", height=6, selectmode="browse")
        for col, text, w in (("how", "What it was", 190), ("text", "Result", 400), ("score", "Looks readable", 100)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, stretch=(col == "text"))
        self.tree.pack(fill="x")
        self.tree.bind("<Double-1>", lambda e: self.use_guess())
        self.tree.bind("<Return>", lambda e: self.use_guess())
        self.use_btn = tk.Button(gs, text="Use the selected result", command=self.use_guess)
        self.use_btn.pack(anchor="w", pady=(6, 0))
        self.build_params(initial=self.cfg.get("params", {}).get(saved.id, {}))
        self.convert()

    # ---------------------------------------------------------------- widgets
    def _text(self, parent, height):
        frame = tk.Frame(parent)
        frame.pack(fill="x")
        t = tk.Text(frame, height=height, wrap="word", undo=True, font=("Consolas", 10))
        sb = ttk.Scrollbar(frame, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.pack(side="left", fill="x", expand=True)
        sb.pack(side="right", fill="y")
        return t

    def get_input(self):
        return self.input.get("1.0", "end-1c")

    def set_input(self, text):
        self.input.delete("1.0", "end")
        self.input.insert("1.0", text)
        self.input.edit_modified(False)

    def set_output(self, text):
        self.output.config(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)

    def get_output(self):
        return self.output.get("1.0", "end-1c")

    # ---------------------------------------------------------------- the cipher
    def cipher(self):
        return de.cipher_by_name(self.cipher_box.get()) or de.BY_ID["base64"]

    def settings(self):
        return {k: v.get() for k, v in self.param_vars.items()}

    def build_params(self, initial=None):
        for w in self.param_widgets:
            w.destroy()
        self.param_widgets, self.param_vars = [], {}
        c = self.cipher()
        initial = initial or {}
        for p in c.params:
            key, label, kind, default = p[0], p[1], p[2], p[3]
            var = tk.StringVar(value=str(initial.get(key, default)))
            lab = tk.Label(self.param_row, text=label)
            lab.pack(side="left", padx=(0, 4))
            if kind == "choice":
                w = ttk.Combobox(self.param_row, textvariable=var, values=list(p[4]), state="readonly", width=16)
                w.bind("<<ComboboxSelected>>", lambda e: self.changed())
            else:
                w = tk.Entry(self.param_row, textvariable=var, width=8 if kind == "int" else 28)
                var.trace_add("write", lambda *a: self.changed(delay=True))
            w.pack(side="left", padx=(0, 14))
            self.param_vars[key] = var
            self.param_widgets += [lab, w]
        self.help.config(text=c.help or "")

    def cipher_changed(self):
        c = self.cipher()
        saved = self.cfg.get("params", {}).get(c.id, {}) if isinstance(self.cfg.get("params"), dict) else {}
        self.build_params(saved)
        self.changed()

    # ---------------------------------------------------------------- converting
    def _input_modified(self, _e=None):
        if self.input.edit_modified():
            self.input.edit_modified(False)
            if self.live.get():
                self.changed(delay=True)

    def _live_changed(self):
        self.cfg["live"] = bool(self.live.get())

    def changed(self, delay=False):
        """An option changed: convert again (a moment later while typing)."""
        if self._live_job is not None:
            try:
                self.after_cancel(self._live_job)
            except (tk.TclError, ValueError):
                pass
            self._live_job = None
        if not self.live.get() and delay:
            return
        if delay:
            self._live_job = self.after(LIVE_MS, self.convert)
        else:
            self.convert()

    def convert(self):
        self._live_job = None
        c = self.cipher()
        decode = self.direction.get() == "decode"
        text = self.get_input()
        try:
            out = de.run(c, text, decode, self.settings())
        except de.DecryptError as e:
            self.set_output("")
            self.status.config(text=str(e), fg="#d9534f")
            return False
        except Exception:                                        # noqa: BLE001 - never crash on odd text
            self.set_output("")
            self.status.config(text="That text can't be converted this way.", fg="#d9534f")
            return False
        self.set_output(out)
        n = len(out)
        self.status.config(text=("%d characters." % n) if text else "", fg="#888888")
        self.save_settings()
        return True

    def swap(self):
        """Put the result in the text box and flip the direction, so the same cipher takes you back."""
        out = self.get_output()
        if not out:
            return False
        self.direction.set("encode" if self.direction.get() == "decode" else "decode")
        self.set_input(out)
        self.convert()
        return True

    def clear(self):
        self.set_input("")
        self.set_output("")
        self.status.config(text="")

    def paste(self):
        try:
            text = self.clipboard_get()
        except tk.TclError:
            return False
        self.set_input(text)
        self.convert()
        return True

    def copy(self):
        out = self.get_output()
        if not out:
            return False
        self.clipboard_clear()
        self.clipboard_append(out)
        self.status.config(text="Copied.", fg="#2e8b57")
        return True

    def open_file(self, path=None):
        path = path or type(self).ask_open(parent=self, title="Open a text file",
                                           filetypes=[("Text", "*.txt *.md *.log *.json *.csv"), ("All files", "*.*")])
        if not path:
            return False
        try:
            with open(path, "rb") as f:
                data = f.read(2 * 1024 * 1024)
            text = data.decode("utf-8", errors="replace")
        except OSError as e:
            self.status.config(text="Couldn't open it: %s" % e.strerror, fg="#d9534f")
            return False
        self.set_input(text)
        self.convert()
        return True

    def save(self, path=None):
        out = self.get_output()
        if not out:
            return False
        path = path or type(self).ask_save(parent=self, title="Save the result", defaultextension=".txt",
                                           filetypes=[("Text", "*.txt")], initialfile="result.txt")
        if not path:
            return False
        try:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(out)
        except OSError as e:
            self.status.config(text="Couldn't save it: %s" % e.strerror, fg="#d9534f")
            return False
        self.status.config(text="Saved.", fg="#2e8b57")
        return True

    # ---------------------------------------------------------------- guessing
    def _fill_guesses(self, rows):
        self.guesses = rows
        self.tree.delete(*self.tree.get_children())
        for i, (how, text, sc) in enumerate(rows):
            shown = " ".join(text.split())
            self.tree.insert("", "end", iid=str(i), values=(how, shown[:PREVIEW] + ("..." if len(shown) > PREVIEW else ""),
                                                           "%d%%" % round(sc * 100)))
        if rows:
            self.tree.selection_set("0")

    def _run_guess(self, work, empty_text):
        text = self.get_input()[:GUESS_MAX]
        if not text.strip():
            self.guess_note.config(text="Type or paste some text first.", fg="#d9534f")
            return False
        self._guess_token += 1
        token = self._guess_token
        self.guess_btn.config(state="disabled")
        self.caesar_btn.config(state="disabled")
        self.guess_note.config(text="Working it out...", fg="#888888")

        def done(rows, error):
            if token != self._guess_token:
                return
            self.guess_btn.config(state="normal")
            self.caesar_btn.config(state="normal")
            if error is not None:
                self.guess_note.config(text="That didn't work.", fg="#d9534f")
                return
            self._fill_guesses(rows)
            self.guess_note.config(text=("%d possible readings. Double-click one to use it." % len(rows)) if rows else empty_text,
                                   fg="#888888")

        self.background(lambda: work(text), done)
        return True

    def guess(self):
        return self._run_guess(lambda t: de.guess(t), "Nothing readable came out. It may need a key (Vigenère, XOR...) - pick that cipher above.")

    def caesar_all(self):
        return self._run_guess(lambda t: [("Caesar (shift %d)" % k, out, sc) for k, out, sc in de.crack_caesar(t)], "Nothing to show.")

    def use_guess(self):
        sel = self.tree.selection()
        if not sel:
            return False
        i = int(sel[0])
        if not 0 <= i < len(self.guesses):
            return False
        self.set_output(self.guesses[i][1])
        self.status.config(text="Showing: %s" % self.guesses[i][0], fg="#888888")
        return True

    # ---------------------------------------------------------------- saving
    def save_settings(self):
        c = self.cipher()
        params = self.cfg.get("params") if isinstance(self.cfg.get("params"), dict) else {}
        params[c.id] = self.settings()
        self.cfg.update(cipher=c.name, direction=self.direction.get(), params=params, live=bool(self.live.get()))
        try:
            save_config({SETTINGS_KEY: dict(self.cfg)})
        except Exception:                                        # noqa: BLE001
            pass

    def destroy(self):
        try:
            self.save_settings()
        except Exception:                                        # noqa: BLE001
            pass
        super().destroy()
