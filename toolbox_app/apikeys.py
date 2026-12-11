"""Every key / token the tools need, in one place: the list in Settings > Your data, and the window that asks for them
the first time Toolbox starts (and again after the saved data was cleared).

TO ADD A KEY: add one entry to KEYS (where it is saved = the same config key the tool reads), nothing else.
An entry with "optional": True is listed, but never counts as missing (no warning, no first-start window because of it).
An entry with "adult": True belongs to an 18+ tool: it is not listed, not asked for and not counted as missing
while "Show 18+ tools" is off. It shows up (with its own popup) when that switch is turned on."""
import os
import tkinter as tk
import webbrowser
from tkinter import messagebox

from toolbox_app import keyhint
from toolbox_app.core import load_config, save_config

DONE_KEY = "keys_prompt_done"                 # saved once the first-start window was closed (cleared with the user data)
SAVE_DELAY_MS = 350

KEYS = [
    {"id": "r34_user", "label": "Rule 34 user ID", "tool": "18+ Scraper", "cfg": "r34_user_id", "secret": False, "adult": True,
     "url": "https://rule34.xxx/index.php?page=account&s=options", "button": "Get your user ID",
     "hint": "Sign up or log in on Rule 34, then open Account > Options: your user ID is shown there."},
    {"id": "r34_key", "label": "Rule 34 API key", "tool": "18+ Scraper", "cfg": "r34_api_key", "secret": True, "adult": True,
     "url": "https://rule34.xxx/index.php?page=account&s=options", "button": "Get a free key",
     "hint": "Same page as the user ID. You can paste the whole line it shows (\"&api_key=...&user_id=...\")."},
    {"id": "ggdeals", "label": "GG.deals API key", "tool": "Steam VS Keys", "cfg": "ggdeals_key", "secret": True,
     "url": "https://gg.deals/api/", "button": "Get a free key",
     "hint": "Needed to look up the lowest key prices for your Steam wishlist."},
    {"id": "steam_web", "label": "Steam Web API key (optional)", "tool": "Steam VS Keys", "cfg": "steam_web_key",
     "secret": True, "optional": True, "url": "https://steamcommunity.com/dev/apikey", "button": "Get a free key",
     "hint": "Only needed if the Random pick can't read your library by itself. On that page any domain name will do "
             "(for example localhost)."},
    {"id": "discord", "label": "Discord bot token", "tool": "Discord scraper", "cfg": "discord_token", "secret": True,
     "url": "https://discord.com/developers/applications", "button": "Get a free token",
     "hint": "Developer Portal > New Application > Bot > Reset Token. The bot doesn't need to join any server."},
    {"id": "giphy", "label": "Giphy API key (optional)", "tool": "Silly (Random GIF)", "cfg": "giphy_key", "secret": True,
     "optional": True, "url": "https://developers.giphy.com/dashboard/?create=true", "button": "Get a free key",
     "hint": "Lets Random GIF search the Giphy library. Create an app on the Giphy developer page and copy its key."},
    {"id": "klipy", "label": "Klipy API key (optional)", "tool": "Silly (Random GIF)", "cfg": "klipy_key", "secret": True,
     "optional": True, "url": "https://partner.klipy.com/api-keys", "button": "Get a free key",
     "hint": "Lets Random GIF search the Klipy library. Sign up on the Klipy partner page and copy your API key."},
    {"id": "virustotal", "label": "VirusTotal API key (optional)", "tool": "Malware Checker", "cfg": "virustotal_key",
     "secret": True, "optional": True, "url": "https://www.virustotal.com/gui/join-us", "button": "Get a free key",
     "hint": "Lets the Malware Checker ask VirusTotal about a file's fingerprint. Sign up, then open your profile > "
             "API key. Only the fingerprint is sent, never the file."},
    {"id": "elevenlabs", "label": "ElevenLabs API key (optional)", "tool": "Mic tools", "cfg": "elevenlabs_key",
     "secret": True, "optional": True, "url": "https://elevenlabs.io/app/settings/api-keys", "button": "Get a free key",
     "hint": "Unlocks character voices on the Voice changer tab. The free plan includes the API; sign up, then open "
             "Developers > API Keys."},
    {"id": "curseforge", "label": "CurseForge API key (optional)", "tool": "Mod manager", "cfg": "curseforge_key",
     "secret": True, "optional": True, "url": "https://console.curseforge.com/", "button": "Get a free key",
     "hint": "Lets the Mod manager install Minecraft modpacks exported from CurseForge. Sign in on the CurseForge "
             "console, then open API keys."},
    {"id": "nexus", "label": "Nexus Mods API key (optional)", "tool": "Mod manager", "cfg": "nexus_key",
     "secret": True, "optional": True, "url": "https://www.nexusmods.com/settings/api-keys", "button": "Open Nexus Mods",
     "hint": "Lets the Mod manager install Stardew Valley and Palworld mods from the Mod Manager Download button. Log in on Nexus "
             "Mods, then scroll to Personal API Key at the bottom of that page."},
    {"id": "igdb_id", "label": "IGDB (Twitch) Client ID (optional)", "tool": "EmuTool", "cfg": "igdb_client_id",
     "secret": False, "optional": True, "url": "https://dev.twitch.tv/console/apps", "button": "Get a free ID",
     "hint": "Lets EmuTool look games up on IGDB when no other cover is found. Register an app on the Twitch developer "
             "console (OAuth Redirect URL: http://localhost, category: Application Integration), then copy its Client ID."},
    {"id": "igdb_secret", "label": "IGDB (Twitch) Client Secret (optional)", "tool": "EmuTool", "cfg": "igdb_client_secret",
     "secret": True, "optional": True, "url": "https://dev.twitch.tv/console/apps", "button": "Open the console",
     "hint": "On the same page: Manage > New Secret. Needs the Client ID above."},
    {"id": "fakeyou", "label": "FakeYou API token (optional)", "tool": "Mic tools", "cfg": "fakeyou_key",
     "secret": True, "optional": True, "url": "https://fakeyou.com/", "button": "Open FakeYou",
     "hint": "Unlocks the FakeYou character voices (type a line, hear it). Log in on FakeYou and paste your API token "
             "from your account settings."},
]


# ================================================================ saved values
def value_of(key):
    return str(load_config().get(key["cfg"], "") or "").strip()


def adult_on():
    from toolbox_app import system
    return bool(system.get_setting("adult_content", False))


def active_keys():
    """The keys that may be shown: the 18+ ones only while 'Show 18+ tools' is on."""
    show_adult = adult_on()
    return [k for k in KEYS if show_adult or not k.get("adult")]


def adult_keys():
    return [k for k in KEYS if k.get("adult")]


def missing(keys=None):
    """The (shown) keys that have nothing filled in."""
    cfg = load_config()
    return [k for k in (active_keys() if keys is None else keys)
            if not k.get("optional") and not str(cfg.get(k["cfg"], "") or "").strip()]


def tools_without(keys):
    """Names of the tools (once each, in order) that those keys belong to."""
    out = []
    for k in keys:
        if k["tool"] not in out:
            out.append(k["tool"])
    return out


def prompt_done():
    return bool(load_config().get(DONE_KEY))


def mark_done():
    save_config({DONE_KEY: True})


def should_prompt():
    """First start (or after clearing the data) and at least one slot is still empty.
    (TOOLBOX_NO_KEYS_WINDOW is for the automatic tests, which don't want a window popping up.)"""
    if os.environ.get("TOOLBOX_NO_KEYS_WINDOW"):
        return False
    return not prompt_done() and bool(missing())


def warning_text(keys):
    tools = tools_without(keys)
    return (f"These slots are still empty:\n\n  • " + "\n  • ".join(k["label"] for k in keys) +
            f"\n\n{' and '.join(tools) if len(tools) <= 2 else ', '.join(tools)} won't work properly until "
            f"{'they are' if len(keys) > 1 else 'it is'} filled in. You can add {'them' if len(keys) > 1 else 'it'} "
            f"later in Settings > Your data (or inside the tool itself).")


# ================================================================ widgets
class EyeButton(tk.Canvas):
    """The little eye that shows / hides a key (like the one on password fields)."""

    def __init__(self, parent, command):
        super().__init__(parent, width=30, height=24, highlightthickness=0, bd=0, cursor="hand2")
        self.command = command
        self.shown = False
        self.fg, self.hover = "#888888", "#444444"
        self._over = False
        self.bind("<Button-1>", lambda e: self.toggle())
        self.bind("<Enter>", lambda e: self._set_over(True))
        self.bind("<Leave>", lambda e: self._set_over(False))
        self.draw()

    def _set_over(self, on):
        self._over = on
        self.draw()

    def recolor(self, pal):
        self.fg, self.hover = pal["muted"], pal["fg"]
        self.configure(bg=pal["bg"])             # (a card paints over this with its own colour)
        self.draw()

    def toggle(self):
        self.shown = not self.shown
        self.draw()
        self.command(self.shown)

    def draw(self):
        self.delete("all")
        col = self.hover if self._over else self.fg
        cx, cy = 15, 12
        self.create_oval(cx - 10, cy - 5, cx + 10, cy + 5, outline=col, width=2)
        self.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=col, outline=col)
        if not self.shown:
            self.create_line(cx - 9, cy + 8, cx + 9, cy - 8, fill=col, width=2)


class KeyRow(tk.Frame):
    """One line: name, the box (hidden like a password until the eye is pressed), and a button that opens the page where
    the key is made - which goes away once something is filled in."""

    def __init__(self, parent, key, on_change=None, wrap=440, attention=False):
        super().__init__(parent)
        self.key, self.on_change = key, on_change
        self._save_id = None
        self.columnconfigure(0, weight=1)
        head = tk.Frame(self)
        head.grid(row=0, column=0, columnspan=3, sticky="ew")
        tk.Label(head, text=key["label"], anchor="w", font=("Segoe UI", 10, "bold")).pack(side="left")
        tk.Label(head, text="for " + key["tool"], anchor="w", fg="#666666", font=("Segoe UI", 9)).pack(
            side="left", padx=(8, 0))
        self.var = tk.StringVar(value=value_of(key))
        self.entry = tk.Entry(self, textvariable=self.var, font=("Segoe UI", 10), width=28,
                              show="\u2022" if key["secret"] else "")
        self.entry.grid(row=1, column=0, sticky="ew", pady=(3, 0), ipady=3)
        self.eye = None
        if key["secret"]:
            self.eye = EyeButton(self, self._reveal)
            self.eye.grid(row=1, column=1, padx=(6, 0), pady=(3, 0))
        self.get_btn = tk.Button(self, text=key["button"], font=("Segoe UI", 9), padx=8, command=self.open_page)
        self.get_btn.grid(row=1, column=2, sticky="e", padx=(6, 0), pady=(3, 0))
        tk.Label(self, text=key["hint"], anchor="w", justify="left", fg="#666666", font=("Segoe UI", 8),
                 wraplength=wrap).grid(row=2, column=0, columnspan=3, sticky="w", pady=(2, 0))
        self.var.trace_add("write", lambda *a: self._changed())
        self._show_get_button()
        if attention == "always" or (attention and not key.get("optional")):
            keyhint.watch(self.entry, self.var)         # an empty box gets a thick red (or yellow) outline

    def _reveal(self, shown):
        self.entry.configure(show="" if shown else "•")

    def open_page(self):
        webbrowser.open(self.key["url"])

    def _show_get_button(self):
        if self.var.get().strip():
            self.get_btn.grid_remove()
        else:
            self.get_btn.grid()

    def _changed(self):
        text = self.var.get()
        if self.key["id"] == "r34_key" and ("api_key=" in text or "user_id=" in text):
            self.after_idle(lambda: self._split_pasted(text))
            return
        self._show_get_button()
        if self._save_id is not None:
            self.after_cancel(self._save_id)
        self._save_id = self.after(SAVE_DELAY_MS, self.save)

    def _split_pasted(self, text):
        """A pasted '&api_key=...&user_id=...' line: the key stays here and the user ID goes to its own box."""
        from toolbox_app.tools.r34 import parse_credentials
        uid, key = parse_credentials(text)
        if key:
            self.var.set(key)
            if uid and self.on_change:
                self.on_change("r34_user", uid)

    def set_value(self, text):
        self.var.set(text)
        self.save()

    def save(self):
        self._save_id = None
        try:
            save_config({self.key["cfg"]: self.var.get().strip()})
        except Exception:  # noqa: BLE001
            return
        if self.on_change:
            self.on_change(self.key["id"], self.var.get().strip())

    def filled(self):
        return bool(self.var.get().strip())

    def flush(self):
        """Save right now (the window is closing)."""
        if self._save_id is not None:
            self.after_cancel(self._save_id)
        self.save()


def build_rows(parent, wrap=440, keys=None, attention=False):
    """The rows in one frame (the keys that may be shown, or the given ones). Returns (frame, {key id: row}).
    A pasted Rule 34 line fills the user ID row too."""
    frame = tk.Frame(parent)
    rows = {}

    def changed(key_id, value):
        if key_id == "r34_user" and rows.get("r34_user") is not None and rows["r34_user"].var.get() != value:
            rows["r34_user"].set_value(value)
    for k in (active_keys() if keys is None else keys):
        row = KeyRow(frame, k, on_change=changed, wrap=wrap, attention=attention)
        row.pack(fill="x", pady=(0, 10))
        rows[k["id"]] = row
    return frame, rows


# ================================================================ the first-start window
class KeysWindow:
    """Asks for the keys once (skippable, with a warning about what won't work).
    The normal window (first start / cleared data) lists the keys that may be shown; with keys=adult_keys() it is the
    smaller popup that appears when the 18+ switch is turned on (that one doesn't touch the first-start flag)."""

    def __init__(self, launcher, keys=None, parent=None, title=None, intro=None, on_close=None):
        self.app = launcher
        self.on_close = on_close
        self.main = keys is None
        keys = active_keys() if keys is None else list(keys)
        root = parent or launcher.root
        dlg = self.dlg = tk.Toplevel(root)
        dlg.title("Set up your keys")
        dlg.transient(root)
        dlg.resizable(False, True)
        body = tk.Frame(dlg)
        body.pack(padx=24, pady=(18, 8))
        tk.Label(body, text=title or "A few tools need your own free keys", font=("Segoe UI", 15, "bold"),
                 anchor="w").pack(fill="x")
        tk.Label(body, text=intro or "Some websites only let people use their service with a key. They are free and only "
                            "take a minute: press the button next to a slot, copy the key from the page that opens and "
                            "paste it in. Your keys are saved on this computer only. You can fill them in later at any "
                            "time in Settings > Your data.", font=("Segoe UI", 9), fg="#666666", anchor="w",
                 justify="left", wraplength=520).pack(fill="x", pady=(4, 12))
        foot = tk.Frame(dlg)                                     # (packed first so the buttons always stay in view)
        foot.pack(side="bottom", fill="x", padx=24, pady=(4, 18))
        from toolbox_app.scroll import ScrollFrame
        self.scroller = ScrollFrame(dlg)                         # a long list of keys scrolls (wheel, scrollbar) instead of running off the screen
        self.scroller.pack(side="top", fill="both", expand=True, padx=(24, 12))
        self.rows_frame, self.rows = build_rows(self.scroller.inner, wrap=480, keys=keys, attention=True)
        self.rows_frame.pack(fill="x", padx=(0, 12))
        self.done_btn = tk.Button(foot, text="Done", width=12, font=("Segoe UI", 10, "bold"), command=self.finish)
        self.done_btn.pack(side="right")
        self.skip_btn = tk.Button(foot, text="Skip for now", width=12, command=self.skip)
        self.skip_btn.pack(side="right", padx=(0, 8))
        dlg.protocol("WM_DELETE_WINDOW", self.skip)
        dlg.bind("<Escape>", lambda e: self.skip())
        launcher.apply_theme(dlg)
        self.scroller.fit_dialog(dlg)
        w, h = dlg.winfo_reqwidth(), dlg.winfo_reqheight()
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        x = root.winfo_rootx() + max(0, (root.winfo_width() - w) // 2)
        y = root.winfo_rooty() + max(0, (root.winfo_height() - h) // 3)
        dlg.geometry(f"+{min(max(x, 0), max(0, sw - w - 10))}+{min(max(y, 0), max(0, sh - h - 60))}")
        dlg.minsize(w, min(h, 320))
        try:
            dlg.lift()
            dlg.focus_force()
        except tk.TclError:
            pass

    def empty_keys(self):
        return [k for k in KEYS if k["id"] in self.rows and not k.get("optional") and not self.rows[k["id"]].filled()]

    def _close(self):
        for row in self.rows.values():
            row.flush()
        if self.main:
            mark_done()
        try:
            self.dlg.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()

    def finish(self):
        self._leave()

    def skip(self):
        self._leave()

    def _leave(self):
        empty = self.empty_keys()
        if empty and not messagebox.askyesno("Some slots are empty", warning_text(empty) + "\n\nContinue anyway?",
                                             icon="warning", default="no", parent=self.dlg):
            return
        self._close()

    def alive(self):
        try:
            return bool(self.dlg.winfo_exists())
        except tk.TclError:
            return False
