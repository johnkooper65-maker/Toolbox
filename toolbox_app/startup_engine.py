"""Startup manager engine (no Tk): what starts with Windows, what each thing is, and turning things off and on.

Where things start from:
  * the "Run" keys of the registry (this user, all users, and 32-bit programs on 64-bit Windows)
  * the Startup folders (this user, all users)
Turning one off is done the way Task Manager does it: a small note in `...\\Explorer\\StartupApproved\\...` says
"disabled". The entry itself is never deleted, so turning it on again is always possible, and every change goes
through the Registry Explorer's `Changer`, so it can be undone from there as well.

Everything works on any backend of registry_engine (MemoryBackend in the tests). The folders are listed through an
injected function so this can be tested without Windows.
"""
import os
import re
import struct
import sys
import time

from toolbox_app import registry_engine as re_

RUN_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32_PATH = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
HKCU, HKLM = "HKEY_CURRENT_USER", "HKEY_LOCAL_MACHINE"

# where the entries come from: id -> (hive, key, the StartupApproved sub key, label, who it is for)
RUN_SOURCES = (
    ("hkcu_run", HKCU, RUN_PATH, "Run", "Registry (only you)", "user"),
    ("hklm_run", HKLM, RUN_PATH, "Run", "Registry (everyone on this PC)", "machine"),
    ("hklm_run32", HKLM, RUN32_PATH, "Run32", "Registry, 32-bit programs (everyone)", "machine"),
)
FOLDER_SOURCES = (
    ("user_folder", HKCU, "StartupFolder", "Startup folder (only you)", "user"),
    ("common_folder", HKLM, "StartupFolder", "Startup folder (everyone on this PC)", "machine"),
)
SKIP_FILES = {"desktop.ini", "thumbs.db"}


# ------------------------------------------------------------------------------------------------ what a command runs
def exe_of(command):
    """The program a start-up command runs, without its arguments ('"C:\\A B\\x.exe" -min' -> 'C:\\A B\\x.exe')."""
    text = os.path.expandvars((command or "").strip())
    if not text:
        return ""
    if text[0] == '"':
        end = text.find('"', 1)
        return text[1:end] if end > 0 else text[1:]
    m = re.match(r"^(.*?\.(?:exe|bat|cmd|com|lnk|scr|msc|vbs|js|ps1|ahk|jar))(?:\s|$)", text, re.I)
    if m:
        return m.group(1)
    return text.split(" ", 1)[0]


def program_name(command):
    """A short, readable name of a start-up command: the file name without its folder and extension."""
    exe = exe_of(command).replace("/", "\\")
    base = exe.rsplit("\\", 1)[-1]
    stem = base.rsplit(".", 1)[0] if "." in base else base
    return stem or (command or "").strip()[:40]


# ------------------------------------------------------------------------------------------------ "what is this?"
# (words to look for in the name or the command, title, what it is, advice). The first match wins, so the more
# specific ones come first. advice: "off" = fine to turn off, "keep" = leave it on, "maybe" = your choice.
KNOWN = (
    (("securityhealth", "windows security notification", "windowsdefender", "msmpeng"), "Windows Security",
     "The icon in the tray that shows whether Windows' own virus protection is working.", "keep"),
    (("onedrive",), "Microsoft OneDrive",
     "Keeps your Desktop, Documents and Pictures folders in sync with your Microsoft cloud storage. Turning it off stops the "
     "syncing, your files stay where they are.", "maybe"),
    (("msteams", "teams.exe", "ms-teams", "com.squirrel.teams"), "Microsoft Teams",
     "Chat and video calls for work or school. It starts so you get messages straight away. You can still open it yourself.", "off"),
    (("skype",), "Skype", "The old Microsoft chat and calling app. It starts so you can be called straight away.", "off"),
    (("outlook",), "Microsoft Outlook", "Starts your mail program so new mail and reminders arrive straight away.", "maybe"),
    (("onenote", "onenotem"), "OneNote", "Helper of Microsoft OneNote that sends pages to your notebook.", "off"),
    (("spotify",), "Spotify", "The music app. It starts so it is ready to play. It is quick to open by hand.", "off"),
    (("discord",), "Discord", "Voice and text chat for games and communities. It starts so you appear online.", "off"),
    (("steam",), "Steam", "The game store and launcher. It starts so your friends see you and games are ready to launch.", "off"),
    (("epicgameslauncher", "epic games"), "Epic Games Launcher", "The Epic game store and launcher.", "off"),
    (("battle.net", "battlenet", "blizzard"), "Battle.net", "The Blizzard game launcher.", "off"),
    (("originwebhelperservice", "eadesktop", "ea app", "eabackground"), "EA app", "The Electronic Arts game launcher.", "off"),
    (("ubisoft", "uplay"), "Ubisoft Connect", "The Ubisoft game launcher.", "off"),
    (("gog galaxy", "galaxyclient"), "GOG Galaxy", "The GOG game launcher.", "off"),
    (("riotclient", "riot client", "valorant", "leagueclient"), "Riot Client", "The launcher for Riot games.", "off"),
    (("minecraft",), "Minecraft Launcher", "The launcher for Minecraft.", "off"),
    (("overwolf",), "Overwolf", "An overlay and add-on platform for games. It can use a lot of memory.", "off"),
    (("wallpaperengine", "wallpaper32", "wallpaper64"), "Wallpaper Engine", "Animated wallpapers. It keeps running in the background and uses some power.", "maybe"),
    (("dropbox",), "Dropbox", "Keeps your Dropbox folder in sync. Turn it off and files only sync when you open it.", "maybe"),
    (("googledrive", "google drive"), "Google Drive", "Keeps your Google Drive files in sync.", "maybe"),
    (("googleupdate", "google update", "googlecrashhandler"), "Google Update", "Keeps Chrome and other Google programs up to date.", "keep"),
    (("microsoftedgeupdate", "msedge", "edgeupdate"), "Microsoft Edge", "Edge, or the thing that updates it. Starting early makes Edge open faster.", "maybe"),
    (("brave", "bravesoftware"), "Brave browser", "Starts the Brave browser early so it opens faster, or updates it.", "off"),
    (("opera",), "Opera browser", "Starts the Opera browser early, or updates it.", "off"),
    (("firefox", "mozilla"), "Firefox", "Updates Firefox or starts a helper for it.", "maybe"),
    (("adobe", "acrobat", "creative cloud", "ccxprocess"), "Adobe", "Updater or helper of an Adobe program (Creative Cloud, Acrobat). Programs still work without it.", "off"),
    (("jusched", "javaupdate", "java update", "jucheck"), "Java Update", "Checks for new versions of Java.", "off"),
    (("itunes", "ipodservice", "applemobile", "apple", "appleupdate"), "iTunes / Apple helper", "Helper for iTunes and for Apple phones. Only needed when you plug in an iPhone or iPod.", "off"),
    (("zoom",), "Zoom", "Video meetings. It starts so Zoom is ready to join a meeting.", "off"),
    (("slack",), "Slack", "Workplace chat. It starts so you get messages straight away.", "maybe"),
    (("whatsapp",), "WhatsApp", "The desktop version of WhatsApp.", "maybe"),
    (("telegram",), "Telegram", "The desktop version of Telegram.", "maybe"),
    (("signal",), "Signal", "The desktop version of Signal.", "maybe"),
    (("teamviewer",), "TeamViewer", "Remote control of this PC by someone with your ID and password. Turn it off if you do not use it.", "maybe"),
    (("anydesk",), "AnyDesk", "Remote control of this PC. Turn it off if you do not use it.", "maybe"),
    (("realtek", "rthdv", "ravbg", "ravcpl", "hd audio", "nahimic", "waves", "maxxaudio"), "Audio driver helper",
     "A helper of the sound card (Realtek and similar). Turning it off can remove the sound settings icon; sound itself keeps working.", "maybe"),
    (("nvidia", "nvbackend", "nvcontainer", "nvtray", "geforce"), "NVIDIA", "Helper of the NVIDIA graphics card and GeForce Experience (game settings, overlay, updates).", "maybe"),
    (("amdow", "radeon", "amd", "cnext", "atieclxx"), "AMD Radeon", "Helper of the AMD graphics card (settings and game overlay).", "maybe"),
    (("igfx", "intel", "igfxtray", "persistence", "hkcmd"), "Intel", "Helper of Intel graphics, wireless or other Intel parts.", "maybe"),
    (("logitech", "lghub", "lcore", "setpoint"), "Logitech", "The software for Logitech mice, keyboards and webcams. Buttons you set up may stop working without it.", "maybe"),
    (("razer", "synapse"), "Razer", "The software for Razer mice, keyboards and lights. Custom lights and buttons need it.", "maybe"),
    (("icue", "corsair"), "Corsair iCUE", "The software for Corsair lights, fans and keyboards.", "maybe"),
    (("steelseries", "ggs"), "SteelSeries GG", "The software for SteelSeries headsets and mice.", "maybe"),
    (("msi", "afterburner", "dragoncenter", "mystic"), "MSI software", "MSI Afterburner (fan and clock settings) or MSI Center. Your saved settings need it to be applied at start.", "maybe"),
    (("asus", "armoury", "armory", "aura"), "ASUS software", "ASUS Armoury Crate or lighting software.", "maybe"),
    (("hp", "hpsmart", "hpsupport"), "HP software", "Helper of HP software (support, printers).", "off"),
    (("dell", "supportassist"), "Dell software", "Dell support and update helpers.", "off"),
    (("lenovo", "vantage"), "Lenovo software", "Lenovo Vantage and other Lenovo helpers.", "off"),
    (("acer",), "Acer software", "Acer care and update helpers.", "off"),
    (("vmware", "vmnet"), "VMware", "Helper of VMware virtual machines (network, shared folders).", "maybe"),
    (("virtualbox", "vboxtray"), "VirtualBox", "Helper of VirtualBox virtual machines.", "maybe"),
    (("docker",), "Docker Desktop", "Runs containers for developers. It takes a lot of memory.", "off"),
    (("sunshine", "parsec", "moonlight"), "Game streaming", "A game streaming program that starts so it can be reached.", "maybe"),
    (("cortana",), "Cortana", "Microsoft's old voice assistant.", "off"),
    (("yourphone", "phonelink", "phone link"), "Phone Link", "Connects your phone to Windows (messages, photos, calls).", "off"),
    (("gamebar", "xbox", "gamingservices"), "Xbox / Game Bar", "The Xbox app or the Windows Game Bar.", "off"),
    (("widgets",), "Windows Widgets", "The news and weather panel.", "off"),
    (("ctfmon",), "Text input (ctfmon)", "Windows' own input helper for the on-screen keyboard, handwriting and language bar.", "keep"),
    (("sidebar",), "Windows Sidebar", "The old Vista sidebar with gadgets.", "off"),
    (("cmd.exe", "powershell", "wscript", "cscript", "mshta"), "A script", "A script or command that runs when you sign in. Check where it comes from before you leave it on.", "maybe"),
    (("toolbox",), "Toolbox", "This program starting with Windows.", "maybe"),
    (("avast", "avg", "avira", "bitdefender", "kaspersky", "mcafee", "norton", "eset", "malwarebytes", "sophos", "trend micro", "webroot"),
     "Antivirus", "A virus protection program. Leave it on unless you use another one.", "keep"),
    (("ccleaner",), "CCleaner", "A cleaning program that starts to remind you to clean.", "off"),
    (("winrar", "7zip", "7-zip"), "Archive program", "A helper of a zip program.", "off"),
    (("bonjour", "mdnsresponder"), "Bonjour", "Apple's network helper that finds printers and other devices.", "off"),
    (("pushbullet", "airdroid", "kdeconnect"), "Phone helper", "Connects your phone to this PC.", "maybe"),
    (("nordvpn", "expressvpn", "protonvpn", "surfshark", "openvpn", "wireguard", "mullvad", "cyberghost"), "VPN", "The program of a VPN service. It starts so it can connect when you want.", "maybe"),
    (("cloudflare", "warp"), "Cloudflare WARP", "A private DNS / VPN helper.", "maybe"),
    (("autohotkey", ".ahk"), "AutoHotkey script", "One of your own scripts that sets up keyboard shortcuts.", "keep"),
    (("sharex",), "ShareX", "A screenshot and screen recording tool.", "maybe"),
    (("lightshot", "greenshot", "snagit"), "Screenshot tool", "A screenshot tool that waits for its shortcut key.", "maybe"),
    (("everything.exe", "everything"), "Everything", "A very fast file search. It waits in the background.", "maybe"),
    (("powertoys",), "PowerToys", "Microsoft's extra tools (FancyZones, Run, shortcuts). They only work while it runs.", "maybe"),
    (("flux", "f.lux"), "f.lux", "Makes the screen warmer in the evening.", "maybe"),
    (("obs",), "OBS Studio", "Screen recording and streaming. It only needs to start when you use it.", "off"),
    (("rainmeter",), "Rainmeter", "Desktop widgets and skins.", "maybe"),
    (("greenshot",), "Greenshot", "A screenshot tool.", "maybe"),
    (("kodi", "plex", "vlc"), "Media program", "A media player or media server that starts so it is ready.", "off"),
    (("qbittorrent", "utorrent", "bittorrent", "transmission"), "Torrent program", "A torrent client that starts to continue downloads.", "maybe"),
)

ADVICE_TEXT = {
    "keep": "Best left on.",
    "off": "Safe to turn off. The program still works, it only stops starting by itself.",
    "maybe": "Your choice: turn it off if you do not use it every day.",
    "unknown": "Not a program Toolbox knows. Look at where the file is stored before you decide.",
}


def _hit(word, hay, tokens):
    """A short plain word must be a whole word of the text (so 'obs' is not found in 'jobs'); a long one may be part of it."""
    if len(word) < 6 and re.fullmatch(r"[a-z0-9]+", word):
        return word in tokens
    return word in hay


def describe(name, command=""):
    """(title, what it is, advice) for a start-up item. Known programs get their own text, the rest a careful guess
    from where the file is stored."""
    exe = exe_of(command).replace("/", "\\")
    parts = exe.split("\\")
    # only the name, the program's own name and the folder it lives in are looked at (not the whole path: user names
    # and drive folders must not make a program look like another one)
    hay = " ".join([(name or ""), parts[-1], parts[-2] if len(parts) > 2 else ""]).lower()
    tokens = set(re.split(r"[^a-z0-9]+", hay))
    for words, title, text, advice in KNOWN:
        if any(_hit(w, hay, tokens) for w in words):
            return title, text, advice
    exe = exe.lower()
    if "\\windows\\system32\\" in exe or "\\windows\\syswow64\\" in exe or exe.endswith("\\windows\\explorer.exe"):
        return ("Part of Windows", "A file that comes with Windows. Leave it unless you know why you would turn it off.", "keep")
    if "\\program files" in exe:
        return ("An installed program", "A program you (or an installer) put in Program Files. It starts with Windows so it is ready, "
                "or to check for updates. Turning it off is usually safe.", "maybe")
    if "\\appdata\\" in exe:
        return ("A program in your user folder", "A program that installed itself for your user only (many chat, game and update programs "
                "do). Turning it off is usually safe.", "maybe")
    if "\\temp\\" in exe or "\\downloads\\" in exe:
        return ("Started from a temporary or Downloads folder",
                "Real programs rarely start from here. If you do not know it, look at the file before you leave it on.", "unknown")
    return ("Unknown program", "Toolbox does not know this one. Look at the file it starts (Open location) and search its name online "
            "if you are not sure.", "unknown")


# ------------------------------------------------------------------------------------------------ the approval flag
def approved_value(enabled, now=None):
    """The 12 bytes Windows keeps in StartupApproved: 02.. = on, 03.. = off (followed by when it was turned off)."""
    if enabled:
        return bytes([2]) + bytes(11)
    stamp = int(((time.time() if now is None else now) + 11644473600) * 10000000)       # Windows file time
    return bytes([3, 0, 0, 0]) + struct.pack("<Q", stamp)


def is_enabled(data):
    """Whether a StartupApproved value says the item runs. No value (or something unreadable) means it does."""
    if isinstance(data, (bytes, bytearray)) and len(data) >= 1:
        return not (data[0] & 1)
    return True


def _approved_path(sub):
    return APPROVED + "\\" + sub


def _enabled_of(backend, hive, sub, name):
    try:
        got = backend.get(hive, _approved_path(sub), name) if backend.key_exists(hive, _approved_path(sub)) else None
    except re_.RegError:
        got = None
    return is_enabled(got[1]) if got and got[0] == "REG_BINARY" else True


# ------------------------------------------------------------------------------------------------ listing
def default_folders(environ=None):
    """[(source id, folder)] of the Startup folders that exist on this PC."""
    env = environ if environ is not None else os.environ
    out = []
    appdata, common = env.get("APPDATA"), env.get("PROGRAMDATA")
    tail = os.path.join("Microsoft", "Windows", "Start Menu", "Programs", "Startup")
    if appdata:
        out.append(("user_folder", os.path.join(appdata, tail)))
    if common:
        out.append(("common_folder", os.path.join(common, tail)))
    return out


def list_folder(path):
    """The file names in a folder (an empty list when it is missing)."""
    try:
        return sorted(os.listdir(path), key=str.lower)
    except OSError:
        return []


def entries(backend, folders=None, lister=list_folder):
    """Everything that starts with Windows: a list of dicts with
    id, name, command, source, where, scope ('user' or 'machine'), kind ('run' or 'folder'), enabled,
    hive/path/value (where it is stored), approved (hive, sub key, name), title, text, advice, program."""
    out = []
    for sid, hive, path, sub, label, scope in RUN_SOURCES:
        try:
            if not backend.key_exists(hive, path):
                continue
            values = backend.values(hive, path)
        except re_.RegError:
            continue
        for name, vtype, data in values:
            if not name or vtype not in ("REG_SZ", "REG_EXPAND_SZ"):
                continue
            command = str(data)
            title, text, advice = describe(name, command)
            out.append({"id": sid + "|" + name, "name": name, "command": command, "source": sid, "where": label,
                        "scope": scope, "kind": "run", "hive": hive, "path": path, "value": name,
                        "enabled": _enabled_of(backend, hive, sub, name), "approved": (hive, sub, name),
                        "title": title, "text": text, "advice": advice, "program": exe_of(command)})
    folder_list = folders if folders is not None else default_folders()
    meta = {f[0]: f for f in FOLDER_SOURCES}
    for sid, folder in folder_list:
        if sid not in meta:
            continue
        _sid, hive, sub, label, scope = meta[sid]
        for fname in lister(folder):
            if fname.lower() in SKIP_FILES:
                continue
            full = os.path.join(folder, fname)
            stem = fname.rsplit(".", 1)[0] if "." in fname else fname
            title, text, advice = describe(stem, '"%s"' % full)
            out.append({"id": sid + "|" + fname, "name": stem, "command": full, "source": sid, "where": label,
                        "scope": scope, "kind": "folder", "hive": None, "path": folder, "value": fname,
                        "enabled": _enabled_of(backend, hive, sub, fname), "approved": (hive, sub, fname),
                        "title": title, "text": text, "advice": advice, "program": full})
    out.sort(key=lambda e: (not e["enabled"], e["name"].lower()))
    return out


def summary(items):
    """'7 programs start with Windows, 3 are turned off.'"""
    on = sum(1 for e in items if e["enabled"])
    off = len(items) - on
    if not items:
        return "Nothing starts with Windows from the places Toolbox looks at."
    return "%d start%s with Windows%s." % (on, "s" if on == 1 else "", (", %d turned off" % off) if off else "")


# ------------------------------------------------------------------------------------------------ changing
def set_enabled(changer, entry, enabled):
    """Turn a start-up item on or off (as one undoable change). Needs the changer's group to be open."""
    hive, sub, name = entry["approved"]
    changer.set_value(hive, _approved_path(sub), name, "REG_BINARY", approved_value(enabled))


def label_for(entry, enabled):
    return ("Started with Windows again: " if enabled else "Stopped from starting with Windows: ") + entry["name"]


def apply(changer, entry, enabled):
    """Turn an item on or off as one undoable change. Returns the group."""
    return changer.run(label_for(entry, enabled), lambda c: set_enabled(c, entry, enabled))


def needs_admin(entry):
    """Items for everyone on the PC are changed in HKEY_LOCAL_MACHINE, which Windows only lets an administrator change."""
    return entry["scope"] == "machine"


def find(items, entry_id):
    return next((e for e in items if e["id"] == entry_id), None)


def explorer_args(entry):
    """What to start to show the file of an item in a File Explorer window (Windows only), or None."""
    target = entry["program"]
    if not target or sys.platform != "win32":
        return None
    return ["explorer", "/select," + target.replace("/", "\\")]
