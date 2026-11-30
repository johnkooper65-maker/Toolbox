"""Network tools: every TCP/UDP connection with the program that owns it, and the devices on your local network.

Connections come from psutil (or `netstat -ano` when psutil is missing). Devices are found by pinging every address
of the local network and then reading the computer's ARP table, which lists the hardware address (MAC) of every
device that answered."""
import ipaddress
import ntpath
import os
import re
import socket
import subprocess
import sys
import threading

MAX_SCAN_HOSTS = 1024
PING_WORKERS = 64
NAME_TIMEOUT = 4.0
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LISTEN_STATES = ("LISTEN", "LISTENING", "NONE", "")


class NetError(Exception):
    pass


# ------------------------------------------------------------------------------------------------ connections
def is_private(ip):
    """True for addresses that stay inside your own network (and loopback)."""
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    return a.is_private or a.is_loopback or a.is_link_local or a.is_unspecified or a.is_multicast


def _addr(a):
    if not a:
        return "", 0
    try:
        return str(a[0]), int(a[1])
    except (IndexError, TypeError, ValueError):
        return "", 0


def process_name(psutil_mod, pid, cache):
    if pid in cache:
        return cache[pid]
    name = ""
    if pid in (0, None):
        name = "(no program)"
    else:
        try:
            name = psutil_mod.Process(pid).name()
        except Exception:                                        # noqa: BLE001 - gone, or access denied
            name = ""
        if not name and pid == 4:
            name = "System"
    cache[pid] = name or (f"(pid {pid})" if pid else "(no program)")
    return cache[pid]


def list_connections(psutil_mod=None):
    """[{proto, laddr, lport, raddr, rport, state, pid, process}] for every TCP/UDP connection, IPv4 and IPv6."""
    if psutil_mod is None:
        try:
            import psutil as psutil_mod
        except ImportError:
            return list_connections_netstat()
    try:
        raw = psutil_mod.net_connections(kind="inet")
    except Exception as e:                                       # noqa: BLE001
        if type(e).__name__ == "AccessDenied" or isinstance(e, PermissionError):
            raise NetError("Windows would not list the connections. Try running Toolbox as administrator.") from e
        raise NetError("The list of connections could not be read.") from e
    cache, out = {}, []
    for c in raw:
        proto = "TCP" if getattr(c, "type", None) == socket.SOCK_STREAM else "UDP"
        la, lp = _addr(c.laddr)
        ra, rp = _addr(c.raddr)
        state = (c.status or "").replace("NONE", "")
        if proto == "UDP" and not state:
            state = ""
        out.append({"proto": proto, "laddr": la, "lport": lp, "raddr": ra, "rport": rp, "state": state,
                    "pid": c.pid or 0, "process": process_name(psutil_mod, c.pid, cache)})
    return out


_NETSTAT = re.compile(r"^\s*(TCP|UDP)\s+(\S+)\s+(\S+)\s+(?:([A-Z_]+)\s+)?(\d+)\s*$")


def _split_addr(text):
    if text.startswith("["):
        host, _, port = text[1:].rpartition("]:")
    else:
        host, _, port = text.rpartition(":")
    try:
        return host, int(port) if port.isdigit() else 0
    except ValueError:
        return host, 0


def parse_netstat(text, names=None):
    """Rows from the output of `netstat -ano`; `names` maps pid -> program name."""
    names = names or {}
    out = []
    for line in text.splitlines():
        m = _NETSTAT.match(line)
        if not m:
            continue
        proto, local, remote, state, pid = m.groups()
        la, lp = _split_addr(local)
        ra, rp = _split_addr(remote)
        if ra in ("*", "0.0.0.0", "[::]", "::") and rp == 0:
            ra = ""
        pid = int(pid)
        out.append({"proto": proto, "laddr": la, "lport": lp, "raddr": ra, "rport": rp, "state": state or "",
                    "pid": pid, "process": names.get(pid) or ("System" if pid == 4 else f"(pid {pid})" if pid else "(no program)")})
    return out


def parse_tasklist(text):
    """pid -> name from `tasklist /fo csv /nh`."""
    out = {}
    for line in text.splitlines():
        m = re.match(r'^"([^"]*)","(\d+)"', line.strip())
        if m:
            out[int(m.group(2))] = m.group(1)
    return out


def list_connections_netstat(run=subprocess.run):
    try:
        ns = run(["netstat", "-ano"], capture_output=True, text=True, timeout=30, creationflags=_NO_WINDOW)
        tl = run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=30, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise NetError("The list of connections could not be read.") from e
    return parse_netstat(ns.stdout or "", parse_tasklist(tl.stdout or ""))


def sort_key(row, column):
    if column in ("pid", "lport", "rport"):
        return (row[column],)
    if column in ("laddr", "raddr"):
        try:
            return (0, ipaddress.ip_address(row[column].split("%")[0]).packed)
        except ValueError:
            return (1, row[column].lower().encode())
    return (str(row[column]).lower(),)


def row_id(row):
    return f"{row['proto']}|{row['laddr']}|{row['lport']}|{row['raddr']}|{row['rport']}|{row['pid']}"


def matches(row, text="", tcp=True, udp=True, hide_listening=False, hide_local=False):
    """Does a row pass the tool's filters?"""
    if row["proto"] == "TCP" and not tcp or row["proto"] == "UDP" and not udp:
        return False
    if hide_listening and (row["state"] in LISTEN_STATES and not row["raddr"]):
        return False
    if hide_local and (not row["raddr"] or is_private(row["raddr"])):
        return False
    t = text.strip().lower()
    if t:
        hay = " ".join(str(row[k]) for k in ("process", "pid", "proto", "laddr", "lport", "raddr", "rport", "state")).lower()
        return all(part in hay for part in t.split())
    return True


def can_end(pid):
    """Programs it is safe to offer to close: not the system, not Toolbox itself."""
    return bool(pid) and pid not in (0, 4) and pid != os.getpid()


def end_process(pid, psutil_mod=None):
    if not can_end(pid):
        raise NetError("That program can't be closed from here.")
    if psutil_mod is None:
        import psutil as psutil_mod
    try:
        p = psutil_mod.Process(pid)
        p.terminate()
        try:
            p.wait(3)
        except Exception:                                        # noqa: BLE001 - still running: force it
            p.kill()
    except Exception as e:                                       # noqa: BLE001
        kind = type(e).__name__
        if kind == "NoSuchProcess":
            return False
        if kind == "AccessDenied":
            raise NetError("Windows would not let Toolbox close that program. Try running Toolbox as administrator.") from e
        raise NetError("That program could not be closed.") from e
    return True


# ------------------------------------------------------------------------------------------------ watch list + firewall
RULE_PREFIX = "Toolbox block - "
MAX_WATCH = 50


def program_key(name):
    """How program names are compared: lower case, without a trailing .exe."""
    n = str(name or "").strip().lower()
    return n[:-4] if n.endswith(".exe") else n


def clean_watch(names):
    """The saved watch list as a tidy list of unique program names (keeps the first spelling), at most MAX_WATCH."""
    out, seen = [], set()
    for n in names if isinstance(names, (list, tuple)) else []:
        n = str(n or "").strip()
        k = program_key(n)
        if not k or k in seen or n.startswith("("):
            continue
        seen.add(k)
        out.append(n)
    return out[:MAX_WATCH]


def is_internet(row):
    """A connection that really talks to an address outside your own network."""
    return bool(row.get("raddr")) and not is_private(row["raddr"]) and row.get("state", "") not in ("LISTEN", "LISTENING")


def watched_rows(rows, watch):
    """The internet connections that belong to a program on the watch list."""
    keys = {program_key(n) for n in watch}
    return [r for r in rows if program_key(r.get("process")) in keys and is_internet(r)]


def watch_alerts(rows, watch, active):
    """Which watched programs just opened an internet connection.
    `active` is the set of program keys that already had one on the last look; it is updated in place so a program is
    announced once when it starts talking and again only after it has been quiet for a moment.
    Returns [(program name, first remote address, port)]."""
    now, first = set(), {}
    for r in watched_rows(rows, watch):
        k = program_key(r["process"])
        now.add(k)
        first.setdefault(k, r)
    fresh = [(first[k]["process"], first[k]["raddr"], first[k]["rport"]) for k in sorted(now - active)]
    active.clear()
    active.update(now)
    return fresh


def program_path(pid, psutil_mod=None):
    """Full path of the program a process was started from, or '' when Windows won't say."""
    if not pid:
        return ""
    try:
        if psutil_mod is None:
            import psutil as psutil_mod
        return psutil_mod.Process(pid).exe() or ""
    except Exception:                                            # noqa: BLE001 - gone, or access denied
        return ""


def rule_name(path):
    """Name of the firewall rule for a program: the file name plus a short code from the full path, so two programs
    with the same file name never share (or delete) each other's rule."""
    import hashlib
    code = hashlib.sha1(ntpath.normcase(str(path or "")).encode("utf-8", "replace")).hexdigest()[:8]
    return f"{RULE_PREFIX}{ntpath.basename(path or '')} ({code})"


SYSTEM_PROGRAMS = ("svchost.exe", "lsass.exe", "services.exe", "wininit.exe", "csrss.exe", "system", "smss.exe")


def can_block(path):
    """Only real program files can be blocked, never core parts of Windows or Toolbox itself."""
    p = str(path or "").strip()
    if not p or not p.lower().endswith(".exe"):
        return False
    if ntpath.basename(p).lower() in SYSTEM_PROGRAMS:
        return False
    try:
        mine = ntpath.normcase(ntpath.abspath(sys.executable)) if sys.platform == "win32" else sys.executable.lower()
        if (ntpath.normcase(p) if sys.platform == "win32" else p.lower()) == mine:
            return False
    except (OSError, ValueError):
        pass
    return True


def _ps_quote(text):
    return "'" + str(text).replace("'", "''") + "'"


def block_script(path):
    """PowerShell text that blocks a program in both directions (any existing Toolbox rule for it is replaced)."""
    name = rule_name(path)
    return (f"netsh advfirewall firewall delete rule name={_ps_quote(name)} | Out-Null; "
            + "".join(f"netsh advfirewall firewall add rule name={_ps_quote(name)} dir={d} action=block "
                      f"program={_ps_quote(path)} enable=yes profile=any | Out-Null; if ($LASTEXITCODE -ne 0) {{ exit 1 }}; "
                      for d in ("out", "in")) + "exit 0")


def unblock_script(path):
    return ("netsh advfirewall firewall delete rule name=" + _ps_quote(rule_name(path)) + " | Out-Null; exit 0")


def _powershell(script):
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script]


def _run_plain(argv):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=60, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise NetError("The Windows firewall could not be reached.") from e
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _run_elevated(argv):
    from toolbox_app import sched_engine
    try:
        return sched_engine.run_elevated(argv, wait=60)
    except sched_engine.Declined as e:
        raise NetError("Cancelled. Nothing was blocked.") from e
    except sched_engine.SchedError as e:
        raise NetError(str(e)) from e


def _firewall_change(script, as_admin, runner=None, elevator=None):
    """Run a firewall script. Without administrator permission, returns False when Windows says it is needed
    (the caller asks the person and calls again with as_admin=True)."""
    argv = _powershell(script)
    if as_admin:
        if (elevator or _run_elevated)(argv) != 0:
            raise NetError("Windows could not change the firewall, even with administrator permission.")
        return True
    code, text = (runner or _run_plain)(argv)
    if code == 0:
        return True
    low = text.lower()
    if "elevation" in low or "administrator" in low or "access is denied" in low or "access denied" in low:
        return False
    raise NetError("The Windows firewall refused the change.")


def block_program(path, as_admin=False, runner=None, elevator=None):
    if not can_block(path):
        raise NetError("That program can't be blocked from here.")
    return _firewall_change(block_script(path), as_admin, runner, elevator)


def unblock_program(path, as_admin=False, runner=None, elevator=None):
    return _firewall_change(unblock_script(path), as_admin, runner, elevator)


def is_blocked(path, runner=None):
    """True when a Toolbox block rule for this program exists."""
    code, text = (runner or _run_plain)(["netsh.exe", "advfirewall", "firewall", "show", "rule", "name=" + rule_name(path)])
    return code == 0 and "no rules match" not in text.lower() and "block" in text.lower()


# ------------------------------------------------------------------------------------------------ devices
def local_network(psutil_mod=None, probe=None):
    """(our IPv4 address, the network to scan). The network is the one our adapter is on, limited to 1024 addresses."""
    ip = (probe or _probe_ip)()
    if not ip:
        raise NetError("This computer does not seem to be connected to a network.")
    mask = None
    if psutil_mod is None:
        try:
            import psutil as psutil_mod
        except ImportError:
            psutil_mod = None
    if psutil_mod is not None:
        try:
            for _name, addrs in psutil_mod.net_if_addrs().items():
                for a in addrs:
                    if getattr(a, "family", None) == socket.AF_INET and a.address == ip and a.netmask:
                        mask = a.netmask
        except Exception:                                        # noqa: BLE001
            mask = None
    try:
        net = ipaddress.ip_network(f"{ip}/{mask or '255.255.255.0'}", strict=False)
    except ValueError:
        net = ipaddress.ip_network(f"{ip}/24", strict=False)
    if net.num_addresses > MAX_SCAN_HOSTS:                       # a big network: scan the 1024 addresses around us
        net = ipaddress.ip_network(f"{ip}/22", strict=False)
    return ip, net


def _probe_ip():
    """Our address on the network that reaches the internet (nothing is sent: a UDP socket is only 'connected')."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except OSError:
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
        except OSError:
            ip = ""
    finally:
        s.close()
    return "" if ip.startswith("127.") or ip == "0.0.0.0" else ip


def ping_host(ip, run=subprocess.run, platform=None):
    plat = platform or sys.platform
    cmd = ["ping", "-n", "1", "-w", "700", ip] if plat == "win32" else ["ping", "-c", "1", "-W", "1", ip]
    try:
        r = run(cmd, capture_output=True, text=True, timeout=5, creationflags=_NO_WINDOW if plat == "win32" else 0)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and "ttl=" in (r.stdout or "").lower()


def ping_sweep(hosts, ping=ping_host, cancel=None, progress=None, workers=PING_WORKERS):
    """Ping every host; returns the list that answered. progress(done, total) is called as it goes."""
    hosts = list(hosts)
    alive, done, lock = [], [0], threading.Lock()
    queue = list(reversed(hosts))

    def worker():
        while True:
            if cancel is not None and cancel.is_set():
                return
            with lock:
                if not queue:
                    return
                ip = queue.pop()
            ok = False
            try:
                ok = ping(ip)
            except Exception:                                    # noqa: BLE001
                ok = False
            with lock:
                done[0] += 1
                if ok:
                    alive.append(ip)
                n = done[0]
            if progress:
                progress(n, len(hosts))

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(max(1, min(workers, len(hosts) or 1)))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return sorted(alive, key=lambda s: ipaddress.ip_address(s))


_ARP = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})\)?\s+(?:\S+\s+)*?([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})\b")


def norm_mac(mac):
    return mac.replace("-", ":").lower()


def parse_arp(text):
    """[(ip, mac)] from `arp -a` (Windows) or `arp -n` (Linux). Incomplete entries and broadcast addresses are dropped."""
    out, seen = [], set()
    for line in text.splitlines():
        m = _ARP.search(line)
        if not m:
            continue
        ip, mac = m.group(1), norm_mac(m.group(2))
        if mac in ("ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00") or mac.startswith("01:00:5e") or mac.startswith("33:33"):
            continue
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if a.is_multicast or ip in seen:
            continue
        seen.add(ip)
        out.append((ip, mac))
    return out


def read_arp(run=subprocess.run):
    try:
        r = run(["arp", "-a"], capture_output=True, text=True, timeout=15, creationflags=_NO_WINDOW)
        text = r.stdout or ""
    except (OSError, subprocess.SubprocessError):
        text = ""
    if not parse_arp(text) and os.path.exists("/proc/net/arp"):
        try:
            with open("/proc/net/arp", encoding="utf-8") as f:
                text = f.read()
        except OSError:
            pass
    return parse_arp(text)


def resolve_names(ips, resolver=None, timeout=NAME_TIMEOUT, workers=32):
    """{ip: host name} for the addresses that have one; slow answers are given up on after `timeout` seconds."""
    resolver = resolver or (lambda ip: socket.gethostbyaddr(ip)[0])
    result, lock = {}, threading.Lock()
    queue = list(reversed(list(ips)))

    def worker():
        while True:
            with lock:
                if not queue:
                    return
                ip = queue.pop()
            try:
                name = resolver(ip)
            except Exception:                                    # noqa: BLE001 - no name known
                continue
            if name and name != ip:
                with lock:
                    result[ip] = name

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(max(1, min(workers, len(queue) or 1)))]
    for t in threads:
        t.start()
    import time
    end = time.time() + timeout
    for t in threads:
        t.join(max(0.0, end - time.time()))
    with lock:
        return dict(result)


def own_mac(ip, psutil_mod=None):
    """The hardware address of the adapter that has `ip`, or ''."""
    if psutil_mod is None:
        try:
            import psutil as psutil_mod
        except ImportError:
            return ""
    try:
        for _name, addrs in psutil_mod.net_if_addrs().items():
            if any(getattr(a, "family", None) == socket.AF_INET and a.address == ip for a in addrs):
                for a in addrs:
                    if getattr(a, "family", None) == getattr(psutil_mod, "AF_LINK", -1) and a.address:
                        return norm_mac(a.address)
    except Exception:                                            # noqa: BLE001
        pass
    return ""


def find_devices(cancel=None, progress=None, psutil_mod=None, ping=ping_host, arp=read_arp, resolver=None,
                 probe=None, hostname=None):
    """Scan the local network. Returns {"network", "me", "devices": [{ip, mac, host, you}]} sorted by address."""
    me, net = local_network(psutil_mod, probe)
    hosts = [str(h) for h in net.hosts() if str(h) != me]
    alive = ping_sweep(hosts, ping=ping, cancel=cancel, progress=progress)
    if cancel is not None and cancel.is_set():
        raise NetError("Stopped.")
    table = dict(arp())
    ips = sorted({*alive, *(ip for ip in table if ipaddress.ip_address(ip) in net and ip != me)},
                 key=lambda s: ipaddress.ip_address(s))
    names = resolve_names(ips + [me], resolver)
    devices = [{"ip": ip, "mac": table.get(ip, ""), "host": names.get(ip, ""), "you": False} for ip in ips]
    devices.append({"ip": me, "mac": own_mac(me, psutil_mod), "host": names.get(me) or (hostname or socket.gethostname)(),
                    "you": True})
    devices.sort(key=lambda d: ipaddress.ip_address(d["ip"]))
    return {"network": str(net), "me": me, "devices": devices}
