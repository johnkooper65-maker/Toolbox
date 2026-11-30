"""18+ Scraper (was the R34 Extractor): search by tags, preview the first results, choose how many, download."""
import io
import os
import re
import threading
import time
import types
import tkinter as tk

from toolbox_app import dpi
import webbrowser
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from urllib.parse import urlparse

import requests

from toolbox_app import keyhint
from toolbox_app import notify
from toolbox_app.core import BaseTool, load_config, open_folder, save_config, unique_path
from toolbox_app.theme import PALETTES, apply_theme_tree
from toolbox_app.tools.videosites import SITES, SiteTab

# ---- Rule 34 needs the person's OWN free account key (nothing is built in) ----
KEY_URL = "https://rule34.xxx/index.php?page=account&s=options"


def parse_credentials(text):
    """(user id, api key) found in pasted text such as '&api_key=abc...&user_id=123', or (None, None)."""
    if not text:
        return None, None
    key = re.search(r"api_key=([0-9A-Za-z]+)", text)
    uid = re.search(r"user_id=(\d+)", text)
    return (uid.group(1) if uid else None), (key.group(1) if key else None)


def credentials():
    """(user id, api key) as saved by the person in this tool; the R34_USER_ID / R34_API_KEY environment
    variables work too (handy when developing). Either may be empty."""
    cfg = load_config()
    uid = str(cfg.get("r34_user_id", "") or os.environ.get("R34_USER_ID", "")).strip()
    key = str(cfg.get("r34_api_key", "") or os.environ.get("R34_API_KEY", "")).strip()
    return uid, key


def has_credentials():
    uid, key = credentials()
    return bool(uid and key)


def explain_reply(text):
    """A friendlier message for what the site sent instead of the data."""
    low = (text or "").lower()
    if "authenticat" in low or "api key" in low or "api_key" in low or "user_id" in low or "access denied" in low:
        return "The site did not accept your API key / user ID. Check both in the boxes above (Get a free key)."
    return (text or "").strip()[:200] or "empty response"


API_URL = "https://api.rule34.xxx/index.php"


PAGE_SIZE = 100


HEADERS = {"User-Agent": "r34-downloader/3.1"}


VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"}


EXCLUDED_TAGS = ["loli", "shota", "child", "toddler"]


AI_TAGS = [
    "ai_generated", "ai_assisted", "ai_art", "ai-generated",
    "stable_diffusion", "novelai", "midjourney", "pony_diffusion",
    "ai_mirror", "ai_hands",
]


BLOCKED = set(EXCLUDED_TAGS) | set(AI_TAGS)


def ext_of(url):
    return os.path.splitext(urlparse(url).path)[1].lower()


def build_tags(query):
    # Site limits tags per search, so only the key exclusions go in the query;
    # everything is re-checked locally in is_allowed().
    excludes = ["ai_generated", "ai_assisted"] + EXCLUDED_TAGS
    return " ".join(query.split() + [f"-{t}" for t in excludes])


def base_params(query, page, limit, as_json):
    params = {
        "page": "dapi", "s": "post", "q": "index",
        "limit": limit, "pid": page, "tags": build_tags(query),
    }
    uid, key = credentials()
    params["api_key"], params["user_id"] = key, uid
    if as_json:
        params["json"] = 1
    return params


def get_total(query):
    """Total number of matching posts (the XML response carries a count)."""
    r = requests.get(API_URL, params=base_params(query, 0, 1, False),
                     headers=HEADERS, timeout=30)
    r.raise_for_status()
    try:
        return int(ET.fromstring(r.text).attrib.get("count", 0))
    except ET.ParseError:
        raise ValueError(explain_reply(r.text))


def fetch_page(query, page):
    r = requests.get(API_URL, params=base_params(query, page, PAGE_SIZE, True),
                     headers=HEADERS, timeout=30)
    r.raise_for_status()
    if not r.text.strip():
        return []
    try:
        data = r.json()
    except ValueError:
        raise ValueError(explain_reply(r.text))
    return data if isinstance(data, list) else []


def is_allowed(post):
    if not post.get("file_url"):
        return False
    return not (set(post.get("tags", "").lower().split()) & BLOCKED)


def collect_posts(query, wanted, cancel):
    kept = []
    max_pages = wanted // PAGE_SIZE + 20  # buffer for posts removed by filters
    for page in range(max_pages):
        if cancel.is_set():
            break
        posts = fetch_page(query, page)
        if not posts:
            break
        kept.extend(p for p in posts if is_allowed(p))
        if len(kept) >= wanted:
            break
    return kept[:wanted]


def download(url, dest_dir, index, stop=None):
    """Save as <index>.<ext> (1 = top result). Never overwrites existing files."""
    dest = unique_path(dest_dir, str(index), ext_of(url) or ".bin")
    part = dest.with_name(dest.name + ".part")
    try:
        with requests.get(url, headers=HEADERS, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(part, "wb") as f:
                for chunk in r.iter_content(1024 * 256):
                    if stop is not None and stop.is_set():
                        raise OSError("cancelled")
                    f.write(chunk)
        part.rename(dest)
        return "saved"
    except (requests.RequestException, OSError):
        part.unlink(missing_ok=True)
        return "failed"


THUMB = 150            # preview picture size (pixels)
PREVIEW_BATCH = 20     # how many pictures each "Show more" adds
PREVIEW_COLS = 5


def thumb_url(post):
    url = post.get("preview_url") or post.get("sample_url")
    if url:
        return url
    f = post.get("file_url", "")
    return f if ext_of(f) in (".jpg", ".jpeg", ".png", ".gif", ".webp") else ""


def fetch_thumb(post):
    """Download one small preview picture; returns a PIL image or None."""
    try:
        from PIL import Image
        url = thumb_url(post)
        if not url:
            return None
        r = requests.get(url, headers=HEADERS, timeout=20)
        r.raise_for_status()
        img = Image.open(io.BytesIO(r.content))
        img.load()
        img = img.convert("RGB")
        img.thumbnail((THUMB, THUMB))
        return img
    except Exception:  # noqa: BLE001 - a missing thumbnail is not an error
        return None


class PreviewWindow(tk.Toplevel):
    """Scrollable grid of thumbnails with 'Show more' / 'Download...' / 'New search'."""

    def __init__(self, tool, query, total, pal):
        super().__init__(tool.winfo_toplevel())
        self.tool, self.pal = tool, pal
        self.title(f"Preview - {query}")
        self.geometry(f"{dpi.px(860)}x{dpi.px(640)}")
        self.minsize(dpi.px(560), dpi.px(420))
        self.transient(tool.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", tool.preview_cancel)
        self.photos = {}      # rank -> PhotoImage (kept so Tk doesn't drop them)
        self.thumbs = {}      # rank -> label holding the picture
        self.count = 0

        self.header = tk.Label(self, anchor="w", justify="left", wraplength=820,
                               text=f"{total:,} results for \"{query}\". Loading the first ones...")
        self.header.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(self, anchor="w", fg="#666666", wraplength=820, justify="left",
                 text="The number under each picture is its rank (#1 is saved as 1.jpg, and so on). "
                      "Click a picture to open it larger in your browser.").pack(
            fill="x", padx=10, pady=(0, 6))

        mid = tk.Frame(self)
        mid.pack(fill="both", expand=True, padx=10)
        self.canvas = tk.Canvas(mid, highlightthickness=0, bd=0)
        sb = tk.Scrollbar(mid, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.grid_frame = tk.Frame(self.canvas)
        self.win_id = self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.grid_frame.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-3, "units"))
        self.bind("<Button-5>", lambda e: self.canvas.yview_scroll(3, "units"))

        bar = tk.Frame(self)
        bar.pack(fill="x", padx=10, pady=10)
        self.more_btn = tk.Button(bar, text=f"Show {PREVIEW_BATCH} more", width=16,
                                  command=tool.preview_more, state="disabled")
        self.more_btn.pack(side="left")
        self.status = tk.Label(bar, text="", fg="#666666")
        self.status.pack(side="left", padx=10)
        tk.Button(bar, text="New search", width=12, command=tool.preview_cancel).pack(side="right")
        tk.Button(bar, text="Download...", width=14, font=("Segoe UI", 10, "bold"),
                  command=self.submit).pack(side="right", padx=6)
        tk.Label(bar, text="images").pack(side="right", padx=(2, 0))
        self.amount = tk.Entry(bar, width=7, justify="center", font=("Segoe UI", 11))
        self.amount.insert(0, str(load_config().get("r34_amount", 20)))
        self.amount.pack(side="right", ipady=2)
        self.amount.bind("<Return>", lambda e: self.submit())
        tk.Label(bar, text="Download").pack(side="right", padx=(0, 4))
        self.recolor(pal)

    def recolor(self, pal):
        self.pal = pal
        self.configure(bg=pal["bg"])
        self.canvas.configure(bg=pal["bg"])
        apply_theme_tree(self, pal)
        for lab in self.thumbs.values():
            lab.configure(bg=pal["surface"], fg=pal["muted"])

    def _wheel(self, event):
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def add_cells(self, start_rank, posts):
        for i, post in enumerate(posts):
            rank = start_rank + i
            idx = rank - 1
            cell = tk.Frame(self.grid_frame)
            cell.grid(row=idx // PREVIEW_COLS, column=idx % PREVIEW_COLS, padx=6, pady=6)
            box = tk.Frame(cell, width=THUMB, height=THUMB)
            box.pack_propagate(False)
            box.pack()
            lab = tk.Label(box, text="...", bg=self.pal["surface"], fg=self.pal["muted"],
                           cursor="hand2")
            lab.pack(fill="both", expand=True)
            ext = ext_of(post.get("file_url", ""))
            note = " \u25b6 video" if ext in VIDEO_EXTS else " GIF" if ext == ".gif" else ""
            tk.Label(cell, text=f"#{rank}{note}").pack()
            lab.bind("<Button-1>", lambda e, p=post: webbrowser.open(
                p.get("file_url") or p.get("sample_url") or ""))
            self.thumbs[rank] = lab
        self.count = start_rank + len(posts) - 1 if posts else self.count
        apply_theme_tree(self.grid_frame, self.pal)
        for lab in self.thumbs.values():
            lab.configure(bg=self.pal["surface"], fg=self.pal["muted"])

    def set_thumb(self, rank, pil_image):
        lab = self.thumbs.get(rank)
        if lab is None:
            return
        if pil_image is None:
            lab.config(text="no preview")
            return
        from PIL import ImageTk
        photo = ImageTk.PhotoImage(pil_image)
        self.photos[rank] = photo
        lab.config(image=photo, text="")

    def submit(self):
        """Read the amount box ('all' or a number) and hand it to the tool."""
        text = self.amount.get().strip().lower().replace(",", "")
        total = self.tool.total
        if text in ("all", "a"):
            n = total
        elif text.isdigit() and int(text) > 0:
            n = min(int(text), total)
        else:
            self.status.config(text=f"Type a number from 1 to {total:,}, or \"all\".")
            self.amount.focus_set()
            return
        if text.isdigit():
            save_config({"r34_amount": int(text)})
        self.tool.preview_download(n)

    def set_header(self, text):
        self.header.config(text=text)

    def set_state(self, busy, can_more, status=""):
        self.more_btn.config(state="disabled" if busy or not can_more else "normal")
        self.status.config(text=status)


def download_summary(saved, failed):
    """The text of the 'download finished' notification (no site or tool names: it shows on screen)."""
    return f"{saved} saved" + (f", {failed} failed" if failed else "") + "."


class R34Tool(BaseTool):
    TITLE = "18+ Scraper"
    TABS = [("rule34", "Rule 34")] + [(s["id"], s["tab"]) for s in SITES]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.state = "tags"   # "tags" or "count"
        self.query = ""
        self.total = 0
        self.pal = PALETTES["dark"]
        self.pv = None         # preview state (see start_preview)
        self.pv_gen = 0        # bumped whenever a preview is closed, so stale messages are ignored
        self.pv_win = None
        self._tl = threading.local()       # which request a worker thread belongs to
        self.job = types.SimpleNamespace(cancel=threading.Event())
        self.dest = None

        # tabs: the Rule 34 search/download chat, then one tab per other site (see videosites.py)
        self.tabs = ttk.Notebook(self.body)
        self.tabs.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        r34_tab = tk.Frame(self.tabs)
        self.tabs.add(r34_tab, text="Rule 34")
        self.site_tabs = []
        tab_ids = [("rule34", r34_tab)]
        for site in SITES:
            tab = SiteTab(self.tabs, site)
            self.tabs.add(tab, text=site["tab"])
            self.site_tabs.append(tab)
            tab_ids.append((site["id"], tab))
        self.register_tabs(self.tabs, tab_ids)

        cfg = load_config()
        form = tk.Frame(r34_tab)
        form.pack(fill="x", padx=8, pady=(8, 0))
        tk.Label(form, text="User ID:").grid(row=0, column=0, sticky="w")
        self.uid_var = tk.StringVar(value=str(cfg.get("r34_user_id", "")))
        self.uid_entry = tk.Entry(form, textvariable=self.uid_var, width=12)
        self.uid_entry.grid(row=0, column=1, sticky="w", padx=(6, 14))
        tk.Label(form, text="API key:").grid(row=0, column=2, sticky="w")
        self.key_var = tk.StringVar(value=str(cfg.get("r34_api_key", "")))
        self.key_entry = tk.Entry(form, textvariable=self.key_var, width=34, show="*")
        self.key_entry.grid(row=0, column=3, sticky="w", padx=(6, 10))
        keyhint.watch(self.key_entry, self.key_var)                  # a thick red box while it is empty
        link = tk.Label(form, text="Get a free key", fg="#1a5fb4", cursor="hand2", font=("Segoe UI", 9, "underline"))
        link.grid(row=0, column=4, sticky="w")
        link.bind("<Button-1>", lambda e: webbrowser.open(KEY_URL))
        self.key_hint = tk.Label(r34_tab, anchor="w", justify="left", fg="#666666", wraplength=700,
                                 text="Rule 34 only hands out its search results to people with their own free account: "
                                      "sign up or log in, open Account > Options and copy the API key and your user ID. "
                                      "You can also paste the whole line it shows (\"&api_key=...&user_id=...\") into the API key box.")
        self.key_hint.pack(fill="x", padx=8, pady=(2, 0))
        self.key_var.trace_add("write", lambda *a: self._creds_changed())
        self.uid_var.trace_add("write", lambda *a: self._creds_changed())

        self.log = scrolledtext.ScrolledText(
            r34_tab, wrap="word", state="disabled", font=("Segoe UI", 10)
        )
        self.log.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        self.log.tag_config("you", foreground="#1a5fb4")
        self.log.tag_config("bot", foreground="#222222")

        bottom = tk.Frame(r34_tab)
        bottom.pack(fill="x", padx=8, pady=(0, 8))
        self.entry = tk.Entry(bottom, font=("Segoe UI", 11))
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.entry.bind("<Return>", lambda e: self.on_send())
        from toolbox_app import tagsuggest                         # tags drop down as you type, like on rule34.xxx
        self.suggest = tagsuggest.TagSuggest(self.entry, self, tagsuggest.rule34_tags, enabled=lambda: self.state == "tags")
        self.btn = tk.Button(bottom, text="Send", width=8, command=self.on_send)
        self.btn.pack(side="left", padx=(6, 0))
        self.cancel_btn = tk.Button(bottom, text="Cancel", width=8, command=self.on_cancel)
        self.cancel_btn.pack(side="left", padx=(6, 0))

        if has_credentials():
            self.say("Hi! Enter the tags you want to search for (separated by spaces).")
        else:
            self.say("Hi! First fill in your Rule 34 user ID and API key above (use the \"Get a free key\" link), "
                     "then enter the tags you want to search for (separated by spaces).")
        self.set_input(True)
        self.start_polling()

    def apply_theme_extras(self, pal):
        self.pal = pal
        if self.pv_win is not None:
            self.pv_win.recolor(pal)
        self.log.tag_config("you", foreground=pal["link"])
        self.log.tag_config("bot", foreground=pal["fg"])

    # --- helpers ---
    def append(self, text, tag):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.config(state="disabled")
        self.log.see("end")

    def say(self, text):
        self.append("App: " + text, "bot")

    def set_input(self, enabled):
        state = "normal" if enabled else "disabled"
        self.entry.config(state=state)
        self.btn.config(state=state)
        self.cancel_btn.config(state="disabled" if enabled else "normal")
        if enabled:
            self.entry.focus_set()

    # --- one "request" = search -> preview -> collect -> download; Cancel stops all of it ---
    def new_job(self):
        self.job.cancel.set()
        self.job = types.SimpleNamespace(cancel=threading.Event())
        return self.job

    def spawn(self, fn, *args):
        job = self.job

        def run():
            self._tl.job = job
            fn(*args)
        threading.Thread(target=run, daemon=True).start()

    def stopped(self):
        job = getattr(self._tl, "job", None)
        return self.cancel.is_set() or (job is not None and job.cancel.is_set())

    def post(self, *msg):
        job = getattr(self._tl, "job", None)
        self.q.put(("job", job) + msg if job is not None else msg)

    def on_cancel(self):
        had_dest = self.dest
        self.close_preview()
        self.new_job()                      # old workers are told to stop; their late messages are dropped
        self.dest = None
        self.state = "tags"
        if had_dest:
            self.say(f"Cancelled. Files already downloaded stay in {had_dest}.")
        else:
            self.say("Cancelled.")
        self.say("Enter new search tags:")
        self.set_input(True)

    # --- user input ---
    def _creds_changed(self):
        """Keep what was typed (and take apart a pasted '&api_key=...&user_id=...' line)."""
        uid, key = parse_credentials(self.key_var.get())
        if key:
            self.key_var.set(key)
            if uid:
                self.uid_var.set(uid)
            return
        save_config({"r34_user_id": self.uid_var.get().strip(), "r34_api_key": self.key_var.get().strip()})

    def on_send(self):
        text = self.entry.get().strip()
        if not text:
            return
        if self.state == "tags" and not has_credentials():
            self.say("I need your Rule 34 user ID and API key first - fill them in above (the \"Get a free key\" "
                     "link opens the page where you can copy them).")
            return
        self.entry.delete(0, "end")
        self.append("You: " + text, "you")

        if self.state == "tags":
            self.query = text
            self.set_input(False)
            self.say("Searching... (press Cancel to stop)")
            self.new_job()
            self.spawn(self.count_worker, text)

        elif self.state == "count":
            t = text.lower().replace(",", "")
            if t in ("all", "a"):
                n = self.total
            elif t.isdigit() and int(t) > 0:
                n = min(int(t), self.total)
            else:
                self.say(f"Please enter a number from 1 to {self.total} (or \"all\").")
                return
            self.begin_collect(n)

    def begin_collect(self, n):
        self.set_input(False)
        self.say(f"Collecting {n} results... (press Cancel to stop)")
        self.new_job()
        self.spawn(self.collect_worker, self.query, n)

    # --- workers (background threads) ---
    def count_worker(self, query):
        try:
            total = get_total(query)
        except requests.RequestException as e:
            self.post("say", f"Search failed: {e}")
            self.post("ask_tags", "Try again - enter your search tags:")
            return
        except ValueError as e:
            self.post("say", f"Unexpected reply from the site: {e}")
            self.post("ask_tags", "Try again - enter your search tags:")
            return
        if total == 0:
            self.post("say", f'No results found for "{query}".')
            self.post("ask_tags", "Enter different search tags:")
        else:
            self.post("preview", total)

    # --- preview (background threads) ---
    def preview_worker(self, gen, pv):
        """Fetch the next batch of usable posts, then their thumbnails."""
        need = pv["shown"] + PREVIEW_BATCH
        try:
            while len(pv["buffer"]) < need and not pv["done"]:
                if self.stopped() or gen != self.pv_gen:
                    return
                posts = fetch_page(self.query, pv["page"])
                pv["page"] += 1
                if not posts:
                    pv["done"] = True
                    break
                pv["buffer"].extend(p for p in posts if is_allowed(p))
        except (requests.RequestException, ValueError) as e:
            self.post("pv_error", gen, str(e))
            return
        batch = pv["buffer"][pv["shown"]:need]
        start = pv["shown"] + 1
        pv["shown"] += len(batch)
        exhausted = pv["done"] and pv["shown"] >= len(pv["buffer"])
        self.post("pv_batch", gen, start, batch, exhausted)
        if batch:
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures = [(start + i, pool.submit(fetch_thumb, p)) for i, p in enumerate(batch)]
                for rank, fut in futures:
                    if self.stopped() or gen != self.pv_gen:
                        return
                    self.post("pv_thumb", gen, rank, fut.result())
        self.post("pv_ready", gen)

    def collect_worker(self, query, n):
        try:
            posts = collect_posts(query, n, types.SimpleNamespace(is_set=self.stopped))
        except (requests.RequestException, ValueError) as e:
            self.post("say", f"Collecting results failed: {e}")
            self.post("ask_tags", "Try again - enter your search tags:")
            return
        if self.stopped():
            return
        if not posts:
            self.post("say", "Nothing usable was left after filtering.")
            self.post("ask_tags", "Enter different search tags:")
            return
        if len(posts) < n:
            self.post("say", f"Only {len(posts)} usable results were available after filtering.")
        self.post("pick_folder", posts)

    def download_worker(self, posts, dest):
        counts = {"saved": 0, "failed": 0}
        total = len(posts)
        for i, p in enumerate(posts, 1):  # i = rank, 1 = top result
            if self.stopped():
                return
            url = p["file_url"]
            kind = "video" if ext_of(url) in VIDEO_EXTS else "file"
            self.post("say", f"[{i}/{total}] downloading {kind} as {i}{ext_of(url)}")
            counts[download(url, dest, i, types.SimpleNamespace(is_set=self.stopped))] += 1
            time.sleep(0.5)
        if self.stopped():
            return
        self.post(
            "say",
            f"Done! {counts['saved']} saved, {counts['failed']} failed.\n"
            f"Folder: {dest}",
        )
        self.post("ask_tags", "Want to search again? Enter new tags:")
        self.post("done", counts["saved"], counts["failed"], str(dest))

    # --- main-thread message handling ---
    def handle_message(self, msg):
        if msg[0] == "job":
            if msg[1] is not self.job:
                return          # belongs to a request that was cancelled
            msg = msg[2:]
        kind = msg[0]
        if kind == "say":
            self.say(msg[1])
        elif kind == "ask_tags":
            self.state = "tags"
            self.say(msg[1])
            self.set_input(True)
        elif kind == "ask_count":
            self.total = msg[1]
            self.state = "count"
            self.say(
                f"Found {self.total:,} total results. (Slightly fewer may be "
                "downloaded, since AI-tagged posts are filtered out.)\n"
                "How many would you like to download? Enter a number, or \"all\":"
            )
            self.set_input(True)
        elif kind == "preview":
            self.start_preview(msg[1])
        elif kind == "pv_batch":
            self.on_pv_batch(*msg[1:])
        elif kind == "pv_thumb":
            if msg[1] == self.pv_gen and self.pv_win is not None:
                self.pv_win.set_thumb(msg[2], msg[3])
        elif kind == "pv_ready":
            if msg[1] == self.pv_gen:
                self.pv["busy"] = False
                self.update_preview_state()
        elif kind == "pv_error":
            if msg[1] == self.pv_gen:
                self.say(f"Couldn't load more previews: {msg[2]}")
                self.pv["busy"] = False
                self.update_preview_state()
        elif kind == "pick_folder":
            self.choose_folder(msg[1])
        elif kind == "done":
            self.dest = None
            notify.send("Download finished", download_summary(msg[1], msg[2]))
            self.offer_open_folder(*msg[1:])

    # --- preview (main thread) ---
    def start_preview(self, total):
        self.total = total
        self.pv_gen += 1
        self.pv = {"buffer": [], "page": 0, "shown": 0, "done": False,
                   "busy": False, "exhausted": False}
        self.say(f"Found {total:,} results. Opening a preview of the first ones...")
        self.pv_win = PreviewWindow(self, self.query, total, self.pal)
        self.preview_more()

    def preview_more(self):
        pv = self.pv
        if pv is None or pv["busy"] or pv["exhausted"]:
            return
        pv["busy"] = True
        self.update_preview_state()
        self.spawn(self.preview_worker, self.pv_gen, pv)

    def on_pv_batch(self, gen, start, batch, exhausted):
        if gen != self.pv_gen or self.pv_win is None:
            return
        self.pv["exhausted"] = exhausted
        if not batch and start == 1:
            self.close_preview()
            self.say("Nothing usable was left after filtering.")
            self.state = "tags"
            self.say("Enter different search tags:")
            self.set_input(True)
            return
        self.pv_win.add_cells(start, batch)

    def update_preview_state(self):
        pv, win = self.pv, self.pv_win
        if win is None or pv is None:
            return
        busy = pv["busy"]
        shown = pv["shown"]
        if pv["exhausted"]:
            status = "That's every usable result."
        elif busy:
            status = "Loading..."
        else:
            status = ""
        win.set_header(f"{self.total:,} results for \"{self.query}\" - showing the first {shown}.")
        win.set_state(busy, not pv["exhausted"], status)

    def close_preview(self):
        self.pv_gen += 1       # makes any running preview thread stop
        if self.pv_win is not None:
            try:
                self.pv_win.destroy()
            except tk.TclError:
                pass
        self.pv_win = None

    def preview_download(self, n):
        """'Download...' in the preview window: the amount goes straight into the bot."""
        self.close_preview()
        self.state = "count"
        self.append(f"You: {n}", "you")
        self.begin_collect(n)

    def preview_cancel(self):
        self.on_cancel()

    def destroy(self):
        self.close_preview()
        super().destroy()

    def offer_open_folder(self, saved, failed, dest):
        """Pop-up shown when a download finishes: open the folder?"""
        text = f"Finished: {saved} saved" + (f", {failed} failed" if failed else "") + \
               f".\n\nOpen the folder?\n{dest}"
        if messagebox.askyesno("Download complete", text, parent=self.winfo_toplevel()):
            open_folder(dest)

    def choose_folder(self, posts):
        n_vid = sum(ext_of(p["file_url"]) in VIDEO_EXTS for p in posts)
        self.say(
            f"Ready: {len(posts)} files ({n_vid} videos). "
            "Pick a folder to save them in..."
        )
        folder = filedialog.askdirectory(
            parent=self.winfo_toplevel(), title="Choose where to save the files"
        )
        if not folder:
            self.say("No folder selected, so nothing was downloaded.")
            self.state = "tags"
            self.say("Enter new search tags:")
            self.set_input(True)
            return
        dest = Path(folder)
        self.say(f"Saving to {dest}")
        self.dest = dest
        self.spawn(self.download_worker, posts, dest)
