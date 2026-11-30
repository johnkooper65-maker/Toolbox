"""Internet speed test.

Two ways to measure, tried in this order:
  1. Ookla's speedtest.net network (through the `speedtest-cli` package): ping, download and upload against the
     closest speedtest.net server.
  2. Cloudflare's speed test servers (speed.cloudflare.com), used when the first one cannot be reached.

`run(progress, cancel)` returns a result dict; `progress(phase, fraction, mbps)` is called while it works
(phase is "server", "ping", "download" or "upload"; fraction 0..1; mbps the current speed, or None if unknown).
"""
import threading
import time
import urllib.request

CF_BASE = "https://speed.cloudflare.com"
CF_DOWN_BYTES = 25_000_000          # per request
CF_UP_BYTES = 8_000_000
CF_STREAMS = 4
CF_SECONDS = 8.0                    # how long each direction is measured
UNITS = ("Mbps", "MB/s")


class SpeedError(Exception):
    """A readable reason a speed test could not be done."""


class Cancelled(SpeedError):
    pass


def convert(mbps, unit="Mbps"):
    """Megabits per second shown in `unit` (Mbps or MB/s)."""
    if mbps is None:
        return None
    return mbps / 8.0 if unit == "MB/s" else float(mbps)


def fmt(mbps, unit="Mbps"):
    v = convert(mbps, unit)
    if v is None:
        return "-"
    return f"{v:.1f}" if v < 100 else f"{v:.0f}"


def _check(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled("Stopped.")


# ------------------------------------------------------------------------------------------------ Ookla
def run_ookla(progress, cancel, module=None):
    """Ookla speedtest.net through the speedtest-cli package. `module` is the package (injected by tests)."""
    if module is None:
        try:
            import speedtest as module
        except ImportError as e:
            raise SpeedError("The speedtest.net component is not installed.") from e
    _check(cancel)
    shutdown = cancel if cancel is not None else threading.Event()
    try:
        progress("server", 0.0, None)
        st = module.Speedtest(secure=True, shutdown_event=shutdown)
        _check(cancel)
        st.get_servers()
        best = st.get_best_server()
        _check(cancel)
        progress("ping", 1.0, None)

        def cb_for(phase):
            def cb(i, total, start=False, end=False, **kw):
                if end and total:
                    progress(phase, min(1.0, (i + 1) / float(total)), None)
            return cb

        progress("download", 0.0, None)
        st.download(callback=cb_for("download"), threads=None)
        _check(cancel)
        down = st.results.download / 1e6
        progress("download", 1.0, down)
        progress("upload", 0.0, None)
        st.upload(callback=cb_for("upload"), pre_allocate=False, threads=None)
        _check(cancel)
        up = st.results.upload / 1e6
        progress("upload", 1.0, up)
        res = st.results.dict()
    except Cancelled:
        raise
    except SpeedError:
        raise
    except Exception as e:                                       # noqa: BLE001 - the package raises its own types
        if cancel is not None and cancel.is_set():
            raise Cancelled("Stopped.") from e
        raise SpeedError(f"speedtest.net could not be reached ({type(e).__name__}).") from e
    server = res.get("server") or best or {}
    return {"provider": "Ookla (speedtest.net)", "ping": float(res.get("ping") or 0.0), "jitter": None,
            "download_mbps": down, "upload_mbps": up,
            "server": f"{server.get('name', '')}, {server.get('country', '')}".strip(", "),
            "sponsor": server.get("sponsor", ""), "time": time.time()}


# ------------------------------------------------------------------------------------------------ Cloudflare
def _open(opener, req, timeout=15):
    return (opener or urllib.request.urlopen)(req, timeout=timeout)


def cf_latency(base, opener, cancel, tries=6):
    times = []
    for _ in range(tries):
        _check(cancel)
        t0 = time.perf_counter()
        try:
            with _open(opener, urllib.request.Request(f"{base}/__down?bytes=0", headers={"User-Agent": "Toolbox"})) as r:
                r.read()
        except Exception as e:                                   # noqa: BLE001
            raise SpeedError("The speed test server could not be reached. Check your internet connection.") from e
        times.append((time.perf_counter() - t0) * 1000.0)
    times.sort()
    best = times[:max(1, len(times) // 2)]                       # the lower half: ignore hiccups
    ping = sum(best) / len(best)
    jitter = sum(abs(a - b) for a, b in zip(times, times[1:])) / max(1, len(times) - 1)
    return ping, jitter


def _timed(workers, seconds, cancel, on_rate):
    """Run `workers` (callables taking (stop, add_bytes)) for `seconds`; returns the average Mbps."""
    stop = threading.Event()
    lock = threading.Lock()
    total = [0]
    errors = []

    def add(n):
        with lock:
            total[0] += n

    def wrap(fn):
        def go():
            try:
                fn(stop, add)
            except Exception as e:                               # noqa: BLE001
                errors.append(e)
        return go

    threads = [threading.Thread(target=wrap(w), daemon=True) for w in workers]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    last_t, last_b = t0, 0
    rate = 0.0
    try:
        while True:
            time.sleep(0.15)
            now = time.perf_counter()
            if cancel is not None and cancel.is_set():
                raise Cancelled("Stopped.")
            with lock:
                done = total[0]
            if now - last_t >= 0.3:
                inst = (done - last_b) * 8 / (now - last_t) / 1e6
                rate = inst if rate == 0 else rate * 0.5 + inst * 0.5     # smoothed, so the needle isn't jumpy
                last_t, last_b = now, done
                on_rate(min(1.0, (now - t0) / seconds), rate)
            if now - t0 >= seconds or not any(t.is_alive() for t in threads):
                break
    finally:
        stop.set()
    elapsed = max(1e-6, time.perf_counter() - t0)
    for t in threads:
        t.join(timeout=2)
    with lock:
        done = total[0]
    if done == 0:
        raise SpeedError("The speed test server did not send any data." if not errors else
                         "The speed test server could not be reached. Check your internet connection.")
    return done * 8 / elapsed / 1e6


def run_cloudflare(progress, cancel, base=CF_BASE, opener=None, seconds=CF_SECONDS, streams=CF_STREAMS,
                   down_bytes=CF_DOWN_BYTES, up_bytes=CF_UP_BYTES):
    progress("server", 0.0, None)
    ping, jitter = cf_latency(base, opener, cancel)
    progress("ping", 1.0, None)

    def downloader(stop, add):
        while not stop.is_set():
            req = urllib.request.Request(f"{base}/__down?bytes={down_bytes}", headers={"User-Agent": "Toolbox"})
            with _open(opener, req, timeout=15) as r:
                while not stop.is_set():
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    add(len(chunk))

    def uploader(stop, add):
        piece = b"\0" * 65536
        while not stop.is_set():
            sent = {"n": 0}

            class Body:                                           # streams the upload so progress is measured as it goes
                def __len__(self):
                    return up_bytes

                def read(self, n=-1):
                    if stop.is_set() or sent["n"] >= up_bytes:
                        return b""
                    n = 65536 if n is None or n < 0 else min(n, 65536)
                    n = min(n, up_bytes - sent["n"])
                    sent["n"] += n
                    add(n)
                    return piece[:n]

            req = urllib.request.Request(f"{base}/__up", data=Body(), method="POST",
                                         headers={"User-Agent": "Toolbox", "Content-Length": str(up_bytes),
                                                  "Content-Type": "application/octet-stream"})
            with _open(opener, req, timeout=30) as r:
                r.read()

    progress("download", 0.0, None)
    down = _timed([downloader] * streams, seconds, cancel,
                  lambda f, mbps: progress("download", f, mbps))
    progress("download", 1.0, down)
    progress("upload", 0.0, None)
    up = _timed([uploader] * max(1, streams // 2), seconds, cancel,
                lambda f, mbps: progress("upload", f, mbps))
    progress("upload", 1.0, up)
    return {"provider": "Cloudflare", "ping": ping, "jitter": jitter, "download_mbps": down, "upload_mbps": up,
            "server": "Cloudflare network", "sponsor": "", "time": time.time()}


# ------------------------------------------------------------------------------------------------ both
def run(progress, cancel, ookla=run_ookla, cloudflare=run_cloudflare):
    """Ookla first; Cloudflare if Ookla cannot be reached. A person pressing Stop is never retried."""
    try:
        return ookla(progress, cancel)
    except Cancelled:
        raise
    except SpeedError as first:
        try:
            result = cloudflare(progress, cancel)
        except Cancelled:
            raise
        except SpeedError as second:
            raise SpeedError(f"{second}") from first
        result["note"] = "speedtest.net was not reachable, so Cloudflare's servers were used."
        return result


def rate(mbps):
    """A plain-words verdict for a download speed."""
    if mbps is None:
        return ""
    if mbps < 5:
        return "Slow: fine for messages and light browsing."
    if mbps < 25:
        return "OK: browsing and HD video work."
    if mbps < 100:
        return "Good: 4K video and video calls are fine."
    if mbps < 500:
        return "Fast: several people can stream and download at once."
    return "Very fast."
