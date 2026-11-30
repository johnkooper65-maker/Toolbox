"""Small helper for make_installer.bat / build.bat so a rebuild skips work that is already done.

  deps   <requirements.txt> <stamp>            exit 0 = the libraries were installed for this exact Python already
  mark-deps <requirements.txt> <stamp>         remember that they are installed now
  fresh  <stamp> <output> <input> [<input>..]  exit 0 = <output> exists and none of the inputs changed since it was made
  mark   <stamp> <input> [<input>..]           remember the inputs as they are now

An "input" is a file or a folder (all .py/.txt/.bat/.ico/.json files inside are included).
Nothing here uses the network.
"""
import hashlib
import re
import sys
from importlib import metadata
from pathlib import Path

EXTS = {".py", ".txt", ".bat", ".ico", ".json", ".png"}


def digest(paths):
    h = hashlib.sha256()
    for raw in paths:
        p = Path(raw)
        files = sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in EXTS
                       and "__pycache__" not in f.parts) if p.is_dir() else [p]
        for f in files:
            h.update(str(f.name).encode())
            try:
                h.update(f.read_bytes())
            except OSError:
                h.update(b"?")
    return h.hexdigest()


def requirement_names(req_file):
    names = []
    for line in Path(req_file).read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line:
            names.append(re.split(r"[\[<>=!~; ]", line, 1)[0])
    return names


def deps_signature(req_file):
    return digest([req_file]) + "|" + sys.version.split()[0] + "|" + sys.executable


def deps_ok(req_file, stamp):
    s = Path(stamp)
    if not s.exists() or s.read_text(encoding="utf-8").strip() != deps_signature(req_file):
        return False
    for name in requirement_names(req_file):          # still really installed? (quick, local only)
        try:
            metadata.version(name)
        except metadata.PackageNotFoundError:
            return False
    return True


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "deps":
        return 0 if deps_ok(argv[2], argv[3]) else 1
    if cmd == "mark-deps":
        Path(argv[3]).parent.mkdir(parents=True, exist_ok=True)
        Path(argv[3]).write_text(deps_signature(argv[2]), encoding="utf-8")
        return 0
    if cmd == "fresh":
        stamp, out, inputs = Path(argv[2]), Path(argv[3]), argv[4:]
        ok = out.exists() and stamp.exists() and stamp.read_text(encoding="utf-8").strip() == digest(inputs)
        return 0 if ok else 1
    if cmd == "mark":
        Path(argv[2]).parent.mkdir(parents=True, exist_ok=True)
        Path(argv[2]).write_text(digest(argv[3:]), encoding="utf-8")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
