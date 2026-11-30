"""URL shortening.

Providers:
  spoo.me - short links that really expire: after a set time and/or a number of clicks (no account needed).
  is.gd / v.gd - short links with an optional custom name; these links do not expire.

`shorten(provider, url, ...)` returns {"short_url", "long_url", "provider", "created", "expires", "max_clicks"}.
`expires` is a Unix time (None = never). Every problem is raised as ShortenError with words a person can act on.
"""
import re
import time
from urllib.parse import urlsplit

PROVIDERS = {
    "spoo": {"label": "spoo.me (links can expire)", "expiry": True},
    "isgd": {"label": "is.gd (never expires)", "expiry": False},
    "vgd": {"label": "v.gd (never expires)", "expiry": False},
}
DEFAULT_PROVIDER = "spoo"
SPOO_URL = "https://spoo.me/api/v1/shorten"
ISGD_URL = "https://{host}/create.php"
MIN_EXPIRY = 60                      # seconds
MAX_EXPIRY = 10 * 365 * 86400
MAX_URL_LENGTH = 2048
EXPIRY_PRESETS = [("1 hour", 3600), ("1 day", 86400), ("1 week", 7 * 86400), ("30 days", 30 * 86400),
                  ("1 year", 365 * 86400), ("Never", None), ("Custom...", "custom")]
CUSTOM_UNITS = {"minutes": 60, "hours": 3600, "days": 86400, "weeks": 7 * 86400}
_ALIAS_RE = re.compile(r"^[A-Za-z0-9_-]{3,16}$")
_ISGD_ALIAS_RE = re.compile(r"^[A-Za-z0-9_]{5,30}$")


class ShortenError(Exception):
    pass


def normalize_url(text):
    """The address to shorten: a missing http(s):// is added, anything that cannot be a web address is refused."""
    url = (text or "").strip()
    if not url:
        raise ShortenError("Paste the link you want to shorten.")
    if re.search(r"\s", url):
        raise ShortenError("A link can't contain spaces.")
    if not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", url):
        if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", url) and "." not in url.split(":", 1)[0] and not re.match(
                r"^[^/]*\.[^/]*:\d+", url):
            raise ShortenError("Only web links (http:// or https://) can be shortened.")
        url = "https://" + url
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https"):
        raise ShortenError("Only web links (http:// or https://) can be shortened.")
    host = parts.hostname or ""
    if not host or ("." not in host and host != "localhost") or host.startswith(".") or host.endswith("."):
        raise ShortenError("That doesn't look like a web address.")
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local") or host.endswith(".internal"):
        raise ShortenError("That address only works on your own computer, so a short link to it would be useless.")
    if len(url) > MAX_URL_LENGTH:
        raise ShortenError("That link is too long.")
    return url


def check_alias(alias, provider):
    alias = (alias or "").strip()
    if not alias:
        return None
    if provider == "spoo":
        if not _ALIAS_RE.match(alias):
            raise ShortenError("The custom name needs 3 to 16 letters, numbers, - or _.")
    else:
        if not _ISGD_ALIAS_RE.match(alias):
            raise ShortenError("The custom name needs 5 to 30 letters, numbers or _.")
    return alias


def expiry_seconds(amount, unit):
    """A custom lifetime (e.g. 3, "days") in seconds, or a ShortenError."""
    try:
        n = float(str(amount).strip().replace(",", "."))
    except ValueError:
        raise ShortenError("Type a number for how long the link should work.") from None
    if unit not in CUSTOM_UNITS:
        raise ShortenError("Pick minutes, hours, days or weeks.")
    secs = int(n * CUSTOM_UNITS[unit])
    if n <= 0 or secs < MIN_EXPIRY:
        raise ShortenError("The link has to work for at least a minute.")
    if secs > MAX_EXPIRY:
        raise ShortenError("That is too long. Pick 10 years or less, or choose Never.")
    return secs


def check_max_clicks(text):
    text = str(text or "").strip()
    if not text:
        return None
    if not text.isdigit() or int(text) < 1:
        raise ShortenError("The number of clicks has to be a whole number of 1 or more.")
    return int(text)


def iso(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def describe_expiry(expires, now=None):
    """'Never', 'in 3 days', 'expired' ... for the history list."""
    if expires is None:
        return "Never"
    left = int(expires - (now if now is not None else time.time()))
    if left <= 0:
        return "Expired"
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if left >= size:
            n = left // size
            return f"in {n} {name}{'s' if n != 1 else ''}"
    return "in under a minute"


def _http_post(url, **kw):
    import requests
    return requests.post(url, **kw)


def _http_get(url, **kw):
    import requests
    return requests.get(url, **kw)


def _network_error(e):
    return ShortenError("The link service could not be reached. Check your internet connection and try again.")


def _json(resp):
    try:
        data = resp.json()
        return data if isinstance(data, (dict, list)) else {}
    except Exception:                                            # noqa: BLE001
        return {}


def _spoo_message(resp):
    data = _json(resp)
    status = getattr(resp, "status_code", 0)
    if status == 429:
        return "Too many links were made just now. Wait a minute and try again."
    if isinstance(data, dict):
        if status == 409 or str(data.get("code", "")).lower() in ("alias_conflict", "conflict"):
            return "That custom name is already taken. Pick another one."
        if isinstance(data.get("detail"), list) and data["detail"]:
            first = data["detail"][0]
            msg = first.get("msg", "") if isinstance(first, dict) else str(first)
            return f"The link service refused it: {msg}".rstrip(": ")
        if data.get("error"):
            return f"The link service said: {data['error']}"
    return f"The link service did not accept it (error {status})."


def shorten_spoo(url, *, expire_seconds=None, alias=None, max_clicks=None, now=None, post=None):
    now = time.time() if now is None else now
    body = {"long_url": url}
    if alias:
        body["alias"] = alias
    if max_clicks:
        body["max_clicks"] = int(max_clicks)
    expires = None
    if expire_seconds:
        expires = int(now + expire_seconds)
        body["expire_after"] = expires
    try:
        resp = (post or _http_post)(SPOO_URL, json=body, headers={"Accept": "application/json",
                                                                  "User-Agent": "Toolbox"}, timeout=20)
    except Exception as e:                                       # noqa: BLE001
        raise _network_error(e) from e
    status = getattr(resp, "status_code", 0)
    if status not in (200, 201):
        raise ShortenError(_spoo_message(resp))
    data = _json(resp)
    short = data.get("short_url") if isinstance(data, dict) else None
    if not isinstance(short, str) or not short.startswith("http"):
        raise ShortenError("The link service sent back something unexpected.")
    return {"short_url": short, "long_url": url, "provider": "spoo", "created": now, "expires": expires,
            "max_clicks": int(max_clicks) if max_clicks else None}


def shorten_isgd(url, *, alias=None, host="is.gd", now=None, get=None):
    now = time.time() if now is None else now
    params = {"format": "json", "url": url}
    if alias:
        params["shorturl"] = alias
    try:
        resp = (get or _http_get)(ISGD_URL.format(host=host), params=params, headers={"User-Agent": "Toolbox"},
                                  timeout=20)
    except Exception as e:                                       # noqa: BLE001
        raise _network_error(e) from e
    data = _json(resp)
    if isinstance(data, dict) and data.get("shorturl"):
        return {"short_url": data["shorturl"], "long_url": url, "provider": "isgd" if host == "is.gd" else "vgd",
                "created": now, "expires": None, "max_clicks": None}
    msg = data.get("errormessage", "") if isinstance(data, dict) else ""
    if isinstance(data, dict) and data.get("errorcode") == 2 and alias:
        raise ShortenError("That custom name is already taken. Pick another one.")
    if isinstance(data, dict) and data.get("errorcode") == 3:
        raise ShortenError("Too many links were made just now. Wait a minute and try again.")
    raise ShortenError(f"The link service said: {msg}" if msg else
                       f"The link service did not accept it (error {getattr(resp, 'status_code', 0)}).")


def shorten(provider, url, *, expire_seconds=None, alias=None, max_clicks=None, now=None, post=None, get=None):
    if provider not in PROVIDERS:
        raise ShortenError("Pick a link service.")
    url = normalize_url(url)
    alias = check_alias(alias, provider)
    if provider == "spoo":
        return shorten_spoo(url, expire_seconds=expire_seconds, alias=alias, max_clicks=max_clicks, now=now, post=post)
    if expire_seconds or max_clicks:
        raise ShortenError("This service can't make links that expire. Use spoo.me for that.")
    return shorten_isgd(url, alias=alias, host="is.gd" if provider == "isgd" else "v.gd", now=now, get=get)
