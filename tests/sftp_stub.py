"""A tiny in-process SFTP server (paramiko) serving one folder - for tests."""
import os, socket, threading, time
from pathlib import Path
import paramiko
from paramiko import SFTPAttributes, SFTPHandle, SFTPServer, SFTPServerInterface, SFTP_OK, SFTP_NO_SUCH_FILE, SFTP_PERMISSION_DENIED, SFTP_FAILURE

class Handle(SFTPHandle):
    def stat(self):
        try: return SFTPAttributes.from_stat(os.fstat(self.readfile.fileno() if self.readfile else self.writefile.fileno()))
        except OSError as e: return SFTPServer.convert_errno(e.errno)
    def chattr(self, attr):
        return SFTP_OK

class Iface(SFTPServerInterface):
    ROOT = "/"
    SLOW = 0.0
    def _r(self, path):
        path = os.path.normpath(self.ROOT + os.sep + path.lstrip("/"))
        return path
    def list_folder(self, path):
        p = self._r(path)
        try:
            out = []
            for f in sorted(os.listdir(p)):
                a = SFTPAttributes.from_stat(os.lstat(os.path.join(p, f))); a.filename = f; out.append(a)
            return out
        except OSError as e: return SFTPServer.convert_errno(e.errno)
    def stat(self, path):
        try: return SFTPAttributes.from_stat(os.stat(self._r(path)))
        except OSError as e: return SFTPServer.convert_errno(e.errno)
    def lstat(self, path):
        try: return SFTPAttributes.from_stat(os.lstat(self._r(path)))
        except OSError as e: return SFTPServer.convert_errno(e.errno)
    def open(self, path, flags, attr):
        p = self._r(path)
        if "denied" in p: return SFTP_PERMISSION_DENIED
        binary_flag = getattr(os, "O_BINARY", 0)
        flags |= binary_flag
        mode = getattr(attr, "st_mode", None) or 0o666
        try: fd = os.open(p, flags, mode)
        except OSError as e: return SFTPServer.convert_errno(e.errno)
        if flags & os.O_WRONLY: fstr = "ab" if flags & os.O_APPEND else "wb"
        elif flags & os.O_RDWR: fstr = "a+b" if flags & os.O_APPEND else "r+b"
        else: fstr = "rb"
        f = os.fdopen(fd, fstr)
        h = Handle(flags); h.filename = p; h.readfile = f; h.writefile = f
        if self.SLOW:
            real_read, real_write = h.read, h.write
            def slow_read(offset, length): time.sleep(self.SLOW); return real_read(offset, length)
            def slow_write(offset, data): time.sleep(self.SLOW); return real_write(offset, data)
            h.read, h.write = slow_read, slow_write
        return h
    def remove(self, path):
        try: os.remove(self._r(path))
        except OSError as e: return SFTPServer.convert_errno(e.errno)
        return SFTP_OK
    def rename(self, old, new):
        if os.path.exists(self._r(new)): return SFTP_FAILURE
        try: os.rename(self._r(old), self._r(new))
        except OSError as e: return SFTPServer.convert_errno(e.errno)
        return SFTP_OK
    def posix_rename(self, old, new):
        try: os.replace(self._r(old), self._r(new))
        except OSError as e: return SFTPServer.convert_errno(e.errno)
        return SFTP_OK
    def mkdir(self, path, attr):
        try: os.mkdir(self._r(path))
        except OSError as e: return SFTPServer.convert_errno(e.errno)
        return SFTP_OK
    def rmdir(self, path):
        try: os.rmdir(self._r(path))
        except OSError as e: return SFTPServer.convert_errno(e.errno)
        return SFTP_OK
    def chattr(self, path, attr):
        try:
            if attr.st_atime is not None and attr.st_mtime is not None: os.utime(self._r(path), (attr.st_atime, attr.st_mtime))
        except OSError as e: return SFTPServer.convert_errno(e.errno)
        return SFTP_OK
    def canonicalize(self, path):
        p = os.path.normpath("/" + path.lstrip("/")) if path not in (".", "") else "/"
        return p.replace("\\", "/")

class Auth(paramiko.ServerInterface):
    def __init__(self, user, password, pubkey): self.user, self.password, self.pubkey = user, password, pubkey
    def check_channel_request(self, kind, chanid): return paramiko.OPEN_SUCCEEDED if kind == "session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
    def get_allowed_auths(self, username): return "password,publickey"
    def check_auth_password(self, username, password):
        return paramiko.AUTH_SUCCESSFUL if (username == self.user and password == self.password) else paramiko.AUTH_FAILED
    def check_auth_publickey(self, username, key):
        return paramiko.AUTH_SUCCESSFUL if (self.pubkey and username == self.user and key == self.pubkey) else paramiko.AUTH_FAILED

class Server:
    def __init__(self, root, user="joey", password="pw", pubkey=None, host_key=None, slow=0.0):
        self.root, self.user, self.password, self.pubkey = str(root), user, password, pubkey
        self.host_key = host_key or paramiko.RSAKey.generate(2048)
        Iface.ROOT = self.root; Iface.SLOW = slow
        self.sock = socket.socket(); self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0)); self.sock.listen(10); self.port = self.sock.getsockname()[1]
        self.running = True; self.transports = []
        threading.Thread(target=self._loop, daemon=True).start()
    def _loop(self):
        while self.running:
            try: conn, _ = self.sock.accept()
            except OSError: return
            t = paramiko.Transport(conn); t.add_server_key(self.host_key)
            t.set_subsystem_handler("sftp", SFTPServer, Iface)
            self.transports.append(t)
            try: t.start_server(server=Auth(self.user, self.password, self.pubkey))
            except Exception: pass
    def drop_clients(self):
        for t in self.transports:
            try: t.close()
            except Exception: pass
    def stop(self):
        self.running = False
        try: self.sock.close()
        except OSError: pass
        self.drop_clients()
