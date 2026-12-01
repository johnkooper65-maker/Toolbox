"""LoversLab sign-in and downloads (18+). LoversLab is an Invision Community forum: downloads need a signed-in member.
The password is only used to sign in and is never saved; what is kept is the session cookie, in Toolbox's own data folder."""
import html
import http.cookiejar
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from toolbox_app import modmgr_engine as me

BASE = "https://www.loverslab.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Toolbox-ModManager"
MAX_DOWNLOAD = 2_000_000_000


class LLError(me.ModError):
    pass


def _root_domain(host):
    """loverslab.com for www.loverslab.com (an IP address stays as it is)."""
    if re.fullmatch(r"[\d.]+", host):
        return host
    return ".".join(host.split(".")[-2:])


def clean_ua(ua):
    """A browser's User-Agent text, or "" when it does not look like one (it is sent back to LoversLab as it is)."""
    ua = str(ua or "").strip()
    if 10 <= len(ua) <= 300 and ua.isascii() and ua.isprintable() and ua.startswith("Mozilla/"):
        return ua
    return ""


class LLSession:
    def __init__(self, cookie_file):
        self.file = Path(cookie_file)
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.ua = UA
        self._headers()
        self._load()

    def _headers(self):
        self.opener.addheaders = [("User-Agent", self.ua), ("Accept-Language", "en")]

    # ---- cookies on disk
    def _load(self):
        try:
            rows = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(rows, dict):                                   # {"ua": browser's user agent, "cookies": [...]}
            self.ua = clean_ua(rows.get("ua")) or UA
            self._headers()
            rows = rows.get("cookies")
        for r in rows if isinstance(rows, list) else []:
            try:
                self.jar.set_cookie(http.cookiejar.Cookie(0, r["name"], r["value"], None, False, r["domain"], True, r["domain"].startswith("."),
                                                          r.get("path", "/"), True, bool(r.get("secure")), r.get("expires"), r.get("expires") is None,
                                                          None, None, {}))
            except (KeyError, TypeError):
                continue

    def save(self):
        rows = [{"name": c.name, "value": c.value, "domain": c.domain, "path": c.path, "secure": c.secure, "expires": c.expires}
                for c in self.jar if _root_domain(urllib.parse.urlparse(BASE).hostname or "") in c.domain]
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps({"ua": self.ua if self.ua != UA else "", "cookies": rows}), encoding="utf-8")
            try:
                os.chmod(self.file, 0o600)
            except OSError:
                pass
        except OSError:
            pass

    def cookie(self, name):
        for c in self.jar:
            if c.name == name:
                return c.value
        return ""

    def logged_in(self):
        try:
            return int(self.cookie("ips4_member_id") or 0) > 0
        except ValueError:
            return False

    def import_cookies(self, cookies, ua=""):
        """Take over a session the person made in their own browser (captcha and 2-step sign-in done there). `cookies` is the
        browser extension's list of {name, value, domain, path, secure, expirationDate}. Only LoversLab's own cookies are used."""
        host = urllib.parse.urlparse(BASE).hostname or ""
        root = _root_domain(host)
        if not isinstance(cookies, list) or len(cookies) > 200:
            raise LLError("The browser sent no usable cookies.")
        fresh = http.cookiejar.CookieJar()
        for r in cookies:
            try:
                name, value = str(r["name"]), str(r["value"])
                domain = str(r.get("domain") or host).lower()
                bare = domain.lstrip(".")
                path = str(r.get("path") or "/")
                exp = r.get("expirationDate")
                exp = int(exp) if isinstance(exp, (int, float)) and not isinstance(exp, bool) else None
            except (KeyError, TypeError, ValueError):
                continue
            if not (bare == root or bare.endswith("." + root)) or not name or len(name) > 100 or len(value) > 4096:
                continue
            if any(ord(ch) < 33 or ord(ch) == 127 or ch in ";," for ch in name) or any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
                continue
            if not path.startswith("/") or len(path) > 200:
                path = "/"
            fresh.set_cookie(http.cookiejar.Cookie(0, name, value, None, False, domain, True, domain.startswith("."), path, True,
                                                   bool(r.get("secure")), exp, exp is None, None, None, {}))
        if not any(c.name == "ips4_member_id" and c.value.isdigit() and int(c.value) > 0 for c in fresh):
            raise LLError("That browser is not signed in to LoversLab yet. Sign in there first.")
        self.jar.clear()
        for c in fresh:
            self.jar.set_cookie(c)
        self.ua = clean_ua(ua) or UA
        self._headers()
        self.save()

    def logout(self):
        self.jar.clear()
        self.ua = UA
        self._headers()
        try:
            self.file.unlink()
        except OSError:
            pass

    # ---- requests
    def _open(self, url, data=None, timeout=40):
        if not url.startswith(BASE + "/") and url != BASE:
            raise LLError("That address is not on LoversLab.")
        req = urllib.request.Request(url, data=data)
        if data is not None:
            req.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            resp = self.opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise LLError("LoversLab refused the request (are you signed in, and allowed to see this file?).") from None
            raise LLError(f"LoversLab answered with an error ({e.code}).") from None
        except (urllib.error.URLError, OSError) as e:
            raise LLError("LoversLab could not be reached.") from e
        if not resp.geturl().startswith(BASE):
            resp.close()
            raise LLError("LoversLab sent the request somewhere else; stopped.")
        return resp

    def _text(self, url, data=None):
        with self._open(url, data) as r:
            return r.read(3_000_000).decode("utf-8", "replace")

    # ---- signing in
    def login(self, email, password):
        page = self._text(f"{BASE}/login/")
        fields = {}
        for m in re.finditer(r"<input[^>]*type=['\"]hidden['\"][^>]*>", page):
            n = re.search(r"name=['\"]([^'\"]+)['\"]", m.group(0))
            v = re.search(r"value=['\"]([^'\"]*)['\"]", m.group(0))
            if n and n.group(1) in ("csrfKey", "ref", "login__standard_submitted"):
                fields.setdefault(n.group(1), html.unescape(v.group(1)) if v else "")
        if "csrfKey" not in fields:
            raise LLError("The LoversLab sign-in page looks different than expected.")
        fields.update({"login__standard_submitted": "1", "auth": email, "password": password, "remember_me": "1", "remember_me_checkbox": "1"})
        body = self._text(f"{BASE}/login/", urllib.parse.urlencode(fields).encode())
        if self.logged_in():
            self.save()
            return self.member_name(body)
        low = body.lower()
        if "captcha" in low:
            raise LLError("LoversLab wants a captcha check. Press \"Sign in with my browser\" below: you sign in on LoversLab itself.")
        if "two-step" in low or "verification code" in low or "authenticator" in low:
            raise LLError("This account uses 2-step sign-in. Press \"Sign in with my browser\" below: you sign in on LoversLab itself.")
        err = re.search(r"ipsType_warning[^>]*>\s*([^<]{3,200})<", body) or re.search(r"class=['\"]ipsMessage[^>]*>\s*([^<]{3,200})<", body)
        raise LLError(me.html_to_text(err.group(1)) if err else "The email or password was not accepted.")

    def member_name(self, page=None):
        try:
            page = page or self._text(BASE + "/")
        except LLError:
            return ""
        m = re.search(r"data-ipsMenu-id=['\"]elUserLink['\"][^>]*>\s*(?:<[^>]+>\s*)*([^<]{2,40})<", page) or re.search(r"alt=['\"]([^'\"]{2,40})'s profile photo", page)
        return html.unescape(m.group(1)).strip() if m else ""

    # ---- files of a mod
    FILE_EXT = r"(?:zip|rar|7z|7zip|zipx|tar|gz|tgz|bz2|xz|vpk|pak|ucas|utoc|sig|dll|lua|json|toml|exe|png|jpg|gif|mp4|txt|pdf)"
    SIZE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(TB|GB|MB|KB|B)\b", re.I)

    @classmethod
    def _row_text(cls, page, start, end, floor=0, ceil=None):
        """The text of the list row a download link sits in: one line for every element, so a file's name stands on a line of its own.
        The row ends where the next link begins and starts after the one before (`floor`, `ceil`), so rows never share text."""
        ceil = len(page) if ceil is None else ceil
        lo = max((page.rfind(t, floor, start) for t in ("<li", "<tr", "<article")), default=-1)
        lo = lo if lo >= 0 else max(floor, start - 600)
        if start - lo > 4000:
            lo = max(floor, start - 600)
        nxt = [i for i in (page.find(t, end, ceil) for t in ("<li", "<tr", "<article")) if i >= 0]
        hi = min(nxt) if nxt and min(nxt) - end < 4000 else min(ceil, end + 300)
        chunk = re.sub(r"<(script|style)\b.*?</\1>", " ", page[lo:hi], flags=re.S | re.I)
        chunk = re.sub(r"<[^>]+>", "\n", chunk)
        return [ln.strip() for ln in html.unescape(chunk).replace("\xa0", " ").split("\n") if ln.strip()]

    @classmethod
    def _row_file(cls, lines):
        """(file name, size in bytes) found in the lines of a row; '' and 0 when it shows none."""
        name, size = "", 0
        for ln in lines:
            m = re.search(r"(\d+(?:[.,]\d+)?)\s*(TB|GB|MB|KB|B)\b\)?\s*$", ln, re.I) if not size else None
            if m and len(ln) < 200:
                num = float(m.group(1).replace(",", "."))
                size = int(num * {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3, "TB": 1024 ** 4}[m.group(2).upper()])
            if not name and len(ln) <= 160 and re.search(r"\.%s\s*$" % cls.FILE_EXT, ln, re.I):
                name = ln
        if not name:                                                  # "name.rar (1.2 GB)" or "name.rar - 1.2 GB" on one line
            for ln in lines:
                m = re.match(r"^(.{1,120}?\.%s)\b" % cls.FILE_EXT, ln, re.I)
                if m:
                    name = m.group(1)
                    break
        return name.strip(), size

    @staticmethod
    def _links(page):
        out, seen = [], set()
        found = list(re.finditer(r"<a\b[^>]*href=['\"]([^'\"]*do=download[^'\"]*)['\"][^>]*>(.*?)</a>", page, re.S))
        for k, m in enumerate(found):
            url = html.unescape(m.group(1))
            if url.startswith("//"):
                url = urllib.parse.urlparse(BASE).scheme + ":" + url
            else:
                url = urllib.parse.urljoin(BASE + "/", url)
            if url in seen or not url.startswith(BASE):
                continue
            seen.add(url)
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            label = me.html_to_text(re.sub(r"<[^>]+>", " ", m.group(2))).strip()
            title = re.search(r"title=['\"]([^'\"]+)['\"]", m.group(0))
            floor = found[k - 1].end() if k else 0
            ceil = found[k + 1].start() if k + 1 < len(found) else len(page)
            fname, size = LLSession._row_file(LLSession._row_text(page, m.start(), m.end(), floor, ceil))
            out.append({"url": url, "rid": (q.get("r") or [""])[0], "size": size,
                        "name": fname or label or (html.unescape(title.group(1)) if title else "")})
        return out

    def files(self, page_url):
        """[{name, url}] for the file page of a mod (needs a signed-in session)."""
        if not self.logged_in():
            raise LLError("Sign in to LoversLab first.")
        page = self._text(page_url)
        links = self._links(page)
        withr = [l for l in links if l["rid"]]
        listing = page                                                # the text the file names were read from (kept if they are not understood)
        if not withr and links:
            try:                                                     # a mod with several files: the plain link lists them
                listing = self._text(links[0]["url"])
                withr = [l for l in self._links(listing) if l["rid"]]
            except LLError:
                withr = []
        use = withr or links[:1]
        if not use:
            me.mm_dump("loverslab-page.html", page)
            me.mm_log(f"LoversLab: no download link on {page_url} (page kept in modmanager.loverslab-page.html)")
            raise LLError("No download link was found on that page (it may need a different account level).")
        files = []
        for i, l in enumerate(use, 1):
            name = re.sub(r"^\s*(download|download this file)\s*", "", l["name"], flags=re.I).strip() or f"File {i}"
            url = l["url"]
            if "csrfKey" not in url:
                key = self.cookie("ips4_csrf") or ""
                if key:
                    url += ("&" if "?" in url else "?") + "csrfKey=" + key
            files.append({"name": name[:90], "url": url, "size": l.get("size", 0)})
        me.mm_log(f"LoversLab: {len(files)} file(s) on {page_url}: " + "; ".join(f"{f['name']} ({f['size']})" for f in files[:10]))
        if all(re.fullmatch(r"File \d+", f["name"]) for f in files):             # no real names were found: keep the page for a look
            where = me.mm_dump("loverslab-files.html", listing)
            me.mm_log(f"LoversLab: file names were not recognised on {page_url}; page kept in {where}")
        return files

    def download(self, url, dest_dir, progress=None, reuse=True):
        """Download one file into dest_dir, return its path. A file of the same name and size that is already there (an earlier
        install of this mod) is not downloaded again, unless `reuse` is False (an update always fetches the new file)."""
        if not self.logged_in():
            raise LLError("Sign in to LoversLab first.")
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        with self._open(url, timeout=60) as r:
            ctype = r.headers.get("Content-Type", "")
            disp = r.headers.get("Content-Disposition", "")
            if "text/html" in ctype and "attachment" not in disp.lower():
                page = r.read(2_000_000).decode("utf-8", "replace")
                nxt = next((l["url"] for l in self._links(page) if "confirm=1" in l["url"] or l["rid"]), None)
                if nxt is None:
                    raise LLError("LoversLab did not give a file (a terms page or a login is in the way). Open the page in your browser once.")
                return self.download(nxt, dest_dir, progress, reuse) if nxt != url else self._fail()
            m = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", disp)
            name = me.safe_name(urllib.parse.unquote(m.group(1))) if m else me.safe_name(os.path.basename(urllib.parse.urlparse(r.geturl()).path)) or "mod.zip"
            total = int(r.headers.get("Content-Length") or 0)
            if total > MAX_DOWNLOAD:
                raise LLError("That file is too large.")
            path = dest_dir / name
            if reuse and total and path.is_file() and path.stat().st_size == total:
                if progress:
                    progress(total, total)
                return path                                         # already here from an earlier install: nothing to fetch
            part = path.with_name(path.name + ".part")              # a half download never looks like the file
            done, last = 0, 0.0
            try:
                with open(part, "wb") as f:
                    while True:
                        chunk = r.read(1024 * 1024)
                        if not chunk:
                            break
                        done += len(chunk)
                        if done > MAX_DOWNLOAD:
                            raise LLError("That file is too large.")
                        f.write(chunk)
                        now = time.monotonic()
                        if progress and now - last >= 0.2:
                            last = now
                            progress(done, total)
                if total and done != total:                         # the connection dropped: a short file must never pass as the download
                    raise LLError("The download was cut off before the end. Try again.")
                if progress:
                    progress(done, total or done)
                os.replace(part, path)
            except BaseException:
                try:
                    part.unlink()
                except OSError:
                    pass
                raise
        return path

    @staticmethod
    def _fail():
        raise LLError("LoversLab did not give a file.")
