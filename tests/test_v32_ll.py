import json
import sys, threading, tempfile, pathlib, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import ll_engine as ll
f = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else extra); (c or f.append(n))
PORT = None
LAST = {}
class H(BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def send(s, code, body, ctype="text/html", extra=()):
        s.send_response(code); s.send_header("Content-Type", ctype); s.send_header("Content-Length", str(len(body)))
        for k, v in extra: s.send_header(k, v)
        s.end_headers(); s.wfile.write(body)
    def authed(s): return "ips4_member_id=42" in (s.headers.get("Cookie") or "")
    def do_GET(s):
        LAST["ua"] = s.headers.get("User-Agent")
        u = urllib.parse.urlparse(s.path); q = urllib.parse.parse_qs(u.query)
        if u.path == "/login/":
            return s.send(200, b"<form method='post'><input type='hidden' name='csrfKey' value='KEY1'><input type='hidden' name='ref' value='xyz'>"
                               b"<input type='email' name='auth'><input type='password' name='password'></form>")
        if q.get("do") == ["download"] and u.path == "/files/file/5-cool/":
            if not s.authed(): return s.send(403, b"no")
            return s.send(200, b"PK-data", "application/zip", [("Content-Disposition", "attachment; filename=\"Cool Mod v1.zip\"")])
        if u.path == "/files/file/5-cool/":
            if not s.authed(): return s.send(200, b"<html>login</html>")
            return s.send(200, b"<a href='/files/file/5-cool/?do=download&amp;csrfKey=KEY1'>Download this file</a>")
        if u.path == "/files/file/6-multi/":
            return s.send(200, b"<a href='" + (f"http://127.0.0.1:{PORT}/files/file/6-multi/?do=download&csrfKey=KEY1").encode() + b"'>Download</a>")
        if u.path == "/files/file/6-multi/" or (u.path.startswith("/files/file/6-multi") and "r" not in q):
            return s.send(200, b"x")
        s.send(404, b"")
    def do_POST(s):
        n = int(s.headers.get("Content-Length") or 0); body = urllib.parse.parse_qs(s.rfile.read(n).decode())
        if s.path == "/login/" and body.get("csrfKey") == ["KEY1"] and body.get("password") == ["pw"] and body.get("auth") == ["me@x.y"]:
            return s.send(200, b"<html>welcome</html>", extra=[("Set-Cookie", "ips4_member_id=42; Path=/")])
        s.send(200, b"<div class='ipsType_warning'>Incorrect password</div>")
srv = ThreadingHTTPServer(("127.0.0.1", 0), H); PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
ll.BASE = f"http://127.0.0.1:{PORT}"
d = pathlib.Path(tempfile.mkdtemp())
s = ll.LLSession(d / "c.json")
check("not signed in at first", not s.logged_in())
try: s.login("me@x.y", "bad")
except ll.LLError as e: check("a wrong password is reported", "Incorrect password" in str(e), str(e))
s.login("me@x.y", "pw")
check("signing in works", s.logged_in())
check("the session is kept in a file, the password is not", (d / "c.json").exists() and "pw" not in (d / "c.json").read_text())
s2 = ll.LLSession(d / "c.json"); check("a new session reads the cookie back", s2.logged_in())
fl = s2.files(ll.BASE + "/files/file/5-cool/")
check("the download link is found", len(fl) == 1 and "do=download" in fl[0]["url"], fl)
p = s2.download(fl[0]["url"], d / "dl")
check("the file is downloaded with its name", p.name == "Cool Mod v1.zip" and p.read_bytes() == b"PK-data", p)
try: s2.download("https://evil.example/x", d)
except ll.LLError as e: check("other websites are refused", "not on LoversLab" in str(e))
s2.logout(); check("signing out clears everything", not s2.logged_in() and not (d / "c.json").exists())
try: s2.files(ll.BASE + "/files/file/5-cool/")
except ll.LLError as e: check("files need a sign-in", "Sign in" in str(e))
# ---- a login made in the browser (captcha / 2-step) handed over as cookies
s3 = ll.LLSession(d / "b.json")
host = "127.0.0.1"
bad = [{"name": "other", "value": "1", "domain": ".evil.example", "path": "/"}]
try: s3.import_cookies(bad, "Mozilla/5.0 X")
except ll.LLError as e: check("cookies of other sites do not count", "not signed in" in str(e))
try: s3.import_cookies([{"name": "ips4_member_id", "value": "0", "domain": host}], "")
except ll.LLError as e: check("member id 0 is not a sign-in", "not signed in" in str(e))
try: s3.import_cookies("nope")
except ll.LLError as e: check("a non-list is refused", "no usable" in str(e))
UAS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Firefox/155.0"
good = [{"name": "ips4_member_id", "value": "42", "domain": host, "path": "/", "secure": False, "expirationDate": 4102444800.5},
        {"name": "ips4_IPSSessionFront", "value": "abc", "domain": host, "path": "/", "secure": False, "expirationDate": None},
        {"name": "evil", "value": "x", "domain": ".evil.example", "path": "/"},
        {"name": "bad name;", "value": "x", "domain": host, "path": "/"},
        {"name": "ctl", "value": "x\r\ny", "domain": host, "path": "/"}]
s3.import_cookies(good, UAS)
names = {c.name for c in s3.jar}
check("only LoversLab's own, clean cookies are kept", names == {"ips4_member_id", "ips4_IPSSessionFront"}, names)
check("the browser login counts as signed in", s3.logged_in())
s3.files(ll.BASE + "/files/file/5-cool/")
check("requests use the browser's user agent", LAST.get("ua") == UAS, LAST)
saved = json.loads((d / "b.json").read_text())
check("the user agent and the cookies are saved", saved["ua"] == UAS and len(saved["cookies"]) == 2 and "pw" not in json.dumps(saved), saved)
s4 = ll.LLSession(d / "b.json")
check("a new session reads both back", s4.logged_in() and s4.ua == UAS)
s4.files(ll.BASE + "/files/file/5-cool/"); check("and uses that user agent", LAST.get("ua") == UAS)
s4.logout(); check("signing out goes back to Toolbox's own user agent", s4.ua == ll.UA and not s4.logged_in())
check("strange user agents are not used", ll.clean_ua("x") == "" and ll.clean_ua("Mozilla/5.0 \n evil") == "" and ll.clean_ua("Mozilla/5.0 (ok) Gecko") != "" and ll.clean_ua("Mozilla/5.0 " + "a" * 400) == "")
# the old cookie file format (a plain list) still loads
(d / "old.json").write_text(json.dumps([{"name": "ips4_member_id", "value": "7", "domain": host, "path": "/", "secure": False, "expires": None}]))
check("the old cookie file format still loads", ll.LLSession(d / "old.json").logged_in())
# a cookie of the form browsers give for the whole site (".example.com") is kept too
ll.BASE = "http://www.loverslab.com:1"
s5 = ll.LLSession(d / "w.json")
s5.import_cookies([{"name": "ips4_member_id", "value": "9", "domain": ".loverslab.com", "path": "/", "secure": True}, {"name": "a", "value": "b", "domain": "www.loverslab.com"}, {"name": "c", "value": "d", "domain": "notloverslab.com"}], "")
check("browser-style domains (.loverslab.com, www.loverslab.com) are accepted, look-alikes are not", {c.name for c in s5.jar} == {"ips4_member_id", "a"}, {c.name for c in s5.jar})
s5.save(); check("and they are saved (the old filter dropped .loverslab.com)", len(json.loads((d / "w.json").read_text())["cookies"]) == 2)
sys.exit(1 if f else 0)
