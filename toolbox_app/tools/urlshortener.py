"""URL Shortener: make a short link, and choose how long it should keep working."""
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from toolbox_app import resizer
from toolbox_app import shorten_engine as sh
from toolbox_app.core import BaseTool, load_config, save_config

SETTINGS_KEY = "urlshortener"
HISTORY_MAX = 100


def _card(parent):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", padx=10, pady=(10, 0))
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=14, pady=12)
    return inner


class UrlShortenerTool(BaseTool):
    TITLE = "URL Shortener"
    post = None                       # tests replace these two so no real request is made
    get = None

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        cfg = cfg if isinstance(cfg, dict) else {}
        hist = cfg.get("history")
        self.history = [h for h in hist if isinstance(h, dict) and h.get("short_url")][-HISTORY_MAX:] \
            if isinstance(hist, list) else []
        self.busy = False
        self.last = None
        body = self.body

        card = _card(body)
        tk.Label(card, text="Link to shorten", anchor="w").pack(fill="x")
        self.url_var = tk.StringVar()
        self.url_entry = tk.Entry(card, textvariable=self.url_var)
        self.url_entry.pack(fill="x", pady=(2, 8))
        self.url_entry.bind("<Return>", lambda e: self.shorten())
        grid = tk.Frame(card)
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        tk.Label(grid, text="Service").grid(row=0, column=0, sticky="w", pady=3)
        self.provider_var = tk.StringVar(value=cfg.get("provider") if cfg.get("provider") in sh.PROVIDERS
                                         else sh.DEFAULT_PROVIDER)
        self.provider_labels = {k: v["label"] for k, v in sh.PROVIDERS.items()}
        self.provider_box = ttk.Combobox(grid, state="readonly", values=list(self.provider_labels.values()), width=30)
        self.provider_box.set(self.provider_labels[self.provider_var.get()])
        self.provider_box.grid(row=0, column=1, sticky="w", padx=8)
        self.provider_box.bind("<<ComboboxSelected>>", lambda e: self._provider_changed())

        tk.Label(grid, text="Link works for").grid(row=1, column=0, sticky="w", pady=3)
        self.expiry_names = [name for name, _ in sh.EXPIRY_PRESETS]
        saved_exp = cfg.get("expiry") if cfg.get("expiry") in self.expiry_names else "1 week"
        self.expiry_box = ttk.Combobox(grid, state="readonly", values=self.expiry_names, width=14)
        self.expiry_box.set(saved_exp)
        self.expiry_box.grid(row=1, column=1, sticky="w", padx=8)
        self.expiry_box.bind("<<ComboboxSelected>>", lambda e: self._expiry_changed())
        self.custom_row = tk.Frame(grid)
        self.custom_amount = tk.StringVar(value=str(cfg.get("custom_amount", "3")))
        tk.Entry(self.custom_row, textvariable=self.custom_amount, width=6).pack(side="left")
        self.custom_unit = ttk.Combobox(self.custom_row, state="readonly", values=list(sh.CUSTOM_UNITS), width=9)
        self.custom_unit.set(cfg.get("custom_unit") if cfg.get("custom_unit") in sh.CUSTOM_UNITS else "days")
        self.custom_unit.pack(side="left", padx=6)

        tk.Label(grid, text="Custom name (optional)").grid(row=3, column=0, sticky="w", pady=3)
        self.alias_var = tk.StringVar()
        tk.Entry(grid, textvariable=self.alias_var, width=24).grid(row=3, column=1, sticky="w", padx=8)
        self.clicks_label = tk.Label(grid, text="Stop after this many clicks (optional)")
        self.clicks_label.grid(row=4, column=0, sticky="w", pady=3)
        self.clicks_var = tk.StringVar()
        self.clicks_entry = tk.Entry(grid, textvariable=self.clicks_var, width=10)
        self.clicks_entry.grid(row=4, column=1, sticky="w", padx=8)
        self.note_label = tk.Label(card, text="", fg="#888888", anchor="w", justify="left", wraplength=520)
        self.note_label.pack(fill="x", pady=(6, 0))
        row = tk.Frame(card)
        row.pack(fill="x", pady=(8, 0))
        self.go_btn = tk.Button(row, text="Shorten", width=14, command=self.shorten)
        self.go_btn.pack(side="left")
        self.status = tk.Label(row, text="", anchor="w")
        self.status.pack(side="left", padx=10, fill="x", expand=True)

        res = _card(body)
        tk.Label(res, text="Your short link", anchor="w").pack(fill="x")
        self.result_var = tk.StringVar()
        self.result_entry = tk.Entry(res, textvariable=self.result_var, state="readonly", font=("Segoe UI", 12, "bold"))
        self.result_entry.pack(fill="x", pady=(2, 6))
        rrow = tk.Frame(res)
        rrow.pack(fill="x")
        self.copy_btn = tk.Button(rrow, text="Copy", width=10, command=self.copy_last)
        self.copy_btn.pack(side="left")
        self.open_btn = tk.Button(rrow, text="Open", width=10, command=self.open_last)
        self.open_btn.pack(side="left", padx=6)
        self.expiry_label = tk.Label(rrow, text="", fg="#888888")
        self.expiry_label.pack(side="left", padx=8)

        hist = _card(body)
        head = tk.Frame(hist)
        head.pack(fill="x")
        tk.Label(head, text="Your links", font=("Segoe UI", 11, "bold")).pack(side="left")
        tk.Button(head, text="Remove expired", command=self.remove_expired).pack(side="right")
        tk.Button(head, text="Copy selected", command=self.copy_selected).pack(side="right", padx=6)
        self.tree = ttk.Treeview(hist, columns=("short", "long", "ends"), show="headings", height=7)
        for col, text, w in (("short", "Short link", 170), ("long", "Goes to", 260), ("ends", "Stops working", 110)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor="w")
        self.tree.pack(fill="x", pady=(8, 0))
        resizer.make_resizable(self.tree, key="shortener.list", min_size=(200, 80))
        self.tree.bind("<Double-1>", lambda e: self.copy_selected())
        self.main_cards = []
        self._provider_changed(save=False)
        self._expiry_changed()
        self.fill_history()
        self.start_polling()

    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else self.title_label.cget("fg"))

    # ---------------------------------------------------------------- the form
    def provider(self):
        label = self.provider_box.get()
        for key, text in self.provider_labels.items():
            if text == label:
                return key
        return sh.DEFAULT_PROVIDER

    def _provider_changed(self, save=True):
        key = self.provider()
        can = sh.PROVIDERS[key]["expiry"]
        self.expiry_box.config(state="readonly" if can else "disabled")
        self.clicks_entry.config(state="normal" if can else "disabled")
        self.clicks_label.config(state="normal" if can else "disabled")
        if can:
            self.note_label.config(text="spoo.me links stop working at the time you choose, or after the number of "
                                        "clicks you set. You don't need an account.")
        else:
            self.note_label.config(text="Links from this service never expire. Use spoo.me if you want a link that "
                                        "stops working.")
        self._expiry_changed()
        if save:
            self.save()

    def _expiry_changed(self):
        custom = self.expiry_box.get() == "Custom..." and sh.PROVIDERS[self.provider()]["expiry"]
        if custom:
            self.custom_row.grid(row=2, column=1, sticky="w", padx=8, pady=3)
        else:
            self.custom_row.grid_remove()

    def expiry_choice(self):
        """Seconds the link should work (None = never); raises ShortenError for a bad custom value."""
        if not sh.PROVIDERS[self.provider()]["expiry"]:
            return None
        name = self.expiry_box.get()
        value = dict(sh.EXPIRY_PRESETS).get(name)
        if value == "custom":
            return sh.expiry_seconds(self.custom_amount.get(), self.custom_unit.get())
        return value

    # ---------------------------------------------------------------- shortening
    def shorten(self):
        if self.busy:
            return False
        try:
            provider = self.provider()
            url = sh.normalize_url(self.url_var.get())
            alias = sh.check_alias(self.alias_var.get(), provider)
            secs = self.expiry_choice()
            clicks = sh.check_max_clicks(self.clicks_var.get()) if sh.PROVIDERS[provider]["expiry"] else None
        except sh.ShortenError as e:
            self.say(str(e), True)
            return False
        self.busy = True
        self.go_btn.config(state="disabled")
        self.say("Making the link...")
        cls = type(self)

        def work():
            return sh.shorten(provider, url, expire_seconds=secs, alias=alias, max_clicks=clicks,
                              post=cls.post, get=cls.get)

        self.background(work, self.done)
        self.save()
        return True

    def done(self, result, error):
        self.busy = False
        self.go_btn.config(state="normal")
        if error is not None:
            self.say(str(error) if isinstance(error, sh.ShortenError) else "That didn't work. Try again.", True)
            return
        self.last = result
        self.result_var.set(result["short_url"])
        self.expiry_label.config(text="Never expires" if result["expires"] is None else
                                 "Stops working " + sh.describe_expiry(result["expires"]) +
                                 (f", or after {result['max_clicks']} clicks" if result.get("max_clicks") else ""))
        if result["expires"] is None and result.get("max_clicks"):
            self.expiry_label.config(text=f"Stops after {result['max_clicks']} clicks")
        self.say("Done.")
        self.history.append(result)
        self.history = self.history[-HISTORY_MAX:]
        self.fill_history()
        self.save()
        self.copy_last(quiet=True)

    # ---------------------------------------------------------------- results
    def copy_last(self, quiet=False):
        if not self.last:
            return False
        self.clipboard_clear()
        self.clipboard_append(self.last["short_url"])
        if not quiet:
            self.say("Copied.")
        else:
            self.say("Done. The link is copied.")
        return True

    def open_last(self):
        if not self.last:
            return False
        webbrowser.open(self.last["short_url"])
        return True

    def fill_history(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for i in range(len(self.history) - 1, -1, -1):
            h = self.history[i]
            self.tree.insert("", "end", iid=str(i), values=(h.get("short_url", ""), h.get("long_url", ""),
                                                            sh.describe_expiry(h.get("expires"))))

    def copy_selected(self):
        sel = self.tree.selection()
        if not sel:
            self.say("Pick a link in the list first.")
            return False
        link = self.history[int(sel[0])]["short_url"]
        self.clipboard_clear()
        self.clipboard_append(link)
        self.say("Copied.")
        return True

    def remove_expired(self, ask=True):
        now = time.time()
        gone = [h for h in self.history if h.get("expires") is not None and h["expires"] <= now]
        if not gone:
            self.say("None of your links have expired.")
            return 0
        if ask and not messagebox.askyesno("URL Shortener", f"Take {len(gone)} expired link(s) off the list?",
                                           parent=self):
            return 0
        self.history = [h for h in self.history if h not in gone]
        self.fill_history()
        self.save()
        return len(gone)

    def save(self):
        try:
            save_config({SETTINGS_KEY: {"provider": self.provider(), "expiry": self.expiry_box.get(),
                                        "custom_amount": self.custom_amount.get(), "custom_unit": self.custom_unit.get(),
                                        "history": self.history}})
        except Exception:                                   # noqa: BLE001
            pass

    def destroy(self):
        self.save()
        super().destroy()
