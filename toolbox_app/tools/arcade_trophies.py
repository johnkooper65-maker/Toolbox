"""The Achievements screen of the Mini arcade: every achievement of every game with how far you are, the stars they give, and the small rewards
(menu themes and title styles) that some of them unlock. The rules are in toolbox_app/arcade_achievements.py."""
import tkinter as tk
from tkinter import ttk

from toolbox_app import arcade_achievements as aa, dpi
from toolbox_app.silly_base import App

UI = "Segoe UI"
GOLD = "#ffd23a"
BAR_W = 560


def is_dark(colour):
    try:
        r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    except (ValueError, TypeError, IndexError):
        return True
    return (r * 299 + g * 587 + b * 114) / 1000 < 140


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
        self.bar = tk.Canvas(f, width=dpi.px(BAR_W), height=dpi.px(18), highlightthickness=0, bd=0)
        self.bar._own_bg = True
        self.bar.pack(anchor="w", padx=14, pady=(2, 6))
        row = tk.Frame(f)
        row.pack(fill="x", padx=14)
        tk.Label(row, text="Show:").pack(side="left")
        for key, text in (("all", "Everything"), ("open", "Not yet earned"), ("done", "Earned")):
            tk.Radiobutton(row, text=text, value=key, variable=self.filter, command=self.build_list).pack(side="left", padx=(6, 0))
        tk.Label(row, text="Game:").pack(side="left", padx=(22, 0))
        self.games = [("", "All games")] + [(gid, name) for gid, name in aa.GAMES if aa.of_game(gid)]
        self.game_var = tk.StringVar(value="All games")
        self.game_box = ttk.Combobox(row, textvariable=self.game_var, values=[n for _g, n in self.games], state="readonly", width=16)
        self.game_box.pack(side="left", padx=(6, 0))
        self.game_box.bind("<<ComboboxSelected>>", lambda _e: self.build_list())
        self.look = tk.Frame(f)
        self.look.pack(fill="x", padx=14, pady=(8, 2))
        box = tk.Frame(f)
        box.pack(fill="both", expand=True, padx=14, pady=6)
        # the list is ONE text widget (a hundred little frames with labels took seconds to build on Windows)
        self.text = tk.Text(box, wrap="word", state="disabled", cursor="arrow", relief="flat", bd=0, highlightthickness=0,
                            padx=dpi.px(4), pady=dpi.px(2), takefocus=0)
        ys = tk.Scrollbar(box, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.refresh()

    # ---- the top: stars, rank, the menu look
    def refresh(self):
        st = self.state
        got, total = len(aa.earned_ids(st)), len(aa.ACHIEVEMENTS)
        nxt = aa.next_rank(st)
        extra = "" if nxt is None else "   \u2022   next rank (%s): %d stars" % (nxt[1], nxt[0])
        self.head.config(text="%s   \u2022   %d of %d achievements   \u2022   \u2605 %d of %d%s" % (aa.rank(st), got, total, aa.stars(st), aa.max_stars(), extra))
        self.theme_all()
        self.draw_bar(aa.stars(st), aa.max_stars())
        self.build_look()
        self.build_list()

    def theme_all(self):
        try:
            self.tool.theme_it(self.frame)
        except (tk.TclError, AttributeError):
            pass

    def palette(self):
        try:
            return self.tool.palette()
        except AttributeError:
            return {"bg": "#16181d", "surface": "#1f232a", "fg": "#e6e8eb", "muted": "#9aa3af", "border": "#3a414c"}

    def draw_bar(self, n, total):
        c = self.bar
        pal = self.palette()
        try:
            c.configure(bg=pal["bg"])
            c.delete("all")
        except tk.TclError:
            return
        c.create_rectangle(0, 3, BAR_W, 15, fill=pal.get("button", "#26324a"), outline="")
        c.create_rectangle(0, 3, BAR_W * n / float(max(1, total)), 15, fill=GOLD, outline="")
        for need, _name in aa.RANKS[1:]:                                       # a little tick for every rank
            x = BAR_W * need / float(max(1, total))
            if x < BAR_W:
                c.create_line(x, 1, x, 17, fill=pal.get("muted", "#888888"))
        dpi.scale_canvas(c)

    def build_look(self):
        for w in self.look.winfo_children():
            w.destroy()
        st = self.state
        cfg = self.tool.cfg
        tk.Label(self.look, text="Menu look", font=(UI, 10, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 3))
        for r, (kind, table, key, label) in enumerate((("theme", aa.THEMES, "menu_theme", "Theme"), ("title", aa.TITLES, "menu_title", "Title"))):
            have = [k for k in table if k in aa.unlocked(st, kind)]
            names = [table[k][0] for k in have]
            tk.Label(self.look, text=label + ":", width=7, anchor="w").grid(row=r + 1, column=0, sticky="w", pady=1)
            cur = aa.pick(table, cfg.get(key, "classic"), st, kind)
            var = tk.StringVar(value=table[cur][0] if cur in table else names[0])
            box = ttk.Combobox(self.look, textvariable=var, values=names, state="readonly", width=18)
            box.grid(row=r + 1, column=1, sticky="w", padx=(0, 10), pady=1)
            box.bind("<<ComboboxSelected>>", lambda _e, key=key, have=have, names=names, var=var: self.choose(key, have[names.index(var.get())]))
            locked = len(table) - len(have)
            tk.Label(self.look, text=("%d more to unlock with the achievements marked Reward" % locked) if locked else "All unlocked",
                     fg="#888888").grid(row=r + 1, column=2, sticky="w")
        self.look.grid_columnconfigure(2, weight=1)
        self.theme_all_look()

    def theme_all_look(self):
        try:
            self.tool.theme_it(self.look)
        except (tk.TclError, AttributeError):
            pass

    def choose(self, key, value):
        self.tool.cfg[key] = value
        self.tool.save()

    # ---- the list
    def colours(self):
        pal = self.palette()
        dark = is_dark(pal.get("bg", "#16181d"))
        return {"fg": pal.get("fg", "#e6e8eb"), "muted": pal.get("muted", "#9aa3af"), "bg": pal.get("surface", pal.get("bg", "#16181d")),
                "gold": GOLD if dark else "#a8780a", "green": "#4cc468" if dark else "#1f7a35", "grey": pal.get("muted", "#9aa3af")}

    def build_list(self):
        t = self.text
        col = self.colours()
        st = self.state
        mode = self.filter.get()
        px = dpi.px
        t.configure(state="normal", bg=col["bg"], fg=col["fg"], selectbackground=self.palette().get("select", "#2f4a7d"))
        t.delete("1.0", "end")
        for name in t.tag_names():
            t.tag_delete(name)
        t.tag_configure("game", font=(UI, 12, "bold"), foreground=col["fg"], spacing1=px(12), spacing3=px(2))
        t.tag_configure("count", foreground=col["muted"], font=(UI, 9))
        t.tag_configure("title_done", font=(UI, 10, "bold"), foreground=col["green"], lmargin1=px(6), lmargin2=px(30), spacing1=px(5))
        t.tag_configure("title_open", font=(UI, 10, "bold"), foreground=col["fg"], lmargin1=px(6), lmargin2=px(30), spacing1=px(5))
        t.tag_configure("stars_done", foreground=col["gold"], font=(UI, 10))
        t.tag_configure("stars_open", foreground=col["grey"], font=(UI, 10))
        t.tag_configure("desc", foreground=col["muted"], font=(UI, 9), lmargin1=px(30), lmargin2=px(30))
        t.tag_configure("reward", foreground=col["gold"], font=(UI, 9), lmargin1=px(30), lmargin2=px(30))
        t.tag_configure("prog", foreground=col["muted"], font=(UI, 9), lmargin1=px(30), lmargin2=px(30))
        t.tag_configure("when", foreground=col["muted"], font=(UI, 8), lmargin1=px(30), lmargin2=px(30))
        t.tag_configure("empty", foreground=col["muted"], spacing1=px(20))
        shown = 0
        only = next((g for g, n in self.games if n == self.game_var.get()), "")
        for gid, name in aa.GAMES:
            if only and gid != only:
                continue
            items = [a for a in aa.of_game(gid) if (mode == "all" or (mode == "done") == (a[0] in st["earned"]))]
            if not items:
                continue
            got, total = aa.game_progress(st, gid)
            m = aa.medal(st, gid)
            t.insert("end", name, "game")
            t.insert("end", "   %d of %d" % (got, total), "count")
            if m:
                t.tag_configure("medal_" + m, foreground=aa.MEDAL_COLOURS[m], font=(UI, 9))
                t.insert("end", "   \u25cf %s medal" % m, "medal_" + m)
            t.insert("end", "\n")
            for a in items:
                self.row(a)
                shown += 1
        if not shown:
            t.insert("end", "Nothing here yet.", "empty")
        t.configure(state="disabled")
        t.yview_moveto(0)

    def row(self, a):
        aid, _g, title, text, key, target, stars, reward = a
        st = self.state
        t = self.text
        done = aid in st["earned"]
        t.insert("end", ("\u2713  " if done else "\u25cb  ") + title, "title_done" if done else "title_open")
        t.insert("end", "   " + "\u2605" * stars, "stars_done" if done else "stars_open")
        t.insert("end", "\n" + text + "\n", "desc")
        if reward:
            t.insert("end", "Reward: " + aa.reward_name(reward) + "\n", "reward")
        if not done and target > 1:
            now, tgt = aa.progress(st, aid)
            t.insert("end", "%d / %d\n" % (now, tgt), "prog")
        if done:
            t.insert("end", "Earned %s\n" % st["earned"][aid], "when")

    def retheme(self):
        self.refresh()
