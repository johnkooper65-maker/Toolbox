"""The Crash analyser tab of the Minecraft tool: give it a crash report and/or latest.log, get a plain-language guess."""
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from toolbox_app import mc_crash_engine as eng
from toolbox_app.theme import PALETTES


class CrashTab(tk.Frame):
    def __init__(self, parent, themer=None):
        super().__init__(parent)
        self.themer = themer
        self.crash_text = ""
        self.log_text = ""
        self.crash_name = ""
        self.log_name = ""
        self.report = None
        self._job = 0
        self._q = queue.Queue()
        self.pal = PALETTES["light"]

        tk.Label(self, anchor="w", justify="left", wraplength=760, font=("Segoe UI", 10),
                 text="Crashed? Add the crash report (from .minecraft\\crash-reports) and/or latest.log "
                      "(from .minecraft\\logs). I'll look for the usual causes and tell you what to try."
                 ).pack(fill="x", padx=14, pady=(12, 4))

        row = tk.Frame(self)
        row.pack(fill="x", padx=14, pady=(4, 0))
        self.btn_crash = tk.Button(row, text="Add crash report…", command=self.pick_crash)
        self.btn_crash.pack(side="left")
        self.btn_log = tk.Button(row, text="Add latest.log…", command=self.pick_log)
        self.btn_log.pack(side="left", padx=8)
        self.btn_auto = tk.Button(row, text="Find the newest ones for me", command=self.auto_find)
        self.btn_auto.pack(side="left")
        self.btn_paste = tk.Button(row, text="Paste from clipboard", command=self.paste)
        self.btn_paste.pack(side="left", padx=8)
        self.btn_clear = tk.Button(row, text="Clear", command=self.clear)
        self.btn_clear.pack(side="left")
        self.btn_copy = tk.Button(row, text="Copy result", command=self.copy_result, state="disabled")
        self.btn_copy.pack(side="right")

        self.files_lbl = tk.Label(self, anchor="w", justify="left", font=("Segoe UI", 9), fg="#666666",
                                  text="Nothing added yet.")
        self.files_lbl.pack(fill="x", padx=16, pady=(6, 4))

        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self.out = tk.Text(box, wrap="word", font=("Segoe UI", 10), height=16, padx=10, pady=8, state="disabled",
                           borderwidth=1, relief="solid")
        sb = tk.Scrollbar(box, command=self.out.yview)
        self.out.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.out.pack(side="left", fill="both", expand=True)
        self._tags()
        self.show_intro()

    # ---------------------------------------------------------------- look
    def _tags(self):
        o = self.out
        o.tag_configure("top", font=("Segoe UI", 13, "bold"), spacing3=4)
        o.tag_configure("h", font=("Segoe UI", 10, "bold"), spacing1=8)
        o.tag_configure("title", font=("Segoe UI", 11, "bold"), spacing1=10)
        o.tag_configure("fix", lmargin1=18, lmargin2=30)
        o.tag_configure("why", lmargin1=8, lmargin2=8)
        o.tag_configure("evidence", font=("Consolas", 9), lmargin1=8, lmargin2=8)
        o.tag_configure("muted", font=("Segoe UI", 9))
        self.recolor(self.pal)

    def recolor(self, pal):
        self.pal = pal
        o = self.out
        o.tag_configure("top", foreground=pal["accent"])
        o.tag_configure("high", foreground="#d9534f")
        o.tag_configure("medium", foreground="#d98a2b")
        o.tag_configure("low", foreground=pal["muted"])
        o.tag_configure("evidence", foreground=pal["muted"])
        o.tag_configure("muted", foreground=pal["muted"])

    def _write(self, parts):
        o = self.out
        o.configure(state="normal")
        o.delete("1.0", "end")
        for text, *tags in parts:
            o.insert("end", text, tuple(tags))
        o.configure(state="disabled")
        o.yview_moveto(0)

    def show_intro(self):
        self._write([("How to use this\n", "top"),
                     ("1. Press \"Find the newest ones for me\" (it looks in your .minecraft folder), or add the files yourself.\n"
                      "2. Read the most likely cause at the top, then try the steps under it.\n\n", "why"),
                     ("Works for Java Edition crashes (vanilla, Forge, NeoForge, Fabric, Quilt), servers, and the "
                      "hs_err_pid files Java writes when it crashes outright. Your files stay on your PC: nothing is uploaded.\n",
                      "muted")])

    # ---------------------------------------------------------------- loading
    def _read(self, path):
        try:
            return eng.read_text(path)
        except OSError as e:
            messagebox.showinfo("Crash analyser", f"Couldn't read that file: {e}", parent=self)
            return None

    def load_crash(self, path):
        text = self._read(path)
        if text is None:
            return
        self.crash_text, self.crash_name = text, Path(path).name
        self._classify_swap()
        self.analyze()

    def load_log(self, path):
        text = self._read(path)
        if text is None:
            return
        self.log_text, self.log_name = text, Path(path).name
        self.analyze()

    def _classify_swap(self):
        """A latest.log dropped into the crash-report slot (or the other way round) is put where it belongs."""
        t = self.crash_text
        if t and not eng.looks_like_crash_report(t) and not eng.looks_like_hs_err(t) and "[" in t[:200] \
                and ("/INFO]" in t[:4000] or "/WARN]" in t[:4000]):
            self.log_text, self.log_name = t, self.crash_name
            self.crash_text, self.crash_name = "", ""

    def pick_crash(self):
        p = filedialog.askopenfilename(parent=self, title="Choose a crash report",
                                       initialdir=self._start_dir("crash-reports"),
                                       filetypes=[("Crash reports", "*.txt *.log"), ("All files", "*.*")])
        if p:
            self.load_crash(p)

    def pick_log(self):
        p = filedialog.askopenfilename(parent=self, title="Choose latest.log (or another log)",
                                       initialdir=self._start_dir("logs"),
                                       filetypes=[("Logs", "*.log *.txt *.gz"), ("All files", "*.*")])
        if p:
            self.load_log(p)

    def _start_dir(self, sub):
        for d in eng.find_minecraft_dirs():
            if (d / sub).is_dir():
                return str(d / sub)
        return None

    def auto_find(self):
        dirs = eng.find_minecraft_dirs()
        if not dirs:
            messagebox.showinfo("Crash analyser", "I couldn't find a .minecraft folder. Use the buttons to pick the "
                                "files yourself (other launchers keep them in their own instance folder).", parent=self)
            return
        log, crash = eng.newest_files(dirs[0])
        if not log and not crash:
            messagebox.showinfo("Crash analyser", f"No latest.log or crash reports in {dirs[0]}.", parent=self)
            return
        if crash:
            self.crash_text, self.crash_name = self._read(crash) or "", crash.name
        if log:
            self.log_text, self.log_name = self._read(log) or "", log.name
        self.analyze()

    def paste(self):
        try:
            text = self.clipboard_get()
        except tk.TclError:
            messagebox.showinfo("Crash analyser", "There's no text on the clipboard.", parent=self)
            return
        if eng.looks_like_crash_report(text) or eng.looks_like_hs_err(text) or "Exception" in text[:6000] and "/INFO]" not in text[:3000]:
            self.crash_text, self.crash_name = text, "pasted crash report"
        else:
            self.log_text, self.log_name = text, "pasted log"
        self.analyze()

    def clear(self):
        self.crash_text = self.log_text = self.crash_name = self.log_name = ""
        self.report = None
        self.files_lbl.config(text="Nothing added yet.")
        self.btn_copy.config(state="disabled")
        self.show_intro()

    # ---------------------------------------------------------------- analysing
    def analyze(self):
        names = [n for n in (self.crash_name, self.log_name) if n]
        self.files_lbl.config(text="Looking at: " + ", ".join(names) if names else "Nothing added yet.")
        self._job += 1
        job = self._job
        self.report = None
        self._write([("Reading…\n", "muted")])
        crash, log = self.crash_text, self.log_text

        def work():
            try:
                rep = eng.analyze(crash, log)
            except Exception as e:                                       # noqa: BLE001
                rep = e
            self._q.put((job, rep))
        threading.Thread(target=work, daemon=True).start()
        self.after(50, self._poll)

    def _poll(self):
        """Pick up the analysis result on the main thread (Tk can't be touched from the worker)."""
        try:
            if not self.winfo_exists():
                return
            try:
                while True:
                    job, rep = self._q.get_nowait()
                    self._done(job, rep)
            except queue.Empty:
                pass
            if self._job and self.report is None and "Reading" in self.out.get("1.0", "end"):
                self.after(50, self._poll)
        except tk.TclError:
            pass

    def _done(self, job, rep):
        if job != self._job:
            return
        if isinstance(rep, Exception):
            self._write([(f"Something went wrong reading that file: {rep}\n", "high")])
            return
        self.report = rep
        self.render(rep)

    def render(self, rep):
        parts = []
        top = rep.top
        parts.append(("Most likely cause\n", "h"))
        parts.append((((top.title if top else "I couldn't pin down a clear cause") + "\n"), "top"))
        if top:
            parts.append((top.why + "\n", "why"))
            for fx in top.fixes:
                parts.append(("•  " + fx + "\n", "fix"))
        if rep.suspects:
            parts.append(("\nMods named in the error\n", "h"))
            parts.append((", ".join(f"{n}" + (f" (x{c})" if c > 1 else "") for n, c in rep.suspects[:8]) + "\n", "why"))
            parts.append(("The first one is the most likely to be involved; updating it or removing it is the "
                          "usual first test.\n", "muted"))
        others = rep.findings[1:]
        if others:
            parts.append(("\nOther things I noticed\n", "h"))
            for f in others:
                parts.append((f"{f.title}", "title", f.severity))
                parts.append((f"   [{f.severity}]\n", "muted"))
                parts.append((f.why + "\n", "why"))
                for fx in f.fixes[:3]:
                    parts.append(("•  " + fx + "\n", "fix"))
        if top and top.evidence:
            parts.append(("\nWhere I saw it\n", "h"))
            parts.append((top.evidence + "\n", "evidence"))
        if rep.facts:
            parts.append(("\nWhat I could read from the files\n", "h"))
            for k, v in rep.facts.items():
                parts.append((f"{k}: ", "muted"))
                parts.append((f"{v}\n", "why"))
        for n in rep.notes:
            parts.append(("\n" + n + "\n", "muted"))
        self._write(parts)
        self.btn_copy.config(state="normal")

    def copy_result(self):
        if self.report is None:
            return
        self.clipboard_clear()
        self.clipboard_append(self.report.to_text())
