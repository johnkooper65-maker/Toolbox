"""YouTube Converter: YouTube and SoundCloud links to MP3/MP4, optionally just a section."""
import os
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, scrolledtext, ttk

from toolbox_app import core, jobs_schedule, ytmeta
from toolbox_app import notify
from toolbox_app.core import (ANSI_RE, BaseTool, Cancelled, explain_youtube_error,
                              find_ffmpeg, load_config, open_folder, save_config,
                              yt_dlp, youtube_options, youtube_setup_problem)


SOUNDCLOUD_HOSTS = ("soundcloud.com", "snd.sc")


def is_soundcloud(url):
    """True for a SoundCloud link (soundcloud.com, m.soundcloud.com, on.soundcloud.com short links, snd.sc)."""
    from urllib.parse import urlparse
    host = (urlparse((url or "").strip()).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in SOUNDCLOUD_HOSTS)


SHORT_HOSTS = ("on.soundcloud.com", "snd.sc")


def resolve_link(url):
    """SoundCloud's short share links (on.soundcloud.com/...) only redirect to the real page; follow that redirect
    so yt-dlp gets the real link.  Any other link (or a failed lookup) is returned unchanged."""
    from urllib.parse import urlparse
    host = (urlparse((url or "").strip()).hostname or "").lower()
    if host not in SHORT_HOSTS:
        return url
    import urllib.request
    try:
        req = urllib.request.Request(url.strip(), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            final = resp.geturl() or url
        return final if is_soundcloud(final) and final.rstrip("/") != url.strip().rstrip("/") else url
    except Exception:  # noqa: BLE001 - offline etc.: let yt-dlp try the original
        return url


MP3_QUALITIES = {"320 kbps": "320", "192 kbps (recommended)": "192", "128 kbps": "128"}


MP4_QUALITIES = {"Best available": None, "1080p": 1080, "720p": 720, "480p": 480, "360p": 360}


def produced_mp3(info):
    """The .mp3 files yt-dlp made for this download (a single video or a whole playlist) that exist on disk."""
    found = []

    def walk(item):
        if not isinstance(item, dict):
            return
        for entry in list(item.get("entries") or []):
            walk(entry)
        for d in item.get("requested_downloads") or []:
            path = d.get("filepath") or d.get("_filename")
            if not path:
                continue
            path = str(path)
            if not path.lower().endswith(".mp3"):
                path = os.path.splitext(path)[0] + ".mp3"
            if os.path.isfile(path) and path not in found:
                found.append(path)

    walk(info)
    return found


def parse_time(text):
    """'83', '1:23', '1:23.5' or '1:02:03' -> seconds (float), or None if invalid."""
    text = text.strip()
    if not text:
        return None
    parts = text.split(":")
    if len(parts) > 3:
        return None
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return None
    if any(n < 0 for n in nums):
        return None
    total = 0.0
    for n in nums:
        total = total * 60 + n
    return total


def fmt_time(seconds):
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def time_tag(seconds):
    """File-name-safe version of a time, e.g. 83 -> '1m23s'."""
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"


class YouTubeTool(BaseTool):
    TITLE = "YT to MP3/4"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.busy = False
        self.info_url = None        # link whose length we know
        self.info_duration = None   # that video's length in seconds
        self._requested = None      # link we already asked yt-dlp about
        self._check_id = None
        b = self.body

        tk.Label(b, text="Paste YouTube or SoundCloud link(s), one per line:", anchor="w").pack(
            fill="x", padx=10, pady=(10, 2))
        self.url_box = tk.Text(b, height=5, wrap="none", font=("Segoe UI", 10))
        self.url_box.pack(fill="x", padx=10)
        for ev in ("<KeyRelease>", "<<Paste>>", "<FocusOut>"):
            self.url_box.bind(ev, self.schedule_check)

        # Format + quality
        fmt = tk.Frame(b)
        fmt.pack(fill="x", padx=10, pady=(10, 0))
        self.fmt_var = tk.StringVar(value="mp3")
        tk.Radiobutton(fmt, text="MP3 (audio)", variable=self.fmt_var, value="mp3",
                       command=self.update_qualities).pack(side="left")
        tk.Radiobutton(fmt, text="MP4 (video)", variable=self.fmt_var, value="mp4",
                       command=self.update_qualities).pack(side="left", padx=(12, 0))
        tk.Label(fmt, text="Quality:").pack(side="left", padx=(24, 4))
        self.quality = ttk.Combobox(fmt, state="readonly", width=24)
        self.quality.pack(side="left")
        self.update_qualities()

        self.playlist_var = tk.BooleanVar(value=False)
        tk.Checkbutton(b, text="If a link is a playlist (or a SoundCloud set), download the whole playlist",
                       variable=self.playlist_var, anchor="w").pack(fill="x", padx=10, pady=(6, 0))

        # Details saved inside the file
        saved_opts = load_config().get("youtube_opts", {})
        saved_opts = saved_opts if isinstance(saved_opts, dict) else {}
        self.meta_var = tk.BooleanVar(value=bool(saved_opts.get("meta", True)))
        self.guess_var = tk.BooleanVar(value=bool(saved_opts.get("guess", True)))
        self.cover_var = tk.BooleanVar(value=bool(saved_opts.get("cover", True)))
        self.square_var = tk.BooleanVar(value=bool(saved_opts.get("square", True)))
        self.meta_chk = tk.Checkbutton(b, text="Save the video's / track's details inside the file (artist, title, year, album ...)",
                                       variable=self.meta_var, anchor="w", command=self.update_details_state)
        self.meta_chk.pack(fill="x", padx=10, pady=(6, 0))
        drow = tk.Frame(b)
        drow.pack(fill="x", padx=(34, 10))
        self.guess_chk = tk.Checkbutton(drow, text="Guess the artist and song from 'Artist - Song' titles",
                                        variable=self.guess_var, anchor="w")
        self.guess_chk.pack(side="left")
        crow = tk.Frame(b)
        crow.pack(fill="x", padx=10, pady=(2, 0))
        self.cover_chk = tk.Checkbutton(crow, text="MP3: use the video's / track's picture as the cover picture",
                                        variable=self.cover_var, anchor="w", command=self.update_details_state)
        self.cover_chk.pack(side="left")
        self.square_chk = tk.Checkbutton(crow, text="crop it square", variable=self.square_var, anchor="w")
        self.square_chk.pack(side="left", padx=(12, 0))
        self.update_details_state()

        # Part of the video to download (defaults = the whole video)
        trow = tk.Frame(b)
        trow.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(trow, text="Download only part:").pack(side="left")
        tk.Label(trow, text="Start").pack(side="left", padx=(10, 3))
        self.start_var = tk.StringVar(value="0:00")
        self.start_entry = tk.Entry(trow, textvariable=self.start_var, width=9)
        self.start_entry.pack(side="left")
        tk.Label(trow, text="End").pack(side="left", padx=(10, 3))
        self.end_var = tk.StringVar(value="")
        self.end_entry = tk.Entry(trow, textvariable=self.end_var, width=9)
        self.end_entry.pack(side="left")
        self.reset_btn = tk.Button(trow, text="Reset to full video", command=self.reset_times)
        self.reset_btn.pack(side="left", padx=10)
        self.vid_label = tk.Label(
            b, anchor="w", fg="#444444", justify="left", wraplength=640,
            text="Paste a single link to see its length. Times look like 1:23 or 1:02:03.")
        self.vid_label.pack(fill="x", padx=10)
        self.set_time_fields(False)

        # Save location
        dest = tk.Frame(b)
        dest.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(dest, text="Save to:").pack(side="left")
        saved = load_config().get("youtube_dest")
        default_dest = saved if saved and Path(saved).exists() else str(Path.home() / "Downloads")
        self.dest_var = tk.StringVar(value=default_dest)
        tk.Entry(dest, textvariable=self.dest_var).pack(side="left", fill="x", expand=True, padx=6)
        tk.Button(dest, text="Browse...", command=self.browse).pack(side="left")

        # Buttons
        btns = tk.Frame(b)
        btns.pack(fill="x", padx=10, pady=10)
        self.go_btn = tk.Button(btns, text="Download", width=14, font=("Segoe UI", 10, "bold"),
                                command=self.start)
        self.go_btn.pack(side="left")
        self.cancel_btn = tk.Button(btns, text="Cancel", width=10, state="disabled",
                                    command=self.cancel_job)
        self.cancel_btn.pack(side="left", padx=6)
        self.sched = jobs_schedule.ScheduleBox(btns)
        self.sched.pack(side="left", padx=(12, 0))
        tk.Button(btns, text="Open folder", command=self.open_dest).pack(side="right")
        self.send_btn = tk.Button(btns, text="Send to MP3 Player", command=self.send_to_mp3, state="disabled")
        self.send_btn.pack(side="right", padx=(0, 8))

        # Progress + log
        self.progress = ttk.Progressbar(b, maximum=100)
        self.progress.pack(fill="x", padx=10)
        self.status = tk.Label(b, text="Ready.", anchor="w", fg="#444444")
        self.status.pack(fill="x", padx=10, pady=(2, 4))
        self.log = scrolledtext.ScrolledText(b, height=8, wrap="word", state="disabled",
                                             font=("Segoe UI", 9))
        self.log.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.made_mp3 = []
        self.start_polling()
        problem = youtube_setup_problem()
        if problem:
            self.write(problem)

    # --- MP3 Player ---
    def update_send_button(self):
        have = [p for p in self.made_mp3 if os.path.isfile(p)]
        self.send_btn.config(state="normal" if have else "disabled")

    def send_to_mp3(self):
        """Add the MP3s just made to the MP3 Player and show it."""
        have = [p for p in self.made_mp3 if os.path.isfile(p)]
        if not have:
            self.status.config(text="There is no new MP3 to send yet.")
            return False
        if core.send_to_mp3(have):
            return True
        self.status.config(text="The MP3 Player could not be opened from here.")
        return False

    # --- small UI helpers ---
    def update_details_state(self):
        mp3 = self.fmt_var.get() == "mp3"
        self.guess_chk.config(state="normal" if self.meta_var.get() else "disabled")
        self.cover_chk.config(state="normal" if mp3 else "disabled")
        self.square_chk.config(state="normal" if mp3 and self.cover_var.get() else "disabled")

    def update_qualities(self):
        opts = MP3_QUALITIES if self.fmt_var.get() == "mp3" else MP4_QUALITIES
        values = list(opts.keys())
        self.quality["values"] = values
        self.quality.set(values[1] if self.fmt_var.get() == "mp3" else values[0])
        if hasattr(self, "meta_chk"):
            self.update_details_state()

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
        folder = filedialog.askdirectory(parent=self.winfo_toplevel(),
                                         title="Choose where to save the files",
                                         initialdir=self.dest_var.get() or None)
        if folder:
            self.dest_var.set(folder)
            save_config({"youtube_dest": folder})

    def open_dest(self):
        p = Path(self.dest_var.get()).expanduser()
        if p.exists():
            open_folder(p)
        else:
            self.write("That folder doesn't exist yet.")

    def cancel_job(self):
        self.cancel.set()
        self.status.config(text="Cancelling...")

    # --- start/stop time handling ---
    def get_urls(self):
        return [u.strip() for u in self.url_box.get("1.0", "end").splitlines() if u.strip()]

    def set_time_fields(self, enabled):
        state = "normal" if enabled else "disabled"
        for w in (self.start_entry, self.end_entry, self.reset_btn):
            w.config(state=state)

    def reset_times(self):
        self.start_var.set("0:00")
        self.end_var.set(fmt_time(self.info_duration) if self.info_duration else "")

    def schedule_check(self, event=None):
        if self._check_id:
            try:
                self.after_cancel(self._check_id)
            except tk.TclError:
                pass
        self._check_id = self.after(900, self.check_links)

    def check_links(self):
        self._check_id = None
        if not self.alive:
            return
        urls = self.get_urls()
        single = len(urls) == 1 and urls[0].lower().startswith(("http://", "https://"))
        self.set_time_fields(single and not self.busy)
        if not single:
            self._requested = None
            if len(urls) > 1:
                self.vid_label.config(text="Start/end times only work with a single link. "
                                           "With several links, each full video is downloaded.")
            else:
                self.vid_label.config(text="Paste a single link to see its length. "
                                           "Times look like 1:23 or 1:02:03.")
            return
        if yt_dlp is None or urls[0] == self._requested:
            return
        self._requested = urls[0]
        self.vid_label.config(text="Checking video...")
        threading.Thread(target=self.info_worker, args=(urls[0],), daemon=True).start()

    def info_worker(self, url):
        orig, url = url, resolve_link(url)
        try:
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True,
                                   "skip_download": True, **youtube_options()}) as ydl:
                info = ydl.extract_info(url, download=False) or {}
            duration = None if info.get("_type") == "playlist" else info.get("duration")
            self.post("info", orig, info.get("title") or orig, duration, "")
        except Exception as e:
            msg = ANSI_RE.sub("", str(e)).strip().splitlines()
            self.post("info", orig, "", None,
                      explain_youtube_error(msg[-1]).replace("\n    -> ", " - ") if msg
                      else "unknown error")

    def read_section(self, urls):
        """-> (ok, section). section is None (whole video) or (start, end_or_None)."""
        if len(urls) != 1:
            return True, None
        s_txt, e_txt = self.start_var.get().strip(), self.end_var.get().strip()
        start = 0.0 if not s_txt else parse_time(s_txt)
        if start is None:
            self.write("Start time isn't valid. Use a format like 1:23 or 1:02:03.")
            return False, None
        end = None
        if e_txt:
            end = parse_time(e_txt)
            if end is None:
                self.write("End time isn't valid. Use a format like 1:23 or 1:02:03.")
                return False, None
        dur = self.info_duration if self.info_url == urls[0] else None
        if dur:
            if start >= dur:
                self.write(f"Start time is past the end of the video (length {fmt_time(dur)}).")
                return False, None
            if end is not None and end > dur:
                end = dur
        if end is not None and end <= start:
            self.write("End time must be after the start time.")
            return False, None
        whole = start <= 0.5 and (end is None or (dur and end >= dur - 0.5))
        return True, (None if whole else (start, end))

    # --- start a job ---
    def start(self):
        if self.busy:
            return
        urls = self.get_urls()
        if not urls:
            self.write("Paste at least one link first.")
            return
        bad = [u for u in urls if not u.lower().startswith(("http://", "https://"))]
        if bad:
            self.write(f"This doesn't look like a link: {bad[0]}")
            return
        ok, when = self.sched.read(self.status)
        if not ok:
            return
        if yt_dlp is None:
            self.write("The 'yt-dlp' library is missing. Install it with: py -m pip install yt-dlp "
                       "(then restart). If you're using the .exe, rebuild it with build.bat.")
            return
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            self.write("ffmpeg wasn't found. Install it with: pip install imageio-ffmpeg "
                       "(or install ffmpeg and add it to your PATH).")
            return
        ok, section = self.read_section(urls)
        if not ok:
            return
        dest = Path(self.dest_var.get()).expanduser()
        try:
            dest.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.write(f"Can't use that folder: {e}")
            return
        details = {"meta": self.meta_var.get(), "guess": self.guess_var.get(),
                   "cover": self.cover_var.get(), "square": self.square_var.get()}
        save_config({"youtube_dest": str(dest), "youtube_opts": details})  # remember for next time

        self.cancel.clear()
        if when is None:
            self.set_busy(True)
            self.set_time_fields(False)
        self.progress["value"] = 0
        args = (urls, self.fmt_var.get(), self.quality.get(),
                self.playlist_var.get(), dest, ffmpeg, section, details)
        from toolbox_app import jobs
        self.start_job(jobs.title_for("Download", urls), self.worker, *args, can_pause=True, result_path=str(dest), start_at=when)
        if when is not None:
            self.write(jobs_schedule.describe(when))

    # --- background worker ---
    def build_opts(self, fmt, quality_label, playlist, dest, ffmpeg, hook, section=None, details=None):
        """`details` = {"meta", "guess", "cover", "square"}: what to save inside the file (all on by default)."""
        details = {"meta": True, "guess": True, "cover": True, "square": True, **(details or {})}
        name = "%(title).150s"
        if section:
            s0, e0 = section
            name += f" [{time_tag(s0)}-{time_tag(e0) if e0 is not None else 'end'}]"
        opts = {
            "outtmpl": str(dest / (name + ".%(ext)s")),
            "noplaylist": not playlist,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "ffmpeg_location": ffmpeg,
            "progress_hooks": [hook],
            "windowsfilenames": True,
            **youtube_options(),
        }
        if section:
            from yt_dlp.utils import download_range_func
            s0, e0 = section
            opts["download_ranges"] = download_range_func(
                [], [(s0, e0 if e0 is not None else float("inf"))])
            opts["force_keyframes_at_cuts"] = True  # accurate cut points
        if fmt == "mp3":
            opts["format"] = "bestaudio/best"
            pps = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                    "preferredquality": MP3_QUALITIES.get(quality_label, "192")}]
            if details["meta"]:
                pps.append({"key": "FFmpegMetadata", "add_metadata": True})
            if details["cover"]:                # the thumbnail becomes the picture shown in players
                opts["writethumbnail"] = True
                pps.insert(0, {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"})
                pps.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
            opts["postprocessors"] = pps
        else:
            h = MP4_QUALITIES.get(quality_label)
            cap = f"[height<={h}]" if h else ""
            # Prefer H.264 + AAC so the MP4 plays everywhere
            opts["format"] = (f"bv*{cap}[vcodec^=avc1]+ba[ext=m4a]/"
                              f"bv*{cap}+ba/b{cap}/b")
            opts["merge_output_format"] = "mp4"
            if details["meta"]:
                opts["postprocessors"] = [{"key": "FFmpegMetadata", "add_metadata": True}]
        return opts

    def worker(self, urls, fmt, quality_label, playlist, dest, ffmpeg, section=None, details=None):
        ok = fail = 0
        made = []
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
                    self.post("status", f"Link {i}/{n}: converting...")

            self.post("progress", 0)
            self.post("status", f"Link {i}/{n}: starting...")
            link_fmt = fmt
            if fmt == "mp4" and is_soundcloud(url):             # SoundCloud only has sound
                link_fmt = "mp3"
                self.post("log", "SoundCloud has no video, so this link is saved as MP3.")
            opts = self.build_opts(link_fmt, quality_label, playlist, dest, ffmpeg, hook, section, details)
            real_url = resolve_link(url)
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    d = {"meta": True, "guess": True, "cover": True, "square": True, **(details or {})}
                    ytmeta.attach(ydl, guess=d["guess"], tidy=d["meta"],
                                  square=link_fmt == "mp3" and d["cover"] and d["square"])
                    info = ydl.extract_info(real_url, download=True)
                title = (info or {}).get("title") or url
                if link_fmt == "mp3":
                    made += [m for m in produced_mp3(info) if m not in made]
                self.post("log", f"\u2713 {title}")
                ok += 1
            except Exception as e:  # includes Cancelled and yt-dlp errors
                if self.cancel.is_set():
                    break
                msg = ANSI_RE.sub("", str(e)).strip().splitlines()
                last = msg[-1] if msg else "unknown error"
                self.post("log", f"\u2717 Failed: {url}\n    {explain_youtube_error(last)}")
                fail += 1
        self.post("finished", ok, fail, self.cancel.is_set(), str(dest), made)

    # --- main-thread message handling ---
    def handle_message(self, msg):
        kind = msg[0]
        if kind == "progress":
            self.progress["value"] = msg[1]
        elif kind == "status":
            self.status.config(text=msg[1])
        elif kind == "log":
            self.write(msg[1])
        elif kind == "info":
            url, title, dur, err = msg[1:]
            urls = self.get_urls()
            if len(urls) != 1 or urls[0] != url:
                return  # the link changed while we were checking
            self.info_url, self.info_duration = url, dur
            if err:
                self.vid_label.config(text=f"Couldn't read the video's length ({err}). "
                                           "You can still type start/end times yourself.")
            elif dur:
                self.start_var.set("0:00")
                self.end_var.set(fmt_time(dur))
                self.vid_label.config(text=f"{title}  (length {fmt_time(dur)})")
            else:
                self.start_var.set("0:00")
                self.end_var.set("")
                self.vid_label.config(text=f"{title}  (length unknown - leave End blank for "
                                           "'until the end')")
        elif kind == "finished":
            ok, fail, cancelled, dest = msg[1:5]
            self.made_mp3 = list(msg[5]) if len(msg) > 5 else []
            self.update_send_button()
            self.set_busy(False)
            self.check_links()
            if cancelled:
                self.status.config(text="Cancelled.")
                self.write("Cancelled.")
            else:
                self.progress["value"] = 100 if ok else 0
                self.status.config(text=f"Done: {ok} succeeded, {fail} failed.")
                self.write(f"Done: {ok} succeeded, {fail} failed. Saved in {dest}")
                notify.send("YT to MP3/4 finished", f"{ok} succeeded" + (f", {fail} failed" if fail else "") + ".")
