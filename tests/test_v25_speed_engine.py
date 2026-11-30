import os, sys, threading, time, http.server, socketserver
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import speedtest_engine as se
fails=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(f" {x}" if x and not c else ""))
    if not c: fails.append(n)

check("convert Mbps", se.convert(80) == 80.0 and se.convert(80, "MB/s") == 10.0 and se.convert(None) is None)
check("fmt", se.fmt(8, "MB/s") == "1.0" and se.fmt(123.4) == "123" and se.fmt(5.55) in ("5.5", "5.6") and se.fmt(None) == "-")
check("rate words", "Slow" in se.rate(1) and "Very fast" in se.rate(900) and se.rate(None) == "")

# ---- a local server that behaves like Cloudflare's /__down and /__up
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.startswith("/__down"):
            n = int(self.path.split("bytes=")[1])
            self.send_response(200); self.send_header("Content-Length", str(n)); self.end_headers()
            sent = 0
            try:
                while sent < n:
                    k = min(65536, n - sent); self.wfile.write(b"x" * k); sent += k
            except Exception: pass
        else:
            self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers()
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); left = n
        try:
            while left > 0:
                d = self.rfile.read(min(65536, left))
                if not d: break
                left -= len(d)
        except Exception: pass
        self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
class S(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True
srv = S(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
events = []
prog = lambda p, f, m: events.append((p, f, m))
r = se.run_cloudflare(prog, threading.Event(), base=base, seconds=1.2, streams=2, down_bytes=4_000_000, up_bytes=2_000_000)
check("cloudflare result", r["provider"] == "Cloudflare" and r["download_mbps"] > 1 and r["upload_mbps"] > 1 and r["ping"] >= 0, r)
phases = [e[0] for e in events]
check("phases come in order", phases.index("server") < phases.index("ping") < phases.index("download") < phases.index("upload"))
check("live speed was reported", any(e[0] == "download" and e[2] for e in events) and any(e[0] == "upload" and e[2] for e in events))
check("fractions stay in 0..1", all(0 <= e[1] <= 1 for e in events))

# cancelling
ev = threading.Event(); threading.Timer(0.5, ev.set).start()
t0 = time.time()
try: se.run_cloudflare(prog, ev, base=base, seconds=10, streams=2, down_bytes=4_000_000, up_bytes=2_000_000); ok = False
except se.Cancelled: ok = True
check("cancel stops quickly", ok and time.time() - t0 < 4, time.time() - t0)

# unreachable server
try: se.run_cloudflare(prog, threading.Event(), base="http://127.0.0.1:1", seconds=1); ok = False
except se.SpeedError as e: ok = "could not be reached" in str(e) and not isinstance(e, se.Cancelled)
check("unreachable gives a readable error", ok)

# ---- ookla via a fake module
class FakeResults:
    download = 94_000_000.0; upload = 21_000_000.0
    def dict(self): return {"ping": 12.5, "server": {"name": "Amsterdam", "country": "Netherlands", "sponsor": "Acme"}}
class FakeST:
    def __init__(self, secure=False, shutdown_event=None): self.results = FakeResults(); self.ev = shutdown_event; FakeST.secure = secure
    def get_servers(self): pass
    def get_best_server(self): return {"name": "Amsterdam"}
    def download(self, callback=None, threads=None):
        for i in range(4): callback(i, 4, end=True)
    def upload(self, callback=None, pre_allocate=True, threads=None):
        assert pre_allocate is False
        for i in range(4): callback(i, 4, end=True)
class FakeMod: Speedtest = FakeST
events.clear()
r = se.run_ookla(prog, threading.Event(), module=FakeMod)
check("ookla result", r["download_mbps"] == 94.0 and r["upload_mbps"] == 21.0 and r["ping"] == 12.5 and "Amsterdam" in r["server"] and r["sponsor"] == "Acme", r)
check("ookla uses https", FakeST.secure is True)
check("ookla progress", ("download", 0.5, None) in events and events[-1][0] == "upload")
class BrokenST(FakeST):
    def get_servers(self): raise OSError("no network")
class BrokenMod: Speedtest = BrokenST
try: se.run_ookla(prog, threading.Event(), module=BrokenMod); ok = False
except se.SpeedError as e: ok = "could not be reached" in str(e)
check("ookla failure becomes SpeedError", ok)
ev = threading.Event(); ev.set()
try: se.run_ookla(prog, ev, module=FakeMod); ok = False
except se.Cancelled: ok = True
check("ookla honours cancel", ok)

# ---- run() ordering
good = {"provider": "Ookla", "download_mbps": 1, "upload_mbps": 1}
def bad(p, c): raise se.SpeedError("nope")
def cf(p, c): return {"provider": "Cloudflare", "download_mbps": 2, "upload_mbps": 2}
check("run uses ookla first", se.run(prog, None, ookla=lambda p, c: dict(good), cloudflare=cf)["provider"] == "Ookla")
r = se.run(prog, None, ookla=bad, cloudflare=cf)
check("run falls back with a note", r["provider"] == "Cloudflare" and "Cloudflare" in r["note"])
def cancelled(p, c): raise se.Cancelled("Stopped.")
try: se.run(prog, None, ookla=cancelled, cloudflare=cf); ok = False
except se.Cancelled: ok = True
check("cancel is not retried", ok)
try: se.run(prog, None, ookla=bad, cloudflare=bad); ok = False
except se.SpeedError as e: ok = "nope" in str(e)
check("both failing is an error", ok)
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
