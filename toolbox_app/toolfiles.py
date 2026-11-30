"""Right-click > Toolbox > <tool> with many files selected.

Explorer starts one Toolbox per selected file (Windows allows up to 100 at once for a menu like this). The first one
collects the others - the same trick the quick viewer and "Archive with Toolbox" use - and then the tool opens once, with
every file in it:  main.py --tool "<tool id>" "<file>"  ->  main.py --tool "<tool id>" "<file 1>" "<file 2>" ..."""
import json
import os
import queue
import time
from pathlib import Path

IDLE = 1.6              # seconds without a new file before the group is complete (a slow PC starts them one by one)
FIRST_IDLE = 1.0        # ... but a single file doesn't wait that long: nobody else has shown up yet
MAX_WAIT = 60.0
STASH_PREFIX = "openfiles-"


def tool_args(argv):
    """(tool id, [full paths]) after '--tool', or (None, [])."""
    args = list(argv[1:])
    if "--tool" not in args:
        return None, []
    at = args.index("--tool")
    rest = args[at + 1:]
    if len(rest) < 2 or not rest[0]:
        return None, []
    paths = []
    for a in rest[1:]:
        if a.startswith("--"):                       # whatever flag follows is not a file
            break
        if a:
            paths.append(os.path.abspath(a))
    return rest[0], paths


def _lock_file(tool_id):
    from toolbox_app.core import DATA_DIR
    safe = "".join(c if c.isalnum() else "_" for c in tool_id)[:40]
    return Path(DATA_DIR) / f"toolfiles-{safe}.lock"


def collect(tool_id, path, lock_file=None, idle=IDLE, max_wait=MAX_WAIT, first_idle=None):
    """None when another Toolbox collected this file for us, else everything that was selected (nothing twice)."""
    from toolbox_app import viewer as V
    group = "tool:" + tool_id
    status, lock = V.claim_or_forward(path, group, lock_file=lock_file or _lock_file(tool_id))
    if status == "forwarded":
        return None
    paths = [path]
    if status == "primary":
        server = V.GroupServer(lock, group, lambda p: True)
        first_idle = min(idle, FIRST_IDLE) if first_idle is None else first_idle
        try:
            t0 = time.time()
            while True:
                time.sleep(0.1)
                while True:
                    try:
                        paths.append(server.inbox.get_nowait())
                    except queue.Empty:
                        break
                wait = idle if len(paths) > 1 else first_idle
                if time.time() - server.stamp > wait or time.time() - t0 > max_wait:
                    break
        finally:
            server.close()
    seen, out = set(), []
    for p in sorted(paths, key=lambda q: (os.path.dirname(q).lower(), os.path.basename(q).lower())):
        k = os.path.normcase(p)
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def prepare(argv, **kw):
    """Called first thing for '--tool': waits for the other files of the same selection and rewrites argv in place to
    carry all of them. False when this copy handed its file to another one and has nothing more to do."""
    tool_id, paths = tool_args(argv)
    if not tool_id or not paths:
        return True
    got = collect(tool_id, paths[0], **kw) if len(paths) == 1 else paths
    if got is None:
        return False
    at = argv.index("--tool")
    argv[at + 1:] = [tool_id] + got
    return True


# a long list does not fit in the little message one copy sends another: it travels in a small file
def stash(paths, folder=None):
    from toolbox_app.core import DATA_DIR
    folder = Path(folder or DATA_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{STASH_PREFIX}{time.time_ns()}.json"
    dest.write_text(json.dumps([str(p) for p in paths]), encoding="utf-8")
    return str(dest)


def unstash(file, folder=None):
    """The list a stash file holds (it is removed). Only files this module made, in Toolbox's own folder."""
    from toolbox_app.core import DATA_DIR
    p = Path(str(file).strip().strip('"'))
    base = Path(folder or DATA_DIR)
    try:
        ok = p.parent.resolve() == base.resolve() and p.name.startswith(STASH_PREFIX) and p.suffix == ".json"
    except OSError:
        ok = False
    if not ok:
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = []
    try:
        p.unlink()
    except OSError:
        pass
    return [x for x in data if isinstance(x, str)] if isinstance(data, list) else []
