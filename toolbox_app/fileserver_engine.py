"""A small, temporary file server for your own network: share a folder so a phone or another computer can download from
it (and upload to it) in the browser. It lives behind a secret address, stops by itself when the time is up, and
downloads and uploads can each be switched off while it runs."""
import html
import json
import os
import re
import secrets
import socket
import threading
import zipfile
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

DEFAULT_PORT = 8765
MAX_UPLOAD = 4 * 1024 * 1024 * 1024
EXPIRY_CHOICES = (("5 minutes", 300), ("15 minutes", 900), ("30 minutes", 1800), ("1 hour", 3600), ("2 hours", 7200),
                  ("6 hours", 21600), ("24 hours", 86400), ("Until I stop it", 0))
CHUNK = 256 * 1024


def parse_expiry(text):
    """Seconds for what the person picked or typed ('30 minutes', '2 h', '90', 'until I stop it'). 0 = never. None if
    it can't be understood."""
    t = str(text or "").strip().lower()
    for label, secs in EXPIRY_CHOICES:
        if t == label.lower():
            return secs
    if not t or t.startswith(("until", "never", "no ")):
        return 0 if t else None
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(h|hr|hrs|hour|hours|m|min|mins|minute|minutes|d|day|days)?", t)
    if not m:
        return None
    n = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "m")[0]
    secs = int(n * {"m": 60, "h": 3600, "d": 86400}[unit])
    return secs if 0 < secs <= 30 * 86400 else None


def lan_addresses():
    """This computer's addresses on the local network (the one the phone should use first)."""
    found = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        s.connect(("10.255.255.255", 1))                         # nothing is sent: it only picks the right network card
        found.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in found and not ip.startswith("127."):
                found.append(ip)
    except OSError:
        pass
    found = [ip for ip in found if not ip.startswith("127.") and not ip.startswith("169.254.")]
    return found or ["127.0.0.1"]


def safe_name(name):
    """A file name that is safe to create: no folders, no odd characters, never empty, not too long."""
    name = str(name or "").replace("\\", "/").rsplit("/", 1)[-1].strip().strip(".")        # (not os.path.basename: on Windows it would cut "a:b.txt" at the colon)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = name.strip()[:150]
    base = name.split(".")[0].upper()
    if base in {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} | {"LPT%d" % i for i in range(1, 10)}:
        name = "_" + name
    return name or "file"


def unique_path(folder, name):
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(name)
    for i in range(2, 10000):
        cand = os.path.join(folder, "%s (%d)%s" % (stem, i, ext))
        if not os.path.exists(cand):
            return cand
    return os.path.join(folder, "%s-%s%s" % (stem, secrets.token_hex(3), ext))


def human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0


PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Shared files</title><style>
body{font-family:system-ui,Segoe UI,Roboto,sans-serif;margin:0;background:#f4f5f7;color:#1c1f24}
header{background:#2563eb;color:#fff;padding:14px 16px}header h1{margin:0;font-size:18px}header small{opacity:.85}
main{max-width:760px;margin:0 auto;padding:12px}
.card{background:#fff;border-radius:10px;box-shadow:0 1px 3px #0002;margin:10px 0;overflow:hidden}
a.row{display:flex;justify-content:space-between;gap:10px;padding:13px 14px;border-bottom:1px solid #eee;color:inherit;text-decoration:none}
a.row:last-child{border-bottom:0}a.row:active{background:#eef3ff}.size{color:#667;white-space:nowrap}
.up{padding:14px}.up button,.up label{background:#2563eb;color:#fff;border:0;border-radius:8px;padding:11px 16px;font-size:16px}
.up input{display:none}.bar{height:8px;background:#e5e7eb;border-radius:4px;margin-top:8px;overflow:hidden}.bar i{display:block;height:100%;width:0;background:#16a34a}
.rw{display:flex;border-bottom:1px solid #eee}.rw:last-child{border-bottom:0}.rw a.row{flex:1;border-bottom:0}
.zip{padding:13px 14px;color:#2563eb;text-decoration:none;font-weight:600;white-space:nowrap}.zipall{display:block;margin:10px 0;padding:12px 14px;background:#2563eb;color:#fff;border-radius:10px;text-align:center;text-decoration:none;font-weight:600}
.msg{color:#667;padding:14px}.crumbs{padding:6px 14px;font-size:14px}.crumbs a{color:#2563eb}
@media(prefers-color-scheme:dark){body{background:#14171c;color:#e6e8eb}.card{background:#1d2128}a.row,.rw{border-color:#2b3038}.size,.msg{color:#9aa}.bar{background:#2b3038}}
</style></head><body><header><h1>Shared files</h1><small>__EXPIRES__</small></header><main>
__BODY__
</main></body></html>"""

UPLOAD_BOX = """<div class="card up"><label for="f">Upload files</label><input id="f" type="file" multiple>
<div id="st" class="msg" style="padding:8px 0 0"></div><div class="bar"><i id="pb"></i></div></div>
<script>
var base=__BASE__;
document.getElementById('f').onchange=function(e){var fs=[].slice.call(e.target.files),i=0,st=document.getElementById('st'),pb=document.getElementById('pb');
function next(){if(i>=fs.length){st.textContent='Done - '+fs.length+' file(s) uploaded.';setTimeout(function(){location.reload()},900);return}
var f=fs[i],x=new XMLHttpRequest();x.open('POST',base+'upload',true);x.setRequestHeader('X-File-Name',encodeURIComponent(f.name));
x.upload.onprogress=function(ev){if(ev.lengthComputable){pb.style.width=(100*ev.loaded/ev.total)+'%';st.textContent='Uploading '+f.name+' ('+(i+1)+'/'+fs.length+')'}};
x.onload=function(){if(x.status==200){i++;next()}else{st.textContent='Upload failed: '+x.responseText}};
x.onerror=function(){st.textContent='Upload failed - the connection dropped.'};x.send(f)}
next()};
</script>"""


class _Server(ThreadingHTTPServer):
    """On Windows SO_REUSEADDR lets two programs listen on one port, so a chosen port that another program already uses would
    still "start": the port is exclusive there (and a port in use raises, as it does everywhere else)."""
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def server_bind(self):
        if os.name == "nt":
            try:
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except (AttributeError, OSError):
                pass
        super().server_bind()


class FileServer:
    """Serves `folder` at http://<address>:<port>/<token>/ until stop() or until the time is up.
    can_download / can_upload may be changed at any time while it runs."""

    def __init__(self, folder, can_download=True, can_upload=False, seconds=1800, port=0, host="0.0.0.0", clock=time.time):
        self.root = os.path.realpath(folder)
        self.can_download, self.can_upload = bool(can_download), bool(can_upload)
        self.host, self.port_wanted, self.clock = host, int(port or 0), clock
        self.token = secrets.token_urlsafe(9)
        self.seconds = max(0, int(seconds or 0))
        self.expires_at = (clock() + self.seconds) if self.seconds else None
        self.events = deque(maxlen=500)                          # (time, text) newest last; the window reads these
        self.httpd = None
        self.thread = None
        self.lock = threading.Lock()
        self.stopped = False
        self.uploaded = self.downloaded = 0

    # ---- life
    def start(self):
        if not os.path.isdir(self.root):
            raise OSError("That folder doesn't exist.")
        server = self
        self.httpd = _Server((self.host, self.port_wanted), _make_handler(server))
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self.thread.start()
        self.log("Started - sharing %s" % self.root)
        return self.port

    def stop(self, why="Stopped."):
        with self.lock:
            if self.stopped:
                return
            self.stopped = True
        self.log(why)
        httpd = self.httpd
        if httpd is not None:
            threading.Thread(target=self._shutdown, args=(httpd,), daemon=True).start()

    @staticmethod
    def _shutdown(httpd):
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:                                        # noqa: BLE001
            pass

    def running(self):
        return self.httpd is not None and not self.stopped and not self.expired()

    def expired(self):
        return self.expires_at is not None and self.clock() >= self.expires_at

    def remaining(self):
        """Seconds left, or None when it runs until stopped."""
        if self.expires_at is None:
            return None
        return max(0.0, self.expires_at - self.clock())

    def extend(self, seconds):
        if self.expires_at is not None and not self.stopped:
            self.expires_at = max(self.expires_at, self.clock()) + int(seconds)

    def check_expiry(self):
        """Stop when the time is up (the window calls this every second; every request checks too)."""
        if self.expired() and not self.stopped:
            self.stop("Time is up - the server stopped.")
            return True
        return self.stopped

    def url(self, ip):
        return "http://%s:%d/%s/" % (ip, self.port, self.token)

    def log(self, text):
        self.events.append((self.clock(), text))

    # ---- what the pages show
    def resolve(self, rel):
        """The real path of a folder or file below the shared folder, or None (never outside it)."""
        parts = [p for p in unquote(rel).replace("\\", "/").split("/") if p]
        if any(p in (".", "..") or ":" in p for p in parts):
            return None
        path = os.path.realpath(os.path.join(self.root, *parts)) if parts else self.root
        if path != self.root and not path.startswith(self.root + os.sep):
            return None
        return path

    def listing_page(self, rel_path, path):
        base = "/%s/" % self.token
        rel = os.path.relpath(path, self.root).replace(os.sep, "/")
        rel = "" if rel == "." else rel
        try:
            names = sorted(os.listdir(path), key=lambda n: (not os.path.isdir(os.path.join(path, n)), n.lower()))
        except OSError:
            names = []
        rows = []
        for n in names:
            full = os.path.join(path, n)
            link = base + quote("/".join([p for p in (rel, n) if p]))
            if os.path.isdir(full):
                if self.can_download:
                    rows.append('<div class="rw"><a class="row" href="%s/"><span>\U0001F4C1 %s</span><span class="size">folder</span></a>'
                                '<a class="zip" href="%s/?zip=1" title="Download this folder as one ZIP file">ZIP</a></div>' % (link, html.escape(n), link))
                else:
                    rows.append('<a class="row" href="%s/"><span>\U0001F4C1 %s</span><span class="size">folder</span></a>' % (link, html.escape(n)))
            elif os.path.isfile(full) and self.can_download:
                try:
                    size = human(os.path.getsize(full))
                except OSError:
                    size = ""
                rows.append('<a class="row" href="%s"><span>%s</span><span class="size">%s</span></a>' % (link, html.escape(n), size))
            elif os.path.isfile(full):
                rows.append('<div class="row" style="display:flex;justify-content:space-between;padding:13px 14px;border-bottom:1px solid #eee">'
                            '<span>%s</span><span class="size">no download</span></div>' % html.escape(n))
        crumbs = ['<a href="%s">Home</a>' % base]
        acc = []
        for part in [p for p in rel.split("/") if p]:
            acc.append(part)
            crumbs.append('<a href="%s%s/">%s</a>' % (base, quote("/".join(acc)), html.escape(part)))
        body = ['<div class="crumbs">%s</div>' % " / ".join(crumbs)]
        if self.can_download and rows:
            label = "this folder" if rel else "everything"
            body.append('<a class="zipall" href="%s%s?zip=1">\u2B07 Download %s as one ZIP file</a>' % (base, quote(rel) + "/" if rel else "", label))
        body.append('<div class="card">%s</div>' % ("".join(rows) if rows else '<div class="msg">This folder is empty.</div>'))
        if not self.can_download:
            body.insert(1, '<div class="msg">Downloading is switched off.</div>')
        if self.can_upload:
            body.append(UPLOAD_BOX.replace("__BASE__", json.dumps(base)))
        rem = self.remaining()
        text = "Open until you stop it" if rem is None else "Open for about %s more" % _span(rem)
        return PAGE.replace("__EXPIRES__", html.escape(text)).replace("__BODY__", "\n".join(body))

    def listing_json(self, path):
        """The same listing for Toolbox itself (the 'Open a share' window): folders first, then files."""
        try:
            names = sorted(os.listdir(path), key=lambda n: (not os.path.isdir(os.path.join(path, n)), n.lower()))
        except OSError:
            names = []
        entries = []
        for n in names:
            full = os.path.join(path, n)
            if os.path.isdir(full):
                entries.append({"name": n, "dir": True, "size": 0})
            elif os.path.isfile(full) and not n.endswith(".part"):
                try:
                    entries.append({"name": n, "dir": False, "size": os.path.getsize(full)})
                except OSError:
                    pass
        return json.dumps({"toolbox_share": 1, "download": self.can_download, "upload": self.can_upload, "zip": 1, "entries": entries})

    def zip_members(self, path):
        """(real path, name inside the ZIP) for every file below a shared folder: nothing outside the shared folder (a link that points
        elsewhere is skipped), no half finished uploads."""
        out = []
        top = os.path.realpath(path)
        for dirpath, dirnames, filenames in os.walk(top, followlinks=False):
            dirnames.sort(key=str.lower)
            for n in sorted(filenames, key=str.lower):
                full = os.path.join(dirpath, n)
                real = os.path.realpath(full)
                if n.endswith(".part") or not os.path.isfile(real):
                    continue
                if real != self.root and not real.startswith(self.root + os.sep):
                    continue
                out.append((real, os.path.relpath(full, top).replace(os.sep, "/")))
        return out

    def zip_name(self, path):
        name = os.path.basename(path.rstrip("\\/")) if os.path.realpath(path) != self.root else "shared-files"
        return safe_name(name or "shared-files") + ".zip"

    def save_upload(self, name, rfile, length):
        """Store an upload (read from rfile, `length` bytes) in the shared folder under a safe, unused name. Returns the
        path. Raises ValueError for a refusal with a reason the page can show."""
        if not self.can_upload:
            raise ValueError("Uploading is switched off.")
        if length <= 0:
            raise ValueError("That file is empty.")
        if length > MAX_UPLOAD:
            raise ValueError("That file is too big.")
        dest = unique_path(self.root, safe_name(name))
        part = dest + ".part"
        left = length
        try:
            with open(part, "wb") as f:
                while left > 0:
                    chunk = rfile.read(min(CHUNK, left))
                    if not chunk:
                        raise ValueError("The upload was cut off.")
                    f.write(chunk)
                    left -= len(chunk)
            os.replace(part, dest)
        except Exception:
            try:
                os.remove(part)
            except OSError:
                pass
            raise
        self.uploaded += 1
        return dest


def _span(secs):
    secs = int(secs)
    if secs >= 3600:
        return "%d h %d min" % (secs // 3600, secs % 3600 // 60)
    if secs >= 60:
        return "%d min" % (secs // 60 + (1 if secs % 60 else 0))
    return "%d s" % secs


class _ChunkedOut:
    """A write-only stream that sends what is written as HTTP chunks (a ZIP can be written to it while it is being made)."""

    def __init__(self, wfile):
        self.wfile = wfile
        self.sent = 0

    def write(self, data):
        if not data:
            return 0
        data = bytes(data)
        self.wfile.write(b"%x\r\n" % len(data) + data + b"\r\n")
        self.sent += len(data)
        return len(data)

    def flush(self):
        try:
            self.wfile.flush()
        except (OSError, ValueError):
            pass

    def finish(self):
        self.wfile.write(b"0\r\n\r\n")
        self.flush()


def _make_handler(server):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ToolboxShare"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):                       # nothing on the console
            pass

        def _send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if body and self.command != "HEAD":
                self.wfile.write(body)

        def _gate(self):
            """The part of the address after the secret, or None (an answer has been sent)."""
            if server.check_expiry():
                self._send(410, b"This share has ended.")
                return None
            path = urlsplit(self.path).path
            prefix = "/%s/" % server.token
            if path == "/%s" % server.token:
                self._send(301, b"", extra={"Location": prefix})
                return None
            if not path.startswith(prefix):
                self._send(404, b"Not found.")
                return None
            return path[len(prefix):]

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            rel = self._gate()
            if rel is None:
                return
            real = server.resolve(rel)
            if real is None or not os.path.exists(real):
                return self._send(404, b"Not found.")
            if os.path.isdir(real):
                if "zip" in parse_qs(urlsplit(self.path).query):
                    if not server.can_download:
                        return self._send(403, b"Downloading is switched off.")
                    return self._serve_zip(real)
                if "json" in parse_qs(urlsplit(self.path).query):
                    return self._send(200, server.listing_json(real).encode("utf-8"), "application/json; charset=utf-8")
                page = server.listing_page(rel, real).encode("utf-8")
                return self._send(200, page, "text/html; charset=utf-8")
            if not server.can_download:
                return self._send(403, b"Downloading is switched off.")
            self._serve_file(real)

        def _serve_zip(self, real):
            """A folder packed into one ZIP while it is sent: nothing is made on the sharing PC first, and the other device just
            gets a .zip (sent in pieces, so there is no size to announce up front)."""
            name = server.zip_name(real)
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''%s" % quote(name))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command == "HEAD":
                return
            server.log("Download folder: %s -> %s" % (name, self.client_address[0]))
            out = _ChunkedOut(self.wfile)
            try:
                with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
                    for src, arc in server.zip_members(real):
                        if server.check_expiry() or not server.can_download:
                            raise ConnectionError("stopped")
                        try:
                            zf.write(src, arc)
                        except OSError:
                            continue                                 # a file that disappeared or is locked: the rest still comes
                out.finish()
                server.downloaded += 1
            except (OSError, ConnectionError):
                self.close_connection = True

        def _serve_file(self, real):
            size = os.path.getsize(real)
            start, end, code = 0, size - 1, 200
            rng = self.headers.get("Range")
            if rng:
                m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
                if m and (m.group(1) or m.group(2)):
                    if m.group(1):
                        start = int(m.group(1))
                        end = min(size - 1, int(m.group(2))) if m.group(2) else size - 1
                    else:
                        start = max(0, size - int(m.group(2)))
                    if start > end or start >= size:
                        return self._send(416, b"", extra={"Content-Range": "bytes */%d" % size})
                    code = 206
            length = max(0, end - start + 1)
            name = os.path.basename(real)
            import mimetypes
            ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''%s" % quote(name))
            if code == 206:
                self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
            self.end_headers()
            if self.command == "HEAD":
                return
            server.log("Download: %s -> %s" % (name, self.client_address[0]))
            try:
                with open(real, "rb") as f:
                    f.seek(start)
                    left = length
                    while left > 0:
                        chunk = f.read(min(CHUNK, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
                if code == 200 or end == size - 1:
                    server.downloaded += 1
            except (OSError, ConnectionError):
                pass

        def do_POST(self):
            rel = self._gate()
            if rel is None:
                return
            self.close_connection = True                         # refusals leave the body unread, so end the connection
            if rel.rstrip("/") != "upload":
                return self._send(404, b"Not found.")
            if not server.can_upload:
                return self._send(403, b"Uploading is switched off.")
            self.close_connection = False
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            name = unquote(self.headers.get("X-File-Name") or "")
            try:
                dest = server.save_upload(name, self.rfile, length)
            except ValueError as e:
                server.log("Upload refused: %s" % e)
                self.close_connection = True
                return self._send(400, str(e).encode("utf-8"))
            except OSError:
                self.close_connection = True
                return self._send(500, b"The file could not be saved.")
            server.log("Upload: %s <- %s" % (os.path.basename(dest), self.client_address[0]))
            self._send(200, b"ok")

    return Handler
