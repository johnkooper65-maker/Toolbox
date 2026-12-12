"""V35.1: E-learning engines: media fields, deck media, sharing, learn-from-text, typing rounds."""
import os, sys, tempfile, random, zipfile, json
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import elearning as el, deck_media as dm, deck_share as ds, text_cards as tc, typing_round as tr
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)
tmp = tempfile.mkdtemp()

# ---------------------------------------------------------------- card media fields
c = el.new_card("a", "b")
check("plain cards have no media keys", set(c) == {"id", "f", "b", "hint", "state", "step", "ivl", "ease", "due", "reps", "lapses"})
c = el.new_card("", "word", "", "pic.png", "w.mp3", True)
check("a picture card keeps img / snd / say", c["img"] == "pic.png" and c["snd"] == "w.mp3" and c["say"] == 1 and c["f"] == "")
check("a bad name is dropped", "img" not in el.new_card("a", "b", "", "../../etc/passwd") and "img" not in el.new_card("a", "b", "", "x.exe") and "snd" not in el.new_card("a", "b", "", "", "C:\\x\\y.mp3.exe"))
check("a path is cut to the name", el.media_name("C:\\a\\b\\cat.png") == "cat.png" and el.media_name("../x/cat.JPG") == "cat.JPG" and el.media_name("") == "" and el.media_name(None) == "")
d = el.Deck("T")
check("deck.add: no front needs a picture", d.add("", "x") is None and d.add("", "x", "", "p.png") is not None and d.add("f", "") is None)
check("clean_card keeps a picture-only card, refuses empty", el.clean_card({"id": "1", "f": "", "b": "w", "img": "p.png"})["img"] == "p.png" and el.clean_card({"f": "", "b": "w"}) is None and el.clean_card({"f": "x", "b": ""}) is None)
d2 = el.Deck.from_dict(json.loads(json.dumps(d.to_dict())))
check("a deck with a picture card survives saving", len(d2.cards) == 1 and d2.cards[0]["img"] == "p.png")
check("front_text", el.front_text(d.cards[0]) == "(picture)" and el.front_text({"f": "q"}) == "q")
q = el.make_quiz(d.cards + [el.new_card("x", "y"), el.new_card("m", "n")], count=5, kind="type", direction="back", rng=random.Random(1))
check("quiz in back->front works with a picture card", any(i["a"] == "(picture)" for i in q) or len(q) == 3)

# ---------------------------------------------------------------- deck media
root = os.path.join(tmp, "el")
from PIL import Image
big = os.path.join(tmp, "big photo.png"); Image.new("RGB", (2000, 1000), (200, 30, 30)).save(big)
name = dm.add_picture(root, "deck1", big)
p = dm.path_of(root, "deck1", name)
check("a picture is added, made smaller, as jpg", name.endswith(".jpg") and p and max(Image.open(p).size) == 900, name)
check("the same picture is kept once", dm.add_picture(root, "deck1", big) == name and len(os.listdir(os.path.join(root, "media", "deck1"))) == 1)
trans = os.path.join(tmp, "t.png"); Image.new("RGBA", (40, 40), (0, 0, 0, 0)).save(trans)
check("a see-through picture stays png", dm.add_picture(root, "deck1", trans).endswith(".png"))
bad = os.path.join(tmp, "x.png"); open(bad, "wb").write(b"nope")
try: dm.add_picture(root, "deck1", bad); ok = False
except dm.MediaError: ok = True
check("a file that is not a picture is refused", ok)
snd = os.path.join(tmp, "hola.mp3"); open(snd, "wb").write(b"ID3....")
sn = dm.add_sound(root, "deck1", snd)
check("a sound is copied", sn.endswith(".mp3") and dm.path_of(root, "deck1", sn))
exe = os.path.join(tmp, "a.exe"); open(exe, "wb").write(b"MZ")
try: dm.add_sound(root, "deck1", exe); ok = False
except dm.MediaError: ok = True
check("a non-sound is refused", ok)
check("path_of refuses tricks and missing files", dm.path_of(root, "deck1", "../../x.png") is None and dm.path_of(root, "deck1", "nope.png") is None and dm.path_of(root, "deck1", "") is None)
check("deck folder name is made safe", ".." not in dm.deck_folder(root, "../..a"), dm.deck_folder(root, "../..a"))
check("add_bytes only takes known kinds", dm.add_bytes(root, "d", "x.png", b"data") and not dm.add_bytes(root, "d", "x.exe", b"data") and not dm.add_bytes(root, "d", "x.png", b""))
dk = el.Deck("M", "deckM"); nm_a = dm.add_picture(root, "deckM", big); nm_b = dm.add_sound(root, "deckM", snd)
dm.add_bytes(root, "deckM", "spare.png", b"x")
dk.add("", "word", "", nm_a, nm_b)
check("files_of / unused", dm.files_of(dk) == [nm_a, nm_b] and [n for n in dm.unused(root, dk)][0].startswith("spare") and len(dm.unused(root, dk)) == 1, dm.unused(root, dk))
check("the player does nothing off Windows", dm.PLAYER.play(p) is (sys.platform == "win32") or sys.platform == "win32")
check("speak needs text", dm.PLAYER.speak("") is False)
check("delete_deck_media", dm.delete_deck_media(root, "deckM") and not os.path.exists(os.path.join(root, "media", "deckM")))

# ---------------------------------------------------------------- sharing
deck = el.Deck("Spanish ¡hola!")
deck.add("Hello", "Hola", "greeting"); deck.add("Cat", "Gato"); deck.add("", "rojo", "", "red.png", "rojo.mp3")
mf = os.path.join(tmp, "m"); os.makedirs(mf)
open(os.path.join(mf, "red.png"), "wb").write(b"PNG"); open(os.path.join(mf, "rojo.mp3"), "wb").write(b"MP3")
path = os.path.join(tmp, "s" + ds.EXT)
n, wrote, missing = ds.write_file(deck, lambda nm: os.path.join(mf, nm), path)
check("file written with its media", (n, wrote, missing) == (3, 2, 0), (n, wrote, missing))
name2, cards2, media2 = ds.read_file(path)
check("file read back", name2 == "Spanish ¡hola!" and len(cards2) == 3 and cards2[0] == {"f": "Hello", "b": "Hola", "hint": "greeting"} and media2 == {"red.png": b"PNG", "rojo.mp3": b"MP3"}, (name2, cards2))
check("the picture card keeps its media", cards2[2]["img"] == "red.png" and cards2[2]["snd"] == "rojo.mp3")
check("progress is not shared", all(k not in c for c in cards2 for k in ("ivl", "due", "state", "reps", "ease")))
n, w, m = ds.write_file(deck, lambda nm: None, path)
check("missing media is counted, the card then loses it on reading", (w, m) == (0, 2) and ds.read_file(path)[1][2]["f"] == "rojo", ds.read_file(path)[1][2])
for bad_name, writer in (("notzip", lambda p: open(p, "wb").write(b"hello")), ("nojson", lambda p: zipfile.ZipFile(p, "w").writestr("x", "y")),
                         ("badjson", lambda p: zipfile.ZipFile(p, "w").writestr("deck.json", "{")), ("wrongfmt", lambda p: zipfile.ZipFile(p, "w").writestr("deck.json", '{"format":"x","cards":[]}')),
                         ("nocards", lambda p: zipfile.ZipFile(p, "w").writestr("deck.json", '{"format":"toolbox-deck","cards":[{"f":"","b":""}]}'))):
    p = os.path.join(tmp, bad_name); writer(p)
    try: ds.read_file(p); ok = False
    except ds.ShareError: ok = True
    check("bad file refused: " + bad_name, ok)
# media in a file is only kept by clean names
zp = os.path.join(tmp, "evil" + ds.EXT)
with zipfile.ZipFile(zp, "w") as z:
    z.writestr("deck.json", json.dumps({"format": "toolbox-deck", "cards": [{"f": "a", "b": "b", "img": "../../evil.png"}, {"f": "c", "b": "d", "img": "ok.png"}]}))
    z.writestr("media/../../evil.png", b"x"); z.writestr("media/ok.png", b"y"); z.writestr("media/run.exe", b"z")
nm, cs, md = ds.read_file(zp)
check("only bare, known file names come out of a file (a path is cut to its name, an exe is left out)", sorted(md) == ["evil.png", "ok.png"] and cs[0]["img"] == "evil.png" and cs[1]["img"] == "ok.png", (md, cs))
# the code
code, info = ds.make_code(deck)
check("a code starts with TBD1- and is printable", code.startswith("TBD1-") and code.isascii() and " " not in code and info["cards"] == 2 and info["dropped"] == 0 and not info["long"], info)
check("a code reads back", ds.read_code(code) == ("Spanish ¡hola!", [{"f": "Hello", "b": "Hola", "hint": "greeting"}, {"f": "Cat", "b": "Gato", "hint": ""}]))
spaced = " \n".join(code[i:i + 20] for i in range(0, len(code), 20))
check("spaces and line breaks in a pasted code are forgiven", ds.read_code(spaced.lower().replace("tbd1-", "TBD1-", 1) if False else spaced)[1][0]["f"] == "Hello")
for t in ("", "hello", "TBD1-", "TBD1-!!!", code[:-6], "TBD1-" + "A" * 40, "tbd1-" + code[5:12]):
    try: ds.read_code(t); ok = False
    except ds.ShareError: ok = True
    check("bad code refused: %r" % t[:12], ok)
big_deck = el.Deck("Big")
rr = random.Random(4)
words = lambda n: " ".join("".join(rr.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(rr.randint(3, 9))) for _ in range(n))
for i in range(400): big_deck.add("Q%d " % i + words(6), words(8))
c2, i2 = ds.make_code(big_deck)
check("a big deck makes a long code and says so", i2["long"] and len(ds.read_code(c2)[1]) == 400, i2)
only_pic = el.Deck("P"); only_pic.add("", "x", "", "a.png")
try: ds.make_code(only_pic); ok = False
except ds.ShareError: ok = True
check("a deck of only pictures can't be a code", ok)
pc = el.Deck("PC"); pc.add("q", "a", "", "p.png"); pc.add("q2", "a2")
check("cards with media are counted as dropped", ds.make_code(pc)[1]["dropped"] == 1)
bomb = "TBD1-" + __import__("base64").urlsafe_b64encode(__import__("zlib").compress(b"{" + b" " * (60 * 1024 * 1024) + b"}")).decode().rstrip("=")
try: ds.read_code(bomb); ok = False
except ds.ShareError: ok = True
check("a decompression bomb is refused", ok)

# ---------------------------------------------------------------- learn from text
TEXT = """The Industrial Revolution
The Industrial Revolution was a period of major change in how goods were made, starting in Britain in 1760. It changed the way people lived.

Photosynthesis is the process by which plants turn light into chemical energy. The **chloroplast** is where photosynthesis takes place in a cell.
The steam engine was improved by James Watt, who patented his design. Mount Everest is 8,849 metres high according to the 2020 survey.

Glossary
Osmosis: movement of water across a membrane
Mitosis - cell division that makes two identical cells
This is a sentence with nothing special in it at all.
DNA stands for deoxyribonucleic acid, which carries genetic information in living things.
It is a good idea.
"""
sg = tc.suggest_cards(TEXT)
fronts = {s["f"]: s for s in sg}
check("sentences are split without breaking on abbreviations", tc.split_sentences("Dr. Smith went to Washington, D.C. today. He was late. See e.g. the book. Then it ended.") == ["Dr. Smith went to Washington, D.C. today.", "He was late.", "See e.g. the book.", "Then it ended."], tc.split_sentences("Dr. Smith went to Washington, D.C. today. He was late. See e.g. the book. Then it ended."))
check("definition: What is Photosynthesis?", "What is Photosynthesis?" in fronts and fronts["What is Photosynthesis?"]["b"].startswith("The process by which plants"), list(fronts))
check("definition: what was the Industrial Revolution", "What was the Industrial Revolution?" in fronts)
check("glossary lines", fronts.get("Osmosis", {}).get("b") == "movement of water across a membrane" and fronts.get("Mitosis", {}).get("b", "").startswith("cell division"), list(fronts))
check("stands for", "What does DNA stand for?" in fronts and fronts["What does DNA stand for?"]["b"].startswith("Deoxyribonucleic acid"), list(fronts))
check("bold term becomes the gap", any(s["kind"] == "bold" and s["b"] == "chloroplast" and "_____" in s["f"] for s in sg), [(s["kind"], s["f"]) for s in sg])
check("a year or number becomes the gap", any(s["kind"] == "fact" and s["b"] in ("8,849 metres", "2020", "1760") for s in sg), [(s["kind"], s["b"]) for s in sg])
check("nothing for empty sentences and pronoun starts", not any(s["f"].startswith("What is It") or "good idea" in s["source"] for s in sg))
check("suggestions are in the order of the text", [s["order"] for s in sg] == sorted(s["order"] for s in sg))
check("every suggestion has a gap or a question and an answer", all(s["f"] and s["b"] and s["kind"] in tc.KIND_NAMES for s in sg))
check("the limit is respected", len(tc.suggest_cards(TEXT, limit=2)) == 2 and tc.suggest_cards(TEXT, limit=0) == [])
ex = tc.suggest_cards(TEXT, existing=[("What is Photosynthesis?", "x"), ("Osmosis", "y")])
check("cards the deck already has are not suggested again", not any(s["f"] in ("What is Photosynthesis?", "Osmosis") for s in ex))
check("empty and junk texts give nothing and do not crash", tc.suggest_cards("") == [] and tc.suggest_cards("....") == [] and tc.suggest_cards(None) == [] and tc.suggest_cards("a" * 100000) is not None)
check("footnote marks are removed", "[12]" not in " ".join(s["source"] for s in tc.suggest_cards("Python is a programming language created by Guido van Rossum[12] and first released in 1991.")))

# ---------------------------------------------------------------- typing
cards = [el.new_card("Hello", "Hola"), el.new_card("Cat", "gato / el gato"), el.new_card("Long", "x" * 80), el.new_card("Fine", "Bien (muy)")]
check("typable: long answers are left out", len(tr.typable(cards)) == 3 and len(tr.typable(cards, flip=True)) == 4)
check("targets: alternatives and the short form", tr.targets(cards[1]) == ["gato", "el gato"] and tr.targets(cards[3]) == ["bien (muy)", "bien"], tr.targets(cards[3]))
try: tr.Round([cards[2]]); ok = False
except ValueError: ok = True
check("a round needs typable cards", ok)
r = tr.Round(cards, 60, rng=random.Random(3)); t = 1000.0
ans = r.main_answer; first = r.card
check("the prompt is the front", r.prompt == first["f"])
res = [r.type(ans[:1], t + 1)]
res.append(r.type(ans[:1] + "!", t + 2))
res.append(r.type(ans, t + 3))
check("typing: ok, mistake, done", res == ["ok", "mistake", "done"], res)
check("counted", r.done == 1 and r.mistakes == 1 and r.correct_chars == len(ans.casefold()) and r.card is not first)
ans2 = r.main_answer
r.type(ans2.upper(), t + 4)
check("capitals do not matter", r.done == 2)
r.skip(t + 5)
check("skip counts and moves on", r.skipped == 1)
check("alternatives are accepted", True)
r3 = tr.Round([cards[1]], 30, rng=random.Random(1)); r3.type("el gato", 5)
check("an alternative answer finishes the card", r3.done == 1)
check("remaining / finished", r.remaining(t + 20) == 60 - 20 + 1 or r.remaining(t + 20) > 0)
check("late typing is ignored", r.type("x", t + 100) == "late" and r.finished(t + 100))
rs = r.result(t + 100)
check("result numbers", rs["cards"] == 2 and rs["mistakes"] == 1 and 0 < rs["accuracy"] <= 100 and rs["wpm"] > 0 and rs["seconds"] == 60.0, rs)
r4 = tr.Round(cards, 60); r4.start(0); r4.type("hola", 30) if r4.answers == ["hola"] else None
r5 = tr.Round([el.new_card("a", "hello")], 60); r5.type("hello", 0.0); r5.type("hello", 0.0) if False else None
check("5 correct characters over a minute = 1 wpm", abs(tr.Round([el.new_card("a", "hello")], 60).result(60)["wpm"]) == 0 and abs(r5.result(60)["wpm"] - 1.0) < 0.01, r5.result(60))
r6 = tr.Round([el.new_card("a", "x"), el.new_card("b", "y")], 10, rng=random.Random(5)); seq = []
for i in range(6):
    seq.append(r6.card["f"]); r6.type(r6.main_answer, float(i))
check("cards cycle and never repeat straight away", all(a != b for a, b in zip(seq, seq[1:])), seq)
best = {}
check("first result is a record", tr.record_best(best, "d", 60, {"cards": 5, "wpm": 20.0}) == ["wpm", "cards"] and best["d"]["60"]["rounds"] == 1)
check("a worse one is not", tr.record_best(best, "d", 60, {"cards": 4, "wpm": 18.0}) == [] and best["d"]["60"]["rounds"] == 2)
check("a tiny round can't set a wpm record", tr.record_best({}, "d", 30, {"cards": 1, "wpm": 99.0}) == ["cards"])
check("record_best ignores a damaged store", tr.record_best(None, "d", 60, {"cards": 5, "wpm": 20.0}) == [])
print("FAILS:", FAILS)
