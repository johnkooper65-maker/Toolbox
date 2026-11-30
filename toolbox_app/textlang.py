"""The parts of Toolbox's text editor that need no window: reading / writing files in the right encoding and line
endings, which language a file is (for the colours), the colour rules, and searching. Tested on its own."""
import bisect
import os
import re

LARGE = 2_000_000                  # bytes: bigger files open in pieces, read-only (until you ask to load them all)
FULL_HIGHLIGHT = 80_000            # characters: smaller texts are coloured completely, bigger ones only what is on screen

EOLS = {"\r\n": "Windows (CR LF)", "\n": "Unix (LF)", "\r": "Old Mac (CR)"}
ENCODINGS = (("UTF-8", "utf-8"), ("UTF-8 with BOM", "utf-8-sig"), ("UTF-16 LE (with BOM)", "utf-16le"),
             ("UTF-16 BE (with BOM)", "utf-16be"), ("Windows-1252 (ANSI)", "cp1252"), ("ISO-8859-1 (Latin-1)", "latin-1"))
ENC_NAMES = dict((k, n) for n, k in ENCODINGS)


# ------------------------------------------------------------------------------------------ reading and writing
def detect_eol(text):
    """The line ending most lines use ('\\r\\n', '\\n' or '\\r'); '\\r\\n' when there are no line breaks (Windows)."""
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    if crlf == lf == cr == 0:
        return "\r\n" if os.name == "nt" else "\n"
    return max((("\r\n", crlf), ("\n", lf), ("\r", cr)), key=lambda t: t[1])[0]


def decode_file(raw):
    """Bytes -> (text with '\\n' line ends, encoding key, original line ending)."""
    if raw.startswith(b"\xef\xbb\xbf"):
        enc, text = "utf-8-sig", raw[3:].decode("utf-8", errors="replace")
    elif raw.startswith(b"\xff\xfe"):
        enc, text = "utf-16le", raw[2:].decode("utf-16-le", errors="replace")
    elif raw.startswith(b"\xfe\xff"):
        enc, text = "utf-16be", raw[2:].decode("utf-16-be", errors="replace")
    elif len(raw) >= 8 and b"\x00" in raw[:4096] and raw[1:4096:2].count(0) > len(raw[:4096]) * 0.4:
        enc, text = "utf-16le", raw.decode("utf-16-le", errors="replace")
    else:
        try:
            enc, text = "utf-8", raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                enc, text = "cp1252", raw.decode("cp1252")
            except UnicodeDecodeError:
                enc, text = "latin-1", raw.decode("latin-1")
    eol = detect_eol(text)
    if "\r" in text:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, enc, eol


def encode_text(text, enc, eol):
    """Text with '\\n' line ends -> the bytes to write (raises UnicodeEncodeError if the encoding can't hold it)."""
    if eol != "\n":
        text = text.replace("\n", eol)
    if enc == "utf-16le":
        return b"\xff\xfe" + text.encode("utf-16-le")
    if enc == "utf-16be":
        return b"\xfe\xff" + text.encode("utf-16-be")
    return text.encode(enc)


def indent_style(text):
    """('tab', 4) when most indented lines start with a tab, else ('space', width) with the usual width found."""
    tabs = spaces = 0
    widths = {}
    for line in text.split("\n", 400)[:400]:
        if line.startswith("\t"):
            tabs += 1
        elif line.startswith("  "):
            spaces += 1
            n = len(line) - len(line.lstrip(" "))
            if n % 2 == 0 and n:
                widths[n] = widths.get(n, 0) + 1
    if tabs > spaces:
        return "tab", 4
    if 2 in widths and widths[2] > widths.get(4, 0) * 1.5:
        return "space", 2
    return "space", 4


# ------------------------------------------------------------------------------------------ languages
def _w(s):
    return r"\b(?:" + "|".join(s.split()) + r")\b"


DQ = r'"(?:\\.|[^"\\\n])*"?'
SQ = r"'(?:\\.|[^'\\\n])*'?"
NUM = r"\b(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?[fFlLuU]*)\b"
CCOM = r"//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)"

PY_KW = "False None True and as assert async await break class continue def del elif else except finally for from " \
        "global if import in is lambda nonlocal not or pass raise return try while with yield match case"
PY_BI = "print len range int str float list dict set tuple bool open type isinstance enumerate zip map filter sorted " \
        "sum min max abs any all super self cls object bytes repr hash id iter next reversed round input format " \
        "Exception ValueError KeyError TypeError OSError IndexError AttributeError RuntimeError"
JS_KW = "break case catch class const continue debugger default delete do else export extends finally for function " \
        "if import in instanceof let new of return super switch this throw try typeof var void while with yield async " \
        "await static get set from as interface type enum implements private public protected readonly declare " \
        "namespace abstract"
JS_BI = "true false null undefined NaN Infinity console window document Math JSON Object Array String Number Promise"
JAVA_KW = "abstract assert boolean break byte case catch char class const continue default do double else enum " \
          "extends final finally float for goto if implements import instanceof int interface long native new " \
          "package private protected public return short static strictfp super switch synchronized this throw " \
          "throws transient try void volatile while var record"
C_KW = "auto break case char const continue default do double else enum extern float for goto if inline int long " \
       "register return short signed sizeof static struct switch typedef union unsigned void volatile while"
CPP_KW = C_KW + " class namespace template typename public private protected virtual new delete this try catch " \
         "throw using bool true false nullptr override final constexpr noexcept operator friend explicit mutable"
CS_KW = "abstract as base bool break byte case catch char checked class const continue decimal default delegate do " \
        "double else enum event explicit extern false finally fixed float for foreach goto if implicit in int " \
        "interface internal is lock long namespace new null object operator out override params private protected " \
        "public readonly ref return sbyte sealed short sizeof stackalloc static string struct switch this throw true " \
        "try typeof uint ulong unchecked unsafe ushort using var virtual void volatile while async await record init"
GO_KW = "break case chan const continue default defer else fallthrough for func go goto if import interface map " \
        "package range return select struct switch type var true false nil iota"
RUST_KW = "as async await break const continue crate dyn else enum extern fn for if impl in let loop match mod move " \
          "mut pub ref return self Self static struct super trait type unsafe use where while true false"
PHP_KW = "abstract and array as break case catch class clone const continue declare default do echo else elseif " \
         "empty extends final finally fn for foreach function global if implements include include_once instanceof " \
         "interface isset list namespace new or print private protected public require require_once return static " \
         "switch throw trait try unset use var while yield true false null"
KT_KW = "as break class continue do else for fun if in interface is null object package return super this throw try " \
        "typealias val var when while by catch constructor finally import init override open abstract data sealed " \
        "private public protected internal companion enum lateinit suspend true false"
SWIFT_KW = "associatedtype class deinit enum extension fileprivate func import init inout internal let open operator " \
           "private protocol public static struct subscript typealias var break case continue default defer do else " \
           "fallthrough for guard if in repeat return switch where while as catch false is nil rethrows super self " \
           "throw throws true try async await actor"
LUA_KW = "and break do else elseif end false for function goto if in local nil not or repeat return then true until while"
RUBY_KW = "alias and begin break case class def do else elsif end ensure false for if in module next nil not or redo " \
          "rescue retry return self super then true undef unless until when while yield require attr_accessor puts"
SQL_KW = "select from where insert into values update set delete create alter drop table index view database join " \
         "inner outer left right full cross on as and or not null is in like between exists union all distinct group " \
         "by order having limit offset asc desc case when then else end primary key foreign references default " \
         "unique constraint check begin commit rollback transaction with count sum avg min max"
SQL_TYPES = "int integer bigint smallint tinyint float double decimal numeric real char varchar nvarchar text date " \
            "datetime timestamp time boolean bool blob binary uuid json"
BAT_KW = "echo if else goto call set for in do exit setlocal endlocal enabledelayedexpansion pause start cd md mkdir " \
         "rd rmdir del copy xcopy robocopy move ren rename type cls title not exist defined errorlevel equ neq lss " \
         "leq gtr geq shift choice timeout"
PS_KW = "function if else elseif foreach for while do switch return param begin process end try catch finally throw " \
        "break continue in trap exit class using filter workflow"
SH_KW = "if then else elif fi for while until do done case esac in function select return exit export local readonly " \
        "unset shift break continue source echo cd ls cat grep sed awk set"


def _rules(lang):
    """[(tag, regex)] for a language, strongest first (comments and strings come before keywords)."""
    if lang == "python":
        return [("str", r"[rRbBuUfF]{0,2}(?:\"\"\"[\s\S]*?(?:\"\"\"|\Z)|'''[\s\S]*?(?:'''|\Z))"),
                ("str", r"[rRbBuUfF]{0,2}(?:" + DQ + "|" + SQ + ")"), ("com", r"#[^\n]*"),
                ("deco", r"^[ \t]*@[\w.]+"), ("func", r"(?<=\bdef )\w+"), ("type", r"(?<=\bclass )\w+"),
                ("kw", _w(PY_KW)), ("kw2", _w(PY_BI)), ("num", NUM)]
    if lang in ("js", "java", "c", "cpp", "cs", "go", "rust", "php", "kotlin", "swift"):
        kw = {"js": JS_KW, "java": JAVA_KW, "c": C_KW, "cpp": CPP_KW, "cs": CS_KW, "go": GO_KW, "rust": RUST_KW,
              "php": PHP_KW, "kotlin": KT_KW, "swift": SWIFT_KW}[lang]
        rules = [("com", CCOM + (r"|#[^\n]*" if lang == "php" else "")), ("str", DQ + "|" + SQ + (r"|`[^`]*`?" if lang == "js" else ""))]
        if lang in ("c", "cpp"):
            rules.append(("deco", r"^[ \t]*#[ \t]*\w+"))
        if lang in ("java", "kotlin", "cs", "swift", "js"):
            rules.append(("deco", r"@\w+"))
        if lang == "php":
            rules.append(("attr", r"\$\w+"))
        rules += [("func", r"\b[A-Za-z_]\w*(?=\s*\()"), ("kw", _w(kw)), ("kw2", _w(JS_BI)) if lang == "js" else ("kw2", r"(?!)"),
                  ("num", NUM)]
        return rules
    if lang == "json":
        return [("attr", r'"(?:\\.|[^"\\\n])*"(?=\s*:)'), ("str", DQ), ("kw", r"\b(?:true|false|null)\b"),
                ("num", r"-?\b\d[\d.]*(?:[eE][+-]?\d+)?\b"), ("com", CCOM)]
    if lang == "html":
        return [("com", r"<!--[\s\S]*?(?:-->|\Z)|<!\[CDATA\[[\s\S]*?(?:\]\]>|\Z)"), ("block", r"</?[A-Za-z][^>]*>?|<\?[\s\S]*?(?:\?>|\Z)|<![A-Za-z][^>]*>"),
                ("deco", r"&#?\w+;")]
    if lang == "css":
        return [("com", r"/\*[\s\S]*?(?:\*/|\Z)"), ("str", DQ + "|" + SQ), ("deco", r"@[\w-]+"),
                ("num", r"#[0-9a-fA-F]{3,8}\b|-?\d*\.?\d+(?:px|em|rem|%|vh|vw|s|ms|deg|pt)?\b"), ("attr", r"[\w-]+(?=\s*:)"),
                ("tag", r"(?<=[\s,{;])[.#]?[A-Za-z][\w-]*(?=[^{}]*\{)")]
    if lang == "markdown":
        return [("str", r"```[\s\S]*?(?:```|\Z)|`[^`\n]+`"), ("head", r"^#{1,6}[ \t].*$|^[=-]{3,}$"),
                ("kw", r"\*\*[^*\n]+\*\*|__[^_\n]+__"), ("tag", r"!?\[[^\]\n]*\]\([^)\n]*\)"), ("deco", r"^[ \t]*(?:[-*+]|\d+\.)[ \t]"),
                ("com", r"^>.*$")]
    if lang == "ini":
        return [("com", r"^[ \t]*[;#][^\n]*$"), ("head", r"^[ \t]*\[[^\]\n]*\]"), ("attr", r"^[ \t]*[\w.\-$ /]+?(?=[ \t]*[=:])"),
                ("str", DQ + "|" + SQ), ("kw", r"(?i)\b(?:true|false|yes|no|on|off|null)\b"), ("num", NUM)]
    if lang == "yaml":
        return [("com", r"(?:^|(?<=\s))#[^\n]*"), ("deco", r"^(?:---|\.\.\.)"), ("attr", r"^[ \t-]*[\w.\-/]+(?=[ \t]*:(?:[ \t]|$))"),
                ("str", DQ + "|" + SQ), ("kw", r"\b(?:true|false|null|yes|no|on|off)\b"), ("num", NUM)]
    if lang == "batch":
        return [("com", r"(?i)^[ \t]*(?:@?rem\b|::)[^\n]*"), ("deco", r"^[ \t]*:[\w.\-]+"), ("str", r'"[^"\n]*"?'),
                ("attr", r"%[\w~:\-*]+%|%%?~?\w|![\w]+!"), ("kw", r"(?i)" + _w(BAT_KW)), ("num", NUM)]
    if lang == "powershell":
        return [("com", r"<#[\s\S]*?(?:#>|\Z)|#[^\n]*"), ("str", DQ + "|" + SQ), ("attr", r"\$\{[^}]*\}|\$[\w:]+"),
                ("func", r"\b[A-Z][a-z]+-[A-Z]\w+\b"), ("deco", r"(?<![\w-])-[A-Za-z]\w*"), ("kw", r"(?i)" + _w(PS_KW)), ("num", NUM)]
    if lang == "shell":
        return [("com", r"(?:^|(?<=\s))#[^\n]*"), ("str", DQ + "|" + SQ), ("attr", r"\$\{[^}]*\}|\$[\w@#?*!$-]+"),
                ("kw", _w(SH_KW)), ("num", NUM)]
    if lang == "sql":
        return [("com", r"--[^\n]*|/\*[\s\S]*?(?:\*/|\Z)"), ("str", r"'(?:''|[^'])*'?"), ("type", r"(?i)" + _w(SQL_TYPES)),
                ("kw", r"(?i)" + _w(SQL_KW)), ("num", NUM)]
    if lang == "lua":
        return [("com", r"--\[\[[\s\S]*?(?:\]\]|\Z)|--[^\n]*"), ("str", DQ + "|" + SQ), ("kw", _w(LUA_KW)), ("num", NUM)]
    if lang == "ruby":
        return [("com", r"#[^\n]*"), ("str", DQ + "|" + SQ), ("attr", r"[@$]{1,2}\w+"), ("deco", r":\w+"),
                ("kw", _w(RUBY_KW)), ("num", NUM)]
    if lang == "log":
        return [("err", r"\b(?:ERROR|FATAL|SEVERE|CRITICAL|FAILED?|Exception|Traceback)\b"), ("warn", r"\bWARN(?:ING)?\b"),
                ("kw", r"\b(?:INFO|NOTICE)\b"), ("com", r"\b(?:DEBUG|TRACE)\b"),
                ("num", r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d(?:[.,]\d+)?|\b\d\d:\d\d:\d\d(?:[.,]\d+)?"), ("str", DQ)]
    return []


NAMES = {"text": "Normal text", "python": "Python", "js": "JavaScript / TypeScript", "java": "Java", "c": "C",
         "cpp": "C++", "cs": "C#", "go": "Go", "rust": "Rust", "php": "PHP", "kotlin": "Kotlin", "swift": "Swift",
         "lua": "Lua", "ruby": "Ruby / Perl", "json": "JSON", "html": "HTML / XML", "css": "CSS", "markdown": "Markdown",
         "ini": "INI / Config", "yaml": "YAML", "batch": "Batch", "powershell": "PowerShell", "shell": "Shell script",
         "sql": "SQL", "log": "Log file"}
ORDER = tuple(NAMES)
EXT = {}
for _lang, _exts in {
    "python": "py pyw pyi", "js": "js mjs cjs jsx ts tsx", "java": "java gradle", "c": "c h", "cpp": "cpp cc cxx hpp hh",
    "cs": "cs", "go": "go", "rust": "rs", "php": "php", "kotlin": "kt kts", "swift": "swift", "lua": "lua",
    "ruby": "rb pl pm", "json": "json jsonc mcmeta", "html": "html htm xhtml xml svg xaml csproj config plist xsd",
    "css": "css scss less", "markdown": "md markdown", "ini": "ini cfg conf properties toml inf reg env",
    "yaml": "yml yaml", "batch": "bat cmd", "powershell": "ps1 psm1", "shell": "sh bash zsh", "sql": "sql",
    "log": "log"}.items():
    for _e in _exts.split():
        EXT["." + _e] = _lang
COMMENT = {"python": "# ", "js": "// ", "java": "// ", "c": "// ", "cpp": "// ", "cs": "// ", "go": "// ", "rust": "// ",
           "php": "// ", "kotlin": "// ", "swift": "// ", "lua": "-- ", "ruby": "# ", "ini": "; ", "yaml": "# ",
           "batch": "REM ", "powershell": "# ", "shell": "# ", "sql": "-- ", "css": "", "text": "", "json": "// "}


def language_for(path, first_line=""):
    """The language id for a file name (and its first line, for '#!/usr/bin/python' scripts)."""
    lang = EXT.get(os.path.splitext(str(path))[1].lower())
    if lang:
        return lang
    if first_line.startswith("#!"):
        fl = first_line.lower()
        for key, val in (("python", "python"), ("node", "js"), ("bash", "shell"), ("sh", "shell"), ("ruby", "ruby"),
                         ("perl", "ruby"), ("php", "php")):
            if key in fl:
                return val
    if first_line.startswith("<?xml") or first_line.lower().startswith("<!doctype html"):
        return "html"
    return "text"


class Lexer:
    """A language's colour rules as one compiled regular expression."""
    TAGS = ("kw", "kw2", "type", "func", "str", "com", "num", "deco", "tag", "attr", "head", "err", "warn")

    def __init__(self, lang):
        self.lang = lang
        rules = [r for r in _rules(lang) if r[1] != r"(?!)"]
        self.tags = [t for t, _ in rules]
        parts = []
        flags = re.MULTILINE
        for i, (_t, pat) in enumerate(rules):
            if pat.startswith("(?i)"):
                pat = "(?i:" + pat[4:] + ")"
            parts.append(f"(?P<t{i}>{pat})")
        self.regex = re.compile("|".join(parts), flags) if parts else None
        self.inner = None
        if lang == "html":                     # inside <tag attr="x">: tag name, attribute names, values
            self.inner = re.compile(r"(?P<str>\"[^\"]*\"?|'[^']*'?)|(?P<attr>[\w:.-]+(?=\s*=))|(?P<tag></?[A-Za-z][\w:.-]*|/?>|<\?[\w-]*|\?>|<!\w+)")

    def tokens(self, text):
        """[(tag, start, end)] of everything coloured in `text`."""
        out = []
        if self.regex is None:
            return out
        for m in self.regex.finditer(text):
            tag = self.tags[int(m.lastgroup[1:])]
            if tag == "block" and self.inner is not None:
                tag_start = m.start()
                for im in self.inner.finditer(text, m.start(), m.end()):
                    out.append((im.lastgroup, im.start(), im.end()))
                _ = tag_start
            elif m.end() > m.start():
                out.append((tag, m.start(), m.end()))
        return out


_LEXERS = {}


def lexer_for(lang):
    if lang not in _LEXERS:
        _LEXERS[lang] = Lexer(lang)
    return _LEXERS[lang]


def to_indices(tokens, text, first_line=1):
    """Tokens (tag, start, end) in `text` -> {tag: ['line.col', 'line.col', ...]} for Tk's tag_add (text starts at first_line)."""
    nl = [i for i, ch in enumerate(text) if ch == "\n"]

    def idx(off):
        line = bisect.bisect_left(nl, off)
        col = off - (nl[line - 1] + 1 if line else 0)
        return f"{first_line + line}.{col}"
    out = {}
    for tag, a, b in tokens:
        out.setdefault(tag, []).extend((idx(a), idx(b)))
    return out


# ------------------------------------------------------------------------------------------ searching
def build_pattern(find, match_case=False, whole_word=False, regex=False):
    """A compiled regular expression for the find box (raises re.error for a bad regex)."""
    pat = find if regex else re.escape(find)
    if whole_word:
        pat = r"(?<!\w)(?:" + pat + r")(?!\w)"
    return re.compile(pat, (0 if match_case else re.IGNORECASE) | re.MULTILINE)


def find_next(rx, text, start, wrap=True, backwards=False):
    """(start, end) of the next match at/after offset `start` (before it when backwards), or None."""
    if backwards:
        last = None
        for m in rx.finditer(text, 0, max(0, start)):
            if m.end() > m.start() or True:
                last = m
        if last is None and wrap:
            for m in rx.finditer(text, max(0, start)):
                last = m
        return (last.start(), last.end()) if last else None
    m = rx.search(text, start)
    if m is None and wrap:
        m = rx.search(text, 0)
    return (m.start(), m.end()) if m else None


def count_matches(rx, text, limit=100000):
    n = 0
    for _ in rx.finditer(text):
        n += 1
        if n >= limit:
            break
    return n


def replace_all(rx, text, repl, regex=False):
    """-> (new text, number replaced). In regex mode \\1 and \\g<name> work in `repl`."""
    if regex:
        return rx.subn(repl, text)
    return rx.subn(lambda m: repl, text)


# ------------------------------------------------------------------------------------------ line tools
def toggle_comment(lines, prefix):
    """Comment out / uncomment lines (all of them already commented -> uncomment)."""
    if not prefix:
        return lines
    p = prefix.rstrip()
    body = [l for l in lines if l.strip()]
    if body and all(l.lstrip().startswith(p) for l in body):
        out = []
        for l in lines:
            s = l.lstrip()
            if s.startswith(prefix):
                out.append(l[:len(l) - len(s)] + s[len(prefix):])
            elif s.startswith(p):
                out.append(l[:len(l) - len(s)] + s[len(p):])
            else:
                out.append(l)
        return out
    pad = min((len(l) - len(l.lstrip()) for l in body), default=0)
    return [(l[:pad] + prefix + l[pad:]) if l.strip() else l for l in lines]


def indent_lines(lines, unit, back=False):
    """Indent every line by `unit` ('\\t' or spaces), or remove one unit from the start of each."""
    if not back:
        return [(unit + l) if l.strip() else l for l in lines]
    out = []
    for l in lines:
        if l.startswith("\t"):
            out.append(l[1:])
        else:
            n = min(len(unit), len(l) - len(l.lstrip(" ")))
            out.append(l[n:])
    return out


def auto_indent(prev_line, lang, unit):
    """The leading whitespace for the line after `prev_line` (more after ':' in Python, '{' / '(' / '[' elsewhere)."""
    lead = prev_line[:len(prev_line) - len(prev_line.lstrip(" \t"))]
    s = prev_line.rstrip()
    if lang == "python" and s.endswith(":"):
        return lead + unit
    if lang not in ("python", "text", "markdown", "log") and s and s[-1] in "{([":
        return lead + unit
    return lead


PAIRS = {"(": ")", "[": "]", "{": "}"}
CLOSERS = {v: k for k, v in PAIRS.items()}


def match_bracket(text, pos, limit=20000):
    """Offset of the bracket matching the one at `pos` (or just before it), as (this one, partner), or None."""
    for p in (pos, pos - 1):
        if 0 <= p < len(text):
            ch = text[p]
            if ch in PAIRS:
                want, depth = PAIRS[ch], 0
                for i in range(p, min(len(text), p + limit)):
                    c = text[i]
                    if c == ch:
                        depth += 1
                    elif c == want:
                        depth -= 1
                        if depth == 0:
                            return p, i
                return None
            if ch in CLOSERS:
                want, depth = CLOSERS[ch], 0
                for i in range(p, max(-1, p - limit), -1):
                    c = text[i]
                    if c == ch:
                        depth += 1
                    elif c == want:
                        depth -= 1
                        if depth == 0:
                            return p, i
                return None
    return None


def syntax_colors(dark):
    """Tag colours for the language rules, readable on a dark or a light editor background."""
    if dark:
        return {"kw": "#569cd6", "kw2": "#c586c0", "type": "#4ec9b0", "func": "#dcdcaa", "str": "#ce9178",
                "com": "#6a9955", "num": "#b5cea8", "deco": "#d7ba7d", "tag": "#569cd6", "attr": "#9cdcfe",
                "head": "#4fc1ff", "err": "#f48771", "warn": "#e5c07b"}
    return {"kw": "#0000ff", "kw2": "#af00db", "type": "#267f99", "func": "#795e26", "str": "#a31515",
            "com": "#008000", "num": "#098658", "deco": "#9a6700", "tag": "#800000", "attr": "#e50000",
            "head": "#0451a5", "err": "#cd3131", "warn": "#bf8803"}
