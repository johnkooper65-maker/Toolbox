"""Light/dark color palettes and the code that recolors every widget."""
import colorsys
import tkinter as tk


PALETTES = {
    "light": {
        "bg": "#f3f4f6", "surface": "#ffffff", "fg": "#1f2328", "muted": "#5f6672",
        "link": "#1a5fb4", "accent": "#2563eb", "accent_fg": "#ffffff", "accent_hover": "#1d4ed8",
        "button": "#e3e6eb", "button_hover": "#d5d9e0", "border": "#cfd4dc",
        "select": "#cfe0ff", "row_good": "#e3f4e6", "row_warn": "#fdf3e0", "track_off": "#c4cad3",
    },
    "dark": {
        "bg": "#16181d", "surface": "#1f232a", "fg": "#e6e8eb", "muted": "#9aa3af",
        "link": "#6ea8ff", "accent": "#3b82f6", "accent_fg": "#ffffff", "accent_hover": "#2f6fdb",
        "button": "#2b313b", "button_hover": "#38404d", "border": "#3a414c",
        "select": "#2f4a7d", "row_good": "#1d3a2a", "row_warn": "#3d3220", "track_off": "#4a5262",
    },
}


# ---- extra colour schemes + accent colours (Settings window) -----------------------------
# name -> (hue, saturation, default accent colour); None = the original palette
SCHEMES = {
    "Default": None,
    "Ocean": (208, 0.32, "#0284c7"),
    "Forest": (140, 0.24, "#16a34a"),
    "Sunset": (18, 0.38, "#ea580c"),
    "Berry": (305, 0.26, "#c026d3"),
    "Graphite": (215, 0.07, "#64748b"),
    "Casino": (350, 0.34, "#c81e3a"),                     # these four are won in the slot machine (slots_unlocks.SCHEME_UNLOCKS)
    "Cosmic": (262, 0.40, "#7c5cff"),
    "Singularity": (275, 0.10, "#b9b9ff"),
    "Winter": (200, 0.30, "#3fa7d6"),
    "Brick": (12, 0.34, "#b5472a"),                       # bought with Alpha coins in the House (36.3)
    "Alpha": (44, 0.40, "#e0a800"),
}
# name -> colour; None = whatever the scheme's own accent is
ACCENTS = {"Auto": None, "Blue": "#2563eb", "Purple": "#7c3aed", "Pink": "#db2777", "Red": "#dc2626",
           "Orange": "#ea580c", "Green": "#16a34a", "Teal": "#0d9488", "Slate": "#64748b"}


def _px(n):
    """A pixel size scaled for 4K / high-DPI screens (see dpi.py)."""
    from toolbox_app import dpi
    return dpi.px(n)


def _hls(h, s, l):
    r, g, b = colorsys.hls_to_rgb(h / 360.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def _rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    """Blend colour a towards colour b (t = 0 -> a, 1 -> b)."""
    ra, rb = _rgb(a), _rgb(b)
    return "#%02x%02x%02x" % tuple(round(ra[i] + (rb[i] - ra[i]) * t) for i in range(3))


def luminance(color):
    r, g, b = (c / 255.0 for c in _rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


_PALETTE_CACHE = {}


def valid_color(color):
    return isinstance(color, str) and len(color) == 7 and color.startswith("#") and \
        all(c in "0123456789abcdefABCDEF" for c in color[1:])


def custom_scheme_spec(color):
    """(hue, saturation, accent) for a scheme made from any colour: the colour tints the background."""
    r, g, b = (c / 255.0 for c in _rgb(color))
    h, _l, s = colorsys.rgb_to_hls(r, g, b)
    return (h * 360.0, min(0.42, max(0.06, s * 0.5)), color.lower())


HIGH_CONTRAST = False                    # set by access.apply()
REDUCE_MOTION = False                    # animations jump to their end instead (access.apply())
FOCUS_RING = False                       # a visible outline on whatever has the keyboard focus (access.apply())


def build_palette(mode, scheme="Default", accent=None, scheme_color="", text=""):
    """The palette for light/dark mode, a colour scheme and an optional custom accent colour.
    scheme "Custom" builds the scheme from `scheme_color` (any colour)."""
    text = text if valid_color(text) else ""
    key = (mode, scheme, accent, scheme_color if scheme == "Custom" else "", HIGH_CONTRAST, text)
    if key in _PALETTE_CACHE:
        return _PALETTE_CACHE[key]
    mode = mode if mode in PALETTES else "light"
    if HIGH_CONTRAST:                                    # Settings > Accessibility: colours and accent are fixed
        from toolbox_app import access
        pal = access.contrast_palette(mode)
        _PALETTE_CACHE[key] = pal
        LINK_COLORS.add(pal["link"].lower())
        MUTED_COLORS.add(pal["muted"].lower())
        return pal
    pal = dict(PALETTES[mode])
    spec = custom_scheme_spec(scheme_color) if scheme == "Custom" and valid_color(scheme_color) \
        else SCHEMES.get(scheme)
    default_accent = None
    if spec:
        h, sat, default_accent = spec
        if mode == "light":
            pal.update(bg=_hls(h, sat, .95), surface=_hls(h, sat * .5, .99), button=_hls(h, sat * .7, .89),
                       button_hover=_hls(h, sat * .7, .84), border=_hls(h, sat * .6, .80),
                       track_off=_hls(h, sat * .5, .77))
        else:
            pal.update(bg=_hls(h, sat, .085), surface=_hls(h, sat, .125), button=_hls(h, sat, .18),
                       button_hover=_hls(h, sat, .24), border=_hls(h, sat * .8, .25),
                       track_off=_hls(h, sat * .8, .31))
    color = accent or default_accent
    if color:
        pal["accent"] = color
        pal["accent_hover"] = mix(color, "#000000", .15)
        pal["accent_fg"] = "#ffffff" if luminance(color) < .6 else "#111111"
        pal["link"] = mix(color, "#000000", .15) if mode == "light" else mix(color, "#ffffff", .38)
        pal["select"] = mix(color, pal["bg"], .78 if mode == "light" else .62)
    if spec or color:
        pal["row_good"] = mix("#2ea043", pal["bg"], .86 if mode == "light" else .78)
        pal["row_warn"] = mix("#d29922", pal["bg"], .86 if mode == "light" else .78)
    if text:                                             # the text colour found by the title-letters secret
        pal["fg"] = text
        pal["muted"] = mix(text, pal["bg"], .42)
        MUTED_COLORS.add(pal["muted"].lower())
    _PALETTE_CACHE[key] = pal
    LINK_COLORS.add(pal["link"].lower())     # so labels using the link colour are recolored later
    return pal


LINK_COLORS = {"#1a5fb4"} | {p["link"].lower() for p in PALETTES.values()}


MUTED_COLORS = {"#444444", "#666666", "#888888"} | {p["muted"].lower() for p in PALETTES.values()}


# ---- text size (Settings slider): every font in the app is scaled by TEXT_SCALE -----------------
TEXT_SCALE = 1.0
_NAMED_BASE = {}
_FONT_CACHE = {}


def set_text_scale(factor):
    global TEXT_SCALE
    TEXT_SCALE = max(0.5, min(3.0, float(factor)))


def fnt(size, *style, family="Segoe UI"):
    """A font tuple whose size follows the text-size setting (for canvas text and pop-ups)."""
    return (family, max(6, round(size * TEXT_SCALE)), *style)


def apply_named_fonts(root):
    """Scale Tk's built-in named fonts (used by buttons, tables, tabs ... that don't set a font)."""
    import tkinter.font as tkfont
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont",
                 "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont", "TkFixedFont"):
        try:
            f = tkfont.nametofont(name, root=root)
        except tk.TclError:
            continue
        if name not in _NAMED_BASE:
            _NAMED_BASE[name] = f.actual("size")
        base = _NAMED_BASE[name]
        f.configure(size=(-1 if base < 0 else 1) * max(6, round(abs(base) * TEXT_SCALE)))


def _scaled(root, base):
    """Font description `base` with its size multiplied by TEXT_SCALE."""
    key = (str(base), TEXT_SCALE)
    if key not in _FONT_CACHE:
        import tkinter.font as tkfont
        try:
            a = tkfont.Font(root=root, font=base).actual()
            size = a["size"]
            new = (-1 if size < 0 else 1) * max(6, round(abs(size) * TEXT_SCALE))
            style = [x for x, on in (("bold", a["weight"] == "bold"), ("italic", a["slant"] == "italic"),
                                     ("underline", a["underline"]), ("overstrike", a["overstrike"])) if on]
            _FONT_CACHE[key] = (a["family"], new, *style)
        except tk.TclError:
            _FONT_CACHE[key] = None
    return _FONT_CACHE[key]


def _apply_font_scale(widget):
    """Re-size one widget's font from the font it was created with."""
    try:
        base = getattr(widget, "_base_font", None)
        if base is None:
            now = str(widget.cget("font"))
            if not now:
                return
            import tkinter.font as tkfont
            if now in tkfont.names(widget):             # a named font follows apply_named_fonts by itself
                return
            base = widget._base_font = now
        new = _scaled(widget, base) if TEXT_SCALE != 1.0 else base
        if new:
            widget.configure(font=new)
    except (tk.TclError, AttributeError):
        pass


def configure_ttk(style, root, pal):
    """Colors for the themed (ttk) widgets: dropdowns, progress bars, tables, scrollbars."""
    style.configure(".", background=pal["bg"], foreground=pal["fg"])
    field = dict(fieldbackground=pal["surface"], foreground=pal["fg"], background=pal["button"],
                 arrowcolor=pal["fg"], bordercolor=pal["border"], lightcolor=pal["surface"],
                 darkcolor=pal["surface"], insertcolor=pal["fg"])
    for name in ("TCombobox", "TSpinbox"):
        style.configure(name, **field)
        style.map(name,
                  fieldbackground=[("readonly", pal["surface"]), ("disabled", pal["button"])],
                  foreground=[("readonly", pal["fg"]), ("disabled", pal["muted"])],
                  background=[("readonly", pal["button"]), ("active", pal["button_hover"])],
                  selectbackground=[("readonly", pal["surface"])],
                  selectforeground=[("readonly", pal["fg"])])
    style.configure("TProgressbar", troughcolor=pal["button"], background=pal["accent"],
                    bordercolor=pal["border"], lightcolor=pal["accent"], darkcolor=pal["accent"])
    for name in ("Horizontal.TScale", "Vertical.TScale"):
        style.configure(name, background=pal["accent"], troughcolor=pal["button"], bordercolor=pal["border"],
                        lightcolor=pal["accent"], darkcolor=pal["accent"], focuscolor=pal["accent"])
        style.map(name, background=[("active", pal["accent_hover"])])
    style.configure("TScrollbar", background=pal["button"], troughcolor=pal["bg"],
                    bordercolor=pal["bg"], arrowcolor=pal["fg"], lightcolor=pal["button"],
                    darkcolor=pal["button"])
    style.map("TScrollbar", background=[("active", pal["button_hover"])])
    style.configure("Treeview", background=pal["surface"], fieldbackground=pal["surface"],
                    foreground=pal["fg"], bordercolor=pal["border"], lightcolor=pal["border"],
                    darkcolor=pal["border"], rowheight=round(_px(26) * TEXT_SCALE))
    style.map("Treeview", background=[("selected", pal["select"])],
              foreground=[("selected", pal["fg"])])
    style.configure("Treeview.Heading", background=pal["button"], foreground=pal["fg"],
                    relief="flat", padding=_px(4))
    style.map("Treeview.Heading", background=[("active", pal["button_hover"])])
    style.configure("TNotebook", background=pal["bg"], bordercolor=pal["border"], tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background=pal["button"], foreground=pal["fg"], padding=(_px(8), _px(5)),
                    bordercolor=pal["border"])
    style.map("TNotebook.Tab", background=[("disabled", pal["bg"]), ("selected", pal["surface"]),
                                           ("active", pal["button_hover"])],
              foreground=[("disabled", pal["muted"]), ("selected", pal["fg"])])
    # drop-down list of the comboboxes
    root.option_add("*TCombobox*Listbox.background", pal["surface"])
    root.option_add("*TCombobox*Listbox.foreground", pal["fg"])
    root.option_add("*TCombobox*Listbox.selectBackground", pal["select"])
    root.option_add("*TCombobox*Listbox.selectForeground", pal["fg"])


def configure_accent_ttk(style, pal):
    """Only the accent-coloured parts of the themed (ttk) widgets - cheap enough to run many times a second
    (RGB mode)."""
    style.configure("TProgressbar", background=pal["accent"], lightcolor=pal["accent"], darkcolor=pal["accent"])
    for name in ("Horizontal.TScale", "Vertical.TScale"):
        style.configure(name, background=pal["accent"], lightcolor=pal["accent"], darkcolor=pal["accent"],
                        focuscolor=pal["accent"])
        style.map(name, background=[("active", pal["accent_hover"])])


def refresh_accent(widget, pal):
    """Repaint just the accent colour (main-action buttons, focus outlines, switches, sliders) on a widget and
    everything inside it. Unlike apply_theme_tree this leaves canvases (the menu, the tools' pictures) alone, so it
    is light enough to run for the smooth colour change of RGB mode."""
    cls = widget.winfo_class()
    try:
        if cls == "Button":
            if "bold" in str(widget.cget("font")).lower():
                hovered = str(widget.cget("bg")) == getattr(widget, "_hover_bg", None)
                widget._base_bg, widget._hover_bg = pal["accent"], pal["accent_hover"]
                widget.configure(bg=widget._hover_bg if hovered else widget._base_bg, fg=pal["accent_fg"],
                                 activebackground=pal["accent_hover"], activeforeground=pal["accent_fg"])
        elif cls in ("Entry", "Spinbox", "Text", "Listbox"):
            if not getattr(widget, "_attention", False):
                widget.configure(highlightcolor=pal["accent"])
        elif cls == "Scale":
            widget.configure(activebackground=pal["accent"])
        elif cls == "Canvas":
            hook = getattr(widget, "refresh_accent", None)
            if hook is not None:
                hook(pal)
    except tk.TclError:
        pass
    for child in widget.winfo_children():
        refresh_accent(child, pal)


def _style_button(w, pal):
    accent = "bold" in str(w.cget("font")).lower()  # bold buttons are the main actions
    base = pal["accent"] if accent else pal["button"]
    hover = pal["accent_hover"] if accent else pal["button_hover"]
    fg = pal["accent_fg"] if accent else pal["fg"]
    w._base_bg, w._hover_bg = base, hover
    w.configure(bg=base, fg=fg, activebackground=hover, activeforeground=fg,
                disabledforeground=pal["muted"], relief="flat", bd=0, highlightthickness=2 if FOCUS_RING else 0,
                highlightbackground=base, highlightcolor=pal["accent"] if not accent else pal["fg"],
                cursor="hand2")
    if not getattr(w, "_hover_bound", False):
        w._hover_bound = True
        w.bind("<Enter>", lambda e, b=w: str(b.cget("state")) != "disabled"
               and b.configure(bg=b._hover_bg), add="+")
        w.bind("<Leave>", lambda e, b=w: b.configure(bg=b._base_bg), add="+")


LAST_PAL = {}                                       # the palette used last (for things that colour themselves later)
ALERT_RED, ALERT_YELLOW = "#e5173f", "#facc15"
ALERT_WIDTH = 4


def _reddish(color):
    """True for a clearly red colour (so a red warning box would not stand out against it)."""
    try:
        r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    except (ValueError, TypeError, IndexError):
        return False
    h, l, sat = colorsys.rgb_to_hls(r, g, b)
    return sat > .25 and .08 < l < .92 and (h < 25 / 360 or h > 335 / 360)


def attention_color(pal):
    """The colour of the 'fill this in' box: red, or yellow when the whole look is already red."""
    if any(_reddish(pal.get(k, "")) for k in ("bg", "surface", "accent")):
        return ALERT_YELLOW
    return ALERT_RED


def paint_attention(widget, pal=None):
    """Draw the thick box around an entry that still has to be filled in."""
    pal = pal or LAST_PAL
    if not pal:
        return
    color = attention_color(pal)
    try:
        from toolbox_app import dpi
        width = dpi.px(ALERT_WIDTH)
    except Exception:                               # noqa: BLE001
        width = ALERT_WIDTH
    widget.configure(highlightthickness=width, highlightbackground=color, highlightcolor=color)


def apply_theme_tree(widget, pal, bgc=None):
    """Recolor a widget and everything inside it (and apply the text-size setting to its font).
    A Frame with `_card = True` becomes a raised "card" (surface colour + thin border) and everything inside
    it is painted on that colour; a Frame with `_line = True` is a thin divider line."""
    if pal is not LAST_PAL:
        LAST_PAL.clear()
        LAST_PAL.update(pal)
    if getattr(widget, "_keep_colors", False):             # painted by hand (the Safe Mode bar): leave it alone
        return
    cls = widget.winfo_class()
    if cls in ("Label", "Button", "Entry", "Text", "Listbox", "Checkbutton", "Radiobutton", "Spinbox",
               "Labelframe", "TCombobox", "TSpinbox", "TEntry", "Menubutton", "Message"):
        _apply_font_scale(widget)
    if getattr(widget, "_card", False):
        bgc = pal["surface"]
    bg = bgc or pal["bg"]
    try:
        if cls in ("Frame", "Toplevel", "Tk"):
            if getattr(widget, "_line", False):
                widget.configure(bg=pal["border"])
            elif getattr(widget, "_card", False):
                widget.configure(bg=bg, highlightthickness=1, highlightbackground=pal["border"],
                                 highlightcolor=pal["border"])
            else:
                widget.configure(bg=bg)
        elif cls == "Labelframe":
            widget.configure(bg=bg, fg=pal["fg"])
        elif cls == "Label":
            now = str(widget.cget("fg")).lower()
            fg = pal["link"] if now in LINK_COLORS else pal["muted"] if now in MUTED_COLORS else pal["fg"]
            fg = getattr(widget, "_fg_override", None) or fg      # e.g. the header clock's own colour
            widget.configure(bg=bg, fg=fg)
        elif cls in ("Button", "Menubutton"):
            if not getattr(widget, "_own_style", False):
                _style_button(widget, pal)
        elif cls == "Menu" and not getattr(widget, "_own_style", False):   # drop-down lists of Menubuttons
            widget.configure(bg=pal["surface"], fg=pal["fg"], activebackground=pal["select"],
                             activeforeground=pal["fg"], disabledforeground=pal["muted"], bd=1, relief="flat")
        elif cls in ("Entry", "Spinbox"):
            widget.configure(bg=pal["surface"], fg=pal["fg"], insertbackground=pal["fg"],
                             disabledbackground=pal["button"], disabledforeground=pal["muted"],
                             readonlybackground=pal["surface"], selectbackground=pal["select"],
                             selectforeground=pal["fg"], relief="flat", highlightthickness=1,
                             highlightbackground=pal["border"], highlightcolor=pal["accent"])
            if getattr(widget, "_attention", False):
                paint_attention(widget, pal)
        elif cls == "Text":
            widget.configure(bg=pal["surface"], fg=pal["fg"], insertbackground=pal["fg"],
                             selectbackground=pal["select"], selectforeground=pal["fg"],
                             relief="flat", highlightthickness=1,
                             highlightbackground=pal["border"], highlightcolor=pal["accent"])
        elif cls == "Listbox":
            widget.configure(bg=pal["surface"], fg=pal["fg"], selectbackground=pal["select"],
                             selectforeground=pal["fg"], relief="flat", highlightthickness=1,
                             highlightbackground=pal["border"], highlightcolor=pal["accent"])
        elif cls in ("Checkbutton", "Radiobutton"):
            widget.configure(bg=bg, fg=pal["fg"], activebackground=bg,
                             activeforeground=pal["fg"], selectcolor=pal["button"] if bgc else pal["surface"],
                             disabledforeground=pal["muted"], highlightthickness=0)
        elif cls == "Scale":
            widget.configure(bg=bg, fg=pal["fg"], troughcolor=pal["button"],
                             activebackground=pal["accent"], highlightthickness=0, bd=0, relief="flat")
        elif cls == "Scrollbar":
            widget.configure(bg=pal["button"], troughcolor=pal["bg"],
                             activebackground=pal["button_hover"], highlightthickness=0)
        elif cls == "Canvas" and hasattr(widget, "recolor"):
            widget.recolor(pal)
            if bgc and not getattr(widget, "_own_bg", False):
                widget.configure(bg=bgc)
    except tk.TclError:
        pass
    for child in widget.winfo_children():
        apply_theme_tree(child, pal, bgc)


class ToggleSwitch(tk.Canvas):
    """A small animated on/off switch."""
    W, H = 56, 28

    def __init__(self, parent, on=False, command=None, pal=None):
        super().__init__(parent, width=self.W, height=self.H, bd=0, highlightthickness=0,
                         cursor="hand2", takefocus=1)
        self.on = on
        self.command = command
        self.pal = pal or PALETTES["light"]
        self._pos = 1.0 if on else 0.0
        self.bind("<Button-1>", self.toggle)
        self.bind("<space>", self.toggle)                      # keyboard: Tab to a switch, Space or Enter flips it
        self.bind("<Return>", self.toggle)
        self.bind("<FocusIn>", lambda e: self.draw())
        self.bind("<FocusOut>", lambda e: self.draw())
        self.draw()

    def recolor(self, pal):
        self.pal = pal
        self.configure(bg=pal["bg"])
        self.draw()

    def refresh_accent(self, pal):
        self.pal = pal
        if self.on:
            self.draw()

    def draw(self):
        self.delete("all")
        track = self.pal["accent"] if self.on else self.pal["track_off"]
        h, w = self.H, self.W
        self.create_oval(0, 0, h, h, fill=track, outline=track)
        self.create_oval(w - h, 0, w, h, fill=track, outline=track)
        self.create_rectangle(h / 2, 0, w - h / 2, h, fill=track, outline=track)
        x = 3 + self._pos * (w - h)
        self.create_oval(x, 3, x + h - 6, h - 3, fill="#ffffff", outline="")
        if FOCUS_RING and self.focus_get() is self:
            self.create_rectangle(1, 1, w - 1, h - 1, outline=self.pal["fg"], width=2)

    def toggle(self, event=None):
        self.on = not self.on
        self._animate(1.0 if self.on else 0.0)
        if self.command:
            self.command(self.on)

    def _animate(self, target):
        if REDUCE_MOTION:
            self._pos = target
            self.draw()
            return
        step = 0.2 if target > self._pos else -0.2
        self._pos = min(1.0, max(0.0, self._pos + step))
        self.draw()
        if abs(self._pos - target) > 1e-6:
            self.after(16, lambda: self._animate(target))
