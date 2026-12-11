"""usage: gen_pool.py game level count [start]  -> out/<game>_<level>.json  (seeds proved winnable and replayed through the real rules)"""
import json, os, sys, time
from cards_solver import *

game, level, count = sys.argv[1], sys.argv[2], int(sys.argv[3])
start = int(sys.argv[4]) if len(sys.argv) > 4 else 1
path = "out/%s_%s.json" % (game, level)
found = json.load(open(path)) if os.path.exists(path) else {"seeds": [], "next": start}
found.setdefault("moves", {})                 # Spider: the winning moves of each seed (the tests replay them)
t0 = time.time()
seed = found["next"]
tries = 0
while len(found["seeds"]) < count:
    ok = False
    if game == "klondike":
        if level == "easy":
            ok = hint_wins(seed)
        elif level == "normal":
            if not hint_wins(seed):
                r, _ = solve_klondike(seed, 1)
                ok = r is not None and verify_klondike(seed, 1, r)
        else:
            r, _ = solve_klondike(seed, 3)
            ok = r is not None and verify_klondike(seed, 3, r)
    elif game == "freecell":
        cells = 3 if level == "hard" else 4
        limit = 3000 if level == "easy" else (30000 if level == "hard" else 60000)
        r, nodes = solve_freecell(seed, cells, limit=limit)
        if r is not None and verify_freecell(seed, cells, r):
            if level == "normal":
                ok = nodes > 3000
            else:
                ok = True
    elif game == "pyramid":
        red = {"easy": None, "normal": 2, "hard": 0}[level]
        r = solve_pyramid(seed, red)
        ok = r is not None and verify_pyramid(seed, red, r)
    elif game == "spider":
        suits = {"easy": 1, "normal": 2, "hard": 4}[level]
        limit = {"easy": 8000000, "normal": 25000000, "hard": 120000000}[level]
        r, _ = solve_spider(seed, suits, limit, timeout=900)
        ok = r is not None and verify_spider(seed, suits, r)
        if ok and level == "hard":
            found["moves"][str(seed)] = r
    elif game == "tripeaks":
        wrap = level == "easy"
        r = solve_tripeaks(seed, wrap)
        ok = r is not None and verify_tripeaks(seed, wrap, r)
    tries += 1
    if ok:
        found["seeds"].append(seed)
    seed += 1
    found["next"] = seed
    if ok or tries % 20 == 0:
        json.dump(found, open(path, "w"))
        print("%s/%s: %d seeds, tried up to %d, %.0fs" % (game, level, len(found["seeds"]), seed, time.time() - t0), flush=True)
json.dump(found, open(path, "w"))
print("DONE", game, level, len(found["seeds"]), flush=True)
