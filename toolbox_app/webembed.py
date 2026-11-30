"""A web page inside a Toolbox window (used to play textadventures.co.uk games in the story reader).

Tk can't show a web page by itself. So Toolbox starts a small helper of itself ("Toolbox.exe --webview <address>") that
shows the page with Windows' own web control (WebView2, through pywebview), finds that helper's window by its title and
moves it into the tool's frame, so it looks and behaves like part of the tool. The helper closes with the tool, and when
anything of this isn't possible (not Windows, no pywebview in this build, the helper doesn't show up) the page is opened
in the person's own browser instead and the tool says so.

Everything that touches Windows is in `WinApi` so the tests drive the rest with a stand-in."""
import os
import subprocess
import sys
import time
import webbrowser

IS_WIN = sys.platform.startswith("win")
FIND_SECONDS = 25                                   # how long the helper gets to show its window
TITLE_PREFIX = "ToolboxWeb-"


def helper_available():
    """True when this build can show a page inside a window (Windows with pywebview)."""
    if not IS_WIN:
        return False
    try:
        import webview  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def helper_command(url, token, parent_pid=None):
    """The command line that starts the helper (the packaged Toolbox itself, or main.py when run from source)."""
    base = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")]
    return base + ["--webview", url, "--title", TITLE_PREFIX + token, "--parent", str(parent_pid or os.getpid())]


def _arg(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else ""


def run_view(argv):
    """The helper process: show one page until its window is closed or the Toolbox that started it is gone."""
    url, title = _arg(argv, "--webview"), _arg(argv, "--title") or "Toolbox"
    if not url.lower().startswith(("http://", "https://")):
        return 2
    try:
        import webview
    except Exception:  # noqa: BLE001
        return 3
    window = webview.create_window(title, url, width=960, height=720)

    def watch_parent():
        try:
            pid = int(_arg(argv, "--parent") or 0)
            import psutil
            while pid and psutil.pid_exists(pid):
                time.sleep(1.0)
            window.destroy()
        except Exception:  # noqa: BLE001 - without the check the window just stays until it is closed
            pass
    webview.start(watch_parent)
    return 0


class WinApi:
    """The few Windows calls: find a top-level window by title, make it a child of a frame, size it, close it."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.u = ctypes.windll.user32
        self.u.FindWindowW.restype = wintypes.HWND
        self.u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        self.u.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
        self.u.MoveWindow.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]
        self.u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        self.u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        self.u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self.u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]

    def find(self, title):
        return self.u.FindWindowW(None, title) or 0

    def attach(self, hwnd, parent):
        style = self.u.GetWindowLongW(hwnd, -16)                                    # GWL_STYLE
        style &= ~(0x00C00000 | 0x00040000 | 0x00080000 | 0x00020000 | 0x00010000 | 0x80000000)   # caption, frame, menu, min, max, popup
        self.u.SetWindowLongW(hwnd, -16, style | 0x40000000 | 0x10000000)           # child + visible
        self.u.SetParent(hwnd, parent)
        self.u.ShowWindow(hwnd, 5)

    def move(self, hwnd, width, height):
        self.u.MoveWindow(hwnd, 0, 0, max(1, int(width)), max(1, int(height)), True)

    def close(self, hwnd):
        self.u.PostMessageW(hwnd, 0x0010, 0, 0)                                      # WM_CLOSE


class EmbeddedWeb:
    """Shows `url` inside `frame` (a Tk frame). `poll()` is called every few hundred milliseconds (the tool's timer) until
    it returns False. `state` tells what happened: "starting", "shown", "browser" (opened in the person's browser instead),
    "closed"."""

    def __init__(self, frame, url, api=None, spawn=subprocess.Popen, clock=time.time, available=None, opener=webbrowser.open):
        self.frame, self.url, self.clock, self.opener = frame, url, clock, opener
        self.token = f"{os.getpid()}-{int(clock() * 1000) % 10 ** 8}"
        self.api = api
        self.proc = None
        self.hwnd = 0
        self.state = "starting"
        self.message = ""
        self.started = clock()
        ok = helper_available() if available is None else available
        if not ok:
            self._fallback("This copy of Toolbox can't show web pages inside its windows, so the game opened in your browser.")
            return
        try:
            self.api = self.api or WinApi()
            self.proc = spawn(helper_command(url, self.token), close_fds=True,
                              creationflags=0x08000000 if IS_WIN else 0)
        except Exception:  # noqa: BLE001
            self._fallback("The game window could not be started, so it opened in your browser.")

    def _fallback(self, message):
        self.state, self.message = "browser", message
        try:
            self.opener(self.url)
        except Exception:  # noqa: BLE001
            self.message = message + " (Your browser could not be opened either.)"

    def poll(self):
        if self.state in ("browser", "closed"):
            return False
        if self.proc is not None and self.proc.poll() is not None and not self.hwnd:
            self._fallback("The game window closed before it was shown, so it opened in your browser.")
            return False
        if not self.hwnd:
            hwnd = self.api.find(TITLE_PREFIX + self.token)
            if hwnd:
                self.hwnd = hwnd
                self.api.attach(hwnd, self.frame.winfo_id())
                self.state = "shown"
                self.resize()
            elif self.clock() - self.started > FIND_SECONDS:
                self.stop()
                self._fallback("The game window didn't appear in time, so it opened in your browser.")
                return False
        return True

    def resize(self):
        if self.hwnd:
            self.api.move(self.hwnd, self.frame.winfo_width(), self.frame.winfo_height())

    def stop(self):
        if self.hwnd:
            try:
                self.api.close(self.hwnd)
            except Exception:  # noqa: BLE001
                pass
        if self.proc is not None:
            try:
                self.proc.terminate()
            except Exception:  # noqa: BLE001
                pass
        self.hwnd = 0
        if self.state != "browser":
            self.state = "closed"
