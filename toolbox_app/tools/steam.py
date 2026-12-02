"""Steam Wishlist Prices: compare your wishlist with the lowest key prices (GG.deals)."""
import re
import threading
import time
import tkinter as tk
import webbrowser
import xml.etree.ElementTree as ET
from tkinter import messagebox, ttk
from urllib.parse import quote

import requests

from toolbox_app import keyhint
from toolbox_app import notify
from toolbox_app.core import BaseTool, load_config, log_error, save_config, to_float


STEAM_HEADERS = {"User-Agent": "Mozilla/5.0 (Toolbox wishlist checker)"}


GGDEALS_URL = "https://api.gg.deals/v1/prices/by-steam-app-id/"


GG_BATCH = 50


GG_LIMIT_PER_MIN = 100   # GG.deals free plan: 100 records per minute


GG_REGIONS = {"au": "AUD", "be": "EUR", "br": "BRL", "ca": "CAD", "ch": "CHF", "de": "EUR",
              "dk": "DKK", "es": "EUR", "eu": "EUR", "fi": "EUR", "fr": "EUR", "gb": "GBP",
              "ie": "EUR", "it": "EUR", "nl": "EUR", "no": "NOK", "pl": "PLN", "se": "SEK",
              "us": "USD"}


CURRENCY_SYMBOLS = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}


class GGAuthError(ValueError):
    pass


class RateLimited(Exception):
    pass


NOT_SELECTED = "Not selected"


def region_label(code):
    return f"{code} ({GG_REGIONS[code]})"


def steam_cc(region):
    """Steam store country code for a GG.deals region ('eu' has no Steam equivalent)."""
    return "de" if region == "eu" else region


def money(v, cur):
    sym = CURRENCY_SYMBOLS.get(cur)
    return f"{sym}{v:,.2f}" if sym else f"{v:,.2f} {cur or ''}".strip()


def resolve_steam_id(text):
    """Accepts a vanity name (predmarble), a profile URL, or a 17-digit SteamID64."""
    text = text.strip().rstrip("/")
    m = re.search(r"steamcommunity\.com/(?:id|profiles)/([^/?#]+)", text)
    if m:
        text = m.group(1)
    if re.fullmatch(r"\d{17}", text):
        return text
    r = requests.get(f"https://steamcommunity.com/id/{quote(text)}/?xml=1",
                     headers=STEAM_HEADERS, timeout=30)
    r.raise_for_status()
    try:
        root = ET.fromstring(r.content)
    except ET.ParseError:
        raise ValueError(f'Couldn\'t read a Steam profile for "{text}".')
    sid = root.findtext("steamID64")
    if not sid:
        raise ValueError(f'No Steam profile found for "{text}".')
    return sid


def get_wishlist(steamid):
    r = requests.get("https://api.steampowered.com/IWishlistService/GetWishlist/v1/",
                     params={"steamid": steamid}, headers=STEAM_HEADERS, timeout=30)
    r.raise_for_status()
    items = (r.json().get("response") or {}).get("items") or []
    return [int(i["appid"]) for i in items if "appid" in i]


def steam_details(appid, cc, cancel):
    """Name + current Steam price for one app, or None if unavailable."""
    for attempt in range(4):
        if cancel.is_set():
            return None
        r = requests.get("https://store.steampowered.com/api/appdetails",
                         params={"appids": appid, "cc": cc, "filters": "basic,price_overview,release_date"},
                         headers=STEAM_HEADERS, timeout=30)
        if r.status_code == 429:  # rate limited: wait and retry
            time.sleep(20 * (attempt + 1))
            continue
        r.raise_for_status()
        entry = r.json().get(str(appid)) or {}
        if not entry.get("success"):
            return None
        return entry.get("data") or {}
    return None


def gg_error_text(r):
    try:
        body = r.json()
        data = body.get("data") if isinstance(body, dict) else None
        if isinstance(data, dict) and data.get("message"):
            return str(data["message"])
        if isinstance(body, dict) and body.get("message"):
            return str(body["message"])
    except ValueError:
        pass
    return (r.text or "").strip()[:200] or "no details"


def ggdeals_prices(appids, region, key):
    # The comma-separated id list is put in the URL as plain commas (as in GG.deals' docs)
    # instead of letting requests encode them as %2C.
    url = (f"{GGDEALS_URL}?ids={','.join(str(a) for a in appids)}"
           f"&key={quote(key, safe='')}&region={region}")
    r = requests.get(url, timeout=30)
    if r.status_code == 429:
        raise RateLimited()
    if r.status_code in (401, 403):
        raise GGAuthError("GG.deals rejected the API key. Double-check it.")
    if not r.ok:
        raise ValueError(f"GG.deals error {r.status_code}: {gg_error_text(r)}")
    body = r.json()
    if not body.get("success"):
        raise ValueError("GG.deals returned an error: " + str(body)[:200])
    return body.get("data") or {}


def deal_info(r):
    """-> (comparison text, sort value [higher = bigger key saving], row tag)"""
    if r["key_state"] in ("pending", "skipped"):
        return "", None, ""
    if r["key_state"] == "error":
        return "Key lookup failed", None, "none"
    if r.get("key") is None:
        return "No key price found", None, "none"
    if r.get("free"):
        return "Free on Steam", None, "none"
    if r.get("steam") is None:
        return "", None, "none"
    if r.get("key_cur") and r.get("cur") and r["key_cur"] != r["cur"]:
        return "Currency mismatch", None, "none"
    diff = r["steam"] - r["key"]
    pct = diff / r["steam"] * 100 if r["steam"] else 0
    if diff > 0.005:
        return f"Key is {money(diff, r.get('cur'))} cheaper ({pct:.0f}% off)", pct, "cheaper"
    if diff < -0.005:
        return f"Steam is {money(-diff, r.get('cur'))} cheaper", pct, "steam"
    return "Same price", 0.0, "none"


def widget_deals(rows, limit=6):
    """The games where a key is cheaper than Steam, biggest saving first, for the menu's wishlist widget."""
    found = []
    for r in rows:
        text, pct, tag = deal_info(r)
        if tag == "cheaper" and r.get("steam") is not None and r.get("key") is not None:
            found.append((pct or 0.0, {"name": r["name"], "steam": money(r["steam"], r.get("cur")),
                                       "key": money(r["key"], r.get("key_cur")), "pct": int(round(pct or 0))}))
    found.sort(key=lambda item: -item[0])
    return [d for _p, d in found[:limit]]


SPEED_NOTE = "Steam's web API is not the fastest, so the process takes a bit for big wishlists."


class SteamWishlistTool(BaseTool):
    TITLE = "Steam VS Keys"
    COLS = ("game", "steam", "key", "deal")
    TABS = [("prices", "Wishlist prices"), ("pick", "Random pick")]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config()
        self.busy = False
        self.rows = {}
        self._sort_col = None
        self._sort_rev = False
        self.nb = ttk.Notebook(self.body)
        self.nb.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        self.price_tab = tk.Frame(self.nb)
        self.pick_tab = tk.Frame(self.nb)
        self.nb.add(self.price_tab, text="Wishlist prices")
        self.nb.add(self.pick_tab, text="Random pick")
        b = self.price_tab
        self.steam_var = tk.StringVar(value=cfg.get("steam_id", ""))     # shared with the Random pick tab

        # --- inputs ---
        form = tk.Frame(b)
        form.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(form, text="Steam ID / profile:").grid(row=0, column=0, sticky="w")
        tk.Entry(form, textvariable=self.steam_var, width=24).grid(row=0, column=1, sticky="w", padx=6)
        tk.Label(form, text="Currency:").grid(row=0, column=2, sticky="e", padx=(12, 0))
        saved_region = cfg.get("wishlist_region")
        self.region_var = tk.StringVar(
            value=region_label(saved_region) if saved_region in GG_REGIONS else NOT_SELECTED)
        ttk.Combobox(form, textvariable=self.region_var, state="readonly", width=14,
                     values=[region_label(c) for c in GG_REGIONS]).grid(
            row=0, column=3, sticky="w", padx=6)

        tk.Label(form, text="GG.deals API key:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.key_var = tk.StringVar(value=cfg.get("ggdeals_key", ""))
        self.key_entry = tk.Entry(form, textvariable=self.key_var, width=44, show="*")
        self.key_entry.grid(row=1, column=1, columnspan=3, sticky="w", padx=6, pady=(6, 0))
        keyhint.watch(self.key_entry, self.key_var)                  # a thick red box while it is empty
        link = tk.Label(form, text="Get a free key", fg="#1a5fb4", cursor="hand2",
                        font=("Segoe UI", 9, "underline"))
        link.grid(row=1, column=4, sticky="w", padx=6, pady=(6, 0))
        link.bind("<Button-1>", lambda e: webbrowser.open("https://gg.deals/api/"))

        btns = tk.Frame(b)
        btns.pack(fill="x", padx=10, pady=8)
        self.go_btn = tk.Button(btns, text="Load wishlist", width=14,
                                font=("Segoe UI", 10, "bold"), command=self.start)
        self.go_btn.pack(side="left")
        self.stop_btn = tk.Button(btns, text="Stop", width=8, state="disabled", command=self.stop)
        self.stop_btn.pack(side="left", padx=6)
        tk.Button(btns, text="Open on Steam", command=self.open_steam).pack(side="right")
        tk.Button(btns, text="Open on Allkeyshop", command=self.open_allkeyshop).pack(
            side="right", padx=6)

        self.speed_note = tk.Label(b, text=SPEED_NOTE, anchor="w", justify="left", wraplength=640,
                                   fg="#666666", font=("Segoe UI", 9))
        self.speed_note.pack(fill="x", padx=10, pady=(0, 6))

        # --- results table ---
        frame = tk.Frame(b)
        frame.pack(fill="both", expand=True, padx=10)
        self.tree = ttk.Treeview(frame, columns=self.COLS, show="headings", selectmode="browse")
        heads = {"game": ("Game", 280), "steam": ("Steam price", 110),
                 "key": ("Lowest key price", 130), "deal": ("Comparison", 240)}
        for col, (label, width) in heads.items():
            self.tree.heading(col, text=label, command=lambda c=col: self.sort_by(c))
            self.tree.column(col, width=width, anchor="w")
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.tag_configure("cheaper", background="#e3f4e6")
        self.tree.tag_configure("steam", background="#fdf3e0")
        self.tree.tag_configure("none", foreground="#888888")
        self.tree.bind("<Double-1>", lambda e: self.open_allkeyshop())

        # --- status ---
        self.progress = ttk.Progressbar(b, maximum=100)
        self.progress.pack(fill="x", padx=10, pady=(8, 0))
        self.status = tk.Label(b, text="Enter your details and click Load wishlist. "
                                       "Double-click a game to look it up on Allkeyshop.",
                               anchor="w", fg="#444444", wraplength=640, justify="left")
        self.status.pack(fill="x", padx=10, pady=(2, 0))
        attr = tk.Label(b, text="Key prices powered by GG.deals", fg="#1a5fb4", cursor="hand2",
                        font=("Segoe UI", 9, "underline"), anchor="w")
        attr.pack(fill="x", padx=10, pady=(0, 8))
        attr.bind("<Button-1>", lambda e: webbrowser.open("https://gg.deals/"))

        from toolbox_app.tools.steam_picker import PickPanel
        self.picker = PickPanel(self.pick_tab, self)
        self.picker.pack(fill="both", expand=True)
        self.register_tabs(self.nb, [("prices", self.price_tab), ("pick", self.pick_tab)])
        self.start_polling()

    def destroy(self):
        picker = getattr(self, "picker", None)
        if picker is not None:
            picker.shutdown()
        super().destroy()

    def apply_theme_extras(self, pal):
        self.tree.tag_configure("cheaper", background=pal["row_good"])
        self.tree.tag_configure("steam", background=pal["row_warn"])
        self.tree.tag_configure("none", foreground=pal["muted"])

    # --- buttons ---
    def selected_row(self):
        sel = self.tree.selection()
        return (int(sel[0]), self.rows[int(sel[0])]) if sel else (None, None)

    def open_allkeyshop(self):
        appid, r = self.selected_row()
        if r:
            webbrowser.open("https://www.allkeyshop.com/blog/catalogue/search-"
                            + quote(r["name"]) + "/")

    def open_steam(self):
        appid, r = self.selected_row()
        if r:
            webbrowser.open(f"https://store.steampowered.com/app/{appid}/")

    def stop(self):
        self.cancel.set()
        self.status.config(text="Stopping...")

    def set_busy(self, busy):
        self.busy = busy
        self.go_btn.config(state="disabled" if busy else "normal")
        self.stop_btn.config(state="normal" if busy else "disabled")

    # --- table helpers ---
    def sort_by(self, col):
        if self._sort_col == col:
            reverse = not self._sort_rev
        else:
            reverse = (col == "deal")  # biggest key savings first
        self._sort_col, self._sort_rev = col, reverse

        def keyfn(iid):
            r = self.rows[int(iid)]
            return {"game": r["name"].lower(), "steam": r.get("steam"),
                    "key": r.get("key"), "deal": deal_info(r)[1]}[col]

        ids = list(self.tree.get_children(""))
        have = sorted((i for i in ids if keyfn(i) is not None), key=keyfn, reverse=reverse)
        missing = [i for i in ids if keyfn(i) is None]
        for idx, iid in enumerate(have + missing):
            self.tree.move(iid, "", idx)

    def upsert(self, appid, data):
        r = self.rows.setdefault(appid, {
            "name": f"App {appid}", "free": False, "steam": None, "cur": None,
            "key": None, "key_cur": None, "key_state": "pending"})
        r.update(data)
        if r["free"]:
            steam_text = "Free"
        elif r["steam"] is None:
            steam_text = "\u2014"
        else:
            steam_text = money(r["steam"], r["cur"])
        key_text = {"pending": "\u2026", "skipped": "\u2014", "none": "\u2014",
                    "error": "\u2014"}.get(
            r["key_state"]) or money(r["key"], r["key_cur"])
        text, _, tag = deal_info(r)
        vals = (r["name"], steam_text, key_text, text)
        iid = str(appid)
        if self.tree.exists(iid):
            self.tree.item(iid, values=vals, tags=(tag,))
        else:
            self.tree.insert("", "end", iid=iid, values=vals, tags=(tag,))

    # --- start a job ---
    def start(self):
        if self.busy:
            return
        steam_text = self.steam_var.get().strip()
        if not steam_text:
            self.status.config(text="Enter your Steam ID or profile name first.")
            return
        region = (self.region_var.get().split() or [""])[0].lower()
        if region not in GG_REGIONS:                       # "Not selected": can't run without a currency
            self.status.config(text="Choose a currency first (the Currency box).")
            return
        key = self.key_var.get().strip()
        save_config({"steam_id": steam_text, "wishlist_region": region, "ggdeals_key": key})

        self.tree.delete(*self.tree.get_children(""))
        self.rows.clear()
        self.progress["value"] = 0
        self.cancel.clear()
        self.set_busy(True)
        threading.Thread(target=self.worker, args=(steam_text, region, key), daemon=True).start()

    # --- background worker ---
    def sleep_cancellable(self, seconds, label):
        """Wait `seconds` (showing a countdown). Returns False if cancelled."""
        end = time.time() + seconds
        last = None
        while True:
            left = end - time.time()
            if left <= 0:
                return True
            if self.cancel.is_set():
                return False
            if int(left) != last and int(left) % 5 == 0:
                last = int(left)
                self.post("status", f"{label} ({int(left)}s)...")
            time.sleep(0.5)

    def wait_for_quota(self, used, k):
        """Stay under GG.deals' 100-records-per-minute limit. False if cancelled."""
        while True:
            now = time.time()
            recent = [(t, c) for t, c in used if now - t < 61]
            if sum(c for _, c in recent) + k <= GG_LIMIT_PER_MIN:
                return True
            wait = 61 - (now - min(t for t, _ in recent))
            if not self.sleep_cancellable(max(wait, 1), "Waiting for GG.deals rate limit"):
                return False

    def fetch_prices(self, chunk, region, key):
        for attempt in range(3):
            try:
                return ggdeals_prices(chunk, region, key)
            except RateLimited:
                if not self.sleep_cancellable(65, "GG.deals rate limit reached, waiting"):
                    return None
        raise ValueError("GG.deals rate limit reached (free keys allow 100 games per minute "
                         "and 1000 per hour). Try again later.")

    def worker(self, steam_text, region, key):
        cc = steam_cc(region)
        try:
            self.post("status", "Looking up Steam profile...")
            sid = resolve_steam_id(steam_text)
            self.post("status", "Reading wishlist...")
            appids = get_wishlist(sid)
            if not appids:
                self.post("error",
                          "No wishlist items found. Either the wishlist is empty, or it isn't "
                          "public. In Steam: Profile > Edit Profile > Privacy Settings > set "
                          "'Game details' to Public.")
                return
            n = len(appids)
            phase1_share = 50 if key else 100

            # Phase 1: Steam names + prices. Unreleased games are skipped.
            released, unreleased = [], 0
            for i, appid in enumerate(appids, 1):
                if self.cancel.is_set():
                    self.post("stopped")
                    return
                self.post("status", f"Getting Steam prices... {i}/{n}")
                data = steam_details(appid, cc, self.cancel) or {}
                if (data.get("release_date") or {}).get("coming_soon"):
                    unreleased += 1
                else:
                    po = data.get("price_overview") or {}
                    self.post("row", appid, {
                        "name": data.get("name") or f"App {appid}",
                        "free": bool(data.get("is_free")),
                        "steam": (po["final"] / 100) if "final" in po else None,
                        "cur": po.get("currency"),
                        "key_state": "pending" if key else "skipped",
                    })
                    released.append(appid)
                self.post("progress", i * phase1_share / n)
                time.sleep(0.35)

            # Phase 2: lowest key prices from GG.deals, in batches within the rate limit
            problems = []
            if key and released:
                used = []
                m = len(released)
                for start in range(0, m, GG_BATCH):
                    chunk = released[start:start + GG_BATCH]
                    if not self.wait_for_quota(used, len(chunk)):
                        self.post("stopped")
                        return
                    self.post("status", f"Getting key prices... {min(start + GG_BATCH, m)}/{m}")
                    try:
                        data = self.fetch_prices(chunk, region, key)
                        if data is None:  # cancelled while waiting
                            self.post("stopped")
                            return
                    except GGAuthError:
                        raise
                    except (ValueError, requests.RequestException) as e:
                        problems.append(str(e))
                        for appid in chunk:
                            self.post("row", appid, {"key_state": "error"})
                        used.append((time.time(), len(chunk)))
                        continue
                    used.append((time.time(), len(chunk)))
                    for appid in chunk:
                        entry = data.get(str(appid)) or {}
                        prices = entry.get("prices") or {}
                        kp = to_float(prices.get("currentKeyshops"))
                        self.post("row", appid, {
                            "key": kp,
                            "key_cur": prices.get("currency"),
                            "key_state": "ok" if kp is not None else "none",
                        })
                    self.post("progress", 50 + min(start + GG_BATCH, m) * 50 / m)
            self.post("done", len(released), bool(key), unreleased, problems)
        except requests.RequestException as e:
            self.post("error", f"Network error: {e}")
        except ValueError as e:
            self.post("error", str(e))

    # --- main-thread message handling ---
    def handle_message(self, msg):
        kind = msg[0]
        if str(kind).startswith("sp_"):
            self.picker.handle_message(msg)
            return
        if kind == "status":
            self.status.config(text=msg[1])
        elif kind == "progress":
            self.progress["value"] = msg[1]
        elif kind == "row":
            self.upsert(msg[1], msg[2])
        elif kind == "stopped":
            self.set_busy(False)
            self.status.config(text="Stopped.")
        elif kind == "error":
            self.set_busy(False)
            self.status.config(text=msg[1])
            messagebox.showwarning("Steam VS Keys", msg[1], parent=self.winfo_toplevel())
        elif kind == "done":
            shown, had_key, unreleased, problems = msg[1:]
            self.set_busy(False)
            self.progress["value"] = 100
            text = f"Done: {shown} games shown"
            if unreleased:
                text += f" ({unreleased} unreleased skipped)"
            text += "."
            if had_key:
                cheaper = sum(1 for r in self.rows.values() if deal_info(r)[2] == "cheaper")
                text += f" A key is cheaper than Steam for {cheaper} of them (green rows)."
            else:
                text += " Add a free GG.deals API key to see key prices."
            if problems:
                text += f" Some key prices couldn't be loaded: {problems[0]}"
            self.status.config(text=text)
            if had_key:
                try:
                    save_config({"wishlist_deals": widget_deals(self.rows.values())})      # shown by the menu's wishlist widget
                except Exception:                                    # noqa: BLE001 - the widget just keeps its old list
                    log_error()
            notify.send("Steam VS Keys", f"Your wishlist prices are ready ({shown} games).")
