"""Keeps an eye on the Temp Mail inbox in the background so a notification can arrive while another tool (or the
menu) is on screen. It only runs while notifications are switched on and an address exists, and it checks every
30 seconds from a helper thread. The Temp Mail tool does its own (faster) checks while it is open; both feed
mailstate.observe(), which makes sure an e-mail is only announced once."""
import queue
import threading

from toolbox_app import mailstate, notify
from toolbox_app.core import load_config

WATCH_MS = 30_000
RESULT_MS = 700


class Watcher:
    def __init__(self, root, on_change=None, client_factory=None):
        self.root = root
        self.on_change = on_change
        self.client_factory = client_factory       # tests: fn(saved dict) -> object with list_messages()
        self.results = queue.Queue()
        self.busy = False
        self._timer = None
        self._poller = None
        self.running = False

    # ---- start / stop (called when the notification switch changes and at start-up)
    def sync(self):
        """Start or stop watching to match the notification switch."""
        if notify.enabled() and not self.running:
            self.running = True
            self._schedule(2000)
            self._poll_results()
        elif not notify.enabled() and self.running:
            self.stop()

    def stop(self):
        self.running = False
        for job in (self._timer, self._poller):
            try:
                if job:
                    self.root.after_cancel(job)
            except Exception:       # noqa: BLE001
                pass
        self._timer = self._poller = None

    def _schedule(self, ms):
        try:
            self._timer = self.root.after(ms, self._tick)
        except Exception:           # noqa: BLE001
            self._timer = None

    # ---- one round
    def _tick(self):
        self._timer = None
        if not self.running:
            return
        if not notify.enabled():
            self.stop()
            return
        self.check_now()
        self._schedule(WATCH_MS)

    def check_now(self):
        saved = load_config().get("tempmail")
        if self.busy or not isinstance(saved, dict) or not saved.get("address") or not saved.get("password"):
            return False
        self.busy = True
        threading.Thread(target=self._work, args=(dict(saved),), daemon=True).start()
        return True

    def _work(self, saved):
        try:
            if self.client_factory:
                client = self.client_factory(saved)
            else:
                from toolbox_app.tools.tempmail import PROVIDERS, MailClient
                if saved.get("provider") not in dict(PROVIDERS):
                    return
                client = MailClient(saved["provider"], saved["address"], saved["password"], saved.get("id"))
            self.results.put((saved["address"], client.list_messages()))
        except Exception:           # noqa: BLE001 - offline, expired address...: try again next time
            pass
        finally:
            self.busy = False

    def _poll_results(self):
        if not self.running:
            return
        changed = False
        while True:
            try:
                address, items = self.results.get_nowait()
            except queue.Empty:
                break
            current = load_config().get("tempmail")
            if isinstance(current, dict) and current.get("address") == address:      # not an address that was replaced
                if mailstate.observe(address, items):
                    changed = True
        if changed and self.on_change:
            self.on_change()
        try:
            self._poller = self.root.after(RESULT_MS, self._poll_results)
        except Exception:           # noqa: BLE001
            self._poller = None
