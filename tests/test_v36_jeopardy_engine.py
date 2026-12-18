import os, sys, json, zipfile, tempfile, random, io
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from PIL import Image
from toolbox_app import jeopardy_engine as je
FAILS = []
def check(n, c, d=""):
    print(("ok   " if c else "FAIL ") + n + (("  " + str(d)) if (d and not c) else ""))
    if not c: FAILS.append(n)
def raises(fn):
    try: fn()
    except je.GameError: return True
    return False

g = je.new_game("Quiz", cats=6, rows=5, teams=3, rounds=2)
check("a new game has the right shape", len(g["rounds"]) == 2 and len(g["rounds"][0]["categories"]) == 6 and len(g["rounds"][0]["categories"][0]["clues"]) == 5 and len(g["teams"]) == 3)
check("values go 200..1000 in round 1 and double in round 2", [q["value"] for q in g["rounds"][0]["categories"][0]["clues"]] == [200, 400, 600, 800, 1000]
      and g["rounds"][1]["categories"][0]["clues"][0]["value"] == 400, g["rounds"][1]["categories"][0]["clues"][0]["value"])
ex = je.example_game()
check("the example game is playable", je.count_filled(ex) == 25 and je.problems(ex) == [] and ex["final"]["enabled"])
# cleaning
bad = {"title": "x" * 500, "theme": "Nope", "settings": {"speed": 99, "think_seconds": -5, "multiplier": "abc"}, "teams": [{"name": "", "color": "red"}, 5, None] * 5,
       "rounds": [{"categories": [{"name": None, "clues": [{"value": "12.7", "question": 5, "image": "../../evil.png"}, "junk"]}, "nonsense"] * 12}] * 7,
       "final": {"enabled": 1, "image": "a/b.png"}}
c = je.clean(bad)
check("clean makes a wild dict safe", len(c["title"]) == je.MAX_TITLE and c["theme"] == "Classic blue" and c["settings"]["speed"] == 4.0 and c["settings"]["think_seconds"] == 0
      and c["settings"]["multiplier"] == 2.0 and len(c["teams"]) == je.MAX_TEAMS and len(c["rounds"]) == je.MAX_ROUNDS and len(c["rounds"][0]["categories"]) == je.MAX_CATS)
check("... team colours fall back, empty names get defaults", all(t["color"].startswith("#") and len(t["color"]) == 7 and t["name"] for t in c["teams"]))
q = c["rounds"][0]["categories"][0]["clues"][0]
check("... a clue's value is a clamped integer, text becomes text, a path-like picture is dropped", q["value"] == 12 and q["question"] == "5" and q["image"] == "" and c["final"]["image"] == "")
check("... every category has the same number of rows", len({len(cat["clues"]) for r in c["rounds"] for cat in r["categories"]}) == 1)
check("clean of a non-dict is refused", raises(lambda: je.clean([1, 2])) and raises(lambda: je.clean("x")))
check("clean is stable (twice gives the same)", je.clean(c) == c)
# resizing
r = je.new_round(cats=3, rows=3)
r["categories"][0]["name"] = "Keep me"; r["categories"][0]["clues"][0]["question"] = "stay"
je.resize_board(r, 5, 4)
check("resize keeps what was written and extends the pattern", len(r["categories"]) == 5 and len(r["categories"][0]["clues"]) == 4 and r["categories"][0]["name"] == "Keep me"
      and r["categories"][0]["clues"][0]["question"] == "stay" and [q["value"] for q in r["categories"][4]["clues"]] == [200, 400, 600, 800], [q["value"] for q in r["categories"][4]["clues"]])
je.resize_board(r, 2, 2)
check("... and shrinks", len(r["categories"]) == 2 and len(r["categories"][0]["clues"]) == 2)
je.fill_values(r, 100, 50)
check("fill values", [q["value"] for q in r["categories"][1]["clues"]] == [100, 150])
gg = je.new_game(rounds=1)
idx = je.add_round(gg, copy_from_first=True)
check("add round copies and scales", idx == 1 and gg["rounds"][1]["categories"][0]["clues"][0]["value"] == 400 and gg["rounds"][1]["name"] == "Double Jeopardy!")
je.add_round(gg)
check("a game has at most 3 rounds", raises(lambda: je.add_round(gg)))
je.set_team_count(gg, 5); check("team count grows", len(gg["teams"]) == 5 and gg["teams"][4]["name"] == "Team 5")
je.set_team_count(gg, 2); check("... and shrinks", len(gg["teams"]) == 2)
check("problems lists empties", len(je.problems(je.new_game())) >= 1)

# the session
s = je.Session(ex, random.Random(5))
dd = s.dd_cells[0]
check("daily doubles: the manual one plus none extra (setting 1)", dd == {(2, 3)} or len(dd) == 1, dd)
ex2 = je.clean(ex); ex2["settings"]["daily_doubles"] = 3
s2 = je.Session(ex2, random.Random(1))
check("more daily doubles are added at random, never on the cheapest row", len(s2.dd_cells[0]) == 3 and all(k > 0 for _, k in s2.dd_cells[0] if (_, k) != (2, 3)))
check("the picker starts as team 0", s.picker == 0 and s.scores == [0, 0, 0])
check("opening a clue", s.open(0, 0) and s.cur == (0, 0) and s.stake() == 200 and not s.open(1, 1))
check("a right answer gives the points and the pick", s.mark(1, True) == 200 and s.scores == [0, 200, 0] and s.picker == 1)
check("a wrong answer takes points", s.mark(2, False) == -200 and s.scores == [0, 200, -200])
check("closing uses the clue up", s.close() and s.is_used(0, 0) and not s.playable(0, 0) and not s.open(0, 0))
check("undo the last scoring", s.undo_last() and s.scores == [0, 200, 0])
s.adjust(0, 50); check("adjust", s.scores[0] == 50)
check("remaining counts", s.remaining() == 24)
s.game["settings"]["wrong_subtracts"] = False
s.open(0, 1); check("wrong answers can cost nothing", s.mark(0, False) == 0 and s.scores[0] == 50); s.close()
# daily double stake
s3 = je.Session(ex, random.Random(2)); s3.open(2, 3)
check("on a daily double the wager is the stake", s3.is_dd(2, 3) and s3.set_wager(10) == 10 and s3.stake() == 10)
check("... limited to the best of the score and the highest clue", s3.set_wager(10 ** 6) == 1000 and s3.wager_limit() == 1000)
check("... at least 5", s3.set_wager(-4) == 5)
s3.scores[0] = 3000; check("a rich team can wager everything", s3.wager_limit(0) == 3000)
s3.close()
# empty clue isn't playable
e = je.new_game(); s4 = je.Session(e)
check("an empty clue can't be opened", not s4.open(0, 0))
# whole round + next round + final
g5 = je.example_game(); g5["rounds"].append(je.new_round("Round two", 2, 2)); g5["rounds"][1]["categories"][0]["clues"][0]["question"] = "q"
g5 = je.clean(g5); s5 = je.Session(g5, random.Random(3))
for c_ in range(5):
    for k in range(5):
        s5.open(c_, k); s5.mark(c_ % 3, True); s5.close()
check("the round is done when everything is used", s5.round_done() and s5.has_next_round())
check("next round: the team in last place picks", s5.next_round() and s5.round_i == 1 and s5.picker == min(range(3), key=lambda i: s5.scores[i]) and s5.remaining() == 1)
check("no more rounds after the last", not s5.next_round())
check("final is ready", s5.final_ready())
s5.scores = [1000, 400, -200]
s5.final_wager(0, 5000); s5.final_wager(2, 100)
check("final wagers are limited to the score (nothing for a negative score)", s5.final_wagers == [1000, 0, 0], s5.final_wagers)
check("final scoring", s5.final_mark(0, False) == -1000 and s5.final_mark(1, True) == 0 and s5.scores == [0, 400, -200] and s5.final_mark(0, True) == 0)
check("ranking and winners", s5.ranking() == [1, 0, 2] and s5.winners() == [1])
check("a tie has two winners", (lambda: (setattr(s5, "scores", [5, 5, 1]), s5.winners())[1])() == [0, 1])

# library, pictures, export / import
tmp = Path(tempfile.mkdtemp())
lib = je.Library(tmp / "lib")
saved = lib.save(g)
check("save and list", [x["id"] for x in lib.list()] == [saved["id"]] and lib.list()[0]["clues"] == 60 and lib.load(saved["id"]) == saved)
src = tmp / "pic.png"; Image.new("RGB", (3000, 1000), (200, 30, 30)).save(src)
name = lib.add_image(saved["id"], src)
im = Image.open(lib.image_path(saved["id"], name))
check("a picture is copied and shrunk", name.endswith((".jpg", ".png")) and max(im.size) == je.IMAGE_MAX_SIDE, im.size)
saved["rounds"][0]["categories"][0]["clues"][0]["image"] = name; saved["rounds"][0]["categories"][0]["clues"][0]["question"] = "Look!"
saved["rounds"][0]["categories"][0]["clues"][0]["answer"] = "red"
lib.save(saved)
check("a used picture stays", os.path.isfile(lib.image_path(saved["id"], name)))
check("a text file is refused as a picture", raises(lambda: lib.add_image(saved["id"], tmp / "nope.txt")))
(tmp / "fake.png").write_bytes(b"not an image"); check("a broken picture is refused", raises(lambda: lib.add_image(saved["id"], tmp / "fake.png")))
pack = tmp / "quiz.jeopardy"
lib.export(saved, pack)
with zipfile.ZipFile(pack) as z:
    names = z.namelist()
check("export is a zip with game.json and the picture", "game.json" in names and f"media/{name}" in names, names)
lib2 = je.Library(tmp / "other-pc")
imp = lib2.import_file(pack)
check("import makes a NEW game with a new id", imp["id"] != saved["id"] and imp["title"] == "Quiz" and True if False else (imp["id"] != saved["id"] and imp["title"] == "Quiz"))
check("... and brings the picture", lib2.image_path(imp["id"], imp["rounds"][0]["categories"][0]["clues"][0]["image"]) != "" and not imp["_missing_pictures"])
check("... the same game otherwise", imp["rounds"] == saved["rounds"] and imp["teams"] == saved["teams"] and imp["settings"] == saved["settings"])
js = tmp / "plain.json"; lib.export(saved, js)
imp2 = lib2.import_file(js)
check("plain .json works too (pictures dropped, said so)", imp2["rounds"][0]["categories"][0]["clues"][0]["image"] == "" and imp2["_missing_pictures"])
check("importing twice makes two games", len(lib2.list()) == 2)
# hostile packs
evil = tmp / "evil.jeopardy"
with zipfile.ZipFile(evil, "w") as z:
    z.writestr("game.json", json.dumps({"title": "evil", "rounds": [{"categories": [{"name": "a", "clues": [{"value": 100, "question": "q", "image": "x.png"}]}]}]}))
    z.writestr("../../escape.png", b"x"); z.writestr("media/../../escape2.png", b"x"); z.writestr("media/x.png", b"not really a picture")
imp3 = lib2.import_file(evil)
check("a hostile pack can't write outside and fake pictures are dropped", not (tmp / "escape.png").exists() and not any("escape" in str(p) for p in tmp.rglob("*") if p.name.startswith("escape"))
      and imp3["rounds"][0]["categories"][0]["clues"][0]["image"] == "" and imp3["_missing_pictures"])
(tmp / "junk.jeopardy").write_bytes(b"PK junk"); check("junk is refused", raises(lambda: lib2.import_file(tmp / "junk.jeopardy")))
(tmp / "junk.json").write_text("[1,2"); check("broken json is refused", raises(lambda: lib2.import_file(tmp / "junk.json")))
check("a missing file is refused", raises(lambda: lib2.import_file(tmp / "gone.json")))
nogame = tmp / "nogame.zip"
with zipfile.ZipFile(nogame, "w") as z: z.writestr("other.txt", "x")
check("a zip without game.json is refused", raises(lambda: lib2.import_file(nogame)))
big = tmp / "big.json"; big.write_text('{"title":"' + "a" * (je.MAX_JSON_BYTES + 10) + '"}'); check("an enormous json is refused", raises(lambda: lib2.import_file(big)))
# duplicate / delete
d = lib.duplicate(saved["id"])
check("duplicate copies the pictures", d["title"] == "Quiz (copy)" and lib.image_path(d["id"], d["rounds"][0]["categories"][0]["clues"][0]["image"]) != "")
check("delete removes the game and its pictures", lib.delete(d["id"]) and not lib.media_dir(d["id"]).exists() and d["id"] not in [x["id"] for x in lib.list()])
# unused picture is pruned on save
saved["rounds"][0]["categories"][0]["clues"][0]["image"] = ""; lib.save(saved)
check("a picture nobody uses is removed on save", lib.image_path(saved["id"], name) == "")
check("a damaged saved game is skipped in the list", (lib.path("zzz").write_text("{broken"), len(lib.list()))[1] == 1)
# easing / helpers
check("easing endpoints", je.ease_out_cubic(0) == 0 and je.ease_out_cubic(1) == 1 and je.ease_in_out(0.5) == 0.5 and abs(je.ease_out_back(1) - 1) < 1e-9)
check("easing is clamped", je.ease_out_cubic(-3) == 0 and je.ease_in_out(9) == 1)
check("colour mix", je.mix_colour("#000000", "#ffffff", 0.5) == "#808080" and je.mix_colour("#ff0000", "#0000ff", 0) == "#ff0000")
check("typewriter", je.text_at("hello", 0.4) == "he" and je.text_at("hello", 1.0) == "hello" and je.text_at("hello", 0) == "")
import wave as w_
for k in ("select", "reveal", "correct", "wrong", "daily", "tick", "end", "unknown"):
    with w_.open(io.BytesIO(je.tone_wav(k))) as f: ok = f.getnframes() > 500
    if not ok: break
check("every tone is a valid wav", ok)
check("no sound outside Windows (and none when it is off)", je.play_tone("select", False) is False)
print("FAILS:", FAILS)
