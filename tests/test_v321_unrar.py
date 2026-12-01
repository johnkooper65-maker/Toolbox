import os
import sys, tempfile
from pathlib import Path
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import archive_engine as ae
root = Path(tempfile.mkdtemp())
assert ae.bundled_unrar(windows=True, roots=[root]) is None
(root / "vendor").mkdir(); (root / "vendor" / "UnRAR.exe").write_bytes(b"x")
assert ae.bundled_unrar(windows=True, roots=[root]) == str(root / "vendor" / "UnRAR.exe")
assert ae.bundled_unrar(windows=False, roots=[root]) is None          # never off Windows
# the real project ships it
real = Path("/home/claude/stage/toolbox/vendor/UnRAR.exe")
assert real.is_file() and real.stat().st_size > 400000
assert os.path.samefile(ae.bundled_unrar(windows=True), real)          # (the same file, whichever way the folder is spelled)
assert (real.parent / "UnRAR-license.txt").is_file()
print("unrar bundle ok")
