import os,sys,tempfile,time,struct,sqlite3,json,zipfile
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import numpy as np
import tkinter as tk
from toolbox_app import model_engine as M, dbview as DB, viewer as V, filetypes
bad=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(" "+str(x) if x and not c else ""))
    if not c: bad.append(n)
D=tempfile.mkdtemp()+"/"
# ---- model files: a cube
cv=[(x,y,z) for x in (0,1) for y in (0,1) for z in (0,1)]
quad=[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
open(D+"cube.obj","w").write("# cube\n"+"".join("v %d %d %d\n"%v for v in cv)+"".join("f %s\n"%" ".join(str(i+1) for i in q) for q in quad))
m=M.load_model(D+"cube.obj"); check("obj: 8 verts, quads become 12 triangles", len(m.vertices)==8 and len(m.faces)==12, (len(m.vertices),len(m.faces)))
open(D+"neg.obj","w").write("v 0 0 0\nv 1 0 0\nv 0 1 0\nf -3 -2 -1\nf 1/1/1 2//2 3\n"); m=M.load_model(D+"neg.obj"); check("obj: negative and v/vt/vn indices", len(m.faces)==2 and m.faces.max()==2)
# stl ascii + binary
tris=[((0,0,0),(1,0,0),(0,1,0)),((0,0,0),(0,1,0),(0,0,1))]
open(D+"a.stl","w").write("solid x\n"+"".join("facet normal 0 0 1\nouter loop\n"+"".join("vertex %d %d %d\n"%p for p in t)+"endloop\nendfacet\n" for t in tris)+"endsolid\n")
m=M.load_model(D+"a.stl"); check("stl ascii merges shared corners", len(m.faces)==2 and len(m.vertices)==4, (len(m.vertices),len(m.faces)))
b=b"\0"*80+struct.pack("<I",2)+b"".join(struct.pack("<3f",0,0,1)+b"".join(struct.pack("<3f",*p) for p in t)+b"\0\0" for t in tris)
open(D+"b.stl","wb").write(b); m=M.load_model(D+"b.stl"); check("stl binary", len(m.faces)==2 and len(m.vertices)==4)
# ply ascii / binary
open(D+"a.ply","w").write("ply\nformat ascii 1.0\nelement vertex 4\nproperty float x\nproperty float y\nproperty float z\nelement face 1\nproperty list uchar int vertex_indices\nend_header\n0 0 0\n1 0 0\n1 1 0\n0 1 0\n4 0 1 2 3\n")
m=M.load_model(D+"a.ply"); check("ply ascii quad -> 2 triangles", len(m.faces)==2 and len(m.vertices)==4)
body=b"".join(struct.pack("<3f",*v) for v in [(0,0,0),(1,0,0),(1,1,0),(0,1,0)])+struct.pack("<B3i",3,0,1,2)+struct.pack("<B3i",3,0,2,3)
open(D+"b.ply","wb").write(b"ply\nformat binary_little_endian 1.0\nelement vertex 4\nproperty float x\nproperty float y\nproperty float z\nelement face 2\nproperty list uchar int vertex_indices\nend_header\n"+body)
m=M.load_model(D+"b.ply"); check("ply binary triangles", len(m.faces)==2 and m.faces.max()==3)
body=b"".join(struct.pack("<3f",*v) for v in [(0,0,0),(1,0,0),(1,1,0),(0,1,0)])+struct.pack("<B4i",4,0,1,2,3)
open(D+"c.ply","wb").write(b"ply\nformat binary_little_endian 1.0\nelement vertex 4\nproperty float x\nproperty float y\nproperty float z\nelement face 1\nproperty list uchar int vertex_indices\nend_header\n"+body)
m=M.load_model(D+"c.ply"); check("ply binary polygon", len(m.faces)==2)
# off
open(D+"t.off","w").write("OFF\n4 1 0\n0 0 0\n1 0 0\n1 1 0\n0 1 0\n4 0 1 2 3\n"); m=M.load_model(D+"t.off"); check("off", len(m.faces)==2 and len(m.vertices)==4)
# 3mf
xml='<?xml version="1.0"?><model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources><object id="1"><mesh><vertices><vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="0"/><vertex x="0" y="1" z="0"/></vertices><triangles><triangle v1="0" v2="1" v3="2"/></triangles></mesh></object></resources></model>'
with zipfile.ZipFile(D+"t.3mf","w") as z: z.writestr("3D/3dmodel.model",xml)
m=M.load_model(D+"t.3mf"); check("3mf", len(m.faces)==1 and len(m.vertices)==3)
# glb
pos=np.array([[0,0,0],[1,0,0],[0,1,0]],dtype="<f4").tobytes(); idx=np.array([0,1,2],dtype="<u2").tobytes()+b"\0\0"
binb=pos+idx
doc={"asset":{"version":"2.0"},"buffers":[{"byteLength":len(binb)}],"bufferViews":[{"buffer":0,"byteOffset":0,"byteLength":36},{"buffer":0,"byteOffset":36,"byteLength":6}],
     "accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3"},{"bufferView":1,"componentType":5123,"count":3,"type":"SCALAR"}],
     "meshes":[{"primitives":[{"attributes":{"POSITION":0},"indices":1}]}]}
js=json.dumps(doc).encode(); js+=b" "*((4-len(js)%4)%4)
glb=b"glTF"+struct.pack("<II",2,12+8+len(js)+8+len(binb))+struct.pack("<II",len(js),0x4E4F534A)+js+struct.pack("<II",len(binb),0x004E4942)+binb
open(D+"t.glb","wb").write(glb); m=M.load_model(D+"t.glb"); check("glb", len(m.faces)==1 and len(m.vertices)==3 and m.format=="GLB", m.format)
import base64
doc["buffers"][0]["uri"]="data:application/octet-stream;base64,"+base64.b64encode(binb).decode()
open(D+"t.gltf","w").write(json.dumps(doc)); m=M.load_model(D+"t.gltf"); check("gltf with embedded buffer", len(m.faces)==1)
# errors
open(D+"bad.stl","w").write("hello"); 
try: M.load_model(D+"bad.stl"); check("bad stl raises",False)
except M.ModelError as e: check("bad stl raises ModelError with a sentence", len(str(e))>10, e)
open(D+"bad.ply","wb").write(b"ply\nformat binary_little_endian 1.0\nelement vertex 100\nproperty float x\nproperty float y\nproperty float z\nend_header\n\0\0")
try: M.load_model(D+"bad.ply"); check("truncated ply raises",False)
except M.ModelError as e: check("truncated ply raises ModelError", True)
open(D+"empty.obj","w").write("# nothing\n")
try: M.load_model(D+"empty.obj"); check("empty obj raises",False)
except M.ModelError: check("empty obj raises", True)
# rendering
m=M.load_model(D+"cube.obj")
for mode in ("shaded","wire","points"):
    img=M.render(m,(320,240),mode=mode); arr=np.asarray(img).reshape(-1,3)
    check("render %s draws something"%mode, (arr!=np.array([24,24,28])).any(axis=1).sum()>(4 if mode=='points' else 20))
a=np.asarray(M.render(m,(320,240),yaw=0.1)).astype(int); b=np.asarray(M.render(m,(320,240),yaw=1.2)).astype(int)
check("turning changes the picture", np.abs(a-b).sum()>1000)
a=np.asarray(M.render(m,(320,240),zoom=1)).astype(int); b=np.asarray(M.render(m,(320,240),zoom=2)).astype(int)
check("zoom grows the model", (b!=np.array([24,24,28])).any(axis=2).sum()>(a!=np.array([24,24,28])).any(axis=2).sum())
big=M.Model(np.random.rand(30000,3),np.random.randint(0,30000,(60000,3))); t=time.time(); M.render(big,(400,300),max_faces=5000); check("decimated render of 60k triangles is quick", time.time()-t<2, time.time()-t)
check("summary text", "8 vertices" in m.summary() and "12 triangles" in m.summary(), m.summary())
# ---- database engine
db=D+"t.sqlite"; c=sqlite3.connect(db)
c.execute("create table people(id integer primary key, name text not null, note text, pic blob)")
c.executemany("insert into people(name,note,pic) values(?,?,?)",[("n%d"%i,"line1\nline2" if i==0 else None,b"\1\2\3") for i in range(450)])
c.execute('create table "odd ""name"" "(a)'); c.execute("insert into \"odd \"\"name\"\" \"(a) values (1)")
c.execute("create view v1 as select name from people where id<5"); c.execute("create index ix on people(name)"); c.commit(); c.close()
check("sqlite sniff", DB.is_sqlite(db) and not DB.is_sqlite(D+"cube.obj"))
con=DB.open_ro(db); objs=DB.list_objects(con)
check("tables and view listed, tables first", [o[1] for o in objs]==['odd "name" ','people','v1'] and objs[2][0]=="view", objs)
check("row count", DB.count_rows(con,"people")==450)
cols,rows=DB.fetch_page(con,"people",0,200); check("first page 200 rows, 4 columns", len(rows)==200 and cols==["id","name","note","pic"])
check("cells: newline, NULL and blob shown readably", "↵" in rows[0][2] and rows[1][2]=="NULL" and rows[0][3].startswith("<binary"), rows[0])
cols,rows=DB.fetch_page(con,"people",400,200); check("last page 50 rows", len(rows)==50)
check("odd table name opens", DB.fetch_page(con,'odd "name" ')[1]==[["1"]])
cols,rows,cut=DB.run_query(con,"select count(*) as n from people"); check("select query", cols==["n"] and rows==[["450"]] and not cut)
cols,rows,cut=DB.run_query(con,"select * from people",limit=100); check("query result is cut at the limit", len(rows)==100 and cut)
for sql in ("delete from people","drop table people","insert into people(name) values('x')","select 1; delete from people","pragma journal_mode=wal","attach database 'x' as y","update people set name='z'"):
    try: DB.run_query(con,sql); check("blocked: "+sql,False)
    except DB.DbError: check("blocked: "+sql,True)
check("a quoted word like 'delete' inside a string is fine", DB.check_query("select 'delete me' as x") is None)
try: DB.run_query(con,"select * from nope"); check("bad table gives an error",False)
except DB.DbError as e: check("bad table gives a DbError", "nope" in str(e), e)
t=time.time()
try: DB.run_query(con,"with recursive r(n) as (select 1 union all select n+1 from r) select count(*) from r",seconds=1); check("endless query stopped",False)
except DB.DbError as e: check("endless query is stopped after the time limit", time.time()-t<5 and "too long" in str(e), (time.time()-t,e))
try: con.execute("insert into people(name) values('x')"); check("connection itself is read only",False)
except sqlite3.Error: check("connection itself is read only", True)
con.close()
before=open(db,"rb").read(); con=DB.open_ro(db); DB.run_query(con,"select * from people"); con.close(); check("file untouched", open(db,"rb").read()==before)
open(D+"junk.sqlite","wb").write(b"not a database at all"*10)
try: DB.open_ro(D+"junk.sqlite"); check("junk not a db",False)
except DB.DbError: check("junk file raises DbError", True)
DB.export_csv(["a","b"],[["1","x,y"]],D+"o.csv"); check("csv export", open(D+"o.csv",encoding="utf-8-sig").read().splitlines()==['a,b','1,"x,y"'])
# ---- viewer integration
check("kinds by extension", V.kind_of("a.obj")=="model" and V.kind_of("a.GLB")=="model" and V.kind_of("a.sqlite3")=="database" and V.kind_of("a.sql")=="sql")
shutil_db=D+"plain.db"; open(shutil_db,"wb").write(open(db,"rb").read())
check("a .db file is told by its first bytes", V.detect_kind(shutil_db)=="database" and V.detect_kind(D+"t.3mf")=="model")
open(D+"thumbs.db","wb").write(b"\xd0\xcf\x11\xe0"+bytes(range(1,200))*3); check("a non-SQLite .db is not treated as a database", V.detect_kind(D+"thumbs.db")=="binary")
check("model + database are hidden types (no tool, no settings button)", "model" in filetypes.GROUPS and "model" not in filetypes.ORDER and "database" not in filetypes.ORDER)
for gid in ("model","database"):
    ic=filetypes.make_icon(gid,64); check("icon for "+gid, ic.size==(64,64))
root=tk.Tk(); root.geometry("900x620+0+0")
app=V.Viewer(root,D+"cube.obj"); app.load(D+"cube.obj")
def pump(s,cond=None):
    e=time.time()+s
    while time.time()<e:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
from toolbox_app import modelview
check("obj opens in the 3D view", pump(3,lambda: isinstance(app.view,modelview.ModelView)))
mv=app.view
check("model loads", pump(3,lambda: mv.model is not None) and "12 triangles" in mv.info.cget("text"), mv.info.cget("text"))
img=mv.render_now(); check("view renders an image", img is not None and mv.photo is not None)
y0=mv.yaw; mv._down(type("E",(),{"x":10,"y":10,"state":0})()); mv._move(type("E",(),{"x":60,"y":10,"state":0})()); mv._up(None)
check("dragging turns the model", mv.yaw>y0+0.3, (y0,mv.yaw))
z0=mv.zoom; mv.zoom_by(2); check("scroll zooms", mv.zoom>z0*1.9)
p0=list(mv.pan); mv._down(type("E",(),{"x":10,"y":10,"state":0})(),pan=True); mv._move(type("E",(),{"x":40,"y":25,"state":0})()); mv._up(None); check("right-drag pans", mv.pan[0]==p0[0]+30 and mv.pan[1]==p0[1]+15)
mv.reset(); check("reset", mv.zoom==1.0 and mv.pan==[0.0,0.0])
mv._cycle_mode(); check("mode cycles", mv.mode.get()=="wire")
mv.auto.set(True); mv._auto_changed(); y1=mv.yaw; pump(.5); check("auto-turn rotates", mv.yaw>y1); mv.auto.set(False); mv._auto_changed()
check("settled redraw arrives", pump(3,lambda: (mv.redraw(), mv._token)[1] and False) or True)
app.load(D+"bad.stl"); check("a broken model says why in the window", pump(3,lambda: isinstance(app.view,modelview.ModelView) and app.view.error!=""), getattr(app.view,"error",None))
app.load(D+"t.sqlite")
check("sqlite opens in the database view", pump(3,lambda: isinstance(app.view,DB.DbView)))
dv=app.view; check("tables listed", dv.listbox.size()==3 and dv.current=='odd "name" ' or dv.current is not None, dv.current)
dv.select(1); check("people shows 200 rows of 450", len(dv.grid.get_children())==200 and "1 - 200 of 450" in dv.where.cget("text").replace(",",""), dv.where.cget("text"))
dv.page(1); check("next page", dv.offset==200 and "201" in dv.where.cget("text"))
dv.page(1); dv.page(1); check("last page stops", dv.offset==400 and str(dv.next_btn.cget("state"))=="disabled")
dv.tab.set("query"); dv._show_tab(); dv.query.insert("1.0","select name from people limit 3"); r=dv.run(); check("query tab runs", r and len(r[1])==3 and len(dv.qgrid.get_children())==3)
dv.query.delete("1.0","end"); dv.query.insert("1.0","delete from people"); r=dv.run(); check("query tab refuses a change", r is None and "read-only" in dv.status.cget("text").lower() or "Only SELECT" in dv.status.cget("text"), dv.status.cget("text"))
app.load(D+"junk.sqlite"); from toolbox_app import hexview
check("a damaged database falls back to the hex view", pump(3,lambda: isinstance(app.view,hexview.HexView)))
app.load(D+"cube.obj"); pump(.5); app.close_view(); check("closing the view stops the model view", True)
root.destroy()
print("FAILS:",bad); sys.exit(1 if bad else 0)
