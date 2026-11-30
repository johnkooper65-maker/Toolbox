"""Drag files out of an archive window (and copy them) the way WinRAR and 7-Zip do.

The drag starts at once. Nothing is unpacked until the place you drop on (Explorer, the desktop, a game folder ...) actually asks
for the files - Explorer then shows its own "Copying" window while they are made. If the files were already prepared in the
background (selecting them does that) the copy simply starts straight away.

How: an OLE data object that offers the files as *virtual files* (FileGroupDescriptorW + FileContents, which Explorer understands)
and, for programs that only know real files (browsers, chat apps ...), a file list (CF_HDROP) that is made when asked for.

Windows only, through pywin32. Without pywin32 (or off Windows, or after any failure) `available()` is False / the calls return
False and the archive window keeps doing it the older way: prepare the files, then hand them over.
"""
import datetime
import os
import struct
import sys
import threading

IS_WIN = sys.platform.startswith("win")
_mods = None                      # the pywin32 pieces, loaded the first time they are needed (False = not there)
_keep = []                        # data objects that must stay alive while Windows can still ask them for files
_clip_data = None                 # the data object last put on the clipboard
DROPEFFECT_COPY = 1
STGM_READ_DENY_WRITE = 0x20
FILE_ATTRIBUTE_NORMAL = 0x80
FILE_ATTRIBUTE_DIRECTORY = 0x10
FD_ATTRIBUTES, FD_WRITESTIME, FD_FILESIZE, FD_PROGRESSUI = 0x4, 0x20, 0x40, 0x4000
MK_LBUTTON = 1


def _load():
    global _mods
    if _mods is None:
        try:
            import pythoncom
            import pywintypes
            import win32clipboard
            import winerror
            from win32com.server.exception import COMException
            from win32com.server.util import NewEnum, wrap
            from win32com.shell import shell
            _mods = {"pythoncom": pythoncom, "pywintypes": pywintypes, "clip": win32clipboard, "winerror": winerror,
                     "COMException": COMException, "NewEnum": NewEnum, "wrap": wrap, "shell": shell}
        except Exception:                                         # noqa: BLE001 - not installed: the older way is used
            _mods = False
    return _mods or None


def available():
    """True when virtual-file drag and copy can be used on this PC."""
    return IS_WIN and not os.environ.get("TOOLBOX_NO_VIRTUAL_DRAG") and _load() is not None


class Offer:
    """What is being offered.
    items: [dict(rel='dir/sub/file.txt', arc='the name inside the archive', is_dir=False, size=123, mtime=(y, m, d, h, mi, s) or None)]
           in the order they should be created (folders before what is in them); `rel` is where it lands in the drop folder.
    tops:  the archive names of the items that were picked (for programs that want a plain file list).
    ensure(): makes sure the files are unpacked (waits if it must) and returns the folder they are in, laid out by their
              names inside the archive. Raises when that is not possible."""

    def __init__(self, items, tops, ensure):
        self.items, self.tops, self._ensure = items, tops, ensure
        self._lock = threading.Lock()
        self._dest = None
        self.error = None

    def dest(self):
        with self._lock:
            if self._dest is None:
                try:
                    self._dest = self._ensure()
                except Exception as ex:                           # noqa: BLE001
                    self.error = ex
                    raise
            return self._dest

    def path_of(self, index):
        from toolbox_app.archive_engine import safe_join
        return safe_join(self.dest(), self.items[index]["arc"])

    def top_paths(self):
        from toolbox_app.archive_engine import safe_join
        d = self.dest()
        return [p for p in (safe_join(d, t) for t in self.tops) if p and os.path.exists(p)]

    def descriptors(self):
        m = _load()
        out = []
        for it in self.items:
            d = {"cFileName": it["rel"].replace("/", "\\")}
            flags = FD_ATTRIBUTES | FD_PROGRESSUI
            if it["is_dir"]:
                d["dwFileAttributes"] = FILE_ATTRIBUTE_DIRECTORY
            else:
                d["dwFileAttributes"] = FILE_ATTRIBUTE_NORMAL
                d["nFileSize"] = int(it["size"] or 0)
                flags |= FD_FILESIZE
            t = it.get("mtime")
            if t:
                try:
                    d["ftLastWriteTime"] = m["pywintypes"].Time(datetime.datetime(*t[:6]))
                    flags |= FD_WRITESTIME
                except Exception:                                 # noqa: BLE001 - no time is fine
                    pass
            d["dwFlags"] = flags
            out.append(d)
        return out


def hdrop_bytes(paths):
    names = "".join(os.path.normpath(str(p)) + "\0" for p in paths) + "\0"
    return struct.pack("<IiiII", 20, 0, 0, 0, 1) + names.encode("utf-16-le")


_classes_made = None


def _classes():
    """The two COM objects. Made once, because defining them needs pythoncom."""
    global _classes_made
    if _classes_made is not None:
        return _classes_made
    m = _load()
    pythoncom, clip, winerror, COMException, NewEnum, shell = (m["pythoncom"], m["clip"], m["winerror"], m["COMException"],
                                                                 m["NewEnum"], m["shell"])
    cf_group = clip.RegisterClipboardFormat("FileGroupDescriptorW")
    cf_contents = clip.RegisterClipboardFormat("FileContents")
    cf_effect = clip.RegisterClipboardFormat("Preferred DropEffect")
    cf_hdrop = 15
    content, hglobal, istream = pythoncom.DVASPECT_CONTENT, pythoncom.TYMED_HGLOBAL, pythoncom.TYMED_ISTREAM

    def com_fail(hr):
        return COMException(hresult=hr)

    class FileData:
        _com_interfaces_ = [pythoncom.IID_IDataObject]
        _public_methods_ = ["GetData", "GetDataHere", "QueryGetData", "GetCanonicalFormatEtc", "SetData", "EnumFormatEtc",
                            "DAdvise", "DUnadvise", "EnumDAdvise"]

        def __init__(self, offer):
            self.offer = offer
            self.formats = [(cf_group, None, content, -1, hglobal), (cf_contents, None, content, -1, istream),
                            (cf_hdrop, None, content, -1, hglobal), (cf_effect, None, content, -1, hglobal)]

        def _check(self, fe):
            cf, _ptd, aspect, index, tymed = fe
            if not aspect & content:
                raise com_fail(winerror.DV_E_DVASPECT)
            if cf in (cf_group, cf_hdrop, cf_effect):
                if not tymed & hglobal:
                    raise com_fail(winerror.DV_E_TYMED)
            elif cf == cf_contents:
                if not tymed & istream:
                    raise com_fail(winerror.DV_E_TYMED)
                if index < 0 or index >= len(self.offer.items) or self.offer.items[index]["is_dir"]:
                    raise com_fail(winerror.DV_E_LINDEX)
            else:
                raise com_fail(winerror.DV_E_FORMATETC)
            return cf, index

        def QueryGetData(self, fe):
            cf, index = fe[0], fe[3]
            if cf == cf_contents and index == -1:                 # "do you have file contents at all?"
                if not fe[4] & istream:
                    raise com_fail(winerror.DV_E_TYMED)
                return None
            self._check(fe)
            return None

        def GetData(self, fe):
            try:
                cf, index = self._check(fe)
                stg = pythoncom.STGMEDIUM()
                if cf == cf_group:
                    stg.set(hglobal, shell.FILEGROUPDESCRIPTORAsString(self.offer.descriptors(), True))
                elif cf == cf_effect:
                    stg.set(hglobal, struct.pack("<I", DROPEFFECT_COPY))
                elif cf == cf_hdrop:
                    paths = self.offer.top_paths()
                    if not paths:
                        raise com_fail(winerror.E_FAIL)
                    stg.set(hglobal, hdrop_bytes(paths))
                else:
                    path = self.offer.path_of(index)
                    if not path or not os.path.isfile(path):
                        raise com_fail(winerror.E_FAIL)
                    stream = shell.SHCreateStreamOnFileEx(path, STGM_READ_DENY_WRITE, FILE_ATTRIBUTE_NORMAL, False, None)
                    stg.set(istream, stream)
                return stg
            except COMException:
                raise
            except Exception:                                     # noqa: BLE001 - never let a Python error reach Explorer as a crash
                raise com_fail(winerror.E_FAIL)

        def GetDataHere(self, fe):
            raise com_fail(winerror.E_NOTIMPL)

        def GetCanonicalFormatEtc(self, fe):
            raise com_fail(winerror.DATA_S_SAMEFORMATETC)

        def SetData(self, fe, medium, release=0):
            raise com_fail(winerror.E_NOTIMPL)

        def EnumFormatEtc(self, direction):
            if direction != pythoncom.DATADIR_GET:
                raise com_fail(winerror.E_NOTIMPL)
            return NewEnum(self.formats, iid=pythoncom.IID_IEnumFORMATETC)

        def DAdvise(self, fe, flags, sink):
            raise com_fail(winerror.OLE_E_ADVISENOTSUPPORTED)

        def DUnadvise(self, connection):
            raise com_fail(winerror.OLE_E_ADVISENOTSUPPORTED)

        def EnumDAdvise(self):
            raise com_fail(winerror.OLE_E_ADVISENOTSUPPORTED)

    class DropSource:
        _com_interfaces_ = [pythoncom.IID_IDropSource]
        _public_methods_ = ["QueryContinueDrag", "GiveFeedback"]

        def QueryContinueDrag(self, escape_pressed, key_state):
            if escape_pressed:
                return winerror.DRAGDROP_S_CANCEL
            if not key_state & MK_LBUTTON:
                return winerror.DRAGDROP_S_DROP
            return 0

        def GiveFeedback(self, effect):
            return winerror.DRAGDROP_S_USEDEFAULTCURSORS

    _classes_made = (FileData, DropSource)
    return _classes_made


def _ole():
    m = _load()
    try:
        m["pythoncom"].OleInitialize()
    except Exception:                                             # noqa: BLE001 - already initialised (Tk's drag-and-drop does it)
        pass
    return m


def start_drag(offer):
    """Run a drag with the mouse button held down. Returns True when a drag ran (dropped or cancelled), False when it could
    not be started at all (nothing happened; use the older way)."""
    if not available():
        return False
    try:
        m = _ole()
        FileData, DropSource = _classes()
        data = m["wrap"](FileData(offer), iid=m["pythoncom"].IID_IDataObject, useDispatcher=0)
        source = m["wrap"](DropSource(), iid=m["pythoncom"].IID_IDropSource, useDispatcher=0)
        _keep.append(data)
        del _keep[:-4]                                            # the last few: a slow drop target may still be reading
        m["pythoncom"].DoDragDrop(data, source, DROPEFFECT_COPY)
        return True
    except Exception:                                             # noqa: BLE001
        return False


def copy_to_clipboard(offer):
    """Put the files on the clipboard as virtual files; they are made when something pastes them."""
    if not available():
        return False
    try:
        m = _ole()
        FileData, _DropSource = _classes()
        data = m["wrap"](FileData(offer), iid=m["pythoncom"].IID_IDataObject, useDispatcher=0)
        m["pythoncom"].OleSetClipboard(data)
        global _clip_data
        _clip_data = data
        _keep.append(data)
        del _keep[:-4]
        return True
    except Exception:                                             # noqa: BLE001
        return False


def clipboard_is_current():
    """True while the files we put on the clipboard (as virtual files) are still what is on it."""
    if _clip_data is None or not available():
        return False
    try:
        return bool(_load()["pythoncom"].OleIsCurrentClipboard(_clip_data))
    except Exception:                                             # noqa: BLE001
        return False


def build_items(entries, tree):
    """The Offer pieces for the picked archive entries: (items, tops) - or None when two picked things share a name
    (they can't both land at the top of the drop folder; the older way renames them)."""
    items, tops, seen = [], [], set()
    for e in entries:
        key = e.base.lower()
        if not e.base or key in seen:
            return None
        seen.add(key)
        tops.append(e.name)
        if e.is_dir:
            items.append({"rel": e.base, "arc": e.name, "is_dir": True, "size": 0, "mtime": e.mtime})
            prefix = e.name + "/"
            for name, sub in tree.by_name.items():
                if name.startswith(prefix):
                    items.append({"rel": e.base + "/" + name[len(prefix):], "arc": name, "is_dir": sub.is_dir,
                                  "size": 0 if sub.is_dir else sub.size, "mtime": sub.mtime})
        else:
            items.append({"rel": e.base, "arc": e.name, "is_dir": False, "size": e.size, "mtime": e.mtime})
    return items, tops
