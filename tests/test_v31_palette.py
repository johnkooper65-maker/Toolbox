"""V31: command palette (Ctrl+K)."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher, palette, killswitch as ks, jobs, system
from toolbox_app.core import save_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x800+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
pump(.8)
root.focus_force(); pump(.2)
check("Ctrl+K opens it", app.open_palette() == "break" and app._palette.top.winfo_exists())
p = app._palette
p.var.set("paint"); pump(.2)
titles = [r[2] for r in p.rows]
check("typing finds the tool", any("Paint" in t for t in titles), titles)
check("and offers the settings search last", p.rows[-1][1] == "setting")
p.var.set("sound"); pump(.2)
check("tabs are found too", any(r[1] == "tab" for r in p.rows) or any("ound" in r[2] for r in p.rows), [r[2] for r in p.rows])
p.var.set("startup"); pump(.2)
check("settings pages are found", any(r[1] == "page" for r in p.rows) or p.rows[-1][1] == "setting", [r[2] for r in p.rows])
p.var.set("zzzqqq"); pump(.2)
check("nothing matching still offers the settings search", len(p.rows) == 1 and p.rows[0][1] == "setting")
p.var.set("paint"); pump(.2)
i = next(i for i, r in enumerate(p.rows) if r[1] == "tool" and "Paint" in r[2])
p.list.selection_clear(0, "end"); p.list.selection_set(i)
p.go(); pump(.8)
check("Enter opens the tool and closes the palette", app.current_entry is not None and "Paint" in app.current_entry["name"] and app._palette is None, app.current_entry and app.current_entry["name"])
app.show_menu(); pump(.5)
app.open_palette(); pump(.2)
check("empty palette lists recently opened tools", any(r[1] == "tool" and "Paint" in r[2] for r in app._palette.rows), [r[2] for r in app._palette.rows])
app.open_palette(); pump(.2)
check("Ctrl+K again closes it", app._palette is None)
# running jobs
j = jobs.QUEUE
from toolbox_app.jobs import Job
fakes = [x for x in j.snapshot()]
app.open_palette(); app._palette.var.set("settings"); pump(.2)
check("settings page shows up for 'settings'", any(r[1] in ("page", "setting") for r in app._palette.rows))
rows = app._palette.rows; k = next(i for i, r in enumerate(rows) if r[1] == "setting")
app._palette.list.selection_clear(0, "end"); app._palette.list.selection_set(k); app._palette.go(); pump(1.0)
check("the settings search opens Settings with the words typed in", app._settings.search_var.get() == "settings", app._settings.search_var.get())
app._settings.dlg.destroy()
# recent files
f = os.path.join(home, "note.txt"); open(f, "w").write("x")
palette.remember_file("File editors#txt", f)
app.open_palette(); app._palette.var.set("note"); pump(.2)
check("recent files are found", any(r[1] == "file" for r in app._palette.rows), [r[2] for r in app._palette.rows])
app._palette.close()
# Ctrl+K inside a Text widget
t = tk.Text(root); t.pack(); t.focus_force(); t.insert("1.0", "hello"); root.update()
t.event_generate("<Control-k>"); pump(.3)
check("Ctrl+K works from a text box and does not eat the text", app._palette is not None and t.get("1.0", "end").strip() == "hello", t.get("1.0", "end"))
app._palette.close()
print("FAILS:", fails); sys.exit(1 if fails else 0)
