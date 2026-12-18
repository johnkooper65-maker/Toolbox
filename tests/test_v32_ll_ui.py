import json, os, sys, tempfile, time, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, modmgr_engine as me, ll_engine, theme, system
from toolbox_app.core import save_config
from toolbox_app.tools import modmanager as mm
tmp = Path(tempfile.mkdtemp())
core.DATA_DIR = tmp / "data"; mm.CACHE = tmp / "data" / "modmanager"
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
# ---- engine helpers
items = [{"name": "A", "category": "Skins, Audio"}, {"name": "B", "category": "Maps", "source": "loverslab"}, {"name": "C", "category": ""}]
check("filter by source", [i["name"] for i in me.filter_items(items, "loverslab", "", "site")] == ["B"] and [i["name"] for i in me.filter_items(items, "site", "", "site")] == ["A", "C"])
check("filter by category", [i["name"] for i in me.filter_items(items, "", "audio", "site")] == ["A"] and me.categories_of(items) == ["Audio", "Maps", "Skins"])
check("relevance: the game's words must be there", me.ll_relevant({"name": "Sonic CrossWorlds skin"}, "Sonic Racing: CrossWorlds") and not me.ll_relevant({"name": "Sims 4 hair", "description": "cc"}, "Sonic Racing: CrossWorlds"))
g = tmp / "game"; g.mkdir(); p = tmp / "prof"; p.mkdir()
try: me.r2_prepare_launch(g, p); check("start needs the loader", False)
except me.ModError as e: check("start needs the loader", "BepInEx" in str(e))
(p / "BepInEx" / "core").mkdir(parents=True); (p / "BepInEx" / "core" / "BepInEx.Preloader.dll").write_text("x")
try: me.r2_prepare_launch(g, p); check("start needs winhttp.dll", False)
except me.ModError as e: check("start needs winhttp.dll", "winhttp" in str(e))
(p / "winhttp.dll").write_text("w"); (p / "doorstop_config.ini").write_text("[x]")
args = me.r2_prepare_launch(g, p)
check("loader files are copied beside the game and the options name the profile", (g / "winhttp.dll").read_text() == "w" and (g / "doorstop_config.ini").exists()
      and args[:3] == ["--doorstop-enabled", "true", "--doorstop-target-assembly"] and args[3].endswith("BepInEx.Preloader.dll"), args)
url = me.steam_launch_url(1234, ["--a", "b c"])
check("the steam link carries the options", url.startswith("steam://run/1234//") and "%22b%20c%22" in url and url.endswith("/"), url)
# ---- fake network
def fake_fetch(url, timeout=30):
    if "Mod/Index" in url or "Util/Search" in url:
        recs = [{"_idRow": i, "_sName": f"Mod {c}", "_aSubmitter": {"_sName": "bob"}, "_nLikeCount": i, "_aRootCategory": {"_sName": cat}} for i, (c, cat) in enumerate([("Zed", "Skins"), ("Alpha", "Audio"), ("Mid", "Skins")], 1)]
        return json.dumps({"_aMetadata": {"_nRecordCount": 3}, "_aRecords": recs}).encode()
    if "ProfilePage" in url:
        return json.dumps({"_idRow": 1, "_sName": "Mod 1", "_sVersion": "2.0", "_sText": "x", "_aSubmitter": {"_sName": "bob"}, "_aFiles": []}).encode()
    if "loverslab.com/search" in url:
        return ("<h2 class='ipsStreamItem_title'><a href='https://www.loverslab.com/files/file/777-cool-mod/'> Cool LL Mod</a></h2>"
                "<p><i></i> 55 downloads</p><div data-findTerm> a Deadlock skin </div>"
                "<h2 class='ipsStreamItem_title'><a href='https://www.loverslab.com/files/file/778-sims/'> Sims 4 Outfit</a></h2>"
                "<div data-findTerm> for the Sims </div>").encode()
    if "experimental/community" in url:
        return json.dumps({"results": [{"identifier": "riskofrain2", "name": "Risk of Rain 2"}], "pagination": {"next_link": None}}).encode()
    if "cyberstorm/listing" in url:
        return json.dumps({"count": 1, "results": [{"namespace": "Own", "name": "Mod1", "description": "desc", "download_count": 9, "rating_count": 2, "categories": [{"name": "Mods"}], "icon_url": ""}]}).encode()
    raise me.ModError("no " + url)
me.fetch = fake_fetch
me.steam_roots = lambda: []
class FakeLL:
    def __init__(s): s.ok = False; s.dl = []
    def logged_in(s): return s.ok
    def login(s, u, p):
        if p != "pw": raise ll_engine.LLError("Incorrect password")
        s.ok = True
    def member_name(s): return "Joey"
    def logout(s): s.ok = False
    def import_cookies(s, cookies, ua=""):
        if not any(c.get("name") == "ips4_member_id" for c in cookies): raise ll_engine.LLError("That browser is not signed in to LoversLab yet.")
        s.ok = True; s.imported = (cookies, ua)
    def files(s, url):
        if not s.ok: raise ll_engine.LLError("Sign in to LoversLab first.")
        return [{"name": "Cool v1", "url": "http://x/dl1"}, {"name": "Cool lite", "url": "http://x/dl2"}]
    def download(s, url, dest, progress=None, **k):
        s.dl.append(url); Path(dest).mkdir(parents=True, exist_ok=True); f = Path(dest) / "cool.zip"
        with zipfile.ZipFile(f, "w") as z: z.writestr("cool.vpk", "VPK")
        if progress: progress(1, 1)
        return f
fake = FakeLL(); mm._LL = fake
dl = tmp / "Deadlock"; (dl / "game" / "citadel").mkdir(parents=True)
(dl / "game" / "citadel" / "gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
me.r2_data_dir = lambda: None                                  # no r2modman on this PC
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
D, R, C = tool.tab_objs[:3]
system.set_setting("adult_content", False)
D.set_path(dl); pump(.2); D.nb.select(D.browse_page)
check("the first page loads", pump(4, lambda: len(D.items) == 3))
check("18+ off: no LoversLab button or filter", not D.ll_shown and list(D.source_box.cget("values")) == ["All sources", "GameBanana"])
check("categories are listed to filter by", list(D.cat_box.cget("values")) == ["All categories", "Audio", "Skins"], D.cat_box.cget("values"))
D.cat_box.set("Skins"); D.apply_filters()
check("filtering by category", [i["name"] for i in D.items] == ["Mod Zed", "Mod Mid"], [i["name"] for i in D.items])
D.cat_box.set("All categories"); D.sort_box.current(len(D.SORTS)); D.sort_changed()
check("sorting by name A-Z", [i["name"] for i in D.items] == ["Mod Alpha", "Mod Mid", "Mod Zed"], [i["name"] for i in D.items])
D.sort_box.current(len(D.SORTS) + 1); D.sort_changed()
check("sorting by name Z-A", [i["name"] for i in D.items] == ["Mod Zed", "Mod Mid", "Mod Alpha"])
D.sort_box.current(0)
system.set_setting("adult_content", True)
D.go(1); pump(4, lambda: not D.busy and any(i.get("source") == "loverslab" for i in D.items))
check("18+ on: the LoversLab button and filter appear", D.ll_shown and "LoversLab" in list(D.source_box.cget("values")) and D.ll_btn.cget("text") == "LoversLab sign in", D.ll_btn.cget("text"))
check("only Deadlock files of LoversLab are mixed in", [i["name"] for i in D.items if i.get("source") == "loverslab"] == ["Cool LL Mod"])
if os.environ.get("SHOT"):
    import subprocess; D.select_item(0); pump(.8); subprocess.run(["import", "-window", "root", "/tmp/ll_browse.png"])
D.source_box.set("LoversLab"); D.apply_filters()
check("filter: LoversLab only", [i["name"] for i in D.items] == ["Cool LL Mod"])
D.source_box.set("GameBanana"); D.apply_filters()
check("filter: GameBanana only", len(D.items) == 3 and not any(i.get("source") == "loverslab" for i in D.items))
D.source_box.set("All sources"); D.apply_filters()
D.select_item([i.get("source") for i in D.items].index("loverslab")); pump(.5)
check("not signed in: the entry says how to sign in and cannot be installed", "sign in" in D.text.get("1.0", "end").lower() and str(D.install_btn.cget("state")) == "disabled")
# the sign in dialog
D.ll_button(); pump(.3)
dlg = D.ll_dlg
check("the sign in window opens", dlg["win"].winfo_exists())
if os.environ.get("SHOT"):
    import subprocess; dlg["win"].geometry("+300+200"); pump(.5); subprocess.run(["import", "-window", "root", "/tmp/ll_dialog.png"])
dlg["user"].insert(0, "me@x.y"); dlg["pw"].insert(0, "bad"); dlg["go"].invoke()
check("a wrong password is shown in the window", pump(3, lambda: "Incorrect" in dlg["msg"].cget("text")) and dlg["win"].winfo_exists(), dlg["msg"].cget("text"))
dlg["pw"].delete(0, "end"); dlg["pw"].insert(0, "pw"); dlg["go"].invoke()
check("signing in closes the window and the button turns into sign out", pump(3, lambda: not dlg["win"].winfo_exists()) and D.ll_btn.cget("text") == "LoversLab: sign out", D.ll_btn.cget("text"))
check("the status greets the member", "Joey" in D.status.cget("text"), D.status.cget("text"))
check("the files of the picked mod are looked up", pump(3, lambda: len(D.detail.get("files") or []) == 2) and str(D.install_btn.cget("state")) == "normal" and "Cool lite" in D.file_list.get(1) and D.multi and D.files_frame.winfo_manager() == "pack" and D.file_box.winfo_manager() != "pack")
D.file_list.selection_clear(0, "end"); D.file_list.selection_set(1); D.install()
check("a LoversLab file is downloaded with the session and installed", pump(6, lambda: not D.busy and (dl / "game" / "citadel" / "addons" / "pak01_dir.vpk").exists()) and fake.dl == ["http://x/dl2"], (D.status.cget("text"), fake.dl))
check("it shows in the installed list", len(D.inst_ids) == 1)
# no r2modman
tool.tabs.select(R); root.update(); R.shown(); R.nb.select(R.browse_page)
check("the games load without r2modman", pump(5, lambda: R.games and R.game_box.get().endswith("Risk of Rain 2")), R.game_box.get())
R.game_changed(); pump(.5)
R.install_btn.configure(state="normal")
check("it reads that no profile exists yet, no r2modman message", "r2modman" not in R.status.cget("text") or "no" not in R.status.cget("text").lower())
pump(4, lambda: len(R.items) == 1)
R.select_item(0); pump(3, lambda: R.detail is not None)
mgr = R.ready()
check("a Default profile is made by the Toolbox itself when a mod is installed", mgr is not None and R.profile_box.get() == "Default" and (mm.CACHE / "profiles" / "RiskofRain2" / "profiles" / "Default").is_dir(), (R.profile_box.get(), R.status.cget("text")))
check("New profile works without r2modman", R.make_profile("Second") == "" and "Second" in me.r2_profiles(R.game_folder()))
check("the same name twice is refused", "already exists" in R.make_profile("Second"))
# LoversLab file on the profile tab: unpacked into the profile (v32.1)
R.items = R.all_items = [{"id": "ll1", "name": "Cool", "author": "x", "url": "https://www.loverslab.com/files/file/1-c/", "source": "loverslab", "likes": 1, "category": ""}]
R.apply_filters(rebuild_categories=True); R.select_item(0); pump(3, lambda: len(R.detail.get("files") or []) == 2)
R.install(); pump(5, lambda: not R.busy and "installed in the" in R.status.cget("text"))
check("on the profile tab a LoversLab file is unpacked into the profile", "installed in the Default profile" in R.status.cget("text") and any(Path(R.profile_dir()).rglob("cool.vpk")), R.status.cget("text"))
# sign out
mm.messagebox.askyesno = lambda *a, **k: True
D.ll_button(); pump(.3)
check("signing out works", not fake.ok and D.ll_btn.cget("text") == "LoversLab sign in")
system.set_setting("adult_content", False); D.adult_ui()
check("18+ off hides the button again", not D.ll_shown)
# ---- sign in with the browser (captcha / 2-step)
import http.client, webbrowser, time as _t
from toolbox_app import extbridge
opened_urls = []; webbrowser.open = lambda u, *a, **k: opened_urls.append(u) or True
mm.webbrowser.open = webbrowser.open
system.set_setting("adult_content", True); D.adult_ui(); fake.ok = False; D.adult_ui()
check("signed out again", D.ll_btn.cget("text") == "LoversLab sign in")
bridge = app.ext
tool.tabs.select(D); D.nb.select(D.browse_page); pump(.3)
check("the extension link is off to begin with", not bridge.running)
D.ll_button(); pump(.3); dlg = D.ll_dlg
check("the dialog offers the browser sign-in", str(dlg["browser"].cget("text")) == "Sign in with my browser")
dlg["browser"].invoke(); pump(.2)
if os.environ.get("SHOT"):
    import subprocess; dlg["win"].geometry("+250+120"); pump(.5); subprocess.run(["import", "-window", "root", "/tmp/ll_dialog2.png"])
check("pressing it switches the extension link on", bridge.running and system.get_setting("ext_enabled", False) is True)
check("not paired yet: it says to set the extension up and offers the way there", "not paired" in dlg["info"].cget("text") and dlg["ext_btn"].winfo_ismapped() and not opened_urls, dlg["info"].cget("text"))
system.set_setting("ext_token", "T" * 40)
dlg["browser"].invoke(); pump(.3)
check("paired: LoversLab's login page opens in the browser", opened_urls == [ll_engine.BASE + "/login/"], opened_urls)
check("Toolbox now waits for the hand-over", bridge.ll_waiting())
check("the dialog says what to do", "Waiting" in dlg["info"].cget("text") and str(dlg["browser"].cget("state")) == "disabled")
ext = "chrome-extension://abcdef"
cks = [{"name": "ips4_member_id", "value": "5", "domain": ".loverslab.com", "path": "/"}]
c = http.client.HTTPConnection("127.0.0.1", bridge.port, timeout=5)
c.request("POST", "/ll/cookies", body=json.dumps({"token": "T" * 40, "cookies": cks, "ua": "Mozilla/5.0 (X) Gecko"}), headers={"Origin": ext, "Content-Type": "text/plain"})
r = c.getresponse(); body = json.loads(r.read())
check("the extension's POST is accepted by the real Toolbox", r.status == 200 and body.get("name") in ("", "Joey") and fake.imported[1] == "Mozilla/5.0 (X) Gecko", (r.status, body))
check("the dialog closes by itself", pump(4, lambda: not dlg["win"].winfo_exists()))
check("the button now says sign out", pump(3, lambda: D.ll_btn.cget("text") == "LoversLab: sign out"), D.ll_btn.cget("text"))
check("the status says it came from the browser", pump(4, lambda: "browser" in D.status.cget("text")), D.status.cget("text"))
c.request("POST", "/ll/cookies", body=json.dumps({"token": "T" * 40, "cookies": [{"name": "x", "value": "y"}]}), headers={"Origin": ext, "Content-Type": "text/plain"})
r = c.getresponse(); body = json.loads(r.read())
check("cookies without a sign-in are refused with the reason", r.status == 400 and "not signed in" in body["error"], body)
# a timeout in the waiting loop
fake.ok = False; D.adult_ui()
D.ll_button(); pump(.2); dlg = D.ll_dlg; dlg["browser"].invoke(); pump(.2)
orig = extbridge.LL_WAIT_SECONDS; extbridge.LL_WAIT_SECONDS = 0
check("if nothing arrives the dialog says so and the button comes back", pump(3, lambda: "Nothing arrived" in dlg["info"].cget("text") and str(dlg["browser"].cget("state")) == "normal"), dlg["info"].cget("text"))
extbridge.LL_WAIT_SECONDS = orig; dlg["win"].destroy()
# ---- the Browser extension tool: copy the pairing code, connection log
tool2 = None
app.open_by_id("Browser extension"); pump(.6); tool2 = app._opened_tool
check("the Browser extension tool opens", tool2.__class__.__name__ == "BrowserExtensionTool")
tool2.on_var.set(True); tool2.toggled(); tool2.show_code(); pump(.2)
code = tool2.code_label.cget("text")
check("a pairing code is shown with a Copy button and the time left", len(code) == 6 and tool2.copy_btn.winfo_ismapped() and "valid for" in tool2.left_label.cget("text"), (code, tool2.left_label.cget("text")))
tool2.copy_btn.invoke(); root.update()
if os.environ.get("SHOT"):
    import subprocess; pump(.5); subprocess.run(["import", "-window", "root", "/tmp/ext_tool.png"])
check("the button copies the code to the clipboard", root.clipboard_get() == code and tool2.copy_btn.cget("text") == "Copied", (root.clipboard_get(), tool2.copy_btn.cget("text")))
shown_log = []
import tkinter.messagebox as _mb; _mb.showinfo = lambda t, m, **k: shown_log.append(m)
tool2.show_log()
check("the connection log shows the last requests", shown_log and "/ll/cookies" in shown_log[0], shown_log)
bridge.pair_until = 0; pump(2.5)
check("when the code runs out the Copy button goes away", not tool2.copy_btn.winfo_ismapped() and tool2.code_label.cget("text") == "")
bridge.stop()
print("FAILS:", fails)
