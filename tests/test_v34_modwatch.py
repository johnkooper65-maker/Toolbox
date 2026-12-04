"""The mod update watch (start-up check) with fake sites."""
import json, os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import modmgr_engine as me, modmgr_v34 as mv
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp()); me.mm_log_path = lambda: tmp / "logs" / "modmanager.log"
prof = tmp / "prof"; prof.mkdir(); r2 = me.R2Profile(prof)
r2.store.put({"id": "A-One", "name": "One", "version": "1.0.0", "files": [], "enabled": True})
r2.store.put({"id": "A-Two", "name": "Two", "version": "2.0.0", "files": [], "enabled": True})
r2.store.put({"id": "found-x", "name": "Hand", "version": "1", "files": [], "enabled": True, "source": "found"})
sg = tmp / "Stardew Valley"; sg.mkdir(); (sg / "Stardew Valley.exe").write_text("x")
sd = mv.Stardew(sg, tmp / "sd.json")
sd.store.put({"id": "m1", "name": "Cool", "version": "1.0", "files": [], "dirs": [], "kind": "smapi", "update_keys": ["Nexus:5", "GitHub:me/cool"]})
check("nothing remembered at first", mv._watch_state()["managers"] == [] and mv.check_watched(force=True) == [])
check("managers are remembered (once each)", mv.remember_manager(r2, "Valheim") and mv.remember_manager(sd, "Stardew Valley") and len(mv._watch_state()["managers"]) == 2)
mv.remember_manager(r2, "Valheim"); check("remembering again does not add", len(mv._watch_state()["managers"]) == 2)
check("a manager of another kind is ignored", not mv.remember_manager(type("X", (), {"key": "minecraft", "root": tmp, "store": r2.store})(), "x"))
calls = []
def fake_check(entry):
    calls.append(entry["id"])
    return {"state": "update", "latest": "9.9.9", "url": "https://x/" + entry["id"]} if entry["id"] in ("A-One", "m1") else {"state": "ok", "latest": entry.get("version", ""), "url": ""}
res = mv.check_watched(now=1000.0, force=True, check=fake_check)
check("new updates are found; hand-added mods are not looked at", sorted(r["id"] for r in res) == ["A-One", "m1"] and "found-x" not in calls and res[0]["latest"] == "9.9.9", res)
check("pending list kept for the tool", len(mv.pending_updates()) == 2)
check("not again within 12 hours", mv.check_watched(now=1000.0 + 3600, check=fake_check) == [])
res = mv.check_watched(now=1000.0 + 13 * 3600, check=fake_check)
check("the same version is reported only once", res == [])
def newer(entry): return {"state": "update", "latest": "10.0.0", "url": ""} if entry["id"] == "A-One" else {"state": "ok", "latest": "", "url": ""}
res = mv.check_watched(now=1000.0 + 26 * 3600, check=newer)
check("a still newer version is reported again", [r["id"] for r in res] == ["A-One"] and res[0]["latest"] == "10.0.0")
def boom(entry): raise RuntimeError("x")
check("a check that crashes is skipped", mv.check_watched(force=True, check=boom) == [])
mv.clear_pending("r2modman", "A-One"); check("clear one", all(not (p["key"] == "r2modman" and p["id"] == "A-One") for p in mv.pending_updates()))
mv.clear_pending(); check("clear all", mv.pending_updates() == [])
t, b = mv.update_notice([{"name": n} for n in "abcde"])
check("notice text", t == "5 mod updates found" and "and 2 more" in b and mv.update_notice([{"name": "z"}])[0] == "1 mod update found")
# SMAPI github keys
rel = {"tag_name": "v1.5.0", "html_url": "https://github.com/me/cool/releases/tag/v1.5.0"}
check("smapi: newer github release", mv.smapi_update({"version": "1.0", "update_keys": ["Nexus:5", "GitHub:me/cool"]}, lambda u: rel)["state"] == "update")
check("smapi: same version", mv.smapi_update({"version": "1.5.0", "update_keys": ["GitHub:me/cool"]}, lambda u: rel)["state"] == "ok")
check("smapi: only Nexus keys can't be checked", mv.smapi_update({"version": "1.0", "update_keys": ["Nexus:5"]}, lambda u: rel)["state"] == "skip")
def down(u): raise me.ModError("down")
check("smapi: site down = error", mv.smapi_update({"version": "1.0", "update_keys": ["GitHub:me/cool"]}, down)["state"] == "error")
check("a removed folder is skipped", (lambda: (r2.root.rename(tmp / "gone"), mv.check_watched(force=True, check=newer))[1] is not None)())
print("ALL OK" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
