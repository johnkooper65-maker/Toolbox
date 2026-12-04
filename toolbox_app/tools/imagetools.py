"""Image tools: the picture tools in one place, as tabs - Background remover, EXIF, Collage maker, Batch image tools, the
Slideshow creator, the Video contact sheet, Watermark, Caption and PDF. Each tab is the same tool that used to have a tile of its own (same settings,
same files)."""
import tkinter as tk
from tkinter import ttk

from toolbox_app.core import BaseTool
from toolbox_app.tools.bgremover import BackgroundRemoverTool
from toolbox_app.tools.collage import CollageTool
from toolbox_app.tools.contactsheet_tab import ContactSheetTab
from toolbox_app.tools.exifviewer import ExifTool
from toolbox_app.tools.imgdecor import CaptionTool, PdfPicturesTool, WatermarkTool
from toolbox_app.tools.imgbatch import BatchImageTool
from toolbox_app.tools.slideshow import SlideshowTool

TAB_IDS = ("bgremove", "exif", "collage", "batch", "slideshow", "contactsheet", "watermark", "caption", "pdf")


class ContactSheetPanel(tk.Frame):
    """The Video contact sheet as a tab: the sheet maker with the few things every tab of this tool answers."""

    def __init__(self, parent, on_back):
        super().__init__(parent)
        self.top_bar = tk.Frame(self)                      # (the other tabs have one; the tool hides it)
        self.sheet = ContactSheetTab(self)
        self.sheet.pack(fill="both", expand=True)

    def is_working(self):
        return bool(self.sheet.busy)

    def needs_saving(self):
        return False

    def stop_work(self):
        self.sheet.stop_work()

    def open_file(self, path):
        return False

    def open_files(self, paths):
        return False


class ImageToolsTool(BaseTool):
    TITLE = "Image tools"
    TABS = [("bgremove", "Background remover"), ("exif", "EXIF"), ("collage", "Collage"), ("batch", "Batch"),
            ("slideshow", "Slideshow"), ("contactsheet", "Video contact sheet"), ("watermark", "Watermark"),
            ("caption", "Caption"), ("pdf", "PDF")]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.scroller.pack_forget()                       # every tab scrolls (or fits) by itself
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self.bgremove = BackgroundRemoverTool(self.nb, on_back)
        self.exif = ExifTool(self.nb, on_back)
        self.collage = CollageTool(self.nb, on_back)
        self.batch = BatchImageTool(self.nb, on_back)
        self.slideshow = SlideshowTool(self.nb, on_back, embedded=True)
        self.slideshow.owner = self
        self.contactsheet = ContactSheetPanel(self.nb, on_back)
        self.watermark = WatermarkTool(self.nb, on_back)
        self.caption = CaptionTool(self.nb, on_back)
        self.pdf = PdfPicturesTool(self.nb, on_back)
        tabs = [("bgremove", self.bgremove, "  Background remover  "), ("exif", self.exif, "  EXIF  "),
                ("collage", self.collage, "  Collage  "), ("batch", self.batch, "  Batch  "),
                ("slideshow", self.slideshow, "  Slideshow  "), ("contactsheet", self.contactsheet, "  Video contact sheet  "),
                ("watermark", self.watermark, "  Watermark  "), ("caption", self.caption, "  Caption  "), ("pdf", self.pdf, "  PDF  ")]
        for _tid, panel, text in tabs:
            panel.top_bar.pack_forget()
            self.nb.add(panel, text=text)
        self.register_tabs(self.nb, [(tid, panel) for tid, panel, _t in tabs])

    # -- what the tabs are
    def panels(self):
        return [self.bgremove, self.exif, self.collage, self.batch, self.slideshow, self.contactsheet, self.watermark,
                self.caption, self.pdf]

    def current_panel(self):
        try:
            sel = self.nb.nametowidget(self.nb.select())
        except (tk.TclError, KeyError):
            return self.bgremove
        return sel if sel in self.panels() else self.bgremove

    def select_tab(self, tab_id):
        frame = self._tab_frames.get(tab_id)
        if frame is not None and self.only_tab in (None, tab_id):
            try:
                self.nb.select(frame)
            except tk.TclError:
                pass

    # -- pictures sent here (Explorer's right-click menu, "Send to ...", drag and drop)
    def open_file_in_tab(self, path, tab):
        panel = {"bgremove": self.bgremove, "exif": self.exif, "collage": self.collage, "batch": self.batch,
                 "slideshow": self.slideshow, "watermark": self.watermark, "caption": self.caption, "pdf": self.pdf}.get(tab)
        if panel is None:
            return self.open_file(path)
        self.select_tab(tab)
        return bool(panel.open_file(path))

    def open_file(self, path):
        return bool(self.current_panel().open_file(path))

    def open_files(self, paths):
        return bool(self.current_panel().open_files(paths))

    # -- what the menu / launcher ask every tool
    def is_working(self):
        return any(p.is_working() for p in self.panels()) or super().is_working()

    def needs_saving(self):
        return any(p.needs_saving() for p in self.panels())

    def stop_work(self):
        for p in self.panels():
            p.stop_work()
        super().stop_work()

    def go_back(self):
        if self.keep_alive:
            self.on_back()
            return
        for p in self.panels():
            p.stop_work()
        super().go_back()

    def apply_theme_extras(self, pal):
        for p in self.panels():
            fn = getattr(p, "apply_theme_extras", None)
            if fn is not None:
                fn(pal)
