"""The "Random pick" tab of Steam VS Keys: type a Steam ID, press the button and a reel of games from your library
(or your wishlist) spins and lands on one.  You can favour games you've played less, and the picked game shows hours
played, last played and achievements.  The library needs the profile's game details to be public."""
import io
import random
import os
import threading
import time
import tkinter as tk
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from tkinter import ttk

import requests

from toolbox_app import apikeys, steam_pick as sp
from toolbox_app.core import load_config, log_error, save_config
from toolbox_app.theme import fnt

CONFIG_KEY = "steampick"
ANIM_MS = 4200                      # how long the reel spins
REVEAL_MS = 170                     # pause between the lines of the result appearing
REEL_CARDS = 40                     # cards in the strip
REEL_WIN_INDEX = 33                 # the one it lands on
REEL_DISTINCT = 14                  # different games (= pictures to download) in one spin
HEADERS = {"User-Agent": "Mozilla/5.0 (Toolbox wishlist picker)"}
IMAGE_URLS = ("https://cdn.cloudflare.steamstatic.com/steam/apps/{}/header.jpg",
              "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{}/header.jpg",
              "https://cdn.akamai.steamstatic.com/steam/apps/{}/header.jpg")
SPARKS = 16


# ================================================================ where the data comes from
BROWSER_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                                 "Chrome/124.0 Safari/537.36",
                   "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                   "Accept-Language": "en-US,en;q=0.9"}
OWNED_API = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"
ACH_API = "https://api.steampowered.com/ISteamUserStats/GetPlayerAchievements/v1/"


def open_in_steam(url):
    """Hands a steam:// link to the Steam app itself (never the browser). Raises OSError when Steam isn't installed
    (no program is registered for steam:// links) or this isn't Windows."""
    if hasattr(os, "startfile"):
        os.startfile(url)                                           # noqa: S606 - the registered Steam handler
    else:
        raise OSError("steam:// links can only be opened on Windows")


MAX_FREE_SKIPS = 40            # how many free games in a row are skipped before giving up


def web_key():
    return str(load_config().get("steam_web_key", "") or "").strip()


class SteamSource:
    """Everything the tab asks Steam. Every method returns None / [] instead of raising for things that can't be read
    (the tests give the tab a fake one).  With a Steam Web API key the official API is used first; the public pages
    are the fallback.  After owned() returned None, `problem` / `private` / `diag` say why."""

    def __init__(self):
        self.diag = []
        self.private = False
        self.problem = ""

    def resolve(self, text):
        from toolbox_app.tools.steam import resolve_steam_id
        return resolve_steam_id(text)

    def wishlist(self, sid):
        from toolbox_app.tools.steam import get_wishlist
        return get_wishlist(sid)

    def _page(self, label, url, **params):
        """The text of a community page (None when it can't be had), with a harmless note kept for 'copy details'."""
        try:
            r = requests.get(url, params=params or None, headers=BROWSER_HEADERS, timeout=30)
        except requests.RequestException as e:
            self.diag.append(f"{label}: {type(e).__name__}")
            return None
        text = r.text if r.status_code == 200 else None
        self.diag.append(f"{label}: " + sp.page_facts(text, r.status_code))
        if text is not None and sp.looks_private(text):
            self.private = True
        return text

    def _get(self, url, **params):
        r = requests.get(url, params=params or None, headers=BROWSER_HEADERS, timeout=30)
        return r.text if r.status_code == 200 else None

    def explain(self):
        """Why the library couldn't be read, as one message for the person."""
        if self.problem:
            return self.problem
        return sp.LIBRARY_PRIVATE if self.private else sp.LIBRARY_UNREADABLE

    def details_text(self):
        from toolbox_app.about import VERSION
        return f"Toolbox {VERSION} steam picker\n" + "\n".join(self.diag)

    def owned(self, sid):
        """{appid: {"hours", "last", "name"}} of everything on the profile, or None when it isn't readable."""
        self.diag, self.private, self.problem = [], False, ""
        key = web_key()
        if key:
            got = self._owned_api(sid, key)
            if got is not None or self.problem:
                return got
        base = f"https://steamcommunity.com/profiles/{sid}/games/"
        games = sp.parse_games_page(self._page("games page", base, tab="all"))
        if games is None:
            games = sp.parse_games_xml(self._page("games xml", base.rstrip("/"), tab="all", xml="1"))
        if games is None:
            games = sp.parse_games_page(self._page("games page (no tab)", base))
        return games

    def _owned_api(self, sid, key):
        try:
            r = requests.get(OWNED_API, params={"key": key, "steamid": sid, "include_appinfo": 1,
                                                "include_played_free_games": 1, "format": "json"},
                             headers=HEADERS, timeout=30)
        except requests.RequestException as e:
            self.diag.append(f"api GetOwnedGames: {type(e).__name__}")
            return None
        self.diag.append(f"api GetOwnedGames: status {r.status_code}")
        if r.status_code in (401, 403):
            self.problem = "Steam rejected the Web API key. Check that it is copied correctly (Settings > Your data)."
            return None
        if r.status_code != 200:
            return None
        try:
            games = sp.parse_owned_api(r.json())
        except ValueError:
            return None
        if games is None:                                   # an empty answer = the game details really are private
            self.private = True
        return games

    def details(self, appid, cc):
        try:
            r = requests.get("https://store.steampowered.com/api/appdetails",
                             params={"appids": appid, "cc": cc, "l": "english",
                                     "filters": "basic,price_overview,release_date,genres"},
                             headers=HEADERS, timeout=30)
            if r.status_code != 200:
                return None
            entry = r.json().get(str(appid)) or {}
            return (entry.get("data") or None) if entry.get("success") else None
        except (requests.RequestException, ValueError):
            return None

    def achievements(self, sid, appid):
        try:
            key = web_key()
            if key:
                r = requests.get(ACH_API, params={"key": key, "steamid": sid, "appid": appid, "l": "english"},
                                 headers=HEADERS, timeout=30)
                try:
                    got = sp.parse_achievements_api(r.json())
                except ValueError:
                    got = None
                if got is not None:
                    return got
            got = sp.parse_achievements_xml(self._get(f"https://steamcommunity.com/profiles/{sid}/stats/{appid}/",
                                                      xml="1"))
            if got is None:
                got = sp.parse_achievements_html(self._get(
                    f"https://steamcommunity.com/profiles/{sid}/stats/{appid}/achievements/"))
            return got
        except requests.RequestException:
            return None

    def image(self, appid):
        for url in IMAGE_URLS:
            try:
                r = requests.get(url.format(appid), headers=HEADERS, timeout=20)
                if r.status_code == 200 and r.content:
                    return r.content
            except requests.RequestException:
                continue
        return None


def _photo(data, width):
    """bytes of a jpg -> a PhotoImage `width` pixels wide (None if it can't be read)."""
    if not data:
        return None
    try:
        from PIL import Image, ImageTk
        im = Image.open(io.BytesIO(data)).convert("RGB")
        height = max(1, round(im.height * width / im.width))
        return ImageTk.PhotoImage(im.resize((width, height), Image.LANCZOS))
    except Exception:  # noqa: BLE001
        return None


def _tint(appid):
    """A steady placeholder colour for a card whose picture isn't there."""
    n = (appid * 2654435761) & 0xFFFFFF
    r, g, b = 70 + (n & 0x3F), 70 + ((n >> 6) & 0x3F), 90 + ((n >> 12) & 0x3F)
    return "#%02x%02x%02x" % (r, g, b)


# ================================================================ the reel
class Reel(tk.Canvas):
    """The strip of game pictures that scrolls past a marker and slows down onto the picked game."""
    CARD_W, CARD_H, GAP = 220, 103, 14

    def __init__(self, parent):
        super().__init__(parent, height=self.CARD_H + 44, highlightthickness=0, bd=0)
        self.pal = {"bg": "#16181d", "surface": "#1f232a", "fg": "#e6e8eb", "muted": "#9aa3af", "accent": "#3b82f6",
                    "border": "#3a414c"}
        self.spinning = False
        self._job = None
        self._photos = []
        self._text = "Press “Pick a random game”"
        self.bind("<Configure>", lambda e: self._redraw_idle())
        self._redraw_idle()

    def recolor(self, pal):
        self.pal = pal
        self.configure(bg=pal["bg"])
        if not self.spinning and not self._photos:
            self._redraw_idle()

    def _redraw_idle(self):
        if self.spinning or self._photos:
            return
        self.delete("all")
        w, h = max(self.winfo_width(), 200), self.winfo_height()
        self.create_rectangle(2, 22, w - 3, h - 22, outline=self.pal["border"], dash=(4, 4))
        self.create_text(w // 2, h // 2, text=self._text, fill=self.pal["muted"], font=fnt(11))

    def show_text(self, text):
        self._text = text
        self._photos = []
        self.spinning = False
        self._redraw_idle()

    def spin(self, strip, win_index, photos, duration_ms, on_done, rng=random):
        """photos = {appid: PhotoImage or None}. on_done() is called once it has landed."""
        self.stop()
        self.delete("all")
        self.spinning = True
        self._photos = [p for p in photos.values() if p is not None]
        pal = self.pal
        w, h = max(self.winfo_width(), 300), self.winfo_height()
        cw, ch, gap = self.CARD_W, self.CARD_H, self.GAP
        top = (h - ch) // 2
        for i, appid in enumerate(strip):
            x = i * (cw + gap)
            photo = photos.get(appid)
            if photo is not None:
                self.create_rectangle(x - 2, top - 2, x + cw + 2, top + ch + 2, fill=pal["surface"], outline="",
                                      tags=("strip",))
                self.create_image(x + cw // 2, top + ch // 2, image=photo, tags=("strip", f"card{i}"))
            else:
                self.create_rectangle(x, top, x + cw, top + ch, fill=_tint(appid), outline="", tags=("strip",))
                self.create_text(x + cw // 2, top + ch // 2, text="?", fill="#ffffff", font=fnt(26, "bold"),
                                 tags=("strip",))
        # the marker in the middle (stays still)
        cx = w // 2
        self.create_rectangle(cx - cw // 2 - 6, top - 6, cx + cw // 2 + 6, top + ch + 6, outline=pal["accent"], width=3,
                              tags=("marker",))
        self.create_polygon(cx - 9, 2, cx + 9, 2, cx, 15, fill=pal["accent"], outline="", tags=("marker",))
        self.create_polygon(cx - 9, h - 2, cx + 9, h - 2, cx, h - 15, fill=pal["accent"], outline="", tags=("marker",))
        # where it ends: the middle of the winner (a little off-centre, like a real reel) under the marker
        jitter = rng.randint(-10, 10)
        final = cx - (win_index * (cw + gap) + cw // 2 + jitter)
        start = 0.0
        self._off, self._final, self._start = start, float(final), start
        self._win_top, self._win_index = top, win_index
        self._t0 = time.monotonic()
        self._dur = max(1, duration_ms) / 1000.0
        self._on_done = on_done
        self._tick()

    @staticmethod
    def ease(t):
        return 1 - (1 - t) ** 4

    def _tick(self):
        self._job = None
        if not self.spinning:
            return
        t = min(1.0, (time.monotonic() - self._t0) / self._dur)
        off = self._start + (self._final - self._start) * self.ease(t)
        self.move("strip", off - self._off, 0)
        self._off = off
        if t >= 1.0:
            self._land()
            return
        self._job = self.after(16, self._tick)

    def _land(self):
        self.spinning = False
        cx = self.winfo_width() // 2 if self.winfo_width() > 1 else 150
        self._burst(cx, self.winfo_height() // 2, 0)
        done, self._on_done = self._on_done, None
        if done:
            done()

    def _burst(self, cx, cy, frame):
        """A little shower of sparks from the middle of the marker."""
        if frame == 0:
            import math
            self._sparks = []
            for i in range(SPARKS):
                ang = i * (2 * math.pi / SPARKS) + random.random() * 0.3
                speed = 3.0 + random.random() * 4.0
                item = self.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=self.pal["accent"], outline="",
                                        tags=("spark",))
                self._sparks.append([item, math.cos(ang) * speed, math.sin(ang) * speed])
        if frame >= 22:
            self.delete("spark")
            self._job = None
            return
        for item, vx, vy in self._sparks:
            self.move(item, vx, vy)
        if frame in (8, 14):
            self.itemconfigure("spark", fill=self.pal["fg"] if frame == 8 else self.pal["muted"])
        self._job = self.after(22, lambda: self._burst(cx, cy, frame + 1))

    def stop(self):
        self.spinning = False
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None


# ================================================================ the tab
class PickPanel(tk.Frame):
    source_factory = staticmethod(SteamSource)            # tests put a fake in here
    steam_opener = staticmethod(open_in_steam)            # ... and a stand-in for the Steam app here

    def __init__(self, parent, tool):
        super().__init__(parent)
        self.tool = tool
        self.source = self.source_factory()
        saved = load_config().get(CONFIG_KEY)
        saved = saved if isinstance(saved, dict) else {}
        mode = saved.get("mode") if saved.get("mode") in sp.MODE_LABELS else "random"
        source = saved.get("source") if saved.get("source") in sp.SOURCE_LABELS else "library"
        self.source_var = tk.StringVar(value=sp.SOURCE_LABELS[source])
        try:
            bias = max(0, min(100, int(saved.get("bias", sp.DEFAULT_BIAS))))
        except (TypeError, ValueError):
            bias = sp.DEFAULT_BIAS
        self.mode_var = tk.StringVar(value=sp.MODE_LABELS[mode])
        self.bias_var = tk.IntVar(value=bias)
        self.free_var = tk.BooleanVar(value=bool(saved.get("exclude_free")))
        self.open_now_var = tk.BooleanVar(value=bool(saved.get("open_now")))
        self.known_free = set()        # appids found to be free to play (never offered while 'exclude free' is on)
        self.cache = None              # {"text", "sid", "appids", "played"}
        self.busy = False
        self.readable = None           # None = not checked yet, True / False after a load
        self.last_pick = None
        self.result = None
        self._cancel = threading.Event()
        self._reveal_jobs = []
        self._photos = []
        self._gen = 0                  # a job whose generation is out of date is ignored (the person left / started another)

        form = tk.Frame(self)
        form.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(form, text="Steam ID / profile:").grid(row=0, column=0, sticky="w")
        self.entry = tk.Entry(form, textvariable=tool.steam_var, width=26)
        self.entry.grid(row=0, column=1, sticky="w", padx=6)
        self.entry.bind("<Return>", lambda e: self.start())
        self.pick_btn = tk.Button(form, text="Pick a random game", font=("Segoe UI", 10, "bold"), padx=12,
                                  command=self.start)
        self.pick_btn.grid(row=0, column=2, padx=(10, 0))
        self.refresh_btn = tk.Button(form, text="Reload profile", command=self.reload)
        self.refresh_btn.grid(row=0, column=3, padx=6)
        tk.Label(form, text="Pick from:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.source_box = ttk.Combobox(form, textvariable=self.source_var, state="readonly", width=23,
                                       values=[label for _k, label in sp.SOURCES])
        self.source_box.grid(row=1, column=1, sticky="w", padx=6, pady=(6, 0))
        self.source_box.bind("<<ComboboxSelected>>", lambda e: self.source_changed())
        tk.Label(form, text="A profile name, a profile link or the long number all work. Your library needs "
                            "'Game details' to be public; the wishlist needs a public wishlist.",
                 fg="#666666", font=("Segoe UI", 8), anchor="w", justify="left", wraplength=620).grid(
            row=2, column=0, columnspan=4, sticky="w", pady=(2, 0))

        box = tk.LabelFrame(self, text=" Which games come up more often? ")
        box.pack(fill="x", padx=10, pady=(10, 0))
        row = tk.Frame(box)
        row.pack(fill="x", padx=8, pady=(6, 2))
        self.mode_box = ttk.Combobox(row, textvariable=self.mode_var, state="readonly", width=32,
                                     values=[label for _k, label in sp.MODES])
        self.mode_box.pack(side="left")
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self.mode_changed())
        self.free_check = tk.Checkbutton(box, text="Exclude free games (free to play)", variable=self.free_var,
                                         command=self._save_options, anchor="w")
        self.free_check.pack(fill="x", padx=8, pady=(0, 2))
        self.open_now_check = tk.Checkbutton(box, text="Open the game right away once it is picked (games you own)",
                                             variable=self.open_now_var, command=self._save_options, anchor="w")
        self.open_now_check.pack(fill="x", padx=8, pady=(0, 2))
        self.bias_frame = tk.Frame(row)
        tk.Label(self.bias_frame, text="  How strongly:").pack(side="left")
        self.bias_scale = tk.Scale(self.bias_frame, from_=0, to=100, orient="horizontal", length=170,
                                   variable=self.bias_var, showvalue=False, command=lambda v: self._bias_moved())
        self.bias_scale.pack(side="left", padx=(4, 0))
        self.bias_label = tk.Label(self.bias_frame, width=5)
        self.bias_label.pack(side="left")
        self.weight_note = tk.Label(box, anchor="w", justify="left", fg="#666666", font=("Segoe UI", 8), wraplength=620)
        self.weight_note.pack(fill="x", padx=8, pady=(0, 6))

        self.reel = Reel(self)
        self.reel.pack(fill="x", padx=10, pady=(12, 0))

        self.card = tk.Frame(self)                      # shown once there is a result (see reveal)
        self.art = tk.Label(self.card, anchor="n")
        self.art.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 14))
        info = tk.Frame(self.card)
        info.grid(row=0, column=1, sticky="nw")
        self.name_label = tk.Label(info, text="", font=("Segoe UI", 15, "bold"), anchor="w", justify="left",
                                   wraplength=420)
        self.name_label.pack(fill="x")
        self.sub_label = tk.Label(info, text="", anchor="w", justify="left", fg="#666666", wraplength=420)
        self.sub_label.pack(fill="x", pady=(2, 6))
        grid = tk.Frame(info)
        grid.pack(fill="x")
        self.stat = {}
        for i, (key, label) in enumerate((("hours", "Hours played"), ("last", "Last played"),
                                          ("ach", "Achievements"))):
            tk.Label(grid, text=label + ":", anchor="w", width=14).grid(row=i, column=0, sticky="w", pady=1)
            val = tk.Label(grid, text="", anchor="w", font=("Segoe UI", 10, "bold"))
            val.grid(row=i, column=1, sticky="w", pady=1)
            self.stat[key] = val
        self.ach_bar = ttk.Progressbar(info, maximum=100, length=260)
        self.profile_note = tk.Label(info, text="", anchor="w", justify="left", fg="#666666", font=("Segoe UI", 8),
                                     wraplength=420)
        self.profile_note.pack(fill="x", pady=(4, 0))
        btns = tk.Frame(info)
        btns.pack(fill="x", pady=(8, 0))
        self.library_btn = tk.Button(btns, text="Open in library", command=self.open_in_library, state="disabled")
        self.library_btn.pack(side="left")
        self.launch_btn = tk.Button(btns, text="Launch game", command=self.launch_game, state="disabled")
        self.launch_btn.pack(side="left", padx=6)
        self.open_btn = tk.Button(btns, text="Open on Steam", command=self.open_steam, state="disabled")
        self.open_btn.pack(side="left")
        self.again_btn = tk.Button(btns, text="Pick again", command=self.start, state="disabled")
        self.again_btn.pack(side="left", padx=6)

        self.status = tk.Label(self, text="", anchor="w", justify="left", fg="#444444", wraplength=640)
        self.status.pack(fill="x", padx=10, pady=(10, 8))
        self.help = tk.LabelFrame(self, text=" Reading your library didn't work ")
        tk.Label(self.help, text="A free Steam Web API key makes this reliable: paste it here and press Reload profile.",
                 anchor="w", justify="left", wraplength=600).pack(fill="x", padx=8, pady=(6, 2))
        steam_key = [k for k in apikeys.KEYS if k["id"] == "steam_web"][0]
        self.key_row = apikeys.KeyRow(self.help, steam_key, wrap=580, attention="always")
        self.key_row.pack(fill="x", padx=8, pady=(2, 4))
        self.copy_btn = tk.Button(self.help, text="Copy details", command=self.copy_details)
        self.copy_btn.pack(anchor="w", padx=8, pady=(0, 8))
        self.diag_text = ""
        self.set_playtime_state(None)
        self.mode_changed(save=False)

    # ---------------------------------------------------------------- settings
    def mode_id(self):
        for k, label in sp.MODES:
            if label == self.mode_var.get():
                return k
        return "random"

    def _bias_moved(self):
        self.bias_label.config(text=f"{self.bias_var.get()}%")
        self._save_options()

    def mode_changed(self, save=True):
        if self.mode_id() == "less":
            self.bias_frame.pack(side="left", padx=(8, 0))
        else:
            self.bias_frame.pack_forget()
        self.bias_label.config(text=f"{self.bias_var.get()}%")
        if save:
            self._save_options()

    def _save_options(self):
        save_config({CONFIG_KEY: {"mode": self.mode_id(), "bias": int(self.bias_var.get()),
                                  "source": self.source_id(), "exclude_free": bool(self.free_var.get()),
                                  "open_now": bool(self.open_now_var.get())}})

    def source_id(self):
        for k, label in sp.SOURCES:
            if label == self.source_var.get():
                return k
        return "library"

    def source_changed(self):
        self._save_options()
        self.set_playtime_state(self.readable)

    def set_playtime_state(self, readable):
        """None = unknown yet, True = the profile's game details can be read, False = they can't."""
        self.readable = readable
        library = self.source_id() == "library"
        if readable is False:
            self.mode_box.config(state="disabled")
            self.bias_scale.config(state="disabled")
            if library:
                self.weight_note.config(text="Your library couldn't be read, so there's nothing to weigh. See the "
                                             "message below, then press Reload profile.")
            else:
                self.weight_note.config(text="Playtime couldn't be read (private game details, or Steam's page didn't "
                                             "show it), so every game has the same chance. Press Reload profile "
                                             "after fixing it.")
        else:
            self.mode_box.config(state="readonly")
            self.bias_scale.config(state="normal")
            if readable:
                self.weight_note.config(text="Your game details are public, so the picker knows how long you've played "
                                             "each game.")
            else:
                self.weight_note.config(text="Favouring less played games needs your profile's game details to be "
                                             "public (Steam > Edit Profile > Privacy Settings). It is checked when "
                                             "your profile loads.")

    def effective_mode(self):
        return "random" if self.readable is False else self.mode_id()

    # ---------------------------------------------------------------- picking
    def set_busy(self, busy):
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.pick_btn.config(state=state)
        self.refresh_btn.config(state=state)
        self.source_box.config(state="disabled" if busy else "readonly")
        self.again_btn.config(state="disabled" if busy or self.result is None else "normal")

    def reload(self):
        self.cache = None
        self.start()

    def start(self):
        if self.busy:
            return
        text = self.tool.steam_var.get().strip()
        if not text:
            self.status.config(text="Enter your Steam ID or profile name first.")
            return
        save_config({"steam_id": text})
        self._clear_result()
        self.help.pack_forget()
        self.copy_btn.config(text="Copy details")
        self.card.pack_forget()
        self._gen += 1
        self._cancel.clear()
        self.set_busy(True)
        self.reel.show_text("Looking for something to play…")
        self.status.config(text="Reading your wishlist…")
        cfg = load_config()
        region = cfg.get("wishlist_region")
        from toolbox_app.tools.steam import GG_REGIONS, steam_cc
        cc = steam_cc(region) if region in GG_REGIONS else "us"
        args = (self._gen, text, self.effective_mode(), int(self.bias_var.get()), cc, self.last_pick, self.source_id(),
                bool(self.free_var.get()))
        threading.Thread(target=self._job, args=args, daemon=True).start()

    def _job(self, gen, text, mode, bias, cc, avoid, source="library", exclude_free=False):
        post = lambda *m: self.tool.post("sp_" + m[0], gen, *m[1:])          # noqa: E731
        try:
            src = self.source
            cache = self.cache
            if cache is None or cache["text"] != text:
                sid = src.resolve(text)
                post("status", "Reading your game library\u2026")
                cache = {"text": text, "sid": sid, "played": src.owned(sid), "wishlist": None}
                post("loaded", cache)
            sid, played = cache["sid"], cache["played"]
            what = "library" if source == "library" else "wishlist"
            if source == "library":
                if played is None:
                    explain = getattr(src, "explain", None)
                    only_private = not explain or (getattr(src, "private", False) and not getattr(src, "problem", ""))
                    post("diag", getattr(src, "details_text", lambda: "")(), not only_private)
                    post("error", explain() if explain else sp.LIBRARY_PRIVATE)
                    return
                appids = sp.library_pool(played)
                if not appids:
                    post("error", "No games found in your library.")
                    return
            else:
                if cache["wishlist"] is None:
                    cache["wishlist"] = src.wishlist(sid)
                appids = cache["wishlist"]
                if not appids:
                    post("error", "No wishlist items found. Either the wishlist is empty, or it isn't public. "
                                  "In Steam: Profile > Edit Profile > Privacy Settings > set 'Game details' to Public.")
                    return
            post("status", f"Found {len(appids)} games.")
            if played is None:
                mode = "random"
            excluded = set(self.known_free) if exclude_free else set()
            skipped, winner_details = 0, None
            while True:
                candidates = [a for a in appids if a not in excluded]
                if not candidates:
                    post("error", "Every game I checked is free to play, so there is nothing left to pick. "
                                  "Switch off \u201cExclude free games\u201d to include them.")
                    return
                winner = sp.pick(candidates, played, mode, bias, avoid=[avoid] if avoid else [])
                if winner is None:
                    post("error", f"Nothing to pick: every game in your {what} has been played already. "
                                  "Choose \u201cCompletely random\u201d or \u201cFavour games I've played less\u201d instead.")
                    return
                if not exclude_free:
                    break
                # whether a game is free is only known from its store page, so the winner is checked and, if it
                # is free to play, replaced by another draw
                winner_details = src.details(winner, cc)
                if not (winner_details and winner_details.get("is_free")):
                    break
                excluded.add(winner)
                self.known_free.add(winner)
                skipped += 1
                if skipped >= MAX_FREE_SKIPS:
                    post("error", f"The last {skipped} games I drew were all free to play. Try again, or switch "
                                  "off \u201cExclude free games\u201d.")
                    return
                post("status", f"Skipping a free game ({skipped})\u2026")
            post("status", "Spinning…")
            others = [a for a in appids if a != winner and a not in excluded]
            pool = random.sample(others, min(REEL_DISTINCT, len(others))) if others else []
            strip = sp.reel_strip(pool + [winner], winner, REEL_CARDS, REEL_WIN_INDEX)
            wanted = list(dict.fromkeys(strip))
            with ThreadPoolExecutor(max_workers=6) as ex:
                futures = {a: ex.submit(src.image, a) for a in wanted}
                details_future = None if winner_details else ex.submit(src.details, winner, cc)
                ach_future = None
                prof = sp.describe(played, winner)
                if prof and prof["owned"]:
                    ach_future = ex.submit(src.achievements, sid, winner)
                images = {}
                for a, fut in futures.items():
                    try:
                        images[a] = fut.result(timeout=60)
                    except Exception:  # noqa: BLE001
                        images[a] = None
                details = winner_details or details_future.result(timeout=60)
                ach = ach_future.result(timeout=60) if ach_future else None
            post("ready", {"winner": winner, "strip": strip, "images": images, "details": details or {},
                           "profile": prof, "ach": ach, "readable": played is not None, "mode": mode,
                           "total": len(appids), "source": source, "free_skipped": exclude_free,
                           "name_hint": ((played or {}).get(winner) or {}).get("name") or ""})
        except requests.RequestException as e:
            post("error", f"Network error: {e}")
        except ValueError as e:
            post("error", str(e))
        except Exception as e:  # noqa: BLE001
            log_error()
            post("error", f"Something went wrong: {e}")

    # ---------------------------------------------------------------- messages from the worker
    def handle_message(self, msg):
        kind, gen = msg[0], msg[1]
        if gen != self._gen:
            return
        if kind == "sp_status":
            self.status.config(text=msg[2])
        elif kind == "sp_loaded":
            self.cache = msg[2]
            self.set_playtime_state(msg[2]["played"] is not None)
        elif kind == "sp_diag":
            self.diag_text = msg[2]
            if msg[3]:
                self.help.pack(fill="x", padx=10, pady=(10, 0), before=self.reel)
        elif kind == "sp_error":
            self.set_busy(False)
            self.reel.show_text("Press “Pick a random game”")
            self.status.config(text=msg[2])
        elif kind == "sp_ready":
            self.show_pick(msg[2])

    # ---------------------------------------------------------------- the spin and the result
    def show_pick(self, res):
        self.result = res
        photos = {a: _photo(b, Reel.CARD_W) for a, b in res["images"].items()}
        res["photos"] = photos
        self.status.config(text="Spinning…")
        self.reel.spin(res["strip"], REEL_WIN_INDEX, photos, ANIM_MS, lambda: self.reveal(res))

    def _clear_result(self):
        for job in self._reveal_jobs:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self._reveal_jobs = []
        self.result = None
        self.art.config(image="")
        self._photos = []
        self.name_label.config(text="")
        self.sub_label.config(text="")
        for v in self.stat.values():
            v.config(text="")
        self.ach_bar.pack_forget()
        self.ach_bar["value"] = 0
        self.profile_note.config(text="")
        self.open_btn.config(state="disabled")
        self.library_btn.config(state="disabled")
        self.launch_btn.config(state="disabled")
        self.again_btn.config(state="disabled")

    def _later(self, ms, fn):
        self._reveal_jobs.append(self.after(ms, fn))

    def reveal(self, res):
        """The landed game: its picture and name pop in, then the lines appear one after another."""
        self.card.pack(fill="x", padx=10, pady=(10, 0), before=self.status)
        d = res["details"]
        appid = res["winner"]
        name = d.get("name") or res.get("name_hint") or f"App {appid}"
        self.last_pick = appid
        big = _photo(res["images"].get(appid), 300)
        if big is not None:
            self._photos = [big]
            self.art.config(image=big)
        self.name_label.config(text=name)
        bits = []
        rel = (d.get("release_date") or {}).get("date")
        if rel:
            bits.append("Released " + rel)
        genres = ", ".join(g.get("description", "") for g in (d.get("genres") or [])[:3] if g.get("description"))
        if genres:
            bits.append(genres)
        po = d.get("price_overview") or {}
        if res.get("source") == "library":
            pass                                            # you own it: its price on the store isn't interesting
        elif d.get("is_free"):
            bits.append("Free to play")
        elif po.get("final_formatted"):
            bits.append(po["final_formatted"] + (f"  (-{po['discount_percent']}%)" if po.get("discount_percent") else ""))
        self.sub_label.config(text="   ·   ".join(bits))
        total = res["total"]
        where = "in your library" if res.get("source") == "library" else "on your wishlist"
        self.status.config(text=f"Picked from {total} game{'s' if total != 1 else ''} {where}"
                                f"{' (favouring games you played less)' if res['mode'] == 'less' else ''}"
                                f"{' (only unplayed games)' if res['mode'] == 'unplayed' else ''}"
                                f"{' (free games left out)' if res.get('free_skipped') else ''}.")
        self.open_btn.config(state="normal")
        self.library_btn.config(state="normal")
        self.launch_btn.config(state="normal" if self.owns(res) else "disabled")
        self.set_busy(False)
        if self.open_now_var.get() and self.owns(res):
            self.launch_game()                              # "Open the game right away" is on
        prof = res["profile"]
        if prof is None:
            for v in self.stat.values():
                v.config(text="—")
            self._later(REVEAL_MS, lambda: self.profile_note.config(text=sp.PRIVATE_NOTE))
            return
        self._later(REVEAL_MS, lambda: self.stat["hours"].config(text=prof["hours"]))
        self._later(REVEAL_MS * 2, lambda: self.stat["last"].config(text=prof["last"]))
        if not prof["owned"]:
            self._later(REVEAL_MS * 3, lambda: self.stat["ach"].config(text="Not played yet"))
        else:
            ach = res["ach"]
            self._later(REVEAL_MS * 3, lambda: self.stat["ach"].config(
                text=sp.achievements_text(ach) if ach is not None else "Couldn't be read"))
            if ach is None:
                self._later(REVEAL_MS * 4, lambda: self.profile_note.config(
                    text="Steam didn't show the achievements for this game (the game may not have any, or its stats "
                         "are hidden)."))
            elif ach[1]:
                self._later(REVEAL_MS * 3, lambda: self._fill_bar(ach[0] * 100 / ach[1]))

    def _fill_bar(self, target, step=0):
        """The achievements bar fills up smoothly."""
        if not self.winfo_exists():
            return
        self.ach_bar.pack(anchor="w", pady=(4, 0), before=self.profile_note)
        steps = 14
        self.ach_bar["value"] = target * min(step, steps) / steps
        if step < steps:
            self._later(30, lambda: self._fill_bar(target, step + 1))

    def copy_details(self):
        try:
            self.clipboard_clear()
            self.clipboard_append(self.diag_text or "(nothing to copy yet)")
            self.copy_btn.config(text="Copied \u2713  (paste it in a message to the developer)")
        except tk.TclError:
            pass

    @staticmethod
    def owns(res):
        """True when the picked game is in the person's library (a wishlist game can't be launched)."""
        if res.get("source") == "library":
            return True
        prof = res.get("profile")
        return bool(prof and prof.get("owned"))

    def _steam_link(self, url, what):
        try:
            self.steam_opener(url)
        except OSError:
            self.status.config(text="I couldn't reach the Steam app. Is Steam installed on this PC?")
        else:
            self.status.config(text=what)

    def open_in_library(self):
        """Shows the game inside the Steam app: its library page when you own it, its store page when not."""
        if not self.result:
            return
        appid = self.result["winner"]
        if self.owns(self.result):
            self._steam_link(f"steam://nav/games/details/{appid}", "Opening the game in your Steam library\u2026")
        else:
            self._steam_link(f"steam://store/{appid}", "You don't own this one yet, so Steam shows its store page.")

    def launch_game(self):
        """Tells Steam to start the picked game."""
        if self.result and self.owns(self.result):
            self._steam_link(f"steam://rungameid/{self.result['winner']}", "Asking Steam to start the game\u2026")

    def open_steam(self):
        if self.result:
            webbrowser.open(f"https://store.steampowered.com/app/{self.result['winner']}/")

    def shutdown(self):
        self._gen += 1
        self._cancel.set()
        self.reel.stop()
        for job in self._reveal_jobs:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self._reveal_jobs = []
