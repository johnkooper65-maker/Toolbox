import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog, filedialog
from sftp_stub import Server
from toolbox_app import launcher, sftp_engine as se
from toolbox_app.registry import TOOLS
from toolbox_app.core import load_config
asked, infos, answers = [], [], {"yn": True}
messagebox.askyesno = lambda *a, **k: (asked.append(a), answers["yn"])[1]
messagebox.showinfo = lambda *a, **k: infos.append(a)
messagebox.showerror = lambda *a, **k: infos.append(a)
root_dir = Path(tempfile.mkdtemp()); (root_dir / "docs").mkdir(); (root_dir / "docs" / "a.txt").write_text("hello"); (root_dir / "b.bin").write_bytes(os.urandom(100_000))
srv = Server(root_dir); P = srv.port
root = tk.Tk(); root.geometry("1000x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def wait(cond, t=15):
    end = time.time() + t
    while time.time() < end and not cond(): root.update(); time.sleep(.03)
    assert cond(), "timeout"
pump(.5)
entry = [t for t in TOOLS if t.get("id", t["name"]) == "SFTP"][0]
app.open_entry(entry); pump(.5); tool = app.tool
assert type(tool).__name__ == "SftpTool" and tool.local.path == str(Path.home()) and str(tool.disc_btn.cget("state")) == "disabled"
assert str(tool.down_btn.cget("state")) == "disabled" and str(tool.up_btn.cget("state")) == "disabled"
# --- connect: asks for the fingerprint, lists the server's root
tool.host_var.set("127.0.0.1"); tool.port_var.set(str(P)); tool.user_var.set("joey"); tool.pw_var.set("wrong")
tool.connect(); wait(lambda: not tool.connecting); assert tool.session is None and infos and "user name and password" in infos[-1][1], infos
assert tool.pw_var.get() == "wrong"      # (kept so a typo can be fixed)
tool.pw_var.set("pw"); tool.connect(); wait(lambda: tool.session is not None and tool.remote.entries)
assert asked and "never connected" in asked[0][1] and "SHA256:" in asked[0][1]
assert [e.name for e in tool.remote.entries] == ["docs", "b.bin"] and tool.conn_label.cget("text") == "Connected to joey@127.0.0.1"
assert str(tool.disc_btn.cget("state")) == "normal" and str(tool.conn_btn.cget("state")) == "disabled" and str(tool.host_entry.cget("state")) == "disabled"
# --- navigate remote by double-click on the folder row (call the handler like a click would)
class Ev: pass
def dbl(pane, iid):
    pane.tree.update(); bbox = pane.tree.bbox(iid); ev = Ev(); ev.x, ev.y = bbox[0] + 5, bbox[1] + 5; pane.on_double(ev)
dbl(tool.remote, "0"); wait(lambda: tool.remote.path == "/docs"); assert [e.name for e in tool.remote.entries] == ["a.txt"]
os.system("import -window root /home/claude/t/v15_sftp.png")
dbl(tool.remote, "..") if False else tool.remote.go_up(); wait(lambda: tool.remote.path == "/")
# --- download a file by selecting + button
dl = Path(tempfile.mkdtemp()); tool.local.go(str(dl)); pump(.2); assert tool.local.path == str(dl)
tool.remote.tree.selection_set("1"); tool.down_btn.invoke(); wait(lambda: not tool.xfer and (dl / "b.bin").exists(), 20)
assert (dl / "b.bin").read_bytes() == (root_dir / "b.bin").read_bytes() and "Downloaded 1 file" in tool.status.cget("text"), tool.status.cget("text")
assert any(e.name == "b.bin" for e in tool.local.entries)          # the local list refreshed
# --- download a folder, twice -> keeps both
tool.remote.tree.selection_set("0"); tool.down_btn.invoke(); wait(lambda: not tool.xfer); assert (dl / "docs" / "a.txt").exists()
tool.remote.tree.selection_set("0"); tool.down_btn.invoke(); wait(lambda: not tool.xfer); assert (dl / "docs" / "a (2).txt").exists()
# --- upload: select local file, button; remote list refreshes
up = Path(tempfile.mkdtemp()); (up / "pic.dat").write_bytes(os.urandom(250_000)); (up / "fold").mkdir(); (up / "fold" / "x.txt").write_text("x")
tool.local.go(str(up)); pump(.2); names = [e.name for e in tool.local.entries]; assert names == ["fold", "pic.dat"]
tool.local.tree.selection_set(("0", "1")); tool.up_btn.invoke(); wait(lambda: not tool.xfer, 20)
assert (root_dir / "pic.dat").exists() and (root_dir / "fold" / "x.txt").exists() and "Uploaded 2 files" in tool.status.cget("text"), tool.status.cget("text")
wait(lambda: "pic.dat" in [e.name for e in tool.remote.entries])
# --- policy: skip
tool.policy_var.set(dict(se.POLICIES)["skip"]); tool.local.tree.selection_set("1"); tool.up_btn.invoke(); wait(lambda: not tool.xfer)
assert "1 skipped" in tool.status.cget("text"), tool.status.cget("text")
assert load_config()["sftp"]["policy"] == "skip"
# --- new folder / rename / delete on the server
simpledialog.askstring = lambda *a, **k: "made"
tool.new_folder(tool.remote); wait(lambda: (root_dir / "made").is_dir()); wait(lambda: "made" in [e.name for e in tool.remote.entries])
simpledialog.askstring = lambda *a, **k: "renamed"
tool.remote.tree.selection_set(str([e.name for e in tool.remote.entries].index("made"))); tool.rename(tool.remote)
wait(lambda: (root_dir / "renamed").is_dir() and not (root_dir / "made").exists()); wait(lambda: "renamed" in [e.name for e in tool.remote.entries])
answers["yn"] = False
tool.remote.tree.selection_set(str([e.name for e in tool.remote.entries].index("renamed"))); tool.delete_remote(); pump(.4); assert (root_dir / "renamed").exists()
answers["yn"] = True; tool.delete_remote(); wait(lambda: not (root_dir / "renamed").exists())
assert "Delete" in asked[-1][0] or "Delete" in asked[-1][1]
# --- local new folder
simpledialog.askstring = lambda *a, **k: "localnew"; tool.new_folder(tool.local); assert (up / "localnew").is_dir() and "localnew" in [e.name for e in tool.local.entries]
# --- transfer with no selection / not connected messages
n = len(infos); tool.local.tree.selection_set(()); tool.up_btn.invoke(); assert len(infos) == n + 1
# --- saved servers (no password stored)
tool.save_site(); cfg = load_config()["sftp"]; assert cfg["sites"] == [{"name": f"joey@127.0.0.1:{P}", "host": "127.0.0.1", "port": P, "user": "joey", "key": ""}], cfg
assert "pw" not in str(load_config())
# --- cancel a transfer
srv.stop(); srv = Server(root_dir, slow=0.02); tool.disconnect(); wait(lambda: tool.session is None)
assert tool.conn_label.cget("text") == "Not connected." and tool.remote.entries == [] and str(tool.conn_btn.cget("state")) == "normal"
tool.port_var.set(str(srv.port)); tool.pw_var.set("pw"); tool.connect(); wait(lambda: tool.session is not None and tool.remote.entries)   # new key for this port: asks again
big = Path(tempfile.mkdtemp()); (big / "big.bin").write_bytes(os.urandom(4_000_000)); tool.local.go(str(big)); pump(.2)
tool.policy_var.set(dict(se.POLICIES)["rename"]); tool.local.tree.selection_set("0"); tool.up_btn.invoke()
wait(lambda: "/s" in tool.status.cget("text") or not tool.xfer, 10); print(tool.status.cget("text"))
tool.cancel_btn.invoke(); wait(lambda: not tool.xfer, 15); assert "cancelled" in tool.status.cget("text").lower(), tool.status.cget("text")
assert not list(root_dir.rglob("*.tbpart")) and not (root_dir / "big.bin").exists()
# --- connection lost shows a message and disables the remote side
srv.drop_clients(); time.sleep(.3); tool.remote.refresh(); wait(lambda: tool.session is None)
assert "lost" in tool.conn_label.cget("text") and str(tool.down_btn.cget("state")) == "disabled"
# --- changed host key warns and offers to forget
srv.stop(); srv2 = Server(root_dir)
data = se.load_known(); data[f"[127.0.0.1]:{srv2.port}"] = next(iter(data.values())); se._save_known(data)
tool.port_var.set(str(srv2.port)); tool.pw_var.set("pw"); asked.clear(); tool.connect(); wait(lambda: not tool.connecting)
assert asked and "different identity" in asked[-1][1] and f"[127.0.0.1]:{srv2.port}" not in se.load_known()
# --- theme switch + leaving mid-connection
app.set_look(mode="light"); pump(.3); os.system("import -window root /home/claude/t/v15_sftp_light.png")
app.show_menu(); pump(.4)
app.open_entry(entry); pump(.4); assert tool is not app.tool and app.tool.site_var.get() == f"joey@127.0.0.1:{P}"
app.show_menu(); pump(.5); os.system("import -window root /home/claude/t/v15_menu.png")
print("SFTP UI OK")
