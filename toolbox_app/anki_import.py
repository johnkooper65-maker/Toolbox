"""Reads Anki's .apkg files (no windows in here): the decks in them, their cards, pictures and sounds.

An .apkg is a zip file: `collection.anki2` / `collection.anki21` is an SQLite database with the notes, cards, note types and
decks, and `media` says which numbered file in the zip is which picture or sound. Anki's very newest format
(`collection.anki21b`) is not read; Anki can write the older one ("Support older Anki versions" when exporting).

What comes over: every card as a front and a back (reversed cards and cloze deletions too), the first picture on the front, a
sound. What does not: the progress in Anki (cards come in as new), tags, and the looks of Anki's card templates.
"""
import html
import json
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile

from toolbox_app import elearning as el

MAX_DB_BYTES = 400 * 1024 * 1024
MAX_MEDIA_BYTES = 40 * 1024 * 1024
MAX_MEDIA_TOTAL = 300 * 1024 * 1024
SPECIAL = {"frontside", "tags", "deck", "subdeck", "card", "type", "fulldeck", "cardflag"}


class AnkiError(Exception):
    """A file that can't be read: the message says why in plain words."""


NEWER_FORMAT = ("This deck was saved in Anki's newest format, which Toolbox can't read yet. In Anki choose File > Export, "
                "tick \"Support older Anki versions\", and export it again.")


# ------------------------------------------------------------------------------------------------ the text of a field
IMG_RE = re.compile(r"""<img\b[^>]*?\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.I)
SOUND_RE = re.compile(r"\[sound:([^\]]+)\]", re.I)
CLOZE_RE = re.compile(r"\{\{c(\d+)::(.*?)(?:::(.*?))?\}\}", re.S)


def field_parts(raw):
    """(text, [picture names], [sound names]) of one Anki field (HTML)."""
    raw = raw or ""
    images = [next(g for g in m.groups() if g) for m in IMG_RE.finditer(raw) if any(m.groups())]
    sounds = [s.strip() for s in SOUND_RE.findall(raw)]
    t = SOUND_RE.sub("", raw)
    t = re.sub(r"(?i)<img\b[^>]*>", "", t)
    t = re.sub(r"(?is)<(script|style).*?</\1>", "", t)
    t = re.sub(r"(?i)<br\s*/?>|</(div|p|li|tr|h[1-6])>|<(div|p|li|tr|h[1-6])\b[^>]*>", "\n", t)
    t = re.sub(r"<[^>]*>", "", t)
    t = html.unescape(t).replace("\xa0", " ")
    t = "\n".join(line.strip() for line in t.splitlines())
    t = re.sub(r"\n{2,}", "\n", t).strip()
    return t, [html.unescape(i) for i in images], sounds


def cloze_numbers(text):
    return sorted({int(m.group(1)) for m in CLOZE_RE.finditer(text)})


def cloze_card(text, number):
    """(front, back) for deletion number `number` of a cloze text: the sentence with a gap, and what goes in the gap."""
    answers = []

    def front(m):
        if int(m.group(1)) == number:
            answers.append(m.group(2))
            return "[%s]" % (m.group(3) if m.group(3) else "...")
        return m.group(2)
    f = CLOZE_RE.sub(front, text)
    return f, ", ".join(answers)


# ------------------------------------------------------------------------------------------------ templates
def template_fields(model, ordinal):
    """(names of the fields on the question, names of the fields on the answer) of a card of a note type."""
    flds = [f.get("name", "") for f in model.get("flds", [])]
    tmpls = model.get("tmpls", [])
    if not 0 <= ordinal < len(tmpls):
        return [], []

    def names(fmt, inputs_too):
        out = []
        for tok in re.findall(r"\{\{([^}]+)\}\}", fmt or ""):
            tok = tok.strip()
            if not tok or tok[0] in "#^/!":
                continue
            parts = [p.strip() for p in tok.split(":")]
            if parts[0].lower() == "type" and not inputs_too:
                continue
            name = parts[-1]
            if name.lower() in SPECIAL or name not in flds or name in out:
                continue
            out.append(name)
        return out
    q = names(tmpls[ordinal].get("qfmt"), False)
    a = [n for n in names(tmpls[ordinal].get("afmt"), True) if n not in q]
    if not q and flds:
        q = [flds[0]]
        a = [n for n in a if n not in q]
    if not a:
        a = [n for n in flds if n not in q]
    return q, a


# ------------------------------------------------------------------------------------------------ the file
def _pick_database(zf):
    names = {n.lower(): n for n in zf.namelist()}
    if "collection.anki21" in names:
        return names["collection.anki21"]
    if "collection.anki2" in names:
        return names["collection.anki2"]
    if "collection.anki21b" in names:
        raise AnkiError(NEWER_FORMAT)
    raise AnkiError("That file is not an Anki deck (no collection inside).")


def _media_map(zf):
    try:
        data = json.loads(zf.read("media").decode("utf-8"))
    except (KeyError, ValueError, UnicodeDecodeError):
        return {}
    return {str(v): str(k) for k, v in data.items() if isinstance(v, str)} if isinstance(data, dict) else {}


def read_apkg(path, limit=el.CARD_LIMIT):
    """The decks in an .apkg file: ({"name", "cards": [{"f", "b", "hint", "img", "snd"}], "media": {file name: bytes}}, ...), plus a
    dict of notes (what was left out). Raises AnkiError with a plain message when the file can't be read."""
    try:
        zf = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as e:
        raise AnkiError("That file is not an Anki deck (it is not a zip file).") from e
    with zf:
        dbname = _pick_database(zf)
        if zf.getinfo(dbname).file_size > MAX_DB_BYTES:
            raise AnkiError("That deck is too big to import.")
        media_numbers = _media_map(zf)
        tmp = tempfile.mkdtemp(prefix="toolbox_anki_")
        try:
            dbpath = os.path.join(tmp, "collection.db")
            with open(dbpath, "wb") as f:
                f.write(zf.read(dbname))
            decks, notes = _read_database(dbpath, limit)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        _attach_media(zf, decks, media_numbers, notes)
    return decks, notes


def _read_database(dbpath, limit):
    try:
        con = sqlite3.connect(dbpath)
        con.row_factory = sqlite3.Row
        col = con.execute("select models, decks from col").fetchone()
    except sqlite3.Error as e:
        raise AnkiError("That deck could not be read (damaged, or an unknown Anki version).") from e
    try:
        models = {str(k): v for k, v in json.loads(col["models"]).items()}
        deck_names = {str(k): str(v.get("name", "")) for k, v in json.loads(col["decks"]).items()}
    except (ValueError, AttributeError, TypeError) as e:
        con.close()
        raise AnkiError("That deck could not be read (its note types are missing).") from e
    notes = {"skipped": 0, "left_out_pictures": 0, "cards": 0}
    by_deck = {}
    total = 0
    try:
        rows = con.execute("select c.did, c.ord, n.mid, n.flds from cards c join notes n on n.id = c.nid order by c.did, c.id")
        for row in rows:
            if total >= limit:
                break
            card = _make_card(row["flds"], models.get(str(row["mid"])), int(row["ord"]), notes)
            if card is None:
                notes["skipped"] += 1
                continue
            d = by_deck.setdefault(str(row["did"]), {"cards": [], "seen": set()})
            key = (card["f"].casefold(), card["b"].casefold(), card.get("img", ""))
            if key in d["seen"]:
                notes["skipped"] += 1
                continue
            d["seen"].add(key)
            d["cards"].append(card)
            total += 1
    except sqlite3.Error as e:
        raise AnkiError("That deck could not be read (damaged, or an unknown Anki version).") from e
    finally:
        con.close()
    if total == 1 and any("update to the latest anki" in c["f"].lower() or "update to the latest anki" in c["b"].lower()
                          for d in by_deck.values() for c in d["cards"]):
        raise AnkiError(NEWER_FORMAT)                       # the stub that Anki puts next to a file of the newest format
    out = []
    for did, d in by_deck.items():
        name = deck_names.get(did, "") or "Imported deck"
        out.append({"name": name.replace("::", " > ")[:80], "cards": d["cards"], "media": {}})
    notes["cards"] = total
    return out, notes


def _make_card(flds, model, ordinal, notes):
    if not isinstance(model, dict):
        return None
    fields = str(flds or "").split("\x1f")
    names = [f.get("name", "") for f in model.get("flds", [])]
    value = {n: fields[i] if i < len(fields) else "" for i, n in enumerate(names)}
    if model.get("type") == 1:                              # cloze
        raw = fields[0] if fields else ""
        text = _strip_html_keep_cloze(raw)
        if ordinal + 1 not in cloze_numbers(text):
            return None
        front, back = cloze_card(text, ordinal + 1)
        extra = field_parts(fields[1])[0] if len(fields) > 1 else ""
        _t, imgs, snds = field_parts(raw)
        card = {"f": front.strip(), "b": back.strip(), "hint": extra[:300]}
        if snds:
            card["snd"] = snds[0]
        if imgs:
            card["img"] = imgs[0]
        return card if card["f"] and card["b"] else None
    q_names, a_names = template_fields(model, ordinal)
    if not q_names:
        return None
    front_texts, back_texts, front_imgs, back_imgs, front_snds, back_snds = [], [], [], [], [], []
    for n in q_names:
        t, imgs, snds = field_parts(value.get(n, ""))
        if t:
            front_texts.append(t)
        front_imgs += imgs
        front_snds += snds
    for n in a_names:
        t, imgs, snds = field_parts(value.get(n, ""))
        if t:
            back_texts.append(t)
        back_imgs += imgs
        back_snds += snds
    f, b = "\n".join(front_texts), "\n".join(back_texts)
    if not b and back_imgs and not f:
        return None
    card = {"f": f, "b": b, "hint": ""}
    if front_imgs:
        card["img"] = front_imgs[0]
    if back_imgs:
        notes["left_out_pictures"] += len(back_imgs)
    snd = (back_snds or front_snds or [""])[0]
    if snd:
        card["snd"] = snd
    if not card["b"]:
        return None
    if not card["f"] and "img" not in card:
        return None
    return card


def _strip_html_keep_cloze(raw):
    """The text of a cloze field with its HTML removed but the {{c1::...}} parts kept (the tags might be inside them)."""
    t = re.sub(r"(?i)<br\s*/?>|</(div|p|li)>", "\n", raw)
    t = re.sub(r"<[^>]*>", "", t)
    t = SOUND_RE.sub("", t)
    return html.unescape(t).replace("\xa0", " ").strip()


def _attach_media(zf, decks, numbers, notes):
    """Read the pictures and sounds the cards use into each deck's `media` (what is missing or too big is left off the card)."""
    total = 0
    for d in decks:
        for card in d["cards"]:
            for key in ("img", "snd"):
                name = card.get(key)
                if not name:
                    continue
                safe = el.media_name(name)
                number = numbers.get(name)
                data = None
                if safe and number is not None and safe not in d["media"]:
                    try:
                        info = zf.getinfo(number)
                        if info.file_size <= MAX_MEDIA_BYTES and total + info.file_size <= MAX_MEDIA_TOTAL:
                            data = zf.read(number)
                            total += len(data)
                    except KeyError:
                        data = None
                elif safe in d["media"]:
                    data = d["media"][safe]
                if data:
                    d["media"][safe] = data
                    card[key] = safe
                else:
                    card.pop(key, None)
                    notes["missing_media"] = notes.get("missing_media", 0) + 1
        d["cards"] = [c for c in d["cards"] if c.get("b") and (c.get("f") or c.get("img"))]
