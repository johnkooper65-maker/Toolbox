"""Sharing an E-learning deck (no windows in here): as one file, or as a short code to paste into a message.

* File (`.toolboxdeck`): a zip with deck.json (name and cards) and the deck's pictures and sounds. No progress is in it, so the
  person who opens it starts every card as new.
* Code (`TBD1-...`): the cards' text, squeezed small and made printable. Pictures and sounds do not fit in a code, so a code is
  for text cards. Nothing is sent anywhere: you copy the code and send it yourself.
"""
import base64
import json
import os
import re
import zipfile
import zlib

from toolbox_app import elearning as el

EXT = ".toolboxdeck"
FORMAT = "toolbox-deck"
CODE_PREFIX = "TBD1-"
CODE_SOFT_LIMIT = 6000                      # characters: a longer code still works, but a file is the better way
CODE_MAX_CARDS = 5000
MAX_JSON_BYTES = 40 * 1024 * 1024
MAX_FILE_BYTES = 40 * 1024 * 1024
MAX_TOTAL_BYTES = 300 * 1024 * 1024


class ShareError(Exception):
    """A deck or code that can't be used: the message says why in plain words."""


def card_for_sharing(card):
    """The parts of a card that are shared: its words, picture and sound (never its progress)."""
    out = {"f": card["f"], "b": card["b"]}
    if card.get("hint"):
        out["hint"] = card["hint"]
    for key in ("img", "snd", "say"):
        if card.get(key):
            out[key] = card[key]
    return out


# ------------------------------------------------------------------------------------------------ the file
def write_file(deck, media_folder_of, path):
    """Write the deck as one file. `media_folder_of(name)` gives the full path of a picture or sound by its name (or None).
    Returns (cards, media files written, media files missing)."""
    cards = [card_for_sharing(c) for c in deck.cards]
    wrote = missing = 0
    tmp = path + ".tmp"
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("deck.json", json.dumps({"format": FORMAT, "version": 1, "name": deck.name, "cards": cards}, ensure_ascii=False))
            done = set()
            for c in cards:
                for key in ("img", "snd"):
                    name = c.get(key)
                    if not name or name in done:
                        continue
                    done.add(name)
                    src = media_folder_of(name)
                    if src and os.path.isfile(src):
                        z.write(src, "media/" + name)
                        wrote += 1
                    else:
                        missing += 1
        os.replace(tmp, path)
    except OSError as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise ShareError("The file could not be written: %s" % e) from e
    return len(cards), wrote, missing


def read_file(path):
    """(name, [card dicts], {media name: bytes}) from a shared deck file."""
    try:
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as e:
        raise ShareError("That is not a Toolbox deck file.") from e
    with z:
        try:
            info = z.getinfo("deck.json")
        except KeyError:
            raise ShareError("That is not a Toolbox deck file (deck.json is missing).") from None
        if info.file_size > MAX_JSON_BYTES:
            raise ShareError("That deck file is too big.")
        try:
            data = json.loads(z.read("deck.json").decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            raise ShareError("That deck file is damaged.") from e
        name, cards = _cards_of(data)
        media, total = {}, 0
        for item in z.infolist():
            if not item.filename.startswith("media/") or item.is_dir():
                continue
            short = el.media_name(item.filename[len("media/"):])
            if not short or item.file_size > MAX_FILE_BYTES or total + item.file_size > MAX_TOTAL_BYTES:
                continue
            media[short] = z.read(item)
            total += item.file_size
    for c in cards:                                   # a card can only use files that came with the deck
        for key in ("img", "snd"):
            if c.get(key) and c[key] not in media:
                c.pop(key)
        if not c["f"] and not c.get("img"):
            c["f"] = c["b"]
    return name, cards, media


def _cards_of(data):
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ShareError("That is not a Toolbox deck file.")
    name = str(data.get("name") or "Shared deck").strip()[:80] or "Shared deck"
    out = []
    for raw in (data.get("cards") or [])[:el.CARD_LIMIT]:
        if not isinstance(raw, dict):
            continue
        f, b = str(raw.get("f", "")).strip(), str(raw.get("b", "")).strip()
        img = el.media_name(raw.get("img"))
        if not b or (not f and not img):
            continue
        card = {"f": f, "b": b, "hint": str(raw.get("hint", "")).strip()}
        if img:
            card["img"] = img
        snd = el.media_name(raw.get("snd"))
        if snd:
            card["snd"] = snd
        if raw.get("say"):
            card["say"] = 1
        out.append(card)
    if not out:
        raise ShareError("There are no cards in that deck.")
    return name, out


# ------------------------------------------------------------------------------------------------ the code
def make_code(deck):
    """(code, info): the text of the deck's cards as a short code. info: cards, characters, dropped (cards that have a picture or a
    sound, which a code can't carry), long (True when a file is the better way)."""
    rows, dropped = [], 0
    for c in deck.cards[:CODE_MAX_CARDS]:
        if not c["f"]:
            continue                                  # only a picture on the front: nothing to put in a code
        rows.append([c["f"], c["b"]] + ([c["hint"]] if c.get("hint") else []))
        if c.get("img") or c.get("snd"):
            dropped += 1
    if not rows:
        raise ShareError("This deck has no text cards to put in a code. Share it as a file instead.")
    raw = json.dumps({"n": deck.name, "c": rows}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    code = CODE_PREFIX + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii").rstrip("=")
    return code, {"cards": len(rows), "characters": len(code), "dropped": dropped, "long": len(code) > CODE_SOFT_LIMIT,
                  "cut": len(deck.cards) > CODE_MAX_CARDS}


def read_code(text):
    """(name, [card dicts]) from a code (spaces, line breaks and a missing end are forgiven)."""
    t = re.sub(r"\s+", "", str(text or ""))
    if not t[:len(CODE_PREFIX)].upper() == CODE_PREFIX:
        raise ShareError("That does not look like a deck code (it should start with %s)." % CODE_PREFIX)
    body = t[len(CODE_PREFIX):]
    if not body or not re.fullmatch(r"[A-Za-z0-9_\-]+", body):
        raise ShareError("That deck code has characters that can't be in one. Copy it again, all of it.")
    try:
        packed = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        d = zlib.decompressobj()
        raw = d.decompress(packed, MAX_JSON_BYTES)
        if d.unconsumed_tail:
            raise ShareError("That deck code is too big.")
        if not d.eof:                                  # the end of the code is missing
            raise ValueError("cut short")
        data = json.loads(raw.decode("utf-8"))
    except ShareError:
        raise
    except (ValueError, zlib.error, UnicodeDecodeError):
        raise ShareError("That deck code is damaged or cut short. Copy it again, all of it.") from None
    rows = data.get("c") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ShareError("That deck code is damaged.")
    cards = []
    for row in rows[:CODE_MAX_CARDS]:
        if isinstance(row, list) and len(row) >= 2 and str(row[0]).strip() and str(row[1]).strip():
            cards.append({"f": str(row[0]).strip(), "b": str(row[1]).strip(), "hint": str(row[2]).strip() if len(row) > 2 else ""})
    if not cards:
        raise ShareError("There are no cards in that deck code.")
    return str(data.get("n") or "Shared deck").strip()[:80] or "Shared deck", cards
