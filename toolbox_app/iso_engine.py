"""Read .iso disc images without mounting them (pure Python): ISO 9660 with Joliet (long names) and Rock Ridge (Unix names),
and UDF (DVD / Blu-ray / Windows discs). Gives the list of files and a file-like reader for each one."""
import os
import struct

SECTOR = 2048
MAX_ENTRIES = 300_000
MAX_DEPTH = 96
MAX_DIR_BYTES = 64 * 1024 * 1024


class IsoError(Exception):
    pass


class ExtentFile:
    """Read-only file made of pieces of the image: [(byte offset in the image or None for zeros, length)]."""

    def __init__(self, path, extents, size):
        self.extents = [(o, n) for o, n in extents if n > 0]
        self.size = size
        self.pos = 0
        self.fh = open(path, "rb")

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        base = (0, self.pos, self.size)[whence]
        self.pos = max(0, min(self.size, base + offset))
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        out = []
        at = 0
        for off, length in self.extents:
            if n <= 0:
                break
            if self.pos >= at + length:
                at += length
                continue
            skip = self.pos - at
            take = min(length - skip, n)
            if off is None:
                out.append(b"\0" * take)
            else:
                self.fh.seek(off + skip)
                data = self.fh.read(take)
                out.append(data)
                if len(data) < take:                         # the image is cut short
                    self.pos += len(data)
                    break
            self.pos += take
            n -= take
            at += length
        return b"".join(out)

    def close(self):
        self.fh.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Item:
    __slots__ = ("name", "is_dir", "size", "mtime", "extents")

    def __init__(self, name, is_dir, size, mtime, extents):
        self.name, self.is_dir, self.size, self.mtime, self.extents = name, is_dir, size, mtime, extents


def is_iso(path):
    """True when the file has an ISO 9660 or UDF signature."""
    try:
        with open(path, "rb") as f:
            f.seek(16 * SECTOR)
            for _ in range(24):
                d = f.read(SECTOR)
                if len(d) < 7:
                    return False
                if d[1:6] in (b"CD001", b"BEA01", b"NSR02", b"NSR03"):
                    return True
                if d[0] == 255:
                    break
    except OSError:
        return False
    return False


def open_image(path):
    """(items, label) for the image: the best listing of ISO 9660 (Rock Ridge / Joliet) and UDF."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            descriptors = _volume_descriptors(f, size)
            options = []                                      # (label, items, links that can't be read, preference on a tie)
            if descriptors["pvd"] is not None:
                try:
                    rr = _has_rock_ridge(f, descriptors["pvd"], size)
                    items, links = _walk(f, descriptors["pvd"], size, rr=True)
                    options.append(("ISO 9660 + Rock Ridge" if rr else "ISO 9660", items, links, 3 if rr else 0))
                except IsoError:
                    pass
            if descriptors["joliet"] is not None:
                try:
                    options.append(("Joliet",) + _walk(f, descriptors["joliet"], size, joliet=True) + (1,))
                except IsoError:
                    pass
            if descriptors["udf"]:
                try:
                    options.append(("UDF", _udf_items(f, size), 0, 2))
                except IsoError:
                    pass
    except OSError as e:
        raise IsoError("Couldn't read the file (%s)" % e) from None
    except (struct.error, IndexError, ValueError, MemoryError) as e:
        raise IsoError("This disc image is damaged (%s)" % e.__class__.__name__) from None
    if not options:
        raise IsoError("This isn't a disc image Toolbox can read (no ISO 9660 or UDF structure was found)")

    best = max(options, key=lambda o: (sum(1 for i in o[1] if not i.is_dir) + o[2], o[3]))     # the fullest listing; then the best names
    return best[1], best[0]


# ------------------------------------------------------------------------------------------------ ISO 9660
def _volume_descriptors(f, size):
    out = {"pvd": None, "joliet": None, "udf": False}
    for n in range(16, 16 + 64):
        f.seek(n * SECTOR)
        d = f.read(SECTOR)
        if len(d) < SECTOR:
            break
        ident, kind = d[1:6], d[0]
        if ident in (b"BEA01", b"NSR02", b"NSR03"):
            out["udf"] = True
            continue
        if ident != b"CD001":
            if out["pvd"] is None and not out["udf"] and n > 17:
                break
            continue
        if kind == 1 and out["pvd"] is None:
            out["pvd"] = d
        elif kind == 2 and d[88:91] in (b"%/@", b"%/C", b"%/E") and out["joliet"] is None:
            out["joliet"] = d
        elif kind == 255:
            break
    if not out["udf"]:                                    # some images only carry the UDF anchor at sector 256
        f.seek(256 * SECTOR)
        d = f.read(16)
        out["udf"] = len(d) == 16 and struct.unpack("<H", d[:2])[0] == 2
    return out


def _date(b):
    try:
        y, mo, d, h, mi, s = b[0] + 1900, b[1], b[2], b[3], b[4], b[5]
        return (y, mo, d, h, mi, s) if 1 <= mo <= 12 and 1 <= d <= 31 else None
    except IndexError:
        return None


def _records(blob):
    """The directory records of one directory (each as bytes); records never cross a sector."""
    pos = 0
    n = len(blob)
    while pos < n:
        ln = blob[pos]
        if ln == 0:
            pos = (pos // SECTOR + 1) * SECTOR
            continue
        if pos + ln > n or ln < 34:
            break
        yield blob[pos:pos + ln]
        pos += ln


def _read_blob(f, lba, length, size):
    if length > MAX_DIR_BYTES:
        raise IsoError("A folder on this disc is far too big - the image looks damaged")
    off = lba * SECTOR
    if off >= size or off + length > size + SECTOR:
        raise IsoError("A folder lies outside the image - it looks cut short or damaged")
    f.seek(off)
    return f.read(length)


def _rr_entries(rec, f, size):
    """The Rock Ridge entries (signature, data) in the system use area of a directory record (follows CE continuations)."""
    ln_id = rec[32]
    start = 33 + ln_id
    if start % 2:
        start += 1
    area = rec[start:]
    out = []
    for _ in range(8):
        pos, nxt = 0, None
        while pos + 4 <= len(area):
            sig, ln = area[pos:pos + 2], area[pos + 2]
            if ln < 4 or pos + ln > len(area):
                break
            data = area[pos + 4:pos + ln]
            if sig == b"CE" and len(data) >= 24:
                blk, off, cl = struct.unpack("<III", data[0:4] + data[8:12] + data[16:20])
                nxt = (blk, off, cl)
            else:
                out.append((sig, data))
            pos += ln
        if nxt is None or nxt[2] > SECTOR * 4:
            break
        f.seek(nxt[0] * SECTOR + nxt[1])
        area = f.read(nxt[2])
    return out


def _has_rock_ridge(f, pvd, size):
    root = pvd[156:190]
    lba, ln = struct.unpack("<I", root[2:6])[0], struct.unpack("<I", root[10:14])[0]
    blob = _read_blob(f, lba, min(ln, SECTOR), size)
    first = next(_records(blob), None)
    return first is not None and any(sig in (b"SP", b"RR", b"NM", b"PX") for sig, _d in _rr_entries(first, f, size))


def _walk(f, vd, size, joliet=False, rr=False):
    root = vd[156:190]
    root_lba, root_len = struct.unpack("<I", root[2:6])[0], struct.unpack("<I", root[10:14])[0]
    items, links = [], 0
    seen = set()
    stack = [("", root_lba, root_len, 0)]
    while stack:
        base, lba, length, depth = stack.pop()
        if depth > MAX_DEPTH or lba in seen:
            continue
        seen.add(lba)
        blob = _read_blob(f, lba, length, size)
        cur = None                                        # a file that is stored in several pieces
        for rec in _records(blob):
            ident = rec[33:33 + rec[32]]
            if ident in (b"\x00", b"\x01"):
                continue
            flags = rec[25]
            elba, elen = struct.unpack("<I", rec[2:6])[0], struct.unpack("<I", rec[10:14])[0]
            name = None
            child = None
            if rr:
                skip = False
                parts = []
                for sig, data in _rr_entries(rec, f, size):
                    if sig == b"NM" and data and not data[0] & 6:      # (flags 2 / 4 name the folder itself / its parent)
                        parts.append(data[1:])
                    elif sig == b"SL":
                        skip, links = True, links + 1     # a symbolic link: nothing to read
                    elif sig == b"RE":
                        skip = True                       # the moved copy of a deep folder; it is reached through its CL link
                    elif sig == b"CL" and len(data) >= 4:
                        child = struct.unpack("<I", data[:4])[0]
                if skip:
                    continue
                if parts:
                    name = b"".join(parts).decode("utf-8", "replace")
            if name is None:
                if joliet:
                    name = ident.decode("utf-16-be", "replace")
                else:
                    name = ident.decode("latin-1")
                    if ";" in name:
                        name = name.rsplit(";", 1)[0]
                    if name.endswith("."):
                        name = name[:-1]
            name = name.replace("/", "_").replace("\x00", "")
            if not name:
                continue
            full = base + name
            is_dir = bool(flags & 2) or child is not None
            if is_dir:
                if child is not None:                     # a folder that was moved to keep the tree shallow
                    dl = _read_blob(f, child, SECTOR, size)
                    first = next(_records(dl), None)
                    elba, elen = (struct.unpack("<I", first[2:6])[0], struct.unpack("<I", first[10:14])[0]) if first else (child, SECTOR)
                items.append(Item(full, True, 0, _date(rec[18:25]), None))
                stack.append((full + "/", elba, elen, depth + 1))
            else:
                if cur is None:
                    cur = [full, [], 0, _date(rec[18:25])]
                cur[1].append((elba * SECTOR, elen))
                cur[2] += elen
                if not flags & 0x80:                      # that was the last piece
                    items.append(Item(cur[0], False, cur[2], cur[3], cur[1]))
                    cur = None
            if len(items) > MAX_ENTRIES:
                raise IsoError("This disc has too many files for Toolbox to list")
    return items, links


# ------------------------------------------------------------------------------------------------ UDF
def _tag(d):
    return struct.unpack("<H", d[:2])[0] if len(d) >= 16 else 0


class _Udf:
    """The bits of UDF that matter for listing and reading files: partitions (plain and Blu-ray "metadata" ones), the file
    set, file entries with their allocation descriptors, and folder entries."""

    def __init__(self, f, size):
        self.f, self.size = f, size
        self.parts = {}                                   # partition number -> first sector
        self.maps = []                                    # [(kind, partition number)] - the "partition reference" numbers of the disc
        self.meta = None                                  # extents of the metadata file (Blu-ray / UDF 2.50)
        self.fsd = None                                   # (block, partition reference) of the file set

    def sector(self, n):
        if n < 0 or n * SECTOR >= self.size:
            raise IsoError("The disc image is cut short or damaged")
        self.f.seek(n * SECTOR)
        d = self.f.read(SECTOR)
        if len(d) < SECTOR:
            raise IsoError("The disc image is cut short or damaged")
        return d

    def load(self):
        avdp = None
        for n in (256, max(0, self.size // SECTOR - 1), max(0, self.size // SECTOR - 257)):
            try:
                d = self.sector(n)
            except IsoError:
                continue
            if _tag(d) == 2:
                avdp = d
                break
        if avdp is None:
            raise IsoError("No UDF anchor found")
        ext_len, seq = struct.unpack("<II", avdp[16:24])
        count, lvd, at = max(1, min(ext_len // SECTOR, 256)), None, 0
        while at < count:
            d = self.sector(seq + at)
            t = _tag(d)
            if t == 5:
                self.parts[struct.unpack("<H", d[22:24])[0]] = struct.unpack("<I", d[188:192])[0]
            elif t == 6:
                lvd = d
            elif t == 3:                                  # volume descriptor pointer: the sequence goes on elsewhere
                l2, seq = struct.unpack("<II", d[20:28])
                count, at = max(1, min(l2 // SECTOR, 256)), 0
                continue
            elif t == 8:
                break
            at += 1
        if lvd is None or not self.parts:
            raise IsoError("The UDF volume description is incomplete")
        n_maps = struct.unpack("<I", lvd[268:272])[0]
        pos = 440
        meta_at = None
        for _ in range(min(n_maps, 8)):
            kind, ln = lvd[pos], lvd[pos + 1]
            if ln < 6:
                break
            if kind == 1:
                self.maps.append(("phys", struct.unpack("<H", lvd[pos + 4:pos + 6])[0]))
            elif kind == 2 and ln >= 44:
                num = struct.unpack("<H", lvd[pos + 38:pos + 40])[0]
                if b"Metadata" in lvd[pos + 5:pos + 36]:
                    self.maps.append(("meta", num))
                    meta_at = (len(self.maps) - 1, struct.unpack("<I", lvd[pos + 40:pos + 44])[0])
                else:
                    self.maps.append(("virtual", num))
            pos += ln
        if meta_at is not None:                           # the metadata file says where the folders really are
            ref, loc = meta_at
            phys = next((i for i, m in enumerate(self.maps) if m[0] == "phys" and m[1] == self.maps[ref][1]), None)
            if phys is None:
                raise IsoError("A UDF partition is missing")
            fe = self.file_entry(self.to_sector(phys, loc))
            self.meta = self.extent_list(fe, phys, True)
        _len, lbn, part = struct.unpack("<IIH", lvd[248:258])
        self.fsd = (lbn, part)

    def to_sector(self, partref, lbn, data=False):
        """The sector of a block of a partition. File data of a Blu-ray disc is in the plain partition even when the file's
        entry is in the metadata one."""
        if partref >= len(self.maps):
            raise IsoError("A UDF partition is missing")
        kind, num = self.maps[partref]
        if kind == "meta" and not data and self.meta is not None:
            at = lbn * SECTOR
            for off, ln in self.meta:
                if at < ln:
                    if off is None:
                        break
                    return (off + at) // SECTOR
                at -= ln
            raise IsoError("The UDF metadata is damaged")
        if kind in ("phys", "meta") and num in self.parts:
            return self.parts[num] + lbn
        raise IsoError("This UDF disc uses a layout Toolbox can't read")

    def file_entry(self, sector):
        d = self.sector(sector)
        if _tag(d) not in (261, 266):
            raise IsoError("A UDF file entry is damaged")
        return d

    @staticmethod
    def descriptors(fe):
        """(allocation type, the allocation descriptor bytes, length of the file) of a file entry."""
        alloc = struct.unpack("<H", fe[34:36])[0] & 7
        info_len = struct.unpack("<Q", fe[56:64])[0]
        if _tag(fe) == 261:
            l_ea, l_ad = struct.unpack("<II", fe[168:176])
            base = 176
        else:
            l_ea, l_ad = struct.unpack("<II", fe[208:216])
            base = 216
        return alloc, fe[base + l_ea:base + l_ea + l_ad], info_len

    def extent_list(self, fe, partref, data):
        """[(byte offset in the image or None for zeros, length)] of what a file entry holds."""
        alloc, ads, info_len = self.descriptors(fe)
        if alloc == 3:
            raise IsoError("This UDF disc uses a layout Toolbox can't read")
        step = 8 if alloc == 0 else 16
        out, total, guard = [], 0, 0
        queue = [ads]
        while queue and guard < 100_000:
            blob = queue.pop(0)
            for i in range(0, len(blob) - step + 1, step):
                guard += 1
                raw, lbn = struct.unpack("<II", blob[i:i + 8])
                length, kind = raw & 0x3FFFFFFF, raw >> 30
                part = struct.unpack("<H", blob[i + 8:i + 10])[0] if step == 16 else partref
                if length == 0:
                    break
                if kind == 3:                             # the descriptors go on in another block
                    queue.append(self.sector(self.to_sector(part, lbn))[24:24 + length])
                    break
                total += length
                out.append((self.to_sector(part, lbn, data) * SECTOR if kind == 0 else None, length))
        if out and total > info_len:                      # the last piece is only as long as the file really is
            off, ln = out[-1]
            out[-1] = (off, max(0, ln - (total - info_len)))
        return out


def _udf_items(f, size):
    u = _Udf(f, size)
    u.load()
    d = u.sector(u.to_sector(u.fsd[1], u.fsd[0]))
    if _tag(d) != 256:
        raise IsoError("The UDF file set is damaged")
    root = (struct.unpack("<I", d[404:408])[0], struct.unpack("<H", d[408:410])[0])
    items, seen = [], set()
    stack = [("",) + root + (0,)]
    while stack:
        base, lbn, part, depth = stack.pop()
        if depth > MAX_DEPTH or (part, lbn) in seen:
            continue
        seen.add((part, lbn))
        blob = _folder_bytes(u, u.file_entry(u.to_sector(part, lbn)), part)
        pos = 0
        while pos + 38 <= len(blob) and _tag(blob[pos:pos + 16]) == 257:
            fchar, l_fi = blob[pos + 18], blob[pos + 19]
            icb_lbn, icb_part = struct.unpack("<I", blob[pos + 24:pos + 28])[0], struct.unpack("<H", blob[pos + 28:pos + 30])[0]
            l_iu = struct.unpack("<H", blob[pos + 36:pos + 38])[0]
            raw = blob[pos + 38 + l_iu:pos + 38 + l_iu + l_fi]
            pos += (38 + l_iu + l_fi + 3) & ~3
            if fchar & 0x0C or not raw:                   # a deleted entry, or the link to the parent folder
                continue
            name = raw[1:].decode("utf-16-be" if raw[0] == 16 else "latin-1", "replace").replace("/", "_").replace("\x00", "")
            if not name:
                continue
            fe = u.file_entry(u.to_sector(icb_part, icb_lbn))
            full = base + name
            mt = fe[84:96] if _tag(fe) == 261 else fe[92:104]
            when = (struct.unpack("<H", mt[2:4])[0], mt[4], mt[5], mt[6], mt[7], mt[8]) if mt[4] else None
            if fe[27] == 4 or fchar & 2:
                items.append(Item(full, True, 0, when, None))
                stack.append((full + "/", icb_lbn, icb_part, depth + 1))
            elif fe[27] in (5, 0):
                alloc, ads, info_len = u.descriptors(fe)
                ext = [("inline", ads[:info_len])] if alloc == 3 else u.extent_list(fe, icb_part, True)
                items.append(Item(full, False, info_len, when, ext))
            if len(items) > MAX_ENTRIES:
                raise IsoError("This disc has too many files for Toolbox to list")
    return items


def _folder_bytes(u, fe, partref):
    """The entries of a UDF folder as bytes (stored inside the file entry for tiny folders)."""
    alloc, ads, info_len = u.descriptors(fe)
    if alloc == 3:
        return ads[:info_len]
    ext = u.extent_list(fe, partref, False)
    if sum(n for _o, n in ext) > MAX_DIR_BYTES:
        raise IsoError("A folder on this disc is far too big - the image looks damaged")
    out = []
    for off, ln in ext:
        if off is None:
            out.append(b"\0" * ln)
        else:
            u.f.seek(off)
            out.append(u.f.read(ln))
    return b"".join(out)
