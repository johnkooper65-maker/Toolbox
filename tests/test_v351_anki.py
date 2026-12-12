"""V35.1: reading Anki .apkg files (made here with sqlite + zipfile)."""
import os, sys, json, sqlite3, zipfile, tempfile
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import anki_import as ai, elearning as el
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)
tmp = tempfile.mkdtemp()
def model(mid, name, flds, tmpls, typ=0):
    return {"id": mid, "name": name, "type": typ, "flds": [{"name": f, "ord": i} for i, f in enumerate(flds)],
            "tmpls": [{"name": t[0], "ord": i, "qfmt": t[1], "afmt": t[2]} for i, t in enumerate(tmpls)]}
MODELS = {
 "1": model(1, "Basic", ["Front", "Back"], [("Card 1", "{{Front}}", "{{FrontSide}}<hr id=answer>{{Back}}")]),
 "2": model(2, "Basic (and reversed card)", ["Front", "Back"], [("Card 1", "{{Front}}", "{{FrontSide}}<hr id=answer>{{Back}}"), ("Card 2", "{{Back}}", "{{FrontSide}}<hr id=answer>{{Front}}")]),
 "3": model(3, "Cloze", ["Text", "Back Extra"], [("Cloze", "{{cloze:Text}}", "{{cloze:Text}}<br>{{Back Extra}}")], 1),
 "4": model(4, "Basic (type in the answer)", ["Front", "Back"], [("Card 1", "{{Front}}<br>{{type:Back}}", "{{Front}}<hr id=answer>{{type:Back}}")]),
 "5": model(5, "Picture", ["Word", "Picture", "Sound", "Notes"], [("Card 1", "{{Picture}}", "{{FrontSide}}<hr>{{Word}}{{Sound}}{{#Notes}}<br>{{Notes}}{{/Notes}}")]),
}
DECKS = {"1": {"id": 1, "name": "Default"}, "10": {"id": 10, "name": "Spanish::Food"}, "11": {"id": 11, "name": "Science"}}
def build(path, notes, cards, media=None, dbname="collection.anki2", models=MODELS):
    db = os.path.join(tmp, "c.db")
    if os.path.exists(db): os.remove(db)
    con = sqlite3.connect(db)
    con.execute("create table col (id integer, crt integer, mod integer, scm integer, ver integer, dty integer, usn integer, ls integer, conf text, models text, decks text, dconf text, tags text)")
    con.execute("create table notes (id integer primary key, guid text, mid integer, mod integer, usn integer, tags text, flds text, sfld text, csum integer, flags integer, data text)")
    con.execute("create table cards (id integer primary key, nid integer, did integer, ord integer, mod integer, usn integer, type integer, queue integer, due integer, ivl integer, factor integer, reps integer, lapses integer, left integer, odue integer, odid integer, flags integer, data text)")
    con.execute("insert into col values (1,0,0,0,11,0,0,0,'{}',?,?,'{}','{}')", (json.dumps(models), json.dumps(DECKS)))
    for nid, mid, flds in notes:
        con.execute("insert into notes values (?,?,?,0,0,'',?,?,0,0,'')", (nid, str(nid), mid, "\x1f".join(flds), flds[0]))
    for cid, (nid, did, ordv) in enumerate(cards, 100):
        con.execute("insert into cards values (?,?,?,?,0,0,0,0,0,0,2500,0,0,0,0,0,0,'')", (cid, nid, did, ordv))
    con.commit(); con.close()
    with zipfile.ZipFile(path, "w") as z:
        z.write(db, dbname)
        z.writestr("media", json.dumps({str(i): n for i, (n, _) in enumerate((media or {}).items())}))
        for i, (n, data) in enumerate((media or {}).items()):
            z.writestr(str(i), data)
notes = [
 (1, 1, ["Hello", "Hola"]),
 (2, 2, ["cat", "gato"]),
 (3, 3, ["The capital of <b>France</b> is {{c1::Paris}} and of Spain {{c2::Madrid::city}}.", "Both are in Europe"]),
 (4, 4, ["dog", "perro"]),
 (5, 5, ['rojo', '<img src="red.png">', "[sound:rojo.mp3]", "colour"]),
 (6, 1, ["<div>line one</div><div>line &amp; two</div>", "A<br>B &lt;3"]),
 (7, 1, ["Hello", "Hola"]),                                 # duplicate
 (8, 1, ["", "no front"]),                                  # unusable
 (9, 5, ["azul", '<img src="missing.png">', "[sound:nope.mp3]", ""]),
 (10, 1, ["Ejemplo", 'pic <img src="back.jpg">']),          # a picture on the back only
]
cards = [(1, 1, 0), (2, 10, 0), (2, 10, 1), (3, 11, 0), (3, 11, 1), (4, 1, 0), (5, 10, 0), (6, 1, 0), (7, 1, 0), (8, 1, 0), (9, 10, 0), (10, 1, 0)]
path = os.path.join(tmp, "a.apkg")
build(path, notes, cards, {"red.png": b"PNGDATA", "rojo.mp3": b"MP3DATA", "back.jpg": b"JPG"})
decks, info = ai.read_apkg(path)
by = {d["name"]: d for d in decks}
check("decks by name, :: becomes >", set(by) == {"Default", "Spanish > Food", "Science"}, set(by))
D = {c["f"]: c for c in by["Default"]["cards"]}
check("basic card", D["Hello"]["b"] == "Hola")
check("duplicates and unusable are skipped", sum(1 for c in by["Default"]["cards"] if c["f"] == "Hello") == 1 and not any(c["b"] == "no front" for c in by["Default"]["cards"]), info)
check("HTML becomes text lines", "line one\nline & two" in D and D["line one\nline & two"]["b"] == "A\nB <3", list(D))
S = {c["f"]: c for c in by["Spanish > Food"]["cards"]}
check("reversed note gives two cards", S["cat"]["b"] == "gato" and S["gato"]["b"] == "cat", list(S))
sci = by["Science"]["cards"]
check("cloze: one card per deletion, front has a gap", len(sci) == 2 and sci[0]["f"] == "The capital of France is [...] and of Spain Madrid." and sci[0]["b"] == "Paris", sci)
check("cloze 2 uses the hint and shows the other answer", sci[1]["f"] == "The capital of France is Paris and of Spain [city]." and sci[1]["b"] == "Madrid")
check("back extra becomes the hint", sci[0]["hint"] == "Both are in Europe")
check("type-in-answer: the typed field is the answer, not the question", D["dog"]["b"] == "perro" and "perro" not in D["dog"]["f"], D["dog"])
pic = next(c for c in by["Spanish > Food"]["cards"] if c.get("img") == "red.png")
check("picture on the front, word and note on the back, sound kept", pic["f"] == "" and pic["b"] == "rojo\ncolour" and pic.get("snd") == "rojo.mp3", pic)
check("media bytes are read", by["Spanish > Food"]["media"] == {"red.png": b"PNGDATA", "rojo.mp3": b"MP3DATA"}, by["Spanish > Food"]["media"].keys())
check("a card whose only front (a picture) is missing is dropped, and the loss is counted", not any(c["b"] == "azul" for c in by["Spanish > Food"]["cards"]) and info.get("missing_media") == 2, info)
check("a picture only on the back is reported as left out", info["left_out_pictures"] == 1 and D["Ejemplo"]["b"] == "pic", (info, D["Ejemplo"]))
check("every card is usable by the engine", all(el.clean_card(dict(c, id="x")) for d in decks for c in d["cards"]))
# ---- newer format / stub / not a zip / empty
p2 = os.path.join(tmp, "b.apkg"); build(p2, notes, cards, dbname="collection.anki21b")
try: ai.read_apkg(p2); ok = False
except ai.AnkiError as e: ok = "Support older Anki versions" in str(e)
check("the newest format gives an explaining message", ok)
p3 = os.path.join(tmp, "c.apkg"); build(p3, [(1, 1, ["Please update to the latest Anki version, then import the .colpkg/.apkg file again.", "x"])], [(1, 1, 0)])
try: ai.read_apkg(p3); ok = False
except ai.AnkiError as e: ok = "newest format" in str(e)
check("the stub next to a newest-format file is recognised", ok)
p4 = os.path.join(tmp, "d.apkg"); open(p4, "wb").write(b"not a zip")
try: ai.read_apkg(p4); ok = False
except ai.AnkiError as e: ok = "not an Anki deck" in str(e)
check("a non-zip is refused politely", ok)
p5 = os.path.join(tmp, "e.apkg")
with zipfile.ZipFile(p5, "w") as z: z.writestr("hello.txt", "x")
try: ai.read_apkg(p5); ok = False
except ai.AnkiError as e: ok = "no collection" in str(e)
check("a zip without a collection is refused politely", ok)
p6 = os.path.join(tmp, "f.apkg")
with zipfile.ZipFile(p6, "w") as z: z.writestr("collection.anki2", "garbage")
try: ai.read_apkg(p6); ok = False
except ai.AnkiError as e: ok = "could not be read" in str(e)
check("a damaged database is refused politely", ok)
# anki21 beats anki2
p7 = os.path.join(tmp, "g.apkg"); build(p7, notes, cards, dbname="collection.anki21")
check("collection.anki21 is read", len(ai.read_apkg(p7)[0]) == 3)
# the limit
d3, _ = ai.read_apkg(path, limit=3)
check("a card limit is respected", sum(len(d["cards"]) for d in d3) <= 3)
check("field_parts", ai.field_parts('a<br>b<img src=\'x.png\'>[sound:y.mp3]&amp;') == ("a\nb&", ["x.png"], ["y.mp3"]), ai.field_parts('a<br>b<img src=\'x.png\'>[sound:y.mp3]&amp;'))
check("template_fields handles {{#section}} and hint:", ai.template_fields(model(9, "x", ["A", "B", "C"], [("t", "{{hint:A}}{{#B}}{{B}}{{/B}}", "{{FrontSide}}{{C}}")]), 0) == (["A", "B"], ["C"]))
print("FAILS:", FAILS)
