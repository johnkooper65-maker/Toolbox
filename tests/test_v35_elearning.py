"""35: the E-learning tool (engine + window)."""
import os, sys, tempfile, time, random, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import elearning as el, registry
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
NOW = 1_800_000_000.0
DAY = 86400
# ---- scheduling
c = el.new_card("hola", "hello")
check("a new card: Again/Hard come back in minutes, Good in 10 min, Easy in 4 days",
      el.preview(c, 0, NOW)[1] == "1m" and el.preview(c, 1, NOW)[1] == "1m" and el.preview(c, 2, NOW)[1] == "10m" and el.preview(c, 3, NOW)[1] == "4d",
      [el.preview(c, r, NOW)[1] for r in range(4)])
f, _t = el.preview(c, 2, NOW); check("Good on a new card goes to the 2nd learning step, not review", f["state"] == "learn" and f["step"] == 1)
f2, t2 = el.preview(f, 2, NOW + 700); check("Good again graduates: a 1 day interval", f2["state"] == "review" and f2["ivl"] == 1 and t2 == "1d")
f3, t3 = el.preview(f2, 2, NOW + DAY); check("a review card grows by its ease (1 -> 2 days)", f3["ivl"] == 2 and f3["due"] == el.today(NOW + DAY) + 2)
r = dict(f3, ivl=10, ease=2.5)
check("Good: 10 -> 25 days", el.preview(r, 2, NOW)[0]["ivl"] == 25)
check("Hard: 10 -> 12 days, ease drops", el.preview(r, 1, NOW)[0]["ivl"] == 12 and abs(el.preview(r, 1, NOW)[0]["ease"] - 2.35) < 1e-9)
easy = el.preview(r, 3, NOW)[0]; check("Easy: bigger jump and ease rises", easy["ivl"] == 32 and abs(easy["ease"] - 2.65) < 1e-9, easy["ivl"])
ag = el.preview(r, 0, NOW)[0]; check("Again on a review card: lapse, relearn, half the interval kept", ag["state"] == "learn" and ag["lapses"] == 1 and ag["ivl"] == 5 and abs(ag["ease"] - 2.3) < 1e-9)
back, _ = el.preview(dict(ag, step=0), 2, NOW)
check("relearned card returns to review with the kept interval", back["state"] == "review" and back["ivl"] == 5, back)
low = dict(r, ease=1.3); check("the ease never goes below 1.3", el.preview(low, 0, NOW)[0]["ease"] == 1.3 and el.preview(low, 1, NOW)[0]["ease"] == 1.3)
check("preview does not change the card", c["state"] == "new" and c["reps"] == 0)
check("interval text: months and years", el.preview(dict(r, ivl=100, ease=2.5), 2, NOW)[1] == "8.3mo" or el.preview(dict(r, ivl=100, ease=2.5), 2, NOW)[1].endswith("mo"))
# ---- deck / queue
d = el.Deck("Test")
for i in range(30): d.add(f"q{i}", f"a{i}")
d.new_per_day = 5
check("30 cards, 5 new a day: the queue has 5", len(d.queue(NOW)) == 5 and d.counts(NOW)["new"] == 30)
done = []
for _ in range(5):
    card = d.next_card(NOW); d.rate(card, el.EASY, NOW); done.append(card["id"])
check("after 5 new cards the day's new limit is used up", d.next_card(NOW) is None and d.new_left_today(NOW) == 0)
check("the day log counts them", d.day_log(NOW)["new"] == 5 and d.day_log(NOW)["reviews"] == 5 and d.day_log(NOW)["right"] == 5)
check("tomorrow they are not due yet (easy = 4 days) but 5 new come", len(d.queue(NOW + DAY)) == 5 and all(c["state"] == "new" for c in d.queue(NOW + DAY)))
check("in 4 days the five are due", sum(1 for c in d.queue(NOW + 4 * DAY) if c["state"] == "review") == 5)
card = d.next_card(NOW + 4 * DAY); d.rate(card, el.AGAIN, NOW + 4 * DAY)
check("a failed card is learning and comes back in a minute, before the others", card["state"] == "learn" and d.wait_seconds(NOW + 4 * DAY) is not None and d.next_card(NOW + 4 * DAY)["state"] == "review")
check("... and is first in the queue once its minute is up", d.queue(NOW + 4 * DAY + 61)[0] is card)
check("counts add up", sum(d.counts(NOW)[k] for k in ("new", "learning", "young", "mature")) == 30)
d.reset_progress(); check("reset makes all cards new", d.counts(NOW)["new"] == 30 and all(c["reps"] == 0 for c in d.cards))
# ---- saving
folder = os.path.join(home, "decks")
d.save(folder)
d2 = el.load_decks(folder)
check("a deck is saved and loaded back", len(d2) == 1 and d2[0].name == "Test" and len(d2[0].cards) == 30 and d2[0].new_per_day == 5)
with open(os.path.join(folder, "broken.json"), "w") as f: f.write("{not json")
with open(os.path.join(folder, "empty.json"), "w") as f: f.write("[]")
check("damaged files are skipped, not fatal", len(el.load_decks(folder)) == 1)
data = d.to_dict(); data["cards"].append({"f": "", "b": "x"}); data["cards"].append("junk"); data["cards"][0]["ease"] = "bad"; data["cards"][1]["state"] = "weird"; data["cards"].append(dict(data["cards"][2]))
dd = el.Deck.from_dict(data)
check("bad cards are dropped or repaired, duplicates of an id dropped", len(dd.cards) == 30 and dd.cards[0]["ease"] == el.START_EASE and dd.cards[1]["state"] == "new")
check("deleting a deck removes its file", el.delete_deck(folder, d) and not os.path.exists(os.path.join(folder, d.id + ".json")))
# ---- answers
check("typed answers ignore case, accents, punctuation", el.check_answer("  Café!  ", "cafe") == "right" and el.check_answer("HELLO  world", "hello, world.") == "right")
check("alternatives with / ; |", el.check_answer("colour", "color / colour") == "right" and el.check_answer("b", "a; b; c") == "right")
check("text in brackets may be left out", el.check_answer("to be", "to be (verb)") == "right" and el.check_answer("to be verb", "to be (verb)") == "right")
check("one typo in a long answer is 'close', in a short one wrong", el.check_answer("recieve", "receive") == "close" and el.check_answer("cat", "cot") == "wrong" and el.check_answer("recievve", "receive") == "wrong")
check("empty / wrong", el.check_answer("", "x") == "wrong" and el.check_answer("dog", "cat") == "wrong")
# ---- quiz
cards = [el.new_card(f"w{i}", f"m{i}") for i in range(12)]
qs = el.make_quiz(cards, 8, "choice", "front", random.Random(1))
check("8 questions, each with 4 different options including the answer", len(qs) == 8 and all(len(set(q["options"])) == 4 and q["a"] in q["options"] for q in qs))
qs = el.make_quiz(cards, 5, "type", "back", random.Random(2)); check("typed, back to front", all(q["kind"] == "type" and q["q"].startswith("m") and q["a"].startswith("w") for q in qs))
qs = el.make_quiz(cards[:2], 5, "choice", "front", random.Random(3)); check("with two cards: two options", len(qs) == 2 and all(len(q["options"]) == 2 for q in qs))
qs = el.make_quiz(cards[:1], 5, "choice", "front", random.Random(3)); check("one card: nothing to choose between, so typed", qs[0]["kind"] == "type")
qs = el.make_quiz(cards[:2], 2, "choice", "front", random.Random(4), pool=cards); check("choices can come from a bigger pool", all(len(q["options"]) == 4 for q in qs))
qs = el.make_quiz(cards, 12, "mixed", "both", random.Random(5)); check("mixed/both has both kinds", {q["kind"] for q in qs} == {"choice", "type"} and len({q["id"] for q in qs}) == 12)
same = [el.new_card("a", "same"), el.new_card("b", "Same"), el.new_card("c", "other")]
qs = el.make_quiz(same, 3, "choice", "front", random.Random(6)); check("identical answers are not offered twice", all(len({el.fold(o) for o in q["options"]}) == len(q["options"]) for q in qs))
# ---- import / export
dk = el.Deck("I")
added, skipped = el.import_text(dk, "hello\tbonjour\nthanks\tmerci\tpolite\n\nbad line\nhello\tbonjour")
check("tab text: 2 cards + hint, the bad line and the duplicate are skipped", added == 2 and skipped == 2 and dk.cards[1]["hint"] == "polite", (added, skipped))
check("CSV with quotes and commas", el.parse_cards('"Hi, there",salut\n"say ""yes""",oui')[0] == [("Hi, there", "salut", ""), ('say "yes"', "oui", "")])
check("semicolons are found", el.parse_cards("a;b\nc;d")[0] == [("a", "b", ""), ("c", "d", "")])
check("' - ' lists", el.parse_cards("cat - gato\ndog - perro")[0] == [("cat", "gato", ""), ("dog", "perro", "")])
check("a header line can be skipped", el.parse_cards("front,back\na,b", header=True)[0] == [("a", "b", "")])
check("a BOM is ignored", el.parse_cards("﻿a\tb")[0] == [("a", "b", "")])
check("ordinary sentences with commas are not split into columns by auto-detect when tabs are used", el.parse_cards("Hello, world\tHallo, Welt")[0] == [("Hello, world", "Hallo, Welt", "")])
csv_text = el.export_csv(dk); d3 = el.Deck("R"); el.import_text(d3, csv_text)
check("CSV export imports back", [(c["f"], c["b"], c["hint"]) for c in d3.cards] == [(c["f"], c["b"], c["hint"]) for c in dk.cards])
tsv = el.export_csv(dk, "\t"); d4 = el.Deck("T"); el.import_text(d4, tsv, "\t"); check("tab export imports back", len(d4.cards) == 2)
js = el.export_json(dk); d5 = el.Deck("J"); a5, _s = el.import_json(d5, js); check("JSON export imports back", a5 == 2 and d5.cards[0]["f"] == "hello")
check("garbage JSON adds nothing", el.import_json(el.Deck("x"), "nope") == (0, 0) and el.import_json(el.Deck("x"), "{\"a\": 1}") == (0, 0))
check("JSON with front/back keys and plain pairs", el.import_json(el.Deck("x"), json.dumps([{"front": "a", "back": "b"}, ["c", "d"], 5]))[0] == 2)
# ---- numbers
dh = el.Deck("H"); dh.log[el.day_text(el.today(NOW))] = {"reviews": 4, "new": 1, "right": 3}; dh.log[el.day_text(el.today(NOW) - 1)] = {"reviews": 2, "new": 0, "right": 2}
check("history has 14 days, oldest first, with the logged ones at the end", len(el.history(dh, 14, NOW)) == 14 and el.history(dh, 14, NOW)[-1][1:] == (4, 3) and el.history(dh, 14, NOW)[-2][1:] == (2, 2))
check("the streak counts days in a row", el.streak([dh], NOW) == 2 and el.streak([dh], NOW + 3 * DAY) == 0)
dh.log.pop(el.day_text(el.today(NOW)))
check("... and today not being done yet doesn't break it", el.streak([dh], NOW) == 1)
dh.cards = [dict(el.new_card("a", "b"), state="review", due=el.today(NOW) + 2, ivl=3), dict(el.new_card("c", "d"), state="review", due=el.today(NOW) - 5, ivl=3)]
check("forecast puts overdue ones in 'today'", el.forecast(dh, 7, NOW) == [1, 0, 1, 0, 0, 0, 0])
check("a registered tool with settings", any(e["name"] == "E-learning" and e["icon"] == "cards" for e in registry.TOOLS) and registry.TOOL_SETTINGS.get("E-learning") == ("elearning",))
print("ENGINE FAILS:", fails)
