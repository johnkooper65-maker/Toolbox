"""List candidate UI strings in files new or changed since v30.1 that have no nl translation."""
import ast, os, sys, filecmp, re
NEW = "/home/claude/stage/toolbox/toolbox_app"
OLD = "/mnt/user-data/outputs/v30.1/toolbox v30.1/toolbox_app"
sys.path.insert(0, "/home/claude/stage/toolbox")
have = ast.literal_eval(open(NEW + "/locales/nl.py", encoding="utf-8").read().split("STRINGS = ", 1)[1])
KW = {"text", "label", "title", "message", "placeholder", "description", "tip", "hint", "detail", "prompt", "heading"}
CALLS = {"showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askquestion", "askretrycancel", "add_command",
         "add_checkbutton", "add_radiobutton", "add", "insert", "heading", "title"}
def ok(s):
    return (len(s) >= 2 and re.search(r"[A-Za-z]{2}", s) and "\n\n\n" not in s and not s.startswith(("http", "#", "<", "/", "."))
            and not re.fullmatch(r"[\w./\\-]+\.\w{1,5}", s) and not re.fullmatch(r"[a-z_]+", s) and not s.startswith("toolbox_app")
            and "{" not in s or "{}" in s)
def strings(path):
    out = {}
    tree = ast.parse(open(path, encoding="utf-8").read())
    def add(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.setdefault(node.value, node.lineno)
        elif isinstance(node, ast.JoinedStr):
            t = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
            out.setdefault(t, node.lineno)
        elif isinstance(node, (ast.Tuple, ast.List)):
            for e in node.elts: add(e)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            add(node.left); add(node.right)
        elif isinstance(node, ast.IfExp):
            add(node.body); add(node.orelse)
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            for kw in n.keywords:
                if kw.arg in KW: add(kw.value)
            if name in CALLS or name in ("Label", "Button", "Checkbutton", "Radiobutton", "LabelFrame", "Toplevel", "tool_title", "section", "note", "t"):
                for a in n.args[:3]: add(a)
    return out
res = {}
for dp, dn, fn in os.walk(NEW):
    if "locales" in dp or "__pycache__" in dp: continue
    for f in fn:
        if not f.endswith(".py"): continue
        p = os.path.join(dp, f); rel = os.path.relpath(p, NEW); q = os.path.join(OLD, rel)
        if os.path.exists(q) and filecmp.cmp(p, q, shallow=False): continue
        new = strings(p); old = strings(q) if os.path.exists(q) else {}
        for s, ln in new.items():
            if s in old or s in have or not ok(s): continue
            res.setdefault(rel, []).append((ln, s))
tot = 0
for rel, items in sorted(res.items()):
    print("##", rel)
    for ln, s in sorted(items):
        print("  ", ln, repr(s)); tot += 1
print("TOTAL", tot)
