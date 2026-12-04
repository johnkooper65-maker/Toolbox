"""Transcriber engine: subtitle text, clipping, splitting, the runner's output, a transcription with a fake speech engine,
installing the engine with fake downloads, links with a fake yt-dlp, and REAL ffmpeg for burning subtitles / trimming with them."""
import io, json, os, subprocess, sys, tempfile, zipfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from toolbox_app import transcribe_engine as tre, transcribe_setup as ts, rvc_setup as rs, trim_engine as te, core
from toolbox_app.transcribe_engine import Segment
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp())

# ------------------------------------------------ subtitle text
check("times: srt and vtt", tre.srt_time(3661.5) == "01:01:01,500" and tre.vtt_time(0.04) == "00:00:00.040" and tre.srt_time(-3) == "00:00:00,000")
segs = [Segment(0.0, 2.5, "Hello there."), Segment(2.5, 5.0, "  "), Segment(61.25, 63.0, "Line one\nline two")]
srt = tre.to_srt(segs)
check("srt: numbered, empty ones skipped", srt.startswith("1\n00:00:00,000 --> 00:00:02,500\nHello there.\n\n2\n00:01:01,250") and "  \n" not in srt, srt)
back = tre.parse_srt(srt)
check("srt: reads back what it wrote", [(round(s.start, 3), round(s.end, 3), s.text) for s in back] == [(0.0, 2.5, "Hello there."), (61.25, 63.0, "Line one\nline two")])
vtt = tre.to_vtt(segs)
check("vtt: header and dot times", vtt.startswith("WEBVTT\n\n00:00:00.000 --> 00:00:02.500\nHello there.") and "," not in vtt.split("\n", 1)[1].split("\n")[0])
check("vtt is read back too", len(tre.parse_srt(vtt)) == 2)
check("text: plain and with times", tre.to_text(segs) == "Hello there.\nLine one\nline two" and tre.to_text(segs, True).startswith("[00:00:00] Hello there."))
check("bom and Windows line ends are fine", len(tre.parse_srt("\ufeff" + srt.replace("\n", "\r\n"))) == 2)
for bad in ("", "hello", "1\n00:00:05,000 --> 00:00:01,000\nbackwards\n"):
    try: tre.parse_srt(bad); ok = False
    except tre.TranscribeError: ok = True
    check(f"not subtitles is refused: {bad[:12]!r}", ok)
clip = tre.clip_segments(back, 1.0, 62.0)
check("clip: outside dropped, overlap cut, times moved", [(round(s.start, 2), round(s.end, 2)) for s in clip] == [(0.0, 1.5), (60.25, 61.0)], [(s.start, s.end) for s in clip])
long = [Segment(0, 20, "This is a rather long sentence that goes on and on without any end in sight. And here is a second sentence, which is also fairly long to read at once on a screen.")]
sp = tre.split_long(long)
check("split: several shorter ones that cover the same time", len(sp) >= 2 and all(len(s.text) <= 90 for s in sp) and abs(sp[0].start) < 1e-6 and abs(sp[-1].end - 20) < 1e-6 and all(abs(a.end - b.start) < 1e-6 for a, b in zip(sp, sp[1:])), [s.text for s in sp])
check("split: short ones stay as they are", tre.split_long([Segment(0, 2, "Hi  there")]) == [Segment(0, 2, "Hi there")])
check("duration", tre.duration_of(segs) == 63.0 and tre.duration_of([]) == 0.0)

# ------------------------------------------------ the burn filter
check("filter path: Windows drive colon and odd characters escaped", tre.filter_path(r"C:\Users\Joe's\a,b[1].srt") == r"C\:/Users/Joe\'s/a\,b\[1\].srt", tre.filter_path(r"C:\Users\Joe's\a,b[1].srt"))
f = tre.subtitle_filter("subs.srt")
check("filter: subtitles with a style", f.startswith("subtitles='subs.srt':force_style='FontSize=22,") and "Outline=2" in f, f)
cmd = tre.burn_command("in.mp4", "subs.srt", "out.mp4", ffmpeg="ff")
check("burn command: video re-encoded, audio copied, faststart", cmd[0] == "ff" and "-vf" in cmd and "libx264" in cmd and cmd[cmd.index("-c:a") + 1] == "copy" and "+faststart" in cmd and cmd[-1] == "out.mp4")
check("burn command: no audio track", "-an" in tre.burn_command("in.mp4", "s.srt", "o.mp4", "ff", has_audio=False))

# ------------------------------------------------ runner output and errors
frac, status, err = tre.parse_runner_output(["STATUS Loading", "PROGRESS 0.25", "noise", "PROGRESS 0.5", "ERROR ValueError: x"])
check("runner output is understood", frac == 0.5 and status == "Loading" and err == "ValueError: x")
check("errors are explained", "internet" in tre.explain_error("ConnectionError: huggingface") and "disk space" in tre.explain_error("OSError: [Errno 28] No space left") and "memory" in tre.explain_error("MemoryError") and "could not be read" in tre.explain_error("av.error.InvalidDataError: Invalid data found when processing input") and tre.explain_error("zzz").startswith("Transcribing stopped"))
rp = tmp / "r.json"; rp.write_text(json.dumps({"language": "en", "duration": 4.0, "segments": [{"start": 0, "end": 1.5, "text": " Hi "}]}))
check("result file is read", tre.read_result(rp) == ("en", 4.0, [Segment(0.0, 1.5, "Hi")]))
rp.write_text("{not json")
try: tre.read_result(rp); ok = False
except tre.TranscribeError: ok = True
check("a broken result file is explained", ok)
compile(tre.RUNNER, "runner", "exec")
check("the runner program compiles and knows its options", all(w in tre.RUNNER for w in ("--selftest", "--prepare", "download_root", "vad_filter", "int8")))

# ------------------------------------------------ the setup: paths, install with fakes, models
base = Path(tempfile.mkdtemp()) / "transcriber"
ts.BASE_OVERRIDE = str(base); ts.PY_REL = "python.exe"; rs.PY_REL = "python.exe"
def zip_bytes(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files.items(): z.writestr(n, d)
    return b.getvalue()
nupkg = tmp / "py.nupkg"; nupkg.write_bytes(zip_bytes({"tools/python.exe": b"MZ", "tools/Lib/os.py": b"#", "python.nuspec": b"x"}))
check("not installed at first", not ts.is_installed() and ts.python_path() == base / "python" / "python.exe" and ts.models_dir() == base / "models")
env = ts.child_env()
check("private environment with its own HF cache", env["PYTHONNOUSERSITE"] == "1" and env["HF_HOME"] == str(base / "hf"))
log = {"cmds": [], "downloads": []}
def fake_download(url, dst, progress=None, cancelled=None, max_bytes=0, timeout=0):
    log["downloads"].append(url); dst = Path(dst); dst.parent.mkdir(parents=True, exist_ok=True)
    if progress: progress(10, 20)
    dst.write_bytes(nupkg.read_bytes()); return dst
state = {"pip_rc": 0, "pip_tail": [], "selftest": True, "model_ok": True}
def fake_run(cmd, on_line=None, cancelled=None, cwd=None, env=None, timeout=0):
    log["cmds"].append(cmd)
    if cancelled and cancelled(): raise rs.SetupError("Cancelled.")
    j = " ".join(map(str, cmd))
    if "sys.version_info" in j: return 0, ["3 11"]
    if j.endswith("pip --version"): return 0, ["pip 24"]
    if " install " in j:
        for line in ("Collecting faster-whisper", "Downloading ctranslate2-4.0-cp311-win_amd64.whl (30 MB)", "Installing collected packages: a"):
            if on_line: on_line(line)
        return state["pip_rc"], state["pip_tail"] or ["Successfully installed x"]
    if "--selftest" in j: return (0, ["SELFTEST-OK 1.0"]) if state["selftest"] else (1, ["ImportError: DLL load failed"])
    if "--prepare" in j:
        if not state["model_ok"]: return 1, ["ERROR ConnectionError: huggingface"]
        m = cmd[cmd.index("--model") + 1]
        snap = ts.models_dir() / f"models--Systran--faster-whisper-{m}" / "snapshots" / "abc"; snap.mkdir(parents=True, exist_ok=True); (snap / "model.bin").write_bytes(b"x")
        return 0, ["STATUS Loading", "MODEL-OK"]
    return 0, []
prog = []
ts.install_engine(lambda f, t: prog.append((f, t)), base=base, download=fake_download, run=fake_run, machine_ok=True)
check("install: Python from NuGet then one pip run for faster-whisper", log["downloads"] == [rs.NUGET_PYTHON] and len([c for c in log["cmds"] if "install" in c]) == 1 and "faster-whisper" in [c for c in log["cmds"] if "install" in c][0], log["cmds"])
check("install: finished (marker, runner, python) and progress went up to 1", ts.is_installed(base) and ts.runner_path(base).read_text() == tre.RUNNER and prog[-1][0] == 1.0 and max(f for f, _t in prog if f is not None) == 1.0)
check("install: progress texts name what is downloaded", any(t and "ctranslate2" in t for _f, t in prog))
state["selftest"] = False; ts.marker_path(base).unlink()
try: ts.install_engine(lambda f, t: None, base=base, download=fake_download, run=fake_run, machine_ok=True); ok = False
except rs.SetupError as e: ok = "does not start" in str(e)
check("install: an engine that does not start is explained and not marked", ok and not ts.is_installed(base))
state["selftest"] = True; state["pip_rc"] = 1; state["pip_tail"] = ["ERROR: No matching distribution found for x"]
try: ts.install_engine(lambda f, t: None, base=base, download=fake_download, run=fake_run, machine_ok=True); ok = False
except rs.SetupError as e: ok = "about 1 GB" not in str(e) and len(str(e)) > 10
check("install: a pip failure is explained", ok)
state["pip_rc"] = 0
try: ts.install_engine(lambda f, t: None, base=base, download=fake_download, run=fake_run, machine_ok=False); ok = False
except rs.SetupError as e: ok = "64-bit" in str(e)
check("install: 32-bit Windows is refused", ok)
try: ts.install_engine(lambda f, t: None, cancelled=lambda: True, base=base, download=fake_download, run=fake_run, machine_ok=True); ok = False
except rs.SetupError as e: ok = "Cancelled" in str(e)
check("install: can be cancelled", ok)
ts.install_engine(lambda f, t: None, base=base, download=fake_download, run=fake_run, machine_ok=True)
check("install again works (repair)", ts.is_installed(base))
check("no model yet", not ts.model_present("small", base) and ts.present_models(base) == [])
ts.prepare_model("small", lambda t: None, base=base, run=fake_run)
check("model download: present afterwards and listed", ts.model_present("small", base) and ts.present_models(base) == ["small"])
n = len(log["cmds"]); ts.prepare_model("small", lambda t: None, base=base, run=fake_run)
check("model already there: nothing is run", len(log["cmds"]) == n)
state["model_ok"] = False
try: ts.prepare_model("tiny", lambda t: None, base=base, run=fake_run); ok = False
except rs.SetupError as e: ok = "internet" in str(e)
check("model download failure: explained", ok)

# ------------------------------------------------ transcribing with a fake speech engine
media = tmp / "talk.mp3"; media.write_bytes(b"ID3" + b"\0" * 100)
calls = []
def run_ok(cmd, on_line=None, cancelled=None, env=None, cwd=None, timeout=0):
    calls.append(cmd)
    out = cmd[cmd.index("--out") + 1]
    for line in ("STATUS Listening...", "PROGRESS 0.5", "PROGRESS 0.99", "DONE"): on_line(line)
    Path(out).write_text(json.dumps({"language": "nl", "duration": 10.0, "segments": [{"start": 0, "end": 2, "text": "Hallo"}, {"start": 2, "end": 4, "text": "wereld"}]}))
    return 0, ["DONE"]
pr, st = [], []
lang, dur, got = tre.transcribe(media, base, model="small", language="nl", translate=True, progress=pr.append, run=run_ok, on_status=st.append)
c = calls[0]
check("transcribe: result is returned", lang == "nl" and dur == 10.0 and [s.text for s in got] == ["Hallo", "wereld"])
check("transcribe: command has model, models folder, language, task", c[0] == str(ts.python_path(base)) and c[c.index("--model") + 1] == "small" and c[c.index("--language") + 1] == "nl" and c[c.index("--task") + 1] == "translate" and c[c.index("--models") + 1] == str(ts.models_dir(base)))
check("transcribe: progress and status reported", pr == [0.5, 0.99] and st == ["Listening..."])
calls.clear(); tre.transcribe(media, base, run=run_ok)
check("transcribe: language left out when auto, task is transcribe", "--language" not in calls[0] and calls[0][calls[0].index("--task") + 1] == "transcribe")
def run_bad(cmd, on_line=None, **kw):
    on_line("ERROR ConnectionError: huggingface timed out"); return 1, []
for fn, frag in ((lambda: tre.transcribe(media, base, run=run_bad), "internet"), (lambda: tre.transcribe(tmp / "nope.mp3", base, run=run_ok), "could not be found"),
                 (lambda: tre.transcribe(media, tmp / "noengine", run=run_ok), "not installed")):
    try: fn(); ok = False
    except tre.TranscribeError as e: ok = frag in str(e)
    check(f"transcribe error: {frag}", ok)
def run_setuperr(cmd, **kw): raise rs.SetupError("A program could not be started (x).")
try: tre.transcribe(media, base, run=run_setuperr); ok = False
except tre.TranscribeError as e: ok = "could not be started" in str(e)
check("transcribe: a program that can't start is explained", ok)
check("transcribe: temporary result folders are cleaned", not [p for p in Path(tempfile.gettempdir()).glob("toolbox_tr_*") if (p / "result.json").exists()])

# ------------------------------------------------ links with a fake yt-dlp
class FakeYT:
    def __init__(self, o): self.o = o
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def extract_info(self, url, download=True):
        if "boom" in url: raise RuntimeError("Video unavailable")
        d = Path(self.o["outtmpl"]).parent; (d / "Title [x].webm").write_bytes(b"a"); self.o["progress_hooks"][0]({"status": "downloading", "downloaded_bytes": 5, "total_bytes": 10})
        return {"title": "The Title"}
    def prepare_filename(self, info): return str(Path(self.o["outtmpl"]).parent / "Title [x].webm")
class YTMod: YoutubeDL = FakeYT
got_prog = []
p, title = tre.fetch_audio("https://youtu.be/x", tmp / "dl", progress=got_prog.append, yt=YTMod, options={})
check("link: audio file and title come back", p.is_file() and title == "The Title" and got_prog == [0.5])
try: tre.fetch_audio("https://youtu.be/boom", tmp / "dl2", yt=YTMod, options={}); ok = False
except tre.TranscribeError as e: ok = bool(str(e))
check("link: yt-dlp errors are explained", ok)
check("links are recognised", tre.is_link(" https://youtu.be/x ") and not tre.is_link("C:\\a.mp4") and not tre.is_link(""))

# ------------------------------------------------ REAL ffmpeg: burning and trimming with subtitles
ff = core.find_ffmpeg()
check("this ffmpeg can draw subtitles", tre.burn_supported(ff))
vid = tmp / "clip.mp4"
subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x203040:s=320x240:d=6:r=15", "-f", "lavfi", "-i", "sine=f=440:d=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(vid)], check=True)
S = [Segment(0.5, 5.5, "SUBTITLE TEXT HERE")]
out = tmp / "burned.mp4"; pr = []
tre.burn(vid, tre.to_srt(S), out, 6.0, ff, progress=pr.append)
check("burn: a video came out with progress", out.is_file() and out.stat().st_size > 1000 and pr and pr[-1] == 1.0)
def frame(path, t):
    r = subprocess.run([ff, "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
    return r.stdout
a, b = frame(vid, 2.0), frame(out, 2.0)
check("burn: the picture at 2 s differs (text drawn), and at 0.1 s it does not", bool(a) and bool(b) and a != b and frame(vid, 0.1) == frame(out, 0.1))
check("burn: sound kept", b"Audio" in subprocess.run([ff, "-hide_banner", "-i", str(out)], capture_output=True, text=True).stderr.encode())
# a path that needs escaping everywhere: tricky folder name for the video; subtitles are always passed by a relative name
odd = tmp / "it's [odd], dir"; odd.mkdir(); vid2 = odd / "v.mp4"; vid2.write_bytes(vid.read_bytes())
out2 = odd / "o.mp4"; tre.burn(vid2, tre.to_srt(S), out2, 6.0, ff)
check("burn: works in a folder with quotes, commas and brackets", out2.is_file() and out2.stat().st_size > 1000)
try: tre.burn(vid, "not subtitles", tmp / "x.mp4", 6.0, ff); ok = False
except tre.TranscribeError: ok = True
check("burn: refuses text that is not subtitles", ok and not (tmp / "x.mp4").exists())
try: tre.burn(tmp / "missing.mp4", tre.to_srt(S), tmp / "y.mp4", 6.0, ff); ok = False
except tre.TranscribeError as e: ok = "ffmpeg" in str(e)
check("burn: ffmpeg errors are explained and no half file stays", ok and not (tmp / "y.mp4").exists())
flag = {"n": 0}
def cancelled():
    flag["n"] += 1; return flag["n"] > 2
try: tre.burn(vid, tre.to_srt(S), tmp / "c.mp4", 6.0, ff, cancelled=cancelled, progress=lambda f: None); ok = None
except tre.TranscribeError as e: ok = "Cancelled" in str(e)
check("burn: cancel stops it and removes the file", ok in (True, None) and not (tmp / "c.mp4").exists())

info = te.probe(str(vid))
all_subs = [Segment(0.5, 2.0, "early"), Segment(2.5, 4.5, "middle"), Segment(5.0, 5.9, "late")]
d1 = tmp / "t_file.mp4"
te.trim(info, 2.0, 5.0, d1, mode="fast", subs=all_subs, subs_mode="file")
sidecar = d1.with_suffix(".srt")
got = tre.parse_srt(sidecar.read_text(encoding="utf-8-sig"))
check("trim + file: a matching .srt next to the trimmed video, times moved", d1.is_file() and [(round(s.start, 2), round(s.end, 2), s.text) for s in got] == [(0.5, 2.5, "middle")], [(s.start, s.end, s.text) for s in got])
d2 = tmp / "t_burn.mp4"
te.trim(info, 0.0, 6.0, d2, mode="fast", subs=[Segment(0.5, 5.5, "BURNED IN")], subs_mode="burn")
check("trim + burn: forced exact (re-encoded) and no .srt written", d2.is_file() and not d2.with_suffix(".srt").exists() and frame(d2, 2.0) != frame(vid, 2.0))
cmd = te.build_command(info, 0, 6, tmp / "z.mp4", burn_subs=True)
check("trim command: burn adds the subtitles filter after the even-size filter", "subtitles='subs.srt'" in cmd[cmd.index("-vf") + 1] and cmd[cmd.index("-vf") + 1].startswith(te.EVEN + ","))
try: te.build_command(info, 0, 6, tmp / "z.gif", fmt="gif", burn_subs=True); ok = False
except te.TrimError: ok = True
check("trim: subtitles can't be drawn into a GIF", ok)
d3 = tmp / "plain.mp4"; te.trim(info, 1.0, 3.0, d3, mode="fast")
check("trim without subtitles is unchanged and writes no .srt", d3.is_file() and not d3.with_suffix(".srt").exists())
print("ALL OK" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
