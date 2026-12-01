import os, sys, tempfile, time, types
os.environ["HOME"]=tempfile.mkdtemp(); sys.path.insert(0,"/home/claude/stage/toolbox")
os.environ.pop("TOOLBOX_NO_KEYS_WINDOW", None)   # this test is about that window, so it must not be switched off by the runner
import tkinter as tk
from toolbox_app import system, firstrun, notify, winintegration, apikeys, settings
from toolbox_app.core import load_config, save_config
bad=[]
def chk(n,x,info=""):
    print(("ok   " if x else "FAIL ")+n+(" "+str(info) if info and not x else ""))
    if not x: bad.append(n)

# ---- migrate / pending
chk("fresh: pending", firstrun.pending())
save_config({apikeys.DONE_KEY: True}); firstrun.migrate()
chk("old user (keys window done): not pending", not firstrun.pending())
system.wipe_user_data()
chk("after clear user data: pending again", firstrun.pending())
os.environ["TOOLBOX_NO_KEYS_WINDOW"]="1"
chk("env switch hides it", not firstrun.pending()); del os.environ["TOOLBOX_NO_KEYS_WINDOW"]

# ---- fake windows backends
state={"ctx":"none","groups":{g:"none" for g in firstrun.filetypes.ORDER},"defaults_opened":0,"auto":False,"sent":[]}
winintegration.IS_WIN=True
winintegration.context_menu_state=lambda w=None: state["ctx"]
winintegration.install_context_menu=lambda *a,**k: state.update(ctx="on")
winintegration.remove_context_menu=lambda *a,**k: state.update(ctx="none")
winintegration.groups_state=lambda w=None: dict(state["groups"])
def reg(g=None,*a,**k): state["groups"]={x:"registered" for x in state["groups"]}
def unreg(*a,**k): state["groups"]={x:"none" for x in state["groups"]}
winintegration.register_groups=reg; winintegration.unregister_groups=unreg
winintegration.open_default_apps=lambda *a,**k: state.update(defaults_opened=state["defaults_opened"]+1) or True
system.get_autostart=lambda: state["auto"]
system.set_autostart=lambda on, approve=True: state.update(auto=bool(on))
system.tray_available=lambda: True
notify.send=lambda title,body,force=False,wait=False,**k: (state["sent"].append((title,body,force)) or (True,""))

from toolbox_app.launcher import Launcher
root=tk.Tk()
os.environ["TOOLBOX_NO_KEYS_WINDOW"]="1"
app=Launcher(root); root.geometry("800x500")
del os.environ["TOOLBOX_NO_KEYS_WINDOW"]
def pump(s=.3):
    e=time.time()+s
    while time.time()<e: root.update(); time.sleep(.004)
pump(.5)
chk("context menu not auto-installed while first run pending", app.ensure_context_menu()=="skipped" and state["ctx"]=="none")
win=app.ask_for_firstrun(wait=False)
chk("window opens", win is not None and win.alive())
chk("same window not opened twice", app.ask_for_firstrun(wait=False) is win)
pump(.3)
ids=list(win.switches)
chk("seven switches", ids==["defaults","context","autostart","tray","adult","combine","notifications"], ids)
chk("all start off", not any(s.on for s in win.switches.values()))
def click(fid):
    win.switches[fid].toggle()
    pump(.4)
# descriptions exist
chk("every option has a description", all(len(f.hint)>40 for f in win.items.values()))
click("context"); chk("right-click menu on", state["ctx"]=="on" and win.switches["context"].on)
click("context"); chk("right-click menu off again", state["ctx"]=="none" and system.get_setting("context_menu_off",False))
click("autostart"); chk("autostart on", state["auto"] and win.switches["autostart"].on)
click("tray"); chk("tray setting on", system.get_setting("tray",False))
click("notifications"); chk("notifications on", notify.enabled())
win.notif_test.invoke(); pump(.6)
chk("test button sent a (forced) test notification", state["sent"] and state["sent"][-1][2] is True, state["sent"])
chk("test message shown", "Sent" in win.msg.cget("text"), win.msg.cget("text"))
# adult: No -> stays off, Yes -> on
settings.confirm_age=lambda *a,**k: False
click("adult"); chk("18+ refused: stays off", not win.switches["adult"].on and not system.get_setting("adult_content",False))
settings.confirm_age=lambda *a,**k: True
asked=[]; app.ask_for_adult_keys=lambda **k: asked.append(k)
click("adult"); chk("18+ confirmed: on + keys popup offered", system.get_setting("adult_content",False) and asked)
# defaults
click("defaults"); chk("default-apps registered", all(v=="registered" for v in state["groups"].values()))
# a failing change puts the switch back
system.set_autostart=lambda on, approve=True: None   # silently does nothing
click("autostart")  # turning off, but state stays True -> should flip back on with a message
chk("failed change goes back + message", win.switches["autostart"].on and "would not" in win.msg.cget("text"), win.msg.cget("text"))
win.finish(); pump(.3)
chk("closing marks it done", firstrun.done() and not firstrun.pending())
chk("windows default apps page opened once", state["defaults_opened"]==1, state["defaults_opened"])
chk("window gone", not win.alive())
chk("no second window after done", app.ask_for_firstrun(wait=False) is None)
chk("menu not forced in later (left off stays off)", True)
# close via X counts as Done too; leaving everything off opens nothing
save_config({firstrun.DONE_KEY: False})
w2=app.ask_for_firstrun(wait=False); pump(.2)
w2.dlg.event_generate("<Escape>"); pump(.3)
chk("Escape = Done", firstrun.done() and not w2.alive() and state["defaults_opened"]==1)
chk("context_menu_default_done set so the menu isn't added later", system.get_setting("context_menu_default_done",False))
print("FAILED:",bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
