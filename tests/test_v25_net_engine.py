import sys, socket, threading, time, ipaddress, types
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import net_engine as ne
fails=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def err(f,*a,**k):
    try: f(*a,**k)
    except ne.NetError as e: return str(e)
    return None
S = types.SimpleNamespace
check("is_private", all(ne.is_private(x) for x in ("192.168.1.5", "10.0.0.1", "127.0.0.1", "169.254.1.1", "::1", "fe80::1%eth0", "0.0.0.0", "224.0.0.1")) and not ne.is_private("8.8.8.8") and not ne.is_private("2606:4700::1") and not ne.is_private("junk"))
# ---- psutil connections
class FakeProc:
    names = {100: "chrome.exe", 200: "svchost.exe"}
    def __init__(s, pid):
        if pid not in s.names and pid != 4: raise ProcessLookupError()
        s.pid = pid
    def name(s): return "System" if s.pid == 4 else s.names[s.pid]
conns = [S(fd=-1, family=socket.AF_INET, type=socket.SOCK_STREAM, laddr=("192.168.1.5", 50000), raddr=("142.250.1.1", 443), status="ESTABLISHED", pid=100),
         S(fd=-1, family=socket.AF_INET, type=socket.SOCK_STREAM, laddr=("0.0.0.0", 135), raddr=(), status="LISTEN", pid=200),
         S(fd=-1, family=socket.AF_INET6, type=socket.SOCK_DGRAM, laddr=("::", 5353), raddr=(), status="NONE", pid=999),
         S(fd=-1, family=socket.AF_INET, type=socket.SOCK_STREAM, laddr=("127.0.0.1", 8080), raddr=("127.0.0.1", 50001), status="TIME_WAIT", pid=0),
         S(fd=-1, family=socket.AF_INET, type=socket.SOCK_STREAM, laddr=("0.0.0.0", 445), raddr=(), status="LISTEN", pid=4),
         S(fd=-1, family=socket.AF_INET, type=socket.SOCK_DGRAM, laddr=("0.0.0.0", 1900), raddr=None, status="NONE", pid=None)]
ps = S(net_connections=lambda kind: conns, Process=FakeProc)
rows = ne.list_connections(ps)
check("six rows", len(rows) == 6)
r = rows[0]
check("tcp row", r == {"proto": "TCP", "laddr": "192.168.1.5", "lport": 50000, "raddr": "142.250.1.1", "rport": 443, "state": "ESTABLISHED", "pid": 100, "process": "chrome.exe"}, r)
check("listen row has no remote", rows[1]["raddr"] == "" and rows[1]["rport"] == 0 and rows[1]["state"] == "LISTEN")
check("udp row: state empty, unknown process named by pid", rows[2]["proto"] == "UDP" and rows[2]["state"] == "" and rows[2]["process"] == "(pid 999)")
check("pid 0 and None have a friendly name", rows[3]["process"] == "(no program)" and rows[5]["process"] == "(no program)" and rows[5]["pid"] == 0)
check("pid 4 is System", rows[4]["process"] == "System")
class Denied(Exception): pass
Denied.__name__ = "AccessDenied"
def deny(kind): raise Denied()
check("access denied explained", "administrator" in (err(ne.list_connections, S(net_connections=deny, Process=FakeProc)) or ""))
def boom(kind): raise OSError("x")
check("other failure explained", "could not be read" in (err(ne.list_connections, S(net_connections=boom, Process=FakeProc)) or ""))
# ---- netstat fallback
NETSTAT = """
Active Connections

  Proto  Local Address          Foreign Address        State           PID
  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING       1180
  TCP    192.168.1.5:50000      142.250.1.1:443        ESTABLISHED     100
  TCP    [::]:445               [::]:0                 LISTENING       4
  TCP    [fe80::1%12]:49670     [fe80::2%12]:135       ESTABLISHED     777
  UDP    0.0.0.0:5353           *:*                                    1180
  UDP    [::]:123               *:*                                    2000
"""
TASKS = '"System Idle Process","0","Services","0","8 K"\n"chrome.exe","100","Console","1","200,000 K"\n"svchost.exe","1180","Services","0","9 K"\n'
nr = ne.parse_netstat(NETSTAT, ne.parse_tasklist(TASKS))
check("netstat rows", len(nr) == 6 and nr[0]["state"] == "LISTENING" and nr[0]["raddr"] == "" and nr[0]["process"] == "svchost.exe")
check("netstat established", nr[1] == {"proto": "TCP", "laddr": "192.168.1.5", "lport": 50000, "raddr": "142.250.1.1", "rport": 443, "state": "ESTABLISHED", "pid": 100, "process": "chrome.exe"}, nr[1])
check("netstat ipv6 + system", nr[2]["laddr"] == "[::]" or nr[2]["laddr"] == "::" or nr[2]["laddr"].strip("[]") == "::", nr[2])
check("ipv6 with scope", nr[3]["laddr"] == "fe80::1%12" and nr[3]["rport"] == 135 and nr[3]["process"] == "(pid 777)", nr[3])
check("netstat udp", nr[4]["proto"] == "UDP" and nr[4]["state"] == "" and nr[4]["lport"] == 5353 and nr[4]["raddr"] == "")
check("pid 4 named", nr[2]["process"] == "System")
check("tasklist parse", ne.parse_tasklist(TASKS) == {0: "System Idle Process", 100: "chrome.exe", 1180: "svchost.exe"})
class R: 
    def __init__(s, o): s.stdout = o
check("fallback runs both commands", len(ne.list_connections_netstat(run=lambda cmd, **k: R(NETSTAT if cmd[0] == "netstat" else TASKS))) == 6)
def noprog(cmd, **k): raise FileNotFoundError()
check("fallback failure", "could not be read" in (err(ne.list_connections_netstat, noprog) or ""))
# ---- filters, sorting
check("filter text on process/port", ne.matches(rows[0], "chrome 443") and not ne.matches(rows[0], "firefox") and ne.matches(rows[0], ""))
check("filter protocols", not ne.matches(rows[0], tcp=False) and ne.matches(rows[2], tcp=False) and not ne.matches(rows[2], udp=False))
check("hide listening/idle", not ne.matches(rows[1], hide_listening=True) and ne.matches(rows[0], hide_listening=True) and not ne.matches(rows[2], hide_listening=True))
check("hide local", ne.matches(rows[0], hide_local=True) and not ne.matches(rows[3], hide_local=True) and not ne.matches(rows[1], hide_local=True))
check("sort keys", sorted(rows, key=lambda r: ne.sort_key(r, "lport"))[0]["lport"] == 135 and sorted(["10.0.0.9", "10.0.0.10", "9.1.1.1"], key=lambda a: ne.sort_key({"x": a}, "x") if False else ne.sort_key({"laddr": a}, "laddr")) == ["9.1.1.1", "10.0.0.9", "10.0.0.10"]
      and ne.sort_key({"process": "Zed"}, "process") == ("zed",) and ne.sort_key({"raddr": ""}, "raddr")[0] == 1)
check("row ids differ", len({ne.row_id(r) for r in rows}) == len(rows))
import os
check("can_end", not ne.can_end(0) and not ne.can_end(4) and not ne.can_end(os.getpid()) and ne.can_end(100))
class Proc:
    log = []
    def __init__(s, pid): s.pid = pid; s.kind = {300: "ok", 301: "stubborn", 302: "gone", 303: "denied"}[pid]
    def terminate(s):
        Proc.log.append(("terminate", s.pid))
        if s.kind == "gone": raise type("NoSuchProcess", (Exception,), {})()
        if s.kind == "denied": raise type("AccessDenied", (Exception,), {})()
    def wait(s, t):
        if s.kind == "stubborn": raise TimeoutError()
    def kill(s): Proc.log.append(("kill", s.pid))
psx = S(Process=Proc)
check("end process", ne.end_process(300, psx) is True and Proc.log[-1] == ("terminate", 300))
check("stubborn is killed", ne.end_process(301, psx) is True and Proc.log[-1] == ("kill", 301))
check("already gone is fine", ne.end_process(302, psx) is False)
check("denied explained", "administrator" in (err(ne.end_process, 303, psx) or ""))
check("system refused", "can't be closed" in (err(ne.end_process, 4, psx) or "") and "can't be closed" in (err(ne.end_process, os.getpid(), psx) or ""))
# ---- devices
WIN_ARP = """
Interface: 192.168.1.5 --- 0x7
  Internet Address      Physical Address      Type
  192.168.1.1           aa-bb-cc-dd-ee-01     dynamic
  192.168.1.20          AA-BB-CC-DD-EE-14     dynamic
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
  239.255.255.250       01-00-5e-7f-ff-fa     static
  255.255.255.255       ff-ff-ff-ff-ff-ff     static
"""
check("parse windows arp", ne.parse_arp(WIN_ARP) == [("192.168.1.1", "aa:bb:cc:dd:ee:01"), ("192.168.1.20", "aa:bb:cc:dd:ee:14")], ne.parse_arp(WIN_ARP))
LIN_ARP = "? (192.168.1.7) at aa:bb:cc:dd:ee:07 [ether] on eth0\n? (192.168.1.8) at <incomplete> on eth0\nrouter (192.168.1.1) at aa:bb:cc:dd:ee:01 [ether] on eth0\n"
check("parse linux arp -a", ne.parse_arp(LIN_ARP) == [("192.168.1.7", "aa:bb:cc:dd:ee:07"), ("192.168.1.1", "aa:bb:cc:dd:ee:01")])
PROC_ARP = "IP address       HW type     Flags       HW address            Mask     Device\n192.168.1.9      0x1         0x2         aa:bb:cc:dd:ee:09     *        eth0\n192.168.1.10     0x1         0x0         00:00:00:00:00:00     *        eth0\n"
check("parse /proc/net/arp", ne.parse_arp(PROC_ARP) == [("192.168.1.9", "aa:bb:cc:dd:ee:09")])
check("duplicates dropped", len(ne.parse_arp(WIN_ARP + WIN_ARP)) == 2)
class Addr: 
    def __init__(s, fam, a, m=None): s.family = fam; s.address = a; s.netmask = m
AF_LINK = -1000
ps2 = S(net_if_addrs=lambda: {"Ethernet": [Addr(socket.AF_INET, "192.168.1.5", "255.255.255.0"), Addr(AF_LINK, "AA-BB-CC-00-00-05")], "Lo": [Addr(socket.AF_INET, "127.0.0.1", "255.0.0.0")]}, AF_LINK=AF_LINK)
ip, net = ne.local_network(ps2, probe=lambda: "192.168.1.5")
check("local network from adapter mask", ip == "192.168.1.5" and str(net) == "192.168.1.0/24")
ip, net = ne.local_network(None, probe=lambda: "192.168.1.5") if False else ne.local_network(S(net_if_addrs=lambda: {}), probe=lambda: "10.1.2.3")
check("default /24 when mask unknown", str(net) == "10.1.2.0/24")
ps3 = S(net_if_addrs=lambda: {"E": [Addr(socket.AF_INET, "10.20.30.40", "255.0.0.0")]})
check("huge network limited to 1024 addresses", str(ne.local_network(ps3, probe=lambda: "10.20.30.40")[1]) == "10.20.28.0/22")
check("no network", "not seem to be connected" in (err(ne.local_network, ps2, lambda: "") or ""))
check("own mac", ne.own_mac("192.168.1.5", ps2) == "aa:bb:cc:00:00:05" and ne.own_mac("1.2.3.4", ps2) == "")
# sweep
alive_set = {"192.168.1.1", "192.168.1.20", "192.168.1.7"}
prog = []
res = ne.ping_sweep((f"192.168.1.{i}" for i in range(1, 255)), ping=lambda ip: ip in alive_set, progress=lambda d, t: prog.append((d, t)))
check("sweep finds only live hosts, sorted numerically", res == ["192.168.1.1", "192.168.1.7", "192.168.1.20"] and prog[-1] == (254, 254))
ev = threading.Event(); ev.set()
check("sweep cancel", ne.ping_sweep(["192.168.1.1"] * 10, ping=lambda ip: True, cancel=ev) == [])
check("sweep survives a crashing ping", ne.ping_sweep(["192.168.1.1", "192.168.1.2"], ping=lambda ip: 1 / 0) == [])
check("sweep with no hosts", ne.ping_sweep([]) == [])
# ping_host
class PR:
    def __init__(s, rc, out): s.returncode = rc; s.stdout = out
check("ping_host windows ok", ne.ping_host("1.1.1.1", run=lambda c, **k: PR(0, "Reply from 1.1.1.1: bytes=32 time=1ms TTL=57"), platform="win32"))
check("ping_host windows unreachable (rc 0 but no TTL)", not ne.ping_host("1.1.1.1", run=lambda c, **k: PR(0, "Reply from 192.168.1.5: Destination host unreachable."), platform="win32"))
check("ping_host timeout", not ne.ping_host("1.1.1.1", run=lambda c, **k: PR(1, "Request timed out."), platform="win32"))
cmds = []
ne.ping_host("1.1.1.1", run=lambda c, **k: (cmds.append(c), PR(0, "ttl=1"))[1], platform="linux")
check("linux ping command", cmds[0][:3] == ["ping", "-c", "1"])
def oserr(c, **k): raise OSError()
check("ping_host missing ping", not ne.ping_host("1.1.1.1", run=oserr))
# names
names = {"192.168.1.1": "router.lan", "192.168.1.7": "192.168.1.7"}
def resolver(ip):
    if ip == "192.168.1.20": time.sleep(5)
    if ip not in names: raise socket.herror()
    return names[ip]
t0 = time.time(); nm = ne.resolve_names(["192.168.1.1", "192.168.1.7", "192.168.1.9", "192.168.1.20"], resolver, timeout=1.0)
check("names: only real names; slow lookups given up on", nm == {"192.168.1.1": "router.lan"} and time.time() - t0 < 3, (nm, time.time() - t0))
# full scan
out = ne.find_devices(psutil_mod=ps2, ping=lambda ip: ip in alive_set, arp=lambda: [("192.168.1.1", "aa:bb:cc:dd:ee:01"), ("192.168.1.30", "aa:bb:cc:dd:ee:30"), ("10.9.9.9", "aa:aa:aa:aa:aa:aa")],
                      resolver=lambda ip: {"192.168.1.1": "router"}.get(ip) or (_ for _ in ()).throw(OSError()), probe=lambda: "192.168.1.5", hostname=lambda: "MYPC")
d = {x["ip"]: x for x in out["devices"]}
check("scan: network + me", out["network"] == "192.168.1.0/24" and out["me"] == "192.168.1.5")
check("scan: live hosts, arp-only host, not foreign subnets", set(d) == {"192.168.1.1", "192.168.1.5", "192.168.1.7", "192.168.1.20", "192.168.1.30"}, set(d))
check("scan: mac + host", d["192.168.1.1"]["mac"] == "aa:bb:cc:dd:ee:01" and d["192.168.1.1"]["host"] == "router" and d["192.168.1.7"]["mac"] == "" and d["192.168.1.7"]["host"] == "")
check("scan: this PC marked, with its own mac and name", d["192.168.1.5"]["you"] and d["192.168.1.5"]["mac"] == "aa:bb:cc:00:00:05" and d["192.168.1.5"]["host"] == "MYPC" and not d["192.168.1.1"]["you"])
check("scan: sorted by address", [x["ip"] for x in out["devices"]] == sorted(d, key=lambda s: ipaddress.ip_address(s)))
ev = threading.Event()
def cancelling_ping(ip): ev.set(); return False
check("scan cancel", "Stopped" in (err(ne.find_devices, cancel=ev, psutil_mod=ps2, ping=cancelling_ping, arp=lambda: [], probe=lambda: "192.168.1.5") or ""))
check("real probe returns a string", isinstance(ne._probe_ip(), str))
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
