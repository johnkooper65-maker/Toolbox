"""V33: Automation Hub window."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import core, launcher, automation as au, menu
from toolbox_app.registry import TOOLS
from toolbox_app.tools import automation as at
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
T = Path(tempfile.mkdtemp())
(T / "in").mkdir(); (T / "out").mkdir()
(T / "in" / "a.txt").write_text("A")
messagebox.askyesno = lambda *a, **k: True; messagebox.showinfo = lambda *a, **k: None
root = tk.Tk(); root.geometry("1400x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
entry = [t for t in TOOLS if t["name"] == "Automation Hub"][0]
check("registered, icon exists", entry["icon"] in menu.ICON_GLYPHS)
check("launcher has the hub, same as the module's", app.automation is au.HUB and isinstance(app.automation, au.Hub))
app.open_entry(entry); pump(.8); tool = app.tool
check("opens, uses the launcher's hub", isinstance(tool, at.AutomationTool) and tool.hub is app.automation and tool.rules == [])
check("empty note shown", tool.empty_note.winfo_ismapped() and not tool.form.winfo_ismapped())

told = []
tool.info = staticmethod(lambda t, x, p: told.append(x)).__func__ if False else (lambda t, x, p: told.append(x))
tool.confirm = lambda t, x, p: True
tool.ask_folder = lambda parent, initial="": str(T / "out")

# ---- make a rule
tool.new_rule(); pump(.2)
check("new rule made, form shown, off", len(tool.rules) == 1 and tool.cur["enabled"] is False and tool.form.winfo_ismapped())
check("saved to disk", [r["id"] for r in au.load_rules()] == [tool.cur["id"]])
tool.name_var.set("Tidy inbox"); pump(.2)
check("name edit", tool.cur["name"] == "Tidy inbox" and tool.rule_list.get(0).endswith("Tidy inbox"))
tool.trigger_var.set("A new file in a folder"); tool._trigger_picked(); pump(.2)
check("trigger changed with defaults", tool.cur["trigger"]["type"] == "new_file" and tool.cur["trigger"]["params"]["pattern"] == "*")
check("trigger form has folder entry", len(tool.trigger_params.winfo_children()) == 2)
check("variables listed", "{count}" in tool.trigger_desc.cget("text"))
check("not ready: shows problems", "fill in" in tool.problem_label.cget("text") and "at least one" in tool.problem_label.cget("text"), tool.problem_label.cget("text"))
tool.on_var.set(True); tool._on_toggled(); pump(.1)
check("cannot switch on with problems", tool.cur["enabled"] is False and not tool.on_var.get() and told and "cannot be switched on" in told[-1], told)

# fill the trigger folder through the entry
ent = [w for w in tool.trigger_params.winfo_children()[0].winfo_children() if isinstance(w, tk.Frame)][0].winfo_children()[0]
ent.delete(0, "end"); ent.insert(0, str(T / "in")); pump(.2)
check("folder typed into trigger", tool.cur["trigger"]["params"]["folder"] == str(T / "in"))

# add steps
check("add step", tool.add_action("wf:move") and tool.add_action("notify") and len(tool.cur["actions"]) == 2)
check("actions listed", tool.action_list.size() == 2 and tool.action_list.get(0).startswith("1. "))
tool.action_list.selection_clear(0, "end"); tool.action_list.selection_set(0); tool._action_picked(); pump(.1)
check("step form for move shows folder row + browse", tool._act_index == 0 and len(tool.action_params.winfo_children()) == 1)
browse = [w for w in tool.action_params.winfo_children()[0].winfo_children() if isinstance(w, tk.Frame)][0].winfo_children()[1]
browse.invoke(); pump(.2)
check("browse fills the folder", tool.cur["actions"][0]["params"]["dest"] == str(T / "out"))
check("ready now", tool.problem_label.cget("text") == "" and au.problems(tool.cur) == [])
tool.move_action(1); pump(.1)
check("move step down", [a["type"] for a in tool.cur["actions"]] == ["notify", "wf:move"] and tool._act_index == 1)
tool.move_action(1)
check("move past the end ignored", [a["type"] for a in tool.cur["actions"]] == ["notify", "wf:move"])
tool.move_action(-1)
check("moved back", [a["type"] for a in tool.cur["actions"]] == ["wf:move", "notify"])

# the notify step: a text field, choose, etc.
tool.action_list.selection_clear(0, "end"); tool.action_list.selection_set(1); tool._action_picked(); pump(.1)
check("notify form has title+text", len(tool.action_params.winfo_children()) == 2)

# switch on
tool.on_var.set(True); tool._on_toggled(); pump(.7)
check("rule switched on and saved", tool.cur["enabled"] is True and au.load_rules()[0]["enabled"] is True and tool.rule_list.get(0).startswith("●"))

# dry run
tool.dry_run(); pump(.8)
out = tool.output.get("1.0", "end")
check("dry run output names the file and changes nothing", "a.txt" in out and "would" in out and (T / "in" / "a.txt").exists() and not list((T / "out").iterdir()), out)
check("button back", str(tool.dry_btn.cget("state")) == "normal")

# editing a step makes a sound-less change then removing a step that leaves a hole switches the rule off
tool.remove_action(); pump(.1)
check("remove step", len(tool.cur["actions"]) == 1)
tool.action_list.selection_clear(0, "end"); tool.action_list.selection_set(0); tool._action_picked()
tool.remove_action(); pump(.2)
check("no steps: rule switches itself off", tool.cur["enabled"] is False and not tool.on_var.get() and "at least one" in tool.problem_label.cget("text"))
tool.add_action("wf:move", {"dest": str(T / "out")}); tool.on_var.set(True); tool._on_toggled(); pump(.2)

# run now (real)
tool.run_now(); pump(1.5)
check("run now moves the file and shows the result", (T / "out" / "a.txt").exists() and not (T / "in" / "a.txt").exists()
      and "Done" in tool.output.get("1.0", "end"), tool.output.get("1.0", "end"))
check("activity listed", len(tool.entries) == 1 and tool.entries[0]["ok"] and len(tool.act_tree.get_children()) == 1)
check("last run text", "Last run" in tool._last_text() and "ok" in tool._last_text())
tool.act_tree.selection_set("0"); tool._activity_picked(); pump(.1)
check("activity detail", "Move" in tool.act_text.get("1.0", "end"))
check("rule 'last' kept after save", au.load_rules()[0]["last"] and au.load_rules()[0]["last"]["ok"])
tool.name_var.set("Tidy inbox 2"); tool.flush_save(); tool.save_now()
check("saving does not lose 'last'", au.load_rules()[0]["last"] is not None)

# copy / delete
tool.copy_rule(); pump(.2)
check("copy: new id, off, unique name", len(tool.rules) == 2 and tool.cur["enabled"] is False and tool.cur["name"] == "Tidy inbox 2 copy" and tool.cur["last"] is None)
tool.delete_rule(); pump(.2)
check("delete", len(tool.rules) == 1 and len(au.load_rules()) == 1 and tool.cur["name"] == "Tidy inbox 2")

# pause
tool.pause_var.set(True); tool.toggle_pause()
check("pause", app.automation.paused and "paused" in tool.hub_note.cget("text"))
tool.pause_var.set(False); tool.toggle_pause()
check("resume", not app.automation.paused and tool.hub_note.cget("text") == "")

# preset from another tool
r = tool.add_rule_with("run_macro", {"name": "Hello"}); pump(.2)
check("rule with preset step", r and tool.cur["actions"][0]["type"] == "run_macro" and tool.cur["actions"][0]["params"]["name"] == "Hello" and tool.cur["trigger"]["type"] == "manual")

# unknown trigger/action from a newer version still shows
bad = au.clean_rule({"name": "Future", "trigger": {"type": "satellite", "params": {}}, "actions": [{"type": "teleport", "params": {}}]})
tool.rules.append(bad); tool.save_now(); tool.select_rule(bad["id"]); pump(.2)
check("unknown trigger/step does not crash and says so", "does not know" in tool.action_desc.cget("text") and "does not know" in tool.trigger_desc.cget("text") and tool.action_list.get(0).endswith("(not known)"))

# hub drives a rule by itself (hotkey backend faked)
class Keys:
    cb = None
    def set(self, c, cb): Keys.cb = cb
    def stop(self): pass
app.automation.hotkeys = Keys()
hk = au.clean_rule({"name": "Key", "enabled": True, "trigger": {"type": "hotkey", "params": {"keys": "f9"}}, "actions": [{"type": "notify", "params": {"title": "T", "text": "x"}}]})
sent = []
app.automation.ui_hooks["notify"] = lambda t, b: sent.append(t)
app.automation.hooks["notify"] = app.automation.ui_hooks["notify"]
tool.rules.append(hk); tool.save_now(); pump(.2)
app.automation.check_now(); Keys.cb("f9"); app.automation.check_now(); app.automation.wait_idle(); pump(.8)
check("hub runs a rule, window learns of it", sent == ["T"] and any(e["rule"] == "Key" for e in tool.entries))

tool.clear_activity(); pump(.1)
check("clear activity", tool.entries == [] and au.load_log() == [])

# going back / reopening keeps the rules
app.show_menu(); pump(.5)
check("listener removed on close", tool._on_entry not in app.automation.listeners)
app.open_entry(entry); pump(.8)
check("reopened with rules", len(app.tool.rules) == 4 and app.tool is not tool, len(app.tool.rules))

# the launcher stops the hub on exit and the tool-finished hook reaches it
app.automation.running = True
app.automation.hooks["notify"] = lambda t, b: None
au.emit_tool_done("X", "y", "done", "")
check("emit reaches the hub queue", not app.automation.pushed.empty())
root.destroy()
print("\nALL OK" if not fails else "\nFAILED: %s" % fails)
sys.exit(1 if fails else 0)
