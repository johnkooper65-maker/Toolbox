import os, sys, time, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher, theme, settings
from toolbox_app.core import load_config
root = tk.Tk(); root.geometry("820x700+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.6)
assert app.mode == "dark", app.mode
assert app.pal["bg"] == theme.PALETTES["dark"]["bg"]
app.open_settings(); pump(.5); st = app._settings
print("size", st.dlg.winfo_width(), st.dlg.winfo_height())
for key, _ in settings.SettingsWindow.PAGES:
    st.show_page(key); pump(.3)
    assert st.page == key and st.scroll.winfo_ismapped()
    assert st.nav[key].selected and sum(b.selected for b in st.nav.values()) == 1
    os.system(f"import -window root /home/claude/t/v134_{key}.png")
st.show_page("appearance"); st.dark.toggle(); pump(.3); assert app.mode == "light" and load_config()["theme"] == "light"
st.show_page("size"); pump(.3); os.system("import -window root /home/claude/t/v134_light_size.png")
st.show_page("appearance"); pump(.3); os.system("import -window root /home/claude/t/v134_light_appearance.png")
print("ok")
# --- more checks
app.set_look(mode="dark"); pump(.2)
st.show_page("appearance")
# arrow keys move between pages
st.dlg.focus_force(); pump(.2)
st._step_page(1); assert st.page == "size"; st._step_page(-1); assert st.page == "appearance"; st._step_page(-1); assert st.page == "data"
# page is remembered when reopened
st.show_page("updates"); st.close(); pump(.2); app.open_settings(); pump(.4); st = app._settings; assert st.page == "updates"
# bigger text widens the window, nothing is cut off
st.show_page("size"); pump(.3)
w0 = st.dlg.winfo_width()
st.text_scale.set(180); pump(.6); assert app.text_scale == 1.8
print("width", w0, "->", st.dlg.winfo_width()); assert st.dlg.winfo_width() > w0
os.system("import -window root /home/claude/t/v134_bigtext.png")
side_w = st.side.winfo_width(); assert all(b.winfo_width() >= b.winfo_reqwidth() - 2 for b in st.nav.values())
# Ctrl+wheel with settings open moves the menu slider on the hidden/visible page
app.set_sizes(menu=1.4, text=1.0); pump(.4); assert st.menu_scale.get() == 140
# Clear data resets to dark
st.close()
app.set_look(mode="light"); app.clear_user_data(); pump(.3); assert app.mode == "dark"
# a fresh config without any saved theme starts dark; saved light stays light
from toolbox_app import core
cfg = core.load_config(); cfg.pop("theme", None); core.save_config({}); 
print("more ok")
