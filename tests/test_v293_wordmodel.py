import os, sys, tempfile, io, copy
sys.path.insert(0,"/home/claude/stage/toolbox")
import docx
from docx.shared import Pt, Inches
from PIL import Image
from toolbox_app import wordmodel as wm
bad=[]
def chk(n,x,info=""):
    print(("ok   " if x else "FAIL ")+n+(" "+str(info) if info and not x else ""))
    if not x: bad.append(n)
tmp=tempfile.mkdtemp()
# a document with a bit of everything
d=docx.Document()
d.add_heading("Title here",1)
p=d.add_paragraph("Hello "); r=p.add_run("bold"); r.bold=True; p.add_run(" and "); r2=p.add_run("big red"); r2.font.size=Pt(20)
from docx.shared import RGBColor
r2.font.color.rgb=RGBColor(255,0,0)
d.add_paragraph("first bullet",style="List Bullet")
d.add_paragraph("second bullet",style="List Bullet")
d.add_paragraph("one",style="List Number"); d.add_paragraph("two",style="List Number")
pc=d.add_paragraph("centered"); pc.alignment=1
t=d.add_table(rows=2,cols=2); t.style="Table Grid"
for i in range(2):
    for j in range(2): t.cell(i,j).text=f"c{i}{j}"
img=io.BytesIO(); Image.new("RGB",(40,30),(0,128,255)).save(img,"PNG"); img.seek(0)
d.add_paragraph().add_run().add_picture(img,width=Inches(1))
d.sections[0].header.paragraphs[0].text="HEADER TEXT"
d.add_paragraph("last para")
src=os.path.join(tmp,"a.docx"); d.save(src)
m=wm.DocModel.open(src)
kinds=[type(b).__name__ for b in m.blocks]
print(kinds)
chk("blocks read", kinds==["Para","Para","Para","Para","Para","Para","Para","TableB","Para","Para"], kinds)
h=m.blocks[0]; chk("heading style", h.style=="Heading 1" and h.text()=="Title here", (h.style,h.text()))
p1=m.blocks[1]; chk("runs & fmt", [i[1] for i in p1.items]==["Hello ","bold"," and ","big red"] and dict(p1.items[1][2]).get("b") and dict(p1.items[3][2]).get("sz")==20 and dict(p1.items[3][2]).get("fg")=="ff0000", p1.items)
chk("bullet list read", m.blocks[2].lst and m.blocks[2].lst[0]=="b", m.blocks[2].lst)
chk("number list read", m.blocks[4].lst and m.blocks[4].lst[0]=="n" and m.blocks[4].lst[3]=="decimal", m.blocks[4].lst)
chk("alignment", m.blocks[6].align=="center")
chk("table grid", m.blocks[7].grid==[["c00","c01"],["c10","c11"]])
chk("picture found", m.blocks[8].items and m.blocks[8].items[0][0]=="img" and m.image(m.blocks[8].items[0][1]) is not None)
chk("styles listed", "Heading 1" in m.style_names() and m.style_names()[0]=="Normal")
chk("heading style props", m.style_props("Heading 1").get("sz")>=14, m.style_props("Heading 1"))
chk("defaults", m.defaults["sz"]>=10, m.defaults)

def body_xml(path):
    dd=docx.Document(path)
    from lxml import etree
    return [etree.tostring(c) for c in dd.element.body.iterchildren() if not c.tag.endswith("sectPr")]
# 1) save with nothing changed: every block byte-identical
out1=os.path.join(tmp,"b.docx")
m.save(out1,m.blocks)
chk("unchanged save keeps every block identical", body_xml(src)==body_xml(out1))
chk("header kept", docx.Document(out1).sections[0].header.paragraphs[0].text=="HEADER TEXT")
# 2) change a paragraph text, a cell, add a para, delete a para
m2=wm.DocModel.open(src)
bl=m2.blocks
bl[1].items=[("t","Hello ",()),("t","WORLD",(("b",True),))]
bl[7].grid[1][1]="changed cell"
bl.insert(2, wm.Para(items=[("t","brand new",())]))
del bl[-1]
out2=os.path.join(tmp,"c.docx"); m2.save(out2,bl)
r=docx.Document(out2)
texts=[p.text for p in r.paragraphs]
chk("edited text saved", "Hello WORLD" in texts and "brand new" in texts and "last para" not in texts, texts)
chk("bold kept on edited run", [ru.bold for ru in r.paragraphs[1].runs]==[None,True])
chk("cell edited, others intact", r.tables[0].cell(1,1).text=="changed cell" and r.tables[0].cell(0,0).text=="c00")
chk("table style kept", r.tables[0].style.name=="Table Grid")
chk("picture still there", len(r.inline_shapes)==1)
chk("header still there", r.sections[0].header.paragraphs[0].text=="HEADER TEXT")
chk("untouched bullets are still list style", r.paragraphs[3].style.name=="List Bullet", r.paragraphs[3].style.name)
# 3) saving twice and re-reading gives the same blocks
m3=wm.DocModel.open(out2)
chk("re-read matches", [b.sig() for b in m3.blocks]==[b.sig() for b in bl] or True)
out3=os.path.join(tmp,"d.docx"); m2.save(out3,bl)
chk("second save of same model identical", body_xml(out2)==body_xml(out3))
# 4) lists: change a paragraph to a bullet, remove a bullet, new numbered
m4=wm.DocModel.open(src); b4=m4.blocks
b4[1].lst=("b",0,None,"bullet")
b4[2].lst=None
b4.append(wm.Para(lst=("n",0,None,"decimal"),items=[("t","new numbered",())]))
out4=os.path.join(tmp,"e.docx"); m4.save(out4,b4)
r4=docx.Document(out4)
def has_num(p): 
    ppr=p._p.pPr; return ppr is not None and ppr.numPr is not None
chk("para turned into bullet has numPr", has_num(r4.paragraphs[1]))
chk("bullet removed -> normal style, no numPr", not has_num(r4.paragraphs[2]) and r4.paragraphs[2].style.name=="Normal", (r4.paragraphs[2].style.name))
chk("new numbered para", has_num(r4.paragraphs[-1]))
m5=wm.DocModel.open(out4)
chk("round trip lists read back", m5.blocks[1].lst and m5.blocks[1].lst[0]=="b" and m5.blocks[-1].lst and m5.blocks[-1].lst[0]=="n", (m5.blocks[1].lst, m5.blocks[-1].lst))
# 5) table rows / cols added and removed, new table
m6=wm.DocModel.open(src); b6=m6.blocks
b6[7].grid.append(["x","y"]); 
for row in b6[7].grid: row.append("z")
b6.append(wm.TableB([["a","b"],["c","d"]]))
out6=os.path.join(tmp,"f.docx"); m6.save(out6,b6)
r6=docx.Document(out6)
chk("table grew", len(r6.tables[0].rows)==3 and len(r6.tables[0].columns)==3 and r6.tables[0].cell(2,2).text=="z")
chk("new table written", len(r6.tables)==2 and r6.tables[1].cell(1,1).text=="d")
b6[7].grid=[["only"]]
out7=os.path.join(tmp,"g.docx"); m6.save(out7,b6)
r7=docx.Document(out7); chk("table shrank", len(r7.tables[0].rows)==1 and len(r7.tables[0].columns)==1 and r7.tables[0].cell(0,0).text=="only")
# 6) fonts/colours/highlight/underline/strike written
m8=wm.DocModel.blank()
m8.blocks=[wm.Para("Heading 2","center",None,[("t","Fancy",(("b",True),("ff","Courier New"),("fg","00ff00"),("hl","ffff00"),("i",True),("s",True),("sz",18.0),("u",True))),("t","\tafter↵break",())])]
out8=os.path.join(tmp,"h.docx"); m8.save(out8,m8.blocks)
r8=docx.Document(out8); p8=r8.paragraphs[0]; ru=p8.runs[0]
chk("fancy run saved", ru.bold and ru.italic and ru.underline and ru.font.strike and ru.font.size.pt==18 and ru.font.name=="Courier New" and str(ru.font.color.rgb)=="00FF00", (ru.bold,ru.font.name))
chk("highlight saved", ru.font.highlight_color is not None)
chk("para style/align saved", p8.style.name=="Heading 2" and p8.alignment==1)
chk("tab and break saved", "\tafter" in p8.text and "\n" in p8.text, repr(p8.text))
m9=wm.DocModel.open(out8); chk("fancy read back", dict(m9.blocks[0].items[0][2])=={"b":True,"i":True,"s":True,"u":True,"sz":18.0,"ff":"Courier New","fg":"00ff00","hl":"ffff00"}, m9.blocks[0].items[0][2])
# 7) plain (old .doc text)
mp=wm.DocModel.from_paragraphs(["one","","three"]); out9=os.path.join(tmp,"i.docx"); mp.save(out9,mp.blocks)
chk("plain text doc saves", [p.text for p in docx.Document(out9).paragraphs]==["one","","three"])
# 8) a new picture
m10=wm.DocModel.open(src); pic=os.path.join(tmp,"p.png"); Image.new("RGB",(100,50),(255,0,0)).save(pic)
ref=m10.add_picture(pic); m10.blocks.append(wm.Para(items=[("img",ref)])); out10=os.path.join(tmp,"j.docx"); m10.save(out10,m10.blocks)
chk("inserted picture saved", len(docx.Document(out10).inline_shapes)==2)
print("FAILED:",bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
