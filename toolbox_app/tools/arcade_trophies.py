"""The Achievements screen of the Mini arcade: every achievement of every game with how far you are, the stars they give, and the small rewards
(menu themes and title styles) that some of them unlock. The rules are in toolbox_app/arcade_achievements.py."""
import tkinter as tk

from toolbox_app import arcade_achievements as aa, dpi
from toolbox_app.scroll import ScrollFrame
from toolbox_app.silly_base import App

UI = "Segoe UI"
GOLD = "#ffd23a"


class TrophiesApp(App):
    TITLE = "Achievements"
    ID = "trophies"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        f = self.frame
        self.state = tool.achievements()
        self.filter = tk.StringVar(value="all")
        top = tk.Frame(f)
        top.pack(fill="x", padx=14, pady=(10, 2))
        tk.Label(top, text="Achievements", font=(UI, 20, "bold")).pack(side="left")
        self.head = tk.Label(top, text="", fg="#888888")
        self.head.pack(side="left", padx=14)
        self.bar = tk.Canvas(f, width=dpi.px(560), height=dpi.px(22), highlightthickness=0, bd=0)
        self.bar._own_bg = True
        self.bar.pack(anchor="w", padx=14, pady=(2, 6))
        row = tk.Frame(f)
        row.pack(fill="x", padx=14)
        tk.Label(row, text="Show:").pack(side="left")
        for key, text in (("all", "Everything"), ("open", "Not yet earned"), ("done", "Earned")):
            tk.Radiobutton(row, text=text, value=key, variable=self.filter, command=self.build_list).pack(side="left", padx=(6, 0))
        self.look = tk.Frame(f)
        self.look.pack(fill="x", padx=14, pady=(8, 2))
        self.scroll = ScrollFrame(f)
        self.scroll.pack(fill="both", expand=True, padx=14, pady=6)
        self.refresh()

    # ---- the top: stars, rank, the menu look
    def refresh(self):
        st = self.state
        got, total = len(aa.earned_ids(st)), len(aa.ACHIEVEMENTS)
        nxt = aa.next_rank(st)
        extra = "" if nxt is None else "   •   next rank (%s): %d stars" % (nxt[1], nxt[0])
        self.head.config(text="%s   •   %d of %d achievements   •   ★ %d of %d%s" % (aa.rank(st), got, total, aa.stars(st), aa.max_stars(), extra))
        self.draw_bar(aa.stars(st), aa.max_stars())
        self.build_look()
        self.build_list()

    def draw_bar(self, n, total):
        c = self.bar
        try:
            c.delete("all")
        except tk.TclError:
            return
        w = 560
        c.create_rectangle(0, 4, w, 18, fill="#26324a", outline="")
        c.create_rectangle(0, 4, w * n / float(max(1, total)), 18, fill=GOLD, outline="")
        for need, _name in aa.RANKS[1:]:
            x = w * need / float(max(1, total))
            if x < w:
                c.create_line(x, 2, x, 20, fill="#ffffff")
        dpi.scale_canvas(c)

    def build_look(self):
        for w in self.look.winfo_children():
            w.destroy()
        st = self.state
        cfg = self.tool.cfg
        tk.Label(self.look, text="Menu look", font=(UI, 10, "bold")).grid(row=0, column=0, sticky="w", pady=(0, 2))
        for r, (kind, table, key, label) in enumerate((("theme", aa.THEMES, "menu_theme", "Theme"), ("title", aa.TITLES, "menu_title", "Title"))):
            line = tk.Frame(self.look)
            line.grid(row=r + 1, column=0, sticky="w")
            tk.Label(line, text=label + ":", width=7, anchor="w").pack(side="left")
            have = aa.unlocked(st, kind)
            var = tk.StringVar(value=aa.pick(table, cfg.get(key, "classic"), st, kind))
            for k, v in table.items():
                ok = k in have
                text = v[0] if ok else "%s (locked)" % v[0]
                tk.Radiobutton(line, text=text, value=k, variable=var, state="normal" if ok else "disabled",
                               command=lambda k=k, key=key, var=var: self.choose(key, k)).pack(side="left", padx=(0, 6))
            line.var = var

    def choose(self, key, value):
        self.tool.cfg[key] = value
        self.tool.save()

    # ---- the list
    def build_list(self):
        inner = self.scroll.inner
        for w in inner.winfo_children():
            w.destroy()
        st = self.state
        mode = self.filter.get()
        shown = 0
        for gid, name in aa.GAMES:
            items = [a for a in aa.of_game(gid) if (mode == "all" or (mode == "done") == (a[0] in st["earned"]))]
            if not items:
                continue
            got, total = aa.game_progress(st, gid)
            m = aa.medal(st, gid)
            head = tk.Frame(inner)
            head.pack(fill="x", pady=(10, 2))
            tk.Label(head, text=name, font=(UI, 12, "bold")).pack(side="left")
            tk.Label(head, text="%d of %d" % (got, total), fg="#888888").pack(side="left", padx=8)
            if m:
                tk.Label(head, text="● " + m + " medal", fg=aa.MEDAL_COLOURS[m]).pack(side="left")
            for a in items:
                self.row(inner, a)
                shown += 1
        if not shown:
            tk.Label(inner, text="Nothing here yet.", fg="#888888").pack(pady=20)
        try:
            self.tool.theme_it(inner)
        except (tk.TclError, AttributeError):
            pass

    def row(self, parent, a):
        aid, _g, title, text, key, target, stars, reward = a
        st = self.state
        done = aid in st["earned"]
        line = tk.Frame(parent)
        line.pack(fill="x", pady=1)
        tk.Label(line, text="✓" if done else "○", width=3, font=(UI, 11, "bold"), fg="#2f9d4a" if done else "#888888").pack(side="left", anchor="n")
        col = tk.Frame(line)
        col.pack(side="left", fill="x", expand=True)
        top = tk.Frame(col)
        top.pack(fill="x")
        tk.Label(top, text=title, font=(UI, 10, "bold"), fg="#2f9d4a" if done else "#cccccc", anchor="w").pack(side="left")
        tk.Label(top, text="  " + "★" * stars, fg=GOLD if done else "#888888").pack(side="left")
        tk.Label(col, text=text, fg="#aaaaaa" if not done else "#7fbf8f", anchor="w", justify="left", wraplength=dpi.px(560), font=(UI, 9)).pack(anchor="w")
        if reward:
            tk.Label(col, text="Reward: " + aa.reward_name(reward), fg=GOLD if done else "#8a7a3a", anchor="w", font=(UI, 9)).pack(anchor="w")
        if not done and target > 1:
            now, tgt = aa.progress(st, aid)
            tk.Label(col, text="%d / %d" % (now, tgt), fg="#888888", anchor="w", font=(UI, 9)).pack(anchor="w")
        if done:
            tk.Label(col, text="Earned %s" % st["earned"][aid], fg="#667766", anchor="w", font=(UI, 8)).pack(anchor="w")

    def retheme(self):
        self.refresh()
