import sys, time, threading
sys.path.insert(0, "/home/claude/stage/toolbox/installer"); sys.path.insert(0, "/home/claude/stage/toolbox")
import setup_app as sa
assert sa.acquire_uninstall_guard() is True
print("second while held ->", sa.acquire_uninstall_guard())   # same process bind fails -> False
assert sa.acquire_uninstall_guard() is False
# wait variant: released after 1 s, waiter gets it
threading.Timer(1.0, sa.release_uninstall_guard).start()
t0 = time.time(); ok = sa.acquire_uninstall_guard(wait=5); print("waited", round(time.time() - t0, 1), "->", ok); assert ok and 0.8 < time.time() - t0 < 3
# a held guard makes a 'second launch' give up after the wait
t0 = time.time(); ok2 = sa.acquire_uninstall_guard(wait=1.0); print("gave up ->", ok2, round(time.time() - t0, 1)); assert ok2 is False
sa.release_uninstall_guard(); sa.release_uninstall_guard()
# start_uninstall returns immediately (no dialog) when another is running
assert sa.acquire_uninstall_guard()
t0 = time.time(); sa.start_uninstall(); print("start_uninstall with guard held returned in", round(time.time() - t0, 2), "s")
sa.release_uninstall_guard(); print("GUARD OK")
