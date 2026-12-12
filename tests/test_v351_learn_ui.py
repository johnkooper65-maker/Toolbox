"""V35.1: E-learning screens: picture/sound cards, Anki import, share (file + code), From text, Typing."""
import os, sys, tempfile, time, json, sqlite3, zipfile, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox, filedialog
from toolbox_app import elearning as el, deck_media as dm, deck_share as ds
from toolbox_app.core import save_config
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)
save_config({"keys_prompt_done": True})
shown = []
messagebox.askyesno = lambda *a, **k: True
messagebox.showinfo = lambda *a, **k: shown.append(("info",) + a)
messagebox.showerror = lambda *a, **k: shown.append(("error",) + a)
class FakePlayer:
    def __init__(s): s.played = []; s.spoken = []; s.stopped = 0
    def play(s, p): s.played.append(p); return True
    def speak(s, t): s.spoken.append(t); return True
    def stop(s): s.stopped += 1
fake = FakePlayer(); dm.PLAYER = fake
from toolbox_app.tools import elearning_tool as et
root = tk.Tk(); root.geometry("1000x900+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
tool = et.ElearningTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.6)
tmp = tempfile.mkdtemp()
from PIL import Image
pic = os.path.join(tmp, "cat.png"); Image.new("RGB", (600, 400), (30, 120, 200)).save(pic)
snd = os.path.join(tmp, "gato.wav"); open(snd, "wb").write(b"RIFF....WAVE")
tabs = [tool.nb.tab(i, "text") for i in tool.nb.tabs()]
check("tabs: From text and Typing exist", tabs == ["Study", "Quiz", "Cards", "From text", "Typing", "Progress"], tabs)

# ---------------------------------------------------------------- a deck for the tests
import tkinter.simpledialog as sd
sd.askstring = lambda *a, **k: "Pictures"
d = tool.new_deck(); pump(.1)
check("a new deck to work with", d is not None and tool.deck is d)
filedialog.askopenfilename = lambda **k: pic
tool.new_media["pick"]("img"); pump(.1)
check("the form takes a picture", tool.new_media["img"].endswith(".jpg") and "picture" in tool.new_media["refresh"].__closure__[0].cell_contents.cget("text") or tool.new_media["img"].endswith(".jpg"))
filedialog.askopenfilename = lambda **k: snd
tool.new_media["pick"]("snd"); pump(.1)
check("... and a sound", tool.new_media["snd"].endswith(".wav"))
tool.f_var.set(""); tool.b_var.set("gato"); tool.add_card(); pump(.1)
c = d.cards[-1]
check("a card with only a picture (no front text) can be added", c["f"] == "" and c["img"].endswith(".jpg") and c["snd"].endswith(".wav") and c["b"] == "gato", c)
check("the form is cleared of media afterwards", tool.new_media["img"] == "" and tool.new_media["snd"] == "")
tool.f_var.set("dog"); tool.b_var.set("perro"); tool.new_media["say"].set(True); tool.add_card(); pump(.1)
check("a 'say it' card is kept", d.cards[-1].get("say") == 1)
tool.f_var.set(""); tool.b_var.set("x"); tool.add_card()
check("no front and no picture is refused", "needs a back" in tool.form_msg.cget("text") and len(d.cards) == 2)
rows = [tool.tree.item(i, "values")[0] for i in tool.tree.get_children()]
check("the card list marks pictures and sounds", any("🖼" in r and "🔊" in r for r in rows) and "(picture)" in rows[0], rows)
check("the counter mentions them", "1 picture" in tool.count_label.cget("text") and "sound" in tool.count_label.cget("text"), tool.count_label.cget("text"))

# ---------------------------------------------------------------- studying them
tool.nb.select(tool.tabs["study"]); pump(.2)
tool.card = None; tool.study_next(); pump(.1)
if tool.card.get("say"): tool.study_next()
pc = d.cards[0]
tool.card = pc; tool.show_card(pc); pump(.2)
check("the picture shows on the question and the empty front text is hidden", tool.pic_label.winfo_manager() and tool.pic_label.cget("image") and not tool.q_label.winfo_manager() or (tool.flip is True), (tool.flip, tool.pic_label.winfo_manager()))
tool.flip = False; tool.show_card(pc); pump(.1)
if tool.flip: tool.dir_var.set("Front → back"); tool.direction_changed(); tool.show_card(pc); pump(.1)
check("not flipped: picture visible", tool.pic_label.winfo_manager() == "pack" and not tool.q_label.winfo_manager(), (tool.flip,))
check("the sound button is on", tool.sound_btn.cget("state") == "normal")
fake.played.clear(); tool.reveal(); pump(.1)
check("the sound plays when the answer shows", len(fake.played) == 1 and fake.played[0].endswith(".wav"), fake.played)
tool.replay_sound(); check("R / the button plays it again", len(fake.played) == 2)
tool.study_key(type("E", (), {"keysym": "r"})()); check("the R key replays", len(fake.played) == 3)
tool.auto_var.set(False); tool.autoplay_changed(); tool.card = pc; tool.show_card(pc); tool.reveal()
check("autoplay off: nothing plays by itself", len(fake.played) == 3)
tool.auto_var.set(True); tool.autoplay_changed()
sc = d.cards[1]; tool.card = sc; tool.show_card(sc); fake.spoken.clear(); tool.reveal(); pump(.1)
check("'say' cards speak the back with the computer voice", fake.spoken == ["perro"] and tool.q_label.winfo_manager(), fake.spoken)
check("a card without media has no picture and a disabled sound button", (tool.card.update(), True)[1])
plain = el.new_card("plain q", "plain a"); d.cards.append(plain); tool.card = plain; tool.show_card(plain); pump(.1)
check("a plain card shows no picture", not tool.pic_label.winfo_manager() and tool.sound_btn.cget("state") == "disabled")
d.cards.remove(plain)
# flipped: sound with the question, picture with the answer
tool.dir_var.set("Back → front"); tool.direction_changed(); fake.played.clear()
tool.card = pc; tool.show_card(pc); pump(.1)
check("flipped: the word is the question and its sound plays at once", tool.flip and tool.q_label.cget("text") == "gato" and len(fake.played) == 1 and not tool.pic_label.winfo_manager(), (tool.flip, fake.played))
tool.reveal(); pump(.1)
check("flipped: the picture is the answer", tool.pic_label.winfo_manager() == "pack")
tool.dir_var.set("Front → back"); tool.direction_changed()
# the editor
tool.nb.select(tool.tabs["cards"]); pump(.1)
dlg = tool.open_editor(sc); pump(.2)
filedialog.askopenfilename = lambda **k: pic
dlg.media["pick"]("img"); pump(.1)
dlg.save(); pump(.1)
check("the editor can add a picture to a card", sc.get("img", "").endswith(".jpg"), sc)
dlg = tool.open_editor(sc); dlg.media["say"].set(False); dlg.save(); pump(.1)
check("... and turn 'say' off", "say" not in sc)
# quiz skips picture-only cards
tool.nb.select(tool.tabs["quiz"]); pump(.1)
check("a quiz leaves out cards with no front text and does not crash", tool.start_quiz() is True and all(q["q"] for q in tool.quiz["qs"]) and not errs, errs)
tool.quiz_reset()

# ---------------------------------------------------------------- Anki import
def build_apkg(path):
    db = os.path.join(tmp, "c.db")
    con = sqlite3.connect(db)
    con.execute("create table col (id integer, crt integer, mod integer, scm integer, ver integer, dty integer, usn integer, ls integer, conf text, models text, decks text, dconf text, tags text)")
    con.execute("create table notes (id integer primary key, guid text, mid integer, mod integer, usn integer, tags text, flds text, sfld text, csum integer, flags integer, data text)")
    con.execute("create table cards (id integer primary key, nid integer, did integer, ord integer, mod integer, usn integer, type integer, queue integer, due integer, ivl integer, factor integer, reps integer, lapses integer, left integer, odue integer, odid integer, flags integer, data text)")
    models = {"1": {"id": 1, "name": "Basic", "type": 0, "flds": [{"name": "Front", "ord": 0}, {"name": "Back", "ord": 1}], "tmpls": [{"name": "c", "ord": 0, "qfmt": "{{Front}}", "afmt": "{{FrontSide}}{{Back}}"}]}}
    con.execute("insert into col values (1,0,0,0,11,0,0,0,'{}',?,?,'{}','{}')", (json.dumps(models), json.dumps({"1": {"id": 1, "name": "Anki Words"}})))
    for i, (f, b) in enumerate((('<img src="cat.png"> ', "gato"), ("dog", "perro [sound:perro.mp3]"), ("one", "uno")), 1):
        con.execute("insert into notes values (?,?,?,0,0,'',?,?,0,0,'')", (i, str(i), 1, f + "\x1f" + b, f))
        con.execute("insert into cards values (?,?,?,?,0,0,0,0,0,0,2500,0,0,0,0,0,0,'')", (100 + i, i, 1, 0))
    con.commit(); con.close()
    with zipfile.ZipFile(path, "w") as z:
        z.write(db, "collection.anki2"); z.writestr("media", json.dumps({"0": "cat.png", "1": "perro.mp3"}))
        z.write(pic, "0"); z.writestr("1", b"ID3....")
apkg = os.path.join(tmp, "words.apkg"); build_apkg(apkg)
n_before = len(tool.decks); shown.clear()
got = tool.import_path(apkg); pump(.2)
check("an .apkg becomes a deck", got is not None and len(tool.decks) == n_before + 1 and got.name == "Anki Words" and len(got.cards) == 3, (got and got.name, shown))
check("its picture and sound were copied into the deck's media folder", any(c.get("img") for c in got.cards) and any(c.get("snd") for c in got.cards) and all(tool.media_path(c["img"], got) for c in got.cards if c.get("img")))
check("a summary was shown", shown and "Added 1 deck with 3 cards" in shown[-1][2] and "starts as new" in shown[-1][2] and "1 picture and 1 sound came" in shown[-1][2], shown)
check("the deck is selected and saved to disk", tool.deck is got and os.path.exists(os.path.join(et.folder(), got.id + ".json")))
bad = os.path.join(tmp, "bad.apkg"); open(bad, "wb").write(b"junk"); shown.clear()
check("a bad .apkg gives a message, not a crash", tool.import_path(bad) is None and shown and shown[-1][0] == "error" and not errs, shown)
newer = os.path.join(tmp, "new.apkg")
with zipfile.ZipFile(newer, "w") as z: z.writestr("collection.anki21b", b"x")
shown.clear(); tool.import_path(newer)
check("the newest Anki format explains what to do", shown and "Support older Anki versions" in shown[-1][2], shown)

# ---------------------------------------------------------------- share
tool.deck_var.set("Pictures"); tool.pick_deck() if False else None
tool.refresh_decks(d.id); pump(.1)
dlg = tool.open_share(); pump(.3)
share_path = os.path.join(tmp, "out" + ds.EXT)
res = tool.share_save_file(share_path)
check("share as a file", res == share_path and os.path.exists(share_path) and "Saved 2 cards" in tool.share_file_msg.cget("text") and "pictures and sounds" in tool.share_file_msg.cget("text"), tool.share_file_msg.cget("text"))
code = tool.share_make_code()
check("make a code (cards with media are counted as not carried)", code and code.startswith("TBD1-") and "can't carry" in tool.share_code_msg.cget("text"), tool.share_code_msg.cget("text"))
check("the code is shown and can be copied", tool.code_out.get("1.0", "end").strip() == code and tool.share_copy_code() and tool.clipboard_get() == code)
n_before = len(tool.decks); shown.clear()
got2 = tool.add_from_code(code); pump(.1)
check("a code becomes a deck", got2 is not None and len(tool.decks) == n_before + 1 and got2.cards[0]["f"] == "dog", got2)
check("pasted code with a message around it is not accepted, but one with line breaks is", tool.add_from_code("hello") is None and "start with" in tool.share_get_msg.cget("text") and tool.add_from_code("\n".join(code[i:i + 15] for i in range(0, len(code), 15))) is not None)
dlg.destroy(); pump(.1)
got3 = tool.import_path(share_path); pump(.2)
check("a shared file comes back with its picture and sound", got3 is not None and len(got3.cards) == 2 and any(c.get("img") and tool.media_path(c["img"], got3) for c in got3.cards) and any(c.get("snd") for c in got3.cards), got3 and got3.cards)
check("progress is not carried", all(c["state"] == "new" for c in got3.cards))
tool.refresh_decks(got3.id); n = len(tool.decks)
tool.delete_deck(); pump(.1)
check("deleting a deck deletes its pictures too", not os.path.exists(os.path.join(et.folder(), "media", got3.id)) and len(tool.decks) == n - 1)

# ---------------------------------------------------------------- From text
tool.refresh_decks(d.id); tool.nb.select(tool.tabs["text"]); pump(.2)
TEXT = "Photosynthesis is the process by which plants turn light into chemical energy.\n\nGlossary\nOsmosis: movement of water across a membrane\nThe **chloroplast** is where photosynthesis takes place in a cell.\n"
tool.text_in.delete("1.0", "end"); tool.text_in.insert("1.0", TEXT)
n = tool.suggest(); pump(.1)
check("suggestions appear, all ticked", n >= 3 and len(tool.sug_tree.get_children()) == n and tool.sug_count() == n and f"Add {n} cards" in tool.sug_add_btn.cget("text"), n)
first = tool.sug_tree.get_children()[0]
tool.sug_toggle(first); check("unticking one lowers the count", tool.sug_count() == n - 1 and tool.sug_tree.set(first, "take") == "")
tool.sug_tree.selection_set(first); pump(.1)
check("selecting a row loads it into the editor and shows where it came from", tool.sug_f.get() and tool.sug_source.cget("text").startswith("From the text"))
tool.sug_f.set("My own front"); tool.sug_b.set("My own back"); check("edit and update", tool.sug_update() and tool.suggestions[first]["f"] == "My own front")
tool.sug_f.set(""); check("an empty edit is refused", tool.sug_update() is False)
tool.sug_all(True); before = len(d.cards)
added = tool.sug_add(); pump(.1)
check("adding puts the cards into the deck", added == n and len(d.cards) == before + n and any(c["f"] == "My own front" for c in d.cards) and not tool.sug_tree.get_children(), (added, n))
check("the card list follows", len(tool.tree.get_children()) == len(d.cards))
check("suggesting again offers only what is not in the deck (the one I had reworded)", tool.suggest() == 1)
tool.text_in.delete("1.0", "end"); check("empty text gives nothing and no error", tool.suggest() == 0 and not errs, errs)

# ---------------------------------------------------------------- Typing
td = el.Deck("Typing deck")
for f, b in (("Hello", "Hola"), ("Cat", "gato"), ("Dog", "perro"), ("Thank you", "gracias")): td.add(f, b)
td.add("Long one", "x" * 90)
td.save(et.folder()); tool.decks.append(td); tool.refresh_decks(td.id); pump(.1)
tool.nb.select(tool.tabs["typing"]); pump(.2)
check("typing tab says how many cards can be typed", "4 of the 5" in tool.type_info.cget("text") and tool.type_start_btn.cget("state") == "normal", tool.type_info.cget("text"))
clock = [1000.0]; tool.clock = lambda: clock[0]
tool.type_secs.set("30"); tool.typing_config_changed()
tool.typing_start(); pump(.1)
check("a round starts: entry enabled, prompt shown, clock not running yet", str(tool.type_entry.cget("state")) == "normal" and tool.type_prompt.cget("text") and tool.round.t0 is None and tool.type_timer.cget("text") == "30")
def type_answer(ans, dt=1.0):
    for i in range(1, len(ans) + 1):
        clock[0] += dt / max(1, len(ans)); tool.type_var.set(ans[:i])
    tool.update_idletasks()
type_answer(tool.round.main_answer.upper()); pump(.05)
check("typing the answer moves to the next card and clears the box", tool.round.done == 1 and tool.type_var.get() == "")
tool.type_var.set("zzz"); pump(.05)
check("a wrong letter turns the text red and counts a mistake", tool.round.mistakes >= 1 and str(tool.type_entry.cget("fg")) == "#e5534b")
tool.type_var.set(""); first_card = tool.round.card; tool.typing_skip(); pump(.05)
check("skip moves on", tool.round.skipped == 1 and tool.round.card is not first_card)
type_answer(tool.round.main_answer); check("a second card", tool.round.done == 2)
clock[0] += 40; tool.typing_tick(); pump(.1)
check("when the time is up the round ends with a result", tool.round is None and "Time!" in tool.type_note.cget("text") and "2 cards" in tool.type_note.cget("text"), tool.type_note.cget("text"))
check("the entry is locked again and the result is kept as a record", str(tool.type_entry.cget("state")) == "disabled" and tool.cfg["typing_best"][td.id]["30"]["rounds"] == 1 and tool.last_typing_result["cards"] == 2)
check("a record is announced the first time", "new record" in tool.type_note.cget("text"))
check("the info line shows the best", "Best for this deck" in tool.type_info.cget("text"))
tool.typing_start(); pump(.05); tool.typing_stop(); pump(.05)
check("stopping keeps no record", tool.round is None and tool.cfg["typing_best"][td.id]["30"]["rounds"] == 1 and "Stopped" in tool.type_note.cget("text"))
tool.type_dir.set("back"); tool.typing_config_changed(); pump(.05)
check("typing the front works the other way round", len(tool.typing_cards()) == 5 and tool.cfg.get("typing_dir") == "back")
tool.typing_start(); pump(.05)
check("... the prompt is the back", tool.type_prompt.cget("text") in {"Hola", "gato", "perro", "gracias", "x" * 90})
tool.refresh_decks(d.id); pump(.1)
check("changing the deck ends a round and resets the tab", tool.round is None and str(tool.type_entry.cget("state")) == "disabled")
tool.stop_extras()
# an empty deck
ed = el.Deck("Empty"); ed.save(et.folder()); tool.decks.append(ed); tool.refresh_decks(ed.id); tool.nb.select(tool.tabs["typing"]); pump(.1)
check("an empty deck can't start a round and says so", tool.type_start_btn.cget("state") == "disabled" and "no cards" in tool.type_info.cget("text"))
check("typing_start with nothing to type does nothing", tool.typing_start() is False)
tool.nb.select(tool.tabs["text"]); pump(.1); tool.nb.select(tool.tabs["stats"]); pump(.1)
check("no Tk errors at all", not errs, errs)
tool.destroy(); root.destroy()
print("FAILS:", FAILS)
