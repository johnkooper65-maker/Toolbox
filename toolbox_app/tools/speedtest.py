"""Speed test: measures ping, download and upload against speedtest.net (Ookla), or Cloudflare if that is unreachable.
It is the 'Speed test' tab of Network Tools (it used to be a tool of its own)."""
import math
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from toolbox_app import resizer
from toolbox_app import speedtest_engine as se
from toolbox_app.core import load_config, log_error, save_config

SETTINGS_KEY = "speedtest"
HISTORY_MAX = 30
GAUGE_W, GAUGE_H = 360, 215
STEPS = (10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000)
PHASE_TEXT = {"idle": "Ready", "server": "Finding the best server...", "ping": "Measuring ping...",
              "download": "Testing download...", "upload": "Testing upload...", "done": "Done"}


def gauge_max(mbps):
    """The top of the gauge scale: the first round number that fits the speed."""
    for s in STEPS:
        if (mbps or 0) <= s * 0.96:
            return s
    return STEPS[-1]


def _card(parent):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", padx=10, pady=(10, 0))
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=14, pady=12)
    return inner


class SpeedTestTab(tk.Frame):
    """Own frame with its own message queue so it can live inside another tool's notebook."""
    TITLE = "Speed Test"
    runner = staticmethod(se.run)           # replaced in tests so no real network is needed

    def __init__(self, parent):
        super().__init__(parent)
        self.q = queue.Queue()
        self.alive = True
        self.keep_alive = False             # the tool that holds this tab sets it when it stays open in the background
        self._after_id = None
        self.body = self
        cfg = load_config().get(SETTINGS_KEY, {})
        cfg = cfg if isinstance(cfg, dict) else {}
        self.unit = cfg.get("unit") if cfg.get("unit") in se.UNITS else "Mbps"
        hist = cfg.get("history")
        self.history = [h for h in hist if isinstance(h, dict)][-HISTORY_MAX:] if isinstance(hist, list) else []
        self.running = False
        self.phase = "idle"
        self.current = 0.0                  # the speed the needle shows (Mbps)
        self.target = 0.0
        self.scale = 100
        self.result = None
        self.pal = None
        self.thread_cancel = None
        self._anim = None
        body = self.body

        top = _card(body)
        self.canvas = tk.Canvas(top, width=GAUGE_W, height=GAUGE_H, highlightthickness=0)
        self.canvas.pack()
        self.phase_label = tk.Label(top, text=PHASE_TEXT["idle"], font=("Segoe UI", 11))
        self.phase_label.pack(pady=(4, 0))
        self.progress = ttk.Progressbar(top, mode="determinate", maximum=100, length=GAUGE_W)
        self.progress.pack(pady=(6, 0))
        row = tk.Frame(top)
        row.pack(pady=(10, 0))
        self.start_btn = tk.Button(row, text="Start test", width=14, command=self.toggle)
        self.start_btn.pack(side="left")
        tk.Label(row, text="  Show speed in:").pack(side="left")
        self.unit_var = tk.StringVar(value=self.unit)
        self.unit_box = ttk.Combobox(row, textvariable=self.unit_var, values=list(se.UNITS), state="readonly", width=7)
        self.unit_box.pack(side="left", padx=6)
        self.unit_box.bind("<<ComboboxSelected>>", lambda e: self.set_unit(self.unit_var.get()))

        res = _card(body)
        grid = tk.Frame(res)
        grid.pack(fill="x")
        self.value_labels = {}
        for col, (key, text) in enumerate((("download", "Download"), ("upload", "Upload"), ("ping", "Ping"),
                                           ("jitter", "Jitter"))):
            grid.columnconfigure(col, weight=1)
            box = tk.Frame(grid)
            box.grid(row=0, column=col, sticky="ew")
            tk.Label(box, text=text, fg="#888888").pack()
            lab = tk.Label(box, text="-", font=("Segoe UI", 16, "bold"))
            lab.pack()
            self.value_labels[key] = lab
        self.server_label = tk.Label(res, text="", fg="#888888", wraplength=480, justify="center")
        self.server_label.pack(pady=(8, 0))
        self.verdict_label = tk.Label(res, text="", wraplength=480, justify="center")
        self.verdict_label.pack()

        hcard = _card(body)
        head = tk.Frame(hcard)
        head.pack(fill="x")
        tk.Label(head, text="Earlier tests", font=("Segoe UI", 11, "bold")).pack(side="left")
        tk.Button(head, text="Clear history", command=self.clear_history).pack(side="right")
        self.tree = ttk.Treeview(hcard, columns=("when", "down", "up", "ping", "via"), show="headings", height=6)
        for col, text, w in (("when", "When", 140), ("down", "Download", 90), ("up", "Upload", 90),
                             ("ping", "Ping", 70), ("via", "Via", 130)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor="center")
        self.tree.pack(fill="x", pady=(8, 0))
        resizer.make_resizable(self.tree, key="speedtest.history", min_size=(200, 80))
        self.main_cards = []
        self.fill_history()
        self.draw()
        self.start_polling()

    # ---------------------------------------------------------------- the little a tab needs on its own
    def start_polling(self):
        self._after_id = self.after(100, self._poll)

    def _poll(self):
        if not self.alive:
            return
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                break
            try:
                self.handle_message(msg)
            except Exception:                                  # noqa: BLE001 - one bad message must not stop the tab
                log_error()
        try:
            self._after_id = self.after(100, self._poll)
        except tk.TclError:
            pass

    def post(self, *msg):
        self.q.put(msg)

    def background(self, work, done):
        """Run work() in a thread; done(result, error) is called on the window's thread (not when the tab is gone)."""
        box = {}

        def runner():
            try:
                box["result"] = work()
            except Exception as e:                             # noqa: BLE001 - handed to done()
                box["error"] = e
            box["finished"] = True

        threading.Thread(target=runner, daemon=True).start()

        def poll():
            try:
                if not box.get("finished"):
                    if self.alive:
                        self.after(25, poll)
                    return
                if not self.alive or not self.winfo_exists():
                    return
                done(box.get("result"), box.get("error"))
            except tk.TclError:
                pass
            except Exception:                                  # noqa: BLE001 - never let a callback kill the loop
                log_error()

        self.after(25, poll)

    # ---------------------------------------------------------------- the gauge
    def set_unit(self, unit):
        if unit not in se.UNITS:
            return
        self.unit = unit
        self.unit_var.set(unit)
        self.refresh_values()
        self.fill_history()
        self.draw()
        self.save()

    def _colors(self):
        p = self.pal or {}
        return {"bg": p.get("surface", "#2b2b2b"), "fg": p.get("fg", "#eeeeee"), "muted": p.get("muted", "#888888"),
                "accent": p.get("accent", "#3b82f6")}

    def draw(self):
        c = self.canvas
        col = self._colors()
        c.delete("all")
        c.configure(bg=col["bg"])
        cx, cy, r = GAUGE_W / 2, GAUGE_H - 40, 135
        c.create_arc(cx - r, cy - r, cx + r, cy + r, start=0, extent=180, style="arc", width=16, outline=col["muted"])
        frac = max(0.0, min(1.0, self.current / float(self.scale)))
        if frac > 0.002:
            c.create_arc(cx - r, cy - r, cx + r, cy + r, start=180, extent=-180 * frac, style="arc", width=16,
                         outline=col["accent"])
        for k in range(5):                                  # scale marks, in the chosen unit
            v = self.scale * k / 4
            ang = math.pi * (1 - k / 4)
            x0, y0 = cx + (r + 14) * math.cos(ang), cy - (r + 14) * math.sin(ang)
            shown = se.convert(v, self.unit)
            txt = f"{shown:g}" if shown < 100 else f"{shown:.0f}"
            c.create_text(x0, y0, text=txt, fill=col["muted"], font=("Segoe UI", 8))
        ang = math.pi * (1 - frac)
        nx, ny = cx + (r - 30) * math.cos(ang), cy - (r - 30) * math.sin(ang)
        c.create_line(cx, cy, nx, ny, fill=col["fg"], width=4, capstyle="round")
        c.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, fill=col["fg"], outline="")
        c.create_text(cx, cy + 26, text=se.fmt(self.current, self.unit) + "  " + self.unit, fill=col["fg"],
                      font=("Segoe UI", 18, "bold"))

    def _animate(self):
        """Move the needle a bit closer to its target; keeps going until it gets there."""
        self._anim = None
        if not self.alive:
            return
        diff = self.target - self.current
        if abs(diff) < 0.05:
            self.current = self.target
        else:
            self.current += diff * 0.25
            self._anim = self.after(30, self._animate)
        self.draw()

    def move_needle(self, mbps):
        self.target = max(0.0, float(mbps or 0.0))
        self.scale = max(gauge_max(self.target), self.scale if self.running and self.phase in ("download", "upload")
                         else 0) if self.target else self.scale
        if self._anim is None:
            self._anim = self.after(1, self._animate)

    # ---------------------------------------------------------------- running
    def toggle(self):
        if self.running:
            self.stop()
        else:
            self.start()

    def start(self):
        if self.running or not self.alive:
            return False
        self.running = True
        self.result = None
        self.scale = 100
        self.current = self.target = 0.0
        self.thread_cancel = threading.Event()
        for lab in self.value_labels.values():
            lab.config(text="-")
        self.server_label.config(text="")
        self.verdict_label.config(text="")
        self.start_btn.config(text="Stop")
        self.unit_box.config(state="disabled")
        cancel = self.thread_cancel

        def progress(phase, frac, mbps):
            self.post("progress", phase, frac, mbps)

        def work():
            return type(self).runner(progress, cancel)

        def done(result, error):
            self.finish(result, error, cancel)

        self.background(work, done)
        self.draw()
        return True

    def stop(self):
        if self.running and self.thread_cancel is not None:
            self.thread_cancel.set()
            self.phase_label.config(text="Stopping...")

    def handle_message(self, msg):
        if msg[0] != "progress" or not self.running:
            return
        _kind, phase, frac, mbps = msg
        self.phase = phase
        self.phase_label.config(text=PHASE_TEXT.get(phase, ""))
        total = {"server": 0, "ping": 10, "download": 10 + 45 * frac, "upload": 55 + 45 * frac}
        if phase == "ping":
            val = 10
        else:
            val = total.get(phase, 0)
        self.progress.config(value=min(100, val))
        if phase in ("download", "upload"):
            if frac == 0.0:
                self.scale = 100
            if mbps is not None:
                self.scale = max(self.scale, gauge_max(mbps))
                self.move_needle(mbps)
                self.value_labels[phase].config(text=se.fmt(mbps, self.unit))
        elif phase == "ping":
            self.move_needle(0)

    def finish(self, result, error, cancel):
        self.running = False
        self.start_btn.config(text="Start test")
        self.unit_box.config(state="readonly")
        self.progress.config(value=0)
        self.phase = "idle"
        if error is not None:
            self.phase_label.config(text=PHASE_TEXT["idle"])
            self.move_needle(0)
            if isinstance(error, se.Cancelled) or cancel.is_set():
                self.verdict_label.config(text="Stopped.")
            else:
                msg = str(error) if isinstance(error, se.SpeedError) else "The speed test could not be completed."
                self.verdict_label.config(text=msg)
            return
        self.result = result
        self.phase_label.config(text=PHASE_TEXT["done"])
        self.move_needle(result.get("download_mbps") or 0)
        self.scale = gauge_max(result.get("download_mbps") or 0)
        self.refresh_values()
        entry = {"time": result.get("time") or time.time(), "download_mbps": round(result["download_mbps"], 2),
                 "upload_mbps": round(result["upload_mbps"], 2), "ping": round(result.get("ping") or 0.0, 1),
                 "provider": result.get("provider", "")}
        self.history.append(entry)
        self.history = self.history[-HISTORY_MAX:]
        self.fill_history()
        self.save()

    def refresh_values(self):
        r = self.result
        if not r:
            return
        self.value_labels["download"].config(text=se.fmt(r["download_mbps"], self.unit))
        self.value_labels["upload"].config(text=se.fmt(r["upload_mbps"], self.unit))
        self.value_labels["ping"].config(text=f"{r['ping']:.0f} ms" if r.get("ping") is not None else "-")
        self.value_labels["jitter"].config(text=f"{r['jitter']:.0f} ms" if r.get("jitter") is not None else "-")
        bits = [r.get("provider", "")]
        if r.get("server"):
            bits.append(r["server"] + (f" ({r['sponsor']})" if r.get("sponsor") else ""))
        self.server_label.config(text="  •  ".join(b for b in bits if b))
        text = se.rate(r["download_mbps"])
        if r.get("note"):
            text += "\n" + r["note"]
        self.verdict_label.config(text=text)

    # ---------------------------------------------------------------- history
    def fill_history(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for h in reversed(self.history):
            try:
                when = time.strftime("%d %b %H:%M", time.localtime(float(h.get("time", 0))))
                self.tree.insert("", "end", values=(when, f"{se.fmt(h.get('download_mbps'), self.unit)} {self.unit}",
                                                    f"{se.fmt(h.get('upload_mbps'), self.unit)} {self.unit}",
                                                    f"{float(h.get('ping', 0)):.0f} ms", h.get("provider", "")))
            except (TypeError, ValueError, OverflowError, OSError):
                continue

    def clear_history(self):
        if not self.history:
            return False
        if not messagebox.askyesno("Speed Test", "Clear the list of earlier tests?", parent=self):
            return False
        self.history = []
        self.fill_history()
        self.save()
        return True

    def save(self):
        try:
            save_config({SETTINGS_KEY: {"unit": self.unit, "history": self.history}})
        except Exception:                                   # noqa: BLE001
            pass

    def apply_theme_extras(self, pal):
        self.pal = pal
        self.draw()

    def leave(self):
        """The tool holding this tab is left: a test in progress stops, unless the tool stays open in the background."""
        if self.running and not self.keep_alive:
            self.stop()

    def destroy(self):
        self.alive = False
        if self.thread_cancel is not None:
            self.thread_cancel.set()
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
        if self._anim:
            try:
                self.after_cancel(self._anim)
            except tk.TclError:
                pass
        super().destroy()
