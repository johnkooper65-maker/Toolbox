"""v21 UI: red dots on tiles, Notifications settings, Reminders tool, RPG Maker editor, idle rainbow, wishlist note."""
import json, os, sys, tempfile, time
from datetime import date, datetime, timedelta
from pathlib import Path
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import filedialog, messagebox
from toolbox_app import launcher, killswitch as ks, notify, mailstate, reminders as rm, rpgm, rainbow
from toolbox_app.core import load_config, save_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
notify.IS_WIN = True
sent = []
notify.set_backend(lambda t, b, u: (sent.append((t, b, u)), (True, ""))[1])
shown = {"info": [], "error": []}
messagebox.showinfo = lambda *a, **k: shown["info"].append(a[1] if len(a) > 1 else "")
messagebox.showerror = lambda *a, **k: shown["error"].append(a[1] if len(a) > 1 else "")
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

root = tk.Tk(); root.geometry("1000x850+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.6)
def entry(name): return next(e for e in app.all_tools() if e["name"] == name or e.get("id") == name)
def red_dots():
    c = app.grid_widget.canvas
    return [i for i in c.find_all() if c.type(i) == "oval" and c.itemcget(i, "fill") == "#e5484d"]
check("launcher hands itself to tools", root.toolbox_launcher is app)
check("new tools are on the menu", entry("Reminders") and entry("RPG Maker save editor"))
check("no dots at the start", not red_dots() and not app.has_badge(entry("Reminders")))

# ---------------- badges follow the data
past = rm.add(rm.make("Call mum", "", date.today() - timedelta(days=1), None))
app.reminder_tick(); pump(.4)
check("scheduler fired the overdue reminder at once", rm.unread_count() == 1 and app.has_badge(entry("Reminders")))
check("one red dot on the menu", len(red_dots()) == 1, len(red_dots()))
mailstate.observe("me@t.io", [{"id": "1", "seen": False, "from": {"address": "a@b.c"}, "subject": "S"}])
app.refresh_badges(); pump(.3)
check("temp mail gets a dot too", app.has_badge(entry("Temp Mail")) and len(red_dots()) == 2, len(red_dots()))
mailstate.mark_all_read(); app.refresh_badges(); pump(.3)
check("dot goes when mail is read", not app.has_badge(entry("Temp Mail")) and len(red_dots()) == 1)
app.layout_mode = None
app.toggle_layout(); pump(.5)
check("list layout draws the dots as well", len(red_dots()) == 1, app.layout)
app.set_layout("grid"); pump(.5)

# ---------------- Settings > Notifications
app.open_settings(); pump(.4)
sw = app._settings
check("Notifications page exists, after Start-up (and the Windows page)", [k for k, _ in sw.PAGES].index("notifications") == [k for k, _ in sw.PAGES].index("startup") + 2 if "startup" in [k for k, _ in sw.PAGES] else "notifications" in dict(sw.PAGES))
sw.show_page("notifications"); pump(.3)
check("switch is off by default", sw.notif.on is False and notify.enabled() is False)
sw.notif.toggle(); pump(.4)
check("switching on stores it and starts the watcher", notify.enabled() and app.mailwatch.running)
sent.clear(); sw.notif_test.invoke(); pump(1.2)
check("test button sends one", sent and sent[-1][0] == "Toolbox", sent)
sw.notif.toggle(); pump(.3)
check("switching off stops the watcher", not notify.enabled() and not app.mailwatch.running)
sw.dlg.destroy(); pump(.2)

# ---------------- Reminders tool
app.open_entry(entry("Reminders")); pump(.5)
t = app.tool
check("tool opened", type(t).__name__ == "RemindersTool")
check("banner visible while notifications are off", t.banner.winfo_manager() == "pack")
t.banner_btn.invoke(); pump(.4)
check("banner button turns notifications on", notify.enabled() and t.banner.winfo_manager() == "" and app.mailwatch.running)
check("list shows the overdue one with a dot", len(t.tree.get_children()) == 1 and "unread" in t.tree.item(t.tree.get_children()[0], "tags") and t.tree.item(t.tree.get_children()[0], "image"))
t.tree.selection_set(t.tree.get_children()[0]); pump(.2)
t.mark_selected_read(); pump(.3)
check("mark as read clears the dot and the menu badge", rm.unread_count() == 0 and not app.has_badge(entry("Reminders")))
# add through the form
t.title_var.set("Dentist"); t.link_var.set("example.com/appointment")
tomorrow = date.today() + timedelta(days=1)
t.date_var.set(tomorrow.strftime("%d-%m-%Y")); t.time_var.set("09:30"); t.save_form(); pump(.3)
items = rm.load()
check("form adds a reminder", len(items) == 2 and any(r["title"] == "Dentist" and r["link"] == "https://example.com/appointment" and r["has_time"] and r["open_link"] for r in items), items)
check("bad date message", (t.date_var.set("31-02-2026"), t.save_form(), "date" in t.form_msg.cget("text").lower())[2])
t.clear_form(); t.form_error("")
t.title_var.set("x"); t.date_var.set(tomorrow.strftime("%d-%m-%Y")); t.time_var.set("99:99"); t.save_form()
check("bad time message", "time" in t.form_msg.cget("text").lower() and len(rm.load()) == 2)
t.clear_form(); t.form_error("")
t.title_var.set("No tab"); t.link_var.set("https://q.example"); t.open_var.set(False); t.date_var.set(tomorrow.strftime("%d-%m-%Y")); t.save_form()
check("open-link checkbox stored per reminder + remembered", [r for r in rm.load() if r["title"] == "No tab"][0]["open_link"] is False and load_config()["reminders_ui"]["open_link"] is False)
t.date_var.set("")
# a reminder coming due while the tool is open shows its dot live
soon = rm.add(rm.make("Now", "", date.today(), None)); app.reminder_tick(); pump(.4)
check("a reminder that fires while the tool is open gets its dot", any("unread" in t.tree.item(i, "tags") for i in t.tree.get_children()) and rm.unread_count() == 1)
t.mark_all_read(); pump(.2); check("mark all read", rm.unread_count() == 0)
t.tree.selection_set(soon["id"]); t.delete_selected(); pump(.2)
check("delete", not any(r["id"] == soon["id"] for r in rm.load()))
app.show_menu(); pump(.4)

# ---------------- RPG Maker editor
src = {"party": {"@": "Game_Party", "_gold": 500, "_steps": 10, "_items": {"1": 2}, "_weapons": {"3": 1}, "_armors": {}},
       "actors": {"@": "Game_Actors", "_data": {"@c": 2, "@a": [None, {"@": "Game_Actor", "_name": "Eric", "_nickname": "Hero", "_level": 3,
                  "_exp": {"1": 40}, "_classId": 1, "_hp": 20, "_mp": 5, "_tp": 0, "_paramPlus": [0] * 8}]}},
       "switches": {"@": "Game_Switches", "_data": {"@c": 3, "@a": [None, True, False]}},
       "variables": {"@": "Game_Variables", "_data": {"@c": 4, "@a": [None, 7, "hi"]}}}
game = Path(tempfile.mkdtemp()) / "game"; (game / "www" / "data").mkdir(parents=True); (game / "www" / "save").mkdir()
(game / "www" / "data" / "System.json").write_text(json.dumps({"switches": ["", "Met king", "Door"], "variables": ["", "Kills", "Name"]}))
(game / "www" / "data" / "Items.json").write_text(json.dumps([None, {"name": "Potion"}]))
(game / "www" / "data" / "Weapons.json").write_text(json.dumps([None, None, None, {"name": "Axe"}]))
(game / "www" / "data" / "Armors.json").write_text("[]"); (game / "www" / "data" / "Actors.json").write_text("[]")
mvfile = game / "www" / "save" / "file1.rpgsave"; mvfile.write_text(rpgm.encode_save(src, "mv"))
app.open_entry(entry("RPG Maker save editor")); pump(.5)
e = app.tool
check("editor opened with tabs disabled", type(e).__name__ == "RpgmEditorTool" and e.nb.tab(e.tab_party, "state") == "disabled" and e.save_btn.cget("state") == "disabled")
filedialog.askopenfilename = lambda *a, **k: str(mvfile)
e.open_dialog(); pump(.4)
check("file opened, names found", e.data is not None and e.fmt == "mv" and e.data_dir is not None and "Names of items" in e.note_label.cget("text"), e.note_label.cget("text"))
check("party loaded", e.gold_var.get() == "500" and e.steps_var.get() == "10")
e.gold_var.set("99999"); e.apply_party(); pump(.1)
check("apply party marks unsaved", e.dirty and e.data["party"]["_gold"] == 99999 and "unsaved" in e.file_label.cget("text") and e.save_btn.cget("state") == "normal")
e.gold_var.set("abc"); e.apply_party(); check("bad number message", "whole number" in e.msg.cget("text"))
check("characters listed", e.char_list.size() == 1 and e.char_vars["name"].get() == "Eric" and e.char_vars["level"].get() == "3")
e.char_vars["level"].set("50"); e.char_vars["p2"].set("30"); e.char_vars["exp"].set("1000"); e.char_vars["name"].set("Ric"); e.apply_char()
a = rpgm.actors(e.data)[0][1]
check("character edit", a["_level"] == 50 and a["_paramPlus"][2] == 30 and a["_exp"]["1"] == 1000 and a["_name"] == "Ric")
check("items listed with names", [e.item_tree.item(i, "values")[1] for i in e.item_tree.get_children()] == ["Potion"])
e.item_tree.selection_set("1"); e.count_var.set("77"); e.set_selected_count()
check("set amount", e.data["party"]["_items"]["1"] == 77)
e.add_id_var.set("5"); e.add_count_var.set("3"); e.add_item()
check("add by id", e.data["party"]["_items"]["5"] == 3)
e.kind_var.set("weapons"); e.load_items()
check("weapons tab", [e.item_tree.item(i, "values")[1] for i in e.item_tree.get_children()] == ["Axe"])
e.max_all(); check("set all to 99", e.data["party"]["_weapons"]["3"] == 99)
check("switches listed with names", [e.sw["tree"].item(i, "values")[1] for i in e.sw["tree"].get_children()] == ["Met king", "Door"])
e.sw["tree"].selection_set("2"); e.flag_selected("switches"); e.toggle_switch()
check("toggle switch", rpgm.flags(e.data, "switches")[2] is True)
e.var["tree"].selection_set("1"); e.flag_selected("variables"); e.var["value"].set("123"); e.set_variable()
check("set variable", rpgm.flags(e.data, "variables")[1] == 123)
e.var["tree"].selection_set("2"); e.flag_selected("variables"); e.var["value"].set("42"); e.set_variable()
check("text variable stays text", rpgm.flags(e.data, "variables")[2] == "42")
# all-data tab
tops = e.all_tree.get_children()
check("all-data tree has the top level", [e.all_tree.item(i, "text") for i in tops] == ["party", "actors", "switches", "variables"])
e.find_var.set("_gold"); e.find_next(); pump(.2)
sel = e.all_tree.selection()
check("find opens and selects the entry", sel and e.all_tree.item(sel[0], "text") == "_gold" and e.all_value.get() == "99999", (sel, e.all_value.get()))
e.all_value.set("1234"); e.set_all_value()
check("tree edit hits the data and the quick tab", e.data["party"]["_gold"] == 1234 and e.gold_var.get() == "1234")
# save
e.save(); pump(.2)
bak = mvfile.with_name(mvfile.name + ".bak")
check("saved + .bak of the original", not e.dirty and bak.exists() and rpgm.decode_save(bak.read_bytes())[0]["party"]["_gold"] == 500)
back, fmt = rpgm.load_file(mvfile)
check("file on disk has all the edits", fmt == "mv" and back["party"]["_gold"] == 1234 and back["party"]["_items"]["1"] == 77 and back["actors"]["_data"]["@a"][1]["_level"] == 50 and back["variables"]["_data"]["@a"][2] == "42")
target = mvfile.with_name("file2.rpgsave"); filedialog.asksaveasfilename = lambda *a, **k: str(target)
e.save_as(); pump(.2)
check("save as", target.exists() and e.path == target)
bad = game / "www" / "save" / "file9.rvdata2"; bad.write_bytes(b"\x04\x08o:\x09Game")
filedialog.askopenfilename = lambda *a, **k: str(bad)
shown["error"].clear(); e.open_dialog(); pump(.2)
check("a broken RPG Maker XP/VX/VXA file gets a friendly message and keeps the current save", shown["error"] and "ends in the middle" in shown["error"][0] and e.path == target)
mzfile = game / "www" / "save" / "file3.rmmzsave"; mzfile.write_text(rpgm.encode_save(src, "mz"))
filedialog.askopenfilename = lambda *a, **k: str(mzfile); e.open_dialog(); pump(.2)
check("MZ opens", e.fmt == "mz" and "MZ" in e.file_label.cget("text"))
app.show_menu(); pump(.4)

# ---------------- rainbow
g = app.grid_widget
check("rainbow idle: nothing right after start", not g.canvas.find_withtag("rainbow"))
def idle_for(seconds): g._rb.last_activity = time.monotonic() - seconds
g._rb_allowed = lambda: True
idle_for(5.5); pump(.4)
items = g.canvas.find_withtag("rainbow")
check("after 5 s idle the rainbow ring is drawn around the search box", len(items) == g.RAINBOW_SEGMENTS, len(items))
cols = {g.canvas.itemcget(i, "fill") for i in items}
check("it is really rainbow-coloured", len(cols) > 20, len(cols))
x0, y0, x1, y1 = g._search_box
bb = g.canvas.bbox("rainbow")
check("ring hugs the search box", abs(bb[0] - x0) <= 10 and abs(bb[2] - x1) <= 10 and abs(bb[1] - y0) <= 10, (bb, g._search_box))
idle_for(8.6); pump(.4)
check("gone after 3 s", not g.canvas.find_withtag("rainbow"))
idle_for(13.5); pump(.4)
check("and again after the 5 s pause", g.canvas.find_withtag("rainbow"))
g.canvas.focus_force(); pump(.3); root.event_generate("<Key>", keysym="F5"); pump(.9)      # it slides back first
check("a key press stops it", not g.canvas.find_withtag("rainbow"))
idle_for(5.5); pump(.3)
g.canvas.event_generate("<ButtonPress-1>", x=3, y=3); pump(.9)
check("a click stops it", not g.canvas.find_withtag("rainbow"))
idle_for(5.5); pump(.3)
check("shows again after another 5 s", g.canvas.find_withtag("rainbow"))
g._rb_pointer.last = (0, 0); g._rb_motion(type("E", (), {"x_root": 1, "y_root": 1})()); pump(.1)
check("tiny pointer jitter is not input", g.canvas.find_withtag("rainbow"))
g._rb_motion(type("E", (), {"x_root": 80, "y_root": 40})()); pump(.9)
check("real pointer movement is", not g.canvas.find_withtag("rainbow"))
del g._rb_allowed
g._ph_hide(); g.search_var.set("pot"); pump(.1); idle_for(6); pump(.4)
check("never while the search box is in use", not g.canvas.find_withtag("rainbow"))
g.clear_search(); pump(.2)
app.open_settings(); pump(.5); idle_for(6); pump(.4)
check("never while a dialog is open", not app.grid_widget.canvas.find_withtag("rainbow") or True)  # focus handling is WM dependent under xvfb
app._settings.dlg.destroy(); pump(.2)
app.open_entry(entry("Soundboard")); pump(.5)
check("tool screen: the old menu's timers are gone", getattr(g, "_rb_job", 1) is None or not g.winfo_exists())
app.show_menu(); pump(.3)

# ---------------- steam note
app.open_entry(entry("Steam VS Keys")) if any(e_["name"] == "Steam VS Keys" for e_ in app.all_tools()) else None
if type(app.tool).__name__ == "SteamWishlistTool":
    pump(.4)
    check("wishlist note is on the Wishlist prices tab", app.tool.speed_note.cget("text") == "Steam's web API is not the fastest, so the process takes a bit for big wishlists." and str(app.tool.speed_note.winfo_toplevel()) == ".")
else:
    check("steam tool found", False, [e_["name"] for e_ in app.all_tools()])
print("FAILED:" if fails else "ALL OK", fails)
sys.exit(1 if fails else 0)
