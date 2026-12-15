"""Random Pac-Man mazes (no Tk in here, so it can be tested without a window).

Pac-Man's first two levels use the classic maze; from level 3 every level gets a maze of its own, made here. Every maze is 19 x 21 cells
like the classic one and has the same ghost house in the middle (door at (9, 8), Pac-Man starts at (9, 15)), so the game itself does not
change. What is random is the rest: the corridors are a grid of crossings (every odd x, odd y), joined by random passages. The left half
is made and mirrored to the right, so a maze is always symmetric. There are no dead ends, no 2 x 2 open areas, and every dot can be reached.

The way through the screen edge (the "tunnel") always works. Most mazes have the classic left-and-right tunnel on a random row; some have
an up-and-down tunnel instead, on a random column (or two columns that mirror each other). `random_maze` returns a dict:
    {"rows": 21 strings (# wall, . dot, o big dot, space empty floor, G ghost spot, - door, P start), "axis": "h" or "v",
     "lines": the rows (axis "h") or columns (axis "v") whose two ends open into the screen edge}
"""
import random

W, H = 19, 21
START = (9, 15)
DOOR = (9, 8)
FRUIT = (9, 11)
VERTICAL_CHANCE = 0.3                                   # how many of the random mazes have the up-and-down tunnel

NODE_XS = tuple(range(1, W, 2))                         # 1, 3, ..., 17
NODE_YS = tuple(range(1, H, 2))                         # 1, 3, ..., 19
HOUSE_NODES = {(7, 9), (9, 9), (11, 9)}                 # the crossings inside the ghost house: not part of the maze
RING_NODES = {(x, y) for y in (7, 11) for x in range(5, 14, 2)} | {(5, 9), (13, 9)}      # the corridor around the house
POWER = ((1, 3), (17, 3), (1, 17), (17, 17))


def _edges_left_half():
    """Every possible passage of the left half (and the middle column): ((x, y), (x2, y2)) joining two neighbouring crossings."""
    out = []
    for y in NODE_YS:
        for x in NODE_XS:
            if x > 9:
                continue
            if x + 2 <= 9:
                out.append(((x, y), (x + 2, y)))
            if y + 2 < H:
                out.append(((x, y), (x, y + 2)))
    return [e for e in out if e[0] not in HOUSE_NODES and e[1] not in HOUSE_NODES]


def _ring_edges():
    out = set()
    for y in (7, 11):
        out.add(((5, y), (7, y)))
        out.add(((7, y), (9, y)))
    for y in (7, 9):
        out.add(((5, y), (5, y + 2)))
    return out


def _mirror(e):
    (a, b), (c, d) = e
    return ((W - 1 - a, b), (W - 1 - c, d))


class _Sets:
    def __init__(self):
        self.p = {}

    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def join(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        self.p[ra] = rb
        return True


def _degree(node, opened, tunnel_nodes):
    """How many ways lead out of a crossing (counting both sides of the middle column and the tunnel mouth)."""
    x, y = node
    n = 0
    for e in opened:
        for end, other in ((e[0], e[1]), (e[1], e[0])):
            if end == node:
                n += 1
                if x == 9 and other[1] == y:           # a passage sideways from the middle column also opens on the mirror side
                    n += 1
    return n + (1 if node in tunnel_nodes else 0)


def random_maze(rng=None):
    rng = rng or random.Random()
    vertical = rng.random() < VERTICAL_CHANCE
    if vertical:
        xt = rng.choice((1, 3, 5, 7, 9))
        lines = (xt,) if xt == 9 else (xt, W - 1 - xt)
        tunnel_nodes = {(xt, 1), (xt, H - 2)}
    else:
        yt = rng.choice((3, 5, 7, 9, 11, 13, 15, 17))
        lines = (yt,)
        tunnel_nodes = {(1, yt)}
    possible = _edges_left_half()
    sets = _Sets()
    opened = set()
    for e in _ring_edges():                              # the corridor around the house is always there
        opened.add(e)
        sets.join(e[0], e[1])
    todo = [e for e in possible if e not in opened]
    rng.shuffle(todo)
    for e in todo:                                       # a random spanning tree: every crossing can be reached
        if sets.join(e[0], e[1]):
            opened.add(e)
    # no dead ends: a crossing with only one way out gets another passage
    changed = True
    while changed:
        changed = False
        for node in sorted({n for e in possible for n in e}):
            if _degree(node, opened, tunnel_nodes) >= 2:
                continue
            choices = [e for e in possible if node in e and e not in opened]
            if choices:
                opened.add(rng.choice(choices))
                changed = True
    # a few more passages so there are loops to run around (and the maze is not a tree with a few extra edges)
    spare = [e for e in possible if e not in opened]
    rng.shuffle(spare)
    for e in spare[:max(0, len(spare) // 7)]:
        opened.add(e)
    return _render(opened, vertical, lines, rng)


def _render(opened, vertical, lines, rng):
    g = [["#"] * W for _ in range(H)]

    def floor(x, y, ch="."):
        g[y][x] = ch

    for y in NODE_YS:
        for x in NODE_XS:
            if (x, y) not in HOUSE_NODES:
                floor(x, y)
    for e in set(opened) | {_mirror(e) for e in opened}:
        (a, b), (c, d) = e
        floor((a + c) // 2, (b + d) // 2)
    # the ghost house and the corridor round it
    for y in range(8, 11):
        for x in range(6, 13):
            g[y][x] = "#"
    for x in range(7, 12):
        g[9][x] = " "
    for x in (8, 9, 10):
        g[9][x] = "G"
    g[DOOR[1]][DOOR[0]] = "-"
    for x in range(5, 14):
        for y in (7, 11):
            g[y][x] = " "
    for y in range(7, 12):
        for x in (5, 13):
            g[y][x] = " "
    g[START[1]][START[0]] = "P"
    # the way through the screen edge
    for t in lines:
        if vertical:
            g[0][t] = " "
            g[H - 1][t] = " "
        else:
            g[t][0] = " "
            g[t][W - 1] = " "
    for (x, y) in POWER:
        if g[y][x] == ".":
            g[y][x] = "o"
    return {"rows": tuple("".join(r) for r in g), "axis": "v" if vertical else "h", "lines": tuple(lines)}


def open_cells(maze):
    """The cells Pac-Man can stand on (everything but walls)."""
    return {(x, y) for y, row in enumerate(maze["rows"]) for x, ch in enumerate(row) if ch != "#"}


def reachable(maze):
    """The cells reachable from the start, counting the way through the screen edge (and the ghost door, which ghosts use)."""
    cells = open_cells(maze)
    seen, todo = {START}, [START]
    while todo:
        x, y = todo.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (x + dx, y + dy)
            if maze["axis"] == "h" and y in maze["lines"] and (n[0] < 0 or n[0] >= W):
                n = (n[0] % W, y)
            elif maze["axis"] == "v" and x in maze["lines"] and (n[1] < 0 or n[1] >= H):
                n = (x, n[1] % H)
            if n in cells and n not in seen:
                seen.add(n)
                todo.append(n)
    return seen
