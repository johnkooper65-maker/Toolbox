"""Append {English: {lang: text}} tables to toolbox_app/locales/<lang>.py (only keys that aren't there yet)."""
import ast, re, sys
LOC = "/home/claude/stage/toolbox/toolbox_app/locales/%s.py"
LANGS = ["nl", "de", "zh", "ja", "fr", "sv", "da", "it", "ru", "ar"]

def current(lang):
    return ast.literal_eval(open(LOC % lang, encoding="utf-8").read().split("STRINGS = ", 1)[1])

def add(table, replace=False):
    """table: {english: {lang: text}} (a missing language is an error). Returns number of rows added per language."""
    added = {}
    for lang in LANGS:
        path = LOC % lang
        src = open(path, encoding="utf-8").read()
        have = current(lang)
        rows = []
        for en, tr in table.items():
            if lang not in tr:
                raise SystemExit(f"missing {lang} for {en[:50]!r}")
            if en in have and not replace:
                continue
            if en.count("{}") != tr[lang].count("{}"):
                raise SystemExit(f"placeholder mismatch {lang}: {en[:50]!r}")
            rows.append(f"    {en!r}: {tr[lang]!r},\n")
        if rows:
            assert src.rstrip().endswith("}")
            body = src.rstrip()[:-1]
            open(path, "w", encoding="utf-8").write(body + "".join(rows) + "}\n")
        added[lang] = len(rows)
    return added

def drop(keys):
    for lang in LANGS:
        path = LOC % lang
        src = open(path, encoding="utf-8").read()
        for k in keys:
            lines = src.split("\n")
            kept = [ln for ln in lines if not ln.startswith("    " + repr(k) + ":")]
            src = "\n".join(kept)
        open(path, "w", encoding="utf-8").write(src)
