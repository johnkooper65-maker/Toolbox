"""Packs the built program folder (+ the uninstaller) for the installer.

  make_payload.py <program folder> <uninstaller.exe> <payload.zip>
        the full payload (what "Toolbox Setup.exe" carries)
  make_payload.py manifest <program folder> <uninstaller.exe> <manifest.json>
        a list of every file with its size and checksum (kept per version, so the next build can make an update file)
  make_payload.py seed <folder that holds the "toolbox v..." folders> <manifests folder> <version>
        when there is no manifest of an earlier version yet, makes one from the newest older built version folder
  make_payload.py delta <program folder> <uninstaller.exe> <payload.zip> <manifests folder> <version>
        the small payload of the update file: only the files that changed since the newest earlier version that has a
        manifest. Prints that version; exits with 3 when there is no earlier version to compare with."""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

DELTA = "delta.json"                     # inside an update payload: {"from", "to", "files": {path: [size, sha256]}}


def parse_version(text):
    m = re.match(r"\s*[vV]?(\d+(?:\.\d+)*)", str(text or ""))
    parts = [int(x) for x in m.group(1).split(".")] if m else []
    while len(parts) > 1 and parts[-1] == 0:                  # 34 and 34.0 are the same version
        parts.pop()
    return tuple(parts)


def tree_files(app_dir, uninstaller):
    app_dir, uninstaller = Path(app_dir), Path(uninstaller)
    files = {p.relative_to(app_dir).as_posix(): p for p in sorted(app_dir.rglob("*")) if p.is_file()}
    if uninstaller.is_file():
        files[uninstaller.name] = uninstaller
    return files


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def manifest(app_dir, uninstaller):
    return {rel: [p.stat().st_size, sha256_of(p)] for rel, p in tree_files(app_dir, uninstaller).items()}


def write_manifest(app_dir, uninstaller, out):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = manifest(app_dir, uninstaller)
    out.write_text(json.dumps(data), encoding="utf-8")
    print(f"manifest: {len(data)} files -> {out}")


def base_manifest(folder, version):
    """(version text, manifest dict) of the newest version older than `version` that has a manifest, or (None, None)."""
    best = None
    for p in Path(folder).glob("*.json"):
        v = parse_version(p.stem)
        if v and v < parse_version(version) and (best is None or v > best[0]):
            best = (v, p)
    if best is None:
        return None, None
    return best[1].stem, json.loads(best[1].read_text(encoding="utf-8"))


def write_delta(app_dir, uninstaller, out, base, from_version, to_version):
    """Zip only the files that are new or different from `base`; delta.json lists every file of the new version."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    files = tree_files(app_dir, uninstaller)
    now = {rel: [p.stat().st_size, sha256_of(p)] for rel, p in files.items()}
    changed = [rel for rel in now if base.get(rel) != now[rel]]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr(DELTA, json.dumps({"from": from_version, "to": to_version, "files": now}))
        for rel in changed:
            z.write(files[rel], rel)
    Path(out).with_suffix(".json").write_text(json.dumps({"from": from_version, "to": to_version, "files": now,
                                                          "carried": changed}), encoding="utf-8")
    print(f"update payload: {len(changed)} of {len(now)} files changed since {from_version}, "
          f"{out.stat().st_size / 1e6:.0f} MB -> {out}")
    return changed


def seed(parent, folder, version):
    """First build with update files: there is no saved manifest of the earlier version yet, so take it from the built
    program of the newest older "toolbox v..." folder next to this one (its dist\\Toolbox and staging\\uninst)."""
    folder = Path(folder)
    if base_manifest(folder, version)[1] is not None:
        return
    best = None
    for d in Path(parent).glob("toolbox v*"):
        m = re.search(r"toolbox v(\d+(?:\.\d+)*)", d.name, re.I)
        v = parse_version(m.group(1)) if m else ()
        app = d / "dist" / "Toolbox"
        if v and v < parse_version(version) and (app / "Toolbox.exe").is_file() and (best is None or v > best[0]):
            best = (v, m.group(1), d)
    if best is None:
        print("no earlier built version found next to this folder")
        return
    write_manifest(best[2] / "dist" / "Toolbox", best[2] / "staging" / "uninst" / "Uninstall Toolbox.exe",
                   folder / (best[1] + ".json"))


def main(app_dir, uninstaller, out):
    app_dir, uninstaller, out = Path(app_dir), Path(uninstaller), Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    files = tree_files(app_dir, uninstaller)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for rel, p in files.items():
            z.write(p, rel)
    print(f"payload: {len(files)} files, {out.stat().st_size / 1e6:.0f} MB -> {out}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "manifest":
        write_manifest(*args[1:4])
    elif args and args[0] == "delta":
        app_dir, uninstaller, out, folder, version = args[1:6]
        from_version, base = base_manifest(folder, version)
        if base is None:
            print("no earlier version to compare with - no update file this time")
            sys.exit(3)
        write_delta(app_dir, uninstaller, out, base, from_version, version)
        Path(out).with_suffix(".from").write_text(from_version, encoding="utf-8")
    elif args and args[0] == "seed":
        seed(*args[1:4])
    else:
        main(*args[:3])
