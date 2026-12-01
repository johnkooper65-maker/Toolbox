import sys, json, time, threading, urllib.request, urllib.error
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import extbridge, extfiles
f = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else extra); (c or f.append(n))
store = {}
opened, dls, shown = [], [], []
b = extbridge.Bridge(get_setting=lambda k, d=None: store.get(k, d), set_setting=lambda k, v: store.__setitem__(k, v),
                     on_open=opened.append, on_download=lambda *a: dls.append(a), on_show=lambda: shown.append(1))
b.set_snapshot("Favorites", [("Paint", "Paint"), ("Soundboard", "Soundboard")])
check("server starts", b.start())
base = f"http://127.0.0.1:{b.port}"
EXT = "chrome-extension://abcdef"
def req(path, body=None, origin=EXT, token=None, method=None, host=None):
    r = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method=method)
    if origin: r.add_header("Origin", origin)
    if token: r.add_header("X-Toolbox-Token", token)
    if body is not None: r.add_header("Content-Type", "application/json")
    if host: r.add_header("Host", host)
    try:
        with urllib.request.urlopen(r, timeout=5) as x: return x.status, json.loads(x.read() or b"{}")
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
check("ping works for the extension", req("/ping")[1].get("toolbox") is True)
check("a web page origin is refused", req("/ping", origin="https://evil.example")[0] == 403)
check("no origin is refused", req("/ping", origin=None)[0] == 403)
check("a wrong Host (DNS rebinding) is refused", req("/ping", host="evil.example")[0] == 403)
check("state needs a token", req("/state")[0] == 401)
check("pairing without a code is refused", req("/pair", {"code": "123456"})[0] == 403)
code = b.new_pair_code()
check("a wrong code is refused", req("/pair", {"code": "000000" if code != "000000" else "111111"})[0] == 403)
st, j = req("/pair", {"code": code}); tok = j.get("token")
check("the right code gives a token", st == 200 and len(tok) > 20 and store["ext_token"] == tok)
check("the code works once only", req("/pair", {"code": code})[0] == 403)
check("state lists the tools", [i["id"] for i in req("/state", token=tok)[1]["items"]] == ["Paint", "Soundboard"])
check("a wrong token is refused", req("/state", token="x" * 40)[0] == 401)
check("opening a listed tool works", req("/open", {"id": "Paint"}, token=tok)[0] == 200 and opened == ["Paint"])
check("opening an unlisted thing is refused", req("/open", {"id": "../../x"}, token=tok)[0] == 404 and opened == ["Paint"])
check("show works", req("/open", {"id": "show"}, token=tok)[0] == 200 and shown)
check("download checks the kind and address", req("/download", {"url": "file:///c:/x", "kind": "mp4"}, token=tok)[0] == 400 and req("/download", {"url": "https://a.b/v", "kind": "exe"}, token=tok)[0] == 400)
check("a download is passed on", req("/download", {"url": "https://youtube.com/watch?v=1", "kind": "mp3", "title": "t"}, token=tok)[0] == 200 and dls == [("https://youtube.com/watch?v=1", "t", "mp3")])
check("a huge body is refused", req("/open", {"id": "a" * 20000}, token=tok)[0] == 400)
b2 = [req("/pair", {"code": "1"})[0] for _ in range(8)]
check("pairing is closed without a live code", set(b2) == {403})
c2 = b.new_pair_code()
for _ in range(extbridge.PAIR_TRIES): req("/pair", {"code": "bad"})
check("too many wrong tries lock the code", req("/pair", {"code": c2})[0] == 403)
b.stop(); time.sleep(.3)
# the files
import tempfile, pathlib, zipfile
d = pathlib.Path(tempfile.mkdtemp())
for t in ("chrome", "firefox"):
    extfiles.build(d / t, t); m = json.loads((d / t / "manifest.json").read_text())
    check(f"{t} manifest is MV3 with the files", m["manifest_version"] == 3 and (d / t / "popup.js").exists() and (d / t / "content.js").exists())
check("firefox manifest has an add-on id", "gecko" in json.loads((d / "firefox" / "manifest.json").read_text())["browser_specific_settings"])
check("chrome manifest has none", "browser_specific_settings" not in json.loads((d / "chrome" / "manifest.json").read_text()))
extfiles.build_zip(d / "a.xpi"); check("xpi has manifest at the root", "manifest.json" in zipfile.ZipFile(d / "a.xpi").namelist())
sys.exit(1 if f else 0)
