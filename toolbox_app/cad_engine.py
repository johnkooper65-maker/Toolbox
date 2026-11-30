"""CAD files for the 3D viewer, read in pure Python: DXF (ASCII; lines, arcs, circles, polylines, splines, 3D faces, meshes,
blocks) and STEP (B-rep edges, flat faces, triangulated faces). Curved STEP surfaces are shown by their edges only.
Returns (vertices, faces, lines): points, triangles, and line segments (all as plain lists of numbers / index tuples)."""
import math
import re

TOL = 1e-9
MAX_POINTS = 6_000_000


class CadError(Exception):
    pass


class Geometry:
    def __init__(self):
        self.verts, self.faces, self.lines = [], [], []

    def point(self, p):
        self.verts.append((float(p[0]), float(p[1]), float(p[2])))
        if len(self.verts) > MAX_POINTS:
            raise CadError("This drawing has too many points to show.")
        return len(self.verts) - 1

    def polyline(self, pts, closed=False):
        ids = [self.point(p) for p in pts]
        for a, b in zip(ids, ids[1:]):
            self.lines.append((a, b))
        if closed and len(ids) > 2:
            self.lines.append((ids[-1], ids[0]))

    def polygon(self, pts):
        """A flat or slightly bent polygon as triangles (a fan; DXF faces are quads at most)."""
        ids = [self.point(p) for p in pts]
        for i in range(1, len(ids) - 1):
            self.faces.append((ids[0], ids[i], ids[i + 1]))


# ================================================================ small vector helpers
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a):
    n = math.sqrt(_dot(a, a))
    return (a[0] / n, a[1] / n, a[2] / n) if n > TOL else (0.0, 0.0, 1.0)


def _arc_points(center, ax, ay, a0, a1, steps=None):
    """Points along an arc in the plane spanned by the unit vectors ax, ay (angles in radians, a1 > a0)."""
    n = steps or max(6, int(math.ceil((a1 - a0) / (math.pi / 24))))
    return [_add(center, _add(_mul(ax, math.cos(a0 + (a1 - a0) * i / n)), _mul(ay, math.sin(a0 + (a1 - a0) * i / n)))) for i in range(n + 1)]


def _bspline(degree, ctrl, knots, weights=None, samples_per_span=12):
    """Points along a B-spline (de Boor); rational when `weights` is given."""
    n = len(ctrl)
    if degree < 1 or n <= degree or len(knots) < n + degree + 1:
        return list(ctrl)
    lo, hi = knots[degree], knots[n]
    if hi - lo < TOL:
        return list(ctrl)
    spans = max(1, n - degree)
    total = spans * samples_per_span
    out = []
    for s in range(total + 1):
        t = lo + (hi - lo) * s / total
        t = min(t, hi - 1e-12) if s == total else t
        k = degree
        while k < n - 1 and knots[k + 1] <= t:
            k += 1
        w = weights or [1.0] * n
        d = [(ctrl[j][0] * w[j], ctrl[j][1] * w[j], ctrl[j][2] * w[j], w[j]) for j in range(k - degree, k + 1)]
        for r in range(1, degree + 1):
            for j in range(degree, r - 1, -1):
                i = j + k - degree
                den = knots[i + degree - r + 1] - knots[i]
                a = (t - knots[i]) / den if den > TOL else 0.0
                d[j] = tuple((1 - a) * d[j - 1][c] + a * d[j][c] for c in range(4))
        x = d[degree]
        out.append((x[0] / x[3], x[1] / x[3], x[2] / x[3]) if abs(x[3]) > TOL else (x[0], x[1], x[2]))
    return out


# ================================================================ DXF
def _pairs(text):
    lines = text.splitlines()
    for i in range(0, len(lines) - 1, 2):
        try:
            yield int(lines[i].strip()), lines[i + 1].strip()
        except ValueError:
            continue


def _ocs(normal):
    """The arbitrary axis algorithm: the x and y axes of the coordinate system an entity with this extrusion direction lives in."""
    n = _norm(normal)
    if abs(n[0]) < 1 / 64 and abs(n[1]) < 1 / 64:
        ax = _norm(_cross((0, 1, 0), n))
    else:
        ax = _norm(_cross((0, 0, 1), n))
    return ax, _cross(n, ax), n


def _entities(pairs):
    """[(type, [(code, value)])] of a stream of group pairs that starts after the section name (until ENDSEC)."""
    out, cur = [], None
    for code, val in pairs:
        if code == 0:
            if val == "ENDSEC":
                break
            cur = (val, [])
            out.append(cur)
        elif cur is not None:
            cur[1].append((code, val))
    return out


def _f(groups, code, default=0.0, nth=0):
    seen = 0
    for c, v in groups:
        if c == code:
            if seen == nth:
                try:
                    return float(v)
                except ValueError:
                    return default
            seen += 1
    return default


def _pt(groups, base, nth=0):
    return (_f(groups, base, 0.0, nth), _f(groups, base + 10, 0.0, nth), _f(groups, base + 20, 0.0, nth))


def _all(groups, code):
    out = []
    for c, v in groups:
        if c == code:
            try:
                out.append(float(v))
            except ValueError:
                pass
    return out


def read_dxf(text):
    if text.startswith("AutoCAD Binary DXF"):
        raise CadError("This is a binary DXF file. Save it as an ASCII DXF from your CAD program to look at it here.")
    pairs = _pairs(text)
    blocks, entities = {}, []
    for code, val in pairs:
        if code == 0 and val == "SECTION":
            code, name = next(pairs, (0, ""))
            if name == "BLOCKS":
                cur = None
                for ent in _entities(pairs):
                    if ent[0] == "BLOCK":
                        cur = []
                        blocks[next((v for c, v in ent[1] if c == 2), "")] = (_pt(ent[1], 10), cur)
                    elif ent[0] == "ENDBLK":
                        cur = None
                    elif cur is not None:
                        cur.append(ent)
            elif name == "ENTITIES":
                entities = _entities(pairs)
    if not entities:
        raise CadError("That DXF file has no drawing in it (or it uses a form this viewer can't read).")
    g = Geometry()
    _emit(g, entities, blocks, 0, (1.0, 1.0, 1.0), 0.0, (0.0, 0.0, 0.0))
    if not g.verts:
        raise CadError("That DXF file has nothing this viewer can draw (it may only hold text or solids).")
    return g


def _xf(p, scale, rot, move):
    x, y, z = p[0] * scale[0], p[1] * scale[1], p[2] * scale[2]
    c, s = math.cos(rot), math.sin(rot)
    return (x * c - y * s + move[0], x * s + y * c + move[1], z + move[2])


def _emit(g, ents, blocks, depth, scale, rot, move):
    def T(p):
        return _xf(p, scale, rot, move)
    i = 0
    while i < len(ents):
        typ, gr = ents[i]
        i += 1
        if typ == "LINE":
            g.polyline([T(_pt(gr, 10)), T(_pt(gr, 11))])
        elif typ == "3DFACE":
            pts = [_pt(gr, 10), _pt(gr, 11), _pt(gr, 12), _pt(gr, 13)]
            if pts[3] == pts[2]:
                pts.pop()
            g.polygon([T(p) for p in pts])
            g.polyline([T(p) for p in pts], closed=True)
        elif typ in ("SOLID", "TRACE"):
            pts = [_pt(gr, 10), _pt(gr, 11), _pt(gr, 13), _pt(gr, 12)]
            g.polygon([T(p) for p in pts])
        elif typ in ("CIRCLE", "ARC"):
            ax, ay, n = _ocs((_f(gr, 210), _f(gr, 220), _f(gr, 230, 1.0)))
            cx, cy, cz = _pt(gr, 10)
            center = _add(_add(_mul(ax, cx), _mul(ay, cy)), _mul(n, cz))
            r = _f(gr, 40)
            a0, a1 = (0.0, 2 * math.pi) if typ == "CIRCLE" else (math.radians(_f(gr, 50)), math.radians(_f(gr, 51, 360.0)))
            while a1 <= a0:
                a1 += 2 * math.pi
            g.polyline([T(p) for p in _arc_points(center, _mul(ax, r), _mul(ay, r), a0, a1)])
        elif typ == "ELLIPSE":
            c, major = _pt(gr, 10), _pt(gr, 11)
            normal = _pt(gr, 210)
            if normal == (0.0, 0.0, 0.0):
                normal = (0.0, 0.0, 1.0)
            minor = _mul(_norm(_cross(normal, major)), math.sqrt(_dot(major, major)) * _f(gr, 40, 1.0))
            a0, a1 = _f(gr, 41, 0.0), _f(gr, 42, 2 * math.pi)
            while a1 <= a0:
                a1 += 2 * math.pi
            g.polyline([T(p) for p in _arc_points(c, major, minor, a0, a1)])
        elif typ == "LWPOLYLINE":
            xs, ys, bulges = _all(gr, 10), _all(gr, 20), []
            for c, v in gr:                                     # a bulge belongs to the vertex before it
                if c == 10:
                    bulges.append(0.0)
                elif c == 42 and bulges:
                    try:
                        bulges[-1] = float(v)
                    except ValueError:
                        pass
            z = _f(gr, 38, 0.0)
            pts = [(x, y, z) for x, y in zip(xs, ys)]
            closed = bool(int(_f(gr, 70, 0)) & 1)
            if len(pts) > 1:
                g.polyline([T(p) for p in _bulged(pts, bulges, closed)])
        elif typ == "SPLINE":
            ctrl = [(x, y, z) for x, y, z in zip(_all(gr, 10), _all(gr, 20), _all(gr, 30))]
            knots, deg = _all(gr, 40), int(_f(gr, 71, 3))
            w = _all(gr, 41)
            pts = _bspline(deg, ctrl, knots, w if len(w) == len(ctrl) else None) if ctrl and knots else ctrl
            if not ctrl:
                pts = [(x, y, z) for x, y, z in zip(_all(gr, 11), _all(gr, 21), _all(gr, 31))]
            if len(pts) > 1:
                g.polyline([T(p) for p in pts])
        elif typ == "POLYLINE":
            flags = int(_f(gr, 70, 0))
            verts = []
            while i < len(ents) and ents[i][0] != "SEQEND":
                if ents[i][0] == "VERTEX":
                    verts.append(ents[i][1])
                i += 1
            i += 1
            _polyline_entity(g, flags, gr, verts, T)
        elif typ == "MESH":
            _mesh_entity(g, gr, T)
        elif typ == "INSERT" and depth < 6:
            sub = blocks.get(next((v for c, v in gr if c == 2), ""))
            if sub:
                base, inner_ents = sub
                sc = (_f(gr, 41, 1.0) or 1.0, _f(gr, 42, 1.0) or 1.0, _f(gr, 43, 1.0) or 1.0)
                new_scale = (scale[0] * sc[0], scale[1] * sc[1], scale[2] * sc[2])
                new_rot = rot + math.radians(_f(gr, 50, 0.0))
                shift = _sub(T(_pt(gr, 10)), _xf(base, new_scale, new_rot, (0.0, 0.0, 0.0)))     # the block's base point lands on the insert point
                _emit(g, inner_ents, blocks, depth + 1, new_scale, new_rot, shift)


def _bulged(pts, bulges, closed):
    """The vertices of a polyline with its arc segments (a bulge is tan of a quarter of the arc's angle; positive turns left)
    turned into points."""
    out = []
    n = len(pts)
    for k in range(n if closed else n - 1):
        a, b = pts[k], pts[(k + 1) % n]
        out.append(a)
        bulge = bulges[k] if k < len(bulges) else 0.0
        chord = math.hypot(b[0] - a[0], b[1] - a[1])
        if abs(bulge) < TOL or chord < TOL:
            continue
        theta = 4 * math.atan(bulge)
        d = (chord / 2) / math.tan(theta / 2)                    # from the chord's middle to the centre, along its left-hand side
        cx = (a[0] + b[0]) / 2 - (b[1] - a[1]) / chord * d
        cy = (a[1] + b[1]) / 2 + (b[0] - a[0]) / chord * d
        r = math.hypot(a[0] - cx, a[1] - cy)
        a0 = math.atan2(a[1] - cy, a[0] - cx)
        steps = max(2, int(abs(theta) / (math.pi / 24)) + 1)
        for s in range(1, steps):
            ang = a0 + theta * s / steps
            out.append((cx + r * math.cos(ang), cy + r * math.sin(ang), a[2]))
    out.append(pts[0] if closed else pts[-1])
    return out


def _mesh_entity(g, gr, T):
    """A DXF MESH: its points (codes 10/20/30) and then its faces as a count followed by that many point numbers (code 90)."""
    pts, idx, phase = [], [], 0
    for code, val in gr:
        if code == 92:
            phase = 1
        elif code == 93:
            phase = 2
        elif code in (94, 95):
            phase = 3
        elif phase == 1 and code in (10, 20, 30):
            try:
                if code == 10:
                    pts.append([float(val), 0.0, 0.0])
                elif pts:
                    pts[-1][1 if code == 20 else 2] = float(val)
            except ValueError:
                pass
        elif phase == 2 and code == 90:
            try:
                idx.append(int(val))
            except ValueError:
                pass
    if not pts:
        return
    base = len(g.verts)
    for p in pts:
        g.point(T(tuple(p)))
    k = 0
    while k < len(idx):
        n = idx[k]
        face = idx[k + 1:k + 1 + n]
        k += 1 + n
        if n >= 3 and len(face) == n and all(0 <= i < len(pts) for i in face):
            for j in range(1, n - 1):
                g.faces.append((base + face[0], base + face[j], base + face[j + 1]))
            for u, w in zip(face, face[1:] + face[:1]):
                g.lines.append((base + u, base + w))


def _polyline_entity(g, flags, head, verts, T):
    if flags & 64:                                              # a polyface mesh: points first, then faces that name them
        pts = [(_f(v, 10), _f(v, 20), _f(v, 30)) for v in verts if int(_f(v, 70, 0)) & 64]
        faces = [v for v in verts if int(_f(v, 70, 0)) & 128 and not int(_f(v, 70, 0)) & 64]
        base = len(g.verts)
        for p in pts:
            g.point(T(p))
        for v in faces:
            idx = [abs(int(_f(v, c, 0))) - 1 for c in (71, 72, 73, 74) if int(_f(v, c, 0)) != 0]
            idx = [base + k for k in idx if 0 <= k < len(pts)]
            for k in range(1, len(idx) - 1):
                g.faces.append((idx[0], idx[k], idx[k + 1]))
            for a, b in zip(idx, idx[1:] + idx[:1]):
                g.lines.append((a, b))
        return
    pts = [(_f(v, 10), _f(v, 20), _f(v, 30)) for v in verts]
    if flags & 16:                                              # a polygon mesh of m x n points
        m, n = int(_f(head, 71, 0)), int(_f(head, 72, 0))
        if m * n == len(pts) and m > 1 and n > 1:
            base = len(g.verts)
            for p in pts:
                g.point(T(p))
            for r in range(m - 1):
                for c in range(n - 1):
                    a, b, c2, d = base + r * n + c, base + r * n + c + 1, base + (r + 1) * n + c + 1, base + (r + 1) * n + c
                    g.faces.extend([(a, b, c2), (a, c2, d)])
                    g.lines.extend([(a, b), (a, d)])
            return
    if len(pts) > 1:
        g.polyline([T(p) for p in pts], closed=bool(flags & 1))


# ================================================================ STEP
class Ref(int):
    pass


_TOKEN = re.compile(r"\s*(?:(#\d+)|('(?:[^']|'')*')|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|(\.[A-Za-z_0-9]+\.)|([A-Za-z_][A-Za-z_0-9]*)|(.))", re.S)


def _parse_value(tokens, pos):
    kind, tok = tokens[pos]
    if kind == "(":
        out, pos = [], pos + 1
        while pos < len(tokens) and tokens[pos][0] != ")":
            if tokens[pos][0] == ",":
                pos += 1
                continue
            val, pos = _parse_value(tokens, pos)
            out.append(val)
        return out, pos + 1
    if kind == "ref":
        return Ref(tok[1:]), pos + 1
    if kind == "num":
        try:
            return float(tok), pos + 1
        except ValueError:
            return 0.0, pos + 1
    if kind == "word":
        if pos + 1 < len(tokens) and tokens[pos + 1][0] == "(":      # a typed value like LENGTH_MEASURE(1.)
            val, pos = _parse_value(tokens, pos + 1)
            return val[0] if len(val) == 1 else val, pos
        return tok, pos + 1
    return tok, pos + 1                                             # strings, enums .T., $ and *


def _tokenize(text):
    out = []
    for m in _TOKEN.finditer(text):
        ref, string, num, enum, word, other = m.groups()
        if ref:
            out.append(("ref", ref))
        elif string:
            out.append(("str", string[1:-1]))
        elif num:
            out.append(("num", num))
        elif enum:
            out.append(("enum", enum))
        elif word:
            out.append(("word", word))
        elif other and other.strip():
            out.append((other, other))
    return out


def parse_step(text):
    """{id: (NAME, args)} (complex entities give NAME = 'A+B' and args = list of (NAME, args))."""
    m = re.search(r"\bDATA\s*;(.*?)\bENDSEC\s*;", text, re.S)
    if not m:
        raise CadError("That STEP file has no data section.")
    ents = {}
    for stmt in re.finditer(r"#(\d+)\s*=\s*(.*?);\s*(?=#\d+\s*=|ENDSEC|\Z)", m.group(1) + "\nENDSEC;", re.S):
        body = stmt.group(2).strip()
        tokens = _tokenize(body)
        if not tokens:
            continue
        try:
            if tokens[0][0] == "(":                                  # a complex entity: (A(..) B(..))
                parts, pos = [], 1
                while pos < len(tokens) and tokens[pos][0] != ")":
                    name = tokens[pos][1]
                    val, pos = _parse_value(tokens, pos + 1)
                    parts.append((name.upper(), val))
                ents[int(stmt.group(1))] = ("+".join(p[0] for p in parts), parts)
            else:
                val, _ = _parse_value(tokens, 1)
                ents[int(stmt.group(1))] = (tokens[0][1].upper(), val)
        except (IndexError, ValueError):
            continue
    return ents


class _Step:
    def __init__(self, ents):
        self.e = ents
        self.cache = {}

    def get(self, ref, *names):
        ent = self.e.get(int(ref)) if isinstance(ref, int) else None
        if ent is None:
            return None
        if names and ent[0] not in names:
            if "+" in ent[0]:
                for n, a in ent[1]:
                    if n in names:
                        return (n, a)
            return None
        return ent

    def point(self, ref):
        ent = self.get(ref, "CARTESIAN_POINT")
        if ent is None or not isinstance(ent[1], list) or len(ent[1]) < 2 or not isinstance(ent[1][1], list):
            return None
        c = [float(x) for x in ent[1][1] if isinstance(x, (int, float))]
        return (c + [0.0, 0.0, 0.0])[:3] if len(c) >= 2 else None

    def direction(self, ref):
        ent = self.get(ref, "DIRECTION")
        if ent is None:
            return None
        c = [float(x) for x in ent[1][1] if isinstance(x, (int, float))]
        return _norm((c + [0.0, 0.0, 0.0])[:3])

    def axis(self, ref):
        """(origin, x axis, y axis, z axis) of an AXIS2_PLACEMENT_3D."""
        ent = self.get(ref, "AXIS2_PLACEMENT_3D")
        if ent is None:
            return None
        o = self.point(ent[1][1]) or (0.0, 0.0, 0.0)
        z = self.direction(ent[1][2]) if len(ent[1]) > 2 and isinstance(ent[1][2], Ref) else (0.0, 0.0, 1.0)
        x = self.direction(ent[1][3]) if len(ent[1]) > 3 and isinstance(ent[1][3], Ref) else None
        z = z or (0.0, 0.0, 1.0)
        if x is None or abs(_dot(x, z)) > 0.999999:
            x = _norm(_cross((0, 1, 0), z)) if abs(z[1]) < 0.9 else _norm(_cross((1, 0, 0), z))
        x = _norm(_sub(x, _mul(z, _dot(x, z))))
        return tuple(o), x, _cross(z, x), z

    # ---- curves, sampled between the two end points of an edge
    def curve(self, ref, p1, p2, same):
        ent = self.get(ref)
        if ent is None:
            return [p1, p2]
        name, a = ent
        try:
            if name == "LINE":
                return [p1, p2]
            if name in ("CIRCLE", "ELLIPSE"):
                ax = self.axis(a[1])
                if ax is None:
                    return [p1, p2]
                o, xa, ya, za = ax
                ra, rb = float(a[2]), float(a[3]) if name == "ELLIPSE" else float(a[2])
                def ang(p):
                    d = _sub(p, o)
                    return math.atan2(_dot(d, ya) / (rb or 1.0), _dot(d, xa) / (ra or 1.0))
                a0, a1 = ang(p1), ang(p2)
                full = math.dist(p1, p2) < 1e-7
                if full:
                    a1 = a0 + 2 * math.pi
                else:
                    if a1 <= a0:
                        a1 += 2 * math.pi
                pts = _arc_points(o, _mul(xa, ra), _mul(ya, rb), a0, a1)
                if not same and not full:                            # the curve runs the other way round
                    b0 = ang(p2)
                    b1 = ang(p1)
                    if b1 <= b0:
                        b1 += 2 * math.pi
                    pts = _arc_points(o, _mul(xa, ra), _mul(ya, rb), b0, b1)[::-1]
                return pts
            if "B_SPLINE_CURVE_WITH_KNOTS" in name:
                return self.spline(ent, p1, p2)
        except (IndexError, TypeError, ValueError, ZeroDivisionError):
            pass
        return [p1, p2]

    def spline(self, ent, p1, p2):
        """A B-spline edge (plain or rational, as one entity or as a complex entity) between its two end points."""
        name, a = ent
        try:
            if name == "B_SPLINE_CURVE_WITH_KNOTS":
                deg, refs, mult, knots, weights = a[1], a[2], a[6], a[7], None
            else:
                parts = dict(a)
                base, kn = parts["B_SPLINE_CURVE"], parts["B_SPLINE_CURVE_WITH_KNOTS"]
                deg, refs, mult, knots = base[0], base[1], kn[0], kn[1]
                weights = parts["RATIONAL_B_SPLINE_CURVE"][0] if "RATIONAL_B_SPLINE_CURVE" in parts else None
            ctrl = [self.point(r) for r in refs]
            if any(c is None for c in ctrl):
                return [p1, p2]
            flat = []
            for m, k in zip(mult, knots):
                flat.extend([float(k)] * int(m))
            weights = [float(x) for x in weights] if weights and len(weights) == len(ctrl) else None
            pts = _bspline(int(deg), ctrl, flat, weights)
        except (KeyError, IndexError, TypeError, ValueError):
            return [p1, p2]
        if math.dist(p1, p2) < 1e-7:
            return pts
        i1 = min(range(len(pts)), key=lambda k: math.dist(pts[k], p1))
        i2 = min(range(len(pts)), key=lambda k: math.dist(pts[k], p2))
        return pts[i1:i2 + 1] if i1 <= i2 else pts[i2:i1 + 1][::-1]

    def edge(self, oriented_ref):
        """The points of an ORIENTED_EDGE / EDGE_CURVE in the direction the loop walks it."""
        ent = self.get(oriented_ref)
        if ent is None:
            return []
        flag = True
        if ent[0] == "ORIENTED_EDGE":
            flag = ent[1][4] == ".T." if len(ent[1]) > 4 else True
            ent = self.get(ent[1][3])
            if ent is None:
                return []
        if ent[0] != "EDGE_CURVE":
            return []
        key = id(ent)
        pts = self.cache.get(key)
        if pts is None:
            v1, v2 = self.vertex(ent[1][1]), self.vertex(ent[1][2])
            if v1 is None or v2 is None:
                return []
            pts = self.curve(ent[1][3], v1, v2, ent[1][4] == ".T." if len(ent[1]) > 4 else True)
            self.cache[key] = pts
        return list(pts) if flag else pts[::-1]

    def vertex(self, ref):
        ent = self.get(ref, "VERTEX_POINT")
        return tuple(self.point(ent[1][1])) if ent is not None and self.point(ent[1][1]) else None

    def loop(self, ref):
        """The points of a loop (EDGE_LOOP or POLY_LOOP), without repeating the first point at the end."""
        ent = self.get(ref)
        if ent is None:
            return []
        if ent[0] == "POLY_LOOP":
            return [tuple(self.point(r)) for r in ent[1][1] if self.point(r)]
        if ent[0] != "EDGE_LOOP":
            return []
        pts = []
        for e in ent[1][1]:
            seg = self.edge(e)
            pts.extend(seg if not pts else seg[1:])
        if len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-7:
            pts.pop()
        return pts


def _newell(pts):
    n = (0.0, 0.0, 0.0)
    for i, p in enumerate(pts):
        q = pts[(i + 1) % len(pts)]
        n = (n[0] + (p[1] - q[1]) * (p[2] + q[2]), n[1] + (p[2] - q[2]) * (p[0] + q[0]), n[2] + (p[0] - q[0]) * (p[1] + q[1]))
    return _norm(n)


def _area2(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))


def _inside(p, a, b, c):
    def s(p1, p2, p3):
        return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
    d1, d2, d3 = s(p, a, b), s(p, b, c), s(p, c, a)
    return not ((d1 < -1e-12 or d2 < -1e-12 or d3 < -1e-12) and (d1 > 1e-12 or d2 > 1e-12 or d3 > 1e-12))


def _segments_cross(p, q, a, b):
    def o(a1, b1, c1):
        return (b1[0] - a1[0]) * (c1[1] - a1[1]) - (b1[1] - a1[1]) * (c1[0] - a1[0])
    return o(p, q, a) * o(p, q, b) < -1e-12 and o(a, b, p) * o(a, b, q) < -1e-12


def triangulate(outer, holes):
    """Triangles (index triples into outer + holes laid out one after the other) of a flat face with holes."""
    allp = list(outer)
    for h in holes:
        allp.extend(h)
    n3 = _newell(outer)
    ref = (1.0, 0.0, 0.0) if abs(n3[0]) < 0.9 else (0.0, 1.0, 0.0)
    ux = _norm(_cross(ref, n3))
    uy = _cross(n3, ux)
    flat = [(_dot(p, ux), _dot(p, uy)) for p in allp]
    ring = list(range(len(outer)))
    if _area2([flat[i] for i in ring]) < 0:
        ring.reverse()
    offset = len(outer)
    hole_rings = []
    for h in holes:
        r = list(range(offset, offset + len(h)))
        offset += len(h)
        if _area2([flat[i] for i in r]) > 0:
            r.reverse()
        hole_rings.append(r)
    for r in sorted(hole_rings, key=lambda r: -max(flat[i][0] for i in r)):            # merge each hole into the outline by a bridge
        hi = max(r, key=lambda i: flat[i][0])
        best = None
        for oi in sorted(range(len(ring)), key=lambda k: math.dist(flat[ring[k]], flat[hi])):
            a, b = flat[hi], flat[ring[oi]]
            blocked = False
            for k in range(len(ring)):
                if _segments_cross(a, b, flat[ring[k]], flat[ring[(k + 1) % len(ring)]]):
                    blocked = True
                    break
            if not blocked:
                for rr in hole_rings:
                    for k in range(len(rr)):
                        if _segments_cross(a, b, flat[rr[k]], flat[rr[(k + 1) % len(rr)]]):
                            blocked = True
                            break
                    if blocked:
                        break
            if not blocked:
                best = oi
                break
        if best is None:
            continue
        j = r.index(hi)
        ring = ring[:best + 1] + r[j:] + r[:j] + [hi, ring[best]] + ring[best + 1:]
    tris, idx = [], list(ring)
    guard = len(idx) * len(idx) + 10
    while len(idx) > 3 and guard > 0:
        guard -= 1
        for k in range(len(idx)):
            a, b, c = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            pa, pb, pc = flat[a], flat[b], flat[c]
            if (pb[0] - pa[0]) * (pc[1] - pa[1]) - (pb[1] - pa[1]) * (pc[0] - pa[0]) <= 1e-14:
                continue
            if any(_inside(flat[o], pa, pb, pc) and flat[o] not in (pa, pb, pc) for o in idx if o not in (a, b, c)):
                continue
            tris.append((a, b, c))
            del idx[k]
            break
        else:
            break
    if len(idx) == 3:
        tris.append(tuple(idx))
    return allp, tris


def read_step(text):
    ents = parse_step(text)
    if not ents:
        raise CadError("That STEP file has no shapes in it.")
    st = _Step(ents)
    g = Geometry()
    seen_edges = set()
    for _id, (name, a) in ents.items():
        try:
            if name == "EDGE_CURVE":
                pts = st.edge(Ref(_id))
                if len(pts) > 1:
                    g.polyline(pts)
                    seen_edges.add(_id)
            elif name == "ADVANCED_FACE" or name == "FACE_SURFACE":
                surf = st.get(a[2]) if len(a) > 2 and isinstance(a[2], Ref) else None
                if surf is None or surf[0] != "PLANE":              # curved surfaces are shown by their edges only
                    continue
                loops = []
                for b in a[1]:
                    bound = st.get(b, "FACE_OUTER_BOUND", "FACE_BOUND")
                    if bound is not None:
                        loops.append((bound[0] == "FACE_OUTER_BOUND", st.loop(bound[1][1])))
                loops = [(o, l) for o, l in loops if len(l) >= 3]
                if not loops:
                    continue
                outer = next((l for o, l in loops if o), loops[0][1])
                holes = [l for o, l in loops if l is not outer]
                pts, tris = triangulate(outer, holes)
                base = len(g.verts)
                for p in pts:
                    g.point(p)
                g.faces.extend((base + i, base + j, base + k) for i, j, k in tris)
            elif name == "TRIANGULATED_FACE":
                cl = st.get(a[1], "COORDINATES_LIST")
                if cl is None:
                    continue
                coords = [tuple(float(x) for x in p) for p in cl[1][2]]
                remap = a[4] if len(a) > 4 and isinstance(a[4], list) and a[4] else None
                base = len(g.verts)
                for p in coords:
                    g.point(p)
                for t in a[-1]:
                    ids = [int(x) - 1 for x in t]
                    if remap:
                        ids = [int(remap[i]) - 1 for i in ids]
                    if all(0 <= i < len(coords) for i in ids):
                        g.faces.append((base + ids[0], base + ids[1], base + ids[2]))
        except (IndexError, TypeError, ValueError, KeyError, ZeroDivisionError):
            continue
    if not g.verts:
        raise CadError("That STEP file has no shapes this viewer can draw (it may be an assembly of parts stored elsewhere).")
    return g
