"""The little local server the browser extension talks to.

It listens on 127.0.0.1 only, is off until the person turns it on (Browser extension tool), and every request except the
pairing needs the token that pairing handed out. A web page cannot use it: requests must carry the token in a header
(which makes the browser ask first), and only the extension's own origin (chrome-extension:// or moz-extension://) is
answered. Pairing needs a short code that is shown only inside Toolbox and is valid for two minutes."""
import hmac
import json
import os
import re
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from toolbox_app import system

PORTS = (47615, 47616, 47617, 47618, 47619)
MAX_BODY = 8192
MAX_BODY_COOKIES = 96 * 1024
PAIR_SECONDS = 300
LL_WAIT_SECONDS = 600
LOG_KEEP = 30
PAIR_TRIES = 6
ORIGIN_OK = re.compile(r"^(chrome-extension|moz-extension|extension)://[A-Za-z0-9._-]+$")


CURRENT = None          # the running Toolbox's bridge (the Browser extension tool talks to it)


class _Server(ThreadingHTTPServer):
    # on Windows SO_REUSEADDR lets two programs listen on one port; the extension must reach this Toolbox, so the port is exclusive
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def server_bind(self):
        if os.name == "nt":
            try:
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except (AttributeError, OSError):
                pass
        super().server_bind()


class Bridge:
    def __init__(self, get_setting=None, set_setting=None, on_open=None, on_download=None, on_show=None, on_ll_cookies=None):
        self.get = get_setting or system.get_setting
        self.set = set_setting or system.set_setting
        self.on_open, self.on_download, self.on_show = on_open, on_download, on_show
        self.on_ll_cookies = on_ll_cookies          # fn(cookies, user_agent) -> member name; raises when the cookies are no good
        self.ll_until = 0.0                          # Toolbox is waiting for a LoversLab sign-in made in the browser until then
        self.ll_done = (0.0, "")                     # (when, member name) of the last sign-in the browser handed over
        self.log, self.log_lock = [], threading.Lock()   # the last requests, for the "connection log" in the Browser extension tool
        self.server = None
        self.port = 0
        self.snapshot = {"heading": "", "items": []}
        self.pair_code, self.pair_until, self.pair_fails = "", 0.0, 0
        self.last_seen = 0.0
        self.lock = threading.Lock()
        self.refresh_snapshot = None

    # ---- state
    @property
    def running(self):
        return self.server is not None

    def token(self):
        t = self.get("ext_token", "")
        return t if isinstance(t, str) else ""

    def paired(self):
        return bool(self.token())

    def connected(self, within=30):
        return time.time() - self.last_seen < within

    def set_snapshot(self, heading, items):
        """The tool list the popup shows: [(label, id)]. Replaced whenever the tray's list changes."""
        with self.lock:
            self.snapshot = {"heading": heading, "items": [{"label": str(l), "id": str(i)} for l, i in items if isinstance(i, str)]}

    def new_pair_code(self, seconds=PAIR_SECONDS):
        with self.lock:
            self.pair_code = f"{secrets.randbelow(10 ** 6):06d}"
            self.pair_until = time.time() + seconds
            self.pair_fails = 0
            return self.pair_code

    def forget(self):
        self.set("ext_token", "")

    # ---- LoversLab sign-in made in the browser
    def request_ll(self, seconds=LL_WAIT_SECONDS):
        """From now on the extension may hand over the browser's LoversLab login (it does so by itself when a LoversLab page
        is open and signed in, or when the person presses the button in its popup)."""
        self.ll_until = time.time() + seconds

    def ll_waiting(self):
        return time.time() < self.ll_until

    def note(self, method, path, status, origin="", site="", extra=""):
        with self.log_lock:
            self.log.append((time.time(), method, path, status, origin, site, extra))
            del self.log[:-LOG_KEEP]

    def recent(self):
        """Readable lines of the last requests (newest last)."""
        with self.log_lock:
            rows = list(self.log)
        out = []
        for t, method, path, status, origin, site, extra in rows:
            who = origin.split("://")[0] if origin else ("no origin, " + (site or "no sec-fetch-site"))
            out.append(f"{time.strftime('%H:%M:%S', time.localtime(t))}  {method} {path}  -> {status}  ({who}){('  ' + extra) if extra else ''}")
        return out

    # ---- starting and stopping
    def start(self):
        if self.server is not None:
            return True
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _origin_ok(self):
                """Only the extension may talk to this server. A browser names the extension in the Origin header; some
                browsers leave Origin out for the extension's own requests (Chrome says Sec-Fetch-Site "none", Firefox "same-origin" because
                the extension has this address as a host permission). A web page cannot produce either: this server serves no pages, so
                its requests are cross-site. Host must be the loopback name, which
                also stops DNS-rebinding pages."""
                host = (self.headers.get("Host") or "").split(":")[0].lower()
                if host not in ("127.0.0.1", "localhost"):
                    return False
                o = self.headers.get("Origin")
                if o:
                    return bool(ORIGIN_OK.match(o))
                return self.headers.get("Sec-Fetch-Site", "").lower() in ("none", "same-origin")

            def _send(self, code, obj=None):
                body = json.dumps(obj if obj is not None else {}).encode()
                err = (obj or {}).get("error", "") if isinstance(obj, dict) else ""
                bridge.note(self.command, urlparse(self.path).path, code, self.headers.get("Origin", ""),
                            self.headers.get("Sec-Fetch-Site", ""), err[:60])
                self.send_response(code)
                o = self.headers.get("Origin", "")
                if ORIGIN_OK.match(o):
                    self.send_header("Access-Control-Allow-Origin", o)
                    self.send_header("Access-Control-Allow-Private-Network", "true")
                    self.send_header("Vary", "Origin")
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                if not self._origin_ok():
                    return self._send(403, {"error": "forbidden"})
                bridge.note("OPTIONS", urlparse(self.path).path, 204, self.headers.get("Origin", ""), self.headers.get("Sec-Fetch-Site", ""))
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin") or "null")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Toolbox-Token")
                self.send_header("Access-Control-Allow-Methods", "GET, POST")
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def _body(self, limit=MAX_BODY):
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    return None
                if n < 0 or n > limit:
                    return None
                try:
                    data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                except (ValueError, UnicodeError):
                    return None
                return data if isinstance(data, dict) else None

            def _authed(self, data=None):
                """The token comes in the X-Toolbox-Token header, or (so that the browser needs no extra "may I?" round trip) as
                ?t= in the address of a GET, or as "token" in the JSON of a POST."""
                t = bridge.token()
                if not t:
                    return False
                got = self.headers.get("X-Toolbox-Token", "")
                if not got:
                    got = (parse_qs(urlparse(self.path).query).get("t") or [""])[0]
                if not got and isinstance(data, dict):
                    got = str(data.get("token", ""))
                return hmac.compare_digest(t.encode(), got.encode())

            def do_GET(self):
                path = urlparse(self.path).path
                if not self._origin_ok():
                    return self._send(403, {"error": "forbidden"})
                if path == "/ping":
                    return self._send(200, {"toolbox": True, "paired": bridge.paired()})
                if not self._authed():
                    return self._send(401, {"error": "not paired"})
                bridge.last_seen = time.time()
                if path == "/state":
                    with bridge.lock:
                        return self._send(200, dict(bridge.snapshot, adult=bool(bridge.get("adult_content", False)), ll_wait=bridge.ll_waiting()))
                self._send(404, {"error": "unknown"})

            def do_POST(self):
                path = urlparse(self.path).path
                if not self._origin_ok():
                    return self._send(403, {"error": "forbidden"})
                data = self._body(MAX_BODY_COOKIES if path == "/ll/cookies" else MAX_BODY)
                if data is None:
                    self.close_connection = True                      # an unread body must not be taken for the next request
                    return self._send(400, {"error": "bad request"})
                if path == "/pair":
                    with bridge.lock:
                        live = bridge.pair_code and time.time() < bridge.pair_until and bridge.pair_fails < PAIR_TRIES
                        if not live:
                            return self._send(403, {"error": "Press 'Show pairing code' in Toolbox first."})
                        if not hmac.compare_digest(bridge.pair_code.encode(), str(data.get("code", "")).encode()):
                            bridge.pair_fails += 1
                            return self._send(403, {"error": "That code is wrong."})
                        bridge.pair_code = ""
                    token = secrets.token_urlsafe(32)
                    bridge.set("ext_token", token)
                    bridge.last_seen = time.time()
                    return self._send(200, {"token": token})
                if not self._authed(data):
                    return self._send(401, {"error": "not paired"})
                bridge.last_seen = time.time()
                if path == "/open":
                    with bridge.lock:
                        ids = {i["id"] for i in bridge.snapshot["items"]}
                    eid = data.get("id")
                    if eid == "show":
                        if bridge.on_show:
                            bridge.on_show()
                        return self._send(200, {"ok": True})
                    if eid not in ids:
                        return self._send(404, {"error": "That tool is not in the list."})
                    if bridge.on_open:
                        bridge.on_open(eid)
                    return self._send(200, {"ok": True})
                if path == "/ll/cookies":
                    if not bridge.get("adult_content", False):
                        return self._send(403, {"error": "18+ is switched off in Toolbox."})
                    if bridge.on_ll_cookies is None:
                        return self._send(404, {"error": "unknown"})
                    cookies = data.get("cookies")
                    if not isinstance(cookies, list):
                        return self._send(400, {"error": "No cookies were sent."})
                    try:
                        name = bridge.on_ll_cookies(cookies, str(data.get("ua", ""))[:400])
                    except Exception as e:                                    # noqa: BLE001 - the reason goes back to the extension
                        return self._send(400, {"error": str(e)[:200] or "Toolbox could not use those cookies."})
                    bridge.ll_until = 0.0
                    bridge.ll_done = (time.time(), str(name or ""))
                    return self._send(200, {"ok": True, "name": str(name or "")})
                if path == "/download":
                    url = str(data.get("url", ""))
                    kind = data.get("kind")
                    u = urlparse(url)
                    if kind not in ("mp4", "mp3") or u.scheme not in ("http", "https") or not u.hostname or len(url) > 2000:
                        return self._send(400, {"error": "Only an http(s) page address and MP4 or MP3."})
                    if bridge.on_download:
                        bridge.on_download(url, str(data.get("title", ""))[:200], kind)
                    return self._send(200, {"ok": True})
                self._send(404, {"error": "unknown"})

        for port in PORTS:
            try:
                srv = _Server(("127.0.0.1", port), Handler)
            except OSError:
                continue
            srv.daemon_threads = True
            self.server, self.port = srv, port
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            return True
        return False

    def stop(self):
        srv, self.server = self.server, None
        if srv is not None:
            threading.Thread(target=srv.shutdown, daemon=True).start()
            srv.server_close()
