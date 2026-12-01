import sys, json, time, threading, urllib.request, urllib.error, http.client
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import extbridge, extfiles
f = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else extra); (c or f.append(n))
store = {"adult_content": True}
got = []
def on_ll(cookies, ua):
    got.append((cookies, ua))
    if not any(c.get("name") == "ips4_member_id" for c in cookies): raise ValueError("That browser is not signed in to LoversLab yet.")
    return "Joey"
b = extbridge.Bridge(get_setting=lambda k, d=None: store.get(k, d), set_setting=lambda k, v: store.__setitem__(k, v), on_ll_cookies=on_ll)
b.set_snapshot("T", [("Paint", "Paint")])
assert b.start(); PORT = b.port
EXT = "chrome-extension://abcdef"
def raw(method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)
    h = dict(headers or {}); data = None
    if body is not None:
        data = body if isinstance(body, (bytes, str)) else json.dumps(body)
    c.request(method, path, body=data, headers=h)
    r = c.getresponse(); txt = r.read(); hdrs = dict(r.getheaders()); c.close()
    try: j = json.loads(txt or b"{}")
    except ValueError: j = {}
    return r.status, j, hdrs
# ---- who may talk to the server
check("extension origin is accepted", raw("GET", "/ping", headers={"Origin": EXT})[0] == 200)
check("no origin + Sec-Fetch-Site none (Chrome's extension pages) is accepted", raw("GET", "/ping", headers={"Sec-Fetch-Site": "none"})[0] == 200)
check("no origin + same-origin (Firefox's extension pages) is accepted", raw("GET", "/ping", headers={"Sec-Fetch-Site": "same-origin"})[0] == 200)
check("cross-site is refused", raw("GET", "/ping", headers={"Sec-Fetch-Site": "cross-site"})[0] == 403)
check("same-site (another local port) is refused", raw("GET", "/ping", headers={"Sec-Fetch-Site": "same-site"})[0] == 403)
check("nothing at all is refused", raw("GET", "/ping")[0] == 403)
check("a web origin is refused even with Sec-Fetch-Site none", raw("GET", "/ping", headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "none"})[0] == 403)
check("a strange Host is refused (DNS rebinding)", raw("GET", "/ping", headers={"Origin": EXT, "Host": "evil.example:80"})[0] == 403)
s, j, h = raw("OPTIONS", "/pair", headers={"Origin": EXT, "Access-Control-Request-Method": "POST", "Access-Control-Request-Private-Network": "true"})
check("the preflight is answered, with the private-network header", s == 204 and h.get("Access-Control-Allow-Private-Network") == "true" and h.get("Access-Control-Allow-Origin") == EXT, (s, h))
# ---- pairing as a simple request (no preflight), with text/plain
code = b.new_pair_code()
s, j, h = raw("POST", "/pair", {"code": "000000" if code != "000000" else "111111"}, {"Origin": EXT, "Content-Type": "text/plain"})
check("a wrong code is refused with words", s == 403 and "wrong" in j.get("error", ""), (s, j))
s, j, h = raw("POST", "/pair", {"code": code}, {"Origin": EXT, "Content-Type": "text/plain"})
tok = j.get("token", "")
check("pairing with a text/plain body works", s == 200 and len(tok) > 20 and store.get("ext_token") == tok, (s, j))
check("the code only works once", raw("POST", "/pair", {"code": code}, {"Origin": EXT, "Content-Type": "text/plain"})[0] == 403)
# ---- the token in the header, in the address, in the body
check("token in the header", raw("GET", "/state", headers={"Origin": EXT, "X-Toolbox-Token": tok})[0] == 200)
check("token in the address (?t=)", raw("GET", "/state?t=" + tok, headers={"Sec-Fetch-Site": "none"})[0] == 200)
check("a wrong token is refused", raw("GET", "/state?t=nope", headers={"Origin": EXT})[0] == 401)
check("no token is refused", raw("GET", "/state", headers={"Origin": EXT})[0] == 401)
s, j, h = raw("POST", "/open", {"id": "Paint", "token": tok}, {"Origin": EXT, "Content-Type": "text/plain"})
check("token in the body of a POST", s == 200, (s, j))
check("a wrong token in the body is refused", raw("POST", "/open", {"id": "Paint", "token": "x"}, {"Origin": EXT, "Content-Type": "text/plain"})[0] == 401)
st = raw("GET", "/state?t=" + tok, headers={"Origin": EXT})[1]
check("state tells whether 18+ is on and whether Toolbox waits for LoversLab", st.get("adult") is True and st.get("ll_wait") is False, st)
# ---- LoversLab cookies
good = [{"name": "ips4_member_id", "value": "5", "domain": ".loverslab.com", "path": "/", "secure": True}]
H = {"Origin": EXT, "Content-Type": "text/plain"}
check("cookies need the token", raw("POST", "/ll/cookies", {"cookies": good}, H)[0] == 401)
b.request_ll(60)
check("Toolbox says it is waiting", raw("GET", "/state?t=" + tok, headers={"Origin": EXT})[1].get("ll_wait") is True)
s, j, h = raw("POST", "/ll/cookies", {"token": tok, "cookies": good, "ua": "Mozilla/5.0 test"}, H)
check("cookies are handed over", s == 200 and j.get("name") == "Joey" and got[-1][1] == "Mozilla/5.0 test", (s, j))
check("waiting stops and the hand-over is noted", not b.ll_waiting() and b.ll_done[1] == "Joey" and b.ll_done[0] > 0)
s, j, h = raw("POST", "/ll/cookies", {"token": tok, "cookies": [{"name": "x", "value": "1"}]}, H)
check("a refusal comes back with its reason", s == 400 and "not signed in" in j.get("error", ""), (s, j))
check("cookies must be a list", raw("POST", "/ll/cookies", {"token": tok, "cookies": "x"}, H)[0] == 400)
big = {"token": tok, "cookies": [{"name": "a%d" % i, "value": "v" * 300, "domain": ".loverslab.com"} for i in range(60)] + good}
check("a body bigger than the usual limit is fine for cookies", len(json.dumps(big)) > extbridge.MAX_BODY and raw("POST", "/ll/cookies", big, H)[0] == 200)
huge = {"token": tok, "cookies": [], "pad": "x" * (extbridge.MAX_BODY_COOKIES + 10)}
check("a huge body is refused", raw("POST", "/ll/cookies", huge, H)[0] == 400)
check("other paths keep the small limit", raw("POST", "/open", {"token": tok, "id": "Paint", "pad": "x" * 9000}, H)[0] == 400)
store["adult_content"] = False
s, j, h = raw("POST", "/ll/cookies", {"token": tok, "cookies": good}, H)
check("with 18+ off the cookies are refused", s == 403 and "18+" in j.get("error", ""), (s, j))
check("state hides nothing about 18+ being off", raw("GET", "/state?t=" + tok, headers={"Origin": EXT})[1].get("adult") is False)
# ---- the connection log
lines = b.recent()
check("the log lists the requests with their status", any("POST /pair  -> 200" in l for l in lines) and any("-> 403" in l for l in lines) and any("/ll/cookies" in l for l in lines), lines[-5:])
check("the log is kept short", all(len(b.log) <= extbridge.LOG_KEEP for _ in [0]))
for i in range(60): raw("GET", "/ping", headers={"Origin": EXT})
check("old log lines are dropped", len(b.log) == extbridge.LOG_KEEP)
# a broken body must not poison a kept-alive connection
c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)
c.request("POST", "/open", body=b"x" * 9000, headers=H); r = c.getresponse(); r.read()
try:
    c.request("GET", "/ping", headers={"Origin": EXT}); r2 = c.getresponse(); ok2 = r2.status == 200
except (http.client.HTTPException, OSError):
    ok2 = True                                   # the server closed it, which is also fine: the browser opens a new one
check("an unread body does not confuse the next request", ok2)
# ---- the extension files
m = extfiles.manifest("chrome"); ff = extfiles.manifest("firefox")
check("chrome manifest: service worker, cookies, no port in host permissions", m["background"] == {"service_worker": "background.js"} and "cookies" in m["permissions"]
      and "http://127.0.0.1/*" in m["host_permissions"] and not any(":47" in h for h in m["host_permissions"]), m)
check("firefox manifest: background scripts and an id", ff["background"] == {"scripts": ["background.js"]} and ff["browser_specific_settings"]["gecko"]["id"])
check("both reach LoversLab for the cookies", "*://*.loverslab.com/*" in m["host_permissions"] and "*://*.loverslab.com/*" in ff["host_permissions"])
check("background.js is in the files", "background.js" in extfiles.FILES)
b.stop()
print("FAILS:", f)
