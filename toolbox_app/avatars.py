"""Discord profile pictures for the tester list: downloaded when the list is opened, cached on disk.

Lookup order: your Discord bot token (the one saved in the Discord scraper tool) -> a public lookup
service -> Discord's default picture. If nothing works, the list shows a coloured circle with the initial.
"""
import io
import threading
import time

from toolbox_app.core import lazy_import
requests = lazy_import("requests", required=True)      # loaded the first time it is used, not while Toolbox starts

from toolbox_app.core import DATA_DIR

CACHE_DIR = DATA_DIR / "avatars"
MAX_AGE = 7 * 24 * 3600                     # look for a new picture after a week
API = "https://discord.com/api/v10"
CDN = "https://cdn.discordapp.com"
LOOKUP = "https://discordlookup.mesavirep.xyz/v1/user"      # public service, no key needed
HEADERS = {"User-Agent": "DiscordBot (https://github.com/johnkooper65-maker/Toolbox, 1.0)"}
PALETTE = ["#5865f2", "#3ba55d", "#e67e22", "#d6336c", "#0ea5e9", "#8e44ad"]


def default_token():
    """The token that is built in for the secret with the developer's picture and for the tester list (so they show real pictures before anybody has put
    a token in Settings). "" when this copy of Toolbox has none."""
    try:
        from toolbox_app import _discord_default
        return str(_discord_default.get() or "")
    except Exception:                                        # noqa: BLE001 - not there, or damaged: the public lookup is used instead
        return ""


def token_or_default(token):
    """The person's own token when there is one, else the built-in one."""
    return (token or "").strip() or default_token()


def cache_file(uid):
    return CACHE_DIR / f"{uid}.png"


def cached(uid):
    """(path, is_fresh) of the saved picture, or (None, False)."""
    p = cache_file(uid)
    if p.is_file() and p.stat().st_size > 0:
        return p, (time.time() - p.stat().st_mtime) < MAX_AGE
    return None, False


def default_avatar_url(uid):
    try:
        return f"{CDN}/embed/avatars/{(int(uid) >> 22) % 6}.png"
    except ValueError:
        return f"{CDN}/embed/avatars/0.png"


def find_url(uid, token=None, timeout=15):
    """The picture's address, or None."""
    if token:
        try:
            r = requests.get(f"{API}/users/{uid}", headers={**HEADERS, "Authorization": f"Bot {token}"}, timeout=timeout)
            if r.status_code == 200:
                h = r.json().get("avatar")
                return f"{CDN}/avatars/{uid}/{h}.png?size=128" if h else default_avatar_url(uid)
        except (requests.RequestException, ValueError):
            pass
    try:
        r = requests.get(f"{LOOKUP}/{uid}", headers=HEADERS, timeout=timeout)
        if r.status_code == 200:
            av = r.json().get("avatar")
            if isinstance(av, dict):
                if av.get("link"):
                    return av["link"].split("?")[0] + "?size=128"
                if av.get("id"):
                    return f"{CDN}/avatars/{uid}/{av['id']}.png?size=128"
            elif isinstance(av, str) and av:
                return f"{CDN}/avatars/{uid}/{av}.png?size=128"
    except (requests.RequestException, ValueError):
        pass
    return None


def download(uid, token=None):
    """Fetch and save the picture. Returns its path, or None if it couldn't be found."""
    url = find_url(uid, token)
    if not url:
        return None
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        if r.status_code != 200 or not r.content:
            return None
        from PIL import Image
        im = Image.open(io.BytesIO(r.content))
        im.load()
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        im.convert("RGBA").save(cache_file(uid), "PNG")        # also turns GIF/WebP into one still picture
        return cache_file(uid)
    except (requests.RequestException, OSError, ValueError):
        return None


def refresh_async(items, token, out):
    """Download every stale/missing picture in the background; each success is put in `out` as (uid, path)."""
    def work():
        for uid in items:
            if cached(uid)[1]:
                continue
            path = download(uid, token)
            if path:
                out.put((uid, path))
    threading.Thread(target=work, daemon=True).start()


def circle_image(path, size, letter="?", seed=0):
    """A round PIL image of the picture (or a coloured circle with the initial when there is none)."""
    from PIL import Image, ImageDraw, ImageFont
    big = size * 4
    if path:
        try:
            with Image.open(path) as im:
                face = im.convert("RGBA").resize((big, big), Image.LANCZOS)
        except OSError:
            face = None
    else:
        face = None
    if face is None:
        face = Image.new("RGBA", (big, big), PALETTE[seed % len(PALETTE)])
        d = ImageDraw.Draw(face)
        font = None
        for name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
            try:
                font = ImageFont.truetype(name, int(big * .5))
                break
            except OSError:
                continue
        d.text((big / 2, big / 2), (letter or "?")[:1].upper(), fill="white", font=font, anchor="mm")
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, big - 1, big - 1], fill=255)
    face.putalpha(mask)
    return face.resize((size, size), Image.LANCZOS)
