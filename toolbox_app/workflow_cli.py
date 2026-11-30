"""Runs one workflow without opening Toolbox: `Toolbox.exe --workflow "name"` (the Event Scheduler's "Run a workflow" task
starts it like this, so a workflow can run at 3am even when Toolbox is closed)."""
import sys

from toolbox_app import workflow_engine as we


def workflow_arg(argv):
    """The name or id after --workflow, or ''."""
    try:
        i = argv.index("--workflow")
    except ValueError:
        return ""
    return argv[i + 1].strip() if i + 1 < len(argv) else ""


def find(name, workflows=None):
    name = (name or "").strip().lower()
    for wf in (we.load_all() if workflows is None else workflows):
        if wf.get("id", "").lower() == name or wf.get("name", "").strip().lower() == name:
            return wf
    return None


def run(name, log=None):
    """Run the workflow called `name` (or with that id). Returns 0 when it worked, 1 when it had problems, 2 when it
    isn't there."""
    wf = find(name)
    if wf is None:
        return 2
    try:
        from toolbox_app import notify
        hooks = {"notify": lambda t, b: notify.send(t, b)}
    except Exception:                                                   # noqa: BLE001
        hooks = {}
    lines = []
    res = we.run(wf, dry=False, log=log or lines.append, hooks=hooks)
    import time
    we.save_run(wf["id"], {"when": time.time(), "ok": bool(res.get("ok")), "changes": res.get("changes", 0),
                           "files": res.get("files", 0), "by": "the Event Scheduler", "log": lines[-40:]})
    return 0 if res.get("ok") else 1


def main(argv=None):
    return run(workflow_arg(argv if argv is not None else sys.argv))
