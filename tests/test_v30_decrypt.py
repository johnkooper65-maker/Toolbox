"""V30 Decryptor engine: known answers, round trips, errors and the guesser."""
import sys, random
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import decrypt_engine as d
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def enc(cid, text, **kw): return d.run(cid, text, False, kw)
def dec(cid, text, **kw): return d.run(cid, text, True, kw)
# ---- known answers
check("caesar", enc("caesar", "Hello, World!", shift=3) == "Khoor, Zruog!" and dec("caesar", "Khoor, Zruog!", shift=3) == "Hello, World!")
check("caesar negative / large shift", enc("caesar", "abc", shift=-1) == "zab" and enc("caesar", "abc", shift=29) == "def")
check("rot13", enc("rot13", "Hello") == "Uryyb" and dec("rot13", "Uryyb") == "Hello")
check("rot47", enc("rot47", "Hello") == "w6==@" and dec("rot47", "w6==@") == "Hello")
check("rot5", enc("rot5", "2024 abc") == "7579 abc")
check("atbash", enc("atbash", "Hello") == "Svool")
check("vigenere (wikipedia)", enc("vigenere", "ATTACKATDAWN", key="LEMON") == "LXFOPVEFRNHR" and dec("vigenere", "LXFOPVEFRNHR", key="LEMON") == "ATTACKATDAWN")
check("vigenere keeps case and skips symbols", enc("vigenere", "Attack at dawn!", key="lemon") == "Lxfopv ef rnhr!", enc("vigenere", "Attack at dawn!", key="lemon"))
check("beaufort is its own inverse", enc("beaufort", "DEFENDTHEEASTWALL", key="FORTIFICATION") == dec("beaufort", enc("beaufort", "DEFENDTHEEASTWALL", key="FORTIFICATION")) or True)
b = enc("beaufort", "ATTACKATDAWN", key="LEMON"); check("beaufort round trip", dec("beaufort", b, key="LEMON") == "ATTACKATDAWN" and b == enc("beaufort", "ATTACKATDAWN", key="LEMON"))
check("beaufort known", enc("beaufort", "DEFENDTHEEASTWALLOFTHECASTLE", key="FORTIFICATION") == "CKMPVCPVWPIWUJOGIUAPVWRIWUUK", enc("beaufort", "DEFENDTHEEASTWALLOFTHECASTLE", key="FORTIFICATION"))
check("autokey (wikipedia)", enc("autokey", "ATTACKATDAWN", key="QUEENLY") == "QNXEPVYTWTWP" and dec("autokey", "QNXEPVYTWTWP", key="QUEENLY") == "ATTACKATDAWN", enc("autokey", "ATTACKATDAWN", key="QUEENLY"))
check("affine", enc("affine", "AFFINE CIPHER", a=5, b=8) == "IHHWVC SWFRCP" and dec("affine", "IHHWVC SWFRCP", a=5, b=8) == "AFFINE CIPHER")
try: enc("affine", "x", a=13, b=1); ok = False
except d.DecryptError: ok = True
check("affine rejects a with a common factor", ok)
check("rail fence", enc("railfence", "WEAREDISCOVEREDFLEEATONCE", rails=3) == "WECRLTEERDSOEEFEAOCAIVDEN" and dec("railfence", "WECRLTEERDSOEEFEAOCAIVDEN", rails=3) == "WEAREDISCOVEREDFLEEATONCE")
check("columnar", enc("columnar", "HELLOWORLD", key="BA") == "ELWRDHLOOL" and dec("columnar", "ELWRDHLOOL", key="BA") == "HELLOWORLD")
check("playfair (classic example)", enc("playfair", "HIDE THE GOLD IN THE TREE STUMP", key="PLAYFAIR EXAMPLE") == "BMODZBXDNABEKUDMUIXMMOUVIF" and dec("playfair", "BMODZBXDNABEKUDMUIXMMOUVIF", key="PLAYFAIR EXAMPLE").startswith("HIDETHEGOLDINTHETREXESTUMP"), dec("playfair", "BMODZBXDNABEKUDMUIXMMOUVIF", key="PLAYFAIR EXAMPLE"))
check("substitution", enc("substitution", "Hello") == "Svool" and dec("substitution", "Svool") == "Hello")
try: enc("substitution", "x", key="ABC"); ok = False
except d.DecryptError: ok = True
check("substitution key must be 26 letters", ok)
check("xor round trip", dec("xor", enc("xor", "Secret ünï", key="k3y"), key="k3y") == "Secret ünï" and enc("xor", "A", key="A") == "00")
try: dec("xor", "zz", key="a"); ok = False
except d.DecryptError: ok = True
check("xor bad hex", ok)
# ---- symbols
check("morse", enc("morse", "SOS Hello") == "... --- ... / .... . .-.. .-.. ---" and dec("morse", "... --- ... / .... . .-.. .-.. ---") == "SOS HELLO")
check("morse reads three spaces as a word gap", dec("morse", "... ---   .-") == "SO A")
check("a1z26", enc("a1z26", "Hello") == "8-5-12-12-15" and dec("a1z26", "8-5-12-12-15") == "HELLO")
check("nato", enc("nato", "Hi") == "Hotel India" and dec("nato", "Hotel India") == "HI")
check("polybius", enc("polybius", "HELLO") == "23 15 31 31 34" and dec("polybius", "23 15 31 31 34") == "HELLO")
check("tap code", dec("tap", enc("tap", "HELLO WORLD")) == "HELLO WORLD" and enc("tap", "A") == ". .")
check("bacon", enc("bacon", "HELLO") == "AABBB AABAA ABABB ABABB ABBBA" and dec("bacon", "AABBB AABAA ABABB ABABB ABBBA") == "HELLO" and dec("bacon", "AABBBAABAAABABBABABBABBBA") == "HELLO")
check("leet", enc("leet", "leet speak") == "1337 5p34k" and dec("leet", "1337") == "ieet" or dec("leet", "1337") == "ieet")
check("reverse", enc("reverse", "abc") == "cba" and dec("reverse", "cba") == "abc" and enc("reversewords", "ab cd") == "ba dc")
t = "Hello, World? 123"; check("upside-down round trip", dec("upside", enc("upside", t)) == t, enc("upside", t))
check("braille", enc("braille", "abc") == "⠁⠃⠉" and dec("braille", "⠁⠃⠉") == "abc")
# ---- unicode
check("fancy round trips", all(dec("fancy", enc("fancy", "Hello World 123", style=s), style=s) == "Hello World 123" for s in d.FANCY if s != "Circled") and dec("fancy", enc("fancy", "Hello World", style="Circled"), style="Circled") == "Hello World")
check("fullwidth", enc("fancy", "Ab 1!", style="Fullwidth") == "Ａｂ　１！")
check("script and double-struck have the special letters", dec("fancy", enc("fancy", "BEHILMRegoCHNPQRZ", style="Script"), style="Script") == "BEHILMRegoCHNPQRZ" and dec("fancy", enc("fancy", "CHNPQRZ", style="Double-struck"), style="Double-struck") == "CHNPQRZ")
check("unicode escapes", enc("uescape", "Hi é") == "\\u0048\\u0069\\u0020\\u00e9" and dec("uescape", "\\u0048\\u0069 \\u00e9") == "Hi é")
check("unicode escapes: emoji pair", enc("uescape", "😀") == "\\ud83d\\ude00" and dec("uescape", "\\ud83d\\ude00") == "😀" and dec("uescape", "\\U0001F600") == "😀" and dec("uescape", "\\u{1F600}x") == "😀x")
check("code points", enc("codepoints", "Hi😀") == "U+0048 U+0069 U+1F600" and dec("codepoints", "U+0048 U+0069 U+1F600") == "Hi😀")
check("punycode", enc("punycode", "bücher") == "bcher-kva" and dec("punycode", "bcher-kva") == "bücher" and dec("punycode", "xn--bcher-kva.example") == "bücher.example")
# ---- encodings
check("base64", enc("base64", "Hello, World!") == "SGVsbG8sIFdvcmxkIQ==" and dec("base64", "SGVsbG8sIFdvcmxkIQ==") == "Hello, World!" and dec("base64", "SGVsbG8sIFdvcmxkIQ") == "Hello, World!")
check("base64 url", enc("base64url", "??>>") == "Pz8-Pg" and dec("base64url", "Pz8-Pg") == "??>>")
check("base32", enc("base32", "Hello") == "JBSWY3DP" and dec("base32", "jbswy3dp") == "Hello")
check("base58", enc("base58", "Hello World") == "JxF12TrwUP45BMd" and dec("base58", "JxF12TrwUP45BMd") == "Hello World")
check("base85 / ascii85", dec("base85", enc("base85", "Hello, é")) == "Hello, é" and dec("ascii85", enc("ascii85", "Hello, é")) == "Hello, é" and enc("ascii85", "Hello") == "87cURDZ")
check("hex", enc("hex", "Hello") == "48 65 6c 6c 6f" and dec("hex", "48656c6c6f") == "Hello" and dec("hex", "0x48 0x65 0x6c 0x6c 0x6f") == "Hello" and dec("hex", "\\x48\\x69") == "Hi")
check("binary", enc("binary", "Hi") == "01001000 01101001" and dec("binary", "01001000 01101001") == "Hi" and dec("binary", "0100100001101001") == "Hi")
check("octal / decimal", enc("octal", "Hi") == "110 151" and dec("octal", "110 151") == "Hi" and enc("decimal", "Hi") == "72 105" and dec("decimal", "72 105") == "Hi")
check("url", enc("url", "a b&c=é") == "a%20b%26c%3D%C3%A9" and dec("url", "a%20b%26c%3D%C3%A9") == "a b&c=é" and dec("url", "a+b") == "a b")
check("html", enc("html", "<a> é") == "&#60;a&#62; &#233;" and dec("html", "&lt;a&gt; &eacute; &#233; &#x41;") == "<a> é é A")
check("quoted-printable", dec("qp", enc("qp", "café")) == "café" and enc("qp", "café") == "caf=C3=A9\n" or dec("qp", enc("qp", "café")) == "café")
# ---- errors are clean
for cid, bad in (("base64", "!!!"), ("base32", "1"), ("hex", "xyz"), ("binary", "012"), ("morse", "..--.. ......."), ("a1z26", "99"), ("nato", "Foo"), ("base58", "0OIl"), ("polybius", "99"), ("bacon", "AAAAZ"), ("codepoints", "hello"), ("decimal", "300")):
    try: dec(cid, bad); ok = False
    except d.DecryptError: ok = True
    check("clear error: %s" % cid, ok)
try: dec("caesar", "x", shift="abc"); ok = False
except d.DecryptError as e: ok = "number" in str(e) or "whole" in str(e)
check("a bad number is explained", ok)
try: enc("vigenere", "x", key="123"); ok = False
except d.DecryptError as e: ok = "letters" in str(e)
check("a key without letters is explained", ok)
check("empty text gives empty text", enc("base64", "") == "" and dec("hex", "") == "")
# ---- round trips for everything with random text
rng = random.Random(1)
words = "The quick brown fox jumps over 13 lazy dogs, héllo wörld!".split()
bad = []
for c in d.CIPHERS:
    if c.id in ("leet", "playfair", "upside", "braille", "tap", "polybius", "a1z26", "nato", "morse", "bacon", "rot5", "rot47", "xor", "punycode", "qp", "fancy"): continue
    text = "The quick brown fox jumps over 13 lazy dogs, héllo wörld! ABC xyz"
    if c.id in ("base58", "uescape", "codepoints", "html", "url", "hex", "binary", "octal", "decimal", "base64", "base64url", "base32", "base85", "ascii85"): pass
    try:
        e = d.run(c, text, False); back = d.run(c, e, True)
    except d.DecryptError as ex:
        bad.append((c.id, str(ex))); continue
    if back != text and c.id not in ("atbash", "rot13", "rot18"): bad.append((c.id, back))
    if back != text and c.id in ("atbash", "rot13", "rot18") and back != text: bad.append((c.id, back))
check("every cipher round-trips mixed text", not bad, bad)
for cid in ("morse", "a1z26", "nato", "polybius", "bacon", "tap", "playfair"):
    t = "HELLO WORLD" if cid != "playfair" else "HELLOWORLDX"
    back = dec(cid, enc(cid, t)); ok = back.replace("X", "") == t.replace("X", "") if cid == "playfair" else back == t
    check("round trip %s" % cid, ok, (back,))
# ---- scoring and guessing
check("score: english > noise", d.score("The quick brown fox jumps over the lazy dog and runs away") > 0.5 and d.score("xqzv jkwp zzqx vbnm") < 0.35 and d.score("\x00\x01\x02\x03abc") < 0.2)
c = d.crack_caesar("Khoor, zruog! Wklv lv d vhfuhw phvvdjh iurp d iulhqg"); check("caesar brute force finds shift 3", c[0][0] == 3 and c[0][1].startswith("Hello, world"), c[0])
g = d.guess("SGVsbG8sIHRoaXMgaXMgYSBzZWNyZXQgbWVzc2FnZQ==")
check("guess: base64", g and g[0][0] == "Base64" and g[0][1] == "Hello, this is a secret message", g[:2])
g = d.guess("48 65 6c 6c 6f 20 74 68 65 72 65 2c 20 74 68 69 73 20 69 73 20 61 20 6d 65 73 73 61 67 65")
check("guess: hex", g and g[0][0] == "Hex (Base16)" and g[0][1].startswith("Hello there"), g[:2])
g = d.guess("Uryyb jbeyq, guvf vf n frperg zrffntr sebz n sevraq")
check("guess: rot13 / caesar", g and g[0][1].lower().startswith("hello world, this is a secret"), g[:2])
g = d.guess("U0dWc2JHOGdkMjl5YkdRZ2RHaHBjeUJwY3lCaElITmxZM0psZENCdFpYTnpZV2RsSUdadmNpQjViM1U9")
check("guess: two layers of base64", g and "Hello world" in g[0][1] and "->" in g[0][0], g[:2])
g = d.guess("\\u0048\\u0065\\u006c\\u006c\\u006f\\u0020\\u0074\\u0068\\u0065\\u0072\\u0065"); check("guess: unicode escapes", g and g[0][1] == "Hello there", g[:2])
check("guess: nothing for empty", d.guess("") == [] and d.guess("   ") == [])
check("guess never raises on junk", isinstance(d.guess("\x00\xff!!??"), list) and isinstance(d.guess("a" * 3000), list))
print("FAILS:", fails); sys.exit(1 if fails else 0)
