"""Temp Mail: a throwaway e-mail address with a live inbox (uses mail.tm, mail.gw as backup)."""
import html as htmllib
import os
import re
import secrets
import string
import tempfile
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from tkinter import messagebox, ttk

import requests

from toolbox_app import resizer
from toolbox_app import mailstate, unread
from toolbox_app.core import BaseTool, bind_delete, load_config, save_config

SETTINGS_KEY = "tempmail"
PROVIDERS = [("mail.tm", "https://api.mail.tm"), ("mail.gw", "https://api.mail.gw")]   # same API, two services
POLL_MS = 10_000
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,29}$")


class MailError(Exception):
    """A problem with a readable message."""


class AccountGone(Exception):
    """The saved address no longer exists / its password is rejected."""


def random_name():
    return "".join(secrets.choice(string.ascii_lowercase) for _ in range(7)) + \
           "".join(secrets.choice(string.digits) for _ in range(3))


def html_to_text(src):
    src = re.sub(r"(?is)<(script|style).*?</\1>", "", src)
    src = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>", "\n", src)
    src = re.sub(r"(?i)<li[^>]*>", "\n• ", src)
    src = re.sub(r"<[^>]+>", "", src)
    src = htmllib.unescape(src)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", src)).strip()


def short_time(iso):
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone().strftime("%d %b %H:%M")
    except ValueError:
        return ""


def sender_text(frm):
    if isinstance(frm, dict):
        name, addr = frm.get("name") or "", frm.get("address") or ""
        return f"{name} <{addr}>" if name and addr else (addr or name)
    return str(frm or "")


class MailClient:
    """Talks to the mail.tm-style REST API."""

    def __init__(self, provider, address, password, account_id=None):
        self.provider, self.address, self.password, self.account_id = provider, address, password, account_id
        self.base = dict(PROVIDERS)[provider]
        self.token = None
        self.http = requests.Session()
        self.http.headers["User-Agent"] = "Mozilla/5.0 (Toolbox temp mail)"

    # -- plumbing
    def _call(self, method, path, auth=True, **kw):
        headers = {"Authorization": f"Bearer {self.token}"} if auth and self.token else {}
        return self.http.request(method, self.base + path, headers=headers, timeout=20, **kw)

    def login(self):
        r = self._call("POST", "/token", auth=False, json={"address": self.address, "password": self.password})
        if r.status_code in (401, 404, 422):
            raise AccountGone()
        r.raise_for_status()
        self.token = r.json()["token"]

    def _authed(self, method, path, **kw):
        """A request that logs in first (or again) when needed."""
        if not self.token:
            self.login()
        r = self._call(method, path, **kw)
        if r.status_code == 401:
            self.login()
            r = self._call(method, path, **kw)
        return r

    # -- creating an address
    @classmethod
    def create(cls, username=None):
        """Make a new address. `username` None = random. Returns a logged-in client."""
        last = None
        for provider, base in PROVIDERS:
            try:
                r = requests.get(base + "/domains", timeout=20)
                r.raise_for_status()
                domains = [d["domain"] for d in r.json().get("hydra:member", []) if d.get("isActive", True)]
                if not domains:
                    raise MailError("No mail domains are available right now.")
                password = secrets.token_urlsafe(14)
                for _attempt in range(4):
                    name = username or random_name()
                    address = f"{name}@{secrets.choice(domains)}"
                    r = requests.post(base + "/accounts", json={"address": address, "password": password}, timeout=20)
                    if r.status_code == 201:
                        client = cls(provider, address, password, r.json().get("id"))
                        client.login()
                        return client
                    if r.status_code == 422:                    # taken or invalid
                        if username:
                            raise MailError("That name is already taken (or not allowed). Try another one.")
                        continue
                    if r.status_code == 429:
                        last = MailError("The mail service is busy. Try again in a minute.")
                        break
                    r.raise_for_status()
            except MailError:
                raise
            except requests.RequestException as e:
                last = e
        if isinstance(last, MailError):
            raise last
        raise MailError("Couldn't reach the mail service. Check your internet connection and try again.")

    # -- using the inbox
    def list_messages(self):
        out = []
        for page in (1, 2, 3):
            r = self._authed("GET", "/messages", params={"page": page})
            if r.status_code == 404:
                raise AccountGone()
            r.raise_for_status()
            data = r.json()
            out += data.get("hydra:member", [])
            if len(data.get("hydra:member", [])) < 30:
                break
        return out

    def get_message(self, mid):
        r = self._authed("GET", f"/messages/{mid}")
        r.raise_for_status()
        return r.json()

    def delete_message(self, mid):
        self._authed("DELETE", f"/messages/{mid}")

    def delete_account(self):
        try:
            if self.account_id:
                self._authed("DELETE", f"/accounts/{self.account_id}")
        except (requests.RequestException, AccountGone):
            pass


class TempMailTool(BaseTool):
    TITLE = "Temp Mail"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.client = None
        self.gen = 0                    # bumps whenever the address changes, so late replies are ignored
        self.busy_create = False
        self.fetching = False
        self.first_load = True
        self.known, self.read, self.cache = set(), set(), {}
        self.current = None
        self.sticky = None              # a one-time note kept on screen until the next inbox update
        b = self.body

        # --- address ---
        tk.Label(b, text="Your temporary address:", anchor="w").pack(fill="x", padx=10, pady=(10, 2))
        row = tk.Frame(b)
        row.pack(fill="x", padx=10)
        self.addr_var = tk.StringVar(value="Creating your address...")
        self.addr_entry = tk.Entry(row, textvariable=self.addr_var, state="readonly",
                                   font=("Consolas", 13, "bold"))
        self.addr_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.copy_btn = tk.Button(row, text="Copy", font=("Segoe UI", 10, "bold"), padx=14,
                                  command=self.copy_address, state="disabled")
        self.copy_btn.pack(side="left", padx=(8, 0))

        row2 = tk.Frame(b)
        row2.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(row2, text="New address - name (optional):").pack(side="left")
        self.name_var = tk.StringVar()
        self.name_entry = tk.Entry(row2, textvariable=self.name_var, width=18)
        self.name_entry.pack(side="left", padx=6, ipady=2)
        self.name_entry.bind("<Return>", lambda e: self.new_address())
        self.new_btn = tk.Button(row2, text="Get new address", command=self.new_address, state="disabled")
        self.new_btn.pack(side="left")
        self.status = tk.Label(b, text="", anchor="w", justify="left", fg="#666666", wraplength=700)
        self.status.pack(fill="x", padx=10, pady=(4, 0))

        # --- inbox ---
        bar = tk.Frame(b)
        bar.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(bar, text="Inbox", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.refresh_btn = tk.Button(bar, text="Refresh", command=self.refresh, state="disabled")
        self.refresh_btn.pack(side="right")
        self.del_btn = tk.Button(bar, text="Delete message", command=self.delete_selected, state="disabled")
        self.del_btn.pack(side="right", padx=6)

        frame = tk.Frame(b)
        frame.pack(fill="x", padx=10)
        self.tree = ttk.Treeview(frame, columns=("from", "subject", "time"), show="tree headings",
                                 selectmode="browse", height=6)
        self.tree.column("#0", width=26, minwidth=26, stretch=False, anchor="center")     # holds the unread dot
        self.tree.heading("#0", text="")
        for col, (label, width) in {"from": ("From", 230), "subject": ("Subject", 360),
                                    "time": ("Received", 110)}.items():
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, anchor="w")
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="x", expand=True)
        resizer.make_resizable(self.tree, key="tempmail.inbox", min_size=(200, 80))
        vsb.pack(side="right", fill="y")
        self.tree.tag_configure("unread", font=("Segoe UI", 10, "bold"))
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.open_selected())
        bind_delete(self.tree, self.delete_selected)       # the Delete key does what the Delete button does

        # --- message ---
        bar2 = tk.Frame(b)
        bar2.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(bar2, text="Message", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.browser_btn = tk.Button(bar2, text="Open in browser", command=self.open_in_browser, state="disabled")
        self.browser_btn.pack(side="right")
        box = tk.Frame(b)
        box.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.text = tk.Text(box, wrap="word", height=10, font=("Segoe UI", 10), state="disabled")
        tsb = tk.Scrollbar(box, command=self.text.yview)
        self.text.configure(yscrollcommand=tsb.set)
        tsb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("head", font=("Segoe UI", 10, "bold"))
        tk.Label(b, anchor="w", justify="left", wraplength=700, fg="#666666", font=("Segoe UI", 9),
                 text="Use it to sign up for things without giving out your real e-mail. It only receives mail, "
                      "can't send, and old messages disappear after a while. Don't use it for anything important."
                 ).pack(fill="x", padx=10, pady=(0, 8))

        self.start_polling()
        self.after(100, self.start_session)
        self._tick_id = self.after(POLL_MS, self._tick)

    # ---------- session ----------
    def start_session(self):
        saved = load_config().get(SETTINGS_KEY)
        if isinstance(saved, dict) and saved.get("address") and saved.get("password") \
                and saved.get("provider") in dict(PROVIDERS):
            self.client = MailClient(saved["provider"], saved["address"], saved["password"], saved.get("id"))
            self.show_address()
            self.refresh()
        else:
            self.create_address(None, "")

    def show_address(self):
        self.addr_var.set(self.client.address)
        for w in (self.copy_btn, self.new_btn, self.refresh_btn):
            w.configure(state="normal")

    def new_address(self):
        name = self.name_var.get().strip().lower()
        if name and not NAME_RE.match(name):
            self.set_status("Names need 3-30 letters, numbers, dots, dashes or underscores.", error=True)
            return
        if self.client is not None and not messagebox.askyesno(
                "New address", "Get a new address?\n\nThe current address and everything in its inbox "
                               "will be deleted.", parent=self.winfo_toplevel()):
            return
        self.create_address(name or None, "")

    def create_address(self, name, note):
        if self.busy_create:
            return
        self.busy_create = True
        old = self.client
        self.gen += 1
        gen = self.gen
        self.client = None
        self.reset_inbox()
        self.addr_var.set("Creating your address...")
        for w in (self.copy_btn, self.new_btn, self.refresh_btn, self.del_btn):
            w.configure(state="disabled")
        self.set_status("Creating address...")

        def work():
            if old is not None:
                old.delete_account()
            try:
                self.post("created", gen, MailClient.create(name), note)
            except MailError as e:
                self.post("create_failed", gen, str(e))
            except Exception as e:                      # noqa: BLE001
                self.post("create_failed", gen, f"Something went wrong: {e}")

        threading.Thread(target=work, daemon=True).start()

    def reset_inbox(self):
        self.tree.delete(*self.tree.get_children())
        self.known, self.read, self.cache = set(), set(), {}
        self.current = None
        self.first_load = True
        self.show_text("")
        self.browser_btn.configure(state="disabled")
        self.del_btn.configure(state="disabled")

    # ---------- inbox ----------
    def _tick(self):
        if not self.alive:
            return
        if self.client is not None and not self.fetching:
            self.refresh(quiet=True)
        self._tick_id = self.after(POLL_MS, self._tick)

    def refresh(self, quiet=False):
        client = self.client
        if client is None or self.fetching:
            return
        self.fetching = True
        gen = self.gen
        if not quiet:
            self.set_status("Checking for new mail...")

        def work():
            try:
                self.post("inbox", gen, client.list_messages(), quiet)
            except AccountGone:
                self.post("gone", gen)
            except requests.RequestException:
                self.post("offline", gen, quiet)
            except Exception as e:                      # noqa: BLE001
                self.post("inbox_failed", gen, str(e))

        threading.Thread(target=work, daemon=True).start()

    def open_selected(self):
        sel = self.tree.selection()
        if not sel or self.client is None:
            return
        mid = sel[0]
        self.current = mid
        self.del_btn.configure(state="normal")
        if mid in self.cache:
            self.show_message(mid)
            return
        self.show_text("Loading message...")
        client, gen = self.client, self.gen

        def work():
            try:
                self.post("message", gen, mid, client.get_message(mid))
            except Exception as e:                      # noqa: BLE001
                self.post("message_failed", gen, mid, str(e))

        threading.Thread(target=work, daemon=True).start()

    def show_message(self, mid):
        data = self.cache[mid]
        body = (data.get("text") or "").strip()
        if not body:
            body = html_to_text("".join(data["html"]) if isinstance(data.get("html"), list)
                                else str(data.get("html") or ""))
        lines = [("From: ", sender_text(data.get("from"))), ("Subject: ", data.get("subject") or "(no subject)"),
                 ("Received: ", short_time(data.get("createdAt")))]
        files = [a.get("filename", "file") for a in data.get("attachments") or []]
        if files:
            lines.append(("Attachments: ", ", ".join(files) + "  (can't be downloaded here)"))
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for head, value in lines:
            self.text.insert("end", head, "head")
            self.text.insert("end", value + "\n")
        self.text.insert("end", "\n" + (body or "(this message has no text)"))
        self.text.configure(state="disabled")
        self.browser_btn.configure(state="normal")
        self.read.add(mid)
        mailstate.mark_read(mid)
        if self.tree.exists(mid):
            self.tree.item(mid, tags=())
            self.set_dot(mid, False)
        self.update_menu_dot()

    def update_menu_dot(self):
        """Tell the menu that the number of unread e-mails may have changed (its red dot)."""
        hook = getattr(self.winfo_toplevel(), "toolbox_launcher", None)
        if hook is not None:
            try:
                hook.refresh_badges()
            except Exception:       # noqa: BLE001 - a dot must never break the inbox
                pass

    def set_dot(self, mid, on):
        """Show or hide the unread dot in front of the sender of one message."""
        if self.tree.exists(mid):
            self.tree.item(mid, image=unread.dot(self) if on else unread.blank(self))

    def show_text(self, s):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", s)
        self.text.configure(state="disabled")

    def delete_selected(self):
        sel = self.tree.selection()
        if not sel or self.client is None:
            return
        mid, client = sel[0], self.client
        self.tree.delete(mid)
        self.known.discard(mid)
        self.cache.pop(mid, None)
        self.current = None
        self.show_text("")
        self.del_btn.configure(state="disabled")
        self.browser_btn.configure(state="disabled")

        def work():
            try:
                client.delete_message(mid)
            except Exception:                           # noqa: BLE001
                pass

        threading.Thread(target=work, daemon=True).start()

    def open_in_browser(self):
        data = self.cache.get(self.current)
        if not data:
            return
        if isinstance(data.get("html"), list) and "".join(data["html"]).strip():
            page = "".join(data["html"])
        else:
            page = "<pre style='font:14px sans-serif;white-space:pre-wrap'>" + \
                   htmllib.escape(data.get("text") or "") + "</pre>"
        fd, path = tempfile.mkstemp(suffix=".html", prefix="toolbox_mail_")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(page)
        webbrowser.open("file:///" + path.replace("\\", "/"))

    # ---------- misc ----------
    def copy_address(self):
        if self.client is None:
            return
        self.clipboard_clear()
        self.clipboard_append(self.client.address)
        self.set_status("Address copied.")

    def set_status(self, msg, error=False):
        self.status.configure(text=msg, fg="#c0392b" if error else "#666666")

    def handle_message(self, msg):
        kind = msg[0]
        if msg[1] != self.gen and kind not in ("message", "message_failed"):
            return                                       # belongs to an address that was replaced
        if kind == "created":
            _, _, client, note = msg
            self.busy_create = False
            self.client = client
            save_config({SETTINGS_KEY: {"provider": client.provider, "address": client.address,
                                        "password": client.password, "id": client.account_id}})
            mailstate.forget()
            self.name_var.set("")
            self.show_address()
            self.sticky = note or None
            self.set_status(note or "Ready - mail sent to this address shows up below.")
        elif kind == "create_failed":
            self.busy_create = False
            self.addr_var.set("No address yet")
            self.new_btn.configure(state="normal")
            self.set_status(msg[2], error=True)
        elif kind == "inbox":
            _, _, items, quiet = msg
            self.fetching = False
            self.fill_inbox(items, quiet)
        elif kind == "gone":
            self.fetching = False
            self.busy_create = False
            self.client = None
            save_config({SETTINGS_KEY: None})
            mailstate.forget()
            self.create_address(None, "Your previous address had expired, so a new one was created.")
        elif kind == "offline":
            self.fetching = False
            if not msg[2]:
                self.set_status("Couldn't reach the mail service. Check your internet and press Refresh.",
                                error=True)
        elif kind == "inbox_failed":
            self.fetching = False
            self.set_status(f"Couldn't read the inbox: {msg[2]}", error=True)
        elif kind == "message":
            _, gen, mid, data = msg
            if gen == self.gen:
                self.cache[mid] = data
                if self.current == mid:
                    self.show_message(mid)
        elif kind == "message_failed":
            if msg[1] == self.gen and self.current == msg[2]:
                self.show_text(f"Couldn't open this message: {msg[3]}")

    def fill_inbox(self, items, quiet):
        address = self.client.address if self.client is not None else ""
        if address:
            mailstate.observe(address, items)          # the first to see a new e-mail announces it (if allowed)
        unread_ids = mailstate.unread_ids(address) if address else set()
        ids = [m["id"] for m in items]
        new = [m for m in items if m["id"] not in self.known]
        for mid in list(self.tree.get_children()):
            if mid not in ids:
                self.tree.delete(mid)
        for m in items:
            mid = m["id"]
            values = (sender_text(m.get("from")), m.get("subject") or "(no subject)", short_time(m.get("createdAt")))
            if self.tree.exists(mid):
                continue
            is_unread = (not m.get("seen") or mid in unread_ids) and mid not in self.read
            self.tree.insert("", "end", iid=mid, values=values, tags=("unread",) if is_unread else (),
                             image=unread.dot(self) if is_unread else unread.blank(self))
        # newest first
        for index, m in enumerate(sorted(items, key=lambda x: x.get("createdAt") or "", reverse=True)):
            self.tree.move(m["id"], "", index)
        self.known = set(ids)
        if new and not self.first_load:
            self.set_status(f"{len(new)} new message{'s' if len(new) != 1 else ''}!")
            self.bell()
        elif self.sticky:
            self.set_status(self.sticky)
            self.sticky = None
        elif not quiet or self.first_load:
            self.set_status("Inbox is empty - mail sent to your address will appear here automatically."
                            if not items else f"{len(items)} message{'s' if len(items) != 1 else ''}.")
        self.first_load = False
        self.update_menu_dot()

    def apply_theme_extras(self, pal):
        self.status.configure(fg=pal["muted"])

    def destroy(self):
        try:
            self.after_cancel(self._tick_id)
        except (AttributeError, tk.TclError):
            pass
        super().destroy()
