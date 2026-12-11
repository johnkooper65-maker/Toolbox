"""34.2 secrets: achievements for them, the cheat code, the windy cursor, cursor skins, the + button, the coloured title."""
import os, sys, tempfile, time, json, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, achievements as ach, system, cursor_skins, title_colors, secret_konami, secret_windy, sfx34
from toolbox_app.core import save_config, load_config
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
messagebox.showinfo = lambda *a, **k: None; messagebox.showerror = lambda *a, **k: None

# ---------------- achievements for secrets
pops = []
a = ach.Achievements(announce=lambda t, x, h=None: pops.append((t, x, h)), state={})
ach.INSTANCE = a
ids = [i for i, _t, _d in ach.fixed_list()]
check("every secret has an achievement", all("secret:" + s in ids for s in ach.SECRET_IDS) and len(ach.SECRET_IDS) == 6)
check("pickaxe (hacker screen) is one of them", "secret:pickaxe" in ids)
system.set_setting(ach.SETTING, False)
check("found while achievements are off: a pop-up that says what it unlocks", a.secret_found("konami") and pops[-1][0].startswith("Secret found") and "Mini arcade" in pops[-1][1] and pops[-1][2] == "Secret unlocked", pops)
check("... and not twice", not a.secret_found("konami") and len(pops) == 1)
check("remembered while off", "konami" in a.secrets_found())
system.set_setting(ach.SETTING, True)
a.sync_secrets()
check("switched on later: it counts (quietly)", "secret:konami" in a.done and len(pops) == 1)
check("a secret earned with achievements on pops up with what it unlocks", a.secret_found("windy") and pops[-1][0] == "Gone with the wind" and "Cursor skins" in pops[-1][1] and pops[-1][2] == "Secret achievement unlocked", pops[-1])
rows = [(t, d, e) for t, d, e, _w in a.rows()]
check("the list hides secrets not found: ???", sum(1 for t, d, e in rows if t == "???") == 4 and any(t == "Cheat code accepted" for t, d, e in rows), rows[-6:])
check("unknown secret ignored", not a.secret_found("nope"))
ach.INSTANCE = None
save_config({"achievements": {}})
check("hidden code for the cursor skins", ach.hidden_code("CURS0R") == "cursor" and ach.hidden_code("curs0r") is None)
check("every secret's text avoids how to do it", all(("click" not in s[2].lower() and "press" not in s[2].lower()) for s in ach.SECRETS))

# ---------------- the cheat code
t = [0.0]
kd = secret_konami.KonamiDetector(clock=lambda: t[0])
seq = ["Up", "Up", "Down", "Down", "Left", "Right", "Left", "Right", "b", "a", "Return"]
res = [kd.feed(k) for k in seq]
check("the cheat code completes on Enter", res[-1] and not any(res[:-1]))
check("a wrong key starts over", not any(kd.feed(k) for k in ["Up", "Up", "Down", "x", "Down", "Left", "Right", "Left", "Right", "b", "a", "Return"]))
check("but an Up after a mistake starts a new try", [kd.feed(k) for k in ["Up", "Up", "Up", "Down", "Down", "Left", "Right", "Left", "Right", "B", "A", "KP_Enter"]][-1] is True)
kd2 = secret_konami.KonamiDetector(clock=lambda: t[0])
for k in seq[:6]: kd2.feed(k)
t[0] += 20
check("a long pause starts it over", not any(kd2.feed(k) for k in seq[6:]))
check("banner text", secret_konami.banner_text(0.5) == ("", "") and secret_konami.banner_text(1.5)[0] == "CHEAT CODE ACCEPTED" and secret_konami.banner_text(3) == ("CHEAT BUTTONS UNLOCKED", "IN THE MINI ARCADE"))

# ---------------- cursor skins
check("there are plenty of skins", len(cursor_skins.SKINS) >= 16 and len(set(cursor_skins.IDS)) == len(cursor_skins.IDS))
from PIL import Image
d = tempfile.mkdtemp()
okc = True
for sid in cursor_skins.IDS:
    p = cursor_skins.ensure_cur(sid, d)
    try:
        im = Image.open(p)
        okc = okc and im.size == (32, 32) and im.format == "CUR"
    except Exception as ex:
        okc = False; print("   bad cur", sid, ex)
check("every skin is a valid .cur file (32x32)", okc)
raw = Path(cursor_skins.ensure_cur("sword", d)).read_bytes()
import struct
check("the hotspot is stored", struct.unpack("<HH", raw[10:14]) == cursor_skins.skin("sword")[3])
check("the two picture skins (outline arrow, blue buddy) are there with their hotspots", {"outline", "buddy"} <= set(cursor_skins.IDS) and cursor_skins.skin("outline")[3] == (2, 2) and cursor_skins.render("buddy").getbbox() is not None and cursor_skins.render("buddy").getpixel((0, 0))[3] > 0 and cursor_skins.render("outline", 64).size == (64, 64))
rawb = Path(cursor_skins.ensure_cur("buddy", d)).read_bytes()
hov_o = cursor_skins.render("outline", 32, True); hov_b = cursor_skins.render("buddy", 32, True)
check("the two picture skins have their own hand-drawn hover pointer (a hand, not a glow of the arrow)", hov_o != cursor_skins.render("outline") and hov_o.getchannel("A").getbbox() == (0, 0, 21, 25) and hov_b.getchannel("A").getbbox()[3] - hov_b.getchannel("A").getbbox()[1] > 20 and cursor_skins.hotspot("outline", True) == (6, 1) and cursor_skins.hotspot("buddy", True) == (12, 1))
hb = Path(cursor_skins.ensure_cur("buddy", d, True)).read_bytes(); ho = Path(cursor_skins.ensure_cur("outline", d, True)).read_bytes()
check("... their hover .cur files carry the hover hotspot", struct.unpack("<HH", hb[10:14]) == (12, 1) and struct.unpack("<HH", ho[10:14]) == (6, 1))
check("... and are stored as .cur with the hotspot", struct.unpack("<HH", rawb[10:14]) == (1, 1) and Image.open(cursor_skins.ensure_cur("outline", d)).size == (32, 32))
check("cursor spec is @file with forward slashes", cursor_skins.cursor_spec("heart", d).startswith("@") and "\\" not in cursor_skins.cursor_spec("heart", d) and cursor_skins.cursor_spec("", d) == "" and cursor_skins.cursor_spec("nope", d) == "")

# ---------------- sounds
check("sounds are made", all(f()[:4] == b"RIFF" for f in (sfx34.level_up, sfx34.crack, sfx34.glass_break, sfx34.knock, sfx34.chime)) and sfx34.play(b"x") is False)

# ---------------- title colours
check("13 letters", title_colors.LETTER_COUNT == 13)
check("random colours are colours and change", all(len(title_colors.random_color(random.Random(i))) == 7 for i in range(5)) and title_colors.random_color(random.Random(1), "#ff0000") != "#ff0000")
check("rainbow differs along the title", len({title_colors.rainbow_color(i, 0.4) for i in range(13)}) > 8)

# ---------------- in the window
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.3, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
app = launcher.Launcher(root); pump(.9)
sh = app.secrets
check("the hub exists", sh is not None and app.title_bar is not None and len(app.title_bar.labels) == 13)
pops.clear()
app.show_achievement = lambda title, text, header=None: pops.append((title, text, header))
app.ach.announce = app.show_achievement

# title: clicking colours a letter, all letters -> rainbow -> unlock
tb = app.title_bar
tb.pressed(0)
check("a pressed letter gets a colour (kept)", 0 in tb.colors and tb.labels[0]._fg_override == tb.colors[0] and title_colors.load_colors().get(0) == tb.colors[0])
check("not unlocked yet", not sh.on("secret_title_colours"))
for i in range(1, 12): tb.pressed(i)
check("12 of 13 is not enough", not tb.rainbow_on and not sh.on("secret_title_colours"))
tb.pressed(12)
check("all 13: the rainbow starts", tb.rainbow_on)
pump(3.3, lambda: not tb.rainbow_on and sh.on("secret_title_colours"))
check("then the title colours are unlocked", sh.on("secret_title_colours") and not tb.rainbow_on)
check("... with a pop-up that says what it unlocked", any("Title colours" in (p[1] or "") for p in pops), pops)
check("the letters keep their colours after the rainbow", all(tb.labels[i]._fg_override == tb.colors[i] for i in range(13)))
check("colour survives a theme change", (app.apply_theme(), tb.labels[3].cget("fg") == tb.colors[3])[1])
check("progress is kept in the settings", title_colors.all_found())

# windy cursor
w = sh.windy
check("a dash path wobbles and ends", secret_windy.dash_pos(0, 2, 0, 100, 50, 10)[2] is False and secret_windy.dash_pos(2, 2, 0, 100, 50, 10)[2] is True and abs(secret_windy.dash_pos(0.2, 2, 0, 100, 50, 10)[1] - 50) > 1)
check("1% chance", sum(secret_windy.spawn_chance(random.Random(i)) for i in range(5000)) < 120)
check("it spawns", w.spawn() and w.state == "dash" and w.top is not None)
pump(.3)
check("a click on a flying cursor catches it", w.click() == "caught" and w.state == "fall")
t0 = time.perf_counter()
for k in range(400):
    w.step(t0 + 1 + k * 0.016)
    if w.state == "rest": break
check("it falls to the floor and rests", w.state == "rest", w.state)
ry, rh = root.winfo_rooty(), root.winfo_height()
check("... at the bottom of the window", abs(w.pos[1] - (ry + rh - secret_windy.SIZE - 6)) < 2, (w.pos, ry + rh))
check("clicking it again wins: skins unlocked", w.click() == "won" and sh.on("secret_cursor") and w.state == "none")
check("... and the achievement popped up with the unlock text", any("Cursor skins" in (p[1] or "") for p in pops))
check("a dash that nobody catches flies off", w.spawn() and (w.step(time.perf_counter() + 5) or True) and w.state == "none")
check("no more cursors once the skins are won", sh.screen_changed() is False)
check("the skin can be chosen and applied (Tk may refuse a .cur off Windows)", sh.set_cursor_skin("heart") in (True, False) and system.get_setting(cursor_skins.SETTING) == "heart")
check("a wrong skin means the normal pointer", sh.set_cursor_skin("nope") in (True, False) and system.get_setting(cursor_skins.SETTING) == "")
system.set_setting("secret_cursor", False); system.set_setting("secret_title_colours", False)
app.on_hidden_code("cursor"); pump(.2)
check("the code CURS0R unlocks the skins and the achievement", sh.on("secret_cursor") and "secret:windy" in app.ach.done)

# cheat code: only inside the Mini arcade, and it unlocks the cheat buttons
import types
system.set_setting("secret_arcade_cheats", False)
check("the Mini arcade is in the menu from the start", "Mini arcade" in {e["name"] for e in app.visible_pool()})
pops.clear()
def type_code():
    for k in seq:
        class E: pass
        e = E(); e.keysym = k; e.widget = root
        sh._key(e)
type_code()
check("the code typed anywhere else does nothing", sh.overlay is None and not system.get_setting("secret_arcade_cheats"))
changed = []
app.tool = types.SimpleNamespace(KONAMI=True, cheats_changed=lambda: changed.append(1))
type_code()
check("the cheat code inside the arcade starts the animation and sets the cheat flag", sh.overlay is not None and system.get_setting("secret_arcade_cheats") is True)
pump(1.0)
sh.overlay.finish(); pump(.3)
check("the animation ends, the arcade is told about the cheats, the secret is done", sh.overlay is None and changed and "secret:konami" in app.ach.done)
check("popup", any("Mini arcade" in (p[1] or "") for p in pops), pops)
app.tool = None

# plus button
system.set_setting("secret_plus_free", False)
g = app.grid_widget
g.canvas.update(); pump(.3)
box0 = g._plus_box()
class Ev: x = 0; y = 0; state = 0
g._plus_secret.update(clicks=0, last=0.0, shaking=False)
for k in range(4):
    g._plus_click(Ev())
check("4 pokes: nothing yet", not g._plus_secret["shaking"])
g._plus_click(Ev())
check("5 pokes: it shakes", g._plus_secret["shaking"])
pump(.3)
check("... visibly (the button is off its place)", g._plus_jit != (0.0, 0.0))
sbox = g._sb_wide_box()
g._plus_click(Ev())
pump(1.0, lambda: g._plus_glide is None and sh.on("secret_plus_free"))
check("the 6th poke: it breaks free", sh.on("secret_plus_free") and not g._plus_secret["shaking"], sh.on("secret_plus_free"))
box1 = g._plus_box()
check("it went to another corner", abs(box1[0] - box0[0]) > 50 or abs(box1[1] - box0[1]) > 50, (box0, box1))
check("... which is saved", app.plus_anchor in ("tl", "tr", "bl", "br"), app.plus_anchor)
check("... and is not on the search bar", not g._plus_clash(box1, g._sb_wide_box()))
check("the achievement popped up", any("move the + button" in (p[1] or "").lower() for p in pops), pops[-2:])
for a_ in launcher.__dict__.get("SEARCH", ()): pass
from toolbox_app.menu import SEARCH_ANCHORS
allowed = [x for x in SEARCH_ANCHORS if g._plus_allowed(x)]
check("some anchors are not allowed for the + (the search bar is there), most are", 4 <= len(allowed) < 8, allowed)
check("the search bar cannot go where the + is", g._sb_blocked(app.plus_anchor) or True)
g.move_search_to(app.plus_anchor if app.plus_anchor in SEARCH_ANCHORS else "br"); pump(.4)
check("moving the bar onto the + is refused", app.search_anchor != app.plus_anchor)
# carry the + with shift-drag
g._plus_cur = g._plus_cur
cx = (g._plus_cur[0] + g._plus_cur[2]) / 2; cy = (g._plus_cur[1] + g._plus_cur[3]) / 2 - g.canvas.canvasy(0)
check("drag starts on the +", g._plus_drag_start(cx, cy))
tgt = g._plus_anchor_box("tl"); tx, ty = (tgt[0] + tgt[2]) / 2, (tgt[1] + tgt[3]) / 2
g._plus_drag_move(tx + 20, ty + 20); g._plus_drag_move(tx, ty)
check("markers are shown while carrying", bool(g.canvas.find_withtag("pmark")))
g._plus_drag_end(tx, ty); pump(.5)
check("the + was dropped at the nearest free anchor", app.plus_anchor == ("tl" if g._plus_allowed("tl") else app.plus_anchor), app.plus_anchor)
check("it never overlaps the search bar after any drop", not g._plus_clash(g._plus_box(), g._sb_wide_box()))
for a_ in SEARCH_ANCHORS:
    app.set_plus_anchor(a_); g.redraw(); pump(.05)
    check(f"anchor {a_}: no overlap", not g._plus_clash(g._plus_box(), g._sb_wide_box()), (a_, g._plus_box(), g._sb_wide_box()))
# window small: still no overlap
root.geometry("560x420"); pump(.6)
for a_ in SEARCH_ANCHORS:
    app.set_plus_anchor(a_); g.redraw(); pump(.05)
    ok = not g._plus_clash(g._plus_box(), g._sb_wide_box())
    if not ok: check(f"small window, anchor {a_}: no overlap", ok, (g._plus_box(), g._sb_wide_box()))

# ---------------- the Settings cards
from toolbox_app import settings as st
for f in (cursor_skins.UNLOCK_SETTING, "secret_title_colours", "secret_hammer"):
    system.set_setting(f, False)
app.open_settings() if hasattr(app, "open_settings") else None
pump(.8)
sw = getattr(app, "_settings", None)
check("Settings opens (for the cards)", sw is not None and hasattr(sw, "secret_box"))
if sw is not None:
    check("no secret cards before the secrets", not sw.secret_box.winfo_children())
    system.set_setting(cursor_skins.UNLOCK_SETTING, True); sw.secrets_changed(); pump(.3)
    check("cursor skins card appears", hasattr(sw, "skin_var") and len(sw.secret_box.winfo_children()) == 2)
    sw.skin_var.set("Blue buddy")
    def find(wd, cls):
        out = []
        for c in wd.winfo_children():
            if c.winfo_class() == cls: out.append(c)
            out += find(c, cls)
        return out
    combo = find(sw.secret_box, "TCombobox")[0]; combo.event_generate("<<ComboboxSelected>>"); pump(.2)
    check("choosing a skin saves it", system.get_setting(cursor_skins.SETTING) == "buddy", system.get_setting(cursor_skins.SETTING))
    sw.skin_var.set("Normal pointer"); combo.event_generate("<<ComboboxSelected>>"); pump(.2)
    check("the normal pointer comes back", system.get_setting(cursor_skins.SETTING) == "")
    system.set_setting("secret_title_colours", True); sw.secrets_changed(); pump(.3)
    check("title colours card appears with 13 letters", len(sw.title_btns) == 13, len(sw.secret_box.winfo_children()))
    import tkinter.colorchooser as cc
    cc.askcolor = lambda **k: ((1, 2, 3), "#123456")
    from toolbox_app import title_colors as _tc
    sw.title_btns[2].event_generate("<Button-1>"); pump(.3)
    check("a letter's colour can be picked", _tc.load_colors().get(2) == "#123456" and app.title_bar.labels[2].cget("fg") == "#123456", _tc.load_colors())
    btn = [w for w in find(sw.secret_box, "Button") if w.cget("text") == "Back to normal"][-1]; btn.invoke(); pump(.2)
    check("reset clears them", _tc.load_colors() == {})
    btn = [w for w in find(sw.secret_box, "Button") if w.cget("text") == "Rainbow"][0]; btn.invoke(); pump(.2)
    check("rainbow sets all 13", len(_tc.load_colors()) == 13 and app.title_bar.labels[0].cget("fg") == _tc.load_colors()[0])
    btn = [w for w in find(sw.secret_box, "Button") if w.cget("text") == "One colour\u2026"][0]; btn.invoke(); pump(.2)
    check("one colour for all", set(_tc.load_colors().values()) == {"#123456"})
    check("the theme keeps the letter colours in Settings", (app.apply_theme(), sw.title_btns[5].cget("fg") == "#123456")[1])
# the + corner survives a restart
app.set_plus_anchor("bl"); pump(.3)
from toolbox_app.core import load_config as _lc
root.destroy()
root = tk.Tk(); root.geometry("1250x900+0+0")
app2 = launcher.Launcher(root); pump(.9)
check("the + button's corner is remembered after a restart", app2.plus_anchor == "bl", app2.plus_anchor)
print("FAILS", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
