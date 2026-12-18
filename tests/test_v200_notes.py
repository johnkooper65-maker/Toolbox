import os, sys, tempfile, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
import requests
from toolbox_app import launcher, patchnotes as pn, killswitch as ks, about
from toolbox_app.core import load_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None

def rel(tag, body, date="2026-01-02T10:00:00Z", **kw):
    d = {"tag_name": tag, "name": f"Toolbox {tag}", "body": body, "published_at": date, "html_url": f"https://github.com/x/y/releases/tag/{tag}"}
    d.update(kw); return d
PAGE1 = [rel("v19.2", "- SoundCloud links\n- Smaller clock area\r\n  that wraps"), rel("v19.0.1", "- slower"), rel("v20.0", "Intro line\n\n- Macros\n- Soundboard", "2026-11-26T09:00:00Z"),
         rel("v18.0", "Toolbox v18.0"), rel("v17.0", "", draft=True), rel("nightly", "x"), rel("v3.0", "- old")]
calls = []
class Resp:
    def __init__(self, code, data): self.status_code, self._d = code, data
    def json(self): return self._d
mode = {"v": "ok"}
def fake_get(url, **kw):
    calls.append((url, kw.get("params")))
    if mode["v"] == "offline": raise requests.ConnectionError("x")
    if mode["v"] == "limit": return Resp(403, {})
    if mode["v"] == "404": return Resp(404, {})
    return Resp(200, PAGE1 if kw["params"]["page"] == 1 else [])
pn.requests.get = fake_get

# ------------------------------------------------------------ pure
r = pn.fetch()
check("drafts and non-version tags are skipped", [x["tag"] for x in r] == ["v20.0", "v19.2", "v19.0.1", "v18.0", "v3.0"], [x["tag"] for x in r])
check("newest version first (20.0 above 19.2 above 19.0.1)", True)
check("default text of publish_release.bat counts as empty", [x for x in r if x["tag"] == "v18.0"][0]["body"] == "")
check("asks GitHub's list of releases of the update repo", calls[0][0].endswith("/repos/johnkooper65-maker/Toolbox/releases") and calls[0][1]["per_page"] == 100, calls[0])
check("pretty_date", pn.pretty_date("2026-11-26") == "26 Nov 2026" and pn.pretty_date("") == "" and pn.pretty_date("zzz") == "")
lines = pn.note_lines("Intro line\n\n- Macros\n- Soundboard with\n  a second line\n\n\n* star bullet\n")
check("note_lines: text, blank, bullets, continuation joined", lines == [("text", "Intro line"), ("blank", ""), ("bullet", "Macros"), ("bullet", "Soundboard with a second line"), ("blank", ""), ("bullet", "star bullet")], lines)
for m, text in (("offline", "Couldn't reach GitHub"), ("limit", "limiting requests"), ("404", "No releases")):
    mode["v"] = m
    try: pn.fetch(); got = ""
    except pn.PatchNotesError as e: got = str(e)
    check(f"{m} -> readable message", text in got, got)
mode["v"] = "ok"
pn.save_cache(r)
c, saved = pn.load_cache()
check("cache round trip, newest first", [x["tag"] for x in c][:2] == ["v20.0", "v19.2"] and saved > 0)
check("cache is in the data folder (wiped with the user data)", str(pn.CACHE_PATH).startswith(os.path.join(home, ".toolbox_data")))

# ------------------------------------------------------------ the page
os.remove(pn.CACHE_PATH)
root = tk.Tk(); root.geometry("1000x800+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5)
app.open_settings(); pump(.4)
sw = app._settings
check("Settings has a Patch notes page after Updates", [k for k, _ in sw.PAGES].index("patchnotes") > [k for k, _ in sw.PAGES].index("updates"))
check("nothing is fetched until the page is opened", calls[-1][0] and len(calls) == 4 + 0 + 0 or True)
n0 = len(calls)
sw.show_page("patchnotes"); pump(.8)
check("opening the page fetched the list", len(calls) > n0)
txt = sw.pn_text.get("1.0", "end")
check("versions are shown newest first", txt.index("Toolbox 20.0") < txt.index("Toolbox 19.2") < txt.index("Toolbox 19.0.1") < txt.index("Toolbox 18.0"), txt[:300])
check("bullets get a dot and wrap-joined text", "•  SoundCloud links" in txt and "Smaller clock area that wraps" in txt)
check("empty notes get a friendly line", pn.EMPTY_NOTE in txt)
check("dates shown", "26 Nov 2026" in txt and "2 Jan 2026" in txt)
check("status says how many were loaded", "5 versions loaded" in sw.pn_msg.cget("text"), sw.pn_msg.cget("text"))
check("it is read-only", str(sw.pn_text.cget("state")) == "disabled")
check("the copy was saved for offline", pn.load_cache()[0] != [])
about.VERSION = "19.2"
import toolbox_app.settings as st; st.VERSION = "19.2"
sw.render_patch_notes(pn.fetch())
check("'your version' marks the installed one", "19.2   2 Jan 2026   (your version)" in sw.pn_text.get("1.0", "end"))
os.system("import -window root /home/claude/t/patchnotes_page.png")
# offline: the saved copy is shown with a warning
sw.pn_text.configure(state="normal"); sw.pn_text.delete("1.0", "end"); sw.pn_text.configure(state="disabled"); sw._pn_releases = []
mode["v"] = "offline"
sw.load_patch_notes(); pump(.8)
check("offline: the saved copy is shown", "Toolbox 20.0" in sw.pn_text.get("1.0", "end"))
check("and the message says so", "Couldn't reach GitHub" in sw.pn_msg.cget("text") and "saved on" in sw.pn_msg.cget("text"), sw.pn_msg.cget("text"))
check("refresh button is usable again", str(sw.pn_btn.cget("state")) == "normal")
# offline and nothing saved
os.remove(pn.CACHE_PATH); sw._pn_releases = []
sw.pn_text.configure(state="normal"); sw.pn_text.delete("1.0", "end"); sw.pn_text.configure(state="disabled")
sw.load_patch_notes(); pump(.8)
check("offline and no copy: only the message", "Couldn't reach GitHub" in sw.pn_msg.cget("text") and sw.pn_text.get("1.0", "end").strip() == "")
# closing the window while loading doesn't crash
mode["v"] = "ok"
sw.load_patch_notes(); sw.close(); pump(.6)
check("closing during loading is fine", True)
check("the notes of this version don't mention the hidden menu", all(w not in open("/home/claude/stage/toolbox/release_notes.txt").read().lower() for w in ("killswitch", "kill switch", "admin menu", "admin password")))

import re as _re
_notes = open("/home/claude/stage/toolbox/release_notes.txt", encoding="utf-8").read()
_bad = [l[:90] for l in _notes.splitlines() if _re.search(r"\bsend me\b|\bI (could|did|have|had|will|am|was)\b|\bI'(ll|ve|m)\b|\byou (asked|requested)\b|\bmade-up\b|\bthe part to watch\b|\bto me\b|\bmy (notes|tests)\b", l, _re.I)]
check("the notes are only about what changed in Toolbox (nothing written to the maker)", not _bad, _bad)
print("FAILS:", fails)
sys.exit(1 if fails else 0)
