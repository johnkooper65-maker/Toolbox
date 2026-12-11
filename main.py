"""Toolbox - start here:  py main.py   (or build Toolbox.exe with build.bat)"""
import os
import sys

# Running from the source (not the .exe): Python's compiled copies of the files (__pycache__) go to a folder of their own in the user's
# profile, not next to the source. A version folder then stays as small as it was when it was made (it used to grow by thousands of
# files). Nothing is lost: Python rebuilds them when they are missing.
if not getattr(sys, "frozen", False) and not sys.dont_write_bytecode and not os.environ.get("PYTHONPYCACHEPREFIX") and not sys.pycache_prefix:
    try:
        _base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
        _prefix = os.path.join(_base, "Toolbox", "pycache")
        os.makedirs(_prefix, exist_ok=True)
        sys.pycache_prefix = _prefix
    except OSError:
        pass

if len(sys.argv) >= 3 and sys.argv[1] == "--toolbox-elevated-registry":
    # the windowless helper Toolbox starts when a registry change needs administrator permission
    from toolbox_app.registry_engine import elevated_main
    sys.exit(elevated_main(sys.argv[2]))

if len(sys.argv) >= 3 and sys.argv[1] == "--toolbox-elevated-cleanup":
    # the windowless helper Toolbox starts when the Cleanup tool is asked to clean "as administrator"
    from toolbox_app.cleanup_engine import elevated_main as _cleanup_main
    sys.exit(_cleanup_main(sys.argv[2]))

if "--view" in sys.argv:
    # the quick viewer (Toolbox is the default program for a picture / video / text file): no launcher behind it
    from toolbox_app import viewer
    _target = viewer.view_arg(sys.argv)
    if _target and os.path.isfile(_target):
        viewer.run(_target)
        sys.exit(0)

if "--compress" in sys.argv:
    # right-click > Compress with Toolbox: packs the selected files into an archive, no launcher behind it
    from toolbox_app import quickpack
    _fmt, _target = quickpack.compress_arg(sys.argv)
    if _fmt and _target:
        sys.exit(quickpack.run(_fmt, _target))

if "--workflow" in sys.argv:
    # the Event Scheduler's "Run a workflow" task: runs one workflow and quits, no launcher behind it
    from toolbox_app import workflow_cli
    if workflow_cli.workflow_arg(sys.argv):
        sys.exit(workflow_cli.main(sys.argv))

if "--tool" in sys.argv:
    # right-click > Toolbox > <tool> on many files: Explorer starts one Toolbox per file, the first one gathers the rest
    from toolbox_app import toolfiles
    if not toolfiles.prepare(sys.argv):
        sys.exit(0)

from toolbox_app.launcher import main

if __name__ == "__main__":
    main()
