"""Physical dice for the Dice & Coin tool: real 3D shapes (d4, d6, d8, d10, d12, d20), a small physics world where they are thrown across a table,
bounce off the walls and each other and tumble to a stop, and the maths that turns them into flat polygons for a canvas. No windows in here.

The result is decided first (by dice_engine, the fair random numbers). Every throw is then played through a real rigid-body simulation
(a solid with flat faces and sharp corners: it tips over its edges and corners, bounces and falls flat, it does not roll like a ball), and
because a die is symmetric the finished motion is simply turned (a symmetry of the die) so that the rolled number is the one that lands up.
Nothing jumps or switches at the end: what you see is one honest tumble."""
import math
import random

import numpy as np

PHI = (1 + 5 ** 0.5) / 2

# ------------------------------------------------------------------ vectors and quaternions (w, x, y, z)
def vadd(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def vsub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def vmul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def vdot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def vcross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def vlen(a): return math.sqrt(vdot(a, a))


def vnorm(a):
    n = vlen(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else (0.0, 0.0, 1.0)


IDENTITY = (1.0, 0.0, 0.0, 0.0)


def qmul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw)


def qnormalize(q):
    n = math.sqrt(sum(c * c for c in q))
    return tuple(c / n for c in q) if n > 1e-12 else IDENTITY


def qaxis(axis, angle):
    ax = vnorm(axis)
    s = math.sin(angle / 2)
    return (math.cos(angle / 2), ax[0] * s, ax[1] * s, ax[2] * s)


def qrotate(q, v):
    """The vector `v` turned by the quaternion `q`."""
    w, x, y, z = q
    # t = 2 * cross(q.xyz, v); v' = v + w*t + cross(q.xyz, t)
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return (v[0] + w * tx + (y * tz - z * ty), v[1] + w * ty + (z * tx - x * tz), v[2] + w * tz + (x * ty - y * tx))


def qbetween(a, b):
    """The shortest turn that takes the direction `a` onto the direction `b`."""
    a, b = vnorm(a), vnorm(b)
    d = vdot(a, b)
    if d > 0.999999:
        return IDENTITY
    if d < -0.999999:
        helper = (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 else (0.0, 1.0, 0.0)
        return qaxis(vcross(a, helper), math.pi)
    c = vcross(a, b)
    return qnormalize((1 + d, c[0], c[1], c[2]))


def qslerp(a, b, t):
    d = sum(x * y for x, y in zip(a, b))
    if d < 0:
        b, d = tuple(-c for c in b), -d
    if d > 0.9995:
        return qnormalize(tuple(x + (y - x) * t for x, y in zip(a, b)))
    th = math.acos(max(-1.0, min(1.0, d)))
    s = math.sin(th)
    wa, wb = math.sin((1 - t) * th) / s, math.sin(t * th) / s
    return tuple(wa * x + wb * y for x, y in zip(a, b))


def qintegrate(q, omega, dt):
    """The orientation after turning with angular velocity `omega` (rad/s, world axes) for `dt` seconds."""
    w = vlen(omega)
    if w < 1e-9:
        return q
    return qnormalize(qmul(qaxis(omega, w * dt), q))


# ------------------------------------------------------------------ the shapes
def _vertices(sides):
    if sides == 4:
        return [(1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)]
    if sides == 6:
        return [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    if sides == 8:
        return [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    if sides == 12:
        v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        for a in (-1, 1):
            for b in (-1, 1):
                v += [(0, a / PHI, b * PHI), (a / PHI, b * PHI, 0), (a * PHI, 0, b / PHI)]
        return v
    if sides == 20:
        v = []
        for a in (-1, 1):
            for b in (-1, 1):
                v += [(0, a, b * PHI), (a, b * PHI, 0), (a * PHI, 0, b)]
        return v
    if sides == 10:                                   # a pentagonal trapezohedron: ten kite faces, two poles
        z0 = 0.105
        c36 = math.cos(math.radians(36))
        h = z0 * (1 + c36) / (1 - c36)                # the height that makes every kite flat
        v = [(0, 0, h), (0, 0, -h)]
        for i in range(5):
            v.append((math.cos(math.radians(72 * i)), math.sin(math.radians(72 * i)), -z0))
            v.append((math.cos(math.radians(36 + 72 * i)), math.sin(math.radians(36 + 72 * i)), z0))
        return v
    raise ValueError("no physical die with %s sides" % sides)


SIDES_AVAILABLE = (4, 6, 8, 10, 12, 20)


def _faces(verts):
    """Every flat face of the convex solid: [(vertex indices in order around the face, outward normal, centre)]."""
    n = len(verts)
    found = {}
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                nrm = vcross(vsub(verts[j], verts[i]), vsub(verts[k], verts[i]))
                if vlen(nrm) < 1e-9:
                    continue
                nrm = vnorm(nrm)
                d = vdot(nrm, verts[i])
                side = [vdot(nrm, v) - d for v in verts]
                if all(s <= 1e-6 for s in side):
                    pass
                elif all(s >= -1e-6 for s in side):
                    nrm, d, side = vmul(nrm, -1), -d, [-s for s in side]
                else:
                    continue
                members = tuple(idx for idx, s in enumerate(side) if abs(s) <= 1e-6)
                found.setdefault(members, nrm)
    faces = []
    for members, nrm in found.items():
        c = (sum(verts[m][0] for m in members) / len(members), sum(verts[m][1] for m in members) / len(members),
             sum(verts[m][2] for m in members) / len(members))
        u = vnorm(vsub(verts[members[0]], c))
        w = vcross(nrm, u)
        order = sorted(members, key=lambda m: math.atan2(vdot(vsub(verts[m], c), w), vdot(vsub(verts[m], c), u)))
        faces.append((tuple(order), nrm, c))
    return faces


class Shape:
    """A die shape scaled so its corners are at distance 1 from the middle. `faces` is [(vertex ids, normal, centre)]; `values[i]` is the number of face i."""

    def __init__(self, sides):
        raw = _vertices(sides)
        r = max(vlen(v) for v in raw)
        self.sides = sides
        self.verts = [vmul(v, 1 / r) for v in raw]
        # sort faces by direction so the numbering is the same every time
        faces = sorted(_faces(self.verts), key=lambda f: (-round(f[1][2], 3), round(math.atan2(f[1][1], f[1][0]), 3)))
        self.faces = faces
        if len(faces) != sides:
            raise ValueError("a d%d came out with %d faces" % (sides, len(faces)))
        self.values = self._numbers()
        # a d4 lies flat and is read at its top corner (like a real one): every corner carries the number of the face opposite to it
        self.vertex_values = None
        if sides == 4:
            self.vertex_values = []
            for k in range(len(self.verts)):
                fi = next(i for i, (idxs, _n, _c) in enumerate(faces) if k not in idxs)
                self.vertex_values.append(self.values[fi])
        self.inradius = min(vdot(f[1], f[2]) for f in faces)
        # how big a number can be on each face (distance from the centre of the face to its nearest edge)
        self.label_room = []
        for idxs, _n, c in faces:
            room = 9.0
            for a, b in zip(idxs, idxs[1:] + idxs[:1]):
                ea, eb = self.verts[a], self.verts[b]
                e = vsub(eb, ea)
                t = vdot(vsub(c, ea), e) / vdot(e, e)
                room = min(room, vlen(vsub(c, vadd(ea, vmul(e, t)))))
            self.label_room.append(room)

    def _numbers(self):
        n = len(self.faces)
        vals = [0] * n
        opposite = {}
        for i, (_a, ni, _c) in enumerate(self.faces):
            for j in range(n):
                if vdot(ni, self.faces[j][1]) < -0.999:
                    opposite[i] = j
        if len(opposite) != n:                         # a d4 has no opposite faces: 1 to 4 in order
            return list(range(1, n + 1))
        nxt = 1
        for i in range(n):
            if not vals[i]:
                vals[i], vals[opposite[i]] = nxt, n + 1 - nxt        # opposite faces add up to sides + 1, like a real die
                nxt += 1
        return vals

    def face_with_value(self, value):
        return self.values.index(value)


_SHAPES = {}


def get_shape(sides):
    if sides not in _SHAPES:
        _SHAPES[sides] = Shape(sides)
    return _SHAPES[sides]


def label_for(sides, value, part=None):
    """What is printed on a face: the number (a d10 shows 0 for ten), or - for the two d10 of a d100 - the tens (00 ... 90) or the units (0 ... 9)."""
    if part == "tens":
        return "%02d" % ((value % 10) * 10)
    if part == "units":
        return str(value % 10)
    return str(value % 10) if sides == 10 and value == 10 else str(value)


def d100_parts(total):
    """A 1..100 result as (tens die face value 1..10, units die face value 1..10): 73 = tens 70, units 3; 100 = tens 00, units 0."""
    if total == 100:
        return 10, 10
    tens, units = total // 10, total % 10
    return (tens or 10), (units or 10)


# ------------------------------------------------------------------ the bodies and the table
class Body:
    def __init__(self, sides, size, target_value, part=None, dropped=False):
        self.shape = get_shape(sides)
        self.sides = sides
        self.size = size
        self.part = part
        self.target = self.shape.face_with_value(target_value)
        self.value = target_value
        self.dropped = dropped
        self.x = self.y = 0.0
        self.z = size
        self.vx = self.vy = self.vz = 0.0
        self.q = IDENTITY
        self.w = (0.0, 0.0, 0.0)
        self.age = 0.0
        self.phase = "fly"                 # fly -> settle -> done
        self.settle_t = 0.0
        self.q_from = self.q_to = IDENTITY
        self.z_from = size

    @property
    def radius(self):
        return self.size * 0.95

    @property
    def rest_height(self):
        return self.size * self.shape.inradius

    @property
    def bounce_height(self):
        return self.size * (self.shape.inradius + 1) / 2

    def speed(self):
        return math.hypot(self.vx, self.vy)

    def up_face(self):
        """The face whose number is the result right now (the one looking up; for a d4 the one it lies on)."""
        return result_face(self.shape, self.q)


GRAVITY = 2600.0
RESTITUTION = 0.36
WALL_BOUNCE = 0.5
FLOOR_FRICTION = 0.55
WALL_FRICTION = 0.15
SIM_DT = 1 / 240
SIM_MAX = 4.6                              # seconds of tumbling at the most
_SYMMETRY = {}


def _qmat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def result_face(shape, q):
    """The face that counts when the die lies still with orientation q: the one looking up (a d4 is read at its top corner, which is the number of the face it lies on)."""
    sign = -1.0 if shape.sides == 4 else 1.0
    best, bi = -9.0, 0
    for i, (_idx, n, _c) in enumerate(shape.faces):
        d = sign * qrotate(q, n)[2]
        if d > best:
            best, bi = d, i
    return bi


def symmetry(shape, face_to, face_from):
    """A turn S of the die onto itself (a rotation that maps the die's corners onto its corners) with S(normal of face_to) = normal of face_from.
    Turning a finished tumble by it makes the die end on face_to instead of face_from while it looks exactly the same all the way."""
    key = (shape.sides, face_to, face_from)
    if key in _SYMMETRY:
        return _SYMMETRY[key]
    n_to, n_from = shape.faces[face_to][1], shape.faces[face_from][1]
    r0 = qbetween(n_to, n_from)
    found = IDENTITY if face_to == face_from else None
    if found is None:
        vs = shape.verts
        angles = []
        for a in shape.faces[face_to][0]:
            ra = qrotate(r0, vs[a])
            pa = vsub(ra, vmul(n_from, vdot(ra, n_from)))
            for b in shape.faces[face_from][0]:
                pb = vsub(vs[b], vmul(n_from, vdot(vs[b], n_from)))
                if vlen(pa) < 1e-9 or vlen(pb) < 1e-9:
                    continue
                ang = math.atan2(vdot(n_from, vcross(pa, pb)), vdot(pa, pb))
                angles.append(ang)
        for ang in angles:
            cand = qmul(qaxis(n_from, ang), r0)
            if all(min(vlen(vsub(qrotate(cand, v), w)) for w in vs) < 1e-5 for v in vs):
                found = cand
                break
    if found is None:                                  # cannot happen for the six dice; the die then just shows the face it landed on
        found = IDENTITY
    _SYMMETRY[key] = found
    return found


def _cross(a, b):
    return np.array((a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]))


def simulate(shape, size, pos, vel, q, om, wall_x, wall_y, rng):
    """One die thrown into the table: a rigid body (gravity, floor and four walls, bouncing with friction, only the corners touch).
    Returns (positions (N, 3), orientations (N, 4), the face that ended up)."""
    verts = np.array(shape.verts, dtype=np.float64) * size
    inertia = 0.4 * (0.5 * (1 + shape.inradius) * size) ** 2               # per unit of mass, like a ball of the die's size
    p = np.array(pos, dtype=np.float64)
    v = np.array(vel, dtype=np.float64)
    w = np.array(om, dtype=np.float64)
    q = tuple(q)
    planes = ((np.array((0.0, 0.0, 1.0)), 0.0, FLOOR_FRICTION, RESTITUTION),
              (np.array((1.0, 0.0, 0.0)), -wall_x, WALL_FRICTION, WALL_BOUNCE),
              (np.array((-1.0, 0.0, 0.0)), -wall_x, WALL_FRICTION, WALL_BOUNCE),
              (np.array((0.0, 1.0, 0.0)), -wall_y, WALL_FRICTION, WALL_BOUNCE),
              (np.array((0.0, -1.0, 0.0)), -wall_y, WALL_FRICTION, WALL_BOUNCE))
    dt = SIM_DT
    P, Q = [p.copy()], [q]
    still = 0.0
    sign = -1.0 if shape.sides == 4 else 1.0
    normals = np.array([f[1] for f in shape.faces])
    for step in range(int(SIM_MAX / dt)):
        t = step * dt
        v[2] -= GRAVITY * dt
        p = p + v * dt
        q = qintegrate(q, (w[0], w[1], w[2]), dt)
        r = verts @ _qmat(q).T
        on_floor = False
        for pi, (nrm, off, mu, e_n) in enumerate(planes):
            pen = off - (r + p) @ nrm
            hit = np.nonzero(pen > 0)[0]
            if not len(hit):
                continue
            if pi == 0:
                on_floor = True
            for _ in range(2):
                for k in hit:
                    rk = r[k]
                    u = v + _cross(w, rk)
                    un = float(u @ nrm)
                    if un >= 0:
                        continue
                    rxn = _cross(rk, nrm)
                    j = -(1 + (e_n if -un > 90 else 0.0)) * un / (1 + float(rxn @ rxn) / inertia)
                    v = v + j * nrm
                    w = w + _cross(rk, nrm * j) / inertia
                    u = v + _cross(w, rk)
                    ut = u - float(u @ nrm) * nrm
                    ul = float(np.linalg.norm(ut))
                    if ul > 1e-6:
                        tt = ut / ul
                        rxt = _cross(rk, tt)
                        jt = min(mu * j, ul / (1 + float(rxt @ rxt) / inertia))
                        v = v - jt * tt
                        w = w - _cross(rk, tt * jt) / inertia
            p = p + nrm * float(pen.max())
        if on_floor:
            w = w * math.exp(-2.2 * dt)                         # the felt takes some of the spin and the sliding
            v[0] *= math.exp(-0.7 * dt)
            v[1] *= math.exp(-0.7 * dt)
        else:
            w = w * math.exp(-0.05 * dt)
        if t > SIM_MAX * 0.7:                                  # nearly out of time: it has to come to rest now (it still falls flat by itself)
            k = math.exp(-6.0 * dt)
            v = v * k
            w = w * k
        P.append(p.copy())
        Q.append(q)
        if on_floor and float(np.linalg.norm(v)) < 18 and float(np.linalg.norm(w)) < 1.2:
            still += dt
            if still > 0.12:
                d = float((normals @ (_qmat(q).T @ np.array((0.0, 0.0, sign)))).max())      # how flat it lies (1 = a face exactly down / up)
                if d > math.cos(math.radians(3.0)):
                    break
                w = w + np.array((rng.gauss(0, 1.0), rng.gauss(0, 1.0), 0.0))             # balanced on an edge or a corner: a tiny nudge
                still = 0.0
        else:
            still = 0.0
    face = result_face(shape, q)
    # the last few hundredths of a second: turn it to lie exactly flat (a fraction of a degree, nobody sees it)
    n_world = qrotate(q, shape.faces[face][1])
    c = qbetween(n_world, (0.0, 0.0, sign))
    q_flat = qnormalize(qmul(c, q))
    ramp = min(len(Q) - 1, 30)
    for i in range(ramp):
        idx = len(Q) - 1 - i
        f = 1.0 - i / ramp
        Q[idx] = qslerp(Q[idx], qnormalize(qmul(qslerp(IDENTITY, c, f), Q[idx])), 1.0) if i else q_flat
    Q[-1] = q_flat
    P[-1][2] = shape.inradius * size
    for i in range(ramp):                                    # and the height settles onto the table too
        idx = len(P) - 1 - i
        f = 1.0 - i / ramp
        P[idx][2] = P[idx][2] * (1 - f) + shape.inradius * size * f if i else shape.inradius * size
    return np.array(P), Q, face


class World:
    """The table: x runs right, y up, z towards the viewer; the middle of the table is (0, 0). `width`/`height` are the table in pixels."""

    def __init__(self, width, height, rng=None):
        self.width, self.height = width, height
        self.rng = rng or random.Random()
        self.bodies = []
        self.time = 0.0

    def resize(self, width, height):
        self.width, self.height = width, height

    # -- throwing
    def throw(self, bodies, side=None, power=1.0):
        """Throw the dice in from a side of the table ('left', 'right', 'top', 'bottom'; None = a random one)."""
        rng = self.rng
        side = side or rng.choice(("left", "right", "top", "bottom"))
        self.bodies = list(bodies)
        self.time = 0.0
        n = len(self.bodies)
        for i, b in enumerate(self.bodies):
            spread = (i - (n - 1) / 2) * b.size * 2.0 + rng.uniform(-14, 14)
            speed = rng.uniform(1000, 1500) * power
            lift = rng.uniform(420, 700)
            hw, hh = self._limits(b)[0] + b.size, self._limits(b)[1] + b.size
            if side in ("left", "right"):
                sgn = 1 if side == "left" else -1
                b.x, b.y = -sgn * (hw - b.size), max(-hh + b.size, min(hh - b.size, spread * 0.8))
                b.vx, b.vy = sgn * speed, rng.uniform(-260, 260)
            else:
                sgn = 1 if side == "bottom" else -1
                b.x, b.y = max(-hw + b.size, min(hw - b.size, spread * 0.8)), -sgn * (hh - b.size)
                b.vx, b.vy = rng.uniform(-260, 260), sgn * speed * 0.75
            b.z = b.bounce_height + rng.uniform(40, 120)
            b.vz = lift
            b.q = qnormalize((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)))
            axis = (rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
            b.w = vmul(vnorm(axis), rng.uniform(14, 28))
            b.phase, b.age = "fly", 0.0
        self._play()
        return self.bodies

    def throw_from(self, bodies, x, y, vx, vy):
        """A flick: the dice leave the point (x, y) with that velocity (pixels and pixels/s, y up)."""
        rng = self.rng
        self.bodies = list(bodies)
        self.time = 0.0
        for i, b in enumerate(self.bodies):
            b.x, b.y = x + rng.uniform(-12, 12) * i, y + rng.uniform(-12, 12) * i
            b.vx, b.vy = vx + rng.uniform(-120, 120), vy + rng.uniform(-120, 120)
            b.z = b.bounce_height + 60
            b.vz = rng.uniform(380, 620)
            b.q = qnormalize((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)))
            b.w = vmul(vnorm((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))), rng.uniform(14, 28))
            b.phase, b.age = "fly", 0.0
        self._play()
        return self.bodies

    def _play(self):
        """Work out every die's whole tumble now (it takes a few milliseconds), so the animation only has to play it back."""
        for b in self.bodies:
            hw, hh = self._limits(b)
            wall_x, wall_y = hw + b.radius, hh + b.radius
            # a flick may start anywhere: keep the start inside the walls
            start = (max(-wall_x + b.radius, min(wall_x - b.radius, b.x)), max(-wall_y + b.radius, min(wall_y - b.radius, b.y)), b.z)
            P, Q, face = simulate(b.shape, b.size, start, (b.vx, b.vy, b.vz), b.q, b.w, wall_x, wall_y, self.rng)
            b.traj_p, b.traj_q = P, Q
            b.S = symmetry(b.shape, b.target, face)
            b.t_end = (len(Q) - 1) * SIM_DT
            b.off = (0.0, 0.0)
        # two dice never end up inside each other: they are slid apart, a little more all the time
        ends = [[float(b.traj_p[-1][0]), float(b.traj_p[-1][1])] for b in self.bodies]
        for _ in range(40):
            moved = False
            for i in range(len(ends)):
                for j in range(i + 1, len(ends)):
                    dx, dy = ends[j][0] - ends[i][0], ends[j][1] - ends[i][1]
                    dist = math.hypot(dx, dy)
                    gap = (self.bodies[i].radius + self.bodies[j].radius) * 1.02
                    if dist < gap:
                        if dist < 1e-6:
                            dx, dy, dist = 1.0, 0.0, 1.0
                        push = (gap - dist) / 2
                        ends[i][0] -= dx / dist * push
                        ends[i][1] -= dy / dist * push
                        ends[j][0] += dx / dist * push
                        ends[j][1] += dy / dist * push
                        moved = True
            if not moved:
                break
        for b, e in zip(self.bodies, ends):
            hw, hh = self._limits(b)
            ex, ey = max(-hw, min(hw, e[0])), max(-hh, min(hh, e[1]))
            b.off = (ex - float(b.traj_p[-1][0]), ey - float(b.traj_p[-1][1]))
        self._pose(0.0)

    def _pose(self, dt_total):
        for b in self.bodies:
            self._place(b, b.age)

    @staticmethod
    def _place(b, t):
        n = len(b.traj_q) - 1
        f = max(0.0, min(float(n), t / SIM_DT))
        i = min(n - 1, int(f)) if n > 0 else 0
        k = f - i
        if n == 0:
            p, q = b.traj_p[0], b.traj_q[0]
        else:
            p = b.traj_p[i] * (1 - k) + b.traj_p[i + 1] * k
            qa, qb = b.traj_q[i], b.traj_q[i + 1]
            if sum(x * y for x, y in zip(qa, qb)) < 0:
                qb = tuple(-c for c in qb)
            q = qnormalize(tuple(x + (y - x) * k for x, y in zip(qa, qb)))
        s = min(1.0, t / b.t_end) if b.t_end > 0 else 1.0
        s = s * s * s
        b.x, b.y, b.z = float(p[0]) + b.off[0] * s, float(p[1]) + b.off[1] * s, float(p[2])
        b.q = qnormalize(qmul(q, b.S))
        if n > 0 and i + 1 < n:
            b.vx, b.vy, b.vz = [(float(b.traj_p[i + 1][c]) - float(b.traj_p[i][c])) / SIM_DT for c in range(3)]
        else:
            b.vx = b.vy = b.vz = 0.0

    # -- the step
    def done(self):
        return bool(self.bodies) and all(b.phase == "done" for b in self.bodies)

    def step(self, dt):
        dt = min(dt, 1 / 20)
        self.time += dt
        for b in self.bodies:
            if b.phase == "done":
                continue
            b.age += dt
            if b.age >= b.t_end:
                b.age = b.t_end
                self._place(b, b.age)
                b.vx = b.vy = b.vz = 0.0
                b.phase = "done"
            else:
                self._place(b, b.age)
                if b.age > b.t_end - 0.25:
                    b.phase = "settle"
        return self.done()

    def _limits(self, b):
        """How far the middle of a die may get from the middle of the table (the walls, allowing for the bit of perspective and the border)."""
        return ((self.width / 2 - 16) / 1.05 - b.radius * 1.12, (self.height / 2 - 16) / 1.05 - b.radius * 1.12)

    def run(self, seconds=6.0, dt=1 / 60):
        """Plays everything through without drawing (used by the tests and by reduced motion): returns the time it took until everything lay still."""
        t = 0.0
        while t < seconds and not self.step(dt):
            t += dt
        return t


# ------------------------------------------------------------------ drawing
LIGHT = vnorm((-0.45, 0.55, 0.7))
CAMERA = 1500.0                          # how far above the table the viewer is, in pixels (a bit of perspective)


def blend(c1, c2, t):
    """Mix two '#rrggbb' colours (t = 0 gives c1, 1 gives c2)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(x + (y - x) * t))) for x, y in zip(a, b))


def _scale(z):
    return CAMERA / (CAMERA - z)


def project(body, cx, cy):
    """The faces of a body as flat polygons for a canvas, far to near: [{"pts", "shade", "label", "lx", "ly", "angle", "room", "front"}].
    Only faces that look at the viewer are returned."""
    sh, out = body.shape, []
    world = []
    for v in sh.verts:
        r = qrotate(body.q, vmul(v, body.size))
        world.append((body.x + r[0], body.y + r[1], body.z + r[2]))
    for i, (idxs, n, c) in enumerate(sh.faces):
        wn = qrotate(body.q, n)
        rc = qrotate(body.q, vmul(c, body.size))
        wc = (body.x + rc[0], body.y + rc[1], body.z + rc[2])
        to_cam = (-wc[0], -wc[1], CAMERA - wc[2])
        if vdot(wn, to_cam) <= 0:
            continue
        pts = []
        for k in idxs:
            p = world[k]
            s = _scale(p[2])
            pts.append((cx + p[0] * s, cy - p[1] * s))
        # where the number goes and which way up it is
        up3 = vnorm(vsub(sh.verts[idxs[0]], c))
        if sh.sides == 6:                                         # a cube's numbers stand on an edge, not on a corner
            up3 = vnorm(vsub(vmul(vadd(sh.verts[idxs[0]], sh.verts[idxs[1]]), 0.5), c))
        tip = vadd(wc, vmul(qrotate(body.q, up3), body.size * 0.3))
        s_c, s_t = _scale(wc[2]), _scale(tip[2])
        lx, ly = cx + wc[0] * s_c, cy - wc[1] * s_c
        ux, uy = (cx + tip[0] * s_t) - lx, (cy - tip[1] * s_t) - ly
        angle = math.degrees(math.atan2(-ux, -uy)) if (ux or uy) else 0.0
        view = vdot(wn, vnorm(to_cam))
        shade = 0.55 + 0.45 * max(0.0, vdot(wn, LIGHT))
        label = label_for(body.sides, sh.values[i], body.part)
        corners = None
        if sh.vertex_values:                                      # d4: the numbers sit by the corners of each face, the top corner's number counts
            corners = []
            for k in idxs:
                vp = vnorm(vsub(sh.verts[k], c))
                pos = vadd(wc, vmul(qrotate(body.q, vsub(sh.verts[k], c)), body.size * 0.58))
                tip2 = vadd(pos, vmul(qrotate(body.q, vp), body.size * 0.3))
                s_p, s_t2 = _scale(pos[2]), _scale(tip2[2])
                px, py = cx + pos[0] * s_p, cy - pos[1] * s_p
                dx2, dy2 = (cx + tip2[0] * s_t2) - px, (cy - tip2[1] * s_t2) - py
                corners.append((px, py, math.degrees(math.atan2(-dx2, -dy2)) if (dx2 or dy2) else 0.0, str(sh.vertex_values[k])))
            label = ""
        out.append({"corners": corners, "pts": pts, "shade": shade, "label": label, "lx": lx, "ly": ly, "angle": angle, "view": view,
                    "room": sh.label_room[i] * body.size * _scale(wc[2]), "depth": vlen(to_cam), "face": i, "top": i == body.target and body.phase == "done"})
    out.sort(key=lambda f: -f["depth"])
    return out


def shadow(body, cx, cy):
    """(x, y, rx, ry, strength 0..1) of the soft shadow on the table; it spreads and fades while the die is up in the air."""
    height = max(0.0, body.z - body.rest_height)
    spread = 1 + height / 500
    s = _scale(0.0)
    off = (-LIGHT[0] * height * 0.22, -LIGHT[1] * height * 0.22)
    return (cx + (body.x + off[0]) * s, cy - (body.y + off[1]) * s, body.size * 0.95 * spread, body.size * 0.8 * spread,
            max(0.12, 0.6 - height / 900))
