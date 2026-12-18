"""Physical dice for the Dice & Coin tool: real 3D shapes (d4, d6, d8, d10, d12, d20), a small physics world where they are thrown across a table,
bounce off the walls and each other and tumble to a stop, and the maths that turns them into flat polygons for a canvas. No windows in here.

The result is decided first (by dice_engine, the fair random numbers); the physics only decides how the die gets there: when a die is nearly
at rest it is turned by the shortest tilt onto the face that has to be up, so what you see always matches the number that was rolled."""
import math
import random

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
        """Which face points at the viewer right now."""
        best, bi = -2.0, 0
        for i, (_idx, n, _c) in enumerate(self.shape.faces):
            d = qrotate(self.q, n)[2]
            if d > best:
                best, bi = d, i
        return bi


GRAVITY = 2600.0
RESTITUTION = 0.42
WALL_BOUNCE = 0.62
SETTLE_TIME = 0.42
MAX_FLIGHT = 3.4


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
        return self.bodies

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
            if b.phase == "fly":
                self._fly(b, dt)
            else:
                self._settle(b, dt)
        self._collide()
        return self.done()

    def _limits(self, b):
        """How far the middle of a die may get from the middle of the table (the walls, allowing for the bit of perspective and the border)."""
        return ((self.width / 2 - 16) / 1.05 - b.radius * 1.12, (self.height / 2 - 16) / 1.05 - b.radius * 1.12)

    def _kick(self, b, strength):
        rng = self.rng
        b.w = vadd(b.w, (rng.gauss(0, strength), rng.gauss(0, strength), rng.gauss(0, strength * 0.4)))

    def _fly(self, b, dt):
        hw, hh = self._limits(b)
        b.vz -= GRAVITY * dt
        b.x += b.vx * dt
        b.y += b.vy * dt
        b.z += b.vz * dt
        floor = b.bounce_height
        grounded = False
        if b.z <= floor:
            b.z = floor
            if b.vz < -160:
                impact = -b.vz
                b.vz = impact * RESTITUTION
                b.vx *= 0.86
                b.vy *= 0.86
                self._kick(b, min(9.0, impact / 120))
            else:
                b.vz = 0.0
                grounded = True
        if b.x < -hw:
            b.x, b.vx = -hw, abs(b.vx) * WALL_BOUNCE
            self._kick(b, 3.5)
        elif b.x > hw:
            b.x, b.vx = hw, -abs(b.vx) * WALL_BOUNCE
            self._kick(b, 3.5)
        if b.y < -hh:
            b.y, b.vy = -hh, abs(b.vy) * WALL_BOUNCE
            self._kick(b, 3.5)
        elif b.y > hh:
            b.y, b.vy = hh, -abs(b.vy) * WALL_BOUNCE
            self._kick(b, 3.5)
        if grounded:
            drag = 1.3 + max(0.0, b.age - 1.6) * 5.0              # it slows down more and more, so it always comes to rest
            k = math.exp(-drag * dt)
            b.vx *= k
            b.vy *= k
            roll = (-b.vy / b.size * 0.9, b.vx / b.size * 0.9, b.w[2] * 0.9)     # on the table it rolls the way it travels
            blend = 1 - math.exp(-5 * dt)
            b.w = (b.w[0] + (roll[0] - b.w[0]) * blend, b.w[1] + (roll[1] - b.w[1]) * blend, b.w[2] * math.exp(-2.5 * dt))
        else:
            b.w = vmul(b.w, math.exp(-0.25 * dt))
        b.q = qintegrate(b.q, b.w, dt)
        if (grounded and b.speed() < 40) or b.age > MAX_FLIGHT:
            self._start_settle(b)

    def _start_settle(self, b):
        n = b.shape.faces[b.target][1]
        world_n = qrotate(b.q, n)
        b.q_from = b.q
        b.q_to = qnormalize(qmul(qbetween(world_n, (0.0, 0.0, 1.0)), b.q))
        b.z_from = b.z
        b.settle_t = 0.0
        b.phase = "settle"

    def _settle(self, b, dt):
        b.settle_t += dt
        t = min(1.0, b.settle_t / SETTLE_TIME)
        e = 1 - (1 - t) ** 3
        b.q = qslerp(b.q_from, b.q_to, e)
        b.z = b.z_from + (b.rest_height - b.z_from) * e
        k = math.exp(-9 * dt)
        b.vx *= k
        b.vy *= k
        b.x += b.vx * dt
        b.y += b.vy * dt
        hw, hh = self._limits(b)
        b.x, b.y = max(-hw, min(hw, b.x)), max(-hh, min(hh, b.y))
        b.w = (0.0, 0.0, 0.0)
        if t >= 1.0:
            b.q, b.z, b.vx, b.vy, b.vz = b.q_to, b.rest_height, 0.0, 0.0, 0.0
            b.phase = "done"

    def _collide(self):
        bs = self.bodies
        for i in range(len(bs)):
            for j in range(i + 1, len(bs)):
                a, c = bs[i], bs[j]
                dx, dy = c.x - a.x, c.y - a.y
                dist = math.hypot(dx, dy)
                gap = a.radius + c.radius
                if dist >= gap or abs(a.z - c.z) > gap:
                    continue
                if dist < 1e-6:
                    dx, dy, dist = 1.0, 0.0, 1.0
                nx, ny = dx / dist, dy / dist
                push = (gap - dist) / 2
                a.x, a.y, c.x, c.y = a.x - nx * push, a.y - ny * push, c.x + nx * push, c.y + ny * push
                rel = (c.vx - a.vx) * nx + (c.vy - a.vy) * ny
                if rel < 0:
                    imp = -rel * 0.8
                    a.vx, a.vy, c.vx, c.vy = a.vx - nx * imp, a.vy - ny * imp, c.vx + nx * imp, c.vy + ny * imp
                    if a.phase == "fly":
                        self._kick(a, 2.0)
                    if c.phase == "fly":
                        self._kick(c, 2.0)

    def run(self, seconds=6.0, dt=1 / 60):
        """Runs the physics without drawing (used by the tests): returns the time it took until everything lay still."""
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
        out.append({"pts": pts, "shade": shade, "label": label, "lx": lx, "ly": ly, "angle": angle, "view": view,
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
