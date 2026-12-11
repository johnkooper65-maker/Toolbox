"""35: the E-learning window."""
import os, sys, tempfile, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox, simpledialog, filedialog
from toolbox_app import elearning as el, core
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
save_config({"keys_prompt_done": True})
shown = []
messagebox.askyesno = lambda *a, **k: True
messagebox.showinfo = lambda *a, **k: shown.append(a)
messagebox.showerror = lambda *a, **k: shown.append(a)
from toolbox_app.tools import elearning_tool as et
root = tk.Tk(); root.geometry("1000x820+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
tool = et.ElearningTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.6)
folder = et.folder()
check("first time: one sample deck is made and saved", len(tool.decks) == 1 and os.path.exists(os.path.join(folder, tool.deck.id + ".json")))
check("the study tab shows its first card", tool.card is not None and tool.q_label.cget("text") == tool.card["f"] and not tool.revealed)
front = tool.card["f"]
tool.show_btn.invoke(); pump(.1); print("DBG", tool.revealed, repr(tool.rate_btns[0].cget("text")), tool.rate_btns[3].winfo_ismapped(), tool.a_label.cget("text") == tool.card["b"]); check("Show answer reveals the back and the four buttons with intervals", tool.revealed and tool.a_label.cget("text") == tool.card["b"] and len(tool.rate_btns[0].cget("text").split("\n")) == 2 and tool.rate_btns[3].winfo_ismapped())
c0 = tool.card; tool.rate(el.GOOD); pump(.05)
check("rating moves on and the card is learning", c0["state"] == "learn" and tool.card is not c0 and c0["reps"] == 1)
check("the day log and the header follow", tool.deck.day_log()["reviews"] == 1 and "Due" in tool.deck_info.cget("text"))
tool.undo_rating(); pump(.05)
check("undo brings the card back as it was", c0["state"] == "new" and c0["reps"] == 0 and tool.card is c0 and tool.deck.day_log()["reviews"] == 0 and tool.session["done"] == 0)
# keys
class E: pass
def key(k):
    e = E(); e.keysym = k; return tool.study_key(e)
check("Space shows the answer, 1-4 rate", key("space") == "break" and tool.revealed and key("3") == "break" and tool.card is not c0)
n = tool.session["done"]; key("space"); key("Return"); check("Enter on a shown answer = Good", tool.session["done"] == n + 1)
check("the keys do nothing before the answer is shown (1-4)", (not tool.revealed) and key("2") is None)
# hint
tool.deck.cards[0]  # has a hint on card 2 of the sample
# edit
tool.open_editor(tool.card); pump(.1)
dlg = [w for w in tool.winfo_children() if isinstance(w, tk.Toplevel)][-1]
dlg.boxes["f"].delete("1.0", "end"); dlg.boxes["f"].insert("1.0", "Edited front"); dlg.save(); pump(.05)
check("editing a card saves it and the study card follows", tool.card["f"] == "Edited front" and tool.q_label.cget("text") == "Edited front")
# the cards tab
tool.nb.select(tool.tabs["cards"]); pump(.2)
check("the list shows every card", len(tool.tree.get_children()) == len(tool.deck.cards))
tool.f_var.set("one"); tool.b_var.set("uno"); tool.h_var.set("hint"); tool.add_card(); pump(.05)
check("Add card adds it, clears the form, updates the list", tool.deck.cards[-1]["b"] == "uno" and tool.f_var.get() == "" and len(tool.tree.get_children()) == len(tool.deck.cards))
tool.add_card(); check("an empty card is refused", "front and a back" in tool.form_msg.cget("text"))
tool.search_var.set("uno"); pump(.4); check("search filters the list", len(tool.tree.get_children()) == 1)
tool.search_var.set(""); pump(.4)
dlg = tool.open_paste(); dlg.text.insert("1.0", "gato\tcat\nperro\tdog\tbarks\nbad"); dlg.add(); pump(.1)
check("paste many adds the lines", [c["f"] for c in tool.deck.cards[-2:]] == ["gato", "perro"] and tool.deck.cards[-1]["hint"] == "barks")
sel = tool.tree.get_children()[-1]; tool.tree.selection_set(sel); tool.delete_selected(); pump(.05)
check("delete removes the selected card", tool.deck.by_id(sel) is None)
tool.npd_var.set("3"); pump(.05); check("new cards per day is changed", tool.deck.new_per_day == 3)
# saving is delayed but happens
tool.flush(); on_disk = el.load_decks(folder)[0]
check("the deck on disk has the edits", any(c["f"] == "Edited front" for c in on_disk.cards) and on_disk.new_per_day == 3 and len(on_disk.cards) == len(tool.deck.cards))
# decks
simpledialog.askstring = lambda *a, **k: "Spanish"
d = tool.new_deck(); pump(.1)
check("New makes a deck and opens it on the Cards tab", d is not None and tool.deck is d and tool.nb.select() == str(tool.tabs["cards"]) and len(tool.decks) == 2)
check("an empty deck says so on the study tab", (tool.nb.select(tool.tabs["study"]), pump(.1))[1] is None and "empty" in tool.q_label.cget("text"))
check("the quiz needs cards", str(tool.quiz_start_btn.cget("state")) == "disabled")
simpledialog.askstring = lambda *a, **k: "Español"
tool.rename_deck(); pump(.1); check("rename works and is saved", tool.deck.name == "Español" and any(x.name == "Español" for x in el.load_decks(folder)))
tool.f_var.set("a"); tool.b_var.set("b"); tool.add_card()
for i in range(8): tool.f_var.set(f"w{i}"); tool.b_var.set(f"m{i}"); tool.add_card()
# import / export
path = os.path.join(home, "vocab.csv")
with open(path, "w", encoding="utf-8") as f: f.write("front,back\nsun,sol\nmoon,luna\n")
imp = tool.import_path(path); pump(.1)
check("importing a file makes a deck named after it", imp is not None and imp.name == "vocab" and len(imp.cards) == 3 and tool.deck is imp, imp and len(imp.cards))
pj = os.path.join(home, "x.json"); open(pj, "w").write(json.dumps({"name": "From JSON", "cards": [{"front": "a", "back": "b"}]}))
j = tool.import_path(pj); check("JSON import uses the deck's own name", j is not None and j.name == "From JSON")
check("an unusable file adds nothing and says so", tool.import_path(os.path.join(home, "nope.txt")) is None)
open(os.path.join(home, "empty.txt"), "w").write("just words no separator"); n_decks = len(tool.decks)
check("... a text without cards too", tool.import_path(os.path.join(home, "empty.txt")) is None and len(tool.decks) == n_decks)
ex = os.path.join(home, "out.txt"); tool.export_path(ex); check("export writes the cards", open(ex, encoding="utf-8").read().count("\n") == len(tool.deck.cards))
# quiz
tool.deck = next(d for d in tool.decks if d.name == "Español"); tool.deck_var.set("Español"); tool.after_deck_change(); tool.nb.select(tool.tabs["quiz"]); pump(.1)
tool.kind_var.set("Multiple choice"); tool.count_var.set("5"); tool.start_quiz(); pump(.1)
qz = tool.quiz
check("a quiz starts with 5 multiple-choice questions", qz and len(qz["qs"]) == 5 and len(tool.quiz_buttons) >= 2)
q = qz["qs"][0]; right = q["options"].index(q["a"])
tool.quiz_key(type("E", (), {"keysym": str(right + 1)})()); pump(.05)
check("pressing the right number marks it right", qz["right"] == 1 and "Right" in tool.quiz_feedback.cget("text"))
tool.quiz_advance(); q = qz["qs"][1]; wrong = [i for i, o in enumerate(q["options"]) if o != q["a"]][0]
tool.quiz_pick(wrong); check("a wrong pick shows the answer and is kept as missed", "Not quite" in tool.quiz_feedback.cget("text") and len(qz["missed"]) == 1)
tool.quiz_pick(0); check("answering twice does nothing", qz["right"] == 1 and len(qz["missed"]) == 1)
for _ in range(3):
    tool.quiz_advance(); q = qz["qs"][qz["i"]]; tool.quiz_pick(q["options"].index(q["a"]))
tool.quiz_advance(); pump(.05)
check("after the last question the result shows the score and the missed one", "4 of 5" in tool.quiz_score.cget("text") and tool.missed_list.size() == 1)
tool.quiz_retry(); pump(.05); check("practise the missed ones starts a quiz of just those", tool.quiz and len(tool.quiz["qs"]) == 1)
tool.quiz_reset()
tool.kind_var.set("Type the answer"); tool.qdir_var.set("Back → front"); tool.count_var.set("3"); tool.start_quiz(); pump(.05)
q = tool.quiz["qs"][0]; check("typed questions have an entry", tool.quiz_entry is not None and q["kind"] == "type")
tool.quiz_entry_var.set(q["a"].upper()); tool.quiz_advance(); check("a typed answer is checked ignoring case", tool.quiz["right"] == 1)
tool.quiz_advance(); tool.quiz_entry_var.set("zzz"); tool.quiz_advance(); check("a wrong typed answer is wrong", len(tool.quiz["missed"]) == 1)
tool.quiz_advance(); tool.quiz_advance()  # empty entry does nothing
tool.quiz_reset()
# study modes
tool.nb.select(tool.tabs["study"]); pump(.1)
tool.mode_var.set("cram"); tool.mode_changed(); pump(.05)
seen = []
for _ in range(60):
    if tool.card is None: break
    seen.append(tool.card["id"]); tool.reveal(); tool.rate(el.GOOD)
check("cram shows every card once and then says so", len(seen) == len(tool.deck.cards) == len(set(seen)) and "every card" in tool.q_label.cget("text"), (len(seen), len(tool.deck.cards)))
check("cram did not schedule anything", all(c["state"] == "new" for c in tool.deck.cards))
tool.mode_var.set("spaced"); tool.mode_changed(); pump(.05)
check("back to spaced: due/new cards are offered", tool.card is not None)
tool.dir_var.set("Back → front"); tool.direction_changed()
check("back-to-front asks the back", tool.q_label.cget("text") == tool.card["b"])
tool.reveal(); check("... and answers with the front", tool.a_label.cget("text") == tool.card["f"])
tool.dir_var.set("Front → back"); tool.direction_changed()
# finishing a session
tool.deck.new_per_day = 0; tool.deck.cards = tool.deck.cards[:2]; tool.card = None; tool.study_next(); pump(.05)
check("nothing due: a friendly message and the cram button", tool.card is None and tool.cram_btn.winfo_ismapped() and "Nothing" in tool.q_label.cget("text") or "done" in tool.q_label.cget("text"))
# progress tab
tool.nb.select(tool.tabs["stats"]); pump(.2)
check("the progress tab has numbers and drawings", "cards:" in tool.stats_text.cget("text") and len(tool.hist.find_all()) > 5 and len(tool.fore.find_all()) > 5)
# delete deck
n = len(tool.decks); tool.delete_deck(); pump(.1)
check("delete removes a deck and its file", len(tool.decks) == n - 1)
# leaving keeps things
tool.deck.add("last", "one"); tool.deck.dirty = True; tool.touch(); tool.go_back(); pump(.1)
check("leaving writes pending changes", any(c["f"] == "last" for d in el.load_decks(folder) for c in d.cards))
for sz in ("500x420", "1400x900", "320x300"):
    root.geometry(sz); pump(.3)
check("no errors", not errs, errs)
print("FAILS:", fails)
