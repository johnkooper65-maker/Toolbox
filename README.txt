TOOLBOX
=======
Run it:        py main.py
Make the .exe: double-click build.bat  ->  dist\Toolbox.exe

What's new in v2: Minecraft Tools (server info, skin downloader, Nether coordinates).

v3: server-lookup messages now show at the top of the tab; hidden errors are logged to
%USERPROFILE%\.toolbox_data\error.log

v4: Auto Clicker and Auto Key Presser (customizable start/stop hotkey, button/key, interval).
    Needs the 'pynput' library (build.bat installs it).

v5: favorites (right-click an icon; they move to the top, and a button hides the rest);
    GIFs and MP4 videos (sound removed) work as backgrounds and as icon pictures.

v6: YouTube Converter fix for fresh PCs ("The page needs to be reloaded"). YouTube now needs a
    JavaScript runtime (Deno) and yt-dlp-ejs; build.bat installs both, bundles Deno into
    Toolbox.exe (the exe is ~100 MB bigger) and the converter passes it to yt-dlp. Clearer error hints.
    Re-run build.bat to pick up the newest yt-dlp whenever YouTube breaks.

v7: the R34 Extractor shows a pop-up when a download finishes, asking whether to open the folder.

v8: build.bat now looks for Python 3.11+ (installing alongside an old Python is fine) and says so
    clearly if only an older one (e.g. 3.9) exists - the newest yt-dlp/Deno support needs 3.11+.

v9: the R34 Extractor shows a thumbnail preview of the first results ("Show 20 more" to look further,
    click a picture to open it larger) before asking whether to download and how many.

v10: R34 preview window has an amount box (number or 'all') + Download button that goes straight to
    choosing the folder; a Cancel button next to Send stops a search / collect / download at any time.

v10.1: version number next to the title in the main menu; click it 3 times to see the tester list
    (edit VERSION and TESTERS in toolbox_app/about.py).
    Numbering from now on: new tool -> next main version (11.0); update without a new tool -> +0.1
    (10.2); hotfix/patch -> main version stays, patch number added (10.1.1).

v11.0: NEW TOOL - File Converter. Pictures (PNG, JPG, WEBP, GIF, BMP, TIFF, ICO, HEIC), PDF <-> Word/text/pictures,
    text / Markdown / HTML, spreadsheets & data (XLSX, CSV, JSON), audio (MP3, WAV, FLAC, M4A, OGG, OPUS, AAC)
    and video (MP4, MKV, WEBM, MOV, AVI, GIF). Old Office files (DOC, XLS, PPT) and presentations also convert
    when LibreOffice (free) is installed. build.bat installs the extra libraries (the exe gets bigger).

v11.1: INSTALLER for sharing. Run make_installer.bat (once per version) to create  dist\Toolbox Setup.exe.
    Give people that single file: it shows a normal installer window with a progress bar (no command window,
    no Python needed on their PC), adds Start menu / desktop shortcuts and an entry in Windows' Apps list
    so it can be uninstalled. build.bat still makes the single Toolbox.exe for your own use.
    NOTE: the installer isn't code-signed, so Windows SmartScreen may say "Unknown publisher" the first time:
    click "More info" -> "Run anyway". Removing that warning needs a paid code-signing certificate.

v11.2: SETTINGS (gear button, top right). Dark mode moved here from the top bar, plus colour schemes
    (Default, Ocean, Forest, Sunset, Berry, Graphite) and accent colours (or any custom colour) that recolour the
    whole menu. Start Toolbox when I log in to Windows (off by default). Keep running hidden in the tray when
    closed (off by default; open or quit from the tray icon). Clear user data (names, pictures, background,
    favorites, colours, remembered tool settings) asks twice - the second time you must type DELETE.
    The version number is shown there too: click it 3 times for the tester list (same as in the main menu).
    Only one Toolbox runs at a time (starting it again brings the open one to the front). The installer now
    closes a running Toolbox before upgrading/uninstalling, and uninstalling also switches off start-with-Windows.
    New library: pystray (build.bat / make_installer.bat install it).

v12.0: NEW TOOL - Temp Mail. Creates a throwaway e-mail address with a live inbox (checks every 10 seconds,
    click a message to read it, "Open in browser" for the full HTML version). Optionally pick your own name for
    the address. It only receives mail. Uses the free mail.tm service (mail.gw as backup), no account or key
    needed. Your address is kept between sessions; "Get new address" deletes the old one.
    Needs an internet connection; "Clear user data" in Settings also forgets the address.

v12.1: AUTO-UPDATE from GitHub. Installed copies (made with Toolbox Setup.exe) look at your repository's latest
    release when they start; if it's newer than their own version, a window shows what's new and offers
    "Update now" (downloads Toolbox Setup.exe, checks its checksum, closes Toolbox, installs over the old copy
    and starts the new one - settings and your own files are kept). Settings has "Check for updates when Toolbox
    starts" (on), "Install updates automatically" (off) and a "Check for updates now" button.
    ONE-TIME SETUP (you):
      1. Make a PUBLIC GitHub repository (it only has to hold the releases; the source can stay private elsewhere).
      2. Put its name in toolbox_app/about.py:   UPDATE_REPO = "yourname/toolbox"
      3. Build make_installer.bat and give people that first Toolbox Setup.exe once (and publish it as the release).
    EVERY NEW VERSION:
      1. Bump VERSION in toolbox_app/about.py, run make_installer.bat.
      2. Run publish_release.bat (needs the GitHub CLI: install it, then run  gh auth login  once) - or by hand:
         GitHub > Releases > Draft a new release, tag it v<version> (e.g. v12.2), attach dist\Toolbox Setup.exe.
         Write release notes in release_notes.txt (or the release description) - they show in the update window.
    Copies that were built with build.bat (single Toolbox.exe) or run from source can't replace themselves; they
    show "Open download page" instead. People who installed before v12.1 need to install v12.1 once by hand.
    Safety: updates only come from the repository named in UPDATE_REPO, over HTTPS, and the download is checked
    against the checksum GitHub stores for the release file. Anyone who can publish releases there can push
    code to everyone's PC, so protect your GitHub account (two-factor login).

v12.1.1: patch - UPDATE_REPO is now set to johnkooper65-maker/Toolbox, so auto-update is switched on.
    Remember: the first release must be published there (see v12.1) before anything can update.

v12.2: SMALL SCREENS. The Settings window can be resized and scrolls when it doesn't fit (the Close button stays in
    view); the main window can be made smaller (it opens at most as tall as your screen), and its icon grid scrolls
    when there are more tools than fit; every tool page now gets a scrollbar when the window is too small to show it
    all. The mouse wheel scrolls whatever area is under the pointer.

v12.2.1: patch - new tester (Kane / @kanethekid); testers show their Discord picture (downloaded when the list is
    opened and cached in ~/.toolbox_data/avatars; uses the bot token saved in the Discord tool if there is one, else a
    public lookup service, else a coloured initial); File Converter can convert into .JPG and .JPEG; Steam Wishlist
    Prices starts with an empty user and currency "Not selected" and won't run until a currency is chosen; fixed the hover
    description appearing in the top-left corner instead of by the mouse.
    RELEASE NOTES: every version folder has a release_notes.txt (one "- " line per change). publish_release.bat attaches it
    to the GitHub release, and people see it in the update window when they auto-update.

v12.3: UI tweak - the top bar says "Toolbox by Pred" followed by the version (with "by Pred" slightly smaller).

v12.4: renamed tools (Discord scraper, Steam VS Keys, YT to MP3/4, Slideshow auto-creator, Minecraft tools - the
    old names stay as each tool's internal "id" in registry.py so saved renames, pictures and favorites carry over);
    "List view"/"Grid view" button; "Reorder" button (drag or arrows; Reset puts the default order back; favorites still
    show first); new toolbox icon (toolbox_app/appicon.py - used for the exe, installer, taskbar/window and tray).
    The controls moved to a second row under the title. If the old icon still shows on a pinned taskbar shortcut or the
    desktop, unpin and re-pin it (Windows caches icons).

v12.5: NEW TOOL - Remote Desktop (toolbox_app/tools/remote.py; engine in remote_net.py / remote_host.py / remote_view.py).
    Share your screen with another Toolbox user or view/control theirs. Connect via a RELAY (both PCs connect out to
    relay/relay_server.py, which you host once - see relay/RELAY_README.txt) or DIRECT (same network / VPN / forwarded
    port). Traffic is end-to-end encrypted (ChaCha20-Poly1305, key derived from the 16-character sharing code), so the
    relay sees nothing. The sharing PC must click Allow for each connection (or set an access password for trusted
    people), picks view-only or control, sees a banner with Stop while connected and can revoke control live.
    Not included: file transfer, clipboard sync, sound, several monitors (the primary screen is shared).
    The build now also installs the "cryptography" library (build.bat / make_installer.bat were updated).
    The UNINSTALLER now refuses to run twice at once (a second one just closes).

v13.0: Remote Desktop gets an "Open relay script" button (copies relay_server.py + RELAY_README.txt to
    Documents\Toolbox relay and shows it in Explorer; the relay folder is now bundled into the exe by the build scripts).
    TASKBAR ICON FIX: windows now get the icon via iconphoto at 16/32/48/64 px (no dependence on the .ico), the .ico is
    written with classic bitmap frames, shortcuts use "Toolbox.exe,0", and both the installer and Toolbox (once per version)
    ask Windows to refresh its icon cache (SHChangeNotify + ie4uinit -show). If an old icon still shows on a pinned taskbar
    button, unpin and pin it again.

v13.1: the kill switch is now checked every time the home screen is shown (not only every few hours), so a switch-off
    takes effect without anyone downloading an update. killswitch.json is a separate file in the update repo; the app only
    reads it. Details:
    HIDDEN ADMIN MENU + REMOTE KILL SWITCH (deliberately NOT in release_notes.txt): triple-click the "Toolbox vX" text in the
    testers window -> password -> "Toolbox admin". Tick tools to switch them off for everyone and press Publish; this
    writes killswitch.json in the update repo (johnkooper65-maker/Toolbox) using the `gh` login on that PC or a pasted token.
    Every Toolbox reads that file at start-up and whenever the home screen is shown (at most every 10 seconds, and every
    10 minutes while a tool stays open; an unchanged file costs no GitHub quota thanks to ETag): a switched-off tool shows a notice instead of opening and is
    closed if running; a failed check changes nothing (last known state is cached and survives "Clear user data").
    NOTE: the admin password only opens the window (it is stored as a hash, but a determined person could still bypass the
    window by editing the program) - what actually protects the kill switch is that only someone with WRITE access to the
    repo can publish a change.

v13.2: R34 Extractor is now a tabbed tool (toolbox_app/tools/videosites.py): "Rule 34" is the old search/download chat; the
    Xvideos / Pornhub / XHamster / Other sites tabs take pasted links and download them with yt-dlp (MP4 with a quality cap
    or MP3, whole model/channel/playlist pages with a max count, optional cookies from your browser for account-only
    videos). Xvideos works for single videos only (yt-dlp has no Xvideos page extractor).
    FASTER BUILDS (make_installer.bat / build.bat): requirements.txt lists the libraries; installer\build_helper.py remembers
    in staging\*.stamp what was already done. A normal run no longer runs pip at all when the libraries are already
    installed for this Python, redraws the icon only when its code changed, rebuilds the uninstaller only when installer/
    or about.py changed, and skips the big program build when the sources are identical to the last successful build.
    PyInstaller's cache is kept too (no --clean).
      make_installer.bat            normal fast build
      make_installer.bat upgrade    also update the libraries (do this now and then, e.g. for a newer yt-dlp)
      make_installer.bat clean      upgrade + redo every step from scratch

v16.1: * "R34 Extractor" is now the "18+ Scraper" (its description says it is more than Rule 34). Internally it keeps the id
      "R34 Extractor", so saved names / pictures / favorites and kill-switch entries still work. Registry entries can now carry
      "adult": True.
    * SETTINGS > Content > "Show 18+ tools" (setting key "adult_content"; since v16.2 it is OFF by default).
      Off = every tool marked adult is hidden from the menu and the Arrange dialog and can't be opened. Future 18+ tools only
      need "adult": True in registry.py.
    * Tools switched off with the kill switch are sorted to the very bottom of the grid / list (also below favorites).
    * Right-click a tool > "Hide this app" (config menu.hidden). A "Hidden apps (N)" button appears next to Reorder while
      something is hidden: pick one to unhide, or "Unhide all". Hidden apps show as "(hidden)" in the Arrange dialog. Hiding
      the last favorite leaves "favorites only" mode.
    * Descriptions: PDF Editor ends with "Because fuck Adobe"; Minecraft tools mention map arts.
    * Testers window: the heading is now "Current testers:" and a pixel drawing floats above it (toolbox_app/testers_art.py,
      embedded PNG with the dark background removed, so it picks up the user's theme; about.FloatingPicture, bobs +/-3 px).

v16.0: * NEW TOOL "PDF Editor" (tools/pdfeditor.py = window, pdf_engine.py = logic, no windows in there; uses PyMuPDF, already
      bundled). Open a PDF (password-protected ones ask for the password), then:
      - Edit text: click a line of text, retype it, Enter. The old text is really removed (not just covered) and the new text
        is drawn with the nearest standard font (Helvetica / Times / Courier) in the same size and colour. Any language works
        through the "Any language" font (Arial on Windows, DejaVu on Linux).
      - Add text (note boxes you can select, edit and delete again), Highlight / Underline / Strike-out (drag, or click a word),
        Draw, Box / Circle / Arrow / Line, Picture, Signature (white background removed), White-out, Redact (deletes the
        text and pictures underneath for good), fill in form fields (Select tool, click a field).
      - Pages menu: rotate, delete, move, duplicate, insert blank page, insert pages from another PDF, save selected pages as a
        new PDF, split (each page / every N / ranges), save pages as PNG/JPG. Thumbnails on the left (Ctrl/Shift to select
        several, right-click for the menu). Document menu: properties, set / remove password, join PDFs.
      - Find (Ctrl+F), zoom (Ctrl+wheel, - / +, fit width), Undo / Redo (Ctrl+Z / Ctrl+Y, 60 steps), Save (Ctrl+S), Save as.
      - Asks about unsaved changes when you go back to the menu or close Toolbox (launcher.quit now asks the open tool via an
        optional confirm_close()).
      Every change works on all four page rotations (tested). Text that is drawn sideways cannot be edited in place.
      Icon glyph "pdf" added in menu.py.

v15.1: * Admin: opening the admin window (triple-click the version, right password) now also closes the Testers window.
    * Admin login: a wrong password (or a locked-out prompt) just closes the prompt - no "not the password" message, nothing else
      happens. (Three wrong tries still lock the prompt for 30 s, silently.)
    * KILL SWITCH FOR TABS - hardening after "I switched off Map art and could still open it" (I could NOT reproduce that against
      a test server, so these close every gap I could find):
      - core.BaseTool now also listens to <<NotebookTabChanged>> (_tab_changed): if a switched-off tab gets selected in ANY way
        (Ctrl+Tab, code, a style that ignores "disabled") it steps back out and shows the message.
      - theme.py: disabled notebook tabs are now drawn greyed out (before, only the " (off)" text told them apart).
      - killswitch.py: GitHub can keep answering with the OLD killswitch.json for a minute or two after a change. A PC that has
        just published now ignores such out-of-date answers for 2 minutes (_not_stale), so going back to the home screen right
        after Publish can no longer undo the change on that PC. Other PCs still just pick up the file at their next check.
      Covered by automated tests (stale answers, Ctrl+Tab, guard, silent login).

v15.0: * NEW TOOL "SFTP" (tools/sftp.py = window, sftp_engine.py = logic; uses the paramiko library). Two panes (this computer /
      the server), upload / download of files and whole folders over a SEPARATE SFTP channel (browsing stays responsive),
      new folder / rename (both sides), delete (server only, with confirmation), "if a file already exists" = keep both /
      replace / skip. Every file goes to "<name>.tbpart" first and is renamed when complete + size-checked (a cancel or a dropped
      connection removes the part file). Host keys: trust-on-first-use, you must accept the SHA256 fingerprint, saved in
      ~/.toolbox_data/sftp_known_hosts.json; a changed key is refused with a loud warning (and an offer to forget the old one).
      Passwords are NEVER stored; saved servers (config key "sftp") hold host / port / user / key-file path only. With a key file
      the password box is the key's passphrase. Icon glyph "sftp" added in menu.py.
      Tested against an in-process paramiko SFTP server (no real servers here).
    * AI Upscaler now has two tabs. NEW tab "Lossless compress" (tools/compress_tab.py = window, compress_engine.py = logic):
      PNG via oxipng, JPEG via mozjpeg's lossless optimiser (EXIF / colour profile kept unless unticked), BMP / TIFF -> PNG,
      optional lossless WebP. EVERY result is decoded again and compared pixel by pixel with the original; if it differs or is not
      smaller it is discarded. "Any files" mode packs files / folders into ZIP (max deflate) or TAR.XZ, then reads the archive
      back and compares with the originals. Save next to the original (_min), replace the original, or into a folder.
    * Upscaler progress fix: the bar is "busy" until the engine prints its first percentage, then moves forward only (never
      backwards, also between pictures), plus a live line with time so far / time left and a "still working" note. Default tile size
      is now 200 (config key "tile2"; Automatic used to be the default and can saturate the GPU, which also explains the stray green
      line some people saw). The engine's full output is written to ~/.toolbox_data/upscale_last_run.txt.
      NOT verified against the real Real-ESRGAN program (no graphics card / network here).
    * KILL SWITCH FOR SINGLE TABS: a key "<tool id>::<tab id>" in killswitch.json (e.g. "Minecraft Tools::mapart") greys out just
      that tab ("(off)", clicking it shows the message); the whole-tool key still wins. Tools declare TABS = [(id, label)] and call
      register_tabs(notebook, [(id, frame)]) (core.BaseTool). Done for Minecraft tools (server, skin, coords, mapart), R34 Extractor
      (rule34, xvideos, pornhub, xhamster, other) and AI Upscaler (upscale, compress). The admin window lists the tabs as indented
      rows under their tool (scrollable) and applies changes live to an open tool.
    * YT to MP3/4 metadata (toolbox_app/ytmeta.py + tools/youtube.py): MP4 and MP3 get title / artist / album / date / description
      tags (yt-dlp FFmpegMetadata). Artist is guessed from "Artist - Song" titles or the channel (minus "- Topic" / VEVO) when YouTube
      has none; playlists give album + track number. MP3: tick "Use the thumbnail as the cover picture" (EmbedThumbnail; "Crop to a
      square" makes it album-art shaped). Saved in config key "youtube_opts".
    * New libraries: paramiko, pyoxipng, mozjpeg-lossless-optimization (requirements.txt + PyInstaller flags in both .bat files).

v14.0: * NEW TOOL "AI Upscaler" (tools/upscaler.py = window, upscale_engine.py = logic). It runs the portable Real-ESRGAN
      "ncnn + Vulkan" program (works on NVIDIA / AMD / Intel graphics cards, no CUDA / PyTorch needed). The program is NOT
      bundled: on first use the tool downloads ENGINE_URL (official xinntao/Real-ESRGAN release v0.2.5.0, ~40 MB) into
      ~/.toolbox_data/engines/realesrgan, checks the zip (safe paths, program + models present) and keeps it there
      ("Clear user data" / uninstall-with-data removes it, then it is simply downloaded again). Alternatively "Use a
      folder I already have..." points at an existing copy. Models: realesrgan-x4plus (photos), realesrgan-x4plus-anime,
      realesr-animevideov3 (fast; 2x/3x/4x natively). 2x / 3x with a 4x-only model = run 4x, then Lanczos down to the exact
      size. "Classic resize" mode = Pillow Lanczos + unsharp mask, works without a graphics card. No graphics card /
      Vulkan -> the error tells you to update the driver or use Classic. Icon glyph "upscale" added in menu.py.
      NOT tested against the real Real-ESRGAN program (no network here): the tests use a fake program that mimics its
      command line (-i -o -n -s -m -g -t, progress as "NN.NN%").
    * Settings: "About" page removed; the version (triple-click still opens the testers window) is on the Updates page.

v13.4: * Dark mode is the default (launcher.py: config "theme" missing / invalid / cleared data -> "dark"). People who already
      saved a theme keep it.
    * Settings window rebuilt as a side menu + pages (settings.py: NavButton, _card, _line, _build_<page>); the pages are
      Appearance, Size & text, Start-up, Updates, Your data, About. SettingsWindow.show_page(key), .scroll = the showing page.
    * theme.apply_theme_tree learned two Frame flags: _card = True paints a bordered "surface" card and everything inside
      it on that colour; _line = True makes a 1px divider. Nothing else changes for other windows.

v13.3: * PORNHUB FIX: Pornhub (and some other sites) answer scripted requests with a fake "HTTP 410 Gone". yt-dlp can pose as a
      real browser, but that needs the curl_cffi library, which was missing from requirements.txt / the PyInstaller
      command. Now: requirements.txt has yt-dlp[default,curl-cffi] + curl-cffi, make_installer.bat/build.bat collect
      curl_cffi + cffi, and the site tabs retry once with every request sent as Chrome when a site refuses. If a copy has no
      curl_cffi the tab says so. Run make_installer.bat once (it notices requirements.txt changed and installs it).
    * Ctrl + mouse wheel over the home screen zooms the tiles (Ctrl + / - and Ctrl 0 too); Settings has "Menu size" and
      "Text size" sliders (text size scales every font in the app: theme.py fnt / _apply_font_scale / apply_named_fonts).
    * Main colour scheme "Custom...": any colour tints the backgrounds and becomes the accent (theme.custom_scheme_spec).
    * "Slideshow auto-creator" -> "Slideshow creator" (tool id unchanged, so saved renames/icons/order carry over).
    * Testers window: "and a special thanks to:" with Owen (about.SPECIAL_THANKS).
    * Minecraft tools > Map art tab (toolbox_app/mapart.py engine + tools/mapart_tab.py UI): Pillow does the colour
      matching, a built-in NBT writer makes .nbt structures and Sponge .schem files, flat or staircase (3D) maps, a height
      limit for staircase builds, block presets / a block checklist, dithering, live preview, materials list.
      NOT tested inside Minecraft itself - only read back with an independent NBT library.

Menu customization (all saved automatically):
  - Right-click an icon: rename it, change its picture, or reset either.
  - "Background" button (top right): choose / remove a background (picture, GIF or MP4 video).
  - Gear button (top right): dark mode, colours, start-up options, clear data, version.
  Your settings live in  %USERPROFILE%\.toolbox_config.json  and  %USERPROFILE%\.toolbox_data\

Folder layout:
  main.py                 starts the app
  build.bat               builds Toolbox.exe (for yourself)
  make_installer.bat      builds dist\Toolbox Setup.exe (the file to share); uses installer/
  publish_release.bat     uploads that installer as a GitHub release (auto-update)
  toolbox_app/
    launcher.py           main window, rename / picture / background logic
    media.py              ffmpeg helpers for video/GIF backgrounds and icons
    menu.py               icon grid, icon drawing, hover cards
    registry.py           THE LIST OF TOOLS  <- add new tools here
    theme.py              dark / light colours, colour schemes and accents
    scroll.py             scrollable frame + mouse-wheel handling
    avatars.py            Discord profile pictures for the tester list (download + cache + round icons)
    killswitch.py         kill switch client + the hidden admin window
    settings.py           the Settings window (gear button)
    system.py             start-with-Windows, tray icon, single-instance, clear data
    appicon.py            the Toolbox app icon
    about.py              version number, tester list and UPDATE_REPO
    update.py             update check / download / install (GitHub releases)
    core.py               shared helpers (BaseTool, settings)
    convert_engine.py     the conversion routes used by the File Converter
    tools/                one file per tool (r34, youtube, steam, slideshow, discord, minecraft, autoinput, converter, tempmail)

Add a new tool:
  1. Copy any file in toolbox_app/tools/ and change it (class must extend BaseTool).
  2. In toolbox_app/registry.py: import your class and add one entry to TOOLS.

v16.2: * 18+ tools are OFF by default: on a first start the setting "adult_content" is not set and counts as off. "Clear user data"
      (system.wipe_user_data) also removes that one setting, so it goes back to off. Other settings are kept as before.
      (Everyone who updates from 16.1 without having chosen anything also starts with 18+ tools hidden.)
    * The Testers picture is now the full transparent PNG supplied by the owner, stored at its display size (240 px wide) in
      testers_art.py and shown 1:1 (no re-gridding / cropping). It still floats up and down.

v17.0: * NEW TOOL "Paint" (toolbox_app/tools/paint.py = the window, toolbox_app/paint_engine.py = the engine, Pillow only).
      Like Windows Paint, plus layers and real transparency:
        - Tools: pencil, brush (size / hardness / opacity), eraser (erases to transparent), fill (tolerance, grow, all layers),
          colour picker, text (own layer), line, rectangle, rounded box, oval (outline / filled / both), box / oval / lasso /
          magic-wand selections (Shift = add, Ctrl = subtract), move (selection or whole layer), zoom (5% - 3200%, pixel grid), hand.
        - Layers: add, copy, delete, move up / down, merge down, flatten, show / hide, rename, opacity, blend modes
          (normal, multiply, screen, overlay, darken, lighten, difference).
        - Undo / redo (60 steps, memory-capped), copy / cut / paste (also from other programs), crop to selection, resize picture,
          canvas size, flip / rotate, layer rotate / scale, effects (invert, black and white, sepia, brightness, contrast, colour strength).
        - Files: open PNG, JPG, BMP, GIF, WebP, TIFF, ICO, HEIC and .ora; save PNG / WebP / ICO / GIF / TIFF with transparency,
          JPG / BMP on white, and OpenRaster (.ora) which keeps every layer (opens in Krita, GIMP, MyPaint ...).
      Shortcuts: P B E G I T L R O M W V Z H = tools, [ ] = brush size, X = swap colours, Ctrl+N/O/S/Shift+S, Ctrl+Z/Y,
      Ctrl+C/X/V, Ctrl+A/D/I, Del, Ctrl+wheel = zoom, Space or middle mouse button = scroll.


v17.5: * Usability update. NEW FILES: toolbox_app/intro.py (opening animation + jingle generated in pure Python, played with winsound),
      toolbox_app/tutorial.py ("Build a tool" window, 6 pages with code to copy/save), toolbox_app/paint_icons.py (Paint tool icons, drawn with PIL).
    * Menu: floating search (ToolGrid, persistent canvas items tagged "search"; bottom in grid view, top in list view; typing on the
      home screen or Ctrl+F focuses it). Tiles glide to their new place (menu.py _start_anim, 320 ms ease-out; whole item groups are
      moved so custom / animated pictures follow). Header has "Build a tool" and "Feedback" next to the gear.
    * Keep tools open: BaseTool.keep_alive; config menu.keep_open (list of entry ids). Launcher.clear() hides kept tools (pack_forget)
      instead of destroying them; quitting still asks about unsaved work in them. Settings > Tools has a switch per tool.
    * Desktop shortcut: system.create_desktop_shortcut (PowerShell WScript.Shell, icon saved to ~/.toolbox_shortcut_icons/) -> runs
      Toolbox with --open "<id>"; a running copy gets "open:<id>" over the single-instance port (47653).
    * Tray: system.Tray builds its menu dynamically: favorites (max 15) or the last 3 opened tools (menu.recent).
    * Settings keys: intro, intro_sound (both default on). Paint config key: pixel_lock (straight-line key, default Shift).
    * Paint: pixel art mode (hard 1-px strokes, grid forced on, zoom >= 8, warning above 64x64). PDF editor: undo/redo keep the scroll position.
    * Testers dialog: "Teto art credit: BobArt" (bottom right).

v18.0: * NEW TOOL "GIF creator" (toolbox_app/tools/gifcreator.py = the window, toolbox_app/gif_engine.py = recording + editing plan + GIF writing, Pillow only).
      - Area: RegionPicker = a dimmed screenshot of the whole desktop (all screens) to drag a box on (Esc / right click cancels, boxes under 16 px refused).
      - Recording: gif_engine.Recorder thread grabs the area with ImageGrab (include_layered_windows, all_screens) at the chosen fps; every picture
        remembers when it was taken, so a slow computer gives the right speed, not a fast GIF. The Toolbox window is minimized while recording.
        RecordingOverlay = 4 red bars OUTSIDE the area + a small bar (countdown / REC time / Stop) that also sits outside (inside the area it asks
        Windows to leave it out of captures). Esc stops (global, via pynput if installed). Memory of a recording is estimated first (warns at 600 MB, refuses at 1.5 GB).
        Mouse arrow is drawn in (Windows only, ctypes GetCursorPos). Windows display scaling: Toolbox is not DPI aware, so areas are in scaled pixels.
      - Editing: build_plan(frames, start, end, speed, max_fps, reverse, boomerang) -> [(frame, ms)] is what both the preview and the GIF use
        (times are kept in 10 ms steps without drifting, never below 20 ms). Remove frame / undo (30 steps) / reset.
      - Saving: encode_gif (one shared palette from frames spread over the clip, optional dither, size %, colours, loop), run in a thread.
        "Save to desktop" uses the real Desktop folder (SHGetFolderPathW, so OneDrive-moved desktops work) and never overwrites ("GIF <date>.gif").
    * Tutorial: last page reworded (no version / release instructions). theme.py: ttk sliders (TScale) are themed.
      scroll.py: ScrollFrame now notices when its content grows without the window changing (parts shown later no longer get cut off).
    * Config key: gifcreator (seconds, delay, fps, size, cursor, colors, loop, dither).

v18.1: * GIF creator fix: Windows display scaling. Toolbox is not DPI aware, so the dragged box (Tk) is measured in scaled units while
      ImageGrab returns real pixels. RegionPicker now measures the ratio (real screenshot size / Tk virtual root size) and the tool stores it
      as screen_scale; gif_engine.physical_bbox / physical_size convert the area for the grab, the memory estimate and the mouse pointer
      (Recorder pointer_scale). The red bars keep GAP (3 px) clear of the area.
    * GIF creator: option "Start recording as soon as I have selected the area" (config gifcreator.auto, default on): picking the area goes straight
      into the countdown without showing the Toolbox window again; dialogs (memory warnings) bring the window back first, and an unsaved
      recording is asked about BEFORE the area is picked.

v18.2: * 18+ Scraper (tools/r34.py): the built-in Rule 34 key is gone. The tool asks for the user's own user ID + API key (form above the chat,
      key hidden with *, "Get a free key" link -> KEY_URL, same idea as the Steam / Discord keys). Saved in the config as r34_user_id / r34_api_key.
      parse_credentials() splits a pasted "&api_key=...&user_id=..." line over both boxes; credentials() reads config then the optional
      R34_USER_ID / R34_API_KEY environment variables (dev only); base_params() uses them; Send is blocked with a friendly message until both exist;
      explain_reply() turns the site's "missing authentication" text into "the site did not accept your API key / user ID".

v18.3: * 18+ switch (Settings > Content): turning it ON opens settings.confirm_age() - a separate window "Age check" with the question and Yes / No
      (closing it = No; the switch jumps back off). Turning it off asks nothing.
    * Jingle: now the supplied mp3, embedded as base64 in toolbox_app/jingle_data.py (no extra file for PyInstaller). intro._play_windows() plays it
      through winmm MCI (mciSendStringW "open ... type mpegvideo", "play"). The old silence was a bug: winsound.PlaySound(SND_MEMORY|SND_ASYNC) was
      given a buffer that was freed when the thread ended; the synthesized chime is now only the fallback and its buffer is kept alive.
    * Clock (toolbox_app/clock.py): ClockLabel in the header between the version and the buttons (fills the gap, centred). Config key "clock"
      {show, seconds, h24, family, size, bold, italic, color}; Settings > Appearance > Clock. The theme leaves a label's own colour alone when it
      has `_fg_override` (theme.apply_theme_tree). Double-click opens StopwatchWindow (starts stopped, click/Space toggles, close = reset).
    * HIDDEN (deliberately NOT in release_notes.txt) - WHOLE-PROGRAM KILL SWITCH: Admin window > "Switch off the ENTIRE program" + reason, stored in
      killswitch.json under the key "*". At start-up killswitch.boot_gate() (4 s GitHub check, offline = last known state) runs before any window; if on,
      the person only gets a box "Toolbox has been switched off by the administrator." + the reason, and the program ends. A running copy that
      receives the switch shows the same box and closes (Launcher.close_for_killswitch, no unsaved-work questions). Publishing it asks for confirmation.
      ADMIN WAY IN: start `Toolbox.exe --admin` while it is switched off -> admin password prompt -> that run starts normally (and opening the admin
      window also exempts that run, so you never close your own copy). Switch it back off in the admin window and Publish. Older versions ignore the "*" key.

v19.0: * NEW TOOL "Audio splitter" (tools/audiosplit.py + audio_engine.py). Uses WASAPI loopback through PyAudioWPatch (requirements.txt: numpy,
      PyAudioWPatch; build.bat: --collect-all pyaudiowpatch): the first output's loopback twin is recorded (callback), converted
      (audio_engine.Converter: channel remap, stateful linear Resampler, volume with clipping) and written to the second output by a pump thread.
      Buffer choices Low delay / Balanced / Smooth = 60 / 140 / 300 ms; overflow drops the OLDEST chunks so the delay never builds up.
      Router(backend, source, dest) only needs loopback_of / open_capture / open_playback, so it is tested with a fake backend; PawBackend is tested
      against a stand-in for pyaudiowpatch. NOT testable in the Linux sandbox: real devices, real WASAPI loopback (when nothing plays, loopback gives no
      callbacks - handled: the meter falls back and the status says nothing is playing). Config: audiosplit {source, dest, volume, buffer}.
      Registry icon "audio" (menu._glyph_audio: two speakers facing each other).
    * Clock: ONE click opens the stopwatch. clock.ClockBox = ClockLabel + tiny hint "click me for a stopwatch"; config stopwatch_opens counts the opens
      (clock.count_open) and the hint is gone from the 2nd open on (HINT_UNTIL_OPENS).
    * Testers window (about.py): SPECIAL_THANKS gets ("BFF", "@ewugh", "852657232516743178", "glitter") above Owen (entries may carry a 4th value =
      effect). Every name is now a WaveText canvas: each letter bobs with a sine offset delayed per letter (period 1300 ms, 25 ms frames - faster than
      the Teto picture's 2600 ms / 40 ms). effect "glitter" adds twinkling little stars over the text.

v19.0.1: * hotfix: the testers' name wave (about.WaveText.PERIOD_MS) is 50% slower (1300 -> 1950 ms per cycle); frame rate and the per-letter delay are unchanged.

v19.1: * Testers' name wave reworked (about.WaveText): AMPLITUDE 3 -> 2 px, speed another 25% slower (BOB_MS 2600 per letter, was a 1950 ms cycle), and
      the wave is now a travelling single bob per letter (each letter starts LETTER_DELAY_MS = 230 after the previous one) instead of an endless sine,
      so after the last letter has finished the name rests flat for REST_MS = 500 before the next run. cycle_ms() = (letters-1)*delay + bob + rest.

v19.2: * Clock: ClockBox is no longer packed with fill="x" (was the whole gap in the header = a huge click area); it is centred in the gap and only as
      wide as the clock/hint. The clock label has a fixed width (digits of the widest text) so it doesn't jiggle, padx 4 / pady 1.
    * YT to MP3/4 (tools/youtube.py): SoundCloud links work through yt-dlp's own extractor (tracks + sets, "Paste YouTube or SoundCloud link(s)",
      registry description updated). is_soundcloud(url); resolve_link() follows on.soundcloud.com / snd.sc short links to the real page (yt-dlp
      has no extractor for the short host); MP4 chosen + SoundCloud link -> that link is saved as MP3 (log note). Artist comes from the uploader
      through ytmeta. Not testable here (sandbox can't reach soundcloud.com): the real download; the extractor match + options are tested.

v20.0: * NEW TOOL "Soundboard" (tools/soundboard.py + soundboard_engine.py). TileGrid canvas (same tile look as the main menu: click = play, star = favorite,
      right-click = play/favorite/rename/delete), search box, "Favorites only", "Stop all sounds". Library (DATA_DIR/soundboard/library.json + one 48k stereo
      16-bit wav per sound, made by ffmpeg: convert_to_wav; mono is copied to both channels via pan, ffmpeg's own upmix is -3 dB). Max 5 min per sound
      (cut and told), links over 30 min need a start/end, playlists refused. Add bar: paste a link (yt-dlp via fetch_link) or a file path / "Choose mp3 /
      file..." (several at once), optional start/end (parse_time: 83, 1:23, 1:23.5), Undo button after an add. Delete asks first.
      Audio: Mixer(backend, out, mic, monitor) writes real-time 10 ms chunks (silence when idle) to the chosen output; sounds are summed and clipped, the
      optional microphone is mixed in through a small FIFO (cap = buffer, so delay can't build up), the optional "also play on my own headphones" monitor gets
      the sounds only. Windows can't add sound to a microphone without a virtual cable: the user picks VB-Cable's "CABLE Input" as output and "CABLE Output"
      as the microphone in the other program (card explains it, "Get VB-Cable" button disabled when a cable device exists). PawBackend.inputs() added.
      Config soundboard {out, mic, monitor, monitor_on, volume, mic_volume, panel_open, fav_only}. Registry icon "soundboard" (menu._glyph_soundboard).
      NOT testable here: real devices, VB-Cable, real YouTube downloads, mic mixing latency.
    * Key presser is now a notebook: "Key presser" + "Macros" (tools/macro_panel.py, macros.py). Recording (pynput listeners, taps merged, waits >= 10 ms),
      Player releases held keys when stopped. Hotkeys F8 play/stop, F9 record (shared hotkey rules with the key presser). Config "macros".
    * Settings: new "Patch notes" page (patchnotes.py): GitHub releases list of johnkooper65-maker/Toolbox, loaded once per visit, cached offline,
      newest first, "(your version)" marker.
    * Settings > Your data: API keys card (apikeys.py): r34_user_id / r34_api_key / ggdeals_key / discord_token, masked with an eye button, "Get key"
      button only next to empty slots. First launch / after "Clear user data" (and once for existing users with an empty slot) the launcher opens the
      keys window (Launcher.ask_for_keys, 1.2 s after start; skip warns about unfilled slots; config keys_prompt_done). Clear user data wipes the keys too.

v20.1: * apikeys.KEYS entries can carry "adult": True (the two Rule 34 slots do): active_keys() / missing() / build_rows() / KeysWindow leave them out while
      "Show 18+ tools" is off, so the first-start window, the Settings > Your data list, the "slots are empty" warning and should_prompt() never show
      them. Turning the 18+ switch on (after the age question) rebuilds the Settings key list and opens a small KeysWindow(keys=adult_keys()) popup
      (Launcher.ask_for_adult_keys, only when a slot is empty; doesn't touch keys_prompt_done; Settings refreshes its rows when it closes).
      "Clear user data" already puts 18+ back to off, so the first-start window after it has no 18+ slots. Release notes deliberately don't name them.
    * Steam VS Keys is now a notebook: "Wishlist prices" (the old tool, unchanged) + "Random pick" (tools/steam_picker.py PickPanel, logic in steam_pick.py,
      both tabs share steam_var). Reel (Canvas): 40 cards of header pictures, ease-out quart over ANIM_MS, lands under a marker (winner at index 33,
      +-10 px), spark burst, then the result lines appear one by one and the achievements bar fills. Weighting modes random / less (weight =
      exp(-strength*hours/5), min 0.002) / unplayed; config steampick {mode, bias}. Never the same game twice in a row.
      Data comes from Steam's public pages (SteamSource): wishlist = IWishlistService (as the other tab), playtime = steamcommunity.com/profiles/<id>/games/?tab=all
      (data-profile-gameslist JSON, older "var rgGames" and ?xml=1 as fallbacks), achievements = .../stats/<appid>/?xml=1 with the HTML page as fallback,
      details = store appdetails, pictures = steamstatic CDN header.jpg. Anything unreadable comes back as None and the tab explains it (private game details).
      NOT testable here (sandbox and the device VM can't reach Steam): the real page formats. Tests use a fake source + hand-made samples of the formats.

v20.2: * Steam "Random pick" now draws from the LIBRARY by default (steam_pick.SOURCES, "Pick from" box, config steampick.source = library | wishlist; the
      wishlist stays as the alternative). The pool is library_pool(played): every game of the readable profile (steam.SteamSource.owned) minus names matching
      dedicated server / soundtrack / sdk / authoring tools / test server / artbook. Private game details -> no pool: LIBRARY_PRIVATE message, weighting disabled
      (wishlist mode still works then, with equal chances). Worker flow: resolve -> owned (cached with the profile text) -> pool from library, or the
      wishlist fetched once into the cache. Result: library name is the fallback when the store page is gone; price line hidden for owned games; 0-hour games
      show "Not played yet" with their "0 of N" achievements. Button "Reload wishlist" renamed "Reload profile". Version 20.1's Steam pages notes still apply.

v20.2.1: * hotfix: "Random pick" said the library was private for a public profile (the games-page format guessed in 20.1 didn't match what Steam really sends).
      steam_pick.parse_games_page now looks for the list in ANY data-* attribute (single or double quoted), in '"rgGames": [...]' / 'var rgGames = [...]'
      script text, under any key (_find_game_lists = every list of dicts with an appid, the biggest wins). SteamSource: community pages are requested with a real
      browser User-Agent / Accept-Language (BROWSER_HEADERS); tries games/?tab=all, the ?xml=1 list, then the page without tab; every attempt is noted in
      source.diag via sp.page_facts (status, length, title, marker words, data-attribute NAMES - nothing personal). New OPTIONAL key "steam_web_key"
      (apikeys.KEYS entry steam_web, "optional": True = listed but never counted as missing / never warned about): with it owned() uses
      IPlayerService/GetOwnedGames (include_appinfo, include_played_free_games; sp.parse_owned_api: empty response = private) and achievements() uses
      ISteamUserStats/GetPlayerAchievements first (sp.parse_achievements_api), pages are the fallback. A rejected key stops with its own message.
      The tab: source.explain() -> private (page says so / API empty) vs LIBRARY_UNREADABLE; unreadable shows the help box (the key row = apikeys.KeyRow
      + "Copy details" -> clipboard, source.details_text()) above the reel; the result card is only packed once there is a result.
      STILL NOT testable here: Steam itself. If it still fails on a public profile, "Copy details" shows which markers the real page has.

v20.5: * New module backup.py (no UI): export_backup(dest, include_secrets, include_sounds) / read_manifest / prepare_restore(zip) -> RestorePlan(.apply/.discard).
      A backup is a normal .zip: manifest.json {format "toolbox-backup", version 1, app_version, created, secrets, sounds, files, sound_files},
      config.json, files/data/<path below ~/.toolbox_data>. Config strings that are absolute paths are rewritten: below the data folder ->
      "toolbox-backup://data/<rel>" (and the file is added to the zip), below the user's home -> "toolbox-backup://home/<rel>" (so C:\Users\old\Downloads becomes
      the new user's Downloads), anything else stays as it is. A data-folder path to a file that is not carried is DROPPED from the config (dict entry / list item),
      e.g. a missing icon or upscaler.engine_dir. Carried: icons/ files that the config references, background_* the config references, and soundboard/ as a whole
      (library.json + sounds, not new_*.wav temp files; optional). NOT carried: engines/, avatars/, patch_notes.json, error.log, sftp_known_hosts.json, backups/.
      Top-level config keys "killswitch" and "updates" are never exported and always stay as this PC has them on import; settings.autostart / icon_refreshed
      also stay as they are here (autostart is a registry entry of this installation). settings.adult_content DOES travel.
      Secrets (apikeys.KEYS with secret=True, the whole "tempmail" section, remote.code/password/join_code) are left out when "API keys..." is unticked; importing
      such a backup leaves the keys on this PC alone (a backup WITH secrets replaces them). Import = REPLACE, not merge: the config is rebuilt from the backup.
      prepare_restore (worker thread): validates (manifest, format version <= 1, config <= 8 MB, zip-slip proof: unsafe/odd names ignored, only allowed folders,
      12 GB cap while unpacking), saves a safety copy ~/.toolbox_data/backups/before-import-<timestamp>.zip (newest 2 kept; always with keys + sounds),
      unpacks into ~/.toolbox_data/.import_xxxx. apply() (main thread, quick): launcher.release_user_data() first (closes kept tools, forgets state, plain menu so
      animated backgrounds let go of their files), then icons/ + background_* (+ soundboard/ when the backup has sounds) are moved to a trash folder, the new files
      moved in, config written atomically; any failure moves the old files back. Returns {"missing": [saved paths that don't exist on this PC]} for the message.
      Launcher: __init__'s state loading is now _load_user_state(cfg); release_user_data() (the first half of clear_user_data), reload_user_data() (re-reads the
      config, text scale, fonts, redraws the menu - no restart needed). Settings > Your data: new "Backup" card at the TOP of the page (Export... / Import...);
      export asks (keys? sounds?) then where to save (default "Toolbox backup <date>.zip"); import asks for the file, shows what is in it, asks to confirm, runs in
      a worker thread, closes Settings, reloads the menu and tells where the safety copy is. Release notes don't say anything about the hidden menu.


v21.0: * Three new modules plus two tools. NOTIFICATIONS: notify.py (setting "notifications", default OFF; Settings > Notifications page has the switch and a "Send a test
      notification" button; windows-only, the switch is disabled elsewhere). send(title, body, url, force, wait) -> (sent, problem); throttled (max 6 per minute, identical text
      within 3 s dropped), text clipped, only http(s) links. The toast is shown by a hidden PowerShell (-EncodedCommand; the title/body/url travel as a base64 JSON payload so
      nothing is ever pasted into the script; AUMID "Toolbox.App" registered under HKCU\Software\Classes\AppUserModelId; a link makes the toast click-through with
      activationType='protocol'). notify.set_backend(fn) replaces the shower for tests. Hooks: r34.py ("Download finished", neutral wording: no tool or site name), videosites.py,
      youtube.py, steam.py ("Your wishlist prices are ready (N games)"), temp mail and reminders. launcher.notifications_changed() starts/stops the mail watcher.
      TEMP MAIL: mailstate.py (config key tempmail_state {address, known, unread}) dedupes announcements between the tool and mailwatch.py (a background Watcher that polls the saved
      address every 30 s while notifications are on and an address exists; thread + queue). The first listing of an address is only the baseline. >3 new mails = one summary toast.
      The tool shows a red dot (unread.py draws it) in front of unread mails; reading one clears it. REMINDERS: reminders.py (config key "reminders": id/title/link/due/has_time/
      open_link/fired/read/created; date-only = due from the start of that day) + tools/reminders_tool.py (form, date picker, list with dots, Mark as read / all, Edit, Open link,
      Delete; the open-link choice is remembered in "reminders_ui"). reminders.Scheduler is ticked by launcher.reminder_tick (1.5 s after start, then every 15 s; reminders that came
      due while Toolbox was closed go off at start-up). It marks "fired" BEFORE announcing (never twice); more than 3 due at once = one summary toast and no tabs opened; a link is
      opened when open_link is set (otherwise it rides on the toast); with notifications off the dot still shows and links still open. Moving the date of a reminder re-arms it.
      RED DOTS ON TILES: launcher.has_badge(entry) / refresh_badges() (ids "Reminders" and "Temp Mail"; repaints the menu only when the set changed and calls external_change() on
      open tools); menu.py draws the dot at the top-right of the icon (grid) or before the star (list). root.toolbox_launcher = the launcher (tools use it).
      RPG MAKER SAVE EDITOR: rpgm.py (pure engine) + tools/rpgm_editor.py. MV = LZString compressToBase64 of the JSON (own Python port, byte-identical to lz-string, checked with node),
      MZ = base64(zlib), plain .json also opens; the format is kept on save. The JsonEx markers ("@", "@c", "@a", "@r") are never touched. Tabs: Party (gold/steps), Characters,
      Inventory (items/weapons/armor, add by id, set all to 99), Switches, Variables, All data (lazy tree, Find, edit any value). Names come from the game's data folder
      (www/data or data, found next to the save, or "Game folder..."). First save keeps "<file>.bak" and never overwrites it again; Save as... too. XP/VX/VX Ace saves (Ruby
      Marshal: .rxdata/.rvdata/.rvdata2) are NOT supported: a friendly message says so. Not tested here: real game saves from every game (only generated ones, plus node lz-string).
      SMALL: clock hint gone after ONE click (clock.HINT_UNTIL_OPENS = 1); Steam "Wishlist prices" tab has the note "Steam's web API is not the fastest, so the process takes a bit for
      big wishlists."; IDLE RAINBOW (rainbow.py + ToolGrid._rb_*): 5 s without input on the menu -> a rainbow ring around the search box for 3 s, pause 5 s, repeat until input.
      Input = key, click, wheel or real pointer movement (3 px, so Windows' repeated motion events don't count). Never while a dialog has the focus, the window is hidden/minimized,
      or the search box is focused/has text (the 5 s then start again). Icons "bell" and "gamepad" added. Release notes don't say anything about the hidden menu or the adult tool.
      NOT testable here: real Windows toasts (backend replaced in tests), real Steam, the real mail.tm service (fake client in tests).

v21.1: * Multi-select on the menu. menu.ToolGrid.selected: a set of entry keys toggled by Ctrl+click (_ctrl_held() checks
      event.state, with the Windows AltGr quirk already used elsewhere in the code); a 3px accent-colored rectangle is drawn
      around each selected tile in _redraw (grid and list layout both use the same (x, y, tile_w, tile_h) the tile's own
      rect uses). A plain click or a click on empty canvas clears the selection; so does Escape (bound on the toplevel,
      cleaned up in destroy() the same way the rainbow's bindings are). Right-click on a tile that is NOT part of a 2+
      selection resets the selection and opens the normal single-tool menu (unchanged); right-click on a tile that IS part
      of a 2+ selection opens launcher.selection_context_menu(entries, x, y) instead: Add to favorites / Remove from
      favorites (always forces all selected into that state, not a toggle) / Hide these apps / Create desktop shortcuts,
      implemented as bulk_favorite/bulk_hide/bulk_shortcuts (reuse toggle_favorite/hide_entry/create_shortcut's own logic,
      one call per selected tool; bulk_shortcuts reports a mixed result by name if any single shortcut failed). The
      Control-Button-1 binding that used to double as a macOS right-click emulation on the grid was dropped (the app is
      Windows-only; Button-3 still opens the single/bulk context menu). Selection is kept by entry id, so it survives a
      grid/list layout toggle and a redraw, and is pruned automatically if a selected tool is hidden from elsewhere.

v22.0: TOOLTIP DELAY checked: TOOLTIP_DELAY_MS in menu.py was already 700ms, so no code change was needed for that part
      of the request.
      MP3 PLAYER: new mp3_engine.py (decode-via-ffmpeg-to-48kHz-stereo-wav + stream through audio_engine.PawBackend,
      the same approach the soundboard uses) + tools/mp3player.py. Library (DATA_DIR/mp3player/library.json) holds
      tracks (tags/duration/art read via mutagen, falling back to filename + an ffmpeg duration probe when a file is
      untagged), folders and albums; missing files are dropped on load. Sorting: imported folder (default), date added,
      title, artist, album. Cover art: embedded ID3 APIC / FLAC+OGG picture / MP4 "covr" extracted to a per-track cache
      file; a rounded placeholder tile with a music-note glyph is drawn for tracks with none (same technique as the
      soundboard's colour tiles). The track grid (TrackGrid) is a canvas, not a ttk.Treeview, so its tile size isn't
      affected by the app's global Treeview rowheight sync. PlaylistController drives shuffle/repeat(off/all/one)/
      skip/rewind: clicking a track while NOT shuffled just points the existing order at that track (so Previous/Next
      keep stepping through the list in order); while shuffled it's moved to the front and the rest trails behind it.
      Repeat-one only replays on a natural end (the track finishing on its own), never on a manual skip. The "keep
      playing in background" behaviour needed no new code: it's the existing BaseTool.keep_alive / go_back() mechanism
      (already used by the soundboard) and applies to any tool, MP3 Player included. New "headphones" icon glyph.
      EMUTOOL: new emu_engine.py + tools/emutool.py. KNOWN_EMULATORS presets (Yuzu, Dolphin, VisualBoyAdvance, melonDS,
      Snes9x) carry their usual rom extensions and any launch flags they need to boot straight into a game (only
      Dolphin needs one: "-b -e"); adding a custom ("Other") emulator just asks for a name and which file types its
      games use. Library (DATA_DIR/emutool/library.json) holds each configured emulator (program path/launch args/
      extensions) and its games (imported by scanning a folder for matching extensions, or added one file at a time);
      removing an emulator drops its games too, and a game whose file no longer exists is dropped on load. Launching
      is a plain subprocess.Popen of "<exe> <launch args> <rom path>" - no sandboxing or per-emulator special-casing
      beyond the launch-args string. Reuses the existing "gamepad" icon (new colour) rather than adding a new glyph,
      per the icon-reuse convention already used elsewhere (RPGM saves also uses "gamepad").
      TESTING NOTE for anything that plays audio through a fake backend: the fake output Handle.write() must sleep
      about one chunk's worth of real time (FRAMES_PER_CHUNK/RATE, ~10ms) to mimic real PyAudio's blocking write() -
      otherwise a short test clip "finishes" in milliseconds and races through an entire playlist before assertions
      can observe mid-playback state. Also: a module-level dialog helper imported with "from X import Y" must be
      monkeypatched on the importing module (Y, not X.Y), or the test calls the real (blocking) dialog instead.

v22.1: MP3 PLAYER FREEZE FIX: TrackGrid used to draw every song's tile (and generate its cover-art/placeholder
      image) on every relayout, so a library of thousands of songs froze the UI for however long that took.
      Fixed by splitting relayout() into cheap geometry-only layout (stored in self._layout, one (track,x,y)
      per song - no drawing) and a new _render_visible(), which draws only the tiles whose y-range intersects
      the current viewport (+ a one-row buffer). relayout() now calls _render_visible() once after computing
      geometry, and the canvas's own -yscrollcommand is always wired to _on_scroll() (never only when a
      scrollbar happens to be attached), so every way the view can move - the mouse wheel, dragging the new
      ttk.Scrollbar, or yview_moveto()/yview_scroll() from code - re-renders the newly visible window.
      Cached PhotoImages (keyed by (path, size)) are kept across scrolls so re-entering a tile's viewport
      doesn't regenerate its image. A real ttk.Scrollbar was also added next to the grid (attach_scrollbar()),
      since the mouse wheel alone doesn't help on a library long enough to need this fix in the first place.
      Also fixed in passing: the hover-highlight outline color "#ffffff33" (8-digit alpha hex) isn't a color
      Tk understands, so hovering a tile silently threw inside itemconfigure() and skipped the highlight;
      changed to a plain "#9aa0a6".
      EMUTOOL REWRITE: the flat ttk.Treeview game list became a GameGrid canvas - the same virtualization
      approach as above (geometry in self._layout, only on-screen tiles drawn, real ttk.Scrollbar), extended
      to support labeled SECTIONS (one per emulator: "<label> Games: N found (<size>)", matching a typical
      game-library manager's look) so "All games" can show every emulator's games at once, each under its
      own header, while picking one emulator in the sidebar narrows the grid to just that section. Each tile
      has three clickable zones at the bottom (hit-tested by canvas position, same technique as the existing
      _hit() patterns elsewhere) - Info (shows a plain messagebox: emulator / size / path), Launch, and
      Delete (confirms, then Library.remove_game - never touches the file on disk) - plus clicking the
      artwork launches directly, and right-click still gives the same three actions in a themed_menu.
      COVER ART (emu_engine.py): gc_wii_game_id(path) reads the 6-char ASCII id a raw, uncompressed
      GameCube/Wii disc (.iso/.gcm only - compressed/wrapped formats like .rvz/.wbfs/.ciso/.wad aren't
      parsed) starts with; fetch_cover_art(id, console) downloads that game's box art from GameTDB
      (art.gametdb.com, the same public database most Wii/GameCube game-library managers use) via plain
      urllib (no new dependency) and caches it under DATA_DIR/emutool/art/<id>.png so it's ever fetched once;
      it takes an injectable `opener` for tests and never raises - any failure (no internet, no art for that
      id, a timeout) just means no art, never a crash. Fetching happens in a background thread kicked off
      from EmuTool._resolve_art() the first time an uncached tile is drawn (never eagerly for the whole
      library - only for what's actually on screen, same spirit as the rendering fix above); EmuTool.post()s
      "art_ready" back to the main thread when done, and handle_message calls grid_widget.invalidate_photos()
      to drop the cached placeholder and redraw with the real art. nds_icon(path) instead needs no network at
      all: every Nintendo DS cartridge embeds its own 32x32, 4bpp, 16-color icon in its header (documented,
      well-known format) at the offset given by header bytes 0x68-0x6C; decoded by hand (tile layout + RGB555
      palette) into a PIL image, nearest-neighbor-scaled so the pixel art stays crisp. Every other console
      (Yuzu/Switch, VBA/GBA, Snes9x/SNES, any custom emulator) gets a drawn placeholder tile (same rounded-
      tile-plus-glyph technique as the MP3 player's note placeholder, just a cartridge glyph instead) - real
      Switch/GBA/SNES cover art would need either a network art source with no simple id-from-file trick
      (Switch) or extracting cart-internal data that doesn't include a picture at all (GBA/SNES headers are
      text-only), so those were intentionally left out of scope rather than half-implemented.
      MULTI-TRACK DISCS: a disc dumped as one file per CD track ("Air Combat (Europe) (Track 01)" through
      "...(Track 28)", the PS1-era convention) used to show as one tile per track file. emu_engine.group_tracks()
      (called from Library.add_folder, after scan_folder) detects the "(Track NN)" filename suffix, groups
      same-folder same-base files together, and collapses each group into ONE entry: if a sibling .cue/.ccd/
      .toc/.m3u exists next to the tracks (even if the user's emulator extension list doesn't include it),
      that's used as the launch file (it's the thing that actually tells the emulator how the tracks fit
      together) and its own would-be standalone passthrough entry is folded into the group instead of
      double-counted; with no such sibling, the lowest-numbered track is used as a fallback launch file. The
      reported size is always the sum of every file in the group (so "4.85 GiB" means the whole disc, not
      just a 200-byte .cue). Games also now carry a stored "size" field (set once at add time, carried
      forward on reload) so the UI never has to re-stat thousands of files just to show a total.

v23.0: DICE & COIN (toolbox_app/dice_engine.py + tools/dicetool.py). dice_engine is pure logic with an injectable
      `rng` (default secrets.SystemRandom): parse_notation("2d6+3") -> (count, sides, modifier) with one DiceError
      message for anything unusable, roll()/RollResult (breakdown + summary text; advantage/disadvantage only
      for a single die: two dice are rolled, one is marked `dropped`), flip()/coin_summary(), a capped History,
      pip_positions() for d6 faces. DiceTool is a two-tab notebook (TABS = dice / coin, registered with
      register_tabs so the kill switch can switch a tab off). The roll is decided FIRST and then animated
      (FRAME_DELAYS tumble, coins squash with cos() and end on their real face: the number of half-turns is
      chosen so its parity matches the result); the history entry and totals are written when the animation
      ends, `busy` blocks double clicks, and every after() callback checks `alive`. Tests set
      DiceTool.animate = False / DiceTool.rng for instant, deterministic results.
      ICONS (menu.py, paint_icons.py): paint = palette + a brush built from three polygons placed along an axis by
      _brush_points() (bristles dipped in the tile's dark colour, ferrule, tapered handle, each with a thin rim so
      it reads over the white palette). Eyedropper (_picker) is drawn upright in the middle of the 32-unit grid
      and then rotated -45 degrees, so every part stays inside the picture (the old one ran into the edge and
      looked cut off at 26 px). YT music beam now spans exactly from the left stem to the right stem. SFTP:
      three slim 0.34 x 0.13 units and two equal arrows (same size, aligned). Gamepad: the d-pad is ONE 12-vertex
      polygon around one centre with four equal arms (the old one was two rectangles of different lengths
      centred 0.01 apart), mirrored against the buttons. test_v23_icons.py measures the pixels (bounding boxes,
      symmetry, connected pieces) rather than trusting the eye. New glyphs: dice, coin.
      DELETE KEY: core.bind_delete(widget, command) binds <Delete> on that one widget only (so text boxes keep
      deleting letters); core.focus_when_idle(canvas) hands a tile grid the keyboard focus when the pointer
      enters it unless a text box has focus. The three tile grids (MP3 TrackGrid, EmuTool GameGrid, Soundboard
      TileGrid) gained `selected` (set by left or right click, drawn as a light ring) and `on_delete`; Delete acts
      on the tile under the pointer, else on the selected one. MP3: in an album it only takes the song out of the
      album, in All songs it asks and removes it from the library. Lists: reminders, temp mail, slideshow,
      macros, album/folder lists, emulator/folder lists, saved SFTP servers (a read-only combobox, with a
      confirmation), GIF frame (canvas).
      KEEP OPEN DEFAULT: launcher.DEFAULT_KEEP_OPEN = ("Reminders",), applied once through
      custom["keep_open_seen"] by apply_keep_open_defaults() (at start-up, after a settings import and after
      clearing the data), so switching it off later sticks. Existing users get it once too.
      GREEN DOT: ToolGrid records each running tile's dot box in _dot_rects while drawing; _on_motion checks the
      pointer against it (4 px generous) and schedules the note (menu.RUNNING_TIP_TITLE / _HINT) through the
      normal HoverTip (same 0.7 s delay), switching back to the tool's own description when the pointer leaves
      the dot. Launcher.close_background(*entries) -> drop_kept(ask=True) (a tool with unsaved work still asks),
      'keep open' stays on, so it simply starts again next time. Offered in the single and the multi-select
      right-click menus only while something is running.
      TABS AS TOOLS (optional, Settings > Content, system setting "tabs_separate", off by default):
      registry.TAB_ENTRIES describes each tab (name, icon, colours, description); the 18+ tool's tabs come from
      videosites.SITES. expand_tab_entries(TOOLS) replaces every tabbed tool by one entry per tab with id
      "<tool id>::<tab id>" (the same key the kill switch already uses for one tab), `parent` and `tab`.
      Launcher.tool_entries() is what the menu, search, order, hide and open_by_id use (all_tools() stays the
      plain list for the admin window). BaseTool.show_only_tab() hides the other notebook tabs (apply_locks and
      _tab_changed respect it). Kill switch: a tab entry is disabled when its tool is, or the tab itself is; a tab
      tile sits where its tool was in the saved order; hiding a tool hides its tab tiles; turning the setting
      off closes tools that only had a tab tile running, and a shortcut to a tab id still opens the whole tool.

v23.1: POLISH + OPTIMISATION.
      TEXT FIT: menu.fit_text(text, font, width) cuts a label to "Name ..." (CUT_MARK) and memoises results
      (_FIT_CACHE, _LINE_H) because Font.measure is slow; ToolGrid._redraw records cut names in _cut and
      hovering a tile calls _expand (a full-name overlay, like Explorer), _collapse on leave/redraw/scroll.
      SHIFT+DRAG REORDER: ToolGrid._drag_start/_drag_motion/_drag_release (+ _drop_marker, _drag_loop for edge
      scrolling, _reordered_ids, drag_cancel on Esc) move a tile or a whole selection; the new order goes through
      the same save path as ReorderDialog. REORDER_SHORTCUT / REORDER_TIP are shown in the dialog, the hint line
      and a WidgetTip on the Reorder button.
      RAINBOW: rainbow.py got EXPAND, ring_grow, reach, ease, spin_at; ToolGrid._rb_input/_rb_tick/_rb_paint
      grow the bar from behind the search box and RETRACT_S eases it back.
      TUTORIAL: last page has a Feedback button (opens the normal feedback window).
      RGB MODE: rgbmode.py (RGB = "rgb", hue_at, accent_color, clock_color; hue quantised to STEPS so
      theme.build_palette's per-accent cache stays small). Launcher.live_accent / rgb_sync / _rgb_tick (RGB_TICK_MS)
      repaint with theme.refresh_accent (cheap, accent only) instead of apply_theme_tree. clock.py has its own
      _rgb_loop. Settings: RgbSwatch (last swatch in each row).
      RANDOM BACKGROUND: pictures.py (Windows known-folder API for the Pictures library, falls back to
      ~/Pictures; list_pictures skips cloud-only files; pick_random). Launcher.random_background + the
      "Surprise me" background menu entry. store_background/store_custom_icon use time.time_ns() so a new
      file never collides with the one being replaced (delete guard: old != stored).
      NO FREEZE: BaseTool.background(work, done, discard) = worker thread + 25 ms UI poll; soundboard
      refresh_devices / mixer start (generation counter _gen, queued click _pending_play) and audiosplit device
      loading (_set_loading/_loaded) use it. soundboard_engine.Library.load uses os.scandir.
      LAZY LIBRARIES: core.lazy_import(name, required=False) returns None when missing, otherwise a LazyModule
      proxy that imports on first attribute access (keeps `is None` checks). Used for yt_dlp (core), pymupdf
      (pdf_engine), paramiko (sftp_engine; _AskPolicy is now a factory that builds its class on first use) and
      mcstatus (tools/minecraft: _LazyAttr JavaServer/BedrockServer + mcstatus_ready()). core.warm_up() imports
      them on a daemon thread WARM_UP_MS after start. build.bat already uses --collect-all/--collect-submodules
      for all four, so the dynamic imports are bundled. Re-run build.bat for the exe.

v23.2: DUCKSTATION, ALBUM TRACK ORDER, STEAM PICKER, LIVE REORDER.
      EMUTOOL: KNOWN_EMULATORS["duckstation"] (args "-batch --", exts .cue .chd .pbp .m3u .iso .img .ecm .mds).
      PS1 art (emu_engine): is_ps1_emulator(eid, emulator) decides by name; ps1_serial(path) reads SYSTEM.CNF
      from the disc (disc_serial: ISO9660 with 2048-byte or raw 2352-byte sectors, follows .cue / .m3u to the
      first disc file; PS2 discs use BOOT2 and are ignored), else a serial written in the file name. Key =
      serial or "ps1_<title>". emutool._ps1_cover: DuckStation's own covers folder first (duckstation_cover:
      portable folder, Documents\DuckStation, AppData\Local\DuckStation), then the cache, else a background
      fetch_ps1_cover (psx-covers by serial, libretro thumbnails by title; a game neither has is remembered in
      art/_missing.json for a week; being offline is not remembered). .chd/.pbp can't be read without a CHD
      decoder, so they go by file name.
      MP3: read_tags() returns track / disc (tag_number: "3/12" -> 3); all_tracks("album") sorts by
      (album, has number first, disc, track, title). Old libraries lack "numbered": Library.missing_numbers() /
      fill_numbers() run once through BaseTool.background when the player opens.
      STEAM PICKER: PickPanel.library_btn (steam://nav/games/details/<id>, or steam://store/<id> for a game you
      don't own), launch_btn (steam://rungameid/<id>, owned games only; PickPanel.owns(res)), both via
      PickPanel.steam_opener = open_in_steam (os.startfile; OSError -> "Is Steam installed?"). "Exclude free
      games" (free_var, saved as exclude_free): _job checks the winner's store details and redraws while
      is_free (known_free is remembered, MAX_FREE_SKIPS tries); a page that can't be read keeps the game.
      LIVE REORDER (menu.ToolGrid): the held tile leaves the flow. _drag_goals() gives every other tile of the
      group its target place (slot None = just picked up: they close up; slot = the place whose middle is
      nearest the pointer, once the pointer left its own place); _drag_loop (DRAG_TICK_MS) eases each tile
      toward its goal (_drag_step, GLIDE_TAU, positions kept in _disp so the redraw after a drop or Esc glides on
      from where everything is), wiggles the held icon (_drag_prepare_wiggle pre-renders WIGGLE_FRAMES rotated
      pictures; letters use the text item's angle) and scrolls at the edges. The old drop bar is gone.
      DISC GROUPING (also v23.2): emu_engine.cue_files(cue) lists the files a .cue names; group_tracks() lets a .cue
      own the files it lists (any names; single .bin + .cue = one game; its size counts them), then groups
      "(Track NN)" / "[Track NN]" names per folder, and the looser "Name - Track NN" / "Name_Track_NN" spellings
      only when two or more files share the name (LOOSE_TRACK_RE). Library.add_files() groups what "+ Add files"
      picked; Library.regroup() folds libraries saved one-file-per-track by older versions, once
      (library.json "grouped" = GROUP_VERSION).

v23.3: EMUTOOL FREEZE FIX, CLEAR SETTINGS, SEARCH, MP3 MULTISELECT, MULTI-DRAG, RETROACHIEVEMENTS, LIST/ZOOM,
      FAVORITES, DELETE FROM TOOLBOX/PC, FX.
      EMUTOOL FREEZE: nothing in EmuTool touches the disk or network on the UI thread any more.
      EmuTool.library_factory builds Library(defer=True): load() keeps the saved entries as they are (no is_file,
      no size, no regroup) and sets needs_maintenance; EmuTool._start_maintenance runs Library.maintenance_plan()
      through BaseTool.background (missing files, sizes, and _regroup_plan() = group_tracks per emulator, none of it
      changes the library) and Library.apply_maintenance(plan) applies it on the UI thread and saves. regroup() is
      still there (= _apply_regroup(_regroup_plan())) for non-deferred libraries. PS1 covers: _ps1_cover only reads
      the _ps1_info cache; unseen games are queued for PS1_WORKERS (3) daemon threads (_ps1_worker / _ps1_job:
      ps1_art_key, DuckStation covers folder, cache, download), which post art_ready; handle_message coalesces a
      burst of them into one redraw (_art_refresh, 150 ms). A disc that raises gets {"file": None}.
      CLEAR SETTINGS: registry.TOOL_SETTINGS maps a tool id to the config keys it saves (settings_keys(entry)); keys
      and tokens (apikeys.KEYS) and data (reminders, libraries) are left out on purpose. core.delete_config_keys().
      Launcher.saved_settings_of(entry) / clear_tool_settings(entry) ("ok" / "cancelled" / "open"; a kept tool is
      closed first through drop_kept). Settings > Tools: _switch_row(extra=...) puts a "Clear settings" button
      (disabled "Nothing saved" when no key is present) in every row. ADD A NEW TOOL'S KEYS TO TOOL_SETTINGS.
      SEARCH: core.search_match(query, *texts) (every word, any order, ignoring case and accents). MP3:
      Mp3PlayerTool.search_var, view_tracks() (the open view) and current_tracks() (view + search; it is what gets
      queued). EmuTool: search_var, _section_for / _sections_for_view (sections with no match are dropped). Ctrl+F is
      bound on the grid and the search box.
      MP3 MULTISELECT: TrackGrid.chosen (set) next to selected (the last clicked); Ctrl+click toggles without
      playing, Ctrl+A takes everything in items, Esc clears; on_menu_many / on_delete_many; Mp3PlayerTool
      _tracks_menu / _delete_tracks / play_selection; Library.remove_tracks / album_remove_many (one save).
      MENU MULTI-DRAG (menu.ToolGrid): _drag["moving"] = the Ctrl-selected tiles of the held tile's group (or just
      the held tile). _drag_goals gives the others a gap len(moving) wide at `slot` (= the block's first place, the
      held tile lands on the place under the pointer: best - index of the held one, clamped to the group) and the
      carried ones a stacked goal behind the held tile (STACK_OFFSET); _drag_stack raises/hides their labels and
      draws the count badge (tag dragbadge). _reordered_ids(i, j, lo, hi, moving) puts the carried block (in its
      old order) at j; an unchanged order is just redrawn.
      RETROACHIEVEMENTS: ra_engine (API_GetUserSummary + API_GetUserCompletionProgress, Web API key `y`, target user
      `u`; clean_user accepts profile links; RAError carries messages for the person; fetch_profile -> summary +
      games + totals; snapshot / changes_since for "new since last time"; fetch_image caches pictures in
      DATA_DIR/emutool/ra). tools/ra_tab.RetroAchievementsTab lives in EmuTool's notebook (EmuTool.TABS =
      games, ra); EmuTool.ra_fetch / ra_image are the injectable class attributes. The key is saved as top-level
      "ra_api_key", the rest under "emutool" (ra_user, ra_auto, ra_filter, ra_snap). Nothing is requested until
      the tab is first shown (_tab_shown -> first_visit) or Look up is pressed.
      LIST + ZOOM: TrackGrid / GameGrid have listing, zoom (ZOOM_MIN..MAX, Ctrl+wheel / Button-4/5, returns "break"),
      set_zoom / set_listing, on_zoom; list mode = one wide row per item (_draw_row, ROW_H, row button zones in
      GameGrid._hit). Both tools keep "layout"/"zoom" (EmuTool also "favs_only") in their config entry ("mp3player",
      "emutool" - the RA tab shares that one, so always read-modify-write via EmuTool._cfg_save).
      FAVORITES: Library.set_favorite / is_favorite (library.json game["favorite"], kept by load()); games_for sorts
      them first; GameGrid.is_favorite draws the star; EmuTool.favs_only filters in _section_for.
      EMUTOOL MULTISELECT: GameGrid.chosen / selected_paths / on_menu_many / on_delete_many (same as TrackGrid).
      DELETE: core.fs_delete(paths) -> (deleted, failed) (Windows: SHFileOperationW with FOF_ALLOWUNDO = Recycle Bin,
      then os.remove if that fails; other systems os.remove) and core.confirm_pc_delete(parent, what, count_files)
      (two askyesno, default No). MP3: delete_from_toolbox / delete_from_pc; EmuTool: same names, game files from
      Library.game_files(path) (.cue + what it lists, .m3u entries, "(Track NN)" siblings).
      NAME ON COVER-LESS TILES: emutool.display_title(title) drops a disc extension and a trailing "(Track NN)" only;
      _placeholder_game_art(size, color, title) draws it wrapped in the largest font that fits.
      FX (fx.py, PIL ImageGrab; fx.ENABLED switches it off; any failure = no animation, the change still happens):
      fade_change(widget, change, bg) for grid<->list (menu, MP3, EmuTool); slide(parent, region, before, after,
      direction) for tabs: BaseTool._tab_click -> _remember_tab_look (grabs the leaving page, before the notebook
      switches) and _tab_changed -> _start_tab_slide. Both are skipped when only_tab is set.
      HOVER LIFT (menu.ToolGrid): _lift {index: dy/goal/shadow}, _lift_set, _lift_tick (15 ms), LIFT_PX,
      _shadow_image (cached blurred rounded rect), dropped on drag start and in _redraw.

v23.4: SMOOTH FX, 50 DICE, COIN LETTER.
      FX (fx.py rewritten): the rule is "veil first, change under it, animate after". fade_change(widget, change,
      bg): Windows/macOS (fx.OVERLAY) = a borderless see-through Toplevel over the widget whose -alpha is animated
      (0 -> 1, change() + widget.update() while it is opaque, 1 -> 0): no screen photographs at all, the new look is
      the live widget. _make_passive (Windows): WS_EX_NOACTIVATE|TRANSPARENT|LAYERED so the veil never takes focus
      and clicks fall through. Elsewhere _fade_label: a child Label with the old picture blended to the background,
      change() under it. Everything is time based (_animate), eased. A _Effect per widget (widget._fx) holds the
      timer + veils; cancelling one that has not made its change yet makes the change at once (change() always runs).
      Tab slide: BaseTool._remember_tab_look (before the notebook switches) -> fx.slide_start(nb, region, direction)
      photographs the leaving page and puts the veil up (kind "window": Toplevel kept out of screen photographs with
      SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) so the page underneath can be photographed while the veil is
      still up; else kind "label": a child Label). _tab_changed -> _start_tab_slide -> fx.slide_run(tok): nb.update()
      paints the new page under the veil; window veil: photograph it and push (one 2w-wide canvas image, animated
      with xview_moveto = no per-frame PIL work); if that picture is missing or equal to the old one, the veil
      fades (alpha) instead; label veil: the old page slides out of the notebook (clipped by it). A veil whose page
      never changes (refused click) removes itself after VEIL_WAIT_MS; locked tab -> slide_cancel. Tests can set
      fx.OVERLAY / fx.FORCE_WINDOW_VEIL / fx.ENABLED_LABEL_ONLY.
      DICE: dice_engine.MAX_DICE = 50 (coins stay 20). dicetool._FaceCanvas scrolls (set_content(bottom) sets the
      scrollregion, scroll_by for the shared wheel handler, a ttk scrollbar that shows only when needed).
      COIN: _draw_letter builds the H (3 rectangles) / T (2) from shapes, as wide as the coin (scale), so it can't
      stay full size while the coin is thin; _spin_coins is time based (COIN_FLIP_SECONDS) at 16 ms.

v23.5: TAB SLIDE REMOVED. BaseTool._remember_tab_look / _start_tab_slide and fx.slide_start / slide_run / slide_cancel
      (and the capture-exclusion helpers) are gone; _tab_changed only steps out of switched-off tabs again. The
      grid/list fade (fx.fade_change, v23.4), 50 dice and the coin letter are unchanged.

v24: MALWARE CHECKER, MP4/GIF COMPRESSION, MOVABLE SEARCH BAR.
      MALWARE CHECKER (tools/malwarechecker.py, malware_engine.py). scan_file(path, defender=, vt_key=, deep_zip=)
      returns one dict per file (verdict clean/caution/suspicious/malicious/error, findings with points, notes).
      Layers: (1) Windows Defender: MpCmdRun.exe -Scan -ScanType 3 -File <path> -DisableRemediation (report only;
      exit code 2 / "Threat :" lines = threat); (2) VirusTotal v3 GET /files/<sha256> with the user's key
      (apikeys id "virustotal", optional), spaced by VtLimiter (free key = 4/minute), harmless file types skipped
      unless something else looked odd; (3) built-in heuristics (analyse_bytes): EICAR (built from pieces so this
      source is never flagged), name tricks (RTL override, double extension), PE reader (parse_pe: sections, imports,
      packers, entropy, API groups, strong strings), scripts (regex table), OOXML/OLE macros, PDF actions, LNK,
      ZIP (names, encrypted members, members opened up to 2 levels, zip-bomb guard). Heuristics add points; 25 =
      caution, 60 = suspicious; only Defender / VirusTotal / EICAR can say malicious. A valid Authenticode signature
      (Windows, PowerShell Get-AuthenticodeSignature) halves the "looks odd" points. Never changes the scanned file.
      COMPRESS (compress_engine.py): compress_gif (Pillow decode/encode, shared palette, transparent disposal 1/2 tried,
      accepted only if _gif_timeline equals the original), compress_video (ffmpeg stream copy, verified with
      -f streamhash; optional libx264 re-encode flagged not bit-exact), compress_media; "GIFs and MP4s" mode in
      compress_tab.
      SEARCH BAR (menu.ToolGrid._sb*): hide switch (custom["search_visible"]), eight anchors (custom["search_anchor"],
      Shift+drag with live markers), rooms reserved so tiles are pushed aside (_sb_rooms), left/right anchors collapse
      to a magnifier button that expands on click; time-based tweens (SB_ANIM_S) with the idle rainbow ring.

v25: TWELVE NEW TOOLS, EMUTOOL COVERS/PCSX2, QUICK SWAP, UNINSTALL QUESTIONS.
      Every tool has an engine module (no Tk, tested alone) and a tool module; Windows-only calls sit behind small
      backend classes that tests replace (fake registry, fake display, fake desktop, fake camera, fake web).
      ASCII (ascii_engine, tools/asciiart): render in a thread with a token; charsets, colour tags, txt/html/png save.
      SPEED TEST (speedtest_engine, tools/speedtest): run_ookla (speedtest-cli module) -> run_cloudflare fallback with
      a note; Canvas gauge; history of 30 in config "speedtest".
      URL SHORTENER (shorten_engine, tools/urlshortener): spoo.me POST /api/v1/shorten (long_url, alias, max_clicks,
      expire_after), is.gd/v.gd GET fallback providers; expiry presets; history with "Remove expired".
      DISPLAY MANAGER (display_engine, tools/displaymanager): EnumDisplaySettingsW / ChangeDisplaySettingsExW (DEVMODEW
      is 220 bytes, asserted), CDS_TEST first, temporary change, 15 s confirm dialog that reverts; favourites.
      REGISTRY EXPLORER (registry_engine, tools/regexplorer): WinBackend (winreg) / MemoryBackend, Changer with an
      undo journal (value, key and delkey steps with snapshots), protected_key() blocks the dangerous roots, 16 HKCU
      QUICK_FIXES, UTF-16 .reg export, QuickAccess (favourites, frequent, recent).
      NETWORK TOOLS (net_engine, tools/nettools): psutil connections with a netstat fallback, ping sweep + arp -a +
      reverse DNS for devices; close-program refuses critical processes and re-checks the PID.
      EXPLORER TOOLS (unlock_engine, filesearch_engine, lock_engine, tools/explorertools): Restart Manager
      (rstrtmgr, RM_PROCESS_INFO is 668 bytes) for lockers, taskkill [/F]; search by name/ext/size/date/contents
      (UTF-8/16, optional Office/PDF text); .tbxlock = "TBXLOCK1" + scrypt (N=2^15) + AES-256-GCM chunks with the
      header, chunk number and a last-chunk flag as AAD; folders are a PAX tar stream, extracted to a .tbxtmp-* folder
      with strict member checks, then renamed; the original only goes to the Recycle Bin after the copy is verified.
      WEBCAM / QR (camera_engine, qr_engine, tools/camera_panel, webcamtool, qrscanner): cameras are listed and read
      through the bundled ffmpeg (dshow, rawvideo pipe, scaled to 640x480); the camera is only opened when the person
      presses Turn camera on, and a pending start is cancelled if they turn it off again. 31 numpy/PIL filters (lookup
      maps are cached per size). QR/barcodes with zxing-cpp, retried on easier versions of the picture.
      SILLY (silly_engine, tools/silly): fireplace media = CC0 Wikimedia Commons video + OpenGameArt crackle,
      downloaded once to ~/.toolbox_data/silly/fire (ffmpeg loops the video); snow and confetti draw on see-through
      click-through overlay windows; the earthquake moves the window (or the content when maximised) and, if asked,
      the desktop icons through the desktop SysListView32 (original places saved first, restore button, never
      overwritten by a second shuffle; v33: silly_engine.batch(desk) switches the list's repainting and grid snapping off while
      all icons are moved, SillyTool.icon_lock serialises movers, QuakeApp.locked() blocks Back / menu / other tools through
      Launcher.leave_refused (limit DURATION + LOCK_LIMIT, never a softlock), QuakeApp.leave_failsafe() restores on close, and
      a desktop_icons.json.quake marker makes recover_quake() restore at the next start; test_v33_quake); facts come from public fact sites and are cached in facts.json (nothing is
      written by hand); fake update = one window per screen, Esc three times (or Alt+F4) ends it.
      requirements.txt: + speedtest-cli, psutil, zxing-cpp (build.bat / make_installer.bat collect zxingcpp).

v31.0: COMMAND PALETTE, JOB QUEUE EVERYWHERE, WORKFLOW EXTRAS, OCR, PAINT SPRITES + ANIMATION, INSTALLER FOR ALL USERS. (Remote Desktop and the file-server private link were removed again: the remote_*.py files, upnp.py and tools/remote.py are gone.)
      palette.py (Ctrl+K): build_rows() joins tools, tab entries (registry.expand_tab_entries), Settings pages (settings_search), recent files and
      jobs; Enter opens, an extra last row searches the settings. timejump.py: click a time in any video / MP3 player (Jump to time box).
      jobs_schedule.py: ScheduleBox ("Start at", 03:00 / 3am / 9:30 pm) queues a job for later; the SFTP/file-server, MP3 index and contact-sheet
      workers now use BaseTool.start_job. workflow_engine / workflow_cli / tools/workflow: blocks for the converter, compressor, upscaler, contact
      sheet and Decryptor, folder-watch and Scheduler triggers. ocr_engine / ocr_tab (tab of the PDF editor): Windows OCR or Tesseract, screen-area grab;
      codeview.py: QR/barcode contents in Paint, text editors and the gallery. paint_sprites.py / paint_anim.py (tabs of Paint): sprite sheet
      cutting + atlas export, frame-by-frame animation with a 50% guide, layers (still layers repeat in every frame) and preview.
      games_engine + tools/silly_games: typing test, Pong, Minesweeper. cad_engine + model_engine + modelview: WASD fly mode, inverted drag, CAD
      files. fileserver_tab + shareopen: a toolbox:// link opens the share in the app (local network only).
      voice_engine / voicegrid / voicepage: preset + saved voice grid. tools/contactsheet_tab: the video contact sheet as a tab of the
      Slideshow creator. pagedl.py: the tray downloader finds the playing page (Windows media session + browser address / history / tabs).
      i18n.py: system language default; installer/setup_app.py: translated, system language, all-users install (elevated re-run, HKLM, common
      shortcuts), uninstaller finds the install scope. settings.py: window bar colour; achievements.caption_color. about.py: VERSION 31.0.
      Extra files outside the app: make_github_page.bat + github_page/ (front page of the repository; never part of an update).

v30.1: ACHIEVEMENTS ARE INACTIVE (AND THEIR TAB HIDDEN) WHILE THE "SUPER SECRET SETTING" IS OFF.
      achievements.py: award / view_style / bump / tick do nothing while enabled() is False (nothing is recorded any more, not even silently);
      set_enabled() restarts the "12 hours straight" clock when the switch goes on and calls achievements.LISTENERS. tools/silly.py: SECRET_TILES =
      ("achievements",) are left out of the grid and open_app refuses them while the setting is off; SillyTool listens (LISTENERS) so flipping the
      switch while Silly is open adds / removes the tile and closes the tab if it was open (listener removed in _shutdown). about.py: VERSION 30.1.

v30.0: JOB QUEUE, PRIVATE-LINK REMOTE DESKTOP, VOICE CHANGER, DUALSENSE TRACKPAD, DECRYPTOR, VIDEO CONTACT SHEET, MP3 SEARCH INDEX, 3D + DATABASE VIEWERS, SAFE MODE / REPAIR / ROLLBACK, ACCESSIBILITY, SETTINGS SEARCH.
      jobs.py (new): JobQueue/Job/QUEUE. BaseTool.start_job(title, target, *args, can_pause, result_path, scale, extra) submits to the queue (parallel
      default 2, setting "jobs_parallel" 1-4; priority high/normal/low); tools keep using self.post(...): BaseTool.post calls jobs.observe(msg), which
      reads progress/status/log/finished/failed/cancelled messages of the job running in this thread (thread-local) into the Job and blocks in
      _checkpoint while the job is paused (only can_pause jobs). BaseTool.stop_work() (used by go_back/destroy instead of cancel.set()) leaves live
      jobs running when "jobs_keep_running" (default on) and posts the once-per-PC-boot notice ("jobs_notify_first", "jobs_notified_boot",
      boot time from GetTickCount64 / /proc/uptime). Private (18+) jobs are never written; history in jobs.json (cap 200). jobs_window.py: Jobs
      window (filters, per-tool, pause/resume, cancel, retry, priority, open result, details). Launcher: Jobs buttons, tray entry, quit confirmation.
      Used by tools/youtube.py, videosites.py, converter.py, compress_tab.py, upscaler.py. Settings > Jobs page.
      remote_net.py / remote_host.py / remote_view.py / tools/remote.py / upnp.py: relay mode removed (relay/ folder dropped). Channel: X25519
      ephemeral DH + scrypt(password + join code) as the HKDF salt, ChaCha20-Poly1305 per direction, key-confirmation HMAC, 6-digit verification number
      from the key material. Join code 12 characters, history of the last 20 (sha256 prefixes) in config "remote.code_history", new code after every
      stop / session / shutdown. HostService is one-shot (one visit per code, 3 wrong tries end it, listener closed at once, UPnP mapping removed),
      host confirms (name, address, verification number, network warning) and the guest confirms before the screen is sent (T_READY / T_START).
      Passwords are never saved; the old keys (password, code, relay) are wiped from config on first open.
      voice_engine.py (numpy DSP: pitch, formant, robot, radio, deep/high, echo, reverb, distortion, noise reduction, gate, 10-band EQ with presets,
      chains), vbcable.py (download + silent install of VB-Cable), tools/voicepage.py (Soundboard tab), soundboard_engine mic_processor/monitor.
      dualsense.py (HID reports -> touch points -> WinMouse; needs the optional "hidapi" package), achievements.py, silly_more.py (hacker screen,
      tic-tac-toe, slot machine, GIF sources, Giphy/Klipy), decrypt_engine.py + Decryptor tool, contactsheet_engine.py + Video Contact Sheet tool,
      mp3_index.py (metadata index, async debounced search, virtual list, lazy artwork, albums by artist/album/folder/genre/year/composer/custom,
      tag editor), model_engine.py/modelview.py (3D viewer kind "model"), dbview.py (read-only SQLite viewer kind "database"; SELECT/WITH/PRAGMA read only).
      safemode.py, repair.py, rollback.py, access.py (accessibility), settings_search.py, winintegration (Windows 11 classic menu switch), i18n catalogs
      (+139 wordings, 10 languages). about.py: VERSION 30.0. requirements.txt: + hidapi (build.bat / make_installer.bat: --hidden-import hid).

v29.5: LOCAL FILE SERVER (SFTP TAB), 10 LANGUAGES, GAME LAUNCHER + EMUTOOL COMBINED, WHEEL ODDS, TRUE-RANDOM GIF, PORNHUB/XVIDEOS IN THE 18+ RANDOMIZER, TAG AUTOCOMPLETE, ENLARGE PICTURES/VIDEOS.
      fileserver_engine.py (new): ThreadingHTTPServer on a secret token path (/<token>/...), listing page, downloads with Range, XHR uploads
      (names cleaned, never overwritten), download/upload switches checked on every request, expiry via an injectable clock (extend()),
      QR from qr_engine.generate. tools/fileserver_tab.py (new) + tools/sftp.py is now a Notebook (TABS sftp, server); registry "SFTP" settings
      keys ("sftp","sftp_server").
      i18n.py (new) + locales/<code>.py: English wording -> translation catalogs (nl de zh ja fr sv da it ru ar). install() wraps tk widget
      creation/configure and messagebox so texts are looked up by their exact English wording (padding kept, {} patterns); the English source
      is always remembered so a live switch re-translates every widget (i18n.retranslate(root), Launcher.language_changed()). Arabic is shaped
      (joined forms) and put in visual order by hand, no libraries; layout not mirrored. Setting "language" (system.get_setting).
      core.COMBINE_KEY "combine_game_emu" (default off): RpgmEditorTool builds EmuTool(host_nb=tabs_nb) whose Games/RetroAchievements tabs are
      registered as "emutool"/"emu_ra" next to launcher/saves/renpy/wolf; Launcher.combine_enabled/combine_changed, adult_allowed hides the
      EmuTool tiles and open_by_id("EmuTool[::ra]") opens the Game launcher on that tab. Settings > Content switch + first-run Feature "combine".
      silly_engine/tools/silly.py: wheel odds ("Name | N", spans proportional to weight, wheel_ease, the wheel is built once and only turned per
      frame), TRUE_RANDOM_LABEL/gif_true_random, bind_enlarge + SillyTool.enlarge via viewer.spawn_view, r34_media (GIF -> picture, MP4/WEBM -> video),
      ADULT_SITES (Pornhub/Xvideos listing scrape + yt-dlp download, hooks site_text/site_info/site_video), tagsuggest.py (new, used by tools/r34.py
      and the Silly R34 tool; tag_suggest hook). gamewindows.paint_selection copies the accent colour. about.py: VERSION 29.5.
      No new dependencies (requirements.txt unchanged).

v29.4: GAME LAUNCHER (ENGINES + REN'PY/WOLF SAVE TABS), WINRAR-STYLE ARCHIVE DRAG, MANY-FILE RIGHT-CLICK, SILLY GIF/18+/WHEEL, WORKSPACE WALLPAPERS, TESTER KAWOX.
      gameengines.py (new): detect(exe)/detect_folder(folder, exe) by files next to the exe, order renpy, wolf, unity, unreal, godot, rpgm
      (rpgm needs www / Game.ini / rgss archive / js+data / package.json+data, else "other"); pick_program skips helper exes; find_games
      returns (exe, engine); saves_of(exe, engine, extra) only lists the engine's own kind (rpgm *.rpgsave/*.rmmzsave minus global/config,
      renpy *.save in <game>/game/saves + %APPDATA%/RenPy/<config.save_directory from options.rpy> + user folders, wolf *.sav in Save/SaveData...).
      rpgm_library.py: games carry "engine" (older lists default to rpgm), "engine_manual" (a hand-set engine survives re-adding), "save_folders";
      Library.saves_for/latest_for/listing(engine=)/engines_present/set_engine/set_save_folders. The tool keeps its id "RPG Maker save editor".
      renpy_save.py (new): never unpickles. pickletools.genops -> stack machine -> node tree with byte ranges; patches only scalar values
      (int/float/bool/str), keeps the memo (a shared string is changed by "old op + PUT + POP + new op"), refuses protocol != 2 / FRAME (view only);
      zip written to a temp file beside the target, read back, then os.replace; other members copied with their ZipInfo.
      binsave.py (new): little-endian int search/narrow/diff/set + hex rows + entropy hint for the Wolf tab. tools/game_panel.py (GamePanel moved,
      engine-filtered), tools/game_saves_tabs.py (RenpyTab, WolfTab; SaveTab base: .bak on first save, unsaved-changes rules).
      rpgm_launcher_tab: Engine filter button, sections per engine, Engine submenu, Set the save folder. Notebook tab ids launcher/saves/renpy/wolf.
      Archives: archive_engine parallel zip extraction (parallel_workers) and one batched unrar/7z run; virtualdrag.py (new) = OLE IDataObject with
      FileGroupDescriptorW + FileContents (virtual files, unpacked on request) + CF_HDROP made on demand, pywin32 (requirements: pywin32 on win32;
      build.bat/make_installer.bat collect win32com + hidden imports); falls back to tkinterdnd2 staging.
      Right-click: winintegration ITEMS renumbered (book 00, pdf 01, converter 02 ...), MultiSelectModel Player (100) for multi-file verbs, Single for
      paint/pdf/book/trimmer; toolfiles.py (new) gathers the one-process-per-file Explorer launches (first becomes primary via a lock file + localhost
      socket, waits idle) and hands all paths over (openfiles: + stash json in DATA_DIR); tools got open_files(paths).
      silly_engine/tools/silly.py: GifApp, R34App (adult gate), WheelApp (wheel math in silly_engine, wheels saved in tool config).
      workspace.py: per-space "bg" wallpaper (stored in DATA_DIR, ref-counted by used_wallpapers), add_space copies the current space's look,
      sync_menu_background() on leaving workspace layout, view kept alive so spaces persist. gamewindows._theme paints Canvases too.
      about.py: TESTERS += Kawox (no handle -> name only).

v29.3: ARCHIVE PRE-STAGING, FIRST-RUN OPTIONS WINDOW, AUTOSTART FIX, WORD EDITOR TAB (.DOC/.DOCX), TOUCHPAD SCROLL.
      archive_view.py: selection -> 250 ms debounce -> background extract into cache_root()/stage-<hex>; clipboard (fileclip) and
      tkdnd drag use the staged paths (extract on demand only if staging has not finished); cap 2 unused stages / 400 MB.
      Touchpad: proportional pixel scrolling in the main menu with 8 ms batching and clamping at both ends (no bounce).
      system.py: autostart = HKCU Run value AND Explorer\StartupApproved\Run (first byte odd = disabled; enabled = 02 00 00 00 +
      8 zero bytes); get_autostart() = registered and not blocked; set_autostart(on, approve=True) writes both;
      refresh_autostart() never overrides a user's disable.
      firstrun.py (new): FirstRunWindow after the keys window (config key "firstrun_done", wiped by Clear user data; migrate() marks it
      done for installs that already passed the keys prompt; env TOOLBOX_NO_KEYS_WINDOW skips it). Features: defaults (register_groups
      + opens the Default apps page once), context menu, autostart, tray, 18+ (confirm_age + ask_for_adult_keys), notifications + Test.
      launcher.ensure_context_menu returns "skipped" while first-run is pending; finishing sets context_menu_default_done.
      wordmodel.py (new): edits the original docx in place with python-docx; unchanged blocks are re-emitted as deepcopies of the
      original XML (signature match), changed paragraphs rebuilt from the old pPr, tables rebuilt from the original tbl, numbering
      via ensure_numbering, new pictures via run.add_picture, opaque blocks (sdt ...) preserved.
      wordedit.py (new): WordEditor, a Tk Text "page" with char tags (b i u s sz ff fg hl + composite fd), paragraph tags (al st ls src),
      list markers as real text (tag mk), tables as embedded TableView, pictures as embedded images, a Tcl proxy proc hooking
      insert/delete (undo snapshots grouped 1 s, max 80), custom Return/BackSpace/Left/Home/Tab handlers.
      .doc: cache DATA_DIR/word_cache/<sha1(path|size|mtime)>.docx; word_engine.doc_text shows read-only text at once,
      doc_to_docx (Word COM / LibreOffice) runs in a thread, then the formatted doc is swapped in keeping the scroll; text-only
      fallback is editable and saves as .docx; save as .doc = temp docx + word_engine.convert(..., "doc").
      tools/pdfeditor.py: ttk.Notebook with PDF and Word tabs; open_path routes .doc/.docx to Word; closing/saving covers both.

v29.2: ARCHIVES (COPY, DRAG OUT, ARCHIVE WITH TOOLBOX), GALLERY SCROLL + PAINT BUTTON, EDITOR CRASH FIX, SMOOTH EPUB.
      texteditor.py: ChangeText no longer is a Python createcommand proxy (tkinter's errorInCmd made any exception inside the
      proxy resurface later from mainloop(), which is what produced "text doesn't contain any characters tagged with sel" at
      start-up). It is now a pure-Tcl proc (::toolbox_textproxy, installed with interp alias): edit separator -> _group(),
      everything else -> the original widget command, then <<Change>>/<<Cursor>>/<<Scroll>> generated with -when tail.
      Autosave (default on, View > Autosave, 1.5 s debounce, only file-backed tabs, never over a file that changed on disk;
      flushed on tab close / quit; saved in the editor config as "autosave").
      archive_view.py: Ctrl+C / right-click Copy / Copy this folder -> fileclip.py (CF_HDROP + "Preferred DropEffect" through
      ctypes, PowerShell Set-Clipboard fallback). Drag-out with the optional tkinterdnd2 (_setup_drag; Treeview multi-selection is
      kept by a binding ahead of the class binding; <<DragInitCmd>> unpacks to DATA_DIR/arc_tmp then returns (COPY, DND_FILES, paths)).
      compress_engine.py: ARCHIVES / ARCHIVE_EXT (zip, 7z, tar, targz, tarbz2, tarxz), pack_archive reads every archive back.
      quickpack.py + main.py --compress <type> <path>: Explorer starts one process per item, the first collects the rest
      (viewer GroupServer, dirs=True) and packs once. winintegration.py: "Archive with Toolbox" cascading verbs on * and Directory
      (compress_keys / _compress_state; an older menu counts as "stale" and is refreshed). tools/compress_tab.py lists the formats.
      viewer.py: gallery_scroll_by/page/ends + scroll bar ("gbar"), root-level wheel binding (Windows sends the wheel to the focused
      window), nav button "P" (paintlogo.py draws the brush) -> open_in_paint() -> spawn_tool("Paint", path).
      book_engine.py: spine_shade() is one smooth symmetric ramp + a 5 px soft _crease() (the old gradient was reversed on the left
      page = hard band); _backdrop() caches the desk + book shadow; FlipAnimator draws the book once and then only the leaf
      (RGBA, trapezoid mask) and a shadow strip per frame (~8 ms, was ~50 ms), quality 0/1/2 drops shading/lift when two frames in a
      row are slower than 38 ms; flip_frame() kept as a one-picture wrapper. tools/bookreader.py: the leaf and shadow are two canvas
      items moved each frame, turns requested while one runs are queued (MAX_QUEUED 4, TURN_FAST_MS 170), spread_image() keeps the
      last 4 composed spreads, neighbouring pages/spreads are prefetched one step at a time when idle, page cache is 24.
      requirements.txt: + tkinterdnd2 (build.bat / make_installer.bat --collect-all tkinterdnd2).

v29.1: VIEWERS: VIDEO CONTROLS, SUBTITLES, PLAYLIST, TEXT EDITOR, ARCHIVE EXPLORER, HEX VIEW, PHOTO-VIEWER GALLERY, .DOC.
  (Update fix, same version) The in-app updater verifies the download is complete (size, program header, checksum),
  retries a broken download up to 3 times and starts Toolbox Setup with a clean environment and its own working folder
  (avoids the PyInstaller "couldn't extract payload.zip" start-up error); Setup checks free disk space first.
      viewer.py was rewritten (kinds: image gif video audio text archive document book binary; detect_kind = extension, then magic
      bytes, then a text sniff, so ANY file opens). Video/audio: play bar of hit-tested buttons (self.btns / button_at) - only the
      seek track seeks, which fixes pause->rewind (the old bar seeked on any click in the bottom 48 px). toggle_pause keeps self.base;
      position() returns base while a seek is pending. Speed: AudioStream(speed=) + tempo_filter() (atempo chain, 0.25-4x); hold on
      the picture 0.45 s = 2x until release (begin_hold/end_hold); skip(+-10); subtitles.py (srt/vtt/ass parsers, find_sidecars,
      embedded text streams via ffmpeg); playlist (add_to_playlist/next_in_playlist, panel, auto-advance in video_ended).
      One window for several files: claim_or_forward() + GroupServer (lock file DATA_DIR/viewer.lock, localhost socket, 5 s window,
      groups pic / av / text). Pictures: arrows overlay (nav_at/draw_nav, PIL RGBA buttons) and a gallery (make_thumb, LIFO thumb
      worker, gallery_cell_at). Audio view: Send to MP3 Player / Soundboard through spawn_tool() ('--tool "<id>" file').
      textlang.py (no tk: decode_file/encode_text, EOL + indent detection, regex Lexer for ~25 languages, find/replace helpers,
      toggle_comment, auto_indent, match_bracket) and texteditor.py (EditorView: ChangeText proxy with <<Change>>/<<Cursor>>/
      <<Scroll>>, tabs of Doc, own gutter, viewport highlighting (whole-file below FULL_HIGHLIGHT), find bar, big files in
      pieces read-only above LARGE). ChangeText._group() makes each edit_separator() pair one undo step (Tk splits delete+insert).
      hexview.py: virtual-scroll hex view (only visible rows are read). archive_engine.py (no windows): ZipArchive, TarArchive,
      SingleArchive (.gz/.bz2/.xz), RarArchive (rarfile; falls back to 7-Zip / bsdtar when unrar is missing or too old),
      SevenZipArchive (py7zr with a WriterFactory so extraction is path-safe, cancellable and reports progress), ExternalArchive
      (7z l -slt / bsdtar -tvf parsing, extracts with 7z x / tar -x); safe_join() refuses ../ and drive paths; find_tool() looks in
      Program Files, WinRAR and System32\tar.exe. archive_view.py: ArchiveView (lazy folder tree + chunked list, background
      extract with a Progress window, password prompt, files opened from inside go to DATA_DIR/arc_tmp/<hash>/ (cleaned after 2
      days) and then spawn_view()).
      word_engine.py: .doc via Word COM (PowerShell, SaveAs2) -> LibreOffice -> own OLE/CFB + piece-table text reader (WordError);
      pdf_engine.py DOCUMENT_EXTS has .doc; PdfDocument.suggested keeps the Word file's own name, .format = pdf/docx/doc, notice
      text; save() writes .docx with pdf2docx and .doc through .docx + Word/LibreOffice. pdfeditor Save as offers all three.
      filetypes.py: "docx" group has .doc; new "archive" group (+ zipper icon); winintegration: word menu has .doc, install/remove
      "Open with > Toolbox viewer" (Applications\<exe> + *\OpenWithList). book_engine.py: pictures are pasted back unchanged in
      night mode. requirements.txt: + py7zr, rarfile (build.bat collects them and their compression libraries).

v29.0: NEW TOOL "Book reader"; MINECRAFT CRASH ANALYSER, QUICK VIEWER, OPEN-WITH-TOOLBOX BUTTONS, FILE-TYPE ICONS, DOCX IN PDF EDITOR, WORKSPACE TASKBAR.
      book_engine.py (no windows in it): Book wraps pymupdf.open() for epub/mobi/fb2 (layout(fontsize) reflows to 420x600 pages
      in ~0.1 s, relayout() keeps the place through a bookmark), render_page() draws a page with PIL (running head, page number,
      12-page cache), spreads()/spread_of_page() (cover on the right, then 1-2, 3-4...), compose_spread() = desk + open book with
      spine shading and page-edge stacks, flip_frame() = the turning leaf (QUAD transform + shading, ~45 ms per frame).
      tools/bookreader.py: shelf (recent books with covers cached in DATA_DIR/book_covers, progress as a fraction), the book as one
      PhotoImage on a Canvas, page turn animation driven by a real-time clock (280 ms), click left/right third, arrows, space,
      PgUp/PgDn, Home/End, wheel, Ctrl+wheel / Ctrl +/- = text size (relayout on a thread), contents + bookmarks panel, find, paper/
      sepia/night, one page automatically when the window is narrow. Settings key "bookreader" (also in the backup list).
      .epub now opens in the Book reader (filetypes.GROUPS["epub"], right-click "Read in Book reader"); .docx stays in the PDF editor.
      mc_crash_engine.py (pure text -> Report of ranked Findings; rules for OOM, Java class-version, dependencies, dupes, mixin,
      linkage errors, GPU/hs_err, shaders, ticking entity, chunks, port, EULA, watchdog, config, registry, auth, network...;
      stack_mods() names the mods from {re:mod:id} / [jar] / package roots) + tools/mc_crash_tab.py (new 5th tab of Minecraft
      Tools; analysis runs on a thread and is picked up by an after() poll).
      viewer.py: NOT in the registry. main.py handles "--view <file>" before importing the launcher, so it opens fast. Viewer:
      Canvas + PIL (renders only the visible crop), cache of 4 decoded pictures + neighbour preload on threads, animated
      GIF/WebP via seek(), video = ffmpeg raw rgb24 pipe scaled to the window (VideoStream thread, 4-frame queue) with the
      audio position as the clock (AudioStream = ffmpeg s16le -> audio_engine.Converter -> PawBackend, written in 10 ms
      chunks), text in 1 MB chunks. Pure helpers (kind_of, natural_key, parse_probe, video_size, due_frame, fit_zoom...) are tested.
      filetypes.py: GROUPS (image, gif, video, audio, text, pdf, epub, docx, lock) with progid, extensions, what opens them and
      a generated multi-size .ico each (make_icon / ensure_icon -> DATA_DIR/filetype_icons/<id>-v1.ico; bump ICON_VERSION).
      winintegration.py: group_keys/group_state/register_group(s)/unregister_group(s)/groups_state; pdf_* are wrappers; view
      kinds run '"Toolbox.exe" --view "%1"'. Settings > Windows has a row per kind. lock_assoc_keys uses the padlock icon.
      pdf_engine.py: DOCUMENT_EXTS; PdfDocument.open() converts .epub/.mobi/.fb2/.xps/.cbz with PyMuPDF (reflowed to A4) and
      .docx with mammoth + pymupdf.Story; doc.source / doc.suggested give Save as its start name.
      Workspace taskbar: launcher._build_taskbar/_pack_taskbar (own small widgets; the normal header is hidden in workspace
      mode); WorkspaceView.attach_bars() builds the tab and dock ChipBars inside it. ClockBox(compact=True).
      gamesession.capture_game_window(): the game's windows are found through the process tree (Toolhelp snapshot), the biggest
      one is grabbed with PrintWindow(PW_RENDERFULLCONTENT), a real screen grab of its client rect if that comes out blank;
      the whole-screen grab is only the last fallback.

v28.1: WORKSPACE VIEW, WINDOW MEMORY, GAME TRAY + NOTES, TRAY DOWNLOAD, TAB ORDER, QUARANTINE DETAILS, PAINT DRAG, CONVERTER TRASH.
      WORKSPACE (workspace.py): third value of custom["layout"] ("grid"/"list"/"workspace"); launcher.set_layout()/toggle_layout()
      cycle with the same fx.fade_change, on launcher.body_area (a frame that outlives the swap). The WorkspaceView is a child of
      root, shown with place(in_=body_area), kept alive (place_forget) while another layout shows so its tools keep running;
      it duck-types ToolGrid (canvas/redraw/clear_search/...). Win = tool in a frame with TitleBar (canvas) + border resize;
      ChipBar (canvas) = workspace tabs and dock; Picker = tool list; Outline = snap preview. Pure helpers: snap_for, snap_rect,
      clamp_rect, cascade_rect, clean_state. Saved under config key "workspace": {active, spaces:[{name, windows:[{id,x,y,w,h,
      state,prev,snap}]}]} (z-order bottom->top), debounced 600 ms + save on close/quit; spaces other than the active one are
      loaded lazily. Windows are not rects of the screen: shown_rect() = max / snap zone / clamped free rect, re-laid out on every
      desk <Configure>. Space.wins = dock order, Space.z = stacking. Tools get in_workspace/workspace_active (BaseTool.is_foreground()
      gates Paint / PDF editor key shortcuts; Workflow skips _want_room). launcher.open_entry -> _open_in_workspace when layout is
      workspace; open_tool_tab/open_file_in_tool use launcher._opened_tool. Tabs-as-tools: _tabs_for_layout sets tabs_separate and
      custom["tabs_auto"]; Settings.set_tabs_separate -> tabs_set_by_user() clears the flag. quit() asks confirm_close() of every
      window (WorkspaceView.confirm_all). Kill switch: WorkspaceView.apply_killswitch.
      WINDOW MEMORY (windowstate.py): Keeper saves rect + monitor, restore() checks the rectangle still overlaps a live monitor.
      GAMES (gamesession.py, gamewindows.py): Notes/Shots stores per game path, GameSession watches the process; launcher
      game_sessions + game_hid_window; tray menu items via Tray.build_menu(game_items). Settings: game_tray, tray_download.
      PAGE DOWNLOAD (pagedl.py): PageWatcher reads the active browser tab address (UI Automation), PageLoop keeps the last video page.
      TRAY PIN (system.promote_tray_icon): NotifyIconSettings IsPromoted. QUARANTINE: details/expiry/export in quarantine_engine.
      TABS: BaseTool.apply_tab_order / save_tab_order (config "tab_order" per tool title). PAINT: shared clipboard + drag_picture_to.
      CONVERTER: convert_trash.py (15 min holding folder, purged in launcher.recent_tick), themed empty list (formatpicker).

v28: WORKFLOW, 4K / HIGH-DPI, RESIZABLE UI, DOWNLOADS SORTER, QUARANTINE, RIGHT-CLICK DEFAULT ON, PAINT TABS, CONVERTER, RPG MAKER LAUNCHER, MORE.
      WORKFLOW (workflow_engine.py = blocks / graph / run / storage in DATA_DIR/workflows.json, last runs in workflow_runs.json;
      tools/workflow.py = editor; workflow_runtime.py = background runner owned by the launcher as launcher.workflow_runtime,
      started 8 s after launch, ticks every 4 s). A block is registered with @block(id, name, category, desc, params, outs, trigger)
      and is fn(ctx, items, params) -> {exit: [files]}; blocks with two exits (filters, scan) return {"match"/"other"} or
      {"clean"/"flagged"}. run() orders the reachable blocks topologically, merges the files of all inputs, reports a block's
      exception as a "Problem" line and goes on; dry=True makes every block only log what it would do. Watch(folder) reports a
      file as new once it stopped growing between two looks (files already there at start are ignored). Runtime only runs
      workflows with published and enabled set; timers start counting when first seen. Editor: canvas items are tagged
      node:/in:/out:/plus:/eplus: and found with find_overlapping; undo = JSON snapshots; autosave 400 ms after a change.
      "Throw away" moves into DATA_DIR/workflow_bin/<date> (nothing is erased). Icon glyph "workflow" in menu.py.
      4K (dpi.py): SetProcessDpiAwareness(1), Tk scaling and dpi.px() for pixel sizes, setting "sharp_ui". resizer.make_resizable(widget,
      key=) = edge drag handles (config key ui_sizes), used by fireplace, ascii result, 8 ball, spinner, previews, lists.
      GIF: gif_engine.limits(screen_w, screen_h) multiplies the warning / refusal sizes by BIG_SCREEN_FACTOR (4) on 4K.
      DOWNLOADS SORTER (dlsort.py, dlwatch.act_on, Explorer Tools tab): detected -> quarantine; clean + sorter on -> move by
      extension; uncertain -> review list (state DATA_DIR/downloadsort.json, config key downloadsorter).
      QUARANTINE (quarantine_engine.py, Malware Checker tab): every file is locked with icacls (deny execute for Everyone) + attrib +R +H, index
      JSON, allow-list by sha256 so a restored file is not flagged again; config key quarantine {"auto"}.
      RIGHT-CLICK (winintegration.ensure_default, launcher.ensure_context_menu): installs once (setting context_menu_default_done),
      never again after the person switched it off; new items Send to Video trimmer / MP3 Player / Soundboard / Compress via
      open_file / open_file_in_tab hooks ("AI Upscaler#compress").
      PAINT: tools/paint.py keeps self.projects = [{doc, zoom, sx, sy}] and self.cur; doc / undo / selection are per picture
      (the view is stashed on switch); send_to(i, cut) copies pixels with copy_pixels and paste_image into the other document;
      right-click on select / oval / lasso / wand / move tools opens selection_popup. Max 12 pictures.
      CONVERTER (convert_engine, formatpicker): more formats, wheel-scrollable picker.
      TOOL SETTINGS: custom menu config key "autolaunch" (list of tool ids; launcher.is_autolaunch / set_autolaunch / launch_at_start);
      settings.set_launch turns keep_open on, set_keep(off) turns launch off.
      RPG MAKER (rpgm_library.py, tools/rpgm_launcher_tab.py, tools/rpgm_editor.py): the tool keeps its old id
      "RPG Maker save editor" (renames / favorites stay); library JSON like EmuTool's; title_from_folder skips generic folders
      (windows, www, Game...); saves_of() newest first, config / global saves excluded; the editor's GamePanel lists games and
      opens the newest save.
      API KEYS: keyhint.py + theme.attention_color / paint_attention (red frame, yellow when the theme is reddish) on empty key boxes.

v27: VIDEO TRIMMER, DUPLICATES, DOWNLOADS WATCH, FIREWALL BLOCK, RECENT TOOLS, PORTABLE MODE, PAINT REFERENCE, MORE.
      VIDEO TRIMMER (trim_engine, tools/videotrim): probe() parses `ffmpeg -i` (parse_probe) and reads GIFs with Pillow (frames,
      loop, size); frame_at() makes the preview PNG through ffmpeg (Pillow fallback for GIFs). build_command(): "fast" =
      -ss/-i/-t/-c copy (video in its own format only), "exact" = libx264/vp9/mpeg4 re-encode; GIF out = palettegen
      (reserve_transparent) + paletteuse, keeps size / timing / -loop (None -> -1, 0 -> 0); video -> GIF = fps 12, 640/480/320.
      run_trim reads `-progress pipe:1`. RangeBar (canvas) = the two handles + red line. Config key "videotrim".
      DUPLICATES (dupe_engine, Explorer Tools tab "Duplicate Finder"): size groups, then partial hash, then full hash;
      keep one, the rest go to the Recycle Bin only (lock_engine.recycle_only). Explorer Tools icon "folder" glyph; "copies" glyph for the tab.
      MP3 QUEUE (mp3player): up_next list, "Add to queue" on songs / albums, Queue panel.
      SCHEDULER (sched_engine.TEMPLATES, tools/scheduler): templates inside "+ New task"; history tab reads the
      Microsoft-Windows-TaskScheduler/Operational events (merge_history adds Toolbox's own notes when that log is off).
      WINDOWS MENU (winintegration): own verb ToolboxLock ("Lock with password (Toolbox)", launcher --lock, lockwindow);
      SCAN_ONLY extensions for "Scan this with Malware checker".
      CONNECTION WATCH (net_engine: watch_alerts / block_script / _firewall_change, tools/nettools): rules named "Toolbox
      block - <file> (<sha1[:8]>)" for dir=out and dir=in through PowerShell + netsh advfirewall; elevation via
      sched_engine.run_elevated. Config keys watch / watch_alert / blocked. The refresh timer also runs while watching.
      DOWNLOADS WATCH (dlwatch, launcher.show_download_warning, tools/malwarechecker): Tracker waits until a file stops
      growing, scans with malware_engine, history in DATA_DIR/downloadwatch.json, config key "downloadwatch".
      EMU PLAYTIME (emu_engine.PlayLog / track, tools/emutool): playtime.json per game path; sessions under MIN_SESSION are
      ignored; sort modes "played" / "recent".
      CLICK RECORDER (tools/macro_panel.ClickPanel, macros.retime, tools/autoinput notebook): config key "clickrec".
      RECENT TOOLS (launcher recent_* methods, settings Tools page, core.BaseTool.is_working / needs_saving / save_for_close
      overridden by Paint, PDF Editor, RPG Maker editor, GIF Creator): held tools are checked every 15 s; busy -> left alone,
      unsaved -> ask, else closed.
      PAINT REFERENCE (paint_engine.Reference / render_view(reference=) / load_reference, tools/paint "Reference" menu):
      never part of the document, undo or export; edit mode makes drag / wheel move and resize it.
      PORTABLE MODE (portable.py, core.LOCATION / PORTABLE, settings "Your data" card, launcher.finish_portable /
      restart_app): the switch is the file toolbox_portable.flag next to the exe (TOOLBOX_PORTABLE_DIR overrides the folder);
      core picks DATA_DIR / CONFIG_PATH once at import: <exe folder>/ToolboxData/data and /config.json. enable() copies
      missing files (never overwrites); disable() copies back files that differ and are newer, and changed settings
      (entries of "killswitch"/"updates" and settings autostart / icon_refreshed stay per installation); paths that point
      into the data folder are rewritten (rebase_value) on every copy and when the folder moved (portable.json remembers
      where it was). finish() runs on close for changes made after the switch while Toolbox kept running. Shortcut icons
      (~/.toolbox_shortcut_icons) and the Windows registry entries stay per PC.
      DICE: MAX_COINS = 100.

v26: EVENT SCHEDULER, REGISTRY QUICK FIXES, WINDOWS INTEGRATION, MP3 LINKS.
      EVENT SCHEDULER (sched_engine, tools/scheduler): lists tasks with PowerShell Get-ScheduledTask + Get-ScheduledTaskInfo
      (JSON, parse_tasks); creates tasks from Task Scheduler XML (build_xml, UTF-16) with schtasks /Create /XML into the
      \Toolbox\ folder; delete / enable / run / stop use schtasks. NeedsAdmin -> the tool asks, then registry_engine
      ._shell_runas re-runs the same command with a permission prompt. Tests inject Scheduler through scheduler_factory.
      REGISTRY (registry_engine, regexplorer): QUICK_FIXES 39 entries (all HKCU); tab order fixes, browse; fix_filter.
      WINDOWS INTEGRATION (winintegration, settings page "Windows", launcher): per-user keys only. Right-click menu =
      HKCU\Software\Classes\SystemFileAssociations\<ext>\shell\Toolbox (SubCommands, nested shell\NNverb\command with
      --tool "<id>" "%1"; MARK value ToolboxManaged so only our keys are removed). The launcher parses --tool (tool_file_arg),
      forwards "openfile:<id>|<path>" to a running copy and calls tool.open_file(path) (Converter, Upscaler, Slideshow,
      Malware checker, Paint, PDF editor). PDF: ProgID Toolbox.PDF + OpenWithProgids + RegisteredApplications/Capabilities;
      Windows keeps the UserChoice hash, so open_default_apps opens ms-settings:defaultapps?registeredAppUser=Toolbox.
      .TBXLOCK WINDOW (lockwindow): a double-clicked .tbxlock file starts only UnlockWindow (own Tk root, no single-instance
      socket, no main window); unlock runs in a thread, the Recycle Bin remover is optional, the choice is remembered.
      MP3 LINKS (core.pick_mp3 / send_to_mp3, launcher.pick_from_mp3 / send_to_mp3, Mp3PlayerTool.begin_pick / receive_files):
      the asking tool is kept alive underneath, the player shows a pick bar, play_from_view hands the path over and the
      tool comes back. reminders.AlarmSound plays a reminder's "sound" with mp3_engine.Player until mark_read /
      mark_all_read / delete / replace (or MAX_SECONDS). youtube.produced_mp3 collects the .mp3 files of a download.
      SILLY: the built-in fireplace (ProceduralFire, make_crackle_wav) is gone; the 8 ball highlight oval is gone.
      DISPLAY MANAGER: skip_confirm_favorites setting.

v26.1: RPG MAKER SAVE FIX.
      RPGM (rpgm.decode_save): format "mzbin" = MZ on a PC: zlib bytes written as a binary string (one character per byte,
      UTF-8 on disk). Read before the text is stripped; written back with write_bytes so Windows never changes newlines.
      tools/rpgm_editor: Save as offers .rmmzsave for "mzbin" too.

v25.1: DISPLAY REVERT, IN-APP ADMIN, .TBXLOCK OPENER, SILLY POLISH, VIRTUAL CAMERA, QR/BARCODE MAKER.
      DISPLAY (display_engine): modes seen earlier in the session are kept (merge_modes) so the way back is always
      offered; WinBackend.apply tries the current DEVMODE with new numbers, a clean DEVMODE (position kept), then the
      driver's own enumerated DEVMODE, each with CDS_TEST first; snapshot/restore put the old mode back.
      ADMIN (registry_engine): when HKLM (or a protected key) denies a write, the change is dry-run on RecordingBackend,
      the recorded writes are packed (zlib + base64, JOB_LIMIT 1800 chars) into the command line of a second copy of
      Toolbox started with ShellExecuteExW "runas" (--toolbox-elevated-registry, handled first in main.py). The helper
      replays them with rollback and reports through exit codes (0 ok, 2 bad job, 3 denied, 4 failed, 5 not admin,
      6 timeout). HKCU writes are retargeted to HKEY_USERS\<sid>. regexplorer shows a "Waiting for Windows" window.
      .TBXLOCK (system, launcher, explorertools): Lock/Open radio buttons; per-user association in HKCU\Software\Classes
      (lock_assoc_state: ours/other/stale/none); launcher --open-locked <file> or a bare .tbxlock argument; a second
      copy hands the file to the running one over the single-instance socket ("openlock:<path>", MAX_MESSAGE 700).
      SILLY: SillyTool.apply_theme_extras + theme_it paint the grid and every app (canvases take the palette surface,
      App.retheme); FireplaceApp starts ProceduralFire (numpy heat map) + make_crackle_wav at once and swaps in the
      downloaded video (commons_urls: hashed upload URL, then Special:FilePath; descriptive User-Agent; reasons are
      collected in FireMedia.last_why); fake update ends on any key (Tk <Key> events and a 50 ms GetAsyncKeyState poll
      in silly_engine.pressed_keys; keys already held at the start are ignored until released, 0.8 s grace).
      VIRTUAL CAMERA (camera_engine.VirtualCamera, webcamtool): pyvirtualcam -> "OBS Virtual Camera", RGB 640x480, the
      mirror flip is undone before sending; the tool hook vstarter is replaced by tests.
      BARCODE & QR (qr_engine.generate / check_text / wifi_text, qrscanner): the registry name is "Barcode & QR" but the
      id stays "Barcode & QR Scanner" so saved order, pictures and kill switches keep working. zxing-cpp
      create_barcode + write_barcode_to_image (falls back to write_barcode on older versions).
      QUICK SWAP (launcher): _history keeps the tools used before the open one; swap_targets() gives the first three that are
      allowed, install_swap_button packs one icon button each (newest at the edge).
      requirements.txt: + pyvirtualcam (build.bat / make_installer.bat collect it).

v32.0: MOD MANAGER, BROWSER EXTENSION, ALL RPG MAKER VERSIONS, THEME + VOICE FIXES.
      modmgr_engine.py (network, GameBanana, Thunderstore, Steam + ecosystem detection, Deadlock / CrossWorlds / r2modman installers, modpacks:
      JSON "toolbox_modpack" + "TBMP1:" codes = zlib + urlsafe base64, validated so only GameBanana ids / Thunderstore names can be named, r2modman
      profile codes via thunderstore.io legacyprofile, LoversLab search for 18+ with ll_relevant (every distinctive word of the game's name must be in the file), filter_items/categories_of, r2_prepare_launch/steam_launch_url), ll_engine.py (LoversLab sign in on the Invision login form, cookie file without the password, files/download, host-restricted), tools/modmanager.py (three game tabs, LoversLab sign-in window + download/install, Sort/Show/Category bar, the r2modman tab's own-profile mode, each with Installed [first] + Browse mods [card grid; ThumbLoader fetches and caches the pictures in modmanager/thumbs]). Deadlock adds
      pakNN_dir.vpk + the gameinfo.gi line (backup .toolbox-backup); CrossWorlds into Content/Paks/~mods (paths unverified on a real install).
      extbridge.py (local 127.0.0.1:47615-47619 server, pairing code valid 5 min, token in header / ?t= / JSON body so every request is a simple one with no CORS preflight, extension-only: Origin chrome-extension/moz-extension, or no Origin with Sec-Fetch-Site none (Chrome) / same-origin (Firefox); Host must be loopback; /ll/cookies hands a browser's LoversLab cookies to ll_engine.LLSession.import_cookies while 18+ is on, request log for the tool's connection log, exclusive port on Windows), extfiles.py (manifest 1.1.0: host permissions without ports because Firefox ignores ports, cookies permission, background.js = service worker in Chrome / event page in Firefox that sends the LoversLab login when Toolbox waits and a LoversLab page has loaded; popup sends plain-text requests with timeouts and clear errors; the extension's
      files + browser table), tools/browserext.py. rubymarshal.py + lcf.py + rpgm.py: XP/VX/VXA Marshal saves and 2000/2003 .lsd; gameengines.py /
      rpgm_library.py detect them. secret_pickaxe.py: DONE_KEY, quiet abort, THANKS. audio_engine.PawBackend.inputs/default_input,
      soundboard_engine.Mixer.mic_silent_seconds, tools/soundboard.refresh_devices closes the streams first. about.py: VERSION 32.0.

v32.1: MOD MANAGER: IMPORT, AUTO-INSTALL OF LOVERSLAB FILES, FINDING EXISTING MODS.
      modmgr_engine.py: extract() takes an archive, a folder or a loose file (is_archive, nested archives unpacked twice, password -> ModError);
      import_mod(mgr, paths, name) / import_name() install any mix of files for every manager through mgr.install(). R2Profile.install() puts
      non-Thunderstore mods in a profile by loader: loose_kind() = bepinex / lovely / other; place_loose_bepinex (place_package rules after
      unwrapping one wrapper folder), lovely_groups + place_lovely -> <profile>/mods/<mod>/ with .lovelyignore as the off switch (entry "dirs"),
      place_layout + LOADER_LAYOUT for MelonLoader / Northstar / GDWeave / ReturnOfModding / shimloader (best effort, not tested on real games),
      DEFAULT_LAYOUT mods/<name>/. set_enabled refuses mods with no .dll/.mm. Deadlock.adopt_existing / CrossWorlds.adopt_existing add the
      mods found in addons / ~mods to the store (id "found-<name>"). tools/modmanager.py: Import row on ModTab.build_installed
      (import_mod_files / import_mod_folder / begin_import_mods), ModTab.detect_existing hook run by refresh_installed, R2ModmanTab.ready_import,
      place_ll installs into the profile. about.py: VERSION 32.1.
      Info window + updates (v32.1): tools/modmanager.ModInfoWindow (one per mod id, pictures through the tab's ThumbLoader with keys
      ("info", id(window), ("t"|"b", i)) routed by ModTab._thumb_poll; "b" = fit mode), modmgr_engine.info_extra (creator, text, images, thumb, counts
      and remote_updated kept in the list entry at install), fetch_mod_info (GameBanana ProfilePage / Thunderstore package, worker thread),
      compare_versions + check_update (state update/ok/unknown/error/skip; GameBanana without a version compares _tsDateUpdated with
      remote_updated or the install time; LoversLab reads the file page's version through the session's _text), ModTab.check_updates / update_selected /
      update_all / begin_update / do_update (GameBanana and LoversLab reinstall through do_install / do_install_ll, Thunderstore through
      R2ModmanTab.do_update; keeps the on/off state and the old thumb/author/text), toggle_mod / remove_mod shared with the window.
      Jobs from the tray / extension (v32.1): jobs.report(progress, message) (sets the running job's progress; harmless outside a job), Job.quiet /
      JobQueue.submit(..., quiet=True) = no queue notification (the caller announces it itself), pagedl.download(..., progress=cb) (yt-dlp hook ->
      "Downloading N%" then "Processing..."), pagedl.run_as_job(page, kind, on_done, tool=...) = a job "Download MP4: <title>" (tool "Tray download" /
      "Browser extension", private for the ADULT sites, result_path = the folder) used by launcher.start_page_download and run_ext_downloads.
      viewer.py (v32.1): log() / log_exception() / install_crash_log() -> <DATA_DIR>/viewer.log (faulthandler, sys/threading excepthook, Tk callback
      errors); Viewer.tick survives an exception (50 in a row stops playing, keeps the window); VideoStream keeps ffmpeg's stderr (err) and a frame
      count, takes tolerant=True (-err_detect ignore_err -fflags +discardcorrupt); Viewer.video_stopped_early() retries once from the stop point,
      then pauses with the "stopmsg" text.
      Lovely + launch (v32.1): modmgr_engine.SUPPORTED_LOADERS / loader_supported(), place_lovely_package (loader package = the zip with winmm.dll/
      version.dll/dwmapi.dll -> profile root, any other package -> <profile>/mods/<Owner-Name>/ with one wrapper folder removed, entry dirs + kind
      "lovely" (+ loader_pkg)), R2Profile.adopt_existing(extra_dirs) (Lovely: <profile>/mods/* and a COPY of %AppData%/<Game>/Mods/*, skips Lovely's
      own "lovely" folder; BepInEx: BepInEx/plugins entries nobody owns; ids "found-<name>", names removed on purpose go to Store.extra["ignored"]),
      lovely_prepare_launch (copies the loader next to the game, moves an old version.dll away, returns [] - Lovely 0.10 has NO --mod-dir option;
      LovelyMissing when there is no loader), lovely_mods_target(names) (%AppData%/<Game>/Mods, made if missing), R2Profile.lovely_sync(target)
      (copies <profile>/mods/* there, only changed files; manifest .toolbox-managed.json in the target names what the sync put there so only
      that is ever removed; a same-named folder that differs is left and reported as a conflict; adopt_existing skips synced folders),
      pick_files / merge_extract(paths, dest, separate) / scaled_progress (several downloads of ONE mod), lovely_default_dirs, steam_exe / start_steam_game (steam.exe -applaunch <id> <quoted options>, steam:// link as
      fallback) / game_pids (psutil: programs whose exe is inside the game folder) / kill_pids (terminate, then kill, with children).
      tools/modmanager.ModTab: build_run_buttons, begin_launch, poll_game/polled (waiting -> running -> idle, RUN_WAIT 150 s), cancel_launch (CANCEL_GRACE
      25 s), kill_game, finish_run, launch_log (modmanager/launch.log); R2ModmanTab.launch_modded (BepInEx or Lovely), get_lovely_then_start,
      detect_existing (adopt_existing). Store keeps extra keys in toolbox_mods.json.
      Nested archives (v32.1): modmgr_engine.extract() now unpacks the archives inside an archive whenever everything else in it is_doc_file()
      (DOC_EXTS: txt/md/pdf/url/html/pictures..., DOC_NAMES without an ending); two archives in one folder each go in a folder named after them; an archive
      among real files stays. lovely_groups() leaves documents out and looks through wrapper folders (_looks_like_lovely_mod: lua/toml/non-manifest
      json or a LOVELY_ROOT_DIRS folder directly inside).

V32.1 (later): modmanager ModTab has file_list (multi-select Listbox, shown by set_multi(True) when a mod has >1 files, else the file_box Combobox), 
chosen_files() -> list of indexes or one index, install() runs one(...) per file when 'each as own mod' is ticked; do_install_ll / GameBananaTab.do_install download 
pick_files(...) and merge them with merge_downloads (folder/merged); the store entry keeps files_chosen (names) for update_choice(). archive_engine.bundled_unrar() 
finds vendor/UnRAR.exe (put in the build by --add-data vendor;vendor) and find_tool('unrar') prefers it. viewer.AudioStream: _SOUND_LOCK serialises PortAudio 
start/stop (an access violation in pyaudiowpatch when two streams opened together), each stream releases the PawBackend it made, and viewer.sound.guard in the 
data folder (set before opening the sound, cleared after 0.5 s of sound or a clean close) makes the next run play silently after a native crash.
V32.1 (queue and speed): ll_engine._row_text/_row_file/_links read each download link's file name and size from the li/tr/div row around it
(FILE_EXT, SIZE_RE); files() adds 'size'; download(url, dest_dir, progress, reuse=True) reuses a finished file of the same name and size, writes to .part,
reads 1 MB chunks, throttles progress and rejects a body shorter than Content-Length (http.client does not raise on that). modmgr_engine: run_parallel
(3 workers), parallel_progress, _put/_move_tree, extract(..., consume=True) moves instead of copies (consume only for Toolbox's own temp/cache files, never
a user's file), _plausible_archive (extension check before opening), place_lovely(..., move), install(..., consume) on every manager, Store has an RLock.
modmanager.ModTab: install queue = q_jobs / q_active / q_current / q_results / q_mgrs; busy (property) = _busy or q_active; _busy is only the browsing/loading
task, so browsing works during the queue. install() adds a job (worker = one(...) per file/mod), q_next starts the next job on tool.background, q_done
records the result and starts the next or shows the summary; clear_queue drops waiting jobs; refuse_busy / begin_launch / launch_modded / import / update
refuse while q_active. One manager object per profile (q_mgrs) is shared by the queued jobs because a second one would overwrite the store json.
post_ui(kind, value) routes worker messages to the tab that started the job as (kind, value, tab) 3-tuples. Workers never touch Tk.
V32.1 (source filter): ModTab.source_changed() (bound to the source Combobox) calls go(1) when source_key() differs from _src_loaded (the source the page on show
was fetched for; waits while _busy; adult_ui() triggers it when 18+ is switched off while LoversLab was picked). go() reads source_key() on the UI thread and passes it
to fetch_mixed(page, query, sort, adult, game, source) and got_page(..., source): 'site' = fetch_page only; 'loverslab' = ll_all(game, query, fresh) (page 1 of ll_browse,
then batches of 3 pages while every page still gave new ll_relevant files, max LL_CRAWL_PAGES = 12; cached 5 min in _ll_cache, page 1 always reads afresh)
cut into me.PER_PAGE pages; '' = the old mix. A LoversLab error in LoversLab-only mode is shown. apply_filters() still filters the loaded page (category, name sorts).
V32.1 (mod settings): modmgr_engine: CONFIG_EXTS / is_config_file(), read_config_text / write_config_text (utf-8 with or without BOM, utf-16, latin-1 fallback; line ends kept;
written through .toolbox-tmp-<name> + os.replace; max CONFIG_MAX = 1 MB, binary refused). CrossWorlds: install() also copies the archive's settings files (flat, next to the paks) and records
them as entry['configs'] (a name that is already in ~mods and is not this mod's is skipped with entry['note']; on an update the person's file stays and the new default goes to
config_originals/<key>/<mod id>/ for 'Restore original'); remove(keep_config=True) is used by install, a real remove also deletes configs + originals; config_files(mod_id)
(entry['configs'] + for a folder mod everything settings-like in its folder, for loose files the ones named like a .pak: _config_of), config_path (only listed files: no path
tricks), read_config / write_config (keeps the first original) / config_original. modmanager: ConfigWindow (one per mod in ModTab.cfg_wins; keeps the manager it was opened with;
file Combobox when >1 files; Save / Undo changes / Restore original / Open folder; asks on unsaved changes; problem_of() checks .json / .xml). The Installed tree has a 'cfg'
column (INST_COLS_CFG shows it after 'name', only when the manager has config_files; values keep state last and update at [2]); gear_row / inst_click / inst_motion; m['_cfg'] is set
in refresh_installed; 'Settings' button on the list and in ModInfoWindow.
v32.2: MOD MANAGER: CROSSWORLDS mod.ini OPTIONS, CONFLICTS, CATEGORY PAGES, AUTO UPDATE CHECK, JOBS + LOG.
      modmgr_engine.py: LoversLab: ll_page_jsonld / ll_page_version (data-role='versionTitle' first, then JSON-LD softwareVersion, then the old versionNumber / "Version N" text) /
      ll_page_info (size, dateModified, releaseNotes, screenshot[]); check_update's LoversLab branch uses ll_page_version; ll_listing_items(html) reads <li class=ipsDataItem> rows
      (forums index, category lists: a.ipsDataItem_title, Downloads tooltip, the thumbnail in the text BEFORE the row) and is the fallback of ll_browse when a page has no
      ipsStreamItem_title. Log: mm_log_path() = <DATA_DIR>/modmanager.log (200 kB, newest half kept), mm_log(text), redact(text) (csrfKey, ips4_* / session / token / password values,
      e-mail addresses), mm_dump(name, html) = <DATA_DIR>/modmanager.<name> (redacted); ll_engine.files() logs the names it found and dumps the page it parsed when every
      name is "File N" or there is no link. CrossWorlds (Blue Star style): install() looks for mod.ini (find_mod_ini, nearest the top) -> _install_bluestar; parse_mod_ini
      ([Main], [Config:Group] Type/Description/Options, [Files] key = Group.Option[, ...]; own parser, never raises); pak sets = base path without extension (.pak/.ucas/.utoc/.sig);
      [Files] keys may name a set, a folder of sets, or carry an extension; keys ending .json and mod.json are listed in entry['note'] but NOT applied; Type = LogicMod is refused.
      Files without an option are always installed. Layout: active sets in ~mods/<folder>/<rel>, inactive ones moved to <store dir>/option_files/crossworlds/<id>/<rel> (_stash; moved,
      not copied). entry['bluestar'] = {folder, groups, sets, map, selection}; entry['files'] = the active ones (relative to ~mods). option_groups(id), set_options(id, selection)
      (bs_clean_selection: real groups/options only, one option for SelectOne; works while switched off: files get .disabled), remove() also deletes the stash and empty folders.
      installed(): an options mod with no active files is still listed (not 'missing'). Conflicts: owner_of(rel, skip_id), _check_free(mod_id, rels) runs BEFORE anything is
      removed (a failed install/update keeps the old mod), conflicts() = {id: [other names]} (case-insensitive); the flat installer uses _check_free too. Modpacks:
      make_pack(..., mgr=None) adds _pack_extras (options {group: [..]}, settings {rel: text}, <= 64 kB, 8 files); validate_pack cleans them (_clean_extras: no .., no absolute /
      drive paths, no NUL, size caps); install_pack -> _apply_pack_extras (set_options; write_config only for files read_config accepts = the mod's own settings files).
      tools/modmanager.py: OptionsWindow (one per mod in ModTab.cfg_wins; Apply runs set_options through tool.background, refused while ModTab.busy), open_config() chooses
      OptionsWindow when mgr.option_groups(id) else ConfigWindow; refresh_installed puts '(conflict)' in the state and m['_clash'] (inst_pick says it); gear column also for options.
      Category filter: category_key / category_changed; go() passes (cat, reuse) to fetch_mixed(..., category, reuse): cat_all() reads the first CAT_CRAWL_PAGES = 10 pages of the
      search (batches of 3, cached 5 min per (query, sort, adult, game, source); category_changed / source_changed reuse the cache, page 1 of a Search reads afresh), the
      hits are cut into me.PER_PAGE pages; the result carries 'categories' (the box shows all) and 'looked' (pages read, pages there are). got_page(page, result, error, source, category)
      sets _src_loaded / _cat_loaded / _cat_universe. Auto update check: auto_check() (tab_changed, 300 ms after the Installed page shows; AUTO_CHECK_SECONDS = 1800 per manager;
      config key auto_updates, default on; checkable(m)) -> check_updates(auto=True) -> updates_done(.., auto) (silent unless updates exist). Jobs window: sync_job() (called by
      show_queue) opens one tracked entry (jobs.QUEUE.track, never takes a parallel place) and keeps its progress / message current; end_job(text, ok) in q_done / clear_queue;
      the Jobs window's Cancel calls job_cancelled -> clear_queue (_q_cancelled stops the entry opening again for the install still running). mm_log lines in q_next / q_done /
      toggle / remove / update_done / option apply / update checks; 'Log' button (open_log). about.py: VERSION 32.2.
      Tests: tests/ holds every test; tests/run_all.py runs them (one process each, TEST_WORKERS), tests/known_failures.txt lists the ones that fail on the Windows runner for
      reasons inside the test; .github/workflows/windows-tests.yml (branch windows-ci of the repo) runs them on Windows with --strict. New: test_v322_ll / bluestar / options /
      pack / category / jobs / autoupdate (fixtures/ has parts of the real LoversLab pages).
v32.3: MOD MANAGER: PROFILES, BACKUP + GO BACK, DEPENDENCY CHECK, CLEAN-UP, INSTALLED SEARCH, INSTALL CLOCK; TAB TILES; CLEAN_CACHE.
      modmgr_extras.py (new, no Tk): backups - backup_mod(mgr, id, reason, force, prune) copies the mod's files (hard link when the disk allows, else copy) and its list entry
      (+ mgr.backup_extra) to <DATA_DIR>/modmanager/backups/<manager key>/<sha1(root)[:10]>/<safe id>/<stamp>-<ns>/ {files/<n>, meta.json}; BACKUP_KEEP = 2 (newest by meta['t']
      ns timestamp - NOT by folder name, two backups can be made in one second), BACKUP_MAX_BYTES = 3 GiB, BACKUPS_ON (the 'Keep the old version' box; a manager's own keep_backups
      wins), foreign entries never. list_backups / has_backup / prune_backups / forget_backups / restore_backup(mgr, id, which) (refuses when a file name was taken by another mod
      meanwhile; backs up what is installed first with force=True, prune=False; removes it; copies back; store.put(entry); mgr.restore_extra; deletes the restored backup) /
      describe_backup. Managers implement backup_files(id) -> [(area 'root'|'stash', rel, Path)] (Deadlock: addons files + .disabled; CrossWorlds: ~mods files + configs + .disabled,
      'stash' = the options kept aside; R2Profile: files, .old, Lovely dirs tree) and scan_folder() -> (folder, owned names) (Deadlock, CrossWorlds); R2Profile has backup_extra /
      restore_extra (its mods.yml line). modmgr_engine._keep_old_version(mgr, id) is called right before every self.remove(...) inside Deadlock.install, CrossWorlds flat +
      Blue Star install, R2Profile.install_package and R2Profile.install.
      Profiles: save_profile / apply_profile / delete_profile / profile_names / profile_info / profile_report_text; stored in store.extra['profiles'] {name: {saved, mods: {id: {name,
      enabled, options}}}} (Store keeps extra on save). apply_profile only switches mods that are installed, leaves mods not in the profile, reports missing ones.
      Dependencies: dep_key, missing_deps(mgr, entry, also=()) (loader packages 'bepinexpack'/'lovely' ignored; needs mgr.installed_names), dependents(mgr, id), missing_text.
      Clean-up: find_orphans (names under scan_folder not owned; .disabled counted as the owned name; '.toolbox-' files ignored), find_missing, find_duplicates (normalized name -
      version words and '(already installed)' removed - or identical files by size + md5 of first/last MB), findings(mgr), quarantine(mgr, path) moves a stray file to
      <DATA_DIR>/modmanager/stray files/<key>/<rel> (never deletes). InstallClock(now): start(bytes) / tick(pct) / eta() (over the last 12 samples) / finish() / abort() /
      wait_estimate(sizes) (bytes/s learned, else average time per install, else None); fmt_eta.
      modmgr_windows.py (new): ProfilesWindow, CleanupWindow (both Toplevel of a ModTab, work through tab.current_manager(); actions refused while tab.refuse_busy()).
      tools/modmanager.py: ModTab.build_extras_row (search entry + counter, 'Go back to earlier version', 'Profiles...', 'Clean up...', the backup box; R2ModmanTab adds 'Install what
      it needs' through build_extra_installed_buttons / pick_extra); refresh_installed = detect_existing + fill_installed(); fill_installed keeps ALL mods in inst_ids (row iid =
      index in it) and only inserts those match_search() accepts, so update checks / update all / selection helpers still see every mod; m['_needs'] and '(needs N)' in the state;
      rollback_selected runs restore_backup through tool.background; remove_mod warns with mx.dependents. R2ModmanTab.install asks before queueing a Thunderstore mod whose detail
      has missing dependencies (also counts mods already in the queue); install_needed queues the missing ones. Queue: job['bytes'] (job_bytes(detail, choice)), ModTab.clock,
      bar_tick (the 'bar' message; refreshes the queue label at most once a second), time_left_text / waiting_text, sync_job uses clock.pct() for a smoother Jobs progress.
      registry.TAB_ENTRIES: tiles for PDF editor 'ocr', Mod manager (deadlock, r2modman, crossworlds), Paint (paint, sprites, anim), Soundboard (sounds, voice);
      ModManagerTool.TABS declared. clean_cache.py / clean_cache.bat (new, project root). modmgr_engine.MOD_NOTE['crossworlds'] reworded. about.py: VERSION 32.3.
      Not done (32.4): Blue Star .json text merging and LogicMod (UE4SS) mods; testing with real mod.ini mods; real LoversLab '?do=download' pop-up (saved pages never contain it).
      Not done: load order by renaming Deadlock pakNN slots (profiles cover which mods are on, and the options).
      Tests: test_v323_backup / extras / ui / tabtiles / cleancache; test_v200_notes now also rejects text written to the maker (first person, 'send me', 'you requested' ...).
v32.4: MOD MANAGER: LOAD ORDER (DEADLOCK), START WITH A PROFILE, PROFILE CODES, KEPT VERSIONS WINDOW, DEPENDENCY UPDATES; PYCACHE OUT OF THE FOLDER.
      modmgr_extras.py additions (no Tk): backup_overview(mgr) (every mod that has kept versions, also removed ones: id, name, installed, backups, size; biggest first), delete_backup(b),
      delete_all_backups(mgr) -> bytes; profile_to_code(mgr, name) / profile_from_code(mgr, code) ('TBXP1:' + urlsafe base64 of zlib json {game, name, mods}; whitespace ignored; refuses
      another game, junk, > PROFILE_CODE_MAX chars, > 4 MB when unpacked (decompressobj max_length), takes at most 2000 mods; a name already taken gets ' 2', ' 3'...);
      with_dependency_updates(mgr, mods, has_update) (installed mods the picked ones need that have an update, needed first, loops safe); load order for Deadlock: load_order(mgr)
      (mods whose files are all pakNN_dir.vpk and present, winner = lowest slot first), plan_order(mgr, ids) (the slots those mods use are shared out again in the new order; other
      files in addons keep theirs), apply_layout(mgr, layout, undo) / apply_order(mgr, ids) / undo_order(mgr) / can_undo_order(mgr) / recover_order(mgr).
      JOURNAL (order-journal-<key>-<sha1(root)[:10]>.json in <DATA_DIR>/modmanager/): written (fsync + os.replace) BEFORE the first rename: {phase 'A'|'B', moves [{from, tmp, to}],
      files {id: [names]}, undo {before, after}}. Phase A: every file steps aside to <from>.tbx<k>; a failure puts them back (journal removed, ModError 'close Deadlock'). Then phase is set
      to 'B' and written, then tmp -> to. recover_order rolls FORWARD only (phase A: files still at 'from' step aside, phase set to B and written; phase B: only tmp -> to; a 'from'
      is never touched after phase B because it can hold another mod's file) and then _finish_order stores the new files lists + store.extra['order_undo']. Called from
      Deadlock.install and Deadlock.adopt_existing (before free_slots) and when the Load order window opens. Undo is refused when mods were installed/removed since (file lists differ).
      modmgr_windows.py: BackupsWindow (Kept versions), LoadOrderWindow; ProfilesWindow got 'Switch and start the game' (tab.can_start_game / start_game; refused while tab.run_state != idle,
      not started when the switch had a failure), 'Copy as a code', 'Add a profile from a code...'. tools/modmanager.py: ModTab.open_backups / open_load_order / can_reorder (Deadlock only)
      / can_start_game + start_game (GameBananaTab -> launch, R2ModmanTab -> launch_modded) / status_text / expand_updates (R2ModmanTab uses with_dependency_updates; begin_update calls it).
      main.py sets sys.pycache_prefix to %LOCALAPPDATA%\Toolbox\pycache (or ~/.cache/Toolbox/pycache) when run from source, unless PYTHONPYCACHEPREFIX / -B / frozen.
      test_v15ui: the 'never backwards' check starts at the first determinate sample AFTER the indeterminate phase (the bar is determinate at 0 before the engine starts and wanders while indeterminate:
      the old check failed about 1 run in 8 under load; the app itself does not move the bar back).
      CI: .github/workflows/windows-tests.yml (repo only) has a 'build' job on every push: build.bat, then checks that UnRAR.exe, modmgr_extras and modmgr_windows are in the exe and that it runs 25 s.
      tests/run_all.py (repo only) logs each test's output to a file and lists programs a test left running.
      Tests: test_v324_backups_codes / ui / loadorder / orderui / pycache / rar_bundled.
      Not done: Blue Star .json text merging and LogicMod (UE4SS) mods (needs a mod that uses them); the real LoversLab '?do=download' pop-up.
      Added after the list above: extfiles.browser_pids(exe) / kill_browser(exe) (processes started from exactly that file, then modmgr_engine.kill_pids: terminate, wait, kill) and the
      'Close <browser>' button per row in tools/browserext.py (askyesno first; 'is not running' / 'closed, press Install' in the steps box). soundboard_engine.Mixer counts what it does
      (mic_blocks, mic_peak, mic_passed, out_blocks; report()); voice_path_report(rep, voice_on, cable_found) -> (first problem, lines); SoundboardTool.voice_path_text /
      pick_default_mic (also used by setup_for_discord; VoicePage._toggled uses it when switched on without a microphone); 'Check the way of my voice' button. NOT verified on real
      Windows audio: why a microphone would not reach CABLE Input on the person's PC; the report is there to show which step stops.
      FOUND on the person's PC (computer-use test, installed 32.3): the Soundboard tab's 'Microphone volume' slider was at 0%; Mixer mixes `mic * mic_volume`, so the voice went in (level meter moved) and nothing came out
      (Windows 'CABLE Output' test read 0%; after the slider was raised it read 21%). Fix: SoundboardTool.raise_mic_volume() (0% -> 100%) is called when the voice changer is switched on (VoicePage._toggled), from
      apply_audio when it is on and a microphone is picked, and from setup_for_discord; Mixer.report() carries mic_volume and voice_path_report names a 0% volume. Test: test_v324_micvolume.py.
      launcher.Launcher._root_destroyed: <Destroy> on the root stops the tray icon (pystray's thread is not a daemon: a window destroyed any other way than quit() kept the process alive;
      this is what made 10 tests hang after printing their result on the Windows runner).
      Tests: test_v324_closebrowser / voicepath / trayexit.
      Mic tools (id stays "Soundboard"; registry name/short "Mic tools", icon "microphone" = menu._glyph_microphone). New files: sfx_engine.py (Openverse audio search, source=freesound, https only, SECURE_PREFIXES lets
      the tests use a local server; category=sound_effect returns 0 results and a plain search also returns music, so it is not used), tools/soundsearch.py (SoundSearchWindow; adding = SoundboardTool.start_adding with ("sfx", url) jobs,
      title/page kept in sfx_meta), character_engine.py (ElevenLabs / FakeYou / Rvc providers with voices() / change() / speak(), decode_reply, frames_to_wav16k), tools/charactervoices.py (CharacterPanel at the end of the
      Voice changer tab; hidden until the key / the RVC folder is set; provider_factory is the test hook, assign a staticmethod). Mixer.begin_capture / end_capture / mic_hold record the microphone before the effects.
      apikeys.KEYS has elevenlabs and fakeyou (optional). Real, checked here: Openverse search and download. NOT verified (no key / throttled / not installed here): ElevenLabs voice changer and speak against the live service
      (endpoints from its documentation; PCM 16 kHz asked first, mp3 fallback), FakeYou (its voice-conversion endpoints returned 404 and anonymous speak is throttled: only the typed-line path is built, with a token),
      RVC: rvc_setup.py installs a private Python 3.11 (NuGet package "python" 3.11.9: python.exe + pip, no installer) into DATA_DIR/rvc/python, then `pip install "setuptools<81" infer_rvc_python` (setuptools because the engine's pyworld imports pkg_resources, which the NuGet Python lacks: found on a real PC at the first warm-up; wheels only; the earlier
      choice rvc-python needs fairseq, which has to be compiled on Windows) with torch from the CUDA index first when the graphics-card box is ticked, downloads rmvpe.pt (scanned), writes rvc_run.py (RUNNER: BaseLoader,
      generate_from_cache with an array so no ffmpeg is needed, rmvpe pitch) and runs it once with --warmup (downloads HuBERT into rvc/hf). Voices: Hugging Face API search ("<words> rvc", sorted by downloads), .zip
      or .pth files of 5-400 MB, unpacked into rvc/voices/<repo>/<file>. scan_checkpoint reads a voice file's pickle with an unpickler that cannot call anything (find_class allow-list) and is run before every download is kept and before every conversion.
      Verified here: the scan on a real community voice (Mario) and on rmvpe.pt (both pass) and on a malicious test file (refused, not run); pip resolution of infer_rvc_python on Linux; Hugging Face search/listing/download
      with real addresses. NOT verified: the pip install and the NuGet Python on Windows, the real conversion (the sandbox refused to load a downloaded voice file, so the runner has never been run), the HuBERT/rmvpe warm-up.
      The rest (ElevenLabs, FakeYou) is as described above, and all of it on Windows until CI runs.
      Character voices in the grid: VoiceState.characters {key "\u266a name": {provider, voice, name}} (saved as "characters"; add_character/remove_character; tiles() marks them "character"; they are not presets:
      never in all_presets/load_preset). VoicePage.pick_key -> pick_character -> CharacterPanel.select_voice (switches service, reloads the list, picks the voice again via _want); add_character_voices(provider, [(id, name)]);
      char_key lights the tile. Downloaded RVC voices are added right away; CharacterPanel(page=...) adds the "Add the picked voice to the voice grid" button. Test: test_v324_gridvoices + the grid part of test_v324_micui.
      Tests: test_v324_characters (engines against a local fake server), test_v324_micui (rename, search window, character card, RVC install/voices buttons), test_v324_rvcsetup (safety check, install steps with fake downloads/programs, voice search and download).

v32.5: SPICYCHAT (HIDDEN TOOL WITH A BUILT-IN BROWSER). (32.4 was never published, so this version also carries everything listed under v32.4; its release notes are the 32.4 notes under the new number. SpicyChat is a hidden tool, so it is deliberately not in the release notes.)
      Unlock: type the code `Sp1cy` in the admin password prompt (achievements._HIDDEN -> "spicychat" -> Launcher.on_hidden_code sets settings.secret_spicychat; same mechanism as the CYOC reader's code). Exact spelling, spaces around are ignored.
      registry.py entry "SpicyChat" (secret "secret_spicychat", icon "spicychat"); menu._render_icon_image draws the symbol from spicy_logo.logo_mask(): a white speech bubble stored as a smooth 420 px mask (base64 PNG in spicy_logo.py), made from the picture the person gave (cleaned up and enlarged), centred on a dark rounded tile at 56% of its height.
      tools/spicychat.py: SpicyChatTool (BaseTool, the browser fills the window; started 150 ms after opening) around SpicyChatTab: spicychat.ai in the Microsoft Edge WebView2 engine through the `tkwry` library (requirements: tkwry, Windows only; build.bat and make_installer.bat add --collect-all tkwry; the CI exe check looks for "tkwry").
      tkwry's WebView is a child window of a Tk frame (winfo_id -> HWND): WebView(host_frame, ...) then web.pack() (which packs the host frame and starts the native view). `import tkwry` happens in SpicyChatTab.start() only, so a copy without the library (and Linux, where tkwry has no wheel) just shows the fallback.
      Bar: back / forward / reload / Home, address bar (clean_address: http(s) only, a bare host gets https://, other text becomes a DuckDuckGo search), Go, "Open in my browser" (the page it is on), "Log out and clear" (asks first; WebView.clear_all_browsing_data, then Home).
      The login and cookies live in DATA_DIR/spicychat_web (WebSession(data_directory=...)): the SAME folder the first version of this browser (a tab inside the CYOC reader, built earlier in 32.5) used, so an account set up there carries over. It is separate from the normal browser, not part of the backup export, and removed when the user data is cleared.
      Safety: only http/https/about:blank load (navigation_policy), links that want a new window open in the same view (on_new_window answers Deny at once and loads the address itself: a sign-in that relies on window.opener may not complete, e-mail login is unaffected), downloads and the JS bridge are not enabled, nothing is shared between the page and Toolbox.
      No WebView2 runtime / creation failure (on_creation_failed or an exception while creating): the tool shows the reason, "Open SpicyChat in my browser" and "Get the WebView2 runtime" (Windows) and disables the toolbar buttons.
      NOT verified: logging in to and using the real spicychat.ai on a real PC. The Windows test run (CI, which has the WebView2 runtime) starts the real browser against a local web server and checks title, address bar, back button and tab switching; everything else is tested against a fake `tkwry`.
      Tests: test_v325_spicychat (fake tkwry: address rules, buttons, redirects of new-window links, log-out, failure box, the tool, the code hash, the tile; on Windows the real tab), test_v325_unlock (real launcher and password prompt).

v35.0: E-LEARNING TOOL, SEARCH LOCK ON ARROW KEYS, SEARCH BAR / + ABOVE THE TASKBAR, CARD GAMES + DAILY CHALLENGE (the arcade is open now), SPEED PASS. (The arrow-key lock and the Card games are hidden things, so they are deliberately not in the release notes.)
      First-start windows: apikeys.KeysWindow and firstrun.FirstRunWindow keep the title on top and Done / Skip (and the message line) at the bottom; the list in between is a scroll.ScrollFrame (self.scroller) sized by the new ScrollFrame.fit_dialog(dlg) = as tall as its content but at most screen height - 150 px - the rest of the window (min 220 px), resizable vertically; wheel / scrollbar through the shared handler. Test: test_v35_firstscroll (1000 px and 560 px screens).
      Search lock: launcher._menu_key: any arrow key sets search_lock_until = now + SEARCH_LOCK_S (30 s); typing on the home screen does not start the search while it is locked (the Konami detector keeps seeing the keys). Constants ARROW_KEYS, SEARCH_LOCK_S.
      Taskbar: taskbar.py (lift(view, bar, autohide, scale) is a pure function: lifts in steps of 8 px with 8 px of air, capped at min(34 % of the window height, 2.5 x the bar thickness); read() asks shell32.SHAppBarMessage (ABM_GETSTATE, ABM_GETTASKBARPOS), cached 1 s, None off Windows; inset_for(view, scale, probe) = how far the bottom of the menu canvas must rise; an auto-hidden bar counts as 48 px x DPI). Launcher.bottom_inset / _check_inset (window <Configure> and a 2 s loop, Windows only; redraws the grid when the value changes); menu.ToolGrid._taskbar_lift (capped at 50 % of the height) is subtracted in _sb_dims and added to the bottom room in _sb_rooms / _plus_rooms.
      E-learning: elearning.py (no Tk: cards, spaced repetition = SM-2-like with learning steps 1 min / 10 min and Again / Hard / Good / Easy, Deck with queue / counts / save, decks in DATA_DIR/elearning/<id>.json, parse / import (CSV, TSV, JSON, "front - back" text) / export, typed-answer check with Damerau edit distance, quiz maker, history / streak / forecast), tools/elearning_tool.py (ElearningTool: deck bar, tabs Study / Quiz / Cards / Progress; setting key "elearning"; saves 1.5 s after a change and when leaving), registry entry "E-learning" (icon "cards" = menu._glyph_cards).
      Solitaire: arcade_engine.Solitaire (Klondike, draw 1 or 3, 300 undo steps, hint, auto-finish, scoring), tools/arcade_games.SolitaireApp (drag with the mouse, double click / right click sends a card up, hint outlines, win fountain, game kept in cfg["solitaire"], draw mode cfg["solitaire_draw"]), arcade.ORDER has 10 games (5 + 5), cover_solitaire.
      Card games (arcade entry "Solitaire" is now "Card games", ORDER key "cards"): tools/cardgames.py = CardsHubApp (the screen with 7 tiles, level buttons for the games that have levels, Play) + FreeCellApp, SpiderApp, PyramidApp, TriPeaksApp, BlackjackApp, HigherLowerApp; Klondike stays SolitaireApp (arcade_games.py, key "solitaire"). Rules in cards_engine.py (no Tk). Card drawing is shared in tools/cardart.CardArt (smooth polygon suit glyphs - drawn with an outline of their own colour, because Tk drops the right/bottom pixels of an unoutlined polygon and the clubs/spades looked off-centre -, pip layouts for 2-10, J/Q/K = corner rank + corner suit + a small crown / tiara / feathered cap + ONE big suit symbol (no inner box, no big letter); scales with CW).
      V35 round 3 (same folder): (1) Blackjack has NO chips any more: cards_engine.Blackjack(rng, record, best_streak) has no bank / bet; phase "over" until Deal; results are names ("win", "blackjack", "push", "lose", "bust"); record {"win","lose","push"} + streak / best_streak kept in cards cfg ("bj_record", "bj_streak"). (2) Card sounds: card_sound_data.py (about 350 KB, CC0 "Casino Audio" by Kenney, from opengameart.org, converted to 22.05 kHz mono WAV, zlib + base64) is merged into arcade_audio's tables; arcade_audio.CARD_MAP turns every old beep name into a card sound kind (place / slide / shove / fan / shuffle / pack) with random variants (card_sound, play_card); cardanim plays a shuffle / fan when 20 / 6 or more cards are dealt. Credit: Kenney (kenney.nl), CC0 - no attribution needed, mentioned here anyway. (3) Corner of a card = rank only (no little suit symbol). Because of that a face-down covered card only shows its colour (spade vs club). (4) Pyramid: the waste shows up to 3 earlier cards fanned to the left (PyramidApp.FAN) plus the count, so the previous card no longer looks discarded.
      Card games screen = tools/cardhub.py: CardsHubApp is a 4 x 2 grid of picture tiles (Daily challenge first; Klondike, FreeCell, Spider, Pyramid, TriPeaks, Blackjack, Higher or Lower), pictures drawn with MiniArt(CardArt) on a Canvas (no picture files), level chips drawn on the tile (click = level, click elsewhere = play), RewardBar (the dynamic bar: 10 reward markers, gold fill = running streak, dim fill = best streak, the next reward pulses, headline "Next reward: X - N more daily challenges in a row", hover shows the reward text). DailyApp (id "daily", PARENT "cards") = today's challenge + Play, streak / best / total, 14-day dots, reward pickers (card backs, table colours, cursor trail on/off + style, rainbow logo, cursor skin), locked things show the day they unlock.
      Daily challenge: daily_engine.py (pure: challenge(day) = game + level + seed from the date, rotating klondike / freecell / spider / pyramid / tripeaks, seeds only from the solved pools; streak / complete / REWARDS: 1 crimson + emerald backs, 2 ace cursor, 3 cursor trail, 5 rainbow logo, 7 gold + onyx backs, 10 more trail styles, 14 table colours, 21 joker cursor, 30 golden victory + crown cursor, 50 golden arcade title; rewards unlock by BEST streak and stay), daily_store.py (system settings "daily_challenge" and "reward_style"), tools/carddaily.py (DailyMode mixin for CardGameApp and SolitaireApp: setup_daily reads tool.daily_ctx, forces seed and level, no saving, no cheats, Restart instead of New game, win -> daily_complete -> flash on the Daily screen -> back to it), cursor_trail.py (small click-through Toplevels with -transparentcolor, Windows only, off with reduce motion), title_colors.TitleBar.logo_sync / logo_changed (rainbow shimmer), rewards_apply.apply_all (started 0.7 s after launch and after every reward / switch), CardArt.apply_style (card back + table colour) and gold_sparkles (golden victory), ArcadeTool.gold (golden arcade title), cursor_art s_ace / s_crown / s_joker + cursor_skins.REWARD_NAMES, settings cursor card shows the reward skins.
      Mini arcade is open from the start (registry entry has no "secret"). The cheat code (Konami) now only counts INSIDE the arcade (Secrets.in_arcade() = tool.KONAMI) and sets "secret_arcade_cheats": cheat buttons ("star" buttons from silly_base.App.install_cheat) appear in Snake (ghost snake), Invaders (calm aliens), Pac-Man (freeze ghosts), Pinball (ball saver), Pong (big paddle), Minesweeper (show mines), Tic-tac-toe (best move), Blackjack (see the dealer's hand), Higher or Lower (peek at the next card). Not in daily challenges. Animation banner + the achievement text say "CHEAT BUTTONS UNLOCKED IN THE MINI ARCADE". Pong now plays sounds (paddle ting, wall tick, point coin; Sound tick box). Arcade code keys: ArcadeTool.code_in_progress stops the Enter that ends the code from starting a game.
      Silly: tools/silly_tiles.py: the grid is 4 wide, every thing is a drawn picture tile (Tile canvas, still has text / config / cget / invoke like the old button so the snow switch and tests work).
      NOT verified on a real Windows PC: card sound playback / volume (winsound), the cursor trail (click-through and see-through windows, speed), the rainbow logo performance, the new reward .cur cursor skins, smoothness of the animations, PyInstaller picking up the new modules (build uses --collect-submodules toolbox_app), tile drawing on high-DPI screens.
      Tests (new / changed): test_v36_daily_engine, test_v36_daily_ui (daily flow for every game, rewards, cheats, sounds, hub, logo), test_v36_silly_grid; changed: test_v35_cards_engine and test_v35_cards_ui (chip-free blackjack), test_v342_arcade, test_v342_secrets, test_v35_searchlock (cheat code only inside the arcade), test_v25_silly_ui.
      V35 round 4 (same folder): (1) Card customization: new screen CustomizeApp (tools/cardhub.py, ID "customize", PARENT "cards"), opened by the wide "Customize your cards" button under the tile grid of the hub (and from the Daily screen). Only CARD cosmetics live there: card backs, table colour, card faces, four-colour deck, "When you win" sparkles (gold / rainbow / none), reset. The Daily screen no longer changes anything: it only lists the milestones. (2) Cursor trail, cursor skins and the rainbow logo moved to Settings > Appearance (settings._build_trail_card, cursor skins card shows the secret skins OR the reward skins, Title colours card is shown with the secret OR the "logo_rgb" reward; the TEXT colour card and the other title options stay behind the secret). (3) 19 milestones in daily_engine.REWARDS (by BEST streak): 1 Crimson cards, 2 Ace skin, 3 trail, 4 four-colour deck, 5 rainbow logo, 7 gold back, 9 streak shield, 10 trail styles, 12 neon + sunset backs, 14 table colours, 17 suit + snow trails, 21 Joker skin, 25 second shield, 30 golden win sparkles, 40 card faces, 50 golden arcade, 60 rainbow win, 75 royal + ivory backs, 100 Centurion (prism back). Streak shield: forgives exactly one missed day (max 2 held; daily_engine.shield_saves / complete); rank titles (Newcomer ... Centurion) shown on the hub bar. RewardBar shows 8 markers at a time with arrows. cursor_trail: each trail point has a stable number so glyph / colour do not flicker. (4) SOUNDBOARD KEY BINDS: soundboard_keys.py (ComboTracker = pure logic: modifiers + key -> sound, capture of a new bind, Esc cancels; GlobalKeys = pynput listener that sees keys in every program) + SoundboardTool (right-click a sound: Set a key / Change key / Remove key; the tile shows the key; saved in the soundboard config under "binds" = {sound id: {"id": "ctrl|key:f5", "label": "Ctrl+F5"}}; one combination = one sound, assigning it again moves it). The keyboard is only listened to while at least one key is bound (or one is being set) and stops in shutdown() / destroy(). Without pynput (or with no display) the keys work only inside the Toolbox (Tk bindings, keys_mode "window"). A bare key (no Ctrl / Alt / Shift) does not fire while the focus is in a text box of the Toolbox. After a key is set a question asks once per run whether to keep the Soundboard running in the background (BaseTool.keep_open_request, set by the launcher in open_entry / start_in_background, calls launcher.set_keep_open(entry, True) = same switch as "Keep open when I go back to the menu" in the tool's right-click menu); go_back() with keep_alive leaves the listener on, so the keys keep working behind the menu or another tool. Tip for users: Settings > Tools > "Launch when Toolbox launches" makes the keys work from the start. NOT verified on a real Windows PC: the global keys while a game / other program has focus (pynput needs no admin rights, but programs running as administrator do not pass keys to a normal program), key names on non-English keyboards, the popup wording on a high-DPI screen. Tests: test_v36_soundboard_binds (new), test_v36_settings_rewards (new), test_v36_daily_engine / test_v36_daily_ui (updated).
      V35 round 5 (same folder): (1) Classic right-click menu: the November 2026 Windows 11 update (KB5132061, builds 24H2 / 25H2 / 26H2) stopped honouring the single key {86ca1aa0-...} - a second key {51668040-5e31-4023-bbe3-149163bd80f1}\InprocServer32 (empty default) is needed as well. winintegration.CLASSIC_SUB2 / CLASSIC_KEY2 and registry_engine.CLSID_MENU2 (the "classic_menu" quick fix has two ops now; fix_state is "partly" when only the old key is there, turning it on completes it, turning it off deletes both). classic_menu_state() = both keys set. On Windows without that update the second key does nothing. Shift + right-click still opens the full menu on any build. NOT verified on a real Windows PC (no Windows 11 with that update here): that both keys really bring the menu back after the update, and that a later update does not break it again. (2) Explorer Tools > Cleanup: button "Clean as administrator..." (tools/cleanuptab.py CleanupTab.clean_as_admin / runnable_admin; shows "Running as administrator" and is off when Toolbox already is). It does NOT restart Toolbox: cleanup_engine.run_elevated(ids) starts a windowless helper through ShellExecute "runas" (registry_engine._shell_runas, same as the Registry helper; waits up to 30 min), main.py handles the flag --toolbox-elevated-cleanup -> cleanup_engine.elevated_main(job) (job = base64 JSON {ids, out}; refuses unknown ids and non-admin; cleans with admin=True; writes {freed, removed, skipped} to toolbox_cleanup_<pid>.json in TEMP only - any other path or name is ignored). The tab shows the result in front of the new scan (self.lead); No at the Windows prompt = nothing deleted. NOT verified on a real Windows PC: the permission prompt, the frozen exe starting as the helper (needs the same exe path), cleaning of the admin lines. Tests: test_v36_cleanup_admin (new), test_v30_winmenu / test_v25_registry_engine (updated).
      V35 round 6: FreeCell "can't move a stack onto an empty column": the engine rule is the original one (cards_engine.FreeCell.capacity(dst) = (free cells + 1) x 2^(empty columns other than the destination); a run longer than that is refused, a run that fits moves to an empty column - checked with real drags, tests/test_v36_freecell_empty.py). What was missing was feedback: TableauApp.release() calls refused(d) when a drop finds no target; FreeCellApp.refused says "Not enough room for N cards at once: with X free cells and Y other empty columns you can move M cards." in the hint line (only for a run dropped on a column it would fit on by colour and rank). Not changed on purpose: no partial moves, no moving more than the original allows.
      V35 round 7: warning before losing an unsaved board. Only the DAILY challenge board is never saved (CardGameApp.save_state returns for a daily; normal games are saved after every move, so they get no warning). DailyMode.daily_has_progress() (daily, not won, at least one logged move / game.moves) and daily_ok_to_drop(what); ArcadeTool.ask_unsaved(what) (messagebox.askyesno, default No, replaceable via ArcadeTool.confirm_unsaved), unsaved_board(), leave_board(go) used by the three back-button variants in open_game, and the check at the start of ArcadeTool.go_back (the tool's own Back to menu: No = stay) and of CardGameApp.new_game / SolitaireApp.new_game (the Restart button and the N key: "restart"). NOT covered: closing the Toolbox window, a tray exit or switching tools with the swap button (those do not go through go_back). Tests: test_v36_daily_leave (new).
      V35 round 8: Live (experimental) character voice, Save as MP3, Add to the soundboard (Mic tools > Voice changer > Character voices). Live is RVC only and only in "Change my voice" mode. character_live.py (no tkinter): PhraseCutter (20 ms windows, RMS over max(250, 3.5x the learned room noise), 3 loud windows start a phrase, 0.25 s pre-roll, 0.45 s of quiet ends it, 7 s maximum, under 0.3 s of speech is dropped), LiveSession (one worker program, 3 threads: writer, stdout reader, stderr tail; at most 3 phrases wait, the oldest is dropped and counted as skipped; delay = time from the hand-over to the answer), PhraseQueue (converted phrases play one after another, 3 max), SessionLog (phrases joined with 0.25 s gaps, max 3 minutes, this is what Save/Add keep after a Live session). The worker (LIVE_RUNNER, written to the engine folder as rvc_live.py by write_live_runner) keeps the BaseLoader and the voice loaded (preload_models=True): stdin/stdout framing = 4 bytes big endian length + a 16 kHz mono wav (length 0 = quit); it answers READY once, then one framed wav per phrase; an error is 0xFFFFFFFF + a framed message; the real stdout is duplicated and fd 1 is pointed at stderr so library prints cannot corrupt the stream. live_command() repeats the checks of Rvc.change (file exists, scan_checkpoint, check_install). Mixer.begin_tap(fn)/end_tap(): fn gets every microphone block (48 kHz stereo int16 bytes, from the audio thread, before any voice effect), the real microphone is held out of the output (mic_hold) and _hold_since is 0 so the 60 s recording safety release does not apply. CharacterPanel: Live button (live_btn) + explanation (live_note), _mic_block (audio thread) -> cutter -> LiveSession.send_phrase; _live_tick (Tk, every 80 ms) takes results from _inbox, plays them with mixer.play("character-voice-live") one after another, keeps last_frames = the session log, shows the count/delay/skipped; a phrase problem stays on screen for 6 s. Live stops when another voice is picked, the service or mode changes, the list is reloaded, the worker dies, or the card is destroyed. Save as MP3...: ce.export_audio(frames, path) (ffmpeg libmp3lame -q:a 2, or a plain .wav; no ffmpeg = message that points to .wav) on the background thread; Add to the soundboard: ce.frames_to_wav48 -> lib.new_wav_path() -> lib.add_wav(..., source "character voice"), grid refreshed and undoable like other adds. Both work on last_frames (a normal recording, a typed line or a Live session). UNVERIFIED on a real PC: the real RVC worker (speed and delay on the person's CPU/GPU, first-load time), the microphone hold in Live with real devices, MP3 encoding through the bundled ffmpeg. Tests: test_v36_live_voice (new; uses stub soundfile/infer_rvc_python modules to run the real worker script).
      Card animations (V35): tools/cardanim.py = CardAnim mixin (MRO CardAnim, CardArt, ArcadeGame; used by CardGameApp and SolitaireApp). card()/back() record what is drawn; before an action the games take snap(), after it animate(old, origin, ghost_to, fresh, stagger, undo) probes the new layout (draw() into a no-op canvas), matches old and new cards by value (face-down by nearest), and tweens them (outCubic, ~0.15-0.42 s by distance, flip squeeze 0.22 s). Unmatched new cards fly from origin (stock / shoe / above the board), vanished cards fly to ghost_to (foundation, finished-run slot, stock on undo) or stay put. A press, a new action or a new game calls end_anim() (finish at once); a drop on nothing slides back from the pointer (drag_snap). The win fountain and auto-complete wait for the last animation. Per-game hooks: stock_pos(), vanish_pos(undo), deal_origin(). Tests: tests/test_v35_cards_anim.py.
      Seeds that can always be won: every deal of Klondike / FreeCell / Spider / Pyramid / TriPeaks is dealt from a seed (cards_engine.det_shuffle = splitmix64 Fisher-Yates, identical everywhere) taken from cards_seeds.POOLS[game][level] (cards_engine.pick_seed). The pools were built offline: a solver plays each seed to a win and the win is replayed through the real engine classes (tests/cards_solver.py, spider_solver.c, gen_pool.py, build_seeds.py are the dev tools; nothing of them is shipped). Levels: Klondike easy (draw 1, seeds where simply following the Hint button wins) / normal (draw 1) / hard (draw 3); FreeCell easy (4 cells, quick to solve) / normal (4 cells) / hard (3 cells); Spider 1 / 2 / 4 suits; Pyramid easy (unlimited redeals) / normal (2) / hard (0); TriPeaks easy (K-A wrap) / hard (no wrap). Blackjack and Higher / Lower have no levels and no seeds (games of chance). The level is chosen on the Card games screen and with the Level button in the game (cfg["cards"]["level"][game]); a game in progress is saved as seed + level + the list of moves and replayed on pick-up (cfg["cards"]["save"][game]; a save that does not replay or whose seed is not in the pool is dropped); Klondike keeps cfg["solitaire"] (state + deal_seed + level; an older save without a seed is dropped). Blackjack keeps the bank (cfg["cards"]["bj_bank"]), best streak of Higher / Lower in cfg["best"]. Navigation: the arcade's own back button reads "All card games" inside a card game (class attribute PARENT = "cards") and "All the games" everywhere else.
      Speed: core._CFG memory cache of the settings file (stamp = mtime_ns, size, inode; load_config returns a fresh copy, peek_config the shared read-only dict used by system.get_settings; save_config updates the cache) - before this one menu redraw read the file about 96 times. menu icon cache: DATA_DIR/iconcache/v<VERSION>_<sha1>.png (43 icons: 158 ms first render, 9 ms afterwards; other versions' files are pruned), _gradient_tile (same pixels as before, built without per-pixel loops). snow.Snow frame governor (MAX_FRAME_MS 110, DUTY 0.2: the pause between frames grows when a frame is slow, never above 110 ms or below 45 ms). Lazy imports: imageio_ffmpeg (core), requests (killswitch, update, avatars), urllib.request (spotify, automation, malware_engine, widgets_extra) - requests / ssl are no longer loaded at start; tools.silly is only imported at start when DATA_DIR/silly/desktop_icons.json exists (an interrupted earthquake). ArcadeGame.animating(): the loop only repaints while the game says the picture moves (2048: while a move animation runs; other games keep True): 2048 idle CPU 20 % -> 5 %.
      NOT verified: everything that needs the real Windows PC: the taskbar position / auto-hide detection and the lift on real taskbars (also at 125-200 % scaling and a taskbar on the top / side), the arrow-key lock in real use, Solitaire and E-learning by hand on Windows, the icon cache and the speed gains on real hardware, the snow governor on a slow computer. The PyInstaller exe and the installer were not rebuilt here.
      Tests: test_v35_searchlock, test_v35_taskbar, test_v35_solitaire, test_v35_cards_engine (rules + replays a sample of every seed pool), test_v35_cards_ui (every game played with real mouse events, hub navigation, saving), test_v35_elearning (engine), test_v35_elearning_ui, test_v35_perf; changed: test_v342_arcade (10 games). test_v200_notes and test_update print a harmless background-thread error (same on v34.3).

V36.0: CALCULATOR + WIKI TOOLS, MORE USELESS-BUTTON TRICKS, DAILY REROLL DICE + 17 MORE STREAK REWARDS, PAC-MAN RANDOM MAZES (new tools, so a new main version; folder "toolbox v36", copied from v35.2; release_notes.txt carries the 35.1 and 35.2 lists too).
      Calculator (registry "Calculator", icon calculator, TOOL_SETTINGS ("calc_prefs",), TAB_ENTRIES calc / units / distance): calc_engine.py has no window code. Calculator = safe recursive-descent parser (no eval): + - * / ^ ** % mod, postfix %, !, implicit multiplication, constants, functions, ans, variables, degrees/radians, ";" or "," between arguments, a decimal comma only outside brackets, size/depth guards; errors are CalcError with plain text. UNITS (11 categories, factor table, temperature by formula), convert(). Money: Rates (RATE_SOURCES = jsdelivr @fawazahmed0/currency-api eur.json, its currency-api.pages.dev mirror, the ECB eurofxref-daily.xml; no key; parse_rates for both shapes; disk cache calc_rates.json, 12 h; BUILTIN_RATES dated 2026-12-14 when nothing was ever fetched). Measuring: Scale (line / pixels=length / map scale 1:n with dpi), pixel_distance, path_length, polygon_area/perimeter, angle_at, best_unit. tools/calculator.py: CalculatorTool; class attrs fetch / rates_path / ask_open are replaced by the tests; the fetch runs in a thread and answers with self.post("rates").
      Wiki (registry "Wiki", icon wiki, TOOL_SETTINGS ()): wiki_engine.py (PRESETS wikipedia / terraria / stardew / abiotic with their real wiki links, Library(folder) = wiki.json + images/, presets hidden (not deleted) when removed and restorable, clean_url refuses everything but http(s), book maths: place() pushes a dropped book into the nearest gap, scale_book, grab_zone top / right / move, damaged or odd saved data is cleaned on load; grab_site(url) = page title -> name, og:image / touch icon / icon -> tile, never raises). wiki_art.py draws the four preset pictures with PIL (368x184, no logos; letters on the Wikipedia picture are only drawn when the font has the glyph) and generated_tile / icon_tile for other sites. tools/webview_panel.py = WebPanel (Edge WebView2 through tkwry like SpicyChat: shared WebSession per folder DATA_DIR/wiki_web, only http/https/about:blank, new-window links load in the same view, failure box with "Open this page in my browser" and the runtime link); tools/wikitool.py = WikiTool (grid of WikiTile 184x172 like the Silly tiles, SiteDialog, SiteView = toolbar + BookShelf + WebPanel). BookShelf is a canvas drawn at 100% and scaled with dpi.scale_canvas (mouse positions are divided by dpi.SCALE). The native browser view cannot be covered by Tk widgets, so the shelf is its own band above it. Going back to the grid destroys the view; leaving the tool closes the sessions.
      Useless button (silly_engine.UselessButton + tools/silly.py): milestones 15 orbit, 55 bounce, 175 tiny, 275 balloon, 450 ring, 850 countdown; key / miss-click / wheel-scale / right-click streak / peek-a-boo / weekday reactions with their message lists. The idea of a double-click reaction was left out on purpose (test_v341 requires that there is no DOUBLE_CLICK).
      Daily dice: daily_engine REWARDS now 47 entries (17 new: dice at 6 / 15 / 35 / 70 / 165 / 235 / 340 and looks at 8 / 19 / 28 / 45 / 55 / 85 / 110 / 135 / 190 / 290), DICE_REWARDS, MAX_DICE = 3, state "dice" and "dice_used", dice_options / dice_roll(current, rng) (another game, or another level of the same game, never the same challenge), use_die, build(day, game, level, seed). daily_store: setting "daily_dice_roll" ({day: {game, level, seed}}), dice_roll_of / dice_thrown / can_throw / throw_die, challenge(day) returns the rolled challenge, the hint counter id includes the dice count. FIXDAILY (reroll) on a rolled challenge changes the seed inside the rolled game / level. tools/cardhub.py DailyApp.fill_left() builds the left panel, throw() asks first, the "Reroll dice (n)" button shows while dice > 0 and the day is not done.
      Pac-Man (pacman_maze.py + arcade_engine.Pacman): levels 1-2 keep the classic maze, from RANDOM_MAZE_FROM = 3 random_maze(rng) makes a 19x21 left/right-symmetric maze, all cells connected, with a horizontal wrap tunnel (always) or, in VERTICAL_CHANCE = 0.3 of the mazes, a vertical one. LEVEL_SPEEDUP = 0.005 is added to the ghosts' speed factor for every level on top of the existing +5 % per level (capped at level 7): the request "0.005x faster" could be read either way, change the one constant if the other reading was meant. Ghost AI: MOODS direct / ambush / flank / wander per ghost, RANDOM_TURN = 0.08 (a ghost sometimes picks another way at a crossing), random scatter / chase timing each level, random tie-breaks. Test: test_v36_pacman.
      Other: about.VERSION 36.0 and the BIOS line of secret_crack say 36.0.
      NOT verified on real Windows: the WebView2 browser in the Wiki tool (real wikis, logins, the shelf above the native view, closing the view when going back to the grid), picture grabbing and exchange rates on the real network, measuring on real pictures, how the new Pac-Man mazes and the ghosts feel, the new useless-button tricks, the dice flow with a real daily, and the 4K look of the Calculator and Wiki screens.
      Tests: test_v36_calc, test_v36_wiki (fake tkwry), test_v36_pacman, test_v36_dice, test_v36_silly_button, test_v36_daily_engine; changed: test_v341, test_v351_fixes, test_v351_cardback, test_v36_settings_rewards.
      V36.0 ROUND 2 (same folder "toolbox v36", version stays 36.0 because it was not published yet; release_notes.txt lists the visible changes, the secrets below are NOT in it on purpose):
      Clipper (registry "Clipper", icon clipper, TOOL_SETTINGS ("clipper",)): clipper_engine.py (no Tk): clean() settings, detect_encoders / pick_encoder / encoder_args (nvenc, amf, qsv, libx264), capture_command (gdigrab, 1 s mpegts segments + csv list, audio through stdin), PcmMixer (silence-filling wall-clock mixer), Buffer + Recorder (save_clip concatenates the last N seconds), Library (index + thumbnails), ClipKeys (F8 save / Alt+F8 record / Alt+Shift+C show; a bare key is only allowed for F-keys), relaunch_as_admin (ShellExecute runas; launcher.restart_app(admin=True) / poll_requests "restart:admin"). tools/clipper.py: cards / list, search, sort, favourites, toast (ClipToast), "Quick trim" = system.requests.put("openfile:Video trimmer|<path>") -> VideoTrimTool.open_file.
      Video tools: registry entry {"name": "Video tools", "id": "Video trimmer"} (the id stays so favourites, shortcuts and right-click entries keep working; news key "Video trimmer"). tools/videotrim.py is a notebook Trim / Edit; the Edit tab is tools/videoedit.py (VideoEditor, Premiere layout) on video_edit_engine.py (no Tk: Project with undo/redo and .tbxvid files, Clip / Text / Music, layout() with cross-fade overlap, export_command builds ONE filter_complex: trim, speed, flip, turn, eq, fades, concat / xfade / acrossfade, PNG text overlays made with PIL, music through adelay + amix). Preview = a low-resolution proxy render + rawvideo playback (audio through PawBackend when there is one). Capture Tool's "Trim video" tab was renamed "Video tools".
      Mic tools > Recorder: recorder_engine.py (no Tk: Project of mono float32 tracks at 48 kHz, every edit makes a new array so undo is a list of snapshots, cut / copy / paste / trim / split / silence / fades / normalize / denoise (voice_engine Denoise) / speed / cut_silence, apply_voice, mixdown, .tbxaud project = zip of json + .npy, export wav direct and mp3 / flac / ogg / m4a through ffmpeg, Recorder (backend.open_capture), Player (backend.open_playback), rvc_convert(data, voice_path, provider) through character_engine.Rvc), tools/recorder.py (RecorderPage; the tab is built the first time it is opened: SoundboardTool.ensure_recorder). Right-click > "Convert the selection / whole track" > voice changer presets (Autotune first) or an RVC voice (the .pth files in rvc_setup.voices_dir()); result on a NEW track unless "Replace the original" is ticked (config key "recorder").
      Voice changer "Autotune": voice_engine.Autotune node (detect_pitch = normalised autocorrelation through an FFT every 10 ms block, snap_note to key + scale (SCALES), a smoothed semitone shift (tau from "Correction speed") fed to an inner Pitch node; never exactly 0 so the delay stays constant) and presets "Autotune" and "Autotune (hard, pop)". NOT verified on a real voice / microphone: how natural it sounds, octave jumps on a real singing voice.
      Paint > Extend canvas: extend_engine.py + paint_extend.py (tab "extend" of the Paint tool): handles to drag the edges or ratio buttons, an on-PC inpainting model that is downloaded once after the person agrees, several versions to choose from, Apply puts the result on a new layer. NOT verified on a real PC: the model download, the quality, the speed without a GPU.
      Physical dice: dice3d_engine.py (rigid bodies: gravity, bounces off the table and walls, tumble, settle detection, the top face read from the final orientation) + tools/dice_physical.py (3D drawing on a canvas, flick with the mouse) as a tab of Dice & Coin. NOT verified: how the throw feels on a real screen.
      Aim trainer: aim_engine.py + AimApp in tools/silly_games.py (Silly tile "Aim trainer": approach rings, Perfect / Good / OK / Miss, health, speed / size / difficulty / length settings, mouse or Z + X keys).
      Quick search bar: quick_launcher.py (search over the tools and commands, calc_engine for sums and conversions, QuickKeys on soundboard_keys.GlobalKeys, default Alt+Shift+T = {"id": "alt+shift|vk:84"}, settings keys quick_on / quick_combo, Settings card with a "press the new shortcut" box and "Back to Alt+Shift+T"). NOT verified on Windows: the global key while another program has focus (a program running as administrator does not pass keys on), Windows suppressing Alt+Shift (keyboard layout switch), the bar taking the focus away from a game.
      New-star markers: news.py (NEWS = {"36.0": keys}; keys are "<tool id>", "<tool id>::<tab id>", "Silly/<game>", "Mini arcade/<game>"; the seen list is the config key "news_seen"; a first install marks everything as seen; news.reset() brings all stars back). menu.ToolGrid / menupanels / BaseTool.register_tabs (_news_setup) / silly tiles / arcade cards draw the star and a news.Tip says "Has been updated in V36. Take a look and see!". Adding a new key to NEWS for the next version is all it takes.
      Wiki fixes: BookShelf has a handle under the shelf to drag its height (wiki_engine.clamp_shelf, saved as "shelf_h" in wiki.json); the Back / All wikis buttons have a gap. Menu folders: menupanels folder-open animation no longer leaves a ghost trail (the old frame is erased before the next one).
      SECRETS OF THIS ROUND (all stay out of release_notes.txt): (1) The Mod manager tool left the normal menu: its registry entry has "secret": "secret_modmanager" and the code IDontLikeMyModManagerAndWantAnEvenClunkierOne (achievements._HIDDEN, hashed) brings it back; the release notes only say it was removed because the owner did not like it. (2) The Jeopardy tool (registry "Jeopardy", secret "secret_jeopardy", code Je0pardy): jeopardy_engine.py (no Tk: game dict + clean(), Session rules with daily doubles, wagers and a final round, Library with pictures, .jeopardy export = zip of game.json + media/, safe import, easing helpers, little wav tones), tools/jeopardy.py (My games / Edit / Play) and tools/jeopardy_stage.py (the animated 1600x900 canvas: intro, tile zoom, typewriter question, flip to the answer, count-up scores, menu panel sliding in, podium + confetti). (3) Code freeshield = daily_store.restore_streak(): a broken daily streak goes back to the best one. (4) Cheats after the Konami code: using a cheat button in the arcade switches achievements off for that game (silly_base / tools/arcade.py). (5) The stopwatch in the Clock tool has hidden Reset and Timestamp buttons behind the clock (they slide out on hover, keys R and T) and a secret achievement "Perfect" for stopping exactly on .00 that unlocks a stopwatch look (clock.py, achievements SECRETS "perfect"). (6) Default Discord key: toolbox_app/_discord_default.py holds a bot token, obfuscated (XOR + base64 pieces), used ONLY by the secret with the picture and the testers when the person has no key of their own (avatars.py). THAT FILE MUST NEVER GO INTO GIT (it is in .gitignore): GitHub and Discord scan pushes and revoke leaked bot tokens. It is still inside the built .exe, so anyone can extract it: use a bot token that can do nothing but read that one channel.
      Tests (new): test_v36_news, test_v36_quick_launcher (+ _ui), test_v36_dice3d (+ _ui), test_v36_aim, test_v36_extend, test_v36_clipper_engine / _ui, test_v36_videoedit_engine / _ui, test_v36_autotune, test_v36_recorder_engine / _ui, test_v36_jeopardy_engine / _ui and the others of this round (wiki shelf, folder trail, freeshield, stopwatch, cheats, discord default); changed: test_v27_videotrim and test_v33_captureui (the Video tools name), the tab-count and registry-count tests.
      V36.0 ROUND 3 (same folder, same version): THEMES - core.PreviewCanvas.recolor now sets bg / highlight from the palette (was a no-op, so Calculator > Distance, bgremover, collage, imgbatch stayed white); Jeopardy _retheme() runs theme.apply_theme_tree over the rebuilt team rows / grid; soundboard.ensure_recorder paints the lazily built Recorder page with theme.LAST_PAL. Jeopardy icon redrawn (menu._glyph_jeopardy). MIC LOOP - Mixer.monitor_sounds (False = the speakers get only the changed voice, not the soundboard sounds), VoiceState.monitor is ALWAYS False at start-up and is its own toggle button in tools/voicepage.py ("Playback on / off"); soundboard.apply_audio opens the monitor device when mon_on OR the voice playback is on; on its first run _fill_devices drops a saved mic when the output is the Windows default speakers and not a cable; a red warning shows when a mic is mixed into default speakers. AUTOTUNE - detect_pitch now gates at RMS 0.0008, band-passes 60-2200 Hz and compensates the window autocorrelation (works for quiet / low / noisy voices); recorder_engine.Project.add_converted mutes the original (whole-track conversion) or zeroes the converted piece so old and new voice do not play together. DICE - dice3d_engine.simulate() is a real rigid body (numpy, 240 Hz: gravity, vertex contacts with floor and walls, restitution, Coulomb friction, damping, rest detection); the whole tumble is recorded per die in World._play and played back by step(); the finished pose is turned by a rotation SYMMETRY of the die (symmetry(shape, face_to, face_from)) so the pre-decided face ends up and nothing snaps; the last 30 samples ease the last fraction of a degree. A d4 lies on a face and is read at its top corner (Shape.vertex_values, project() returns "corners" for it, Body.up_face() = the face it lies on). Dice never overlap at the end (smooth cubic xy offset). STAR HOVER - news.CHANGES (key -> what is new), news.tip_for = usual line + newline + that text, Tip label wraps at 340 px. NOT verified on real Windows: Autotune and the new Playback button with a real microphone / audio devices, how the dice feel, the colours on every scheme.

V35.2: SNAKE ACHIEVEMENTS COUNT APPLES, SCROLLING RAINBOW TITLE (patch, update without a new tool; folder "toolbox v35.2", copied from v35.1; release_notes.txt carries the 35.1 list too).
      Snake (arcade_engine.Snake): new counter .apples (reset in reset(), +1 per apple); SnakeApp reports achieve("apples_game", game.apples) on every apple instead of achieve("score", score) (an apple is worth 10 score, so the old key made 10 / 30 / 60 "apples" only 1 / 3 / 6 apples). arcade_achievements: snake_10 / snake_30 / snake_60 use the stat "apples_game"; earlier earned achievements are left as they are (nothing is taken away).
      Rainbow title: arcade_achievements.rainbow_colour(i, t) (hsv, hue = t*0.3 - i*0.075) and title_letter(state, wanted, i, t) (every other style still hands out its fixed colour list letter by letter); ArcadeTool.draw_menu uses title_letter. The Classic title stays the fixed seven colours. about.VERSION 35.2 and the BIOS line of secret_crack say 35.2. Tests: test_v352_snake (new), test_v351_achievements (snake uses apples_game).
      Streak shields (daily_engine): shield_saves(state, day) = shields > 0 and last win is older than yesterday (any number of days); complete() then adds 1 to the streak and uses ONE shield (before: only a gap of exactly one day was covered); streak() keeps the streak alive while a shield is held. Shields still come only from the four shield rewards (days 9, 25, 200, 350; capacity 2 / 3 / 4) - nothing refills them. Test: test_v36_daily_engine.
      Arcade menu speed (tools/arcade.py): draw_menu() has two layers - tag "still" (back, sky, every card but the chosen one, frozen at t = 0, bottom line; redrawn only when the cache key (size, chosen card, theme, medals, best, stars) changes) and tag "move" (stars, title, blinking line, the chosen card) every frame; Pix(tags=). tick_menu() reschedules only while menu_hover (Enter/Leave/Motion/Map, menu_pointer_check) and the picture is viewable; keys and clicks redraw once. A frame went from about 24 ms to about 1.5 ms (xvfb). ArcadeGame._loop waits (250 ms) while its frame is not viewable. Test: test_v352_ui.
      Tic-tac-toe (tools/silly_apps.py): a finished O is create_oval (359.9 degree arcs left a gap); anim_tick() no longer books the next frame itself (draw() does), which doubled the frame chains every frame (8000 draws in 4 s at the end of a game).
      NOT verified on real Windows: how the scrolling rainbow looks, how smooth the arcade menu is on the real screen and 4K, the tic-tac-toe end screen.

V35.1: 4K SCREENS, FOUR NEW ARCADE GAMES, ACHIEVEMENTS, OWN CARD BACKS, STARTUP MANAGER, MORE E-LEARNING (released as 35.1: an update without a new tool; folder "toolbox v35.1").
      4K: dpi.scale_canvas(canvas) scales a canvas that was drawn at 100 % (items, pixel fonts, line widths; images only move); ttk.Treeview.column is patched in dpi.install() (width / minwidth x SCALE, restored in uninstall), so callers pass plain widths. Fixed: Silly tiles (silly_tiles), card hub / daily / customize / reward bar (cardhub; MiniArt.img_k, per_row=6), Paint (tool buttons, icons, palette, click coordinates / SCALE), PDF editor placeholders, pluginui columns. TOOLBOX_UI_SCALE forces a scale for tests. Reviewed at 2x only (not 1.5x / 3x, not on a real 4K monitor).
      Own card back: card_back_engine.py (PIL only: crop to 288x400, zoom / offset, frame none / thin / double; stored in DATA_DIR/card_backs/custom_back.png + .json), tools/cardback_maker.py (BackMaker dialog), cardart.custom_back_photo + BACK_KEY "custom" (daily_store.back_key falls back to classic when there is no file), button "Make my own card back from a picture..." in CustomizeApp. Daily rewards go to 365 days (daily_engine.REWARDS = 30 milestones; new BACKS / FELTS / FACES / TRAILS / WIN_FX "fireworks"; RANKS up to "Year legend"; max_shields 2 / 3 at 200 / 4 at 350).
      Arcade: arcade_engine2.py (no Tk: Breakout, Blocks (7-bag, hold, ghost), Flap, Hopper (lanes, logs carry the frog)), tools/arcade_games2.py (BreakoutApp, BlocksApp, FlapApp, HopperApp; NEW_GAMES), tools/arcade.py ORDER has 15 entries (3 rows of 5, card_positions / move_selection generalized, MENU_H 570). Achievements: arcade_achievements.py (no Tk: 93 achievements = (id, game, title, text, key, target, stars, reward); record / visit / check; ranks by stars (top rank at 165 of 179 stars); medals; menu themes + title styles as rewards stored in cfg["menu_theme"] / ["menu_title"], state in cfg["achv"]), tools/arcade_trophies.py (TrophiesApp, the "Achievements" cover), ArcadeTool.note(game, key, value, add) / visit / earned_now (toast "Achievement: ...") and ArcadeGame.achieve() / report_win() (wins, win_hard, win_noundo, FreeCell win_nocells, Klondike win_fast < 5 min; undo / cell use and play time are saved with the game); hooks in 2048, Snake, Pac-Man, Invaders, Pinball, Pong (silly_games.tell), Minesweeper, Slots (slots_ui.achieve), Tic-tac-toe, Blackjack, Higher or Lower and every card game. Counted in game code, not through arcade_audio (sounds can be muted). test_v351_achievements checks that every achievement key is reported somewhere in the game code.
      Startup manager: startup_engine.py (no Tk; reads HKCU / HKLM Run + the 32-bit Run key + the two Startup folders (injected lister), on / off by StartupApproved\Run / Run32 / StartupFolder (12 bytes: 02.. on, 03.. + file time off) written through the Registry Explorer's Changer, so it is undoable and a refused HKLM change goes through the existing administrator helper; "What is this?" = KNOWN table of about 75 programs (short words only match whole words, only the name / file / its folder are looked at) + a guess from the path), tab "Startup" in tools/regexplorer.py (TABS, registry.TAB_ENTRIES "startup").
      E-learning: cards may have "img" (picture on the front, front text may be empty), "snd" (sound with the back) and "say" (speak the back); only bare file names are stored (el.media_name), files live in DATA_DIR/elearning/media/<deck id>/ (deck_media.py: add_picture (max 900 px, jpg / png), add_sound, add_bytes, Player = winmm MCI + PowerShell SpeechSynthesizer, replaceable in tests via deck_media.PLAYER). anki_import.py (.apkg: collection.anki21 / anki2 via sqlite3 in a temp folder, notes -> cards by template fields, reversed + cloze cards, media map; the newest format collection.anki21b is refused with a message). deck_share.py (.toolboxdeck = zip with deck.json + media/, and the short code "TBD1-" + base64url(zlib(json))). text_cards.py (offline rules: definitions, glossary lines, bold terms, years / numbers, capitalised names). typing_round.py (timed rounds, wpm = correct characters / 5 per minute). Screens: tools/elearning_more.py (LearnExtras mixin of ElearningTool: media row, Share dialog, From text tab, Typing tab); tools/elearning_tool.py has the Share... button and the picture / sound hooks.
      NOT verified on a real Windows PC: 4K on a real monitor and at 150-250 % scaling; how the four new games feel (speeds, difficulty); the picture card back on real screens; the Startup tab against a real registry (Run keys, StartupApproved, Startup folders, the permission prompt for machine-wide items, Task Manager showing the same state); Anki import with real .apkg files from different Anki versions; playing the sounds (winmm MCI for mp3 / m4a / ogg depends on the installed codecs) and the Windows voice; the achievement banners over a running game.
      Fixes after first use (same version, same folder): Pyramid (cards_engine.Pyramid: place ("w2",) = the card under the waste's top; remove() deletes waste entries by index, highest first; places() / hint() know w2; dead_cards() = pyramid cards with no possible partner (the partner must be a card of value 13 - v that is neither on top of it nor under it, or any stock / waste card), dead_end() is true when there is one (a sound test: it never fires along a winning line, checked on 127 flagged random positions); stuck() is strict again (nothing to draw, no redeals, no move); PyramidApp: waste2_rect(), the older waste is a pile of card edges under the second card, covered cards are face-down again (free cards face-up); a soft red note "Dead end..." shows when dead_end() is true, no blocking banner; the pool of every game was solved again with tests/cards_solver.py: Pyramid 3 levels, TriPeaks 2, Klondike 3, FreeCell 3, Spider easy + normal all win, Spider hard table entries all exist). Achievements screen (tools/arcade_trophies.py): one tk.Text list instead of about 800 widgets, tags coloured from the palette, Comboboxes for theme / title, bar canvas bg = palette bg. ArcadeGame.mask_outside() repaints the black border after drawing (Flap, Hopper). tools/arcade.py: crect() clips a rectangle to the cover, cover_blocks lands the piece on the pile (levels, height per column), new cover_trophies. theme.apply_theme_tree now styles Menubutton like a Button and Menu as a surface (widgets with _own_style = True are skipped: texteditor.py menus). Test: test_v351_fixes.
      Second round of fixes (same folder): PYRAMID POOLS (cards_seeds.py) are now deals that are won by pressing Hint every move (hard needs 0 redeals, normal 1-2, easy <= 4; made with a script over seeds 1..4000, 1179 qualify; tests/cards_solver.py solve_pyramid also knows the w2 moves). DAILY: daily_engine.challenge(day, reroll) = same game and level, another seed per reroll; daily_store.reroll(day) / challenge(day) (use this wherever a deal is played; cardhub does) with settings key "daily_reroll". The secret code FIXDAILY (any case; achievements._HIDDEN_ANY_CASE, launcher.on_hidden_code action "fixdaily") rerolls today's deal; Restart in the game (PyramidApp.seed_for) picks up the new seed. It is deliberately NOT in release_notes.txt. HINT LIMIT: daily_store HINT_LIMIT = 5 per day (key "daily_hints", id "day#rerollcount", so a reroll gives them back); DailyMode.hint_label / hint_refused / hint_spent, used by CardGameApp.show_hint and SolitaireApp.show_hint; Restart does not refund; normal games are unlimited and the button just says Hint. HOPPER (arcade_engine2.Hopper): BAY = 0.75 (a home takes the frog within 0.75 cells of its middle), no x-snap when hopping from the river into row 0, DIVE = False (pads never sink; the old turtle lanes are drawn as lily pads), HopperApp draws a hedge with bright green bays. NOT verified on real Windows: Hopper feel, the FIXDAILY prompt flow through the secret-code window, the hint counter in a real daily.
      Tests (new): test_v351_cardback, test_v351_cardback_ui, test_v351_arcade2_engine, test_v351_arcade2_ui, test_v351_achievements, test_v351_startup_engine, test_v351_startup_ui, test_v351_anki, test_v351_learn_engines, test_v351_learn_ui; updated: test_v342_arcade (15 covers), test_v35_solitaire, test_v26_regfixes, test_v36_daily_engine, test_v35_elearning_ui.

v34.3: NOW PLAYING WIDGET FOR ANY PROGRAM (+ HIDDEN-TOOL FIXES AND MINESWEEPER SAVE, WHICH ARE NOT IN THE RELEASE NOTES).
      Widget: mediasession.py asks Windows' media sessions (GlobalSystemMediaTransportControlsSessionManager, same PowerShell approach as spotify.SMTC_SCRIPT) for ALL programs except Spotify, in the background (3 s while something plays, 8 s otherwise, only while the widget is on the menu; always [] off Windows). It also saves the session's thumbnail to DATA_DIR/media_art/<sha1>.img (inside try/catch: no picture is not an error). menuwidgets "nowplaying" order: Spotify (playing, or paused with nothing else really playing) > MP3 Player playing > another program (playing, or paused when nothing else is shown) > MP3 Player's song > empty. Buttons md_prev/md_play/md_next send the media keys (spotify.send(action, 0)): Windows gives them to the program that is playing. Clicking such a widget does not open the MP3 Player.
      NOT verified: the PowerShell/WinRT script against real programs on a real PC (the parsing, the choice and the buttons are tested with made-up answers).
      Writing.com tab (hidden CYOC reader): some chapters contain the words "</script>", and parse_story cut the story's data at the FIRST </script>, so every such story failed to read ("nothing happens" because the reader showed 'Nothing opened yet' and the message box was easy to miss). It now reads the JSON block with json.JSONDecoder.raw_decode. The biggest stories are huge (21,000 chapters, a 103 MB page): fetch_text reads in 1 MB pieces (no 80 MB cut-off any more), the status line shows the megabytes coming in, the reader says what it is doing and keeps the failure text instead of 'Nothing opened yet'.
      Mini arcade sound: the packs' WAV files have an extra LIST chunk so the samples do not start at byte 44; scale_wav treated the chunk names as samples and broke the 'data' chunk at any volume under 100 %, so Windows refused every sound ("Fix sound" tested with the same broken data). arcade_audio.canonical() rebuilds a plain 44-byte-header WAV when a sound is loaded and scale_wav uses it too.
      Minesweeper save: games_engine.Board.state_data()/from_state() (size, mine indexes, cell string; refuses damaged data, lost or won games), MinesApp.save_game/resume_saved in cfg["mines"]["save"] = {board, elapsed}: written on Save & quit, on leaving (back button, closing) and at most every 4 s while playing; a finished or new unstarted game forgets it. The clock is stopped while the game is away; a picked-up game waits (resume_base) and carries on from the saved seconds at the next move.
      Tests: test_v343_mines_save, test_v343_media (names, parsing, asking, the widget's order, the button), test_v31_writing_archive (a chapter holding </script>), test_v342_sound (every sound is a valid WAV at 100 / 70 / 35 / 5 %).

v34.2: SEVEN MENU WIDGETS, TUTORIAL TIPS, SPOTIFY PAUSE, USELESS BUTTON HINTS, SIX SECRETS WITH ACHIEVEMENTS, MINI ARCADE.
      Widgets: widgets_extra.py (calendar month grid fed by the Event Scheduler, Steam session via registry RunningAppID + library appmanifest, battery / powercfg plans, downloads folder (config downloads_widget_folder) with OLE drag-out (menu._fdrag), countdowns (config countdowns), daily quote / fact (zenquotes.io + uselessfacts, cached, offline fallbacks), dice / coin); menuwidgets.content()/act() build them as data, menu.ToolGrid draws them; menulayout.WIDGET_KINDS has 7 more entries; MAX_WIDGETS 16. countdown_ui.py = the Countdown window.
      Spotify: spotify.state() keeps the last song, the widget keeps showing Spotify while it is paused (the MP3 player only shows when Spotify is not running).
      Tips: tool_tips.py (TipCard with Next / Skip / "Turn tips off"; seen ids in setting tool_tips_seen, switch tool_tips_on in Settings > Tools; launcher._first_open_tips 450 ms after open_entry; tools can add steps with tip_steps(); suppressed by TOOLBOX_NO_KEYS_WINDOW like the start-up window unless tool_tips.FORCE).
      Secrets (achievements.SECRETS, ids pickaxe / konami / matrix / windy / plus / colour; the pop-up says what it unlocked; remembered also while achievements are off and counted when they are switched on):
        pickaxe = the old hacker screen, secret_pickaxe._drop_sign awards it.
        konami = secret_konami.py (KonamiDetector, KonamiOverlay) -> setting secret_arcade -> registry entry "Mini arcade" (tools/arcade.py, tools/arcade_games.py, arcade_engine.py: 2048 (slide / merge animation, game kept in arcade.game2048 and picked up again), Snake (blinks for 1 s before the end screen), Space Invaders (0.55 s fire cooldown, shots list, slower aliens), Pac-Man (0.5 s freeze on a power pellet / ghost, fruit, little score texts), Pinball (space table: 6 bumpers, 3 top lanes with a bonus, 2 kickers, inlane / outlane guides; WALLS are one-sided, GUIDES two-sided); Minesweeper, Pong, the Slot machine and Tic-tac-toe reuse silly_games / silly_apps / slots_ui classes, their settings (mines, pong, slots, ttt_*) are copied from config "silly" on first open). Slot machine = tools/slots_ui.py (CloverPit-style 3x3 grid on its own sub-canvas, 8 win patterns in silly_more.PATTERNS (rows, columns, diagonals), clover symbol replaces the plum, lever, spin / land / coin-burst / firework animations, all drawn with canvas items); Tic-tac-toe (silly_apps.TicTacToeApp) has a rounded board, hover ghost mark, marks that draw themselves in, animated win line, sounds, and honours reduce-motion. Silly no longer lists those four. Menu: 9 covers (5 + 4), pixel-sized fonts (points were scaled twice on high-DPI), volume slider (config arcade.volume, 0-100, default 70). Sounds: arcade_audio.py + arcade_sound_data.py (37 sounds from the CC0 Kenney packs, zlib+base64 WAV, winsound on Windows, per-game "Sound" box = arcade.arcade_sound, volume applied by scaling the samples). sfx34.play tries three ways in turn and remembers the one that worked (winmm PlaySoundW from memory, because winsound itself refuses SND_MEMORY with SND_ASYNC; then a WAV file in DATA_DIR/sounds via winsound; then PowerShell's SoundPlayer); the menu's "Fix sound" button (arcade_audio.repair) writes all sounds as files, picks the first way that plays and says what happened. Pinball: table is 330 wide with a plunger lane on the right (PLUNGER, GATE, waiting / plunger / pull; hold Space, let go to launch; the ball waits on the plunger after every drain; the lane walls are two-sided GUIDES), metal ball. Slot machine: the paytable on the right shows credits for the bet per pattern (cherry x12 = 12 x the bet), the header's BET box shows total (bet x patterns). Tic-tac-toe builds its board once and only touches what changed. Hammer pointer = the supplied mallet picture (cursor_skin_pics.HAMMER_PIC, normal + glow hover). Matrix crack: the window breaks along the crack lines (secret_crack.crack_web: rays + rings, the pieces are polygons cut out of the snapshot); the not-responding dialog stays HANG_S = 7.5 s and reads "The window was shattered!"; the restart film paints black behind everything after the dialog. appicon.make_icon(size, santa=True) puts a Santa hat on the icon for the window / tray only. viewer.IMAGE_EXTS has .cur (thumbnails of tiny pictures are enlarged). filetypes group "cursor" (Toolbox.Cursor, .cur) is registered together with "image" (EXTRA_REGISTERED) and its DefaultIcon is "%1", so Explorer draws the cursor itself. SettingsWindow is built withdrawn and shown at the end, hides itself before it is destroyed, filetypes.warm_icons draws its file-type icons in the background 2.5 s after start.
        matrix = secret_crack.py (CrackSecret in menupanels.AppScreen only, crack_field, shatter, RebootFilm = the restart film over the Toolbox) -> secret_hammer -> Silly tile "The Hammer" (tools/silly_hammer.py, hammer.py HammerMode: hammer pointer, cracks drawn on a see-through window, checkbox "whole Toolbox" = setting hammer_everywhere, default on).
        windy = secret_windy.py (1 % roll per screen change and on a timer, dash, fall, rest, second click) -> secret_cursor -> cursor_skins.py (22 skins drawn in code + 2 pictures from cursor_skin_pics.py: "Outline arrow", "Blue buddy"; real .cur files) -> Settings > Appearance card; every skin has a hover pointer (cursor_skins: hover=True; Tk's "hand2/hand1/pointinghand" are mapped to it by a patched tk.Misc._options; the two picture skins use the hand-drawn hover images in cursor_skin_pics.HOVER, with their own hotspot); folder DATA_DIR/cursor_skins3. Hidden codes (admin password box): CURS0R unlocks it, SPAWN_CURSOR waits 10 s and then guarantees the next spawn roll, the RESET code re-arms every secret so they can be done again (unlocks and progress stay: setting secret_again).
        plus = menu.ToolGrid._plus_* (5 pokes shake, the 6th moves it and unlocks Shift+drag to any search-bar anchor; once free a click on the + opens the menu only when it is not dragged; the + and the search bar never take the same place) -> secret_plus_free, config menu.plus_anchor.
        colour = title_colors.py (TitleBar, 13 letters, rainbow) -> secret_title_colours -> Settings > Appearance cards "Title colours" and "Text colour" (setting text_color, theme.build_palette(text=...)).
      Useless button: silly_engine.hint_pool / UselessButton.hint / maybe_hint (7 % of quiet presses, 12 % of hovers).
      NOT verified: everything that needs the real Windows PC: .cur pointers in Tk (cursor="@file"), the see-through click-through glass (hammer cracks, windy cursor), the restart film and the sounds, OLE drag-out of the Downloads widget, powercfg plan switching, Steam registry detection, a real Pac-Man / Pinball / Invaders play by hand (the rules are tested, the feel is not), the Mini arcade on a high-DPI screen.
      Tests: test_v342_* (spotify, widgets, secrets, crack, hammer, arcade, arcade_engine, hints, tips); changed: test_v341, test_v31_games (Pong / Minesweeper now open in the arcade), test_v31_pickaxe (the achievement).

v34.1: FIDGET SPINNER CUSTOMIZE, BROWSER EXTENSION PATH, SURPRISE-ME FOLDER + GIF / VIDEO, USELESS BUTTON INTERACTIONS, WEBCAM CHECK, SPOTIFY DETECTION, STEADY SNOW.
      Spinner: silly_engine.prepare_spinner_picture / spinner_disc / rotate_disc, SpinnerApp.customize (config silly.spinner = {image, mode "middle"|"only", color}; the kept copy is DATA/silly/spinner_picture.png). Browser extension: BrowserExtTool.copy_path / extension_path (Firefox: the manifest.json path, Chrome-type: the folder). Surprise me: launcher.random_folder / choose_random_folder (menu config "random_folder"), pictures.list_pictures(animated=True) and pick_random(animated=True) (GIF / video files are not measured). Useless button: silly_engine HOVER_/SHY_/WHEEL_/MIDDLE_/SHIFT_/CTRL_/ALT_/DRAG_/IDLE_/WAKE_/LONG_HOLD_/NIGHT_ lists + UselessButton methods, new milestones, UselessApp hover_enter / wheel / middle_click / drag_motion / idle_tick / dizzy / flip / blink; the double-click message is gone. Webcam: launcher.start_webcam_check (background look with camera_engine.list_cameras after 1.5 s, webcam_found None/True/False, adult_allowed leaves "Webcam Filters" out when False unless setting webcam_always). Spotify: spotify.all_windows (every window of spotify.exe, any Chrome_WidgetWin class), spotify_windows, smtc_state (PowerShell + Windows.Media.Control, asked in the background every 3 / 8 s, only when a Spotify window exists and the title shows no song), debug_text (in Copy diagnostics). Snow: snow.Snow.attach keeps the flakes that are falling (only wiped ones are redrawn, new ones when the window size changes by a quarter).
      Checked on a real PC (Spotify classic, playing and paused): the main window is Chrome_WidgetWin_1 with the title "Artist - Song" (paused: "Spotify Premium"), the buttons (play / next / previous) work through WM_APPCOMMAND on that window (not on the empty Chrome_WidgetWin_0 helper windows, which are sorted last), the iTunes album picture downloads, the Windows media session answers. Once the title has shown a song, a paused title counts at once (Windows' answer lags a few seconds).
      NOT verified: the Spotify widget as drawn in the menu, Spotify from the Microsoft Store, webcam detection on a PC with and without a webcam, the browser loading the extension from the copied path.
      Tests: test_v341_* ; changed: test_v34_silly, test_v231_pictures.

v34.0: TRANSCRIBER, MOD MANAGER LINKS / CONFLICTS / NOTES / STARDEW / PALWORLD, IMAGE TOOLS (WATERMARK, CAPTION, PDF), MP3 LYRICS, OCR TRANSLATE, EMUTOOL BIOS + STATES, THEMES / SNOW, UPDATER "FULL NEWEST VERSION", BACKGROUND IDLE CLOSE.
      Transcriber: transcribe_engine.py (srt/vtt/text, split_long, burn via the ffmpeg subtitles filter, RUNNER script for faster-whisper that prints STATUS/PROGRESS/DONE/ERROR, fetch_audio for links), transcribe_setup.py (own Python 3.11 + faster-whisper in DATA_DIR, models cached as models--Systran--faster-whisper-<model>), tools/transcriber.py (config key "transcriber"). trim_engine/videotrim: Subtitles row (burn in = exact re-encode, or "<clip>.srt" cut and shifted).
      Mod manager: modmgr_v34.py (links: ror2mm / thunderstore.io / nxm / toolbox://modpack parse + register (HKCU, the previous handler is remembered and given back), Notes (notes.json in the Mod manager data folder), changelogs, VPK file lists + find_conflicts + make_winner (Deadlock: first in the load order wins, otherwise the mod installed last), diagnoser (read_log + diagnose), Stardew and Palworld managers (DIRECT_GAMES), update watch (watch.json next to it, 12 h, one notice per version)), modmgr_ui34.py (NotesWindow, ConflictsWindow, DiagnosisWindow). Links reach the launcher as "--mod-link <url>" (or "--share toolbox://modpack?...") -> open_id "modlink:<url>"; links longer than 500 characters travel through DATA/pending_modlink.txt because the message to the running copy is capped (system.MAX_MESSAGE = 700). ModManagerTool.handle_link routes: thunderstore -> R2ModmanTab.install_from_link (waits for the game list, picks the community from the package's listing, asks, queues a pinned ts_resolve job), nexus -> StardewTab / PalworldTab.install_nexus (needs apikeys "nexus_key"), pack -> the tab with that PACK_KIND (the usual import question follows).
      Background idle close: launcher._idle_check / IDLE_CLOSE_MINUTES = 30 (Settings > Tools > Recently used tools, setting "idle_close").
      Also in 34.0: Image tools tabs Watermark / Caption / PDF (imgdecor_engine.py, tools/imgdecor.py), MP3 lyrics + equalizer (mp3_extras.py, mp3_extras_ui.py), OCR translate (translate_engine.py, translate_overlay.py), EmuTool BIOS check / save states / IGDB covers (emu_extras.py, emu_extras_ui.py), themes + auto dark/light + seasons + snow (themes.py, snow.py), widget sizes and folder colours / drag-out, Reminders + Automation "Start when Toolbox starts" (launchswitch.py), Copy diagnostics (diagnostics.py), silly additions, lazy tool loading as a setting (registry.load_all() at start unless settings.lazy_loading is on; default off), two-file installer + delta update files (installer/, make_installer.bat) and the updater's "Download the full newest version instead" (update.download(full_only=True)).
      NOT verified: everything that needs the real Windows PC or the real sites. Transcriber: the engine install (Python 3.11 + faster-whisper), a real model download and transcription, the ffmpeg "subtitles" filter of the bundled ffmpeg and its fonts on Windows. Mod manager: the real ror2mm / nxm registrations and clicks on the real sites, Nexus download_link, Thunderstore community listing, GameBanana update list, SMAPI and Palworld folder layouts of the real games, the Deadlock "lower pak number wins" assumption, the log places of the games, the official Deadlock manager's names (a sample file is still needed). Online services (LRCLIB, MyMemory / Lingva, IGDB). How the folders, widget sizes, snow and themes look on a real desktop. The PyInstaller exe and the installer were not rebuilt for this version.
      Tests: test_v34_* (transcribe_engine, transcribe_ui, idleclose, modv34, modwatch, modui, modlink_launcher, mp3extras, mp3player, mp3ui, ocrtranslate, emuextras, emuui, imgdecor_engine, imgdecor_ui, menu, silly, diagnostics, launchswitch, updatefile); changed: test_v32_modmgr_ui (six tabs).
      Also in 34.0 (second round): MINECRAFT STARTS FROM THE TOOLBOX - mc_launch.py (loader_versions for Fabric / Quilt / Forge / NeoForge, shared game folder DATA/modmanager/minecraft_game with versions / libraries / assets / runtime (Mojang Java) / installers, the profile folder is the game directory so worlds, config and logs stay in the profile, launch log in <profile>/logs/toolbox_launch.log; Forge and NeoForge run their installer jar; offline account = md5 "OfflinePlayer:<name>"; Microsoft sign-in = PKCE in the browser with a localhost callback -> Xbox -> XSTS -> Minecraft, refresh token in DATA/modmanager/mc_account.json, needs the person's own Mojang-approved app id), mc_ui.py (LoaderVersionWindow, PlaySettingsWindow), loader_version / memory_mb / java_args in a Minecraft profile (mc_engine.set_profile_values), MinecraftTab Start game / Loader version / Play settings, multi-select in the Installed list (selected_mods, toggle_many, remove_many, batch update), bepinex_entry() (IL2CPP BepInEx 6 has no Preloader.dll; r2_prepare_launch adds the dotnet arguments), Random GIF key fields (save_keys), spotify.py (Windows: window title of spotify.exe = song, WM_APPCOMMAND buttons, iTunes album picture cached in DATA/spotify_art) + the Now playing widget's cover (menuwidgets image_path, menu._widget_art), the Transcriber as a tab of Mic tools (built on first open; no separate menu entry), season card removed from Settings (the backend stays, off by default), snow setting in the Theme card.
      Tests (second round): test_v34_mclaunch, test_v34_mcui, test_v34_misc; changed: test_v34_menu, test_v34_transcribe_ui, test_v30_silly.

v33.2: FOLDERS OPEN INSIDE THE MENU, THE MENU SCROLLS ONLY WHEN IT MUST, SLIDESHOW CREATOR AS A TAB OF IMAGE TOOLS.
      Folders: menupanels.FolderWindow is now a tk.Frame placed (place()) in the menu's own area (host.grid_widget.master = body_area), not a Toplevel. It keeps the old API (fid, name_var, title(), entries(), context(), redraw(), grid_view, proxy, _open(), close()) so the launcher code and tests that used the window still work. It grows from the tile's rectangle (origin = ToolGrid.tile_origin, converted to the area's coordinates) to a box centred in the area (OPEN_STEPS ticks); close(animate=True) shrinks it back to the tile's CURRENT rectangle (CLOSE_STEPS ticks) and destroys it; close(animate=False) (used by close_panels, disband, take out) destroys at once. It leaves host._panels as soon as close() starts. `fresh` is True until the click that made it is fully handled, so that click is not also taken as "a click elsewhere". Launcher._panel_watch() binds <ButtonPress-1> and <Escape> with bind_all once: _panel_click closes every open folder panel that does not contain the clicked widget (clicks in other toplevels, i.e. menus and dialogs, are ignored); _panel_escape closes the last one. Launcher.open_folder closes other folder panels first (one at a time) and returns without opening when the menu has no grid (workspace view). A click on the tile of the open folder toggles it closed (the tile's own handler finds the open panel and only lifts it, the bind_all handler then closes it). The App screen and the "+" panel are still windows.
      Scroll bar: ToolGrid._redraw (Android view) only counts the spare row to drop tiles into when it does not make the menu scroll by itself (need + cell_h <= height) or when the menu scrolls anyway (need > height).
      Slideshow creator: registry no longer lists "Slideshow Maker"; MOVED_TOOLS maps "Slideshow Maker" -> ("Image tools", "slideshow") and "Video Contact Sheet" -> ("Image tools", "contactsheet"); TAB_ENTRIES["Image tools"] has both tab tiles (the old "Slideshow Maker" tab group is gone); TOOL_SETTINGS["Image tools"] gained "contactsheet". tools/imagetools.py: ImageToolsTool has six tabs; the slideshow tab is SlideshowTool(..., embedded=True) (no inner notebook, no contact sheet tab; .owner = the Image tools, which the MP3 Player picker needs: launcher.pick_from_mp3 only accepts the tool that is on screen) and the contact sheet is ContactSheetPanel (a frame around ContactSheetTab with is_working / needs_saving / stop_work / open_file(s)). SlideshowTool on its own (embedded=False) still has its two tabs. winintegration still says "Slideshow Maker" for "Open with Slideshow creator": open_by_id resolves it through MOVED_TOOLS and open_file(s) goes to the selected tab.
      NOT verified: how the folder panel looks and feels on a real Windows screen (animation speed, the click elsewhere on every kind of widget, a folder opened while the window is very small).
      Tests: test_v332_folderpanel, test_v332_slideshowtab (changed: test_v33_imagetools, test_v31_contactsheet, test_v31_moved, test_v133ui, test_v175_menu, test_v23_delete, test_v26_mp3link, test_v26_openfile, test_v26_settings_windows, test_v294_openfiles).

v33.1: DEADLOCK MODS FOUND AS ALREADY INSTALLED GET THEIR NAMES.
      modmgr_engine: Deadlock.adopt_existing() used to name every mod it found "pakNN_dir.vpk (already installed)". The official Deadlock Mod Manager keeps the names itself, so Deadlock.official_names() now reads them: the .dmm.json file(s) in the main addons folder first (file names with "dmm" in them, not the conflicts file), then every .json (and */*.json) in the manager's data folders (manager_data_dirs(): folders of %APPDATA%, %LOCALAPPDATA%, ~/.local/share and ~/.config whose name has deadlock+mod+manager or stormix). The layout of those files is NOT documented, so read_manager_names(documents) reads them loosely: every object that lists .vpk files (lists under keys with original/disabled/parked/backup in the name are skipped) and has a name (name/title/modName/displayName...) is taken; an object with files but no name takes the name of another object with the same id (remoteId/modId/id...) or the same key, from any of the files; values that are JSON text inside JSON are opened too; file names with paths or .disabled are matched by their pakNN_dir.vpk part. Files one mod owns become ONE list entry (id found-<first file>). A found entry that still has the old "(already installed)" name is renamed on the next adopt_existing() when all its files are named by one mod; a name the person changed is never touched. Nothing can fail from this: any error leaves the old names.
      NOT verified: the real files of the real official manager (no copy of them was available; the reader was written from its documentation and tested with made-up files of the shapes it might use). If a name does not show, the file where the manager keeps it is not one of those above.
      Tests: test_v331_dlnames.

v33.0: AUTOMATION HUB, ANDROID-STYLE MENU, MINECRAFT/MODRINTH MODS, PLUGINS, CAPTURE TOOL, IMAGE TOOLS, DISK ANALYZER + CLEANUP, DATA FOLDER. (32.4 and 32.5 were never published, so this version also carries everything listed under v32.4 and v32.5; release_notes.txt lists them under 33.0. Hidden tools (CYOC reader, SpicyChat) are deliberately not in the release notes.)
      Automation Hub (v33.0): automation.py (no windows) has TRIGGERS / ACTIONS registries (trigger(), register_action(), unregister_action(), action() decorators; a tool or plugin can add actions), rules {id,name,enabled,trigger{type,params},actions[{type,params}],last,created} in DATA_DIR/automation.json (clean_rule / problems / save_rules / load_rules; unknown trigger or action types are kept and reported as problems, never dropped), the activity log DATA_DIR/automation_log.json (300 entries), execute(rule, event, dry, ...) (files go from action to action, the chain stops at the first failing action, {drive}/{count}/... expand only for words the event knows so per-file words like {name} still reach the Workflow block), preview() (dry run, with the watched folder's real files as the sample), and Hub (root.after tick every 3 s, worker thread, results drained on the main thread, listeners, push events from hotkeys and finished jobs, pause switch, replaceable HotkeyBackend using pynput GlobalHotKeys).
      Triggers: manual, at_time (a time that passed before the first look is not run late), every, new_file (workflow_engine.Watch: a file counts when it stopped growing), usb (replaceable drives_now(): GetLogicalDrives on Windows, /proc/mounts elsewhere; what is plugged in at the first look is not new), program_start / program_close (replaceable processes_now(): psutil, else tasklist, else /proc), hotkey (parse_hotkey / to_pynput), discord_message (bot token cfg discord_token, polls every 30 s through replaceable http_json, the first look only learns the newest id), steam_playing (cfg steam_web_key, GetPlayerSummaries gameextrainfo change), tool_done (jobs.JobQueue._finish / end_tracked call automation.emit_tool_done; private jobs are never reported).
      Actions: every non-start Workflow block as "wf:<id>" (register_block_actions; tool blocks named after the tool), gather, notify, play_sound, soundboard, run_macro (replaceable run_macro(); reads config "macros" + macros.Player), run_workflow (we.run with start_items on the workflow's "watch" block), run_task (sched_engine.Scheduler), run_rule (3 levels deep at most), open_file. Hub.hooks: "notify" may run in the worker, "open_tool" is queued and called on the main thread by drain().
      tools/automation.py: AutomationTool ("Automation Hub", registry TOOLS entry, icon "bolt" = menu._glyph_bolt): Rules tab (list, trigger and steps editor with forms built from the param specs, Dry run, Run now with a confirmation, switch on only when problems() is empty, a rule that gets a hole switches itself off, debounced save that keeps the hub's "last" field), Activity tab. launcher.py makes self.automation (Hub) after the workflow runtime and starts it 9 s after the window opens (not in Safe Mode); Launcher.open_automation_with(action_id, params, name) is what the "Run when..." buttons of Workflow, the Macros panel (MacroPanel.HUB_RUN; not the Click recorder) and the Event Scheduler call through automation.open_hub_with(). Tests: test_v33_automation (engine), test_v33_automation_ui (window + hub), test_v33_automation_links (the three buttons).
      Minecraft mods: mc_engine.py (Modrinth API v2, MCProfile = a mods folder with loader + game version, install_mod with needs and sha1 checks, packs: .mrpack, .toolboxpack, CurseForge export zip via the file fingerprint lookup and the optional curseforge_key), modmgr_engine PACK_KINDS "modrinth", tools/modmanager.MinecraftTab (tab id "minecraft", tile "Minecraft mods"). Tests: test_v33_minecraft, test_v33_minecraft_ui (mcfake.py = fake Modrinth).
      Other v33.0 parts and their tests: menu layout (menulayout.py, menupanels.py, Android view; test_v33_menulayout, test_v33_menuui), plugins (plugin_engine.py, pluginui.py; test_v33_plugins), Capture Tool (capture_engine.py, tools/capture.py; test_v33_capture_engine, test_v33_captureui), image tools (ONE tool "Image tools", tools/imagetools.py, with the four old tools as tabs: bgremove_engine / tools/bgremover.py, exif_engine / tools/exifviewer.py, imgbatch_engine / tools/imgbatch.py, collage_engine / tools/collage.py; their preview canvases are core.PreviewCanvas so the theme does not turn them white, colours via core.widget_bg_hex; old ids in registry.MOVED_TOOLS; test_v33_imagetools). Workflow is a tab of the Automation Hub (tools/automation.py embeds tools/workflow.py). Android view drops slide from the pointer (menu._a_follow keeps _disp; test_v33_dropslide). Secret button: HOME_ANCHOR, per-version re-arm, scroll still works while locked (test_v33_pickscroll), Fit under a size limit (sizetarget_engine.py), Explorer Tools Disk analyzer (diskuse_engine.py, tools/diskanalyzer.py) and Cleanup (cleanup_engine.py, tools/cleanuptab.py), data folder (test_v33_datafolder*), Speed test tab in Network Tools (test_v33_speedtab). about.py: VERSION 33.0.
      v33 voice path hardening (test_v33_voicesafe): VoiceChain.process wraps every node (lock, try/except, finite + length check, reset on failure; errors/last_error), Mixer._take_mic never unsets mic_processor on one failure (gives up after 300 failures in a row), Mixer._run survives mixing errors and up to 20 failed writes, a lost monitor output sets monitor_error only (the cable carries on), a mic_hold older than ~70 s is released, SoundboardTool._tick revives a dead mixer (REVIVE_LIMIT per minute) and apply_audio never opens devices twice at once (_apply_again). The cause of the reported random stops could not be reproduced here; these are the places that could silence the cable.
      NOT verified on a real Windows PC: the PyInstaller build with onnxruntime (background remover), the data folder move on OneDrive / USB, Cleanup and the disk scan on a real disk, global hotkeys and the drive / program triggers of the Automation Hub, pynput macros started from a rule, real Modrinth / CurseForge / Discord / Steam network answers.

V36.1: UPDATE (no new tool, so 36.1; folder "toolbox v36.1", copied from v36 as published; release_notes.txt lists only the visible changes of 36.1 and leaves out the secrets below on purpose).
      Calculator > Dates: calc_engine.py date section (parse_date, format_iso/format_date, add_months with end-of-month clamping, business_days_between, add_business_days, date_diff, date_add, describe_diff); tools/calculator.py 4th tab "dates" (_build_dates), registry TAB_ENTRIES["Calculator"]["dates"]. Mar 31 -> Apr 30 counts as 1 month 0 days.
      Recorder (recorder_engine.py + tools/recorder.py): FADE_CURVES, EQ_BANDS / EQ_PRESETS, fade_curve, compress_audio (make-up from the 99.5th percentile), equalize (RBJ biquads, scipy lfilter when there), spectrogram + spectrogram_colors (drawn as a cached bitmap, fmax 8000), Project.fade_in/fade_out/compress/equalize/punch_in; EFFECTS has Normalize / Fade / Compressor / Equalizer with one generic dialog (test hook RecorderPage.ask_effect); punch-in = PRE_ROLL 2.0 s, _punch_tick / _finish_punch.
      Mic loop (soundboard_engine.FeedbackGuard): 0.1 s windows; a howl is either pinned (6 windows with rms > 0.22, tonal >= 0.5, peak >= 0.9) or rising (>= 8 dB over 0.7 s, >= 6 of 7 steps not falling, rms > 0.04, tonal >= 0.4). Mixer.guard / guard_on / feedback_muted / feedback_count / clear_feedback(); the mute is applied in Mixer._run; the Soundboard shows feedback_btn ("Unmute the microphone"). Thresholds are NOT checked with real hardware.
      File server (fileserver_engine.py): ?zip=1 on a folder streams a chunked ZIP (_ChunkedOut, _serve_zip, zip_members, zip_name), the listing page and its JSON ("zip": 1) have the button; shareopen.py download_folder(base, rel, dest_dir, progress, cancel, unpack) tries the ZIP and falls back to file by file (_fetch_tree skips subfolders that answer 404), _unzip_safely refuses paths that leave the folder; ShareWindow "Download folder".
      Clipper (clipper_engine.py): KeyPoller (GetAsyncKeyState, about 120 Hz) next to the pynput hook in ClipKeys, a press both see counts once (0.4 s); FPS_CHOICES (30, 60, 90, 120, 144, 165, 240), DEFAULTS fps 60; use_ddagrab / has_ddagrab (ffmpeg ddagrab with hwdownload at fps > 60 for the main screen when the setting fast_grabber is on, else gdigrab); mic_device + LiveAudio.pick_mic (by name, else the default); tools/clipper.py "Which microphone" + "Look again", Play = viewer.spawn_view (the type(self).opener test hook stays).
      Viewer (viewer.py): winintegration "viewer" item ("@view" command = main.py --view "%1", first item of the Toolbox menu for every viewer extension, all_extensions() = groups + viewer extensions); video "send" button (VIDEO_TARGETS -> spawn_tool(id[#tab], path)); picture text reader (ocr_toggle / ocr_region / ocr_read, nav button "T", key t, Enter = whole picture; the result comes back through self.results, never from a thread into Tk). Nav buttons are now L R G P T.
      Aim trainer: aim_engine.py rewritten (Gridshot / Flick / Tracking, PRESETS, DURATIONS); tools/silly_games.py AimApp.
      Extend canvas (extend_engine.py): PROFILES auto / photo / anime (max_step, window, start fills, grain, colour match, sharpen, flat = median + palette snap, feather); window_of / _fill_window crop the canvas to the new part plus context so the 512 x 512 input has more detail; paint_extend.py "Picture type" box, left column in a scrolling canvas.
      Scheduler: sched_engine.explain_record(rec, task) + _WHY table of result codes; tools/scheduler.py h_why label under the history list. Workflow node: tools/workflow.py clip_lines() and plus_sign() (the "+" is two lines, not a letter). Display Manager: theme_favorites() after fill_favorites.
      SECRETS (still not in release_notes.txt): Jeopardy (tool "Jeopardy"): title screen layout, fit_size/text(fit=True) for long names and amounts, per-team minus buttons while a clue is open and not revealed, "Host window" (key h, menu item) that shows the answer only to the host (open_host_window, host_info(), polled every 200 ms). The Discord default key still lives only in toolbox_app/_discord_default.py (not in git, listed in .gitignore).
      Other: about.VERSION 36.1 and the BIOS line of secret_crack say 36.1; news.NEWS["36.1"] has the star keys (Calculator, Calculator::dates, Clipper, Jeopardy, Mic tools, Mic tools::recorder, Paint, Paint::extend, Silly, Silly/aim, SFTP, SFTP::server); news.CHANGES texts of reused keys were rewritten to cover 36.0 and 36.1.
      Video editor round (still 36.1; tools/videoedit.py, video_edit_engine.py, trim_engine.py, new filedrop.py, tools/videotrim.py): filedrop.py = register(widget, on_drop, tree=True) with tkinterdnd2 (TkinterDnD._require(root), drop_target_register(DND_FILES), <<Drop>> / <<DropEnter>> / <<DropLeave>>; paths via tk.splitlist; ready() is cached per Tcl interpreter on the root; without tkdnd register() returns False and nothing breaks). VideoEditor: drop_files(paths, where "end" / "bin" / "time", t) (folders = the media inside, project file opens, refused while exporting, one undo step per file), _on_drop decides by the widget the drop landed on, re-registers the inspector after every rebuild; red outline on the preview while files are over it. Trim tab: VideoTrimTool._trim_drop. Preview: _box() = the picture box (canvas shape fitted in the view), request_frame / _start_play render at the BOX width (was the whole view width: an upright size made a 590 x 1049 picture drawn into a 590 x 230 view = black box + strip), frame_img (PIL) is scaled to the box when drawn, _fit_view_height (VIEW_H wide 270 / square 340 / tall 470), _rerender after a resize. Pictures: ve.image_size / _picture (exif_transpose + small cache) / upright_path (turned copy for ffmpeg in the export workdir); te.parse_probe swaps width and height for a rotation of 90 / 270 (displaymatrix or rotate tag), no new key so the old exact-dict test still holds. Export: a picture with speed != 1 now gets setpts/speed (it used to ignore the speed, so the file was longer than the timeline). Project.move(index, to, record=True) (record=False for the steps of a drag). Timeline: click on a clip seeks, red line grabbable, trim in/out computed from the clip as it was when the drag began (it used to add the offset to the already-trimmed start on every motion event), reorder picks the nearest slot (slot centres of the other clips as if the dragged one were lifted out) and is ONE undo step (_ghost drawn as a dashed outline), a lone clip's drag scrubs, auto-scroll at the edges (xscrollincrement=1, _auto_scroll), wheel scrolls via tl.scroll_px (the shared wheel handler in scroll.py asks for it) and Ctrl+wheel = zoom_to around the pointer, _reveal_head after seek, _fit_text (one-line ellipsis) instead of wrapped canvas text, thumbnail(clip, width, height) so upright clips fit the track. add_media(path, at_end, index, start, quiet); the first clip only sets the picture size when the person has not picked one (_canvas_user); square clips pick Square; a sound no longer re-triggers it.
      Tests: test_v361b_videoedit (new, 94 checks incl. real tkdnd <<Drop>> through the Tcl layer), stress_vedit.py (random actions, 3 x 300 steps, no exceptions); the old test_v36_videoedit_engine / _ui and test_v27_videotrim pass unchanged.
      NOT verified (video editor round): a real Explorer drag onto the window on Windows (tkdnd's OLE target on every child window, drops while the window is scaled 125 - 200 %), phone videos / photos from a real phone (tested with files made by ffmpeg / Pillow with the same notes), preview height of the Vertical size on a small screen (the page scrolls).
      Slot machine round (still 36.1): the incremental slot machine. silly_more.py: START_CREDITS 100, REFILL_BASE 50, MAX_CREDITS 10**30, MAX_BET_SHARE 0.75; SlotMachine keeps owned (set of upgrade ids), nodes (set of web node ids), tokens / claimed / ascensions / banked / run_best / spent_on_upgrades / refills / frac; bonus() and pbonus() are cached (reset by _changed()); income() = flat_income() (generators x income_mult()) + interest; income_mult() = (1 + Marketing/Franchise + web) x (1 + 2% per token) x Omega; buy / auto_buy / buyable / locked_by (chains), idle(seconds), token_gain() / ascend() / credits_after_ascend(), buy_node (must touch the core or an owned node), max_bet() = int(credits x share) // lines, spin() (pay_mult, lucky double, cashback, spin bonus), state() / load(data, now) (offline income from the Night shift nodes; old level-based saves load with credits only).
      slots_upgrades.py: pure data and rules. 171 upgrades (11 generator families x 8 tiers, price 60 x 63^family x 3^tier, tier payback 30 s x 2^family; and Refill, Payout, Cherry, Cashback, Lucky, Stakes, Interest, Lever, Marketing, Franchise, Brand chains; last one 'omega' 999 sextillion), BRANCHES / NODES (65 incl. the core 'core', ids n<branch>_<ring>, RING_COST 1,2,4,7,12,20,35,60), ADJ, can_reach, prestige_bonus, tokens_for(lifetime) = floor((lifetime / 1e12)^(1/3) x (1 + token_pct)), short_number (whole to 99,999,999, then M B T Qa Qi Sx Sp, from 1e27 '1.00e+27'). slots_icons.py: 32 icons drawn in code with PIL (16x16, auto outline, scaled NEAREST; gray() and locked() make the dim and silhouette versions). tools/slots_shop.py: the shop frame (grid canvas with hover tooltip, glow pulse, spark bursts; web canvas with fit / zoom / pan, flowing light, ascension flash, tooltips; Auto lever and Auto buyer check boxes). tools/slots_ui.py: Upgrades and Prestige web buttons (open_shop / close_shop), buy_upgrade / buy_node / do_ascend, passive_income (idle income every 0.5 s, auto buyer 0.6 s, auto lever by the web), machine look by machine_tier() (sign, cabinet colours, lamps from tier 3, crown from tier 6). arcade_achievements.py: 38 slot entries. Balance came from a bot simulation (1e6 about 10 min, 1e12 about 36 min, 1e18 about 109 min, everything about 5.6 h of one idle run), RTP stays below 1.45 with everything, so max-betting is no way to get rich.
      Slot machine, parts 2 and 3 + the garden (still 36.1; this REPLACES what the paragraph above says about REFILL_BASE, 171 upgrades, 64 nodes and 8 branches): silly_more.py: MAX_CREDITS 10**80, grid 3..7 columns x 3..5 rows (MIN_COLS / MAX_COLS ...), symbols up to 14, patterns_for(cols, rows) builds the pattern lists per grid, RTP is normalised per grid (_gnorm, +3 % per step) so bigger grids pay about as much per bet; no refill any more: loans (LOAN_FACTORS (1, 3, 8), LOAN_INTEREST 0.25 minus 0.3 x the Friendly banker 'loan_ease' bonus, never under LOAN_MIN_INTEREST 0.07, LOAN_BASE_SPINS 30 + 8 x log10(amount / 100) spins, x (1 + ease)); take_loan / repay_loan / loan_check (auto-repay, seized when the spins run out or the player is broke without income); fresh() = a new machine that keeps only `unlocked`, `games_lost`, `auto_repay`. slots_upgrades.py: 465 upgrades (generator families up to 'beyond' tiers, price up to PRICE_TOP 999e69 = Omega), 20 NEW_FAMILIES x 12, 4 symbol upgrades (sym_star / horseshoe / heart / crown), 106 nodes in 13 branches (Garden and Grid were added; GARDEN_EFFECTS), the Threshold (TRANSCEND_NODE) opens Transcend; slots_meta.py: 8 skins, 7 effects, 18 Toolbox unlocks, 10 Aether upgrades (GIGA_IDS, the code ids keep the old 'giga' name; the player sees 'Aether'), FINALE_AT = 10 Transcends. slots_ui.py: ORB_ZONES (machine units: where orbs may float), settings via slots_dialogs.py (DEFAULT_SETTINGS / clean_settings, SPEED_FACTOR, LoanDialog, SettingsDialog), calm() = access.reduce_motion() or the 'calm' setting, the phone (phone_wanted / draw_phone / open_phone), game_over + reset_machine. slots_shop.py: Upgrades grid (filter all / owned / todo = cycle_filter, _passes), Prestige web, Transcend (an animated sky: clouds, stars by altitude, light rays), Skins & rewards, Garden. Remember: spin() makes t_stop MAX_COLS long, because the grid can grow while the machine is idle.
      Garden: slots_garden.py (engine, no tkinter): 48 CROPS in 6 tiers (tuple: id, name, material, tier, seconds, yield low / high, icon shape, colour 1, colour 2, leaf colour, text), RECIPES (pairs -> child, every crop above tier 2 has one; CHILD_RECIPE is the reverse), breed_seconds = 12 x tier^2, FERTS, SEED_PRICE (tiers 1 and 2 are for sale), UPGRADES (beds, bench, sprinklers, harvester, planter), SKINS, costs() / mats_for(kind, id) = the materials that ~90 upgrades, 27 outer nodes + the Threshold and the 10 Aether upgrades cost on top of their price (rarer material for dearer things); class Garden (unlocked flag is kept for ever, plots, bench, plant / tick / catch_up (24 h cap) / harvest / breed / collect / sell / buy_*, to_dict / load that cleans junk). The machine gates buying: can_buy / buy / can_buy_node / buy_node / can_buy_giga / buy_giga check and spend garden.mats; auto_buy never spends materials. slots_garden_icons.py draws the 16 x 16 icons (shapes in SHAPES). tools/slots_garden_ui.py = GardenPage (one canvas: the scene on the left, drawn in 8-bit blocks (draw_plant works on a grid of u pixels), and the Bag / Crossbreed / Shop / Codex panel on the right; `owned` = the 'show only what I own' filter of the Shop and the Codex).
      Tests for this round: test_v361e_slots_tree, test_v361g_slots_part3, test_v361h_garden (engine, materials, UI), test_v361i_loans_settings (loans, game over, settings, grid, skins at several window sizes). Secret parts of the round (NOT in release_notes.txt): the Jeopardy lifelines and the 'island' of buttons. NOT verified on real Windows: the island / hover at 125-200 % scaling, long Jeopardy questions next to the pill, the 466-cell upgrade grid, how the 14-arm web feels, orb placement, skin and effect performance, the Transcend clouds, the finale and the garden animations (also at odd window sizes), the phone ring sounds, the loan and game-over flow, and the balance (only simulated).

      Slot machine, soft pity + sounds + fishing (still 36.1): silly_more.py: soft pity (PITY_AFTER 2, PITY_BASE 0.10, PITY_TRIES 80, PITY_PICK 6; pity_chance() = min(1, 0.10 x 2^(dead spins - 3)); a rescue rolls up to PITY_TRIES positions and keeps the SMALLEST of PITY_PICK winning outcomes, because keeping the first one made the machine pay 105 % in simulation; loss_run is not saved), can_borrow() = no loan, under LOAN_BELOW (100) credits and not seized, so the phone stays until the credits are 100 or more (it rings 3 times only). arcade_audio.py merges slots_sound_data.DATA (29 sounds 's_*', ~2 MB, zlib + base64 WAV, 22050 Hz mono) made by an offline generator (numpy + scipy: FM bells, marimba, coin partials, wood knocks, a convolution reverb); the generator is not shipped (the player of the Toolbox never needs it), the sounds are original, nothing is downloaded and there is no licence to list. SlotsApp.sfx(name) plays 's_<name>' when it exists. Fishing: slots_fish.py (no Tk: FISH 54 in 6 tiers, Reel = the minigame rules, Fishing = coins / bag / upgrade tree UPGRADES (20) / BAITS / THEMES / BOBBERS, Market = 8 random-walk stocks with a slowly wandering average, price impact (IMPACT_MAX / IMPACT_SIZE) and a fee so that trading cannot be exploited into infinity; tested with a careful bot: about 3.4 x in an hour), slots_fish_art.py (the fish sprites: 16 body shapes x palette x pattern on a 40 x 32 board, centred into 28 x 22, outlined), slots_fish_icons.py (rod, Fish coin, chest, baits, bobbers, branch icon), tools/slots_fish_ui.py (FishPage: pond scene, minigame, bag, Fish tree, Shop, Market, Codex; one canvas with a hit list like the garden page). The licence is the upgrade 'fish_licence' (466 upgrades); it sets Fishing.unlocked, which is kept for ever. The Fishing branch is the 14th branch of the web (nodes n13_1..n13_8, 114 nodes); a node dict has 'coins' (slots_fish.NODE_COINS) which can_buy_node / buy_node check and take next to the tokens. SlotMachine.fish_* (fish_pb, fish_tick, fish_exchange, fish_sell_stock) is what the UI uses; load() also runs Fishing.catch_up for the night net. Tests for this round: test_v361j_fishing (pity, phone, sounds, fish, minigame, tree, baits, market, prestige nodes, the page at several sizes). NOT verified on real Windows: mouse wheel in the upgrade grid (the wheel goes to the focused widget there; the grid takes the focus on Enter), how the synthesised sounds sound on real speakers (they are only checked as waves and a spectrogram), the feel of the reeling minigame (hold the mouse button or Space) at 60 Hz on real hardware, the fish at 125-200 % scaling, the market balance over a long time, pity balance (simulated only) and the phone with the new rule.
      Daily challenge: daily_engine.REFILL_DAYS = 7, SHIELD_UNLOCK = 9, state key 'refill'; complete() adds a shield every 7 wins (only while shields < max and the first shield is unlocked).
      Jeopardy lifelines (SECRET tool, NOT in release_notes.txt): jeopardy_engine.py: game['lifelines'] = 0 to 4 of {name (24), effect, uses per team 1-5, amount, color}; LIFELINE_EFFECTS (hint, time = +seconds 5-300, double = x1.5-5 in half steps, safe, pass, reroll), new_lifeline / clean_lifeline (clean() drops junk and keeps 4), auto_hint(answer), clue key 'hint' (200 chars, optional). Session: left[team][i] uses, fx (extra, boost, safe, passed, answered, used, reroll, log) reset by open() / close() / release(), why_not / can_use / teams_for / use_lifeline, stake_for(team) (double), mark() ignores passed teams and loses nothing for 'safe' teams, release() puts a clue back unused (New clue). tools/jeopardy_stage.py: draw_lifelines (buttons y 474-524, team chooser when several teams can use one, keys 1-4 while a clue shows), actions lifeline / lifeline_team / lifeline_cancel, timer_len() adds extra_time(), passed teams are greyed, one dot per lifeline on every score tile, host_info() has 'hint' and 'lifelines' (shown in the host window). tools/jeopardy.py: Lifelines card in the editor (add / remove / name / effect / uses / seconds or factor / colour) and a Hint field per clue. Test: test_v361f_jeopardy_lifelines. NOT verified: how the strip looks with 4 long names and 8 teams, long questions (4+ lines) next to the lifeline strip, on real Windows at 125-200 % scaling.
      Tests: test_v361c_shields_bets (shields, bets), test_v361e_slots_tree (engine, web, saves), test_v361d_slots_ui (shop window). test_v30_silly changed (bet 10 needs 7700 credits now); test_v36_dice compares against the real date 2026-12-20 (it fails on that day only, not a code problem).
      NOT verified (slots): how the pacing feels over hours (tuned from a bot simulation, not long play), the grid and the web at 125-200 % scaling, drag / zoom feel on real hardware, tooltips near the window edge, Night shift offline income across a real restart, auto lever / auto buyer over a long idle run.
      NOT verified on real Windows: the Clipper hotkey in a real full-screen game, 90-240 fps (ddagrab) on real GPUs, microphone choice with real devices, the text reader (Windows OCR / Tesseract), the new Explorer menu entry, send-to-tool from the viewer on a real install, the mic-loop thresholds with real hardware, punch-in with a real microphone, the Extend canvas profiles with the real LaMa model (tests use a pretend network), the Event scheduler reasons with real task history, how the new things look at 125-200 % scaling.
      Tests (run per area, no full regression for 36.1): test_v361_calc_dates, test_v361_recorder, test_v361_feedback, test_v361_share_folders, test_v361_clipper, test_v361_viewer, test_v361_sendto, test_v361_extend_profiles, test_v361_display_theme; changed: test_v36_aim, test_v36_extend, test_v36_news, test_v27_sched_extras, test_v292_viewer, test_v26_winint, test_v282_assoc.


V36.2: UPDATE (no new tool, so 36.2; folder "toolbox v36.2", copied from v36.1; release_notes.txt lists only the visible changes of 36.2).
      New modules: slots_craft.py (Crafting engine: TRINKETS = 30 (id, name, icon, rarity tier, materials, effects, text...), MAX_WORN 3, cost_of / seconds_of / effects_of, Crafting.can_start / start / tick / catch_up / wear / swap / bonus), slots_craft_icons.py (trinket, branch and blessing icons; register() adds 'bless_<id>' and n_gacha), slots_stats.py (report(machine) = [(section, [(label, value, explanation)])] for the Stats page), slots_gacha.py (the Shrine: 30 BLESSINGS (id, name, stars, icon kind, colour, {bonus key: value}, flavour), Gacha class: tickets from win / harvest / chest, wish / wish_many with soft pity 66 (-10 per Shrine node) and hard pity 80, a 4-star or better every 10, `slots` = the only place a blessing exists, `levels`, `off`, `pending` (what the last wishes gave, put in a place with take(pi, i, open_places) which replaces what was there), `seen` = the codex, penalties never push a key under -80 %), customization.py (the Customization hub rules, no Tk), tools/slots_craft_ui.py, tools/slots_stats_ui.py, tools/slots_gacha_ui.py (ShrinePage + codex), tools/customization_ui.py (the hub window).
      silly_more.py: bonus() / pbonus() add the worn trinkets and the active blessings (only keys that exist in su.bonus / su.prestige_bonus); vertical is an upgrade (the machine starts with patterns_for(..., vertical=False) = 5 patterns, _gnorm scales the pay-out so that 5 patterns pay as much as 8); fish exchange and the Stock exchange are web nodes; Fishing licence (n13_1) and Greenhouse (n12_1) have 'permanent' = True and survive transcend(); gacha.unlocked / crafting.unlocked / garden.unlocked / fish.unlocked stay for good; token_gain() = su.tokens_for(run_best, pct, owned=claimed) (TOKEN_DIVISOR 1e12, TOKEN_GROWTH 1.25: with n tokens owned the next costs D x G^n credits in ONE run, k at once cost D x G^n x (G^k - 1) / (G - 1); banked is only a statistic now); time_skip(i) (slots_fish.SKIPS 15 min .. 5 h, 400 .. 1.5M Fish coins); idle() runs when the machine opens (no spin needed). slots_upgrades.py: 563 upgrades (GATED_FAMILIES have a 'gate' = power / craft / garden / fish and are hidden until open: SlotMachine.gate_open), 17 branches (Powerups index 15, Shrine index 16; Crafting after the Garden), 138 nodes; outer rings ask Fish coins (slots_fish.other_node_coins) and strong upgrades ask coins or rare fish (slots_fish._build_extra; the coins of a generator tier follow the generator number, not the family index).
      Fishing reel: Reel(..., chest=True) adds a treasure chest (shows 0.6 to 2.5 s in, stays CHEST_LIFE 7 s, CHEST_FILL 0.42 / s while the catcher is over it); a full catch waits for the chest while it is in the bar; the page gives a Wish ticket.
      UI: tools/slots_ui.py draws the nav buttons above the phone (nav_items(): up, skins, stats, then web / tr / garden / fish / craft / shrine when open; W = 784 so they clear the lever), set_top_hidden / toggle_top ('Hide top bar', cfg slots_hide_top), tools/slots_shop.py has the pages (Upgrades, Prestige, Transcend, Skins, Stats, Garden, Fishing, Crafting, Shrine). Settings > Appearance has a "Customization hub" card (settings.open_hub); the hub has colour schemes, accent, text colour, window bar colour, the clock (colour + font in one tab, switches, size), cursor skins, cursor trails and the title logo, and a "Any colour" tile that opens the colour chooser; light / dark, the automatic switch, snow and the search bar are NOT in the hub (they stay switches in Appearance); card items are arcade only and stay there. tools/arcade_trophies.py has a Game filter (Combobox).
      Cursor trail root cause (36.2): daily_store.trail_on() required the Daily challenge reward 'trail'; trails from the slot machine (su_trail_*) were pickable but never drawn. Now daily_store.trail_usable() = any entry of de.available(de.TRAILS), trail_style() falls back to the first available; test_v362_trailfix. Reduce motion (the Toolbox's own Settings > Accessibility switch) still hides it.
      Tests: test_v362_engine (vertical, powerups, permanent nodes, tokens, fish costs, time skips, garden, crafting, gacha), test_v362_ui (nav buttons, hide top bar, earners on open, pages, reel chest, achievements filter), test_v362_hub, test_v362_stats_gacha; changed for the new content: test_v30_silly, test_v324?, test_v342_arcade_engine, test_v351_achievements, test_v361c/d/e/g/h/i/j.
      NOT verified on a real Windows PC: how the whole 36.2 slot machine feels over hours (balance is tuned from simulations: pay-out about 92 %, token curve, ticket drop rates, pity, Fish coin prices), the new buttons / Shrine / Crafting / Stats / hub at 125-200 % scaling, the reel chest with a real mouse at 60 Hz, the colour chooser tile on Windows, and that old saves load as expected (they load in tests: unknown keys are ignored, the old Fishing licence upgrade is dropped and fishing stays open if it was bought).

V36.2 (later changes, dev notes): slots_upgrades._build_web now builds a TREE: STARTERS (Fortune n0_1, Greenhouse n12_1, Fishing licence n13_1) touch the core, GROWS_FROM says which node of which branch every other branch grows out of (e.g. Crafting from n12_2, Shrine from n15_3, Surge from Powerups), layout = radial wedges per subtree (no crossings; tests check it), STEP 68 / FIRST 84 px per depth. Node ids and the Transcend node are unchanged. Clover tokens: su.tokens_for(run_credits, pct, owned) works from the credits of the CURRENT run only; token k costs TOKEN_DIVISOR x TOKEN_GROWTH^owned (1e12, 1.25); credits_for_token(owned, pct) is the price of the next one; banked is a statistic only. customization.py: the caption category lists every preset (locked) plus the picker tile before the achievements are earned; customization_ui uses pixel fonts (negative sizes) for canvas text so the tiles fit at any Windows scaling. settings.py Appearance no longer builds the colour scheme, accent, text colour, clock, window bar, cursor and title cards (the hub has them); the old methods stay but are no-ops without their widgets. cursor_trail._over_toolbox: the trail shows over any Toolbox window. slots_garden_ui._layer: sky, hills and ground are painted once into PhotoImages (PIL) and cached per size and skin.

The Threshold (TRANSCEND_NODE 'xfinal') now sits at (0, 0) in the core: su.void_open(owned) = every node but the core and the Threshold is owned; can_reach(owned, xfinal) is void_open; slots_shop.void_core() / _draw_void draw the void (and hit-testing swaps core and Threshold). A Transcend resets the nodes, so the core is a normal core again afterwards.

V36.3: UPDATE (no new tool, so 36.3; folder "toolbox v36.3", copied from v36.2; release_notes.txt lists the visible changes since 36.1).
      Paint > Extend canvas ("AI edge extender just makes a blurry mess"). Findings (real LaMa big-lama on a real 3888x2592 photo with a ground-truth crop, 4 variants compared): (1) the network works at a fixed 512x512, so the whole canvas is squeezed down and the result blown up again: the new edges are smooth; (2) the pixels under the mask are ignored by the network (the 'start' fills / variants of the AI path change nothing in AI mode); (3) its colour at the seam is a bit pale, which shows as a lighter frame around the picture; (4) running the network on native-size 512 tiles was NOT better (weak output at picture borders, visible tile seams, 14 calls) and was dropped.
      Fix = post-processing in extend_engine.py, no new dependency (numpy + PIL only): harmonize(gen, canvas, mask, box) = per side the colour difference between the real edge strip and the generated strip, smoothed along the edge, pushed outwards with exp(-distance/lam) (lam = max(48, 0.7 x growth)) and faded past the ends of the picture, added to the new part only; real_detail(gen, canvas, mask, box, rng, amount) = self-exemplar detail transfer: low = Gaussian of the AI result (smoothed more further from the seam), every 16x16 patch (stride 8, Hann weighted) of the new part gets the high-pass detail (real - Gaussian(real)) of one of the 4 best matching real patches (matching on 4x4 cell means of the low-pass, chunked matmul, candidates thinned to about 24000) = real grain and texture, chosen at random with the engine's rng so versions differ in texture. extend() runs plan_steps passes WITHOUT grain, then polish() once at the end (detail from the ORIGINAL picture, not from already grown parts). PROFILES got "detail" (auto 0.85, photo 1.0, anime 0 = old flat path); photo "sharpen" is off (the unsharp mask amplified the haze); quick_fill/extend_once got grain=False for this. detail_ok(size, ext, profile) says if it runs: not for anime, not for pictures under 32 px, not above DETAIL_MAX_PIXELS (10 Mpx of final canvas; memory) - then the grain of before is used; harmonize stops at HARMONIZE_MAX_PIXELS (20 Mpx). progress gets one extra step. real_detail costs about 5-8 s on 2.2 Mpx on a 2-core CPU. paint_extend.py is unchanged (profile notes in PROFILES, news in news.py: "36.3" Paint / Paint::extend). On the test photo MAE against the truth is 18.7 (old 20.5), the frame is gone and the texture is real; limits: the AI's structure at edges is still weak (it cannot invent a new object), faint banding in plain skies is possible.
      Tests: test_v363_extend_sharp (new), test_v36_extend and test_v361_extend_profiles still pass. NOT verified on real Windows: speed of the detail step on the user's PC with big photos, the look on the user's own pictures (only tested on opencv_extra photos and synthetic ones), the 208 MB model download (done earlier on a real PC in 36.0).

V36.3 (slot machine expansion, dev notes; the visible changes are in release_notes.txt): "more upgrades, variety, rewards, crafting, fish, plants, prestige".
      Legacy-stability trick (so saves and old costs keep working): new content is only APPENDED, and old items keep their materials/costs through BASE_IDS / by_tier_base (slots_garden), IN_TIER_BASE / BASE_FISH (slots_fish), OLD_TRINKETS = 30 (slots_craft), OLD_BRANCHES = 17 (slots_upgrades) and NEW_FAMILY_KEYS (the families added in 36.3; _build_costs / _build_extra number the legacy families first).
      slots_upgrades.py: MECH_FAMILIES 7 -> 25 and GATED_FAMILIES 10 -> 26 (782 upgrades, was 563). New su.bonus() keys: lose_secs, big_win, diamond_secs, bar_secs, jackpot_mult, lucky_mult, free_win, garden_mut, fish_speed, fish_market, fish_auto, fish_offline, fish_xchg, gacha_ticket; prestige_bonus() has trinket_slots. New gate "gacha" (Wish stub line; silly_more.gate_open). GATED_KEYS in silly_more gets the new garden / fish / gacha keys so regular upgrades of those lines work in pbonus().
      Prestige web: 6 optional MASTERY arms (branch index 17-22, key "mastery": Harvest, Deep sea, Artisan, Wishes, Empire, Orb mastery) x 8 nodes = 48 nodes, 186 nodes in all (23 branches of 8 + core + Threshold). Node dicts have "optional": True; void_open() (the Threshold) ignores optional nodes; the arms grow out of ring 8 of Garden, Fishing, Crafting, Shrine, Fortune and Powerups (GROWS_FROM). Fourth hook / Fifth hook add trinket places (Crafting.max_worn = min(WORN_CAP 5, MAX_WORN 3 + trinket_slots); _changed() trims the worn list; saves may hold up to WORN_CAP).
      silly_more.spin(): big_win (wins of 25x the bet or more pay more, BIG_WIN_TIMES), free_win (on free spins), jackpot pays total * (5 + jackpot_mult), lucky pays total * (2 + lucky_mult), bell / bar / diamond wins add seconds of income (bar_secs, diamond_secs), lose_secs on a dead spin.
      Content: 16 crops (64), 16 recipes, 3 fertilizers (turbo x4 grow speed, jumbo x3 harvest, seedy >= 2 seeds back); 16 fish (70), 5 tree cards at depth 4 (a 5th row, tree height 5 * (ch + 22)), baits star / void, themes coral / storm / sakura, bobbers sushi / rainbow / void, stocks tide / abyss; 20 trinkets (50); 10 blessings (40, EFFECT_NAMES extended); 6 branch icons (n_harvest, n_deep, n_artisan, n_wish, n_empire, n_orbs). Bait strip in slots_fish_ui is now 3 columns x 2 rows (6 baits did not fit in one row).
      Balance: the analytic pay-out with EVERYTHING bought stays below 1.9 (test_v361e); it was 1.78 in 36.2 and is 1.875 now (grandpay 0.005 / tier, Empire win_pct 0.01 + 0.015, big_win 0.03, tripleluck 0.1, megajack 0.5, freelunch 0.10 were lowered for that). The simulated realized return with everything bought went from 3.49 to 5.21 (accepted as an end-game state: that needs every one of the 782 upgrades and 186 nodes). Discount stays capped at 50 %, so there are no new discount families.
      Achievements (arcade_achievements.py): slots_up_600 / up_750, g_c64, f_d70, c_50, w_b40, mastery_1 / 24 / 48 (stat "mastery" = owned optional nodes, reported next to "nodes" in slots_ui); the old "all 48 crops / 54 fish / 30 trinkets / 30 blessings" achievements keep their ids but now say "see 48 different crops" etc.
      Tests: test_v363_slots_expand (new); counts edited in test_v361e / g / h / j and test_v362_engine. NOT verified on real Windows: how the 186-node web looks and pans at 125-200 % scaling, the pacing of the new content over hours (balanced from a bot simulation only), the new Fishing bait layout on small windows.

V36.3 (slot machine, second round, dev notes; visible changes are in release_notes.txt): "more variety, farming, fishing, ascension, permanent farm upgrades, trinkets/blessings, AFK minigames, house prestige with Alpha coins, stylised fishing scene, autosell".
      Garden (slots_garden.py): new regular upgrades seller (Auto-seller, auto_sell() sells everything above self.keep, rarest first, called from auto_work), scarecrow, compost, seedbank, hotbed; HEIRLOOMS (12 permanent upgrades, bought with sprouts, state self.heir, never reset; the Harvest Mastery arm n17_* is in su.PERMANENT). UI: "Heirlooms" subtab and a "Keep N" button in Bag > Materials (slots_garden_ui.py). The auto-planter and auto-harvester already existed (planter / harvester upgrades).
      Fishing (slots_fish.py): tree 24 -> 36 upgrades (TREE_ROWS 7, new auto5 Auto-seller = key "autosell", self.autosell toggle), ASCENSION: can_ascend() needs tree_complete(); ascend() resets levels and coins (coins = total("start")), asc += 1, gives pearl_gain() Pearls; fish prices x (1 + 0.25 * asc); PEARLS (12 perks, kept for ever, in total()). The auto-fisher already existed (auto1). UI: "Ascend" tab (slots_fish_ui.py), pond scene redrawn (draw_scene / draw_angler, canvas items only).
      Upgrades: MECH_FAMILIES 24 -> 34 and GATED_FAMILIES 26 -> 43 (957 upgrades; the old "franchise" tier id is shared by nothing now, the new one is "megafranchise"; hyperloop must stay below PRICE_TOP). Analytic pay-out with everything bought is still < 1.9 (the new lines only touch income / offline / interest / collector / industry / garden / fish / craft / gacha keys). 70 trinkets, 50 blessings (every blessing needs a bad side: test_v362_engine).
      Arcade (slots_arcade.py + tools/slots_arcade_ui.py): Arcade() on the machine (self.arcade, saved under "arcade"), opens when tokens_total >= 1. Four games, every payout table normalised to a mean of 1 x BASE_CHIPS (simulated in test_v363_slots_more); Chips -> credits at CASH_SECS = 0.12 s of income per Chip; upgrades bought with Chips; rewards (credits / Wish ticket / Fish coins / sprouts) paid by SlotMachine._arcade_reward; catch_up() for offline (Night shift), ticked from slots_ui.arcade_background.
      House (slots_house.py): House() (self.house, saved under "house"), opens at tokens_total >= 25. Bricks cost BRICK_BASE * 1.32^n, each gives +2% income through income_mult(); renovate() gives Alpha coins; Alpha tree (Arcade / House / Income) and 8 COSMETICS; a bought cosmetic is a facts()["house_cos"] entry that slots_meta.UNLOCKS / skin_unlocked turn into Toolbox rewards (trails alphas / brickdust in daily_engine, felt brickwork, back alpha, schemes Brick / Alpha in theme.py + slots_unlocks.SCHEME_UNLOCKS, skins brick / alpha).
      Jeopardy (hidden tool): the final-clue answer flash was a draw jump + double-click: the flip now draws the answer where the reveal screen draws it and a_final_reveal / a_results ignore input for 0.25 s (too_soon). Could not reproduce the exact report on screen.
      Tests: test_v363_slots_more (new), test_v363_jeopardy_final (new); counts edited in test_v361g / j, test_v362_engine, test_v363_slots_expand. NOT verified on real Windows: arcade / house pacing over hours (balance is from simulation and arithmetic), the new tabs at 125-200 % scaling, the look of the new pond scene (only checked on xvfb screenshots), the Jeopardy flash fix.
