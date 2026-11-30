"""Extra tabs for the 18+ Scraper: download videos from other adult sites (Xvideos, Pornhub, XHamster, ...)
with yt-dlp. Adults only; only save what you are allowed to keep."""
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, scrolledtext, ttk
from urllib.parse import urlparse

from toolbox_app import jobs, jobs_schedule, notify
from toolbox_app.jobs import JobHost
from toolbox_app.core import (ANSI_RE, Cancelled, find_ffmpeg, load_config, open_folder,
                              save_config, yt_dlp)

MP3_QUALITIES = {"320 kbps": "320", "192 kbps (recommended)": "192", "128 kbps": "128"}
MP4_QUALITIES = {"Best available": None, "1080p": 1080, "720p": 720, "480p": 480, "360p": 360}
BROWSERS = ["None", "Chrome", "Edge", "Firefox", "Brave", "Opera", "Vivaldi"]

# tab title, text that must be in the link's host (None = any site yt-dlp knows), short help text
SITES = [
    {"tab": "Xvideos", "id": "xvideos", "key": "xvideos", "name": "Xvideos",
     "help": "Paste Xvideos video links, one per line (single videos)."},
    {"tab": "Pornhub", "id": "pornhub", "key": "pornhub", "name": "Pornhub",
     "help": "Paste Pornhub video links, one per line. Model / channel / playlist pages work too: "
             "tick the box below."},
    {"tab": "XHamster", "id": "xhamster", "key": "xhamster", "name": "XHamster",
     "help": "Paste XHamster video links, one per line. User / channel pages work too: tick the box below."},
    {"tab": "Other sites", "id": "other", "key": None, "name": "this site",
     "help": "Paste a link from any other site yt-dlp supports (XNXX, RedTube, YouPorn, SpankBang, Eporner, "
             "Tube8 and hundreds more), one per line."},
]

NOTICE = "Adults only. Only download things you're allowed to keep, for your own use."


def host_matches(url, key):
    """True when the link belongs to the site this tab is for (key None = any link)."""
    if key is None:
        return True
    host = (urlparse(url).hostname or "").lower()
    return key in host


def impersonation_available():
    """True when yt-dlp can pretend to be a real browser (needs the curl_cffi library). Pornhub and a few other
    sites answer plain scripted requests with a fake "410 Gone" / 403."""
    try:
        from yt_dlp.networking._curlcffi import CurlCFFIRH  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 - not installed, wrong version, or yt-dlp missing
        return False


def impersonate_target():
    try:
        from yt_dlp.networking.impersonate import ImpersonateTarget
        return ImpersonateTarget.from_str("chrome")
    except Exception:  # noqa: BLE001
        return None


MISSING_IMPERSONATION = (
    "This copy of Toolbox is missing the browser-impersonation library (curl_cffi). Pornhub and some other sites "
    "refuse downloads without it and answer \"410 Gone\". Rebuild with make_installer.bat (v13.3 installs it), or "
    "run:  py -m pip install \"yt-dlp[default,curl-cffi]\"")


def looks_blocked(message):
    """Errors that usually mean 'the site refused a script-like request' (worth one retry as a browser)."""
    low = message.lower()
    return any(k in low for k in ("410", "403", "429", "forbidden", "http error", "unable to download",
                                  "cloudflare", "ssl", "timed out", "connection"))


def explain_error(message, impersonation=True):
    low = message.lower()
    if ("410" in low or "403" in low) and not impersonation:
        hint = MISSING_IMPERSONATION
    elif "unsupported url" in low:
        hint = "That link isn't a video page yt-dlp understands. Open the video itself and copy its address."
    elif "age" in low and ("verif" in low or "restrict" in low or "confirm" in low):
        hint = "The site wants an age check or login. Pick your browser under \"Use my login from\" and try again."
    elif "403" in low or "login" in low or "sign in" in low or "premium" in low or "private" in low:
        hint = ("The site refused it. If you can watch it in your browser while logged in, pick that browser "
                "under \"Use my login from\" and try again.")
    elif "404" in low or "not found" in low or "removed" in low or "deleted" in low:
        hint = "The video seems to be gone, or the link is wrong."
    elif "ffmpeg" in low:
        hint = "ffmpeg is needed to join or convert the video; it wasn't found."
    else:
        return message
    return f"{message}\n    -> {hint}"


def build_options(dest, ffmpeg, hook, fmt, quality_label, page, max_items, browser, impersonate=False):
    """yt-dlp options for one download job (kept separate from the UI so it can be tested)."""
    opts = {
        "outtmpl": str(dest / "%(title).150s.%(ext)s"),
        "noplaylist": not page,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "ffmpeg_location": ffmpeg,
        "progress_hooks": [hook],
        "windowsfilenames": True,
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
    }
    if page:
        opts["outtmpl"] = str(dest / "%(playlist_title|Videos).80s" / "%(title).150s.%(ext)s")
        if max_items:
            opts["playlistend"] = int(max_items)
        opts["ignoreerrors"] = "only_download"       # one broken video must not stop the rest of the page
    if impersonate:                                  # every request looks like Chrome (second attempt)
        target = impersonate_target()
        if target is not None:
            opts["impersonate"] = target
    if browser and browser != "None":
        opts["cookiesfrombrowser"] = (browser.lower(),)
    if fmt == "mp3":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
             "preferredquality": MP3_QUALITIES.get(quality_label, "192")},
            {"key": "FFmpegMetadata"},
        ]
    else:
        h = MP4_QUALITIES.get(quality_label)
        cap = f"[height<={h}]" if h else ""
        opts["format"] = f"bv*{cap}[vcodec^=avc1]+ba[ext=m4a]/bv*{cap}+ba/b{cap}/b"
        opts["merge_output_format"] = "mp4"
    return opts


class SiteTab(JobHost, tk.Frame):
    """One tab: paste links, press Download."""

    def __init__(self, parent, site):
        super().__init__(parent)
        self.site = site
        self.JOB_TOOL = "18+ Scraper"
        self.JOB_PRIVATE = True
        self.busy = False
        self.cancel = threading.Event()
        self.alive = True
        import queue
        self.q = queue.Queue()
        self._after_id = None
        b = self

        tk.Label(b, text=site["help"], anchor="w", justify="left", wraplength=640).pack(
            fill="x", padx=10, pady=(10, 2))
        self.url_box = tk.Text(b, height=4, wrap="none", font=("Segoe UI", 10))
        self.url_box.pack(fill="x", padx=10)

        fmt = tk.Frame(b)
        fmt.pack(fill="x", padx=10, pady=(10, 0))
        self.fmt_var = tk.StringVar(value="mp4")
        tk.Radiobutton(fmt, text="Video (MP4)", variable=self.fmt_var, value="mp4",
                       command=self.update_qualities).pack(side="left")
        tk.Radiobutton(fmt, text="Audio only (MP3)", variable=self.fmt_var, value="mp3",
                       command=self.update_qualities).pack(side="left", padx=(12, 0))
        tk.Label(fmt, text="Quality:").pack(side="left", padx=(24, 4))
        self.quality = ttk.Combobox(fmt, state="readonly", width=22)
        self.quality.pack(side="left")
        self.update_qualities()

        page = tk.Frame(b)
        page.pack(fill="x", padx=10, pady=(8, 0))
        self.page_var = tk.BooleanVar(value=False)
        tk.Checkbutton(page, text="The link is a page with many videos (model / channel / playlist): "
                                  "download them", variable=self.page_var, anchor="w").pack(side="left")
        tk.Label(page, text="max").pack(side="left", padx=(8, 3))
        self.max_var = tk.StringVar(value="20")
        tk.Spinbox(page, from_=1, to=500, width=5, textvariable=self.max_var).pack(side="left")

        login = tk.Frame(b)
        login.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(login, text="Use my login from:").pack(side="left")
        saved = load_config().get("sites_browser", "None")
        self.browser = ttk.Combobox(login, state="readonly", width=10, values=BROWSERS)
        self.browser.set(saved if saved in BROWSERS else "None")
        self.browser.pack(side="left", padx=6)
        tk.Label(login, text="(only for videos that need your account; leave on None otherwise)",
                 anchor="w").pack(side="left")

        dest = tk.Frame(b)
        dest.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(dest, text="Save to:").pack(side="left")
        saved = load_config().get("sites_dest")
        default_dest = saved if saved and Path(saved).exists() else str(Path.home() / "Downloads")
        self.dest_var = tk.StringVar(value=default_dest)
        tk.Entry(dest, textvariable=self.dest_var).pack(side="left", fill="x", expand=True, padx=6)
        tk.Button(dest, text="Browse...", command=self.browse).pack(side="left")

        btns = tk.Frame(b)
        btns.pack(fill="x", padx=10, pady=10)
        self.go_btn = tk.Button(btns, text="Download", width=14, font=("Segoe UI", 10, "bold"),
                                command=self.start)
        self.go_btn.pack(side="left")
        self.cancel_btn = tk.Button(btns, text="Cancel", width=10, state="disabled", command=self.cancel_job)
        self.cancel_btn.pack(side="left", padx=6)
        self.sched = jobs_schedule.ScheduleBox(btns)
        self.sched.pack(side="left", padx=(12, 0))
        tk.Button(btns, text="Open folder", command=self.open_dest).pack(side="right")

        self.progress = ttk.Progressbar(b, maximum=100)
        self.progress.pack(fill="x", padx=10)
        self.status = tk.Label(b, text="Ready.", anchor="w")
        self.status.pack(fill="x", padx=10, pady=(2, 4))
        self.log = scrolledtext.ScrolledText(b, height=7, wrap="word", state="disabled", font=("Segoe UI", 9))
        self.log.pack(fill="both", expand=True, padx=10)
        tk.Label(b, text=NOTICE, anchor="w", font=("Segoe UI", 8)).pack(fill="x", padx=10, pady=(2, 8))

        self.bind("<Destroy>", self._on_destroy)
        self._after_id = self.after(100, self._poll)
        self.can_impersonate = impersonation_available()
        if yt_dlp is not None and not self.can_impersonate:
            self.write("\u26A0 " + MISSING_IMPERSONATION)

    # ---- plumbing ----
    def _on_destroy(self, event):
        if event.widget is self:
            self.alive = False
            self.stop_work()

    def _poll(self):
        if not self.alive:
            return
        while True:
            try:
                msg = self.q.get_nowait()
            except Exception:                    # queue.Empty
                break
            try:
                self.handle_message(msg)
            except tk.TclError:
                return
        self._after_id = self.after(100, self._poll)

    def post(self, *msg):
        jobs.observe(msg)
        self.q.put(msg)

    def update_qualities(self):
        mp3 = self.fmt_var.get() == "mp3"
        values = list((MP3_QUALITIES if mp3 else MP4_QUALITIES).keys())
        self.quality["values"] = values
        self.quality.set(values[1] if mp3 else values[0])

    def write(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.config(state="disabled")
        self.log.see("end")

    def set_busy(self, busy):
        self.busy = busy
        self.go_btn.config(state="disabled" if busy else "normal")
        self.cancel_btn.config(state="normal" if busy else "disabled")

    def browse(self):
        folder = filedialog.askdirectory(parent=self.winfo_toplevel(), title="Choose where to save the files",
                                         initialdir=self.dest_var.get() or None)
        if folder:
            self.dest_var.set(folder)
            save_config({"sites_dest": folder})

    def open_dest(self):
        p = Path(self.dest_var.get()).expanduser()
        if p.exists():
            open_folder(p)
        else:
            self.write("That folder doesn't exist yet.")

    def cancel_job(self):
        self.cancel.set()
        self.status.config(text="Cancelling...")

    def get_urls(self):
        return [u.strip() for u in self.url_box.get("1.0", "end").splitlines() if u.strip()]

    # ---- start a job ----
    def start(self):
        if self.busy:
            return
        urls = self.get_urls()
        if not urls:
            self.write("Paste at least one link first.")
            return
        ok, when = self.sched.read(self.status)
        if not ok:
            return
        for u in urls:
            if not u.lower().startswith(("http://", "https://")):
                self.write(f"This doesn't look like a link: {u}")
                return
            if not host_matches(u, self.site["key"]):
                self.write(f"This isn't a {self.site['name']} link: {u}\n"
                           "    Use the matching tab, or the \"Other sites\" tab.")
                return
        if yt_dlp is None:
            self.write("The 'yt-dlp' library is missing. Install it with: py -m pip install yt-dlp "
                       "(then restart). If you're using the .exe, rebuild it with make_installer.bat.")
            return
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            self.write("ffmpeg wasn't found. Install it with: pip install imageio-ffmpeg "
                       "(or install ffmpeg and add it to your PATH).")
            return
        dest = Path(self.dest_var.get()).expanduser()
        try:
            dest.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.write(f"Can't use that folder: {e}")
            return
        try:
            max_items = max(1, min(500, int(self.max_var.get())))
        except ValueError:
            self.write("\"max\" must be a number.")
            return
        save_config({"sites_dest": str(dest), "sites_browser": self.browser.get()})
        self.cancel.clear()
        if when is None:
            self.set_busy(True)
        self.progress["value"] = 0
        args = (urls, self.fmt_var.get(), self.quality.get(), self.page_var.get(), max_items,
                self.browser.get(), dest, ffmpeg)
        self.start_job("Download %d link%s" % (len(urls), "" if len(urls) == 1 else "s"), self.worker, *args, can_pause=True, result_path=str(dest),
                       start_at=when)
        if when is not None:
            self.write(jobs_schedule.describe(when))

    # ---- background worker ----
    def worker(self, urls, fmt, quality_label, page, max_items, browser, dest, ffmpeg):
        ok = fail = 0
        n = len(urls)
        for i, url in enumerate(urls, 1):
            if self.cancel.is_set():
                break
            last_post = [0.0]

            def hook(d, i=i):
                if self.cancel.is_set():
                    raise Cancelled()
                if d.get("status") == "downloading":
                    now = time.time()
                    if now - last_post[0] < 0.2:
                        return
                    last_post[0] = now
                    total = d.get("total_bytes") or d.get("total_bytes_estimate")
                    if total:
                        pct = d.get("downloaded_bytes", 0) * 100 / total
                        self.post("progress", pct)
                        self.post("status", f"Link {i}/{n}: downloading {pct:.0f}%")
                elif d.get("status") == "finished":
                    self.post("progress", 100)
                    self.post("status", f"Link {i}/{n}: finishing...")

            self.post("progress", 0)
            self.post("status", f"Link {i}/{n}: starting...")
            last_error = ""
            done = None
            # attempt 1 as yt-dlp normally asks; attempt 2 (only if it was refused) with every request as Chrome
            for attempt, as_browser in enumerate((False, True) if self.can_impersonate else (False,)):
                if attempt:
                    self.post("status", f"Link {i}/{n}: the site refused, retrying as a browser...")
                opts = build_options(dest, ffmpeg, hook, fmt, quality_label, page, max_items, browser, as_browser)
                try:
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(url, download=True)
                    if info is None:
                        raise RuntimeError("Nothing could be downloaded from this link.")
                    done = info
                    break
                except Exception as e:  # includes Cancelled and yt-dlp errors
                    if self.cancel.is_set():
                        break
                    msg = ANSI_RE.sub("", str(e)).strip().splitlines()
                    last_error = msg[-1] if msg else "unknown error"
                    if not looks_blocked(last_error):
                        break
            if self.cancel.is_set():
                break
            if done is not None:
                entries = [e for e in (done.get("entries") or []) if e] if done.get("entries") is not None else None
                if entries is not None:
                    self.post("log", f"\u2713 {done.get('title') or url}: {len(entries)} video(s)")
                else:
                    self.post("log", f"\u2713 {done.get('title') or url}")
                ok += 1
            else:
                self.post("log", f"\u2717 Failed: {url}\n    {explain_error(last_error, self.can_impersonate)}")
                fail += 1
        self.post("finished", ok, fail, self.cancel.is_set(), str(dest))

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "progress":
            self.progress["value"] = msg[1]
        elif kind == "status":
            self.status.config(text=msg[1])
        elif kind == "log":
            self.write(msg[1])
        elif kind == "finished":
            ok, fail, cancelled, dest = msg[1:]
            self.set_busy(False)
            if cancelled:
                self.status.config(text="Cancelled.")
                self.write("Cancelled.")
            else:
                self.progress["value"] = 100 if ok else 0
                self.status.config(text=f"Done: {ok} succeeded, {fail} failed.")
                self.write(f"Done: {ok} succeeded, {fail} failed. Saved in {dest}")
                notify.send("Download finished", f"{ok} succeeded" + (f", {fail} failed" if fail else "") + ".")
