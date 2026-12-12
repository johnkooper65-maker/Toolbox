"""Learn from text (no windows in here): suggests flash cards from an article or notes you paste in.

It works offline with simple rules (no AI): definitions ("X is ..."), glossary lines ("Term: meaning"), facts with a year or a number
(the gap is the number), and sentences with a **bold** or capitalised key term (the gap is the term). The person looks at the
suggestions and keeps the good ones.
"""
import re

MIN_SENTENCE = 25
MAX_SENTENCE = 240
PRONOUNS = {"it", "this", "that", "they", "he", "she", "there", "these", "those", "we", "you", "i", "its", "their", "his", "her",
            "which", "who", "what", "here", "one", "some", "many", "most", "such", "each", "both", "another"}
ABBREV = re.compile(r"\b(?:e\.g|i\.e|etc|vs|Dr|Mr|Mrs|Ms|Prof|St|Mt|Jr|Sr|U\.S|U\.K|No|Fig|approx|ca|c)\.$", re.I)
DEF_RE = re.compile(
    r"^(?P<term>[A-Z0-9][^,;:()\"]{1,60}?)\s+(?P<verb>is defined as|is known as|stands for|refers to|means|is|are|was|were)\s+"
    r"(?P<def>(?:an?|the|any|one)\s.+|[a-z0-9].+)$")
YEAR_RE = re.compile(r"\b(1[0-9]{3}|20[0-9]{2})\b")
NUMBER_RE = re.compile(r"\b(\d[\d,.]*\s?(?:%|percent|km|kilometres|kilometers|miles|metres|meters|kg|tons|tonnes|years|days|hours|minutes|million|billion|thousand))\b", re.I)
BOLD_RE = re.compile(r"\*\*([^*]{2,60})\*\*|__([^_]{2,60})__")
GLOSS_RE = re.compile(r"^(?P<term>[^:\-–—=]{1,60}?)\s*(?::|\s[-–—]\s|=)\s*(?P<def>\S.{2,300})$")
PROPER_RE = re.compile(r"(?<=[a-z,;] )((?:[A-Z][\w'’-]+)(?: (?:of |de |von |the )?[A-Z][\w'’-]+){0,3})")


def clean_text(text):
    t = str(text or "").replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    t = re.sub(r"\[\d+\]", "", t)                                  # footnote marks like [12]
    return t


def split_sentences(text):
    """The sentences of a text (a line break that is not at the end of a sentence joins lines, as in copied web pages)."""
    out = []
    for block in _blocks(clean_text(text)):
        pieces = re.split(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9*_])", block)
        buf = ""
        for p in pieces:
            buf = (buf + " " + p).strip() if buf else p.strip()
            if ABBREV.search(buf.rstrip("\"')]")):
                continue
            out.append(buf)
            buf = ""
        if buf:
            out.append(buf)
    return [s.strip() for s in out if s.strip()]


def _blocks(text):
    """The paragraphs of a text. A line that is a heading or a list item stands alone; the lines of a paragraph that was wrapped
    at the end of every line (copied from a PDF) are joined."""
    out, cur = [], ""
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            if cur:
                out.append(cur)
            cur = ""
            continue
        item = bool(re.match(r"([-*•]|\d+[.)])\s", s))
        if cur and not item and len(cur) >= 60 and not re.search(r"[.!?:][\"')\]]*$", cur):
            cur += " " + s                                         # the paragraph goes on
            continue
        if cur:
            out.append(cur)
        cur = s
    if cur:
        out.append(cur)
    return out


def _unmark(s):
    return re.sub(r"\*\*|__", "", s)


def _end(s):
    return s.strip().rstrip(".").strip()


def _term_ok(term):
    words = term.split()
    return 1 <= len(words) <= 6 and words[0].lower() not in PRONOUNS and not re.search(r"\d{4}", term) and len(term) >= 2


def definition_of(sentence):
    """(front, back) when the sentence says what something is, else None."""
    s = _unmark(sentence).strip()
    if not MIN_SENTENCE <= len(s) <= MAX_SENTENCE:
        return None
    m = DEF_RE.match(s)
    if not m:
        return None
    term, verb, meaning = m.group("term").strip(), m.group("verb"), _end(m.group("def"))
    term = re.sub(r"^(The|An?)\s", lambda x: x.group(1).lower() + " ", term)
    if not _term_ok(term) or len(meaning) < 8:
        return None
    if verb in ("is", "are", "was", "were"):
        first = meaning.split()[0].lower().strip(",.")
        if len(term.split()) > 4 or not (re.match(r"(?:an?|the|one|any|those|these)$", first) or
                                         (first.isalpha() and not first.endswith(("ed", "ing", "ly")) and first not in PRONOUNS)):
            return None
    if verb == "means":
        front = "What does %s mean?" % term
    elif verb == "stands for":
        front = "What does %s stand for?" % term
    elif verb == "refers to":
        front = "What does %s refer to?" % term
    else:
        front = "What %s %s?" % ("are" if verb in ("are", "were") else "is" if verb in ("is", "is known as", "is defined as") else "was", term)
        if verb in ("is known as", "is defined as"):
            front = "What is %s?" % term
    return front, meaning[0].upper() + meaning[1:]


def glossary_of(line):
    """(front, back) from a 'Term: meaning' line, else None."""
    s = _unmark(line).strip().lstrip("-*•0123456789.) ").strip()
    m = GLOSS_RE.match(s)
    if not m:
        return None
    term, meaning = m.group("term").strip(), m.group("def").strip()
    if not _term_ok(term) or len(meaning) < 3 or len(term.split()) > 5 or term.endswith((".", "?", "!")):
        return None
    if re.search(r"\b(?:http|www)\b", term, re.I) or term.lower().startswith(("note", "example", "tip", "warning", "source", "figure")):
        return None
    return term, meaning


def fact_of(sentence):
    """(front with a gap, the missing number) from a sentence with a year or a number."""
    s = _unmark(sentence).strip()
    if not MIN_SENTENCE + 10 <= len(s) <= MAX_SENTENCE:
        return None
    years = YEAR_RE.findall(s)
    if len(years) == 1:
        y = years[0]
        return s.replace(y, "_____", 1), y
    nums = NUMBER_RE.findall(s)
    if len(nums) == 1:
        n = nums[0].strip()
        return s.replace(n, "_____", 1), n
    return None


def cloze_of(sentence):
    """(front with a gap, the key term) from a sentence with a bold or capitalised term in the middle."""
    raw = sentence.strip()
    m = BOLD_RE.search(raw)
    score = 3
    if m:
        term = (m.group(1) or m.group(2)).strip()
    else:
        s = raw
        found = [x for x in PROPER_RE.findall(s) if len(x) >= 4 and x.split()[0].lower() not in PRONOUNS]
        if not found:
            return None
        term = max(found, key=len)
        score = 1
    s = _unmark(raw)
    if not MIN_SENTENCE + 10 <= len(s) <= MAX_SENTENCE or term not in s or s.startswith(term) and not m:
        return None
    return s.replace(term, "_____", 1), term, score


KIND_SCORE = {"glossary": 9, "definition": 8, "bold": 7, "fact": 5, "cloze": 3}


def suggest_cards(text, existing=None, limit=40):
    """Suggested cards from a text: a list of {"f", "b", "kind", "source"} in the order of the text, the best `limit` of them.
    `existing` is a list of (front, back) pairs the deck already has (they are not suggested again)."""
    have = {(f.casefold().strip(), b.casefold().strip()) for f, b in (existing or [])}
    fronts = {f.casefold().strip() for f, _ in (existing or [])}
    found = []
    seen = set()

    def add(order, kind, f, b, source):
        key = (f.casefold().strip(), b.casefold().strip())
        if key in have or key in seen or f.casefold().strip() in fronts:
            return
        seen.add(key)
        found.append({"f": f, "b": b, "kind": kind, "source": source, "order": order, "score": KIND_SCORE[kind]})

    t = clean_text(text)
    order = 0
    glossary_lines = 0
    for line in t.split("\n"):                                    # glossary lines first: "Term: meaning"
        if len(line.strip()) < 6 or len(line.strip()) > 320:
            continue
        g = glossary_of(line)
        if g and not re.search(r"[.!?]\s+[A-Z]", line.strip()[:-1]):
            order += 1
            glossary_lines += 1
            add(order, "glossary", g[0], g[1], line.strip())
    skip_sentences = {x["source"] for x in found}
    for sentence in split_sentences(t):
        order += 1
        if sentence in skip_sentences:
            continue
        if BOLD_RE.search(sentence):                              # a term the writer made bold is the point of the sentence
            c = cloze_of(sentence)
            if c:
                add(order, "bold", c[0], c[1], sentence)
                continue
        d = definition_of(sentence)
        if d:
            add(order, "definition", d[0], d[1], sentence)
            continue
        fact = fact_of(sentence)
        if fact:
            add(order, "fact", fact[0], fact[1], sentence)
            continue
        c = cloze_of(sentence)
        if c:
            add(order, "cloze", c[0], c[1], sentence)
    found.sort(key=lambda x: (-x["score"], x["order"]))
    best = found[:max(0, limit)]
    best.sort(key=lambda x: x["order"])
    return best


KIND_NAMES = {"glossary": "Term and meaning", "definition": "Definition", "bold": "Key term (bold)", "fact": "Year or number",
              "cloze": "Name in a sentence"}
