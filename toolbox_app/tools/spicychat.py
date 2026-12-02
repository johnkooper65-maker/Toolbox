"""SpicyChat (a hidden tool, opened with its own code): spicychat.ai inside Toolbox, in a built-in browser.

The page is shown by the Microsoft Edge WebView2 engine (through the `tkwry` library), so the site works like it does in Edge.
Everything the site remembers (the login, the cookies) is kept in Toolbox's own folder (DATA_DIR/spicychat_web), never in the
person's normal browser. The tool has back / forward / reload / home, an address bar, "Open in my browser" and "Log out and clear".
When the engine cannot start (no WebView2 runtime, or a copy of Toolbox without the library) the tool says so and offers the site
in the normal browser instead. The library is imported only when the tab is first shown, so nothing else depends on it."""
import sys
import tkinter as tk
import urllib.parse
import webbrowser
from tkinter import messagebox

from toolbox_app import core
from toolbox_app.core import BaseTool

HOME = "https://spicychat.ai/"
RUNTIME_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"
SEARCH_URL = "https://duckduckgo.com/?q="
PROFILE_FOLDER = "spicychat_web"
ALLOWED_PREFIXES = ("https://", "http://", "about:blank")


def clean_address(text):
    """What the address bar's text means: a web address to load ('' when it can't be used)."""
    text = " ".join(str(text or "").split())
    if not text:
        return HOME
    low = text.lower()
    if low.startswith("about:blank"):
        return "about:blank"
    if "://" in low or low.startswith(("javascript:", "data:", "file:", "mailto:", "blob:", "vbscript:")):
        return text if low.startswith(("https://", "http://")) and " " not in text else ""
    host = text.split("/")[0].split("?")[0]
    if " " not in text and "." in host and not host.startswith(".") and not host.endswith("."):
        return "https://" + text
    return SEARCH_URL + urllib.parse.quote_plus(text)


def allowed(url):
    return str(url or "").lower().startswith(ALLOWED_PREFIXES)


class SpicyChatTab(tk.Frame):
    open_browser = staticmethod(webbrowser.open)
    confirm = staticmethod(lambda parent, title, text: messagebox.askyesno(title, text, parent=parent))
    inform = staticmethod(lambda parent, title, text: messagebox.showinfo(title, text, parent=parent))

    def __init__(self, parent):
        super().__init__(parent)
        self.web = None
        self.session = None
        self.failed = ""
        self.started = False
        self.title_text = ""
        self.address_var = tk.StringVar(value=HOME)
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(8, 4))
        self.back_btn = tk.Button(bar, text="◀", width=3, command=self.go_back, state="disabled")
        self.forward_btn = tk.Button(bar, text="▶", width=3, command=self.go_forward, state="disabled")
        self.reload_btn = tk.Button(bar, text="⟳", width=3, command=self.reload)
        self.home_btn = tk.Button(bar, text="Home", command=self.go_home)
        for w in (self.back_btn, self.forward_btn, self.reload_btn, self.home_btn):
            w.pack(side="left", padx=(0, 3))
        self.entry = tk.Entry(bar, textvariable=self.address_var, font=("Segoe UI", 10))
        self.entry.pack(side="left", fill="x", expand=True, padx=(6, 6), ipady=3)
        self.entry.bind("<Return>", lambda e: self.go_typed())
        self.go_btn = tk.Button(bar, text="Go", command=self.go_typed)
        self.go_btn.pack(side="left")
        self.ext_btn = tk.Button(bar, text="Open in my browser", command=self.open_external)
        self.ext_btn.pack(side="left", padx=(8, 0))
        self.logout_btn = tk.Button(bar, text="Log out and clear", command=self.log_out)
        self.logout_btn.pack(side="left", padx=(6, 0))
        self.status = tk.Label(self, text="", anchor="w", fg="#888888")
        self.status.pack(fill="x", padx=10)
        self.view = tk.Frame(self, bg="#000000", height=420)
        self.view.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        self.fail_box = None

    # ------------------------------------------------------------------ starting the browser
    def profile_dir(self):
        return str(core.DATA_DIR / PROFILE_FOLDER)

    def start(self):
        """Create the browser (once, when the tab is first shown)."""
        if self.started:
            return
        self.started = True
        try:
            import tkwry
            self._deny = tkwry.NewWindowResponse.Deny
            self.session = tkwry.WebSession(data_directory=self.profile_dir())
            self.host = tk.Frame(self.view, bg="#000000")      # the browser is a window inside this frame
            self.web = tkwry.WebView(
                self.host, url=HOME, session=self.session, clipboard=True, hotkeys_zoom=True,
                navigation_policy=self._policy, on_new_window=self._new_window, on_page_load=self._page_load,
                on_title_changed=self._title, on_creation_failed=lambda err: self.after(0, self._fail, str(err)))
            self.web.pack(fill="both", expand=True)          # packs the host frame and starts the native view
        except Exception as e:                           # library missing, or no WebView2 on this PC
            self._fail(str(e) or e.__class__.__name__)
            return
        self.status.config(text="Loading SpicyChat...")

    def _fail(self, why):
        if self.failed:
            return
        self.failed = why
        for w in self.view.winfo_children():
            try:
                w.destroy()
            except tk.TclError:
                pass
        self.web = None
        box = tk.Frame(self.view)
        box.pack(expand=True)
        self.fail_box = box
        win = sys.platform == "win32"
        tk.Label(box, justify="left", wraplength=560, text=(
            "The built-in browser could not start here.\n\n"
            + ("It needs the Microsoft Edge WebView2 runtime. Windows 11 and up-to-date Windows 10 have it already; "
               "if yours doesn't, install it with the button below and open this tab again.\n\n" if win else "")
            + "Reason: " + why[:300])).pack(pady=(10, 8))
        tk.Button(box, text="Open SpicyChat in my browser", command=self.open_external).pack(pady=2)
        if win:
            tk.Button(box, text="Get the WebView2 runtime", command=lambda: self.open_browser(RUNTIME_URL)).pack(pady=2)
        for b in (self.back_btn, self.forward_btn, self.reload_btn, self.home_btn, self.go_btn, self.logout_btn):
            b.config(state="disabled")
        self.status.config(text="")
        try:
            from toolbox_app import theme
            if theme.LAST_PAL:
                theme.apply_theme_tree(box, theme.LAST_PAL)
        except Exception:
            pass

    # ------------------------------------------------------------------ what the page tells us
    def _policy(self, event):
        return True if not getattr(event, "is_main_frame", True) else allowed(getattr(event, "url", ""))

    def _new_window(self, event):
        """Links that want a new window open in this browser instead (the handler must answer at once)."""
        url = getattr(event, "url", "")
        if allowed(url):
            self.after(0, self.go, url)
        return self._deny

    def _page_load(self, event, url):
        self.after(0, self._loaded, url)

    def _loaded(self, url=None):
        if self.web is None:
            return
        try:
            now = url or self.web.url
            if now and now != "about:blank" and self.focus_get() is not self.entry:
                self.address_var.set(now)
            self.back_btn.config(state="normal" if self.web.can_go_back() else "disabled")
            self.forward_btn.config(state="normal" if self.web.can_go_forward() else "disabled")
        except Exception:
            pass
        self.status.config(text=self.title_text)

    def _title(self, title):
        self.title_text = str(title or "")[:120]
        self.after(0, lambda: self.status.config(text=self.title_text) if self.web is not None else None)

    # ------------------------------------------------------------------ the buttons
    def _ready(self):
        return self.web is not None and not self.failed

    def go(self, url):
        if self._ready() and allowed(url):
            self.address_var.set(url)
            self.web.load_url(url)
            return True
        return False

    def go_typed(self):
        url = clean_address(self.address_var.get())
        if not url:
            self.status.config(text="That is not a web address (only http and https pages open here).")
            return False
        return self.go(url)

    def go_home(self):
        return self.go(HOME)

    def go_back(self):
        if self._ready():
            try:
                self.web.go_back()
            except Exception:
                pass

    def go_forward(self):
        if self._ready():
            try:
                self.web.go_forward()
            except Exception:
                pass

    def reload(self):
        if self._ready():
            self.web.reload()

    def open_external(self):
        url = HOME
        if self._ready():
            try:
                now = self.web.url
                if now and allowed(now) and now != "about:blank":
                    url = now
            except Exception:
                pass
        self.open_browser(url)

    def log_out(self):
        if not self._ready():
            return False
        if not type(self).confirm(self.winfo_toplevel(), "Log out",
                                  "Log out of SpicyChat here and delete what the built-in browser saved (logins, cookies, cache)? "
                                  "Your normal browser is not touched."):
            return False
        try:
            self.web.clear_all_browsing_data()
        except Exception as e:
            self.status.config(text="Could not clear it: " + str(e)[:150])
            return False
        self.go_home()
        self.status.config(text="Logged out. What the browser saved here is deleted.")
        return True

    def destroy(self):
        try:
            if self.session is not None:
                self.session.close()
        except Exception:
            pass
        self.web = None
        super().destroy()


class SpicyChatTool(BaseTool):
    """The hidden SpicyChat tool: the browser fills the window. It is built when the tool is opened."""
    TITLE = "SpicyChat"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.browser = SpicyChatTab(self.body)
        self.browser.pack(fill="both", expand=True)
        self.after(150, self._start)

    def _start(self):
        if self.alive and self.browser.winfo_exists():
            self.browser.start()