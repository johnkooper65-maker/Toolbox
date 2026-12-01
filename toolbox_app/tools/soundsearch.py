"""'Find sounds online': search a free library of sound effects and add the ones you like to the soundboard."""
import shutil
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from toolbox_app import sfx_engine as sfx
from toolbox_app import soundboard_engine as se

MUTED = "#666666"
BAD = "#b42318"
GOOD = "#16a34a"
PREVIEW_ID = "online-preview"


def _mmss(seconds):
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


class SoundSearchWindow(tk.Toplevel):
    """`tool` is the Soundboard: it adds the sounds (start_adding with 'sfx' jobs) and owns the mixer used for the preview."""

    def __init__(self, tool, search=None):
        super().__init__(tool.winfo_toplevel())
        self.tool, self._search = tool, search
        self.title("Find sounds online")
        self.transient(tool.winfo_toplevel())
        self.geometry("720x520")
        self.minsize(560, 380)
        self.results, self.total, self.page, self.query = [], 0, 1, ""
        self._busy = False
        self._build()
        tool._theme(self)
        self.entry.focus_set()

    def _build(self):
        top = tk.Frame(self)
        top.pack(fill="x", padx=12, pady=(12, 0))
        tk.Label(top, text="Find sounds online", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
        tk.Label(top, text=sfx.LICENSE_INFO, fg=MUTED, anchor="w", justify="left", wraplength=680,
                 font=("Segoe UI", 9)).pack(fill="x", pady=(2, 8))
        row = tk.Frame(top)
        row.pack(fill="x")
        self.var = tk.StringVar()
        self.entry = tk.Entry(row, textvariable=self.var, font=("Segoe UI", 11))
        self.entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.entry.bind("<Return>", lambda e: self.run_search())
        self.search_btn = tk.Button(row, text="Search", width=9, font=("Segoe UI", 10, "bold"), command=self.run_search)
        self.search_btn.pack(side="left", padx=(8, 0))

        mid = tk.Frame(self)
        mid.pack(fill="both", expand=True, padx=12, pady=(10, 0))
        cols = ("title", "by", "length", "license")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="extended", height=10)
        for c, text, w in (("title", "Sound", 330), ("by", "By", 150), ("length", "Length", 60), ("license", "License", 90)):
            self.tree.heading(c, text=text)
            self.tree.column(c, width=w, anchor="w" if c in ("title", "by") else "center", stretch=(c == "title"))
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._buttons())
        self.tree.bind("<Double-1>", lambda e: self.add_selected())

        bot = tk.Frame(self)
        bot.pack(fill="x", padx=12, pady=10)
        self.listen_btn = tk.Button(bot, text="Listen", padx=10, command=self.listen)
        self.listen_btn.pack(side="left")
        self.add_btn = tk.Button(bot, text="Add to soundboard", padx=10, font=("Segoe UI", 10, "bold"), command=self.add_selected)
        self.add_btn.pack(side="left", padx=(8, 0))
        self.prev_btn = tk.Button(bot, text="< Previous", command=lambda: self.go(-1))
        self.next_btn = tk.Button(bot, text="Next >", command=lambda: self.go(1))
        self.next_btn.pack(side="right")
        self.prev_btn.pack(side="right", padx=(0, 6))
        self.msg = tk.Label(self, text="Search for a sound: door slam, laugh, explosion, applause...", fg=MUTED, anchor="w",
                            justify="left", wraplength=680)
        self.msg.pack(fill="x", padx=12, pady=(0, 10))
        self._buttons()

    # ------------------------------------------------------------------ state
    def _buttons(self):
        sel = bool(self.tree.selection())
        self.listen_btn.config(state="normal" if sel and not self._busy else "disabled")
        self.add_btn.config(state="normal" if sel and not self._busy else "disabled")
        self.prev_btn.config(state="normal" if self.page > 1 and not self._busy else "disabled")
        more = self.page * sfx.PAGE_SIZE < self.total
        self.next_btn.config(state="normal" if more and not self._busy else "disabled")
        self.search_btn.config(state="disabled" if self._busy else "normal")

    def _say(self, text, color=MUTED):
        self.msg.config(text=text, fg=color)

    def chosen(self):
        idx = [int(i) for i in self.tree.selection()]
        return [self.results[i] for i in idx if 0 <= i < len(self.results)]

    # ------------------------------------------------------------------ searching
    def run_search(self):
        self.query = self.var.get().strip()
        self.page = 1
        self._load()

    def go(self, step):
        self.page = max(1, self.page + step)
        self._load()

    def _load(self):
        if self._busy:
            return
        self._busy = True
        self._buttons()
        self._say("Searching...")
        q, page = self.query, self.page

        def work():
            return (self._search or sfx.search)(q, page)

        def done(res, err):
            self._busy = False
            if not self.winfo_exists():
                return
            if err is not None:
                self.results, self.total = [], 0
                self.tree.delete(*self.tree.get_children())
                self._say(str(err) if isinstance(err, sfx.SfxError) else f"Something went wrong: {err}", BAD)
                self._buttons()
                return
            self.results, self.total = res
            self.tree.delete(*self.tree.get_children())
            for i, s in enumerate(self.results):
                self.tree.insert("", "end", iid=str(i), values=(s.title, s.creator, _mmss(s.seconds) if s.seconds else "", s.license))
            if self.results:
                self._say(f"{self.total} sounds found. Page {self.page}. Select one or more, then Listen or Add to soundboard.")
            else:
                self._say("Nothing found for that. Try other words (English works best).")
            self._buttons()

        self.tool.background(work, done)

    # ------------------------------------------------------------------ listening and adding
    def listen(self):
        sounds = self.chosen()
        if not sounds:
            return
        mixer = getattr(self.tool, "mixer", None)
        if mixer is None:
            self._say("Pick an output at the top of the soundboard first (or your headphones), then Listen can play it.", BAD)
            return
        s = sounds[0]
        self._busy = True
        self._buttons()
        self._say(f"Getting \"{s.title}\"...")

        def work():
            tmp = Path(tempfile.mkdtemp(prefix="toolbox_sfx_"))
            try:
                src = sfx.download(s.url, tmp)
                wav = tmp / "preview.wav"
                se.convert_to_wav(src, wav, max_seconds=30)
                return se.read_wav(wav)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        def done(samples, err):
            self._busy = False
            if not self.winfo_exists():
                return
            self._buttons()
            if err is not None:
                self._say(str(err), BAD)
                return
            m = getattr(self.tool, "mixer", None)
            if m is None:
                self._say("The output was closed.", BAD)
                return
            m.play(PREVIEW_ID, samples, 1.0)
            self._say(f"Playing \"{s.title}\".", GOOD)

        self.tool.background(work, done)

    def add_selected(self):
        sounds = self.chosen()
        if not sounds or self._busy:
            return
        if getattr(self.tool, "adding", False):
            self._say("The soundboard is still adding something. Try again in a moment.", BAD)
            return
        jobs = []
        for s in sounds:
            self.tool.sfx_meta[s.url] = (s.title, s.landing or s.url)
            jobs.append(("sfx", s.url))
        self.tool.start_adding(jobs)
        self._say(f"Adding {len(jobs)} sound{'s' if len(jobs) != 1 else ''} to the soundboard (see the message there).", GOOD)
