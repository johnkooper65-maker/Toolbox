"""Opens Toolbox's windows, takes a picture of each and flags the ones that are mostly white (a dark-theme window
that Windows painted white, like the SQL table once was).

  python tests/window_shots.py                 all tools + the file viewers, pictures go to tests/shots/
  python tests/window_shots.py --strict        exit 1 when a window is flagged
Always writes tests/shots/report.json and, on GitHub, a summary. Needs a screen (Windows, or Xvfb on Linux).
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHOTS = HERE / "shots"
WHITE_LIMIT = 0.55                     # share of near-white pixels above which a window is flagged


def white_share(img):
    small = img.convert("RGB").resize((160, 100))
    raw = small.tobytes()
    px = [(raw[i], raw[i + 1], raw[i + 2]) for i in range(0, len(raw), 3)]
    return sum(1 for r, g, b in px if r >= 232 and g >= 232 and b >= 232) / len(px)


def grab(root, out):
    from PIL import ImageGrab
    root.update_idletasks()
    root.update()
    x, y, w, h = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()
    img = ImageGrab.grab(bbox=(x, y, x + max(w, 50), y + max(h, 50)))
    img.save(out)
    return white_share(img)


def pump(root, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            root.update()
        except Exception:                                          # noqa: BLE001
            return
        time.sleep(0.02)


# ---------------------------------------------------------------- one viewer window (own process)
def shoot_viewer(path, out):
    import tkinter as tk
    from toolbox_app import viewer
    result = {}

    def mainloop(self, n=0):
        pump(self, 2.5)
        result["white"] = grab(self, out)
        self.destroy()
    tk.Tk.mainloop = mainloop
    viewer.run(path)
    print(json.dumps(result))


# ---------------------------------------------------------------- every tool of the launcher (one process)
def shoot_tools(outdir):
    import tkinter as tk
    from tkinter import messagebox
    for name in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askquestion"):
        setattr(messagebox, name, lambda *a, **k: False)
    from toolbox_app import killswitch, launcher, registry, system
    killswitch.check_async = lambda *a, **k: None
    system.set_setting("intro", False)
    system.set_setting("theme", "dark")
    root = tk.Tk()
    root.geometry("1250x900+0+0")
    app = launcher.Launcher(root)
    pump(root, 1.0)
    out = {}
    for entry in registry.TOOLS:
        eid = entry.get("id", entry["name"])
        if entry.get("secret"):
            continue
        try:
            app.open_entry(entry)
            pump(root, 1.5)
            out[eid] = grab(root, str(SHOTS / ("tool_" + "".join(c if c.isalnum() else "_" for c in eid) + ".png")))
            app.show_menu()
            pump(root, 0.4)
        except Exception as e:                                     # noqa: BLE001
            out[eid] = "error: %s" % e
    print(json.dumps(out), flush=True)                             # (flush: os._exit would drop text still waiting in a pipe)
    os._exit(0)


def samples(folder):
    folder = Path(folder)
    db = folder / "sample.db"
    con = sqlite3.connect(db)
    con.execute("create table people (id integer primary key, name text, city text)")
    con.executemany("insert into people (name, city) values (?, ?)", [("Ann", "Oslo"), ("Bo", "Rome"), ("Cy", "Lima")] * 20)
    con.commit()
    con.close()
    (folder / "sample.sql").write_text("create table t (a integer, b text);\ninsert into t values (1, 'x'), (2, 'y');\n"
                                       "select * from t;\n", encoding="utf-8")
    (folder / "notes.txt").write_text("line one\nline two\n" * 40, encoding="utf-8")
    with zipfile.ZipFile(folder / "pack.zip", "w") as z:
        z.writestr("a.txt", "hello")
        z.writestr("dir/b.txt", "world")
    (folder / "cube.obj").write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nv 0 0 1\nv 1 0 1\nv 1 1 1\nv 0 1 1\n"
                                     "f 1 2 3 4\nf 5 6 7 8\nf 1 2 6 5\nf 2 3 7 6\nf 3 4 8 7\nf 4 1 5 8\n", encoding="utf-8")
    (folder / "data.bin").write_bytes(bytes(range(256)) * 8)
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (400, 300), (30, 60, 120))
    ImageDraw.Draw(img).ellipse((100, 60, 300, 240), fill=(240, 200, 40))
    img.save(folder / "pic.png")
    return [folder / n for n in ("sample.db", "sample.sql", "notes.txt", "pack.zip", "cube.obj", "data.bin", "pic.png")]


def child(args):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    env["HOME"] = env["USERPROFILE"] = tempfile.mkdtemp(prefix="tbshots_")
    return subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve())] + args, env=env, cwd=str(ROOT),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)


def main(argv):
    if argv[:1] == ["--viewer"]:
        return shoot_viewer(argv[1], argv[2])
    if argv[:1] == ["--tools"]:
        return shoot_tools(argv[1])
    SHOTS.mkdir(exist_ok=True)
    report = {}
    tmp = tempfile.mkdtemp(prefix="tbsamples_")
    for path in samples(tmp):
        out = SHOTS / ("viewer_" + path.name.replace(".", "_") + ".png")
        r = child(["--viewer", str(path), str(out)])
        try:
            report["viewer: " + path.name] = json.loads(r.stdout.strip().splitlines()[-1])["white"]
        except Exception:                                          # noqa: BLE001
            report["viewer: " + path.name] = "error: " + (r.stderr.strip().splitlines() or ["no output"])[-1]
    r = child(["--tools", str(SHOTS)])
    try:
        for k, v in json.loads(r.stdout.strip().splitlines()[-1]).items():
            report["tool: " + k] = v
    except Exception:                                              # noqa: BLE001
        report["tools"] = (f"error: exit {r.returncode}; last output: " + " | ".join(r.stdout.strip().splitlines()[-2:])[-200:]
                           + "; last error lines: " + " | ".join(r.stderr.strip().splitlines()[-3:])[-300:])
    flagged = {k: v for k, v in report.items() if isinstance(v, float) and v > WHITE_LIMIT}
    errors = {k: v for k, v in report.items() if isinstance(v, str)}
    (SHOTS / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    lines = [f"## Window pictures: {len(report) - len(flagged) - len(errors)} look fine, {len(flagged)} mostly white, "
             f"{len(errors)} could not be opened", ""]
    for k, v in sorted(flagged.items()):
        lines.append(f"- **{k}** is {v:.0%} white")
    for k, v in sorted(errors.items()):
        lines.append(f"- {k}: {v}")
    text = "\n".join(lines)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n")
    return 1 if ("--strict" in argv and flagged) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
