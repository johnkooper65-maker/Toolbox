"""Translate a piece of text with a free online service that needs no key. MyMemory is asked first, Lingva (an open
front end for Google Translate) is the fallback. `get(url, params, headers, timeout)` can be replaced (tests)."""
import re

USER_AGENT = "Toolbox/34 (https://github.com/johnkooper65-maker/Toolbox)"
MYMEMORY = "https://api.mymemory.translated.net/get"
LINGVA = "https://lingva.ml/api/v1"
CHUNK = 450                         # MyMemory takes about 500 characters per request

LANGUAGES = [("English", "en"), ("Dutch", "nl"), ("German", "de"), ("French", "fr"), ("Spanish", "es"), ("Italian", "it"),
             ("Portuguese", "pt"), ("Swedish", "sv"), ("Danish", "da"), ("Norwegian", "no"), ("Polish", "pl"),
             ("Russian", "ru"), ("Ukrainian", "uk"), ("Turkish", "tr"), ("Arabic", "ar"), ("Hindi", "hi"),
             ("Japanese", "ja"), ("Korean", "ko"), ("Chinese (simplified)", "zh-CN")]
# the OCR reader's language names -> the translator's codes
OCR_TO_CODE = {"eng": "en", "deu": "de", "fra": "fr", "spa": "es", "ita": "it", "nld": "nl", "por": "pt", "swe": "sv",
               "dan": "da", "rus": "ru", "jpn": "ja", "chi_sim": "zh-CN", "ara": "ar"}


class TranslateError(Exception):
    pass


def code_for(name):
    return dict(LANGUAGES).get(name, "en")


def chunks(text, size=CHUNK):
    """Cut the text into pieces of at most `size` characters at line or sentence ends."""
    out, cur = [], ""
    for part in re.split(r"(?<=[.!?。！？\n])\s*", text.strip()):
        if not part:
            continue
        while len(part) > size:                       # one endless sentence: cut at a space
            cut = part.rfind(" ", 0, size)
            cut = size if cut < size // 2 else cut
            if cur:
                out.append(cur)
                cur = ""
            out.append(part[:cut].strip())
            part = part[cut:].strip()
        if len(cur) + len(part) + 1 > size and cur:
            out.append(cur)
            cur = part
        else:
            cur = f"{cur} {part}".strip()
    if cur:
        out.append(cur)
    return out


def _default_get(url, params, headers, timeout):
    import requests
    return requests.get(url, params=params, headers=headers, timeout=timeout)


def _mymemory(piece, source, target, get, timeout):
    pair = f"{source if source != 'auto' else 'Autodetect'}|{target}"
    r = get(MYMEMORY, {"q": piece, "langpair": pair}, {"User-Agent": USER_AGENT}, timeout)
    if r.status_code != 200:
        raise TranslateError(f"MyMemory answered with an error ({r.status_code}).")
    data = r.json()
    status = str(data.get("responseStatus", "200"))
    out = str((data.get("responseData") or {}).get("translatedText") or "")
    if status != "200" or not out or out.upper().startswith("MYMEMORY WARNING") or "QUERY LENGTH LIMIT" in out.upper():
        raise TranslateError("MyMemory has no more free translations for today." if "ALL AVAILABLE" in out.upper()
                             else f"MyMemory could not translate this ({status}).")
    return out


def _lingva(piece, source, target, get, timeout):
    from urllib.parse import quote
    url = f"{LINGVA}/{source}/{target}/{quote(piece, safe='')}"
    r = get(url, None, {"User-Agent": USER_AGENT}, timeout)
    if r.status_code != 200:
        raise TranslateError(f"Lingva answered with an error ({r.status_code}).")
    out = str((r.json() or {}).get("translation") or "")
    if not out:
        raise TranslateError("Lingva sent nothing back.")
    return out


PROVIDERS = [("MyMemory", _mymemory), ("Lingva", _lingva)]


def translate(text, target, source="auto", get=None, timeout=12):
    """Returns (translation, service name). Raises TranslateError with a sentence for the person."""
    text = str(text or "").strip()
    if not text:
        raise TranslateError("There is no text to translate.")
    if source == target:
        return text, ""
    get = get or _default_get
    parts = chunks(text)
    last = "Couldn't reach a translation service."
    for name, fn in PROVIDERS:
        try:
            return "\n".join(fn(p, source, target, get, timeout) for p in parts), name
        except TranslateError as e:
            last = str(e)
        except Exception as e:                           # noqa: BLE001 - offline, timeouts, odd answers
            last = f"Couldn't reach {name} ({e.__class__.__name__})."
    raise TranslateError(last + " Try again in a minute.")
