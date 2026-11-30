"""3D model files for the quick viewer: reading OBJ, STL (text and binary), PLY (text and binary), OFF, 3MF, glTF / GLB and
CAD drawings (DXF, STEP) into plain triangles and line segments, and drawing them with Pillow (flat shading, wireframe or points). Nothing here needs a window or a
graphics card, so it is the same everywhere. Read-only: the viewer never changes a model."""
import json
import math
import os
import re
import struct
import zipfile

import numpy as np

MODEL_EXTS = {".obj", ".stl", ".ply", ".off", ".3mf", ".gltf", ".glb", ".dxf", ".dwg", ".step", ".stp"}
CAD_EXTS = {".dxf", ".step", ".stp", ".dwg"}
MAX_FILE = 400 * 1024 * 1024
MAX_FACES = 4_000_000


class ModelError(Exception):
    """The file can't be read as a model (the message says why in plain words)."""


class Model:
    """vertices: (n, 3) float32; faces: (m, 3) int32 (triangles); colors: None or (n, 3) uint8 per vertex;
    lines: (k, 2) int32 pairs of vertex numbers (the edges and curves of a CAD drawing)."""

    def __init__(self, vertices, faces, colors=None, fmt="", lines=None):
        self.vertices = np.asarray(vertices, dtype=np.float32).reshape(-1, 3)
        self.faces = np.asarray(faces, dtype=np.int32).reshape(-1, 3)
        self.lines = np.asarray(lines if lines is not None else [], dtype=np.int32).reshape(-1, 2)
        self.colors = colors
        self.format = fmt
        if len(self.faces) and (self.faces.min() < 0 or self.faces.max() >= len(self.vertices)):
            keep = ((self.faces >= 0) & (self.faces < len(self.vertices))).all(axis=1)
            self.faces = self.faces[keep]
        if len(self.lines) and (self.lines.min() < 0 or self.lines.max() >= len(self.vertices)):
            keep = ((self.lines >= 0) & (self.lines < len(self.vertices))).all(axis=1)
            self.lines = self.lines[keep]

    def bounds(self):
        if not len(self.vertices):
            return np.zeros(3), np.zeros(3)
        return self.vertices.min(axis=0), self.vertices.max(axis=0)

    def center_and_radius(self):
        lo, hi = self.bounds()
        center = (lo + hi) / 2.0
        radius = float(np.linalg.norm(hi - center)) or 1.0
        return center, radius

    def size(self):
        lo, hi = self.bounds()
        return tuple(float(x) for x in (hi - lo))

    def summary(self):
        x, y, z = self.size()
        what = "%s triangles" % format(len(self.faces), ",")
        if len(self.lines):
            what += ", %s lines" % format(len(self.lines), ",")
        return "%s - %s vertices, %s - size %.4g x %.4g x %.4g" % (self.format or "model", format(len(self.vertices), ","), what, x, y, z)


# ================================================================ reading
def _fan(indices):
    """Triangles of a polygon given as a list of vertex numbers (a fan from the first one)."""
    return [(indices[0], indices[i], indices[i + 1]) for i in range(1, len(indices) - 1)]


def read_obj(data):
    verts, faces = [], []
    for raw in data.decode("utf-8", errors="replace").splitlines():
        if raw.startswith("v "):
            parts = raw.split()
            if len(parts) >= 4:
                try:
                    verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
                except ValueError:
                    continue
        elif raw.startswith("f "):
            idx = []
            for tok in raw.split()[1:]:
                try:
                    n = int(tok.split("/")[0])
                except ValueError:
                    continue
                idx.append(n - 1 if n > 0 else len(verts) + n)
            if len(idx) >= 3:
                faces.extend(_fan(idx))
    if not verts:
        raise ModelError("That OBJ file has no points in it.")
    return Model(verts, faces, fmt="OBJ")


def read_stl(data):
    if len(data) >= 84:
        count = struct.unpack_from("<I", data, 80)[0]
        if 84 + count * 50 == len(data):                          # binary
            rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
            arr = np.frombuffer(data, dtype=rec, count=count, offset=84)
            return _stl_model(arr["v"].reshape(-1, 3), "STL")
    text = data.decode("utf-8", errors="replace")
    pts = re.findall(r"vertex\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)", text)
    if not pts or len(pts) % 3:
        raise ModelError("That STL file couldn't be read.")
    return _stl_model(np.array(pts, dtype=np.float32), "STL")


def _stl_model(tri_points, fmt):
    """STL stores every triangle's three corners; merge identical corners so the model is compact."""
    pts = np.asarray(tri_points, dtype=np.float32).reshape(-1, 3)
    uniq, inverse = np.unique(pts, axis=0, return_inverse=True)
    return Model(uniq, inverse.reshape(-1, 3), fmt=fmt)


PLY_TYPES = {"char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1", "short": "i2", "int16": "i2", "ushort": "u2", "uint16": "u2",
             "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4", "float": "f4", "float32": "f4", "double": "f8", "float64": "f8"}


def read_ply(data):
    end = data.find(b"end_header")
    if not data.startswith(b"ply") or end < 0:
        raise ModelError("That isn't a PLY file.")
    nl = data.find(b"\n", end)
    header = data[:end].decode("ascii", errors="replace").splitlines()
    body = data[nl + 1:]
    fmt, elements = "ascii", []
    for line in header:
        p = line.split()
        if not p:
            continue
        if p[0] == "format":
            fmt = p[1]
        elif p[0] == "element":
            elements.append({"name": p[1], "count": int(p[2]), "props": []})
        elif p[0] == "property" and elements:
            if p[1] == "list":
                elements[-1]["props"].append(("list", p[4], PLY_TYPES.get(p[2], "u1"), PLY_TYPES.get(p[3], "i4")))
            else:
                elements[-1]["props"].append(("scalar", p[2], PLY_TYPES.get(p[1], "f4")))
    verts = faces = colors = None
    if fmt == "ascii":
        lines = body.decode("utf-8", errors="replace").split("\n")
        pos = 0
        for el in elements:
            rows = lines[pos:pos + el["count"]]
            pos += el["count"]
            if el["name"] == "vertex":
                names = [p[1] for p in el["props"]]
                arr = np.array([r.split()[:len(names)] for r in rows], dtype=np.float64)
                verts = arr[:, [names.index("x"), names.index("y"), names.index("z")]]
                if all(c in names for c in ("red", "green", "blue")):
                    colors = arr[:, [names.index("red"), names.index("green"), names.index("blue")]].astype(np.uint8)
            elif el["name"] == "face":
                faces = []
                for r in rows:
                    nums = [int(float(t)) for t in r.split()]
                    if nums and nums[0] >= 3 and len(nums) >= nums[0] + 1:
                        faces.extend(_fan(nums[1:1 + nums[0]]))
    elif fmt in ("binary_little_endian", "binary_big_endian"):
        e = "<" if fmt == "binary_little_endian" else ">"
        pos = 0
        for el in elements:
            if all(p[0] == "scalar" for p in el["props"]):
                dt = np.dtype([(p[1], e + p[2]) for p in el["props"]])
                arr = np.frombuffer(body, dtype=dt, count=el["count"], offset=pos)
                pos += dt.itemsize * el["count"]
                if el["name"] == "vertex":
                    verts = np.stack([arr["x"], arr["y"], arr["z"]], axis=1).astype(np.float64)
                    if all(c in arr.dtype.names for c in ("red", "green", "blue")):
                        colors = np.stack([arr["red"], arr["green"], arr["blue"]], axis=1).astype(np.uint8)
            elif el["name"] == "face" and len(el["props"]) >= 1 and el["props"][0][0] == "list":
                lp = el["props"][0]
                cnt_t, idx_t = np.dtype(e + lp[2]), np.dtype(e + lp[3])
                rest = [np.dtype(e + p[2]) for p in el["props"][1:] if p[0] == "scalar"]
                if len(rest) == len(el["props"]) - 1:                       # one list, then plain numbers
                    tri_dt = np.dtype([("n", cnt_t), ("i", idx_t, 3)] + [("x%d" % k, t) for k, t in enumerate(rest)])
                    try:
                        arr = np.frombuffer(body, dtype=tri_dt, count=el["count"], offset=pos)
                        if (arr["n"] == 3).all():
                            faces = arr["i"].astype(np.int64)
                            pos += tri_dt.itemsize * el["count"]
                            continue
                    except ValueError:
                        pass
                out = []
                for _ in range(el["count"]):                                 # polygons of different sizes
                    n = int(np.frombuffer(body, dtype=cnt_t, count=1, offset=pos)[0])
                    pos += cnt_t.itemsize
                    idx = np.frombuffer(body, dtype=idx_t, count=n, offset=pos).astype(np.int64).tolist()
                    pos += idx_t.itemsize * n
                    for t in rest:
                        pos += t.itemsize
                    if n >= 3:
                        out.extend(_fan(idx))
                faces = out
            else:
                raise ModelError("That PLY file has parts this viewer can't read.")
    else:
        raise ModelError("That PLY file's format isn't supported.")
    if verts is None:
        raise ModelError("That PLY file has no points in it.")
    return Model(verts, faces if faces is not None and len(faces) else np.zeros((0, 3)), colors, "PLY")


def read_off(data):
    toks = re.sub(r"#.*", "", data.decode("utf-8", errors="replace")).split()
    if not toks or not toks[0].startswith("OFF"):
        raise ModelError("That isn't an OFF file.")
    rest = toks[1:] if toks[0] == "OFF" else [toks[0][3:]] + toks[1:]
    try:
        nv, nf = int(rest[0]), int(rest[1])
        nums = rest[3:]
        verts = np.array(nums[:nv * 3], dtype=np.float64).reshape(nv, 3)
        pos, faces = nv * 3, []
        for _ in range(nf):
            n = int(nums[pos])
            idx = [int(x) for x in nums[pos + 1:pos + 1 + n]]
            pos += n + 1
            if n >= 3:
                faces.extend(_fan(idx))
    except (ValueError, IndexError):
        raise ModelError("That OFF file couldn't be read.") from None
    return Model(verts, faces, fmt="OFF")


def read_3mf(path):
    import xml.etree.ElementTree as ET
    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith(".model")]
            if not names:
                raise ModelError("That 3MF file has no model in it.")
            root = ET.fromstring(z.read(names[0]))
    except zipfile.BadZipFile:
        raise ModelError("That isn't a valid 3MF file.") from None
    verts, faces = [], []
    for mesh in root.iter():
        if not mesh.tag.endswith("}mesh") and mesh.tag != "mesh":
            continue
        base = len(verts)
        for el in mesh.iter():
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "vertex":
                verts.append((float(el.get("x", 0)), float(el.get("y", 0)), float(el.get("z", 0))))
            elif tag == "triangle":
                faces.append((base + int(el.get("v1")), base + int(el.get("v2")), base + int(el.get("v3"))))
    if not verts:
        raise ModelError("That 3MF file has no points in it.")
    return Model(verts, faces, fmt="3MF")


GLTF_COMPONENTS = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
GLTF_SIZES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read_gltf(path, data):
    glb_bin = None
    if data[:4] == b"glTF":
        length = struct.unpack_from("<I", data, 8)[0]
        pos, doc = 12, None
        while pos + 8 <= min(length, len(data)):
            clen, ctype = struct.unpack_from("<II", data, pos)
            chunk = data[pos + 8:pos + 8 + clen]
            if ctype == 0x4E4F534A:
                doc = json.loads(chunk.decode("utf-8"))
            elif ctype == 0x004E4942 and glb_bin is None:
                glb_bin = chunk
            pos += 8 + clen
        if doc is None:
            raise ModelError("That GLB file has no scene description.")
    else:
        try:
            doc = json.loads(data.decode("utf-8"))
        except ValueError:
            raise ModelError("That isn't a glTF file.") from None
    buffers = []
    for i, b in enumerate(doc.get("buffers", [])):
        uri = b.get("uri")
        if uri is None:
            buffers.append(glb_bin or b"")
        elif uri.startswith("data:"):
            import base64
            buffers.append(base64.b64decode(uri.split(",", 1)[1]))
        else:
            from urllib.parse import unquote
            p = os.path.join(os.path.dirname(path), unquote(uri))
            try:
                with open(p, "rb") as f:
                    buffers.append(f.read())
            except OSError:
                raise ModelError("The glTF file needs %s next to it." % os.path.basename(p)) from None

    def accessor(i):
        a = doc["accessors"][i]
        view = doc["bufferViews"][a["bufferView"]]
        buf = buffers[view["buffer"]]
        comp = np.dtype("<" + GLTF_COMPONENTS[a["componentType"]])
        n = GLTF_SIZES[a["type"]]
        count = a["count"]
        offset = view.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = view.get("byteStride") or comp.itemsize * n
        if stride == comp.itemsize * n:
            return np.frombuffer(buf, dtype=comp, count=count * n, offset=offset).reshape(count, n)
        raw = np.frombuffer(buf, dtype=np.uint8, count=stride * count, offset=offset).reshape(count, stride)
        return np.ascontiguousarray(raw[:, :comp.itemsize * n]).view(comp).reshape(count, n)

    verts, faces = [], []
    for mesh in doc.get("meshes", []):
        for prim in mesh.get("primitives", []):
            if prim.get("mode", 4) != 4 or "POSITION" not in prim.get("attributes", {}):
                continue
            pos = accessor(prim["attributes"]["POSITION"]).astype(np.float64)
            base = sum(len(v) for v in verts)
            if "indices" in prim:
                idx = accessor(prim["indices"]).reshape(-1).astype(np.int64)
            else:
                idx = np.arange(len(pos))
            idx = idx[:len(idx) // 3 * 3].reshape(-1, 3) + base
            verts.append(pos)
            faces.append(idx)
    if not verts:
        raise ModelError("That glTF file has no triangles this viewer can draw.")
    return Model(np.concatenate(verts), np.concatenate(faces), fmt="GLB" if data[:4] == b"glTF" else "glTF")


def read_cad(path, ext, data):
    from toolbox_app import cad_engine
    if ext == ".dwg":
        raise ModelError("DWG is a closed format this viewer can't read. Save the drawing as DXF (or STEP) from your CAD program.")
    text = data.decode("utf-8", "replace") if ext == ".dxf" else data.decode("latin-1")
    try:
        geo = cad_engine.read_dxf(text) if ext == ".dxf" else cad_engine.read_step(text)
    except cad_engine.CadError as e:
        raise ModelError(str(e)) from None
    return Model(geo.verts, geo.faces, fmt="DXF" if ext == ".dxf" else "STEP", lines=geo.lines)


def load_model(path):
    """Read a model file. Raises ModelError with a plain sentence."""
    ext = os.path.splitext(path)[1].lower()
    try:
        size = os.path.getsize(path)
    except OSError:
        raise ModelError("That file can't be opened.") from None
    if size > MAX_FILE:
        raise ModelError("That model is too big to show (over %d MB)." % (MAX_FILE // 1024 // 1024))
    try:
        if ext == ".3mf":
            model = read_3mf(path)
        else:
            with open(path, "rb") as f:
                data = f.read()
            if ext == ".obj":
                model = read_obj(data)
            elif ext == ".stl":
                model = read_stl(data)
            elif ext == ".ply":
                model = read_ply(data)
            elif ext == ".off":
                model = read_off(data)
            elif ext in (".gltf", ".glb"):
                model = read_gltf(path, data)
            elif ext in CAD_EXTS:
                model = read_cad(path, ext, data)
            else:
                raise ModelError("This kind of 3D file isn't supported.")
    except ModelError:
        raise
    except (ValueError, KeyError, IndexError, struct.error, OSError, TypeError, MemoryError) as e:
        raise ModelError("That model file is damaged or uses something this viewer can't read (%s)." % e.__class__.__name__) from e
    if len(model.faces) > MAX_FACES:
        raise ModelError("That model has too many triangles to show (over %s)." % format(MAX_FACES, ","))
    if not len(model.vertices):
        raise ModelError("That model is empty.")
    return model


# ================================================================ drawing
def rotation(yaw, pitch):
    """A 3x3 matrix: turn about the vertical axis by yaw, then tilt by pitch (radians)."""
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    return rx @ ry


def fit_view(model, width, height):
    center, radius = model.center_and_radius()
    return center, min(width, height) * 0.42 / radius


def render(model, size, yaw=0.6, pitch=-0.35, zoom=1.0, pan=(0.0, 0.0), mode="shaded", up_axis="y", max_faces=None,
           bg=(24, 24, 28), base=(150, 180, 220)):
    """A Pillow image of the model. mode: 'shaded' | 'wire' | 'points'. up_axis: 'y' or 'z' (CAD files are often Z-up).
    max_faces draws only every n-th triangle (for smooth turning while the mouse is down)."""
    from PIL import Image, ImageDraw
    w, h = size
    img = Image.new("RGB", (w, h), bg)
    if not len(model.vertices):
        return img
    center, scale0 = fit_view(model, w, h)
    v = model.vertices.astype(np.float64) - center
    if up_axis == "z":
        v = v[:, [0, 2, 1]] * np.array([1, 1, -1])
    v = v @ rotation(yaw, pitch).T
    scale = scale0 * zoom
    sx = v[:, 0] * scale + w / 2 + pan[0]
    sy = -v[:, 1] * scale + h / 2 + pan[1]
    d = ImageDraw.Draw(img)
    faces = model.faces
    lines = model.lines
    if mode == "points" or not (len(faces) or len(lines)):
        step = max(1, len(v) // (max_faces or 400000))
        col = tuple(base)
        for i in range(0, len(v), step):
            x, y = int(sx[i]), int(sy[i])
            if 0 <= x < w and 0 <= y < h:
                if model.colors is not None:
                    col = tuple(int(c) for c in model.colors[i])
                d.point((x, y), fill=col)
        return img
    def draw_lines(colour):
        ls = lines
        if max_faces and len(ls) > max_faces:
            ls = ls[:: int(math.ceil(len(ls) / max_faces))]
        for a, b in ls.tolist():
            d.line((sx[a], sy[a], sx[b], sy[b]), fill=colour)
    if not len(faces):                                       # a drawing made only of lines
        draw_lines((120, 200, 255))
        return img
    if max_faces and len(faces) > max_faces:
        faces = faces[:: int(math.ceil(len(faces) / max_faces))]
    tri = v[faces]                                           # (m, 3, 3) rotated corners
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    nrm = np.cross(e1, e2)
    ln = np.linalg.norm(nrm, axis=1)
    ln[ln == 0] = 1.0
    nrm = nrm / ln[:, None]
    depth = tri[:, :, 2].mean(axis=1)
    order = np.argsort(depth)                                # far first (the camera looks down -Z, so larger z is nearer)
    px = sx[faces]
    py = sy[faces]
    if mode == "wire":
        line = (120, 170, 230)
        for k in order.tolist():
            d.polygon([(px[k, 0], py[k, 0]), (px[k, 1], py[k, 1]), (px[k, 2], py[k, 2])], outline=line)
        draw_lines((120, 200, 255))
        return img
    light = np.array([0.35, 0.55, 0.75])
    light = light / np.linalg.norm(light)
    shade = np.abs(nrm @ light)                              # two-sided: the back of a surface is lit like its front
    lum = 0.22 + 0.78 * shade
    colors = None
    if model.colors is not None:
        colors = model.colors[faces].mean(axis=1)
    b = np.array(base, dtype=np.float64)
    for k in order.tolist():
        c = colors[k] if colors is not None else b
        l = lum[k]
        d.polygon([(px[k, 0], py[k, 0]), (px[k, 1], py[k, 1]), (px[k, 2], py[k, 2])],
                  fill=(int(c[0] * l), int(c[1] * l), int(c[2] * l)))
    if len(lines):                                           # the edges of a solid are drawn over its faces
        draw_lines((235, 240, 250))
    return img
