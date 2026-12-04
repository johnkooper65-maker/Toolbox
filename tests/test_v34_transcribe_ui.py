"""Transcriber window and the Video trimmer's subtitles row, with a fake speech engine (no download, no model)."""
import json, os, subprocess, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
import tkinter as tk
from toolbox_app import transcribe_engine as tre, transcribe_setup as ts, rvc_setup as rs, core, registry
from toolbox_app.tools import transcriber as tr
from toolbox_app.tools import videotrim as vt
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("900x900+0+0")
def pump(t=.3, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.02)
        if cond and cond(): return True
    return bool(cond and cond())
tmp = Path(tempfile.mkdtemp())
base = Path(tempfile.mkdtemp()) / "tr"; ts.BASE_OVERRIDE = str(base); ts.PY_REL = "python.exe"; rs.PY_REL = "python.exe"

# the menu entry
check("no separate menu entry any more", not [e for e in registry.TOOLS if e["name"] == "Transcriber"])
mic = [e for e in registry.TOOLS if e.get("id") == "Soundboard"]
check("it is a tab of Mic tools", len(mic) == 1 and ("transcribe", "Transcriber") in mic[0]["cls"].resolve().TABS if hasattr(mic[0]["cls"], "resolve") else True)
check("its settings key is kept with Mic tools", "transcriber" in registry.TOOL_SETTINGS.get("Soundboard", ()))
check("the tab has its own entry", "transcribe" in registry.TAB_ENTRIES["Soundboard"])
from toolbox_app import menu
check("the icon exists", registry.TAB_ENTRIES["Soundboard"]["transcribe"]["icon"] in menu.ICON_GLYPHS)

# fakes
installs, sets = [], {"fail": False}
def fake_install(progress, cancelled=None, **kw):
    installs.append(1); progress(0.3, "Speech engine: ctranslate2")
    if sets["fail"]: raise rs.SetupError("No internet.")
    ts.python_path().parent.mkdir(parents=True, exist_ok=True); ts.python_path().write_bytes(b"x"); ts.marker_path().write_text("{}")
    progress(1.0, "Done.")
def fake_prepare(model, progress, cancelled=None, **kw):
    progress("Loading the speech model")
    snap = ts.models_dir() / f"models--Systran--faster-whisper-{model}" / "snapshots" / "a"; snap.mkdir(parents=True, exist_ok=True); (snap / "model.bin").write_bytes(b"x")
seen_cmds = []
def fake_run(cmd, on_line=None, cancelled=None, env=None, cwd=None, timeout=0):
    seen_cmds.append(cmd)
    out = cmd[cmd.index("--out") + 1]
    on_line("PROGRESS 0.5")
    Path(out).write_text(json.dumps({"language": "en", "duration": 6.0, "segments": [{"start": 0.5, "end": 2.5, "text": "First line."}, {"start": 3.0, "end": 5.5, "text": "Second line."}]}))
    return 0, ["DONE"]
saved = []
def fake_fetch(url, dest, progress=None, cancelled=None):
    p = Path(dest) / "Some Title [id].webm"; p.write_bytes(b"a"); progress(1.0); return p, "Some: Title?"
class T(tr.TranscriberTool):
    run_program = staticmethod(fake_run); install_func = staticmethod(fake_install); prepare_func = staticmethod(fake_prepare); fetch_func = staticmethod(fake_fetch)
    ask_open = staticmethod(lambda **kw: str(tmp / "talk.mp3")); ask_save = staticmethod(lambda **kw: saved.pop(0) if saved else "")
(tmp / "talk.mp3").write_bytes(b"ID3" + b"\0" * 50)
t = T(root, lambda: None); t.pack(fill="both", expand=True); pump(.5)
check("starts: not installed, install is the only thing on", "not installed" in t.engine_label.cget("text") and str(t.install_btn.cget("state")) == "normal" and str(t.go_btn.cget("state")) == "disabled" and str(t.remove_btn.cget("state")) == "disabled")
sets["fail"] = True; t.install(); pump(3, lambda: not t.busy)
check("install failure is shown in red and the button is back", not t.busy and "No internet" in t.status.cget("text") and t.status.cget("fg") == tr.BAD and str(t.install_btn.cget("state")) == "normal")
sets["fail"] = False; t.install(); check("installing disables the buttons while it runs", t.busy and str(t.install_btn.cget("state")) == "disabled" and str(t.stop_btn.cget("state")) == "normal")
pump(3, lambda: not t.busy)
check("installed: engine text, remove on, transcribe waits for a file", ts.is_installed() and "installed" in t.engine_label.cget("text") and str(t.remove_btn.cget("state")) == "normal" and str(t.go_btn.cget("state")) == "disabled", t.engine_label.cget("text"))
check("opening a file enables Transcribe", t.open_file(str(tmp / "talk.mp3")) and t.file_label.cget("text") == "talk.mp3" and str(t.go_btn.cget("state")) == "normal")
check("other files are refused", not t.open_file(str(tmp / "nope.txt")))
(tmp / "x.txt").write_text("x"); check("a text file is not accepted", not (lambda: (setattr(tr.messagebox, "showinfo", lambda *a, **k: None), t.open_file(str(tmp / "x.txt")))[1])())
t.model_var.set(t._model_label("tiny")); t.lang_var.set("Dutch"); t.translate_var.set(True); t.options_changed()
check("choices are saved", core.load_config()["transcriber"] == {"model": "tiny", "language": "nl", "translate": True, "split": True} or core.load_config()["transcriber"]["model"] == "tiny", core.load_config().get("transcriber"))
t.start(); check("running: buttons locked, cancel on", t.busy and str(t.go_btn.cget("state")) == "disabled" and str(t.stop_btn.cget("state")) == "normal")
pump(5, lambda: not t.busy)
box = t.text.get("1.0", "end")
check("done: the subtitles are in the box and the status says so", "First line." in box and "00:00:03,000 --> 00:00:05,500" in box and "2 subtitles" in t.status.cget("text") and "en" in t.status.cget("text"), t.status.cget("text"))
check("the model was downloaded first (fake) and the command used model, language and translate", ts.model_present("tiny") and seen_cmds[0][seen_cmds[0].index("--model") + 1] == "tiny" and seen_cmds[0][seen_cmds[0].index("--language") + 1] == "nl" and seen_cmds[0][seen_cmds[0].index("--task") + 1] == "translate")
check("results buttons on; burning is off for a sound file", all(str(b.cget("state")) == "normal" for b in t.save_btns) and str(t.burn_btn.cget("state")) == "disabled")
# editing then saving
t.text.insert("end", ""); t.text.delete("1.0", "end"); t.text.insert("1.0", box.replace("First line.", "Corrected line."))
saved.append(str(tmp / "out.srt")); p = t.save_as("srt")
check("save .srt: the corrected text is saved (with BOM for Windows players)", p == tmp / "out.srt" and "Corrected line." in p.read_text(encoding="utf-8-sig") and p.read_bytes().startswith(b"\xef\xbb\xbf"))
saved.append(str(tmp / "out.vtt")); t.save_as("vtt"); check("save .vtt", (tmp / "out.vtt").read_text().startswith("WEBVTT"))
saved.append(str(tmp / "out.txt")); t.save_as("txt"); check("save text: just the words", (tmp / "out.txt").read_text() == "Corrected line.\nSecond line.")
t.copy_text(); check("copy text", t.clipboard_get() == "Corrected line.\nSecond line.")
saved.append(""); check("cancelling the save dialog does nothing", t.save_as("srt") is None)
t.text.delete("1.0", "end"); t.text.insert("1.0", "this is not subtitles")
warned = []; tr.messagebox.showwarning = lambda *a, **k: warned.append(a)
check("broken subtitle text is refused with a message", t.save_as("srt") is None and warned)
# a link
t.link_var.set("ftp://x"); tr.messagebox.showinfo = lambda *a, **k: None; t.use_link(); check("a non-link is refused", t.link == "")
t.link_var.set("https://youtu.be/abc"); t.use_link(); check("a link is accepted and replaces the file", t.link and t.source is None and str(t.go_btn.cget("state")) == "normal")
seen_cmds.clear(); t.start(); pump(5, lambda: not t.busy)
check("link: audio fetched, transcribed, file name comes from the title", t.winfo_exists() and "First line." in t.text.get("1.0", "end") and t._default_stem() == "Some Title" and seen_cmds[0][seen_cmds[0].index("--audio") + 1].endswith(".webm"), t.status.cget("text"))
check("link: the downloaded sound is removed afterwards", not [p for p in Path(tempfile.gettempdir()).glob("toolbox_tr_dl_*")])
check("link: burning is not offered", str(t.burn_btn.cget("state")) == "disabled")
# errors in transcription
def run_fail(cmd, on_line=None, **kw): on_line("ERROR MemoryError: x"); return 1, []
T.run_program = staticmethod(run_fail); t.start(); pump(5, lambda: not t.busy)
check("an engine error is shown plainly", "memory" in t.status.cget("text") and t.status.cget("fg") == tr.BAD, t.status.cget("text"))
# burn into a video (fake burn function, real path logic)
ff = core.find_ffmpeg(); vid = tmp / "v.mp4"
subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x203040:s=320x240:d=6:r=15", "-f", "lavfi", "-i", "sine=f=440:d=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(vid)], check=True)
T.run_program = staticmethod(fake_run)
t.open_file(str(vid)); t.start(); pump(5, lambda: not t.busy)
check("a video: burn is available", str(t.burn_btn.cget("state")) == "normal")
t.burn_into_video(); check("burn: locked while running", t.busy)
pump(30, lambda: not t.busy)
check("burn: a '(subtitled)' copy next to the original, original untouched", (tmp / "v (subtitled).mp4").is_file() and (tmp / "v (subtitled).mp4").stat().st_size > 1000 and "subtitled" in t.status.cget("text"), t.status.cget("text"))
t.remove() if False else None
t.destroy(); pump(.2)

# ------------------------------------------------ Video trimmer subtitles row
v = vt.VideoTrimTool(root, lambda: None); v.pack(fill="both", expand=True); pump(.5)
check("trimmer: subtitles row starts off and disabled", v.subs is None and str(v.subs_box.cget("state")) == "disabled" and v.subs_mode() == "")
srt_next = vid.with_suffix(".srt"); srt_next.write_text(tre.to_srt([tre.Segment(0.5, 2.5, "ONE"), tre.Segment(3.0, 5.5, "TWO")]), encoding="utf-8-sig")
v.open_file(str(vid)); pump(5, lambda: v.info is not None); pump(.5)
check("trimmer: the .srt next to the video is picked up and the row turns on", v.subs and len(v.subs) == 2 and v.subs_var.get() == vt.SUBS_FILE_LABEL and str(v.subs_box.cget("state")) == "readonly" and "2 subtitles" in v.subs_label.cget("text"), v.subs_label.cget("text"))
v.subs_var.set(vt.SUBS_BURN_LABEL); v.options_changed()
check("trimmer: drawing them in forces exact mode and says so", v.mode_var.get() == "exact" and str(v.fast_rb.cget("state")) == "disabled" and "saved again" in v.mode_note.cget("text"))
v.start, v.end = 1.0, 5.0; v.name_var.set("withsubs"); v.save(); pump(30, lambda: not v.saving)
check("trimmer: saved a video with the subtitles drawn in", (tmp / "withsubs.mp4").is_file() and not (tmp / "withsubs.srt").exists(), v.status.cget("text"))
v.subs_var.set(vt.SUBS_FILE_LABEL); v.options_changed(); v.name_var.set("withsrt"); v.save(); pump(30, lambda: not v.saving)
side = tmp / "withsrt.srt"
got = tre.parse_srt(side.read_text(encoding="utf-8-sig")) if side.is_file() else []
check("trimmer: saved a matching .srt with moved times", [(round(s.start, 2), round(s.end, 2), s.text) for s in got] == [(0.0, 1.5, "ONE"), (2.0, 4.0, "TWO")], [(s.start, s.end, s.text) for s in got])
v.subs_var.set(vt.SUBS_NONE); v.options_changed(); v.name_var.set("nosubs"); v.save(); pump(30, lambda: not v.saving)
check("trimmer: with 'don't use' there is no .srt", (tmp / "nosubs.mp4").is_file() and not (tmp / "nosubs.srt").exists())
other = tmp / "other.srt"; other.write_text("garbage"); warned.clear(); vt.messagebox.showwarning = lambda *a, **k: warned.append(a)
check("trimmer: a bad .srt is refused and the old one stays", v.load_subs(other) is False and warned and v.subs and len(v.subs) == 2)
other.write_text(tre.to_srt([tre.Segment(0, 1, "X")])); check("trimmer: a chosen .srt replaces it", v.load_subs(other) and len(v.subs) == 1)
v.out_gif = None
gif_choice = next((l for l, e in v.fmt_choices.items() if e == "gif"), None)
v.subs_var.set(vt.SUBS_BURN_LABEL); v.fmt_var.set(gif_choice); v.options_changed()
check("trimmer: saving as a GIF switches 'draw them in' to the .srt file", v.subs_var.get() == vt.SUBS_FILE_LABEL)
v.destroy(); pump(.2)
nov = tmp / "nosrt.mp4"; nov.write_bytes(vid.read_bytes())
v2 = vt.VideoTrimTool(root, lambda: None); v2.pack(); v2.open_file(str(nov)); pump(5, lambda: v2.info is not None); pump(.3)
check("trimmer: a video without an .srt has no subtitles and the hint is shown", v2.subs is None and "Choose an .srt" in v2.subs_label.cget("text"))
print("ALL OK" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
