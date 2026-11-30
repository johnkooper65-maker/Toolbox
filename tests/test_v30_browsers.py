"""V30: the tray video download recognises Firefox, Floorp, Chrome, Edge, Opera GX and Brave."""
import os, sys, tempfile, json
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
from toolbox_app import pagedl as pd
for exe in ("chrome.exe", "msedge.exe", "firefox.exe", "floorp.exe", "opera.exe", "brave.exe", "operagx.exe"):
    check(f"{exe} is a browser", exe in pd.BROWSER_EXES)
# titles of every browser are cleaned
for t in ("Song - YouTube - Google Chrome", "Song - YouTube - Brave", "Song - YouTube — Mozilla Firefox", "Song - YouTube — Floorp",
          "Song - YouTube - Opera GX", "Song - YouTube - Microsoft​ Edge"):
    check("title " + t, pd.clean_title(t, "YouTube") == "Song", pd.clean_title(t, "YouTube"))
# LZ4
def lz4_literals(data):
    n = len(data); tok = min(n, 15) << 4; out = bytearray([tok])
    if n >= 15:
        r = n - 15
        while r >= 255: out.append(255); r -= 255
        out.append(r)
    return bytes(out) + data
check("lz4 literals", pd.lz4_block_decompress(lz4_literals(b"hello world")) == b"hello world")
long = bytes(range(65, 91)) * 20
check("lz4 long literals", pd.lz4_block_decompress(lz4_literals(long)) == long)
# literal 'ab' + match offset 2 len 8 (token 0x24 -> lit 2, mlen 0+4 ... use 0x2 4 => match len 4+4? build: token=(2<<4)|4 -> mlen 8)
blk = bytes([(2 << 4) | 4]) + b"ab" + bytes([2, 0])
check("lz4 overlapping match", pd.lz4_block_decompress(blk) == b"ab" + b"ab" * 4, pd.lz4_block_decompress(blk))
blk2 = bytes([(4 << 4) | 0]) + b"abcd" + bytes([4, 0]) + bytes([0x10]) + b"Z"     # copy 4 back, then 1 literal
check("lz4 plain match", pd.lz4_block_decompress(blk2) == b"abcdabcdZ", pd.lz4_block_decompress(blk2))
def moz(obj):
    raw = json.dumps(obj).encode()
    return b"mozLz40\0" + len(raw).to_bytes(4, "little") + lz4_literals(raw)
appdata = Path(tempfile.mkdtemp())
def session(rel, obj, name="abc.default-release"):
    d = appdata / rel / "Profiles" / name / "sessionstore-backups"; d.mkdir(parents=True)
    (d / "recovery.jsonlz4").write_bytes(moz(obj))
tabs = {"windows": [{"selected": 2, "tabs": [
    {"index": 1, "entries": [{"url": "https://example.org/", "title": "Example"}]},
    {"index": 2, "entries": [{"url": "https://www.youtube.com/", "title": "YouTube"},
                             {"url": "https://www.youtube.com/watch?v=abc123", "title": "My Song - YouTube"}]}]}]}
session("Floorp", tabs)
session("Mozilla/Firefox", tabs)
check("selected tab and entry found", pd.session_pages(tabs) == [("https://www.youtube.com/watch?v=abc123", "My Song - YouTube")])
check("floorp session read", pd.firefox_session_url("floorp.exe", "My Song - YouTube — Floorp", appdata) == "https://www.youtube.com/watch?v=abc123")
check("firefox session read", pd.firefox_session_url("firefox.exe", "My Song - YouTube — Mozilla Firefox", appdata) == "https://www.youtube.com/watch?v=abc123")
check("title that doesn't match: nothing yet", pd.firefox_session_url("firefox.exe", "Something else — Mozilla Firefox", appdata) == "")
check("no title: first page", pd.firefox_session_url("firefox.exe", "", appdata).endswith("abc123"))
check("browser without a profile: nothing", pd.firefox_session_url("librewolf.exe", "x", appdata) == "")
check("broken file: nothing", pd.read_mozlz4(appdata / "nope") is None)
# a Reader on Floorp with the address bar unreadable falls back to the session file
r = pd.Reader(foreground=lambda: (7, "floorp.exe", "My Song - YouTube — Floorp"), address=lambda h: "",
              fallback=lambda exe, t: pd.firefox_session_url(exe, t, appdata))
kind, page = r()
check("Floorp page found without the address bar", kind == "page" and page["site"] == "YouTube" and page["title"] == "My Song", (kind, page))
# every browser through the address-bar route
for exe in ("chrome.exe", "msedge.exe", "brave.exe", "opera.exe", "firefox.exe"):
    r = pd.Reader(foreground=lambda e=exe: (1, e, "Clip - YouTube"), address=lambda h: "youtube.com/watch?v=zzz", fallback=lambda e, t: "")
    kind, page = r()
    check(f"{exe}: schemeless address bar value works", kind == "page" and page["url"] == "https://youtube.com/watch?v=zzz", (kind, page))
r = pd.Reader(foreground=lambda: (1, "notepad.exe", "x"), address=lambda h: "", fallback=lambda e, t: "")
check("other windows keep the last page", r()[0] == "keep")
check("UIA script has the fallbacks", "\\u5730\\u5740" in pd.UIA_SCRIPT and "adres" in pd.UIA_SCRIPT and (pd.UIA_SCRIPT % 5))
print("ALL OK" if not fails else f"FAILED: {fails}")
