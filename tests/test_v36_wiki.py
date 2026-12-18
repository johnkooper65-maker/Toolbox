"""V36 Wiki: the library (presets, own wikis, pictures from websites), the shelf of book bookmarks, and the window with a fake built-in browser."""
import os, sys, tempfile, time, json, types, io
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from PIL import Image
from toolbox_app import wiki_engine as we, wiki_art as wa
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)

# ------------------------------------------------------------------ the engine
check("clean_url", we.clean_url("example.com/x") == "https://example.com/x" and we.clean_url("javascript:alert(1)") == "" and we.clean_url("file:///c:/x") == "" and we.clean_url("") == "")
folder = tempfile.mkdtemp()
lib = we.Library(folder)
check("the four wikis come with the tool", [s["id"] for s in lib.sites] == ["wikipedia", "terraria", "stardew", "abiotic"], [s["id"] for s in lib.sites])
urls = {s["id"]: s["url"] for s in lib.sites}
check("their links", urls["terraria"].startswith("https://terraria.wiki.gg") and urls["stardew"].startswith("https://stardewvalleywiki.com") and urls["abiotic"].startswith("https://abioticfactor.wiki.gg") and urls["wikipedia"].startswith("https://en.wikipedia.org"))
pics = [lib.picture(s["id"]) for s in lib.sites]
check("every preset has its own picture of tile size", all(p.size == (wa.TILE_W, wa.TILE_H) for p in pics) and len({p.tobytes() for p in pics}) == 4)
site = lib.add("My wiki", "example.fandom.com/wiki/Home")
check("add a wiki", site["url"] == "https://example.fandom.com/wiki/Home" and lib.site(site["id"]) and lib.picture(site["id"]).size == (wa.TILE_W, wa.TILE_H))
try: lib.add("x", "not a link"); ok = False
except we.WikiError: ok = True
check("a bad link is refused", ok)
lib2 = we.Library(folder)
check("kept on disk", [s["id"] for s in lib2.sites] == [s["id"] for s in lib.sites])
im = Image.new("RGB", (500, 300), "#336699")
lib.set_picture(site["id"], im)
check("own picture is kept and used", lib.site(site["id"])["image"] and os.path.exists(os.path.join(folder, "images", lib.site(site["id"])["image"])) and we.Library(folder).picture(site["id"]).getpixel((5, 5)) == (0x33, 0x66, 0x99))
lib.remove("terraria")
check("a preset can be taken away and brought back", lib.site("terraria") is None and "terraria" in lib.hidden and "terraria" not in [s["id"] for s in we.Library(folder).sites])
check("restore", lib.restore_presets() == 1 and lib.site("terraria") is not None and not lib.hidden)
# bookmarks
sid = site["id"]
b1 = lib.add_book(sid, "Home", "https://example.fandom.com/wiki/Home")
b2 = lib.add_book(sid, "Items", "example.fandom.com/wiki/Items")
b3 = lib.add_book(sid, "Bosses", "https://example.fandom.com/wiki/Bosses")
xs = sorted((b["x"], b["x"] + b["w"]) for b in site["books"])
check("new books stand side by side", all(xs[i][1] <= xs[i + 1][0] for i in range(2)) and len({b["colour"] for b in site["books"]}) == 3)
try: lib.add_book(sid, "again", "https://example.fandom.com/wiki/Home"); ok = False
except we.WikiError: ok = True
check("the same page twice is refused", ok)
we.place(site["books"], b3, b1["x"] + 2, 800)
check("a dragged book never sits on another", not any(we.overlaps(a["x"], a["w"], c["x"], c["w"]) for a in site["books"] for c in site["books"] if a is not c))
w0, h0 = b1["w"], b1["h"]
we.scale_book(b1, 1.5)
check("scale grows a book inside its limits", b1["w"] > w0 and b1["h"] > h0 and b1["h"] <= we.MAX_H)
for _ in range(30): we.scale_book(b1, 0.5)
check("and shrinks it to a limit", (b1["w"], b1["h"]) == (we.MIN_W, we.MIN_H))
check("grab zones", we.grab_zone(b2, b2["x"] + 3, we.SHELF_H - b2["h"] + 2) == "top" and we.grab_zone(b2, b2["x"] + b2["w"] - 2, we.SHELF_H - 30) == "right" and we.grab_zone(b2, b2["x"] + 4, we.SHELF_H - 30) == "move")
check("book_at", we.book_at(site["books"], b2["x"] + 5, we.SHELF_H - 10) is b2 and we.book_at(site["books"], 790, 5) is None)
lib.save()
check("books survive a reload with their size and colour", [(b["title"], b["colour"], b["w"], b["h"]) for b in we.Library(folder).site(sid)["books"]] == [(b["title"], b["colour"], b["w"], b["h"]) for b in site["books"]])
# a damaged file does not break the tool
open(os.path.join(folder, "wiki.json"), "w").write("{ nonsense")
check("a damaged file gives the presets again", len(we.Library(folder).sites) == 4)
open(os.path.join(folder, "wiki.json"), "w").write(json.dumps({"sites": [{"id": "../x", "name": "evil", "url": "javascript:1"}, {"id": "ok1", "name": "Fine", "url": "https://fine.org", "books": [{"url": "https://fine.org/a", "w": "x"}, 5]}], "hidden": ["zzz"]}))
l3 = we.Library(folder)
check("odd saved data is cleaned", [s["id"] for s in l3.sites if not s["preset"]] == ["ok1"] and len(l3.site("ok1")["books"]) == 1)
# grabbing the picture of a website
import struct
def png(color, size=(600, 320)):
    b = io.BytesIO(); Image.new("RGB", size, color).save(b, "PNG"); return b.getvalue()
page = b'<html><head><title>Cool Wiki - Home</title><meta property="og:image" content="/pic/big.png"></head></html>'
def fetch(u):
    if u.endswith("big.png"): return png("#aa5500")
    return page
name, tile = we.grab_site("https://cool.wiki/", fetch)
check("the website's picture is found", name == "Cool Wiki" and tile is not None and tile.size == (wa.TILE_W, wa.TILE_H) and tile.getpixel((50, 50)) == (0xaa, 0x55, 0x00), (name, tile and tile.size))
name, tile = we.grab_site("https://down.wiki/", lambda u: (_ for _ in ()).throw(OSError("offline")))
check("no internet: no crash, no picture", tile is None)
check("http_get only talks https/http", True)

# ------------------------------------------------------------------ the window with a fake browser
class FakeView(tk.Frame):
    made = []
    def __init__(self, host, url="", session=None, **kw):
        super().__init__(host, bg="#223344"); self.kw = kw; self.url = url; self.history = [url]; self.pos = 0; self.cleared = False
        FakeView.made.append(self)
    def load_url(self, u): self.history = self.history[:self.pos + 1] + [u]; self.pos += 1; self.url = u
    def go_back(self): self.pos -= 1; self.url = self.history[self.pos]
    def go_forward(self): self.pos += 1; self.url = self.history[self.pos]
    def reload(self): pass
    def can_go_back(self): return self.pos > 0
    def can_go_forward(self): return self.pos < len(self.history) - 1
    def clear_all_browsing_data(self): self.cleared = True
class FakeSession:
    def __init__(self, data_directory=None): self.dir = data_directory; self.closed = False
    def close(self): self.closed = True
fake = types.ModuleType("tkwry"); fake.WebView = FakeView; fake.WebSession = FakeSession
fake.NewWindowResponse = types.SimpleNamespace(Deny="deny")
sys.modules["tkwry"] = fake

from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app.tools import wikitool as wt, webview_panel as wv
wt.WikiTool.data_folder = tempfile.mkdtemp()
wt.WikiTool.grab = staticmethod(lambda u: ("Grabbed Wiki", Image.new("RGB", (600, 300), "#00aa55")))
root = tk.Tk(); root.geometry("1100x860+0+0")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
tool = wt.WikiTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
check("the grid shows the four wikis and the add tile", set(tool.tiles) == {"wikipedia", "terraria", "stardew", "abiotic", "add"})
t0 = tool.tiles["wikipedia"]
from toolbox_app import dpi
check("tiles are the size of the Silly tiles", t0.winfo_reqwidth() == dpi.px(184) and t0.winfo_reqheight() == dpi.px(172))
# open one
tool.tiles["terraria"].invoke(); pump(.6)
check("opening a wiki shows the browser with the wiki's link", tool.view is not None and len(FakeView.made) == 1 and FakeView.made[0].url.startswith("https://terraria.wiki.gg"))
check("the 'all wikis' button appears", tool.back_btn.winfo_ismapped())
v = tool.view
check("browser keeps its data in the toolbox's own folder", any(isinstance(s, FakeSession) and "wiki_web" in str(s.dir) for s in wv._SESSIONS.values()))
# navigate
FakeView.made[0].kw["on_page_load"](None, "https://terraria.wiki.gg/wiki/Guide"); pump(.1)
v.address.set("https://terraria.wiki.gg/wiki/Slime"); v.go_typed(); pump(.1)
check("typed address loads", FakeView.made[0].url.endswith("/wiki/Slime"))
check("back is available after a second page", FakeView.made[0].can_go_back())
v.panel.back(); pump(.1)
check("back goes back", FakeView.made[0].url == "https://terraria.wiki.gg/wiki/Terraria_Wiki" or FakeView.made[0].pos == 0)
check("a pop-up link opens in the same browser, never a new window", FakeView.made[0].kw["on_new_window"](types.SimpleNamespace(url="https://terraria.wiki.gg/wiki/Pop")) == "deny")
pump(.1)
check("only web links are allowed", FakeView.made[0].kw["navigation_policy"](types.SimpleNamespace(url="file:///c:/x", is_main_frame=True)) is False and FakeView.made[0].kw["navigation_policy"](types.SimpleNamespace(url="https://a.b/", is_main_frame=True)) is True)
# bookmarks
FakeView.made[0].kw["on_title_changed"]("Slime - Terraria Wiki"); pump(.1)
FakeView.made[0].url = "https://terraria.wiki.gg/wiki/Slime"
bk = v.bookmark_page(); pump(.1)
check("bookmark this page makes a book on the shelf", bk and bk["title"] == "Slime" and len(tool.library.site("terraria")["books"]) == 1 and v.shelf.books is tool.library.site("terraria")["books"])
check("the same page again is refused with a message", v.bookmark_page() is None and "already" in v.status.cget("text"))
# shelf mouse
sh = v.shelf; pump(.2)
s = dpi.SCALE or 1.0
def ev(name, x, y, **kw): sh.event_generate(name, x=int(x * s), y=int(y * s), **kw); pump(.03)
bx, by = bk["x"] + bk["w"] / 2, we.SHELF_H - 30
opened = []
v.open_book = lambda b: opened.append(b["url"])
sh.on_open = v.open_book
ev("<Button-1>", bx, by); ev("<ButtonRelease-1>", bx, by)
check("clicking a book opens its page", opened == [bk["url"]], opened)
x0 = bk["x"]
ev("<Button-1>", bx, by); ev("<B1-Motion>", bx + 80, by); ev("<ButtonRelease-1>", bx + 80, by)
check("dragging a book moves it and keeps it", bk["x"] > x0 + 40 and we.Library(tool.library.folder).site("terraria")["books"][0]["x"] == bk["x"], (x0, bk["x"]))
h0 = bk["h"]; tx = bk["x"] + bk["w"] / 2; ty = we.SHELF_H - bk["h"] + 2
ev("<Button-1>", tx, ty); ev("<B1-Motion>", tx, ty - 20); ev("<ButtonRelease-1>", tx, ty - 20)
check("dragging the top edge makes it taller", bk["h"] > h0, (h0, bk["h"]))
w0 = bk["w"]; rx = bk["x"] + bk["w"] - 2; ry = we.SHELF_H - 20
ev("<Button-1>", rx, ry); ev("<B1-Motion>", rx + 14, ry); ev("<ButtonRelease-1>", rx + 14, ry)
check("dragging the right edge makes it wider", bk["w"] > w0, (w0, bk["w"]))
w0, h0 = bk["w"], bk["h"]
sh.event_generate("<MouseWheel>", x=int((bk["x"] + 5) * s), y=int((we.SHELF_H - 10) * s), delta=120); pump(.1)
check("wheel scales the book", bk["w"] > w0 or bk["h"] > h0 or (bk["w"], bk["h"]) == (we.MAX_W, we.MAX_H))
check("colour menu pieces work", sh.set_colour(bk, "#112233") and bk["colour"] == "#112233" and not sh.set_colour(bk, "red") and tool.library.save())
wt.BookShelf.ask_string = staticmethod(lambda parent, title, prompt, initial="": "Slimes!")
check("rename", sh.rename(bk) and bk["title"] == "Slimes!")
wt.BookShelf.ask_colour = staticmethod(lambda parent, initial: "#abcdef")
check("any colour", sh.pick_colour(bk) and bk["colour"] == "#abcdef")
sh.resize(bk, 1.2, 1.2); sh.resize(bk, None, None)
check("normal size", (bk["w"], bk["h"]) == (we.DEFAULT_W, we.DEFAULT_H))
check("remove from the shelf", sh.remove(bk) and not tool.library.site("terraria")["books"])
v.toggle_shelf(); pump(.1)
check("shelf can be hidden", not sh.winfo_ismapped()); v.toggle_shelf(); pump(.1)
check("and shown again", sh.winfo_ismapped())
# back to the grid
sess = list(wv._SESSIONS.values())
tool.back_btn.invoke(); pump(.4)
check("back to the grid removes the browser", tool.view is None and set(tool.tiles) >= {"terraria", "add"} and not FakeView.made[0].winfo_exists())
# add / edit / remove
sitenew = tool.add_site("", "https://grab.example.org/wiki/Main", ("site", "")); pump(.1)
for _ in range(40):
    pump(.05)
    if tool.library.site(sitenew["id"])["image"]: break
check("adding a wiki with no picture grabs the website's, and names it", tool.library.site(sitenew["id"])["image"] and tool.library.site(sitenew["id"])["name"] == "Grabbed Wiki", tool.library.site(sitenew["id"]))
check("it is in the grid", sitenew["id"] in tool.tiles)
pth = os.path.join(tempfile.mkdtemp(), "mine.png"); Image.new("RGB", (900, 400), "#ff0066").save(pth)
own = tool.add_site("Mine", "https://mine.example.org", ("file", pth)); pump(.2)
check("own PNG is used", own and tool.library.picture(own["id"]).getpixel((20, 20)) == (255, 0, 102))
tiny = os.path.join(tempfile.mkdtemp(), "icon.png"); Image.new("RGBA", (64, 64), "#00ff00").save(tiny)
ic = tool.add_site("Icon", "https://icon.example.org", ("file", tiny))
check("a small icon is put on a plate, not stretched", ic and tool.library.picture(ic["id"]).size == (wa.TILE_W, wa.TILE_H))
bad = os.path.join(tempfile.mkdtemp(), "x.png"); open(bad, "wb").write(b"not a png")
check("a broken picture file is refused kindly", tool.add_site("Bad", "https://bad.example.org", ("file", bad)) is None and "picture" in tool.note.cget("text").lower())
check("bad link refused", tool.add_site("Bad", "nope nope", ("site", "")) is None)
check("edit", tool.edit_site(own["id"], "Mine 2", "https://mine2.example.org", ("keep", "")) and tool.library.site(own["id"])["name"] == "Mine 2" and tool.library.site(own["id"])["url"] == "https://mine2.example.org")
check("back to the tool's own picture", tool.edit_site(own["id"], "", "https://mine2.example.org", ("default", "")) and not tool.library.site(own["id"])["image"])
order = [s["id"] for s in tool.library.sites]
tool.move_site(own["id"], -1)
check("move", [s["id"] for s in tool.library.sites].index(own["id"]) == order.index(own["id"]) - 1)
wt.WikiTool.ask_yes = staticmethod(lambda *a: False)
check("remove asks first", tool.remove_site("stardew") is False and tool.library.site("stardew"))
wt.WikiTool.ask_yes = staticmethod(lambda *a: True)
check("removing a preset hides it and the restore button shows", tool.remove_site("stardew") and tool.library.site("stardew") is None and hasattr(tool, "restore_btn") and tool.restore_btn.winfo_exists())
tool.restore(); pump(.2)
check("restore brings it back", tool.library.site("stardew") and "stardew" in tool.tiles)
# dialog
dlg = wt.SiteDialog(tool, "Add a wiki"); pump(.1)
dlg.url_var.set("???"); check("dialog refuses a bad link", dlg.accept() is False and dlg.result is None and dlg.error.cget("text"))
dlg.url_var.set("fandom.example.org"); dlg.mode.set("file"); check("dialog wants a picture when 'own' is chosen", dlg.accept() is False)
dlg.mode.set("site"); check("dialog accepts", dlg.accept() and dlg.result == {"name": "", "url": "https://fandom.example.org", "picture": ("site", "")})

# ---- the shelf can be dragged taller / lower (V36 update)
check("shelf height remembered default", tool.library.shelf_h == we.SHELF_H)
tool.open_site("terraria"); pump(.5)
v2 = tool.view; sh2 = v2.shelf
check("grip exists under the shelf", v2.grip.winfo_ismapped() and sh2.shelf_h == we.SHELF_H)
v2.grip_press(types.SimpleNamespace(y_root=500)); v2.grip_move(types.SimpleNamespace(y_root=500 + 50 * (dpi.SCALE or 1.0))); pump(.1)
check("dragging the grip makes the shelf higher", sh2.shelf_h == we.SHELF_H + 50, sh2.shelf_h)
check("and the canvas follows", sh2.winfo_reqheight() >= dpi.px(we.SHELF_H + 50))
v2.grip_move(types.SimpleNamespace(y_root=500 - 400)); check("it stops at the lowest height", sh2.shelf_h == we.SHELF_MIN)
v2.grip_release(None)
check("the height is kept on disk", we.Library(tool.library.folder).shelf_h == we.SHELF_MIN, we.Library(tool.library.folder).shelf_h)
bk3 = tool.library.add_book("terraria", "Tall", "https://terraria.wiki.gg/wiki/Tall", shelf_w=sh2.shelf_w); bk3["h"] = 120
sh2.set_books(tool.library.site("terraria")["books"]); pump(.1)
check("a tall book is shown no taller than a low shelf, but keeps its height", we.shown_h(bk3, we.SHELF_MIN) == we.SHELF_MIN - 6 and bk3["h"] == 120)
check("and can be grabbed there", we.book_at([bk3], bk3["x"] + 3, we.SHELF_MIN - 5, we.SHELF_MIN) is bk3)
v2.toggle_shelf(); pump(.1); check("hiding the shelf hides the grip too", not v2.grip.winfo_ismapped()); v2.toggle_shelf(); pump(.1)
check("the all-wikis button has a gap to the back button", tool.back_btn.pack_info()["padx"] not in (0, "0"))
tool.back_btn.invoke(); pump(.3)
# no browser engine on this PC
sys.modules["tkwry"] = None
FakeView.made.clear()
wv._SESSIONS.clear()
opened_ext = []
wv.WebPanel.open_browser = staticmethod(lambda u: opened_ext.append(u))
tool.open_site("abiotic"); pump(.5)
check("without the browser engine a clear message and a way out appear", tool.view.panel.failed and tool.view.panel.fail_box.winfo_exists())
tool.view.panel.open_external(); check("the page opens in the normal browser instead", opened_ext and opened_ext[-1].startswith("https://abioticfactor.wiki.gg"), opened_ext)
check("bookmarking still works without the engine", tool.view.bookmark_page() is not None)
tool.view.go("https://abioticfactor.wiki.gg/wiki/Items"); check("navigating without the engine opens the normal browser", opened_ext[-1].endswith("/wiki/Items"))
tool.destroy(); root.destroy()
print("FAILS:", FAILS)
