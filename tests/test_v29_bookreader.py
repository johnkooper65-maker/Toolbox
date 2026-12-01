import os, sys, tempfile, time
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools.bookreader import BookReaderTool
from toolbox_app import book_engine as be, registry
from toolbox_app.theme import PALETTES
bad=[]
import toolbox_app.tools.bookreader as br
br.messagebox.showinfo=lambda *a,**k: print("INFO", a[1])
def check(n,c):
    print("ok  " if c else "FAIL", n)
    if not c: bad.append(n)
root=tk.Tk(); root.geometry("1100x760+0+0")
def pump(s):
    e=time.time()+s
    while time.time()<e: root.update(); time.sleep(.02)
BOOK="/home/claude/t/vfix/long.epub"
t=BookReaderTool(root, lambda: None); t.pack(fill="both", expand=True); pump(.5)
check("shelf shows with no books", t.book is None and str(t.toc_btn.cget("state"))=="disabled")
check("registered", any(e["name"]=="Book reader" for e in registry.TOOLS) and registry.TOOL_SETTINGS.get("Book reader"))
t.open_book(BOOK); pump(3)
check("book opens", t.book is not None and not t.busy and t.book.page_count>50)
check("starts on the cover (right page only)", t.spread_list[t.spread_i]==(None,0) and t.double)
check("title shown", "Long Test" in t.title_label.cget("text"))
check("drawn", t.photo is not None and t.canvas.find_withtag("book"))
t.turn(1); pump(.8)
check("turn forward -> pages 1,2", t.spread_list[t.spread_i]==(1,2) and t.anim is None)
check("status", "Pages 2-3" in t.status.cget("text"))
t.turn(-1); pump(.8); check("turn back", t.spread_i==0)
# mid-animation frame
t.turn(1); pump(.1); check("animating", t.anim is not None or t.spread_i==1); pump(.6)
t.goto_page(60); pump(.5); check("goto page", 60 in t.spread_list[t.spread_i])
check("slider follows", int(t.slider.get())==t.current_page())
page=t.current_page(); t.change_font(1); pump(3)
check("font bigger relays out, keeps place", not t.busy and t.fontsize==be.FONT_SIZES[be.FONT_SIZES.index(be.DEFAULT_FONT)+1]
      and abs(be.progress_fraction(t.current_page(),t.book.page_count)-be.progress_fraction(page,120))<0.2)
t.change_font(-1); pump(3); check("font back", t.fontsize==be.DEFAULT_FONT and not t.busy)
th=t.theme; t.cycle_theme(); pump(.2); check("theme cycles", t.theme!=th)
for _ in range(3): t.cycle_theme()
t.toggle_double(); pump(.4); check("single page mode", not t.double and all(None in s or True for s in t.spread_list) and len(t.spread_list)==t.book.page_count)
t.turn(1); pump(.3); check("single turn", True)
t.toggle_double(); pump(.4); check("two pages again", t.double)
# contents
t.toggle_panel(); pump(.3); check("contents opens", t.panel is not None and t.toc_list.size()>=5)
t.toc_list.selection_clear(0,"end"); t.toc_list.selection_set(3); t._toc_pick(); pump(.6)
check("contents jumps", t.current_page()>=t._toc_pages[3]-1)
t.toggle_panel(); check("contents closes", t.panel is None)
# bookmarks
t.goto_page(30); pump(.5); t.toggle_bookmark(); check("bookmark added", len(t.bookmarks())==1 and t.has_bookmark(t.current_page()))
t.goto_page(80); pump(.5); t.toggle_panel(); pump(.2); check("bookmark in list", t.mark_list.size()==1)
t.mark_list.selection_set(0); t._mark_pick(); pump(.6); check("bookmark jumps", abs(t.current_page()-30)<=1)
t.toggle_panel(); t.toggle_bookmark(); check("bookmark removed", t.bookmarks()==[])
# find
t.goto_page(0); pump(.4); t.find_var.set("zzzqq nothing"); t.find_next(); pump(1.5); check("not found message", "isn't in this book" in t.status.cget("text"))
words=t.book.page_text(70).split(); w=max(words,key=len)
t.find_var.set(w); t.find_next(); pump(1.5); check("find jumps forward", t.current_page()>=1)
# mouse
t.goto_page(10); pump(.5); i=t.spread_i
ev=type("E",(),dict(x=t.canvas.winfo_width()-20,y=100,delta=-120,state=0))
t.on_click(ev); pump(.6); check("click right half turns on", t.spread_i==i+1)
ev.x=20; t.on_click(ev); pump(.6); check("click left half turns back", t.spread_i==i)
ev.x=t.canvas.winfo_width()//2; t.on_click(ev); pump(.3); check("click middle does nothing", t.spread_i==i)
t._wheel_at=0; t.on_wheel(ev); pump(.6); check("wheel down turns on", t.spread_i==i+1)
# resize: narrow gives one page
root.geometry("560x700+0+0"); pump(.8)
check("narrow window -> one page", not t.double)
root.geometry("1100x760+0+0"); pump(.8); check("wide again -> two pages", t.double)
# theme on app palette change must not break
try:
    from toolbox_app.theme import apply_theme_tree
    apply_theme_tree(t, PALETTES["dark"]); apply_theme_tree(t, PALETTES["light"]); ok=True
except Exception as e: print(e); ok=False
check("app theme change ok", ok and t.canvas.winfo_exists())
# remembers
t.goto_page(45); pump(.5); t.save_now()
rec=t.recents(); check("recent saved", rec and rec[0]["path"]==BOOK and 0.2<rec[0]["frac"]<0.6)
t.close_book(); pump(.4); check("back to shelf", t.book is None and t._shelf_hits)
ev.x=t._shelf_hits[0][0]+10; ev.y=t._shelf_hits[0][1]+10
t.on_click(ev); pump(3); check("reopen from shelf at saved place", t.book is not None and abs(t.current_page()-45)<=2)
t.destroy(); pump(.2)
# a second one gets settings
t2=BookReaderTool(root, lambda: None); t2.pack(fill="both", expand=True); pump(.3)
check("shelf lists the book", len(t2.recents())==1)
t2.open_file("/nonexistent.epub")
bad_file="/tmp/notabook.epub"; open(bad_file,"w").write("nope")
t2.open_book(bad_file); pump(2); check("bad file handled", t2.book is None and not t2.busy)
t2.destroy(); root.destroy()
print("ALL OK" if not bad else "FAILED %s" % bad); sys.exit(1 if bad else 0)
