import sys
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import ll_engine as ll
ll.BASE = "https://www.loverslab.com"
bad = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else x)
    if not c: bad.append(n)
NAMES = ["Jokers 1.rar", "Jokers 2.rar", "Resources.zip", "Spectrals.rar", "Tarots.rar", "Animated Hentai for Balatro.zip"]
def u(i): return f"/files/file/9-ah/?do=download&r={100+i}&confirm=1&t=1&csrfKey=K"
SIZES = ["1.2 GB", "845.5 MB", "12 MB", "300 KB", "2 MB", "99.1 MB"]
BYTES = [int(1.2 * 1024**3), int(845.5 * 1024**2), 12 * 1024**2, 300 * 1024, 2 * 1024**2, int(99.1 * 1024**2)]
variants = {}
# IPS "Download your files" list: name in a title, size in a meta line, an icon-only button
variants["list items"] = "<ul class='ipsDataList'>" + "".join(
    f"<li class='ipsDataItem'><div class='ipsDataItem_main'><h4 class='ipsDataItem_title ipsType_break'>{n}</h4>"
    f"<p class='ipsDataItem_meta ipsType_light'>{SIZES[i]}</p></div><div class='ipsDataItem_generic'>"
    f"<a href='{u(i)}' class='ipsButton ipsButton_primary' data-action='download'><i class='fa fa-download'></i></a></div></li>" for i, n in enumerate(NAMES)) + "</ul>"
# a table, name inside a span in the first cell, the link has a "Download" label
variants["table"] = "<table>" + "".join(
    f"<tr><td><span class='ipsType_break'>{n}</span></td><td>{SIZES[i]}</td><td><a href='{u(i)}'>Download</a></td></tr>" for i, n in enumerate(NAMES)) + "</table>"
# the name is inside the link itself, with the size next to it
variants["name in the link"] = "<div>" + "".join(
    f"<div class='row'><a href='{u(i)}'><strong>{n}</strong> <small>({SIZES[i]})</small></a></div>" for i, n in enumerate(NAMES)) + "</div>"
# name and size on one line, button after
variants["one line"] = "<ol>" + "".join(f"<li>{n} - {SIZES[i]} <a href='{u(i)}' title='Download'>Download</a></li>" for i, n in enumerate(NAMES)) + "</ol>"
# names with entities, spaces and brackets
variants["entities"] = "<ul><li><span>Mod &amp; Friends [v2] (final).zip</span><span>5 MB</span><a href='/f/?do=download&r=1&csrfKey=K'>Download</a></li></ul>"
for label, page in variants.items():
    links = ll.LLSession._links(page)
    if label == "entities":
        check(label + ": names with & and brackets", [l["name"] for l in links] == ["Mod & Friends [v2] (final).zip"], [l["name"] for l in links])
        continue
    check(label + ": every file has its own name", [l["name"] for l in links] == NAMES, [l["name"] for l in links])
    check(label + ": sizes", [l["size"] for l in links] == BYTES, [l["size"] for l in links])
# no name in sight: the label, then File N
only = "<ul><li><a href='/f/?do=download&r=1'>Download this file</a></li></ul>"
check("no name on the page: falls back", ll.LLSession._links(only)[0]["name"] == "Download this file")
# a plain page with the other files elsewhere does not leak names into rows
mix = "<h1>My mod.zip is great</h1><p>text.rar</p><ul><li><a href='/f/?do=download&r=1'>Download</a></li></ul>"
print("mix:", ll.LLSession._links(mix)[0]["name"])
print("FAILS:", bad or "none")
