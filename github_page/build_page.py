"""Builds the GitHub landing page for Toolbox: README.md plus screenshots of the real app.

Run by make_github_page.bat (it is not part of Toolbox itself and never ends up in an update).
    py github_page\\build_page.py [output folder] [--no-shots]
The page is written to <output>\\README.md and <output>\\docs\\screenshots\\*.png (default: github_page\\site)."""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

SHOTS = (                      # (file name, caption, tool id or None for the main menu)
    ("menu", "The main menu: every tool one click away, with search, favorites and your own background", None),
    ("paint", "Paint, with layers, a sprite sheet editor and an animator", "Paint"),
    ("files", "File editors: PDFs (with OCR), documents and text", "PDF Editor"),
    ("converter", "The converter handles pictures, audio, video and documents", "File Converter"),
    ("slideshow", "Slideshow creator, with a video contact sheet tab", "Slideshow Maker"),
    ("soundboard", "Soundboard and voice changer", "Soundboard"),
    ("workflow", "Workflows chain tools together, started by folder watchers or the scheduler", "Workflow"),
)
GROUPS = (
    ("Download, convert and play", ("YouTube Converter", "File Converter", "AI Upscaler", "MP3 Player", "Soundboard",
                                    "Slideshow Maker", "GIF creator", "Video trimmer", "Audio splitter", "Webcam Filters")),
    ("Create and edit", ("Paint", "Background remover", "EXIF tool", "Batch image tools", "Collage maker", "PDF Editor", "Book reader", "ASCII Art Generator")),
    ("Automate", ("Automation Hub", "Workflow", "Event Scheduler", "Reminders", "Auto Clicker", "Auto Key Presser")),
    ("Network and sharing", ("SFTP", "Network Tools", "URL Shortener", "Temp Mail",
                             "Discord Profile Images")),
    ("Games and fun", ("Minecraft Tools", "Steam Wishlist Prices", "RPG Maker save editor", "EmuTool", "Dice & Coin",
                       "Silly")),
    ("Security and system", ("Malware Checker", "Decryptor", "Display Manager", "Registry Explorer", "Explorer Tools",
                             "Barcode & QR Scanner")),
)
LANGUAGES = "English, Nederlands, Deutsch, Français, Italiano, Svenska, Dansk, Русский, 中文, 日本語, العربية"


def tools_list():
    """The tools anyone sees in the menu (hidden ones, and the ones behind a switch, are left out)."""
    from toolbox_app.registry import TOOLS
    return [e for e in TOOLS if not e.get("adult") and not e.get("secret")]


def grab(root, path):
    from PIL import ImageGrab
    for _ in range(6):
        root.update()
        time.sleep(0.12)
    x, y, w, h = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()
    kw = {"xdisplay": os.environ["DISPLAY"]} if sys.platform.startswith("linux") and os.environ.get("DISPLAY") else {}
    ImageGrab.grab(bbox=(x, y, x + w, y + h), **kw).save(path)


def take_screenshots(folder):
    """Opens Toolbox with a fresh, empty settings folder (yours stays untouched) and photographs it."""
    home = tempfile.mkdtemp(prefix="toolbox_shots_")
    os.environ.update(HOME=home, USERPROFILE=home, TOOLBOX_NO_KEYS_WINDOW="1")
    sys.path.insert(0, ROOT)
    import tkinter as tk
    from toolbox_app import dpi, killswitch, launcher
    from toolbox_app.core import save_config
    save_config({"keys_prompt_done": True, "settings": {"intro": False}})
    killswitch.check_async = lambda *a, **k: None
    os.makedirs(folder, exist_ok=True)
    try:
        dpi.enable(True)                    # the window and the screen grab then use the same pixels (sharp on 4K too)
    except Exception:                       # noqa: BLE001
        pass
    root = tk.Tk()
    root.geometry("1180x820+40+30")
    root.attributes("-topmost", True)
    app = launcher.Launcher(root)
    done = []
    for name, _caption, tool in SHOTS:
        try:
            if tool is None:
                app.show_menu()
            else:
                entry = next(e for e in app.ordered_tools() if e.get("id", e["name"]) == tool)
                app.open_entry(entry)
            grab(root, os.path.join(folder, name + ".png"))
            done.append(name)
        except Exception as exc:                              # noqa: BLE001 - one tool failing must not stop the rest
            print(f"  no picture of {name}: {exc}")
        finally:
            try:
                app.show_menu()
            except Exception:                                 # noqa: BLE001
                pass
    try:
        root.destroy()
    except tk.TclError:
        pass
    return done


def write_page(out, shots):
    sys.path.insert(0, ROOT)
    from toolbox_app.about import UPDATE_REPO, VERSION
    entries = {e.get("id", e["name"]): e for e in tools_list()}
    lines = [
        "# Toolbox",
        "",
        "**One desktop app for all the small jobs.** Toolbox puts more than fifty everyday tools in a single window: "
        "convert and download media, edit PDFs and pictures, automate boring clicks, share files, check a download for "
        "malware and a lot more. Everything runs on your own PC.",
        "",
        f"[![Latest release](https://img.shields.io/github/v/release/{UPDATE_REPO}?style=for-the-badge)]"
        f"(https://github.com/{UPDATE_REPO}/releases/latest) "
        f"[![Downloads](https://img.shields.io/github/downloads/{UPDATE_REPO}/total?style=for-the-badge)]"
        f"(https://github.com/{UPDATE_REPO}/releases)",
        "",
        f"**[Download Toolbox {VERSION} for Windows](https://github.com/{UPDATE_REPO}/releases/latest)** "
        "(run `Toolbox Setup.exe`)",
        "",
    ]
    if shots:
        lines += [f"![{cap}](docs/screenshots/{name}.png)" for name, cap, _t in SHOTS if name == "menu" and name in shots]
        lines.append("")
    lines += [
        "## What it does",
        "",
        "- **Find anything fast.** Press `Ctrl+K` for the command palette: it jumps to any tool, tab, setting, recent "
        "file or running job.",
        "- **Everything in one place.** Favorites, your own order, a search bar and a background picture, GIF or video "
        "of your choice.",
        "- **Long jobs run in the background.** The Jobs window follows conversions, transfers and indexing, and jobs can "
        "be scheduled for later.",
        "- **Tools that work together.** Workflows chain the converter, compressor, upscaler and more, and can start "
        "from a watched folder or the scheduler, and the Automation Hub starts them (or a sound, a macro, a notification) when a "
        "USB stick is plugged in, a program starts, a hotkey is pressed and more.",
        "- **Quick access from the tray.** Some tools stay one click away even while the window is closed.",
        f"- **Your language.** {LANGUAGES}, picked from your Windows language the first time.",
        "- **Stays up to date.** Installed copies offer new versions from this page's releases.",
        "",
    ]
    if shots:
        lines += ["## A look inside", ""]
        for name, cap, _t in SHOTS:
            if name in shots and name != "menu":
                lines += [f"**{cap}**", "", f"![{cap}](docs/screenshots/{name}.png)", ""]
    lines += ["## The tools", ""]
    seen = set()
    for title, ids in GROUPS:
        rows = [entries[i] for i in ids if i in entries]
        seen.update(i for i in ids if i in entries)
        if rows:
            lines += [f"### {title}", "", "| Tool | What it does |", "| --- | --- |"]
            lines += [f"| **{e['short']}** | {e['desc']} |" for e in rows]
            lines.append("")
    rest = [e for i, e in entries.items() if i not in seen]
    if rest:
        lines += ["### More", "", "| Tool | What it does |", "| --- | --- |"]
        lines += [f"| **{e['short']}** | {e['desc']} |" for e in rest]
        lines.append("")
    lines += [
        "## Install",
        "",
        "1. Download `Toolbox Setup.exe` from the [latest release]"
        f"(https://github.com/{UPDATE_REPO}/releases/latest).",
        "2. Run it. You can install for just yourself or for everyone on the PC; the installer and uninstaller follow "
        "your Windows language.",
        "3. Start Toolbox from the Start menu or the desktop shortcut.",
        "",
        "## Run it from the source",
        "",
        "```",
        "py -m pip install -r requirements.txt",
        "py main.py",
        "```",
        "",
        "`build.bat` makes a single `Toolbox.exe` and `make_installer.bat` makes the installer.",
        "",
    ]
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "README.md")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    return path


def main(argv):
    if "--repo" in argv:                    # used by make_github_page.bat
        sys.path.insert(0, ROOT)
        from toolbox_app.about import UPDATE_REPO
        print(UPDATE_REPO)
        return 0
    shots_wanted = "--no-shots" not in argv
    args = [a for a in argv if not a.startswith("--")]
    out = os.path.abspath(args[0]) if args else os.path.join(HERE, "site")
    folder = os.path.join(out, "docs", "screenshots")
    shots = []
    if shots_wanted:
        print("Taking pictures of Toolbox ...")
        try:
            shots = take_screenshots(folder)
        except Exception as exc:            # noqa: BLE001 - a page without pictures is still a page
            print(f"  the pictures could not be taken ({exc.__class__.__name__}: {exc}); the page is made without them")
            shots = []
    path = write_page(out, shots)
    print(f"Wrote {path} with {len(shots)} screenshot(s).")
    return 0


if __name__ == "__main__":
    sys.unraisablehook = lambda *_a: None   # a destroyed window's leftovers say nothing
    code = 1
    try:
        code = main(sys.argv[1:])
    except Exception as exc:                # noqa: BLE001
        print(f"Error: {exc.__class__.__name__}: {exc}")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)                          # leave at once: no window or timer of the photographed app may talk afterwards
