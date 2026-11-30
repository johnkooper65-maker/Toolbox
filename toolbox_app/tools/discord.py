"""Discord Profile Images: download a user's profile picture and/or banner by ID."""
import os
import re
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, ttk

import requests

from toolbox_app import keyhint
from toolbox_app.core import BaseTool, load_config, open_folder, save_config, unique_path


DISCORD_API = "https://discord.com/api/v10"


DISCORD_CDN = "https://cdn.discordapp.com"


DISCORD_FORMATS = {"Best quality (animated stays animated)": "best", "PNG (still image)": "png"}


def parse_user_id(text):
    """Accepts a plain ID, a mention like <@123...>, or a discord.com/users/123... link."""
    m = (re.search(r"<@!?(\d{15,21})>", text) or re.search(r"users/(\d{15,21})", text)
         or re.search(r"(?<!\d)(\d{15,21})(?!\d)", text))
    return m.group(1) if m else None


def discord_image_url(kind, uid, hash_, ext, size):
    return f"{DISCORD_CDN}/{kind}/{uid}/{hash_}.{ext}?size={size}"   # kind: avatars | banners


def default_avatar_url(user):
    uid = int(user["id"])
    disc = str(user.get("discriminator") or "0")
    index = (uid >> 22) % 6 if disc == "0" else int(disc) % 5
    return f"{DISCORD_CDN}/embed/avatars/{index}.png"


def safe_filename(text):
    return re.sub(r"[^\w.\-]+", "_", text).strip("._") or "user"


def fetch_discord_user(uid, token):
    for _ in range(3):
        r = requests.get(f"{DISCORD_API}/users/{uid}", timeout=30,
                         headers={"Authorization": f"Bot {token}",
                                  "User-Agent": "DiscordBot (toolbox, 1.0)"})
        if r.status_code == 429:  # rate limited: wait the time Discord asks for
            try:
                wait = float(r.json().get("retry_after", 2))
            except (ValueError, AttributeError):
                wait = 2
            time.sleep(min(wait, 10) + 0.2)
            continue
        if r.status_code == 401:
            raise ValueError("Discord rejected the bot token. Check that you copied the "
                             "whole token (Developer Portal > your app > Bot > Reset Token).")
        if r.status_code in (400, 404):
            raise ValueError("No Discord user was found with that ID.")
        r.raise_for_status()
        return r.json()
    raise ValueError("Discord is rate limiting requests. Wait a moment and try again.")


def fetch_bytes(url):
    r = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0 (Toolbox)"})
    r.raise_for_status()
    return r.content


class DiscordTool(BaseTool):
    TITLE = "Discord scraper"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config()
        self.busy = False
        self.user = None
        self._photos = {}
        b = self.body

        form = tk.Frame(b)
        form.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(form, text="Discord user ID:").grid(row=0, column=0, sticky="w")
        self.id_var = tk.StringVar()
        id_entry = tk.Entry(form, textvariable=self.id_var, width=40)
        id_entry.grid(row=0, column=1, sticky="w", padx=8)
        id_entry.bind("<Return>", lambda e: self.lookup())
        tk.Label(form, text="Bot token:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.token_var = tk.StringVar(value=cfg.get("discord_token", ""))
        self.token_entry = tk.Entry(form, textvariable=self.token_var, width=40, show="*")
        self.token_entry.grid(row=1, column=1, sticky="w", padx=8, pady=(6, 0))
        keyhint.watch(self.token_entry, self.token_var)              # a thick red box while it is empty
        link = tk.Label(form, text="Get a free token", fg="#1a5fb4", cursor="hand2",
                        font=("Segoe UI", 9, "underline"))
        link.grid(row=1, column=2, sticky="w", pady=(6, 0))
        link.bind("<Button-1>", lambda e: webbrowser.open("https://discord.com/developers/applications"))
        tk.Label(b, anchor="w", justify="left", fg="#666666", wraplength=720,
                 text="Discord only hands out profile images through its API, which needs a free "
                      "bot token: Developer Portal > New Application > Bot > Reset Token. The bot "
                      "doesn't need to join any server. To copy a user ID: Discord Settings > "
                      "Advanced > Developer Mode, then right-click a user > Copy User ID.").pack(
            fill="x", padx=10, pady=(4, 0))

        opts = tk.Frame(b)
        opts.pack(fill="x", padx=10, pady=(10, 0))
        self.pfp_var = tk.BooleanVar(value=True)
        self.banner_var = tk.BooleanVar(value=True)
        tk.Checkbutton(opts, text="Profile picture", variable=self.pfp_var).pack(side="left")
        tk.Checkbutton(opts, text="Banner", variable=self.banner_var).pack(side="left", padx=(12, 0))
        tk.Label(opts, text="Format:").pack(side="left", padx=(24, 4))
        self.fmt_var = tk.StringVar(value="Best quality (animated stays animated)")
        ttk.Combobox(opts, state="readonly", textvariable=self.fmt_var, width=36,
                     values=list(DISCORD_FORMATS.keys())).pack(side="left")

        btns = tk.Frame(b)
        btns.pack(fill="x", padx=10, pady=10)
        self.look_btn = tk.Button(btns, text="Look up", width=12, font=("Segoe UI", 10, "bold"),
                                  command=self.lookup)
        self.look_btn.pack(side="left")
        self.dl_btn = tk.Button(btns, text="Download...", width=14, state="disabled",
                                command=self.download)
        self.dl_btn.pack(side="left", padx=6)
        self.open_btn = tk.Button(btns, text="Open folder", command=self.open_dest)
        self.open_btn.pack(side="right")

        box = tk.LabelFrame(b, text="Preview")
        box.pack(fill="both", expand=True, padx=10)
        self.name_lbl = tk.Label(box, text="Look up a user to see their profile images.",
                                 anchor="w", font=("Segoe UI", 11, "bold"))
        self.name_lbl.pack(fill="x", padx=10, pady=(8, 4))
        row = tk.Frame(box)
        row.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        left = tk.Frame(row)
        left.pack(side="left", anchor="n")
        tk.Label(left, text="Profile picture", fg="#666666").pack(anchor="w")
        self.pfp_lbl = tk.Label(left, text="\u2014", width=18, height=8)
        self.pfp_lbl.pack(anchor="w", pady=(2, 0))
        right = tk.Frame(row)
        right.pack(side="left", anchor="n", padx=(24, 0))
        tk.Label(right, text="Banner", fg="#666666").pack(anchor="w")
        self.banner_lbl = tk.Label(right, text="\u2014", width=50, height=8)
        self.banner_lbl.pack(anchor="w", pady=(2, 0))

        self.status = tk.Label(b, text="", anchor="w", fg="#444444", wraplength=720, justify="left")
        self.status.pack(fill="x", padx=10, pady=(6, 8))
        self.dest = load_config().get("discord_dest")
        self.start_polling()

    # --- helpers ---
    def set_busy(self, busy):
        self.busy = busy
        self.look_btn.config(state="disabled" if busy else "normal")
        self.dl_btn.config(state="disabled" if busy or not self.user else "normal")

    def open_dest(self):
        if self.dest and os.path.isdir(self.dest):
            open_folder(self.dest)
        else:
            self.status.config(text="No download folder yet. Download something first.")

    def show_image(self, label, data, max_size, key):
        try:
            from PIL import Image, ImageTk
            import io
            im = Image.open(io.BytesIO(data))
            im.seek(0)
            im = im.convert("RGBA")
            im.thumbnail(max_size)
            photo = ImageTk.PhotoImage(im)
            self._photos[key] = photo   # keep a reference or Tk drops the image
            label.config(image=photo, text="", width=photo.width(), height=photo.height())
        except Exception:
            label.config(image="", text="(preview unavailable)", width=24, height=2)

    # --- look up a user ---
    def lookup(self):
        if self.busy:
            return
        uid = parse_user_id(self.id_var.get())
        token = self.token_var.get().strip()
        if not uid:
            self.status.config(text="That doesn't look like a Discord user ID (a number with "
                                    "17 to 20 digits).")
            return
        if not token:
            self.status.config(text="Enter your bot token first (use the 'Get a free token' link).")
            return
        save_config({"discord_token": token})
        self.user = None
        self.set_busy(True)
        self.status.config(text="Looking up user...")
        threading.Thread(target=self.lookup_worker, args=(uid, token), daemon=True).start()

    def lookup_worker(self, uid, token):
        try:
            user = fetch_discord_user(uid, token)
            previews = {}
            if user.get("avatar"):
                previews["avatar"] = fetch_bytes(
                    discord_image_url("avatars", uid, user["avatar"], "png", 256))
            else:
                previews["avatar"] = fetch_bytes(default_avatar_url(user))
            if user.get("banner"):
                previews["banner"] = fetch_bytes(
                    discord_image_url("banners", uid, user["banner"], "png", 600))
            self.post("profile", user, previews)
        except (requests.RequestException, ValueError) as e:
            self.post("error", str(e))

    # --- download ---
    def download(self):
        if self.busy or not self.user:
            return
        want_pfp, want_banner = self.pfp_var.get(), self.banner_var.get()
        if not (want_pfp or want_banner):
            self.status.config(text="Tick Profile picture and/or Banner first.")
            return
        saved = load_config().get("discord_dest")
        folder = filedialog.askdirectory(
            parent=self.winfo_toplevel(), title="Choose where to save the images",
            initialdir=saved if saved and os.path.isdir(saved) else None)
        if not folder:
            return
        save_config({"discord_dest": folder})
        self.dest = folder
        self.set_busy(True)
        self.status.config(text="Downloading...")
        args = (dict(self.user), want_pfp, want_banner, DISCORD_FORMATS[self.fmt_var.get()], Path(folder))
        threading.Thread(target=self.download_worker, args=args, daemon=True).start()

    def download_worker(self, user, want_pfp, want_banner, fmt, dest):
        uid = user["id"]
        name = safe_filename(user.get("username") or uid)
        saved, notes = [], []
        try:
            if want_pfp:
                h = user.get("avatar")
                if h:
                    ext = "gif" if fmt == "best" and h.startswith("a_") else "png"
                    data = fetch_bytes(discord_image_url("avatars", uid, h, ext, 4096))
                else:
                    ext, data = "png", fetch_bytes(default_avatar_url(user))
                    notes.append("no custom profile picture, so the default avatar was saved")
                path = unique_path(dest, f"{name}_avatar", "." + ext)
                path.write_bytes(data)
                saved.append(path.name)
            if want_banner:
                h = user.get("banner")
                if not h:
                    notes.append("this user has no banner")
                else:
                    ext = "gif" if fmt == "best" and h.startswith("a_") else "png"
                    data = fetch_bytes(discord_image_url("banners", uid, h, ext, 4096))
                    path = unique_path(dest, f"{name}_banner", "." + ext)
                    path.write_bytes(data)
                    saved.append(path.name)
            self.post("downloaded", saved, notes, str(dest))
        except (requests.RequestException, OSError) as e:
            self.post("error", f"Download failed: {e}")

    # --- main-thread message handling ---
    def handle_message(self, msg):
        kind = msg[0]
        if kind == "profile":
            user, previews = msg[1], msg[2]
            self.user = user
            who = user.get("global_name") or user.get("username") or user["id"]
            self.name_lbl.config(text=f"{who}  (@{user.get('username', '?')})")
            self.show_image(self.pfp_lbl, previews["avatar"], (160, 160), "avatar")
            if "banner" in previews:
                self.show_image(self.banner_lbl, previews["banner"], (460, 170), "banner")
            else:
                self._photos.pop("banner", None)
                self.banner_lbl.config(image="", text="(no banner)", width=50, height=8)
            note = "" if user.get("avatar") else " (default avatar - no custom picture)"
            self.set_busy(False)
            self.status.config(text="Found them. Tick what you want and click Download..." + note)
        elif kind == "downloaded":
            saved, notes, dest = msg[1:]
            self.set_busy(False)
            text = f"Saved {', '.join(saved) or 'nothing'} in {dest}"
            if notes:
                text += " (" + "; ".join(notes) + ")"
            self.status.config(text=text)
        elif kind == "error":
            self.set_busy(False)
            self.status.config(text=msg[1])
