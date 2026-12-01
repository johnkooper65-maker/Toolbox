"""Loaded by every test process started by run_all.py (through PYTHONPATH).

The tests were written on Linux, where they take a picture of the screen with ImageMagick's `import` command. On the Windows
machine of the test run there is no such program: that is a missing tool of the test machine, not a fault of Toolbox, so
running it just reports "it did not work" instead of ending the test."""
import subprocess

_run = subprocess.run


def run(*args, **kwargs):
    cmd = args[0] if args else kwargs.get("args")
    try:
        return _run(*args, **kwargs)
    except FileNotFoundError:
        if isinstance(cmd, (list, tuple)) and cmd and str(cmd[0]) == "import":
            return subprocess.CompletedProcess(cmd, 1, b"", b"")
        raise


subprocess.run = run
