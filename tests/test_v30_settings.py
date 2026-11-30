import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import core, system, access, theme, safemode, fx
from toolbox_app.launcher import Launcher
root = tk.Tk(); root.geometry("1100x800")
app = Launcher(root); root.update()
app.open_settings(); root.update(); w = app._settings
keys = [k for k, _ in w.PAGES]
print(keys)
assert "accessibility" in keys and "troubleshoot" in keys
# search bar is at the top of the settings window
assert w.search_entry.winfo_rooty() < w.side.winfo_rooty()
def search(q):
    w.search_var.set(q); root.update(); time.sleep(0.05); root.update()
    return [(e["page"], e["title"]) for e in w.search_hits]
for q, page in (("startup", "startup"), ("language", "appearance"), ("notifications", "notifications"),
                ("contrast", "accessibility"), ("safe mode", "troubleshoot"), ("repair", "troubleshoot"),
                ("rollback", "troubleshoot"), ("animations", "accessibility"), ("backup", "data"), ("tray", "startup")):
    hits = search(q)
    print(q, hits[:3])
    assert hits and any(p == page for p, _ in hits[:4]), (q, hits)
assert w.search_list.winfo_ismapped()
assert search("zzzzqq") == []
# jumping: Enter on the first hit shows its page
search("language"); w.search_entry.focus_force(); root.update(); w.search_entry.event_generate("<Return>"); root.update()
assert w.page == "appearance" and not w.search_list.winfo_ismapped()
search("high contrast"); w._search_go(); root.update()
assert w.page == "accessibility"
# Escape clears the search first
w.search_var.set("abc"); root.update(); w._escape(); assert w.search_var.get() == "" and w.dlg.winfo_exists()
# language is first on the appearance page
w.show_page("appearance"); root.update()
kids = w.pages["appearance"][1].winfo_children()
heads = [str(c.cget("text")) for c in kids if c.winfo_class() == "Label" and "bold" in str(c.cget("font")).lower()]
print(heads[:3])
assert heads[1] == "Language", heads         # page title first, then the Language card
# accessibility switches
base_scale = theme.TEXT_SCALE
w.a11y_text.toggle(); root.update(); assert system.get_setting("a11y_large_text") and theme.TEXT_SCALE > base_scale * 1.2
w.a11y_text.toggle(); root.update(); assert abs(theme.TEXT_SCALE - base_scale) < 1e-6
w.a11y_motion.toggle(); root.update(); assert fx.ENABLED is False and theme.REDUCE_MOTION
w.a11y_motion.toggle(); root.update(); assert fx.ENABLED is True and not theme.REDUCE_MOTION
w.a11y_contrast.toggle(); root.update()
assert app.pal["bg"] == "#000000" and app.pal["accent"] == "#ffd400" and app.root.cget("bg") == "#000000"
w.a11y_contrast.toggle(); root.update(); assert app.pal["bg"] != "#000000"
w.a11y_keys.toggle(); root.update(); assert theme.FOCUS_RING; w.a11y_keys.toggle(); root.update(); assert not theme.FOCUS_RING
# a toggle switch can be used from the keyboard
sw = w.a11y_keys
assert str(sw.cget("takefocus")) == "1" and sw.bind("<space>") and sw.bind("<Return>")
sw.toggle(); root.update(); assert sw.on; sw.toggle(); root.update()
# troubleshooting page
w.show_page("troubleshoot"); root.update()
from toolbox_app import update; update.cleanup_temp()
w.run_repair_scan(); 
for _ in range(200): root.update(); time.sleep(0.05)
print("repair:", w.repair_msg.cget("text"))
assert "fine" in w.repair_msg.cget("text") or "Found" in w.repair_msg.cget("text")
assert w.rollback_btn.cget("text")
# safe mode bar on the launcher (built by main when Safe Mode is on)
root2 = tk.Toplevel(root)
safemode._active, safemode._reason = True, "crash"
app.build_safe_bar(); root.update(); assert app.safe_bar.winfo_ismapped()
assert system.get_setting("tray", False) is False and system.get_setting("update_check", True) is False
assert app.is_autolaunch({"name": "x"}) is False
safemode._reset_for_tests()
assert system.get_setting("update_check", True) is True
print("ok"); root.destroy()
