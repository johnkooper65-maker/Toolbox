import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image, ImageDraw, ImageFont
from toolbox_app import translate_engine as te, ocr_engine
from toolbox_app.core import load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
class R:
    def __init__(s, code, data): s.status_code = code; s.data = data
    def json(s): return s.data
# ---- engine
check("chunks keep short text whole", te.chunks("Hello. How are you?") == ["Hello. How are you?"])
long = ("This is a sentence. " * 80).strip()
ch = te.chunks(long)
check("long text is cut under the limit and loses nothing", len(ch) > 2 and all(len(c) <= te.CHUNK for c in ch) and " ".join(ch).split() == long.split(), [len(c) for c in ch])
one = "word " * 300
check("one endless sentence is cut at spaces", all(len(c) <= te.CHUNK for c in te.chunks(one)))
seen = []
def ok_get(url, params, headers, timeout):
    seen.append((url, params, headers))
    return R(200, {"responseStatus": 200, "responseData": {"translatedText": "HALLO WERELD"}})
out, svc = te.translate("Hello world", "nl", "en", get=ok_get)
check("MyMemory answer", out == "HALLO WERELD" and svc == "MyMemory", (out, svc))
check("language pair and user agent sent", seen[0][1]["langpair"] == "en|nl" and "Toolbox" in seen[0][2]["User-Agent"])
out, svc = te.translate("Hello world", "nl", "auto", get=ok_get)
check("auto source uses Autodetect", seen[-1][1]["langpair"] == "Autodetect|nl")
def quota_get(url, params, headers, timeout):
    if "mymemory" in url:
        return R(200, {"responseStatus": 429, "responseData": {"translatedText": "MYMEMORY WARNING: YOU USED ALL AVAILABLE FREE TRANSLATIONS FOR TODAY."}})
    return R(200, {"translation": "Hallo wereld"})
out, svc = te.translate("Hello world", "nl", get=quota_get)
check("falls back to Lingva when MyMemory has no quota", out == "Hallo wereld" and svc == "Lingva", (out, svc))
def off_get(url, params, headers, timeout): raise ConnectionError("no network")
try: te.translate("Hello", "nl", get=off_get); check("offline raises", False)
except te.TranslateError as e: check("offline gives a sentence", "Couldn't reach" in str(e) and "Try again" in str(e), str(e))
try: te.translate("   ", "nl", get=ok_get); check("empty raises", False)
except te.TranslateError: check("empty text refused", True)
check("same language returns the text", te.translate("Hello", "en", "en", get=off_get) == ("Hello", ""))
def multi(url, params, headers, timeout): return R(200, {"responseStatus": 200, "responseData": {"translatedText": "x" + params["q"][:3]}})
out, _ = te.translate(long, "nl", "en", get=multi)
check("pieces are joined", out.count("\n") == len(ch) - 1, out.count("\n"))
check("OCR languages map", te.OCR_TO_CODE["deu"] == "de" and te.code_for("Dutch") == "nl" and te.code_for("Nope") == "en")

# ---- overlay
from toolbox_app.translate_overlay import TranslateOverlay
root = tk.Tk(); root.geometry("1000x700+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
calls = []
def fake(text, target, source):
    calls.append((text, target, source)); return ("[" + target + "] " + text, "Fake")
TranslateOverlay.translate_fn = staticmethod(fake)
chosen = []
ov = TranslateOverlay(root, "Bonjour le monde", "Dutch", "fr", (100, 100, 200, 50), on_target=chosen.append); pump(.5)
check("overlay translated with the right language", calls and calls[-1] == ("Bonjour le monde", "nl", "fr"), calls)
check("overlay shows the result", "[nl] Bonjour le monde" in ov.out.get("1.0", "end") and ov.status.cget("text") == "via Fake")
check("overlay is on top and below the region", bool(ov.attributes("-topmost")) and ov.winfo_y() >= 150, ov.winfo_y())
ov.target.set("German"); ov.target_changed(); pump(.5)
check("changing language translates again and reports it", calls[-1][1] == "de" and chosen == ["German"] and "[de]" in ov.out.get("1.0", "end"))
ov.copy(); check("copy puts it on the clipboard", root.clipboard_get().startswith("[de]"))
def boom(text, target, source): raise te.TranslateError("Offline.")
TranslateOverlay.translate_fn = staticmethod(boom); ov.run(); pump(.4)
check("an error is shown in the window", "Offline." in ov.out.get("1.0", "end") and str(ov.copy_btn.cget("state")) == "disabled")
ov.destroy()

# ---- the OCR tab
from toolbox_app import ocr_tab
TranslateOverlay.translate_fn = staticmethod(fake)
class Tool: doc = None; sel = set()
frame = tk.Frame(root); frame.pack(fill="both", expand=True)
tab = ocr_tab.OcrTab(frame, Tool()); pump(.2)
check("tab has the translate button and language box", tab.translate_btn.cget("text").startswith("Translate text") and tab.target.get() == "English")
tab.target.set("Dutch"); tab.target_changed()
check("target language is saved", load_config().get("ocr_translate_to") == "Dutch")
tab2 = ocr_tab.OcrTab(tk.Frame(root), Tool()); check("and restored", tab2.target.get() == "Dutch")
im = Image.new("RGB", (700, 160), "white"); d = ImageDraw.Draw(im)
f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 48); d.text((20, 40), "Hello Toolbox OCR", font=f, fill="black")
# read an area for translation
tab._pending_translate = {"where": (50, 60, 300, 80)}
tab.read_image(im, "the screen area")
for _ in range(100):
    pump(.1)
    if tab.overlay is not None: break
check("reading an area opens the overlay", tab.overlay is not None and tab.overlay.winfo_exists())
pump(.5)
check("the overlay got the read text and target", calls[-1][0].startswith("Hello") and calls[-1][1] == "nl", calls[-1])
check("the text box has the text too", "Toolbox" in tab.contents())
check("source language follows the reader language", calls[-1][2] == "en", calls[-1])
tab.overlay.destroy(); tab.overlay = None
# a normal read does not translate
n = len(calls); tab.read_image(im, "the picture")
for _ in range(60):
    pump(.1)
    if not tab.busy: break
pump(.4)
check("a normal read does not open the overlay", tab.overlay is None and len(calls) == n)
tab.translate_current(); pump(.5)
check("Translate this text works", tab.overlay is not None and len(calls) == n + 1)
tab.overlay.destroy()
tab.set_text(""); tab.translate_current()
check("empty text says so", "no text" in tab.status.cget("text").lower())
print("FAILS", fails) if fails else print("ALL OK")
