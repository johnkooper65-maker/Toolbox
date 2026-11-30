import os, sys, time, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ.pop("R34_API_KEY", None); os.environ.pop("R34_USER_ID", None)
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools import r34
from toolbox_app.tools.r34 import R34Tool
from toolbox_app.core import load_config

# the old built-in key must be gone from the source and from the requests
src = open(r34.__file__, encoding="utf-8").read()
assert "6988019" not in src
import re
assert not re.search(r"[0-9a-f]{32}", src)
p = r34.base_params("cat", 0, 1, True)
assert p["api_key"] == "" and p["user_id"] == ""
assert not r34.has_credentials()

# parsing
assert r34.parse_credentials("&api_key=abc123DEF&user_id=42") == ("42", "abc123DEF")
assert r34.parse_credentials("api_key=abc") == (None, "abc")
assert r34.parse_credentials("") == (None, None)
assert r34.explain_reply("Missing authentication. Go to rule34.xxx/...").startswith("The site did not accept")
assert r34.explain_reply("") == "empty response"

root = tk.Tk(); root.geometry("900x720+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
opened = []
r34.webbrowser.open = lambda u, *a, **k: opened.append(u)
tool = R34Tool(root, on_back=lambda: None); tool.pack(fill="both", expand=True); pump(.5)
assert tool.key_entry.cget("show") == "*"
assert "First fill in" in tool.log.get("1.0", "end")

# sending without a key is blocked with a message
tool.entry.insert(0, "cat"); tool.on_send(); pump(.2)
assert "need your Rule 34 user ID and API key" in tool.log.get("1.0", "end")
assert tool.state == "tags" and tool.entry.get() == "cat"

# link opens the key page
def labels(w):
    out = []
    for c in w.winfo_children():
        if isinstance(c, tk.Label): out.append(c)
        out += labels(c)
    return out
link = [l for l in labels(tool) if l.cget("text") == "Get a free key"][0]
link.event_generate("<Button-1>"); pump(.1)
assert opened == [r34.KEY_URL], opened

# pasting the whole line fills both boxes and saves them
tool.key_var.set("&api_key=deadbeef99&user_id=777"); pump(.2)
assert tool.key_var.get() == "deadbeef99" and tool.uid_var.get() == "777"
cfg = load_config(); assert cfg["r34_api_key"] == "deadbeef99" and cfg["r34_user_id"] == "777"
assert r34.has_credentials()
p = r34.base_params("cat", 0, 1, False)
assert p["api_key"] == "deadbeef99" and p["user_id"] == "777"

# typing by hand is saved too
tool.uid_var.set("  888 "); pump(.1); assert load_config()["r34_user_id"] == "888"

# with a key the search goes on
started = []
tool.spawn = lambda fn, *a: started.append((fn.__name__, a))
tool.on_send(); pump(.2)
assert started and started[0][0] == "count_worker" and started[0][1] == ("cat",)
tool.destroy(); pump(.1)

# a fresh tool shows the saved values
tool2 = R34Tool(root, on_back=lambda: None); tool2.pack(); pump(.3)
assert tool2.key_var.get() == "deadbeef99" and tool2.uid_var.get() == "888"
assert "First fill in" not in tool2.log.get("1.0", "end")
print("r34 key OK")
