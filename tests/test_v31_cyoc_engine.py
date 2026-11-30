import os, sys, tempfile, threading, time
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import cyoc_engine as ce
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)

# ---- addresses
cy = ce.CyocSite()
check("cyoc chapter ids", cy.chapter_id("https://www.cyoc.net/interactives/chapter_9228.html") == "9228" and cy.chapter_id("http://cyoc.net/interactives/chapter_12.html#top") == "12" and cy.chapter_id("https://www.cyoc.net/interactives/index.html") is None and cy.chapter_id("https://evil.example/interactives/chapter_1.html") is None)
check("canonical cyoc address", cy.canonical("http://cyoc.net/interactives/chapter_5.html?x=1") == "https://www.cyoc.net/interactives/chapter_5.html")
wr = ce.WritingSite()
check("writing.com pages", wr.chapter_id("https://www.writing.com/main/interact/item_id/2012345-My-Story") == "2012345" and wr.chapter_id("https://www.writing.com/main/interact/item_id/2012345-My-Story/map/1-2-1") == "2012345-1-2-1" and wr.chapter_id("https://www.writing.com/main/profile/x") is None)
ta = ce.TextAdventuresSite()
check("textadventures games", ta.chapter_id("https://textadventures.co.uk/games/view/abc123/the-cave") == "abc123" and ta.canonical("https://textadventures.co.uk/games/view/abc123/the-cave") == "https://textadventures.co.uk/games/play/abc123/the-cave" and ta.kind == "web" and ta.chapter_id("https://textadventures.co.uk/") is None)
d = ce.detect("cyoc.net/interactives/chapter_9228.html"); check("detect adds https and finds the site", d and d[0].key == "cyoc" and d[1] == "9228" and d[2].startswith("https://www.cyoc"))
check("detect: other sites / homepages", ce.detect("https://example.com/x") is None and ce.detect("https://www.cyoc.net/") is None and ce.detect("") is None)

# ---- pages
def page(title, paras, links, extra=""):
    ps = "".join(f"<p>{p}</p>" for p in paras)
    ls = "".join(f'<li><a href="{h}">{t}</a></li>' for h, t in links)
    return f"""<html><head><title>{title} | CYOC</title><script>var x = "Not story text, just a script that is long enough to count";</script></head>
<body><div id="nav"><a href="/index.html">Home</a> <a href="/interactives/">Interactives</a></div>
<h1>{title}</h1><table><tr><td class="side">Menu text here</td><td class="story">{ps}</td></tr></table>
<div class="choices"><ul>{ls}</ul></div>{extra}<div id="footer">Copyright</div></body></html>"""
U = "https://www.cyoc.net/interactives/chapter_%d.html"
p1 = page("The Cave", ["You wake up in a dark cave. Water drips somewhere far away, and the air is cold and damp.", "A tunnel leads left and another leads right. You can't stay here long."],
          [("chapter_2.html", "Go left into the tunnel"), ("/interactives/chapter_3.html", "Go right"), ("chapter_2.html", "Go left into the tunnel"), ("https://other.example/x.html", "Elsewhere")])
r = ce.parse_page(p1, U % 1, cy)
check("title without the site name", r["title"] == "The Cave", r["title"])
check("story text: the box with most text, scripts and menus left out", r["text"].startswith("You wake up in a dark cave.") and "A tunnel leads left" in r["text"] and "Menu text" not in r["text"] and "script" not in r["text"] and "Copyright" not in r["text"], r["text"])
check("choices: chapter links only, relative links resolved, duplicates dropped", r["choices"] == [("Go left into the tunnel", U % 2), ("Go right", U % 3)], r["choices"])
p2 = page("Left", ["The tunnel narrows until you must crawl."], [("chapter_1.html", "Back to the start"), ("chapter_4.html", "Keep crawling"), ("chapter_5.html", "Turn around")])
r2 = ce.parse_page(p2, U % 2, cy)
check("a 'back' link is the way up, not a choice", r2["parent"] == U % 1 and [c[0] for c in r2["choices"]] == ["Keep crawling", "Turn around"], r2)
check("a page with only <br> paragraphs", ce.parse_page("<html><body><div>First line of the story goes here and is long enough.<br><br>Second paragraph follows right after it.<br><a href='chapter_7.html'>Next</a></div></body></html>", U % 6, cy)["text"] == "First line of the story goes here and is long enough.\n\nSecond paragraph follows right after it.")
check("a chapter that links to itself isn't its own choice", ce.parse_page(page("X", ["Some text that is long enough to be kept here."], [("chapter_9.html", "Again")]), U % 9, cy)["choices"] == [])
check("odd html does not crash", ce.parse_page("<div><p>unclosed <b>bold <a href=chapter_2.html>x</div></td></table>", U % 1, cy)["choices"][0][1] == U % 2 and ce.parse_page("", U % 1, cy)["text"] == "")

# ---- chapters are downloaded one by one, when they are opened
PAGES = {1: p1, 2: p2,
         3: page("Right", ["A river blocks the way. It is wide and fast and very cold."], [("chapter_1.html", "Back to the start"), ("chapter_6.html", "Swim")]),
         4: page("Crawl", ["You find daylight. The end."], []),
         5: page("Turn", ["You return where you started."], [("chapter_1.html", "Start again")]),
         6: page("Swim", ["You are swept away. The end."], [])}
asked = []
def fetch(url):
    asked.append(url); n = int(url.rsplit("_", 1)[1].split(".")[0])
    if n not in PAGES: raise OSError("404")
    return PAGES[n]
tmp = Path(tempfile.mkdtemp()); lib = ce.Library(tmp)
e = lib.add(cy, "1", U % 1, "The Cave"); st = lib.story(e["id"])
check("a new story has no chapters and nothing is asked for", st.chapters == {} and not asked and not hasattr(ce, "crawl"))
ce.fetch_chapter(fetch, cy, "1", st); lib.save_story(st)
check("opening the first chapter downloads only that one", sorted(st.chapters) == ["1"] and len(asked) == 1 and st.pending() == ["2", "3"], (sorted(st.chapters), asked))
check("the choices of an unopened chapter are in the outline (named by their words)", [c for c, _d in st.outline()] == ["1", "2", "3"] and st.display_title("2") == "Go left into the tunnel", (st.outline(), st.display_title("2")))
ce.fetch_chapter(fetch, cy, "2", st, label="Go left into the tunnel")
check("opening another one downloads exactly that", sorted(st.chapters) == ["1", "2"] and len(asked) == 2)
ce.fetch_chapter(fetch, cy, "2", st); check("a chapter that is here is never asked for again", len(asked) == 2)
for cid in ("3", "4", "5", "6"):
    ce.fetch_chapter(fetch, cy, cid, st)
lib.save_story(st)
check("saved on disk and read back", ce.Library(tmp).story(e["id"]).chapters["4"]["text"] == "You find daylight. The end.")
check("the outline follows the choices", [c for c, _d in st.outline()] == ["1", "2", "4", "5", "3", "6"] and dict(st.outline())["4"] == 2, st.outline())
check("way up", st.parent_of("4") == "2" and st.parent_of("2") == "1" and st.parent_of("1") == "")
check("a chapter that is not downloaded can still have a way up", ce.Story({"id": "a", "start": "1"}, {"1": {"choices": [{"label": "Next", "to": "2"}]}}).parent_of("2") == "1")
try: ce.fetch_chapter(fetch, cy, "8", ce.Story({"id": "x", "start": "8"})); ok = False
except OSError: ok = True
check("a missing page raises the network error", ok)
try: ce.fetch_chapter(lambda u: "<html><body><div></div></body></html>", cy, "11", ce.Story({"id": "x", "start": "11"})); ok = False
except ce.StoryError: ok = True
check("a page without story text or choices is an error", ok)
try: ce.fetch_chapter(fetch, cy, "https://example.com/a", ce.Story({"id": "x", "start": "1"})); ok = False
except ce.StoryError: ok = True
check("fetching a foreign address raises", ok)
check("pending chapters", ce.Story({"id": "a", "start": "1"}, {"1": {"choices": [{"label": "x", "to": "2"}]}}).pending() == ["2"])

# ---- names that are readable: the site's own headings ("Search") are not chapter names
check("generic headings are recognised", all(ce.generic_title(t) for t in ("Search", " search: ", "Menu", "Login", "X", "")) and not ce.generic_title("The tunnel"))
check("the <title> is cut into the chapter name", ce.page_title("The Dark Room - My Story | CYOC") == "The Dark Room" and ce.page_title("Search | CYOC") == "" and ce.page_title("CYOC - Search") == "")
SITE_PAGE = ("<html><head><title>Furry start - Big story - CYOC</title></head><body><h2>Search</h2>"
             "<div><a href='/interactives/chapter_1.html'>Home</a></div>"
             "<div id=s><p>It was a dark night and the wind howled over the hills while the traveler walked on and on.</p>"
             "<p>Another long paragraph of story text that goes on for a while to be the biggest block here.</p></div>"
             "<div class=k><div><a href='/interactives/chapter_9300.html'>Animal transformation</a> O added 23 years ago</div>"
             "<div><a href='/interactives/chapter_9301.html'>He get caught in act</a> BM TG added 23 years ago</div></div></body></html>")
r = ce.parse_page(SITE_PAGE, U % 9228, cy)
check("the page's name is not 'Search'", r["title"] == "Furry start", r["title"])
check("the lines that list the ways on are choices, not story text", [c[0] for c in r["choices"]] == ["Animal transformation", "He get caught in act"] and "added 23 years ago" not in r["text"] and r["text"].startswith("It was a dark night"), r)
LIST_ONLY = ("<html><head><title>Search</title></head><body><h1>Search</h1><div>" + "".join(
    f"<div><a href='/interactives/chapter_{n}.html'>Story {n}</a> O added {n} years ago</div>" for n in range(9300, 9306)) + "</div></body></html>")
r = ce.parse_page(LIST_ONLY, U % 9228, cy)
check("a page that only lists stories has no text and every story as a choice", r["text"] == "" and len(r["choices"]) == 6 and r["title"] == "", r)
stx = ce.Story({"id": "s", "start": "9228"}); ce.fetch_chapter(lambda u: LIST_ONLY, cy, "9228", stx, label="Start here")
check("without a name of its own the chapter is named by the choice that led to it", stx.chapters["9228"]["title"] == "Start here")
stx.chapters["9300"] = {"title": "Search", "text": "t", "choices": []}
check("an old chapter that was saved as 'Search' shows the words of its choice", stx.display_title("9300") == "Story 9300" and stx.display_title("9301") == "Story 9301" and stx.display_title("5") == "Chapter 5")

# ---- the saved chapters can be erased; chapters of an older reader are fetched again
lib.save_story(st)
check("the saved chapters are counted", lib.saved_chapters() == 6)
old = ce._safe(e["id"]) + ".json"
import json as _json
data = _json.loads((tmp / old).read_text()); data["v"] = 1; (tmp / old).write_text(_json.dumps(data))
check("chapters saved by an older version of the reader are dropped (they are fetched again when opened)", ce.Library(tmp).story(e["id"]).chapters == {})
lib.save_story(st); lib.set_read(e["id"], "1"); lib.add_bookmark(e["id"], "2", 0.5, "keep me")
check("erasing removes every chapter", lib.erase_chapters() == 6 and lib.saved_chapters() == 0 and ce.Library(tmp).story(e["id"]).chapters == {})
check("... but not the story, what was read, or the bookmarks", ce.Library(tmp).ids() == [e["id"]] and ce.Library(tmp).read_set(e["id"]) == {"1"} and ce.Library(tmp).bookmarks(e["id"])[0]["note"] == "keep me")
check("erasing twice is harmless", lib.erase_chapters() == 0)
lib.save_story(st); lib.set_read(e["id"], "1", False); lib.remove_bookmark(e["id"], 0)

# ---- progress
sid = e["id"]
check("nothing read to start with", lib.progress(sid) == (0, 6))
check("read / unread", lib.set_read(sid, "1") and not lib.set_read(sid, "1") and lib.set_read(sid, "1", False) is True and lib.set_read(sid, "9", False) is False)
lib.set_read(sid, "1"); lib.set_read(sid, "2"); check("progress counts", lib.progress(sid) == (2, 6) and ce.Library(tmp).read_set(sid) == {"1", "2"})
check("next unread follows the outline and wraps", st.next_unread({"1", "2"}, "2") == "4" and st.next_unread({"1", "2"}, "6") == "4" and st.next_unread(set(st.chapters), "1") == "" and st.next_unread(set(), None) == "1")
check("favourites toggle", lib.toggle_fav(sid, "3") is True and lib.favourites(sid) == ["3"] and lib.toggle_fav(sid, "3") is False and lib.favourites(sid) == [])
m = lib.add_bookmark(sid, "2", 0.5, "  the crawl   part "); check("bookmark with note", m["note"] == "the crawl part" and lib.bookmarks(sid)[0]["frac"] == 0.5)
lib.add_bookmark(sid, "2", 0.51, "new note"); check("the same spot again only changes the note", len(lib.bookmarks(sid)) == 1 and lib.bookmarks(sid)[0]["note"] == "new note")
lib.add_bookmark(sid, "2", 5, ""); check("another spot is another bookmark; place is clamped", len(lib.bookmarks(sid)) == 2 and lib.bookmarks(sid)[1]["frac"] == 1.0)
check("edit and remove bookmark", lib.edit_bookmark(sid, 0, "x") and lib.bookmarks(sid)[0]["note"] == "x" and lib.remove_bookmark(sid, 1) and len(lib.bookmarks(sid)) == 1 and not lib.remove_bookmark(sid, 9) and not lib.edit_bookmark(sid, 9, "x"))
lib.set_last(sid, "4", 0.3); check("where you left off survives", ce.Library(tmp).last(sid) == {"cid": "4", "frac": 0.3} and lib.last("nope") is None)
check("rename", lib.rename(sid, "  My   cave ") and lib.entry(sid)["title"] == "My cave" and not lib.rename(sid, " ") and not lib.rename("nope", "x"))
check("adding the same story twice keeps one", len(lib.entries) == 1 and lib.add(cy, "1", U % 1)["id"] == sid and len(lib.entries) == 1)
w = lib.add(ta, "abc123", "https://textadventures.co.uk/games/play/abc123/x", "Cave game"); check("a web game is an entry of kind web", lib.story(w["id"]).web and w["kind"] == "web")
check("remove drops the chapters and the progress", lib.remove(sid) and lib.story(sid) is None and sid not in ce.Library(tmp).state and not (tmp / (ce._safe(sid) + ".json")).exists() and not lib.remove(sid))
(tmp / "library.json").write_text("not json"); (tmp / "progress.json").write_text("[1]"); l2 = ce.Library(tmp); check("broken files give an empty library", l2.entries == [] and l2.state == {})
print("FAILS:", fails); sys.exit(1 if fails else 0)
