"""Minecraft in the Mod manager: the windows for the loader version, the account and the start settings (Play settings)."""
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from toolbox_app import mc_engine as mc
from toolbox_app import mc_launch as ml
from toolbox_app import modmgr_engine as me
from toolbox_app import theme

APP_ID_HELP = (
    "Signing in with Microsoft needs a Microsoft app id (it only says which program asks you to sign in):\n\n"
    "1. Go to portal.azure.com > Microsoft Entra ID > App registrations > New registration.\n"
    "2. Name it anything. Account types: 'Personal Microsoft accounts only'.\n"
    "3. Redirect URI: platform 'Mobile and desktop applications' (or Public client), address  http://localhost\n"
    "4. Open the app's Authentication page and switch 'Allow public client flows' on.\n"
    "5. Copy the 'Application (client) ID' into the Toolbox.\n"
    "6. Mojang has to approve an app id before Minecraft accepts it: ask for that with the form at aka.ms/AppRegInfo. "
    "Until it is approved, the sign-in ends with a message that Minecraft refused it.\n\n"
    "Without this you can still play: the game starts with the player name below (no skins, and servers that check accounts "
    "will not let you in; single player and LAN work)."
)


def themed(win):
    if theme.LAST_PAL:
        theme.apply_theme_tree(win, theme.LAST_PAL)


def alive(win):
    try:
        return bool(win.winfo_exists())
    except tk.TclError:
        return False


class LoaderVersionWindow(tk.Toplevel):
    """Pick another version of the profile's loader: older (downgrade) or newer (upgrade). The mods stay as they are."""

    def __init__(self, tab, mgr):
        super().__init__(tab)
        self.tab, self.mgr = tab, mgr
        self.versions = []
        self.title(f"{mc.loader_label(mgr.loader)} version")
        self.geometry("420x440")
        self.transient(tab.winfo_toplevel())
        tk.Label(self, text=f"{mc.loader_label(mgr.loader)} for Minecraft {mgr.mc_version}", font=("Segoe UI", 12, "bold"),
                 anchor="w").pack(fill="x", padx=12, pady=(12, 0))
        self.info = tk.Label(self, text="Loading the versions...", anchor="w", justify="left", wraplength=380)
        self.info.pack(fill="x", padx=12, pady=(2, 6))
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=12)
        self.list = tk.Listbox(box, activestyle="none", exportselection=False)
        sb = ttk.Scrollbar(box, command=self.list.yview)
        self.list.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.list.pack(side="left", fill="both", expand=True)
        self.list.bind("<Double-1>", lambda e: self.use_selected())
        row = tk.Frame(self)
        row.pack(fill="x", padx=12, pady=10)
        self.use_btn = tk.Button(row, text="Use this version", command=self.use_selected, state="disabled")
        self.use_btn.pack(side="left")
        self.new_btn = tk.Button(row, text="Use the newest", command=self.use_newest, state="disabled")
        self.new_btn.pack(side="left", padx=6)
        tk.Button(row, text="Close", command=self.destroy).pack(side="right")
        themed(self)
        self.bind("<Escape>", lambda e: self.destroy())
        tab.tool.background(lambda: ml.loader_versions(mgr.loader, mgr.mc_version), self.got)

    def got(self, result, error):
        if not alive(self):
            return
        if error is not None or not result:
            self.info.configure(text=str(error) if isinstance(error, me.ModError) else "The versions could not be loaded.")
            return
        self.versions = list(result)
        cur = self.mgr.loader_version
        for i, v in enumerate(self.versions):
            tags = (" (newest)" if i == 0 else "") + (" (this profile)" if v == cur else "")
            self.list.insert("end", v + tags)
        if cur in self.versions:
            self.list.selection_set(self.versions.index(cur))
            self.list.see(self.versions.index(cur))
        self.info.configure(text=(f"This profile uses {cur}." if cur else "This profile follows the newest version when it first starts.")
                            + " Pick another one to go back or move up. Your mods are not changed.")
        self.use_btn.configure(state="normal")
        self.new_btn.configure(state="normal")

    def choose(self, v):
        try:
            mc.set_profile_values(self.mgr.root, loader_version=v)
        except me.ModError as e:
            messagebox.showerror("Loader version", str(e), parent=self)
            return
        self.tab.loader_version_changed(self.mgr, v)
        self.destroy()

    def use_selected(self):
        sel = self.list.curselection()
        if sel and self.versions:
            self.choose(self.versions[int(sel[0])])

    def use_newest(self):
        if self.versions:
            self.choose(self.versions[0])


class PlaySettingsWindow(tk.Toplevel):
    """Who plays (a Microsoft account, or a name when offline), how much memory the game gets, extra Java arguments."""

    def __init__(self, tab, mgr):
        super().__init__(tab)
        self.tab, self.mgr = tab, mgr
        self.store = tab.account_store()
        self.title("Play settings")
        self.geometry("520x470")
        self.transient(tab.winfo_toplevel())
        pad = {"padx": 12}
        tk.Label(self, text="Account", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x", pady=(12, 0), **pad)
        self.acc_label = tk.Label(self, text="", anchor="w", justify="left", wraplength=480)
        self.acc_label.pack(fill="x", **pad)
        row = tk.Frame(self)
        row.pack(fill="x", pady=(6, 0), **pad)
        tk.Label(row, text="Microsoft app id:").pack(side="left")
        self.app_var = tk.StringVar(value=tab.get_play().get("ms_client_id", ""))
        tk.Entry(row, textvariable=self.app_var, width=40).pack(side="left", padx=6)
        row = tk.Frame(self)
        row.pack(fill="x", pady=(6, 0), **pad)
        self.sign_btn = tk.Button(row, text="Sign in with Microsoft", command=self.sign_in)
        self.sign_btn.pack(side="left")
        self.out_btn = tk.Button(row, text="Sign out", command=self.sign_out)
        self.out_btn.pack(side="left", padx=6)
        tk.Button(row, text="How to get an app id...", command=self.show_help).pack(side="left")
        row = tk.Frame(self)
        row.pack(fill="x", pady=(10, 0), **pad)
        tk.Label(row, text="Player name when not signed in:").pack(side="left")
        self.name_var = tk.StringVar(value=tab.get_play().get("player", "Player"))
        tk.Entry(row, textvariable=self.name_var, width=20).pack(side="left", padx=6)
        tk.Label(self, text="This profile", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x", pady=(14, 0), **pad)
        row = tk.Frame(self)
        row.pack(fill="x", pady=(4, 0), **pad)
        tk.Label(row, text="Memory for the game (MB):").pack(side="left")
        self.mem_var = tk.StringVar(value=str(mgr.memory_mb or ml.DEFAULT_MEMORY_MB))
        tk.Entry(row, textvariable=self.mem_var, width=8).pack(side="left", padx=6)
        row = tk.Frame(self)
        row.pack(fill="x", pady=(4, 0), **pad)
        tk.Label(row, text="Extra Java arguments:").pack(side="left")
        self.args_var = tk.StringVar(value=mgr.java_args)
        tk.Entry(row, textvariable=self.args_var, width=44).pack(side="left", padx=6)
        tk.Label(self, text=f"The game's files (worlds, config, resource packs, screenshots) stay in the profile folder:\n{mgr.root}",
                 anchor="w", justify="left", wraplength=480, fg="#888888").pack(fill="x", pady=(10, 0), **pad)
        self.msg = tk.Label(self, text="", anchor="w", justify="left", wraplength=480)
        self.msg.pack(fill="x", pady=(6, 0), **pad)
        row = tk.Frame(self)
        row.pack(side="bottom", fill="x", padx=12, pady=12)
        tk.Button(row, text="Save", command=self.save).pack(side="right")
        tk.Button(row, text="Close", command=self.destroy).pack(side="right", padx=6)
        self.refresh()
        themed(self)
        self.bind("<Escape>", lambda e: self.destroy())

    def refresh(self):
        name = self.store.name()
        signed = self.store.signed_in()
        self.acc_label.configure(text=f"Signed in as {name}. The game starts with this account." if signed
                                 else "Not signed in: the game starts offline with the player name below.")
        self.out_btn.configure(state="normal" if signed else "disabled")

    def show_help(self):
        messagebox.showinfo("Microsoft app id", APP_ID_HELP, parent=self)

    def save(self):
        mem = ml.clamp_memory(self.mem_var.get() or ml.DEFAULT_MEMORY_MB)
        try:
            mc.set_profile_values(self.mgr.root, memory_mb=mem, java_args=self.args_var.get().strip() or None)
        except me.ModError as e:
            self.msg.configure(text=str(e))
            return False
        self.mgr.memory_mb, self.mgr.java_args = mem, self.args_var.get().strip()
        self.tab.set_play(ms_client_id=self.app_var.get().strip(), player=ml.clean_player_name(self.name_var.get()))
        self.mem_var.set(str(mem))
        self.msg.configure(text="Saved.")
        return True

    def sign_in(self):
        cid = self.app_var.get().strip()
        if not cid:
            self.msg.configure(text="Enter the Microsoft app id first (How to get an app id...).")
            return
        self.save()
        self.sign_btn.configure(state="disabled")
        self.msg.configure(text="Finish the sign-in in your browser...")
        store = self.store
        self.tab.tool.background(lambda: ml.MSLogin(cid, open_url=webbrowser.open, store=store).run(), self.signed)

    def signed(self, result, error):
        if not alive(self):
            return
        self.sign_btn.configure(state="normal")
        if error is not None:
            self.msg.configure(text=str(error) if isinstance(error, me.ModError) else "The sign-in did not work.")
            return
        self.msg.configure(text=f"Signed in as {result['name']}.")
        self.refresh()

    def sign_out(self):
        self.store.clear()
        self.msg.configure(text="Signed out.")
        self.refresh()
