import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools.decryptor import DecryptorTool as D
from toolbox_app import decrypt_engine as de, registry
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1000x900+20+20"); errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def until(f, t=8):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.01)
    return f()
T = tempfile.mkdtemp()
check("tool is in the menu", any(e["name"] == "Decryptor" and e["cls"] is D for e in registry.TOOLS))
t = D(root, lambda: None); t.pack(fill="both", expand=True); pump(.3)
check("starts on Base64 / decode", t.cipher().id == "base64" and t.direction.get() == "decode")
t.set_input("SGVsbG8h"); t.convert(); check("decodes base64", t.get_output() == "Hello!")
t.direction.set("encode"); t.changed(); check("direction flips to encoding", t.get_output() == "U0dWc2JHOGg=")
t.swap(); check("swap uses the result as text and flips back", t.get_input() == "U0dWc2JHOGg=" and t.direction.get() == "decode" and t.get_output() == "SGVsbG8h")
t.cipher_box.set("Caesar cipher"); t.cipher_changed(); pump(.1)
check("caesar shows a shift field with its default", list(t.param_vars) == ["shift"] and t.param_vars["shift"].get() == "3")
t.set_input("Khoor Zruog"); t.direction.set("decode"); t.convert(); check("caesar decode", t.get_output() == "Hello World")
t.param_vars["shift"].set("5"); pump(.5); check("changing the shift converts again by itself", t.get_output() != "Hello World" and t.get_output() == de.run("caesar", "Khoor Zruog", True, {"shift": 5}))
t.param_vars["shift"].set("abc"); pump(.5); check("a bad number shows a message and no result", t.get_output() == "" and "number" in t.status.cget("text") or "whole" in t.status.cget("text"), t.status.cget("text"))
t.param_vars["shift"].set("3")
t.cipher_box.set("Vigenère"); t.cipher_changed(); t.param_vars["key"].set("LEMON"); t.set_input("LXFOPVEFRNHR"); pump(.5)
check("vigenere with a key", t.get_output() == "ATTACKATDAWN", t.get_output())
t.cipher_box.set("Fancy Unicode letters"); t.cipher_changed(); pump(.1)
check("a choice setting appears", any(isinstance(w, tk.ttk.Combobox) and "Fullwidth" in str(w.cget("values")) for w in t.param_widgets))
t.cipher_box.set("Base64"); t.cipher_changed(); t.set_input("not base64 !!!"); t.convert(); check("decode error is shown, not a crash", t.get_output() == "" and "Base64" in t.status.cget("text"))
t.set_input("Hello"); t.direction.set("encode"); t.live.set(True); t.input.insert("end", " there"); pump(.6)
check("typing converts live", t.get_output() == de.run("base64", "Hello there", False))
t.live.set(False); t._live_changed(); t.input.insert("end", "!"); pump(.5); check("with live off nothing happens until Convert", t.get_output() == de.run("base64", "Hello there", False)); t.convert(); check("Convert does it", t.get_output() == de.run("base64", "Hello there!", False)); t.live.set(True); t._live_changed()
# guess
t.cipher_box.set("Base64"); t.cipher_changed(); t.set_input("SGVsbG8sIHRoaXMgaXMgYSBzZWNyZXQgbWVzc2FnZQ=="); t.direction.set("decode"); t.convert()
t.set_input("Uryyb jbeyq, guvf vf n frperg zrffntr sebz n sevraq"); t.guess(); until(lambda: t.guess_btn.cget("state") == "normal" and t.guesses)
check("guess lists readings, best first", t.guesses and "hello world" in t.guesses[0][1].lower() and len(t.tree.get_children()) == len(t.guesses))
check("the best is selected", t.tree.selection() == ("0",))
t.use_guess(); check("use puts the reading in the result", t.get_output() == t.guesses[0][1] and "Showing" in t.status.cget("text"))
t.caesar_all(); until(lambda: t.caesar_btn.cget("state") == "normal" and len(t.guesses) == 25); check("every caesar shift listed", len(t.guesses) == 25 and t.guesses[0][2] >= t.guesses[-1][2])
t.set_input("   "); t.guess(); check("guess asks for text first", "first" in t.guess_note.cget("text"))
# files
p = os.path.join(T, "in.txt"); open(p, "w", encoding="utf-8").write("Hello file")
t.cipher_box.set("Hex (Base16)"); t.cipher_changed(); t.direction.set("encode"); t.open_file(p); check("open a file", t.get_input() == "Hello file" and t.get_output() == "48 65 6c 6c 6f 20 66 69 6c 65")
o = os.path.join(T, "out.txt"); check("save the result", t.save(o) and open(o, encoding="utf-8").read() == t.get_output())
check("copy puts it on the clipboard", t.copy() and root.clipboard_get() == t.get_output())
root.clipboard_clear(); root.clipboard_append("pasted"); check("paste", t.paste() and t.get_input() == "pasted")
t.clear(); check("clear", t.get_input() == "" and t.get_output() == "")
check("every cipher in the list opens without errors", all((t.cipher_box.set(c.name), t.cipher_changed(), t.set_input("Hello"), t.convert(), True)[-1] for c in de.CIPHERS) and not errs, errs[:2])
t.cipher_box.set("Rail fence"); t.cipher_changed(); t.param_vars["rails"].set("4"); t.save_settings(); t.destroy()
from toolbox_app.core import load_config
cf = load_config().get("decryptor", {})
check("settings remembered", cf.get("cipher") == "Rail fence" and cf.get("params", {}).get("railfence", {}).get("rails") == "4", cf)
t2 = D(root, lambda: None); pump(.2); check("reopens on the same cipher and setting", t2.cipher().id == "railfence" and t2.param_vars["rails"].get() == "4")
t2.destroy(); root.destroy(); print("FAILS:", fails); sys.exit(1 if fails else 0)
