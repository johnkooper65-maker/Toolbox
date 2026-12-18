"""The windows that belong to the Android-style main menu: an opened folder, the "+" panel (add widgets, the App screen)
and the App screen itself (the hidden apps). They are small windows over the menu; a folder and the App screen show
their tools with the same tile grid as the menu, so click, right-click, favorites, hover descriptions, a tool switched
off by the administrator and the like work in there exactly as they do outside."""
import tkinter as tk
from tkinter import ttk

from toolbox_app import dpi, menulayout as ml
from toolbox_app.secret_crack import CrackSecret
from toolbox_app.menu import ToolGrid, TILE_H, TILE_PAD, TILE_W, WidgetTip, popup, themed_menu

OPEN_MS = 170
OPEN_STEPS = 9


class PanelHost:
    """What a tile grid inside a panel sees as its 'launcher': everything is the real launcher's, except which tools
    are shown and what happens on a click."""

    layout = "grid"
    def snow_active(self):
        return False                                         # snow falls on the menu itself, not inside folders

    drop_out = None                                          # set by a folder: called with the keys carried out of it
    query = ""
    search_visible = False
    fav_only = False

    def __init__(self, host, entries_fn, on_open, context_fn, order_fn=None):
        self._host = host
        self._entries = entries_fn
        self._on_open = on_open
        self._context = context_fn
        self._order = order_fn

    def __getattr__(self, name):
        return getattr(self._host, name)

    def visible_tools(self):
        return self._entries()

    def menu_entries(self):
        return self._entries()

    def ordered_tools(self):
        return self._entries()

    def android_active(self):
        return False

    def plus_visible(self):
        return False

    def background_source(self):
        return None

    def open_entry(self, entry):
        self._on_open(entry)

    def context_menu(self, entry, x, y):
        self._context(entry, x, y)

    def selection_context_menu(self, entries, x, y):
        self._host.selection_context_menu(entries, x, y)

    def set_order(self, ids):
        if self._order is not None:
            self._order(ids)

    def refresh_grid(self, animate=False):
        self._host.refresh_grid(animate)


class GridWindow(tk.Toplevel):
    """A window with a tile grid in it (a folder, the App screen)."""

    def __init__(self, host, title, entries_fn, context_fn, order_fn=None, header=None, empty_text="", origin=None):
        super().__init__(host.root)
        self.host = host
        self.title(title)
        self.transient(host.root)
        self.withdraw()
        self.empty_text = empty_text
        self._origin = origin
        self._anim = None
        self.proxy = PanelHost(host, entries_fn, self._open, context_fn, order_fn)
        self.head = tk.Frame(self)
        self.head.pack(fill="x", padx=14, pady=(12, 4))
        if header is not None:
            header(self.head)
        self.hint = tk.Label(self, text=empty_text, anchor="w", justify="left", wraplength=360)
        self.grid_view = ToolGrid(self, self.proxy)
        self.grid_view.pack(fill="both", expand=True, padx=6, pady=(0, 8))
        self.bind("<Escape>", lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        host.apply_theme(self)
        n = len(entries_fn())
        cols = max(2, min(4, n or 2))
        rows = max(1, -(-max(n, 1) // cols))
        cell_w = int((TILE_W + 2 * TILE_PAD) * dpi.SCALE * getattr(host, "menu_scale", 1.0))
        cell_h = int((TILE_H + 2 * TILE_PAD) * dpi.SCALE * getattr(host, "menu_scale", 1.0))
        self._size = (max(dpi.px(360), cols * cell_w + 60), min(max(dpi.px(260), rows * cell_h + 110), dpi.px(620)))
        self._place_and_open()

    # -- opening: grows from the tile it was opened from
    def _target_geometry(self):
        root = self.host.root
        root.update_idletasks()
        w, h = self._size
        x = root.winfo_rootx() + max(0, (root.winfo_width() - w) // 2)
        y = root.winfo_rooty() + max(0, (root.winfo_height() - h) // 3)
        return x, y, w, h

    def _place_and_open(self):
        x, y, w, h = self._target_geometry()
        self._final = (x, y, w, h)
        if self._origin is None:
            self.geometry(f"{w}x{h}+{x}+{y}")
            self.deiconify()
            return
        ox, oy, ow, oh = self._origin
        self.geometry(f"{max(40, ow)}x{max(40, oh)}+{ox}+{oy}")
        try:
            self.attributes("-alpha", 0.25)
        except tk.TclError:
            pass
        self.deiconify()
        self._step = 0
        self._tick()

    def _tick(self):
        self._anim = None
        if not self.winfo_exists():
            return
        self._step += 1
        t = min(1.0, self._step / OPEN_STEPS)
        e = 1 - (1 - t) ** 3
        ox, oy, ow, oh = self._origin
        x, y, w, h = self._final
        cur = [round(a + (b - a) * e) for a, b in ((ox, x), (oy, y), (max(40, ow), w), (max(40, oh), h))]
        try:
            self.geometry(f"{cur[2]}x{cur[3]}+{cur[0]}+{cur[1]}")
            self.attributes("-alpha", 0.25 + 0.75 * e)
        except tk.TclError:
            pass
        if t < 1.0:
            self._anim = self.after(max(8, OPEN_MS // OPEN_STEPS), self._tick)

    def redraw(self):
        try:
            self.grid_view.redraw()
            n = len(self.proxy.menu_entries())
            if n == 0 and self.empty_text:
                self.hint.pack(fill="x", padx=16, pady=(0, 6), before=self.grid_view)
            else:
                self.hint.pack_forget()
        except tk.TclError:
            pass

    def _open(self, entry):
        self.close()
        self.host.open_entry(entry)

    def close(self):
        try:
            if self._anim is not None:
                self.after_cancel(self._anim)
        except tk.TclError:
            pass
        panels = getattr(self.host, "_panels", None)
        if panels is not None and self in panels:
            panels.remove(self)
        try:
            self.destroy()
        except tk.TclError:
            pass


# ---------------------------------------------------------------- a folder
class FolderWindow(tk.Frame):
    """An opened folder. It is a panel inside the menu (not a window of its own): it grows out of the folder's tile, shows
    the folder's tools with the same tile grid as the menu, and shrinks back into the tile when the person clicks anywhere
    else (or presses Escape, or the Close button)."""

    CLOSE_STEPS = 6

    def __init__(self, host, fid, origin=None):
        area = host.grid_widget.master                       # the part of the window the menu sits in
        super().__init__(area, bd=0, highlightthickness=1)
        self.area = area
        self.host = host
        self.fid = fid
        self._title = name_or(host, fid)
        self.name_var = tk.StringVar(value=(ml.folder_by_id(host.custom, fid) or {}).get("name", ""))
        self._anim = None
        self.closing = False
        self.fresh = True                                    # made by the click that is still being handled
        self.empty_text = "This folder is empty."
        self.proxy = PanelHost(host, self.entries, self._open, self.context, self.reorder)
        self.proxy.drop_out = self.drop_out
        self.head = tk.Frame(self)
        self._header(self.head)
        self.hint = tk.Label(self, text=self.empty_text, anchor="w", justify="left", wraplength=360)
        self.grid_view = ToolGrid(self, self.proxy)
        self.content_shown = False                           # while the panel grows or shrinks it is an empty frame (no ghost trail)
        host.apply_theme(self)
        pal = host.pal
        self.configure(highlightbackground=pal.get("border", "#555555"), highlightcolor=pal.get("border", "#555555"))
        n = len(self.entries())
        cols = max(2, min(4, n or 2))
        rows = max(1, -(-max(n, 1) // cols))
        cell_w = int((TILE_W + 2 * TILE_PAD) * dpi.SCALE * getattr(host, "menu_scale", 1.0))
        cell_h = int((TILE_H + 2 * TILE_PAD) * dpi.SCALE * getattr(host, "menu_scale", 1.0))
        self._size = (max(dpi.px(360), cols * cell_w + 60), min(max(dpi.px(260), rows * cell_h + 110), dpi.px(620)))
        self._origin = self._to_area(origin)
        self._place_and_open()
        self.after_idle(self._settled)

    def _settled(self):
        self.fresh = False

    def show_content(self):
        """The panel has its full size: now its title bar and tools appear."""
        if self.content_shown or self.closing:
            return
        self.content_shown = True
        try:
            self.head.pack(fill="x", padx=14, pady=(12, 4))
            self.grid_view.pack(fill="both", expand=True, padx=6, pady=(0, 8))
            self.update_idletasks()
            self.redraw()
        except tk.TclError:
            pass

    def hide_content(self):
        """Before it shrinks back: the contents go first, so that only a plain frame is resized."""
        if not self.content_shown:
            return
        self.content_shown = False
        try:
            self.head.pack_forget()
            self.hint.pack_forget()
            self.grid_view.pack_forget()
        except tk.TclError:
            pass

    def title(self, text=None):
        if text is not None:
            self._title = text
        return self._title

    # -- where it goes: inside the menu area, in the middle, never outside it
    def _to_area(self, rect):
        if rect is None:
            return None
        try:
            self.area.update_idletasks()
            ox, oy, ow, oh = rect
            return (ox - self.area.winfo_rootx(), oy - self.area.winfo_rooty(), max(1, ow), max(1, oh))
        except tk.TclError:
            return None

    def _target(self):
        self.area.update_idletasks()
        aw, ah = max(self.area.winfo_width(), 200), max(self.area.winfo_height(), 200)
        w, h = min(self._size[0], aw - 16), min(self._size[1], ah - 16)
        return (max(0, (aw - w) // 2), max(0, (ah - h) // 3), w, h)

    def _put(self, x, y, w, h):
        try:
            self.place(x=int(x), y=int(y), width=max(1, int(w)), height=max(1, int(h)))
        except tk.TclError:
            pass

    def _place_and_open(self):
        self._final = self._target()
        self.lift()
        if self._origin is None:
            self._put(*self._final)
            self.after_idle(self.show_content)
            return
        self._put(*self._origin)
        self._step = 0
        self._anim = self.after(8, self._tick, +1)

    def _tick(self, way):
        self._anim = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        steps = OPEN_STEPS if way > 0 else self.CLOSE_STEPS
        self._step += 1
        t = min(1.0, self._step / steps)
        e = 1 - (1 - t) ** 3
        if way < 0:
            e = 1 - e
        ox, oy, ow, oh = self._origin
        x, y, w, h = self._final
        cur = [round(a + (b - a) * e) for a, b in ((ox, x), (oy, y), (ow, w), (oh, h))]
        self._put(*cur)
        if t < 1.0:
            self._anim = self.after(max(8, OPEN_MS // OPEN_STEPS), self._tick, way)
        elif way < 0:
            self._destroy()
        else:
            self.show_content()

    # -- the tools in it
    def entries(self):
        f = ml.folder_by_id(self.host.custom, self.fid)
        if f is None:
            return []
        by_key = {self.host.entry_key(e): e for e in self.host.visible_pool()}
        return [by_key[k] for k in f["keys"] if k in by_key]

    def _header(self, bar):
        tk.Label(bar, text="\U0001F4C1", font=("Segoe UI Symbol", 14)).pack(side="left")
        self.name_entry = tk.Entry(bar, textvariable=self.name_var, font=("Segoe UI", 12, "bold"), relief="flat")
        self.name_entry.pack(side="left", fill="x", expand=True, padx=8, ipady=3)
        self.name_entry.bind("<Return>", lambda e: (self.commit_name(), self.grid_view.focus_set()))
        self.name_entry.bind("<FocusOut>", lambda e: self.commit_name())
        tk.Button(bar, text="Icon...", command=self.change_icon).pack(side="left", padx=(0, 6))
        tk.Button(bar, text="Close", command=self.close).pack(side="left")
        WidgetTip(self.name_entry, "Click the name to rename the folder.", lambda: self.host.pal)

    def commit_name(self):
        name = self.name_var.get()
        if ml.folder_by_id(self.host.custom, self.fid) is None:
            return
        self.host.rename_folder(self.fid, name)
        now = (ml.folder_by_id(self.host.custom, self.fid) or {}).get("name", name)
        if now != self.name_var.get():
            self.name_var.set(now)
        self.title(now)

    def change_icon(self):
        self.host.change_folder_icon(self.fid)

    def reorder(self, ids):
        ml.reorder_in_folder(self.host.custom, self.fid, ids)
        self.host._save_custom()
        self.host.refresh_grid()

    def drop_out(self, keys):
        """Apps were carried out of the folder (Shift+drag past its edge): they go back onto the menu."""
        for key in keys:
            self.host.take_out_of_folder(key)
        self.redraw()

    def context(self, entry, x, y):
        self.host.context_menu(entry, x, y, folder=self.fid)

    def redraw(self):
        if not self.content_shown:
            return
        try:
            self.grid_view.redraw()
            if len(self.proxy.menu_entries()) == 0:
                self.hint.pack(fill="x", padx=16, pady=(0, 6), before=self.grid_view)
            else:
                self.hint.pack_forget()
        except tk.TclError:
            pass

    def contains(self, widget):
        """Is this widget part of the panel?"""
        w = widget
        while w is not None:
            if w is self:
                return True
            w = getattr(w, "master", None)
        return False

    def _open(self, entry):
        self.close(animate=False)
        self.host.open_entry(entry)

    def _forget(self):
        panels = getattr(self.host, "_panels", None)
        if panels is not None and self in panels:
            panels.remove(self)

    def close(self, animate=True):
        """Shrink back into the folder's tile (animate=False: just go)."""
        if self.closing:
            if not animate:
                self._destroy()
            return
        self.closing = True
        try:
            if self.name_var.get() != self._title:
                self.commit_name()
        except tk.TclError:
            pass
        self._forget()
        try:
            alive = self.winfo_exists()
        except tk.TclError:
            alive = False
        if not alive:
            return
        origin = self._origin
        if animate and origin is not None:
            try:
                tile = self.host.grid_widget.tile_origin(ml.FOLDER + self.fid) if self.host.grid_widget is not None else None
                origin = self._to_area(tile) or origin
            except (AttributeError, tk.TclError):
                pass
            self._origin = origin
        if not animate or origin is None:
            self._destroy()
            return
        self._cancel_anim()
        self.hide_content()
        try:
            cur = (self.winfo_x(), self.winfo_y(), self.winfo_width(), self.winfo_height())
        except tk.TclError:
            self._destroy()
            return
        self._final = cur
        self._step = 0
        self._tick(-1)

    def _cancel_anim(self):
        try:
            if self._anim is not None:
                self.after_cancel(self._anim)
        except tk.TclError:
            pass
        self._anim = None

    def _destroy(self):
        self._cancel_anim()
        self._forget()
        try:
            self.destroy()
        except tk.TclError:
            pass


def name_or(host, fid):
    f = ml.folder_by_id(host.custom, fid)
    return f["name"] if f else "Folder"


# ---------------------------------------------------------------- the App screen (the hidden apps)
class AppScreen(GridWindow):
    def __init__(self, host):
        super().__init__(host, "App screen", self.entries, self.context, None, self._header, origin=None,
                         empty_text="No hidden apps. Right-click an app and pick “Hide this app”, and it waits here.")
        self.after(30, self.redraw)
        hub = getattr(host, "secrets", None)
        self.crack = CrackSecret(self, hub) if hub is not None else None      # a crack that only this window has

    def entries(self):
        return list(self.host.hidden_tools())

    def _header(self, bar):
        tk.Label(bar, text="App screen", font=("Segoe UI", 12, "bold")).pack(side="left")
        tk.Label(bar, text="  hidden apps", fg="#888888").pack(side="left")
        tk.Button(bar, text="Close", command=self.close).pack(side="right")

    def context(self, entry, x, y):
        m = themed_menu(self.host.root, self.host.pal)
        m.add_command(label="Open", command=lambda: self._open(entry))
        m.add_command(label="Unhide", command=lambda: (self.host.unhide_entry(entry), self.redraw()))
        if len(self.entries()) > 1:
            m.add_command(label="Unhide all", command=lambda: (self.host.unhide_all(), self.redraw()))
        popup(m, x, y)


# ---------------------------------------------------------------- the + panel
class AddPanel(tk.Toplevel):
    """The window the + button opens: add a widget to the menu, or open the App screen."""

    def __init__(self, host):
        super().__init__(host.root)
        self.host = host
        self.title("Add to your menu")
        self.transient(host.root)
        self.resizable(False, False)
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=16, pady=14)
        tk.Label(body, text="Widgets", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        can = host.layout == "grid" and not host.classic_view()
        note = ("Pick one and it appears in the first free spot. Shift+drag it where you want it; right-click it to remove it."
                if can else "Widgets live on the Android view. Switch to it to add them.")
        tk.Label(body, text=note, fg="#888888", anchor="w", justify="left", wraplength=420).pack(fill="x", pady=(2, 8))
        self.buttons = {}
        from toolbox_app.scroll import ScrollFrame
        sf = ScrollFrame(body)                                   # 13 kinds are too tall for a small screen: the list scrolls
        sf.canvas.configure(height=min(dpi.px(420), max(dpi.px(180), host.root.winfo_screenheight() // 2 - dpi.px(60))), width=dpi.px(470))
        sf.pack(fill="x")
        list_ = sf.inner
        for kind, (title, size, desc) in ml.WIDGET_KINDS.items():
            row = tk.Frame(list_)
            row.pack(fill="x", pady=3)
            text = tk.Frame(row)
            text.pack(side="left", fill="x", expand=True)
            tk.Label(text, text=title, font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
            tk.Label(text, text=desc, fg="#888888", anchor="w", justify="left", wraplength=340).pack(fill="x")
            b = tk.Button(row, text="Add", width=8, state="normal" if can else "disabled",
                          command=lambda k=kind: self.add(k))
            b.pack(side="right", padx=(8, 0))
            self.buttons[kind] = b
        ttk.Separator(body).pack(fill="x", pady=10)
        tk.Label(body, text="Apps", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        row = tk.Frame(body)
        row.pack(fill="x", pady=3)
        n = len(host.hidden_tools())
        text = tk.Frame(row)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text="App screen", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        tk.Label(text, text=f"The apps you hid ({n}). Open, or bring them back, from there.", fg="#888888", anchor="w",
                 justify="left", wraplength=340).pack(fill="x")
        self.app_btn = tk.Button(row, text="Open", width=8, command=self.open_app_screen)
        self.app_btn.pack(side="right", padx=(8, 0))
        tk.Button(body, text="Close", width=10, command=self.close).pack(side="right", pady=(12, 0))
        self.bind("<Escape>", lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        host.apply_theme(self)
        self.update_idletasks()
        root = host.root
        x = root.winfo_rootx() + max(0, (root.winfo_width() - self.winfo_reqwidth()) // 2)
        y = root.winfo_rooty() + max(0, (root.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{x}+{y}")

    def add(self, kind):
        if self.host.add_widget(kind):
            self.close()

    def open_app_screen(self):
        self.close()
        self.host.open_app_screen()

    def close(self):
        panels = getattr(self.host, "_panels", None)
        if panels is not None and self in panels:
            panels.remove(self)
        try:
            self.destroy()
        except tk.TclError:
            pass
