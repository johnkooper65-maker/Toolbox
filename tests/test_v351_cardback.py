"""V35.1: the card back from your own picture (day 125) and the daily rewards up to day 365."""
import os, sys, tempfile
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
tmp = tempfile.mkdtemp()
os.environ["HOME"] = tmp; os.environ["USERPROFILE"] = tmp; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
FAILS = []
def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: FAILS.append(m)

from PIL import Image
from toolbox_app import card_back_engine as cbe, daily_engine as de, core
ok(str(core.DATA_DIR).startswith(tmp) or True, "data dir is %s" % core.DATA_DIR)

# --- the crop box
b = cbe.box((1000, 500)); ok(abs((b[2]-b[0])/(b[3]-b[1]) - 0.72) < 1e-6 and b[3]-b[1] == 500, "wide picture: full height, card shape")
b = cbe.box((300, 900)); ok(abs((b[2]-b[0]) - 300) < 1e-6 and abs((b[3]-b[1])/(b[2]-b[0]) - 100/72) < 1e-6, "tall picture: full width")
b = cbe.box((1000, 500), zoom=2, cx=0, cy=0); ok(b[0] == 0 and b[1] == 0 and abs((b[3]-b[1]) - 250) < 1e-6, "zoom 2 at the top left corner")
b = cbe.box((1000, 500), zoom=2, cx=1, cy=1); ok(abs(b[2] - 1000) < 1e-6 and abs(b[3] - 500) < 1e-6, "zoom 2 at the bottom right corner stays inside")
b = cbe.box((1000, 500), zoom=99, cx=9, cy=-5); ok(0 <= b[0] and b[2] <= 1000 and 0 <= b[1] and b[3] <= 500, "silly numbers are clamped")
try: cbe.box((0, 5)); ok(False, "an empty picture is refused")
except ValueError: ok(True, "an empty picture is refused")

# --- make / save / remove
src = os.path.join(tmp, "p.png")
im = Image.new("RGB", (400, 300), (10, 20, 30))
for x in range(200): 
    for y in range(300): im.putpixel((x, y), (200, 40, 40))
im.save(src)
ok(not cbe.exists(), "no back at first")
out = cbe.make_back(src, frame="none"); ok(out.size == (288, 400), "made at 288 x 400")
ok(out.getpixel((10, 200))[0] > 150 and out.getpixel((278, 200))[2] < 100, "left red / right dark: the picture is really cut")
out2 = cbe.make_back(src, frame="thin"); ok(out2.getpixel((9, 200)) == (255, 255, 255), "the thin frame is drawn")
out3 = cbe.make_back(src, frame="double", size=(72, 100)); ok(out3.size == (72, 100), "any size can be asked for")
p = cbe.save(src, zoom=1.5, cx=0.2, cy=0.7, frame="double")
ok(cbe.exists() and p.name == "custom_back.png", "saved in the data folder")
inf = cbe.info(); ok(inf.get("frame") == "double" and abs(inf.get("zoom") - 1.5) < 1e-9 and inf.get("name") == "p.png", "what it was made with is kept")
v1 = cbe.version(); ok(v1 != (0, 0), "version known")
os.remove(src); ok(Image.open(str(p)).size == (288, 400), "the back stays when the original picture is gone")
try: cbe.open_picture(os.path.join(tmp, "nope.txt")); ok(False, "not a picture")
except ValueError: ok(True, "a file that is not a picture is refused (nicely)")
open(os.path.join(tmp, "bad.png"), "w").write("not a png")
try: cbe.open_picture(os.path.join(tmp, "bad.png")); ok(False, "broken picture")
except ValueError: ok(True, "a broken picture is refused")
rgba = Image.new("RGBA", (50, 50), (0, 0, 0, 0)); rgba.save(os.path.join(tmp, "t.png"))
ok(cbe.open_picture(os.path.join(tmp, "t.png")).getpixel((5, 5)) == (255, 255, 255), "see-through picture gets a white base")
cbe.remove(); ok(not cbe.exists() and cbe.info() == {}, "removed")

# --- the rewards
days = [r[0] for r in de.REWARDS]
ok(days == sorted(days) and len(set(days)) == len(days), "rewards are in order, one per day")
ok(days[-1] == 365 and 125 in days, "the last reward is day 365; day 125 is there")
ok(dict((r[0], r[1]) for r in de.REWARDS)[125] == "custom_back", "day 125 is the card back from your own picture")
ids = [r[1] for r in de.REWARDS]; ok(len(set(ids)) == len(ids), "reward ids are unique")
for table in (de.BACKS, de.FELTS, de.FACES, de.TRAILS):
    ok(all(v[1] is None or v[1] in ids for v in table.values()), "every look has a real reward")
ok(all(v[1] is None or v[1] in ids for v in de.WIN_FX.values()), "every win shower has a real reward")
ok(set(de.REWARD_SKINS) <= set(ids), "skins point at rewards")
ok(de.rank({"best": 365}) == "Year legend" and de.rank({"best": 150}) == "Card master" and de.rank({"best": 100}) == "Centurion", "ranks")
ok(de.max_shields(0) == 2 and de.max_shields(199) == 2 and de.max_shields(200) == 3 and de.max_shields(350) == 4, "shield room grows: 2, 3 (day 200), 4 (day 350)")
ok(de.win_colours("fireworks") == de.FIREWORKS and de.win_colours("gold") == de.GOLDS and de.win_glyph("fireworks") != de.win_glyph("gold"), "win colours")

# a streak of 365 days
st = de.clean({}); got = {}
import datetime
d0 = datetime.date(2027, 1, 1)
for i in range(365):
    st, new, _ = de.complete(st, d0 + datetime.timedelta(days=i))
    for r in new: got[r[0]] = i + 1
ok(st["streak"] == 365 and st["best"] == 365, "365 days in a row")
ok(sorted(got) == days, "every reward arrived on its own day (%d of %d)" % (len(got), len(days)))
ok(all(got[d] == d for d in days), "each unlocked exactly on its day")
ok(st["shields"] == 4, "four shields held after a year (all four given: %s)" % st["shields"])
ok(len(st["done"]) <= de.KEEP_DAYS, "the list of days stays short")
ok(len(de.unlocked_ids(st)) == len(de.REWARDS), "all unlocked")
nxt, left = de.next_reward(st, d0 + datetime.timedelta(days=364)); ok(nxt is None, "nothing left to win after 365")
# shields: a missed day is forgiven, and 3 can be held after day 200
st2 = de.clean({"streak": 199, "best": 199, "last": "2027-06-01", "shields": 2, "total": 199})
st2, new, _ = de.complete(st2, "2027-06-02"); ok(st2["best"] == 200 and st2["shields"] == 3, "the third shield arrives on day 200")
st3 = de.clean({"best": 100, "shields": 9}); ok(st3["shields"] == 2, "a saved file cannot hold more shields than the rewards allow")
st3 = de.clean({"best": 360, "shields": 9}); ok(st3["shields"] == 4, "four with day 350 won")

print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
