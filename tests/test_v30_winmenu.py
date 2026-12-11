import sys
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import winintegration as wi
class K:
    def __init__(s, reg, path): s.reg, s.path = reg, path
    def __enter__(s): return s
    def __exit__(s, *a): return False
class FakeReg:
    HKEY_CURRENT_USER = 1; REG_SZ = 1
    def __init__(s): s.keys = {}
    def _norm(s, p): return p.rstrip("\\").lower()
    def CreateKey(s, root, path):
        parts = path.split("\\")
        for i in range(1, len(parts) + 1): s.keys.setdefault(s._norm("\\".join(parts[:i])), {})
        return K(s, s._norm(path))
    def OpenKey(s, root, path, *a):
        if s._norm(path) not in s.keys: raise OSError("no key")
        return K(s, s._norm(path))
    def SetValueEx(s, k, name, _r, _t, value): s.keys[k.path][name] = value
    def QueryValueEx(s, k, name):
        if name not in s.keys[k.path]: raise OSError("no value")
        return s.keys[k.path][name], 1
    def EnumKey(s, k, i):
        pre = k.path + "\\"
        subs = sorted({p[len(pre):].split("\\")[0] for p in s.keys if p.startswith(pre)})
        if i >= len(subs): raise OSError
        return subs[i]
    def DeleteKey(s, root, path):
        p = s._norm(path)
        if any(q.startswith(p + "\\") for q in s.keys): raise OSError("has subkeys")
        s.keys.pop(p, None)
w = FakeReg(); calls = []
assert wi.classic_menu_state(w) is False
assert wi.set_classic_menu(True, w, lambda: calls.append(1)) is True
assert w.keys[wi.CLASSIC_SUB.lower()][""] == "" and w.keys[wi.CLASSIC_SUB2.lower()][""] == ""   # both keys (the Nov 2026 update needs the second)
w.keys.pop(wi.CLASSIC_SUB2.lower()); assert wi.classic_menu_state(w) is False   # only the old key: not enough any more
assert wi.set_classic_menu(True, w, lambda: None) is True
assert wi.set_classic_menu(False, w, lambda: calls.append(1)) is False
assert wi.CLASSIC_KEY.lower() not in w.keys and wi.CLASSIC_KEY2.lower() not in w.keys and len(calls) == 2
assert wi.is_windows_11(22621) and not wi.is_windows_11(19045)
ran = []; wi.restart_explorer(lambda *a, **k: ran.append(a)); assert "explorer" in ran[0][0]
print("ok")
