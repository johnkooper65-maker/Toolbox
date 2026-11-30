import sys
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import shorten_engine as sh
fails=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def err(f, *a, **k):
    try: f(*a, **k)
    except sh.ShortenError as e: return str(e)
    return None
n = sh.normalize_url
check("adds https", n("example.com/ab") == "https://example.com/ab" and n("  http://x.org  ") == "http://x.org")
check("keeps query", n("https://a.com/p?q=1&r=2#h") == "https://a.com/p?q=1&r=2#h")
check("host:port ok", n("example.com:8080/x") == "https://example.com:8080/x")
for bad in ("", "   ", "a b.com", "ftp://x.com", "javascript:alert(1)", "mailto:a@b.com", "https://", "http://nodots", "https://localhost/x",
            "http://127.0.0.1/", "https://printer.local/", "https://a..", "x"*3000 + ".com"):
    check(f"refuses {bad[:25]!r}", err(n, bad) is not None)
check("alias spoo", sh.check_alias("my-link_1", "spoo") == "my-link_1" and sh.check_alias("", "spoo") is None
      and err(sh.check_alias, "ab", "spoo") and err(sh.check_alias, "a"*17, "spoo") and err(sh.check_alias, "a b c", "spoo"))
check("alias isgd", sh.check_alias("hello_1", "isgd") == "hello_1" and err(sh.check_alias, "abcd", "isgd") and err(sh.check_alias, "a-bcde", "isgd"))
check("expiry custom", sh.expiry_seconds("3", "days") == 259200 and sh.expiry_seconds("1,5", "hours") == 5400
      and err(sh.expiry_seconds, "x", "days") and err(sh.expiry_seconds, "0", "days") and err(sh.expiry_seconds, "30", "seconds")
      and err(sh.expiry_seconds, "1", "minutes") is None and err(sh.expiry_seconds, "0.5", "minutes") and err(sh.expiry_seconds, "9999", "weeks"))
check("max clicks", sh.check_max_clicks("") is None and sh.check_max_clicks("5") == 5 and err(sh.check_max_clicks, "0") and err(sh.check_max_clicks, "-1") and err(sh.check_max_clicks, "2.5"))
check("describe", sh.describe_expiry(None) == "Never" and sh.describe_expiry(100, 200) == "Expired" and sh.describe_expiry(1000 + 2 * 86400 + 5, 1000) == "in 2 days"
      and sh.describe_expiry(1000 + 3600, 1000) == "in 1 hour" and sh.describe_expiry(1030, 1000) == "in under a minute" and sh.describe_expiry(1000 + 120, 1000) == "in 2 minutes")
check("iso", sh.iso(0) == "1970-01-01T00:00:00Z")
check("presets", dict(sh.EXPIRY_PRESETS)["1 day"] == 86400 and dict(sh.EXPIRY_PRESETS)["Never"] is None and sh.EXPIRY_PRESETS[-1][1] == "custom")

class R:
    def __init__(s, status, data=None, bad=False): s.status_code = status; s._d = data; s._bad = bad
    def json(s):
        if s._bad: raise ValueError("no json")
        return s._d
calls = []
def post_ok(url, **kw): calls.append((url, kw)); return R(201, {"short_url": "https://spoo.me/abc", "alias": "abc"})
r = sh.shorten("spoo", "example.com", expire_seconds=3600, alias="abc", max_clicks=3, now=1000, post=post_ok)
body = calls[0][1]["json"]
check("spoo request", calls[0][0] == sh.SPOO_URL and body == {"long_url": "https://example.com", "alias": "abc", "max_clicks": 3, "expire_after": 4600}, body)
check("spoo result", r["short_url"] == "https://spoo.me/abc" and r["expires"] == 4600 and r["max_clicks"] == 3 and r["provider"] == "spoo")
calls.clear(); sh.shorten("spoo", "https://a.com", post=post_ok)
check("no optional fields when unset", list(calls[0][1]["json"]) == ["long_url"])
check("spoo never expires", sh.shorten("spoo", "https://a.com", post=post_ok)["expires"] is None)
check("spoo 429", "Wait a minute" in (err(sh.shorten, "spoo", "https://a.com", post=lambda u, **k: R(429, {"error": "x", "code": "rate"})) or ""))
check("spoo 409", "already taken" in (err(sh.shorten, "spoo", "https://a.com", alias="abc", post=lambda u, **k: R(409, {"error": "exists", "code": "alias_conflict"})) or ""))
check("spoo 422", "refused" in (err(sh.shorten, "spoo", "https://a.com", post=lambda u, **k: R(422, {"detail": [{"msg": "bad url"}]})) or ""))
check("spoo error text", "nope" in (err(sh.shorten, "spoo", "https://a.com", post=lambda u, **k: R(400, {"error": "nope", "code": "x"})) or ""))
check("spoo non-json", "error 500" in (err(sh.shorten, "spoo", "https://a.com", post=lambda u, **k: R(500, bad=True)) or ""))
check("spoo odd body", "unexpected" in (err(sh.shorten, "spoo", "https://a.com", post=lambda u, **k: R(200, {"x": 1})) or ""))
def boom(u, **k): raise OSError("down")
check("spoo network", "could not be reached" in (err(sh.shorten, "spoo", "https://a.com", post=boom) or ""))
gcalls = []
def get_ok(url, **kw): gcalls.append((url, kw)); return R(200, {"shorturl": "https://is.gd/xyz"})
r = sh.shorten("isgd", "a.com/x", alias="hello_1", get=get_ok)
check("isgd request", gcalls[0][0] == "https://is.gd/create.php" and gcalls[0][1]["params"] == {"format": "json", "url": "https://a.com/x", "shorturl": "hello_1"})
check("isgd result", r["short_url"] == "https://is.gd/xyz" and r["expires"] is None and r["provider"] == "isgd")
sh.shorten("vgd", "a.com", get=get_ok); check("vgd host", gcalls[-1][0] == "https://v.gd/create.php")
check("isgd taken", "already taken" in (err(sh.shorten, "isgd", "a.com", alias="hello_1", get=lambda u, **k: R(200, {"errorcode": 2, "errormessage": "taken"})) or ""))
check("isgd rate", "Wait a minute" in (err(sh.shorten, "isgd", "a.com", get=lambda u, **k: R(200, {"errorcode": 3, "errormessage": "x"})) or ""))
check("isgd message", "blocked" in (err(sh.shorten, "isgd", "a.com", get=lambda u, **k: R(200, {"errorcode": 1, "errormessage": "blocked"})) or ""))
check("isgd junk", "error 502" in (err(sh.shorten, "isgd", "a.com", get=lambda u, **k: R(502, bad=True)) or ""))
check("isgd refuses expiry", "can't make links that expire" in (err(sh.shorten, "isgd", "a.com", expire_seconds=3600, get=get_ok) or ""))
check("isgd refuses clicks", err(sh.shorten, "vgd", "a.com", max_clicks=2, get=get_ok) is not None)
check("unknown provider", err(sh.shorten, "zzz", "a.com") is not None)
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
