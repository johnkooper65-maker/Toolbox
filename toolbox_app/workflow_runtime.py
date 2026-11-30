"""Runs published workflows in the background while Toolbox is open: a folder that gets a new file, a timer.

(The editor is tools/workflow.py; the engine - what the blocks do - is workflow_engine.py.) A published workflow
that is switched on is looked at every few seconds. Nothing runs by itself unless the person published it."""
import queue
import threading
import time

from toolbox_app import notify
from toolbox_app import workflow_engine as we
from toolbox_app.core import log_error

TICK_MS = 4000
LOG_KEEP = 40


class Runtime:
    run_func = staticmethod(we.run)                      # tests replace this

    def __init__(self, root, open_tool=None, tick_ms=TICK_MS):
        self.root = root
        self.open_tool = open_tool                       # fn(entry id, path), called on the main thread
        self.tick_ms = tick_ms
        self.running = False
        self.busy = False
        self.jobs = queue.Queue()
        self.results = queue.Queue()
        self.watches = {}                                # (workflow id, node id) -> (folder, pattern, Watch)
        self.timers = {}                                 # (workflow id, node id) -> time of the last start
        self.fired = {}                                  # (workflow id, node id) -> the day an "At a set time" start last ran
        self.listeners = []                              # fn(workflow id, info) on the main thread after a run
        self._timer = None

    # ---- start / stop
    def start(self):
        if self.running:
            return
        self.running = True
        self._schedule()

    def stop(self):
        self.running = False
        try:
            if self._timer:
                self.root.after_cancel(self._timer)
        except Exception:                                # noqa: BLE001
            pass
        self._timer = None

    def _schedule(self):
        try:
            self._timer = self.root.after(self.tick_ms, self._tick)
        except Exception:                                # noqa: BLE001
            self._timer = None

    def _tick(self):
        self._timer = None
        if not self.running:
            return
        try:
            self.check_now()
            self.drain()
        except Exception:                                # noqa: BLE001 - a hiccup must never stop the runtime
            log_error()
        self._schedule()

    # ---- looking for work
    def check_now(self, now=None):
        """Look at every published workflow; queue the ones that have something to do."""
        now = time.time() if now is None else now
        live, queued = set(), []
        for wf in we.load_all():
            if not (wf["published"] and wf["enabled"]):
                continue
            for node in wf["nodes"]:
                key = (wf["id"], node["id"])
                p = node["params"]
                if node["type"] == "watch":
                    folder, pattern = str(p.get("folder") or ""), str(p.get("pattern") or "*")
                    if not folder:
                        continue
                    live.add(key)
                    cur = self.watches.get(key)
                    if cur is None or cur[0] != folder or cur[1] != pattern:
                        cur = (folder, pattern, we.Watch(folder, pattern))
                        self.watches[key] = cur
                    ready = cur[2].poll()
                    if ready:
                        queued.append((wf, node["id"], ready, "a new file"))
                elif node["type"] == "every":
                    live.add(key)
                    mins = max(1.0, we.as_float(p.get("minutes"), 60))
                    last = self.timers.setdefault(key, now)
                    if now - last >= mins * 60:
                        self.timers[key] = now
                        queued.append((wf, node["id"], [], "the timer"))
                elif node["type"] == "at_time":
                    hm = we.parse_hhmm(p.get("time"))
                    if hm is None:
                        continue
                    live.add(key)
                    lt = time.localtime(now)
                    today = time.strftime("%Y-%m-%d", lt)
                    reached = (lt.tm_hour, lt.tm_min) >= hm
                    if key not in self.fired:                    # (a time that passed before Toolbox looked is not run late)
                        self.fired[key] = today if reached else ""
                    if reached and self.fired[key] != today and we.day_matches(p.get("days"), lt.tm_wday):
                        self.fired[key] = today
                        queued.append((wf, node["id"], [], "the set time"))
        for key in [k for k in self.watches if k not in live]:
            del self.watches[key]
        for key in [k for k in self.timers if k not in live]:
            del self.timers[key]
        for key in [k for k in self.fired if k not in live]:
            del self.fired[key]
        for job in queued:
            self.jobs.put(job)
        if queued:
            self._work()
        return len(queued)

    def _work(self):
        if self.busy:
            return
        self.busy = True
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        try:
            while True:
                try:
                    wf, nid, items, why = self.jobs.get_nowait()
                except queue.Empty:
                    break
                lines = []

                def log(text, lines=lines):
                    lines.append(text)
                hooks = {"notify": lambda t, b: notify.send(t, b),
                         "open_tool": lambda eid, path: self.results.put(("open", eid, path))}
                try:
                    res = self.run_func(wf, dry=False, log=log, hooks=hooks, start_node=nid, start_items=items)
                except Exception as exc:                 # noqa: BLE001
                    res = {"ok": False, "ran": 0, "errors": 1, "changes": 0, "files": 0, "seconds": 0.0}
                    lines.append(f"Problem: {exc}")
                info = {"when": time.time(), "ok": bool(res.get("ok")), "changes": res.get("changes", 0),
                        "files": res.get("files", 0), "by": why, "log": lines[-LOG_KEEP:]}
                self.results.put(("done", wf["id"], info))
        finally:
            self.busy = False

    def drain(self):
        """Main thread: store the results of finished runs and tell whoever listens."""
        n = 0
        while True:
            try:
                item = self.results.get_nowait()
            except queue.Empty:
                return n
            if item[0] == "open":
                try:
                    if self.open_tool:
                        self.open_tool(item[1], item[2])
                except Exception:                        # noqa: BLE001
                    log_error()
                continue
            _kind, wid, info = item
            we.save_run(wid, info)
            n += 1
            for fn in list(self.listeners):
                try:
                    fn(wid, info)
                except Exception:                        # noqa: BLE001
                    log_error()
