"""A small built-in browser (Microsoft Edge WebView2, through the `tkwry` library) that a tool can put in a frame: load a page, go back and forward,
reload, and be told when the address or the title changes. Everything the sites remember is kept in a folder of the Toolbox's own, never in the
person's normal browser. When the engine cannot start (no WebView2 runtime, or a copy of Toolbox without the library) the panel says so and
offers the page in the normal browser instead. The library is imported only when the panel is started, so nothing else depends on it."""
import sys
import tkinter as tk
import webbrowser

RUNTIME_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"
ALLOWED_PREFIXES = ("https://", "http://", "about:blank")
_SESSIONS = {}                                       # data folder -> the tkwry session (one per folder for the whole run)


def allowed(url):
    return str(url or "").lower().startswith(ALLOWED_PREFIXES)


def session_for(folder):
    """The (one) web session that keeps its data in `folder`."""
    import tkwry
    if folder not in _SESSIONS:
        _SESSIONS[folder] = tkwry.WebSession(data_directory=folder)
    return _SESSIONS[folder]


def close_sessions():
    for s in list(_SESSIONS.values()):
        try:
            s.close()
        except Exception:                                        # noqa: BLE001
            pass
    _SESSIONS.clear()


class WebPanel(tk.Frame):
    """The browser. `on_url(url)` and `on_title(title)` are called (on the Tk thread) when the page changes."""
    open_browser = staticmethod(webbrowser.open)

    def __init__(self, parent, profile_dir, home, on_url=None, on_title=None, height=420):
        super().__init__(parent, bg="#000000", height=height)
        self.profile_dir = profile_dir
        self.home = home
        self.on_url, self.on_title = on_url, on_title
        self.web = None
        self.failed = ""
        self.started = False
        self.title_text = ""
        self.fail_box = None
        self.pack_propagate(False)

    # ------------------------------------------------------------------ starting
    def start(self, url=None):
        """Create the browser (once)."""
        if self.started:
            return
        self.started = True
        url = url or self.home
        try:
            import tkwry
            self._deny = tkwry.NewWindowResponse.Deny
            session = session_for(self.profile_dir)
            self.host = tk.Frame(self, bg="#000000")               # the browser is a window inside this frame
            self.web = tkwry.WebView(
                self.host, url=url, session=session, clipboard=True, hotkeys_zoom=True,
                navigation_policy=self._policy, on_new_window=self._new_window, on_page_load=self._page_load,
                on_title_changed=self._title, on_creation_failed=lambda err: self.after(0, self._fail, str(err)))
            self.web.pack(fill="both", expand=True)
        except Exception as e:                                     # noqa: BLE001 - library missing, or no WebView2 on this PC
            self._fail(str(e) or e.__class__.__name__)

    def _fail(self, why):
        if self.failed:
            return
        self.failed = why or "unknown reason"
        for w in self.winfo_children():
            try:
                w.destroy()
            except tk.TclError:
                pass
        self.web = None
        box = tk.Frame(self)
        box.place(relx=0.5, rely=0.5, anchor="center")
        self.fail_box = box
        win = sys.platform == "win32"
        tk.Label(box, justify="left", wraplength=560, text=(
            "The built-in browser could not start here.\n\n"
            + ("It needs the Microsoft Edge WebView2 runtime. Windows 11 and up-to-date Windows 10 have it already; "
               "if yours doesn't, install it with the button below and open this wiki again.\n\n" if win else "")
            + "Reason: " + self.failed[:300])).pack(pady=(10, 8))
        tk.Button(box, text="Open this page in my browser", command=self.open_external).pack(pady=2)
        if win:
            tk.Button(box, text="Get the WebView2 runtime", command=lambda: type(self).open_browser(RUNTIME_URL)).pack(pady=2)
        try:
            from toolbox_app import theme
            if theme.LAST_PAL:
                theme.apply_theme_tree(box, theme.LAST_PAL)
        except Exception:                                          # noqa: BLE001
            pass
        self._tell()

    # ------------------------------------------------------------------ what the page tells us
    def _policy(self, event):
        return True if not getattr(event, "is_main_frame", True) else allowed(getattr(event, "url", ""))

    def _new_window(self, event):
        """Links that want a new window open in this browser instead (the handler must answer at once)."""
        url = getattr(event, "url", "")
        if allowed(url):
            self.after(0, self.load, url)
        return self._deny

    def _page_load(self, event, url):
        self.after(0, self._tell, url)

    def _title(self, title):
        self.title_text = str(title or "")[:150]
        self.after(0, self._tell_title)

    def _tell(self, url=None):
        if self.on_url is not None:
            try:
                self.on_url(url or self.url)
            except tk.TclError:
                pass

    def _tell_title(self):
        if self.on_title is not None and self.winfo_exists():
            try:
                self.on_title(self.title_text)
            except tk.TclError:
                pass

    # ------------------------------------------------------------------ the buttons
    @property
    def ok(self):
        return self.web is not None and not self.failed

    @property
    def url(self):
        if self.ok:
            try:
                return self.web.url or ""
            except Exception:                                      # noqa: BLE001
                return ""
        return ""

    def can_back(self):
        try:
            return self.ok and bool(self.web.can_go_back())
        except Exception:                                          # noqa: BLE001
            return False

    def can_forward(self):
        try:
            return self.ok and bool(self.web.can_go_forward())
        except Exception:                                          # noqa: BLE001
            return False

    def load(self, url):
        if self.ok and allowed(url):
            self.web.load_url(url)
            return True
        return False

    def back(self):
        if self.ok:
            try:
                self.web.go_back()
            except Exception:                                      # noqa: BLE001
                pass

    def forward(self):
        if self.ok:
            try:
                self.web.go_forward()
            except Exception:                                      # noqa: BLE001
                pass

    def reload(self):
        if self.ok:
            try:
                self.web.reload()
            except Exception:                                      # noqa: BLE001
                pass

    def open_external(self, url=None):
        now = url or self.url
        type(self).open_browser(now if allowed(now) and now != "about:blank" else self.home)

    def clear_data(self):
        if not self.ok:
            return False
        try:
            self.web.clear_all_browsing_data()
        except Exception:                                          # noqa: BLE001
            return False
        return True
