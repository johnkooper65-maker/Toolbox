"""34.2: the useless button hints at secrets and at the testers menu."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import silly_engine as se, achievements as ach
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
check("hints exist for every secret", set(se.SECRET_HINTS) == set(ach.SECRET_IDS) and all(len(v) >= 3 for v in se.SECRET_HINTS.values()))
check("and a few for the testers window (the version number)", len(se.TESTER_HINTS) >= 3 and all("version" in h.lower() for h in se.TESTER_HINTS))
pool = se.hint_pool(())
check("nothing found: every secret and the testers are in the pool", len(pool) == sum(len(v) for v in se.SECRET_HINTS.values()) + len(se.TESTER_HINTS))
pool = se.hint_pool({"konami", "plus"})
texts = {t for t, w in pool}
check("found secrets drop out of the pool", not (set(se.SECRET_HINTS["konami"]) & texts) and not (set(se.SECRET_HINTS["plus"]) & texts) and set(se.SECRET_HINTS["matrix"]) <= texts)
allfound = set(ach.SECRET_IDS)
check("everything found: only testers + a 'found everything' line", {t for t, w in se.hint_pool(allfound)} == set(se.TESTER_HINTS) | set(se.ALL_FOUND_HINTS))
b = se.UselessButton(rng=random.Random(1)); seen = set(); last = None; rep = 0
for _ in range(300):
    h = b.hint(); seen.add(h); rep += (h == last); last = h
check("hints vary and never repeat back to back", len(seen) > 10 and rep == 0, (len(seen), rep))
n = sum(1 for _ in range(2000) if se.UselessButton(rng=random.Random(_)).maybe_hint() != "")
check("a small chance per press (about 7%)", 80 < n < 220, n)
check("a hint can come any time (testers are among them)", any(h in se.TESTER_HINTS for h in (b.hint() for _ in range(200))))
w = [b.hint({"pickaxe"}) for _ in range(600)]
secret_share = sum(1 for h in w if any(h in v for v in se.SECRET_HINTS.values())) / len(w)
check("unfound secrets are hinted at more often than the testers", 0.6 < secret_share < 0.97, secret_share)
check("no hint contains a full how-to for the cheat code or the hidden code word", all("CURS0R" not in h.upper() and "konami" not in h.lower() for v in se.SECRET_HINTS.values() for h in v))
# in the window
import tkinter as tk
from toolbox_app.tools import silly as sl
root = tk.Tk(); root.geometry("1000x800+0+0")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
T = tempfile.mkdtemp(); S = sl.SillyTool
S.data_dir = os.path.join(T, "silly"); S.fullscreen = False; S.temp_root = os.path.join(T, "tmp")
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
tool.open_app("useless"); app = tool.app; pump(.3)
app.logic.rng = type("R", (), {"random": lambda self: 0.0, "choices": random.Random(2).choices, "choice": random.Random(2).choice})()
app.logic.count = 1; app.dodges = 0
app.press(); pump(.2)
check("a press with nothing to say can show a hint", app.msg.cget("text") in {t for t, w in se.hint_pool(app.found_secrets())}, app.msg.cget("text"))
app.logic.hover_message = lambda: "plain"; app.hover_say(); pump(.1)
check("hovering can show a hint too", app.msg.cget("text") in {t for t, w in se.hint_pool(app.found_secrets())}, app.msg.cget("text"))
app.logic.rng = random.Random(1)
print("FAILS", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
