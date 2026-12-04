"""Mod manager: one tab per game - Deadlock, r2modman's games (Thunderstore) and Sonic Racing: CrossWorlds - each with a mod
browser, one-click download + install, and a list of what is installed that can be switched off and removed.
All the work is in modmgr_engine; this file is the window. Colours come from the theme like every other tool."""
import hashlib
import io
import json
import os
import queue
import shutil
import subprocess
import threading
import sys
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import extbridge, ll_engine, mc_engine as mc
from toolbox_app import mc_launch as ml
from toolbox_app import modmgr_engine as me
from toolbox_app import modmgr_extras as mx
from toolbox_app import modmgr_v34 as mv
from toolbox_app import system, theme
from toolbox_app.core import DATA_DIR, BaseTool, load_config, save_config

CFG_KEY = "modmanager"
CACHE = DATA_DIR / "modmanager"


def _cfg():
    c = load_config().get(CFG_KEY, {})
    return c if isinstance(c, dict) else {}


def _set_cfg(**kw):
    c = _cfg()
    c.update(kw)
    save_config({CFG_KEY: c})


CARD_W, CARD_H, THUMB_W, THUMB_H = 190, 190, 176, 104
NAME_SORTS = ("Name A-Z (this page)", "Name Z-A (this page)")
ALL_SOURCES, ALL_CATEGORIES = "All sources", "All categories"
_LL = None
_LL_SEEN = [time.time()]            # when the last sign-in handed over by the browser was announced


def ll_session():
    """The one LoversLab session of the program (its cookie file keeps the sign-in between runs)."""
    global _LL
    if _LL is None:
        _LL = ll_engine.LLSession(CACHE / "ll_cookies.json")
    return _LL


def adult_on():
    return bool(system.get_setting("adult_content", False))



class ThumbLoader:
    """Downloads the pictures of the mods in the background (4 at a time) and keeps them in a cache folder. Results are
    picked up by the window (poll), so no worker thread ever touches Tk."""

    def __init__(self):
        self.jobs, self.done = queue.Queue(), queue.Queue()
        self.dir = CACHE / "thumbs"
        for _ in range(4):
            threading.Thread(target=self._run, daemon=True).start()

    def want(self, key, url, size, fit=False):
        self.jobs.put((key, url, size, fit))

    def _run(self):
        while True:
            key, url, size, fit = self.jobs.get()
            data = None
            try:
                data = self.load(url, size, fit)
            except Exception:                                        # noqa: BLE001 - a missing picture is just a missing picture
                data = None
            self.done.put((key, data))

    def load(self, url, size, fit=False):
        from PIL import Image
        if not url.startswith(("http://", "https://")):
            return None
        self.dir.mkdir(parents=True, exist_ok=True)
        f = self.dir / (hashlib.sha1(url.encode()).hexdigest() + ".img")
        if f.exists() and f.stat().st_size:
            raw = f.read_bytes()
        else:
            raw = me.fetch(url)
            if len(raw) > 6_000_000:
                return None
            f.write_bytes(raw)
        im = Image.open(io.BytesIO(raw))
        im.load()
        im = im.convert("RGB")
        w, h = size
        if fit:                                                      # the whole picture, never enlarged, on the window's colour
            scale = min(w / im.width, h / im.height, 1.0)
            im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))))
            hexcol = str((theme.LAST_PAL or {}).get("surface", "#1e1e1e")).lstrip("#")
            try:
                bg = tuple(int(hexcol[i:i + 2], 16) for i in (0, 2, 4))
            except ValueError:
                bg = (30, 30, 30)
            canvas = Image.new("RGB", (w, h), bg)
            canvas.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
            return canvas
        scale = max(w / im.width, h / im.height)                     # fill the box, crop the rest
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))))
        x, y = (im.width - w) // 2, (im.height - h) // 2
        return im.crop((x, y, x + w, y + h))

    def results(self):
        out = []
        while True:
            try:
                out.append(self.done.get_nowait())
            except queue.Empty:
                return out


def date_text(v):
    if isinstance(v, (int, float)) and v > 0:
        return time.strftime("%Y-%m-%d", time.localtime(v))
    return str(v or "")[:10]


def open_folder(path):
    try:
        if sys.platform == "win32":
            os.startfile(str(path))                  # noqa: S606 - a folder of the user's own
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except OSError:
        return False


class ModInfoWindow(tk.Toplevel):
    """The window of one installed mod (double-click it in the Installed list): pictures, creator, version, where it came from,
    its description and files, and the same buttons as the list. Pictures and the newest description are fetched from the mod's
    page in the background; what was kept when the mod was installed is shown at once."""
    BIG = (460, 270)
    THUMB = (92, 56)
    SOURCES = {"modrinth": "Modrinth", "curseforge": "CurseForge", "gamebanana": "GameBanana", "loverslab": "LoversLab", "imported": "Imported by you", "found": "Found in the game folder", "nexus": "Nexus Mods"}

    def __init__(self, tab, entry):
        super().__init__(tab)
        self.tab, self.entry = tab, dict(entry)
        self.title(f"{entry['name']} - mod info")
        self.geometry("920x700")
        self.minsize(760, 560)
        self.images, self.big_photos, self.thumb_photos, self.sel = [], {}, {}, 0
        self.fetching = True
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self._build()
        self.set_images()
        self.refresh()
        pal = theme.LAST_PAL
        if pal:
            theme.apply_theme_tree(self, pal)
            self.text.configure(bg=pal["surface"], fg=pal["fg"], insertbackground=pal["fg"], selectbackground=pal["select"])
            self.files_box.configure(bg=pal["surface"], fg=pal["fg"], selectbackground=pal["select"])
        tab.tool.background(lambda: me.fetch_mod_info(dict(entry)), self.got_info)

    # ---- layout
    def _build(self):
        row = tk.Frame(self)
        row.pack(side="bottom", fill="x", padx=14, pady=(4, 12))
        self.page_btn = tk.Button(row, text="Open page", command=self.open_page)
        self.page_btn.pack(side="left")
        self.toggle_btn = tk.Button(row, text="Switch off", command=self.toggle)
        self.toggle_btn.pack(side="left", padx=6)
        self.update_btn = tk.Button(row, text="Update", command=self.start_update)
        self.update_btn.pack(side="left")
        self.config_btn = tk.Button(row, text="\u2699 Settings", command=lambda: self.tab.open_config(self.tab.live_entry(self.entry["id"]) or self.entry))
        self.config_btn.pack(side="left", padx=(6, 0))
        tk.Button(row, text="Open folder", command=self.open_folder).pack(side="left", padx=6)
        tk.Button(row, text="Notes...", command=lambda: self.tab.open_notes(self.tab.live_entry(self.entry["id"]) or self.entry)).pack(side="left")
        tk.Button(row, text="Close", command=self.close).pack(side="right")
        self.remove_btn = tk.Button(row, text="Remove", command=self.remove)
        self.remove_btn.pack(side="right", padx=6)
        head = tk.Frame(self)
        head.pack(fill="x", padx=14, pady=(12, 4))
        self.title_label = tk.Label(head, text=self.entry["name"], font=("Segoe UI", 15, "bold"), anchor="w", justify="left", wraplength=840)
        self.title_label.pack(fill="x")
        self.sub_label = tk.Label(head, text="", anchor="w")
        self.sub_label.pack(fill="x")
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=14, pady=6)
        left = tk.Frame(body)
        left.pack(side="left", anchor="n")
        self.big = tk.Label(left, text="No picture", width=self.BIG[0] // 8, height=self.BIG[1] // 16, anchor="center")
        self.big.pack()
        self.strip = tk.Frame(left)
        self.strip.pack(fill="x", pady=(6, 0))
        self.facts = tk.Frame(left)
        self.facts.pack(fill="x", pady=(10, 0))
        right = tk.Frame(body)
        right.pack(side="left", fill="both", expand=True, padx=(14, 0))
        tk.Label(right, text="About this mod", anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")
        box = tk.Frame(right)
        box.pack(fill="both", expand=True)
        self.text = tk.Text(box, wrap="word", height=10, relief="flat", state="disabled", font=("Segoe UI", 10), padx=6, pady=4)
        sb = ttk.Scrollbar(box, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.files_label = tk.Label(right, text="", anchor="w", font=("Segoe UI", 10, "bold"))
        self.files_label.pack(fill="x", pady=(8, 0))
        fb = tk.Frame(right)
        fb.pack(fill="x")
        self.files_box = tk.Listbox(fb, height=5, relief="flat", activestyle="none")
        fsb = ttk.Scrollbar(fb, command=self.files_box.yview)
        self.files_box.configure(yscrollcommand=fsb.set)
        fsb.pack(side="right", fill="y")
        self.files_box.pack(side="left", fill="x", expand=True)
    # ---- content
    def source_label(self):
        e = self.entry
        if e.get("source") in self.SOURCES:
            return self.SOURCES[e["source"]]
        if e.get("foreign"):
            return "Thunderstore (installed by r2modman)"
        return "Thunderstore" if self.tab.SITE == "Thunderstore" else ""

    def refresh(self):
        """Show the entry's current data (state, update, text); called when it changed."""
        live = self.tab.live_entry(self.entry["id"])
        if live is not None:
            for k in ("enabled", "missing", "version"):
                self.entry[k] = live.get(k, self.entry.get(k))
        e = self.entry
        state = "Files missing" if e.get("missing") else ("On" if e.get("enabled") else "Off")
        up = self.tab.updates.get(str(e["id"]))
        if up and up["state"] == "update":
            upd = f"Update available: {up['latest']}" if up.get("latest") else "Update available"
        else:
            upd = {"ok": "Up to date", "unknown": "Can't tell", "error": "Check failed"}.get(up["state"], "") if up else "Not checked yet"
        when = me_date(e.get("installed"))
        rows = [("Creator", e.get("author") or e.get("namespace")), ("Version", e.get("version")), ("Update", upd if e.get("source") != "imported" and e.get("source") != "found" else ""),
                ("From", self.source_label()), ("Category", e.get("category")), ("State", state), ("Installed", when),
                ("Downloads", f"{e['downloads']:,}" if e.get("downloads") else ""), ("Likes", f"{e['likes']:,}" if e.get("likes") else "")]
        for w in self.facts.winfo_children():
            w.destroy()
        for i, (k, v) in enumerate(r for r in rows if r[1]):
            tk.Label(self.facts, text=k + ":", anchor="w", font=("Segoe UI", 9, "bold")).grid(row=i, column=0, sticky="w", padx=(0, 10))
            tk.Label(self.facts, text=str(v), anchor="w", justify="left", wraplength=360).grid(row=i, column=1, sticky="w")
        pal = theme.LAST_PAL
        if pal:
            theme.apply_theme_tree(self.facts, pal)
        sub = [f"by {e['author']}" if e.get("author") else (f"by {e['namespace']}" if e.get("namespace") else ""),
               f"version {e['version']}" if e.get("version") else "", self.source_label()]
        self.sub_label.configure(text="   ".join(x for x in sub if x))
        self.title_label.configure(text=e["name"])
        body = e.get("text") or ("This mod was not installed from a mod site, so there is no description. "
                                 "It was added by you or found in the game's folder." if e.get("source") in ("imported", "found")
                                 else ("Loading the description..." if self.fetching else "(no description)"))
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", body)
        self.text.configure(state="disabled")
        files = e.get("files") or []
        self.files_label.configure(text=f"Files ({len(files)})" if files else "Files")
        self.files_box.delete(0, "end")
        for f in files:
            self.files_box.insert("end", f)
        if not files:
            self.files_box.insert("end", "(installed by r2modman: its files are in r2modman's profile)" if e.get("foreign") else "(none listed)")
        self.page_btn.configure(state="normal" if e.get("url") or (self.tab.updates.get(str(e["id"])) or {}).get("url") else "disabled")
        self.toggle_btn.configure(text="Switch off" if e.get("enabled") else "Switch on",
                                  state="disabled" if e.get("foreign") or e.get("missing") else "normal")
        self.remove_btn.configure(state="disabled" if e.get("foreign") else "normal")
        self.update_btn.configure(state="normal" if self.tab.has_update(e) and not e.get("foreign") else "disabled")
        self.config_btn.configure(state="normal" if (live or e).get("_cfg") else "disabled")

    # ---- pictures
    def set_images(self):
        urls = [u for u in (self.entry.get("images") or []) if isinstance(u, str)]
        if not urls and self.entry.get("thumb"):
            urls = [self.entry["thumb"]]
        if urls == self.images:
            return
        self.images, self.big_photos, self.thumb_photos, self.sel = urls, {}, {}, 0
        for w in self.strip.winfo_children():
            w.destroy()
        self.thumb_labels = []
        wid = id(self)
        for i, u in enumerate(urls[:8]):
            lab = tk.Label(self.strip, text="...", width=self.THUMB[0] // 8, height=self.THUMB[1] // 16, cursor="hand2")
            lab.grid(row=0, column=i, padx=(0, 4))
            lab.bind("<Button-1>", lambda e, i=i: self.show(i))
            self.thumb_labels.append(lab)
            self.tab.thumbs.want(("info", wid, ("t", i)), u, self.THUMB)
        if urls:
            self.big.configure(text="Loading...", image="")
            self.tab.thumbs.want(("info", wid, ("b", 0)), urls[0], self.BIG, True)
        else:
            self.big.configure(text="No picture", image="")

    def show(self, i):
        if i >= len(self.images):
            return
        self.sel = i
        ph = self.big_photos.get(i)
        if ph is not None:
            self.big.configure(image=ph, text="", width=self.BIG[0], height=self.BIG[1])
        else:
            self.big.configure(image="", text="Loading...", width=self.BIG[0] // 8, height=self.BIG[1] // 16)
            self.tab.thumbs.want(("info", id(self), ("b", i)), self.images[i], self.BIG, True)

    def got_image(self, idx, im):
        from PIL import ImageTk
        what, i = idx
        if im is None:
            if what == "b" and i == self.sel:
                self.big.configure(text="Picture not available", image="")
            return
        ph = ImageTk.PhotoImage(im)
        if what == "t" and i < len(getattr(self, "thumb_labels", [])):
            self.thumb_photos[i] = ph
            self.thumb_labels[i].configure(image=ph, text="", width=self.THUMB[0], height=self.THUMB[1])
        elif what == "b":
            self.big_photos[i] = ph
            if i == self.sel:
                self.big.configure(image=ph, text="", width=self.BIG[0], height=self.BIG[1])

    def got_info(self, result, error):
        if not self.winfo_exists():
            return
        self.fetching = False
        if isinstance(result, dict):
            for k, v in result.items():
                if v and k != "latest":
                    if k == "url" and self.entry.get("url"):
                        continue
                    self.entry[k] = v
            self.set_images()
        self.refresh()

    # ---- buttons
    def open_page(self):
        url = self.entry.get("url") or (self.tab.updates.get(str(self.entry["id"])) or {}).get("url")
        if url:
            webbrowser.open(url)

    def toggle(self):
        live = self.tab.live_entry(self.entry["id"]) or self.entry
        if self.tab.toggle_mod(live):
            self.refresh()

    def start_update(self):
        live = self.tab.live_entry(self.entry["id"]) or self.entry
        self.tab.begin_update([live])
        self.refresh()

    def remove(self):
        live = self.tab.live_entry(self.entry["id"]) or self.entry
        if self.tab.remove_mod(live, parent=self):
            self.close()

    def open_folder(self):
        folder = self.tab.mod_folder()
        if not folder or not open_folder(folder):
            self.tab.say("The folder could not be opened.", True)

    def close(self):
        self.tab.info_wins.pop(id(self), None)
        self.destroy()


class OptionsWindow(tk.Toplevel):
    """The options of a mod that comes with a mod.ini (Blue Star Manager style): a pick-one group (colour, character ...) is shown as
    radio buttons, a pick-several group as check boxes. Apply puts the files of the picked options into the game and takes the others out."""

    def __init__(self, tab, entry):
        super().__init__(tab)
        self.tab, self.entry = tab, dict(entry)
        self.mid = str(entry["id"])
        self._mgr = tab.current_manager()
        self.title(f"{entry['name']} - options")
        self.geometry("560x560")
        self.minsize(420, 300)
        self.vars, self.working = {}, False
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self._build()
        pal = theme.LAST_PAL
        if pal:
            theme.apply_theme_tree(self, pal)
            self.canvas.configure(bg=pal["bg"])
        self.fill()

    def mgr(self):
        return self._mgr

    def _build(self):
        row = tk.Frame(self)
        row.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
        self.apply_btn = tk.Button(row, text="Apply", width=9, command=self.apply)
        self.apply_btn.pack(side="left")
        self.undo_btn = tk.Button(row, text="Undo changes", command=self.fill)
        self.undo_btn.pack(side="left", padx=6)
        tk.Button(row, text="Close", command=self.close).pack(side="right")
        self.msg = tk.Label(self, text="", anchor="w", justify="left", wraplength=520)
        self.msg.pack(side="bottom", fill="x", padx=12)
        head = tk.Frame(self)
        head.pack(fill="x", padx=12, pady=(10, 2))
        tk.Label(head, text=self.entry["name"], font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=12, pady=6)
        self.canvas = tk.Canvas(box, highlightthickness=0)
        ys = ttk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))

    def say(self, text, problem=True):
        self.msg.configure(text=text, fg="#d9534f" if problem else theme.LAST_PAL.get("fg", "#dddddd"))

    def groups(self):
        mgr = self.mgr()
        try:
            return mgr.option_groups(self.mid) if mgr is not None else []
        except me.ModError:
            return []

    def fill(self):
        """Show the options as they are installed now (also what "Undo changes" does)."""
        for w in self.body.winfo_children():
            w.destroy()
        self.vars = {}
        groups = self.groups()
        if not groups:
            self.say("This mod has no options.")
        for g in groups:
            frame = tk.Frame(self.body)
            frame.pack(fill="x", pady=(6, 4), anchor="w")
            tk.Label(frame, text=g["name"], font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
            if g.get("description"):
                tk.Label(frame, text=g["description"], anchor="w", justify="left", wraplength=500).pack(fill="x")
            if g["type"] == "SelectMultiple":
                self.vars[g["name"]] = {}
                for o in g["options"]:
                    v = tk.BooleanVar(value=o in g["selected"])
                    self.vars[g["name"]][o] = v
                    tk.Checkbutton(frame, text=o, variable=v, anchor="w").pack(fill="x", padx=(14, 0))
            else:
                v = tk.StringVar(value=(g["selected"] or [""])[0])
                self.vars[g["name"]] = v
                for o in g["options"]:
                    tk.Radiobutton(frame, text=o, value=o, variable=v, anchor="w").pack(fill="x", padx=(14, 0))
        self.apply_btn.configure(state="normal" if groups and not self.working else "disabled")
        pal = theme.LAST_PAL
        if pal:
            theme.apply_theme_tree(self.body, pal)

    def selection(self):
        sel = {}
        for name, v in self.vars.items():
            if isinstance(v, dict):
                sel[name] = [o for o, bv in v.items() if bv.get()]
            elif v.get():
                sel[name] = [v.get()]
        return sel

    def apply(self):
        mgr = self.mgr()
        if mgr is None or self.working:
            return
        if self.tab.busy:
            self.say("A mod is being installed. Apply again when it is done.")
            return
        sel, mid = self.selection(), self.mid
        self.working = True
        self.apply_btn.configure(state="disabled")
        self.say("Applying...", False)
        self.tab.tool.background(lambda: mgr.set_options(mid, sel), self.applied)

    def applied(self, result, error):
        self.working = False
        if not self.winfo_exists():
            return
        if error is not None:
            me.mm_log(f"options of {self.mid} failed: {error}")
            self.say(str(error) if isinstance(error, me.ModError) else "The options could not be applied.")
        else:
            self.say("Applied.", False)
            me.mm_log(f"options of {self.mid} applied: {result}")
        self.tab.refresh_installed()
        self.fill()

    def close(self):
        self.tab.cfg_wins.pop(self.mid, None)
        self.destroy()


class ConfigWindow(tk.Toplevel):
    """The settings of one installed mod: its settings files (.ini, .json ...) opened for editing in the Toolbox. The first change to a file
    keeps the original, so "Restore original" can bring it back. The file is written the way it was (encoding, line ends)."""

    def __init__(self, tab, entry):
        super().__init__(tab)
        self.tab, self.entry = tab, dict(entry)
        self.mid = str(entry["id"])
        self._mgr = tab.current_manager()                               # (the game / profile on show may change while this is open)
        self.title(f"{entry['name']} - settings")
        self.geometry("780x600")
        self.minsize(520, 360)
        self.files, self.cur, self.how, self.clean = [], None, {}, ""
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Control-s>", lambda e: (self.save(), "break")[1])
        self._build()
        pal = theme.LAST_PAL
        if pal:
            theme.apply_theme_tree(self, pal)
            self.text.configure(bg=pal["surface"], fg=pal["fg"], insertbackground=pal["fg"], selectbackground=pal["select"])
        if not self.load_files():
            self.after(0, self.close)

    def _build(self):
        row = tk.Frame(self)
        row.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
        self.save_btn = tk.Button(row, text="Save", width=9, command=self.save)
        self.save_btn.pack(side="left")
        self.reload_btn = tk.Button(row, text="Undo changes", command=self.reload)
        self.reload_btn.pack(side="left", padx=6)
        self.orig_btn = tk.Button(row, text="Restore original", command=self.restore_original)
        self.orig_btn.pack(side="left")
        tk.Button(row, text="Open folder", command=self.open_folder).pack(side="left", padx=6)
        tk.Button(row, text="Close", command=self.close).pack(side="right")
        self.state_label = tk.Label(row, text="", anchor="e")
        self.state_label.pack(side="right", padx=10)
        head = tk.Frame(self)
        head.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(head, text=self.entry["name"], font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
        pick = tk.Frame(head)
        pick.pack(fill="x", pady=(4, 0))
        self.file_label = tk.Label(pick, text="", anchor="w")
        self.file_label.pack(side="left")
        self.file_box = ttk.Combobox(pick, state="readonly", width=48)
        self.file_box.bind("<<ComboboxSelected>>", lambda e: self.pick_file())
        self.msg = tk.Label(self, text="", anchor="w", justify="left", wraplength=740, fg="#d9534f")
        self.msg.pack(side="bottom", fill="x", padx=12)
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=12, pady=6)
        self.text = tk.Text(box, wrap="none", undo=True, font=("Consolas", 10), padx=6, pady=4, tabs=("1c",))
        ys = ttk.Scrollbar(box, orient="vertical", command=self.text.yview)
        xs = ttk.Scrollbar(box, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.bind("<<Modified>>", self._modified)

    def mgr(self):
        return self._mgr

    def say(self, text, problem=True):
        self.msg.configure(text=text, fg="#d9534f" if problem else theme.LAST_PAL.get("fg", "#dddddd"))

    def load_files(self):
        mgr = self.mgr()
        try:
            self.files = list(mgr.config_files(self.mid)) if mgr is not None else []
        except me.ModError:
            self.files = []
        if not self.files:
            self.tab.say("This mod has no settings file.", True)
            return False
        if len(self.files) > 1:
            self.file_label.configure(text="Settings file:")
            self.file_box.configure(values=self.files)
            self.file_box.pack(side="left", padx=6)
        else:
            self.file_label.configure(text=f"Settings file: {self.files[0]}")
        self.file_box.set(self.files[0])
        return self.open_file(self.files[0])

    def pick_file(self):
        want = self.file_box.get()
        if want == self.cur:
            return
        if not self.leave_ok():
            self.file_box.set(self.cur)
            return
        if not self.open_file(want):
            self.file_box.set(self.cur or "")

    def open_file(self, rel):
        mgr = self.mgr()
        try:
            text, how = mgr.read_config(self.mid, rel)
        except me.ModError as e:
            self.say(str(e))
            return False
        self.cur, self.how, self.clean = rel, how, text
        self.show(text)
        self.say("")
        orig = mgr.config_original(self.mid, rel)
        self.orig_btn.configure(state="normal" if orig is not None and orig != text else "disabled")
        return True

    def show(self, text):
        self.text.edit_modified(False)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.edit_reset()
        self.text.edit_modified(False)
        self.text.mark_set("insert", "1.0")
        self.text.see("1.0")
        self._modified()

    def current_text(self):
        return self.text.get("1.0", "end-1c")

    def dirty(self):
        return self.cur is not None and self.current_text() != self.clean

    def _modified(self, _e=None):
        try:
            self.text.edit_modified(False)
            d = self.dirty()
            self.state_label.configure(text="Unsaved changes" if d else "")
            self.save_btn.configure(state="normal" if d else "disabled")
            self.reload_btn.configure(state="normal" if d else "disabled")
        except tk.TclError:
            pass

    def leave_ok(self):
        """True when it is fine to leave the file on screen: nothing changed, or the person chose what to do with the changes."""
        if not self.dirty():
            return True
        a = messagebox.askyesnocancel("Unsaved changes", f"Save your changes to {self.cur}?", parent=self)
        if a is None:
            return False
        return self.save() if a else True

    @staticmethod
    def problem_of(rel, text):
        """What is wrong with a settings file's text, or "" (checked for .json and .xml, where a stray comma stops the mod from reading it)."""
        ext = Path(rel).suffix.lower()
        try:
            if ext == ".json":
                json.loads(text)
            elif ext == ".xml":
                import xml.etree.ElementTree as ET
                ET.fromstring(text.encode("utf-8"))
        except ValueError as e:
            return f"This is not valid JSON: {e}"
        except Exception as e:                                           # noqa: BLE001 - the XML parser's own error type
            return f"This is not valid XML: {e}"
        return ""

    def save(self):
        if self.cur is None:
            return False
        text = self.current_text()
        bad = self.problem_of(self.cur, text)
        if bad and not messagebox.askyesno("Save anyway?", bad + "\n\nThe mod may not be able to read it. Save it anyway?", parent=self):
            return False
        try:
            self.mgr().write_config(self.mid, self.cur, text, self.how)
        except me.ModError as e:
            self.say(str(e))
            return False
        self.clean = text
        self._modified()
        self.say(f"Saved {self.cur}." + (f" Note: {bad}" if bad else ""), False)
        self.orig_btn.configure(state="normal" if (self.mgr().config_original(self.mid, self.cur) not in (None, text)) else "disabled")
        self.tab.say(f"Saved the settings of {self.entry['name']}.")
        return True

    def reload(self):
        if self.cur is not None:
            self.show(self.clean)
            self.say("")

    def restore_original(self):
        orig = self.mgr().config_original(self.mid, self.cur) if self.cur else None
        if orig is None:
            self.say("The original is not kept (this file was not changed here yet).")
            return
        self.show(orig)
        self.say("The original text is shown. Press Save to keep it.", False)

    def open_folder(self):
        mgr = self.mgr()
        try:
            path = mgr.config_path(self.mid, self.cur).parent if self.cur else None
        except me.ModError:
            path = None
        if not path or not open_folder(path):
            self.say("The folder could not be opened.")

    def close(self):
        if self.cur is not None and not self.leave_ok():
            return
        self.tab.cfg_wins.pop(self.mid, None)
        self.destroy()


def me_date(ts):
    try:
        return time.strftime("%Y-%m-%d", time.localtime(float(ts))) if ts else ""
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


class ModTab(tk.Frame):
    """A tab: game location on top, the browser on the left, mod info and the installed list on the right."""
    KEY = "game"
    NOTE = ""
    SORTS = me.GB_SORTS
    SITE = "GameBanana"

    def __init__(self, parent, tool):
        super().__init__(parent)
        self.tool = tool
        self.page, self.pages, self.total = 1, 1, 0
        self.items, self.all_items, self.detail, self._busy = [], [], None, False
        self.q_jobs, self.q_active, self.q_current, self.q_results = [], False, None, []     # the install queue
        self.q_mgrs = {}                     # folder -> the manager a waiting or running install uses (the window must use the same one)
        self.manager = None
        self._stop = False
        self.updates = {}                    # mod id -> result of me.check_update
        self.info_wins = {}                  # id(window) -> ModInfoWindow
        self.cfg_wins = {}                   # mod id -> ConfigWindow
        self.setup_header_widgets = []
        self.clock = mx.InstallClock()       # size and time left of the install queue
        self._bar_shown = 0.0
        self._build()

    @property
    def busy(self):
        """Something is running that changes the mods (a task, or the install queue). Browsing and queueing more only look at _busy."""
        return self._busy or self.q_active

    @busy.setter
    def busy(self, value):
        self._busy = bool(value)

    # ------------------------------------------------------------------ the window
    def _build(self):
        self.cards, self.photos, self.sel_index, self.stale, self._cols = [], {}, None, True, 0
        self.big_photo = None
        head = tk.Frame(self)
        head._card = True
        head.pack(fill="x", padx=8, pady=(8, 4))
        inner = tk.Frame(head)
        inner.pack(fill="x", padx=10, pady=8)
        self.build_header(inner)
        self.note = tk.Label(inner, text=self.NOTE, anchor="w", justify="left", wraplength=700, fg="#888888")
        self.note.pack(fill="x", pady=(6, 0))
        inner.bind("<Configure>", lambda e: self.note.configure(wraplength=max(200, e.width - 10)))
        # two tabs: what is installed (first, the whole window) and a picture grid to find new mods
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self.inst_page = tk.Frame(self.nb)
        self.nb.add(self.inst_page, text="Installed")
        self.browse_page = tk.Frame(self.nb)
        self.nb.add(self.browse_page, text="Browse mods")
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.tab_changed())
        self.build_installed(self.inst_page)
        self.build_browse(self.browse_page)
        self.adult_ui()
        self.queue_row = tk.Frame(self)
        self.queue_label = tk.Label(self.queue_row, text="", anchor="w", justify="left", fg="#b36b00")
        self.queue_label.pack(side="left", fill="x", expand=True)
        tk.Button(self.queue_row, text="Clear waiting", command=self.clear_queue).pack(side="right")
        foot = tk.Frame(self)
        self._foot = foot
        foot.pack(fill="x", padx=8, pady=(0, 6))
        self.bar = ttk.Progressbar(foot, length=200, maximum=100)
        self.bar.pack(side="right")
        self.status = tk.Label(foot, text="", anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        self.thumbs = ThumbLoader()
        self.after(200, self._thumb_poll)
        self.after(2000, self._ll_tick)

    def build_browse(self, page):
        self.panes = tk.PanedWindow(page, orient="horizontal", sashrelief="flat", sashwidth=6)
        self.panes.pack(fill="both", expand=True)
        left = tk.Frame(self.panes)
        self.panes.add(left, minsize=360, stretch="always")
        bar = tk.Frame(left)
        bar.pack(fill="x", pady=(6, 2), padx=(6, 0))
        self.query = tk.StringVar()
        self.query_entry = tk.Entry(bar, textvariable=self.query)
        self.query_entry.pack(side="left", fill="x", expand=True)
        self.query_entry.bind("<Return>", lambda e: self.search())
        self.search_btn = tk.Button(bar, text="Search", command=self.search)
        self.search_btn.pack(side="left", padx=(4, 0))
        opts = tk.Frame(left)
        opts.pack(fill="x", pady=(0, 4), padx=(6, 0))
        tk.Label(opts, text="Sort by:").pack(side="left")
        self.sort_box = ttk.Combobox(opts, state="readonly", width=19, values=[x[0] for x in self.SORTS] + list(NAME_SORTS))
        self.sort_box.current(0)
        self.sort_box.pack(side="left", padx=(4, 10))
        self.sort_box.bind("<<ComboboxSelected>>", lambda e: self.sort_changed())
        tk.Label(opts, text="Show:").pack(side="left")
        self.source_box = ttk.Combobox(opts, state="readonly", width=14, values=[ALL_SOURCES, self.SITE])
        self.source_box.current(0)
        self.source_box.pack(side="left", padx=(4, 4))
        self.source_box.bind("<<ComboboxSelected>>", lambda e: self.source_changed())
        opts2 = tk.Frame(left)
        opts2.pack(fill="x", pady=(0, 4), padx=(6, 0))
        tk.Label(opts2, text="Category:").pack(side="left")
        self.cat_box = ttk.Combobox(opts2, state="readonly", width=24, values=[ALL_CATEGORIES])
        self.cat_box.current(0)
        self.cat_box.pack(side="left", padx=(4, 10))
        self.cat_box.bind("<<ComboboxSelected>>", lambda e: self.category_changed())
        self.ll_btn = tk.Button(opts2, text="LoversLab sign in", command=self.ll_button)
        self.ll_shown = False
        wrap = tk.Frame(left)
        wrap.pack(fill="both", expand=True, padx=(6, 0))
        self.canvas = tk.Canvas(wrap, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.cards_frame = tk.Frame(self.canvas)
        self._win = self.canvas.create_window(0, 0, window=self.cards_frame, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.relayout())
        self.cards_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        for w in (self.canvas, self.cards_frame):
            self._wheel_on(w)
        pager = tk.Frame(left)
        pager.pack(fill="x", pady=(4, 4), padx=(6, 0))
        self.prev_btn = tk.Button(pager, text="◀ Previous", command=lambda: self.go(self.page - 1))
        self.prev_btn.pack(side="left")
        self.page_label = tk.Label(pager, text="")
        self.page_label.pack(side="left", padx=8)
        self.next_btn = tk.Button(pager, text="Next ▶", command=lambda: self.go(self.page + 1))
        self.next_btn.pack(side="left")

        info = tk.Frame(self.panes)
        self.panes.add(info, minsize=300, width=360)
        self.big = tk.Label(info, text="", anchor="center")
        self.big.pack(fill="x", padx=8, pady=(8, 0))
        self.title_var = tk.StringVar(value="Pick a mod in the grid.")
        tk.Label(info, textvariable=self.title_var, anchor="w", font=("Segoe UI", 12, "bold"), wraplength=320,
                 justify="left").pack(fill="x", padx=8, pady=(6, 0))
        self.sub_var = tk.StringVar()
        tk.Label(info, textvariable=self.sub_var, anchor="w", fg="#888888").pack(fill="x", padx=8)
        tw = tk.Frame(info)
        tw.pack(fill="both", expand=True, padx=8, pady=6)
        self.text = tk.Text(tw, wrap="word", height=8, state="disabled", relief="flat")
        tsb = ttk.Scrollbar(tw, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=tsb.set)
        self.text.pack(side="left", fill="both", expand=True)
        tsb.pack(side="right", fill="y")
        act = tk.Frame(info)
        act.pack(fill="x", padx=8, pady=(0, 8))
        self.file_box = ttk.Combobox(act, state="readonly")
        self.file_box.pack(fill="x")
        btns = tk.Frame(act)
        btns.pack(fill="x", pady=(6, 0))
        self._btns_row = btns
        # A mod that comes in several files (LoversLab: "Jokers 1.rar", "Resources.zip" ...): the person says which belong together.
        self.files_frame = tk.Frame(act)
        self.files_hint = tk.Label(self.files_frame, text="", anchor="w", justify="left", wraplength=420, fg="#b36b00")
        self.files_hint.pack(fill="x")
        lw = tk.Frame(self.files_frame)
        lw.pack(fill="x", pady=(4, 0))
        self.file_list = tk.Listbox(lw, selectmode="multiple", exportselection=False, height=5, activestyle="none")
        lsb = ttk.Scrollbar(lw, orient="vertical", command=self.file_list.yview)
        self.file_list.configure(yscrollcommand=lsb.set)
        self.file_list.pack(side="left", fill="x", expand=True)
        lsb.pack(side="right", fill="y")
        lrow = tk.Frame(self.files_frame)
        lrow.pack(fill="x", pady=(4, 0))
        tk.Button(lrow, text="Select all", command=lambda: self.file_list.selection_set(0, "end")).pack(side="left")
        tk.Button(lrow, text="Select none", command=lambda: self.file_list.selection_clear(0, "end")).pack(side="left", padx=6)
        self.separate_var = tk.BooleanVar(value=False)
        tk.Checkbutton(lrow, text="Install each file as its own mod", variable=self.separate_var).pack(side="left", padx=6)
        self.multi = False
        self.install_btn = tk.Button(btns, text="Download and install", command=self.install, state="disabled")
        self.install_btn.pack(side="left")
        self.page_btn = tk.Button(btns, text="Open page", command=self.open_page, state="disabled")
        self.page_btn.pack(side="left", padx=6)

    # ---- the grid of mods
    def _scroll(self, e):
        step = -1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1
        self.canvas.yview_scroll(step, "units")
        return "break"

    def _wheel_on(self, widget):
        """Mouse wheel on this widget scrolls the grid. Bound on the widgets themselves, never with bind_all, so it can't
        take the wheel away from the rest of the program (Settings, other tools)."""
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            widget.bind(ev, self._scroll)

    def relayout(self):
        width = max(CARD_W, self.canvas.winfo_width())
        cols = max(1, width // (CARD_W + 8))
        if cols == self._cols and self.cards and len(self.cards) == len(self.items):
            return
        self._cols = cols
        for i, card in enumerate(self.cards):
            card["frame"].grid(row=i // cols, column=i % cols, padx=4, pady=4, sticky="n")

    def clear_cards(self):
        for card in self.cards:
            card["frame"].destroy()
        self.cards, self.photos, self.sel_index, self._cols = [], {}, None, 0
        self.canvas.yview_moveto(0)

    def fill_cards(self):
        from PIL import ImageTk  # noqa: F401 - checked once here so a missing Pillow shows up as a message, not a crash
        self.clear_cards()
        pal = theme.LAST_PAL or {}
        for i, it in enumerate(self.items):
            f = tk.Frame(self.cards_frame, width=CARD_W, height=CARD_H, bd=1, relief="solid", cursor="hand2")
            f.grid_propagate(False)
            f.pack_propagate(False)
            pic = tk.Label(f, text="…", width=1, height=1, bg=pal.get("surface", "#222222"), fg=pal.get("muted", "#888888"))
            pic.configure(width=THUMB_W // 7, height=THUMB_H // 15)
            pic.pack(padx=6, pady=(6, 2))
            name = tk.Label(f, text=it["name"], anchor="w", justify="left", wraplength=CARD_W - 16, font=("Segoe UI", 9, "bold"))
            name.pack(fill="x", padx=6)
            bits = [it.get("author", "")]
            if it.get("likes") not in ("", None):
                bits.append(("↓ " if it.get("source") == "loverslab" else "♥ ") + str(it["likes"]))
            meta = tk.Label(f, text="  ".join(b for b in bits if b), anchor="w", fg="#888888")
            meta.pack(fill="x", padx=6)
            for w in (f, pic, name, meta):
                w.bind("<Button-1>", lambda e, i=i: self.select_item(i))
                self._wheel_on(w)
            self.cards.append({"frame": f, "pic": pic, "name": name, "meta": meta})
            if it.get("thumb"):
                self.thumbs.want(("card", id(self.items), i), it["thumb"], (THUMB_W, THUMB_H))
        self.relayout()
        self.paint_selection()
        theme.apply_theme_tree(self.cards_frame, pal) if pal else None

    def paint_selection(self):
        pal = theme.LAST_PAL or {}
        for i, c in enumerate(self.cards):
            bg = pal.get("select", "#3b82f6") if i == self.sel_index else pal.get("bg", pal.get("surface", "#222222"))
            for w in (c["frame"], c["name"], c["meta"]):
                w.configure(bg=bg)

    def _thumb_poll(self):
        try:
            from PIL import ImageTk
            for key, im in self.thumbs.results():
                if im is None:
                    continue
                kind, ident, idx = key
                if kind == "info":
                    win = self.info_wins.get(ident)
                    if win is not None and win.winfo_exists():
                        win.got_image(idx, im)
                    continue
                if kind == "card" and ident == id(self.items) and idx < len(self.cards):
                    ph = ImageTk.PhotoImage(im)
                    self.photos[idx] = ph
                    self.cards[idx]["pic"].configure(image=ph, text="", width=THUMB_W, height=THUMB_H)
                    if idx == self.sel_index:
                        self.show_big(idx)
            self.after(150, self._thumb_poll)
        except tk.TclError:
            pass

    def show_big(self, idx):
        ph = self.photos.get(idx)
        self.big.configure(image=ph or "", text="" if ph else "")
        self.big_photo = ph

    def select_item(self, i):
        if self._busy or not (0 <= i < len(self.items)):
            return
        self.sel_index = i
        self.paint_selection()
        self.show_big(i)
        self.pick()

    def tab_changed(self):
        if not hasattr(self, "thumbs"):
            return                                                  # still being built
        self.adult_ui()
        if self.nb.select() == str(self.browse_page) and self.stale and not self._busy:
            self.reload_browse()
        elif self.nb.select() == str(self.inst_page):
            self.after(300, self.auto_check)

    def browse_visible(self):
        return self.nb.select() == str(self.browse_page)

    def reload_browse(self):
        """The game changed (or the first time): load the first page of mods when the Browse tab is showing."""
        self.stale = True
        self.items, self.detail = [], None
        self.clear_cards()
        if self.browse_visible():
            self.after(50, self._first_page)

    def _first_page(self):
        if self._busy:
            self.after(200, self._first_page)
        elif self.stale:
            self.stale = False
            self.go(1)

    def build_header(self, parent):
        raise NotImplementedError

    INST_COLS = ("name", "version", "update", "state")
    INST_COLS_CFG = ("name", "cfg", "version", "update", "state")

    def build_installed(self, page):
        top = tk.Frame(page)
        top.pack(fill="x", padx=8, pady=8)
        self.toggle_btn = tk.Button(top, text="Switch off / on", command=self.toggle, state="disabled")
        self.toggle_btn.pack(side="left")
        self.remove_btn = tk.Button(top, text="Remove", command=self.remove, state="disabled")
        self.remove_btn.pack(side="left", padx=6)
        self.config_btn = tk.Button(top, text="\u2699 Settings", command=self.configure_selected, state="disabled")
        self.config_btn.pack(side="left", padx=(0, 6))
        tk.Button(top, text="Refresh", command=self.refresh_installed).pack(side="left")
        tk.Button(top, text="Log", command=self.open_log).pack(side="right")
        self.check_btn = tk.Button(top, text="Check for updates", command=self.check_updates)
        self.check_btn.pack(side="left", padx=(14, 0))
        self.auto_var = tk.BooleanVar(value=bool(_cfg().get("auto_updates", True)))
        tk.Checkbutton(top, text="when this page opens", variable=self.auto_var, command=self.auto_toggled).pack(side="left", padx=(4, 0))
        self.update_btn = tk.Button(top, text="Update", command=self.update_selected, state="disabled")
        self.update_btn.pack(side="left", padx=6)
        self.update_all_btn = tk.Button(top, text="Update all", command=self.update_all)
        self.update_all_btn.pack(side="left")
        imp = tk.Frame(page)
        imp.pack(fill="x", padx=8, pady=(0, 6))
        tk.Label(imp, text="Import mods:").pack(side="left")
        self.import_files_btn = tk.Button(imp, text="Files or archives...", command=self.import_mod_files)
        self.import_files_btn.pack(side="left", padx=(6, 0))
        self.import_folder_btn = tk.Button(imp, text="Folder...", command=self.import_mod_folder)
        self.import_folder_btn.pack(side="left", padx=(6, 0))
        tk.Label(imp, text="mods you downloaded or made yourself", anchor="w").pack(
            side="left", padx=8)
        packs = tk.Frame(page)
        packs.pack(fill="x", padx=8)
        tk.Label(packs, text="Modpack:").pack(side="left")
        for text, cmd in (("Export to file...", self.export_file), ("Copy code", self.export_code), ("Copy link", self.export_link),
                          ("Import from file...", self.import_file), ("Import from code...", self.import_code)):
            tk.Button(packs, text=text, command=cmd).pack(side="left", padx=(6, 0))
        self.build_extras_row(page)
        tk.Label(page, text="Double-click a mod for its details, pictures and creator.", anchor="w").pack(fill="x", padx=8, pady=(6, 2))
        self.inst = ttk.Treeview(page, columns=("name", "version", "update", "cfg", "state"), show="headings", height=7, selectmode="extended")
        for col, text, w in (("name", "Mod", 230), ("version", "Version", 70), ("update", "Update", 130), ("cfg", "", 34), ("state", "State", 130)):
            self.inst.heading(col, text=text)
            self.inst.column(col, width=w, anchor="center" if col == "cfg" else "w", stretch=col != "cfg")
        self.inst.configure(displaycolumns=self.INST_COLS)             # (the gear column is added, right after the name, for games whose mods have settings files)
        self.inst.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.inst.bind("<<TreeviewSelect>>", lambda e: self.inst_pick())
        self.inst.bind("<Button-1>", self.inst_click, add="+")
        self.inst.bind("<Motion>", self.inst_motion)
        self.inst.bind("<Double-1>", self.inst_double)
        self.inst.bind("<Return>", lambda e: self.open_info(self.selected_mod()))
        self.inst.bind("<Control-a>", self.inst_select_all)
        self.inst.bind("<Control-A>", self.inst_select_all)
        self.inst_ids = []

    # ------------------------------------------------------------------ search, profiles, going back, clean-up (32.3)
    def build_extras_row(self, page):
        row = tk.Frame(page)
        row.pack(fill="x", padx=8, pady=(8, 0))
        tk.Label(row, text="Search:").pack(side="left")
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(row, textvariable=self.search_var, width=22)
        self.search_entry.pack(side="left", padx=(6, 0))
        self._search_after = None
        self.search_var.trace_add("write", lambda *a: self.search_changed())
        self.search_entry.bind("<Escape>", lambda e: self.search_var.set(""))
        tk.Button(row, text="\u2715", width=2, command=lambda: self.search_var.set("")).pack(side="left", padx=(2, 0))
        self.count_label = tk.Label(row, text="", anchor="w")
        self.count_label.pack(side="left", padx=8)
        tk.Button(row, text="Clean up...", command=self.open_cleanup).pack(side="right")
        tk.Button(row, text="Kept versions...", command=self.open_backups).pack(side="right", padx=(0, 6))
        if self.can_reorder():
            tk.Button(row, text="Load order...", command=self.open_load_order).pack(side="right", padx=(0, 6))
        tk.Button(row, text="Profiles...", command=self.open_profiles).pack(side="right", padx=(0, 6))
        tk.Button(row, text="Conflicts...", command=self.open_conflicts).pack(side="right", padx=(0, 6))
        self.back_btn = tk.Button(row, text="Go back to earlier version", command=self.rollback_selected, state="disabled")
        self.back_btn.pack(side="right", padx=(0, 6))
        self.build_extra_installed_buttons(row)
        opts = tk.Frame(page)
        opts.pack(fill="x", padx=8)
        mx.BACKUPS_ON = bool(_cfg().get("mod_backups", True))
        self.backup_var = tk.BooleanVar(value=mx.BACKUPS_ON)
        tk.Checkbutton(opts, text="Keep the old version when a mod is updated (so it can be put back)", variable=self.backup_var,
                       command=self.backup_toggled).pack(side="left")

    SEARCH_DELAY_MS = 120

    def search_changed(self):
        """The list follows the search box a moment after the last key (a long list is not rebuilt for every letter)."""
        if self._search_after is not None:
            try:
                self.after_cancel(self._search_after)
            except tk.TclError:
                pass
        self._search_after = self.after(self.SEARCH_DELAY_MS, self.run_search)

    def run_search(self):
        self._search_after = None
        self.fill_installed()

    def build_extra_installed_buttons(self, row):
        """Buttons only some games have (Thunderstore: install what a mod needs)."""

    def backup_toggled(self):
        mx.BACKUPS_ON = bool(self.backup_var.get())
        _set_cfg(mod_backups=mx.BACKUPS_ON)

    def open_profiles(self):
        from toolbox_app import modmgr_windows
        if self.current_manager() is None:
            self.say("Pick the game first.", True)
            return
        modmgr_windows.ProfilesWindow(self)

    def open_backups(self):
        from toolbox_app import modmgr_windows
        if self.current_manager() is None:
            self.say("Pick the game first.", True)
            return
        modmgr_windows.BackupsWindow(self)

    def can_reorder(self):
        """Whether the mods have an order that matters (Deadlock's pak01 ... pak99)."""
        return False

    def open_load_order(self):
        from toolbox_app import modmgr_windows
        if self.current_manager() is None:
            self.say("Pick the game first.", True)
            return
        modmgr_windows.LoadOrderWindow(self)

    def can_start_game(self):
        """Whether the Profiles window offers 'Switch and start the game' (a game the Toolbox can start)."""
        return False

    def start_game(self):
        self.say("The Toolbox cannot start this game.", True)

    def status_text(self):
        try:
            return str(self.status.cget("text"))
        except tk.TclError:
            return ""

    def open_cleanup(self):
        from toolbox_app import modmgr_windows
        if self.current_manager() is None:
            self.say("Pick the game first.", True)
            return
        modmgr_windows.CleanupWindow(self)

    def rollback_selected(self):
        m, mgr = self.selected_mod(), self.current_manager()
        if not m or mgr is None or m.get("foreign") or self.refuse_busy():
            return
        found = mx.list_backups(mgr, m["id"])
        if not found:
            self.say("There is no earlier version of this mod kept.", True)
            return
        b = found[0]
        if not messagebox.askyesno("Go back to an earlier version",
                                   f"Put {m['name']} back to {mx.describe_backup(b)}?\n\nThe version that is installed now is kept too, "
                                   "so you can go forward again.", parent=self):
            return
        self.set_busy(True)
        self.say(f"Putting {m['name']} back...")

        def work():                                                 # worker thread
            return mx.restore_backup(mgr, m["id"], b)

        def done(result, error):
            self.set_busy(False)
            if error is not None:
                self.say(str(error) if isinstance(error, me.ModError) else "The earlier version could not be put back.", True)
                if not isinstance(error, me.ModError):
                    me.mm_log(f"rollback failed: {m['name']}: {type(error).__name__}: {error}")
            else:
                self.updates.pop(str(m["id"]), None)
                self.say(f"{m['name']} is back to version {result.get('version') or 'the earlier one'}.")
            self.refresh_installed()
        self.tool.background(work, done)

    def match_search(self, m):
        words = self.search_var.get().lower().split() if hasattr(self, "search_var") else []
        if not words:
            return True
        hay = " ".join(str(m.get(k, "")) for k in ("name", "version", "author", "id")).lower()
        notes = getattr(self, "_notes_obj", None)
        mgr = self.manager
        if notes is not None and mgr is not None:
            try:
                hay += " " + notes.search_text(mv.mod_key(mgr, m["id"]))
            except (KeyError, OSError, TypeError):
                pass
        return all(w in hay for w in words)

    # ------------------------------------------------------------------ 34: notes, conflicts, links, what went wrong
    def open_pack_link(self, code):
        """A modpack link was opened: the pack is read and the usual question 'download and install them now?' follows."""
        if self.refuse_busy():
            return "Wait for the current task to finish, then open the link again."
        pack, self.link_pack = getattr(self, "link_pack", None), None
        if pack is None:
            return "The modpack could not be read."
        self.remember_game()
        self.run_when_ready(lambda: self.pack_loaded(pack, None))
        return "Modpack opened."

    def run_when_ready(self, fn):
        fn()

    def open_notes(self, m):
        if not m or self.current_manager() is None:
            return
        from toolbox_app import modmgr_ui34
        modmgr_ui34.NotesWindow(self, m)

    def open_conflicts(self):
        if self.current_manager() is None:
            self.say("Pick the game first.", True)
            return
        from toolbox_app import modmgr_ui34
        modmgr_ui34.ConflictsWindow(self)

    def export_link(self):
        pack = self.current_pack()
        if pack is None:
            return
        try:
            link = mv.make_pack_link(me.pack_to_code(pack))
        except me.ModError as e:
            self.say(str(e), True)
            return
        if len(link) > mv.LINK_MAX:
            self.say("This pack is too big for a link (chat apps cut long links). Use Copy code or Export to file.", True)
            return
        self.clipboard_clear()
        self.clipboard_append(link)
        self.say(f"Link for {len(pack['mods'])} mods copied. Whoever opens it on a PC with the Toolbox gets the pack.")

    def watch_note(self):
        """Remember this game's mod list so the start-up check can look for updates."""
        mgr = self.current_manager()
        if mgr is not None and getattr(mgr, "store", None) is not None and mgr.store.mods:
            try:
                mv.remember_manager(mgr, self.game_term() or self.GAME_NAME or self.KEY)
            except OSError:
                pass

    def check_one(self, m, ll_text=None):                       # worker thread
        return me.check_update(m, ll_text)

    # ------------------------------------------------------------------ helpers
    # ------------------------------------------------------------------ starting, cancelling and stopping the game
    run_state = "idle"                    # idle | waiting (Steam was asked) | running | cancelling
    run_token = 0
    run_name = run_dir = ""
    run_started = run_cancel_until = 0.0
    run_start_btn = cancel_btn = kill_btn = None
    RUN_WAIT = 150.0                      # seconds Steam gets to start the game (it may update it or ask for a sign-in first)
    CANCEL_GRACE = 25.0                   # after Cancel: a game Steam still starts in this time is closed again
    POLL_FIRST_MS, POLL_WAIT_MS, POLL_RUN_MS = 1500, 1000, 3000      # how often the game is looked for / looked at

    def build_run_buttons(self, parent, start_btn):
        """The Cancel launch / Kill game buttons, shown beside the Start button only while they mean something."""
        self.run_start_btn = start_btn
        self.cancel_btn = tk.Button(parent, text="Cancel launch", command=self.cancel_launch)
        self.kill_btn = tk.Button(parent, text="Kill game", command=self.kill_game)

    def show_run_buttons(self):
        if self.cancel_btn is None:
            return
        st = self.run_state
        for b, show in ((self.cancel_btn, st in ("waiting", "cancelling")), (self.kill_btn, st == "running")):
            shown = b.winfo_manager() == "pack"                    # (not winfo_ismapped: a tab that is not on screen is not mapped)
            if show and not shown:
                b.pack(side="left", padx=(4, 0), after=self.run_start_btn)
            elif not show and shown:
                b.pack_forget()
        self.cancel_btn.configure(state="disabled" if st == "cancelling" else "normal",
                                  text="Cancelling..." if st == "cancelling" else "Cancel launch")
        if self.run_start_btn is not None:
            self.run_start_btn.configure(state="normal" if st == "idle" else "disabled")

    @staticmethod
    def launch_log(text):
        """modmanager/launch.log: what was asked of Steam and what came of it (for when a game does not start)."""
        try:
            CACHE.mkdir(parents=True, exist_ok=True)
            with open(CACHE / "launch.log", "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
        except OSError:
            pass

    def begin_launch(self, name, appid, args, game_dir, direct=None):
        """Ask Steam to start the game and watch for it: 'Asking Steam...' turns into 'running', or into a clear message when it
        never starts. Cancel launch and Kill game work from here."""
        if self.run_state != "idle":
            self.say(f"{self.run_name} is already being started or running.", True)
            return
        if self.q_active:
            self.say("Mods are still being installed. Start the game when the queue is done.", True)
            return
        try:
            how = direct() if direct else me.start_steam_game(appid, args)
        except Exception as e:                                      # noqa: BLE001
            self.say(f"{name} could not be started: {e}" if direct else f"Steam could not be asked to start {name}: {e}", True)
            return
        self.run_token += 1
        self.launch_log(f"{name}: asked Steam ({how}) to start app {appid} with {args}; watching {game_dir}")
        self.run_name, self.run_dir = name, str(game_dir or "")
        if not self.run_dir:                                        # nothing to watch: say what was done, no more
            self.say(f"Asked Steam to start {name}.")
            return
        self.run_state = "waiting"
        self.run_started = time.time()
        if direct:
            self.say(f"Started {name} ({how}). Waiting for it to appear...")
        else:
            self.say(f"Asked Steam to start {name} ({'steam.exe' if how == 'steam.exe' else 'a Steam link'}). Waiting for it to appear...")
        self.show_run_buttons()
        self.after_run(self.run_token, self.POLL_FIRST_MS)

    def after_run(self, token, ms):
        try:
            self.after(ms, lambda: self.poll_game(token))
        except tk.TclError:
            pass

    def poll_game(self, token):
        if token != self.run_token or self.run_state == "idle":
            return
        folder = self.run_dir
        self.tool.background(lambda: me.game_pids(folder), lambda r, e: self.polled(token, r, e))

    def polled(self, token, pids, error):
        if token != self.run_token or self.run_state == "idle":
            return
        now = time.time()
        name = self.run_name
        if error is not None or pids is None:                       # processes can't be looked at: no watching, no stop buttons
            self.finish_run(f"Asked Steam to start {name} (this PC's programs can't be watched, so the Toolbox can't tell when it runs).")
            return
        if self.run_state == "waiting":
            if pids:
                self.run_state = "running"
                self.run_seen = now
                self.say(f"{name} is running.")
                self.show_run_buttons()
            elif now - self.run_started > self.RUN_WAIT:
                self.finish_run(f"{name} did not start. Look at Steam: it may be updating the game or waiting for you to sign in.", True, diagnose="always")
                return
        elif self.run_state == "running":
            if not pids:
                quick = mv.failed_start(getattr(self, "run_seen", self.run_started), now, True)
                self.finish_run(f"{name} was closed.", diagnose="found" if quick else "")
                return
        elif self.run_state == "cancelling":
            if pids:
                self.tool.background(lambda: me.kill_pids(pids), lambda r, e: None)
            if now >= self.run_cancel_until and not pids:
                self.finish_run("Launch cancelled.")
                return
        self.after_run(token, self.POLL_WAIT_MS if self.run_state != "running" else self.POLL_RUN_MS)

    def finish_run(self, text, problem=False, diagnose=""):
        """diagnose: "" = no look at the log, "found" = only show something when the log names a problem, "always" = also say when it does not."""
        self.launch_log(f"{self.run_name}: {text}")
        name, started = self.run_name, self.run_started
        self.run_state = "idle"
        self.run_token += 1
        self.show_run_buttons()
        self.say(text, problem)
        if diagnose:
            from toolbox_app import modmgr_ui34
            try:
                modmgr_ui34.diagnose_after_run(self, started, name, diagnose == "always")
            except Exception as e:                                  # noqa: BLE001 - the log look is a bonus: it must never break the tab
                me.mm_log(f"diagnose failed: {e}")

    def cancel_launch(self):
        if self.run_state != "waiting":
            return
        self.run_state = "cancelling"
        self.run_cancel_until = time.time() + self.CANCEL_GRACE
        self.say(f"Cancelling... if Steam already started {self.run_name}, it is closed again.")
        self.show_run_buttons()
        folder = self.run_dir
        self.tool.background(lambda: me.kill_pids(me.game_pids(folder) or []), lambda r, e: None)

    def kill_game(self):
        if self.run_state != "running":
            return
        if not messagebox.askyesno("Kill game", f"Close {self.run_name} right now?\n\nWhatever it has not saved is lost.",
                                   parent=self):
            return
        name, folder = self.run_name, self.run_dir
        self.run_token += 1                                         # the watching stops; the answer comes from the kill below
        self.run_state = "idle"
        self.show_run_buttons()
        self.say(f"Closing {name}...")

        def work():
            pids = me.game_pids(folder) or []
            me.kill_pids(pids)
            return len(pids)

        def done(result, error):
            if error is not None:
                self.say(f"{name} could not be closed: {error}", True)
            else:
                self.say(f"{name} was closed." if result else f"{name} was not running.")
        self.tool.background(work, done)

    def post_ui(self, kind, value):
        """From a worker thread: a message for THIS tab's status line or progress bar (it still reaches it when another tab is showing)."""
        self.tool.q.put((kind, value, self))

    def say(self, text, problem=False):
        self.status.configure(text=text, fg="#d9534f" if problem else theme.LAST_PAL.get("fg", "#dddddd"))

    def set_busy(self, on):
        self.busy = on
        state = "disabled" if on else "normal"
        for b in (self.search_btn, self.prev_btn, self.next_btn):
            b.configure(state=state)
        if not on:
            self.install_btn.configure(state="normal" if self.detail else "disabled")
            self.update_pager()
        else:
            self.install_btn.configure(state="disabled")

    def sort_value(self):
        i = self.sort_box.current()
        return self.SORTS[i if 0 <= i < len(self.SORTS) else 0][1]        # the name orders are done here, not by the site

    def sort_changed(self):
        if self.sort_box.current() >= len(self.SORTS):
            self.apply_filters()
        else:
            self.search()

    # ---- filter by site / category, and the orders the sites do not have
    def source_key(self):
        i = self.source_box.current()
        return {0: "", 1: "site", 2: "loverslab"}.get(i, "") if i >= 0 else ""

    def source_changed(self):
        """Another source was picked: that source is asked for on its own, so the pager counts only its mods (an empty source has no pages)."""
        if self._busy:                                                 # a page is loading: do it when that is done
            self.after(150, self.source_changed)
            return
        if self.source_key() == self._src_loaded and not self._cat_loaded:
            self.apply_filters()
        else:
            self._reuse_cat = True
            self.go(1)

    def category_key(self):
        c = self.cat_box.get()
        return "" if c == ALL_CATEGORIES else c

    def category_changed(self):
        """Another category was picked: the first pages are read and only the mods of that category are listed, on as many pages as
        they fill (so a category with nothing in it has no pages)."""
        if self._busy:
            self.after(150, self.category_changed)
            return
        if self.category_key() or self._cat_loaded:
            self._reuse_cat = True                                     # (the same search: what was read is used again)
            self.go(1)
        else:
            self.apply_filters()

    def apply_filters(self, rebuild_categories=False):
        if rebuild_categories:
            cats = self._cat_universe or me.categories_of(self.all_items)
            keep = self.cat_box.get()
            self.cat_box.configure(values=[ALL_CATEGORIES] + cats)
            self.cat_box.set(keep if keep in cats else ALL_CATEGORIES)
        cat = self.cat_box.get()
        items = me.filter_items(self.all_items, self.source_key(), "" if cat == ALL_CATEGORIES else cat, "site")
        j = self.sort_box.current() - len(self.SORTS)
        if j >= 0:
            items = sorted(items, key=lambda it: str(it.get("name", "")).lower(), reverse=(j == 1))
        self.items, self.detail = items, None
        self.fill_cards()
        self.title_var.set("Pick a mod in the grid.")
        self.sub_var.set("")
        self.set_text("")
        self.big.configure(image="", text="")
        self.install_btn.configure(state="disabled")
        self.page_btn.configure(state="disabled")
        shown = len(self.items)
        if self.all_items:
            self.say(f"{shown} of {len(self.all_items)} mods on this page match." if shown != len(self.all_items)
                     else f"{shown} mods on this page.")

    # ---- LoversLab sign in made in the browser (captcha / 2-step work there)
    def ll_browser(self):
        d = self.ll_dlg
        info, ext_btn = d["info"], d["ext_btn"]
        ext_btn.pack_forget()
        b = extbridge.CURRENT
        if b is None:
            info.configure(text="The link to the browser is not available in this window.", fg="#d9534f")
            return
        if not b.running:
            system.set_setting("ext_enabled", True)            # the person asked for the browser sign-in: the extension link is needed
            if not b.start():
                info.configure(text="Toolbox could not open its local port (47615-47619). Close the program that uses them and try again.", fg="#d9534f")
                return
            if b.refresh_snapshot:
                b.refresh_snapshot()
        if not b.paired():
            info.configure(text="The Toolbox helper extension is not paired with a browser yet. Open the Browser extension tool "
                                "(one button installs it), then come back here.", fg="#d9534f")
            ext_btn.pack(anchor="w", padx=14, pady=(4, 0))
            return
        b.request_ll()
        started = time.time()
        webbrowser.open(ll_engine.BASE + "/login/")
        info.configure(text="LoversLab is opening in your default browser (it must be the one with the Toolbox helper). Sign in there. "
                            "When you are in, the helper hands the login to Toolbox by itself. If nothing happens, click the helper's "
                            "icon in the browser and press \"Send my LoversLab login to Toolbox\". Waiting...", fg=theme.LAST_PAL.get("fg", "#dddddd"))
        d["browser"].configure(state="disabled")
        self.ll_wait_poll(d["win"], started)

    def ll_wait_poll(self, dlg, started):
        try:
            if not dlg.winfo_exists():
                return                                          # closed: the hand-over is still accepted for a while
            b = extbridge.CURRENT
            if b is not None and b.ll_done[0] >= started:
                dlg.destroy()
                self.adult_ui()
                return
            if time.time() - started > extbridge.LL_WAIT_SECONDS:
                self.ll_dlg["info"].configure(text="Nothing arrived from the browser. Try again, or check that the helper is paired.", fg="#d9534f")
                self.ll_dlg["browser"].configure(state="normal")
                return
            dlg.after(1000, lambda: self.ll_wait_poll(dlg, started))
        except tk.TclError:
            pass

    def _ll_tick(self):
        """Every couple of seconds: keep the LoversLab button right, and say so when the browser handed a login over."""
        try:
            self.adult_ui()
            b = extbridge.CURRENT
            if b is not None and self.winfo_ismapped() and b.ll_done[0] > _LL_SEEN[0]:
                _LL_SEEN[0] = b.ll_done[0]
                self.say("Signed in to LoversLab" + (f" as {b.ll_done[1]}" if b.ll_done[1] else "") + ", with your browser's login.")
                if self.sel_index is not None and self.sel_index < len(self.items) and self.items[self.sel_index].get("source") == "loverslab":
                    self.pick()
            self.after(2000, self._ll_tick)
        except tk.TclError:
            pass

    # ---- LoversLab sign in (18+ only)
    def adult_ui(self):
        """Show or hide everything that is LoversLab, following the 18+ setting."""
        on = adult_on()
        if on and not self.ll_shown:
            self.ll_btn.pack(side="left")
            self.ll_shown = True
        elif not on and self.ll_shown:
            self.ll_btn.pack_forget()
            self.ll_shown = False
        values = [ALL_SOURCES, self.SITE] + (["LoversLab"] if on else [])
        if list(self.source_box.cget("values")) != values:
            cur = self.source_box.current()
            self.source_box.configure(values=values)
            self.source_box.current(cur if 0 <= cur < len(values) else 0)
            if self.source_key() != self._src_loaded and self.all_items:         # (18+ was switched off while LoversLab was picked)
                self.after(0, self.source_changed)
        if on:
            sess = ll_session()
            self.ll_btn.configure(text="LoversLab: sign out" if sess.logged_in() else "LoversLab sign in")

    def ll_button(self):
        sess = ll_session()
        if sess.logged_in():
            if messagebox.askyesno("LoversLab", "Sign out of LoversLab? The saved session is deleted from this PC.", parent=self):
                sess.logout()
                self.adult_ui()
                self.say("Signed out of LoversLab.")
                if self.sel_index is not None:
                    self.pick()
            return
        self.ll_dialog()

    def ll_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("Sign in to LoversLab")
        dlg.transient(self.winfo_toplevel())
        dlg.resizable(False, False)
        tk.Label(dlg, text="Sign in to LoversLab", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=14, pady=(12, 2))
        tk.Label(dlg, justify="left", wraplength=340, fg="#888888",
                 text="Your login is sent to loverslab.com only, the same as in your browser. The password is not saved; only the "
                      "session LoversLab gives back is kept on this PC so you stay signed in. A captcha or 2-step code cannot be "
                      "answered here: use the browser sign-in below for that.").pack(anchor="w", padx=14)
        form = tk.Frame(dlg)
        form.pack(fill="x", padx=14, pady=8)
        tk.Label(form, text="Email or display name").grid(row=0, column=0, sticky="w")
        user = tk.Entry(form, width=36)
        user.grid(row=1, column=0, sticky="we", pady=(0, 6))
        tk.Label(form, text="Password").grid(row=2, column=0, sticky="w")
        pw = tk.Entry(form, width=36, show="*")
        pw.grid(row=3, column=0, sticky="we")
        msg = tk.Label(dlg, text="", fg="#d9534f", wraplength=340, justify="left")
        msg.pack(anchor="w", padx=14)
        btns = tk.Frame(dlg)
        btns.pack(fill="x", padx=14, pady=(6, 8))
        go_btn = tk.Button(btns, text="Sign in")
        go_btn.pack(side="right")
        tk.Button(btns, text="Cancel", command=dlg.destroy).pack(side="right", padx=6)
        tk.Frame(dlg, height=1, bg="#555555").pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(dlg, text="Captcha or a 2-step code on your account?", font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14)
        tk.Label(dlg, justify="left", wraplength=340, fg="#888888",
                 text="Sign in on LoversLab itself, in your browser. The Toolbox helper extension then hands that login to Toolbox "
                      "by itself. This needs the extension from the Browser extension tool (installed and paired once).").pack(anchor="w", padx=14)
        browser_btn = tk.Button(dlg, text="Sign in with my browser", command=self.ll_browser)
        browser_btn.pack(anchor="w", padx=14, pady=(6, 2))
        info = tk.Label(dlg, text="", wraplength=340, justify="left")
        info.pack(anchor="w", padx=14)
        ext_btn = tk.Button(dlg, text="Open Browser extension", command=lambda: (dlg.destroy(), system.requests.put("open:Browser extension")))
        tk.Frame(dlg, height=10).pack()
        self.ll_dlg = {"win": dlg, "user": user, "pw": pw, "msg": msg, "go": go_btn, "info": info, "ext_btn": ext_btn, "browser": browser_btn}

        def submit(_e=None):
            u, p = user.get().strip(), pw.get()
            if not u or not p:
                msg.configure(text="Type your email and password.")
                return
            go_btn.configure(state="disabled", text="Signing in...")
            msg.configure(text="", fg="#d9534f")

            def finished(result, error):
                if not dlg.winfo_exists():
                    return
                if error is not None:
                    go_btn.configure(state="normal", text="Sign in")
                    msg.configure(text=str(error) if isinstance(error, (me.ModError, ll_engine.LLError)) else "Sign in did not work.")
                    return
                dlg.destroy()
                self.adult_ui()
                self.say(f"Signed in to LoversLab{(' as ' + result) if result else ''}.")
                if self.sel_index is not None:
                    self.pick()

            def work():
                sess = ll_session()
                sess.login(u, p)
                return sess.member_name()

            self.tool.background(work, finished)

        go_btn.configure(command=submit)
        for e in (user, pw):
            e.bind("<Return>", submit)
        theme.apply_theme_tree(dlg, theme.LAST_PAL) if theme.LAST_PAL else None
        user.focus_set()

    def update_pager(self):
        self.page_label.configure(text=f"Page {self.page} of {self.pages}  ({self.total} mods)" if self.total else "")
        self.prev_btn.configure(state="normal" if self.page > 1 and not self._busy else "disabled")
        self.next_btn.configure(state="normal" if self.page < self.pages and not self._busy else "disabled")

    def set_text(self, text):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.configure(state="disabled")

    # ------------------------------------------------------------------ browsing
    def fetch_page(self, page, query, sort):                       # runs on a worker thread
        raise NotImplementedError

    def search(self):
        self.go(1)

    def go(self, page):
        if self._busy:
            return
        page = max(1, page)
        query, sort = self.query.get(), self.sort_value()
        adult = adult_on()                                             # read here: the worker thread must not touch Tk
        game = self.game_term()
        self.adult_ui()
        source = self.source_key()                                     # read here too: one source is fetched on its own
        cat = self.category_key()
        reuse, self._reuse_cat = self._reuse_cat, False
        self.set_busy(True)
        self.say("Looking through the mods for that category..." if cat else "Loading mods...")
        self.tool.background(lambda: self.fetch_mixed(page, query, sort, adult, game, source, cat, reuse), lambda r, e: self.got_page(page, r, e, source, cat))

    def game_term(self):
        return ""

    _src_loaded = ""                                               # the source (filter) the page on show was fetched for
    _ll_cache = None                                               # (key, time, items): every LoversLab file of the last search
    LL_CRAWL_PAGES = 12                                            # how many LoversLab result pages are read for the LoversLab-only list

    def ll_all(self, game, query, fresh):                          # worker thread
        """Every LoversLab file that is about this game (the result pages are read one after the other until they run out of
        matching files), so the LoversLab-only list has exactly as many pages as it has files."""
        key = (game.lower(), (query or "").strip().lower())
        c = self._ll_cache
        if c and not fresh and c[0] == key and time.time() - c[1] < 300:
            return c[2]
        q = f"{game} {(query or '').strip()}".strip()
        items, seen = [], set()

        def take(r):
            got = [it for it in r["items"] if it["id"] not in seen and me.ll_relevant(it, game)]
            for it in got:
                seen.add(it["id"])
                items.append(it)
            return bool(got)

        first = me.ll_browse(q, 1)                                     # (an error here is shown: LoversLab is not reachable)
        more = take(first) and first["pages"] > 1
        nxt = 2
        while more and nxt <= self.LL_CRAWL_PAGES:
            batch = list(range(nxt, min(nxt + 3, self.LL_CRAWL_PAGES + 1)))

            def one(n):
                try:
                    return me.ll_browse(q, n)
                except me.ModError:
                    return {"items": [], "pages": n}               # a page that cannot be read ends the list
            res = me.run_parallel([lambda n=n: one(n) for n in batch])
            full = [take(r) for r in res]
            more = all(full) and res[-1]["pages"] > batch[-1]
            nxt = batch[-1] + 1
        self._ll_cache = (key, time.time(), items)
        return items

    _cat_loaded = ""                                               # the category the page on show was fetched for
    _cat_universe = None                                           # every category seen while looking through the pages
    _cat_cache = None                                              # (key, time, items): the mods of the first pages of the last search
    CAT_CRAWL_PAGES = 10                                           # how many pages are read to find the mods of a category

    def cat_all(self, query, sort, adult, game, source, fresh):    # worker thread
        key = (query.strip().lower(), sort, adult, game.lower(), source)
        c = self._cat_cache
        if c and not fresh and c[0] == key and time.time() - c[1] < 300:
            return c[2]
        first = self.fetch_mixed(1, query, sort, adult, game, source)
        items, seen = [], set()

        def take(r):
            for it in r["items"]:
                k = (it.get("source", ""), str(it.get("id")))
                if k not in seen:
                    seen.add(k)
                    items.append(it)
        take(first)
        last = min(first["pages"], self.CAT_CRAWL_PAGES)
        nxt = 2
        while nxt <= last:
            batch = list(range(nxt, min(nxt + 3, last + 1)))

            def one(n):
                try:
                    return self.fetch_mixed(n, query, sort, adult, game, source)
                except me.ModError:
                    return {"items": [], "pages": 0}               # a page that cannot be read is skipped
            for r in me.run_parallel([lambda n=n: one(n) for n in batch]):
                take(r)
            nxt = batch[-1] + 1
        got = (items, last, first["pages"])
        self._cat_cache = (key, time.time(), got)
        return got

    _reuse_cat = False

    def fetch_mixed(self, page, query, sort, adult, game, source="", category="", reuse=False):         # worker thread
        if category:
            items, read, of = self.cat_all(query, sort, adult, game, source, fresh=(page == 1 and not reuse))
            hits = me.filter_items(items, "", category)
            per = me.PER_PAGE
            pages = max(1, -(-len(hits) // per))
            page = min(max(1, page), pages)
            return {"total": len(hits), "items": hits[(page - 1) * per:page * per], "pages": pages,
                    "categories": me.categories_of(items), "looked": (read, of)}
        if source == "site":                                           # one source only: its own pages, nothing of the other
            return self.fetch_page(page, query, sort)
        if source == "loverslab":
            if not (adult and game):
                return {"total": 0, "items": [], "pages": 1}
            found = self.ll_all(game, query, fresh=(page == 1))
            per = me.PER_PAGE
            pages = max(1, -(-len(found) // per))
            page = min(max(1, page), pages)
            return {"total": len(found), "items": found[(page - 1) * per:page * per], "pages": pages}
        result = self.fetch_page(page, query, sort)
        if adult and game:
            try:
                # LoversLab has every game: search with the game's name too, and keep only what is really about this game
                found = me.ll_browse(f"{game} {(query or '').strip()}".strip(), page)["items"]
                extra = [it for it in found if me.ll_relevant(it, game)]
            except me.ModError:
                extra = []                                          # LoversLab being down never breaks the normal list
            if extra:
                mixed, ours, theirs = [], list(result["items"]), extra
                while ours or theirs:
                    mixed.extend(ours[:3]); ours = ours[3:]
                    mixed.extend(theirs[:1]); theirs = theirs[1:]
                result = dict(result, items=mixed, total=result["total"] + len(extra))
        return result

    def got_page(self, page, result, error, source=None, category=None):
        self.set_busy(False)
        if error is not None:
            self.say(str(error) if isinstance(error, me.ModError) else "That didn't work. Try again.", True)
            return
        self.page, self.total, self.pages, self.all_items = page, result["total"], result["pages"], result["items"]
        self._src_loaded = self.source_key() if source is None else source
        self._cat_loaded = self.category_key() if category is None else category
        self._cat_universe = result.get("categories") if self._cat_loaded else None
        self.stale = False
        self.apply_filters(rebuild_categories=True)
        self.update_pager()
        if self._cat_loaded and result.get("looked"):
            read, of = result["looked"]
            self.say(f"{result['total']} mods in \"{self._cat_loaded}\"" + (f" (looked through the first {read} of {of} pages)" if read < of else "") + ".")
        if not self.all_items:
            self.say("No mods found.")

    def pick(self):
        if self.sel_index is None:
            return
        item = self.items[self.sel_index]
        self.detail = None
        if item.get("source") == "loverslab":
            self.detail = {"id": item["id"], "name": item["name"], "author": item["author"], "version": item.get("version", ""),
                           "downloads": item.get("likes") or 0, "text": item.get("description", ""), "url": item["url"],
                           "files": [], "source": "loverslab", "thumb": item.get("thumb", ""), "category": item.get("category", "")}
            self.title_var.set(item["name"])
            self.sub_var.set(self.sub_text(self.detail))
            self.page_btn.configure(state="normal")
            self.install_btn.configure(state="disabled")
            self.show_files(self.detail)
            if ll_session().logged_in():
                self.set_text((item.get("description") or "(no description)") + "\n\nLooking up the files...")
                self.tool.background(lambda: ll_session().files(item["url"]), lambda r, e: self.got_ll_files(item, r, e))
            else:
                self.set_text((item.get("description") or "(no description)") + "\n\nPress \"LoversLab sign in\" above with your "
                              "LoversLab login to download this here. Without it you can open the page.")
            return
        self.install_btn.configure(state="disabled")
        self.title_var.set(item["name"])
        self.sub_var.set("Loading...")
        self.set_text("")
        self.tool.background(lambda: self.fetch_detail(item), lambda r, e: self.got_detail(item, r, e))

    def fetch_detail(self, item):                                  # worker thread
        raise NotImplementedError

    def got_detail(self, item, result, error):
        if self.sel_index is None or self.items[self.sel_index] is not item:
            return                                                 # another mod was picked meanwhile
        if error is not None:
            self.sub_var.set("")
            self.say(str(error) if isinstance(error, me.ModError) else "The mod's page could not be loaded.", True)
            return
        self.detail = result
        result.setdefault("thumb", item.get("thumb", ""))
        if item.get("category"):
            result.setdefault("category", item["category"])
        self.title_var.set(result["name"])
        self.sub_var.set(self.sub_text(result))
        self.set_text(result.get("text") or "(no description)")
        self.show_files(result)
        self.page_btn.configure(state="normal" if result.get("url") else "disabled")
        self.install_btn.configure(state="normal" if not self._busy else "disabled")

    def got_ll_files(self, item, result, error):
        if self.sel_index is None or self.sel_index >= len(self.items) or self.items[self.sel_index] is not item:
            return
        base = (item.get("description") or "(no description)")
        if error is not None:
            self.set_text(base + "\n\n" + (str(error) if isinstance(error, (me.ModError, ll_engine.LLError)) else "The files could not be looked up."))
            return
        self.detail["files"] = [{"name": f["name"], "url": f["url"], "size": f.get("size", 0)} for f in result]
        self.set_text(base + f"\n\n{len(result)} file{'s' if len(result) != 1 else ''} available to download here.")
        self.show_files(self.detail)
        self.install_btn.configure(state="normal" if not self._busy else "disabled")

    def sub_text(self, d):
        parts = [f"by {d['author']}" if d.get("author") else "", f"version {d['version']}" if d.get("version") else "",
                 f"{d.get('downloads', 0):,} downloads"]
        return "   ".join(p for p in parts if p)

    def set_multi(self, on):
        """Show the list where several files can be ticked (on), or the single drop-down (off)."""
        self.multi = bool(on)
        if on:
            self.file_box.pack_forget()
            self.files_frame.pack(fill="x", before=self._btns_row)
        else:
            self.files_frame.pack_forget()
            if self.file_box.winfo_manager() != "pack":
                self.file_box.pack(fill="x", before=self._btns_row)

    @staticmethod
    def file_label(f):
        return f"{f['name']} ({me.human_size(f['size'])})" if f.get("size") else f["name"]

    def show_files(self, d):
        files = d.get("files") or []
        self.file_box.configure(values=[self.file_label(f) for f in files], state="readonly")
        if files:
            self.file_box.current(0)
        else:
            self.file_box.set("")
        if len(files) > 1:
            self.file_list.delete(0, "end")
            for f in files:
                self.file_list.insert("end", self.file_label(f))
            self.file_list.selection_set(0, "end")                  # everything ticked: take away what does not belong
            self.file_list.configure(height=min(max(len(files), 2), 7))
            self.files_hint.configure(text=f"This mod comes in {len(files)} files. Tick the files that belong to your install "
                                           "(the description above says which ones are needed, for example the main file and its "
                                           "resources). They are unpacked together into one mod.")
            self.set_multi(True)
        else:
            self.set_multi(False)

    def chosen_files(self):
        """What the person picked: a list of file numbers when the mod has several files, else the number of the one file."""
        if self.multi:
            return [int(i) for i in self.file_list.curselection()]
        return self.file_box.current()

    def open_page(self):
        if self.detail and self.detail.get("url"):
            webbrowser.open(self.detail["url"])

    # ------------------------------------------------------------------ installing
    def ready(self):
        """The manager of the chosen game, or None (with a message)."""
        raise NotImplementedError

    def install(self):
        if not self.detail:
            return
        if self._busy:                                              # another kind of task (loading, an import ...) is running
            self.say("Wait for the current task to finish, then press the button again.", True)
            return
        ll = self.detail.get("source") == "loverslab"
        mgr = self.ready_ll() if ll else self.ready()
        if mgr is None:
            return
        detail = self.detail
        if not ll:
            self.manager = mgr
        choice = self.chosen_files()
        if isinstance(choice, list) and not choice:
            self.say("Tick at least one of the files first.", True)
            return
        separate = bool(self.multi and self.separate_var.get() and isinstance(choice, list) and len(choice) > 1)
        key = str(detail["id"])
        if key in {str(j["detail"]["id"]) for j in self.q_jobs} or (self.q_current and str(self.q_current["detail"]["id"]) == key):
            self.say(f"{detail['name']} is already in the queue.", True)
            return

        def progress(done, total):
            if total:
                self.post_ui("bar", min(100, done * 100 // total))

        def one(d, ch, prog):
            if d.get("source") == "loverslab":
                return self.do_install_ll(mgr, d, ch, prog)
            return self.do_install(mgr, d, ch, prog)

        def work():                                                 # worker thread
            if not separate:
                return one(detail, choice, progress)
            msgs = []                                               # each ticked file becomes a mod of its own
            for n, idx in enumerate(choice):
                stem = Path(detail["files"][idx]["name"]).stem
                d2 = dict(detail, id=f"{detail['id']}-{me.safe_name(stem)}", name=f"{detail['name']} - {stem}", gb_id=detail.get("gb_id", detail["id"]))
                msgs.append(one(d2, [idx], me.scaled_progress(progress, n, len(choice))))
            return f"{len(msgs)} files were installed as separate mods."

        self.q_mgrs[str(mgr.root)] = mgr
        self.q_jobs.append({"detail": detail, "name": detail["name"], "work": work, "bytes": self.job_bytes(detail, choice)})
        self._q_total += 1
        self.show_queue()
        if self.q_active:
            self.say(f"{detail['name']} was added to the queue ({len(self.q_jobs)} waiting).")
        else:
            self.q_next()

    @staticmethod
    def job_bytes(detail, choice):
        """The download size of what was picked (0 when the site does not say)."""
        files = detail.get("files") or []
        picks = choice if isinstance(choice, list) else [choice]
        total = 0
        for i in picks:
            try:
                total += int(files[i].get("size") or 0)
            except (IndexError, TypeError, ValueError, AttributeError):
                return 0
        return total

    def bar_tick(self, value):
        """The progress of the running install: moves the bar and keeps the time left up to date (the text at most once a second)."""
        self.bar.configure(value=value)
        if self.q_active:
            self.clock.tick(value)
            now = time.time()
            if now - self._bar_shown >= 1.0:
                self._bar_shown = now
                self.show_queue()

    def time_left_text(self):
        """'(1.2 GB, about 3 min left)' for the install that runs, '' when nothing is known yet."""
        job = self.q_current
        if not job:
            return ""
        bits = []
        if job.get("bytes"):
            bits.append(me.human_size(job["bytes"]))
        eta = self.clock.eta()
        if eta is not None:
            bits.append(mx.fmt_eta(eta) + " left")
        return f" ({', '.join(bits)})" if bits else ""

    def waiting_text(self):
        """'(about 6 min)' for the mods that wait, '' when it cannot be said yet."""
        if not self.q_jobs:
            return ""
        est = self.clock.wait_estimate([j.get("bytes", 0) for j in self.q_jobs])
        cur = self.clock.eta() if self.q_current else 0
        if est is None or (self.q_current and cur is None):
            return ""
        left = est + (cur or 0)
        return f" ({mx.fmt_eta(left)} in all)" if left >= 10 else ""

    # ---- the install queue: mods are installed one after the other; more can be added while one is running
    def q_next(self):
        if self.q_active or not self.q_jobs:
            return
        job = self.q_jobs.pop(0)
        self.q_active, self.q_current = True, job
        job["started"] = time.time()
        self.clock.start(job.get("bytes", 0))
        me.mm_log(f"install started: {job['name']} ({len(self.q_jobs)} more waiting)")
        self._stop = False
        self.bar.configure(value=0)
        self.install_btn.configure(state="normal" if self.detail else "disabled")
        waiting = f" ({len(self.q_jobs)} more waiting)" if self.q_jobs else ""
        self.say(f"Downloading {job['name']}...{waiting}")
        self.show_queue()
        self.tool.background(job["work"], lambda r, e: self.q_done(job, r, e))

    def q_done(self, job, result, error):
        self.q_active, self.q_current = False, None
        if not self.q_jobs:
            self.q_mgrs = {}
        self.bar.configure(value=0)
        took = time.time() - job.get("started", time.time())
        if error is None:
            self.clock.finish()
        else:
            self.clock.abort()
        if error is not None:
            text = str(error) if isinstance(error, me.ModError) else "The install did not work."
            self.q_results.append((job["name"], False, text))
            me.mm_log(f"install FAILED: {job['name']} after {took:.1f}s: {text}" + ("" if isinstance(error, me.ModError) else f" [{type(error).__name__}: {error}]"))
        else:
            self.q_results.append((job["name"], True, result or "Installed."))
            me.mm_log(f"install done: {job['name']} in {took:.1f}s")
        self.refresh_installed()
        self.show_queue()
        if self.q_jobs:
            self.say(f"{job['name']}: {self.q_results[-1][2]}", not self.q_results[-1][1])
            self.q_next()
            return
        done, self.q_results = self.q_results, []
        if len(done) == 1:
            self.say(done[0][2], not done[0][1])
            self.end_job(done[0][2], done[0][1])
            return
        bad = [f"{n}: {t}" for n, ok, t in done if not ok]
        good = [n for n, ok, _t in done if ok]
        text = f"{len(good)} of {len(done)} mods were installed." if bad else f"All {len(done)} mods were installed."
        if bad:
            text += " Not installed: " + "; ".join(bad)
        self.say(text, bool(bad))
        self.end_job(text, not bad)

    # ---- the install queue in the Jobs window (a tracked entry: it never takes one of the parallel places)
    _qjob = None
    _q_total = 0
    _q_cancelled = False                                           # cancelled in the Jobs window: the entry is closed, it is not opened again for the mod still running

    def sync_job(self):
        """Show the queue in the Jobs window while mods are waiting or being installed."""
        if not (self.q_active or self.q_jobs) or self._q_cancelled:
            return
        try:
            from toolbox_app import jobs
            if self._qjob is None or self._qjob.status != "active":
                self._qjob = jobs.QUEUE.track(self.tool.TITLE, "Installing mods", self.job_cancelled)
            waiting, doing = len(self.q_jobs), 1 if self.q_active else 0
            total = max(self._q_total, waiting + doing, 1)
            self._qjob.progress = min(100.0, 100.0 * (total - waiting - doing + (self.clock.pct() / 100.0 if doing else 0)) / total)
            self._qjob.message = ((f"Installing {self.q_current['name']}" + self.time_left_text()) if self.q_current else "Waiting") + (
                f", {waiting} waiting" if waiting else "") + (self.waiting_text() if waiting else "")
            jobs.QUEUE._bump()
        except Exception:                                          # noqa: BLE001 - the Jobs window must never break an install
            self._qjob = None

    def end_job(self, text, ok):
        job, self._qjob, self._q_total, self._q_cancelled = self._qjob, None, 0, False
        if job is None:
            return
        try:
            from toolbox_app import jobs
            jobs.QUEUE.end_tracked(job, "cancelled" if job.cancel_requested else ("done" if ok else "failed"), text)
        except Exception:                                          # noqa: BLE001
            pass

    def job_cancelled(self):
        """Cancel was pressed in the Jobs window: the mods still waiting are dropped (the one being installed finishes)."""
        self._q_cancelled = True
        try:
            self.after(0, self.clear_queue)
        except tk.TclError:
            pass

    def clear_queue(self):
        """Drop the mods that are still waiting (the one being installed finishes)."""
        n = len(self.q_jobs)
        self.q_jobs = []
        if not self.q_active:
            self.q_mgrs = {}
        self.show_queue()
        if n:
            me.mm_log(f"queue cleared: {n} waiting mod(s) dropped")
            self.say(f"{n} waiting mod{'s were' if n != 1 else ' was'} taken off the queue.")
        if not self.q_active:
            self.end_job("Taken off the queue.", True)

    def show_queue(self):
        if not hasattr(self, "queue_row"):
            return
        self.sync_job()
        if not self.q_active and not self.q_jobs:
            self.queue_row.pack_forget()
            return
        parts = []
        if self.q_current:
            parts.append(f"Installing: {self.q_current['name']}{self.time_left_text()}")
        if self.q_jobs:
            names = [j["name"] for j in self.q_jobs]
            parts.append(f"Waiting ({len(names)}): " + ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")
                         + self.waiting_text())
        self.queue_label.configure(text="     ".join(parts), wraplength=max(300, self.winfo_width() - 200))
        if self.queue_row.winfo_manager() != "pack":
            self.queue_row.pack(fill="x", padx=8, pady=(0, 2), before=self._foot)

    def do_install(self, mgr, detail, choice, progress):          # worker thread
        raise NotImplementedError

    def ready_ll(self):
        return self.ready()

    def do_install_ll(self, mgr, detail, choice, progress):       # worker thread
        """A LoversLab file: downloaded with the signed-in session, then placed like any other mod."""
        files = detail.get("files") or []
        if not files:
            raise me.ModError("This mod has no file to download.")
        picked = me.pick_files(files, choice)
        folder = CACHE / "cache" / "loverslab" / me.safe_name(str(detail["id"]))
        progs = me.parallel_progress(progress, len(picked))
        fresh = bool(detail.get("_fresh"))                         # an update always fetches the new file

        def get(n):
            f = picked[n]
            path = ll_session().download(f["url"], folder, progs[n], reuse=False) if fresh else ll_session().download(f["url"], folder, progs[n])
            if progs[n]:
                progs[n](1, 1)
            return path
        paths = me.run_parallel([lambda n=n: get(n) for n in range(len(picked))])          # several files of one mod come down together
        if len(picked) == 1:
            return self.place_ll(mgr, detail, picked[0], paths[0])
        merged = self.merge_downloads(folder, paths)
        return self.place_ll(mgr, detail, {"name": picked[0]["name"], "names": [f["name"] for f in picked]}, merged)

    @staticmethod
    def merge_downloads(folder, paths):                           # worker thread
        """The downloaded files of ONE mod, unpacked on top of each other into a single folder (made new each time)."""
        out = Path(folder) / "merged"
        shutil.rmtree(out, ignore_errors=True)
        return me.merge_extract(paths, out)

    def place_ll(self, mgr, detail, f, path):                     # worker thread
        raise NotImplementedError

    def installed_done(self, result, error):
        self.set_busy(False)
        self.bar.configure(value=0)
        if error is not None:
            self.say(str(error) if isinstance(error, me.ModError) else "The install did not work.", True)
            return
        self.refresh_installed()
        self.say(result or "Installed.")

    # ------------------------------------------------------------------ the installed list
    def detect_existing(self):
        """Mods that are already in the game are found and listed (Deadlock and CrossWorlds)."""

    def refresh_installed(self):
        if not self.q_active:                                      # (not while a mod is being put in: both would write the list)
            self.detect_existing()
        self.fill_installed()
        self.watch_note()

    def fill_installed(self):
        """Show the installed mods that match the search box (inst_ids keeps all of them: the row number is the place in it)."""
        self.inst.delete(*self.inst.get_children())
        self.inst_ids = []
        self._notes_obj = mv.Notes()
        mgr = self.current_manager()
        can_cfg = mgr is not None and hasattr(mgr, "config_files")
        try:
            clashes = mgr.conflicts() if mgr is not None and hasattr(mgr, "conflicts") else {}
        except (me.ModError, OSError):
            clashes = {}
        self.inst.configure(displaycolumns=self.INST_COLS_CFG if can_cfg else self.INST_COLS)        # the gear column only where mods can have settings files
        if mgr is None:
            self.count_label.configure(text="")
            self.inst_pick()
            return
        shown = 0
        for m in mgr.installed():
            state = "missing" if m.get("missing") else ("on" if m.get("enabled") else "off")
            if m.get("foreign"):
                state += " (r2modman)"
            m["_cfg"] = False
            m["_clash"] = clashes.get(str(m["id"]), [])
            if m["_clash"]:
                state += " (conflict)"
            if can_cfg and not m.get("foreign"):
                try:
                    m["_cfg"] = bool(mgr.config_files(m["id"])) or bool(hasattr(mgr, "option_groups") and mgr.option_groups(m["id"]))
                except (me.ModError, OSError):
                    pass
            m["_needs"] = []
            if not m.get("foreign"):
                try:
                    m["_needs"] = mx.missing_deps(mgr, m)
                except (me.ModError, OSError):
                    pass
                if m["_needs"]:
                    state += f" (needs {len(m['_needs'])})"
            self.inst_ids.append(m)
            if self.match_search(m):
                shown += 1
                self.inst.insert("", "end", iid=str(len(self.inst_ids) - 1),
                                 values=(m["name"], m.get("version", ""), self.update_text(m), "\u2699" if m["_cfg"] else "", state))
        total = len(self.inst_ids)
        self.count_label.configure(text=(f"{shown} of {total} mods" if shown != total else f"{total} mod{'s' if total != 1 else ''}") if total else "")
        self.inst_pick()

    def current_manager(self):
        return None

    def inst_select_all(self, event=None):
        self.inst.selection_set(self.inst.get_children())
        return "break"

    def selected_mods(self):
        """The mods picked in the list (Ctrl-click and Shift-click pick several)."""
        out = []
        for i in self.inst.selection():
            if str(i).isdigit() and int(i) < len(self.inst_ids):
                out.append(self.inst_ids[int(i)])
        return out

    def inst_pick(self):
        sel = self.selected_mods()
        m = sel[0] if len(sel) == 1 else None
        if len(sel) > 1:
            own = [x for x in sel if not x.get("foreign")]
            usable = [x for x in own if not x.get("missing")]
            ups = [x for x in own if self.has_update(x)]
            any_on = any(x.get("enabled") for x in usable)
            self.toggle_btn.configure(state="normal" if usable else "disabled", text=f"Switch {'off' if any_on else 'on'} ({len(usable)})")
            self.remove_btn.configure(state="normal" if own else "disabled", text=f"Remove ({len(own)})")
            self.update_btn.configure(state="normal" if ups else "disabled", text=f"Update ({len(ups)})")
            self.config_btn.configure(state="disabled")
            self.back_btn.configure(state="disabled")
            self.pick_extra(None)
            if time.time() > getattr(self, "_say_hold", 0):
                self.say(f"{len(sel)} mods picked.")
            return
        self.remove_btn.configure(text="Remove")
        self.update_btn.configure(text="Update")
        self.toggle_btn.configure(state="normal" if m and not m.get("foreign") and not m.get("missing") else "disabled",
                                  text=("Switch off" if m and m.get("enabled") else "Switch on") if m else "Switch off / on")
        self.remove_btn.configure(state="normal" if m and not m.get("foreign") else "disabled")
        self.config_btn.configure(state="normal" if m and m.get("_cfg") else "disabled")
        self.update_btn.configure(state="normal" if m and self.has_update(m) and not m.get("foreign") else "disabled")
        mgr = self.current_manager()
        self.back_btn.configure(state="normal" if m and mgr is not None and not m.get("foreign") and mx.has_backup(mgr, m["id"]) else "disabled")
        self.pick_extra(m)
        if m and m.get("_clash"):
            self.say(f"{m['name']} uses a file with the same name as {', '.join(m['_clash'][:3])}. Only one of them can work: "
                     "switch one off or remove it.", True)

    def pick_extra(self, m):
        """Games with their own buttons on the Installed page enable them here."""

    def selected_mod(self):
        """The one mod picked, or None when none or several are picked."""
        sel = self.selected_mods()
        return sel[0] if len(sel) == 1 else None

    def reselect(self, ids):
        """After the list was rebuilt: pick the same mods again."""
        want = {str(i) for i in ids}
        rows = [str(k) for k, m in enumerate(self.inst_ids) if str(m["id"]) in want and self.inst.exists(str(k))]
        if rows:
            self.inst.selection_set(rows)
            self.inst_pick()

    def toggle(self):
        sel = self.selected_mods()
        if len(sel) > 1:
            self.toggle_many(sel)
            return
        self.toggle_mod(self.selected_mod())

    def toggle_many(self, mods):
        """Switch every picked mod off (when one of them is on) or on (when all are off)."""
        mgr = self.current_manager()
        usable = [m for m in mods if not m.get("foreign") and not m.get("missing")]
        if not usable or mgr is None:
            return False
        want = not any(m.get("enabled") for m in usable)
        done, failed = 0, []
        for m in usable:
            if bool(m.get("enabled")) == want:
                continue
            try:
                mgr.set_enabled(m["id"], want)
                done += 1
            except me.ModError as e:
                me.mm_log(f"switch failed: {m['name']}: {e}")
                failed.append(f"{m['name']}: {e}")
        me.mm_log(f"{done} mods switched {'on' if want else 'off'}")
        ids = [m["id"] for m in mods]
        self.refresh_installed()
        self.reselect(ids)
        self._say_hold = time.time() + 1.0          # (the list's own "picked" message must not cover this one)
        self.say(f"{done} mod{'s' if done != 1 else ''} switched {'on' if want else 'off'}." + (" Could not switch: " + "; ".join(failed[:3]) if failed else ""),
                 bool(failed))
        return not failed

    def remove_many(self, mods, parent=None):
        mgr = self.current_manager()
        mods = [m for m in mods if not m.get("foreign")]
        if not mods or mgr is None:
            return False
        picked = {str(m["id"]).lower() for m in mods}
        needed = set()
        for m in mods:
            needed.update(n for n in mx.dependents(mgr, m["id"]) if n not in {x["name"] for x in mods})
        names = "\n".join("- " + m["name"] for m in mods[:10]) + (f"\n... and {len(mods) - 10} more" if len(mods) > 10 else "")
        ask = f"Remove these {len(mods)} mods from the game?\n\n{names}"
        if needed:
            ask += f"\n\n{', '.join(sorted(needed)[:4])}{' and more' if len(needed) > 4 else ''} need some of them and may stop working."
        if not messagebox.askyesno("Remove mods", ask, parent=parent or self):
            return False
        done, failed = 0, []
        for m in mods:
            try:
                mgr.remove(m["id"])
                self.updates.pop(str(m["id"]), None)
                done += 1
            except me.ModError as e:
                me.mm_log(f"remove failed: {m['name']}: {e}")
                failed.append(f"{m['name']}: {e}")
        me.mm_log(f"{done} mods removed")
        self.refresh_installed()
        self.say(f"{done} mod{'s' if done != 1 else ''} removed." + (" Could not remove: " + "; ".join(failed[:3]) if failed else ""), bool(failed))
        return not failed and bool(picked)

    def toggle_mod(self, m):
        mgr = self.current_manager()
        if not m or mgr is None:
            return False
        try:
            mgr.set_enabled(m["id"], not m.get("enabled"))
        except me.ModError as e:
            me.mm_log(f"switch failed: {m['name']}: {e}")
            self.say(str(e), True)
            return False
        me.mm_log(f"{m['name']} switched {'off' if m.get('enabled') else 'on'}")
        self.refresh_installed()
        self.say("Done.")
        return True

    def remove(self):
        sel = self.selected_mods()
        if len(sel) > 1:
            self.remove_many(sel)
            return
        self.remove_mod(self.selected_mod())

    def remove_mod(self, m, parent=None):
        mgr = self.current_manager()
        if not m or mgr is None:
            return False
        needed_by = mx.dependents(mgr, m["id"])
        ask = f"Remove {m['name']} from the game?"
        if needed_by:
            ask += (f"\n\n{', '.join(needed_by[:4])}{' and more' if len(needed_by) > 4 else ''} need" + ("s" if len(needed_by) == 1 else "")
                    + " it and may stop working.")
        if not messagebox.askyesno("Remove mod", ask, parent=parent or self):
            return False
        try:
            mgr.remove(m["id"])
        except me.ModError as e:
            me.mm_log(f"remove failed: {m['name']}: {e}")
            self.say(str(e), True)
            return False
        me.mm_log(f"{m['name']} removed")
        self.updates.pop(str(m["id"]), None)
        self.refresh_installed()
        self.say(f"{m['name']} was removed.")
        return True

    # ------------------------------------------------------------------ the info window
    def gear_row(self, event):
        """The row of the Installed list whose gear was clicked (the gear column of a mod that has settings files), or None."""
        if self.inst.identify_region(event.x, event.y) != "cell":
            return None
        shown = list(self.inst.cget("displaycolumns"))
        if "cfg" not in shown or self.inst.identify_column(event.x) != f"#{shown.index('cfg') + 1}":
            return None
        row = self.inst.identify_row(event.y)
        if row and int(row) < len(self.inst_ids) and self.inst_ids[int(row)].get("_cfg"):
            return row
        return None

    def inst_click(self, event):
        row = self.gear_row(event) if not (getattr(event, "state", 0) & 0x5) else None          # (Ctrl or Shift: picking, not the gear)
        if row:
            self.inst.selection_set(row)
            self.inst_pick()
            self.open_config(self.inst_ids[int(row)])
            return "break"
        return None

    def inst_motion(self, event):
        self.inst.configure(cursor="hand2" if self.gear_row(event) else "")

    def configure_selected(self):
        self.open_config(self.selected_mod())

    def open_config(self, m):
        """Open the settings window of a mod (the one already open for it is brought forward)."""
        if not m:
            return
        win = self.cfg_wins.get(str(m["id"]))
        if win is not None and win.winfo_exists():
            win.lift()
            win.focus_force()
            return
        mgr = self.current_manager()
        if mgr is not None and hasattr(mgr, "option_groups") and mgr.option_groups(m["id"]):
            win = OptionsWindow(self, m)
            if win.winfo_exists():
                self.cfg_wins[str(m["id"])] = win
            return
        if mgr is None or not hasattr(mgr, "config_files") or not mgr.config_files(m["id"]):
            self.say("This mod has no settings file.", True)
            return
        win = ConfigWindow(self, m)
        if win.winfo_exists():
            self.cfg_wins[str(m["id"])] = win

    def inst_double(self, event):
        row = self.inst.identify_row(event.y)
        if not row or self.gear_row(event):
            return
        self.inst.selection_set(row)
        self.inst_pick()
        self.open_info(self.inst_ids[int(row)])

    def open_info(self, m):
        if not m:
            return
        for win in list(self.info_wins.values()):
            if win.winfo_exists() and str(win.entry.get("id")) == str(m["id"]):
                win.lift()
                win.focus_force()
                return
        win = ModInfoWindow(self, m)
        self.info_wins[id(win)] = win

    def mod_folder(self):
        """The folder a mod's files are in (Open folder in the info window)."""
        mgr = self.current_manager()
        return getattr(mgr, "root", None)

    def live_entry(self, mod_id):
        """The current list entry of a mod (its on/off state changes), or None when it is gone."""
        return next((m for m in self.inst_ids if str(m["id"]) == str(mod_id)), None)

    # ------------------------------------------------------------------ updates
    UPDATE_TEXT = {"ok": "Up to date", "unknown": "Can't tell", "error": "Check failed"}

    def has_update(self, m):
        return self.updates.get(str(m["id"]), {}).get("state") == "update"

    def update_text(self, m):
        r = self.updates.get(str(m["id"]))
        if not r:
            return ""
        if r["state"] == "update":
            return f"Update: {r['latest']}" if r.get("latest") else "Update available"
        return self.UPDATE_TEXT.get(r["state"], "")

    def refuse_busy(self):
        """True (and a message, when it is the install queue that is running) when a task that changes mods cannot start now."""
        if self.busy:
            if self.q_active and not self._busy:
                self.say("Mods are still being installed. Try again when the queue is done.", True)
            return True
        return False

    AUTO_CHECK_SECONDS = 1800                                      # a game's mods are looked at on their own at most this often
    _auto_at = None

    def open_log(self):
        """Open modmanager.log (what was installed, updated, switched and what failed, with times)."""
        path = me.mm_log_path()
        if not path.exists():
            me.mm_log("log opened (nothing had happened yet)")
        if not open_folder(path):
            self.say(f"The log could not be opened. It is here: {path}", True)

    def auto_toggled(self):
        _set_cfg(auto_updates=bool(self.auto_var.get()))

    def auto_check(self):
        """The Installed page was opened: look for updates by itself (quietly) when that is on, there are mods that came from a site, and the
        last look at this game was a while ago."""
        try:
            if not (self.winfo_exists() and self.auto_var.get() and self.nb.select() == str(self.inst_page)):
                return
        except tk.TclError:
            return
        mgr = self.current_manager()
        if mgr is None or self.busy or not any(self.checkable(m) for m in self.inst_ids):
            return
        if self._auto_at is None:
            self._auto_at = {}
        key = id(mgr)
        if time.time() - self._auto_at.get(key, 0) < self.AUTO_CHECK_SECONDS:
            return
        self._auto_at[key] = time.time()
        self.check_updates(auto=True)

    @staticmethod
    def checkable(m):
        """True for a mod that came from a page that can be asked about a newer version (GameBanana, LoversLab, Thunderstore)."""
        if m.get("foreign"):
            return False
        src, full = m.get("source") or "", str(m.get("id", ""))
        return src in ("gamebanana", "loverslab", "modrinth") or (not src and "-" in full and not full.startswith(("import-", "found-")))

    def check_updates(self, auto=False):
        """Look at the page every installed mod came from and see if its version is newer than the installed one."""
        if self.refuse_busy():
            return
        entries = [dict(m) for m in self.inst_ids]
        if not entries:
            if not auto:
                self.say("Nothing is installed yet.", True)
            return
        sess = ll_session()
        self.set_busy(True)
        self.check_btn.configure(state="disabled")
        self.say(f"Checking {len(entries)} mod{'s' if len(entries) != 1 else ''} for updates...")

        def work():
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(4) as ex:
                res = list(ex.map(lambda m: self.check_one(m, sess._text), entries))
            return {str(m["id"]): r for m, r in zip(entries, res)}

        self.tool.background(work, lambda r, e: self.updates_done(r, e, auto))

    def updates_done(self, result, error, auto=False):
        self.set_busy(False)
        self.check_btn.configure(state="normal")
        if error is not None or not isinstance(result, dict):
            me.mm_log(f"update check failed: {error}")
            self.say("" if auto else "The update check did not work.", not auto)
            return
        self.updates = result
        self.refresh_installed()
        n = sum(1 for r in result.values() if r["state"] == "update")
        bad = sum(1 for r in result.values() if r["state"] == "error")
        me.mm_log(f"update check{' (automatic)' if auto else ''}: {len(result)} mods, {n} with an update, {bad} not checked")
        if auto:
            self.say(f"{n} update{'s' if n != 1 else ''} available. Select a mod and press Update, or press Update all." if n else "")
            return
        self.say((f"{n} update{'s' if n != 1 else ''} available. Select a mod and press Update, or press Update all." if n
                  else "Everything that can be checked is up to date.")
                 + (f" {bad} could not be checked (no connection, or the page would not open)." if bad else ""))

    def update_selected(self):
        mods = self.selected_mods()
        if mods:
            self.begin_update(mods)

    def update_all(self):
        mods = [m for m in self.inst_ids if self.has_update(m) and not m.get("foreign")]
        if not mods:
            self.say("Nothing to update. Press Check for updates first.")
            return
        self.begin_update(mods)

    def expand_updates(self, mods):
        """The mods to update: the picked ones, and (where mods list what they need) the needed ones that have an update, first."""
        return list(mods)

    def begin_update(self, mods):
        if self.refuse_busy():
            return
        mods = self.expand_updates(mods)
        mods = [dict(m, _latest=self.updates[str(m["id"])].get("latest", "")) for m in mods
                if self.has_update(m) and not m.get("foreign")]
        if not mods:
            self.say("There is no update waiting for that mod. Press Check for updates first.")
            return
        mgr = self.ready_import()
        if mgr is None:
            return
        self.set_busy(True)
        self._stop = False
        self.bar.configure(value=0)

        def progress(done, total):
            if total:
                self.post_ui("bar", min(100, done * 100 // total))

        def work():
            ok, failed = [], []
            for i, m in enumerate(mods, 1):
                self.post_ui("say", f"Updating {m['name']} ({i}/{len(mods)})...")
                try:
                    self.do_update(mgr, m, progress)
                    ok.append(str(m["id"]))
                except (me.ModError, OSError) as e:
                    failed.append(f"{m['name']}: {e}")
            return ok, failed

        self.tool.background(work, self.update_done)

    def update_done(self, result, error):
        self.set_busy(False)
        self.bar.configure(value=0)
        if error is not None or not isinstance(result, tuple):
            self.say("The update did not work.", True)
            return
        ok, failed = result
        me.mm_log(f"update: {len(ok)} updated" + (f", {len(failed)} failed: " + "; ".join(failed) if failed else ""))
        for mod_id in ok:
            self.updates[mod_id] = {"state": "ok", "latest": self.updates.get(mod_id, {}).get("latest", ""), "url": ""}
        self.refresh_installed()
        text = f"Updated {len(ok)} mod{'s' if len(ok) != 1 else ''}." if ok else ""
        if failed:
            text += (" " if text else "") + "Could not update: " + "; ".join(failed)
        self.say(text or "Nothing was updated.", bool(failed))
        for win in list(self.info_wins.values()):
            if win.winfo_exists():
                win.refresh()

    @staticmethod
    def update_choice(m, names):
        """The file (or files) an installed mod came from, as numbers in the mod's current list of files."""
        chosen = [names.index(n) for n in (m.get("files_chosen") or []) if n in names]
        if len(chosen) > 1:
            return chosen
        return names.index(m["file"]) if m.get("file") in names else 0

    def do_update(self, mgr, m, progress):                         # worker thread
        """Install the newest version of an installed mod over the old one, from the page it came from."""
        src = m.get("source")
        if src == "gamebanana" and str(m.get("gb_id") or "").isdigit():
            detail = me.gb_details(m["gb_id"])
            names = [f["name"] for f in detail["files"]]
            detail["id"] = m["id"]
            self.do_install(mgr, detail, self.update_choice(m, names), progress)
        elif src == "loverslab":
            files = ll_session().files(m["url"])
            if not files:
                raise me.ModError("LoversLab shows no file to download for it.")
            names = [f["name"] for f in files]
            detail = {"id": m["id"], "name": m["name"], "version": m.get("_latest", ""), "url": m.get("url", ""), "author": m.get("author", ""),
                      "text": m.get("text", ""), "_fresh": True,
                      "files": [{"name": f["name"], "url": f["url"], "size": f.get("size", 0)} for f in files]}
            self.do_install_ll(mgr, detail, self.update_choice(m, names), progress)
        else:
            raise me.ModError("It did not come from a mod site, so there is nothing to update it from.")
        new = mgr.store.get(m["id"])                               # keep what the old entry knew that the new one does not
        if new is not None:
            for k in ("thumb", "category", "author", "text", "images"):
                if k not in new and m.get(k):
                    new[k] = m[k]
            mgr.store.save()
        if not m.get("enabled", True):
            try:
                mgr.set_enabled(m["id"], False)
            except me.ModError:
                pass

    # ------------------------------------------------------------------ importing mods the user has
    IMPORT_TYPES = [("Mods and archives", "*.zip *.rar *.7z *.tar *.gz *.vpk *.pak *.ucas *.utoc *.sig *.dll *.lua *.json *.toml"),
                    ("All files", "*.*")]

    def ready_import(self):
        """The manager to import into, or None (with a message). Defaults to the one an install uses."""
        return self.ready()

    def import_mod_files(self):
        if self.refuse_busy():
            return
        paths = filedialog.askopenfilenames(parent=self, title="Pick the mod files or archives (several files make one mod)",
                                            filetypes=self.IMPORT_TYPES)
        if paths:
            self.begin_import_mods([str(p) for p in paths])

    def import_mod_folder(self):
        if self.refuse_busy():
            return
        folder = filedialog.askdirectory(parent=self, title="Pick the folder of the mod")
        if folder:
            self.begin_import_mods([folder])

    def begin_import_mods(self, paths):
        mgr = self.ready_import()
        if mgr is None:
            return
        from tkinter import simpledialog
        name = simpledialog.askstring("Import mods", "Name of this mod:", initialvalue=me.import_name(paths), parent=self)
        if not name or not name.strip():
            return
        name = name.strip()
        self.set_busy(True)
        self.bar.configure(value=0)
        self.say("Importing...")
        self.tool.background(lambda: me.import_mod(mgr, paths, name), self.installed_done)

    # ------------------------------------------------------------------ modpacks
    PACK_KIND = ""

    def pack_game(self):
        return ("", "")

    def select_pack_game(self, pack):
        return True

    def parse_code(self, text):                                    # worker thread
        return me.code_to_pack(text)

    def remember_game(self):
        pass

    def current_pack(self):
        mgr = self.current_manager()
        if mgr is None:
            self.say("Pick a game (and profile) first.", True)
            return None
        mods = [m for m in mgr.installed() if not m.get("missing")]
        if not mods:
            self.say("There are no mods installed to put in a pack.", True)
            return None
        gid, gname = self.pack_game()
        return me.make_pack(self.PACK_KIND, gname or self.GAME_NAME or "Modpack", mods, gid, gname or self.GAME_NAME, mgr=mgr)

    def export_file(self):
        pack = self.current_pack()
        if pack is None:
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save modpack", defaultextension=".toolboxpack",
                                            initialfile=me.safe_name(pack["name"]) + ".toolboxpack",
                                            filetypes=[("Toolbox modpack", "*.toolboxpack"), ("All files", "*.*")])
        if not path:
            return
        try:
            me.pack_to_file(pack, path)
        except me.ModError as e:
            self.say(str(e), True)
            return
        self.say(f"Modpack with {len(pack['mods'])} mods saved. Send the file to someone to import it.")

    def export_code(self):
        pack = self.current_pack()
        if pack is None:
            return
        code = me.pack_to_code(pack)
        self.clipboard_clear()
        self.clipboard_append(code)
        self.say(f"Code for {len(pack['mods'])} mods copied. Paste it to someone: they use Import from code.")

    def import_file(self):
        path = filedialog.askopenfilename(parent=self, title="Open modpack",
                                          filetypes=[("Toolbox modpack", "*.toolboxpack *.json *.txt"), ("All files", "*.*")])
        if path:
            self.begin_import(lambda: me.pack_from_file(path))

    def import_code(self):
        self.remember_game()
        win = tk.Toplevel(self)
        win.title("Import from code")
        win.transient(self.winfo_toplevel())
        win.geometry("520x260")
        hint = "Paste the modpack code here."
        if self.PACK_KIND == "thunderstore":
            hint += " An r2modman profile code works too."
        tk.Label(win, text=hint, anchor="w").pack(fill="x", padx=10, pady=(10, 4))
        box = tk.Text(win, height=8, wrap="char")
        box.pack(fill="both", expand=True, padx=10)
        row = tk.Frame(win)
        row.pack(fill="x", padx=10, pady=10)

        def go():
            text = box.get("1.0", "end").strip()
            win.destroy()
            if text:
                self.begin_import(lambda: self.parse_code(text))
        tk.Button(row, text="Import", command=go).pack(side="right")
        tk.Button(row, text="Cancel", command=win.destroy).pack(side="right", padx=6)
        theme.apply_theme_tree(win, theme.LAST_PAL)
        box.focus_set()

    def begin_import(self, load):
        if self.refuse_busy():
            return
        self.set_busy(True)
        self.say("Reading the modpack...")
        self.tool.background(load, self.pack_loaded)

    def pack_loaded(self, pack, error):
        self.set_busy(False)
        if error is not None:
            self.say(str(error) if isinstance(error, me.ModError) else "That modpack could not be read.", True)
            return
        if pack["kind"] != self.PACK_KIND:
            self.say(f"This modpack is for another tab ({pack['kind']}).", True)
            return
        if not self.select_pack_game(pack):
            self.say(f"This modpack is for {pack.get('game_name') or 'a game'} that is not in the list here.", True)
            return
        mgr = self.ready()
        if mgr is None:
            return
        names = "\n".join("- " + (m.get("name") if m["source"] == "gamebanana" else f"{m['namespace']}-{m['name']}") for m in pack["mods"][:15])
        more = f"\n... and {len(pack['mods']) - 15} more" if len(pack["mods"]) > 15 else ""
        if not messagebox.askyesno("Import modpack", f"{pack['name']}: {len(pack['mods'])} mods\n\n{names}{more}\n\nDownload and install them now?", parent=self):
            return
        self.manager = mgr
        self.set_busy(True)
        self.bar.configure(value=0)

        def progress(done, total):
            if total:
                self.post_ui("bar", min(100, done * 100 // total))
        self.tool.background(lambda: me.install_pack(pack, mgr, CACHE, lambda t: self.post_ui("say", t), progress), self.pack_done)

    def pack_done(self, report, error):
        self.set_busy(False)
        self.bar.configure(value=0)
        if error is not None:
            self.say(str(error) if isinstance(error, me.ModError) else "The import did not work.", True)
            return
        self.refresh_installed()
        bad = [r for r in report if not r["ok"]]
        if bad:
            messagebox.showwarning("Modpack imported", f"{len(report) - len(bad)} of {len(report)} mods were installed.\n\nNot installed:\n"
                                   + "\n".join(f"- {r['name']}: {r['message']}" for r in bad[:12]), parent=self)
            self.say(f"{len(report) - len(bad)} of {len(report)} mods installed; {len(bad)} failed.", True)
        else:
            self.say(f"All {len(report)} mods of the modpack were installed.")

    def shown(self):
        """The tab was opened: load the first page the first time."""
        self.refresh_installed()

    def apply_theme_extras(self, pal):
        self.text.configure(bg=pal["surface"], fg=pal["fg"], insertbackground=pal["fg"], selectbackground=pal["select"])
        self.canvas.configure(bg=pal.get("bg", pal["surface"]))
        self.paint_selection()
        self.note.configure(fg=pal["muted"])
        self.sub_label_color = pal["muted"]


class GameBananaTab(ModTab):
    """Deadlock and CrossWorlds: GameBanana mods placed by a Deadlock / CrossWorlds manager."""
    GAME_NAME = ""
    GB_ID = 0
    PACK_KIND = property(lambda self: self.KEY)
    STEAM_ID = 0
    MANAGER = None

    def build_header(self, parent):
        row = tk.Frame(parent)
        row.pack(fill="x")
        tk.Label(row, text=f"{self.GAME_NAME} folder:").pack(side="left")
        self.path_var = tk.StringVar(value=_cfg().get(self.KEY, ""))
        self.path_entry = tk.Entry(row, textvariable=self.path_var, state="readonly")
        self.path_entry.pack(side="left", fill="x", expand=True, padx=6)
        tk.Button(row, text="Find automatically", command=self.auto_find).pack(side="left")
        tk.Button(row, text="Browse...", command=self.pick_folder).pack(side="left", padx=4)
        tk.Button(row, text="Open folder", command=self.open_game).pack(side="left")
        self.launch_btn = tk.Button(row, text="Start game", command=self.launch)
        self.launch_btn.pack(side="left", padx=(4, 0))
        self.build_run_buttons(row, self.launch_btn)
        self.extra_row = tk.Frame(parent)
        self.extra_row.pack(fill="x")
        self.build_extra(self.extra_row)
        if not self.path_var.get():
            self.after(100, lambda: self.auto_find(quiet=True))

    def build_extra(self, row):
        pass

    def game_path(self):
        return self.path_var.get().strip()

    def set_path(self, path):
        self.path_var.set(str(path))
        _set_cfg(**{self.KEY: str(path)})
        self.manager = None
        self.refresh_installed()
        self.after_path()

    def after_path(self):
        pass

    def auto_find(self, quiet=False):
        found = me.find_steam_game(self.STEAM_ID)
        if found:
            self.set_path(found)
            self.say(f"Found {self.GAME_NAME} in {found}")
        elif not quiet:
            self.say(f"{self.GAME_NAME} was not found in your Steam libraries. Press Browse and pick its folder.", True)

    def pick_folder(self):
        d = filedialog.askdirectory(parent=self, title=f"Pick the {self.GAME_NAME} folder", initialdir=self.game_path() or None)
        if d:
            self.set_path(d)

    def open_game(self):
        if self.game_path() and not open_folder(self.game_path()):
            self.say("The folder could not be opened.", True)

    def launch(self):
        self.begin_launch(self.GAME_NAME, self.STEAM_ID, [], self.game_path())

    def can_start_game(self):
        return True

    def start_game(self):
        self.launch()

    def current_manager(self):
        p = self.game_path()
        if not p or not os.path.isdir(p):
            return None
        if self.manager is None or str(self.manager.root) != p:
            self.manager = self.q_mgrs.get(p) or self.MANAGER(p, CACHE / f"{self.KEY}.json")
        return self.manager

    def ready(self):
        mgr = self.current_manager()
        if mgr is None:
            self.say(f"First tell the manager where {self.GAME_NAME} is (Find automatically or Browse).", True)
            return None
        if not mgr.valid():
            self.say(f"That is not the {self.GAME_NAME} folder. Pick the folder Steam installed it in.", True)
            return None
        return mgr

    def detect_existing(self):
        mgr = self.current_manager()
        if mgr is None or not mgr.valid():
            return
        try:
            n = mgr.adopt_existing()
        except (OSError, me.ModError):
            return
        if n:
            self.say(f"Found {n} mod{'s' if n != 1 else ''} already installed in the game and added "
                     f"{'them' if n != 1 else 'it'} to the list.")

    def mod_folder(self):
        mgr = self.current_manager()
        if mgr is None:
            return None
        return getattr(mgr, "addons", None) or getattr(mgr, "mods_dir", None) or mgr.root

    def game_term(self):
        return self.GAME_NAME

    def fetch_page(self, page, query, sort):
        return me.gb_browse(self.GB_ID, page, query, sort)

    def fetch_detail(self, item):
        return me.gb_details(item["id"])

    def do_install(self, mgr, detail, choice, progress):
        files = detail.get("files") or []
        if not files:
            raise me.ModError("This mod has no file to download.")
        picked = me.pick_files(files, choice)
        progs = me.parallel_progress(progress, len(picked))

        def get(n):
            dest = CACHE / "cache" / self.KEY / f"{detail['id']}_{me.safe_name(picked[n]['name'])}"
            me.download(picked[n]["url"], dest, progs[n])
            if progs[n]:
                progs[n](1, 1)
            return dest
        paths = me.run_parallel([lambda n=n: get(n) for n in range(len(picked))])
        src = paths[0] if len(paths) == 1 else self.merge_downloads(CACHE / "cache" / self.KEY / f"{detail['id']}_files", paths)
        more = {"files_chosen": [f["name"] for f in picked]} if len(picked) > 1 else {}
        entry = mgr.install(detail["id"], detail["name"], src, detail.get("version", ""), detail.get("url", ""),
                            extra={"source": "gamebanana", "gb_id": str(detail.get("gb_id", detail["id"])), "file": picked[0]["name"], **more, **me.info_extra(detail)},
                            consume=len(picked) > 1)
        extra = " The game was set up to read mods (gameinfo.gi)." if entry.get("patched_now") else ""
        return f"{detail['name']} was installed.{extra}"


    def place_ll(self, mgr, detail, f, path):
        entry = mgr.install(detail["id"], detail["name"], path, detail.get("version", ""), detail.get("url", ""),
                            extra={"source": "loverslab", "file": f["name"], **({"files_chosen": f["names"]} if f.get("names") else {}),
                                   **me.info_extra(detail)}, consume=bool(f.get("names")))
        extra = " The game was set up to read mods (gameinfo.gi)." if entry.get("patched_now") else ""
        return f"{detail['name']} was installed.{extra}"


class DeadlockTab(GameBananaTab):
    KEY = "deadlock"
    GAME_NAME = "Deadlock"
    GB_ID, STEAM_ID = me.DEADLOCK_GB, me.DEADLOCK_STEAM
    MANAGER = me.Deadlock
    NOTE = me.MOD_NOTE["deadlock"]

    def can_reorder(self):
        return True

    def build_extra(self, row):
        self.patch_label = tk.Label(row, text="", anchor="w")
        self.patch_label.pack(side="left", pady=(6, 0))
        self.repair_btn = tk.Button(row, text="Repair", command=self.repair)
        self.repair_btn.pack(side="left", padx=8, pady=(6, 0))

    def after_path(self):
        self.update_patch()

    def update_patch(self):
        mgr = self.current_manager()
        if mgr is None or not mgr.valid():
            self.patch_label.configure(text="")
            self.repair_btn.configure(state="disabled")
            return
        self.patch_label.configure(text="The game reads mods." if mgr.patched() else
                                   "The game does not read mods yet (a game update can undo it). Repair fixes it.")
        self.repair_btn.configure(state="disabled" if mgr.patched() else "normal")

    def repair(self):
        mgr = self.ready()
        if mgr is None:
            return
        try:
            mgr.patch_gameinfo()
        except me.ModError as e:
            self.say(str(e), True)
            return
        self.update_patch()
        self.say("Done. The game reads the addons folder.")

    def refresh_installed(self):
        super().refresh_installed()
        if hasattr(self, "patch_label"):
            self.update_patch()


class CrossWorldsTab(GameBananaTab):
    KEY = "crossworlds"
    GAME_NAME = "Sonic Racing: CrossWorlds"
    GB_ID, STEAM_ID = me.CROSSWORLDS_GB, me.CROSSWORLDS_STEAM
    MANAGER = me.CrossWorlds
    NOTE = me.MOD_NOTE["crossworlds"]


class DirectGameTab(GameBananaTab):
    """Stardew Valley and Palworld: mods are put straight into the game's own folders. The big sites for these games do not offer
    a list that another program may browse, so the Browse page explains where mods come from instead; mods arrive as files, folders,
    a Nexus Mods "Mod Manager Download" link (it needs your Nexus key, Settings > Your data) or a modpack link."""
    SITE = ""
    SITES = ()
    HOW = ""

    @property
    def MANAGER(self):                                             # noqa: N802 - the class of the manager (GameBananaTab calls it like a class)
        return mv.DIRECT_GAMES[self.KEY][0]

    @property
    def STEAM_ID(self):                                            # noqa: N802
        return mv.DIRECT_GAMES[self.KEY][1]

    def build_browse(self, page):
        super().build_browse(page)
        bar = self.query_entry.master
        self.query_entry.configure(state="disabled")
        self.search_btn.configure(state="disabled")
        self.sort_box.configure(state="disabled")
        self.source_box.configure(state="disabled")
        self.cat_box.configure(state="disabled")
        for label, url in self.SITES:
            tk.Button(bar, text=f"Open {label}", command=lambda u=url: webbrowser.open(u)).pack(side="left", padx=(6, 0))
        self.reload_browse()

    def reload_browse(self):
        self.stale = False
        self.page_label.configure(text="")
        self.prev_btn.configure(state="disabled")
        self.next_btn.configure(state="disabled")
        self.title_var.set("Where to get mods")
        self.sub_var.set("")
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", self.HOW)
        self.text.configure(state="disabled")

    def go(self, page):
        self.reload_browse()

    def check_one(self, m, ll_text=None):                          # worker thread
        return mv.check_entry(m)

    def do_update(self, mgr, m, progress):                         # worker thread
        raise me.ModError("Download the new version from its page (Open page in the mod's window), then use Import: it replaces this one.")

    def current_pack(self):
        self.say("Modpacks are not available for this game: its mods come from sites that do not allow downloading by a link. "
                 "Copy the mods' files to your friend instead.", True)
        return None

    def import_code(self):
        self.say("Modpacks are not available for this game.", True)

    def import_file(self):
        self.say("Modpacks are not available for this game.", True)

    def install_nexus(self, link):
        """A nxm:// link was opened for this game: download that file with the person's Nexus key and put the mod in."""
        if self.refuse_busy():
            return False
        mgr = self.ready()
        if mgr is None:
            return False
        key = str(load_config().get("nexus_key", "") or "").strip()
        if not key:
            self.say("To install from Nexus Mods the Toolbox needs your Nexus personal API key (Settings > Your data > Nexus Mods).", True)
            return False
        if not messagebox.askyesno("Nexus Mods", f"Install file {link['file_id']} of Nexus mod {link['mod_id']} ({self.GAME_NAME}) now?", parent=self):
            return False
        self.manager = mgr
        self.set_busy(True)
        self.bar.configure(value=0)
        self.say("Asking Nexus Mods for the download...")

        def work():                                                # worker thread
            info = mv.nexus_download_info(link, key)
            dest = CACHE / "cache" / self.KEY / me.safe_name(f"nexus_{link['mod_id']}_{link['file_id']}_{os.path.basename(info['url'].split('?')[0]) or 'mod.zip'}")
            me.download(info["url"], dest, lambda d, t: self.post_ui("bar", min(100, d * 100 // t)) if t else None)
            name = info.get("name") or f"Nexus mod {link['mod_id']}"
            mgr.install(f"nexus-{link['mod_id']}", name, dest, "", f"https://www.nexusmods.com/{link['game']}/mods/{link['mod_id']}",
                        extra={"source": "nexus", "nexus_id": link["mod_id"]})
            return f"{name} was installed."
        self.tool.background(work, self.installed_done)
        return True


class StardewTab(DirectGameTab):
    KEY = "stardew"
    GAME_NAME = "Stardew Valley"
    NOTE = ("Stardew Valley mods need SMAPI (smapi.io). The Toolbox puts each mod in the game's Mods folder and starts the game through SMAPI. "
            "Switching a mod off renames its folder.")
    SITES = (("Nexus Mods", "https://www.nexusmods.com/stardewvalley"), ("SMAPI", "https://smapi.io"), ("compatibility list", "https://smapi.io/mods"))
    HOW = ("Mods for Stardew Valley are downloaded from a website, then put in here.\n\n"
           "1. Install SMAPI first (the Open SMAPI button). Mods do not work without it.\n"
           "2. Download a mod from Nexus Mods (or another site) as a .zip file.\n"
           "3. Press Files or archives... on the Installed page and pick the file. It is unpacked into the Mods folder.\n\n"
           "On Nexus Mods the green Mod Manager Download button can send the mod here directly: turn on Settings > Tools > "
           "Mod links, and enter your Nexus personal API key under Settings > Your data.\n\n"
           "Mods that name a GitHub page get update checks. Others show 'Can't tell'.")

    def launch(self):
        mgr = self.current_manager()
        exe = mgr.smapi_exe() if mgr is not None and hasattr(mgr, "smapi_exe") else None
        if exe is None:
            self.begin_launch(self.GAME_NAME, self.STEAM_ID, [], self.game_path())
            if self.run_state == "idle":
                return
            self.say("SMAPI was not found in the game folder, so the game is started without mods. Install SMAPI from smapi.io.", True)
            return

        def direct():
            subprocess.Popen([str(exe)], cwd=str(exe.parent))
            return "with SMAPI"
        self.begin_launch(self.GAME_NAME, self.STEAM_ID, [], self.game_path(), direct=direct)


class PalworldTab(DirectGameTab):
    KEY = "palworld"
    GAME_NAME = "Palworld"
    NOTE = ("Palworld mods are .pak files (put in Pal/Content/Paks/~mods) or script mods for UE4SS. The Toolbox places them and "
            "switches them off by renaming.")
    SITES = (("Nexus Mods", "https://www.nexusmods.com/palworld"), ("UE4SS", "https://github.com/UE4SS-RE/RE-UE4SS"))
    HOW = ("Mods for Palworld are downloaded from a website, then put in here.\n\n"
           "1. Download a mod from Nexus Mods (or another site) as a .zip file.\n"
           "2. Press Files or archives... on the Installed page and pick the file. .pak mods go to the ~mods folder; mods with "
           "scripts go to the UE4SS Mods folder.\n"
           "3. Script mods need UE4SS installed in the game first (the Open UE4SS button).\n\n"
           "On Nexus Mods the green Mod Manager Download button can send the mod here directly: turn on Settings > Tools > "
           "Mod links, and enter your Nexus personal API key under Settings > Your data.\n\n"
           "Palworld mods get no update checks here: look at the mod's page.")


class R2ModmanTab(ModTab):
    """Thunderstore games through r2modman's own profiles. The games come from Thunderstore's own list; the ones installed in
    Steam on this PC are found and put first."""
    SITE = "Thunderstore"
    KEY = "r2modman"
    SORTS = me.TS_SORTS
    NOTE = ("Pick the game and a profile. Mods (and the mods they need) are installed into that profile the way r2modman does "
            "it. r2modman is not needed: without it the Toolbox keeps the profiles itself, and with it your r2modman profiles "
            "are used, so both show the same mods. Games found in your Steam libraries are marked with a dot and listed first. "
            "LoversLab downloads and mods you import yourself are unpacked into the profile too. Balatro and other Lovely games work "
            "too: their mods go in the profile's mods folder, Lovely is downloaded when it is missing, and mods that are already "
            "installed (also those in %AppData%/Balatro/Mods) are found and listed.")

    def build_header(self, parent):
        cfg = _cfg()
        row = tk.Frame(parent)
        row.pack(fill="x")
        tk.Label(row, text="Game:").pack(side="left")
        self.game_box = ttk.Combobox(row, state="readonly", width=30)
        self.game_box.pack(side="left", padx=6)
        self.game_box.bind("<<ComboboxSelected>>", lambda e: self.game_changed())
        self.only_var = tk.BooleanVar(value=bool(cfg.get("r2_only_pc", True)))
        self.only_check = tk.Checkbutton(row, text="Only games on this PC", variable=self.only_var, command=self.filter_changed)
        self.only_check.pack(side="left", padx=(0, 8))
        tk.Label(row, text="Profile:").pack(side="left")
        self.profile_box = ttk.Combobox(row, state="readonly", width=20)
        self.profile_box.pack(side="left", padx=6)
        self.profile_box.bind("<<ComboboxSelected>>", lambda e: self.profile_changed())
        tk.Button(row, text="New profile...", command=self.new_profile).pack(side="left")
        row2 = tk.Frame(parent)
        row2.pack(fill="x", pady=(6, 0))
        self.where_label = tk.Label(row2, text="", anchor="w")
        self.where_label.pack(side="left")
        tk.Button(row2, text="Open game folder", command=self.open_game).pack(side="left", padx=8)
        tk.Button(row2, text="Pick profile folder...", command=self.pick_profile).pack(side="left")
        tk.Button(row2, text="Open profile folder", command=self.open_profile).pack(side="left", padx=4)
        self.start_btn = tk.Button(row2, text="Start game with this profile", command=self.launch_modded)
        self.start_btn.pack(side="left", padx=(4, 0))
        self.build_run_buttons(row2, self.start_btn)
        self.games = []                                            # [game dict of modmgr_engine.parse_ecosystem + on_pc]
        self.shown_games = []
        self.game_box.configure(values=["Loading games..."])
        self.game_box.current(0)
        self.manual = cfg.get("r2_manual", "")
        self.games_loaded = False
        self.after_games = []

    def run_when_ready(self, fn):
        """Run fn now, or as soon as the list of games is here."""
        if self.games:
            fn()
            return
        self.after_games.append(fn)
        self.shown()

    # ---- opening a mod from a link
    def install_from_link(self, link):
        """A Thunderstore 'install' button (or a thunderstore.io address) was opened: the mod goes into the right game and profile."""
        if self.refuse_busy():
            return "Wait for the current task to finish, then open the link again."
        self.run_when_ready(lambda: self.link_find_game(link))
        return "Looking up the mod..."

    def link_find_game(self, link):
        if self._busy:
            self.say("Wait for the current task to finish, then open the link again.", True)
            return
        self.say(f"Looking up {link['name']}...")
        ns, name = link["namespace"], link["name"]
        self.tool.background(lambda: mv.ts_communities_of(ns, name), lambda r, e: self.link_game_found(link, r, e))

    def link_game_found(self, link, communities, error):
        if error is not None or not communities:
            self.say(f"{link['name']} was not found on Thunderstore." if error is None else
                     (str(error) if isinstance(error, me.ModError) else "Thunderstore could not be asked."), True)
            return
        by_id = {g["id"]: g for g in self.games}
        options = [by_id[c] for c in communities if c in by_id]
        if not options:
            self.say(f"{link['name']} is for a game that is not in the list here.", True)
            return
        cur = self.community()
        game = next((g for g in options if cur and g["id"] == cur["id"]), None) or next((g for g in options if g["on_pc"]), options[0])
        if not cur or cur["id"] != game["id"]:
            if not game["on_pc"] and self.only_var.get():
                self.only_var.set(False)
            self.fill_games(game["id"])
            self.game_changed(keep_page=True)
        self.ensure_profile()
        mgr = self.current_manager()
        if mgr is None:
            self.say("There is no profile to put the mod in yet. Press New profile, then open the link again.", True)
            return
        ver = f" {link['version']}" if link.get("version") else ""
        if not messagebox.askyesno("Install mod", f"Install {link['namespace']}-{link['name']}{ver} for {game['name']}\n"
                                   f"in the profile \"{self.profile_box.get()}\" (with what it needs)?", parent=self):
            self.say("Not installed.")
            return
        self.manager = mgr
        self.q_mgrs[str(mgr.root)] = mgr
        ns, name, version = link["namespace"], link["name"], link.get("version") or None

        def work():                                                # worker thread
            done = []
            for pkg in me.ts_resolve(ns, name, have=mgr.installed_names(), version=version):
                dest = CACHE / "cache" / "r2modman" / f"{pkg['full_name']}-{pkg['version']}.zip"
                me.download(pkg["download_url"], dest, self.job_progress)
                mgr.install_package(pkg, dest)
                done.append(pkg["name"])
            return f"{name} was installed." if done else f"{name} is already installed."
        self.q_jobs.append({"detail": {"id": f"{ns}-{name}", "name": name, "namespace": ns}, "name": name, "work": work, "bytes": 0})
        self._q_total += 1
        self.show_queue()
        if not self.q_active:
            self.q_next()

    # ---- the list of games
    def shown(self):
        if not self.games_loaded and not self._busy:
            self.games_loaded = True
            self.say("Looking for your games...")
            self.tool.background(self.load_games, self.got_games)
        self.refresh_installed()               # the first page of mods is asked for once the list of games is here

    @staticmethod
    def load_games():                                              # worker thread
        try:
            games = me.load_ecosystem(CACHE / "ecosystem.json")
        except me.ModError:
            games = [{"id": cid, "name": n, "steam_ids": [], "folder": "", "steam_folder": "", "loader": ""}
                     for cid, n in me.ts_communities()]
        return me.mark_installed(games, me.steam_apps())

    def got_games(self, result, error):
        if error is not None:
            self.games_loaded = False
            self.say(str(error) if isinstance(error, me.ModError) else "The list of games could not be loaded.", True)
            return
        self.games = result
        if not any(g["on_pc"] for g in result):
            self.only_var.set(False)
        self.fill_games(_cfg().get("r2_game", ""))
        self.say("")
        self.game_changed(first=True)
        waiting, self.after_games = self.after_games, []
        for fn in waiting:                                         # things that were asked before the list of games was here (a link)
            fn()

    def fill_games(self, keep=""):
        shown = [g for g in self.games if g["on_pc"] or not self.only_var.get()]
        shown.sort(key=lambda g: (not g["on_pc"], g["name"].lower()))
        self.shown_games = shown
        self.game_box.configure(values=[("● " if g["on_pc"] else "") + g["name"] for g in shown])
        idx = next((i for i, g in enumerate(shown) if g["id"] == keep), 0)
        if shown:
            self.game_box.current(idx)
        else:
            self.game_box.set("")

    def filter_changed(self):
        _set_cfg(r2_only_pc=bool(self.only_var.get()))
        cur = self.community()
        self.fill_games(cur["id"] if cur else "")
        self.game_changed()

    def game_term(self):
        g = self.community()
        return g["name"] if g else ""

    def community(self):
        i = self.game_box.current()
        return self.shown_games[i] if 0 <= i < len(self.shown_games) else None

    def data_root(self):
        """Where the profiles live: r2modman's own folder when it is installed, otherwise the Toolbox's (r2modman is not needed)."""
        return me.r2_data_dir() or (CACHE / "profiles")

    def folder_name(self, g):
        return g.get("folder") or me.safe_name(g["name"]).replace(" ", "")

    def game_folder(self):
        g = self.community()
        if not g:
            return None
        data = self.data_root()
        if g.get("folder") and (data / g["folder"] / "profiles").is_dir():
            return data / g["folder"]
        return me.match_game_folder(g["id"], g["name"], me.r2_game_folders(data))

    def make_profile(self, name):
        """Create a profile folder for the chosen game; returns an error text, or "" when it worked."""
        g = self.community()
        if g is None:
            return "Pick a game first."
        target = self.data_root() / self.folder_name(g) / "profiles" / name
        try:
            target.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            return "A profile with that name already exists."
        except OSError:
            return "The profile folder could not be created."
        return ""

    def ensure_profile(self):
        """Every game gets a Default profile the first time it is needed, like r2modman does."""
        g = self.community()
        if g is None or self.profile_box.get():
            return
        if self.game_folder() is None or not me.r2_profiles(self.game_folder()):
            self.make_profile("Default")
        self.game_changed(keep_page=True)

    def game_changed(self, first=False, keep_page=False):
        g = self.community()
        if g:
            _set_cfg(r2_game=g["id"])
        if g and g.get("on_pc") and me.r2_data_dir() is None and self.game_folder() is None and not self.manual:
            self.make_profile("Default")                           # no r2modman: the Toolbox starts the game's first profile
        folder = self.game_folder()
        profiles = me.r2_profiles(folder) if folder else []
        self.profile_box.configure(values=profiles)
        saved = _cfg().get("r2_profile", {}).get(g["id"] if g else "", "")
        if profiles:
            self.profile_box.set(saved if saved in profiles else profiles[0])
        else:
            self.profile_box.set("")
        self.manager = None
        self.refresh_installed()
        if g is None:
            self.where_label.configure(text="")
        elif g["on_pc"]:
            self.where_label.configure(text=f"Found in Steam: {g['steam_path']}")
        elif g["steam_ids"]:
            self.where_label.configure(text="Not found in your Steam libraries (you can still browse and prepare a profile).")
        else:
            self.where_label.configure(text="")
        if g and folder is None and not self.manual:
            self.say("This game has no profile yet. Press New profile (one is also made when you install a mod).")
        if g and not keep_page:
            self.reload_browse()

    # ---- profiles
    def profile_changed(self):
        g = self.community()
        if g:
            saved = dict(_cfg().get("r2_profile", {}))
            saved[g["id"]] = self.profile_box.get()
            _set_cfg(r2_profile=saved)
        self.manager = None
        self.refresh_installed()

    def new_profile(self):
        g = self.community()
        if g is None:
            return
        from tkinter import simpledialog
        name = simpledialog.askstring("New profile", "Name of the new profile:", parent=self)
        name = me.safe_name(name or "")
        if not name or name == "mod":
            return
        err = self.make_profile(name)
        if err:
            self.say(err, True)
            return
        self.game_changed(keep_page=True)
        self.profile_box.set(name)
        self.profile_changed()
        self.say(f"Profile {name} was created.")

    def pick_profile(self):
        d = filedialog.askdirectory(parent=self, title="Pick an r2modman profile folder (the one with BepInEx in it)")
        if d:
            self.manual = d
            _set_cfg(r2_manual=d)
            self.profile_box.set("(picked folder)")
            self.manager = None
            self.refresh_installed()

    def profile_dir(self):
        if self.profile_box.get() == "(picked folder)" and self.manual:
            return self.manual
        folder = self.game_folder()
        name = self.profile_box.get()
        if folder and name:
            return str(folder / "profiles" / name)
        return self.manual or None

    def open_profile(self):
        d = self.profile_dir()
        if d and not open_folder(d):
            self.say("The folder could not be opened.", True)

    def open_game(self):
        g = self.community()
        if g and g.get("steam_path") and not open_folder(g["steam_path"]):
            self.say("The folder could not be opened.", True)
        elif g and not g.get("steam_path"):
            self.say("This game was not found in Steam.", True)

    def current_manager(self):
        d = self.profile_dir()
        if not d or not os.path.isdir(d):
            return None
        if self.manager is None or str(self.manager.root) != d:
            self.manager = self.q_mgrs.get(d) or me.R2Profile(d)       # (the queue installs with one object: two would overwrite each other's list)
        g = self.community()
        self.manager.loader = (g or {}).get("loader", "")         # mods that are not from Thunderstore go where this loader reads them
        return self.manager

    def can_start_game(self):
        return True

    def start_game(self):
        self.launch_modded()

    def launch_modded(self):
        g, d = self.community(), self.profile_dir()
        if g is None or not d:
            self.say("Pick a game and a profile first.", True)
            return
        if sys.platform != "win32":
            self.say("Starting a modded game from here works on Windows only.", True)
            return
        if not g.get("steam_ids") or not g.get("steam_path"):
            self.say("This game was not found in your Steam libraries, so the Toolbox cannot start it.", True)
            return
        kind = me.loose_kind(g.get("loader", ""))
        if kind not in ("bepinex", "lovely"):
            self.say("Starting a game with a profile works for BepInEx and Lovely games. The mods of this profile are in its "
                     "folder (Open profile folder).", True)
            return
        if self.run_state != "idle":
            self.say(f"{self.run_name} is already being started or running.", True)
            return
        if self.q_active:
            self.say("Mods are still being installed. Start the game when the queue is done.", True)
            return
        if kind == "lovely":
            self.launch_lovely(g, d)
            return
        try:
            args = me.r2_prepare_launch(g["steam_path"], d)
        except me.ModError as e:
            self.say(str(e), True)
            return
        self.begin_launch(g["name"], g["steam_ids"][0], args, g["steam_path"])

    def launch_lovely(self, g, d):
        """Lovely reads its mods from the game's own folder (%AppData%/<game>/Mods), so before the game starts the loader goes next
        to the game and the profile's mods are copied into that folder (only what changed)."""
        mgr = self.current_manager()
        names = [g.get("name"), g.get("id")]
        self.say("Putting the mods where the game loads them...")
        self.start_btn.configure(state="disabled")

        def work():                                                 # worker thread: no window access here
            args = me.lovely_prepare_launch(g["steam_path"], d)
            target = me.lovely_mods_target(names)
            report = mgr.lovely_sync(target)
            return args, target, report

        def done(result, error):
            self.start_btn.configure(state="normal")
            if isinstance(error, me.LovelyMissing):
                self.get_lovely_then_start()
                return
            if error is not None:
                self.say(str(error) if isinstance(error, me.ModError) else "The mods could not be put in the game's mods folder.", True)
                return
            args, target, report = result
            log = getattr(self, "launch_log", None)
            if callable(log):
                log(f"Mods folder: {target} ({report['copied']} files copied, {len(report['removed'])} mods removed)")
            if report["conflicts"]:
                self.say("Not copied, because a different mod with the same folder name is already in the game's mods folder: "
                         + ", ".join(report["conflicts"][:5]) + ". Starting the game anyway.", True)
            self.begin_launch(g["name"], g["steam_ids"][0], args, g["steam_path"])
        self.tool.background(work, done)

    def get_lovely_then_start(self):
        """The profile has no Lovely loader yet: download it from Thunderstore (the 'lovely' package), then start the game."""
        mgr = self.current_manager()
        if mgr is None:
            self.say("Pick a game and a profile first.", True)
            return
        self.say("This profile has no Lovely loader yet. Downloading it from Thunderstore...")
        self.start_btn.configure(state="disabled")

        def work():                                                 # worker thread
            for pkg in me.ts_resolve("Thunderstore", "lovely", have=mgr.installed_names()):
                dest = CACHE / "cache" / "r2modman" / f"{pkg['full_name']}-{pkg['version']}.zip"
                me.download(pkg["download_url"], dest, None)
                mgr.install_package(pkg, dest)
            return True

        def done(result, error):
            self.start_btn.configure(state="normal")
            if error is not None:
                self.say(str(error) if isinstance(error, me.ModError) else "Lovely could not be downloaded. Check your internet connection.", True)
                return
            self.refresh_installed()
            self.launch_modded()
        self.tool.background(work, done)

    def detect_existing(self):
        """Mods that are already in the profile, or (Lovely games) in the game's own mods folder, are found and listed."""
        mgr = self.current_manager()
        if mgr is None:
            return
        g = self.community() or {}
        extra = me.lovely_default_dirs([g.get("name"), g.get("id")]) if me.loose_kind(g.get("loader", "")) == "lovely" else []
        try:
            mgr.adopt_existing(extra)
        except (me.ModError, OSError):
            pass

    def ready(self):
        g = self.community()
        if g and g.get("loader") and not me.loader_supported(g["loader"]):
            self.say(f"{g['name']} uses the {g['loader']} mod loader, which the manager cannot install for. Pick another game.", True)
            return None
        if not self.profile_dir():
            self.ensure_profile()
        mgr = self.current_manager()
        if mgr is None:
            self.say("Pick a game and a profile first.", True)
            return None
        return mgr

    # ---- browsing and installing
    def go(self, page):
        self.cur = self.community()                  # read here: the worker thread must not touch the window
        super().go(page)

    def fetch_page(self, page, query, sort):
        c = getattr(self, "cur", None)
        if not c:
            raise me.ModError("Pick a game first.")
        return me.ts_browse(c["id"], page, query, sort)

    def fetch_detail(self, item):
        d = me.ts_package(item["namespace"], item["name"])
        d.update({"id": item["id"], "author": item["namespace"], "text": item.get("description", "") + (
            f"\n\nNeeds: {', '.join(x for x in d['dependencies'])}" if d["dependencies"] else ""),
            "url": d.get("website") or f"https://thunderstore.io/package/{item['namespace']}/{item['name']}/", "files": []})
        d["name"] = item["name"]
        return d

    def show_files(self, d):
        if d.get("source") == "loverslab":                         # a LoversLab mod has real files to choose from
            return super().show_files(d)
        self.set_multi(False)
        self.file_box.configure(values=[f"latest version {d['version']}"], state="readonly")
        self.file_box.current(0)

    def do_install(self, mgr, detail, choice, progress):
        order = me.ts_resolve(detail["namespace"], detail["name"], have=mgr.installed_names())
        done = []
        for i, pkg in enumerate(order, 1):
            dest = CACHE / "cache" / "r2modman" / f"{pkg['full_name']}-{pkg['version']}.zip"
            self.post_ui("say", f"Downloading {pkg['name']} ({i}/{len(order)})...")
            me.download(pkg["download_url"], dest, progress)
            mgr.install_package(pkg, dest)
            done.append(pkg["name"])
        extra = f" (and {len(done) - 1} it needs)" if len(done) > 1 else ""
        return f"{detail['name']} was installed{extra}." if done else f"{detail['name']} is already installed."

    def do_update(self, mgr, m, progress):                         # worker thread
        if m.get("source") or "-" not in str(m["id"]):
            return super().do_update(mgr, m, progress)
        ns, name = str(m["id"]).split("-", 1)
        have = set(mgr.installed_names())
        have.discard(m["id"])                                      # the mod itself is installed again, what it needs is kept
        for i, pkg in enumerate(me.ts_resolve(ns, name, have=have), 1):
            dest = CACHE / "cache" / "r2modman" / f"{pkg['full_name']}-{pkg['version']}.zip"
            me.download(pkg["download_url"], dest, progress)
            mgr.install_package(pkg, dest)
        if not m.get("enabled", True):
            try:
                mgr.set_enabled(m["id"], False)
            except me.ModError:
                pass

    def expand_updates(self, mods):
        mgr = self.current_manager()
        if mgr is None:
            return list(mods)
        return mx.with_dependency_updates(mgr, mods, self.has_update)

    # ---- what a mod needs (32.3)
    def install(self):
        """Before a Thunderstore mod is queued: the mods it needs that are not in the profile are named, and the person agrees."""
        d, mgr = self.detail, self.current_manager()
        if d and mgr is not None and d.get("source") != "loverslab" and d.get("dependencies") and not self._busy:
            queued = [f"{j['detail'].get('namespace', '')}-{j['detail'].get('name', '')}" for j in self.q_jobs]
            if self.q_current:
                queued.append(f"{self.q_current['detail'].get('namespace', '')}-{self.q_current['detail'].get('name', '')}")
            need = mx.missing_deps(mgr, d, also=queued)
            if need and not messagebox.askyesno(
                    "This mod needs other mods",
                    f"{d['name']} needs {len(need)} other mod{'s' if len(need) != 1 else ''} that {'are' if len(need) != 1 else 'is'} not in this "
                    f"profile yet:\n\n{mx.missing_text(need)}\n\nInstall {'them' if len(need) != 1 else 'it'} too? "
                    f"({'They are' if len(need) != 1 else 'It is'} put in first. Without {'them' if len(need) != 1 else 'it'} the mod will not work.)",
                    parent=self):
                self.say(f"{d['name']} was not installed.")
                return
        super().install()

    def build_extra_installed_buttons(self, row):
        self.needs_btn = tk.Button(row, text="Install what it needs", command=self.install_needed, state="disabled")
        self.needs_btn.pack(side="right", padx=(0, 6))

    def pick_extra(self, m):
        if hasattr(self, "needs_btn"):
            self.needs_btn.configure(state="normal" if m and m.get("_needs") else "disabled")

    def install_needed(self):
        """Queue the mods the picked mod needs and the profile does not have."""
        m, mgr = self.selected_mod(), self.current_manager()
        if not m or mgr is None or not m.get("_needs"):
            return
        names = [k for k in m["_needs"]
                 if k not in {f"{j['detail'].get('namespace', '')}-{j['detail'].get('name', '')}" for j in self.q_jobs}]
        if not names:
            self.say("They are in the queue already.")
            return
        if self._busy:
            self.say("Wait for the current task to finish, then press the button again.", True)
            return
        self.manager = mgr
        self.q_mgrs[str(mgr.root)] = mgr
        for key in names:
            ns, name = key.split("-", 1)

            def work(ns=ns, name=name):                             # worker thread
                done = []
                for pkg in me.ts_resolve(ns, name, have=mgr.installed_names()):
                    dest = CACHE / "cache" / "r2modman" / f"{pkg['full_name']}-{pkg['version']}.zip"
                    me.download(pkg["download_url"], dest, self.job_progress)
                    mgr.install_package(pkg, dest)
                    done.append(pkg["name"])
                return f"{name} was installed." if done else f"{name} is already installed."
            self.q_jobs.append({"detail": {"id": key, "name": name, "namespace": ns}, "name": name, "work": work, "bytes": 0})
            self._q_total += 1
        self.show_queue()
        if self.q_active:
            self.say(f"{len(names)} mod{'s' if len(names) != 1 else ''} added to the queue.")
        else:
            self.q_next()

    def job_progress(self, done, total):                           # worker thread
        if total:
            self.post_ui("bar", min(100, done * 100 // total))

    def ready_import(self):
        """A profile of the chosen game that can take mods which are not Thunderstore packages."""
        g = self.community()
        if g is None:
            self.say("Pick a game first.", True)
            return None
        if not self.profile_dir():
            self.ensure_profile()
        mgr = self.current_manager()
        if mgr is None:
            self.say("Pick a game and a profile first.", True)
            return None
        return mgr

    def ready_ll(self):
        return self.ready_import()                                 # a LoversLab file is unpacked into the profile like any mod

    def place_ll(self, mgr, detail, f, path):
        entry = mgr.install(detail["id"], detail["name"], path, detail.get("version", ""), detail.get("url", ""),
                            extra={"source": "loverslab", "file": f["name"], **({"files_chosen": f["names"]} if f.get("names") else {}),
                                   **me.info_extra(detail)}, consume=bool(f.get("names")))
        text = f"{detail['name']} was installed in the {Path(mgr.root).name} profile."
        return text + (" " + entry["note"] if entry.get("note") else "")

    # ---- modpacks
    PACK_KIND = "thunderstore"
    cur_id = cur_name = ""

    def remember_game(self):                                       # UI thread: the worker must not read widgets
        self.cur_id, self.cur_name = self.pack_game()

    def parse_code(self, text):                                    # worker thread
        t = text.strip()
        if me.is_r2_code(t) or t.startswith("#r2modman"):
            return me.r2_profile_to_pack(t, self.cur_id, self.cur_name)
        return me.code_to_pack(t)

    def pack_game(self):
        g = self.community()
        return (g["id"], g["name"]) if g else ("", "")

    def select_pack_game(self, pack):
        """Switch to the game a pack is for; False when this PC's list does not have it."""
        want = pack.get("game_id")
        if not want:
            return self.community() is not None
        cur = self.community()
        if cur and cur["id"] == want:
            return True
        game = next((g for g in self.games if g["id"] == want), None)
        if game is None:
            return False
        if self.only_var.get() and not game["on_pc"]:
            self.only_var.set(False)
        self.fill_games(want)
        self.game_changed()
        return True


class MinecraftTab(ModTab):
    """Minecraft mods from Modrinth. Every profile is a folder with its own mods folder, mod loader (Fabric, Forge, NeoForge or
    Quilt) and game version; only mods that fit the profile are shown and installed, with the mods they need."""
    SITE = "Modrinth"
    KEY = "minecraft"
    GAME_NAME = "Minecraft"
    SORTS = mc.MR_SORTS
    PACK_KIND = "modrinth"
    IMPORT_TYPES = [("Minecraft mods", "*.jar *.zip"), ("All files", "*.*")]
    NOTE = ("Make a profile for the loader and Minecraft version you play (New profile). Mods and the mods they need are put into "
            "that profile, so different versions never mix. Start game downloads Minecraft, Java and the loader (once) and starts the "
            "game from the profile: its worlds, config, resource packs, screenshots and logs all stay in the profile folder (Open profile "
            "folder). Play settings is for your account, memory and Java arguments; Loader version... moves the profile to an older or "
            "newer Forge, NeoForge, Fabric or Quilt. Copy mods to... puts the switched-on mods in another launcher's mods folder instead "
            "(nothing there is deleted). Modpacks go out as a file or a code; Modrinth (.mrpack) and CurseForge packs can be imported "
            "(CurseForge needs your free API key).")

    def build_header(self, parent):
        row = tk.Frame(parent)
        row.pack(fill="x")
        tk.Label(row, text="Profile:").pack(side="left")
        self.profile_box = ttk.Combobox(row, state="readonly", width=26)
        self.profile_box.pack(side="left", padx=6)
        self.profile_box.bind("<<ComboboxSelected>>", lambda e: self.profile_changed())
        tk.Button(row, text="New profile...", command=self.new_profile).pack(side="left")
        self.delete_btn = tk.Button(row, text="Delete profile", command=self.delete_profile)
        self.delete_btn.pack(side="left", padx=4)
        self.lv_btn = tk.Button(row, text="Loader version...", command=self.open_loader_version)
        self.lv_btn.pack(side="left")
        row2 = tk.Frame(parent)
        row2.pack(fill="x", pady=(6, 0))
        self.where_label = tk.Label(row2, text="", anchor="w")
        self.where_label.pack(side="left")
        self.start_btn = tk.Button(row2, text="Start game", command=self.launch)
        self.start_btn.pack(side="left", padx=(8, 0))
        self.build_run_buttons(row2, self.start_btn)
        tk.Button(row2, text="Play settings...", command=self.open_play_settings).pack(side="left", padx=(8, 0))
        tk.Button(row2, text="Open profile folder", command=self.open_game_folder).pack(side="left", padx=(8, 0))
        tk.Button(row2, text="Open mods folder", command=self.open_profile).pack(side="left", padx=8)
        tk.Button(row2, text="Copy mods to...", command=self.copy_to_folder).pack(side="left")
        tk.Button(row2, text="CurseForge key...", command=self.curseforge_key).pack(side="left", padx=8)
        self.preparing = False
        self.news_checked = set()
        self.fill_profiles(_cfg().get("mc_profile", ""))

    # ---- profiles
    @staticmethod
    def profiles_root():
        return CACHE / "minecraft"

    def fill_profiles(self, keep=""):
        names = [d.name for d in mc.profile_dirs(self.profiles_root())]
        self.profile_box.configure(values=names)
        if names:
            self.profile_box.set(keep if keep in names else names[0])
        else:
            self.profile_box.set("")
        self.manager = None
        self.show_where()

    def show_where(self):
        mgr = self.current_manager()
        self.where_label.configure(text=f"{mgr.label()}   ({len(mgr.store.mods)} mods)" if mgr else "No profile yet: press New profile.")
        self.delete_btn.configure(state="normal" if mgr else "disabled")
        self.lv_btn.configure(state="normal" if mgr else "disabled")

    def profile_changed(self):
        _set_cfg(mc_profile=self.profile_box.get())
        self.manager = None
        self.updates = {}
        self.show_where()
        self.refresh_installed()
        self.reload_browse()

    def profile_dir(self):
        name = self.profile_box.get()
        return str(self.profiles_root() / name) if name else None

    def current_manager(self):
        d = self.profile_dir()
        if not d or not os.path.isdir(d):
            return None
        if self.manager is None or str(self.manager.root) != d:
            self.manager = self.q_mgrs.get(d) or mc.MCProfile(d)
        return self.manager if self.manager.valid() else None

    def ask_new_profile(self):
        """The window for a new profile: name, loader, Minecraft version, loader version. Returns (name, loader key, version,
        loader version) or None."""
        win = tk.Toplevel(self)
        win.title("New profile")
        win.transient(self.winfo_toplevel())
        win.resizable(False, False)
        out = {}
        body = tk.Frame(win)
        body.pack(padx=14, pady=12)
        tk.Label(body, text="Name:", anchor="w").grid(row=0, column=0, sticky="w", pady=3)
        name = tk.Entry(body, width=28)
        name.grid(row=0, column=1, pady=3, padx=(8, 0))
        tk.Label(body, text="Mod loader:", anchor="w").grid(row=1, column=0, sticky="w", pady=3)
        loader = ttk.Combobox(body, state="readonly", width=26, values=[n for n, _k in mc.LOADERS])
        loader.current(0)
        loader.grid(row=1, column=1, pady=3, padx=(8, 0))
        tk.Label(body, text="Minecraft version:", anchor="w").grid(row=2, column=0, sticky="w", pady=3)
        ver = ttk.Combobox(body, width=26, values=list(_cfg().get("mc_versions", [])))
        if ver["values"]:
            ver.current(0)
        ver.grid(row=2, column=1, pady=3, padx=(8, 0))
        tk.Label(body, text="Loader version:", anchor="w").grid(row=3, column=0, sticky="w", pady=3)
        lver = ttk.Combobox(body, width=26, values=[])
        lver.grid(row=3, column=1, pady=3, padx=(8, 0))
        hint = tk.Label(body, text="Loading the list of versions...", anchor="w", fg="#888888")
        hint.grid(row=4, column=0, columnspan=2, sticky="w")
        hint2 = tk.Label(body, text="", anchor="w", fg="#888888", wraplength=380, justify="left")
        hint2.grid(row=5, column=0, columnspan=2, sticky="w")
        gen, last = [0], [None]

        def load_lv(_e=None):
            v = ver.get().strip()
            lk = mc.LOADERS[loader.current()][1] if loader.current() >= 0 else ""
            if not v or not lk or last[0] == (lk, v):
                return
            last[0] = (lk, v)
            gen[0] += 1
            g = gen[0]
            lver.set("")
            lver.configure(values=[])
            hint2.configure(text=f"Loading the versions of {mc.loader_label(lk)}...")

            def got_lv(result, error):
                try:
                    if g != gen[0] or not win.winfo_exists():
                        return
                except tk.TclError:
                    return
                if error is None and result:
                    lver.configure(values=result[:80])
                    lver.current(0)
                    hint2.configure(text="The newest is picked. Pick an older one if you need it; it can be changed later (Loader version...).")
                else:
                    hint2.configure(text=(str(error) if isinstance(error, me.ModError) else "The list could not be loaded.")
                                    + " Leave it empty for the newest.")
            self.tool.background(lambda: ml.loader_versions(lk, v), got_lv)

        loader.bind("<<ComboboxSelected>>", load_lv)
        ver.bind("<<ComboboxSelected>>", load_lv)
        ver.bind("<FocusOut>", load_lv)
        ver.bind("<Return>", load_lv)

        def got(result, error):
            try:
                if not win.winfo_exists():
                    return
            except tk.TclError:
                return
            if error is None and result:
                _set_cfg(mc_versions=result[:80])
                keep = ver.get()
                ver.configure(values=result[:80])
                if not keep:
                    ver.current(0)
                hint.configure(text="")
                load_lv()
            else:
                hint.configure(text="The list could not be loaded: type the version, for example 1.20.1.")
        self.tool.background(mc.mr_game_versions, got)

        def ok():
            out["r"] = (name.get(), mc.LOADERS[loader.current()][1] if loader.current() >= 0 else "", ver.get().strip(), lver.get().strip())
            win.destroy()
        row = tk.Frame(win)
        row.pack(fill="x", padx=14, pady=(0, 12))
        tk.Button(row, text="Create", command=ok).pack(side="right")
        tk.Button(row, text="Cancel", command=win.destroy).pack(side="right", padx=6)
        theme.apply_theme_tree(win, theme.LAST_PAL)
        name.focus_set()
        win.grab_set()
        if ver.get().strip():
            win.after(50, load_lv)
        self.wait_window(win)
        return out.get("r")

    def new_profile(self):
        got = self.ask_new_profile()
        if not got:
            return
        try:
            root = mc.create_profile(self.profiles_root(), *got)
        except me.ModError as e:
            self.say(str(e), True)
            return
        self.fill_profiles(root.name)
        self.profile_changed()
        self.say(f"Profile {root.name} was created ({mc.loader_label(got[1])} {got[2]}).")

    def delete_profile(self):
        mgr = self.current_manager()
        if mgr is None or self.busy:
            return
        if not messagebox.askyesno("Delete profile", f"Delete the profile {mgr.name} and its {len(mgr.store.mods)} mods?\n\n"
                                   "The mods in it are removed from this computer. This cannot be undone.", parent=self):
            return
        try:
            shutil.rmtree(mgr.root)
        except OSError:
            self.say("The profile folder could not be deleted. Close the game and try again.", True)
            return
        self.fill_profiles()
        self.profile_changed()
        self.say(f"Profile {mgr.name} was deleted.")

    def open_game_folder(self):
        mgr = self.current_manager()
        if mgr is None:
            self.say("Make a profile first.", True)
        elif not open_folder(str(mgr.root)):
            self.say("The folder could not be opened.", True)

    # ---- the loader version, the account, and starting the game (34)
    def get_play(self):
        c = _cfg().get("mc_play", {})
        return c if isinstance(c, dict) else {}

    def set_play(self, **kw):
        c = dict(self.get_play())
        c.update(kw)
        _set_cfg(mc_play=c)

    @staticmethod
    def account_store():
        return ml.AccountStore(CACHE / "mc_account.json")

    @staticmethod
    def game_base():
        """Where the game itself (versions, libraries, assets, Java) is kept; the profile folders hold everything else."""
        return CACHE / "minecraft_game"

    def open_loader_version(self):
        from toolbox_app import mc_ui
        mgr = self.current_manager()
        if mgr is None:
            self.say("Make a profile first (New profile).", True)
            return
        mc_ui.LoaderVersionWindow(self, mgr)

    def open_play_settings(self):
        from toolbox_app import mc_ui
        mgr = self.current_manager()
        if mgr is None:
            self.say("Make a profile first (New profile).", True)
            return
        mc_ui.PlaySettingsWindow(self, mgr)

    def loader_version_changed(self, mgr, version):
        self.manager = None
        self.show_where()
        self.say(f"{mc.loader_label(mgr.loader)} {version} is used the next time you start the game.")

    def check_loader_news(self):
        """Say once per profile when a newer version of its loader is out."""
        mgr = self.current_manager()
        if mgr is None or not mgr.loader_version or (str(mgr.root), mgr.loader_version) in self.news_checked:
            return
        self.news_checked.add((str(mgr.root), mgr.loader_version))
        loader, mcv, cur, name = mgr.loader, mgr.mc_version, mgr.loader_version, mgr.name

        def done(result, error):
            if error is None and result and result[0] != cur and ml._key(result[0]) > ml._key(cur) and self.profile_box.get() == name:
                self.say(f"A newer {mc.loader_label(loader)} ({result[0]}) is out. Loader version... lets you move up (or back).")
        self.tool.background(lambda: ml.loader_versions(loader, mcv), done)

    def can_start_game(self):
        return True

    def start_game(self):
        self.launch()

    def finish_run(self, text, problem=False, diagnose=""):
        if diagnose == "found" and self.run_dir:
            text += " It closed right away: logs/toolbox_launch.log in the profile folder says why."
            problem, diagnose = True, ""
        super().finish_run(text, problem, diagnose)

    def launch(self):
        mgr = self.current_manager()
        if mgr is None:
            self.say("Make a profile first (New profile).", True)
            return
        if self.preparing:
            return
        if self.run_state != "idle":
            self.say(f"{self.run_name} is already being started or running.", True)
            return
        if self.q_active or self._busy:
            self.say("Wait for the current task to finish, then start the game.", True)
            return
        cfg, store = self.get_play(), self.account_store()
        loader, mcv, lv, root = mgr.loader, mgr.mc_version, mgr.loader_version, mgr.root
        mem, extra = mgr.memory_mb or ml.DEFAULT_MEMORY_MB, mgr.java_args
        self.preparing = True
        self.start_btn.configure(state="disabled")
        self.bar.configure(value=0)
        self.say("Getting the game ready (the first start downloads Minecraft, Java and the loader)...")

        def work():                                                # worker thread
            prep = ml.prepare(self.game_base(), loader, mcv, lv, lambda t: self.post_ui("say", t),
                              lambda: getattr(self, "_stop", False), lambda v: self.post_ui("bar", v))
            if prep["loader_version"] != lv:
                mc.set_profile_values(root, loader_version=prep["loader_version"])
            if store.signed_in():
                try:
                    acc = store.account(cfg.get("ms_client_id", ""))
                except me.ModError as e:
                    raise me.ModError(f"{e} Sign in again in Play settings, or sign out there to play offline.") from None
            else:
                acc = ml.offline_account(cfg.get("player", "Player"))
            cmd = ml.build_command(self.game_base(), prep["version"], prep["java"], root, acc, prep["classpath"], prep["assets_root"],
                                   prep["game_assets"], mem, extra, prep["log_arg"])
            return {"cmd": cmd, "java": prep["java"], "acc": acc, "root": root}
        self.tool.background(work, self.prepared)

    def prepared(self, result, error):
        self.preparing = False
        self.bar.configure(value=0)
        self.show_run_buttons()
        if error is not None:
            me.mm_log(f"minecraft prepare failed: {error}")
            self.say(str(error) if isinstance(error, me.ModError) else f"Minecraft could not be made ready: {error}", True)
            return
        acc, cmd, root = result["acc"], result["cmd"], result["root"]
        java_dir = Path(result["java"]).resolve().parent.parent

        def direct():
            self.mc_proc = ml.start_process(cmd, root)
            return f"{acc['name']}, {'signed in' if acc.get('online') else 'offline'}"
        self.begin_launch("Minecraft", 0, [], str(java_dir), direct=direct)

    def open_profile(self):
        mgr = self.current_manager()
        if mgr is None:
            self.say("Make a profile first.", True)
        elif not open_folder(str(mgr.mods_dir)):
            self.say("The folder could not be opened.", True)

    def copy_to_folder(self):
        mgr = self.current_manager()
        if mgr is None:
            self.say("Make a profile first.", True)
            return
        folder = filedialog.askdirectory(parent=self, title="Pick the mods folder of your launcher or game")
        if not folder:
            return
        try:
            copied, skipped = mgr.copy_enabled_to(folder)
        except OSError:
            self.say("The files could not be copied there.", True)
            return
        self.say(f"{copied} mod{'s' if copied != 1 else ''} copied" + (f", {skipped} already there were left as they are" if skipped else "") + ".")

    def curseforge_key(self):
        from tkinter import simpledialog
        v = simpledialog.askstring("CurseForge API key", "Paste your free CurseForge API key (needed to install CurseForge modpacks).\n"
                                   "Get one at console.curseforge.com.", initialvalue=mc.cf_key(), show="*", parent=self)
        if v is not None:
            save_config({"curseforge_key": v.strip()})
            self.say("The CurseForge key was saved." if v.strip() else "The CurseForge key was cleared.")

    def shown(self):
        if not self.profile_box.get():
            self.say("Press New profile to start: pick the loader and the Minecraft version you play.")
        self.refresh_installed()
        self.check_loader_news()

    # ---- browsing
    def go(self, page):
        mgr = self.current_manager()
        if mgr is None:
            self.say("Make a profile first (New profile).", True)
            return
        self.cur = (mgr.loader, mgr.mc_version)
        super().go(page)

    def fetch_page(self, page, query, sort):
        c = getattr(self, "cur", None)
        if not c:
            raise me.ModError("Make a profile first (New profile).")
        return mc.mr_browse(c[0], c[1], page, query, sort)

    def fetch_detail(self, item):                                  # worker thread
        d = mc.mr_project(item["id"])
        loader, ver = getattr(self, "cur", None) or ("", "")
        version, note = "", ""
        try:
            version = mc.mr_best(item["id"], loader, ver)["version"]
        except me.ModError as e:
            note = str(e)
        text = d["description"] + (f"\n\n{note}" if note else "") + (
            f"\n\nWorks with: {', '.join(mc.loader_label(x) for x in d['loaders'] if x in mc.LOADER_KEYS)}" if d["loaders"] else "")
        return {"id": item["id"], "name": d["name"], "author": item.get("author", ""), "version": version, "downloads": d["downloads"],
                "text": text, "url": d["url"], "files": [], "thumb": d["icon"] or item.get("thumb", ""), "images": d["images"], "warn": note}

    def show_files(self, d):
        self.set_multi(False)
        self.file_box.configure(values=[f"latest version {d['version']}" if d.get("version") else "no version for this profile"], state="readonly")
        self.file_box.current(0)

    def ready(self):
        mgr = self.current_manager()
        if mgr is None:
            self.say("Make a profile first (New profile).", True)
            return None
        return mgr

    def install(self):
        """Before a mod is queued: the mods it needs that the profile does not have are named, and the person agrees."""
        d, mgr = self.detail, self.current_manager()
        if not d or mgr is None or self._busy:
            return super().install()
        queued = {str(j["detail"]["id"]) for j in self.q_jobs}
        if self.q_current:
            queued.add(str(self.q_current["detail"]["id"]))
        if str(d["id"]) in queued:
            return super().install()
        have = set(mgr.project_ids()) | queued
        self.set_busy(True)
        self.say("Looking at what it needs...")
        self.tool.background(lambda: mc.missing_needs(d["id"], mgr.loader, mgr.mc_version, have=have), lambda r, e: self.needs_known(d, r, e))

    def needs_known(self, d, need, error):
        self.set_busy(False)
        if error is not None:
            self.say(str(error) if isinstance(error, me.ModError) else "The mod could not be looked up. Try again.", True)
            return
        if self.detail is not d:
            return                                                     # another mod was picked meanwhile
        if need and not messagebox.askyesno(
                "This mod needs other mods",
                f"{d['name']} needs {len(need)} other mod{'s' if len(need) != 1 else ''} that {'are' if len(need) != 1 else 'is'} not in this "
                f"profile yet:\n\n" + "\n".join("- " + n for _i, n in need[:12]) + (f"\n... and {len(need) - 12} more" if len(need) > 12 else "") +
                f"\n\nInstall {'them' if len(need) != 1 else 'it'} too? Without {'them' if len(need) != 1 else 'it'} the mod will not work.",
                parent=self):
            self.say(f"{d['name']} was not installed.")
            return
        super().install()

    def do_install(self, mgr, detail, choice, progress):          # worker thread
        names = mc.install_mod(mgr, detail["id"], CACHE, progress, say=lambda t: self.post_ui("say", t))
        extra = f" (and {len(names) - 1} it needs)" if len(names) > 1 else ""
        return f"{detail['name']} was installed in the {mgr.name} profile{extra}."

    def do_update(self, mgr, m, progress):                         # worker thread
        if m.get("source") != "modrinth" or not m.get("project_id"):
            return super().do_update(mgr, m, progress)
        mc.install_mod(mgr, m["project_id"], CACHE, progress, say=lambda t: self.post_ui("say", t), enabled=m.get("enabled", True))

    def detect_existing(self):
        mgr = self.current_manager()
        if mgr is not None:
            try:
                mgr.adopt_existing()
            except (me.ModError, OSError):
                pass

    def ready_import(self):
        return self.ready()

    # ---- modpacks
    def pack_game(self):
        return ("minecraft", "Minecraft")

    def current_pack(self):
        mgr = self.current_manager()
        if mgr is None:
            self.say("Make a profile first (New profile).", True)
            return None
        try:
            return mc.make_pack(mgr.name, [m for m in mgr.installed() if not m.get("missing")], mgr)
        except me.ModError as e:
            self.say(str(e), True)
            return None

    def import_file(self):
        path = filedialog.askopenfilename(parent=self, title="Open modpack",
                                          filetypes=[("Modpacks", "*.toolboxpack *.mrpack *.zip *.json *.txt"), ("All files", "*.*")])
        if not path:
            return

        def load():                                                # worker thread
            low = path.lower()
            if low.endswith(".mrpack"):
                return me.validate_pack(mc.parse_mrpack(path))
            if low.endswith(".zip"):
                return me.validate_pack(mc.parse_curseforge_zip(path))
            return me.pack_from_file(path)
        self.begin_import(load)

    def pack_for(self, pack):
        """The profile a pack is installed into: the open one when it fits, else a new one (after asking). None when it is not installed."""
        cur = self.current_manager()
        want_l, want_v = pack.get("loader") or "", pack.get("mc_version") or ""
        fits = cur is not None and (not want_l or want_l in mc.compatible_loaders(cur.loader)) and (not want_v or want_v == cur.mc_version)
        if fits:
            return cur
        if not (want_l and want_v):
            if cur is not None:
                return cur
            self.say("Make a profile first (New profile).", True)
            return None
        here = f"The profile you have open is {cur.label()}. " if cur is not None else ""
        if not messagebox.askyesno("Import modpack", f"This modpack is for {mc.loader_label(want_l)} {want_v}. {here}\n\nMake a new profile for it?", parent=self):
            return None
        try:
            root = mc.create_profile(self.profiles_root(), mc.unique_profile_name(self.profiles_root(), pack["name"]), want_l, want_v,
                                     pack.get("loader_version") or "")
        except me.ModError as e:
            self.say(str(e), True)
            return None
        self.fill_profiles(root.name)
        self.profile_changed()
        return self.current_manager()

    def pack_loaded(self, pack, error):
        self.set_busy(False)
        if error is not None:
            self.say(str(error) if isinstance(error, me.ModError) else "That modpack could not be read.", True)
            return
        if pack["kind"] != self.PACK_KIND:
            self.say(f"This modpack is for another tab ({pack['kind']}).", True)
            return
        if any(m["source"] == "curseforge" for m in pack["mods"]) and not mc.cf_key():
            if messagebox.askyesno("CurseForge key needed", "This modpack has mods from CurseForge. CurseForge only lets programs "
                                   "download them with a free API key (console.curseforge.com).\n\nPut your key in now?", parent=self):
                self.curseforge_key()
            if not mc.cf_key():
                self.say("The modpack was not installed: it needs your CurseForge key.", True)
                return
        mgr = self.pack_for(pack)
        if mgr is None:
            return
        names = "\n".join("- " + mc.pack_label(m) for m in pack["mods"][:15])
        more = f"\n... and {len(pack['mods']) - 15} more" if len(pack["mods"]) > 15 else ""
        if not messagebox.askyesno("Import modpack", f"{pack['name']}: {len(pack['mods'])} mods, into the profile {mgr.name} "
                                   f"({mgr.label()})\n\n{names}{more}\n\nDownload and install them now?", parent=self):
            return
        self.manager = mgr
        self.q_mgrs[str(mgr.root)] = mgr
        self.set_busy(True)
        self.bar.configure(value=0)

        def progress(done, total):
            if total:
                self.post_ui("bar", min(100, done * 100 // total))
        self.tool.background(lambda: me.install_pack(pack, mgr, CACHE, lambda t: self.post_ui("say", t), progress), self.pack_done)


class ModManagerTool(BaseTool):
    TITLE = "Mod manager"
    TABS = [("deadlock", "Deadlock"), ("r2modman", "r2modman (Thunderstore)"), ("crossworlds", "CrossWorlds"), ("minecraft", "Minecraft (Modrinth)"),
            ("stardew", "Stardew Valley"), ("palworld", "Palworld")]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.tabs = ttk.Notebook(self.body)
        self.tabs.pack(fill="both", expand=True)
        self.tab_objs = []
        for text, cls in (("Deadlock", DeadlockTab), ("r2modman (Thunderstore)", R2ModmanTab), ("CrossWorlds", CrossWorldsTab),
                          ("Minecraft (Modrinth)", MinecraftTab), ("Stardew Valley", StardewTab), ("Palworld", PalworldTab)):
            tab = cls(self.tabs, self)
            self.tabs.add(tab, text=text)
            self.tab_objs.append(tab)
        self.register_tabs(self.tabs, [("deadlock", self.tab_objs[0]), ("r2modman", self.tab_objs[1]), ("crossworlds", self.tab_objs[2]),
                                    ("minecraft", self.tab_objs[3]), ("stardew", self.tab_objs[4]), ("palworld", self.tab_objs[5])])
        self.tabs.bind("<<NotebookTabChanged>>", lambda e: self.after(50, self.current_shown), add="+")
        self.start_polling()
        self.after(150, self.current_shown)
        self.after(1200, self.show_pending)

    def show_pending(self):
        """Updates the start-up check found are named once, in the status line of the tab that is showing."""
        try:
            items = mv.pending_updates()
        except OSError:
            return
        tab = self.active_tab()
        if not items or tab is None or tab.busy:
            return
        names = ", ".join(i["name"] for i in items[:4]) + (f" and {len(items) - 4} more" if len(items) > 4 else "")
        tab.say(f"{len(items)} mod update{'s' if len(items) != 1 else ''} found when the Toolbox started: {names}. Press Check for updates.")
        mv.clear_pending()

    # ---- links (a Thunderstore "install" button, a Nexus "Mod Manager Download" button, a modpack link)
    def handle_link(self, text):
        """The Toolbox was opened by a link. Returns a short sentence saying what happened (also shown at the bottom of the tab)."""
        link = mv.parse_link(text)
        if not link:
            return "That link is not one the Mod manager can open."
        kind = link["kind"]
        if kind == "thunderstore":
            tab = self.tab_objs[1]
            self.tabs.select(tab)
            return tab.install_from_link(link)
        if kind == "nexus":
            tab = {"stardewvalley": self.tab_objs[4], "palworld": self.tab_objs[5]}.get(link["game"])
            if tab is None:
                return "Nexus Mods links work for Stardew Valley and Palworld. This one is for another game."
            self.tabs.select(tab)
            return "Install started." if tab.install_nexus(link) else "The install did not start."
        tab = self.tab_for_pack(link["code"])
        if isinstance(tab, str):
            return tab
        self.tabs.select(tab)
        return tab.open_pack_link(link["code"])

    def tab_for_pack(self, code):
        try:
            pack = me.code_to_pack(code)
        except me.ModError as e:
            return str(e)
        for tab in self.tab_objs:
            if getattr(tab, "PACK_KIND", None) == pack["kind"] and not isinstance(tab, DirectGameTab):
                tab.link_pack = pack
                return tab
        return "That modpack is for a game this Toolbox does not have a tab for."

    def current_shown(self):
        try:
            tab = self.nametowidget(self.tabs.select())
        except (tk.TclError, KeyError):
            return
        if isinstance(tab, ModTab):
            tab.shown()

    def handle_message(self, msg):
        kind, value = msg[:2] if isinstance(msg, tuple) and len(msg) in (2, 3) else (None, None)
        tab = msg[2] if isinstance(msg, tuple) and len(msg) == 3 else self.active_tab()
        try:
            if tab is not None and not tab.winfo_exists():
                tab = None
        except tk.TclError:
            tab = None
        if kind in ("bar", "say") and tab and not tab.busy:
            return                                     # a progress message that arrives after its job finished must not replace the result
        if kind == "bar" and tab:
            tab.bar_tick(value)
        elif kind == "say" and tab:
            tab.say(value)
        else:
            super().handle_message(msg)

    def active_tab(self):
        try:
            tab = self.nametowidget(self.tabs.select())
        except (tk.TclError, KeyError):
            return None
        return tab if isinstance(tab, ModTab) else None

    def apply_theme_extras(self, pal):
        for tab in self.tab_objs:
            tab.apply_theme_extras(pal)
