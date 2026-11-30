import os, sys, tempfile, types
os.environ["HOME"]=tempfile.mkdtemp(); sys.path.insert(0,"/home/claude/stage/toolbox")
from toolbox_app import system
bad=[]
def chk(n,x,info=""):
    print(("ok   " if x else "FAIL ")+n+(" "+str(info) if info and not x else ""))
    if not x: bad.append(n)
# a tiny fake registry
store={}
class K:
    def __init__(s,p): s.p=p
    def __enter__(s): return s
    def __exit__(s,*a): return False
fw=types.ModuleType("winreg")
fw.HKEY_CURRENT_USER=1; fw.REG_SZ=1; fw.REG_BINARY=3; fw.KEY_SET_VALUE=2
def OpenKey(h,p,r=0,a=0):
    if not any(k[0]==p for k in store) and not any(True for _ in []): 
        if not any(k[0]==p for k in store): raise OSError("nokey")
    return K(p)
def CreateKey(h,p): return K(p)
def QueryValueEx(k,n):
    if (k.p,n) not in store: raise OSError("noval")
    return store[(k.p,n)],0
def SetValueEx(k,n,r,t,v): store[(k.p,n)]=v
def DeleteValue(k,n):
    if (k.p,n) not in store: raise OSError("noval")
    del store[(k.p,n)]
fw.OpenKey,fw.CreateKey,fw.QueryValueEx,fw.SetValueEx,fw.DeleteValue=OpenKey,CreateKey,QueryValueEx,SetValueEx,DeleteValue
sys.modules["winreg"]=fw
system.IS_WIN=True
chk("starts off", not system.get_autostart())
system.set_autostart(True)
chk("on: registered and approved", system.get_autostart() and store[(system.APPROVED_KEY,system.RUN_NAME)][0]==2)
# Windows' Startup apps switch turned off (Task Manager writes an odd first byte)
store[(system.APPROVED_KEY,system.RUN_NAME)]=bytes([3])+bytes(11)
chk("disabled in Windows: reported OFF (not a false 'on')", not system.get_autostart() and system.autostart_registered() and system.autostart_blocked())
system.refresh_autostart()
chk("refresh keeps a person's choice (still off)", not system.get_autostart())
system.set_autostart(True)
chk("switching on in Toolbox clears the block", system.get_autostart())
system.set_autostart(False)
chk("off: both entries gone", not system.get_autostart() and not store)
system.set_autostart(False)
chk("off twice is harmless", not store)
print("FAILED:",bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
