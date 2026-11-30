"""Minecraft Tools: server lookup, player skin download, Nether <-> Overworld coordinates, and map art."""
import base64
import io
import math
import os
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import requests

from toolbox_app import resizer
from toolbox_app.core import BaseTool, lazy_import, load_config, open_folder, save_config, unique_path
from toolbox_app.theme import PALETTES, apply_theme_tree
from toolbox_app.tools.mapart_tab import MapArtTab
from toolbox_app.tools.mc_crash_tab import CrashTab

_mc = lazy_import("mcstatus")        # needs a recent Python (3.11+); build.bat installs it
MCSTATUS_ERROR = ""


class _LazyAttr:
    """`JavaServer` / `BedrockServer` that only import mcstatus when first used."""

    def __init__(self, name):
        self._name = name

    def __getattr__(self, attr):
        return getattr(getattr(_mc, self._name), attr)


JavaServer = _LazyAttr("JavaServer") if _mc is not None else None
BedrockServer = _LazyAttr("BedrockServer") if _mc is not None else None


def mcstatus_ready():
    """True when the library really imports (any import problem means 'not available')."""
    global MCSTATUS_ERROR
    if _mc is None:
        return False
    try:
        _mc.JavaServer  # noqa: B018 - forces the import
    except Exception as exc:  # noqa: BLE001
        MCSTATUS_ERROR = f"{exc.__class__.__name__}: {exc}"
        return False
    return True


UA = {"User-Agent": "Mozilla/5.0 (Toolbox)"}
NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}$")
FORGE_SERVER_ONLY = "<not required for client>"


# ============================ coordinates (pure logic) ============================
def convert_coords(x, z, to_nether):
    """Overworld -> Nether divides X and Z by 8 (rounded down to a block);
    Nether -> Overworld multiplies them by 8. Y is not changed by portals."""
    if to_nether:
        return math.floor(x / 8), math.floor(z / 8)
    return math.floor(x * 8), math.floor(z * 8)


NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def parse_coords_text(text):
    """Pull coordinates out of pasted text: '100 64 -200', or the F3+C clipboard line
    '/execute in minecraft:the_nether run tp @s 12.5 70.0 -25.3 90.0 0.0'.
    Returns (x, y, z, dimension) where dimension is 'nether', 'overworld' or None."""
    t = text.strip()
    low = t.lower()
    dim = "nether" if "the_nether" in low else "overworld" if "overworld" in low else None
    m = re.search(r"tp\s+@s\s+(.*)", t, re.I)
    nums = NUM_RE.findall(m.group(1) if m else t)
    if len(nums) < 3:
        return None
    return float(nums[0]), float(nums[1]), float(nums[2]), dim


def fmt_num(v):
    return str(int(v)) if float(v).is_integer() else f"{v:.2f}".rstrip("0").rstrip(".")


# ================================ server lookup ==================================
def split_players(sample_names, query_names, online):
    """Choose the best player list and say how complete it is."""
    names = list(query_names) if query_names else [n for n in sample_names if n]
    if names and query_names:
        return names, ""
    if names and online > len(names):
        return names, f"The server only shares {len(names)} of {online} names."
    if not names and online:
        return [], "The server doesn't share who is online."
    return names, ""


def lookup_java(address, timeout=5):
    server = JavaServer.lookup(address, timeout=timeout)
    status = server.status(tries=2)
    query = None
    try:                                         # full list + plugins, only if the server enables it
        server.timeout = 2
        query = server.query(tries=1)
    except Exception:                            # noqa: BLE001 - query is optional
        query = None
    host, port = server.address.host, server.address.port
    sample = [p.name for p in (status.players.sample or [])]
    qnames = list(query.players.list) if query else []
    players, players_note = split_players(sample, qnames, status.players.online)

    mods, mods_note = [], ""
    fd = status.forge_data
    if fd is not None:
        for m in fd.mods:
            if m.name.lower() in ("minecraft", "forge"):
                continue
            ver = "" if m.marker in (FORGE_SERVER_ONLY, "", "ANY", "OHNOES       ") else m.marker
            mods.append(f"{m.name} {ver}".strip())
        if fd.truncated:
            mods_note = "The server cut the mod list short, so it may be incomplete."
    elif status.is_modded:
        mods_note = "The server says it is modded but doesn't share its mod list."
    plugins = list(query.software.plugins) if query else []
    software = None
    if query:
        software = query.software.brand
        if software == "vanilla":
            software = None
    icon = None
    if status.icon and "," in status.icon:
        try:
            icon = base64.b64decode(status.icon.split(",", 1)[1])
        except Exception:                        # noqa: BLE001
            icon = None
    return {
        "edition": "Java", "online": True, "host": host, "port": port,
        "latency": status.latency, "version": status.version.name,
        "protocol": status.version.protocol, "motd": status.motd.to_plain(),
        "players_online": status.players.online, "players_max": status.players.max,
        "players": players, "players_note": players_note,
        "mods": mods, "mods_note": mods_note, "plugins": plugins,
        "software": software, "secure_chat": status.enforces_secure_chat,
        "map": query.map_name if query else None, "gamemode": None,
        "query": bool(query), "icon": icon,
    }


def lookup_bedrock(address, timeout=5):
    server = BedrockServer.lookup(address, timeout=timeout)
    status = server.status(tries=2)
    return {
        "edition": "Bedrock", "online": True, "host": server.address.host, "port": server.address.port,
        "latency": status.latency, "version": status.version.name,
        "protocol": status.version.protocol, "motd": status.motd.to_plain(),
        "players_online": status.players.online, "players_max": status.players.max,
        "players": [], "players_note": "Bedrock servers don't share player names." if status.players.online else "",
        "mods": [], "mods_note": "", "plugins": [], "software": status.version.brand,
        "secure_chat": None, "map": status.map_name, "gamemode": status.gamemode,
        "query": False, "icon": None,
    }


def friendly_error(e):
    """A short, readable reason for a failed lookup."""
    import socket
    if isinstance(e, (TimeoutError, socket.timeout)):
        return "no reply (timed out)"
    if isinstance(e, socket.gaierror):
        return "that address could not be found"
    if isinstance(e, ConnectionRefusedError):
        return "connection refused (nothing is listening on that port)"
    return str(e).strip() or e.__class__.__name__


def report_lines(info):
    """The 'key: value' facts shown under the server name."""
    rows = [("Status", f"Online • {info['latency']:.0f} ms"),
            ("Edition", info["edition"]),
            ("Address", f"{info['host']}:{info['port']}"),
            ("Version", f"{info['version']} (protocol {info['protocol']})"),
            ("Players", f"{info['players_online']} / {info['players_max']}")]
    if info.get("software"):
        rows.append(("Software", info["software"]))
    if info.get("gamemode"):
        rows.append(("Game mode", info["gamemode"]))
    if info.get("map"):
        rows.append(("World", info["map"]))
    if info.get("secure_chat") is not None:
        rows.append(("Secure chat", "Required" if info["secure_chat"] else "Not enforced"))
    if info["edition"] == "Java":
        rows.append(("Full query", "Enabled" if info["query"] else "Disabled (full player list/plugins hidden)"))
    return rows


# ================================= skins (logic) =================================
def lookup_profile(name_or_uuid):
    """Mojang account lookup. Returns {'id','name','skin_url','slim','cape_url'}."""
    text = name_or_uuid.strip()
    if UUID_RE.match(text):
        uuid = text.replace("-", "").lower()
    else:
        if not NAME_RE.match(text):
            raise ValueError("A Minecraft name is 1-16 letters, numbers or underscores.")
        r = None
        for _ in range(2):
            r = requests.get(f"https://api.minecraftservices.com/minecraft/profile/lookup/name/{text}",
                             headers=UA, timeout=20)
            if r.status_code != 403:             # Mojang sometimes answers 403 at random: retry once
                break
        if r.status_code in (404, 204):
            raise ValueError(f'No Minecraft Java account is called "{text}".')
        if r.status_code == 429:
            raise ValueError("Mojang is rate limiting requests. Wait a minute and try again.")
        r.raise_for_status()
        uuid = r.json()["id"]
    r = requests.get(f"https://sessionserver.mojang.com/session/minecraft/profile/{uuid}",
                     headers=UA, timeout=20)
    if r.status_code in (404, 204):
        raise ValueError("No Minecraft account was found for that UUID.")
    if r.status_code == 429:
        raise ValueError("Mojang is rate limiting requests (it allows one lookup per player per "
                         "minute). Wait a minute and try again.")
    r.raise_for_status()
    return parse_profile(r.json())


def parse_profile(data):
    import json
    textures = {}
    for prop in data.get("properties", []):
        if prop.get("name") == "textures":
            textures = json.loads(base64.b64decode(prop["value"]).decode("utf-8")).get("textures", {})
    skin = textures.get("SKIN") or {}
    cape = textures.get("CAPE") or {}
    return {"id": data["id"], "name": data["name"], "skin_url": skin.get("url"),
            "slim": (skin.get("metadata") or {}).get("model") == "slim",
            "cape_url": cape.get("url")}


def fetch_bytes(url):
    r = requests.get(url.replace("http://", "https://", 1), headers=UA, timeout=30)
    r.raise_for_status()
    return r.content


def _crop(img, box, f):
    x1, y1, x2, y2 = box
    return img.crop((int(x1 * f), int(y1 * f), int(x2 * f), int(y2 * f)))


def normalize_skin(img):
    """64x32 (old) skins -> 64x64 with the left arm/leg mirrored from the right ones."""
    from PIL import Image, ImageOps
    img = img.convert("RGBA")
    f = img.width / 64
    if img.height * 2 == img.width:              # old 2:1 format
        full = Image.new("RGBA", (img.width, img.width), (0, 0, 0, 0))
        full.paste(img, (0, 0))
        for src, dst in (((4, 16, 8, 20), (20, 48)), ((8, 16, 12, 20), (24, 48)),
                         ((0, 20, 4, 32), (16, 52)), ((4, 20, 8, 32), (20, 52)),
                         ((8, 20, 12, 32), (24, 52)), ((12, 20, 16, 32), (28, 52)),
                         ((44, 16, 48, 20), (36, 48)), ((48, 16, 52, 20), (40, 48)),
                         ((40, 20, 44, 32), (32, 52)), ((44, 20, 48, 32), (36, 52)),
                         ((48, 20, 52, 32), (40, 52)), ((52, 20, 56, 32), (44, 52))):
            piece = ImageOps.mirror(_crop(img, src, f))
            full.paste(piece, (int(dst[0] * f), int(dst[1] * f)))
        return full
    return img


def render_front(skin, slim=False):
    """A flat front view (head, body, arms, legs, with outer layers) of a skin."""
    from PIL import Image
    skin = normalize_skin(skin)
    f = skin.width / 64
    aw = 3 if slim else 4
    canvas = Image.new("RGBA", (int(16 * f), int(32 * f)), (0, 0, 0, 0))

    def put(box, at):
        piece = _crop(skin, box, f)
        canvas.alpha_composite(piece, (int(at[0] * f), int(at[1] * f)))

    put((8, 8, 16, 16), (4, 0))
    put((20, 20, 28, 32), (4, 8))
    put((44, 20, 44 + aw, 32), (4 - aw, 8))
    put((36, 52, 36 + aw, 64), (12, 8))
    put((4, 20, 8, 32), (4, 20))
    put((20, 52, 24, 64), (8, 20))
    put((40, 8, 48, 16), (4, 0))                 # hat
    put((20, 36, 28, 48), (4, 8))                # jacket
    put((44, 36, 44 + aw, 48), (4 - aw, 8))      # sleeves
    put((52, 52, 52 + aw, 64), (12, 8))
    put((4, 36, 8, 48), (4, 20))                 # pants
    put((4, 52, 8, 64), (8, 20))
    return canvas


def render_head(skin, size=256):
    from PIL import Image
    skin = normalize_skin(skin)
    f = skin.width / 64
    head = _crop(skin, (8, 8, 16, 16), f)
    head.alpha_composite(_crop(skin, (40, 8, 48, 16), f))
    return head.resize((size, size), Image.NEAREST)


def safe_name(text):
    return re.sub(r"[^\w.\-]+", "_", text).strip("._") or "player"


# ===================================== the tool ===================================
class MinecraftTool(BaseTool):
    TITLE = "Minecraft tools"
    TABS = [("server", "Server info"), ("skin", "Skin downloader"), ("coords", "Nether coordinates"),
            ("mapart", "Map art"), ("crash", "Crash analyser")]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self._photos = {}
        self.nb = ttk.Notebook(self.body)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(8, 8))
        self.server_tab = tk.Frame(self.nb)
        self.skin_tab = tk.Frame(self.nb)
        self.coord_tab = tk.Frame(self.nb)
        self.pal = PALETTES["light"]
        self.map_tab = MapArtTab(self.nb, lambda w: apply_theme_tree(w, self.pal))
        self.nb.add(self.server_tab, text="  Server info  ")
        self.nb.add(self.skin_tab, text="  Skin downloader  ")
        self.nb.add(self.coord_tab, text="  Nether coordinates  ")
        self.nb.add(self.map_tab, text="  Map art  ")
        self.crash_tab = CrashTab(self.nb)
        apply_theme_tree(self.crash_tab, self.pal)
        self.nb.add(self.crash_tab, text="  Crash analyser  ")
        self.register_tabs(self.nb, [("server", self.server_tab), ("skin", self.skin_tab),
                                     ("coords", self.coord_tab), ("mapart", self.map_tab),
                                     ("crash", self.crash_tab)])
        self.build_server_tab()
        self.build_skin_tab()
        self.build_coord_tab()
        self.start_polling()

    def apply_theme_extras(self, pal):
        self.pal = pal
        crash = getattr(self, "crash_tab", None)
        if crash is not None:
            crash.recolor(pal)

    # ------------------------------------------------------------------ server tab
    def build_server_tab(self):
        t = self.server_tab
        self.srv_busy = False
        self.srv_info = None
        form = tk.Frame(t)
        form.pack(fill="x", padx=10, pady=(12, 0))
        tk.Label(form, text="Server address:").pack(side="left")
        self.addr_var = tk.StringVar(value=load_config().get("mc_server", ""))
        e = tk.Entry(form, textvariable=self.addr_var, width=34, font=("Segoe UI", 11))
        e.pack(side="left", padx=8, ipady=2)
        e.bind("<Return>", lambda ev: self.lookup_server())
        self.edition_var = tk.StringVar(value="Java")
        ttk.Combobox(form, state="readonly", width=8, textvariable=self.edition_var,
                     values=["Java", "Bedrock"]).pack(side="left")
        self.srv_btn = tk.Button(form, text="Look up", width=10, font=("Segoe UI", 10, "bold"),
                                 command=self.lookup_server)
        self.srv_btn.pack(side="left", padx=8)
        self.copy_btn = tk.Button(form, text="Copy report", state="disabled", command=self.copy_report)
        self.copy_btn.pack(side="left")
        self.srv_status = tk.Label(t, text="Type an address like play.example.net or mc.example.com:25570, "
                                           "then click Look up.", anchor="w", fg="#666666",
                                   wraplength=740, justify="left")
        self.srv_status.pack(fill="x", padx=12, pady=(4, 0))

        head = tk.Frame(t)
        head.pack(fill="x", padx=10, pady=(10, 0))
        self.icon_lbl = tk.Label(head, text="", width=9, height=4)
        self.icon_lbl.pack(side="left", padx=(0, 10))
        hb = tk.Frame(head)
        hb.pack(side="left", fill="x", expand=True)
        self.title_lbl = tk.Label(hb, text="Enter a server address above.", anchor="w",
                                  font=("Segoe UI", 13, "bold"))
        self.title_lbl.pack(fill="x")
        self.motd_lbl = tk.Label(hb, text="", anchor="w", justify="left", wraplength=600, fg="#666666")
        self.motd_lbl.pack(fill="x")

        self.facts = tk.Text(t, height=9, wrap="word", state="disabled", font=("Segoe UI", 10),
                             padx=10, pady=6, cursor="arrow")
        self.facts.pack(fill="x", padx=10, pady=(10, 0))
        resizer.make_resizable(self.facts, key="minecraft.facts", min_size=(200, 60))
        self.facts.tag_configure("key", font=("Segoe UI", 10, "bold"), tabs=("110",))
        self.facts.configure(tabs=("110",))

        lists = tk.Frame(t)
        lists.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        lists.grid_columnconfigure(0, weight=1, uniform="l")
        lists.grid_columnconfigure(1, weight=1, uniform="l")
        lists.grid_rowconfigure(0, weight=1)
        self.players_box, self.players_list, self.players_note = self._list_panel(lists, 0, "Players online")
        self.mods_box, self.mods_list, self.mods_note = self._list_panel(lists, 1, "Mods / plugins")
        self.players_list.bind("<Double-Button-1>", self.player_to_skin)

        tk.Label(t, text="Tip: double-click a player name to open their skin.", anchor="w",
                 fg="#666666").pack(fill="x", padx=12, pady=(6, 8))

    def _list_panel(self, parent, col, title):
        box = tk.LabelFrame(parent, text=title)
        box.grid(row=0, column=col, sticky="nsew", padx=(0, 6) if col == 0 else (6, 0))
        note = tk.Label(box, text="", anchor="w", justify="left", fg="#666666", wraplength=330)
        note.pack(side="bottom", fill="x", padx=8, pady=(0, 4))
        inner = tk.Frame(box)
        inner.pack(fill="both", expand=True, padx=6, pady=6)
        lb = tk.Listbox(inner, height=8, activestyle="none", exportselection=False)
        sb = ttk.Scrollbar(inner, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        lb.pack(side="left", fill="both", expand=True)
        return box, lb, note

    def lookup_server(self):
        if self.srv_busy:
            return
        addr = self.addr_var.get().strip()
        if not addr:
            self.srv_status.config(text="Type a server address first.")
            return
        if JavaServer is None or (isinstance(JavaServer, _LazyAttr) and not mcstatus_ready()):
            self.title_lbl.config(text="The Minecraft library isn't installed")
            self.srv_status.config(
                text="Server lookups need the 'mcstatus' library. Close the Toolbox, run  py -m pip install "
                     "--upgrade mcstatus  (or run build.bat), then start it again."
                     + (f"  [{MCSTATUS_ERROR}]" if MCSTATUS_ERROR else ""))
            return
        addr = re.sub(r"^\w+://", "", addr).strip("/ ")
        save_config({"mc_server": addr})
        self.srv_busy = True
        self.srv_btn.config(state="disabled")
        self.title_lbl.config(text=addr)
        self.motd_lbl.config(text="")
        self.srv_status.config(text=f"Contacting {addr} ... (can take up to 15 seconds)")
        bedrock = self.edition_var.get() == "Bedrock"
        threading.Thread(target=self.server_worker, args=(addr, bedrock), daemon=True).start()

    def server_worker(self, addr, bedrock):
        try:
            info = lookup_bedrock(addr) if bedrock else lookup_java(addr)
            self.post("server", addr, info)
        except Exception as e:                   # noqa: BLE001 - show any network/protocol problem
            self.post("server_error", addr, bedrock, e)

    def show_server(self, addr, info):
        self.srv_info = info
        self.title_lbl.config(text=addr)
        self.motd_lbl.config(text=re.sub(r"\s*\n\s*", "  •  ", info["motd"].strip()) or "(no description)")
        self.facts.config(state="normal")
        self.facts.delete("1.0", "end")
        rows = report_lines(info)
        for k, v in rows:
            self.facts.insert("end", k + "\t", "key")
            self.facts.insert("end", v + "\n")
        self.facts.config(state="disabled", height=len(rows) + 1)
        for lb in (self.players_list, self.mods_list):
            lb.delete(0, "end")
        for n in info["players"]:
            self.players_list.insert("end", n)
        self.players_box.config(text=f"Players online ({info['players_online']}/{info['players_max']})")
        self.players_note.config(text=info["players_note"])
        entries = [f"[mod] {m}" for m in info["mods"]] + [f"[plugin] {p}" for p in info["plugins"]]
        for line in entries:
            self.mods_list.insert("end", line)
        self.mods_box.config(text=f"Mods / plugins ({len(entries)})")
        note = info["mods_note"]
        if not entries and not note:
            note = ("Nothing shared. Vanilla servers have none, and Fabric/Paper servers usually "
                    "keep their mods and plugins private.")
        self.mods_note.config(text=note)
        if info.get("icon"):
            self.set_icon(info["icon"])
        else:
            self._photos.pop("icon", None)
            self.icon_lbl.config(image="", text="(no icon)", width=9, height=4)
        self.copy_btn.config(state="normal")
        self.srv_status.config(text=f"Done. Reply from {addr} in {info['latency']:.0f} ms.")

    def set_icon(self, data):
        try:
            from PIL import Image, ImageTk
            im = Image.open(io.BytesIO(data)).convert("RGBA").resize((64, 64), Image.NEAREST)
            photo = ImageTk.PhotoImage(im)
            self._photos["icon"] = photo
            self.icon_lbl.config(image=photo, text="", width=64, height=64)
        except Exception:                        # noqa: BLE001
            self.icon_lbl.config(image="", text="(icon)", width=9, height=4)

    def copy_report(self):
        info = self.srv_info
        if not info:
            return
        lines = [self.title_lbl.cget("text")] + [f"{k}: {v}" for k, v in report_lines(info)]
        lines.append("MOTD: " + info["motd"].strip().replace("\n", " / "))
        if info["players"]:
            lines.append("Players: " + ", ".join(info["players"]))
        if info["mods"]:
            lines.append("Mods: " + ", ".join(info["mods"]))
        if info["plugins"]:
            lines.append("Plugins: " + ", ".join(info["plugins"]))
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.srv_status.config(text="Report copied to the clipboard.")

    def player_to_skin(self, event=None):
        sel = self.players_list.curselection()
        if sel:
            self.name_var.set(self.players_list.get(sel[0]))
            self.nb.select(self.skin_tab)
            self.lookup_skin()

    # ------------------------------------------------------------------ skin tab
    def build_skin_tab(self):
        t = self.skin_tab
        self.skin_busy = False
        self.profile = None
        self.skin_bytes = self.cape_bytes = None
        form = tk.Frame(t)
        form.pack(fill="x", padx=10, pady=(12, 0))
        tk.Label(form, text="Player name:").pack(side="left")
        self.name_var = tk.StringVar()
        e = tk.Entry(form, textvariable=self.name_var, width=24, font=("Segoe UI", 11))
        e.pack(side="left", padx=8, ipady=2)
        e.bind("<Return>", lambda ev: self.lookup_skin())
        self.skin_look_btn = tk.Button(form, text="Look up", width=10, font=("Segoe UI", 10, "bold"),
                                       command=self.lookup_skin)
        self.skin_look_btn.pack(side="left")
        tk.Label(t, anchor="w", fg="#666666",
                 text="Works for Minecraft Java accounts. You can also paste a UUID.").pack(
            fill="x", padx=12, pady=(2, 0))

        opts = tk.Frame(t)
        opts.pack(fill="x", padx=10, pady=(10, 0))
        self.want_skin = tk.BooleanVar(value=True)
        self.want_head = tk.BooleanVar(value=False)
        self.want_front = tk.BooleanVar(value=False)
        self.want_cape = tk.BooleanVar(value=False)
        for text, var in (("Skin (64×64 PNG)", self.want_skin), ("Face (large PNG)", self.want_head),
                          ("Front view (PNG)", self.want_front), ("Cape (if they have one)", self.want_cape)):
            tk.Checkbutton(opts, text=text, variable=var).pack(side="left", padx=(0, 12))

        btns = tk.Frame(t)
        btns.pack(fill="x", padx=10, pady=10)
        self.skin_dl_btn = tk.Button(btns, text="Download...", width=14, state="disabled",
                                     font=("Segoe UI", 10, "bold"), command=self.download_skin)
        self.skin_dl_btn.pack(side="left")
        tk.Button(btns, text="Open folder", command=self.open_skin_dest).pack(side="right")

        box = tk.LabelFrame(t, text="Preview")
        box.pack(fill="both", expand=True, padx=10)
        self.skin_name_lbl = tk.Label(box, text="Look up a player to see their skin.", anchor="w",
                                      font=("Segoe UI", 11, "bold"))
        self.skin_name_lbl.pack(fill="x", padx=10, pady=(8, 4))
        row = tk.Frame(box)
        row.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.prev_lbls = {}
        for key, title in (("front", "Front view"), ("skin", "Skin file"), ("cape", "Cape")):
            col = tk.Frame(row)
            col.pack(side="left", anchor="n", padx=(0, 28))
            tk.Label(col, text=title, fg="#666666").pack(anchor="w")
            lbl = tk.Label(col, text="—", width=12, height=6)
            lbl.pack(anchor="w", pady=(2, 0))
            self.prev_lbls[key] = lbl
        self.skin_status = tk.Label(t, text="", anchor="w", fg="#444444", wraplength=720, justify="left")
        self.skin_status.pack(fill="x", padx=12, pady=(6, 8))
        self.skin_dest = load_config().get("mc_skin_dest")

    def open_skin_dest(self):
        if self.skin_dest and os.path.isdir(self.skin_dest):
            open_folder(self.skin_dest)
        else:
            self.skin_status.config(text="No download folder yet. Download something first.")

    def set_skin_busy(self, busy):
        self.skin_busy = busy
        self.skin_look_btn.config(state="disabled" if busy else "normal")
        self.skin_dl_btn.config(state="disabled" if busy or not self.profile else "normal")

    def lookup_skin(self):
        if self.skin_busy:
            return
        name = self.name_var.get().strip()
        if not name:
            self.skin_status.config(text="Type a player name first.")
            return
        self.profile = None
        self.set_skin_busy(True)
        self.skin_status.config(text="Looking up player ...")
        threading.Thread(target=self.skin_worker, args=(name,), daemon=True).start()

    def skin_worker(self, name):
        try:
            prof = lookup_profile(name)
            if not prof["skin_url"]:
                raise ValueError(f"{prof['name']} has no custom skin (they use a default Steve/Alex).")
            skin = fetch_bytes(prof["skin_url"])
            cape = fetch_bytes(prof["cape_url"]) if prof["cape_url"] else None
            self.post("skin", prof, skin, cape)
        except (requests.RequestException, ValueError, KeyError) as e:
            self.post("skin_error", str(e) or e.__class__.__name__)

    def show_preview(self, key, pil_img, max_w, max_h, scale_nearest=True):
        from PIL import Image, ImageTk
        s = max(1, min(max_w // pil_img.width, max_h // pil_img.height)) if scale_nearest else 1
        im = pil_img.resize((pil_img.width * s, pil_img.height * s), Image.NEAREST)
        photo = ImageTk.PhotoImage(im)
        self._photos["prev_" + key] = photo
        self.prev_lbls[key].config(image=photo, text="", width=photo.width(), height=photo.height())

    def show_skin(self, prof, skin_bytes, cape_bytes):
        from PIL import Image
        self.profile, self.skin_bytes, self.cape_bytes = prof, skin_bytes, cape_bytes
        self.skin_name_lbl.config(text=f"{prof['name']}   ({'slim' if prof['slim'] else 'classic'} arms)")
        try:
            skin = Image.open(io.BytesIO(skin_bytes)).convert("RGBA")
            self.show_preview("front", render_front(skin, prof["slim"]), 128, 256)
            self.show_preview("skin", skin, 256, 256)
        except Exception:                        # noqa: BLE001
            for k in ("front", "skin"):
                self.prev_lbls[k].config(image="", text="(preview unavailable)", width=18, height=3)
        if cape_bytes:
            try:
                cape = Image.open(io.BytesIO(cape_bytes)).convert("RGBA")
                f = cape.width / 64
                self.show_preview("cape", cape.crop((int(f), int(f), int(11 * f), int(17 * f))), 120, 192)
            except Exception:                    # noqa: BLE001
                self.prev_lbls["cape"].config(image="", text="(preview unavailable)", width=18, height=3)
        else:
            self._photos.pop("prev_cape", None)
            self.prev_lbls["cape"].config(image="", text="(no cape)", width=12, height=6)
        self.set_skin_busy(False)
        self.skin_status.config(text="Found them. Tick what you want and click Download...")

    def download_skin(self):
        if self.skin_busy or not self.profile:
            return
        wants = [self.want_skin.get(), self.want_head.get(), self.want_front.get(), self.want_cape.get()]
        if not any(wants):
            self.skin_status.config(text="Tick at least one thing to download.")
            return
        saved = load_config().get("mc_skin_dest")
        folder = filedialog.askdirectory(
            parent=self.winfo_toplevel(), title="Choose where to save",
            initialdir=saved if saved and os.path.isdir(saved) else None)
        if not folder:
            return
        save_config({"mc_skin_dest": folder})
        self.skin_dest = folder
        self.set_skin_busy(True)
        threading.Thread(target=self.save_worker, args=(dict(self.profile), self.skin_bytes, self.cape_bytes,
                                                        wants, Path(folder)), daemon=True).start()

    def save_worker(self, prof, skin_bytes, cape_bytes, wants, dest):
        want_skin, want_head, want_front, want_cape = wants
        name = safe_name(prof["name"])
        saved, notes = [], []
        try:
            from PIL import Image
            skin = None
            if want_head or want_front:
                skin = Image.open(io.BytesIO(skin_bytes)).convert("RGBA")
            if want_skin:
                p = unique_path(dest, f"{name}_skin", ".png")
                p.write_bytes(skin_bytes)
                saved.append(p.name)
            if want_head:
                p = unique_path(dest, f"{name}_face", ".png")
                render_head(skin).save(p, "PNG")
                saved.append(p.name)
            if want_front:
                p = unique_path(dest, f"{name}_front", ".png")
                front = render_front(skin, prof["slim"])
                front.resize((front.width * 16, front.height * 16), Image.NEAREST).save(p, "PNG")
                saved.append(p.name)
            if want_cape:
                if cape_bytes:
                    p = unique_path(dest, f"{name}_cape", ".png")
                    p.write_bytes(cape_bytes)
                    saved.append(p.name)
                else:
                    notes.append("this player has no cape")
            self.post("saved", saved, notes, str(dest))
        except Exception as e:                   # noqa: BLE001
            self.post("skin_error", f"Saving failed: {e}")

    # ------------------------------------------------------------------ coordinates tab
    def build_coord_tab(self):
        t = self.coord_tab
        self.dir_var = tk.StringVar(value="to_nether")
        top = tk.Frame(t)
        top.pack(fill="x", padx=14, pady=(14, 0))
        tk.Radiobutton(top, text="Overworld → Nether", variable=self.dir_var, value="to_nether",
                       command=self.recalc).pack(side="left")
        tk.Radiobutton(top, text="Nether → Overworld", variable=self.dir_var, value="to_overworld",
                       command=self.recalc).pack(side="left", padx=(16, 0))

        grid = tk.Frame(t)
        grid.pack(fill="x", padx=14, pady=(14, 0))
        self.in_title = tk.Label(grid, text="", font=("Segoe UI", 11, "bold"), anchor="w")
        self.in_title.grid(row=0, column=0, columnspan=2, sticky="w")
        self.out_title = tk.Label(grid, text="", font=("Segoe UI", 11, "bold"), anchor="w")
        self.out_title.grid(row=0, column=3, columnspan=2, sticky="w", padx=(40, 0))
        self.vars = {k: tk.StringVar() for k in "xyz"}
        self.out_vars = {k: tk.StringVar() for k in "xyz"}
        for i, k in enumerate("xyz"):
            tk.Label(grid, text=k.upper()).grid(row=i + 1, column=0, sticky="w", pady=4)
            e = tk.Entry(grid, textvariable=self.vars[k], width=14, font=("Segoe UI", 12))
            e.grid(row=i + 1, column=1, padx=8, pady=4, ipady=2)
            tk.Label(grid, text="→", font=("Segoe UI", 12)).grid(row=i + 1, column=2, padx=14)
            tk.Label(grid, text=k.upper()).grid(row=i + 1, column=3, sticky="w", padx=(40, 0))
            o = tk.Entry(grid, textvariable=self.out_vars[k], width=14, font=("Segoe UI", 12),
                         state="readonly")
            o.grid(row=i + 1, column=4, padx=8, pady=4, ipady=2)
            self.vars[k].trace_add("write", lambda *a: self.recalc())

        btns = tk.Frame(t)
        btns.pack(fill="x", padx=14, pady=(10, 0))
        tk.Button(btns, text="Paste coordinates", command=self.paste_coords).pack(side="left")
        tk.Button(btns, text="Swap (use result as input)", command=self.swap_coords).pack(side="left", padx=8)
        tk.Button(btns, text="Copy result", command=self.copy_coords).pack(side="left")
        tk.Button(btns, text="Clear", command=self.clear_coords).pack(side="left", padx=8)

        self.coord_note = tk.Label(t, text="", anchor="w", justify="left", wraplength=700,
                                   font=("Segoe UI", 10))
        self.coord_note.pack(fill="x", padx=16, pady=(14, 0))
        tk.Label(t, anchor="w", justify="left", fg="#666666", wraplength=700,
                 text="How it works: 1 block in the Nether = 8 blocks in the Overworld (X and Z only; "
                      "Y stays the same). 'Paste coordinates' understands plain numbers like "
                      "\"120 64 -300\" and the line you get from F3 + C in-game, and picks the right "
                      "direction from the dimension in it.").pack(fill="x", padx=16, pady=(10, 0))
        self.recalc()

    def recalc(self):
        to_nether = self.dir_var.get() == "to_nether"
        self.in_title.config(text="Overworld" if to_nether else "Nether")
        self.out_title.config(text="Nether" if to_nether else "Overworld")
        vals = {}
        for k in "xyz":
            try:
                vals[k] = float(self.vars[k].get().strip().replace(",", "."))
            except ValueError:
                vals[k] = None

        def put(k, text):
            self.out_vars[k].set(text)
        if vals["x"] is None or vals["z"] is None:
            for k in "xyz":
                put(k, "")
            self.coord_note.config(text="Type X and Z (Y is optional) to convert.")
            self.last_result = None
            return
        ox, oz = convert_coords(vals["x"], vals["z"], to_nether)
        put("x", fmt_num(ox))
        put("z", fmt_num(oz))
        put("y", fmt_num(vals["y"]) if vals["y"] is not None else "")
        self.last_result = (ox, vals["y"], oz)
        note = []
        if to_nether:
            note.append(f"Build your Nether portal at X {fmt_num(ox)}, Z {fmt_num(oz)}.")
            if vals["y"] is not None and vals["y"] > 118:
                note.append("Careful: the Nether's ceiling is at Y 127, so a portal that high can't exist there.")
            elif vals["y"] is not None and vals["y"] < 1:
                note.append("Careful: Y below 1 is in the Nether's bedrock floor, pick a higher Y.")
        else:
            note.append(f"That Nether spot lines up with the Overworld area X {fmt_num(ox)} to "
                        f"{fmt_num(ox + 7)}, Z {fmt_num(oz)} to {fmt_num(oz + 7)} "
                        "(each Nether block covers 8×8 Overworld blocks).")
        self.coord_note.config(text="  ".join(note))

    def paste_coords(self):
        try:
            text = self.clipboard_get()
        except tk.TclError:
            self.coord_note.config(text="The clipboard is empty.")
            return
        parsed = parse_coords_text(text)
        if not parsed:
            self.coord_note.config(text="Couldn't find three numbers (X Y Z) in the clipboard.")
            return
        x, y, z, dim = parsed
        if dim == "nether":
            self.dir_var.set("to_overworld")
        elif dim == "overworld":
            self.dir_var.set("to_nether")
        for k, v in zip("xyz", (x, y, z)):
            self.vars[k].set(fmt_num(v))
        self.recalc()

    def swap_coords(self):
        res = getattr(self, "last_result", None)
        if not res:
            return
        x, y, z = res
        self.dir_var.set("to_overworld" if self.dir_var.get() == "to_nether" else "to_nether")
        self.vars["x"].set(fmt_num(x))
        self.vars["y"].set("" if y is None else fmt_num(y))
        self.vars["z"].set(fmt_num(z))
        self.recalc()

    def copy_coords(self):
        res = getattr(self, "last_result", None)
        if not res:
            return
        x, y, z = res
        text = f"{fmt_num(x)} {fmt_num(y) if y is not None else '~'} {fmt_num(z)}"
        self.clipboard_clear()
        self.clipboard_append(text)
        self.coord_note.config(text=f"Copied: {text}")

    def clear_coords(self):
        for k in "xyz":
            self.vars[k].set("")
        self.recalc()

    # ------------------------------------------------------------------ messages from threads
    def handle_message(self, msg):
        kind = msg[0]
        if kind == "server":
            self.srv_busy = False
            self.srv_btn.config(state="normal")
            self.show_server(msg[1], msg[2])
        elif kind == "server_error":
            self.srv_busy = False
            self.srv_btn.config(state="normal")
            addr, bedrock, err = msg[1:]
            self.srv_info = None
            self.copy_btn.config(state="disabled")
            self.title_lbl.config(text=addr)
            self.motd_lbl.config(text="")
            self.facts.config(state="normal")
            self.facts.delete("1.0", "end")
            self.facts.insert("end", "Status\t", "key")
            self.facts.insert("end", "Offline or unreachable\n")
            self.facts.config(state="disabled", height=3)
            for lb in (self.players_list, self.mods_list):
                lb.delete(0, "end")
            self.players_note.config(text="")
            self.mods_note.config(text="")
            self.icon_lbl.config(image="", text="", width=9, height=4)
            hint = " Check the address" + ("" if bedrock else ", or try the Bedrock edition") + "."
            detail = friendly_error(err)
            self.srv_status.config(text=f"Couldn't get a reply from {addr}: {detail}.{hint}")
        elif kind == "skin":
            self.show_skin(msg[1], msg[2], msg[3])
        elif kind == "skin_error":
            self.set_skin_busy(False)
            self.skin_status.config(text=msg[1])
        elif kind == "saved":
            saved, notes, dest = msg[1:]
            self.set_skin_busy(False)
            text = f"Saved {', '.join(saved) or 'nothing'} in {dest}"
            if notes:
                text += " (" + "; ".join(notes) + ")"
            self.skin_status.config(text=text)
