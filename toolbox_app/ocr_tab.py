"""The OCR tab of the File editors: picture or PDF -> text, plus "grab the text from an area of the screen"."""
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import codeview, ocr_engine, translate_engine
from toolbox_app.core import load_config, save_config

PICTURE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif")
LANGS = [("English", "eng"), ("German", "deu"), ("French", "fra"), ("Spanish", "spa"), ("Italian", "ita"),
         ("Dutch", "nld"), ("Portuguese", "por"), ("Swedish", "swe"), ("Danish", "dan"), ("Russian", "rus"),
         ("Japanese", "jpn"), ("Chinese (simplified)", "chi_sim"), ("Arabic", "ara")]


class OcrTab:
    def __init__(self, frame, tool):
        self.frame, self.tool = frame, tool
        self.busy = False
        self.progress, self.total = [], 0
        self.image = None                        # the picture the text came from (for the code reader)
        self.lang = tk.StringVar(value=LANGS[0][0])
        saved = load_config().get("ocr_translate_to")
        self.target = tk.StringVar(value=saved if saved in dict(translate_engine.LANGUAGES) else "English")
        self._pending_translate = None           # (screen box) while an area is read in order to be translated
        self.overlay = None
        bar = tk.Frame(frame)
        bar.pack(fill="x", padx=10, pady=(8, 0))
        self.btns = [
            tk.Button(bar, text="Open picture or PDF...", command=self.open_dialog),
            tk.Button(bar, text="Paste picture", command=self.paste),
            tk.Button(bar, text="Grab text from screen area", command=self.grab_area),
            tk.Button(bar, text="Read the open PDF", command=self.read_open_pdf),
        ]
        for b in self.btns:
            b.pack(side="left", padx=(0, 6))
        opts = tk.Frame(frame)
        opts.pack(fill="x", padx=10, pady=(6, 0))
        self.engine_label = tk.Label(opts, anchor="w", fg="#555555")
        self.engine_label.pack(side="left")
        if ocr_engine.tesseract_path() and not ocr_engine._windows():
            tk.Label(opts, text="   Language:").pack(side="left")
            ttk.Combobox(opts, textvariable=self.lang, values=[n for n, _c in LANGS], state="readonly",
                         width=18).pack(side="left", padx=4)
        self.translate_btn = tk.Button(opts, text="Translate text from screen area", command=self.translate_area)
        self.translate_btn.pack(side="left", padx=(14, 4))
        tk.Label(opts, text="to").pack(side="left")
        self.target_box = ttk.Combobox(opts, textvariable=self.target, values=[n for n, _c in translate_engine.LANGUAGES],
                                       state="readonly", width=16)
        self.target_box.pack(side="left", padx=4)
        self.target_box.bind("<<ComboboxSelected>>", lambda _e: self.target_changed())
        self.codes_btn = tk.Button(opts, text="▦ Read codes", command=self.show_codes, state="disabled")
        self.codes_btn.pack(side="right")
        self.codes = []
        body = tk.Frame(frame)
        body.pack(fill="both", expand=True, padx=10, pady=8)
        self.text = tk.Text(body, wrap="word", undo=True, height=12)
        sb = ttk.Scrollbar(body, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        out = tk.Frame(frame)
        out.pack(fill="x", padx=10, pady=(0, 8))
        self.copy_btn = tk.Button(out, text="Copy all", command=self.copy_all)
        self.save_btn = tk.Button(out, text="Save as .txt...", command=self.save_text)
        self.edit_btn = tk.Button(out, text="Send to Text tab", command=self.send_to_text)
        self.tr_btn = tk.Button(out, text="Translate this text", command=self.translate_current)
        for b in (self.copy_btn, self.save_btn, self.edit_btn, self.tr_btn):
            b.pack(side="left", padx=(0, 6))
        self.status = tk.Label(out, anchor="w", fg="#555555")
        self.status.pack(side="left", fill="x", expand=True, padx=8)
        engines = ocr_engine.engines()
        self.engine_label.configure(text=(f"Reader: {'Windows built-in' if engines[0] == 'windows' else 'Tesseract'}")
                                    if engines else f"No text reader found - {ocr_engine.missing_message()}")
        if not engines:
            for b in self.btns + [self.translate_btn]:
                b.configure(state="disabled")

    # ------------------------------------------------------------------ helpers
    def say(self, text):
        try:
            self.status.configure(text=text)
        except tk.TclError:
            pass

    def lang_code(self):
        return dict(LANGS).get(self.lang.get(), "eng")

    def set_busy(self, on):
        self.busy = on
        for b in self.btns + [self.translate_btn]:
            b.configure(state="disabled" if on or not ocr_engine.engines() else "normal")

    def set_text(self, text):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)

    def say_progress(self):
        if self.progress:
            self.say(f"Reading page {self.progress[-1]} of {self.total}...")

    def run(self, work, done):
        """work() runs in a thread (returns text); done(text, error) runs back in Tk."""
        if self.busy:
            return
        self.set_busy(True)
        self.say("Reading...")
        box = {}

        def go():
            try:
                box["out"] = work()
            except ocr_engine.OcrError as e:
                box["err"] = str(e)
            except Exception as e:                                    # noqa: BLE001
                box["err"] = f"Could not read this ({e.__class__.__name__})."

        def poll():
            if "out" not in box and "err" not in box:
                self.say_progress()
                self.frame.after(80, poll)
                return
            try:
                if not self.frame.winfo_exists():
                    return
                self.set_busy(False)
                done(box.get("out"), box.get("err"))
            except tk.TclError:
                pass

        threading.Thread(target=go, daemon=True).start()
        self.frame.after(80, poll)

    def finish(self, text, err, what, picture=None):
        pending, self._pending_translate = self._pending_translate, None
        if err:
            self.say(err)
            return
        self.set_text(text)
        if pending is not None and text.strip():
            self.show_translation(text, pending.get("where"))
        self.say(f"Read {what}: {len(text.split())} words." if text.strip() else f"No text found in {what}.")
        if picture is not None:
            self.image = picture
            codeview.scan_async(self.frame, picture.copy(), self._got_codes)

    def _got_codes(self, codes):
        self.codes = codes
        self.codes_btn.configure(state="normal" if codes else "disabled",
                                 text=f"▦ {codeview.label(len(codes)).replace(' found', '')}" if codes else "▦ Read codes")

    def show_codes(self):
        if self.codes:
            codeview.show(self.frame, self.codes)

    # ------------------------------------------------------------------ ways in
    def read_image(self, im, what="the picture"):
        self.codes = []
        self._got_codes([])
        self.progress = []
        lang = self.lang_code()                                       # (read here: a worker thread must not touch Tk)
        self.run(lambda: ocr_engine.recognize(im, lang),
                 lambda text, err: self.finish(text, err, what, im))

    def read_path(self, path):
        path = str(path)
        if Path(path).suffix.lower() == ".pdf":
            return self.read_pdf_file(path)
        try:
            from PIL import Image
            im = Image.open(path)
            im.load()
        except Exception:                                             # noqa: BLE001
            self.say("That file could not be opened as a picture.")
            return False
        self.read_image(im, Path(path).name)
        return True

    def read_pdf_file(self, path):
        from toolbox_app import pdf_engine as pe
        try:
            doc = pe.PdfDocument.open(path, "")
        except Exception:                                             # noqa: BLE001
            self.say("That PDF could not be opened here (open it in the PDF tab if it needs a password).")
            return False
        self._read_pdf(doc, range(doc.page_count), Path(path).name, close=True)
        return True

    def read_open_pdf(self):
        doc = self.tool.doc
        if doc is None:
            self.say("Open a PDF in the PDF tab first, or use \"Open picture or PDF...\".")
            return
        pages = sorted(self.tool.sel) if len(self.tool.sel) > 1 else range(doc.page_count)
        self._read_pdf(doc, pages, "the PDF")

    def _read_pdf(self, doc, pages, what, close=False):
        pages = list(pages)
        lang = self.lang_code()
        progress = []

        def work():
            parts = []
            try:
                for n, i in enumerate(pages, 1):
                    text, _scanned = ocr_engine.pdf_page_text(doc, i, lang)
                    parts.append(f"--- Page {i + 1} ---\n{text}" if len(pages) > 1 else text)
                    progress.append(n)
            finally:
                if close:
                    doc.close()
            return "\n\n".join(parts)
        self.progress, self.total = progress, len(pages)
        self.run(work, lambda text, err: self.finish(text, err, f"{what} ({len(pages)} page{'s' if len(pages) != 1 else ''})"))

    def open_dialog(self):
        exts = " ".join("*" + e for e in PICTURE_EXTS)
        path = filedialog.askopenfilename(parent=self.frame, title="Read text from a picture or PDF",
                                          filetypes=[("Pictures and PDFs", exts + " *.pdf"), ("All files", "*.*")])
        if path:
            self.read_path(path)

    def paste(self):
        try:
            from PIL import ImageGrab
            im = ImageGrab.grabclipboard()
        except Exception:                                             # noqa: BLE001
            im = None
        if im is None or isinstance(im, list):
            if isinstance(im, list) and im and Path(im[0]).suffix.lower() in PICTURE_EXTS + (".pdf",):
                self.read_path(im[0])
                return
            self.say("There is no picture on the clipboard.")
            return
        self.read_image(im, "the pasted picture")

    def grab_area(self, translate=False):
        """Hide Toolbox, let the person drag a box on the screen, then read what is inside (and translate it)."""
        if self.busy:
            return
        from toolbox_app import gif_engine as ge
        from toolbox_app.tools.gifcreator import RegionPicker, START_GRACE_MS
        root = self.frame.winfo_toplevel()
        self.set_busy(True)
        try:
            root.iconify()
        except tk.TclError:
            pass

        def back():
            try:
                root.deiconify()
                root.lift()
            except tk.TclError:
                pass
            self.set_busy(False)

        def picked(region, too_small=False, scale=(1.0, 1.0), error=None):
            back()
            if error or region is None:
                self.say(error or ("That box was too small." if too_small else "Cancelled."))
                return
            x, y, w, h = region
            try:
                shot = ge.grab_region((round(x * scale[0]), round(y * scale[1]),
                                       round((x + w) * scale[0]), round((y + h) * scale[1])))
            except Exception:                                         # noqa: BLE001
                self.say("The screen could not be captured.")
                return
            self._pending_translate = {"where": (x, y, w, h)} if translate else None
            self.read_image(shot, "the screen area")

        def start():
            try:
                RegionPicker(root, picked, hint="Drag a box around the text you want to read     Esc = cancel")
            except Exception as e:                                    # noqa: BLE001
                picked(None, error=f"{e.__class__.__name__}: {e}")

        self.frame.after(START_GRACE_MS, start)

    # ------------------------------------------------------------------ translating
    def translate_area(self):
        self.grab_area(translate=True)

    def translate_current(self):
        if not self.contents().strip():
            self.say("There is no text yet.")
            return
        self.show_translation(self.contents(), None)

    def target_changed(self):
        try:
            save_config({"ocr_translate_to": self.target.get()})
        except Exception:                                             # noqa: BLE001
            pass

    def source_code(self):
        if ocr_engine.tesseract_path() and not ocr_engine._windows():
            return translate_engine.OCR_TO_CODE.get(self.lang_code(), "auto")
        return "auto"

    def show_translation(self, text, where):
        from toolbox_app.translate_overlay import TranslateOverlay
        if self.overlay is not None:
            try:
                self.overlay.destroy()
            except tk.TclError:
                pass
        self.overlay = TranslateOverlay(self.frame, text, self.target.get(), self.source_code(), where,
                                        on_target=self._overlay_target)
        self.say("Translating...")

    def _overlay_target(self, name):
        self.target.set(name)
        self.target_changed()

    # ------------------------------------------------------------------ the text
    def contents(self):
        return self.text.get("1.0", "end-1c")

    def copy_all(self):
        if not self.contents().strip():
            self.say("There is no text yet.")
            return
        self.frame.clipboard_clear()
        self.frame.clipboard_append(self.contents())
        self.say("Copied.")

    def save_text(self):
        if not self.contents().strip():
            self.say("There is no text yet.")
            return
        path = filedialog.asksaveasfilename(parent=self.frame, defaultextension=".txt", title="Save the text",
                                            filetypes=[("Text file", "*.txt")])
        if not path:
            return
        try:
            Path(path).write_text(self.contents(), encoding="utf-8")
            self.say(f"Saved {Path(path).name}.")
        except OSError as e:
            messagebox.showwarning("OCR", f"Could not save: {e}", parent=self.frame)

    def send_to_text(self):
        if not self.contents().strip():
            self.say("There is no text yet.")
            return
        view = self.tool.ensure_text_editor()
        self.tool.nb.select(self.tool.txt_tab)
        view.new_doc()
        view._text().insert("1.0", self.contents())
