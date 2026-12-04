"""The small window that shows a translation next to the place on the screen the text was read from."""
import threading
import tkinter as tk
from tkinter import ttk

from toolbox_app import theme, translate_engine as te
from toolbox_app.theme import PALETTES


class TranslateOverlay(tk.Toplevel):
    translate_fn = staticmethod(te.translate)          # replaced in tests

    def __init__(self, parent, text, target_name, source_code="auto", where=None, on_target=None, pal=None):
        super().__init__(parent.winfo_toplevel())
        self.title("Translation")
        self.attributes("-topmost", True)
        self.source_code = source_code or "auto"
        self.original = text
        self.where = where
        self.on_target = on_target
        self.pal = pal or PALETTES["dark"]
        self.token = 0
        self.result = ""
        self.service = ""
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=12, pady=10)
        top = tk.Frame(body)
        top.pack(fill="x")
        tk.Label(top, text="Translate to").pack(side="left")
        self.target = tk.StringVar(value=target_name if target_name in dict(te.LANGUAGES) else "English")
        self.combo = ttk.Combobox(top, textvariable=self.target, values=[n for n, _c in te.LANGUAGES], state="readonly", width=20)
        self.combo.pack(side="left", padx=6)
        self.combo.bind("<<ComboboxSelected>>", lambda _e: self.target_changed())
        tk.Button(top, text="✕", width=2, command=self.destroy).pack(side="right")
        self.orig = tk.Label(body, text=self._short(text), anchor="w", justify="left", wraplength=420, font=("Segoe UI", 9))
        self.orig.pack(fill="x", pady=(8, 4))
        box = tk.Frame(body)
        box.pack(fill="both", expand=True)
        self.out = tk.Text(box, wrap="word", width=52, height=6, font=("Segoe UI", 11), relief="flat", padx=6, pady=6)
        sb = ttk.Scrollbar(box, command=self.out.yview)
        self.out.configure(yscrollcommand=sb.set, state="disabled")
        sb.pack(side="right", fill="y")
        self.out.pack(side="left", fill="both", expand=True)
        bottom = tk.Frame(body)
        bottom.pack(fill="x", pady=(8, 0))
        self.copy_btn = tk.Button(bottom, text="Copy translation", command=self.copy, state="disabled")
        self.copy_btn.pack(side="left")
        self.status = tk.Label(bottom, text="", font=("Segoe UI", 8), fg="#888888", anchor="w")
        self.status.pack(side="left", padx=8)
        theme.apply_theme_tree(self, self.pal)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.place_near()
        self.run()

    @staticmethod
    def _short(text, n=160):
        text = " ".join(str(text).split())
        return text if len(text) <= n else text[:n - 1].rstrip() + "…"

    def place_near(self):
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if self.where:
            x, y, rw, rh = self.where
            px = min(max(0, int(x)), max(0, sw - w - 10))
            py = int(y + rh + 10)
            if py + h > sh - 40:
                py = max(0, int(y - h - 10))
        else:
            px, py = (sw - w) // 2, (sh - h) // 3
        self.geometry(f"+{px}+{py}")

    def target_changed(self):
        if self.on_target:
            self.on_target(self.target.get())
        self.run()

    def set_out(self, text):
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.insert("1.0", text)
        self.out.configure(state="disabled")

    def run(self):
        self.token += 1
        token = self.token
        target = te.code_for(self.target.get())
        self.result = ""
        self.copy_btn.configure(state="disabled")
        self.set_out("Translating...")
        self.status.configure(text="")
        box = {}
        fn = type(self).translate_fn

        def work():
            try:
                box["out"] = fn(self.original, target, self.source_code)
            except te.TranslateError as e:
                box["err"] = str(e)
            except Exception as e:                       # noqa: BLE001
                box["err"] = f"Couldn't translate ({e.__class__.__name__})."

        def poll():
            if token != self.token:
                return
            try:
                if not self.winfo_exists():
                    return
                if "out" not in box and "err" not in box:
                    self.after(80, poll)
                    return
                if "err" in box:
                    self.set_out(box["err"])
                    return
                self.result, self.service = box["out"]
                self.set_out(self.result)
                self.copy_btn.configure(state="normal")
                self.status.configure(text=f"via {self.service}" if self.service else "")
            except tk.TclError:
                pass

        threading.Thread(target=work, daemon=True).start()
        self.after(80, poll)

    def copy(self):
        if self.result:
            self.clipboard_clear()
            self.clipboard_append(self.result)
            self.status.configure(text="Copied.")
