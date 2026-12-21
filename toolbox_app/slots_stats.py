"""The numbers behind the slot machine (36.2), for the Stats page: where the income and the payouts come from, how long you played, and so on. No tkinter here:
report(machine) gives [(section title, [(label, value text, explanation)])]."""
import time

from toolbox_app import silly_more as sm
from toolbox_app import slots_craft as scr
from toolbox_app import slots_gacha as sga
from toolbox_app import slots_meta as meta
from toolbox_app import slots_upgrades as su
from toolbox_app.slots_upgrades import short_number as sn


def whole(n):
    n = int(n)
    return format(n, ",") if n < 10 ** 8 else sn(n)


def pct(v, digits=1):
    return ("%%.%df%%%%" % digits) % (v * 100.0)


def mult(v):
    return "x%.3g" % v


def clock(secs):
    secs = int(max(0, secs))
    d, rest = divmod(secs, 86400)
    h, rest = divmod(rest, 3600)
    mi, s = divmod(rest, 60)
    if d:
        return "%dd %dh %dm" % (d, h, mi)
    if h:
        return "%dh %02dm" % (h, mi)
    if mi:
        return "%dm %02ds" % (mi, s)
    return "%ds" % s


def report(m, now=None):
    b, pb, gb = m.bonus(), m.pbonus(), m.gbonus()
    out = []
    # ---- time
    wasted = m.play_secs
    out.append(("Time", [
        ("Time at the machine", clock(wasted), "Seconds the slot machine was open, over all your runs."),
        ("Time skipped with Fish coins", "%s (%d skips)" % (clock(m.skipped_secs), m.skips), "What the Fishing page's time skips jumped over."),
        ("Spins", whole(m.spins), "Every pull of the lever, free spins included."),
        ("Spins a minute (on average)", "%.1f" % (m.spins / max(1.0, wasted / 60.0)), "Spins divided by the time at the machine."),
        ("Ascensions / Transcends", "%d / %d" % (m.asc_total, m.transcends), "Every start over for Clover tokens / for Aether."),
        ("Power-up orbs caught", whole(m.orbs_taken), "Orbs you clicked."),
        ("Loans taken / repaid / lost games", "%d / %d / %d" % (m.loans_taken, m.loans_repaid, m.games_lost), "The loan sharks and you."),
    ]))
    # ---- income
    omega = m.omega()
    extra = b["collector"] * len(m.owned) + b["industry"] * m.generators() + b["per_ascension"] * m.ascensions
    tok = 1 + su.TOKEN_PER_LIFETIME * m.claimed
    frenzy = m.frenzy_mult()
    out.append(("Income (credits a second)", [
        ("Generators, before any multiplier", sn(int(b["income_flat"])), "The Generators and Beyond upgrades you own, added up."),
        ("Upgrades: income bonus", "+" + pct(b["income_pct"] + 0.0), "Marketing, Franchise and the other income upgrades."),
        ("Prestige web: income bonus", "+" + pct(pb["income_pct"]), "Fortune and Machine nodes, and your trinkets."),
        ("Collector / Industry / Overclock", "+" + pct(extra), "%d upgrades, %d generators and %d ascensions give a bit each." % (len(m.owned), m.generators(), m.ascensions)),
        ("Clover tokens", mult(tok), "Every token you ever earned (%d) adds %s." % (m.claimed, pct(su.TOKEN_PER_LIFETIME))),
        ("Omega machine", mult(omega), "x2 once you own the Omega machine."),
        ("Giga upgrades", mult(gb["income_mult"]), "The Aether upgrades."),
        ("Frenzy power-up", mult(frenzy), "Only while a Frenzy runs."),
        ("All multipliers together", mult(m.income_mult()), "(1 + upgrades + web + extras) x tokens x Omega x giga x frenzy."),
        ("Income from generators", sn(int(m.flat_income())) + " a second", "Generators x all multipliers."),
        ("Interest", "%s a second (%s of your credits)" % (sn(int(m.interest_rate() * m.credits)), "%.4f%% a second" % (m.interest_rate() * 100)), "A share of the credits you hold."),
        ("Income, in all", sn(int(m.income())) + " a second", "What the top of the screen shows."),
        ("Every spin also pays", "%s seconds of income (%s)" % ("%.2g" % b["spin_secs"], sn(m.spin_bonus())), "The Pocket change upgrades."),
    ]))
    # ---- payouts
    sym = m.sym_mults()
    kinds = m.kind_mults()
    rows = [("Bet per pattern / patterns / total bet", "%s / %d / %s" % (whole(m.bet), m.lines, whole(m.total_bet())), "Every pattern is its own bet."),
            ("Win bonus: upgrades", "+" + pct(b["win_pct"]), "Pays-more upgrades."),
            ("Win bonus: prestige web", "+" + pct(pb["win_pct"]), "Winnings nodes (and trinkets)."),
            ("Win bonus: giga", "+" + pct(gb["win_pct"]), "The Aether upgrades."),
            ("Omega machine / giga win multiplier", "%s / %s" % (mult(omega), mult(gb["win_mult"])), "Doubles / multiplies every win."),
            ("Grid factor (%dx%d, %d patterns)" % (m.cols, m.rows, len(m.patterns)), mult(m.grid_factor()), "Bigger grids pay a little less per pattern, plus 3% a step."),
            ("Every win pays", mult(m.pay_mult()), "All of the above multiplied together."),
            ("Rows / other shapes / columns", "%s / %s / %s" % (mult(kinds["row"]), mult(kinds["diag"]), mult(kinds["col"])),
             "Row specialist, Diagonal ace and Column crusher%s." % ("" if m.vertical else " (columns need the Vertical matches upgrade)")),
            ("Chance to double a win (lucky)", pct(m.lucky_chance()), "Luck upgrades and nodes."),
            ("Chance of a x5 jackpot win", pct(min(1.0, b["jackpot"] + pb["jackpot"] + 0.0), 2), "Jackpot chance upgrades."),
            ("Chance of a free spin", pct(min(1.0, b["free_spin"] + pb["free_spin"] + gb.get("free_spin", 0.0)), 2), "A spin that costs nothing."),
            ("Cashback / bet insurance", "%s / %s" % (pct(m.cashback_share()), pct(b["refund"])), "Part of a lost bet that comes back / part of every bet."),
            ("Streak / comeback / combo", "%s / %s / %s" % (pct(b["streak"], 2), pct(b["comeback"], 2), pct(b["combo"], 2)), "Per win in a row / per lost spin in a row / per extra pattern."),
            ("Soft pity luck boost now", "%s after %d dead spins (%d dead now)" % (pct(m.pity_chance(), 0), max(1, sm.PITY_AFTER - int(b["pity_early"])), m.loss_run),
             "Long dry runs are rescued with a growing chance."),
            ("Expected return (money back per credit bet)", "%.1f%%" % (m.return_to_player() * m.pay_mult() * 100.0), "Worked out exactly from the reels; over 100% is how the game lets you grow.")]
    out.append(("Payouts", rows))
    pays = []
    for name in reversed(sm.ALL_SYMBOLS):
        if name in m.symbols:
            f = sym.get(name, 1.0)
            pays.append(("%s (three in a row)" % name.capitalize(), "%s per pattern" % whole(int(round(sm.PAYOUT[name] * m.bet * m.pay_mult() * f))),
                         "Base x%d x bet %s x symbol bonus %s x every win %s." % (sm.PAYOUT[name], whole(m.bet), mult(f), mult(m.pay_mult()))))
    pays.append(("Two cherries at the start", "%s per pattern" % whole(int(round(m.two_cherries() * m.bet * m.pay_mult() * sym["cherry"]))), "x%d the bet." % m.two_cherries()))
    pays.append(("4 / 5 / 6 / 7 in a row", "x%d / x%d / x%d / x%d" % (sm.RUN_MULT[4], sm.RUN_MULT[5], sm.RUN_MULT[6], sm.RUN_MULT[7]), "Only on a grid wider than 3."))
    out.append(("What a pattern pays now", pays))
    # ---- prestige
    nxt = su.credits_for_token(m.claimed, b["token_pct"] + pb["token_pct"] + gb["token_pct"])
    out.append(("Prestige", [
        ("Clover tokens (spent + unspent / earned in all)", "%d / %d" % (m.claimed, m.tokens_total), "Tokens earned in all your runs."),
        ("Tokens an ascension would give now", str(m.token_gain()), "Worked out from this run alone. The first token needs a run worth %s; every token you own makes the next one x%s dearer." % (sn(su.TOKEN_DIVISOR), ("%g" % su.TOKEN_GROWTH))),
        ("Credits this run is worth", sn(int(m.run_best)), "What the next ascension is worked out from (all runs together: %s)." % sn(int(m.banked + m.run_best))),
        ("Next token needs", sn(int(nxt)) + " in one run", "Cheaper with the token bonuses, dearer with every token you own."),
        ("Token bonus (upgrades / web / giga)", "%s / %s / %s" % (pct(b["token_pct"], 0), pct(pb["token_pct"], 0), pct(gb["token_pct"], 0)), "More tokens per ascension."),
        ("Prestige nodes owned", "%d of %d" % (len(m.nodes), len(su.NODES) - 1), "The nodes of the prestige web."),
        ("Aether (to spend / earned in all)", "%d / %d" % (m.aether, m.aether_all), "From Transcends."),
        ("Upgrades owned", "%d of %d (best %d)" % (len(m.owned), len(su.UPGRADES), m.best_owned), "Regular upgrades."),
    ]))
    # ---- lifetime
    out.append(("Lifetime", [
        ("Credits bet", sn(m.spent), "All the credits that went into the machine."),
        ("Credits won", sn(m.won), "All wins together."),
        ("Biggest win", sn(m.biggest), ""),
        ("Earned by income", sn(m.passive), "Generators, interest, offline income."),
        ("Spent on upgrades (this run)", sn(m.spent_on_upgrades), ""),
        ("Best this run was worth", sn(m.run_best), "Credits plus upgrades bought."),
    ]))
    # ---- the other systems
    g, f, c = m.garden, m.fish, m.crafting
    extra_rows = []
    if g.unlocked:
        extra_rows += [("Garden: harvested / crossbred / crops found", "%s / %d / %d of %d" % (whole(g.harvested), g.bred, len(g.codex), len(sm.sg.CROPS)), "Materials grown, bench runs, codex."),
                       ("Garden speed / yield / mutation", "%s / %s / %s" % (mult(1 + pb["garden_speed"]), mult(1 + pb["garden_yield"]), "+" + pct(pb["garden_mut"], 0)), "Prestige web, upgrades and trinkets.")]
    if f.unlocked:
        extra_rows += [("Fishing: fish caught / codex", "%s / %d" % (whole(f.fish_total), f.codex_count()), ""),
                       ("Fish coins made in all / now", "%s / %s" % (sn(f.coins_total), sn(f.coins)), ""),
                       ("Fishing luck / sell bonus / auto-fisher", "+%s / +%s / +%s" % (pct(pb["fish_luck"], 0), pct(pb["fish_coin"], 0), pct(pb["fish_auto"], 0)), "")]
    if c.unlocked:
        extra_rows += [("Crafting: trinkets made", "%d of %d" % (len(c.crafted), len(scr.TRINKETS)), ""),
                       ("Trinket power / craft speed / saving", "+%s / +%s / %s" % (pct(pb["trinket_power"], 0), pct(pb["craft_speed"], 0), pct(min(0.6, pb["craft_save"]), 0)), ""),
                       ("Worn trinkets", ", ".join(scr.TRINKET[t][1] for t in c.worn) or "none", "At most %d at a time." % scr.MAX_WORN)]
    if m.gacha_open():
        ga = m.gacha
        src = ga.sources
        act = [sga.BLESSING[b][1] for i, b in enumerate(ga.slots) if b and b in sga.BLESSING and ga.is_on(i)]
        extra_rows += [("Shrine: wishes / 5-star / 4-star", "%s / %d / %d" % (whole(ga.pulls), ga.five, ga.four), "Wishes made, and the 5 and 4 star blessings that came."),
                       ("Wishes since the last 5-star", "%d of %d (soft pity from %d)" % (ga.pity5, sga.HARD_PITY, max(1, sga.SOFT_PITY - int(round(pb["gacha_pity"])))), "A 5-star is sure by the %dth wish." % sga.HARD_PITY),
                       ("Tickets found / now", "%s / %s" % (whole(ga.found), whole(ga.tickets)), "Big wins %s, fishing chests %s, harvests %s, given back %s." % (whole(src.get("win", 0)), whole(src.get("chest", 0)), whole(src.get("harvest", 0)), whole(src.get("back", 0)))),
                       ("Blessings seen / on now", "%d of %d / %s" % (len(ga.seen), len(sga.BLESSINGS), ", ".join(act) or "none"), "")]
    if extra_rows:
        out.append(("Garden, fishing, crafting and the Shrine", extra_rows))
    return out
