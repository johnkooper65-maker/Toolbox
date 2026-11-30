"""Saves the Toolbox app icon as an .ico.   Usage:  python installer/make_icon.py build/toolbox.ico"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # find toolbox_app when run as a script
from toolbox_app.appicon import make_icon  # noqa: E402

if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "toolbox.ico")
    out.parent.mkdir(parents=True, exist_ok=True)
    make_icon(512).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
                        bitmap_format="bmp")     # classic bitmap frames: every Windows version reads them
    print("icon written:", out)
