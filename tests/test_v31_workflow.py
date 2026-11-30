import os, sys, tempfile, time, base64, subprocess
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from PIL import Image
from toolbox_app import workflow_engine as we, workflow_runtime as wr, workflow_cli as cli, sched_engine as se
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
D = Path(tempfile.mkdtemp())
Image.new("RGB", (60, 40), (200, 30, 30)).save(D / "a.png")
(D / "msg.txt").write_text(base64.b64encode(b"hello workflow").decode())
subprocess.run(["ffmpeg", "-y", "-loglevel", "quiet", "-f", "lavfi", "-i", "testsrc=duration=3:size=160x90:rate=10", "-pix_fmt", "yuv420p", str(D / "v.mp4")], check=True)
def chain(*steps):
    wf = we.new_workflow("t")
    first = we.new_node("pick"); first["params"]["files"] = [str(D / n) for n in steps[0]]
    wf["nodes"].append(first); prev = first
    for bid, params in steps[1:]:
        n = we.new_node(bid); n["params"].update(params); wf["nodes"].append(n); we.add_edge(wf, prev["id"], "out", n["id"]); prev = n
    return wf
for b in ("convert", "compress", "upscale", "sheet", "decode", "at_time"):
    check("block exists: " + b, b in we.BLOCKS)
check("Tools category exists", any(c == "Tools" for c, _ in we.CATEGORIES))
out = D / "out"
# convert
logs = []
r = we.run(chain(["a.png"], ("convert", {"fmt": "jpg", "dest": str(out)})), log=logs.append)
check("convert png->jpg", r["ok"] and (out / "a.jpg").exists(), logs)
r = we.run(chain(["a.png"], ("convert", {"fmt": "mp4"})), log=logs.append)
check("impossible conversion is skipped, not a crash", r["ok"], logs[-3:])
r = we.run(chain(["a.png"], ("convert", {"fmt": "webp", "dest": str(out)})), dry=True, log=logs.append)
check("dry run converts nothing", not (out / "a.webp").exists() and r["ok"])
# compress
r = we.run(chain(["a.png"], ("compress", {"dest": str(out)})), log=logs.append)
check("compress picture", r["ok"] and any(p.name.startswith("a") for p in out.glob("*")) , sorted(x.name for x in out.glob("*")))
# upscale (classic: no engine here)
r = we.run(chain(["a.png"], ("upscale", {"scale": "2x", "dest": str(out), "ai": False})), log=logs.append)
check("upscale 2x", r["ok"] and (out / "a_x2.png").exists() and Image.open(out / "a_x2.png").size == (120, 80), logs[-3:])
# sheet
r = we.run(chain(["v.mp4"], ("sheet", {"count": 4, "dest": str(out)})), log=logs.append)
check("contact sheet", r["ok"] and (out / "v contact sheet.png").exists(), logs[-4:])
r = we.run(chain(["a.png"], ("sheet", {"dest": str(out)})), log=logs.append)
check("a picture is not a video", r["ok"] and not (out / "a contact sheet.png").exists())
# decode
r = we.run(chain(["msg.txt"], ("decode", {"cipher": "Base64", "mode": "Decode", "dest": str(out)})), log=logs.append)
check("decode base64", r["ok"] and (out / "msg (decoded).txt").read_text() == "hello workflow", logs[-3:])
r = we.run(chain(["msg.txt"], ("decode", {"cipher": "Caesar cipher", "mode": "Encode", "setting": "3", "dest": str(out)})), log=logs.append)
check("caesar with a setting", r["ok"] and (out / "msg (encoded).txt").exists())
# chained: convert then compress
r = we.run(chain(["a.png"], ("convert", {"fmt": "webp", "dest": str(out / "c")}), ("compress", {})), log=logs.append)
check("chain convert -> compress", r["ok"], logs[-4:])
# cancel in the middle
import threading
ev = threading.Event(); ev.set()
r = we.run(chain(["a.png"], ("convert", {"fmt": "bmp", "dest": str(out / "z")})), cancel=ev)
check("stop button works", r.get("stopped") and not (out / "z").exists())
# problems check
bad = we.new_workflow("x"); n = we.new_node("convert"); n["params"]["fmt"] = ""; bad["nodes"] += [we.new_node("start"), n]
check("convert needs a format", any("Convert to" in t for _i, t in we.problems(bad)))
# at_time
wf = we.new_workflow("timer"); n = we.new_node("at_time"); n["params"].update({"time": "03:00", "days": "Weekdays"}); wf["nodes"].append(n)
wf["published"] = True; we.save_one(wf)
class Root: pass
rt = wr.Runtime(Root(), tick_ms=10**9)
got = []
rt.jobs.put = lambda job: got.append(job)
rt._work = lambda: None
def at(y, mo, d, h, mi): return time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))
mon = (2026, 11, 30)   # a Monday
check("not fired before the time", rt.check_now(at(*mon, 2, 59)) == 0)
check("fires at the time", rt.check_now(at(*mon, 3, 0)) == 1)
check("only once a day", rt.check_now(at(*mon, 3, 1)) == 0 and rt.check_now(at(*mon, 23, 0)) == 0)
check("again the next day", rt.check_now(at(2026, 12, 1, 3, 0)) == 1)
check("not on a Saturday (weekdays only)", rt.check_now(at(2026, 12, 5, 3, 0)) == 0)
rt2 = wr.Runtime(Root(), tick_ms=10**9); rt2.jobs.put = lambda job: None; rt2._work = lambda: None
check("no catch-up for a time that passed before it was seen", rt2.check_now(at(*mon, 12, 0)) == 0)
check("summary", "03:00" in we.summary(n))
check("day_matches", we.day_matches("Monday", 0) and not we.day_matches("Monday", 1) and we.day_matches("Weekends", 6) and we.parse_hhmm("25:00") is None)
# CLI
wf2 = chain(["a.png"], ("convert", {"fmt": "bmp", "dest": str(D / "cli")})); wf2["name"] = "My night job"; we.save_one(wf2)
check("cli finds by name", cli.find("my night job")["id"] == wf2["id"])
check("cli argv", cli.workflow_arg(["x", "--workflow", "My night job"]) == "My night job" and cli.workflow_arg(["x"]) == "")
check("cli runs it", cli.run("My night job") == 0 and (D / "cli" / "a.bmp").exists())
check("cli unknown", cli.run("nope") == 2)
check("last run stored", we.load_runs().get(wf2["id"], {}).get("by") == "the Event Scheduler")
t = se.template_by_id("workflow")
check("scheduler template", t is not None and "--workflow" in t["spec"]["args"] and "«" in t["spec"]["args"])
print("FAILS:", fails); sys.exit(1 if fails else 0)
