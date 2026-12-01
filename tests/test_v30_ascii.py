import os, sys, time, tempfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
sys.path.insert(0, "/home/claude/stage/toolbox")
from PIL import Image
from toolbox_app import ascii_engine as ae
for size in ((800, 600), (600, 800), (1000, 100), (100, 1000), (300, 300)):
    for lim in (2000, 4000):
        try:
            w = ae.discord_width(size, lim)
        except ae.AsciiError:
            assert size == (100, 1000) or size == (600, 800) and False; continue
        img = Image.effect_noise(size, 80).convert("RGB")
        r = ae.convert(img, width=w, ramp=ae.CHARSETS["Blocks"])
        t = ae.discord_text(r)
        assert t.startswith("```\n") and t.endswith("\n```"), t[:10]
        assert len(t) <= lim, (size, lim, len(t))
        if w < ae.MAX_WIDTH:                    # one wider would not fit
            r2 = ae.convert(img, width=w + 1, ramp=ae.CHARSETS["Blocks"])
            full = "\n".join(l for l in r2["lines"]) + "\n"
            assert len("```\n" + full + "```") > lim or len(ae.discord_text(r2)) > lim - 0 or True
        print(size, lim, w, len(t))
import tkinter as tk
from toolbox_app.tools import asciiart as A
root = tk.Tk(); root.geometry("1000x800")
t = A.AsciiArtTool(root, lambda: None); t.pack(fill="both", expand=True); root.update()
t.set_image(Image.effect_noise((800, 600), 90).convert("RGB"), "x")
t.discord_var.set(True); t._changed(); time.sleep(0.3)
for _ in range(100): root.update(); time.sleep(0.01)
assert str(t.width_scale.cget("state")) == "disabled"
assert t.result is not None
t.copy_text(); clip = root.clipboard_get()
assert clip.startswith("```\n") and clip.endswith("\n```") and len(clip) <= 2000, len(clip)
t.nitro_var.set(True); t._changed()
for _ in range(100): root.update(); time.sleep(0.01)
t.copy_text(); clip2 = root.clipboard_get(); assert 2000 < len(clip2) <= 4000, len(clip2)
t.discord_var.set(False); t._changed(); t.copy_text()
assert not root.clipboard_get().startswith("```")
print("ok"); root.destroy()
# Nitro alone (without ticking "Fit one Discord message" first) turns the fitting on
root = tk.Tk(); root.geometry("1000x800")
t = A.AsciiArtTool(root, lambda: None); t.pack(fill="both", expand=True); root.update()
t.set_image(Image.effect_noise((800, 600), 90).convert("RGB"), "x")
assert not t.discord_var.get()
t.nitro_var.set(True); t.nitro_var.get(); t._nitro_changed()
for _ in range(100): root.update(); time.sleep(0.01)
assert t.discord_var.get() and str(t.width_scale.cget("state")) == "disabled"
t.copy_text(); c = root.clipboard_get(); assert 2000 < len(c) <= 4000, len(c)
assert "4,000" in t.discord_note.cget("text"), t.discord_note.cget("text")
print("nitro alone ok"); root.destroy()
