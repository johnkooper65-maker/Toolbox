"""The Settings window (gear button): a side menu with one page per topic - Appearance, Size & text,
Start-up, Updates (with the version) and Your data."""
import queue
import re
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from toolbox_app.registry import saved_data
from toolbox_app import themes
from toolbox_app import access, achievements, apikeys, backup, clock, core, diagnostics, dpi, filetypes, i18n, notify, patchnotes, plugin_engine, portable, rgbmode, repair, rollback, safemode, settings_search, system, update, winintegration, quick_launcher
from toolbox_app.scroll import ScrollFrame
from toolbox_app.about import VERSION
from toolbox_app.theme import ACCENTS, SCHEMES, ToggleSwitch, build_palette, fnt

UI = "Segoe UI"


class Swatch(tk.Canvas):
    """A round colour dot that can be clicked; the selected one gets a ring."""

    def __init__(self, parent, color, command, tip=""):
        super().__init__(parent, width=30, height=30, bd=0, highlightthickness=0, cursor="hand2")
        self.color, self.command, self.selected, self.pal = color, command, False, None
        self.bind("<Button-1>", lambda e: command())
        self.tip = tip
        self.draw()

    def recolor(self, pal):
        self.pal = pal
        self.configure(bg=pal["bg"])
        self.draw()

    def set_selected(self, on):
        self.selected = on
        self.draw()

    def draw(self):
        self.delete("all")
        if self.selected:
            ring = self.pal["fg"] if self.pal else "#000000"
            self.create_oval(1, 1, 29, 29, outline=ring, width=2)
        if self.color:
            self.create_oval(5, 5, 25, 25, fill=self.color, outline="")
        else:                                           # "automatic" - a half/half dot
            self.create_oval(5, 5, 25, 25, fill="#9ca3af", outline="")
            self.create_arc(5, 5, 25, 25, start=90, extent=180, fill="#e5e7eb", outline="")


class RgbSwatch(Swatch):
    """The 'RGB' choice: a dot painted in all the colours of the rainbow (the colour then glides through them)."""

    def __init__(self, parent, command):
        super().__init__(parent, "", command)

    def draw(self):
        self.delete("all")
        if self.selected:
            ring = self.pal["fg"] if self.pal else "#000000"
            self.create_oval(1, 1, 29, 29, outline=ring, width=2)
        slices = 12
        for i in range(slices):
            colour = rgbmode._hex(i / slices, 0.8, 1.0)
            self.create_arc(5, 5, 25, 25, start=i * 360 / slices, extent=360 / slices + 1, fill=colour,
                            outline=colour)


class NavButton(tk.Canvas):
    """One entry of the side menu: highlighted when selected, lighter highlight under the mouse."""

    def __init__(self, parent, text, command):
        super().__init__(parent, bd=0, highlightthickness=0, cursor="hand2")
        self.text, self.command = text, command
        self.selected = self.hover = False
        self.pal = None
        self.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<Configure>", lambda e: self.draw())
        self._measure()

    def _measure(self):
        f = tkfont.Font(root=self, font=fnt(10, "bold"))
        self.configure(width=f.measure(self.text) + 48, height=f.metrics("linespace") + 18)

    def _hover(self, on):
        self.hover = on
        self.draw()

    def set_selected(self, on):
        self.selected = on
        self.draw()

    def recolor(self, pal):
        self.pal = pal
        self.configure(bg=pal["bg"])
        self._measure()
        self.draw()

    def refresh_accent(self, pal):
        self.pal = pal
        if self.selected:
            self.draw()

    def draw(self):
        self.delete("all")
        pal = self.pal
        if pal is None:
            return
        w, h = max(self.winfo_width(), 2), max(self.winfo_height(), 2)
        if self.selected or self.hover:
            self.create_rectangle(6, 2, w - 6, h - 2, fill=pal["select"] if self.selected else pal["button"],
                                  outline="")
        if self.selected:
            self.create_rectangle(6, h * 0.22, 9, h * 0.78, fill=pal["accent"], outline="")
        self.create_text(22, h / 2, text=self.text, anchor="w", fill=pal["fg"],
                         font=fnt(10, "bold") if self.selected else fnt(10))


def _card(parent, title=None):
    """A bordered card (optionally with a small heading above it); returns the frame to put rows in."""
    if title:
        tk.Label(parent, text=title, font=(UI, 11, "bold"), anchor="w").pack(fill="x", pady=(18, 6))
    else:
        tk.Frame(parent, height=14).pack()
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x")
    body = tk.Frame(card)
    body.pack(fill="x", padx=16, pady=12)
    return body


def _line(parent):
    ln = tk.Frame(parent, height=1)
    ln._line = True
    ln.pack(fill="x", pady=8)


def _switch_row(parent, title, hint, on, command, enabled=True, extra=None):
    row = tk.Frame(parent)
    row.pack(fill="x", pady=3)
    text = tk.Frame(row)
    text.pack(side="left", fill="x", expand=True)
    tk.Label(text, text=title, font=(UI, 10), anchor="w").pack(fill="x")
    if hint:
        tk.Label(text, text=hint, font=(UI, 9), fg="#666666", anchor="w", justify="left",
                 wraplength=340).pack(fill="x")
    sw = ToggleSwitch(row, on=on, command=command if enabled else None)
    sw.pack(side="right", padx=(12, 0))
    if extra is not None:
        extra(row)
    if not enabled:
        sw.unbind("<Button-1>")
        sw.configure(cursor="arrow")
    return sw


AGE_QUESTION = ("The tools locked behind this switch are only meant for people of age. "
                "Are you 18 years or older?")


def confirm_age(parent, apply_theme=None):
    """The second check when the 18+ switch is turned on: a separate window with Yes / No (closing it counts as No)."""
    dlg = tk.Toplevel(parent)
    dlg.title("Age check")
    dlg.transient(parent)
    dlg.resizable(False, False)
    answer = {"yes": False}
    tk.Label(dlg, text=AGE_QUESTION, font=(UI, 11), wraplength=360, justify="left", anchor="w").pack(
        fill="x", padx=24, pady=(22, 16))
    row = tk.Frame(dlg)
    row.pack(fill="x", padx=24, pady=(0, 20))

    def finish(yes):
        answer["yes"] = yes
        dlg.destroy()

    no_btn = tk.Button(row, text="No", width=10, font=(UI, 10, "bold"), command=lambda: finish(False))
    no_btn.pack(side="right")
    yes_btn = tk.Button(row, text="Yes", width=10, font=(UI, 10), command=lambda: finish(True))
    yes_btn.pack(side="right", padx=(0, 8))
    dlg.protocol("WM_DELETE_WINDOW", lambda: finish(False))
    dlg.bind("<Escape>", lambda e: finish(False))
    if apply_theme:
        apply_theme(dlg)
    dlg.update_idletasks()
    x = parent.winfo_rootx() + max(0, (parent.winfo_width() - dlg.winfo_reqwidth()) // 2)
    y = parent.winfo_rooty() + max(0, (parent.winfo_height() - dlg.winfo_reqheight()) // 3)
    dlg.geometry(f"+{x}+{y}")
    try:
        dlg.grab_set()
    except tk.TclError:
        pass
    no_btn.focus_set()
    parent.wait_window(dlg)
    return answer["yes"]


class SettingsWindow:
    PAGES = [("appearance", "Appearance"), ("size", "Size & text"), ("accessibility", "Accessibility"),
             ("content", "Content"), ("tools", "Tools"), ("jobs", "Jobs"),
             ("startup", "Start-up"), ("windows", "Windows"), ("notifications", "Notifications"), ("updates", "Updates"),
             ("troubleshoot", "Troubleshooting"), ("patchnotes", "Patch notes"), ("data", "Your data")]
    last_page = "appearance"                            # reopen on the page you were last looking at

    def __init__(self, launcher):
        self.app = launcher
        root = launcher.root
        dlg = self.dlg = tk.Toplevel(root)
        dlg.withdraw()                                  # built out of sight, shown when it is ready (no half-drawn window)
        dlg.title("Settings")
        dlg.transient(root)
        dlg.resizable(True, True)
        footer = tk.Frame(dlg)                          # always visible, even when a page scrolls
        footer.pack(side="bottom", fill="x", padx=22, pady=(8, 14))
        self._build_search_bar(dlg)                     # the search box at the very top
        main = tk.Frame(dlg)
        main.pack(side="top", fill="both", expand=True)

        # ---- side menu
        self.side = tk.Frame(main)
        self.side.pack(side="left", fill="y", padx=(10, 10), pady=(14, 0))
        tk.Label(self.side, text="Settings", font=(UI, 17, "bold"), anchor="w").pack(
            fill="x", padx=(14, 14), pady=(0, 12))
        self.nav = {}
        for key, label in self.PAGES:
            b = NavButton(self.side, label, lambda k=key: self.show_page(k))
            b.pack(fill="x", pady=1)
            self.nav[key] = b
        divider = tk.Frame(main, width=1)
        divider._line = True
        divider.pack(side="left", fill="y")
        self.content = tk.Frame(main)
        self.content.pack(side="left", fill="both", expand=True)

        self.pages = {}
        self._sync_lock = False
        self._slide_after = {}
        self.page = None
        self._build_appearance()
        self._build_size()
        self._build_accessibility()
        self._build_content()
        self._build_tools()
        self._build_jobs()
        self._build_startup()
        self._build_windows()
        self._build_notifications()
        self._build_updates()
        self._build_troubleshoot()
        self._build_patchnotes()
        self._build_data()

        tk.Button(footer, text="Close", width=10, font=(UI, 10, "bold"),
                  command=self.close).pack(anchor="e")
        dlg.bind("<Escape>", self._escape)
        dlg.bind("<Control-f>", lambda e: (self.search_entry.focus_set(), "break")[1])
        dlg.bind("<Up>", lambda e: self._step_page(-1))
        dlg.bind("<Down>", lambda e: self._step_page(1))
        self._search_ready = True
        launcher.size_listeners.append(self.sync_sizes)
        self.refresh_marks()
        launcher.apply_theme(dlg)
        self.show_page(SettingsWindow.last_page if SettingsWindow.last_page in self.pages else "appearance")
        dlg.update_idletasks()
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        w, h = self._wanted_size()
        w, h = min(w, sw - 60), min(h, sh - 140)         # taller than the screen? then the page scrolls
        dlg.minsize(min(dpi.px(480), w), min(dpi.px(300), h))
        x = root.winfo_rootx() + (root.winfo_width() - w) // 2
        y = root.winfo_rooty() + max(10, (root.winfo_height() - h) // 3)
        x = min(max(x, 0), max(0, sw - w - 10))
        y = min(max(y, 0), max(0, sh - h - 80))
        dlg.geometry(f"{w}x{h}+{x}+{y}")
        dlg.deiconify()
        dlg.lift()

    # ---- pages
    @property
    def scroll(self):
        """The scrolling area of the page that is showing."""
        return self.pages[self.page][0]

    def _new_page(self, key, title, subtitle):
        sf = ScrollFrame(self.content)
        body = tk.Frame(sf.inner)
        body.pack(fill="x", padx=24, pady=(14, 8), anchor="nw")
        tk.Label(body, text=title, font=(UI, 16, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text=subtitle, font=(UI, 9), fg="#666666", anchor="w", justify="left",
                 wraplength=420).pack(fill="x", pady=(2, 0))
        self.pages[key] = (sf, body)
        return body

    def show_page(self, key):
        if key not in self.pages:
            return
        if self.page is not None:
            self.pages[self.page][0].pack_forget()
        self.page = key
        SettingsWindow.last_page = key
        sf = self.pages[key][0]
        sf.pack(fill="both", expand=True)
        sf.canvas.yview_moveto(0)
        for k, b in self.nav.items():
            b.set_selected(k == key)
        if key == "patchnotes" and not self._pn_started:
            self._pn_started = True
            self.load_patch_notes()

    def _step_page(self, step):
        if self.dlg.focus_get() is not None and self.dlg.focus_get().winfo_class() in ("Scale", "Entry", "Listbox"):
            return
        keys = [k for k, _ in self.PAGES]
        self.show_page(keys[(keys.index(self.page) + step) % len(keys)])

    def _wanted_size(self):
        """The window size that shows the side menu and the biggest page in full."""
        self.dlg.update_idletasks()
        side = self.side.winfo_reqwidth() + 21
        need_w = max(sf.inner.winfo_reqwidth() for sf, _ in self.pages.values())
        need_h = max(sf.inner.winfo_reqheight() for sf, _ in self.pages.values())
        side_h = self.side.winfo_reqheight() + dpi.px(84)             # the side menu must fit whole (more pages, bigger text)
        wanted_h = max(min(need_h, dpi.px(640)), side_h) + dpi.px(70)
        return side + need_w + dpi.px(18), min(wanted_h, max(dpi.px(480), self.dlg.winfo_screenheight() - dpi.px(60)))

    def _build_appearance(self):
        launcher = self.app
        body = self._new_page("appearance", "Appearance", "How Toolbox looks: light or dark, and its colours.")
        self._build_language(body)                                # first: it is the setting people look for first
        box = _card(body, "Theme")
        self.dark = _switch_row(box, "Dark mode", "Dark is the default. Switch it off for the light look.",
                                launcher.mode == "dark", self.set_dark)
        self.snow_var, _b = self._choice_row(box, "Snow falling behind the tiles", "Gentle, and off when Reduce motion is on.",
                                             self.SNOW_CHOICES, launcher.look_settings()["snow"],
                                             lambda v: launcher.set_look_setting(snow=v))
        self.snow_box = _b
        box = _card(body, "Customization hub")
        tk.Label(box, text="The colours, the clock, cursor skins and trails and the logo in one place, with previews and sorting, and what the ones you have not unlocked yet need. "
                 "(Light or dark, snow and the search bar are the switches in this page.)", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=420).pack(fill="x", pady=(0, 6))
        self.hub_btn = tk.Button(box, text="Open the Customization hub", font=(UI, 10, "bold"), padx=14, pady=4, command=self.open_hub)
        self.hub_btn.pack(anchor="w")
        box = _card(body, "Search bar")
        self.search_sw = _switch_row(box, "Show the search bar",
                                     "The bar with the rainbow at the bottom of the menu (the top in the list view). "
                                     "In the grid view you can Shift+drag it to another edge.",
                                     launcher.search_visible, lambda on: launcher.toggle_search(on))
        box = _card(body, "Colour scheme")
        tk.Label(box, text="The main colour of the backgrounds and buttons.", font=(UI, 9), fg="#666666",
                 anchor="w").pack(fill="x", pady=(0, 6))
        row = tk.Frame(box)
        row.pack(fill="x")
        self.scheme_sw = {}
        from toolbox_app import slots_unlocks
        for name, spec in SCHEMES.items():
            if not slots_unlocks.scheme_ok(name):
                continue
            color = spec[2] if spec else build_palette("light")["accent"]
            sw = Swatch(row, color, lambda n=name: self.pick_scheme(n))
            sw.pack(side="left", padx=(0, 4))
            self.scheme_sw[name] = sw
        self.scheme_custom = Swatch(row, launcher.scheme_color or "#9ca3af", self.pick_scheme_custom)
        self.scheme_custom.pack(side="left", padx=(4, 4))
        tk.Button(row, text="Custom…", font=(UI, 9), padx=8, pady=2,
                  command=self.pick_scheme_custom).pack(side="left", padx=(4, 0))
        self.scheme_name = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w")
        self.scheme_name.pack(fill="x", pady=(4, 0))
        box = _card(body, "Accent colour")
        tk.Label(box, text="Used for highlights, switches and the selected tab.", font=(UI, 9), fg="#666666",
                 anchor="w").pack(fill="x", pady=(0, 6))
        arow = tk.Frame(box)
        arow.pack(fill="x")
        self.accent_sw = {}
        for name, color in ACCENTS.items():
            sw = Swatch(arow, color, lambda n=name: self.pick_accent(n))
            sw.pack(side="left", padx=(0, 2))
            self.accent_sw[name] = sw
        self.accent_rgb = RgbSwatch(arow, self.pick_accent_rgb)
        self.accent_rgb.pack(side="left", padx=(0, 2))
        self.custom_btn = tk.Button(arow, text="Custom…", font=(UI, 9), padx=8, pady=2,
                                    command=self.pick_custom)
        self.custom_btn.pack(side="left", padx=(8, 0))
        self.accent_name = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w")
        self.accent_name.pack(fill="x", pady=(4, 0))
        self._build_clock(body)
        self._build_look_extras(body)
        self._build_caption(body)
        self.secret_box = tk.Frame(body)                          # the cards a found secret adds (cursor skins, title colours)
        self.secret_box.pack(fill="x")
        self._fill_secret_cards()

    # ---- cards that exist only once their secret was found
    def secrets_changed(self):
        """A secret was just found while Settings is open: add its card."""
        for w in self.secret_box.winfo_children():
            w.destroy()
        self._fill_secret_cards()

    def _fill_secret_cards(self):
        from toolbox_app import cursor_skins, title_colors
        box = self.secret_box
        if system.get_setting(cursor_skins.UNLOCK_SETTING, False) or self._reward_skin_ids():
            self._build_cursor_card(box)
        if self._reward_has("trail"):
            self._build_trail_card(box)
        secret_title = bool(system.get_setting("secret_title_colours", False))
        if secret_title:
            self._build_text_card(box)                       # the text colour stays behind the secret
        if secret_title or self._reward_has("logo_rgb"):
            self._build_title_card(box)                      # the logo colours: the secret, or the Daily challenge's "Rainbow logo" reward
        try:
            self.app.apply_theme(box)
        except Exception:                                    # noqa: BLE001
            pass

    @staticmethod
    def _reward_has(reward_id):
        try:
            from toolbox_app import daily_engine, daily_store
            return daily_engine.has(daily_store.state(), reward_id)
        except Exception:                                    # noqa: BLE001
            return False

    def _build_trail_card(self, parent):
        """The cursor trail (a Daily challenge reward): on / off and the style."""
        from toolbox_app import daily_engine as de, daily_store, rewards_apply
        box = _card(parent, "Cursor trail")
        tk.Label(box, text="Little sparkles follow the pointer around Toolbox and fade out when it stops.", font=(UI, 9),
                 fg="#666666", anchor="w", justify="left", wraplength=420).pack(fill="x", pady=(0, 6))
        style = daily_store.style()
        st = daily_store.state()
        on = tk.BooleanVar(value=bool(style["trail"]))
        which = tk.StringVar(value=de.pick(de.TRAILS, style["trail_style"], st, "sparkle"))

        def changed():
            daily_store.set_style(trail=bool(on.get()), trail_style=which.get())
            rewards_apply.apply_all(self.app)

        tk.Checkbutton(box, text="Show the cursor trail", variable=on, command=changed, anchor="w").pack(fill="x")
        row = tk.Frame(box)
        row.pack(fill="x", pady=(4, 0))
        have = de.unlocked_ids(st)
        for key, (name, rid, glyphs, _c) in de.TRAILS.items():
            if rid in have:
                tk.Radiobutton(row, text="%s %s" % (glyphs[0], name), value=key, variable=which, command=changed).pack(side="left", padx=(0, 8))
        locked = [t for t in de.TRAILS.values() if t[1] not in have]
        if locked:
            tk.Label(box, text="More trails are won with the Daily challenge and the slot machine.", font=(UI, 9), fg="#666666", anchor="w").pack(fill="x", pady=(4, 0))

    @staticmethod
    def _reward_skin_ids():
        """The cursor skins that Daily challenge rewards have unlocked."""
        try:
            from toolbox_app import daily_engine, daily_store
            return daily_engine.skins(daily_store.state())
        except Exception:                                    # noqa: BLE001
            return []

    def _build_cursor_card(self, parent):
        from toolbox_app import cursor_skins
        box = _card(parent, "Cursor skins")
        tk.Label(box, text="Change the pointer inside Toolbox. It follows the mouse like the normal one.", font=(UI, 9),
                 fg="#666666", anchor="w", justify="left", wraplength=420).pack(fill="x", pady=(0, 6))
        got, got_names = cursor_skins.available(bool(system.get_setting(cursor_skins.UNLOCK_SETTING, False)), self._reward_skin_ids())
        names = ["Normal pointer"] + got_names
        ids = [""] + got
        now = str(system.get_setting(cursor_skins.SETTING, "") or "")
        row = tk.Frame(box)
        row.pack(fill="x")
        self.skin_var = tk.StringVar(value=names[ids.index(now)] if now in ids else names[0])
        combo = ttk.Combobox(row, textvariable=self.skin_var, values=names, state="readonly", width=24)
        combo.pack(side="left")
        self.skin_preview = tk.Label(row, bd=0)
        self.skin_preview.pack(side="left", padx=14)

        def show(sid):
            try:
                from PIL import ImageTk
                pic = cursor_skins.render(sid, 32) if sid else None
                if pic is not None:
                    self._skin_img = ImageTk.PhotoImage(pic.resize((48, 48)))
                    self.skin_preview.configure(image=self._skin_img, text="")
                else:
                    self._skin_img = None
                    self.skin_preview.configure(image="", text="")
            except Exception:                                # noqa: BLE001
                pass

        def chosen(_e=None):
            sid = ids[names.index(self.skin_var.get())]
            hub = getattr(self.app, "secrets", None)
            if hub is not None:
                hub.set_cursor_skin(sid)
            show(sid)

        combo.bind("<<ComboboxSelected>>", chosen)
        show(now)

    def _build_text_card(self, parent):
        box = _card(parent, "Text colour")
        tk.Label(box, text="The colour of the text inside Toolbox. Pick one that suits your accent colour.", font=(UI, 9),
                 fg="#666666", anchor="w", justify="left", wraplength=420).pack(fill="x", pady=(0, 6))
        row = tk.Frame(box)
        row.pack(fill="x")
        cur = getattr(self.app, "text_color", "") or ""
        swatch = tk.Label(row, text="  Aa  ", font=(UI, 12, "bold"), relief="solid", bd=1)
        swatch.pack(side="left", padx=(0, 10))

        def show():
            now = getattr(self.app, "text_color", "") or ""
            swatch._fg_override = now or None
            if now:
                swatch.configure(fg=now)
            else:
                try:
                    swatch.configure(fg=self.app.pal["fg"])
                except Exception:                            # noqa: BLE001
                    pass

        def pick():
            start = getattr(self.app, "text_color", "") or self.app.pal["fg"]
            res = colorchooser.askcolor(color=start, parent=self.dlg, title="Text colour")
            if res and res[1]:
                self.app.set_look(text=str(res[1]).lower())
                show()

        def normal():
            self.app.set_look(text="")
            show()

        tk.Button(row, text="Pick a colour\u2026", font=(UI, 9), padx=8, pady=2, command=pick).pack(side="left", padx=(0, 6))
        tk.Button(row, text="Back to normal", font=(UI, 9), padx=8, pady=2, command=normal).pack(side="left")
        show()

    def _build_title_card(self, parent):
        from toolbox_app import title_colors as tc
        box = _card(parent, "Title colours")
        tk.Label(box, text="The letters of \u201cToolbox by Pred\u201d. Press a letter to pick its colour.", font=(UI, 9),
                 fg="#666666", anchor="w", justify="left", wraplength=420).pack(fill="x", pady=(0, 6))
        row = tk.Frame(box)
        row.pack(fill="x")
        letters = "Toolbox" + "byPred"
        self.title_btns = []
        colors = tc.load_colors()

        def refresh():
            cur = tc.load_colors()
            for i, b in enumerate(self.title_btns):
                b._fg_override = cur.get(i) or "#888888"
                b.configure(fg=b._fg_override)
            tb = getattr(self.app, "title_bar", None)
            if tb is not None:
                tb.reload()

        def pick(i):
            cur = tc.load_colors()
            res = colorchooser.askcolor(color=cur.get(i) or "#ffffff", parent=self.dlg, title="Letter colour")
            if res and res[1]:
                cur[i] = str(res[1]).lower()
                tc.save_colors(cur)
                refresh()

        for i, ch in enumerate(letters):
            b = tk.Label(row, text=ch, width=2, font=(UI, 12, "bold"), relief="solid", bd=1, cursor="hand2")
            b._fg_override = colors.get(i) or "#888888"
            b.configure(fg=b._fg_override)
            b.bind("<Button-1>", lambda e, n=i: pick(n))
            b.pack(side="left", padx=(0 if i != 7 else 10, 2))
            self.title_btns.append(b)
        actions = tk.Frame(box)
        actions.pack(fill="x", pady=(8, 0))

        def all_one():
            res = colorchooser.askcolor(parent=self.dlg, title="Colour for every letter")
            if res and res[1]:
                tc.save_colors({i: str(res[1]).lower() for i in range(tc.LETTER_COUNT)})
                refresh()

        def rainbow():
            tc.save_colors({i: tc.rainbow_color(i, 0.0) for i in range(tc.LETTER_COUNT)})
            refresh()

        def randomise():
            tc.save_colors({i: tc.random_color() for i in range(tc.LETTER_COUNT)})
            refresh()

        def reset():
            tc.save_colors({})
            refresh()

        for text, fn in (("One colour\u2026", all_one), ("Rainbow", rainbow), ("Random", randomise), ("Back to normal", reset)):
            tk.Button(actions, text=text, font=(UI, 9), padx=8, pady=2, command=fn).pack(side="left", padx=(0, 6))
        # the rainbow shimmer: the Daily challenge's "Rainbow logo" reward
        from toolbox_app import daily_engine as de, daily_store, rewards_apply
        if de.has(daily_store.state(), "logo_rgb"):
            shim = tk.BooleanVar(value=bool(daily_store.style()["logo_rgb"]))

            def shimmer():
                daily_store.set_style(logo_rgb=bool(shim.get()))
                rewards_apply.apply_all(self.app)

            tk.Checkbutton(box, text="Rainbow logo: the title keeps shimmering in every colour", variable=shim, command=shimmer, anchor="w").pack(fill="x", pady=(8, 0))
        else:
            tk.Label(box, text="Rainbow logo: a reward of the Daily challenge (the Card games in the Mini arcade).", font=(UI, 9), fg="#666666",
                     anchor="w", justify="left", wraplength=420).pack(fill="x", pady=(8, 0))

    # ---- light/dark by itself, sharing a theme (the snow choice sits in the Theme card, next to Dark mode)
    AUTO_CHOICES = (("off", "Off - I switch it myself"), ("time", "By the time of day"), ("windows", "Follow Windows"))
    SNOW_CHOICES = (("december", "Only in December"), ("always", "Always"), ("off", "Never"))

    def _choice_row(self, parent, title, hint, choices, current, command):
        """A row with a title, a hint and a drop-down list of (value, label) choices. Returns the variable."""
        row = tk.Frame(parent)
        row.pack(fill="x", pady=3)
        text = tk.Frame(row)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text=title, font=(UI, 10), anchor="w").pack(fill="x")
        if hint:
            tk.Label(text, text=hint, font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=340).pack(fill="x")
        labels = [lab for _v, lab in choices]
        var = tk.StringVar(value=next((lab for v, lab in choices if v == current), labels[0]))
        box = ttk.Combobox(row, textvariable=var, values=labels, state="readonly", width=24)
        box.pack(side="right", padx=(12, 0))
        box.bind("<<ComboboxSelected>>", lambda _e: command(next(v for v, lab in choices if lab == var.get())))
        return var, box

    def _build_look_extras(self, body):
        app = self.app
        now = app.look_settings()
        box = _card(body, "Light and dark by itself")
        self.auto_var, _b = self._choice_row(
            box, "Switch between light and dark", "While this is on, the Dark mode switch above follows it.",
            self.AUTO_CHOICES, now["auto_mode"], lambda v: app.set_look_setting(auto_mode=v))
        times = tk.Frame(box)
        times.pack(fill="x", pady=(6, 0))
        tk.Label(times, text="By the time of day: light from", font=(UI, 9)).pack(side="left")
        self.light_from = tk.StringVar(value=now["auto_light_from"])
        self.dark_from = tk.StringVar(value=now["auto_dark_from"])
        for var, text in ((self.light_from, None), (self.dark_from, "until")):
            if text:
                tk.Label(times, text=text, font=(UI, 9)).pack(side="left", padx=6)
            e = tk.Entry(times, textvariable=var, width=6, font=(UI, 10), justify="center")
            e.pack(side="left")
            e.bind("<Return>", lambda _e: self.save_auto_times())
            e.bind("<FocusOut>", lambda _e: self.save_auto_times())
        tk.Label(times, text="(hh:mm)", font=(UI, 9), fg="#666666").pack(side="left", padx=6)
        box = _card(body, "Share your theme")
        tk.Label(box, text="Save the current look (light/dark, colour scheme and accent) as a small file, or use one a "
                           "friend sent you.", font=(UI, 9), fg="#666666", anchor="w", justify="left",
                 wraplength=520).pack(fill="x", pady=(0, 6))
        row = tk.Frame(box)
        row.pack(fill="x")
        tk.Button(row, text="Export this theme...", font=(UI, 9), padx=8, command=self.export_theme).pack(side="left")
        tk.Button(row, text="Import a theme...", font=(UI, 9), padx=8, command=self.import_theme).pack(side="left", padx=8)
        self.theme_msg = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=520)
        self.theme_msg.pack(fill="x", pady=(6, 0))

    def save_auto_times(self):
        lf, df = self.light_from.get().strip(), self.dark_from.get().strip()
        fixed = []
        for text, default in ((lf, themes.DEFAULT_LIGHT_FROM), (df, themes.DEFAULT_DARK_FROM)):
            m = themes.parse_clock(text, default)
            fixed.append(f"{m // 60:02d}:{m % 60:02d}")
        self.light_from.set(fixed[0])
        self.dark_from.set(fixed[1])
        self.app.set_look_setting(auto_light_from=fixed[0], auto_dark_from=fixed[1])

    ask_save_theme = staticmethod(lambda parent, name: filedialog.asksaveasfilename(
        parent=parent, title="Export this theme", defaultextension=themes.FILE_EXT, initialfile=f"{name}{themes.FILE_EXT}",
        filetypes=[("Toolbox theme", "*" + themes.FILE_EXT)]))
    ask_open_theme = staticmethod(lambda parent: filedialog.askopenfilename(
        parent=parent, title="Import a theme", filetypes=[("Toolbox theme", "*" + themes.FILE_EXT), ("All files", "*.*")]))

    def export_theme(self):
        name = self.app.scheme if self.app.scheme != "Custom" else "Custom"
        path = type(self).ask_save_theme(self.dlg, f"Toolbox {name} {self.app.mode}")
        if not path:
            return None
        try:
            self.app.export_theme(path, f"{name} ({self.app.mode})")
        except OSError as e:
            self.theme_msg.config(text=f"Could not save the theme: {e}", fg="#c0392b")
            return None
        self.theme_msg.config(text=f"Saved {Path(path).name}.", fg="#666666")
        return path

    def import_theme(self):
        path = type(self).ask_open_theme(self.dlg)
        if not path:
            return None
        try:
            look = self.app.import_theme(path)
        except ValueError as e:
            self.theme_msg.config(text=str(e), fg="#c0392b")
            return None
        self.refresh_marks()
        self.dark.on = look["mode"] == "dark"                  # the Dark mode switch shows what the theme chose
        self.dark._pos = 1.0 if self.dark.on else 0.0
        self.dark.draw()
        self.theme_msg.config(text=f"Now using the theme \u201c{look['name']}\u201d.", fg="#666666")
        return look

    # ---- the colour of the window's title bar (only once every achievement is earned)
    def _build_caption(self, body):
        if achievements.caption_color() is None:
            return
        box = _card(body, "Window bar colour")
        tk.Label(box, text="The bar at the top of the window (Windows 11). Gold by default - your reward for earning "
                           "every achievement.", font=(UI, 9), fg="#666666", anchor="w", justify="left",
                 wraplength=520).pack(fill="x", pady=(0, 6))
        row = tk.Frame(box)
        row.pack(fill="x")
        self.caption_sw = {}
        for name, color in achievements.CAPTION_CHOICES:
            sw = Swatch(row, color, lambda c=color: self.pick_caption(c))
            sw.pack(side="left", padx=(0, 2))
            self.caption_sw[color] = sw
        tk.Button(row, text="Custom\u2026", font=(UI, 9), padx=8, pady=2,
                  command=self.pick_caption_custom).pack(side="left", padx=(8, 0))
        self._mark_caption()

    def achievements_changed(self):
        """Every achievement was just earned while Settings is open: show the bar colour card now, not next time."""
        if getattr(self, "caption_sw", None) is None and "appearance" in self.pages and achievements.caption_color() is not None:
            body = self.pages["appearance"][1]
            self._build_caption(body)
            self.app.apply_theme(body)
            self._mark_caption()

    def _mark_caption(self):
        current = achievements.caption_color()
        for color, sw in self.caption_sw.items():
            sw.pal = self.app.pal
            sw.set_selected(color.lower() == str(current).lower())

    def pick_caption(self, color):
        system.set_setting(achievements.CAPTION_SETTING, "" if color == achievements.GOLD else color)
        self.app.refresh_gold()
        self._mark_caption()

    def pick_caption_custom(self):
        picked = colorchooser.askcolor(color=achievements.caption_color(), parent=self.dlg,
                                       title="Choose the window bar colour")[1]
        if picked:
            self.pick_caption(picked.lower())

    # ---- the language
    def _build_language(self, body):
        box = _card(body, "Language")
        tk.Label(box, text="The language Toolbox is shown in. Wording that isn't translated yet stays in English.",
                 font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=340).pack(fill="x", pady=(0, 6))
        row = tk.Frame(box)
        row.pack(fill="x")
        names = [n for _c, n, _r in i18n.LANGUAGES]
        self.lang_box = ttk.Combobox(row, values=names, state="readonly", width=24)
        self.lang_box.set(i18n.name_of(system.get_setting("language", i18n.system_language())))
        self.lang_box.pack(side="left")
        self.lang_box.bind("<<ComboboxSelected>>", lambda e: self.set_language(i18n.code_for(self.lang_box.get())))

    def set_language(self, code):
        """Switch the language now: saved, and every window that is open is redrawn in it."""
        if code not in i18n.CODES:
            return False
        system.set_setting("language", code)
        i18n.set_language(code)
        self.app.language_changed()
        return True

    # ---- the header clock
    def _build_clock(self, body):
        cfg = self.clock_cfg = clock.load_cfg()
        box = _card(body, "Clock")
        tk.Label(box, text="The clock in the top bar. Click it to open a stopwatch.", font=(UI, 9),
                 fg="#666666", anchor="w").pack(fill="x", pady=(0, 6))
        self.clock_show = _switch_row(box, "Show the clock", "", cfg["show"], lambda on: self.set_clock(show=on))
        _line(box)
        self.clock_seconds = _switch_row(box, "Show seconds", "", cfg["seconds"],
                                         lambda on: self.set_clock(seconds=on))
        _line(box)
        self.clock_h24 = _switch_row(box, "24-hour clock", "Off shows AM / PM.", cfg["h24"],
                                     lambda on: self.set_clock(h24=on))
        _line(box)
        frow = tk.Frame(box)
        frow.pack(fill="x", pady=3)
        tk.Label(frow, text="Font", font=(UI, 10), anchor="w").pack(side="left")
        families = sorted(set(clock.FONT_CHOICES) | {cfg["family"]})
        self.clock_font = ttk.Combobox(frow, values=families, state="readonly", width=20)
        self.clock_font.set(cfg["family"])
        self.clock_font.pack(side="right")
        self.clock_font.bind("<<ComboboxSelected>>", lambda e: self.set_clock(family=self.clock_font.get()))
        srow = tk.Frame(box)
        srow.pack(fill="x", pady=3)
        tk.Label(srow, text="Size", font=(UI, 10), anchor="w").pack(side="left")
        self.clock_size = tk.Scale(srow, from_=clock.SIZE_RANGE[0], to=clock.SIZE_RANGE[1], orient="horizontal",
                                   length=200, showvalue=True, command=self._clock_size_moved)
        self.clock_size.set(cfg["size"])
        self.clock_size.pack(side="right")
        brow = tk.Frame(box)
        brow.pack(fill="x", pady=3)
        self.clock_bold_var = tk.BooleanVar(value=cfg["bold"])
        self.clock_italic_var = tk.BooleanVar(value=cfg["italic"])
        self.clock_bold = tk.Checkbutton(brow, text="Bold", variable=self.clock_bold_var, font=(UI, 10, "bold"),
                                         command=lambda: self.set_clock(bold=self.clock_bold_var.get()))
        self.clock_bold.pack(side="left", padx=(0, 16))
        self.clock_italic = tk.Checkbutton(brow, text="Italic", variable=self.clock_italic_var,
                                           font=(UI, 10, "italic"),
                                           command=lambda: self.set_clock(italic=self.clock_italic_var.get()))
        self.clock_italic.pack(side="left")
        tk.Label(box, text="Colour", font=(UI, 10), anchor="w").pack(fill="x", pady=(8, 2))
        crow = tk.Frame(box)
        crow.pack(fill="x")
        self.clock_sw = {}
        for name, color in clock.COLORS.items():
            sw = Swatch(crow, color, lambda c=color: self.set_clock(color=c))
            sw.pack(side="left", padx=(0, 2))
            self.clock_sw[name] = sw
        self.clock_rgb = RgbSwatch(crow, lambda: self.set_clock(color=rgbmode.RGB))
        self.clock_rgb.pack(side="left", padx=(0, 2))
        tk.Button(crow, text="Custom…", font=(UI, 9), padx=8, pady=2,
                  command=self.pick_clock_color).pack(side="left", padx=(8, 0))
        self.clock_color_name = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w")
        self.clock_color_name.pack(fill="x", pady=(4, 0))
        self._clock_marks()

    def _clock_marks(self):
        cur = self.clock_cfg["color"]
        rgb = rgbmode.is_rgb(cur)
        for name, sw in self.clock_sw.items():
            sw.set_selected(not rgb and clock.COLORS[name] == cur)
        self.clock_rgb.set_selected(rgb)
        known = cur in clock.COLORS.values()
        self.clock_color_name.configure(text="RGB - the clock glides through the rainbow" if rgb else
                                        "Custom " + cur if not known else
                                        next(n for n, c in clock.COLORS.items() if c == cur))

    def _clock_size_moved(self, value):
        if getattr(self, "_clock_building", False):
            return
        size = int(float(value))
        if size != self.clock_cfg["size"]:
            self.set_clock(size=size)

    def set_clock(self, **changes):
        from toolbox_app import achievements
        achievements.note("clock")
        self.clock_cfg = clock.save_cfg(**changes)
        self.app.refresh_clock()
        self._clock_marks()

    def pick_clock_color(self):
        picked = colorchooser.askcolor(color=(self.clock_cfg["color"] if self.clock_cfg["color"].startswith("#") else None), parent=self.dlg,
                                       title="Choose the clock colour")[1]
        if picked:
            self.set_clock(color=picked.lower())

    def _build_size(self):
        launcher = self.app
        body = self._new_page("size", "Size & text", "Make the menu and the text bigger or smaller.")
        box = _card(body)
        self.menu_scale = self._slider_row(box, "Menu size", "How big the tool tiles and icons are. "
                                           "You can also hold Ctrl and scroll over the menu.",
                                           50, 250, launcher.menu_scale, "menu")
        box = _card(body)
        self.text_scale = self._slider_row(box, "Text size", "How big the text is everywhere in Toolbox.",
                                           70, 180, launcher.text_scale, "text")
        box = _card(body)
        self.sharp = _switch_row(
            box, "Sharp picture on 4K and high-DPI screens",
            "On by default: Toolbox draws itself at your screen's real resolution, so text and icons stay crisp. "
            "Switch it off if something looks too small or too big on your screen (Windows then stretches "
            "Toolbox instead, which looks a bit blurry). Takes effect the next time Toolbox starts.",
            dpi.setting_on(), self.set_sharp)

    def set_sharp(self, on):
        system.set_setting(dpi.SETTING_KEY, bool(on))

    def _build_content(self):
        body = self._new_page("content", "Content", "Choose which kinds of tools Toolbox shows.")
        box = _card(body)
        self.adult = _switch_row(
            box, "Show 18+ tools",
            "Off by default. Switch it on to show the 18+ Scraper and any other adult tools added later. "
            "While it is off they stay hidden from the menu.",
            self.app.adult_enabled(), self.set_adult)
        _line(box)
        self.webcam_switch = _switch_row(
            box, "Always show Webcam Filters",
            "Off by default. Each time Toolbox starts it looks for a webcam, and with none plugged in the Webcam Filters tile "
            "is left out of the menu. Switch this on to keep the tile always, for example when the webcam is not found by mistake.",
            self.app.webcam_always(), self.set_webcam_always)
        _line(box)
        self.tabs_switch = _switch_row(
            box, "Show tabs as separate tools",
            "Off by default. Switch it on to give every tab of a tool (like Minecraft's skin downloader, or the "
            "coin flipper) its own tile in the menu, so you can search for it, hide the ones you don't "
            "want, or keep just a few.",
            self.app.tabs_separate(), self.set_tabs_separate)
        _line(box)
        self.combine_switch = _switch_row(
            box, "Combine the Game launcher and EmuTool",
            "Off by default. Switch it on to put EmuTool and RetroAchievements into the Game launcher as extra tabs, so "
            "your games and emulators are in one place. EmuTool then has no tile of its own. A Game launcher that is "
            "open now changes the next time you open it.",
            self.app.combine_enabled(), self.set_combine)
        _line(box)
        self.capture_switch = _switch_row(
            box, "Put the Video tools into the Capture Tool",
            "Off by default. Switch it on to make the Video tools a tab of the Capture Tool, next to Screenshot, Video and "
            "GIF, so recording and cutting a video are in one place. The Video tools then has no tile of its own, but "
            "shortcuts to it still work. A Capture Tool that is open now changes the next time you open it.",
            self.app.capture_merged(), self.set_capture_merge)
        _line(box)
        self.plugins_switch = _switch_row(
            box, "Allow plugins",
            "On by default. Plugins are extra tools you add yourself (a Python file and a small manifest in the plugins folder, "
            "or a single plugin file you were sent). Each one asks before it runs the first time. Switch this off and no plugin "
            "shows up or runs. The \u201cImport new tools\u201d button on the menu is where you add and manage them.",
            plugin_engine.enabled(), self.set_plugins)
        _line(box)
        self.classic_switch = _switch_row(
            box, "Classic view",
            "Off by default. Switch it on to go back to the plain menu: no widgets, no folders and no \u201c+\u201d button, "
            "and the Reorder and Hidden apps buttons are back. Your folders and widgets are kept, so they return when "
            "you switch it off.",
            self.app.classic_view(), self.set_classic)

    def set_classic(self, on):
        system.set_setting("classic_view", bool(on))
        self.app.classic_changed()

    def set_plugins(self, on):
        system.set_setting(plugin_engine.SETTING_ON, bool(on))
        self.app.plugins_refresh()

    def set_webcam_always(self, on):
        system.set_setting("webcam_always", bool(on))
        self.app.webcam_always_changed()

    def set_capture_merge(self, on):
        system.set_setting("capture_merge", bool(on))
        self.app.capture_merge_changed()

    def set_combine(self, on):
        system.set_setting(core.COMBINE_KEY, bool(on))
        self.app.combine_changed()

    def set_tabs_separate(self, on):
        system.set_setting("tabs_separate", bool(on))
        self.app.tabs_set_by_user()                     # it is the person's own choice now: workspace mode leaves it alone
        self.app.tabs_setting_changed()

    def set_adult(self, on):
        if on and not confirm_age(self.dlg, self.app.apply_theme):
            self._set_switch(self.adult, False)            # said no (or closed the window): stays off
            return
        system.set_setting("adult_content", bool(on))
        self.app.content_changed()
        self.rebuild_keys()                            # the 18+ keys are only listed while the switch is on
        if on:
            self.app.ask_for_adult_keys(parent=self.dlg, on_close=self.rebuild_keys)

    def rebuild_keys(self):
        box = getattr(self, "key_box", None)
        if box is None:
            return
        try:
            self.key_frame.destroy()
            self.key_frame, self.key_rows = apikeys.build_rows(box, wrap=380)
            self.key_frame.pack(fill="x")
            self.app.apply_theme(self.key_frame)
        except tk.TclError:
            pass

    @staticmethod
    def _set_switch(sw, on):
        sw.on, sw._pos = bool(on), 1.0 if on else 0.0
        sw.draw()

    def _build_startup(self):
        body = self._new_page("startup", "Start-up", "What Toolbox does when Windows starts and when you close it.")
        box = _card(body)
        win = system.autostart_supported()
        self.auto = _switch_row(
            box, "Start Toolbox when I log in to Windows",
            "Off by default." if win else "Only available on Windows.",
            win and system.get_autostart(), self.set_autostart, enabled=win)
        _line(box)
        self.intro_anim = _switch_row(
            box, "Play the opening animation",
            "On by default. A short animation when Toolbox opens.",
            bool(system.get_setting("intro", True)), self.set_intro)
        _line(box)
        self.intro_sound = _switch_row(
            box, "Play the opening jingle",
            "On by default. A short sound with the opening animation (needs the animation to be on).",
            bool(system.get_setting("intro_sound", True)), self.set_intro_sound)
        _line(box)
        tray_ok = system.tray_available()
        self.tray = _switch_row(
            box, "Keep running hidden in the tray when closed",
            "Off by default. Closing the window hides Toolbox next to the clock instead of quitting; "
            "use the tray icon to open it again or to quit."
            if tray_ok else "The tray icon library isn't installed in this build.",
            tray_ok and bool(system.get_setting("tray", False)), self.set_tray, enabled=tray_ok)
        _line(box)
        self.tray_idle = _switch_row(
            box, "Show the tray icon while Toolbox is open in the background",
            "On by default. When another program is in front, the tray icon is there even though Toolbox is still "
            "open, so the tray menu (favorites, video downloads, jobs) works without closing Toolbox first. It "
            "disappears again when you come back to Toolbox."
            if tray_ok else "The tray icon library isn't installed in this build.",
            tray_ok and bool(system.get_setting("tray_unfocused", True)), self.set_tray_unfocused, enabled=tray_ok)
        _line(box)
        self.menu_start = _switch_row(
            box, "Always open in the main menu",
            "On by default. When Toolbox opens again from the tray, or starts, you land in the main menu instead of in "
            "the tool you were using (that tool keeps running behind the menu, with your work in it). It doesn't "
            "apply to the Workspace view.",
            bool(system.get_setting("open_in_menu", True)), self.set_open_in_menu)
        _line(box)
        self.game_tray = _switch_row(
            box, "Wait in the tray while a game runs",
            "On by default. When you start a game from EmuTool or the Game launcher, Toolbox moves to the tray. "
            "Right-click its icon for a quick note, to close the game, to favorite it or to take a screenshot. "
            "When the game closes, Toolbox opens again where you were."
            if tray_ok else "The tray icon library isn't installed in this build.",
            tray_ok and bool(system.get_setting("game_tray", True)), self.set_game_tray, enabled=tray_ok)
        _line(box)
        self.tray_dl = _switch_row(
            box, "Offer video downloads in the tray menu",
            "On by default. While Toolbox is in the tray and a video is playing in your browser (any site, any "
            "browser, also from a tab in the background), or you are on a video page of YouTube, SoundCloud and the "
            "like, the tray menu gets \"Download video as MP4 / MP3\". To find the page, Toolbox asks Windows what is "
            "playing and reads the address of that tab, and keeps only that address." if tray_ok else "The tray icon library isn't installed in this build.",
            tray_ok and bool(system.get_setting("tray_download", True)), self.set_tray_download, enabled=tray_ok)

    # ---- Windows integration: right-click menu, PDF app, .tbxlock app
    winint = winintegration                                       # tests replace this

    # ---- the quick launcher: a shortcut that works in any program and opens a small search bar
    def _build_quick_card(self, body):
        box = _card(body, "Quick launcher")
        self.quick_switch = _switch_row(
            box, "Open the quick launcher with a shortcut",
            "On by default. Press the shortcut in ANY program and a small search bar drops down, like Alt + Space in Windows: "
            "type a tool's name and press Enter to open it, type a sum (12*(3+4)) or a conversion (5 kg to lb, 100 usd to eur) "
            "and press Enter to copy the answer. Works while Toolbox is in the tray; it needs the 'pynput' library, like the Soundboard's keys. "
            "Games that run as administrator don't let it see the keys unless Toolbox runs as administrator too.",
            self.app.quick_enabled(), self.set_quick_on)
        row = tk.Frame(box)
        row.pack(fill="x", pady=(8, 0))
        tk.Label(row, text="Shortcut:", font=(UI, 10)).pack(side="left")
        self.quick_btn = tk.Button(row, text=self.app.quick_combo()["label"], font=(UI, 10, "bold"), padx=14, pady=4,
                                   command=self.change_quick_combo)
        self.quick_btn.pack(side="left", padx=(8, 8))
        self.quick_reset = tk.Button(row, text="Back to Alt+Shift+T", font=(UI, 10), padx=10, pady=4, command=self.reset_quick_combo)
        self.quick_reset.pack(side="left")
        self.quick_try = tk.Button(row, text="Try it", font=(UI, 10), padx=10, pady=4, command=lambda: self.app.quick_bar())
        self.quick_try.pack(side="left", padx=(8, 0))

    def set_quick_on(self, on):
        self.app.set_quick(on=on)

    def reset_quick_combo(self):
        self.app.set_quick(combo=quick_launcher.DEFAULT_COMBO)
        self.quick_btn.config(text=self.app.quick_combo()["label"])

    def change_quick_combo(self):
        """A small window that waits for the new shortcut (hold Ctrl / Alt / Shift / Windows and press a letter, digit or F-key)."""
        dlg = tk.Toplevel(self.dlg)
        dlg.title("New shortcut")
        dlg.transient(self.dlg)
        dlg.resizable(False, False)
        tk.Label(dlg, text="Press the new shortcut now", font=(UI, 12, "bold")).pack(padx=30, pady=(20, 4))
        tk.Label(dlg, text="Hold Ctrl, Alt, Shift or Windows and press a letter, a digit or an F key.\nEsc cancels.",
                 font=(UI, 9), fg="#666666", justify="center").pack(padx=30, pady=(0, 6))
        shown = tk.Label(dlg, text="", font=(UI, 11), fg="#2563eb")
        shown.pack(pady=(0, 18))
        def key(event):
            if event.keysym == "Escape":
                dlg.destroy()
                return "break"
            combo = quick_launcher.combo_from_tk(event.keysym, event.state)
            if combo is None:
                shown.config(text="Needs Ctrl, Alt, Shift or Windows plus a letter, digit or F key")
                return "break"
            self.app.set_quick(combo=combo)
            self.quick_btn.config(text=self.app.quick_combo()["label"])
            dlg.destroy()
            return "break"
        dlg.bind("<KeyPress>", key)
        dlg.after(50, lambda: (dlg.grab_set(), dlg.focus_force()))
        self.quick_dialog = dlg

    def _build_windows(self):
        body = self._new_page("windows", "Windows", "Let Toolbox fit into Windows itself. Everything here is for your "
                              "own Windows account only and can be switched off again.")
        win = winintegration.IS_WIN
        box = _card(body)
        try:
            menu_on = win and type(self).winint.context_menu_state() == "on"
        except Exception:                                        # noqa: BLE001
            menu_on = False
        self.ctx_switch = _switch_row(
            box, "Toolbox in the right-click menu",
            "Adds a Toolbox entry to the right-click menu of pictures, PDFs, sound and video files and programs, "
            "with Open with Converter, Upscaler, Slideshow creator, Send to Video trimmer, Add to MP3 player, Send to "
            "Soundboard, Compress with Toolbox, Malware checker, Edit with Paint and Open with PDF editor (each only for "
            "the files it fits), plus Lock with password and Archive with Toolbox (ZIP, 7z, TAR ...) for any file or folder. It is on by default. On Windows 11 it is "
            "under \"Show more options\"."
            if win else "Only available on Windows.", menu_on, self.set_context_menu, enabled=win)
        _line(box)
        w11 = win and winintegration.is_windows_11()
        try:
            classic_on = w11 and type(self).winint.classic_menu_state()
        except Exception:                                        # noqa: BLE001
            classic_on = False
        self.classic_sw = _switch_row(
            box, "Show the full right-click menu on Windows 11",
            "Off by default. Windows 11 shows a short right-click menu and hides the Toolbox entry behind \"Show more "
            "options\". A Toolbox entry in the short menu itself needs a Windows 11 app package, which one program file "
            "can't be, so this brings the full menu (with Toolbox in it) back as the normal one, for your Windows account "
            "only. Switch it off to get Windows' short menu back. Windows Explorer restarts once (the taskbar blinks)."
            if w11 else "Only for Windows 11." if win else "Only available on Windows.",
            classic_on, self.set_classic_menu, enabled=w11)
        self._build_quick_card(body)
        box = _card(body, "PDF files")
        self.pdf_label = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380)
        self.pdf_label.pack(fill="x")
        row = tk.Frame(box)
        row.pack(fill="x", pady=(10, 0))
        self.pdf_btn = tk.Button(row, text="Make Toolbox my PDF editor", font=(UI, 10), padx=12, pady=4,
                                 command=self.make_pdf_default, state="normal" if win else "disabled")
        self.pdf_btn.pack(side="left")
        self.pdf_off = tk.Button(row, text="Remove", font=(UI, 10), padx=12, pady=4, command=self.remove_pdf,
                                 state="normal" if win else "disabled")
        self.pdf_off.pack(side="left", padx=8)
        box = _card(body, "Other kinds of file")
        tk.Label(box, text="Pictures, GIFs, videos, sound and text files open in Toolbox's own quick viewer (it starts "
                           "at once, with no Toolbox window behind it), and so do archives (zip, rar, 7z ...), which show as a folder "
                           "you can look through. EPUB books open in the Book reader and Word files (.doc and .docx) in the PDF "
                           "editor. Each kind has its own icon in Explorer, so they are easy to tell apart. Any other file is "
                           "in the right-click Open with list as \"Toolbox viewer\". Windows "
                           "asks you to make the final choice itself, in its Default apps page.",
                 font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380).pack(fill="x", pady=(0, 8))
        self.type_rows = {}
        self._type_icons = {}
        for gid in filetypes.ORDER:
            if gid == "pdf":
                continue                                          # PDF has the card above
            row = tk.Frame(box)
            row.pack(fill="x", pady=3)
            icon = tk.Label(row)
            try:
                from PIL import ImageTk
                self._type_icons[gid] = ImageTk.PhotoImage(filetypes.make_icon(gid, 30))
                icon.configure(image=self._type_icons[gid])
            except Exception:                                    # noqa: BLE001
                icon.configure(text=filetypes.GROUPS[gid][7], width=5)
            icon.pack(side="left", padx=(0, 8))
            text = tk.Label(row, text="", font=(UI, 9), anchor="w", justify="left", wraplength=190)
            text.pack(side="left", fill="x", expand=True)
            btn = tk.Button(row, text="", font=(UI, 9), padx=8, pady=2, width=22,
                            command=lambda g=gid: self.make_type_default(g), state="normal" if win else "disabled")
            btn.pack(side="right")
            self.type_rows[gid] = (text, btn)
        row = tk.Frame(box)
        row.pack(fill="x", pady=(10, 0))
        self.types_all_btn = tk.Button(row, text="Set up all of them", font=(UI, 10), padx=12, pady=4,
                                       command=self.make_all_types_default, state="normal" if win else "disabled")
        self.types_all_btn.pack(side="left")
        self.types_off_btn = tk.Button(row, text="Remove all", font=(UI, 10), padx=12, pady=4,
                                       command=self.remove_all_types, state="normal" if win else "disabled")
        self.types_off_btn.pack(side="left", padx=8)
        box = _card(body, ".tbxlock files")
        self.lock_label = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380)
        self.lock_label.pack(fill="x")
        row = tk.Frame(box)
        row.pack(fill="x", pady=(10, 0))
        self.lock_btn = tk.Button(row, text="", font=(UI, 10), padx=12, pady=4, command=self.toggle_lock_assoc,
                                  state="normal" if win else "disabled")
        self.lock_btn.pack(side="left")
        self.win_msg = tk.Label(body, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=400)
        self.win_msg.pack(fill="x", pady=(10, 0))
        self.refresh_windows()

    def win_say(self, text):
        self.win_msg.config(text=text)

    def refresh_windows(self):
        win = winintegration.IS_WIN
        try:
            pdf = type(self).winint.pdf_state() if win else "none"
        except Exception:                                        # noqa: BLE001
            pdf = "none"
        self.pdf_label.config(text={
            "default": "Windows opens PDF files with Toolbox.",
            "registered": "Toolbox is in Windows' list of PDF apps. Pick it in the Windows window that opens and "
                          "press Set default.",
            "stale": "Set up for an older copy of Toolbox. Press the button to fix that.",
            "none": "Opens PDFs in the Toolbox PDF editor when you double-click them. Windows asks you to make the "
                    "final choice itself, so this takes one click in its Settings."}[pdf] if win else
            "Only available on Windows.")
        self.pdf_btn.config(text="Open Windows' default apps" if pdf == "registered" else "Make Toolbox my PDF editor")
        try:
            lock = type(self).winint.system.lock_assoc_state() if win else "none"
        except Exception:                                        # noqa: BLE001
            lock = "none"
        self.lock_label.config(text={
            "ours": "Double-click a .tbxlock file and a small window asks for its password.",
            "other": "Another program is set for .tbxlock files; pressing the button makes Toolbox the one.",
            "stale": "Set up for an older copy of Toolbox; press the button to fix that.",
            "none": "Double-click a locked file and a small window asks for the password."}[lock] if win else
            "Only available on Windows.")
        self.lock_btn.config(text="Stop opening .tbxlock files with Toolbox" if lock == "ours" else
                             "Fix this for the .tbxlock default" if lock == "stale" else
                             "Set the Toolbox as the default to open .tbxlock files")
        self._lock_state = lock
        self.refresh_types()

    TYPE_TEXT = {"default": "Toolbox is the default.", "partial": "Default for some of them; finish it in Windows' list.",
                 "registered": "Ready: pick Toolbox in Windows' default apps.", "stale": "Set up for an older copy; "
                 "press to fix that.", "none": "Not set."}

    def refresh_types(self):
        win = winintegration.IS_WIN
        try:
            states = type(self).winint.groups_state() if win else {}
        except Exception:                                        # noqa: BLE001
            states = {}
        self._type_states = states
        for gid, (text, btn) in getattr(self, "type_rows", {}).items():
            st = states.get(gid, "none")
            names = ", ".join(e[1:] for e in filetypes.extensions(gid)[:6]) + ("..." if len(filetypes.extensions(gid)) > 6 else "")
            text.config(text=f"{filetypes.LABELS[gid]} ({names})\n" + (self.TYPE_TEXT[st] if win else "Only available on Windows."))
            btn.config(text={"default": "Stop using Toolbox", "partial": "Open Windows' default apps",
                             "registered": "Open Windows' default apps"}.get(st, "Use Toolbox"))

    def make_type_default(self, gid):
        w = type(self).winint
        st = getattr(self, "_type_states", {}).get(gid, "none")
        try:
            if st == "default":
                w.unregister_group(gid)
                self.win_say(f"Toolbox was taken out of the list for {filetypes.LABELS[gid].lower()}. If Windows still "
                             "opens them with Toolbox, pick another app in Windows Settings > Default apps.")
                self.refresh_windows()
                return True
            if st in ("none", "stale"):
                w.register_group(gid)
            ok = w.open_default_apps()
        except Exception:                                        # noqa: BLE001
            self.win_say("Windows would not change that.")
            self.refresh_windows()
            return False
        self.win_say(f"Windows' default apps page is open. Choose Toolbox for {filetypes.LABELS[gid].lower()} and "
                     "press Set default." if ok else "Toolbox is in the list of apps. Open Windows Settings > Apps > "
                     "Default apps and choose Toolbox for those files.")
        self.refresh_windows()
        return True

    def make_all_types_default(self):
        w = type(self).winint
        try:
            w.register_groups([g for g in filetypes.ORDER])
            ok = w.open_default_apps()
        except Exception:                                        # noqa: BLE001
            self.win_say("Windows would not change that.")
            self.refresh_windows()
            return False
        self.win_say("Windows' default apps page is open. Choose Toolbox for each kind of file (or use 'Set default' "
                     "for all of Toolbox's file types at once)." if ok else
                     "Toolbox is in the list of apps. Open Windows Settings > Apps > Default apps and choose Toolbox.")
        self.refresh_windows()
        return True

    def remove_all_types(self):
        try:
            type(self).winint.unregister_groups()
        except Exception:                                        # noqa: BLE001
            self.win_say("Windows would not change that.")
            return False
        self.win_say("Toolbox was taken out of Windows' list of apps for these files. If Windows still opens some "
                     "with Toolbox, pick another app in Windows Settings > Default apps.")
        self.refresh_windows()
        return True

    def set_context_menu(self, on):
        try:
            system.set_setting("context_menu_off", not on)           # a choice made here is kept
            if on:
                type(self).winint.install_context_menu()
                self.win_say("Done. Right-click a picture, PDF, sound or video file and look for Toolbox, or any file or folder "
                             "and look for Archive with Toolbox (Windows 11: Show more options).")
            else:
                type(self).winint.remove_context_menu()
                self.win_say("The Toolbox entry is gone from the right-click menu.")
        except Exception:                                        # noqa: BLE001
            self.win_say("Windows would not change that.")
            self._set_switch(self.ctx_switch, not on)

    def set_classic_menu(self, on):
        w = type(self).winint
        try:
            w.set_classic_menu(bool(on))
            w.restart_explorer()
            self.win_say("The full right-click menu is now the normal one. Explorer restarted to show it." if on else
                         "Windows' short right-click menu is back. Explorer restarted to show it.")
        except Exception:                                        # noqa: BLE001
            self.win_say("Windows would not change that.")
            self._set_switch(self.classic_sw, not on)

    def make_pdf_default(self):
        w = type(self).winint
        try:
            if w.pdf_state() in ("none", "stale"):
                w.register_pdf()
            ok = w.open_default_apps()
        except Exception:                                        # noqa: BLE001
            self.win_say("Windows would not change that.")
            self.refresh_windows()
            return False
        self.win_say("Windows' default apps page is open. Choose Toolbox for PDF files and press Set default."
                     if ok else "Toolbox is in the list of PDF apps. Open Windows Settings > Apps > Default apps and "
                                "choose Toolbox for .pdf.")
        self.refresh_windows()
        return True

    def remove_pdf(self):
        try:
            type(self).winint.unregister_pdf()
        except Exception:                                        # noqa: BLE001
            self.win_say("Windows would not change that.")
            return False
        self.win_say("Toolbox was taken out of the list of PDF apps. If Windows still opens PDFs with it, pick "
                     "another app in Windows Settings > Default apps.")
        self.refresh_windows()
        return True

    def toggle_lock_assoc(self):
        turn_on = getattr(self, "_lock_state", "none") != "ours"
        try:
            system.set_lock_assoc(turn_on)
        except OSError as e:
            self.win_say(str(e) or "Windows would not change that.")
            self.refresh_windows()
            return False
        except Exception:                                        # noqa: BLE001
            self.win_say("Windows would not change that.")
            self.refresh_windows()
            return False
        self.win_say("Done. Double-click a .tbxlock file and the password window opens." if turn_on else
                     "Done. Double-clicking a .tbxlock file no longer starts Toolbox.")
        self.refresh_windows()
        return True

    def _build_notifications(self):
        body = self._new_page("notifications", "Notifications", "Small Windows pop-ups from Toolbox. Off until you switch them on.")
        box = _card(body)
        win = notify.IS_WIN
        self.notif = _switch_row(
            box, "Let Toolbox send notifications",
            "Off by default. When on, you get a pop-up when a big download is completely finished (the download "
            "tools and Steam VS Keys), when your Temp Mail address receives a new e-mail, and when a reminder is due."
            if win else "Only available on Windows.",
            win and notify.enabled(), self.set_notifications, enabled=win)
        box = _card(body, "Try it")
        tk.Label(box, text="Send yourself a test notification to see what they look like. Nothing shows? Windows' "
                           "Focus assist / Do not disturb may be on.", font=(UI, 9), fg="#666666", anchor="w",
                 justify="left", wraplength=380).pack(fill="x")
        row = tk.Frame(box)
        row.pack(fill="x", pady=(10, 0))
        self.notif_test = tk.Button(row, text="Send a test notification", font=(UI, 10), padx=12, pady=4,
                                    command=self.test_notification, state="normal" if win else "disabled")
        self.notif_test.pack(side="left")
        self.notif_msg = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380)
        self.notif_msg.pack(fill="x", pady=(8, 0))
        tk.Label(box, text="Notifications only appear while Toolbox is running. To keep it running in the background "
                           "use \"Keep running hidden in the tray\" on the Start-up page.", font=(UI, 9), fg="#666666",
                 anchor="w", justify="left", wraplength=380).pack(fill="x", pady=(8, 0))

    def set_notifications(self, on):
        notify.set_enabled(bool(on))
        self.app.notifications_changed()

    def test_notification(self):
        self.notif_msg.configure(text="Sending...", fg="#666666")
        self.notif_test.configure(state="disabled")

        def work():
            self._notif_result = notify.send("Toolbox", "This is a test notification. It works!", force=True, wait=True)

        def poll():
            if not self.dlg.winfo_exists():
                return
            if t.is_alive():
                self.app.root.after(100, poll)
                return
            ok, problem = getattr(self, "_notif_result", (False, "No answer."))
            self.notif_test.configure(state="normal")
            self.notif_msg.configure(
                text="Sent. If you don't see it, check Windows' Focus assist / Do not disturb." if ok
                else f"It could not be shown: {problem}", fg="#666666" if ok else "#c0392b")
        t = threading.Thread(target=work, daemon=True)
        t.start()
        self.app.root.after(100, poll)

    def _build_updates(self):
        body = self._new_page("updates", "Updates", "The version you have, and how Toolbox keeps itself up to date.")
        box = _card(body, "Version")
        self.version = tk.Label(box, text=f"Toolbox v{VERSION}", font=(UI, 12, "bold"), anchor="w")
        self.version.pack(fill="x")
        self.version.bind("<Triple-Button-1>", lambda e: self.app.open_testers(self.dlg))
        box = _card(body, "Automatic updates")
        ok = update.configured()
        self.upd_check = _switch_row(
            box, "Check for updates when Toolbox starts",
            "On by default. Looks for a newer version on GitHub and asks before installing it."
            if ok else "Updates aren't set up in this build.",
            ok and bool(system.get_setting("update_check", True)),
            lambda on: system.set_setting("update_check", bool(on)), enabled=ok)
        _line(box)
        self.upd_auto = _switch_row(
            box, "Install updates automatically",
            "Off by default. A new version found at start-up is downloaded and installed without asking, "
            "then Toolbox restarts." if ok else "",
            ok and bool(system.get_setting("update_auto", False)),
            lambda on: system.set_setting("update_auto", bool(on)), enabled=ok)
        box = _card(body, "Check now")
        urow = tk.Frame(box)
        urow.pack(fill="x")
        self.upd_btn = tk.Button(urow, text="Check for updates now", font=(UI, 10), padx=12, pady=3,
                                 command=self.check_updates, state="normal" if ok else "disabled")
        self.upd_btn.pack(side="left")
        self.upd_msg = tk.Label(urow, text="", font=(UI, 9), fg="#666666", anchor="w", wraplength=240,
                                justify="left")
        self.upd_msg.pack(side="left", padx=(10, 0))

    # ---- patch notes
    def _build_patchnotes(self):
        body = self._new_page("patchnotes", "Patch notes",
                              "Everything that was added or changed in each version of Toolbox, newest first.")
        self._pn_started = False
        self._pn_queue = queue.Queue()
        self._pn_releases = []
        row = tk.Frame(body)
        row.pack(fill="x", pady=(10, 0))
        self.pn_btn = tk.Button(row, text="Refresh", font=(UI, 10), padx=12, pady=3, command=self.load_patch_notes)
        self.pn_btn.pack(side="left")
        self.pn_github = tk.Button(row, text="Open on GitHub", font=(UI, 10), padx=12, pady=3,
                                   command=lambda: webbrowser.open(f"https://github.com/{patchnotes.UPDATE_REPO}/releases"))
        self.pn_github.pack(side="left", padx=(8, 0))
        self.pn_msg = tk.Label(body, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=420)
        self.pn_msg.pack(fill="x", pady=(6, 6))
        card = tk.Frame(body)
        card._card = True
        card.pack(fill="both", expand=True)
        inner = tk.Frame(card)
        inner.pack(fill="both", expand=True, padx=2, pady=2)
        self.pn_text = tk.Text(inner, wrap="word", height=17, width=52, font=(UI, 10), relief="flat", bd=0,
                               padx=12, pady=8, state="disabled", cursor="arrow")
        sb = ttk.Scrollbar(inner, orient="vertical", command=self.pn_text.yview)
        self.pn_text.configure(yscrollcommand=sb.set)
        self.pn_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self._pn_tags()

    def _pn_tags(self):
        t = self.pn_text
        t.tag_configure("version", font=(UI, 13, "bold"), spacing1=12, spacing3=0)
        t.tag_configure("date", font=(UI, 9), foreground="#888888")
        t.tag_configure("current", font=(UI, 9, "bold"), foreground="#3b82f6")
        t.tag_configure("bullet", lmargin1=8, lmargin2=22, spacing1=3)
        t.tag_configure("text", spacing1=3)
        t.tag_configure("none", font=(UI, 9, "italic"), foreground="#888888", lmargin1=8)

    def load_patch_notes(self):
        """Show the saved copy at once, then fetch the newest list from GitHub in the background."""
        if getattr(self, "_pn_busy", False):
            return
        cached, saved = patchnotes.load_cache()
        if cached and not self._pn_releases:
            self.render_patch_notes(cached)
        self._pn_busy = True
        self.pn_btn.configure(state="disabled")
        self.pn_msg.configure(text="Loading the patch notes from GitHub...", fg="#666666")

        def work():
            try:
                self._pn_queue.put(("ok", patchnotes.fetch()))
            except patchnotes.PatchNotesError as e:
                self._pn_queue.put(("error", str(e)))
            except Exception as e:  # noqa: BLE001
                self._pn_queue.put(("error", f"The patch notes couldn't be loaded: {e}"))
        threading.Thread(target=work, daemon=True).start()
        self.dlg.after(120, self._pn_poll)

    def _pn_poll(self):
        try:
            if not self.dlg.winfo_exists():
                return
            kind, data = self._pn_queue.get_nowait()
        except queue.Empty:
            self.dlg.after(120, self._pn_poll)
            return
        except tk.TclError:
            return
        self._pn_busy = False
        self.pn_btn.configure(state="normal")
        if kind == "ok":
            patchnotes.save_cache(data)
            self.render_patch_notes(data)
            self.pn_msg.configure(text=f"{len(data)} versions loaded from GitHub." if data
                                  else "GitHub has no releases yet.", fg="#666666")
        else:
            cached, saved = patchnotes.load_cache()
            if cached:
                if not self._pn_releases:
                    self.render_patch_notes(cached)
                when = time.strftime("%d %b %Y", time.localtime(saved)) if saved else "earlier"
                self.pn_msg.configure(text=f"{data} Showing the copy saved on {when}.", fg="#c0392b")
            else:
                self.pn_msg.configure(text=data, fg="#c0392b")

    def render_patch_notes(self, releases):
        self._pn_releases = list(releases)
        t = self.pn_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        mine = update.parse_version(VERSION)
        for rel in releases:
            title = rel.get("title") or rel["tag"]
            t.insert("end", f"Toolbox {rel['tag'].lstrip('vV')}" if title.lower().startswith("toolbox") else title, "version")
            when = patchnotes.pretty_date(rel.get("date", ""))
            if when:
                t.insert("end", f"   {when}", "date")
            if update.parse_version(rel["tag"]) == mine:
                t.insert("end", "   (your version)", "current")
            t.insert("end", "\n")
            lines = patchnotes.note_lines(rel.get("body", ""))
            if not lines:
                t.insert("end", patchnotes.EMPTY_NOTE + "\n", "none")
            for kind, text in lines:
                if kind == "bullet":
                    t.insert("end", "\u2022  " + text + "\n", "bullet")
                elif kind == "text":
                    t.insert("end", text + "\n", "text")
                else:
                    t.insert("end", "\n")
        if not releases:
            t.insert("end", "No versions to show yet.", "none")
        t.configure(state="disabled")
        t.yview_moveto(0)

    def _build_data(self):
        body = self._new_page("data", "Your data", "What Toolbox remembers about you on this computer.")
        box = _card(body, "Backup")
        tk.Label(box, text="Save everything Toolbox remembers (colours, names, favorites, tool settings, your own "
                           "pictures and background, soundboard sounds) in one file, to keep as a backup or to take "
                           "to another PC. Import it there and nothing needs to be set up again.",
                 font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380).pack(fill="x")
        brow = tk.Frame(box)
        brow.pack(fill="x", pady=(10, 0))
        self.export_btn = tk.Button(brow, text="Export…", font=(UI, 10), padx=12, pady=4, command=self.export_data)
        self.export_btn.pack(side="left")
        self.import_btn = tk.Button(brow, text="Import…", font=(UI, 10), padx=12, pady=4, command=self.import_data)
        self.import_btn.pack(side="left", padx=(8, 0))
        self.backup_msg = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left",
                                   wraplength=380)
        self.backup_msg.pack(fill="x", pady=(8, 0))
        box = _card(body, "API keys")
        tk.Label(box, text="Keys and tokens some tools need (they are free). They are hidden like passwords: press the "
                           "eye to see one. The button next to an empty slot opens the page where you get the key.",
                 font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380).pack(fill="x", pady=(0, 10))
        self.key_box = box
        self.key_frame, self.key_rows = apikeys.build_rows(box, wrap=380)
        self.key_frame.pack(fill="x")
        box = _card(body, "Data folder")
        tk.Label(box, text="Where Toolbox keeps what it remembers. Pick a folder in OneDrive, Dropbox or on a USB stick "
                           "and Toolbox copies your data there and uses that folder from the next start. Nothing is "
                           "deleted from the old place. Your API keys are part of your data and go along with it. "
                           "Use it on one PC at a time: two copies of Toolbox saving to the same folder at once "
                           "overwrite each other.",
                 font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380).pack(fill="x")
        frow = tk.Frame(box)
        frow.pack(fill="x", pady=(10, 0))
        self.folder_btn = tk.Button(frow, text="Change folder\u2026", font=(UI, 10), padx=12, pady=4,
                                    command=self.change_data_folder)
        self.folder_btn.pack(side="left")
        self.folder_reset_btn = tk.Button(frow, text="Use the default folder again", font=(UI, 10), padx=12, pady=4,
                                          command=self.reset_data_folder)
        self.folder_reset_btn.pack(side="left", padx=(8, 0))
        self.folder_msg = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380)
        self.folder_msg.pack(fill="x", pady=(8, 0))
        self.folder_restart = tk.Button(box, text="Restart Toolbox now", font=(UI, 10), padx=12, pady=3,
                                        command=self.restart_for_portable)
        self.show_folder_status()
        box = _card(body, "Portable mode")
        self.portable_sw = _switch_row(
            box, "Keep my settings and data next to Toolbox",
            "Everything Toolbox remembers goes into a folder beside Toolbox.exe instead of your user folder, so it "
            "can run from a USB stick on any PC. Switching it on copies what you have now (nothing is moved). "
            "Switching it off copies back whatever changed while it was on.",
            portable.flag_on(), self.set_portable)
        self.portable_msg = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380)
        self.portable_msg.pack(fill="x", pady=(6, 0))
        self.portable_restart = tk.Button(box, text="Restart Toolbox now", font=(UI, 10), padx=12, pady=3,
                                          command=self.restart_for_portable)
        self.show_portable_status()
        box = _card(body, "Saved data")
        tk.Label(box, text="Custom names, pictures, backgrounds, favorites, colours and remembered "
                           "tool settings.", font=(UI, 9), fg="#666666", anchor="w", justify="left",
                 wraplength=380).pack(fill="x")
        tk.Button(box, text="Clear user data…", font=(UI, 10), padx=12, pady=4,
                  command=self.clear_data).pack(anchor="w", pady=(10, 0))

    # ---- data folder (OneDrive, Dropbox, USB ...)
    def show_folder_status(self, extra="", error=False):
        """Say where the data is kept now, and whether a restart is needed."""
        portable_on = portable.flag_on() or core.PORTABLE
        chosen = portable.custom_root()
        if portable_on:
            text = ("Portable mode is on, so Toolbox keeps its data next to itself:\n" + str(core.DATA_DIR.parent) +
                    "\nTurn portable mode off (below) to pick a folder here.")
        elif core.LOCATION.note:
            text = core.LOCATION.note
        else:
            text = "Toolbox keeps its data in:\n" + str(core.DATA_DIR)
        restart = not portable_on and portable.pending_folder_restart(core.DATA_DIR)
        if restart:
            where = chosen if chosen is not None else portable.default_paths()[0]
            text += "\n\nNext start: " + str(where) + "\nRestart Toolbox to start using it."
        if extra:
            text = extra + "\n\n" + text
        self.folder_msg.configure(text=text, fg="#c0392b" if error else "#666666")
        state = "disabled" if portable_on else "normal"
        self.folder_btn.configure(state=state)
        self.folder_reset_btn.configure(state="normal" if chosen is not None and not portable_on else "disabled")
        if restart:
            self.folder_restart.pack(anchor="w", pady=(8, 0))
        else:
            self.folder_restart.pack_forget()

    def _folder_busy(self, busy, text=""):
        state = "disabled" if busy else "normal"
        self.folder_btn.configure(state=state)
        self.folder_reset_btn.configure(state=state)
        if busy:
            self.folder_msg.configure(text=text, fg="#666666")

    def _folder_work(self, job, done):
        """Run job() on a worker thread; done(result, error) is called on the window's thread."""
        box = {"result": None, "error": None, "finished": False}

        def run():
            try:
                box["result"] = job()
            except portable.PortableError as e:
                box["error"] = str(e)
            except Exception as e:  # noqa: BLE001 - never leave the window stuck on "Copying..."
                box["error"] = f"Something went wrong ({e.__class__.__name__}: {e})."
            box["finished"] = True

        def poll():
            if not box["finished"]:
                self.app.root.after(120, poll)
                return
            try:
                alive = self.dlg.winfo_exists()
            except tk.TclError:
                alive = False
            if alive:
                done(box["result"], box["error"])

        threading.Thread(target=run, daemon=True).start()
        self.app.root.after(120, poll)

    def _ask_folder_mode(self, root):
        """The picked folder already holds Toolbox data: use it, top it up, or fill it from this PC. Returns
        "use", "merge", "copy" or None."""
        d = tk.Toplevel(self.dlg)
        d.title("Data folder")
        d.transient(self.dlg)
        d.resizable(False, False)
        body = tk.Frame(d)
        body.pack(padx=22, pady=18)
        tk.Label(body, text="That folder already holds Toolbox data", font=(UI, 11, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text=f"{root}\n\nWhat should Toolbox do?", font=(UI, 9), anchor="w", justify="left",
                 wraplength=420).pack(fill="x", pady=(6, 10))
        result = {"value": None}

        def pick(mode):
            result["value"] = mode
            d.destroy()

        for mode, title, hint in (
                ("use", "Use what is in the folder", "Nothing is copied. This PC's own data stays where it is."),
                ("merge", "Add what the folder lacks", "Keeps everything in the folder, adds only the files it does not "
                                                       "have yet."),
                ("copy", "Copy this PC's data in", "Files of this PC that are newer replace the older ones in the "
                                                   "folder.")):
            tk.Button(body, text=title, font=(UI, 10, "bold"), anchor="w", padx=10,
                      command=lambda m=mode: pick(m)).pack(fill="x")
            tk.Label(body, text=hint, font=(UI, 8), fg="#888888", anchor="w", justify="left",
                     wraplength=420).pack(fill="x", pady=(0, 8))
        tk.Button(body, text="Cancel", width=10, command=d.destroy).pack(anchor="e")
        d.bind("<Escape>", lambda e: d.destroy())
        self.app.apply_theme(d)
        d.update_idletasks()
        x = self.dlg.winfo_rootx() + (self.dlg.winfo_width() - d.winfo_reqwidth()) // 2
        y = self.dlg.winfo_rooty() + (self.dlg.winfo_height() - d.winfo_reqheight()) // 3
        d.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        try:
            d.grab_set()
        except tk.TclError:
            pass
        self.dlg.wait_window(d)
        return result["value"]

    def change_data_folder(self):
        if portable.flag_on() or core.PORTABLE:
            messagebox.showinfo("Data folder", "Portable mode is on, so Toolbox keeps its data next to itself. Turn "
                                "portable mode off first if you want to pick another folder.", parent=self.dlg)
            return
        start = str(portable.custom_root() or Path.home())
        picked = filedialog.askdirectory(parent=self.dlg, title="Pick the folder for Toolbox's data", mustexist=True,
                                         initialdir=start)
        if not picked:
            return
        state = portable.folder_state(picked)
        if state["error"]:
            self.show_folder_status(state["error"], error=True)
            messagebox.showwarning("Data folder", state["error"], parent=self.dlg)
            return
        if state["same"]:
            messagebox.showinfo("Data folder", "Toolbox already keeps its data in that folder.", parent=self.dlg)
            return
        root, mode, with_heavy = state["root"], "copy", False
        if state["has_data"]:
            mode = self._ask_folder_mode(root)
            if mode is None:
                return
        if mode != "use":
            files, size = portable.estimate(False)
            ask = (f"Toolbox will copy your settings and data ({files} file{'s' if files != 1 else ''}, "
                   f"{backup.size_text(size)}) to:\n{root}\n\nNothing is moved or deleted here. From the next start "
                   "Toolbox uses the new folder.")
            heavy = portable.heavy_present()
            if heavy:
                total = sum(b for _n, b in heavy)
                ask += (f"\n\nThe big downloads (voice engine, upscaler models, mod manager cache: "
                        f"{backup.size_text(total)}) can come along too. Without them they are downloaded again "
                        "the first time a tool needs them.\n\nYes: copy them as well\nNo: leave them out")
                answer = messagebox.askyesnocancel("Data folder", ask, parent=self.dlg)
                if answer is None:
                    return
                with_heavy = bool(answer)
            elif not messagebox.askyesno("Data folder", ask + "\n\nContinue?", parent=self.dlg):
                return
        self._folder_busy(True, "Copying your data\u2026")

        def done(report, error):
            if error:
                self.show_folder_status(error, error=True)
                messagebox.showerror("Data folder", error, parent=self.dlg)
                return
            lead = ("The folder will be used as it is." if mode == "use" else report.text("Copied"))
            self.show_folder_status(lead)

        self._folder_work(lambda: portable.change_folder(picked, mode=mode, with_heavy=with_heavy), done)

    def reset_data_folder(self):
        root = portable.custom_root()
        if root is None:
            return
        if not messagebox.askyesno("Data folder", "Toolbox will copy what changed in the folder back to your user "
                                   "folder and use that again from the next start. The folder itself stays as it is."
                                   f"\n\n{root}\n\nContinue?", parent=self.dlg):
            return
        self._folder_busy(True, "Copying your data back\u2026")

        def done(report, error):
            if error:
                self.show_folder_status(error, error=True)
                messagebox.showerror("Data folder", error, parent=self.dlg)
                return
            self.show_folder_status(report.text("Copied back") if report else
                                    "Nothing had changed, so nothing needed copying back.")

        self._folder_work(portable.reset_folder, done)

    # ---- portable mode
    def show_portable_status(self, extra=""):
        """Say where the settings are kept right now, and whether a restart is needed."""
        restart = portable.pending_restart(core.PORTABLE)
        if core.PORTABLE:
            text = f"Toolbox is keeping its settings in:\n{core.DATA_DIR.parent}"
        elif core.LOCATION.note:
            text = core.LOCATION.note
        elif portable.custom_root() is not None:
            text = "Toolbox is keeping its settings in the data folder you picked (see Data folder above)."
        else:
            text = "Toolbox is keeping its settings in your user folder."
        if extra:
            text = extra + "\n\n" + text
        if restart:
            text += "\n\nRestart Toolbox to start using the new place."
        self.portable_msg.configure(text=text)
        if restart:
            self.portable_restart.pack(anchor="w", pady=(8, 0))
        else:
            self.portable_restart.pack_forget()

    def set_portable(self, on):
        """The switch: copy over to / back from the folder next to Toolbox. Never moves or deletes anything."""
        try:
            report = portable.enable() if on else portable.disable()
        except portable.PortableError as exc:
            self.portable_sw.on = not on                 # the switch goes back to where it was
            self.portable_sw.draw()
            self.portable_msg.configure(text=str(exc), fg="#c0392b")
            messagebox.showwarning("Portable mode", str(exc), parent=self.dlg)
            return
        self.portable_msg.configure(fg="#666666")
        if on:
            lead = "Portable mode is on. " + report.text("Copied")
        else:
            lead = "Portable mode is off. " + (report.text("Copied back") if report else
                                               "Nothing changed in the portable copy, so nothing needed copying back.")
        self.show_portable_status(lead)
        self.show_folder_status()

    def restart_for_portable(self):
        self.close()
        self.app.restart_app()

    # ---- search ("startup", "language", "notifications" ...)
    SEARCH_HINT = "Search settings"
    SEARCH_ROWS = 8

    def _build_search_bar(self, dlg):
        bar = tk.Frame(dlg)
        bar.pack(side="top", fill="x", padx=14, pady=(10, 0))
        self.search_var = tk.StringVar()
        row = tk.Frame(bar)
        row.pack(fill="x")
        tk.Label(row, text="⌕", font=(UI, 13), anchor="w").pack(side="left", padx=(2, 6))
        self.search_entry = tk.Entry(row, textvariable=self.search_var, font=(UI, 11), relief="flat", bd=0,
                                     highlightthickness=1)
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.search_entry._is_search = True
        self.search_clear = tk.Button(row, text="✕", font=(UI, 9), relief="flat", bd=0, padx=8,
                                      command=self.clear_search)
        self.search_clear.pack(side="left", padx=(4, 0))
        self.search_hint = tk.Label(bar, text="Type what you are looking for, for example startup, language or "
                                    "notifications, and press Enter to jump to it.", font=(UI, 8), fg="#888888",
                                    anchor="w")
        self.search_hint.pack(fill="x", pady=(2, 0))
        self.search_list = tk.Listbox(dlg, height=self.SEARCH_ROWS, activestyle="none", exportselection=False,
                                      font=(UI, 10), relief="solid", bd=1)
        self.search_hits = []
        self._search_index = None
        self._search_ready = False
        self.search_var.trace_add("write", lambda *a: self._search_changed())
        e = self.search_entry
        e.bind("<Down>", lambda ev: (self._search_move(1), "break")[1])
        e.bind("<Up>", lambda ev: (self._search_move(-1), "break")[1])
        e.bind("<Return>", lambda ev: (self._search_go(), "break")[1])
        e.bind("<FocusIn>", lambda ev: setattr(self, "_search_index", None))      # texts may have changed (language)
        self.search_list.bind("<ButtonRelease-1>", lambda ev: self._search_go())
        self.search_list.bind("<Return>", lambda ev: self._search_go())

    def _escape(self, event=None):
        if self.search_var.get() or self.search_list.winfo_ismapped():
            self.clear_search()
            return "break"
        self.close()

    def clear_search(self):
        self.search_var.set("")
        self._hide_results()

    def _hide_results(self):
        self.search_list.place_forget()
        self.search_hits = []

    def _collect_index(self):
        """Every label, switch title and button text of every settings page (what is on screen, in the language
        in use), so a setting added later is found without anybody listing it."""
        entries = []
        titles = dict(self.PAGES)
        for key, (sf, body) in self.pages.items():
            page_title = titles.get(key, key)
            entries.append({"page": key, "page_title": page_title, "title": page_title, "text": "", "widget": None,
                            "is_page": True})
            if key == "patchnotes":
                continue                                           # the release notes would answer every word

            def font_info(label):
                font = str(getattr(label, "_base_font", None) or label.cget("font"))
                nums = [abs(int(n)) for n in re.findall(r"-?\d+", font)]
                return (nums[-1] if nums else 10), "bold" in font.lower()

            def walk(w, heading):
                kids = w.winfo_children()
                labels = [c for c in kids if c.winfo_class() == "Label" and len(str(c.cget("text")).strip()) >= 3]
                head = next((c for c in labels if not font_info(c)[0] <= 9), None)
                hints = " ".join(str(c.cget("text")).strip() for c in labels if font_info(c)[0] <= 9)
                for child in kids:
                    cls = child.winfo_class()
                    text = str(child.cget("text") or "").strip() if cls in ("Label", "Button", "Checkbutton") else ""
                    if len(text) >= 3 and text not in ("\u2315", "\u2715"):
                        size, bold = font_info(child) if cls == "Label" else (10, False)
                        if cls == "Label" and bold and size >= 11 and w is body:
                            heading = text                         # a card's heading: it names the settings below it
                            entries.append({"page": key, "page_title": page_title, "title": text, "text": "",
                                            "widget": child, "is_page": False})
                        elif cls == "Label" and size <= 9:         # an explanation: filed under the title next to it
                            title = str(head.cget("text")).strip() if head is not None else heading
                            entries.append({"page": key, "page_title": page_title, "title": (title or text)[:90],
                                            "text": text if title != text else "", "widget": child, "is_page": False})
                        elif cls == "Label":
                            entries.append({"page": key, "page_title": page_title, "title": text[:90],
                                            "text": hints, "widget": child, "is_page": False})
                        else:                                       # a button
                            entries.append({"page": key, "page_title": page_title, "title": text[:90],
                                            "text": heading, "widget": child, "is_page": False})
                    walk(child, heading)

            walk(body, "")
        return entries

    def _search_changed(self):
        if not getattr(self, "_search_ready", False):
            return
        query = self.search_var.get().strip()
        if not query:
            self._hide_results()
            return
        if self._search_index is None:
            self._search_index = self._collect_index()
        self.search_hits = settings_search.search(self._search_index, query, limit=self.SEARCH_ROWS)
        lb = self.search_list
        lb.delete(0, "end")
        if not self.search_hits:
            lb.insert("end", "Nothing matches that")
        for e in self.search_hits:
            lb.insert("end", e["page_title"] if e["is_page"] else f"{e['page_title']}  ›  {e['title']}")
        if self.search_hits:
            lb.selection_set(0)
        lb.configure(height=max(1, min(self.SEARCH_ROWS, lb.size())))
        self._place_results()

    def _place_results(self):
        self.dlg.update_idletasks()
        e = self.search_entry
        x = e.winfo_rootx() - self.dlg.winfo_rootx()
        y = e.winfo_rooty() - self.dlg.winfo_rooty() + e.winfo_height() + 2
        self.search_list.place(x=x, y=y, width=max(240, e.winfo_width()))
        self.search_list.lift()

    def _search_move(self, step):
        lb = self.search_list
        if not self.search_hits:
            return
        cur = lb.curselection()
        i = (cur[0] if cur else -1) + step
        i = max(0, min(len(self.search_hits) - 1, i))
        lb.selection_clear(0, "end")
        lb.selection_set(i)
        lb.see(i)

    def _search_go(self):
        cur = self.search_list.curselection()
        if not self.search_hits or not cur:
            return
        self.goto_setting(self.search_hits[cur[0]])
        self._hide_results()

    def goto_setting(self, entry):
        """Open the page of a search result, scroll to the setting and light it up for a moment."""
        self.show_page(entry["page"])
        widget = entry.get("widget")
        if widget is None:
            return
        self.dlg.update_idletasks()
        sf = self.pages[entry["page"]][0]
        try:
            inner_h = max(1, sf.inner.winfo_height())
            y = widget.winfo_rooty() - sf.inner.winfo_rooty()
            sf.canvas.yview_moveto(max(0.0, min(1.0, (y - 60) / inner_h)))
            old = widget.cget("bg")
            widget.configure(bg=self.app.pal["select"])
            widget.after(1600, lambda: widget.winfo_exists() and widget.configure(bg=old))
        except tk.TclError:
            pass

    # ---- accessibility
    def _build_accessibility(self):
        body = self._new_page("accessibility", "Accessibility", "Make Toolbox easier to see, read and use.")
        box = _card(body)
        self.a11y_motion = _switch_row(
            box, "Reduce animations",
            "Off by default. Switches, dice, coins, fades between views, the opening animation and the moving rainbow "
            "colour jump to their end instead of moving.",
            access.reduce_motion(), lambda on: self.set_access(access.REDUCE_MOTION, on))
        _line(box)
        self.a11y_text = _switch_row(
            box, "Larger interface text",
            "Off by default. Makes all text in Toolbox about 30% bigger, on top of the text size you picked in Size & text.",
            access.large_text(), lambda on: self.set_access(access.LARGE_TEXT, on))
        _line(box)
        self.a11y_keys = _switch_row(
            box, "Improved keyboard navigation",
            "Off by default. Shows a clear outline on whatever has the keyboard focus. Tab and Shift+Tab move between "
            "buttons and switches, Space or Enter use them, Escape goes back, and Ctrl+F searches.",
            access.keyboard(), lambda on: self.set_access(access.KEYBOARD, on))
        _line(box)
        self.a11y_contrast = _switch_row(
            box, "High contrast",
            "Off by default. Black and white with strong outlines and one bright accent colour. It replaces the "
            "colour scheme and accent colour while it is on (dark or light mode still decides black or white).",
            access.high_contrast(), lambda on: self.set_access(access.HIGH_CONTRAST, on))

    def set_access(self, key, on):
        system.set_setting(key, bool(on))
        access.apply()
        launcher = self.app
        launcher.apply_text_size()                       # also repaints every colour and font
        try:
            launcher.refresh_grid()
        except tk.TclError:
            pass
        self.dlg.update_idletasks()

    # ---- troubleshooting: Safe Mode, Repair, going back to the previous version
    def _bg(self, work, done):
        """Run work() on a thread; done(result, error) is called here, on the window's thread."""
        q = queue.Queue()

        def run():
            try:
                q.put((work(), None))
            except BaseException as e:                   # noqa: BLE001
                q.put((None, e))
        threading.Thread(target=run, daemon=True).start()

        def poll():
            try:
                result, error = q.get_nowait()
            except queue.Empty:
                try:
                    self.dlg.after(120, poll)
                except tk.TclError:
                    pass
                return
            try:
                done(result, error)
            except tk.TclError:
                pass
        self.dlg.after(120, poll)

    def _build_troubleshoot(self):
        body = self._new_page("troubleshoot", "Troubleshooting",
                              "If Toolbox crashes or acts strangely after an update or a setting change.")
        # -- Safe Mode
        box = _card(body, "Safe Mode")
        tk.Label(box, text="Starts Toolbox with third-party integrations and background features switched off: the tray "
                           "icon, browser watching for video downloads, update checks, download/mail/reminder watching, "
                           "tools that open at start and the opening animation. Nothing is changed or deleted, and your "
                           "settings are back as soon as you start Toolbox normally. Toolbox also switches Safe Mode on "
                           "by itself after it failed to start twice in a row. You can also start it with --safe-mode.",
                 font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380).pack(fill="x")
        row = tk.Frame(box)
        row.pack(fill="x", pady=(10, 0))
        if safemode.active():
            tk.Label(row, text="Safe Mode is on right now.", font=(UI, 10, "bold"), anchor="w").pack(side="left")
            tk.Button(row, text="Restart normally", font=(UI, 10), padx=12, pady=4,
                      command=self.restart_normally).pack(side="right")
        else:
            tk.Button(row, text="Restart in Safe Mode", font=(UI, 10), padx=12, pady=4,
                      command=self.restart_in_safe_mode).pack(side="left")
        # -- Repair
        box = _card(body, "Repair Toolbox")
        tk.Label(box, text="Checks the files Toolbox needs: its settings and data files, and (for a copy installed with "
                           "Toolbox Setup) the program files. A damaged settings file is restored from the copy kept at "
                           "the save before; missing or changed program files are put back by installing this same "
                           "version again. Your data stays as it is.",
                 font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380).pack(fill="x")
        row = tk.Frame(box)
        row.pack(fill="x", pady=(10, 0))
        self.repair_btn = tk.Button(row, text="Check Toolbox", font=(UI, 10), padx=12, pady=4, command=self.run_repair_scan)
        self.repair_btn.pack(side="left")
        self.repair_fix_btn = tk.Button(row, text="Repair now", font=(UI, 10, "bold"), padx=12, pady=4,
                                        command=self.run_repair_fix)
        self.repair_msg = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380)
        self.repair_msg.pack(fill="x", pady=(8, 0))
        self._repair_problems = []
        # -- Diagnostics
        box = _card(body, "Diagnostics")
        tk.Label(box, text="Copies a block of text about this copy of Toolbox - its version, your PC, a summary of the "
                           "settings and the end of the error log - so you can paste it into a message when something "
                           "does not work. Passwords, keys and tokens are left out, and so are personal things like "
                           "reminders, notes and file names. Nothing is sent anywhere: it only goes to the clipboard.",
                 font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380).pack(fill="x")
        row = tk.Frame(box)
        row.pack(fill="x", pady=(10, 0))
        self.diag_btn = tk.Button(row, text="Copy diagnostics", font=(UI, 10), padx=12, pady=4, command=self.copy_diagnostics)
        self.diag_btn.pack(side="left")
        self.diag_msg = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380)
        self.diag_msg.pack(fill="x", pady=(8, 0))
        # -- Rollback
        box = _card(body, "Go back to the previous version")
        self.keep_sw = _switch_row(
            box, "Keep a copy of the version I had before an update",
            "On by default. Before an update is installed, the program you are using now is kept (one copy only, about "
            "the size of Toolbox itself) so you can come back to it if the new version causes trouble.",
            rollback.enabled(), lambda on: system.set_setting(rollback.SETTING, bool(on)))
        self.rollback_msg = tk.Label(box, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=380)
        self.rollback_msg.pack(fill="x", pady=(8, 0))
        row = tk.Frame(box)
        row.pack(fill="x", pady=(8, 0))
        self.rollback_btn = tk.Button(row, text="", font=(UI, 10), padx=12, pady=4, command=self.run_rollback)
        self.rollback_btn.pack(side="left")
        self.rollback_drop = tk.Button(row, text="Remove the kept copy", font=(UI, 10), padx=12, pady=4,
                                       command=self.drop_rollback)
        self.rollback_drop.pack(side="left", padx=8)
        self.refresh_rollback()

    def copy_diagnostics(self):
        try:
            text = diagnostics.copy(self.dlg, self.app)
        except Exception as e:  # noqa: BLE001
            self.diag_msg.config(text=f"Couldn't copy the diagnostics: {e.__class__.__name__}: {e}", fg="#c0392b")
            return
        self.diag_msg.config(text=f"Copied ({len(text.splitlines())} lines). Paste it into your message.", fg="#666666")

    def restart_in_safe_mode(self):
        if messagebox.askyesno("Safe Mode", "Toolbox restarts in Safe Mode now. Work that isn't saved in an open tool "
                               "is asked about first. Continue?", parent=self.dlg):
            self.close()
            self.app.restart_in_safe_mode()

    def restart_normally(self):
        self.close()
        self.app.restart_app()

    # repair
    def run_repair_scan(self):
        self.repair_btn.config(state="disabled")
        self.repair_fix_btn.pack_forget()
        self.repair_msg.config(text="Checking...", fg="#666666")
        self._bg(repair.scan, self._repair_scanned)

    def _repair_scanned(self, problems, error):
        self.repair_btn.config(state="normal")
        if error is not None:
            self.repair_msg.config(text=f"The check could not finish: {error}", fg="#c0392b")
            return
        self._repair_problems = problems or []
        if not self._repair_problems:
            note = "" if update.can_self_update() else "\n(The program files can only be checked in a copy installed " \
                                                     "with Toolbox Setup.)"
            self.repair_msg.config(text="Everything looks fine: nothing is missing or damaged." + note, fg="#666666")
            return
        self.repair_msg.config(text="Found:\n" + "\n".join("• " + p.text for p in self._repair_problems), fg="#c0392b")
        self.repair_fix_btn.pack(side="left", padx=8)

    def run_repair_fix(self):
        problems = self._repair_problems
        needs_install = any(p.kind in ("missing", "changed") for p in problems)
        if needs_install and not (update.can_self_update() and update.configured()):
            messagebox.showinfo("Repair Toolbox", "Program files can only be put back in a copy installed with Toolbox "
                                "Setup. Install Toolbox again with the Setup file to fix them.", parent=self.dlg)
            needs_install = False
        if needs_install and not messagebox.askyesno(
                "Repair Toolbox", "Missing or changed program files were found. Toolbox downloads its own installer for "
                "this version (internet needed), installs it over the current files and restarts. Your settings and data "
                "stay. Continue?", parent=self.dlg):
            needs_install = False
        self.repair_fix_btn.config(state="disabled")
        started = {"yes": False}

        def reinstall():
            started["yes"] = True
            return "Program files: the installer for this version is being downloaded..."

        def work():
            done = repair.fix([p for p in problems if needs_install or p.kind not in ("missing", "changed")],
                              reinstall=reinstall if needs_install else None)
            info = update.release_for(VERSION) if started["yes"] else None
            return done, info

        def finished(result, error):
            self.repair_fix_btn.config(state="normal")
            if error is not None:
                self.repair_msg.config(text=f"Repair stopped: {error}", fg="#c0392b")
                return
            done, info = result
            self.repair_msg.config(text="\n".join(done), fg="#666666")
            self.repair_fix_btn.pack_forget()
            if info is not None:
                self._reinstall_from(info, "Repair Toolbox", self.repair_msg)

        self._bg(work, finished)

    def _reinstall_from(self, info, title, label):
        """Download a release's installer, then run it (Toolbox closes; the installer puts that version in place)."""
        def work():
            def progress(done, total):
                if total:
                    self.dlg.after(0, lambda: label.config(text=f"Downloading... {done / 1e6:.0f} of {total / 1e6:.0f} MB"))
            return update.download(info, progress, lambda: False)

        def finished(path, error):
            if error is not None:
                label.config(text=f"The download failed: {error}", fg="#c0392b")
                return
            try:
                update.set_state(installed=info.tag)
                update.launch_installer(path)
            except OSError as e:
                label.config(text=f"Couldn't start the installer: {e}", fg="#c0392b")
                return
            self.close()
            self.app.quit()

        label.config(text=f"Downloading Toolbox {info.tag}...", fg="#666666")
        self._bg(work, finished)

    # rollback
    def refresh_rollback(self):
        kept = rollback.available()
        installed = update.can_self_update()
        if kept:
            self.rollback_msg.config(text=f"A copy of Toolbox v{str(kept['version']).lstrip('vV')} is kept on this computer "
                                          f"({kept['size'] / 1e6:.0f} MB).")
            self.rollback_btn.config(text=f"Go back to v{str(kept['version']).lstrip('vV')}", state="normal")
            self.rollback_drop.pack(side="left", padx=8)
        else:
            self.rollback_msg.config(text="No copy is kept yet: one is saved the next time Toolbox updates itself. You "
                                          "can also fetch the previous version from GitHub.")
            self.rollback_btn.config(text="Download the previous version", state="normal")
            self.rollback_drop.pack_forget()
        if not installed:
            self.rollback_btn.config(state="disabled")
            self.rollback_msg.config(text=self.rollback_msg.cget("text") + "\nThis copy wasn't installed with Toolbox "
                                     "Setup, so it can't swap itself.")

    def run_rollback(self):
        kept = rollback.available()
        if kept:
            if not messagebox.askyesno("Go back", f"Toolbox closes and starts again as v{str(kept['version']).lstrip('vV')}. "
                                       "Your settings and data stay. Continue?", parent=self.dlg):
                return
            try:
                rollback.perform()
            except OSError as e:
                self.rollback_msg.config(text=str(e), fg="#c0392b")
                return
            self.close()
            self.app.quit()
            return
        self.rollback_btn.config(state="disabled")
        self.rollback_msg.config(text="Looking for the previous version on GitHub...", fg="#666666")

        def finished(info, error):
            self.rollback_btn.config(state="normal")
            if error is not None:
                self.rollback_msg.config(text=str(error), fg="#c0392b")
                return
            if messagebox.askyesno("Go back", f"The previous version is {info.tag}. Toolbox downloads its installer "
                                   f"and restarts as {info.tag}. Your settings and data stay. Continue?", parent=self.dlg):
                self._reinstall_from(info, "Go back", self.rollback_msg)
        self._bg(update.previous_release, finished)

    def drop_rollback(self):
        freed = rollback.discard()
        self.refresh_rollback()
        self.rollback_msg.config(text=self.rollback_msg.cget("text") + f"\nRemoved the kept copy ({freed / 1e6:.0f} MB freed).")

    def close(self):
        try:
            self.app.size_listeners.remove(self.sync_sizes)
        except ValueError:
            pass
        self._drop_launch_listener()
        try:
            self.dlg.withdraw()                      # it is gone at once; tearing down its 1000+ widgets takes a moment on some PCs
            self.dlg.update_idletasks()
        except tk.TclError:
            pass
        self.dlg.destroy()

    # ---- sizes
    def _slider_row(self, parent, title, hint, lo, hi, value, which):
        tk.Label(parent, text=title, font=(UI, 10, "bold"), anchor="w").pack(fill="x")
        tk.Label(parent, text=hint, font=(UI, 9), fg="#666666", anchor="w", justify="left",
                 wraplength=380).pack(fill="x")
        row = tk.Frame(parent)
        row.pack(fill="x", pady=(6, 0))
        scale = tk.Scale(row, from_=lo, to=hi, resolution=5, orient="horizontal", length=250, showvalue=False,
                         command=lambda v, w=which: self._slid(w, v))
        scale.set(round(value * 100))
        scale.pack(side="left")
        label = tk.Label(row, text=f"{round(value * 100)}%", width=5, font=(UI, 10))
        label.pack(side="left", padx=(8, 4))
        tk.Button(row, text="Reset", font=(UI, 9), padx=8, pady=1,
                  command=lambda sc=scale: sc.set(100)).pack(side="left")
        scale.value_label = label
        return scale

    def _slid(self, which, raw):
        scale = self.menu_scale if which == "menu" else self.text_scale
        scale.value_label.configure(text=f"{int(float(raw))}%")
        current = self.app.menu_scale if which == "menu" else self.app.text_scale
        if abs(float(raw) / 100 - current) < 0.001:     # not a user move: the slider was just synced (Tk calls
            return                                       # a Scale's command lazily, so a lock flag isn't enough)
        pending = self._slide_after.pop(which, None)
        if pending:
            self.dlg.after_cancel(pending)
        self._slide_after[which] = self.dlg.after(70, lambda: self._apply_slider(which))

    def _apply_slider(self, which):
        self._slide_after.pop(which, None)
        if not self.dlg.winfo_exists():
            return
        if which == "menu":
            self.app.set_sizes(menu=self.menu_scale.get() / 100)
        else:
            self.app.set_sizes(text=self.text_scale.get() / 100)
            self._refit_width()

    def _refit_width(self):
        """Bigger text needs a wider window: grow it so nothing is cut off (never wider than the screen)."""
        dlg = self.dlg
        for sf, _ in self.pages.values():
            sf.fit_request(extra_width=18)
        w, h = self._wanted_size()
        w = min(max(dlg.winfo_width(), w), dlg.winfo_screenwidth() - 60)
        h = max(dlg.winfo_height(), h)                  # the side menu grows with the text too
        dlg.geometry(f"{w}x{h}")

    def sync_sizes(self):
        """Ctrl + wheel changed the menu size elsewhere: move the slider with it."""
        if not self.dlg.winfo_exists():
            raise tk.TclError("closed")
        self._sync_lock = True
        try:
            for which, scale, value in (("menu", self.menu_scale, self.app.menu_scale),
                                        ("text", self.text_scale, self.app.text_scale)):
                if which in self._slide_after:          # the user is still dragging this one: leave it alone
                    continue
                scale.set(round(value * 100))
                scale.value_label.configure(text=f"{round(value * 100)}%")
        finally:
            self._sync_lock = False

    # ---- appearance
    def refresh_marks(self):
        app = self.app
        for name, sw in self.scheme_sw.items():
            sw.set_selected(name == app.scheme)
        self.scheme_custom.color = app.scheme_color or "#9ca3af"
        self.scheme_custom.set_selected(app.scheme == "Custom")
        self.scheme_name.configure(text=f"Custom {app.scheme_color}" if app.scheme == "Custom" else app.scheme)
        rgb = rgbmode.is_rgb(app.accent)
        custom = app.accent and not rgb and app.accent not in ACCENTS.values()
        for name, sw in self.accent_sw.items():
            sw.set_selected(not custom and not rgb and ACCENTS[name] == app.accent)
        self.accent_rgb.set_selected(rgb)
        self.accent_name.configure(text="RGB - the accent colour glides through the rainbow" if rgb else
                                   "Custom " + app.accent if custom else
                                   next((n for n, c in ACCENTS.items() if c == app.accent), "Auto"))

    def set_dark(self, is_dark):
        self.app.set_look(mode="dark" if is_dark else "light")

    def open_hub(self):
        from toolbox_app.tools import customization_ui
        hub = customization_ui.open_hub(self.app, self.dlg)
        hub.on_change = self._hub_changed

    def _hub_changed(self):
        """Something was changed in the Customization hub: the marks on this page follow."""
        for fn in (self.refresh_marks, self._clock_marks):
            try:
                fn()
            except (tk.TclError, AttributeError, KeyError):
                pass

    def pick_scheme(self, name):
        self.app.set_look(scheme=name)
        self.refresh_marks()

    def pick_scheme_custom(self):
        """Any colour as the main colour scheme: it tints the backgrounds and becomes the accent."""
        picked = colorchooser.askcolor(color=self.app.scheme_color or None, parent=self.dlg,
                                       title="Choose the main colour")[1]
        if picked:
            self.app.set_look(scheme="Custom", scheme_color=picked.lower())
            self.refresh_marks()

    def pick_accent(self, name):
        self.app.set_look(accent=ACCENTS[name] or "")
        self.refresh_marks()

    def pick_accent_rgb(self):
        self.app.set_look(accent=rgbmode.RGB)
        self.refresh_marks()

    def pick_custom(self):
        picked = colorchooser.askcolor(color=self.app.accent if self.app.accent.startswith("#") else None, parent=self.dlg,
                                       title="Choose an accent colour")[1]
        if picked:
            self.app.set_look(accent=picked.lower())
            self.refresh_marks()

    # ---- start-up
    def set_autostart(self, on):
        try:
            system.set_autostart(on)
        except OSError as e:
            messagebox.showerror("Settings", f"Couldn't change this setting:\n{e}", parent=self.dlg)
        finally:
            actual = system.get_autostart()
            if actual != on:
                self.auto.on, self.auto._pos = actual, 1.0 if actual else 0.0
                self.auto.draw()
        system.set_setting("autostart", system.get_autostart())

    def set_tray(self, on):
        system.set_setting("tray", bool(on))

    def set_tray_unfocused(self, on):
        system.set_setting("tray_unfocused", bool(on))
        self.app.sync_idle_tray()

    def set_open_in_menu(self, on):
        system.set_setting("open_in_menu", bool(on))

    def set_tray_download(self, on):
        system.set_setting("tray_download", bool(on))

    def set_game_tray(self, on):
        system.set_setting("game_tray", bool(on))

    def set_intro(self, on):
        system.set_setting("intro", bool(on))

    def set_intro_sound(self, on):
        system.set_setting("intro_sound", bool(on))

    # ---- the job queue
    def _build_jobs(self):
        body = self._new_page("jobs", "Jobs", "Downloads, conversions and other long jobs are listed in the job queue, "
                                              "so you can see what is running, waiting, finished or failed.")
        box = _card(body, "Job queue")
        self.jobs_keep = _switch_row(
            box, "Keep jobs running when I close a tool",
            "On by default. A download or conversion that you started carries on in the background after you leave "
            "its tool, so you can use other tools meanwhile. Off: closing a tool cancels its jobs.",
            bool(system.get_setting("jobs_keep_running", True)), self.set_jobs_keep)
        _line(box)
        self.jobs_notify = _switch_row(
            box, "Tell me when a job keeps running in the background",
            "On by default. A notification the first time this happens after each start of the PC.",
            bool(system.get_setting("jobs_notify_first", True)), self.set_jobs_notify)
        _line(box)
        row = tk.Frame(box)
        row.pack(fill="x", pady=3)
        tk.Label(row, text="Jobs at the same time", font=(UI, 10)).pack(side="left")
        self.jobs_parallel = tk.Spinbox(row, from_=1, to=4, width=3, font=(UI, 10), command=self.set_jobs_parallel)
        self.jobs_parallel.delete(0, "end")
        try:
            cur = max(1, min(4, int(system.get_setting("jobs_parallel", 2))))
        except (TypeError, ValueError):
            cur = 2
        self.jobs_parallel.insert(0, str(cur))
        self.jobs_parallel.pack(side="left", padx=6)
        self.jobs_parallel.bind("<FocusOut>", lambda e: self.set_jobs_parallel())
        self.jobs_parallel.bind("<Return>", lambda e: self.set_jobs_parallel())
        tk.Label(box, text="More jobs at once finish sooner but ask more of a slow PC. The rest wait in the queue.",
                 font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=420).pack(fill="x", pady=(4, 0))
        row = tk.Frame(box)
        row.pack(fill="x", pady=(10, 0))
        self.jobs_open_btn = tk.Button(row, text="Open the job queue", font=(UI, 10), padx=12, pady=4,
                                       command=lambda: self.app.open_jobs())
        self.jobs_open_btn.pack(side="left")

    def set_jobs_keep(self, on):
        system.set_setting("jobs_keep_running", bool(on))

    def set_jobs_notify(self, on):
        system.set_setting("jobs_notify_first", bool(on))

    def set_jobs_parallel(self):
        try:
            n = max(1, min(4, int(self.jobs_parallel.get())))
        except (TypeError, ValueError):
            n = 2
        self.jobs_parallel.delete(0, "end")
        self.jobs_parallel.insert(0, str(n))
        system.set_setting("jobs_parallel", n)
        try:
            from toolbox_app import jobs
            jobs.QUEUE._pump()
        except Exception:
            pass

    # ---- tools that stay open
    def _build_tools(self):
        body = self._new_page("tools", "Tools", "Choose which tools stay open (and keep working) when you go back to the "
                                                "menu. Coming back to such a tool shows it exactly as you left it. "
                                                "\"Clear settings\" makes one tool forget what it remembered.")
        from toolbox_app import tool_tips
        tips = _card(body, "Tips")
        self.tips_switch = _switch_row(
            tips, "Show tips the first time I open a tool",
            "On by default. A few small cards point out what a tool is and how to get around in it. Each one has a Skip button.",
            tool_tips.enabled(), tool_tips.set_enabled)
        _line(tips)
        def tips_again():
            tool_tips.reset_seen()
            tool_tips.set_enabled(True)
            self.tips_switch.on = True
            self.tips_switch._pos = 1.0
            self.tips_switch.draw()

        tk.Button(tips, text="Show every tip again", font=(UI, 9), padx=8, pady=2, command=tips_again).pack(anchor="w")
        cfg = self.app.recent_keep_settings()
        recent = _card(body, "Recently used tools")
        self.recent_switch = _switch_row(
            recent, "Keep my last few tools open for a while",
            "Off by default. When you go back to the menu, the tool you were using stays open behind it, so you can "
            "jump to another tool and back without losing your progress. When the time is up it closes by itself; "
            "if it has work that isn't saved, Toolbox asks first whether to close it and save.",
            cfg["on"], self.set_recent_on)
        _line(recent)
        nums = tk.Frame(recent)
        nums.pack(fill="x", pady=3)
        tk.Label(nums, text="Keep the last", font=(UI, 10)).pack(side="left")
        self.recent_count = tk.Spinbox(nums, from_=1, to=10, width=3, font=(UI, 10), command=self.set_recent_numbers)
        self.recent_count.delete(0, "end")
        self.recent_count.insert(0, str(cfg["count"]))
        self.recent_count.pack(side="left", padx=6)
        tk.Label(nums, text="tools, each for", font=(UI, 10)).pack(side="left")
        self.recent_minutes = tk.Spinbox(nums, from_=1, to=240, width=4, font=(UI, 10), command=self.set_recent_numbers)
        self.recent_minutes.delete(0, "end")
        self.recent_minutes.insert(0, str(cfg["minutes"]))
        self.recent_minutes.pack(side="left", padx=6)
        tk.Label(nums, text="minutes", font=(UI, 10)).pack(side="left")
        for sp in (self.recent_count, self.recent_minutes):
            sp.bind("<FocusOut>", lambda e: self.set_recent_numbers())
            sp.bind("<Return>", lambda e: self.set_recent_numbers())
        tk.Label(recent, text="A tool that is busy (converting, playing music, ...) is not closed while it is working. "
                              "Tools you switched on below stay open for good.", font=(UI, 9), fg="#666666",
                 anchor="w", justify="left", wraplength=420).pack(fill="x", pady=(4, 0))
        self.idle_switch = _switch_row(
            recent, "Close background tools that have nothing to do",
            "On by default. A tool that is running behind the menu without being set to stay open for good closes by itself "
            "after 30 minutes with no task going on in it (a download, conversion, music, ... keeps it open). If it has work that "
            "isn't saved, Toolbox asks first.", self.app.idle_close_enabled(), lambda on: self.app.set_idle_close(on))
        startup = _card(body, "Loading tools")
        self.lazy_switch = _switch_row(
            startup, "Load tools only when they are opened",
            "Off by default: every tool is loaded while Toolbox starts, so opening a big tool is instant. Switch this on for a "
            "faster start; then each tool is loaded the first time you open it, which can take a few seconds for big ones. "
            "Takes effect the next time Toolbox starts.", self.app.lazy_loading_enabled(), lambda on: self.app.set_lazy_loading(on))
        mods = _card(body, "Mod manager")
        self.mod_link_switches = {}
        for scheme, title, hint in (
                ("nxm", "Open Nexus Mods download links here",
                 "The green Mod Manager Download button on Nexus Mods installs Stardew Valley and Palworld mods in the Toolbox. "
                 "Turning this off gives the links back to the program that had them before."),
                ("ror2mm", "Open Thunderstore install links here",
                 "The Install with Mod Manager button on Thunderstore puts the mod in the right game and profile.")):
            self.mod_link_switches[scheme] = _switch_row(mods, title, hint, self.app.mod_link_on(scheme),
                                                         lambda on, sc=scheme: self.app.set_mod_link(sc, on))
        self.mod_watch_switch = _switch_row(
            mods, "Look for mod updates when Toolbox starts",
            "About twenty seconds after start (at most every 12 hours) the mods of the games you used are checked, and a notification "
            "names the ones that have a newer version.", self.app.mod_watch_enabled(), lambda on: self.app.set_mod_watch(on))
        box = _card(body, "Keep a tool open for good")
        self.keep_switches = {}
        self.launch_switches = {}
        self.clear_buttons = {}
        self.erase_buttons = {}
        entries = [e for e in self.app.ordered_tools()]
        for n, entry in enumerate(entries):
            if n:
                _line(box)
            eid = entry.get("id", entry["name"])
            sw = _switch_row(box, self.app.title_for(entry), "Keep this tool open in the background",
                             self.app.is_keep_open(entry), lambda on, e=entry: self.set_keep(e, on),
                             extra=lambda row, e=entry, i=eid: self._clear_button(row, e, i))
            self.keep_switches[eid] = sw
            self.launch_switches[eid] = _switch_row(
                box, "    Launch when Toolbox launches", "Starts this tool quietly in the background every time Toolbox "
                "starts. This also turns on keeping it open.", self.app.is_autolaunch(entry),
                lambda on, e=entry: self.set_launch(e, on))
        if not entries:
            tk.Label(box, text="No tools yet.", anchor="w").pack(fill="x")
        if self.sync_launch not in self.app.autolaunch_listeners:
            self.app.autolaunch_listeners.append(self.sync_launch)           # the switches inside Reminders / Automation Hub change these too
            self.dlg.bind("<Destroy>", self._drop_launch_listener, add="+")

    def sync_launch(self):
        """"Launch when Toolbox launches" / "keep open" was changed somewhere else: show it here."""
        for entry in self.app.ordered_tools():
            eid = entry.get("id", entry["name"])
            self._show_switch(self.launch_switches.get(eid), self.app.is_autolaunch(entry))
            self._show_switch(self.keep_switches.get(eid), self.app.is_keep_open(entry))

    def _drop_launch_listener(self, event=None):
        if event is None or event.widget is self.dlg:
            try:
                self.app.autolaunch_listeners.remove(self.sync_launch)
            except ValueError:
                pass

    def _clear_button(self, row, entry, eid):
        btn = tk.Button(row, text="Clear settings", font=(UI, 9), command=lambda: self.clear_settings(entry, eid))
        btn.pack(side="right", padx=(12, 0))
        self.clear_buttons[eid] = btn
        data = saved_data(entry)
        if data:                                              # a tool that downloads things: a button for those, next to it
            erase = tk.Button(row, text=data[0], font=(UI, 9), command=lambda: self.erase_data(entry, eid))
            erase.pack(side="right", padx=(12, 0))
            self.erase_buttons[eid] = erase
        self._update_clear_button(entry, eid)

    def _update_clear_button(self, entry, eid):
        btn = self.clear_buttons.get(eid)
        if btn is None or not btn.winfo_exists():
            return
        has = bool(self.app.saved_settings_of(entry)) or bool(self.app.saved_data_count(entry))
        btn.configure(state="normal" if has else "disabled", text="Clear settings" if has else "Nothing saved")
        erase = self.erase_buttons.get(eid)
        if erase is not None and erase.winfo_exists():
            erase.configure(state="normal" if self.app.saved_data_count(entry) else "disabled")

    def erase_data(self, entry, eid):
        title = self.app.title_for(entry)
        if not messagebox.askyesno(
                "Erase saved chapters",
                f"Erase every chapter {title} saved on this computer?\n\n"
                "The stories stay in the list, with what you read, your favorites and your bookmarks. A chapter is "
                "downloaded again when you open it.",
                parent=self.dlg):
            return
        if self.app.erase_tool_data(entry) == "open":
            messagebox.showinfo("Erase saved chapters", f"{title} is open right now. Go back to the menu and try "
                                                        "again.", parent=self.dlg)
        self._update_clear_button(entry, eid)

    def clear_settings(self, entry, eid):
        title = self.app.title_for(entry)
        if saved_data(entry):                                 # a tool with downloads: they go too
            text = (f"Make {title} forget everything it remembered and erase the chapters it saved?\n\n"
                    "It will start like the first time. Your own files and your keys and tokens are not touched.")
        else:
            text = (f"Make {title} forget everything it remembered (folders, options, saved sites and so on)?\n\n"
                    "It will start like the first time. Your own files, your keys and tokens and what the tool "
                    "stores as data (for example your music library or reminders) are not touched.")
        if not messagebox.askyesno("Clear saved settings", text, parent=self.dlg):
            return
        if self.app.clear_tool_settings(entry) == "open":
            messagebox.showinfo("Clear saved settings", f"{title} is open right now. Go back to the menu and try "
                                                        "again.", parent=self.dlg)
        self._update_clear_button(entry, eid)

    def set_recent_on(self, on):
        self.app.set_recent_keep(on=bool(on))

    def set_recent_numbers(self):
        """The two number boxes: take what is typed (kept between the limits) and show what was really used."""
        try:
            count = int(float(self.recent_count.get()))
        except ValueError:
            count = None
        try:
            minutes = int(float(self.recent_minutes.get()))
        except ValueError:
            minutes = None
        new = self.app.set_recent_keep(count=count, minutes=minutes)
        for box, key in ((self.recent_count, "count"), (self.recent_minutes, "minutes")):
            box.delete(0, "end")
            box.insert(0, str(new[key]))

    @staticmethod
    def _show_switch(sw, on):
        if sw is not None and bool(sw.on) != bool(on):
            sw.on, sw._pos = bool(on), 1.0 if on else 0.0
            sw.draw()

    def set_keep(self, entry, on):
        eid = entry.get("id", entry["name"])
        if self.app.set_keep_open(entry, bool(on)):
            if not on:                                           # a tool that can't stay open can't start with Toolbox
                self._show_switch(self.launch_switches.get(eid), False)
            return
        self._show_switch(self.keep_switches.get(eid), True)     # cancelled: put the switch back

    def set_launch(self, entry, on):
        eid = entry.get("id", entry["name"])
        self.app.set_autolaunch(entry, bool(on))
        if on:
            self._show_switch(self.keep_switches.get(eid), True)

    # ---- updates
    def check_updates(self):
        self.upd_btn.configure(state="disabled")
        self.upd_msg.configure(text="Checking...", fg="#666666")

        def report(text, error):
            if not self.dlg.winfo_exists():
                return
            self.upd_btn.configure(state="normal")
            self.upd_msg.configure(text=text, fg="#c0392b" if error else "#666666")

        self.app.check_updates_now(report)

    # ---- data
    # ---- backup (export / import)
    def _backup_busy(self, busy, text=""):
        state = "disabled" if busy else "normal"
        for b in (self.export_btn, self.import_btn):
            b.configure(state=state)
        self.backup_msg.configure(text=text, fg="#666666")

    def _backup_ask_options(self):
        """Small window with the two choices for an export. Returns (include_keys, include_sounds) or None."""
        count, size = backup.sound_stats()
        d = tk.Toplevel(self.dlg)
        d.title("Export your data")
        d.transient(self.dlg)
        d.resizable(False, False)
        body = tk.Frame(d)
        body.pack(padx=22, pady=18)
        tk.Label(body, text="What should go in the backup?", font=(UI, 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text="Your settings, colours, names, favorites and pictures are always included.",
                 anchor="w", justify="left", wraplength=360).pack(fill="x", pady=(6, 10))
        keys = tk.BooleanVar(value=True)
        sounds = tk.BooleanVar(value=count > 0)
        tk.Checkbutton(body, text="API keys, tokens and saved passwords", variable=keys, anchor="w",
                       justify="left").pack(fill="x")
        tk.Label(body, text="Anyone who gets the file can use these keys, so keep it somewhere private. Leave this "
                            "off to type them again on the other PC.", font=(UI, 9), fg="#666666", anchor="w",
                 justify="left", wraplength=340).pack(fill="x", padx=(22, 0), pady=(0, 8))
        if count:
            tk.Checkbutton(body, text=f"Soundboard sounds ({count} file{'s' if count != 1 else ''}, "
                                      f"{backup.size_text(size)})", variable=sounds, anchor="w").pack(fill="x")
        row = tk.Frame(body)
        row.pack(fill="x", pady=(14, 0))
        result = {"value": None}

        def go(event=None):
            result["value"] = (bool(keys.get()), bool(sounds.get()) and count > 0)
            d.destroy()

        tk.Button(row, text="Choose where to save…", font=(UI, 10, "bold"), padx=10, command=go).pack(side="right")
        tk.Button(row, text="Cancel", width=10, command=d.destroy).pack(side="right", padx=(0, 8))
        d.bind("<Escape>", lambda e: d.destroy())
        self.app.apply_theme(d)
        d.update_idletasks()
        x = self.dlg.winfo_rootx() + (self.dlg.winfo_width() - d.winfo_reqwidth()) // 2
        y = self.dlg.winfo_rooty() + (self.dlg.winfo_height() - d.winfo_reqheight()) // 3
        d.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        try:
            d.grab_set()
        except tk.TclError:
            pass
        self.dlg.wait_window(d)
        return result["value"]

    def _backup_work(self, job, done):
        """Run job(progress) on a worker thread; done(result, error) is called on the window's thread."""
        box = {"text": "", "result": None, "error": None, "finished": False}

        def progress(text):
            box["text"] = text

        def run():
            try:
                box["result"] = job(progress)
            except backup.BackupError as e:
                box["error"] = str(e)
            except Exception as e:  # noqa: BLE001 - never leave the window stuck on "Working..."
                box["error"] = f"Something went wrong ({e.__class__.__name__}: {e})."
            box["finished"] = True

        def poll():
            gone = not self.dlg.winfo_exists()
            if box["finished"]:
                if gone:                      # Settings was closed meanwhile: just tidy up
                    leftover = box["result"]
                    if hasattr(leftover, "discard"):
                        leftover.discard()
                    return
                done(box["result"], box["error"])
                return
            if not gone and box["text"]:
                self.backup_msg.configure(text=box["text"])
            self.app.root.after(120, poll)

        threading.Thread(target=run, daemon=True).start()
        self.app.root.after(120, poll)

    def export_data(self):
        options = self._backup_ask_options()
        if options is None:
            return
        keys, sounds = options
        path = filedialog.asksaveasfilename(parent=self.dlg, title="Save your Toolbox backup", defaultextension=".zip",
                                            initialfile=backup.default_name(), filetypes=[("Toolbox backup", "*.zip")])
        if not path:
            return
        self._backup_busy(True, "Saving your backup...")

        def done(info, error):
            self._backup_busy(False)
            if error:
                self.backup_msg.configure(text=error, fg="#c0392b")
                messagebox.showerror("Export your data", error, parent=self.dlg)
                return
            text = f"Saved {backup.size_text(info['bytes'])} to {info['path']}"
            self.backup_msg.configure(text=text)
            messagebox.showinfo("Export your data", "Your backup is saved:\n\n" + info["path"] +
                                ("\n\nIt contains your API keys: keep it private." if info.get("secrets") else ""),
                                parent=self.dlg)

        self._backup_work(lambda progress: backup.export_backup(path, keys, sounds, progress), done)

    def import_data(self):
        path = filedialog.askopenfilename(parent=self.dlg, title="Choose a Toolbox backup",
                                          filetypes=[("Toolbox backup", "*.zip"), ("All files", "*.*")])
        if not path:
            return
        try:
            manifest = backup.read_manifest(path)
        except backup.BackupError as e:
            messagebox.showerror("Import your data", str(e), parent=self.dlg)
            return
        if not messagebox.askyesno(
                "Import your data",
                backup.describe(manifest) + "\n\n"
                "Importing replaces your current names, pictures, colours and tool settings with the ones in the "
                "backup. A copy of what you have now is saved first, so you can go back.\n\nImport it?",
                icon="warning", default="no", parent=self.dlg):
            return
        self._backup_busy(True, "Checking the backup...")

        def done(plan, error):
            if error:
                self._backup_busy(False)
                self.backup_msg.configure(text=error, fg="#c0392b")
                messagebox.showerror("Import your data", error, parent=self.dlg)
                return
            self.backup_msg.configure(text="Putting it in place...")
            self.dlg.update_idletasks()
            app = self.app
            try:
                app.release_user_data()              # lets go of the picture and background files first
                result = plan.apply()
            except Exception as e:  # noqa: BLE001
                plan.discard()
                app.reload_user_data()
                self._backup_busy(False)
                messagebox.showerror("Import your data",
                                     f"The import could not be finished ({e.__class__.__name__}: {e}).\n\n"
                                     f"A copy of your data from before is here:\n{plan.safety_path}",
                                     parent=self.dlg)
                return
            self.close()
            app.reload_user_data()
            text = "Your data was imported. Everything is the way it was in the backup."
            if result["missing"]:
                text += (f"\n\n{len(result['missing'])} saved folder(s) or file(s) from the old PC don't exist on "
                         "this one (for example a Downloads folder on another drive). A tool that uses one "
                         "will need a new folder chosen.")
            text += f"\n\nYour data from before the import is kept in:\n{plan.safety_path}"
            messagebox.showinfo("Import your data", text, parent=app.root)
            app.ask_for_keys()

        self._backup_work(lambda progress: backup.prepare_restore(path, progress), done)

    def clear_data(self):
        dlg = self.dlg
        if not messagebox.askyesno(
                "Clear user data",
                "This will permanently delete:\n\n"
                "  • your custom icon names and pictures\n"
                "  • your menu background\n"
                "  • your favorites\n"
                "  • your colours and dark mode choice\n"
                "  • remembered tool settings (folders, saved logins, etc.)\n"
                "  • your API keys and your soundboard sounds\n\n"
                "Do you want to continue?", icon="warning", default="no", parent=dlg):
            return
        if not self._type_delete():
            return
        self.close()
        self.app.clear_user_data()
        messagebox.showinfo("Clear user data", "Your saved data has been cleared.", parent=self.app.root)
        self.app.ask_for_keys()                 # like on a first start: the window with the list of keys
        self.app.ask_for_firstrun()             # and then the options window

    def _type_delete(self):
        """Second confirmation: the word DELETE has to be typed."""
        d = tk.Toplevel(self.dlg)
        d.title("Are you absolutely sure?")
        d.transient(self.dlg)
        d.resizable(False, False)
        body = tk.Frame(d)
        body.pack(padx=22, pady=18)
        tk.Label(body, text="This cannot be undone.", font=(UI, 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text="Type DELETE below to confirm.", anchor="w").pack(fill="x", pady=(6, 8))
        var = tk.StringVar()
        entry = tk.Entry(body, textvariable=var, width=24, font=(UI, 11))
        entry.pack(fill="x", ipady=3)
        row = tk.Frame(body)
        row.pack(fill="x", pady=(14, 0))
        result = {"ok": False}

        def ok(event=None):
            if var.get().strip() == "DELETE":
                result["ok"] = True
                d.destroy()

        confirm = tk.Button(row, text="Delete everything", font=(UI, 10, "bold"), padx=10,
                            state="disabled", command=ok)
        confirm.pack(side="right")
        tk.Button(row, text="Cancel", width=10, command=d.destroy).pack(side="right", padx=(0, 8))
        var.trace_add("write", lambda *a: confirm.configure(
            state="normal" if var.get().strip() == "DELETE" else "disabled"))
        entry.bind("<Return>", ok)
        d.bind("<Escape>", lambda e: d.destroy())
        self.app.apply_theme(d)
        d.update_idletasks()
        x = self.dlg.winfo_rootx() + (self.dlg.winfo_width() - d.winfo_reqwidth()) // 2
        y = self.dlg.winfo_rooty() + (self.dlg.winfo_height() - d.winfo_reqheight()) // 3
        d.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        try:
            d.grab_set()
        except tk.TclError:
            pass
        entry.focus_set()
        self.dlg.wait_window(d)
        return result["ok"]
