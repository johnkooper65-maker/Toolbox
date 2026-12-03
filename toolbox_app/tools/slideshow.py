"""Slideshow Maker: turn images into an MP4 with transitions and an optional audio track."""
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import core
from toolbox_app.core import (ANSI_RE, BaseTool, Cancelled, bind_delete, find_ffmpeg, open_folder, to_float,
                              yt_dlp)
from toolbox_app.tools.contactsheet_tab import ContactSheetTab
from toolbox_app.tools.youtube import YouTubeTool


IMAGE_EXTS = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}


TRANSITIONS = {
    "Fade (crossfade)": "fade",
    "Dissolve": "dissolve",
    "Fade through black": "fadeblack",
    "Fade through white": "fadewhite",
    "Slide left": "slideleft",
    "Slide right": "slideright",
    "Slide up": "slideup",
    "Slide down": "slidedown",
    "Wipe left": "wipeleft",
    "Wipe right": "wiperight",
    "Wipe up": "wipeup",
    "Wipe down": "wipedown",
    "Circle open": "circleopen",
    "Circle close": "circleclose",
    "Zoom in": "zoomin",
    "Pixelize": "pixelize",
    "Radial sweep": "radial",
    "Random mix": "random",
    "Cut (no transition)": "cut",
}


RANDOM_POOL = ["fade", "dissolve", "fadeblack", "slideleft", "slideright", "slideup",
               "slidedown", "wipeleft", "wiperight", "circleopen", "circleclose",
               "zoomin", "pixelize", "radial"]


VIDEO_SIZES = {
    "1920x1080 (Full HD, landscape)": (1920, 1080),
    "1280x720 (HD, landscape)": (1280, 720),
    "1080x1080 (square)": (1080, 1080),
    "1080x1920 (vertical / phone)": (1080, 1920),
}


FIT_MODES = {"Fit (black bars)": "fit", "Fill (crop to frame)": "fill"}


SLIDESHOW_FPS = 30


def natural_key(path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", path)]


def list_images(folder, recursive=False):
    found = []
    if recursive:
        for root, _, names in os.walk(folder):
            found += [os.path.join(root, n) for n in names
                      if os.path.splitext(n)[1].lower() in IMAGE_EXTS]
    else:
        found = [os.path.join(folder, n) for n in os.listdir(folder)
                 if os.path.splitext(n)[1].lower() in IMAGE_EXTS]
    return sorted(found, key=natural_key)


def prepare_image(src, dst, size, fit):
    """Fix rotation, flatten transparency, and fit the image to the video frame."""
    from PIL import Image, ImageOps
    resample = getattr(Image, "Resampling", Image).LANCZOS
    w, h = size
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (0, 0, 0))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        if fit == "fill":
            out = ImageOps.fit(im, (w, h), resample)
        else:
            im = ImageOps.contain(im, (w, h), resample)
            out = Image.new("RGB", (w, h), (0, 0, 0))
            out.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
        out.save(dst, "JPEG", quality=95)


def run_ffmpeg(args, cwd, cancel):
    flags = 0x08000000 if sys.platform.startswith("win") else 0  # no console flash
    proc = subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=flags)
    while True:
        try:
            _, err = proc.communicate(timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            if cancel.is_set():
                proc.kill()
                proc.communicate()
                raise Cancelled()
    if proc.returncode != 0:
        lines = (err or b"").decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(lines[-1] if lines else f"ffmpeg exited with code {proc.returncode}")


def probe_duration(ffmpeg, path):
    """Length of a media file in seconds (read from ffmpeg's info output), or None."""
    flags = 0x08000000 if sys.platform.startswith("win") else 0
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-i", path], capture_output=True,
                           timeout=30, creationflags=flags)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr.decode("utf-8", "replace"))
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None


def download_youtube_mp3(url, dest_dir, ffmpeg, cancel, on_progress):
    """Convert a YouTube link to MP3 with the same yt-dlp settings the YouTube Converter
    tool uses (MP3, 192 kbps, single video). Returns (path_to_mp3, title)."""
    if yt_dlp is None:
        raise RuntimeError("The 'yt-dlp' library is missing. Install it with: "
                           "py -m pip install yt-dlp")

    def hook(d):
        if cancel.is_set():
            raise Cancelled()
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                on_progress(d.get("downloaded_bytes", 0) * 100 / total,
                            "Downloading audio from YouTube...")
        elif d.get("status") == "finished":
            on_progress(100, "Converting audio to MP3...")

    opts = YouTubeTool.build_opts(None, "mp3", "192 kbps (recommended)", False,
                                  Path(dest_dir), ffmpeg, hook)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True) or {}
    except Exception as e:
        if cancel.is_set():
            raise Cancelled()
        msg = ANSI_RE.sub("", str(e)).strip().splitlines()
        raise RuntimeError("Couldn't get audio from that YouTube link: "
                           + (msg[-1] if msg else "unknown error"))
    mp3s = sorted(Path(dest_dir).glob("*.mp3"))
    if not mp3s:
        raise RuntimeError("The YouTube audio could not be converted to MP3.")
    return str(mp3s[0]), info.get("title") or url


def build_slideshow(files, hold, trans, style, size, fit, fps, out_path, ffmpeg,
                    cancel, on_progress, on_log, audio=None, audio_loop=True, audio_fade=True):
    """Render each slide (and the transition into the next one) as a small clip,
    then join the clips into one MP4. Timeline per image: `hold` seconds fully
    visible, then a `trans`-second transition into the next image."""
    out_path = os.path.abspath(out_path)
    tmp = tempfile.mkdtemp(prefix="slideshow_")
    downloaded_audio = None   # an MP3 we created from a YouTube link (deleted at the end)
    try:
        # 0) Audio track: a YouTube link is converted to MP3 first (in the temp folder)
        audio_path = None
        offset = 0
        if audio and audio[0] == "youtube":
            audio_dir = os.path.join(tmp, "audio")
            os.makedirs(audio_dir)
            downloaded_audio, _title = download_youtube_mp3(
                audio[1], audio_dir, ffmpeg, cancel, lambda p, t: on_progress(p * 0.15, t))
            audio_path = downloaded_audio
            offset = 15
        elif audio:
            audio_path = os.path.abspath(audio[1])   # the user's own file: never deleted

        def prog(p, text):
            on_progress(offset + p * (100 - offset) / 100, text)

        # 1) Prepare every image at the exact video size
        n = len(files)
        prepared = []
        for i, f in enumerate(files, 1):
            if cancel.is_set():
                raise Cancelled()
            prog(30 * (i - 1) / n, f"Preparing image {i}/{n}...")
            dst = os.path.join(tmp, f"img_{len(prepared):05d}.jpg")
            try:
                prepare_image(f, dst, size, fit)
                prepared.append(os.path.basename(dst))
            except Exception as e:
                on_log(f"Skipped {os.path.basename(f)}: {e}")
        if not prepared:
            raise RuntimeError("None of the selected files could be read as images.")

        # 2) Render one clip per slide
        m = len(prepared)
        use_trans = trans > 0 and style != "cut" and m > 1
        base = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
        enc = ["-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
               "-pix_fmt", "yuv420p"]
        segs = []
        prev_name = None
        for i in range(m):
            if cancel.is_set():
                raise Cancelled()
            prog(30 + 65 * i / m, f"Rendering slide {i + 1}/{m}...")
            seg = f"seg_{i:05d}.mp4"
            if use_trans and i < m - 1:
                name = style
                if name == "random":
                    choices = [t for t in RANDOM_POOL if t != prev_name]
                    name = random.choice(choices)
                prev_name = name
                args = base + [
                    "-loop", "1", "-framerate", str(fps), "-t", f"{hold + trans:.3f}", "-i", prepared[i],
                    "-loop", "1", "-framerate", str(fps), "-t", f"{trans:.3f}", "-i", prepared[i + 1],
                    "-filter_complex",
                    f"[0:v][1:v]xfade=transition={name}:duration={trans:.3f}:offset={hold:.3f},format=yuv420p[v]",
                    "-map", "[v]",
                ] + enc + [seg]
            else:
                args = base + [
                    "-loop", "1", "-framerate", str(fps), "-t", f"{hold:.3f}", "-i", prepared[i],
                    "-vf", "format=yuv420p",
                ] + enc + [seg]
            run_ffmpeg(args, tmp, cancel)
            segs.append(seg)

        # 3) Join the clips (and add the audio track, if any)
        prog(95, "Joining slides into the final video...")
        with open(os.path.join(tmp, "list.txt"), "w", encoding="utf-8") as f:
            f.write("".join(f"file '{s}'\n" for s in segs))
        total = m * hold + ((m - 1) * trans if use_trans else 0)
        if not audio_path:
            run_ffmpeg(base + ["-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy",
                               "-movflags", "+faststart", out_path], tmp, cancel)
        else:
            # Join the slides into a silent video, measure it, then add the audio and
            # cut it off at exactly the video's length.
            run_ffmpeg(base + ["-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy",
                               "video_only.mp4"], tmp, cancel)
            dur = probe_duration(ffmpeg, os.path.join(tmp, "video_only.mp4")) or total
            join = base + ["-i", "video_only.mp4"]
            if audio_loop:
                join += ["-stream_loop", "-1"]          # repeat audio that is too short
            join += ["-i", audio_path, "-map", "0:v:0", "-map", "1:a:0",
                     "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
            if audio_fade and dur > 1:
                d = min(2.0, dur / 2)
                join += ["-af", f"afade=t=out:st={max(dur - d, 0):.3f}:d={d:.3f}"]
            join += ["-t", f"{dur:.3f}", "-movflags", "+faststart", out_path]
            run_ffmpeg(join, tmp, cancel)
        prog(100, "Done.")
    finally:
        if downloaded_audio:                            # delete the MP3 made from the YouTube link
            try:
                os.remove(downloaded_audio)
            except OSError:
                pass
        shutil.rmtree(tmp, ignore_errors=True)


class SlideshowTool(BaseTool):
    TITLE = "Slideshow creator"
    TABS = [("slideshow", "Slideshow"), ("contactsheet", "Video contact sheet")]

    def __init__(self, parent, on_back, embedded=False):
        """embedded=True: only the slideshow itself, as one tab of the Image tools (which has the contact sheet as its own tab)."""
        super().__init__(parent, on_back)
        self.busy = False
        self.files = []
        self.out_path = None
        self.owner = None                 # the tool this one is a tab of (the MP3 Player brings the person back to that one)
        if embedded:
            self.nb = self.sheet_tab = None
            b = self.show_tab = tk.Frame(self.body)
            b.pack(fill="both", expand=True)
        else:
            self.nb = ttk.Notebook(self.body)
            self.nb.pack(fill="both", expand=True, padx=4, pady=(4, 0))
            b = self.show_tab = tk.Frame(self.nb)
            self.nb.add(b, text="  Slideshow  ")
            self.sheet_tab = ContactSheetTab(self.nb)
            self.nb.add(self.sheet_tab, text="  Video contact sheet  ")
            self.register_tabs(self.nb, [("slideshow", self.show_tab), ("contactsheet", self.sheet_tab)])

        tk.Label(b, text="Images (they play from top to bottom):", anchor="w").pack(
            fill="x", padx=10, pady=(10, 2))
        mid = tk.Frame(b)
        mid.pack(fill="both", expand=True, padx=10)
        lf = tk.Frame(mid)
        lf.pack(side="left", fill="both", expand=True)
        self.listbox = tk.Listbox(lf, selectmode="extended", height=5, activestyle="none")
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        bind_delete(self.listbox, self.remove_selected)
        sb.pack(side="right", fill="y")

        side = tk.Frame(mid)
        side.pack(side="left", fill="y", padx=(8, 0))
        for text, cmd in [("Add files...", self.add_files), ("Add folder...", self.add_folder),
                          ("Move up", lambda: self.move(-1)), ("Move down", lambda: self.move(1)),
                          ("Remove selected", self.remove_selected), ("Sort by name", self.sort_files),
                          ("Clear all", self.clear_files)]:
            tk.Button(side, text=text, width=16, command=cmd).pack(pady=2)
        self.sub_var = tk.BooleanVar(value=False)
        tk.Checkbutton(side, text="Include subfolders", variable=self.sub_var).pack(anchor="w", pady=(6, 0))

        self.info = tk.Label(b, text="", anchor="w", fg="#444444")
        self.info.pack(fill="x", padx=10, pady=(4, 0))

        # --- settings ---
        box = tk.LabelFrame(b, text="Settings")
        box.pack(fill="x", padx=10, pady=8)
        self.hold_var = tk.StringVar(value="3")
        self.trans_var = tk.StringVar(value="1")
        self.style_var = tk.StringVar(value="Fade (crossfade)")
        self.size_var = tk.StringVar(value="1920x1080 (Full HD, landscape)")
        self.fit_var = tk.StringVar(value="Fit (black bars)")

        tk.Label(box, text="Show each image for (sec):").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        ttk.Spinbox(box, from_=0.2, to=120, increment=0.5, width=7,
                    textvariable=self.hold_var).grid(row=0, column=1, sticky="w")
        tk.Label(box, text="Transition length (sec):").grid(row=0, column=2, sticky="w", padx=(16, 8))
        ttk.Spinbox(box, from_=0, to=10, increment=0.25, width=7,
                    textvariable=self.trans_var).grid(row=0, column=3, sticky="w")

        tk.Label(box, text="How it moves to the next slide:").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        ttk.Combobox(box, state="readonly", textvariable=self.style_var, width=28,
                     values=list(TRANSITIONS.keys())).grid(row=1, column=1, columnspan=3, sticky="w")

        tk.Label(box, text="Video size:").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        ttk.Combobox(box, state="readonly", textvariable=self.size_var, width=28,
                     values=list(VIDEO_SIZES.keys())).grid(row=2, column=1, sticky="w")
        tk.Label(box, text="Image fit:").grid(row=2, column=2, sticky="w", padx=(16, 8))
        ttk.Combobox(box, state="readonly", textvariable=self.fit_var, width=15,
                     values=list(FIT_MODES.keys())).grid(row=2, column=3, sticky="w", padx=(0, 10))

        for v in (self.hold_var, self.trans_var, self.style_var):
            v.trace_add("write", lambda *a: self.update_info())

        # --- audio track ---
        abox = tk.LabelFrame(b, text="Audio track (optional)")
        abox.pack(fill="x", padx=10, pady=(0, 8))
        arow = tk.Frame(abox)
        arow.pack(fill="x", padx=8, pady=(6, 0))
        self.audio_var = tk.StringVar()
        tk.Entry(arow, textvariable=self.audio_var).pack(side="left", fill="x", expand=True)
        tk.Button(arow, text="Choose MP3...", command=self.pick_audio).pack(side="left", padx=(6, 0))
        tk.Button(arow, text="Select from MP3 player", command=self.pick_from_player).pack(side="left", padx=(6, 0))
        tk.Button(arow, text="Clear", command=lambda: self.audio_var.set("")).pack(
            side="left", padx=(6, 0))
        tk.Label(abox, anchor="w", justify="left", fg="#666666", wraplength=660,
                 text="Paste a YouTube link or choose an audio file. A YouTube link is first "
                      "converted to MP3 (like the YouTube Converter); that temporary MP3 is "
                      "deleted afterwards. Your own audio files are never touched.").pack(
            fill="x", padx=8, pady=(2, 0))
        aopt = tk.Frame(abox)
        aopt.pack(fill="x", padx=8, pady=(0, 6))
        self.loop_var = tk.BooleanVar(value=True)
        tk.Checkbutton(aopt, text="Loop the audio if it's shorter than the video",
                       variable=self.loop_var).pack(side="left")
        self.fade_var = tk.BooleanVar(value=True)
        tk.Checkbutton(aopt, text="Fade out at the end",
                       variable=self.fade_var).pack(side="left", padx=(16, 0))

        # --- buttons ---
        btns = tk.Frame(b)
        btns.pack(fill="x", padx=10)
        self.go_btn = tk.Button(btns, text="Create video", width=14,
                                font=("Segoe UI", 10, "bold"), command=self.start)
        self.go_btn.pack(side="left")
        self.cancel_btn = tk.Button(btns, text="Cancel", width=10, state="disabled",
                                    command=self.cancel_job)
        self.cancel_btn.pack(side="left", padx=6)
        self.open_btn = tk.Button(btns, text="Open video", state="disabled", command=self.open_video)
        self.open_btn.pack(side="right")

        self.progress = ttk.Progressbar(b, maximum=100)
        self.progress.pack(fill="x", padx=10, pady=(10, 0))
        self.status = tk.Label(b, text="Add some images to begin.", anchor="w", fg="#444444",
                               wraplength=680, justify="left")
        self.status.pack(fill="x", padx=10, pady=(2, 8))

        self.refresh()
        self.start_polling()

    # --- file list management ---
    def refresh(self, select=()):
        self.listbox.delete(0, "end")
        for f in self.files:
            self.listbox.insert("end", os.path.basename(f))
        for i in select:
            self.listbox.selection_set(i)
        self.update_info()

    def update_info(self):
        n = len(self.files)
        hold = to_float(self.hold_var.get().replace(",", "."))
        trans = to_float(self.trans_var.get().replace(",", "."))
        if n == 0:
            self.info.config(text="No images added yet.")
            return
        if hold is None or trans is None:
            self.info.config(text=f"{n} images")
            return
        if TRANSITIONS.get(self.style_var.get()) == "cut":
            trans = 0
        total = n * hold + max(n - 1, 0) * trans
        self.info.config(text=f"{n} images \u2022 video length about {int(total // 60)}:{int(total % 60):02d}")

    def open_files(self, paths):
        """Many pictures from the right-click menu: they all go in the slideshow, in the order Explorer lists them."""
        added = 0
        for path in paths:
            if path not in self.files:
                self.files.append(path)
                added += 1
        if added:
            self.refresh()
        return added

    def open_file(self, path):
        """From Explorer's right-click Toolbox menu: start the slideshow with this picture."""
        if path not in self.files:
            self.files.append(path)
            self.refresh()
        return 1

    def add_files(self):
        paths = filedialog.askopenfilenames(
            parent=self.winfo_toplevel(), title="Choose images",
            filetypes=[("Images", "*.jpg *.jpeg *.jfif *.png *.webp *.bmp *.gif *.tif *.tiff"),
                       ("All files", "*.*")])
        if paths:
            self.files += sorted(paths, key=natural_key)
            self.refresh()

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self.winfo_toplevel(), title="Choose a folder of images")
        if not folder:
            return
        found = list_images(folder, self.sub_var.get())
        if not found:
            self.status.config(text="No images found in that folder.")
            return
        self.files += found
        self.refresh()
        self.status.config(text=f"Added {len(found)} images from the folder.")

    def move(self, delta):
        sel = list(self.listbox.curselection())
        if not sel:
            return
        if delta < 0:
            if sel[0] == 0:
                return
            for i in sel:
                self.files[i - 1], self.files[i] = self.files[i], self.files[i - 1]
        else:
            if sel[-1] == len(self.files) - 1:
                return
            for i in reversed(sel):
                self.files[i + 1], self.files[i] = self.files[i], self.files[i + 1]
        self.refresh(select=[i + delta for i in sel])

    def remove_selected(self):
        for i in reversed(self.listbox.curselection()):
            del self.files[i]
        self.refresh()

    def sort_files(self):
        self.files.sort(key=natural_key)
        self.refresh()

    def clear_files(self):
        self.files.clear()
        self.refresh()

    def pick_from_player(self):
        """Open the MP3 Player, click a song, and come back here with it as the audio track."""
        if core.pick_mp3(self.owner or self, self.audio_var.set, "the slideshow's audio"):
            return True
        self.pick_audio()
        return False

    def pick_audio(self):
        path = filedialog.askopenfilename(
            parent=self.winfo_toplevel(), title="Choose an audio file",
            filetypes=[("Audio", "*.mp3 *.m4a *.aac *.wav *.flac *.ogg *.opus *.wma"),
                       ("All files", "*.*")])
        if path:
            self.audio_var.set(path)

    # --- job control ---
    def num(self, var, lo, hi, label):
        v = to_float(var.get().replace(",", "."))
        if v is None or not (lo <= v <= hi):
            self.status.config(text=f"'{label}' must be a number between {lo} and {hi}.")
            return None
        return v

    def set_busy(self, busy):
        self.busy = busy
        self.go_btn.config(state="disabled" if busy else "normal")
        self.cancel_btn.config(state="normal" if busy else "disabled")

    def cancel_job(self):
        self.cancel.set()
        self.status.config(text="Cancelling...")

    def open_video(self):
        if self.out_path and os.path.exists(self.out_path):
            open_folder(self.out_path)

    def start(self):
        if self.busy:
            return
        if not self.files:
            self.status.config(text="Add some images first.")
            return
        hold = self.num(self.hold_var, 0.2, 120, "Show each image for")
        trans = self.num(self.trans_var, 0, 10, "Transition length")
        if hold is None or trans is None:
            return
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.status.config(text="The 'Pillow' library is missing. Install it with: pip install pillow")
            return
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            self.status.config(text="ffmpeg wasn't found. Install it with: pip install imageio-ffmpeg")
            return
        audio = None
        a_text = self.audio_var.get().strip().strip('"')
        if a_text:
            if a_text.lower().startswith(("http://", "https://")):
                if yt_dlp is None:
                    self.status.config(text="The 'yt-dlp' library is missing. Install it with: "
                                            "py -m pip install yt-dlp")
                    return
                audio = ("youtube", a_text)
            else:
                path = os.path.expanduser(a_text)
                if not os.path.isfile(path):
                    self.status.config(text=f"Audio file not found: {a_text}")
                    return
                audio = ("file", path)
        out = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="Save the slideshow as",
            defaultextension=".mp4", initialfile="slideshow.mp4",
            filetypes=[("MP4 video", "*.mp4")])
        if not out:
            return

        self.cancel.clear()
        self.set_busy(True)
        self.open_btn.config(state="disabled")
        self.progress["value"] = 0
        style = TRANSITIONS[self.style_var.get()]
        args = (list(self.files), hold, trans, style, VIDEO_SIZES[self.size_var.get()],
                FIT_MODES[self.fit_var.get()], out, ffmpeg,
                audio, self.loop_var.get(), self.fade_var.get())
        threading.Thread(target=self.worker, args=args, daemon=True).start()

    def worker(self, files, hold, trans, style, size, fit, out, ffmpeg,
               audio=None, audio_loop=True, audio_fade=True):
        skipped = []

        def on_progress(pct, text):
            self.post("progress", pct)
            self.post("status", text)

        try:
            build_slideshow(files, hold, trans, style, size, fit, SLIDESHOW_FPS, out, ffmpeg,
                            self.cancel, on_progress, skipped.append,
                            audio=audio, audio_loop=audio_loop, audio_fade=audio_fade)
            self.post("finished", "ok", out, "; ".join(skipped))
        except Cancelled:
            self.post("finished", "cancelled", out, "")
        except Exception as e:
            self.post("finished", "error", out, str(e))

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "progress":
            self.progress["value"] = msg[1]
        elif kind == "status":
            self.status.config(text=msg[1])
        elif kind == "finished":
            result, out, detail = msg[1:]
            self.set_busy(False)
            if result == "ok":
                self.out_path = out
                self.open_btn.config(state="normal")
                note = f" (skipped: {detail})" if detail else ""
                self.status.config(text=f"Done! Saved to {out}{note}")
            elif result == "cancelled":
                self.status.config(text="Cancelled.")
            else:
                self.status.config(text=f"Something went wrong: {detail}")
                messagebox.showerror("Slideshow creator", detail, parent=self.winfo_toplevel())
