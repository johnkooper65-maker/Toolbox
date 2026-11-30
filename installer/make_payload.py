"""Packs the built program folder (+ the uninstaller) into build/payload.zip for the installer.
Usage:  python installer/make_payload.py <program folder> <uninstaller.exe> <payload.zip>"""
import sys
import zipfile
from pathlib import Path


def main(app_dir, uninstaller, out):
    app_dir, uninstaller, out = Path(app_dir), Path(uninstaller), Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    files = [p for p in app_dir.rglob("*") if p.is_file()]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in files:
            z.write(p, p.relative_to(app_dir).as_posix())
        if uninstaller.is_file():
            z.write(uninstaller, uninstaller.name)
    print(f"payload: {len(files)} files, {out.stat().st_size / 1e6:.0f} MB -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
