"""Tutorial tooltips: the first time a tool is opened, a small card points at what is on screen (what the tool is, how to get back,
its tabs) with Next and Skip buttons. Every tool gets them once; "Skip" ends the tour at once, and "Turn tips off" stops them for
every tool (they can be switched on again in Settings > Tools).

A tool can add steps of its own with a method `tip_steps()` that returns [(widget, text)]."""
import os
import re
import tkinter as tk

from toolbox_app import system

SEEN_KEY = "tool_tips_seen"          # ids of the tools whose tour was shown (or skipped)
ON_KEY = "tool_tips_on"              # the switch in Settings > Tools
FORCE = False                        # tests that want tips set this (the other tests leave the cards out, like the start-up window)
MAX_TEXT = 230


def enabled():
    return bool(system.get_setting(ON_KEY, True))


def set_enabled(on):
    system.set_setting(ON_KEY, bool(on))


def seen():
    raw = system.get_setting(SEEN_KEY, [])
    return set(raw) if isinstance(raw, list) else set()


def mark_seen(eid):
    s = seen()
    s.add(str(eid))
    system.set_setting(SEEN_KEY, sorted(s))


def reset_seen():
    system.set_setting(SEEN_KEY, [])


def wanted(eid):
    """Should the tour of this tool be shown now?"""
    if os.environ.get("TOOLBOX_NO_KEYS_WINDOW") and not FORCE:
        return False
    return enabled() and str(eid) not in seen()


def short_text(desc, limit=MAX_TEXT):
    """The start of a tool's description: whole sentences while they fit."""
    desc = re.sub(r"\s+", " ", str(desc or "")).strip()
    if len(desc) <= limit:
        return desc
    out = ""
    for part in re.split(r"(?<=[.!?])\s+", desc):
        if len(out) + len(part) + 1 > limit:
            break
        out = (out + " " + part).strip()
    if out:
        return out
    cut = desc[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(",;:") + "…"


def build_steps(tool, entry, title):
    """[(widget, heading, text)] for this tool."""
    steps = []
    anchor = getattr(tool, "title_label", None) or tool
    desc = short_text((entry or {}).get("desc", ""))
    steps.append((anchor, f"Welcome to {title}", desc or "A tool in Toolbox."))
    bar = getattr(tool, "top_bar", None)
    back = None
    if bar is not None:
        back = next((w for w in bar.winfo_children() if w.winfo_class() == "Button"), None)
    if back is not None:
        steps.append((back, "Going back", "Press Back to menu any time to return to your tiles. What you set up here is remembered."))
    book = getattr(tool, "_tab_notebook", None)
    if book is not None:
        try:
            names = [book.tab(t, "text") for t in book.tabs()]
        except tk.TclError:
            names = []
        if names:
            shown = ", ".join(names[:6]) + ("…" if len(names) > 6 else "")
            steps.append((book, "Tabs", f"This tool has tabs: {shown}. Each one does something different."))
    extra = getattr(tool, "tip_steps", None)
    if callable(extra):
        try:
            for widget, text in extra():
                steps.append((widget, "Tip", text))
        except Exception:                                    # noqa: BLE001 - a tool's own tips must never break opening it
            pass
    return steps


class TipCard:
    """The floating card. It follows the Toolbox window and closes when the tool is left."""
    W = 320

    def __init__(self, app, tool, eid, steps):
        self.app, self.tool, self.eid, self.steps = app, tool, eid, steps
        self.i = 0
        self.top = None
        self.job = None
        self.closed = False
        self.root = app.root
        self._conf = self.root.bind("<Configure>", self._follow, add="+")
        self.show()
        self._watch()

    # ---- drawing
    def show(self):
        if self.top is not None:
            self.top.destroy()
        widget, heading, text = self.steps[self.i]
        pal = getattr(self.app, "pal", None) or {}
        bg = pal.get("surface", "#2b2f3a")
        fg = pal.get("fg", "#f0f0f0")
        muted = pal.get("muted", "#9aa0aa")
        accent = pal.get("accent", "#4c8dff")
        top = self.top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        top.transient(self.root)
        try:
            top.attributes("-topmost", False)
        except tk.TclError:
            pass
        top.configure(bg=accent)
        card = tk.Frame(top, bg=bg)
        card.pack(padx=2, pady=2, fill="both", expand=True)
        head = tk.Frame(card, bg=bg)
        head.pack(fill="x", padx=12, pady=(10, 0))
        tk.Label(head, text=heading, bg=bg, fg=fg, font=("Segoe UI", 11, "bold"), anchor="w").pack(side="left")
        tk.Label(head, text=f"{self.i + 1}/{len(self.steps)}", bg=bg, fg=muted, font=("Segoe UI", 9)).pack(side="right")
        tk.Label(card, text=text, bg=bg, fg=fg, font=("Segoe UI", 10), wraplength=self.W - 30, justify="left", anchor="w").pack(
            fill="x", padx=12, pady=(4, 8))
        row = tk.Frame(card, bg=bg)
        row.pack(fill="x", padx=12, pady=(0, 10))
        last = self.i == len(self.steps) - 1
        self.next_btn = tk.Button(row, text="Got it" if last else "Next", command=self.next, padx=10)
        self.next_btn.pack(side="right")
        self.skip_btn = tk.Button(row, text="Skip", command=self.skip, padx=10)
        self.skip_btn.pack(side="right", padx=(0, 6))
        off = tk.Label(row, text="Turn tips off", bg=bg, fg=muted, font=("Segoe UI", 9, "underline"), cursor="hand2")
        off.pack(side="left")
        off.bind("<Button-1>", lambda e: self.turn_off())
        try:
            from toolbox_app.theme import _style_button
            for b in (self.next_btn, self.skip_btn):
                _style_button(b, pal)
        except Exception:                                    # noqa: BLE001 - plain buttons are fine
            pass
        top.update_idletasks()
        self.place()
        top.lift()

    def place(self):
        if self.top is None:
            return
        widget = self.steps[self.i][0]
        try:
            self.root.update_idletasks()
            wx, wy, ww, wh = widget.winfo_rootx(), widget.winfo_rooty(), widget.winfo_width(), widget.winfo_height()
            cw, ch = self.top.winfo_reqwidth(), self.top.winfo_reqheight()
            rx, ry, rw, rh = self.root.winfo_rootx(), self.root.winfo_rooty(), self.root.winfo_width(), self.root.winfo_height()
            x = min(max(rx + 6, wx), rx + rw - cw - 6)
            y = wy + wh + 8
            if y + ch > ry + rh - 6:                               # no room below: above it
                y = max(ry + 6, wy - ch - 8)
            self.top.geometry(f"+{int(x)}+{int(y)}")
        except tk.TclError:
            pass

    def _follow(self, event=None):
        if event is not None and event.widget is not self.root:
            return
        self.place()

    # ---- buttons
    def next(self):
        if self.i + 1 < len(self.steps):
            self.i += 1
            self.show()
        else:
            self.finish()

    def skip(self):
        self.finish()

    def turn_off(self):
        set_enabled(False)
        self.finish()

    def finish(self):
        if self.closed:
            return
        self.closed = True
        mark_seen(self.eid)
        self.close()

    def close(self):
        self.closed = True
        try:
            if self.job is not None:
                self.root.after_cancel(self.job)
            if self._conf:
                self.root.unbind("<Configure>", self._conf)
        except tk.TclError:
            pass
        self.job = None
        if self.top is not None:
            try:
                self.top.destroy()
            except tk.TclError:
                pass
            self.top = None
        if getattr(self.app, "tip_card", None) is self:
            self.app.tip_card = None

    def _watch(self):
        """The tool was left (or closed): the card goes away. The tour counts as seen; it was in front of the person."""
        self.job = None
        if self.closed:
            return
        gone = not getattr(self.tool, "alive", True) or getattr(self.app, "tool", None) is not self.tool
        try:
            gone = gone or not self.tool.winfo_exists()
        except tk.TclError:
            gone = True
        if gone:
            self.finish()
            return
        try:
            self.job = self.root.after(500, self._watch)
        except tk.TclError:
            pass


def maybe_show(app, tool, entry, eid, title):
    """Called when a tool was just opened: starts the tour when it is the first time. Returns the card or None."""
    if not wanted(eid):
        return None
    secrets = getattr(app, "secrets", None)
    if secrets is not None and secrets.busy():
        return None
    old = getattr(app, "tip_card", None)
    if old is not None:
        old.close()
    steps = build_steps(tool, entry, title)
    steps = [s for s in steps if s[0] is not None]
    if not steps:
        return None
    app.tip_card = TipCard(app, tool, eid, steps)
    return app.tip_card
