import sys, tempfile, json
from pathlib import Path
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import core
d = Path(tempfile.mkdtemp()); core.CONFIG_PATH = d / "config.json"
assert core.load_config() == {}
core.save_config({"a": 1}); core.save_config({"b": 2})
assert core.load_config() == {"a": 1, "b": 2}
assert json.loads((d / "config.json.bak").read_text()) == {"a": 1}          # the save before
(d / "config.json").write_text("{broken", encoding="utf-8")                  # damaged
assert core.load_config() == {"a": 1}                                        # recovered from the copy
core.save_config({"c": 3})
assert core.load_config() == {"a": 1, "c": 3}
assert not (d / "config.json.tmp").exists()
(d / "config.json").write_text("[1,2]", encoding="utf-8"); assert core.load_config() == {"a": 1}
print("ok")
