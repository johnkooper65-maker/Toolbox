"""EmuTool > RetroAchievements: look up any public profile (yours or a friend's) and follow its progress -
points, rank, recently played games with their progress bars, the latest achievements and what changed since the
last time you looked."""
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from toolbox_app import keyhint
from toolbox_app import ra_engine as ra
from toolbox_app import theme
from toolbox_app.core import load_config, save_config
from toolbox_app.theme import PALETTES

KEY_CFG = "ra_api_key"          # where the Web API key lives (the same place Settings > Your data reads it from)
CFG_KEY = "emutool"             # this tab's own remembered settings
GAME_FILTERS = [("all", "All games"), ("going", "In progress"), ("done", "Mastered / completed"),
                ("beaten", "Beaten")]
GAMES_STEP = 40
GREEN = "#22c55e"


def _num(n):
    return f"{int(n):,}"


class RetroAchievementsTab(tk.Frame):
    AUTO_MS = 5 * 60 * 1000

    def __init__(self, parent, host):
        super().__init__(parent)
        self.host = host
        saved = load_config().get(CFG_KEY)
        saved = saved if isinstance(saved, dict) else {}
        self.user_var = tk.StringVar(value=str(saved.get("ra_user", "")))
        self.key_var = tk.StringVar(value=str(load_config().get(KEY_CFG, "") or ""))
        self.auto_var = tk.BooleanVar(value=bool(saved.get("ra_auto", False)))
        self.filter_var = tk.StringVar(value=dict(GAME_FILTERS).get(saved.get("ra_filter"), GAME_FILTERS[0][1]))
        self.profile = None
        self.busy = False
        self.shown_games = GAMES_STEP
        self._baseline = {}            # user -> the snapshot from before this session (what "since last time" compares to)
        self._photos = {}              # (rel, px) -> PhotoImage
        self._labels = {}              # rel -> [(label, px)] waiting for / showing that picture
        self._auto_job = None
        self._loaded_once = False
        self._blank = None
        self._build()

    # ------------------------------------------------------------------ layout
    def _build(self):
        pad = {"padx": 14}
        tk.Label(self, text="Follow a RetroAchievements profile - yours or any friend's public one. RetroAchievements "
                            "needs a free Web API key to hand out profiles (it is on your own settings page there).",
                 font=("Segoe UI", 9), anchor="w", justify="left", wraplength=760, fg="#666666").pack(
            fill="x", pady=(12, 6), **pad)
        form = tk.Frame(self)
        form.pack(fill="x", **pad)
        form.columnconfigure(1, weight=1)
        tk.Label(form, text="Track this user:", anchor="w").grid(row=0, column=0, sticky="w", pady=3)
        self.user_entry = tk.Entry(form, textvariable=self.user_var, width=30, font=("Segoe UI", 10))
        self.user_entry.grid(row=0, column=1, sticky="we", padx=8, ipady=2)
        self.look_btn = tk.Button(form, text="Look up", font=("Segoe UI", 10, "bold"), width=10, command=self.lookup)
        self.look_btn.grid(row=0, column=2)
        self.refresh_btn = tk.Button(form, text="Refresh", width=9, command=self.lookup, state="disabled")
        self.refresh_btn.grid(row=0, column=3, padx=(6, 0))
        tk.Label(form, text="Your Web API key:", anchor="w").grid(row=1, column=0, sticky="w", pady=3)
        self.key_entry = tk.Entry(form, textvariable=self.key_var, width=30, font=("Segoe UI", 10), show="•")
        self.key_entry.grid(row=1, column=1, sticky="we", padx=8, ipady=2)
        keyhint.watch(self.key_entry, self.key_var)                  # a thick red box while it is empty
        self.show_btn = tk.Button(form, text="Show", width=10, command=self._toggle_key)
        self.show_btn.grid(row=1, column=2)
        tk.Button(form, text="Get my key", width=9, command=lambda: webbrowser.open(ra.KEY_PAGE)).grid(
            row=1, column=3, padx=(6, 0))
        opts = tk.Frame(self)
        opts.pack(fill="x", pady=(4, 0), **pad)
        self.auto_check = tk.Checkbutton(opts, text="Refresh by itself every 5 minutes while this is open",
                                         variable=self.auto_var, command=self._auto_changed)
        self.auto_check.pack(side="left")
        self.profile_btn = tk.Button(opts, text="Open profile in browser", state="disabled", command=self._open_profile)
        self.profile_btn.pack(side="right")
        self.status = tk.Label(self, text="", anchor="w", justify="left", wraplength=760, font=("Segoe UI", 9))
        self.status.pack(fill="x", pady=(6, 4), **pad)
        self.out = tk.Frame(self)
        self.out.pack(fill="both", expand=True, **pad)
        self._render_empty()
        self.user_entry.bind("<Return>", lambda e: self.lookup())
        self.key_entry.bind("<Return>", lambda e: self.lookup())

    def _toggle_key(self):
        hidden = self.key_entry.cget("show") != ""
        self.key_entry.configure(show="" if hidden else "•")
        self.show_btn.configure(text="Hide" if hidden else "Show")

    def _pal(self):
        return self.host.pal or PALETTES["dark"]

    def set_status(self, text, error=False):
        self.status.configure(text=text, fg="#c0392b" if error else self._pal()["muted"])
        self.status._fg_override = "#c0392b" if error else None

    # ------------------------------------------------------------------ settings
    def _save(self, **changes):
        cfg = load_config().get(CFG_KEY)
        cfg = dict(cfg) if isinstance(cfg, dict) else {}
        cfg.update(changes)
        save_config({CFG_KEY: cfg})

    def _auto_changed(self):
        self._save(ra_auto=bool(self.auto_var.get()))
        self._schedule_auto()

    def _schedule_auto(self):
        if self._auto_job is not None:
            try:
                self.after_cancel(self._auto_job)
            except tk.TclError:
                pass
            self._auto_job = None
        if self.auto_var.get() and self.profile is not None:
            self._auto_job = self.after(self.AUTO_MS, self._auto_tick)

    def _auto_tick(self):
        self._auto_job = None
        if not self.host.alive:
            return
        if not self.busy:
            self.lookup(auto=True)
        else:
            self._schedule_auto()

    def first_visit(self):
        """The tab was opened for the first time: if a user and key were saved, show them without being asked."""
        if self._loaded_once:
            return
        self._loaded_once = True
        if ra.clean_user(self.user_var.get()) and ra.clean_key(self.key_var.get()):
            self.lookup(auto=True)

    # ------------------------------------------------------------------ the lookup
    def lookup(self, auto=False):
        if self.busy:
            return
        user, key = ra.clean_user(self.user_var.get()), ra.clean_key(self.key_var.get())
        if not user:
            self.set_status("Type the RetroAchievements username, or paste the link to the profile.", error=True)
            return
        if not key:
            self.set_status("Paste your Web API key first. \"Get my key\" opens the page where RetroAchievements "
                            "shows it.", error=True)
            return
        self.user_var.set(user)
        self._save(ra_user=user)
        save_config({KEY_CFG: key})
        self.busy = True
        self.look_btn.configure(state="disabled")
        self.refresh_btn.configure(state="disabled")
        self.set_status(f"Looking up {user}...")
        self.host.background(lambda: self.host.ra_fetch(user, key), lambda res, err: self._looked_up(user, res, err))

    def _looked_up(self, user, profile, error):
        self.busy = False
        self.look_btn.configure(state="normal")
        self.refresh_btn.configure(state="normal" if self.profile is not None else "disabled")
        if error is not None or profile is None:
            text = str(error) if isinstance(error, ra.RAError) else "Something went wrong while asking " \
                                                                    "RetroAchievements. Try again."
            self.set_status(text, error=True)
            self._schedule_auto()
            return
        self.profile = profile
        self.refresh_btn.configure(state="normal")
        self.profile_btn.configure(state="normal")
        name = profile["user"].lower()
        snaps = (load_config().get(CFG_KEY) or {}).get("ra_snap")
        snaps = dict(snaps) if isinstance(snaps, dict) else {}
        if name not in self._baseline:                    # what it looked like the last time Toolbox saw it
            self._baseline[name] = snaps.get(name)
        profile["news"] = ra.changes_since(self._baseline[name], profile)
        profile["news_when"] = (self._baseline[name] or {}).get("t")
        snaps[name] = ra.snapshot(profile)
        self._save(ra_snap=snaps)
        self.set_status("Updated " + time.strftime("%H:%M", time.localtime(profile["fetched"])) +
                        ("" if profile["games"] else " (the progress list was not available, only the profile)"))
        self.render()
        self._schedule_auto()

    def _open_profile(self):
        if self.profile:
            webbrowser.open(f"{ra.SITE}/user/{self.profile['user']}")

    # ------------------------------------------------------------------ drawing
    def _clear(self):
        for w in self.out.winfo_children():
            w.destroy()
        self._labels = {}

    def _card(self, title=None):
        card = tk.Frame(self.out)
        card._card = True                                   # the only framed box; what is inside is painted on it
        card.pack(fill="x", pady=(0, 10))
        inner = tk.Frame(card)
        inner.pack(fill="x", padx=12, pady=10)
        if title:
            tk.Label(inner, text=title, font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", pady=(0, 6))
        return inner

    def _render_empty(self):
        self._clear()
        card = self._card()
        tk.Label(card, text="Nothing looked up yet.\n\n1. Type a RetroAchievements username (or paste the link to "
                            "their profile).\n2. Paste your Web API key (\"Get my key\" opens RetroAchievements; the key "
                            "is under Settings > Keys).\n3. Press Look up.", anchor="w", justify="left",
                 wraplength=700).pack(fill="x")
        self._retheme()

    def _retheme(self):
        theme.apply_theme_tree(self.out, self._pal())

    def _picture(self, parent, rel, px):
        """A label that shows the picture `rel` at px x px: at once if it is already downloaded, else when it arrives."""
        if self._blank is None:
            self._blank = tk.PhotoImage(width=1, height=1)       # an empty picture holds the space until the real one arrives
        lab = tk.Label(parent, image=self._blank, width=px, height=px)
        if rel:
            self._labels.setdefault(rel, []).append((lab, px))
            self._apply_picture(rel, lab, px)
        return lab

    def _apply_picture(self, rel, lab, px):
        photo = self._photos.get((rel, px))
        if photo is None:
            path = ra.image_path(rel)
            if not path.is_file():
                return
            try:
                from PIL import Image, ImageTk
                with Image.open(path) as im:
                    photo = ImageTk.PhotoImage(im.convert("RGBA").resize((px, px), Image.LANCZOS))
            except Exception:                              # noqa: BLE001 - a broken picture is just not shown
                return
            self._photos[(rel, px)] = photo
        try:
            lab.configure(image=photo, width=px, height=px)
        except tk.TclError:
            pass

    def image_ready(self, rel):
        for lab, px in list(self._labels.get(rel, [])):
            if lab.winfo_exists():
                self._apply_picture(rel, lab, px)

    def _fetch_pictures(self):
        missing = [rel for rel in self._labels if not ra.image_path(rel).is_file()][:80]
        if not missing:
            return
        fetch = self.host.ra_image

        def work():
            for rel in missing:
                if not self.host.alive:
                    return
                if fetch(rel) is not None:
                    self.host.post("ra_image", rel)

        self.host.background(work, lambda res, err: None)

    def _bar(self, parent, earned, total, width=170):
        pal = self._pal()
        c = tk.Canvas(parent, width=width, height=10, highlightthickness=0, bd=0, bg=pal["surface"])
        c.create_rectangle(0, 0, width, 10, fill=pal["track_off"], outline="")
        if total > 0 and earned > 0:
            done = earned >= total
            c.create_rectangle(0, 0, max(3, int(width * min(1.0, earned / total))), 10,
                               fill=GREEN if done else pal["accent"], outline="")
        return c

    def render(self):
        p = self.profile
        self._clear()
        self._header(p)
        self._stats(p)
        if p["news"]:
            news = self._card()
            when = ra.ago(time.time() - p["news_when"]) if p.get("news_when") else ""
            tk.Label(news, text=f"New since you last looked ({when}):  {p['news']}", anchor="w", justify="left",
                     font=("Segoe UI", 10, "bold"), wraplength=700).pack(fill="x")
        if p["recent_games"]:
            self._recent_games(p)
        if p["achievements"]:
            self._achievements(p)
        if p["games"]:
            self._games(p)
        self._retheme()
        self._fetch_pictures()

    def _header(self, p):
        card = self._card()
        row = tk.Frame(card)
        row.pack(fill="x")
        self._picture(row, p["pic"], 64).pack(side="left", padx=(0, 12))
        text = tk.Frame(row)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text=p["user"], font=("Segoe UI", 14, "bold"), anchor="w").pack(fill="x")
        bits = []
        if p["rank"]:
            bits.append(f"Rank #{_num(p['rank'])}" + (f" of {_num(p['ranked'])}" if p["ranked"] else ""))
        if p["since"]:
            bits.append(f"member since {p['since'][:10]}")
        if bits:
            tk.Label(text, text="  ·  ".join(bits), anchor="w", fg="#666666").pack(fill="x")
        points = f"{_num(p['points'])} points"
        if p["true_points"]:
            points += f"  ({_num(p['true_points'])} retro points)"
        if p["softcore"]:
            points += f"  +  {_num(p['softcore'])} softcore"
        tk.Label(text, text=points, anchor="w", font=("Segoe UI", 11, "bold")).pack(fill="x", pady=(4, 0))
        if p["presence"]:
            tk.Label(text, text=f"Now: {p['presence']}", anchor="w", fg="#666666", wraplength=560,
                     justify="left").pack(fill="x")
        elif p["last_game"]:
            tk.Label(text, text=f"Last played: {p['last_game']} ({p['last_console']})", anchor="w",
                     fg="#666666").pack(fill="x")

    def _stats(self, p):
        t = p["totals"]
        if not p["games"]:
            return
        card = self._card()
        row = tk.Frame(card)
        row.pack(fill="x")
        items = [(_num(t["games"]), "games played"), (f"{_num(t['earned'])} / {_num(t['possible'])}", "achievements"),
                 (_num(t["mastered"] + t["completed"]), "mastered / completed"), (_num(t["beaten"]), "beaten")]
        for n, (big, small) in enumerate(items):
            cell = tk.Frame(row)
            cell.grid(row=0, column=n, padx=(0, 28), sticky="w")
            tk.Label(cell, text=big, font=("Segoe UI", 14, "bold"), anchor="w").pack(fill="x")
            tk.Label(cell, text=small, anchor="w", fg="#666666").pack(fill="x")

    def _recent_games(self, p):
        card = self._card("Recently played")
        for g in p["recent_games"]:
            self._game_row(card, g["icon"], g["title"], g["console"], g.get("earned", 0), g.get("total", 0),
                           g.get("played", ""), g.get("award", ""))

    def _game_row(self, parent, icon, title, console, earned, total, when, award):
        row = tk.Frame(parent)
        row.pack(fill="x", pady=3)
        self._picture(row, icon, 40).pack(side="left", padx=(0, 10))
        mid = tk.Frame(row)
        mid.pack(side="left", fill="x", expand=True)
        mark = {"mastered": "  \U0001F3C6 mastered", "completed": "  ✓ completed",
                "beaten-hardcore": "  ✓ beaten", "beaten-softcore": "  ✓ beaten (softcore)"}.get(award, "")
        tk.Label(mid, text=title + mark, anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")
        tk.Label(mid, text=" · ".join(x for x in (console, when and f"last played {when[:16]}") if x), anchor="w",
                 fg="#666666").pack(fill="x")
        right = tk.Frame(row)
        right.pack(side="right")
        pct = f" ({round(100 * earned / total)}%)" if total else ""
        tk.Label(right, text=f"{earned} / {total}{pct}" if total else f"{earned} achievements", anchor="e").pack(fill="x")
        if total:
            self._bar(right, earned, total).pack(anchor="e")

    def _achievements(self, p):
        card = self._card("Latest achievements")
        for a in p["achievements"][:12]:
            row = tk.Frame(card)
            row.pack(fill="x", pady=3)
            self._picture(row, a["badge"], 40).pack(side="left", padx=(0, 10))
            mid = tk.Frame(row)
            mid.pack(side="left", fill="x", expand=True)
            hard = "  (hardcore)" if a["hardcore"] else ""
            tk.Label(mid, text=f"{a['title']}  ·  {a['points']} pts{hard}", anchor="w",
                     font=("Segoe UI", 10, "bold")).pack(fill="x")
            tk.Label(mid, text=a["desc"], anchor="w", justify="left", wraplength=520).pack(fill="x")
            tk.Label(mid, text=f"{a['game']}  ·  {a['date'][:16]}", anchor="w", fg="#666666").pack(fill="x")

    def games_matching(self, p=None):
        p = p or self.profile
        mode = next((k for k, label in GAME_FILTERS if label == self.filter_var.get()), "all")
        games = p["games"]
        if mode == "going":
            games = [g for g in games if g["earned"] > 0 and not (g["max"] and g["earned"] >= g["max"])
                     and g["award"] not in ("mastered", "completed")]
        elif mode == "done":
            games = [g for g in games if g["award"] in ("mastered", "completed")]
        elif mode == "beaten":
            games = [g for g in games if g["award"].startswith("beaten")]
        return games

    def _games(self, p):
        card = self._card("All games")
        top = tk.Frame(card)
        top.pack(fill="x", pady=(0, 6))
        tk.Label(top, text="Show:").pack(side="left")
        combo = ttk.Combobox(top, textvariable=self.filter_var, values=[label for _k, label in GAME_FILTERS],
                             state="readonly", width=22)
        combo.pack(side="left", padx=6)
        combo.bind("<<ComboboxSelected>>", self._filter_changed)
        games = self.games_matching(p)
        tk.Label(top, text=f"{len(games)} games", fg="#666666").pack(side="left", padx=8)
        for g in games[:self.shown_games]:
            self._game_row(card, g["icon"], g["title"], g["console"], g["earned"], g["max"], g["last"], g["award"])
        if len(games) > self.shown_games:
            tk.Button(card, text=f"Show more ({len(games) - self.shown_games} left)", command=self._more_games).pack(
                pady=(8, 0))

    def _filter_changed(self, _e=None):
        self.shown_games = GAMES_STEP
        mode = next((k for k, label in GAME_FILTERS if label == self.filter_var.get()), "all")
        self._save(ra_filter=mode)
        if self.profile:
            self.render()

    def _more_games(self):
        self.shown_games += GAMES_STEP
        self.render()

    def destroy(self):
        if self._auto_job is not None:
            try:
                self.after_cancel(self._auto_job)
            except tk.TclError:
                pass
            self._auto_job = None
        super().destroy()
