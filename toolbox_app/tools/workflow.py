"""Workflow: build chains of steps (blocks) that work on files, by dragging blocks onto a canvas and connecting them.

Left: all the blocks with a search box (click one, or drag it onto the canvas). Middle: the canvas - drag blocks around,
drag from a block's round exit to another block to connect them, click a "+" to add the next block. Right: the
workflow's name, on/off switch and Publish button, and the settings of the block you picked. Below: Run / Dry run, zoom and
the run log. The engine is workflow_engine.py; published workflows run in the background (workflow_runtime.py)."""
import copy
import json
import math
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

from toolbox_app import dpi, notify, resizer
from toolbox_app import theme
from toolbox_app import workflow_engine as we
from toolbox_app.core import BaseTool, bind_delete
from toolbox_app.menu import popup, themed_menu
from toolbox_app.theme import PALETTES, ToggleSwitch

NODE_W, NODE_H, HDR = 196, 70, 24


def clip_lines(text, measure, max_width, max_lines):
    """`text` as at most `max_lines` lines that each fit `max_width` (measure(str) -> pixels): words wrap, and what does not fit is
    cut off with an ellipsis, so a long description can never run out of its box."""
    words = str(text or "").split()
    lines, cur = [], ""
    for i, w in enumerate(words):
        trial = (cur + " " + w).strip()
        if measure(trial) <= max_width:
            cur = trial
            continue
        if cur:
            lines.append(cur)
            cur = ""
        while measure(w) > max_width and len(w) > 1:        # one word longer than the box: break it
            k = len(w)
            while k > 1 and measure(w[:k]) > max_width:
                k -= 1
            lines.append(w[:k])
            w = w[k:]
        cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and measure(last + "\u2026") > max_width:
            last = last[:-1].rstrip()
        lines[-1] = last + "\u2026"
    return lines


def plus_sign(c, cx, cy, size, color, width, tags):
    """A "+" drawn as two lines, so it is exactly in the middle of its circle (a letter sits a little low or high, depending on the font)."""
    c.create_line(cx - size, cy, cx + size, cy, fill=color, width=width, capstyle="round", tags=tags)
    c.create_line(cx, cy - size, cx, cy + size, fill=color, width=width, capstyle="round", tags=tags)
PORT_R = 6.5
GRID = 24
ZOOM_MIN, ZOOM_MAX = 0.3, 2.5
UNDO_MAX = 40
STATE_COLORS = {"running": "#facc15", "done": "#22c55e", "error": "#ef4444"}


class _Badge(tk.Canvas):
    """A small coloured square with a symbol (keeps its own colour when the theme changes)."""
    _own_bg = True

    def __init__(self, parent, glyph, color, size=30, bg="#ffffff"):
        super().__init__(parent, width=size, height=size, bd=0, highlightthickness=0, bg=bg)
        self.glyph, self.color, self.size = glyph, color, size
        self._draw()

    def recolor(self, pal):
        pass

    def _draw(self):
        s = self.size
        self.delete("all")
        pts = [4, 0, 4, 0, s - 4, 0, s - 4, 0, s, 0, s, 4, s, s - 4, s, s - 4, s, s, s - 4, s, s - 4, s, 4, s, 4, s, 0, s, 0, s - 4, 0, 4, 0, 0]
        self.create_polygon(pts, smooth=True, fill=self.color, outline=self.color)
        self.create_text(s / 2, s / 2, text=self.glyph, fill="#ffffff", font=("Segoe UI Symbol", max(8, s // 2 - 1), "bold"))


class _GraphCanvas(tk.Canvas):
    _own_bg = True

    def recolor(self, pal):
        self.configure(bg=theme.mix(pal["bg"], pal["fg"], 0.06))

    def scroll_by(self, n):
        return True


class _SideCanvas(tk.Canvas):
    _own_bg = True

    def recolor(self, pal):
        self.configure(bg=pal["bg"])

    def scroll_by(self, n):
        self.yview_scroll(n, "units")
        return True


class WorkflowTool(BaseTool):
    TITLE = "Workflow"

    # tests replace these
    ask_folder = staticmethod(lambda parent, initial="": filedialog.askdirectory(parent=parent, title="Choose a folder", initialdir=initial or None))
    ask_files = staticmethod(lambda parent: filedialog.askopenfilenames(parent=parent, title="Choose files"))
    confirm = staticmethod(lambda title, text, parent: messagebox.askyesno(title, text, parent=parent))
    info = staticmethod(lambda title, text, parent: messagebox.showinfo(title, text, parent=parent))

    def __init__(self, parent, on_back):
        self._font_cache = {}
        super().__init__(parent, on_back)
        self.pal = PALETTES["light"]
        self.workflows = we.load_all()
        if not self.workflows:
            self.workflows = [we.new_workflow("My first workflow")]
            we.save_all(self.workflows)
        self.wf = self.workflows[0]
        self.sel = None
        self.zoom, self.ox, self.oy = 1.0, 40.0, 40.0
        self.drag = None
        self.tile_drag = None
        self.status = {}                    # node id -> "running" / "done" / "error"
        self.undo_stack = []
        self.run_cancel = None
        self.running = False
        self.dry_running = False
        self._save_job = None
        self._pending_open = []
        self._param_vars = []
        self._building = False
        self._plus = {}                     # canvas item -> what a click on it does
        self._rt = None
        self._build()
        self._attach_runtime()
        self.refresh_all()
        self.start_polling()
        self.after(40, self._want_room)
        self.after(350, self.fit)

    def _want_room(self):
        """The editor needs width: make the window wider the first time (never past the screen, never when maximized)."""
        if self.in_workspace:                      # a window on the workspace desktop: the person sizes it
            return
        try:
            top = self.winfo_toplevel()
            if top.state() != "normal":
                return
            sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
            want_w, want_h = min(dpi.px(1240), sw - 60), min(dpi.px(840), sh - 100)
            w, h = top.winfo_width(), top.winfo_height()
            if w < want_w or h < want_h:
                top.geometry(f"{max(w, want_w)}x{max(h, want_h)}")
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ building the window
    def _build(self):
        b = self.body
        top = tk.Frame(b)
        top.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(top, text="Workflow:", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.pick_var = tk.StringVar()
        self.pick = ttk.Combobox(top, textvariable=self.pick_var, state="readonly", width=32)
        self.pick.pack(side="left", padx=(6, 8))
        self.pick.bind("<<ComboboxSelected>>", self._picked)
        self.new_btn = tk.Menubutton(top, text="+ New  ▾", relief="flat", padx=10, pady=3, cursor="hand2")
        self.new_menu = tk.Menu(self.new_btn, tearoff=0)
        self.new_btn.configure(menu=self.new_menu)
        self.new_btn.pack(side="left", padx=(0, 4))
        tk.Button(top, text="Duplicate", command=self.duplicate_workflow).pack(side="left", padx=(0, 4))
        tk.Button(top, text="Delete", command=self.delete_workflow).pack(side="left")
        self.count_label = tk.Label(top, text="", fg="#666666", font=("Segoe UI", 9))
        self.count_label.pack(side="right")

        main = tk.Frame(b)
        main.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        # left: the blocks
        side = tk.Frame(main, width=230)
        side.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        side.grid_propagate(False)
        side.rowconfigure(2, weight=1)
        side.columnconfigure(0, weight=1)
        tk.Label(side, text="Blocks", anchor="w", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="we")
        self.search_var = tk.StringVar()
        self.search = tk.Entry(side, textvariable=self.search_var, font=("Segoe UI", 10))
        self.search.grid(row=1, column=0, columnspan=2, sticky="we", pady=(4, 6), ipady=3)
        self.search_var.trace_add("write", lambda *a: self.fill_blocks())
        self.search.bind("<Escape>", lambda e: (self.search_var.set(""), "break")[1])
        self.side_canvas = _SideCanvas(side, highlightthickness=0, bd=0, width=205)
        self.side_sb = ttk.Scrollbar(side, orient="vertical", command=self.side_canvas.yview)
        self.side_canvas.configure(yscrollcommand=self.side_sb.set)
        self.side_canvas.grid(row=2, column=0, sticky="nsew")
        self.side_sb.grid(row=2, column=1, sticky="ns")
        self.side_inner = tk.Frame(self.side_canvas)
        self._side_win = self.side_canvas.create_window(0, 0, window=self.side_inner, anchor="nw")
        self.side_inner.bind("<Configure>", lambda e: self.side_canvas.configure(scrollregion=self.side_canvas.bbox("all")))
        self.side_canvas.bind("<Configure>", lambda e: self.side_canvas.itemconfigure(self._side_win, width=e.width))
        tk.Label(side, text="Click a block to add it, or drag it onto the canvas.", anchor="w", justify="left", wraplength=210,
                 fg="#666666", font=("Segoe UI", 8)).grid(row=3, column=0, columnspan=2, sticky="we", pady=(4, 0))

        # middle: the canvas
        mid = tk.Frame(main)
        mid.grid(row=0, column=1, sticky="nsew")
        mid.rowconfigure(0, weight=1)
        mid.columnconfigure(0, weight=1)
        self.canvas = _GraphCanvas(mid, width=420, height=420, highlightthickness=0, bd=0, cursor="arrow", takefocus=1)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        c = self.canvas
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<B1-Motion>", self._motion)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<ButtonPress-2>", self._press_pan)
        c.bind("<B2-Motion>", self._motion)
        c.bind("<ButtonRelease-2>", self._release)
        c.bind("<ButtonPress-3>", self._right)
        c.bind("<Configure>", lambda e: self.redraw())
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            c.bind(seq, self._wheel)
        bind_delete(c, self.delete_selected)
        c.bind("<Control-d>", lambda e: self.duplicate_node())
        c.bind("<Control-z>", lambda e: self.undo())

        # right: the workflow and the picked block
        self.props = tk.Frame(main, width=270)
        self.props.grid(row=0, column=2, sticky="ns", padx=(8, 0))
        self.props.grid_propagate(False)
        self._build_props()

        # below: toolbar + log
        bar = tk.Frame(b)
        bar.pack(fill="x", padx=10, pady=(8, 0))
        self.run_btn = tk.Button(bar, text="▶ Run", width=9, font=("Segoe UI", 10, "bold"), command=lambda: self.run(False))
        self.run_btn.pack(side="left")
        self.dry_btn = tk.Button(bar, text="Dry run", width=8, command=lambda: self.run(True))
        self.dry_btn.pack(side="left", padx=(6, 0))
        self.when_btn = tk.Button(bar, text="Run when...", command=self.run_when)
        self.when_btn.pack(side="left", padx=(6, 0))
        self.stop_btn = tk.Button(bar, text="■ Stop", width=7, command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=(6, 12))
        tk.Button(bar, text="−", width=2, command=lambda: self.zoom_by(1 / 1.2)).pack(side="left")
        self.zoom_label = tk.Label(bar, text="100%", width=5)
        self.zoom_label.pack(side="left")
        tk.Button(bar, text="+", width=2, command=lambda: self.zoom_by(1.2)).pack(side="left")
        tk.Button(bar, text="Fit", width=4, command=self.fit).pack(side="left", padx=(6, 0))
        tk.Button(bar, text="Tidy up", command=self.arrange).pack(side="left", padx=(6, 0))
        self.undo_btn = tk.Button(bar, text="Undo", command=self.undo)
        self.undo_btn.pack(side="left", padx=(6, 0))
        self.problem_label = tk.Label(bar, text="", anchor="e", fg="#b45309", font=("Segoe UI", 9))
        self.problem_label.pack(side="right", fill="x", expand=True)

        logbox = tk.Frame(b)
        logbox.pack(fill="x", padx=10, pady=(6, 10))
        self.log = tk.Text(logbox, height=6, wrap="word", state="disabled", font=("Consolas", 9))
        lsb = ttk.Scrollbar(logbox, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=lsb.set)
        self.log.pack(side="left", fill="x", expand=True)
        lsb.pack(side="right", fill="y")
        resizer.make_resizable(self.log, key="workflow.log", min_size=(200, 60))

    def _build_props(self):
        p = self.props
        card = tk.Frame(p)
        card._card = True
        card.pack(fill="x")
        inner = tk.Frame(card)
        inner.pack(fill="x", padx=10, pady=8)
        row = tk.Frame(inner)
        row.pack(fill="x")
        tk.Label(row, text="Status", font=("Segoe UI", 9), fg="#666666").pack(side="left")
        self.status_label = tk.Label(row, text="Draft", font=("Segoe UI", 9, "bold"))
        self.status_label.pack(side="right")
        tk.Label(inner, text="Name", anchor="w", font=("Segoe UI", 9), fg="#666666").pack(fill="x", pady=(6, 0))
        self.name_var = tk.StringVar()
        self.name_entry = tk.Entry(inner, textvariable=self.name_var, font=("Segoe UI", 10))
        self.name_entry.pack(fill="x", ipady=2)
        self.name_var.trace_add("write", lambda *a: self._name_changed())
        row = tk.Frame(inner)
        row.pack(fill="x", pady=(8, 0))
        tk.Label(row, text="Switched on", font=("Segoe UI", 9)).pack(side="left")
        self.enable_switch = ToggleSwitch(row, on=True, command=self._enabled_changed, pal=self.pal)
        self.enable_switch.pack(side="right")
        self.publish_btn = tk.Button(inner, text="Publish", font=("Segoe UI", 10, "bold"), pady=4, command=self.toggle_publish)
        self.publish_btn.pack(fill="x", pady=(8, 0))
        self.last_label = tk.Label(inner, text="", anchor="w", justify="left", wraplength=240, fg="#666666", font=("Segoe UI", 8))
        self.last_label.pack(fill="x", pady=(6, 0))

        card2 = tk.Frame(p)
        card2._card = True
        card2.pack(fill="both", expand=True, pady=(8, 0))
        self.block_box = tk.Frame(card2)
        self.block_box.pack(fill="both", expand=True, padx=10, pady=8)

    # ------------------------------------------------------------------ the blocks list
    def fill_blocks(self):
        for w in self.side_inner.winfo_children():
            w.destroy()
        q = self.search_var.get().strip().lower()
        shown = 0
        for cat, color in we.CATEGORIES:
            blocks = [we.BLOCKS[i] for i in we.ORDER if we.BLOCKS[i]["cat"] == cat and
                      (not q or q in we.BLOCKS[i]["name"].lower() or q in we.BLOCKS[i]["desc"].lower() or q in cat.lower())]
            if not blocks:
                continue
            tk.Label(self.side_inner, text=cat.upper(), anchor="w", font=("Segoe UI", 8, "bold"), fg="#888888").pack(fill="x", pady=(8, 2))
            for bl in blocks:
                shown += 1
                tile = tk.Frame(self.side_inner, cursor="hand2")
                tile._card = True
                tile.pack(fill="x", pady=2)
                inner = tk.Frame(tile, cursor="hand2")
                inner.pack(fill="x", padx=6, pady=5)
                badge = _Badge(inner, bl["glyph"], color, bg=self.pal["surface"])
                badge.pack(side="left")
                txt = tk.Frame(inner, cursor="hand2")
                txt.pack(side="left", fill="x", expand=True, padx=(8, 0))
                n = tk.Label(txt, text=bl["name"], anchor="w", justify="left", font=("Segoe UI", 9, "bold"), cursor="hand2", wraplength=130)
                n.pack(fill="x")
                d = tk.Label(txt, text=bl["desc"], anchor="w", justify="left", fg="#666666", font=("Segoe UI", 8), cursor="hand2", wraplength=130)
                d.pack(fill="x")
                for w in (tile, inner, badge, txt, n, d):
                    w.bind("<ButtonPress-1>", lambda e, i=bl["id"]: self._tile_press(e, i))
                    w.bind("<B1-Motion>", self._tile_motion)
                    w.bind("<ButtonRelease-1>", self._tile_release)
        if not shown:
            tk.Label(self.side_inner, text="No block matches that.", fg="#666666").pack(pady=10)
        try:
            theme.apply_theme_tree(self.side_inner, self.pal)
        except tk.TclError:
            pass
        self.side_canvas.yview_moveto(0)

    def _tile_press(self, e, bid):
        self.tile_drag = {"id": bid, "x": e.x_root, "y": e.y_root, "moved": False}

    def _tile_motion(self, e):
        d = self.tile_drag
        if d and (abs(e.x_root - d["x"]) > 6 or abs(e.y_root - d["y"]) > 6):
            d["moved"] = True
            self.winfo_toplevel().configure(cursor="plus")

    def _tile_release(self, e):
        d, self.tile_drag = self.tile_drag, None
        try:
            self.winfo_toplevel().configure(cursor="")
        except tk.TclError:
            return
        if not d:
            return
        if d["moved"]:
            cx, cy = self.canvas.winfo_rootx(), self.canvas.winfo_rooty()
            x, y = e.x_root - cx, e.y_root - cy
            if 0 <= x <= self.canvas.winfo_width() and 0 <= y <= self.canvas.winfo_height():
                wx, wy = self.to_world(x, y)
                self.add_block(d["id"], wx - NODE_W / 2, wy - NODE_H / 2)
            return
        self.add_block(d["id"])

    # ------------------------------------------------------------------ the picture
    def to_screen(self, x, y):
        return x * self.zoom + self.ox, y * self.zoom + self.oy

    def to_world(self, x, y):
        return (x - self.ox) / self.zoom, (y - self.oy) / self.zoom

    def redraw(self):
        c = self.canvas
        if not c.winfo_exists():
            return
        c.delete("grid")
        w, h = c.winfo_width(), c.winfo_height()
        step = max(6, round(GRID * self.zoom))
        if step < 12:
            step *= 2
        dot = theme.mix(self.pal["bg"], self.pal["fg"], 0.22)
        x0 = int(self.ox % step)
        for y in range(int(self.oy % step), h, step):
            c.create_line(x0, y, w, y, fill=dot, dash=(1, step - 1), tags="grid")
        c.tag_lower("grid")
        self.redraw_graph()

    def _port_pos(self, node, port=None, entrance=False):
        """Screen position of the entrance, or of exit `port`."""
        sx, sy = self.to_screen(node["x"], node["y"])
        z = self.zoom
        if entrance:
            return sx, sy + (HDR + (NODE_H - HDR) / 2) * z
        outs = we.outs_of(node)
        if len(outs) == 1:
            return sx + NODE_W * z, sy + (HDR + (NODE_H - HDR) / 2) * z
        i = outs.index(port) if port in outs else 0
        return sx + NODE_W * z, sy + (HDR + 14 + i * 20) * z

    @staticmethod
    def _round(x0, y0, x1, y1, r, top_only=False):
        if top_only:
            return [x0 + r, y0, x0 + r, y0, x1 - r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1, x1, y1, x0, y1, x0, y1, x0, y0 + r, x0, y0]
        return [x0 + r, y0, x0 + r, y0, x1 - r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y0 + r, x1, y1 - r, x1, y1 - r, x1, y1,
                x1 - r, y1, x1 - r, y1, x0 + r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y1 - r, x0, y0 + r, x0, y0 + r, x0, y0]

    def redraw_graph(self):
        c = self.canvas
        pal = self.pal
        c.delete("g")
        self._plus = {}
        z = self.zoom
        wf = self.wf
        node_by = {n["id"]: n for n in wf["nodes"]}
        line = theme.mix(pal["muted"], pal["fg"], 0.2)
        # connections
        for idx, e in enumerate(wf["edges"]):
            a, b = node_by.get(e["from"]), node_by.get(e["to"])
            if not a or not b:
                continue
            x0, y0 = self._port_pos(a, e["port"])
            x1, y1 = self._port_pos(b, entrance=True)
            dx = max(40 * z, abs(x1 - x0) * 0.5)
            pts = self._bezier(x0, y0, x0 + dx, y0, x1 - dx, y1, x1, y1)
            c.create_line(*pts, fill=line, width=max(2, 2 * z), smooth=False, tags="g")
            mid = (len(pts) // 4) * 2
            mx, my = pts[mid], pts[mid + 1]
            r = max(7, 8 * z)
            c.create_oval(mx - r, my - r, mx + r, my + r, fill=pal["surface"], outline=line, width=1.5, tags=("g", f"eplus:{idx}"))
            plus_sign(c, mx, my, r * 0.45, pal["fg"], max(1.5, 1.6 * z), ("g", f"eplus:{idx}"))
        # blocks
        for n in wf["nodes"]:
            self._draw_node(n)
        # a half-made connection
        d = self.drag
        if d and d["kind"] == "link":
            a = node_by.get(d["src"])
            if a:
                x0, y0 = self._port_pos(a, d["port"])
                x1, y1 = d["at"]
                dx = max(40 * z, abs(x1 - x0) * 0.5)
                c.create_line(*self._bezier(x0, y0, x0 + dx, y0, x1 - dx, y1, x1, y1), fill=pal["accent"], width=max(2, 2 * z), dash=(4, 3), tags="g")
        self.zoom_label.configure(text=f"{round(z * 100)}%")

    @staticmethod
    def _bezier(x0, y0, x1, y1, x2, y2, x3, y3, n=20):
        out = []
        for i in range(n + 1):
            t = i / n
            u = 1 - t
            out.append(u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3)
            out.append(u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3)
        return out

    def _draw_node(self, n):
        c, pal, z = self.canvas, self.pal, self.zoom
        b = we.BLOCKS.get(n["type"])
        sx, sy = self.to_screen(n["x"], n["y"])
        w, h, hdr = NODE_W * z, NODE_H * z, HDR * z
        color = we.CAT_COLOR.get(b["cat"], "#888888") if b else "#888888"
        selected = n["id"] == self.sel
        state = self.status.get(n["id"])
        outline = STATE_COLORS.get(state) or (pal["accent"] if selected else pal["border"])
        width = 3 if (selected or state) else 1.5
        tag = ("g", f"node:{n['id']}")
        r = max(4, 8 * z)
        c.create_polygon(self._round(sx, sy, sx + w, sy + h, r), smooth=True, fill=pal["surface"], outline=outline, width=width, tags=tag)
        c.create_polygon(self._round(sx, sy, sx + w, sy + hdr, r, top_only=True), smooth=True, fill=color, outline=color, tags=tag)
        if z >= 0.5:
            fs = max(7, int(9 * z))
            c.create_text(sx + 10 * z, sy + hdr / 2, text=b["glyph"] if b else "?", anchor="w", fill="#ffffff",
                          font=("Segoe UI Symbol", fs, "bold"), tags=tag)
            title = b["name"] if b else "Unknown block"
            c.create_text(sx + 30 * z, sy + hdr / 2, text=title if len(title) <= 23 else title[:22] + "…", anchor="w", fill="#ffffff",
                          font=("Segoe UI", fs, "bold"), tags=tag)
            sfont = ("Segoe UI", max(7, int(8 * z)))
            f = self._font_cache.get(sfont)
            if f is None:
                f = self._font_cache[sfont] = tkfont.Font(family=sfont[0], size=sfont[1])
            room = h - hdr - 10 * z                                        # the part of the box under the title
            max_lines = max(1, int(room // max(1, f.metrics("linespace"))))
            text = "\n".join(clip_lines(we.summary(n), f.measure, (NODE_W - 36) * z, max_lines))
            c.create_text(sx + 14 * z, sy + hdr + 6 * z, text=text, anchor="nw", fill=pal["muted"], font=sfont, tags=tag)
        bad = [t for nid, t in we.problems(self.wf) if nid == n["id"]]
        if bad:
            c.create_oval(sx + w - 16 * z, sy + 4 * z, sx + w - 4 * z, sy + 16 * z, fill="#ef4444", outline="", tags=tag)
            c.create_text(sx + w - 10 * z, sy + 10 * z, text="!", fill="#ffffff", font=("Segoe UI", max(6, int(8 * z)), "bold"), tags=tag)
        # entrance
        if b and not b["trigger"]:
            px, py = self._port_pos(n, entrance=True)
            pr = max(4, PORT_R * z)
            c.create_oval(px - pr, py - pr, px + pr, py + pr, fill=pal["surface"], outline=pal["muted"], width=2, tags=("g", f"in:{n['id']}"))
        # exits (+ the "+" that adds the next block)
        outs = we.outs_of(n)
        for port in outs:
            px, py = self._port_pos(n, port)
            pr = max(4, PORT_R * z)
            if len(outs) > 1 and z >= 0.5:
                c.create_text(px - 10 * z, py, text=we.OUT_LABELS.get(port, port), anchor="e", fill=pal["muted"], font=("Segoe UI", max(6, int(8 * z))), tags=tag)
            c.create_oval(px - pr, py - pr, px + pr, py + pr, fill=color, outline=pal["surface"], width=2, tags=("g", f"out:{n['id']}:{port}"))
            if not any(e["from"] == n["id"] and e["port"] == port for e in self.wf["edges"]):
                lx = px + max(26 * z, 24)
                c.create_line(px + pr, py, lx - max(7, 9 * z), py, fill=pal["muted"], width=max(1, z), dash=(3, 2), tags="g")
                rr = max(7, 9 * z)
                tg = ("g", f"plus:{n['id']}:{port}")
                c.create_oval(lx - rr, py - rr, lx + rr, py + rr, fill=pal["surface"], outline=pal["accent"], width=2, tags=tg)
                plus_sign(c, lx, py, rr * 0.5, pal["accent"], max(1.8, 2 * z), tg)

    # ------------------------------------------------------------------ hit testing and the mouse
    def _hit(self, x, y):
        c = self.canvas
        for item in reversed(c.find_overlapping(x - 2, y - 2, x + 2, y + 2)):
            for t in c.gettags(item):
                kind, _s, rest = t.partition(":")
                if kind in ("node", "out", "plus", "eplus", "in") and rest:
                    return kind, rest
        return None, None

    def _press(self, e):
        self.canvas.focus_set()
        kind, rest = self._hit(e.x, e.y)
        if kind == "plus":
            nid, _s, port = rest.partition(":")
            self._add_menu(e, lambda bid, nid=nid, port=port: self.add_block(bid, after=(nid, port)))
            return
        if kind == "eplus":
            self._edge_menu(e, int(rest))
            return
        if kind == "out":
            nid, _s, port = rest.partition(":")
            self.drag = {"kind": "link", "src": nid, "port": port, "at": (e.x, e.y)}
            return
        if kind == "node":
            self.select(rest)
            n = we.node_of(self.wf, rest)
            self.drag = {"kind": "move", "id": rest, "from": (e.x, e.y), "pos": (n["x"], n["y"]), "moved": False}
            return
        self.select(None)
        self.drag = {"kind": "pan", "from": (e.x, e.y), "o": (self.ox, self.oy)}
        self.canvas.configure(cursor="fleur")

    def _press_pan(self, e):
        self.drag = {"kind": "pan", "from": (e.x, e.y), "o": (self.ox, self.oy)}
        self.canvas.configure(cursor="fleur")

    def _motion(self, e):
        d = self.drag
        if not d:
            return
        if d["kind"] == "pan":
            self.ox = d["o"][0] + e.x - d["from"][0]
            self.oy = d["o"][1] + e.y - d["from"][1]
            self.redraw()
        elif d["kind"] == "move":
            if not d["moved"]:
                if abs(e.x - d["from"][0]) < 3 and abs(e.y - d["from"][1]) < 3:
                    return
                d["moved"] = True
                self.push_undo()
            n = we.node_of(self.wf, d["id"])
            n["x"] = d["pos"][0] + (e.x - d["from"][0]) / self.zoom
            n["y"] = d["pos"][1] + (e.y - d["from"][1]) / self.zoom
            self.redraw_graph()
        elif d["kind"] == "link":
            d["at"] = (e.x, e.y)
            self.redraw_graph()

    def _release(self, e):
        d, self.drag = self.drag, None
        self.canvas.configure(cursor="arrow")
        if not d:
            return
        if d["kind"] == "move" and d["moved"]:
            self.save_soon()
        elif d["kind"] == "link":
            kind, rest = self._hit(e.x, e.y)
            src = we.node_of(self.wf, d["src"])
            if kind in ("node", "in"):
                self.connect(d["src"], d["port"], rest.partition(":")[0])
            elif kind is None and src is not None:
                px, py = self._port_pos(src, d["port"])
                if math.hypot(e.x - px, e.y - py) > 18:          # let go on an empty spot: pick the next block there
                    self.redraw_graph()
                    self._add_menu(e, lambda bid, d=d, e=e: self.add_block(bid, after=(d["src"], d["port"]), at=self.to_world(e.x, e.y)))
                    return
            self.redraw_graph()

    def _wheel(self, e):
        up = e.num == 4 or getattr(e, "delta", 0) > 0
        self.zoom_by(1.12 if up else 1 / 1.12, e.x, e.y)

    def _right(self, e):
        kind, rest = self._hit(e.x, e.y)
        if kind == "eplus":
            e_idx = int(rest)
            m = themed_menu(self.canvas, self.pal)
            m.add_command(label="Remove this connection", command=lambda: self.remove_edge(e_idx))
            popup(m, e.x_root, e.y_root)
            return
        if kind in ("node", "out", "in"):
            nid = rest.partition(":")[0]
            self.select(nid)
            m = themed_menu(self.canvas, self.pal)
            m.add_command(label="Duplicate", command=self.duplicate_node)
            m.add_command(label="Disconnect everything", command=lambda: self.disconnect(nid))
            m.add_separator()
            m.add_command(label="Delete this block", command=self.delete_selected)
            popup(m, e.x_root, e.y_root)
            return
        self.select(None)
        self._add_menu(e, lambda bid, e=e: self.add_block(bid, at=self.to_world(e.x, e.y)), starts=True)

    # ------------------------------------------------------------------ menus that add blocks
    def _add_menu(self, e, on_pick, starts=False):
        m = themed_menu(self.canvas, self.pal)
        for cat, _color in we.CATEGORIES:
            if cat == "Start" and not starts:
                continue                                     # Start blocks have no entrance, they can't come "after" something
            sub = themed_menu(m, self.pal)
            for bid in (i for i in we.ORDER if we.BLOCKS[i]["cat"] == cat):
                sub.add_command(label=we.BLOCKS[bid]["name"], command=lambda bid=bid: on_pick(bid))
            m.add_cascade(label=cat, menu=sub)
        self._last_menu = m
        popup(m, e.x_root, e.y_root)

    def _edge_menu(self, e, idx):
        def pick(bid):
            if idx >= len(self.wf["edges"]):
                return
            edge = self.wf["edges"][idx]
            a = we.node_of(self.wf, edge["from"])
            b = we.node_of(self.wf, edge["to"])
            if not a or not b:
                return
            self.push_undo()
            node = we.insert_on_edge(self.wf, edge, bid, (a["x"] + b["x"]) / 2, (a["y"] + b["y"]) / 2 + 70)
            self.select(node["id"])
            self.after_change()
        self._add_menu(e, pick)

    # ------------------------------------------------------------------ changing the graph
    def snapshot(self):
        return json.dumps(self.wf)

    def push_undo(self):
        self.undo_stack.append((self.wf["id"], self.snapshot()))
        del self.undo_stack[:-UNDO_MAX]

    def undo(self):
        while self.undo_stack:
            wid, snap = self.undo_stack.pop()
            if wid != self.wf["id"]:
                continue
            wf = we.clean(json.loads(snap))
            self.wf.clear()
            self.wf.update(wf)
            if self.sel and not we.node_of(self.wf, self.sel):
                self.sel = None
            self.after_change(undo=True)
            return True
        return False

    def after_change(self, undo=False):
        self.redraw_graph()
        self.refresh_props()
        self.refresh_problems()
        self.save_soon()

    def free_spot(self, x, y):
        """Move (x, y) down until it doesn't sit on another block."""
        for _ in range(40):
            if not any(abs(n["x"] - x) < NODE_W - 20 and abs(n["y"] - y) < NODE_H - 6 for n in self.wf["nodes"]):
                break
            y += NODE_H + 18
        return x, y

    def add_block(self, bid, x=None, y=None, after=None, at=None):
        """A new block: after an exit (and connected to it), at a position, or next to what is picked / in the middle."""
        if len(self.wf["nodes"]) >= we.MAX_NODES:
            self.info("Workflow", f"A workflow can have {we.MAX_NODES} blocks at most.", self)
            return None
        self.push_undo()
        trigger = we.BLOCKS[bid]["trigger"]
        if after is None and not trigger and self.sel and at is None and x is None:
            src = we.node_of(self.wf, self.sel)
            if src is not None:
                for port in we.outs_of(src):
                    if not any(e["from"] == src["id"] and e["port"] == port for e in self.wf["edges"]):
                        after = (src["id"], port)
                        break
        if after is not None and not trigger:
            src = we.node_of(self.wf, after[0])
            px, py = self._port_pos(src, after[1])
            wx, wy = self.to_world(px, py)
            if at is not None:
                x, y = at[0] - 6, at[1] - NODE_H / 2
            else:
                x, y = wx + 60, wy - (HDR + 14)
        elif x is None:
            if at is not None:
                x, y = at[0], at[1] - NODE_H / 2
            else:
                wx, wy = self.to_world(self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2)
                x, y = wx - NODE_W / 2, wy - NODE_H / 2
        x, y = self.free_spot(x, y)
        node = we.new_node(bid, x, y)
        self.wf["nodes"].append(node)
        if after is not None and not trigger:
            we.add_edge(self.wf, after[0], after[1], node["id"])
        self.sel = node["id"]
        self.after_change()
        return node

    def connect(self, src, port, dst):
        a = we.node_of(self.wf, src)
        if a is None or we.node_of(self.wf, dst) is None:
            return
        self.push_undo()
        err = we.add_edge(self.wf, src, port, dst)
        if err:
            self.undo_stack.pop()
            self.say(err)
            return
        self.after_change()

    def remove_edge(self, idx):
        if 0 <= idx < len(self.wf["edges"]):
            self.push_undo()
            del self.wf["edges"][idx]
            self.after_change()

    def disconnect(self, nid):
        self.push_undo()
        self.wf["edges"] = [e for e in self.wf["edges"] if nid not in (e["from"], e["to"])]
        self.after_change()

    def delete_selected(self):
        if not self.sel:
            return
        self.push_undo()
        we.remove_node(self.wf, self.sel)
        self.sel = None
        self.after_change()

    def duplicate_node(self):
        n = we.node_of(self.wf, self.sel) if self.sel else None
        if n is None or len(self.wf["nodes"]) >= we.MAX_NODES:
            return
        self.push_undo()
        copy_n = copy.deepcopy(n)
        copy_n["id"] = we.new_id()
        copy_n["x"], copy_n["y"] = self.free_spot(n["x"] + 30, n["y"] + NODE_H + 18)
        self.wf["nodes"].append(copy_n)
        self.sel = copy_n["id"]
        self.after_change()

    def select(self, nid):
        if nid == self.sel:
            return
        self.sel = nid
        self.redraw_graph()
        self.refresh_props()

    def arrange(self):
        """Tidy up: columns by how far a block is from the start, rows in order."""
        nodes = self.wf["nodes"]
        if not nodes:
            return
        self.push_undo()
        depth = {n["id"]: 0 for n in nodes}
        for _ in range(len(nodes)):
            for e in self.wf["edges"]:
                if e["from"] in depth and e["to"] in depth and depth[e["to"]] < depth[e["from"]] + 1:
                    depth[e["to"]] = depth[e["from"]] + 1
        cols = {}
        for n in sorted(nodes, key=lambda n: (depth[n["id"]], n["y"], n["x"])):
            cols.setdefault(depth[n["id"]], []).append(n)
        for d, items in cols.items():
            for i, n in enumerate(items):
                n["x"], n["y"] = 40 + d * (NODE_W + 70), 40 + i * (NODE_H + 40)
        self.after_change()
        self.fit()

    # ------------------------------------------------------------------ view
    def zoom_by(self, k, x=None, y=None):
        new = max(ZOOM_MIN, min(ZOOM_MAX, self.zoom * k))
        if x is None:
            x, y = self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2
        wx, wy = self.to_world(x, y)
        self.zoom = new
        self.ox, self.oy = x - wx * new, y - wy * new
        self.redraw()

    def fit(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w < 60 or h < 60:
            self.after(100, self.fit)
            return
        nodes = self.wf["nodes"]
        if not nodes:
            return
        x0 = min(n["x"] for n in nodes)
        y0 = min(n["y"] for n in nodes)
        x1 = max(n["x"] + NODE_W + 40 for n in nodes)
        y1 = max(n["y"] + NODE_H for n in nodes)
        k = min((w - 60) / max(1, x1 - x0), (h - 60) / max(1, y1 - y0), 1.0)
        self.zoom = max(ZOOM_MIN, min(ZOOM_MAX, k))
        self.ox = (w - (x1 - x0) * self.zoom) / 2 - x0 * self.zoom
        self.oy = (h - (y1 - y0) * self.zoom) / 2 - y0 * self.zoom
        self.redraw()

    # ------------------------------------------------------------------ the properties panel
    def refresh_props(self):
        wf = self.wf
        self._building = True
        try:
            self.name_var.set(wf["name"])
            if self.enable_switch.on != wf["enabled"]:
                self.enable_switch.on = wf["enabled"]
                self.enable_switch._pos = 1.0 if wf["enabled"] else 0.0
                self.enable_switch.draw()
        finally:
            self._building = False
        self._status_text()
        for w in self.block_box.winfo_children():
            w.destroy()
        self._param_vars = []
        n = we.node_of(wf, self.sel) if self.sel else None
        if n is None:
            tk.Label(self.block_box, text="Pick a block to change its settings.", anchor="w", justify="left", wraplength=235,
                     fg="#666666").pack(fill="x")
            tk.Label(self.block_box, text="Tip: drag from a block's round exit to another block to connect them. "
                     "Drag on an empty spot to move around; use the mouse wheel to zoom.", anchor="w", justify="left", wraplength=235,
                     fg="#666666", font=("Segoe UI", 8)).pack(fill="x", pady=(10, 0))
        else:
            b = we.BLOCKS.get(n["type"])
            if b is None:
                tk.Label(self.block_box, text="This block is not known any more.", anchor="w").pack(fill="x")
            else:
                tk.Label(self.block_box, text=b["name"], anchor="w", font=("Segoe UI", 11, "bold")).pack(fill="x")
                tk.Label(self.block_box, text=b["desc"], anchor="w", justify="left", wraplength=235, fg="#666666",
                         font=("Segoe UI", 8)).pack(fill="x", pady=(0, 6))
                for p in b["params"]:
                    self._param_row(n, p)
                tk.Button(self.block_box, text="Remove this block", command=self.delete_selected).pack(fill="x", pady=(10, 0))
        try:
            theme.apply_theme_tree(self.block_box, self.pal, self.pal["surface"])
        except tk.TclError:
            pass
        self.refresh_problems()

    def _param_row(self, n, p):
        box = tk.Frame(self.block_box)
        box.pack(fill="x", pady=(4, 0))
        key, kind = p["key"], p["kind"]
        val = n["params"].get(key, p["default"])
        if kind != "bool":
            tk.Label(box, text=p["label"], anchor="w", font=("Segoe UI", 9)).pack(fill="x")

        def set_value(v):
            if self._building:
                return
            if n["params"].get(key) == v:
                return
            if not getattr(self, "_edit_snap", None) or self._edit_snap[0] != (n["id"], key):
                self.push_undo()
                self._edit_snap = ((n["id"], key), True)
            n["params"][key] = v
            self.redraw_graph()
            self.refresh_problems()
            self.save_soon()

        if kind in ("text", "number"):
            var = tk.StringVar(value="" if val is None else str(val))
            ent = tk.Entry(box, textvariable=var, font=("Segoe UI", 10))
            ent.pack(fill="x", ipady=2)
            var.trace_add("write", lambda *a, var=var: set_value(var.get()))
            ent.bind("<FocusOut>", lambda e: setattr(self, "_edit_snap", None))
            self._param_vars.append(var)
        elif kind == "bool":
            var = tk.BooleanVar(value=bool(val))
            tk.Checkbutton(box, text=p["label"], variable=var, anchor="w", command=lambda var=var: set_value(bool(var.get()))).pack(fill="x")
            self._param_vars.append(var)
        elif kind == "choice":
            var = tk.StringVar(value=str(val))
            cb = ttk.Combobox(box, textvariable=var, values=p["options"], state="readonly")
            cb.pack(fill="x")
            cb.bind("<<ComboboxSelected>>", lambda e, var=var: set_value(var.get()))
            self._param_vars.append(var)
        elif kind == "folder":
            var = tk.StringVar(value="" if val is None else str(val))
            row = tk.Frame(box)
            row.pack(fill="x")
            ent = tk.Entry(row, textvariable=var, font=("Segoe UI", 10))
            ent.pack(side="left", fill="x", expand=True, ipady=2)
            var.trace_add("write", lambda *a, var=var: set_value(var.get()))
            ent.bind("<FocusOut>", lambda e: setattr(self, "_edit_snap", None))

            def browse(var=var):
                got = self.ask_folder(self, var.get())
                if got:
                    var.set(got)
            tk.Button(row, text="…", width=3, command=browse).pack(side="left", padx=(4, 0))
            self._param_vars.append(var)
        elif kind == "files":
            files = list(val or [])
            lab = tk.Label(box, text=f"{len(files)} file(s) chosen" if files else "No files chosen yet", anchor="w", fg="#666666")
            lab.pack(fill="x")
            row = tk.Frame(box)
            row.pack(fill="x", pady=(2, 0))

            def choose(n=n, key=key):
                got = self.ask_files(self)
                if got:
                    self.push_undo()
                    n["params"][key] = list(got)
                    self.after_change()

            def clear(n=n, key=key):
                self.push_undo()
                n["params"][key] = []
                self.after_change()
            tk.Button(row, text="Choose files...", command=choose).pack(side="left")
            tk.Button(row, text="Clear", command=clear).pack(side="left", padx=(4, 0))
        if p.get("hint"):
            tk.Label(box, text=p["hint"], anchor="w", justify="left", wraplength=235, fg="#888888", font=("Segoe UI", 8)).pack(fill="x")

    # ------------------------------------------------------------------ workflow level things
    def refresh_all(self):
        self.pick.configure(values=[w["name"] for w in self.workflows])
        self.pick_var.set(self.wf["name"])
        self._fill_new_menu()
        self.fill_blocks()
        self.refresh_props()
        self.redraw()
        self.count_label.configure(text=f"{len(self.workflows)} workflow{'s' if len(self.workflows) != 1 else ''}")

    def _fill_new_menu(self):
        m = self.new_menu
        m.delete(0, "end")
        m.add_command(label="Empty workflow", command=lambda: self.new_workflow())
        m.add_separator()
        for name in we.templates():
            m.add_command(label="Example: " + name, command=lambda name=name: self.new_workflow(name))

    def _picked(self, e=None):
        i = self.pick.current()
        if 0 <= i < len(self.workflows):
            self.open_workflow(self.workflows[i])

    def open_workflow(self, wf):
        self.flush_save()
        self.wf = wf
        self.sel = None
        self.status = {}
        self.refresh_all()
        self.fit()
        self.show_last(wf["id"])

    def new_workflow(self, template=None):
        self.flush_save()
        wf = we.templates()[template]() if template else we.new_workflow(self._free_name("New workflow"))
        wf["name"] = self._free_name(wf["name"])
        self.workflows.append(wf)
        we.save_all(self.workflows)
        self.open_workflow(wf)
        if template:
            self.say("This is an example - pick the folder in its first block, then press Dry run to see what it would do.")

    def _free_name(self, base):
        names = {w["name"] for w in self.workflows}
        if base not in names:
            return base
        n = 2
        while f"{base} {n}" in names:
            n += 1
        return f"{base} {n}"

    def duplicate_workflow(self):
        self.flush_save()
        wf = copy.deepcopy(self.wf)
        wf["id"] = we.new_id("w")
        wf["name"] = self._free_name(self.wf["name"] + " copy")
        wf["published"] = False
        self.workflows.append(wf)
        we.save_all(self.workflows)
        self.open_workflow(wf)

    def delete_workflow(self):
        if not self.confirm("Delete workflow", f"Delete \"{self.wf['name']}\"? This can't be undone.", self):
            return
        we.delete_one(self.wf["id"])
        self.workflows = [w for w in self.workflows if w["id"] != self.wf["id"]]
        if not self.workflows:
            self.workflows = [we.new_workflow("My first workflow")]
            we.save_all(self.workflows)
        self.undo_stack = []
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
            self._save_job = None
        self.wf = self.workflows[0]                      # (so the deleted one is not written back when we switch)
        self.open_workflow(self.workflows[0])

    def _name_changed(self):
        if self._building:
            return
        name = self.name_var.get().strip()[:60]
        if not name:
            return
        self.wf["name"] = name
        self.pick.configure(values=[w["name"] for w in self.workflows])
        self.pick_var.set(name)
        self.save_soon()

    def _enabled_changed(self, on):
        if self._building:
            return
        self.wf["enabled"] = bool(on)
        self._status_text()
        self.save_soon()

    def toggle_publish(self):
        wf = self.wf
        if wf["published"]:
            wf["published"] = False
            self.say("Unpublished. It only runs when you press Run.")
        else:
            bad = we.problems(wf)
            if bad:
                self.say("Fix the marked blocks first: " + bad[0][1])
                nid = bad[0][0]
                if nid:
                    self.select(nid)
                return
            wf["published"] = True
            auto = [n for n in wf["nodes"] if n["type"] in ("watch", "every", "at_time")]
            if auto:
                self.say("Published. It now starts by itself (while Toolbox is running - it can sit in the tray).")
            else:
                self.say("Published, but it has no automatic Start (\"New file in a folder\", \"Repeat on a timer\" or \"At a set time\"), so you still press Run.")
        self._status_text()
        self.save_soon()
        self.flush_save()

    def _status_text(self):
        wf = self.wf
        if self.running:
            text, color = ("Dry run..." if self.dry_running else "Running..."), "#d97706"
        elif not wf["enabled"]:
            text, color = "Switched off", "#9ca3af"
        elif wf["published"]:
            text, color = "Published", "#16a34a"
        else:
            text, color = "Draft", "#6b7280"
        self.status_label.configure(text=text, fg=color)
        self._status_color = color
        self.publish_btn.configure(text="Unpublish" if wf["published"] else "Publish")

    def refresh_problems(self):
        bad = we.problems(self.wf)
        self.problem_label.configure(text=(f"⚠ {bad[0][1]}" + (f"  (+{len(bad) - 1} more)" if len(bad) > 1 else "")) if bad else "")

    def say(self, text):
        self.problem_label.configure(text=text)
        self.after(7000, self.refresh_problems)

    # ------------------------------------------------------------------ saving
    def save_soon(self):
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
        try:
            self._save_job = self.after(400, self.flush_save)
        except tk.TclError:
            self._save_job = None

    def flush_save(self):
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
            self._save_job = None
        we.save_one(self.wf)

    # ------------------------------------------------------------------ running
    def log_add(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def log_clear(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def run(self, dry=False):
        if self.running:
            return
        bad = we.problems(self.wf)
        self.log_clear()
        if bad:
            for _nid, t in bad:
                self.log_add("Problem: " + t)
            if bad[0][0]:
                self.select(bad[0][0])
            self.say("Fix the marked blocks first.")
            return
        self.flush_save()
        self.running, self.dry_running = True, dry
        self.status = {}
        self.run_cancel = threading.Event()
        self.run_btn.configure(state="disabled")
        self.dry_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self._status_text()
        self.log_add("Dry run - nothing will be changed." if dry else "Running...")
        wf = copy.deepcopy(self.wf)
        cancel = self.run_cancel
        hooks = {"notify": lambda t, b: notify.send(t, b), "open_tool": lambda eid, path: self.post("open", eid, path)}

        def work():
            return we.run(wf, dry=dry, log=lambda t: self.post("log", t), cancel=cancel, hooks=hooks,
                          on_status=lambda nid, st: self.post("status", nid, st))
        self.background(work, lambda res, err: self._run_done(res, err, dry, wf["id"]))

    def _run_done(self, res, err, dry, wid):
        self.running = False
        self.run_btn.configure(state="normal")
        self.dry_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        if err is not None:
            self.log_add(f"Problem: {err}")
            res = {"ok": False, "changes": 0, "files": 0}
        self._status_text()
        if not dry:
            we.save_run(wid, {"when": time.time(), "ok": bool(res.get("ok")), "changes": res.get("changes", 0),
                              "files": res.get("files", 0), "by": "Run button",
                              "log": self.log.get("1.0", "end").strip().splitlines()[-40:]})
            self.show_last(wid)
        opens, self._pending_open = self._pending_open, []
        if opens:
            host = getattr(self.winfo_toplevel(), "toolbox_launcher", None)
            if host is not None:
                self.after(200, lambda: host.open_file_in_tool(*opens[0]))

    def run_when(self):
        """Open the Automation Hub with a rule that runs this workflow (the person picks what starts it)."""
        from toolbox_app import automation
        if not automation.open_hub_with(self, "run_workflow", {"name": self.wf["name"]}, "Run " + self.wf["name"]):
            self.info("Run when...", "Open the Automation Hub from the menu to make a rule for this workflow.", self)

    def stop(self):
        if self.run_cancel is not None:
            self.run_cancel.set()
            self.stop_btn.configure(state="disabled")

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "log":
            self.log_add(msg[1])
        elif kind == "status":
            self.status[msg[1]] = msg[2]
            self.redraw_graph()
        elif kind == "open":
            self._pending_open.append((msg[1], msg[2]))
        elif kind == "ran":
            if msg[1] == self.wf["id"]:
                self.show_last(msg[1], msg[2])

    def show_last(self, wid, info=None):
        info = info or we.load_runs().get(wid)
        if not info:
            self.last_label.configure(text="Hasn't run yet.")
            return
        when = time.strftime("%d %b %H:%M", time.localtime(info.get("when", 0)))
        self.last_label.configure(text=f"Last run: {when} by {info.get('by', '?')} - " +
                                  ("worked" if info.get("ok") else "had problems") + f", {info.get('changes', 0)} change(s)")
        if info.get("by") != "Run button" and self.wf["id"] == wid and not self.running:
            self.log_clear()
            for line in info.get("log", []):
                self.log_add(line)

    def _attach_runtime(self):
        host = getattr(self.winfo_toplevel(), "toolbox_launcher", None)
        rt = getattr(host, "workflow_runtime", None)
        if rt is not None:
            self._rt = rt
            self._rt_listener = lambda wid, info: self.post("ran", wid, info)
            rt.listeners.append(self._rt_listener)

    # ------------------------------------------------------------------ theme and closing
    def apply_theme_extras(self, pal):
        self.pal = pal
        self.new_btn.configure(bg=pal["button"], fg=pal["fg"], activebackground=pal["button_hover"], activeforeground=pal["fg"], bd=0)
        self.new_menu.configure(bg=pal["surface"], fg=pal["fg"], activebackground=pal["accent"], activeforeground=pal["accent_fg"], bd=0)
        self.canvas.recolor(pal)
        self.side_canvas.recolor(pal)
        self.enable_switch.recolor(pal)
        self.fill_blocks()
        self.redraw()

    def go_back(self):
        self.flush_save()
        super().go_back()

    def destroy(self):
        try:
            self.flush_save()
        except Exception:                                # noqa: BLE001
            pass
        if self._rt is not None:
            try:
                self._rt.listeners.remove(self._rt_listener)
            except ValueError:
                pass
        if self.run_cancel is not None:
            self.run_cancel.set()
        super().destroy()
