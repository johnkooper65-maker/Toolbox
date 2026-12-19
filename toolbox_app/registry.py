"""The list of tools shown in the menu.

TO ADD A NEW TOOL
  1. Create toolbox_app/tools/my_tool.py with a class that extends BaseTool
     (copy any file in that folder as a starting point).
  2. Import it below and add one entry to TOOLS.

Entry fields:
  name   - full name (window title and the title in the hover card)
  short  - label under the icon                 (you can rename it from the menu later)
  desc   - the text shown when you hover over the icon
  cls    - the tool's class
  icon   - a symbol name (cards, download, music, tag, slides, person, cube, mouse, keyboard, convert, mail, monitor, upscale, sftp, pdf, paint, gif, audio, soundboard, bell, gamepad, headphones, dice, coin, shield, ascii, gauge, link, tree, nodes, workflow, lock,
           magnifier, camera, qr, smiley, calendar), a path to your own image,
           or leave it out for a tile with the first letter  (you can change it from the menu later)
  colors - optional (top, bottom) gradient colors of the icon tile
  adult  - optional True: an 18+ tool. It is hidden when "Show 18+ tools" is switched off in Settings.
  secret - optional: the name of a setting; the tool only shows (menu, search, palette) once that setting is on. A code typed
           in the admin password prompt switches it on.
  id     - optional; the key your renames/pictures/favorites/order are saved under (defaults to `name`).
           When you rename a tool, put its OLD name here so nobody loses their customization.
"""

import importlib


class LazyClass:
    """Stands in for a tool's class until somebody needs it: the module is only imported then, so Toolbox starts without
    loading every tool. Calling it makes the tool, and any other attribute (TABS, TITLE, ...) is the real class's."""

    def __init__(self, module, name):
        self.__dict__["_module"], self.__dict__["_name"], self.__dict__["_real"] = module, name, None

    def resolve(self):
        if self._real is None:
            self.__dict__["_real"] = getattr(importlib.import_module(self._module), self._name)
        return self._real

    def loaded(self):
        return self._real is not None

    def __call__(self, *args, **kwargs):
        return self.resolve()(*args, **kwargs)

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return getattr(self.resolve(), name)

    def __repr__(self):
        return f"<lazy {self._module}.{self._name}>"


def lazy(module, name):
    return LazyClass(module, name)


class LazyEntry(dict):
    """A menu entry. Asking it for "cls" hands out the real class (imported at that moment); plain copies of the entry
    keep the LazyClass, which works the same way when called."""

    def __getitem__(self, key):
        value = dict.__getitem__(self, key)
        if key == "cls" and isinstance(value, LazyClass):
            value = value.resolve()
            dict.__setitem__(self, "cls", value)
        return value

    def get(self, key, default=None):
        return self[key] if dict.__contains__(self, key) else default

    def cls_loaded(self):
        value = dict.get(self, "cls")
        return not isinstance(value, LazyClass) or value.loaded()


TOOLS = [
    {"name": "18+ Scraper", "short": "18+ Scraper", "id": "R34 Extractor", "cls": lazy("toolbox_app.tools.r34", "R34Tool"), "adult": True,
     "desc": "Search and download adult images & videos from several sites: Rule 34 by tags, plus Xvideos, "
             "Pornhub, XHamster and other video sites",
     "icon": "download", "colors": ("#ff7eb3", "#e0245e")},
    {"name": "YT to MP3/4", "short": "YT to MP3/4", "id": "YouTube Converter", "cls": lazy("toolbox_app.tools.youtube", "YouTubeTool"),
     "desc": "Convert YouTube or SoundCloud links to MP3 or MP4, optionally just a section of the video",
     "icon": "music", "colors": ("#ffb347", "#d6336c")},
    {"name": "Steam VS Keys", "short": "Steam VS Keys", "id": "Steam Wishlist Prices", "cls": lazy("toolbox_app.tools.steam", "SteamWishlistTool"),
     "desc": "Compare your Steam wishlist prices with the lowest key prices",
     "icon": "tag", "colors": ("#56ccf2", "#2f6fdb")},
    {"name": "Discord scraper", "short": "Discord scraper", "id": "Discord Profile Images", "cls": lazy("toolbox_app.tools.discord", "DiscordTool"),
     "desc": "Download a user's profile picture and/or banner from their ID",
     "icon": "person", "colors": ("#9aa7ff", "#5b4bd6")},
    {"name": "Minecraft tools", "short": "Minecraft tools", "id": "Minecraft Tools", "cls": lazy("toolbox_app.tools.minecraft", "MinecraftTool"),
     "desc": "Look up a server (players, version, mods), download a player's skin, "
             "convert Nether/Overworld coordinates and turn pictures into map arts",
     "icon": "cube", "colors": ("#7ed957", "#2f7d32")},
    {"name": "Auto Clicker", "short": "Auto Clicker", "cls": lazy("toolbox_app.tools.autoinput", "AutoClickerTool"),
     "desc": "Click the mouse automatically at an interval you set, or record a series of clicks and replay it, "
             "started and stopped with a hotkey",
     "icon": "mouse", "colors": ("#ff8a65", "#d84315")},
    {"name": "Auto Key Presser", "short": "Key Presser", "cls": lazy("toolbox_app.tools.autoinput", "AutoKeyTool"),
     "desc": "Press (or hold) a key automatically at an interval you set, started and stopped with a hotkey",
     "icon": "keyboard", "colors": ("#4dd0e1", "#00838f")},
    {"name": "File Converter", "short": "Converter", "cls": lazy("toolbox_app.tools.converter", "ConverterTool"),
     "desc": "Convert documents (PDF, Word, text), pictures, spreadsheets, audio and video "
             "into other formats",
     "icon": "convert", "colors": ("#8e9eff", "#4a3fb5")},
    {"name": "Temp Mail", "short": "Temp Mail", "cls": lazy("toolbox_app.tools.tempmail", "TempMailTool"),
     "desc": "Get a throwaway e-mail address with a live inbox - handy for sign-ups and verification codes",
     "icon": "mail", "colors": ("#ffd166", "#ef7d00")},
    {"name": "AI Upscaler", "short": "AI Upscaler", "cls": lazy("toolbox_app.tools.upscaler", "UpscalerTool"),
     "desc": "Make pictures bigger and sharper with AI (Real-ESRGAN): up to 4x, runs on your graphics card, "
             "single pictures or whole folders",
     "icon": "upscale", "colors": ("#c4a1ff", "#6d3fd1")},
    {"name": "Image tools", "short": "Image tools", "cls": lazy("toolbox_app.tools.imagetools", "ImageToolsTool"),
     "keywords": "image picture photo background remover cutout transparent exif metadata gps collage grid batch resize "
                 "convert crop ratio compress webp jpeg png shrink bulk montage slideshow video mp4 slides contact sheet",
     "desc": "Everything for pictures in one place: cut the subject out of a picture (background remover), see and strip "
             "what is written inside your pictures (EXIF), put several pictures on one canvas (collage), or crop, resize, "
             "convert and compress a whole folder at once, turn pictures into an MP4 slideshow, or make a contact sheet of a video",
     "icon": "imgbatch", "colors": ("#fb923c", "#9a3412")},
    {"name": "File servers", "short": "File servers", "id": "SFTP", "cls": lazy("toolbox_app.tools.sftp", "SftpTool"),
     "keywords": "sftp ftp server share",
     "desc": "Connect to a server over SFTP and move files between it and your computer, like FileZilla - "
             "browse both sides, upload and download files and whole folders - or share a folder with your phone "
             "and other computers on your network with a temporary file server",
     "icon": "sftp", "colors": ("#6ee7b7", "#0e7c66")},
    {"name": "File editors", "short": "File editors", "id": "PDF Editor", "cls": lazy("toolbox_app.tools.pdfeditor", "PdfEditorTool"),
     "keywords": "pdf word docx doc txt text notepad",
     "desc": "Open a PDF, a Word file or a text file and change it: PDFs get notes, drawings, pictures and "
             "signatures, forms and page tools; Word files a Word-like editor; text files the Toolbox text editor. "
             "Because fuck Adobe",
     "icon": "pdf", "colors": ("#ff8a80", "#c62828")},
    {"name": "Book reader", "short": "Book reader", "cls": lazy("toolbox_app.tools.bookreader", "BookReaderTool"),
     "desc": "Read EPUB books like a real book: an open book on a desk with two pages, a page that turns when you "
             "click or scroll, paper, sepia and night looks, contents, bookmarks and search. It remembers where you "
             "stopped in every book",
     "icon": "book", "colors": ("#fcd34d", "#92400e")},
    {"name": "CYOC reader", "short": "CYOC reader", "cls": lazy("toolbox_app.tools.cyoc", "CyocTool"), "secret": "secret_cyoc",
     "desc": "A whole choose-your-own story in one easy window: every chapter downloaded once (or all at once with one button), the chapters in a collapsible tree, the ways on as "
             "clickable lines at the end of the text, a way back, bookmarks, favorite chapters and marks for what is fully read. Chapters from "
             "CYOC can be added by address, and the Writing.com archive has a tab of its own with a searchable, sortable list",
     "icon": "book", "colors": ("#6ee7b7", "#065f46")},
    {"name": "SpicyChat", "short": "SpicyChat", "cls": lazy("toolbox_app.tools.spicychat", "SpicyChatTool"), "secret": "secret_spicychat",
     "desc": "spicychat.ai in a window of its own inside Toolbox: a built-in browser with back, forward, reload and an address bar "
             "that keeps you logged in between visits",
     "icon": "spicychat", "colors": ("#1f1f1f", "#141414")},
    {"name": "Mini arcade", "short": "Mini arcade", "cls": lazy("toolbox_app.tools.arcade", "ArcadeTool"),
     "keywords": "games game arcade 2048 snake minesweeper pong pinball pacman space invaders cards solitaire blackjack daily challenge",
     "desc": "A little arcade with a game-select screen: 2048, Snake, Minesweeper, Pong, Pinball, Pac-Man, Space Invaders, a slot machine, Tic-tac-toe and the Card games with a daily challenge",
     "icon": "arcade", "colors": ("#ff6b6b", "#3b1d6e")},
    {"name": "Jeopardy", "short": "Jeopardy", "cls": lazy("toolbox_app.tools.jeopardy", "JeopardyTool"), "secret": "secret_jeopardy",
     "desc": "Make your own Jeopardy board with your own categories, clues, pictures, daily doubles, teams, timers and a final round, "
             "then play it with a host on a big animated board. Boards can be exported to one file and imported on another PC",
     "icon": "jeopardy", "colors": ("#3b82f6", "#1e1b8c"), "keywords": "quiz game show trivia questions teams board host"},
    {"name": "Mod manager", "short": "Mod manager", "cls": lazy("toolbox_app.tools.modmanager", "ModManagerTool"), "secret": "secret_modmanager",
     "desc": "Browse, download, install and manage mods without leaving Toolbox: Deadlock (GameBanana), the games r2modman "
             "handles (Thunderstore: Risk of Rain 2, Lethal Company, Valheim and the rest, with the mods they need and into your "
             "r2modman profiles) and Sonic Racing: CrossWorlds (GameBanana). Switch mods off and on or remove them again from the "
             "Installed list",
     "icon": "cube", "colors": ("#f59e0b", "#7c2d12")},
    {"name": "Browser extension", "short": "Browser extension", "cls": lazy("toolbox_app.tools.browserext", "BrowserExtensionTool"),
     "desc": "Add Toolbox to Firefox, Floorp, Chrome, Brave, Opera, Edge and more: a popup with your tools, one-click video download "
             "(MP4 / MP3) of the page you are on, and a volume slider for any page (up to 600%)",
     "icon": "link", "colors": ("#38bdf8", "#0c4a6e")},
    {"name": "Paint", "short": "Paint", "cls": lazy("toolbox_app.tools.paint", "PaintTool"),
     "desc": "Draw and edit pictures like Windows Paint, but with layers and transparent backgrounds. "
             "Brushes, shapes, text, fill, selections, and PNG / JPG / WebP / ICO or layered (.ora) files",
     "icon": "paint", "colors": ("#d58cff", "#7b3fe4")},
    {"name": "Capture Tool", "short": "Capture Tool", "id": "GIF creator", "cls": lazy("toolbox_app.tools.capture", "CaptureTool"),
     "desc": "Screenshots and screen recordings in one place. Capture an area (or scroll a whole page) and draw arrows, "
             "boxes, blur and text on it, or copy the text out of it. Record the screen as an MP4 with the computer's "
             "sound and your microphone, pause it, trim it, or record a GIF. Save as PNG, MP4 or GIF, "
             "or make it small enough for a Discord upload",
     "icon": "gif", "colors": ("#fda4af", "#e11d48"),
     "keywords": "screenshot screen capture record recording gif mp4 snip snipping ocr blur annotate scrolling discord"},
    {"name": "Clipper", "short": "Clipper", "cls": lazy("toolbox_app.tools.clipper", "ClipperTool"),
     "desc": "A replay buffer like Medal: switch it on, play, and press a key to keep the last 30 seconds (or a minute, or five) of your screen "
             "as a clip. Start and stop normal recordings with another key. Your clips are cards with pictures you can favourite, rename, "
             "play and cut down with the Video trimmer in one click. Pick the encoder (NVIDIA, AMD, Intel or the processor), the sound, "
             "the keys and how it looks; restart Toolbox as administrator for games that run as administrator",
     "icon": "clipper", "colors": ("#c4b5fd", "#6d28d9"),
     "keywords": "clip clipper medal replay buffer record recording game gaming capture highlight instant replay hotkey fraps shadowplay"},
    {"name": "Video tools", "id": "Video trimmer", "short": "Video tools", "cls": lazy("toolbox_app.tools.videotrim", "VideoTrimTool"),
     "desc": "Trim: cut a piece out of a video or a GIF with two handles over a preview (fast no-quality-loss cutting or exact cutting, "
             "remove the sound, or turn the piece into a GIF). Edit: a small video editor like Premiere Pro with a timeline, split, "
             "move and trim clips, speed, volume, fades, cross-fades, colour, text, music and an export to MP4, MKV or WebM",
     "icon": "trim", "colors": ("#7dd3fc", "#2563eb"),
     "keywords": "video trimmer trim cut edit editor premiere timeline split clip movie render export text music"},
    {"name": "Audio splitter", "short": "Audio splitter", "cls": lazy("toolbox_app.tools.audiosplit", "AudioSplitTool"),
     "desc": "Pick one sound output and have everything it plays come out of a second output too, "
             "so two speakers or headphones play at the same time",
     "icon": "audio", "colors": ("#5eead4", "#4f46e5")},
    {"name": "Mic tools", "id": "Soundboard", "short": "Mic tools", "cls": lazy("toolbox_app.tools.soundboard", "SoundboardTool"),
     "desc": "Everything for your microphone: a soundboard like myinstants (a grid of sounds you play with one click - add them from a "
             "YouTube or SoundCloud link, an mp3 or an online library of sound effects) and a voice changer with effects and character voices, "
             "played into any output or into your microphone through a virtual cable, and a transcriber that turns speech in a sound "
             "file, a video or a YouTube link into text and .srt / .vtt subtitles with a Whisper model on your own PC, and a recorder to record and "
             "edit sound like Audacity (with right-click voice changing, autotune and RVC)",
     "icon": "microphone", "colors": ("#fb923c", "#db2777"),
     "keywords": "transcribe transcription subtitles srt vtt whisper speech to text captions youtube audio soundboard voice changer recorder record audacity autotune edit sound"},
    {"name": "Reminders", "short": "Reminders", "cls": lazy("toolbox_app.tools.reminders_tool", "RemindersTool"),
     "desc": "Set a date (and time) with a subject and/or a link. When it's due Toolbox shows a notification and can "
             "open the link in your browser. Reminders you haven't read have a red dot",
     "icon": "bell", "colors": ("#fde68a", "#f59e0b")},
    {"name": "E-learning", "short": "E-learning", "cls": lazy("toolbox_app.tools.elearning_tool", "ElearningTool"),
     "desc": "Learn anything with flash cards: spaced repetition that asks again just before you'd forget, cram mode, quizzes "
             "(multiple choice or typed) with the ones you missed to practise again, a card editor with paste and import "
             "from CSV / tab-separated text / JSON (also what Anki exports as text), and your progress",
     "icon": "cards", "colors": ("#67e8f9", "#6366f1"),
     "keywords": "flashcards flash cards study learn learning quiz spaced repetition anki vocabulary language exam school revise memorize"},
    {"name": "Game launcher", "short": "Game launcher", "id": "RPG Maker save editor", "cls": lazy("toolbox_app.tools.rpgm_editor", "RpgmEditorTool"),
     "desc": "Keep your games (RPG Maker, Ren'Py, Unity, Unreal, Godot, Wolf RPG) in one place and launch them, and edit "
             "the saves of RPG Maker (MV/MZ) and Ren'Py games, or search a Wolf RPG save, like saveeditonline.com but "
             "offline. Pick a game and its newest save opens",
     "icon": "gamepad", "colors": ("#86efac", "#15803d")},
    {"name": "MP3 Player", "short": "MP3 Player", "cls": lazy("toolbox_app.tools.mp3player", "Mp3PlayerTool"),
     "desc": "Add music folders or files and browse them with cover art, build your own albums, and play with "
             "shuffle, repeat, skip and rewind",
     "icon": "headphones", "colors": ("#fbbf24", "#7c3aed")},
    {"name": "EmuTool", "short": "EmuTool", "cls": lazy("toolbox_app.tools.emutool", "EmuTool"),
     "desc": "Add your emulators (Yuzu, Dolphin, VisualBoyAdvance, melonDS, Snes9x or any other) once, point "
             "each at your games, and launch a game straight into its emulator from one hub",
     "icon": "gamepad", "colors": ("#60a5fa", "#1e3a8a")},
    {"name": "Dice & Coin", "short": "Dice & Coin", "cls": lazy("toolbox_app.tools.dicetool", "DiceTool"),
     "desc": "Roll one die or a handful (d4 up to d100, or any number of sides, with a modifier or "
             "advantage), throw real 3D dice across a table, and flip a coin or several, with a history of every result",
     "icon": "dice", "colors": ("#f0abfc", "#a21caf")},
    {"name": "Calculator", "short": "Calculator", "cls": lazy("toolbox_app.tools.calculator", "CalculatorTool"),
     "desc": "A calculator that understands maths (brackets, powers, percent, functions), a unit converter for lengths, weights, "
             "temperatures and more with live exchange rates for money, and a distance measurer: open a picture, give it a scale "
             "and measure lines, areas and angles on it",
     "icon": "calculator", "colors": ("#7dd3fc", "#0369a1"),
     "keywords": "calculator calc maths math convert converter units currency euro dollar exchange rate kg pounds measure distance scale map ruler percent"},
    {"name": "Wiki", "short": "Wiki", "cls": lazy("toolbox_app.tools.wikitool", "WikiTool"),
     "desc": "Your own wikis in a grid (Wikipedia, the Terraria, Stardew Valley and Abiotic Factor wikis come with it, and you can add any link with "
             "your own picture or the website's) that open in a built-in browser, with a shelf of bookmarks shaped like little books you can move, "
             "resize and colour",
     "icon": "wiki", "colors": ("#fcd34d", "#92400e"),
     "keywords": "wiki wikipedia terraria stardew valley abiotic factor fandom gamepedia browser bookmarks books shelf web pages"},
    {"name": "Malware Checker", "short": "Malware Checker", "cls": lazy("toolbox_app.tools.malwarechecker", "MalwareCheckerTool"),
     "desc": "Check files for trojans, viruses and other malware: scans with Windows Defender, can look the file up "
             "on VirusTotal, and runs its own checks for disguised programs, hidden scripts, macros and ZIP tricks. "
             "Anything it finds is moved to a locked quarantine where you can restore, delete or look for copies",
     "icon": "shield", "colors": ("#34d399", "#047857")},
    {"name": "ASCII Art Generator", "short": "ASCII Art", "cls": lazy("toolbox_app.tools.asciiart", "AsciiArtTool"),
     "desc": "Turn any picture into ASCII art: choose the width and the characters, add colour, then copy it or "
             "save it as text, a web page or a picture",
     "icon": "ascii", "colors": ("#94a3b8", "#334155")},
    {"name": "URL Shortener", "short": "URL Shortener", "cls": lazy("toolbox_app.tools.urlshortener", "UrlShortenerTool"),
     "desc": "Make a short link from a long one, and choose how long it keeps working (an hour, a week, a number "
             "of clicks or forever)",
     "icon": "link", "colors": ("#f472b6", "#9d174d")},
    {"name": "Decryptor", "short": "Decryptor", "cls": lazy("toolbox_app.tools.decryptor", "DecryptorTool"), "keywords": "cipher caesar rot13 vigenere base64 hex morse unicode decode encode encrypt decrypt",
     "desc": "Turn text into - and back out of - Caesar, ROT13, Vigen\u00e8re, Base64, hex, binary, Morse, Unicode escapes "
             "and many more ciphers and encodings, or let Toolbox work out what a mystery text is",
     "icon": "lock", "colors": ("#34d399", "#047857")},
    {"name": "Display Manager", "short": "Display Manager", "cls": lazy("toolbox_app.tools.displaymanager", "DisplayManagerTool"),
     "desc": "Change a screen's resolution and refresh rate, and keep favourites so you can jump between the "
             "settings you use for different games with one click",
     "icon": "monitor", "colors": ("#818cf8", "#3730a3")},
    {"name": "Registry Explorer", "short": "Registry Explorer", "cls": lazy("toolbox_app.tools.regexplorer", "RegistryExplorerTool"),
     "desc": "Browse the Windows registry with quick access to the places you use most, change values with undo "
             "for every change, and switch common settings (like Bing in Start search) on and off in one click",
     "icon": "tree", "colors": ("#fb923c", "#9a3412")},
    {"name": "Network Tools", "short": "Network Tools", "cls": lazy("toolbox_app.tools.nettools", "NetworkTool"),
     "desc": "See every active TCP/UDP connection and which program owns it, find the devices on your local "
             "network with their IP address, MAC address and name, and measure your internet speed (ping, download "
             "and upload) with a history of your earlier results",
     "icon": "nodes", "colors": ("#2dd4bf", "#115e59")},
    {"name": "Explorer Tools", "short": "Explorer Tools", "cls": lazy("toolbox_app.tools.explorertools", "ExplorerTools"),
     "desc": "Find out which program is keeping a file from being deleted (and close it), search for files by name, "
             "type, size, date and what is written inside them, lock files and folders with a password, and find "
             "files that exist more than once, sort your Downloads folder into Images, Videos, Documents and Archives "
             "once the files have been scanned, see which folders and files take the most space on a drive, and clear the "
             "temporary files and old update downloads Windows leaves behind",
     "icon": "folder", "colors": ("#60a5fa", "#1e40af")},
    {"name": "Silly", "short": "Silly", "cls": lazy("toolbox_app.tools.silly", "SillyTool"),
     "desc": "A grid of little fun apps: a virtual fireplace, desktop snow, an earthquake simulator, random facts, a "
             "magic 8 ball, a fidget spinner, a fake Windows update, random Wikipedia, a useless button and a "
             "confetti cannon",
     "icon": "smiley", "colors": ("#facc15", "#a16207")},
    {"name": "Webcam Filters", "short": "Webcam Filters", "cls": lazy("toolbox_app.tools.webcamtool", "WebcamTool"),
     "desc": "Your webcam with 30 fun effects (like the old QuickCam software), brightness / contrast / colour sliders "
             "and a save-picture button. The camera stays off until you turn it on",
     "icon": "camera", "colors": ("#38bdf8", "#075985")},
    {"name": "Barcode & QR", "short": "Barcode & QR", "id": "Barcode & QR Scanner", "cls": lazy("toolbox_app.tools.qrscanner", "QrScannerTool"),
     "desc": "Read QR codes and barcodes from a picture or live from your camera (which stays off until you turn it "
             "on), with Wi-Fi codes and web links understood. Also makes QR codes and barcodes you can save as pictures",
     "icon": "qr", "colors": ("#a3e635", "#3f6212")},
    {"name": "Event Scheduler", "short": "Event Scheduler", "cls": lazy("toolbox_app.tools.scheduler", "SchedulerTool"),
     "desc": "See every scheduled task on this PC in one plain list, make a new one (run a program every day, "
             "every week, when you sign in...), switch one off, run one now or delete it",
     "icon": "calendar", "colors": ("#34d399", "#065f46")},
    {"name": "Automation Hub", "short": "Automation", "cls": lazy("toolbox_app.tools.automation", "AutomationTool"),
     "desc": "Rules that start by themselves: when a time comes, a new file appears, a USB stick is plugged in, a program starts "
             "or closes, you press a hotkey, a Discord message arrives, a Steam game starts or a tool finishes a job - then move "
             "or convert files, play a sound, show a notification or run a macro, workflow or scheduled task. Dry run first, "
             "activity log after",
     "icon": "bolt", "colors": ("#fbbf24", "#92400e")},
]
TOOLS = [LazyEntry(_e) for _e in TOOLS]


def load_all():
    """The 'old way': every tool's code is loaded right now, so nothing has to wait when a tool is opened. Used at start-up
    unless Settings > Tools > "Load tools only when they are opened" is on. A tool that fails to load is skipped here (it
    shows its error when somebody opens it). Returns how many tools were loaded."""
    count = 0
    for entry in TOOLS:
        value = dict.get(entry, "cls")
        if isinstance(value, LazyClass) and not value.loaded():
            try:
                value.resolve()
                count += 1
            except Exception:                                   # noqa: BLE001
                pass
    return count


# ---- "Show tabs as separate tools" (Settings > Content) ---------------------------------------------------
# For every tool that has tabs: how each tab looks in the menu when the tabs are shown as tools of their own.
# Fields are the same as in TOOLS; the tool's own id and the tab id make up the entry's id ("<tool id>::<tab id>"),
# which is also what the kill switch uses to switch off one tab.
# tools that became a tab of another tool: old id -> (the tool's id, the tab), so a desktop shortcut or tray entry still works
MOVED_TOOLS = {"Video Contact Sheet": ("Image tools", "contactsheet"), "Slideshow Maker": ("Image tools", "slideshow"),
               "Speed Test": ("Network Tools", "speedtest"),
               "Background remover": ("Image tools", "bgremove"), "EXIF tool": ("Image tools", "exif"),
               "Collage maker": ("Image tools", "collage"), "Batch image tools": ("Image tools", "batch"),
               "Workflow": ("Automation Hub", "workflow")}

TAB_ENTRIES = {
    "GIF creator": {
        "shot": {"name": "Screenshot", "short": "Screenshot", "icon": "gif", "colors": ("#fda4af", "#e11d48"),
                 "desc": "Capture an area or a whole scrolling page, draw arrows, boxes, blur and text on it, or copy the text "
                         "out of it, then save it as a PNG or JPG"},
        "video": {"name": "Screen recorder", "short": "Screen recorder", "icon": "gif", "colors": ("#fda4af", "#e11d48"),
                  "desc": "Record part of the screen as an MP4, with the computer's sound and your microphone, pause it, "
                          "trim it and save it as an MP4 or a GIF"},
        "gif": {"name": "GIF creator", "short": "GIF creator", "icon": "gif", "colors": ("#fda4af", "#e11d48"),
                "desc": "Record part of your screen as a GIF: drag a box around the area, choose how long to record and a "
                        "start delay, then trim, speed up or shrink it and save it"},
        "trim": {"name": "Video tools", "short": "Video tools", "icon": "trim", "colors": ("#7dd3fc", "#2563eb"),
                 "desc": "Cut a piece out of a video or a GIF, or edit videos on a timeline like Premiere Pro"},
    },
    "Clipper": {
        "clips": {"name": "Clips", "short": "Clips", "icon": "clipper", "colors": ("#c4b5fd", "#6d28d9"),
                  "desc": "Your saved clips as cards: search, favourite, rename, play, open the folder or cut one down with the Video tools"},
        "settings": {"name": "Clipper settings", "short": "Clipper settings", "icon": "clipper", "colors": ("#c4b5fd", "#6d28d9"),
                     "desc": "Switch the replay buffer on, set the keys, the length, the quality, the sound, the encoder and how the Clipper looks"},
    },
    "Video trimmer": {
        "trim": {"name": "Video trimmer", "short": "Video trimmer", "icon": "trim", "colors": ("#7dd3fc", "#2563eb"),
                 "desc": "Cut a piece out of a video or a GIF with two handles over a preview, fast or exact"},
        "edit": {"name": "Video editor", "short": "Video editor", "icon": "trim", "colors": ("#7dd3fc", "#2563eb"),
                 "desc": "Edit videos on a timeline like Premiere Pro: cut, move and trim clips, add text, music, fades and effects, and export an mp4"},
    },
    "Jeopardy": {
        "games": {"name": "Jeopardy games", "short": "Jeopardy games", "icon": "jeopardy", "colors": ("#3b82f6", "#1e1b8c"),
                  "desc": "Your Jeopardy boards: make a new one, play, edit, duplicate, export or import one"},
        "edit": {"name": "Jeopardy editor", "short": "Jeopardy editor", "icon": "jeopardy", "colors": ("#3b82f6", "#1e1b8c"),
                 "desc": "Build a board: categories, clues, answers, pictures, daily doubles, teams, themes and a final round"},
        "play": {"name": "Play Jeopardy", "short": "Play Jeopardy", "icon": "jeopardy", "colors": ("#3b82f6", "#1e1b8c"),
                 "desc": "Play a board on the big animated screen, with scores, wagers and the final round"},
    },
    "Image tools": {
        "bgremove": {"name": "Background remover", "short": "Background remover", "icon": "cutout", "colors": ("#34d399", "#047857"),
                     "desc": "Cut the subject out of a picture and make the background transparent, on your own PC (the picture "
                             "is never uploaded). Tune the edge, do a whole folder at once, and send a cutout to Paint as a layer"},
        "exif": {"name": "EXIF tool", "short": "EXIF tool", "icon": "exif", "colors": ("#38bdf8", "#0c4a6e"),
                 "desc": "See what is written inside your pictures (camera, settings, date and the GPS place they were taken) "
                         "and remove the location, the camera details or everything before you share them"},
        "collage": {"name": "Collage maker", "short": "Collage maker", "icon": "collage", "colors": ("#f472b6", "#9d174d"),
                    "desc": "Put several pictures on one canvas: a grid, a row, a column or one big picture with the rest next "
                            "to it, then save it as PNG or JPEG or send it to Paint"},
        "batch": {"name": "Batch image tools", "short": "Batch image tools", "icon": "imgbatch", "colors": ("#fb923c", "#9a3412"),
                  "desc": "Do the same thing to a whole folder of pictures: crop to a ratio, resize, convert between PNG, JPEG, "
                          "WebP, BMP and TIFF, and make the files lighter, even down to a size you set"},
        "slideshow": {"name": "Slideshow creator", "short": "Slideshow creator", "icon": "slides", "colors": ("#fb7185", "#9f1239"),
                      "desc": "Turn a folder or selection of images into an MP4 slideshow, with optional music"},
        "contactsheet": {"name": "Video Contact Sheet", "short": "Contact Sheet", "icon": "slides", "colors": ("#fbbf24", "#b45309"),
                         "desc": "Load a video and get one picture of screenshots from different moments, with the file's details "
                                 "and a time label on each. Choose how many pictures, how they are spaced, how big they are "
                                 "and how the labels look"},
        "watermark": {"name": "Watermark", "short": "Watermark", "icon": "tag", "colors": ("#2dd4bf", "#115e59"),
                      "desc": "Put your name or a logo on a whole set of pictures at once: pick the place, how strong it is and "
                              "how big, or repeat it all over the picture. The originals are never changed"},
        "caption": {"name": "Caption (memes)", "short": "Caption", "icon": "smiley", "colors": ("#facc15", "#a16207"),
                    "desc": "Write text on a picture: big outlined meme letters at the top and bottom, or plain text on a white "
                            "band above and below it, with a live preview"},
        "pdf": {"name": "Pictures and PDF", "short": "Pictures / PDF", "icon": "pdf", "colors": ("#f87171", "#991b1b"),
                "desc": "Put pictures into one PDF (one page each, in the order you want, as they are or on A4 / Letter) or save "
                        "the pages of a PDF as PNG or JPEG pictures"},
    },
    "Dice & Coin": {
        "dice": {"name": "Dice roller", "short": "Dice roller", "icon": "dice", "colors": ("#f0abfc", "#a21caf"),
                 "desc": "Roll one die or a handful (d4 up to d100, or any number of sides), with a modifier "
                         "or advantage, and keep a history of every roll"},
        "physical": {"name": "Physical dice", "short": "Physical dice", "icon": "dice", "colors": ("#fb7185", "#9f1239"),
                     "desc": "Throw real 3D dice (d4 to d20 and d100) across a table: they bounce, tumble and settle like the dice in D&D Beyond, "
                             "or flick them yourself with the mouse"},
        "coin": {"name": "Coin flipper", "short": "Coin flipper", "icon": "coin", "colors": ("#fde047", "#b45309"),
                 "desc": "Flip one coin or several, with a running count of heads and tails"},
    },
    "PDF Editor": {
        "pdf": {"name": "PDF editor", "short": "PDF editor", "icon": "pdf", "colors": ("#ff8a80", "#c62828"),
                "desc": "Change the text of a PDF, add notes, drawings, pictures and signatures, fill in forms and "
                        "rearrange, split or join pages"},
        "word": {"name": "Word editor", "short": "Word editor", "icon": "book", "colors": ("#7aa7ff", "#1f4fb4"),
                 "desc": "Open and edit Word documents (.doc and .docx) in a Word-like editor"},
        "txt": {"name": "Text editor", "short": "Text editor", "icon": "tag", "colors": ("#fde68a", "#b45309"),
                "desc": "The Toolbox text editor for .txt files and other plain text, with find and replace"},
        "ocr": {"name": "Text from pictures (OCR)", "short": "OCR", "icon": "magnifier", "colors": ("#a7f3d0", "#047857"),
                "desc": "Read the text out of a picture or a PDF, or grab the text from an area of your screen, and copy or save it"},
    },
    "Mod manager": {
        "deadlock": {"name": "Deadlock mods", "short": "Deadlock mods", "icon": "cube", "colors": ("#f59e0b", "#7c2d12"),
                     "desc": "Browse, install and manage Deadlock mods from GameBanana"},
        "r2modman": {"name": "Thunderstore mods", "short": "Thunderstore mods", "icon": "cube", "colors": ("#34d399", "#065f46"),
                     "desc": "Mods for the games r2modman handles (Risk of Rain 2, Lethal Company, Valheim, Balatro and the "
                             "rest) from Thunderstore and LoversLab, with the mods they need, into your profiles"},
        "crossworlds": {"name": "CrossWorlds mods", "short": "CrossWorlds mods", "icon": "cube", "colors": ("#60a5fa", "#1e3a8a"),
                        "desc": "Browse, install and manage Sonic Racing: CrossWorlds mods, with options and settings"},
        "minecraft": {"name": "Minecraft mods", "short": "Minecraft mods", "icon": "cube", "colors": ("#86efac", "#14532d"),
                      "desc": "Minecraft mods from Modrinth with the mods they need, in profiles that each have their own mods folder, "
                              "loader (Fabric, Forge, NeoForge, Quilt) and game version. Share a modpack as a file or a code; "
                              "CurseForge and Modrinth packs can be imported"},
        "stardew": {"name": "Stardew Valley mods", "short": "Stardew mods", "icon": "cube", "colors": ("#a3e635", "#3f6212"),
                    "desc": "Put Stardew Valley mods in the game's Mods folder, switch them off and on, and start the game through SMAPI"},
        "palworld": {"name": "Palworld mods", "short": "Palworld mods", "icon": "cube", "colors": ("#38bdf8", "#075985"),
                     "desc": "Put Palworld pak and script mods in the right folders, and switch them off and on"},
    },
    "Paint": {
        "paint": {"name": "Paint", "short": "Paint", "icon": "paint", "colors": ("#d58cff", "#7b3fe4"),
                  "desc": "Draw and edit pictures like Windows Paint, but with layers and transparent backgrounds. "
                          "Brushes, shapes, text, fill, selections, and PNG / JPG / WebP / ICO or layered (.ora) files"},
        "sprites": {"name": "Sprite sheet maker", "short": "Sprite sheets", "icon": "copies", "colors": ("#f0abfc", "#86198f"),
                    "desc": "Cut a sprite sheet into frames or collect frames, tidy them, preview the animation and export a sheet (with an atlas file), a GIF or one picture per frame"},
        "anim": {"name": "Animation maker", "short": "Animation", "icon": "gif", "colors": ("#c4b5fd", "#5b21b6"),
                 "desc": "Frame-by-frame animation with layers: each new frame shows the last one as a faint guide"},
        "extend": {"name": "Extend canvas", "short": "Extend canvas", "icon": "paint", "colors": ("#a5b4fc", "#4338ca"),
                   "desc": "Make a picture bigger and let an AI imagine what the new edges could look like: drag the edges outward or pick a shape like 16:9, "
                           "and choose from a few versions"},
    },
    "Soundboard": {
        "sounds": {"name": "Soundboard", "short": "Soundboard", "icon": "soundboard", "colors": ("#fb923c", "#db2777"),
                   "desc": "A grid of sounds you play with one click, like myinstants. Add them from a YouTube or "
                           "SoundCloud link or an mp3, favorite and search them, and play them into any output"},
        "voice": {"name": "Voice changer", "short": "Voice changer", "icon": "headphones", "colors": ("#fdba74", "#be123c"),
                  "desc": "Change your voice live through your microphone with effects like pitch, autotune, robot, radio, echo and an equalizer"},
        "transcribe": {"name": "Transcriber", "short": "Transcriber", "icon": "microphone", "colors": ("#f9a8d4", "#be185d"),
                       "desc": "Turn speech into text and subtitles: open a sound file, a video or a YouTube link and get the words as "
                               "text and as an .srt / .vtt file, made on your own PC with a Whisper speech model (downloaded once)"},
        "recorder": {"name": "Recorder", "short": "Recorder", "icon": "microphone", "colors": ("#fda4af", "#9f1239"),
                     "desc": "Record your microphone and edit the sound like in Audacity: tracks, cut / copy / paste, fades, noise reduction, "
                             "and right-click to change a recording with the voice changer (like Autotune) or an RVC voice"},
    },
    "SFTP": {
        "sftp": {"name": "SFTP", "short": "SFTP", "icon": "sftp", "colors": ("#6ee7b7", "#0e7c66"),
                 "desc": "Connect to a server over SFTP and move files between it and your computer, like FileZilla"},
        "server": {"name": "Local file server", "short": "File server", "icon": "download",
                   "colors": ("#5eead4", "#0f766e"),
                   "desc": "Share a folder with phones and other computers on your network through a temporary web "
                           "page, with a QR code, an expiry time and download/upload switches"},
    },
    "EmuTool": {
        "games": {"name": "EmuTool", "short": "EmuTool", "icon": "gamepad", "colors": ("#60a5fa", "#1e3a8a"),
                  "desc": "Your emulators and games as cover-art tiles, launched straight into the right emulator"},
        "ra": {"name": "RetroAchievements", "short": "RetroAchievements", "icon": "gamepad",
               "colors": ("#fbbf24", "#b45309"),
               "desc": "Follow a RetroAchievements profile: points, rank, recently played games, latest achievements "
                       "and what changed since you last looked"},
    },
    "Steam Wishlist Prices": {
        "prices": {"name": "Steam wishlist prices", "short": "Wishlist prices", "icon": "tag",
                   "colors": ("#56ccf2", "#2f6fdb"),
                   "desc": "Compare your Steam wishlist prices with the lowest key prices"},
        "pick": {"name": "Steam random pick", "short": "Random pick", "icon": "dice",
                 "colors": ("#7dd3fc", "#1d4ed8"),
                 "desc": "Can't decide what to play? Let Toolbox pick a game from your Steam games for you"},
    },
    "Minecraft Tools": {
        "server": {"name": "Minecraft server info", "short": "MC server info", "icon": "cube",
                   "colors": ("#7ed957", "#2f7d32"),
                   "desc": "Look up a Minecraft server: players online, version and mods"},
        "skin": {"name": "Minecraft skin downloader", "short": "MC skin", "icon": "person",
                 "colors": ("#86efac", "#166534"), "desc": "Download a player's skin"},
        "coords": {"name": "Nether coordinates", "short": "Nether coords", "icon": "cube",
                   "colors": ("#fb923c", "#9a3412"), "desc": "Convert Overworld and Nether coordinates"},
        "mapart": {"name": "Map art", "short": "Map art", "icon": "slides", "colors": ("#a3e635", "#3f6212"),
                   "desc": "Turn pictures into Minecraft map arts"},
        "crash": {"name": "Minecraft crash analyser", "short": "MC crash analyser", "icon": "bug",
                  "colors": ("#f87171", "#991b1b"),
                  "desc": "Add a crash report and latest.log and get a plain-language guess at what crashed the game"},
    },
    "AI Upscaler": {
        "upscale": {"name": "AI upscale", "short": "AI upscale", "icon": "upscale", "colors": ("#c4a1ff", "#6d3fd1"),
                    "desc": "Make pictures bigger and sharper with AI (Real-ESRGAN), up to 4x, on your graphics card"},
        "compress": {"name": "Lossless compress", "short": "Compress", "icon": "convert",
                     "colors": ("#a78bfa", "#4c1d95"),
                     "desc": "Make picture, GIF and MP4 files smaller without losing any quality, pack files into archives, "
                             "or fit a video, GIF or sound under a size limit like Discord's 10, 25 or 50 MB"},
    },
    "Network Tools": {
        "connections": {"name": "Connection manager", "short": "Connections", "icon": "nodes",
                        "colors": ("#2dd4bf", "#115e59"),
                        "desc": "Every active TCP/UDP connection on this PC and the program that owns it"},
        "devices": {"name": "Network device discovery", "short": "Network devices", "icon": "nodes",
                    "colors": ("#5eead4", "#0f766e"),
                    "desc": "Find the devices on your local network and show their IP address, MAC address and name"},
        "speedtest": {"name": "Speed Test", "short": "Speed Test", "icon": "gauge", "colors": ("#38bdf8", "#0369a1"),
                      "desc": "Measure your internet speed (ping, download and upload) with the speedtest.net servers, "
                              "and keep a history of your earlier results"},
    },
    "Event Scheduler": {
        "tasks": {"name": "Event Scheduler", "short": "Event Scheduler", "icon": "calendar", "colors": ("#34d399", "#065f46"),
                  "desc": "See every scheduled task on this PC in one plain list, make a new one from a template or "
                          "from scratch, switch one off, run one now or delete it"},
        "history": {"name": "Task run history", "short": "Run history", "icon": "calendar", "colors": ("#6ee7b7", "#047857"),
                    "desc": "When each scheduled task ran and how it went, with the failed runs marked"},
    },
    "Automation Hub": {
        "rules": {"name": "Automation rules", "short": "Automation rules", "icon": "bolt", "colors": ("#fcd34d", "#b45309"),
                  "desc": "Make and test the rules that start by themselves: a time, a new file, a USB stick, a program, a hotkey, "
                          "a Discord message, a Steam game or a finished job, then the steps to do"},
        "activity": {"name": "Automation activity", "short": "Automation activity", "icon": "bolt", "colors": ("#fbbf24", "#78350f"),
                     "desc": "Every time a rule ran, what it did and what went wrong"},
        "workflow": {"name": "Workflow", "short": "Workflow", "icon": "workflow", "colors": ("#fb7185", "#9f1239"),
                     "desc": "Build your own chains of steps by dragging blocks onto a canvas and connecting them: pick files or "
                             "watch a folder, filter, scan, rename, convert, sort, zip, move, notify... Test with a dry run, then "
                             "publish it so it runs by itself"},
    },
    "RPG Maker save editor": {
        "launcher": {"name": "Game launcher", "short": "Game launcher", "icon": "gamepad", "colors": ("#86efac", "#15803d"),
                     "desc": "Your games (RPG Maker, Ren'Py, Unity, Unreal, Godot, Wolf RPG) as cover tiles: launch "
                             "them, favorite them, rename them and give them your own picture"},
        "saves": {"name": "RPG Maker save editor", "short": "RPGM saves", "icon": "gamepad", "colors": ("#6ee7b7", "#047857"),
                  "desc": "Open an RPG Maker MV or MZ save file and change gold, characters, items, switches and "
                          "variables. Pick one of your games and its newest save opens"},
        "renpy": {"name": "Ren'Py save editor", "short": "Ren'Py saves", "icon": "gamepad", "colors": ("#fda4af", "#be123c"),
                  "desc": "Open a Ren'Py save and change the game's variables (money, points, names, flags) or anything "
                          "else in the save. Pick one of your Ren'Py games and its newest save opens"},
        "wolf": {"name": "Wolf RPG saves", "short": "Wolf RPG saves", "icon": "gamepad", "colors": ("#fcd34d", "#b45309"),
                 "desc": "Find a number in a Wolf RPG save, compare two saves and change the value you found"},
    },
    "Malware Checker": {
        "scan": {"name": "Malware Checker", "short": "Malware Checker", "icon": "shield", "colors": ("#34d399", "#065f46"),
                 "desc": "Check files and folders for trojans, viruses and other malware"},
        "quarantine": {"name": "Quarantine", "short": "Quarantine", "icon": "shield", "colors": ("#fb7185", "#9f1239"),
                       "desc": "Files that were detected wait here, read-only and blocked from running, until you "
                               "restore, delete or look for copies of them"},
    },
    "Explorer Tools": {
        "unlocker": {"name": "File Unlocker", "short": "File Unlocker", "icon": "lock", "colors": ("#fbbf24", "#92400e"),
                     "desc": "Find out which program is keeping a file or folder in use, and close it"},
        "search": {"name": "Advanced Search", "short": "Advanced Search", "icon": "magnifier",
                   "colors": ("#fcd34d", "#b45309"),
                   "desc": "Search for files by name, type, size, date and the words written inside them"},
        "encryptor": {"name": "File Encryptor", "short": "File Encryptor", "icon": "lock",
                      "colors": ("#f59e0b", "#78350f"),
                      "desc": "Lock a file or a whole folder with a password, and open it again later"},
        "duplicates": {"name": "Duplicate Finder", "short": "Duplicates", "icon": "copies",
                       "colors": ("#fde68a", "#b45309"),
                       "desc": "Find files that are exactly the same, even with different names, and move the extra "
                               "copies to the Recycle Bin"},
        "sorter": {"name": "Downloads Sorter", "short": "Downloads Sorter", "icon": "folder",
                   "colors": ("#93c5fd", "#1d4ed8"),
                   "desc": "Scan every new download and move it into Images, Videos, Documents or Archives, and "
                           "keep anything uncertain for you to review"},
        "diskanalyzer": {"name": "Disk analyzer", "short": "Disk analyzer", "icon": "diskmap",
                         "colors": ("#38bdf8", "#075985"),
                         "desc": "See where the space on a drive went: a map and a sortable list of the biggest folders "
                                 "and files, with filters for old files, big videos, installers left in Downloads and "
                                 "copies of the same file. Nothing is removed unless you pick it and confirm"},
        "cleanup": {"name": "Cleanup", "short": "Cleanup", "icon": "broom", "colors": ("#a3e635", "#3f6212"),
                    "desc": "Clear temporary files, old Windows Update downloads, crash dumps, error reports and "
                            "thumbnail caches that Windows keeps and never tidies up. Scan first, tick what you want "
                            "gone, and nothing recent or in use is touched"},
    },
    "Registry Explorer": {
        "browse": {"name": "Registry browser", "short": "Registry", "icon": "tree", "colors": ("#fb923c", "#9a3412"),
                   "desc": "Browse the Windows registry with quick access to the places you use most, with undo for "
                           "every change"},
        "fixes": {"name": "Windows quick fixes", "short": "Quick fixes", "icon": "tree", "colors": ("#fdba74", "#c2410c"),
                  "desc": "Switch common Windows settings on and off in one click, like turning off Bing in Start "
                          "search or bringing back the classic right-click menu"},
        "startup": {"name": "Startup manager", "short": "Startup", "icon": "tree", "colors": ("#fbbf24", "#92400e"),
                    "desc": "See every program that starts with Windows, read what each one is in plain words, and "
                            "turn off the ones you do not need (and back on again) without deleting anything"},
    },
    "Auto Clicker": {
        "clicker": {"name": "Auto Clicker", "short": "Auto Clicker", "icon": "mouse", "colors": ("#ff8a65", "#d84315"),
                    "desc": "Click the mouse automatically at an interval you set, started and stopped with a hotkey"},
        "recorder": {"name": "Click recorder", "short": "Click recorder", "icon": "mouse", "colors": ("#fb923c", "#9a3412"),
                     "desc": "Record where you click and how long you wait, then replay it as many times as you like"},
    },
    "Auto Key Presser": {
        "presser": {"name": "Auto Key Presser", "short": "Key Presser", "icon": "keyboard",
                    "colors": ("#4dd0e1", "#00838f"),
                    "desc": "Press (or hold) a key automatically at an interval you set, started and stopped with a hotkey"},
        "macros": {"name": "Macros", "short": "Macros", "icon": "mouse", "colors": ("#22d3ee", "#0e7490"),
                   "desc": "Record and replay your own sequences of key presses and mouse clicks"},
    },
    "Calculator": {
        "calc": {"name": "Calculator", "short": "Calculator", "icon": "calculator", "colors": ("#7dd3fc", "#0369a1"),
                 "desc": "A calculator that understands maths: brackets, powers, percent, functions like sin and sqrt, and your last answer"},
        "units": {"name": "Unit converter", "short": "Unit converter", "icon": "convert", "colors": ("#7dd3fc", "#0369a1"),
                  "desc": "Convert kilograms to pounds, euros to dollars and many more lengths, weights, temperatures and speeds, with live exchange rates"},
        "distance": {"name": "Distance measurer", "short": "Distance measurer", "icon": "gauge", "colors": ("#7dd3fc", "#0369a1"),
                     "desc": "Open a picture or a map, give it a scale and measure lines, areas and angles on it"},
        "dates": {"name": "Date calculator", "short": "Date calculator", "icon": "calculator", "colors": ("#7dd3fc", "#0369a1"),
                  "desc": "Count the days between two dates, or find the date a number of days, weeks, months or years before or after another"},
    },
}

def _adult_tab_entries():
    """The 18+ Scraper has a tab per site (they are listed in videosites.SITES), so they are made on the fly."""
    from toolbox_app.tools.videosites import SITES
    tabs = {"rule34": {"name": "Rule 34 scraper", "short": "Rule 34", "icon": "download",
                       "colors": ("#ff7eb3", "#e0245e"),
                       "desc": "Search and download images and videos from Rule 34 by tags"}}
    for site in SITES:
        tabs[site["id"]] = {"name": f"{site['tab']} downloader", "short": site["tab"], "icon": "download",
                            "colors": ("#fb7185", "#9f1239"),
                            "desc": f"Download videos from {site['name']} - paste links, one per line"}
    return tabs


def _tabs_of(entry):
    eid = entry.get("id", entry["name"])
    if eid == "R34 Extractor":
        return _adult_tab_entries()
    return TAB_ENTRIES.get(eid)


# ---- what each tool remembers (Settings > Tools > "Clear saved settings") ---------------------------------
# tool id -> the keys it saves in the settings file. Only the tool's OWN settings: your keys and tokens (Settings >
# Your data), and things that are data rather than settings (your reminders, music library, game list, sounds),
# are not in here, so clearing never costs you any of those.
TOOL_SETTINGS = {
    "R34 Extractor": ("r34_amount", "sites_dest", "sites_browser"),
    "YouTube Converter": ("youtube_dest", "youtube_opts"),
    "Steam Wishlist Prices": ("steam_id", "wishlist_region", "steampick"),
    "Discord Profile Images": ("discord_dest",),
    "Minecraft Tools": ("mc_server", "mc_skin_dest", "mapart_dir"),
    "Auto Clicker": ("autoclicker", "clickrec"),
    "Auto Key Presser": ("autokey", "macros"),
    "File Converter": ("converter",),
    "Temp Mail": ("tempmail", "tempmail_state"),
    "AI Upscaler": ("upscaler", "compress"),
    "Image tools": ("bgremover", "exiftool", "imgbatch", "collage", "contactsheet", "imgwatermark", "imgcaption", "imgpdf"),
    "SFTP": ("sftp", "sftp_server"),
    "PDF Editor": ("pdfeditor",),
    "Book reader": ("bookreader",),
    "Paint": ("paint",),
    "GIF creator": ("gifcreator", "capture"),
    "Audio splitter": ("audiosplit",),
    "Clipper": ("clipper",),
    "Video trimmer": ("videotrim",),
    "Soundboard": ("soundboard", "transcriber"),
    "Reminders": ("reminders_ui",),
    "E-learning": ("elearning",),
    "RPG Maker save editor": ("rpgm_ui", "rpgm_launcher", "renpy_ui", "wolf_ui"),
    "MP3 Player": ("mp3player",),
    "EmuTool": ("emutool",),
    "Malware Checker": ("malwarechecker",),
    "ASCII Art Generator": ("asciiart",),
    "URL Shortener": ("urlshortener",),
    "Decryptor": ("decryptor",),
    "Display Manager": ("displaymanager",),
    "Registry Explorer": ("regexplorer",),
    "Network Tools": ("nettools", "speedtest"),
    "Explorer Tools": ("explorertools", "cleanup"),
    "Silly": ("silly",),
    "Calculator": ("calc_prefs",),
    "Wiki": (),
    "Webcam Filters": ("webcam",),
    "Barcode & QR Scanner": ("qrscanner",),
    "Event Scheduler": ("scheduler",),
    "Automation Hub": (),
}


def _cyoc_libraries():
    from toolbox_app import core, cyoc_engine
    return [cyoc_engine.Library(core.DATA_DIR / name) for name in ("cyoc", "writing_archive")]    # the CYOC and the Writing.com tab


# Things a tool downloads and keeps on this computer that its "Erase" button (Settings > Tools) can empty, and that
# "Clear settings" empties too. tool id -> (button text, how many items are saved, erase them all)
TOOL_DATA = {
    "CYOC reader": ("Erase saved chapters", lambda: sum(lib.saved_chapters() for lib in _cyoc_libraries()), lambda: sum(lib.erase_chapters() for lib in _cyoc_libraries())),
}


def saved_data(entry):
    """(button text, count, erase) of the downloaded data a menu entry's tool keeps, or None."""
    return TOOL_DATA.get(entry_parent(entry))


def settings_keys(entry):
    """The settings-file keys this menu entry's tool remembers (a tab of a tool counts as the tool)."""
    return TOOL_SETTINGS.get(entry_parent(entry), ())


def entry_parent(entry):
    """The id of the tool this menu entry belongs to (its own id for a normal tool)."""
    return entry.get("parent") or entry.get("id", entry["name"])


def expand_tab_entries(entries):
    """`entries` with every tool that has tabs replaced by one entry per tab (the order of the tabs is kept).
    Tabs the tool no longer has are skipped, so a rename in a tool can't leave a dead tile behind."""
    out = []
    for entry in entries:
        tabs = _tabs_of(entry)
        raw = dict.get(entry, "cls")
        if isinstance(raw, LazyClass) and not raw.loaded():
            known = set(tabs or ())              # not loaded yet: believe the list above (a test keeps it in step with TABS)
        else:
            known = {tid for tid, _label in getattr(entry["cls"], "TABS", [])}
        if not tabs or len([t for t in tabs if t in known]) < 2:
            out.append(entry)
            continue
        parent = entry.get("id", entry["name"])
        for tab_id, info in tabs.items():
            if tab_id not in known:
                continue
            item = {"name": info["name"], "short": info.get("short", info["name"]), "desc": info["desc"],
                    "cls": dict.get(entry, "cls"), "icon": info.get("icon"), "id": f"{parent}::{tab_id}",
                    "parent": parent, "tab": tab_id}
            if info.get("colors"):
                item["colors"] = info["colors"]
            if entry.get("adult"):
                item["adult"] = True
            if entry.get("secret"):
                item["secret"] = entry["secret"]
            out.append(item)
    return out
