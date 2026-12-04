"""V34: Reminders and Automation Hub have a 'Start when Toolbox starts' switch inside the tool, the same setting as Settings > Tools."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import launcher
from toolbox_app.launchswitch import LaunchSwitchRow
root = tk.Tk(); root.geometry("1100x900+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
app = launcher.Launcher(root); pump(.5)
rem = app.entry_by_id("Reminders"); aut = app.entry_by_id("Automation Hub")
check("both tools exist in the menu", rem is not None and aut is not None)
check("off by default", not app.is_autolaunch(rem) and not app.is_autolaunch(aut))

app.open_entry(rem); pump(.6); t = app.tool
row = t.launch_row
check("Reminders has the switch inside the tool, at the top", row.switch is not None and row.winfo_ismapped() and row.winfo_y() < 60, (row.winfo_y(),))
check("it starts off", row.switch.on is False)
row.switch.toggle(); pump(.2)
check("flipping it turns the launch setting on and keeps the tool open", app.is_autolaunch(rem) and app.is_keep_open(rem) and row.switch.on)
check("it is saved with the other launch settings", "Reminders" in app.custom["autolaunch"])
# the Settings switch follows
app.open_settings(); pump(.6); st = app._settings; st.show_page("tools"); pump(.3)
check("Settings > Tools shows it on", st.launch_switches["Reminders"].on and st.keep_switches["Reminders"].on)
st.launch_switches["Reminders"].toggle(); pump(.2)
check("switching it off in Settings switches the one inside the tool off", not app.is_autolaunch(rem) and not row.switch.on)
row.switch.toggle(); pump(.2)
check("switching it on inside the tool switches Settings on at once (Settings is still open)", st.launch_switches["Reminders"].on and st.keep_switches["Reminders"].on)
st.keep_switches["Reminders"].toggle(); pump(.3)
check("keep-open off in Settings clears the launch switch inside the tool too", not row.switch.on and not app.is_autolaunch(rem))
st.close(); pump(.2)
check("closing Settings removes its listener", st.sync_launch not in app.autolaunch_listeners)
row.switch.toggle(); pump(.2)
check("the switch still works with Settings closed", app.is_autolaunch(rem) and row.switch.on)
app.tool.go_back(); pump(.4)

# Automation Hub
app.open_entry(aut); pump(.8); t2 = app.tool
r2 = t2.launch_row
check("Automation Hub has it too, on the Rules tab", r2.switch is not None and r2.winfo_ismapped() and not r2.switch.on)
r2.switch.toggle(); pump(.2)
check("flipping it works", app.is_autolaunch(aut) and app.is_keep_open(aut) and r2.switch.on and app.is_autolaunch(rem))
app.set_autolaunch(aut, False); pump(.1)
check("a change made elsewhere (menu right-click, Settings) shows in the tool", not r2.switch.on)
app.tool.go_back(); pump(.3)
# both launch quietly at the next start
app.set_autolaunch(rem, True); app.set_autolaunch(aut, True)
app.drop_all_kept(); pump(.3)
started = app.launch_at_start(); pump(1.5)
check("at the next start both are launched behind the menu", set(started) >= {"Reminders", "Automation Hub"} and "Reminders" in app.kept and "Automation Hub" in app.kept, (started, list(app.kept)))
# a row without a launcher (a tool opened on its own) is empty and harmless
root2 = tk.Toplevel(root); fr = tk.Frame(root2); fr.pack()
lone = LaunchSwitchRow(fr, "Reminders"); lone.pack(); pump(.1)
check("without the launcher the row is empty", lone.switch is None and not lone.winfo_children())
lone.refresh(); lone.changed(True); lone.destroy()
check("a row whose tool id is unknown is empty too", LaunchSwitchRow(app.root, "No such tool").switch is None)
for k in list(app.autolaunch_listeners): pass
n = len(app.autolaunch_listeners)
check("no listeners are left behind by closed tools", n <= 3, n)
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
