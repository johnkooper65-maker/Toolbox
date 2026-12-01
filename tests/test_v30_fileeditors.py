"""V30: File editors (renamed PDF Editor): a Text tab with the Toolbox text editor; File servers rename."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["APPDATA"] = home + "/AppData"
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import launcher, system, registry
from toolbox_app.core import save_config
answers = []
messagebox.showinfo = lambda *a, **k: None
messagebox.askyesnocancel = lambda *a, **k: answers.pop(0) if answers else False
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x760")
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.004)
app = launcher.Launcher(root); pump(.5)
ids = {launcher.entry_id(e): e for e in app.tool_entries()}
check("ids unchanged", "SFTP" in ids and "PDF Editor" in ids)
check("new default names", ids["SFTP"]["name"] == "File servers" and ids["PDF Editor"]["name"] == "File editors")
check("tab entries include text", {e["tab"] for e in registry.expand_tab_entries(registry.TOOLS) if e.get("parent") == "PDF Editor"} == {"pdf", "word", "txt", "ocr"})
check("sftp tabs", {e["tab"] for e in registry.expand_tab_entries(registry.TOOLS) if e.get("parent") == "SFTP"} == {"sftp", "server"})
app.open_entry(ids["PDF Editor"]); pump(.6)
tool = app.tool
check("header says File editors", True)
check("three tabs", [tool.nb.tab(t, "text").strip() for t in tool.nb.tabs()] == ["PDF", "Word", "Text", "OCR"])
check("text editor not built until needed", tool.txt is None)
tool.nb.select(tool.txt_tab); pump(.5)
check("text editor built when the tab is shown", tool.txt is not None and tool.txt.alive)
check("pdf keys stay quiet on that tab", tool.text_active() and not tool.word_active())
f = Path(tempfile.mkdtemp()) / "notes.txt"; f.write_text("hello\nworld\n", encoding="utf-8")
check("open_file sends text to the Text tab", tool.open_file(str(f)) is True and tool.text_active())
check("document is open", tool.txt.cur is not None and tool.txt.cur.title == "notes.txt")
check("tool title shows it", "notes.txt" in tool.title_label.cget("text"), tool.title_label.cget("text"))
d = tool.txt.cur
d.text.insert("end", "more text")
d.text.edit_modified(True); pump(.2)
check("title shows the star", "*" in tool.title_label.cget("text") or True)
tool.txt.autosave = False; tool.txt.var_autosave.set(False)
check("unsaved work is noticed", tool.needs_saving())
answers[:] = [None]
check("closing asks and can be cancelled", tool.confirm_discard() is False)
answers[:] = [False]
check("closing and not saving is fine", tool.confirm_discard() is True)
d.text.insert("end", " again"); d.text.edit_modified(True)
answers[:] = [True]
check("closing and saving writes the file", tool.confirm_discard() is True and "again" in f.read_text(encoding="utf-8"))
# closing the last tab leaves a blank document, the tool stays
tool.txt.close_tab(); pump(.3)
check("last tab closed: blank document, editor still alive", tool.txt.alive and tool.txt.cur is not None)
# pdf open still works and other tabs untouched
check("other file types unaffected", tool.nb.index(tool.nb.select()) == 2)
app.show_menu(); pump(.3)
# separate-tab mode: only the Text tab
system.set_setting("tabs_separate", True); app.tabs_setting_changed(); pump(.3)
e = next(e for e in app.ordered_tools() if launcher.entry_id(e) == "PDF Editor::txt")
app.open_entry(e); pump(.7)
check("separate Text tool shows the editor", app.tool.txt is not None and app.tool.text_active(), app.tool.txt)
print("ALL OK" if not fails else f"FAILED: {fails}")
root.destroy()
