"""The job queue: one list of everything Toolbox is doing in the background (downloads, conversions, ...).

A tool that starts a long piece of work gives it to the queue (BaseTool.start_job). The queue runs a few at a time, keeps
the rest waiting (by priority), and remembers how each one ended. With "keep working when I close a tool" on (the default)
a job carries on after its tool's page was closed, so other tools can be used meanwhile. The Jobs window (jobs_window.py)
shows the list; this module has no window of its own and can be tested without one."""
import json
import os
import sys
import threading
import time
import traceback
import weakref

from toolbox_app import core

STATUS = ("queued", "active", "paused", "done", "failed", "cancelled")
LIVE = ("queued", "active", "paused")
FINISHED = ("done", "failed", "cancelled")
PRIORITIES = ("high", "normal", "low")
PRIORITY_RANK = {"high": 0, "normal": 1, "low": 2}
HISTORY_MAX = 200
LOG_MAX = 300
ERROR_MAX = 60
DEFAULT_PARALLEL = 2
MAX_PARALLEL = 4

_local = threading.local()


class Job:
    _next = 1

    def __init__(self, tool, title, run, cancel, owner=None, can_pause=False, result_path="", scale=100.0, priority="normal",
                 extra=(), private=False, quiet=False):
        self.id = Job._next
        Job._next += 1
        self.tool = tool
        self.title = (title or tool)[:160]
        self.run = run                                   # a function with no arguments: does the work (None after a restart)
        self.cancel = cancel                             # the tool's cancel Event: set = stop as soon as you can
        self.extra = tuple(extra)                        # more Events that stop it (the tool's own Cancel button)
        self.private = bool(private)                     # never written to disk (the 18+ tools)
        self.quiet = bool(quiet)                         # the one who started it says how it ended: no notification from the queue
        self._owner = weakref.ref(owner) if owner is not None else None
        self.can_pause = bool(can_pause)
        self.result_path = str(result_path or "")
        self.scale = float(scale)                        # progress messages are 0..scale
        self.priority = priority if priority in PRIORITY_RANK else "normal"
        self.status = "queued"
        self.progress = None                             # 0..100, or None when unknown
        self.message = ""
        self.error = ""                                  # what went wrong, in plain words
        self.errors = []
        self.log = []
        self.ok = 0
        self.fail = 0
        self.created = time.time()
        self.started = None
        self.finished = None
        self.pause_requested = False
        self.cancel_requested = False
        self.not_before = 0.0                            # a scheduled job waits in the queue until this time (0 = no wait)
        self.detached = False                            # its tool was closed while it was running
        self.tracked = False                             # a long-lasting activity (a share) that only shows in the list
        self.on_cancel = None                            # what a tracked job does when it is cancelled
        self.retried = False
        self.attempt = 1
        self._exc = None

    # ---- facts
    @property
    def live(self):
        return self.status in LIVE

    def owner_alive(self):
        o = self._owner() if self._owner is not None else None
        return bool(o is not None and getattr(o, "alive", False))

    @property
    def retryable(self):
        return self.status in ("failed", "cancelled") and self.run is not None and not self.retried

    def elapsed(self):
        if self.started is None:
            return 0.0
        return (self.finished or time.time()) - self.started

    def to_dict(self):
        return {"id": self.id, "tool": self.tool, "title": self.title, "status": self.status, "priority": self.priority,
                "progress": self.progress, "message": self.message, "error": self.error, "errors": self.errors[:ERROR_MAX],
                "log": self.log[-LOG_MAX:], "ok": self.ok, "fail": self.fail, "created": self.created, "started": self.started,
                "finished": self.finished, "result_path": self.result_path}

    @classmethod
    def from_dict(cls, d):
        j = cls(str(d.get("tool", "")), str(d.get("title", "")), None, threading.Event(), None, False, d.get("result_path", ""),
                100.0, d.get("priority", "normal"))
        j.id = int(d.get("id", j.id))
        j.status = d.get("status") if d.get("status") in FINISHED else "cancelled"
        for k in ("progress", "message", "error", "created", "started", "finished"):
            if k in d:
                setattr(j, k, d[k])
        j.errors = [str(x) for x in d.get("errors", [])][:ERROR_MAX] if isinstance(d.get("errors"), list) else []
        j.log = [str(x) for x in d.get("log", [])][-LOG_MAX:] if isinstance(d.get("log"), list) else []
        j.ok, j.fail = int(d.get("ok", 0) or 0), int(d.get("fail", 0) or 0)
        return j


class JobQueue:
    def __init__(self, store_path=None, parallel=None, settings=None, notifier=None, boot_time=None):
        self.lock = threading.RLock()
        self.jobs = []
        self.store_path = store_path
        self._parallel = parallel
        self.settings = settings or _Settings()
        self.notifier = notifier or _notify
        self.boot_time = boot_time or _boot_time
        self.version = 0                                  # goes up on every change (the window redraws when it moves)
        self._loaded = False

    # ---- settings
    def parallel(self):
        if self._parallel is not None:
            return max(1, min(MAX_PARALLEL, int(self._parallel)))
        try:
            return max(1, min(MAX_PARALLEL, int(self.settings.get("jobs_parallel", DEFAULT_PARALLEL))))
        except (TypeError, ValueError):
            return DEFAULT_PARALLEL

    def keep_running(self):
        return bool(self.settings.get("jobs_keep_running", True))

    def _bump(self):
        self.version += 1

    # ---- making jobs
    def submit(self, tool, title, run, cancel, owner=None, can_pause=False, result_path="", scale=100.0, priority="normal",
               extra=(), private=False, start_at=None, quiet=False):
        self.load()
        job = Job(tool, title, run, cancel, owner, can_pause, result_path, scale, priority, extra, private, quiet)
        wait = (float(start_at) - time.time()) if start_at else 0.0
        if wait > 0:
            job.not_before = float(start_at)
            job.message = "Starts at " + time.strftime("%H:%M" if wait < 86400 else "%a %H:%M", time.localtime(job.not_before))
        with self.lock:
            self.jobs.append(job)
            self._bump()
        if wait > 0:
            timer = threading.Timer(wait + 0.2, self._pump)
            timer.daemon = True
            timer.start()
            return job
        self._pump()
        if job.status == "queued" and owner is not None:
            ahead = sum(1 for j in self.jobs if j.status in ("active", "paused") or (j.status == "queued" and j.id < job.id))
            try:
                owner.q.put(("status", "Waiting in the job queue (%d ahead)..." % ahead))
            except Exception:  # noqa: BLE001
                pass
        return job

    def track(self, tool, title, on_cancel, result_path=""):
        """List something that goes on for a long time on its own (a shared folder) as a job. It never takes one of the
        parallel places, so real work isn't held up. Finish it with end_tracked()."""
        self.load()
        job = Job(tool, title, None, threading.Event(), None, False, result_path)
        job.tracked, job.on_cancel = True, on_cancel
        job.status, job.started = "active", time.time()
        with self.lock:
            self.jobs.append(job)
            self._bump()
        return job

    def end_tracked(self, job, status="done", message=""):
        with self.lock:
            if job.status not in LIVE:
                return
            job.status = status if status in FINISHED else "done"
            job.finished = time.time()
            job.progress = 100.0 if job.status == "done" else job.progress
            if message:
                job.message = message
            self._trim()
            self._bump()
        self.save()
        self._tell_automation(job)

    def _tell_automation(self, job):
        """The Automation Hub's "a tool finishes a job" trigger (private tools are never reported)."""
        if job.private or job.status not in ("done", "failed"):
            return
        try:
            from toolbox_app import automation
            automation.emit_tool_done(job.tool, job.title, job.status, job.result_path)
        except Exception:  # noqa: BLE001 - the hub must never break a job
            pass

    def _pump(self):
        """Start waiting jobs while there is room (high priority first, then the oldest)."""
        starts = []
        with self.lock:
            running = sum(1 for j in self.jobs if j.status in ("active", "paused") and not j.tracked)
            room = self.parallel() - running
            if room > 0:
                now = time.time()
                waiting = sorted((j for j in self.jobs if j.status == "queued" and j.not_before <= now),
                                 key=lambda j: (PRIORITY_RANK[j.priority], j.id))
                for j in waiting[:room]:
                    j.status = "active"
                    j.message = ""
                    j.started = time.time()
                    starts.append(j)
                if starts:
                    self._bump()
        for j in starts:
            threading.Thread(target=self._work, args=(j,), daemon=True).start()

    def _work(self, job):
        _local.job = job
        try:
            if job.cancel.is_set() or job.cancel_requested or any(e.is_set() for e in job.extra):
                job.cancel.set()
            else:
                job.run()
        except BaseException as e:  # noqa: BLE001 - whatever went wrong belongs in the job's details
            job._exc = e
            job.error = "%s: %s" % (e.__class__.__name__, e)
            job.log.append("".join(traceback.format_exception_only(type(e), e)).strip())
        finally:
            _local.job = None
            self._finish(job)

    def _finish(self, job):
        with self.lock:
            job.finished = time.time()
            if job.cancel_requested or ((job.cancel.is_set() or any(e.is_set() for e in job.extra)) and job._exc is None):
                job.status = "cancelled"
                job.message = "Cancelled."
            elif job._exc is not None:
                job.status = "failed"
            elif job.fail > 0 and job.ok == 0:
                job.status = "failed"
                job.error = job.error or ("Nothing worked. " + " / ".join(job.errors[:3]))
            elif job.errors and job.ok == 0 and job.fail == 0:
                job.status = "failed"
                job.error = job.error or " / ".join(job.errors[:3])
            else:
                job.status = "done"
                job.progress = 100.0
                if job.fail:
                    job.message = "%d done, %d failed." % (job.ok, job.fail)
                    job.error = " / ".join(job.errors[:ERROR_MAX])
            if job.status == "failed" and not job.error:
                job.error = "The job didn't finish and gave no reason."
            self._trim()
            self._bump()
        self.save()
        self._tell_automation(job)
        if not job.owner_alive() and not job.quiet:       # nobody is looking at the tool: say it in a notification
            self._announce(job)
        self._pump()

    def _announce(self, job):
        if job.status == "done":
            what = "finished"
        elif job.status == "failed":
            what = "failed"
        else:
            return
        try:
            self.notifier("Job %s" % what, "%s: %s" % (job.tool, job.title) + ("\n" + job.error[:150] if job.status == "failed" else ""))
        except Exception:  # noqa: BLE001
            pass

    def _trim(self):
        done = [j for j in self.jobs if j.status in FINISHED]
        extra = len(done) - HISTORY_MAX
        if extra > 0:
            for j in sorted(done, key=lambda j: j.finished or 0)[:extra]:
                self.jobs.remove(j)

    # ---- controls
    def cancel_job(self, job):
        callback = None
        with self.lock:
            if job.status == "queued":
                job.status = "cancelled"
                job.finished = time.time()
                job.message = "Cancelled."
                self._bump()
                self.save()
                return True
            if job.status in ("active", "paused") and job.tracked:
                job.cancel_requested = True
                callback = job.on_cancel
            elif job.status in ("active", "paused"):
                job.cancel_requested = True
                job.pause_requested = False
                job.cancel.set()
                for e in job.extra:
                    e.set()
                job.message = "Cancelling..."
                self._bump()
                return True
        if callback is not None:                          # (called outside the lock: it ends the job itself)
            try:
                callback()
            except Exception:  # noqa: BLE001
                pass
            self.end_tracked(job, "cancelled", "Stopped.")
            return True
        return False

    def pause(self, job):
        with self.lock:
            if job.can_pause and job.status == "active":
                job.pause_requested = True
                job.message = "Pausing..."
                self._bump()
                return True
        return False

    def resume(self, job):
        with self.lock:
            if job.status == "paused" or job.pause_requested:
                job.pause_requested = False
                if job.status == "paused":
                    job.status = "active"
                job.message = ""
                self._bump()
                return True
        return False

    def set_priority(self, job, priority):
        if priority not in PRIORITY_RANK:
            return False
        with self.lock:
            job.priority = priority
            self._bump()
        self._pump()
        return True

    def retry(self, job):
        """Run a failed or cancelled job again (as a new entry). Returns it, or None if it can't be."""
        if not job.retryable:
            return None
        with self.lock:
            job.retried = True
        job.cancel.clear()
        for e in job.extra:
            e.clear()
        owner = job._owner() if job._owner is not None else None
        new = self.submit(job.tool, job.title, job.run, job.cancel, owner, job.can_pause, job.result_path, job.scale, job.priority,
                          job.extra, job.private, quiet=job.quiet)
        new.attempt = job.attempt + 1
        self.save()
        return new

    def clear_finished(self, tool=None):
        with self.lock:
            keep = [j for j in self.jobs if not (j.status in FINISHED and (tool is None or j.tool == tool))]
            n = len(self.jobs) - len(keep)
            self.jobs = keep
            self._bump()
        self.save()
        return n

    def remove(self, job):
        with self.lock:
            if job.status in FINISHED and job in self.jobs:
                self.jobs.remove(job)
                self._bump()
                self.save()
                return True
        return False

    # ---- reading
    def snapshot(self, tool=None, statuses=None):
        with self.lock:
            return [j for j in self.jobs if (tool is None or j.tool == tool) and (statuses is None or j.status in statuses)]

    def counts(self, tool=None):
        out = {s: 0 for s in STATUS}
        with self.lock:
            for j in self.jobs:
                if tool is None or j.tool == tool:
                    out[j.status] += 1
        return out

    def tools(self):
        with self.lock:
            return sorted({j.tool for j in self.jobs})

    def live_count(self):
        with self.lock:
            return sum(1 for j in self.jobs if j.live)

    def live_for(self, owner):
        with self.lock:
            return [j for j in self.jobs if j.live and j._owner is not None and j._owner() is owner]

    # ---- a tool closes
    def tool_closing(self, owner):
        """A tool's page is being closed. True when its jobs should keep going (so the tool must not cancel them)."""
        jobs = self.live_for(owner)
        if not jobs:
            return False
        if not self.keep_running():
            return False
        first = False
        with self.lock:
            for j in jobs:
                if not j.detached:
                    j.detached = True
                    first = True
            self._bump()
        if first:
            self._first_notice(jobs[0])
        return True

    def _first_notice(self, job):
        if not self.settings.get("jobs_notify_first", True):
            return
        boot = float(self.boot_time())
        last = self.settings.get("jobs_notified_boot", 0) or 0
        if last and abs(boot - float(last)) < 15 * 60:    # the same start-up of the computer: already told
            return
        self.settings.set("jobs_notified_boot", boot)
        try:
            self.notifier("Still working in the background",
                          "%s keeps going after you closed the tool. You can use other tools meanwhile; "
                          "the Jobs window shows how it is doing." % job.tool)
        except Exception:  # noqa: BLE001
            pass

    def cancel_all(self):
        for j in self.snapshot(statuses=LIVE):
            self.cancel_job(j)

    # ---- remembering the finished ones
    def _path(self):
        if self.store_path is not None:
            return self.store_path
        try:
            return core.CONFIG_PATH.with_name("jobs.json")
        except Exception:  # noqa: BLE001
            return None

    def save(self):
        path = self._path()
        if path is None:
            return
        with self.lock:
            data = [j.to_dict() for j in self.jobs if j.status in FINISHED and not j.private][-HISTORY_MAX:]
        try:
            tmp = str(path) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"jobs": data}, f)
            os.replace(tmp, path)
        except OSError:
            pass

    def load(self):
        if self._loaded:
            return
        self._loaded = True
        path = self._path()
        if path is None:
            return
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f).get("jobs", [])
        except (OSError, ValueError, AttributeError):
            return
        with self.lock:
            for d in raw[-HISTORY_MAX:]:
                if isinstance(d, dict):
                    try:
                        j = Job.from_dict(d)
                    except (TypeError, ValueError):
                        continue
                    self.jobs.append(j)
            Job._next = max([Job._next] + [j.id + 1 for j in self.jobs])
            self._bump()


class _Settings:
    """The saved Settings (system.get_setting); tests pass a dict-like with get/set."""

    def get(self, key, default=None):
        from toolbox_app import system
        return system.get_setting(key, default)

    def set(self, key, value):
        from toolbox_app import system
        system.set_setting(key, value)


def _notify(title, body):
    from toolbox_app import notify
    notify.send(title, body)


def _boot_time():
    """When this computer started (seconds since 1970). Windows keeps its tick counter through Fast Startup, so a
    'shut down' that is really a hibernation may not count as a new start."""
    try:
        if sys.platform.startswith("win"):
            import ctypes
            ticks = ctypes.windll.kernel32.GetTickCount64() / 1000.0
            return time.time() - ticks
        with open("/proc/uptime") as f:
            return time.time() - float(f.read().split()[0])
    except Exception:  # noqa: BLE001
        return 0.0


# ================================================================ the queue everyone uses, and what a worker thread sees
QUEUE = JobQueue()


def current():
    """The job the calling thread is working on (None in any other thread)."""
    return getattr(_local, "job", None)


def report(progress=None, message=None):
    """For work that is not a tool's page (the tray's and the extension's downloads): say how far the calling job is. Does nothing
    in a thread that is not running a job. The Jobs window redraws when the queue's version moves."""
    job = current()
    if job is None:
        return
    with QUEUE.lock:
        changed = False
        if _num(progress):
            value = max(0.0, min(100.0, float(progress)))
            if job.progress is None or abs(value - job.progress) >= 1.0:
                job.progress, changed = value, True
        if message is not None and str(message)[:200] != job.message:
            job.message, changed = str(message)[:200], True
        if changed:
            QUEUE._bump()


def observe(msg):
    """Called by BaseTool.post from a job's thread: reads the tool's own progress messages into the job, and holds the
    thread here while the job is paused. Nothing happens in threads that aren't running a job."""
    job = current()
    if job is None or not msg:
        return
    try:
        _read(job, msg)
    except Exception:  # noqa: BLE001 - a message in an odd shape must never break the tool's work
        pass
    _checkpoint(job)


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _read(job, msg):
    kind = msg[0]
    if kind == "progress":
        if len(msg) >= 3 and _num(msg[1]) and _num(msg[2]) and msg[2] > 0:
            job.progress = max(0.0, min(100.0, 100.0 * msg[1] / msg[2]))
        elif len(msg) >= 2 and _num(msg[1]):
            job.progress = max(0.0, min(100.0, 100.0 * msg[1] / job.scale))
    elif kind == "status" and len(msg) >= 2:
        job.message = str(msg[1])[:200]
    elif kind == "log" and len(msg) >= 2:
        text = str(msg[1])
        job.log.append(text)
        del job.log[:-LOG_MAX]
        if text.startswith(("✗", "x ", "X ")) or "Failed:" in text[:12]:
            job.fail += 1
            job.errors.append(text.lstrip("✗xX ").strip()[:400])
            del job.errors[ERROR_MAX:]
        elif text.startswith("✓"):
            job.ok += 1
    elif kind == "finished":
        if len(msg) >= 3 and _num(msg[1]) and _num(msg[2]):
            job.ok, job.fail = max(job.ok, int(msg[1])), max(job.fail, int(msg[2]))
        if any(m is True for m in msg[1:]):                # the tools put "was it cancelled" in their finished message
            job.cancel_requested = True
        last = [m for m in msg[1:] if isinstance(m, str) and m and os.path.isdir(m)]
        if last and not job.result_path:
            job.result_path = last[-1]
    elif kind == "cancelled":
        job.cancel_requested = True
    elif kind in ("failed", "engine_fail", "error") and len(msg) >= 2:
        job.errors.append(str(msg[1])[:400])
        job.error = job.error or str(msg[1])[:400]


def _checkpoint(job):
    if not job.pause_requested or not job.can_pause:
        return
    with QUEUE.lock:
        if job.pause_requested and job.status == "active":
            job.status = "paused"
            job.message = "Paused."
            QUEUE._bump()
    while job.pause_requested and not job.cancel.is_set():
        time.sleep(0.15)
    with QUEUE.lock:
        if job.status == "paused":
            job.status = "active"
            QUEUE._bump()


def keeps_running(tool):
    """For a tool's go_back / destroy: True when live jobs of this tool must be left alone."""
    return QUEUE.tool_closing(tool)


def reveal(path):
    """Show where a result is: the folder (with a file selected on Windows when the result is a file)."""
    p = str(path or "")
    if not p:
        return False
    try:
        if os.path.isfile(p):
            if sys.platform.startswith("win"):
                import subprocess
                subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
                return True
            p = os.path.dirname(p)
        if os.path.isdir(p):
            core.open_folder(p)
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def short(text, n=60):
    text = " ".join(str(text).split())
    for p in ("https://", "http://", "www."):
        if text.lower().startswith(p):
            text = text[len(p):]
    return text if len(text) <= n else text[:n - 1] + "\u2026"


def title_for(verb, items):
    """'Download youtube.com/watch?v=x' or 'Download x.com/a (+2 more)' for the Jobs list."""
    items = list(items)
    if len(items) == 1:
        return "%s %s" % (verb, short(items[0]))
    return "%s %s (+%d more)" % (verb, short(items[0], 40), len(items) - 1)


class JobHost:
    """For a page that is not a BaseTool (a tab inside a tool) but starts work: needs self.q, self.cancel, self.alive."""
    JOB_TOOL = ""
    JOB_PRIVATE = False

    def start_job(self, title, target, *args, can_pause=False, result_path="", scale=100.0, extra=(), start_at=None):
        return QUEUE.submit(self.JOB_TOOL, title, lambda: target(*args), self.cancel, owner=self, can_pause=can_pause,
                            result_path=result_path, scale=scale, extra=extra, private=self.JOB_PRIVATE, start_at=start_at)

    def stop_work(self):
        if keeps_running(self):
            return
        self.cancel.set()
