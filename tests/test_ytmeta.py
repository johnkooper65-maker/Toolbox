import os, sys, tempfile, threading, http.server, socketserver, subprocess, io
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["NO_PROXY"] = "127.0.0.1,localhost"; os.environ["no_proxy"] = "127.0.0.1,localhost"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from PIL import Image
from toolbox_app import ytmeta
from toolbox_app.core import find_ffmpeg
# ---- pure functions
assert ytmeta.clean_channel("Daft Punk - Topic") == "Daft Punk" and ytmeta.clean_channel("AdeleVEVO") == "Adele" and ytmeta.clean_channel("Some Guy") == "Some Guy"
assert ytmeta.clean_song("Get Lucky (Official Video)") == "Get Lucky" and ytmeta.clean_song("Song [Lyrics] (HD)") == "Song"
i = ytmeta.tidy_info({"title": "Daft Punk - Get Lucky (Official Audio)", "uploader": "xx"}); assert (i["artist"], i["track"]) == ("Daft Punk", "Get Lucky"), i
i = ytmeta.tidy_info({"title": "Minecraft let's play", "channel": "Bob - Topic"}); assert i["artist"] == "Bob" and i["track"] == "Minecraft let's play"
i = ytmeta.tidy_info({"title": "A - B", "uploader": "Chan"}, guess=False); assert i["artist"] == "Chan" and i["track"] == "A - B"
i = ytmeta.tidy_info({"title": "X - Y", "artist": "Real Artist", "track": "Real Track", "album": "Alb"}); assert (i["artist"], i["track"], i["album"]) == ("Real Artist", "Real Track", "Alb")
i = ytmeta.tidy_info({"title": "Song", "uploader": "U", "playlist_title": "My Album", "playlist_index": 3}); assert i["album"] == "My Album" and i["track_number"] == 3
# ---- square crop
d = Path(tempfile.mkdtemp()); p = d / "t.jpg"; Image.new("RGB", (320, 180), "red").save(p)
assert ytmeta.crop_square(p) and Image.open(p).size == (180, 180) and not ytmeta.crop_square(p)
# ---- the real chain through yt-dlp + ffmpeg, from a local web server
ff = find_ffmpeg(); print("ffmpeg", ff)
src = d / "song.mp3"
subprocess.run([ff, "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-q:a", "5", str(src)], capture_output=True, check=True)
thumb = d / "thumb.jpg"; Image.new("RGB", (640, 360), (200, 30, 90)).save(thumb)
webp = d / "thumb.webp"; Image.open(thumb).save(webp, "WEBP")
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=str(d), **k)
    def log_message(self, *a): pass
srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
import yt_dlp
from yt_dlp.postprocessor.common import PostProcessor
from toolbox_app.tools.youtube import YouTubeTool
class Fake(PostProcessor):               # pretend the page told us what YouTube would
    def run(self, info):
        info.update({"title": "The Band - Great Song (Official Video)", "uploader": "TheBandVEVO", "upload_date": "20240315",
                     "description": "hello", "thumbnails": [{"url": f"{base}/thumb.webp", "id": "0"}]})
        return [], info
def run(fmt_details, outdir):
    opts = YouTubeTool.build_opts(types_self, "mp3", "192 kbps (recommended)", False, outdir, ff, lambda d: None, None, fmt_details)
    opts["quiet"] = True
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.add_post_processor(Fake(ydl), when="pre_process")
        ytmeta.attach(ydl, guess=fmt_details.get("guess", True), tidy=fmt_details.get("meta", True),
                      square=fmt_details.get("cover", True) and fmt_details.get("square", True))
        return ydl.extract_info(f"{base}/song.mp3", download=True)
types_self = None
import mutagen
from mutagen.id3 import ID3
out = d / "out1"; out.mkdir()
run({}, out); files = list(out.glob("*.mp3")); print(files); assert len(files) == 1
tags = ID3(files[0]); print({k: str(v)[:40] for k, v in tags.items() if k != "APIC:Cover (front)"}.keys())
assert str(tags["TPE1"]) == "The Band", tags.get("TPE1"); assert str(tags["TIT2"]) == "Great Song", tags.get("TIT2")
assert "2024" in str(tags.get("TDRC", tags.get("TYER", ""))), [k for k in tags.keys()]
pics = tags.getall("APIC"); assert pics, "no cover embedded"
cover = Image.open(io.BytesIO(pics[0].data)); print("cover", cover.size, pics[0].mime); assert cover.size[0] == cover.size[1] == 360
assert not list(out.glob("*.jpg")) and not list(out.glob("*.webp")), list(out.iterdir())
# no cover, no square, metadata still
out2 = d / "out2"; out2.mkdir(); run({"cover": False}, out2); t2 = ID3(list(out2.glob("*.mp3"))[0]); assert str(t2["TPE1"]) == "The Band" and not t2.getall("APIC")
# cover but not square
out3 = d / "out3"; out3.mkdir(); run({"square": False}, out3); t3 = ID3(list(out3.glob("*.mp3"))[0]); c3 = Image.open(io.BytesIO(t3.getall("APIC")[0].data)); assert c3.size == (640, 360), c3.size
# details off: no artist from us, but still no crash
out4 = d / "out4"; out4.mkdir(); run({"meta": False, "cover": False}, out4); t4 = ID3(list(out4.glob("*.mp3"))[0]) if list(out4.glob("*.mp3")) else {}
assert "TPE1" not in t4, "details were off"
print("YT META OK")
# ---- MP4 gets the details too
vid = d / "clip.mp4"
subprocess.run([ff, "-y", "-f", "lavfi", "-i", "color=c=blue:s=160x90:d=1", "-f", "lavfi", "-i", "sine=frequency=330:duration=1", "-shortest",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(vid)], capture_output=True, check=True)
out5 = d / "out5"; out5.mkdir()
opts = YouTubeTool.build_opts(types_self, "mp4", "Best available", False, out5, ff, lambda d: None, None, {})
assert opts["postprocessors"] == [{"key": "FFmpegMetadata", "add_metadata": True}] and "writethumbnail" not in opts
opts["quiet"] = True
with yt_dlp.YoutubeDL(opts) as ydl:
    class Fake2(Fake):
        def run(self, info): info.update({"title": "Clip - Cool Video", "uploader": "ClipChannel", "upload_date": "20231001"}); return [], info
    ydl.add_post_processor(Fake2(ydl), when="pre_process"); ytmeta.attach(ydl)
    ydl.extract_info(f"{base}/clip.mp4", download=True)
mp4 = list(out5.glob("*.mp4"))[0]
probe = subprocess.run([ff, "-i", str(mp4)], capture_output=True, text=True).stderr
print([l.strip() for l in probe.splitlines() if "artist" in l or "title" in l or "date" in l])
assert "artist" in probe and "Clip" in probe and "title" in probe
from mutagen.mp4 import MP4
m = MP4(mp4); assert m["\xa9ART"] == ["Clip"] and m["\xa9nam"] == ["Cool Video"], dict(m)
print("MP4 META OK")
