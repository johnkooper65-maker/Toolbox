import os, sys, tempfile, time, math
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
import tkinter as tk
from toolbox_app import cad_engine as C, model_engine as M, viewer as V, filetypes
V.use_palette()
bad = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: bad.append(n)
D = tempfile.mkdtemp() + "/"

def dxf(*ents, blocks=""):
    out = ["0", "SECTION", "2", "HEADER", "0", "ENDSEC"]
    if blocks: out += ["0", "SECTION", "2", "BLOCKS"] + blocks.split("\n") + ["0", "ENDSEC"]
    out += ["0", "SECTION", "2", "ENTITIES"]
    for e in ents: out += e.split("\n")
    out += ["0", "ENDSEC", "0", "EOF"]
    return "\n".join(out) + "\n"
def W(name, text):
    open(D + name, "w").write(text); return D + name

# ---------------------------------------------------------------- DXF
m = M.load_model(W("l.dxf", dxf("0\nLINE\n8\n0\n10\n0.0\n20\n0.0\n30\n0.0\n11\n3.0\n21\n4.0\n31\n0.0")))
check("dxf line", len(m.vertices) == 2 and len(m.lines) == 1 and m.format == "DXF" and abs(np.linalg.norm(m.vertices[1] - m.vertices[0]) - 5) < 1e-5)
m = M.load_model(W("f.dxf", dxf("0\n3DFACE\n10\n0\n20\n0\n30\n0\n11\n1\n21\n0\n31\n0\n12\n1\n22\n1\n32\n0\n13\n0\n23\n1\n33\n0",
                               "0\n3DFACE\n10\n0\n20\n0\n30\n1\n11\n1\n21\n0\n31\n1\n12\n1\n22\n1\n32\n1\n13\n1\n23\n1\n33\n1")))
check("dxf 3dface quad -> 2 triangles, triangle face -> 1", len(m.faces) == 3, len(m.faces))
m = M.load_model(W("c.dxf", dxf("0\nCIRCLE\n10\n5\n20\n0\n30\n0\n40\n2")))
r = np.linalg.norm(m.vertices[:, :2] - np.array([5, 0]), axis=1)
check("dxf circle is round and closed", np.allclose(r, 2, atol=1e-5) and np.allclose(m.vertices[0], m.vertices[-1], atol=1e-5), (float(r.min()), float(r.max())))
m = M.load_model(W("a.dxf", dxf("0\nARC\n10\n0\n20\n0\n30\n0\n40\n1\n50\n90\n51\n180")))
check("dxf arc spans 90 to 180 degrees", np.allclose(m.vertices[0][:2], [0, 1], atol=1e-5) and np.allclose(m.vertices[-1][:2], [-1, 0], atol=1e-5))
m = M.load_model(W("a2.dxf", dxf("0\nARC\n10\n0\n20\n0\n30\n0\n40\n1\n50\n270\n51\n90")))
check("dxf arc across 0 degrees (270 to 90)", np.allclose(m.vertices[0][:2], [0, -1], atol=1e-5) and np.allclose(m.vertices[-1][:2], [0, 1], atol=1e-5) and m.vertices[:, 0].max() > 0.99)
m = M.load_model(W("lw.dxf", dxf("0\nLWPOLYLINE\n90\n2\n70\n0\n10\n0\n20\n0\n42\n1\n10\n2\n20\n0")))
check("dxf lwpolyline semicircle bulge passes below the chord", abs(m.vertices[:, 1].min() + 1) < 0.02 and np.allclose(m.vertices[:, 0].min(), 0, atol=1e-6) and np.allclose(m.vertices[-1][:2], [2, 0]), m.vertices[:, 1].min())
m = M.load_model(W("lw2.dxf", dxf("0\nLWPOLYLINE\n90\n2\n70\n0\n10\n1\n20\n0\n42\n0.41421356\n10\n0\n20\n1")))
check("dxf quarter bulge is centred on the origin", np.allclose(np.linalg.norm(m.vertices[:, :2], axis=1), 1, atol=1e-3), np.linalg.norm(m.vertices[:, :2], axis=1).tolist())
m = M.load_model(W("lw3.dxf", dxf("0\nLWPOLYLINE\n90\n4\n70\n1\n10\n0\n20\n0\n10\n1\n20\n0\n10\n1\n20\n1\n10\n0\n20\n1")))
check("dxf closed lwpolyline closes", len(m.lines) == 4 and m.lines[:, 0].tolist() == sorted(m.lines[:, 0].tolist()) and (m.vertices[m.lines[-1][1]] == m.vertices[0]).all())
m = M.load_model(W("el.dxf", dxf("0\nELLIPSE\n10\n0\n20\n0\n30\n0\n11\n4\n21\n0\n31\n0\n40\n0.5\n41\n0\n42\n6.283185307")))
check("dxf ellipse axes", abs(m.vertices[:, 0].max() - 4) < 1e-3 and abs(m.vertices[:, 1].max() - 2) < 1e-2)
m = M.load_model(W("sp.dxf", dxf("0\nSPLINE\n70\n8\n71\n2\n73\n3\n40\n0\n40\n0\n40\n0\n40\n1\n40\n1\n40\n1\n10\n0\n20\n0\n30\n0\n10\n1\n20\n2\n30\n0\n10\n2\n20\n0\n30\n0")))
check("dxf spline reaches its end points and bows toward the middle control point", np.allclose(m.vertices[0][:2], [0, 0], atol=1e-5) and np.allclose(m.vertices[-1][:2], [2, 0], atol=1e-4) and abs(m.vertices[:, 1].max() - 1.0) < 0.02, m.vertices[:, 1].max())
blk = "0\nBLOCK\n2\nB\n10\n1\n20\n0\n30\n0\n0\nLINE\n10\n1\n20\n0\n30\n0\n11\n2\n21\n0\n31\n0\n0\nENDBLK"
m = M.load_model(W("in.dxf", dxf("0\nINSERT\n2\nB\n10\n10\n20\n0\n30\n0\n41\n2\n42\n2\n43\n2\n50\n90", blocks=blk)))
check("dxf insert: base point lands on the insert point, scaled 2 and turned 90", np.allclose(m.vertices[0], [10, 0, 0], atol=1e-5) and np.allclose(m.vertices[1], [10, 2, 0], atol=1e-5), m.vertices.tolist())
nest = blk.replace("0\nENDBLK", "0\nINSERT\n2\nB\n10\n0\n20\n0\n30\n0\n0\nENDBLK")
m = M.load_model(W("rec.dxf", dxf("0\nINSERT\n2\nB\n10\n0\n20\n0\n30\n0", blocks=nest.replace("0\nBLOCK\n2\nB", "0\nBLOCK\n2\nB", 1))))
check("a block that inserts itself can't loop forever", len(m.vertices) >= 2)
pf = "0\nPOLYLINE\n70\n64\n71\n4\n72\n2\n" + "".join("0\nVERTEX\n70\n192\n10\n%s\n20\n%s\n30\n0\n" % p for p in [(0, 0), (1, 0), (1, 1), (0, 1)]) + \
     "0\nVERTEX\n70\n128\n71\n1\n72\n2\n73\n3\n74\n4\n0\nVERTEX\n70\n128\n71\n1\n72\n-3\n73\n4\n" + "0\nSEQEND"
m = M.load_model(W("pf.dxf", dxf(pf)))
check("dxf polyface mesh: quad + triangle", len(m.vertices) == 4 and len(m.faces) == 3, (len(m.vertices), len(m.faces)))
pm = "0\nPOLYLINE\n70\n16\n71\n3\n72\n3\n" + "".join("0\nVERTEX\n70\n64\n10\n%d\n20\n%d\n30\n%d\n" % (x, y, x * y) for y in range(3) for x in range(3)) + "0\nSEQEND"
m = M.load_model(W("pm.dxf", dxf(pm)))
check("dxf polygon mesh 3x3 -> 8 triangles", len(m.vertices) == 9 and len(m.faces) == 8)
mesh = "0\nMESH\n71\n2\n72\n0\n91\n0\n92\n4\n" + "".join("10\n%s\n20\n%s\n30\n0\n" % p for p in [(0, 0), (1, 0), (1, 1), (0, 1)]) + "93\n5\n90\n4\n90\n0\n90\n1\n90\n2\n90\n3\n94\n0\n95\n0"
m = M.load_model(W("mesh.dxf", dxf(mesh)))
check("dxf MESH entity", len(m.vertices) == 4 and len(m.faces) == 2, (len(m.vertices), len(m.faces)))
try: M.load_model(W("bin.dxf", "AutoCAD Binary DXF\r\n\x1a\x00junk")); check("binary dxf is refused", False)
except M.ModelError as e: check("binary dxf is refused with advice", "ASCII" in str(e), e)
try: M.load_model(W("e.dxf", dxf())); check("empty dxf refused", False)
except M.ModelError: check("empty dxf refused", True)
try: M.load_model(W("t.dwg", "AC1032")); check("dwg refused", False)
except M.ModelError as e: check("dwg says to save as DXF", "DXF" in str(e), e)
try: M.load_model(W("junk.dxf", "hello\nworld\nnot\ndxf")); check("junk dxf refused", False)
except M.ModelError: check("junk dxf refused", True)

# ---------------------------------------------------------------- STEP
class Step:
    def __init__(self): self.n = 0; self.lines = []
    def add(self, text):
        self.n += 1; self.lines.append("#%d=%s;" % (self.n, text)); return self.n
    def pt(self, p): return self.add("CARTESIAN_POINT('',(%s))" % ",".join(repr(float(x)) for x in p))
    def dr(self, d): return self.add("DIRECTION('',(%s))" % ",".join(repr(float(x)) for x in d))
    def ax(self, o, z=(0, 0, 1), x=(1, 0, 0)): return self.add("AXIS2_PLACEMENT_3D('',#%d,#%d,#%d)" % (self.pt(o), self.dr(z), self.dr(x)))
    def vert(self, p): return self.add("VERTEX_POINT('',#%d)" % self.pt(p))
    def line_edge(self, v1, v2, p1, p2):
        d = np.array(p2) - np.array(p1); ln = np.linalg.norm(d)
        ln_id = self.add("LINE('',#%d,#%d)" % (self.pt(p1), self.add("VECTOR('',#%d,%r)" % (self.dr(d / ln), float(ln)))))
        return self.add("EDGE_CURVE('',#%d,#%d,#%d,.T.)" % (v1, v2, ln_id))
    def oe(self, e, fwd=True): return self.add("ORIENTED_EDGE('',*,*,#%d,%s)" % (e, ".T." if fwd else ".F."))
    def loop(self, oes): return self.add("EDGE_LOOP('',(%s))" % ",".join("#%d" % o for o in oes))
    def bound(self, loop, outer=True): return self.add("%s('',#%d,.T.)" % ("FACE_OUTER_BOUND" if outer else "FACE_BOUND", loop))
    def plane(self, o=(0, 0, 0), z=(0, 0, 1), x=(1, 0, 0)): return self.add("PLANE('',#%d)" % self.ax(o, z, x))
    def face(self, bounds, surf): return self.add("ADVANCED_FACE('',(%s),#%d,.T.)" % (",".join("#%d" % b for b in bounds), surf))
    def text(self): return "ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('x'),'2;1');\nENDSEC;\nDATA;\n" + "\n".join(self.lines) + "\nENDSEC;\nEND-ISO-10303-21;\n"

def tri_area(m):
    t = m.vertices[m.faces]
    return float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2)

# a square plate (4 x 4) with a round hole (r = 1) in the middle; the plate's loop is walked clockwise on purpose
s = Step()
sq = [(-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0)]
vs = [s.vert(p) for p in sq]
es = [s.line_edge(vs[i], vs[(i + 1) % 4], sq[i], sq[(i + 1) % 4]) for i in range(4)]
outer = s.loop([s.oe(es[i]) for i in range(4)])
cv = s.vert((1, 0, 0))
circ = s.add("CIRCLE('',#%d,1.)" % s.ax((0, 0, 0)))
ce = s.add("EDGE_CURVE('',#%d,#%d,#%d,.T.)" % (cv, cv, circ))
inner = s.loop([s.oe(ce)])
face = s.face([s.bound(outer), s.bound(inner, False)], s.plane())
m = M.load_model(W("plate.step", s.text()))
check("step plate with a round hole: area = 16 - pi", abs(tri_area(m) - (16 - math.pi)) < 0.06, (tri_area(m), 16 - math.pi))
check("step edges are drawn too", len(m.lines) >= 5 and m.format == "STEP")
# the same plate with the outline walked the other way round and an edge flipped
s2 = Step()
vs = [s2.vert(p) for p in sq]
es = [s2.line_edge(vs[i], vs[(i + 1) % 4], sq[i], sq[(i + 1) % 4]) for i in range(4)]
outer = s2.loop([s2.oe(es[i], False) for i in (3, 2, 1, 0)])
s2.face([s2.bound(outer)], s2.plane())
m = M.load_model(W("plate2.step", s2.text()))
check("step reversed oriented edges give the same square", abs(tri_area(m) - 16) < 1e-6 and len(m.faces) == 2, (tri_area(m), len(m.faces)))
# a box: six faces
s3 = Step()
P = [(x, y, z) for z in (0, 3) for y in (0, 2) for x in (0, 1)]
V3 = {p: s3.vert(p) for p in P}
E = {}
def edge(a, b):
    k = (a, b)
    if k not in E: E[k] = s3.line_edge(V3[a], V3[b], a, b)
    return E[k]
def quad(pts, normal):
    oes = []
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        oes.append(s3.oe(edge(a, b), True) if (a, b) in E or (b, a) not in E else s3.oe(edge(b, a), False))
    lp = s3.loop(oes)
    s3.face([s3.bound(lp)], s3.plane(pts[0], normal, (1, 0, 0) if normal[0] == 0 else (0, 1, 0)))
quad([(0, 0, 0), (0, 2, 0), (1, 2, 0), (1, 0, 0)], (0, 0, -1)); quad([(0, 0, 3), (1, 0, 3), (1, 2, 3), (0, 2, 3)], (0, 0, 1))
quad([(0, 0, 0), (1, 0, 0), (1, 0, 3), (0, 0, 3)], (0, -1, 0)); quad([(0, 2, 0), (0, 2, 3), (1, 2, 3), (1, 2, 0)], (0, 1, 0))
quad([(0, 0, 0), (0, 0, 3), (0, 2, 3), (0, 2, 0)], (-1, 0, 0)); quad([(1, 0, 0), (1, 2, 0), (1, 2, 3), (1, 0, 3)], (1, 0, 0))
m = M.load_model(W("box.stp", s3.text()))
check("step box: 12 triangles, surface area 2(2+3+6)=22", len(m.faces) == 12 and abs(tri_area(m) - 22) < 1e-6, (len(m.faces), tri_area(m)))
check("step box: each of the 12 edges once", len(m.lines) == 12, len(m.lines))
check("step box size", np.allclose(sorted(m.size()), [1, 2, 3], atol=1e-5), m.size())
# a circle edge with the reverse sense, and a half circle
s4 = Step()
axp = s4.ax((0, 0, 0)); cc = s4.add("CIRCLE('',#%d,2.)" % axp)
va, vb = s4.vert((2, 0, 0)), s4.vert((-2, 0, 0))
e_up = s4.add("EDGE_CURVE('',#%d,#%d,#%d,.T.)" % (va, vb, cc))
e_dn = s4.add("EDGE_CURVE('',#%d,#%d,#%d,.F.)" % (va, vb, cc))
m = M.load_model(W("circ.step", s4.text()))
ys = [m.vertices[i][1] for i in range(len(m.vertices))]
check("step circle edges: one half above, one half below", max(ys) > 1.9 and min(ys) < -1.9 and len(m.lines) > 20, (max(ys), min(ys)))
# B-spline edge (a complex entity as many exporters write)
s5 = Step()
cps = [s5.pt(p) for p in [(0, 0, 0), (1, 2, 0), (2, 0, 0)]]
sp = s5.add("(BOUNDED_CURVE() B_SPLINE_CURVE(2,(%s),.UNSPECIFIED.,.F.,.F.) B_SPLINE_CURVE_WITH_KNOTS((3,3),(0.,1.),.UNSPECIFIED.) CURVE() GEOMETRIC_REPRESENTATION_ITEM() RATIONAL_B_SPLINE_CURVE((1.,1.,1.)) REPRESENTATION_ITEM(''))" % ",".join("#%d" % c for c in cps))
v1, v2 = s5.vert((0, 0, 0)), s5.vert((2, 0, 0))
s5.add("EDGE_CURVE('',#%d,#%d,#%d,.T.)" % (v1, v2, sp))
m = M.load_model(W("spl.step", s5.text()))
check("step rational b-spline edge bows up to its middle", len(m.lines) > 8 and abs(m.vertices[:, 1].max() - 1.0) < 0.02, m.vertices[:, 1].max())
s6 = Step()
sp = s6.add("B_SPLINE_CURVE_WITH_KNOTS('',2,(%s),.UNSPECIFIED.,.F.,.F.,(3,3),(0.,1.E0),.UNSPECIFIED.)" % ",".join("#%d" % s6.pt(p) for p in [(0, 0, 0), (1, 2, 0), (2, 0, 0)]))
s6.add("EDGE_CURVE('',#%d,#%d,#%d,.T.)" % (s6.vert((0, 0, 0)), s6.vert((2, 0, 0)), sp))
m = M.load_model(W("spl2.step", s6.text()))
check("step plain b-spline edge (with 1.E0 numbers)", len(m.lines) > 8 and abs(m.vertices[:, 1].max() - 1.0) < 0.02)
# triangulated face (AP242)
s7 = Step()
cl = s7.add("COORDINATES_LIST('',4,((0.,0.,0.),(1.,0.,0.),(1.,1.,0.),(0.,1.,0.)))")
s7.add("TRIANGULATED_FACE('',#%d,4,((0.,0.,1.)),$,((1,2,3),(1,3,4)))" % cl)
m = M.load_model(W("tri.step", s7.text()))
check("step triangulated face", len(m.faces) == 2 and abs(tri_area(m) - 1) < 1e-9)
try: M.load_model(W("junk.step", "not a step file")); check("junk step refused", False)
except M.ModelError: check("junk step refused", True)
s8 = Step(); s8.vert((0, 0, 0))
try: M.load_model(W("pts.step", s8.text())); check("step with nothing to draw refused", False)
except M.ModelError as e: check("step with nothing to draw says so", "nothing" in str(e) or "no shapes" in str(e), e)
# a concave L-shaped face
s9 = Step()
L = [(0, 0, 0), (3, 0, 0), (3, 1, 0), (1, 1, 0), (1, 3, 0), (0, 3, 0)]
vs = [s9.vert(p) for p in L]
es = [s9.line_edge(vs[i], vs[(i + 1) % 6], L[i], L[(i + 1) % 6]) for i in range(6)]
s9.face([s9.bound(s9.loop([s9.oe(e) for e in es]))], s9.plane())
m = M.load_model(W("L.step", s9.text()))
check("step concave face is cut into triangles of the right total area (5)", len(m.faces) == 4 and abs(tri_area(m) - 5) < 1e-6, (len(m.faces), tri_area(m)))

# ---------------------------------------------------------------- drawing with lines
m = M.load_model(D + "box.stp")
for mode in ("shaded", "wire", "points"):
    img = M.render(m, (200, 160), mode=mode, up_axis="z")
    check("renders a cad solid in " + mode, (np.asarray(img) != np.array([24, 24, 28])).any())
ml = M.load_model(D + "c.dxf")
img = np.asarray(M.render(ml, (200, 160), mode="shaded", up_axis="z"))
check("a drawing made only of lines is drawn as lines", (img != np.array([24, 24, 28])).any(axis=2).sum() > 40)
check("summary mentions lines", "lines" in ml.summary(), ml.summary())
check("lines with bad indexes are dropped", len(M.Model([(0, 0, 0), (1, 0, 0)], [], lines=[(0, 1), (0, 9), (-1, 1)]).lines) == 1)

# ---------------------------------------------------------------- viewer: kinds, drag, WASD
check("cad files open in the 3D view", all(V.kind_of("a" + e) == "model" for e in (".dxf", ".DWG", ".step", ".stp")))
root = tk.Tk(); root.geometry("900x620+0+0")
app = V.Viewer(root, D + "box.stp"); app.load(D + "box.stp")
def pump(s, cond=None):
    e = time.time() + s
    while time.time() < e:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
from toolbox_app import modelview
check("step opens in the 3D view", pump(3, lambda: isinstance(app.view, modelview.ModelView) and app.view.model is not None))
mv = app.view
check("cad model starts Z-up and is summarised", mv.zup.get() and "STEP" in mv.info.cget("text"), mv.info.cget("text"))
E = lambda x, y: type("E", (), {"x": x, "y": y, "state": 0})()
p0 = mv.pitch; mv._down(E(10, 10)); mv._move(E(10, 60)); mv._up(None)
check("dragging DOWN now tilts the other way (inverted)", mv.pitch > p0 + 0.3, (p0, mv.pitch))
y0 = mv.yaw; mv._down(E(10, 10)); mv._move(E(60, 10)); mv._up(None)
check("dragging sideways still turns the same way", mv.yaw > y0 + 0.3)
mv.reset(); pump(.2)
z0, p0 = mv.zoom, list(mv.pan)
mv.key_down("w"); pump(.3); mv.key_up("w"); pump(.2)
check("W moves in (zooms in)", mv.zoom > z0 * 1.1, (z0, mv.zoom))
check("flying stops after the key is released", not mv._held and mv._fly_job is None)
z1 = mv.zoom; mv.key_down("s"); pump(.3); mv.key_up("s"); pump(.2)
check("S moves back", mv.zoom < z1 * 0.9)
mv.reset(); pump(.1)
mv.key_down("a"); pump(.2); mv.key_up("a"); pump(.2)
check("A slides the picture right (camera left)", mv.pan[0] > 20, mv.pan)
mv.reset(); pump(.1); mv.key_down("d"); pump(.2); mv.key_up("d"); pump(.2)
check("D slides the picture left", mv.pan[0] < -20, mv.pan)
mv.reset(); pump(.1); mv.key_down("e"); pump(.2); mv.key_up("e"); pump(.2)
check("E rises (picture slides down)", mv.pan[1] > 20, mv.pan)
mv.reset(); pump(.1); mv.key_down("q"); pump(.2); mv.key_up("q"); pump(.2)
check("Q sinks", mv.pan[1] < -20, mv.pan)
mv.reset(); pump(.1); mv.key_down("d"); pump(.2); a = mv.pan[0]; mv.key_up("d"); pump(.2); n_slow = mv.pan[0]
mv.reset(); pump(.1); mv.key_down("d", shift=True); pump(.2); mv.key_up("d"); pump(.2)
check("Shift flies faster", mv.pan[0] < n_slow * 2, (n_slow, mv.pan[0]))
mv.reset(); pump(.1)
mv.key_down("a"); mv.key_down("d"); pump(.15); mv.key_up("a"); mv.key_up("d"); pump(.2)
check("A and D together cancel out (apart from the first step)", abs(mv.pan[0]) < 11, mv.pan)
# X11 auto-repeat: release + press pairs must not stop the flight
mv.reset(); pump(.1); mv.key_down("w")
for _ in range(6):
    pump(.05); mv.key_up("w"); mv.key_down("w")
check("auto-repeat release/press pairs keep it flying", mv._held.get("w", 1) is None and mv._fly_job is not None)
mv.key_up("w"); pump(.2)
mv.key_down("a"); mv._release_all(); pump(.2); check("losing focus lets go of every key", not mv._held)
# real key events reach it
mv.canvas.focus_force(); root.update()
mv.reset(); pump(.1); z0 = mv.zoom
mv.canvas.event_generate("<KeyPress>", keysym="w"); pump(.25); mv.canvas.event_generate("<KeyRelease>", keysym="w"); pump(.2)
check("a real W key press flies in", mv.zoom > z0, (z0, mv.zoom))
mv.mode.set("shaded"); mv.canvas.event_generate("<KeyPress>", keysym="m"); mv.canvas.event_generate("<KeyRelease>", keysym="m"); root.update()
check("M now cycles the drawing mode (W is for flying)", mv.mode.get() == "wire", mv.mode.get())
app.load(D + "t.dwg"); check("a dwg shows the save-as-DXF advice in the window", pump(3, lambda: isinstance(app.view, modelview.ModelView) and "DXF" in app.view.error), getattr(app.view, "error", ""))
app.close_view(); root.destroy()
print("FAILS:", bad); sys.exit(1 if bad else 0)
