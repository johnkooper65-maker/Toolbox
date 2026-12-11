"""Builds toolbox_app/cards_seeds.py from the solver results in out/ (and ../gen2/out/, a second run on another start number).
Spider's hard (4 suit) deals come from make_spider4.py (see cards_engine.SPIDER_KEY); their winning moves go to spider4_moves.json (the tests replay them)."""
import json, glob, os
pools, moves = {}, {}
for f in sorted(glob.glob("out/*_*.json") + glob.glob("../gen2/out/*_*.json")):
    game, level = os.path.basename(f)[:-5].split("_")
    d = json.load(open(f))
    cur = pools.setdefault(game, {}).setdefault(level, [])
    for s in d["seeds"]:
        if s not in cur:
            cur.append(s)
    moves.update(d.get("moves", {}))
# Spider hard (4 suits): the entries made by make_spider4.py (out/spider4.json and ../gen2/out/spider4.json)
entries = []
for f in ("out/spider4.json", "../gen2/out/spider4.json"):
    if os.path.exists(f):
        for e in json.load(open(f))["entries"]:
            if not any(x["base"] == e["base"] and x["assign"] == e["assign"] for x in entries):
                entries.append(e)
spider4, spider4_moves, hard = {}, {}, []
for i, e in enumerate(entries):
    key = i + 1
    spider4[key] = e["assign"]
    spider4_moves[str(key)] = {"base": e["base"], "moves": e["moves"]}
    for perm in (0, 7, 14, 21):
        hard.append(e["base"] | (perm << 20) | (key << 25))
if hard:
    pools.setdefault("spider", {})["hard"] = hard
    json.dump(spider4_moves, open("spider4_moves.json", "w"))
lines = ['"""Deals (seeds) that a solver has played to the end: every number here is a deal that can be won under the rules of the game it is listed for.',
         'They were found and checked by tests/cards_solver.py (which replays each win through the real game classes); see cards_engine.py. Do not edit by hand.',
         'Spider hard (4 suits): the seeds are made of the deal number, a suit exchange and a table entry (cards_engine.SPIDER_KEY, SPIDER4 below)."""',
         "", "POOLS = {"]
for game in sorted(pools):
    lines.append('    "%s": {' % game)
    for level in ("easy", "normal", "hard"):
        if level in pools[game]:
            seeds = pools[game][level]
            lines.append('        "%s": (' % level)
            for i in range(0, len(seeds), 12):
                lines.append("            " + ", ".join(map(str, seeds[i:i + 12])) + ",")
            lines.append("        ),")
    lines.append("    },")
lines.append("}")
lines.append("")
lines.append("# Spider 4 suits: table entry -> the suit (0-3) of each of the 104 cards of the 2-suit deal (see cards_engine.SPIDER_KEY)")
lines.append("SPIDER4 = {")
for k, v in spider4.items():
    lines.append('    %d: "%s",' % (k, v))
lines.append("}")
open("/home/claude/stage/toolbox/toolbox_app/cards_seeds.py", "w").write("\n".join(lines) + "\n")
print({g: {l: len(v) for l, v in d.items()} for g, d in pools.items()})
