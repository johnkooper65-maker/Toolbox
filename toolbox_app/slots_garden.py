"""The garden of the slot machine: exotic crops that grow materials (meteorite, void particles, cookies ...). No tkinter in here.

The garden is unlocked by a node of the prestige web (the Greenhouse). Its plots grow while the Toolbox is open (and a while after it was closed).
Harvests give materials; some strong upgrades, prestige nodes and Aether upgrades cost materials on top of their normal price.
Rarer crops take longer to grow, and are only found by crossbreeding two crops. Sprouts (earned by selling materials) buy seeds, fertilizer and more."""
import math
import random
import time

MAX_PLOTS = 16
BASE_PLOTS = 4
OFFLINE_CAP = 24 * 3600                                 # the seconds the garden grows while the Toolbox is closed, at most
DROP_SEED = 0.25                                        # the chance that a harvest also gives a seed of the same crop
BASE_MUTATION = 0.02                                    # the chance that a harvest also gives a seed of a rarer crop
GROW_MULT = 2.5                                         # 36.2: everything takes this many times as long to grow as the times in CROPS (and the bench takes twice the average of its two crops)

# (id, name, material, tier, seconds to grow, yield low, yield high, shape, colour 1, colour 2, leaf colour, what it is)
CROPS = (
    ("copper", "Copper bloom", "Copper", 1, 45, 3, 5, "nugget", "#d9824a", "#ffc08a", "#5fbf5a", "Warm metal petals that ring when the wind blows."),
    ("iron", "Iron fern", "Iron", 1, 50, 3, 5, "nugget", "#8f99a6", "#d0d8e2", "#4aa86a", "Fronds as stiff as rebar."),
    ("cookie", "Cookie bush", "Cookies", 1, 55, 3, 6, "cookie", "#c98a4a", "#5a3416", "#6fc05a", "Nobody knows who baked them."),
    ("coal", "Coal lily", "Coal", 1, 60, 3, 5, "nugget", "#2c2c34", "#7a7a88", "#3f8f5a", "Blooms black and dusty."),
    ("glass", "Glass reed", "Glass", 1, 60, 3, 5, "shard", "#bfe8ff", "#ffffff", "#68c6b0", "Hollow stalks that whistle."),
    ("tin", "Tin tulip", "Tin", 1, 50, 3, 5, "ingot", "#aab4bd", "#e8eef2", "#5fbf6a", "Cups of dull, friendly metal."),
    ("salt", "Salt sage", "Salt", 1, 50, 3, 6, "crystal", "#f2f2f2", "#ffffff", "#7ac08a", "Grows best near tears."),
    ("sugar", "Sugar cane", "Sugar cubes", 1, 55, 3, 6, "cube", "#fff4f8", "#ffc8e4", "#8ad070", "Candy-striped, and the ants know."),
    ("clay", "Clay pot-plant", "Clay", 1, 60, 3, 5, "orb", "#c2714a", "#e8a27a", "#4ab06a", "Grows its own pot."),
    ("silver", "Silver vine", "Silver", 2, 150, 2, 4, "nugget", "#dfe6f2", "#ffffff", "#5ab88a", "Climbs anything that shines."),
    ("quartz", "Quartz cluster", "Quartz", 2, 170, 2, 4, "crystal", "#e6d6ff", "#ffffff", "#7a6fd0", "Grows in points, always facing the sun."),
    ("amber", "Amber drop-tree", "Amber", 2, 180, 2, 4, "gem", "#ffb23a", "#fff0b0", "#8ab84a", "Sticky fruit with something inside."),
    ("sapphire", "Sapphire sprout", "Sapphire", 2, 190, 2, 4, "gem", "#3a6bff", "#bfd4ff", "#3a9ac8", "Deep blue and shy."),
    ("cheese", "Moon cheese", "Moon cheese", 2, 200, 2, 4, "cookie", "#f4e27a", "#c9aa3a", "#9ac86a", "Smells a bit like a crater."),
    ("ruby", "Ruby rosehip", "Ruby", 2, 160, 2, 4, "gem", "#e0304a", "#ffc0c8", "#5a9a4a", "Red as a stop light, and sweet."),
    ("pearl", "Pearl pea", "Pearl", 2, 170, 2, 4, "orb", "#f4f0ff", "#ffffff", "#7ac8a8", "Five to a pod, all perfectly round."),
    ("jade", "Jade bamboo", "Jade", 2, 185, 2, 4, "gem", "#3acf9a", "#d0ffe8", "#2a9a6a", "Quiet, slow and very green."),
    ("honey", "Honey bloom", "Honey", 2, 195, 2, 4, "drop", "#ffc02a", "#fff0a0", "#9ac84a", "The bees plant it themselves."),
    ("gold", "Gold lily", "Gold", 3, 520, 2, 3, "nugget", "#ffd23f", "#fff2a0", "#6fc05a", "The classic."),
    ("meteorite", "Meteor moss", "Meteorite", 3, 560, 2, 3, "meteor", "#6a5a52", "#ff7a1a", "#4a7a6a", "Falls from the sky, then grows from the ground."),
    ("emerald", "Emerald ivy", "Emerald", 3, 600, 2, 3, "gem", "#2fdc7a", "#c8ffd8", "#2a9a5a", "Green on green."),
    ("obsidian", "Obsidian thorn", "Obsidian", 3, 640, 2, 3, "shard", "#241a38", "#8a6cff", "#4a3a7a", "Sharp enough to cut a thought."),
    ("sunstone", "Sunstone daisy", "Sunstone", 3, 680, 2, 3, "orb", "#ffb040", "#fff0a0", "#9ad04a", "Stays warm all night."),
    ("platinum", "Platinum poppy", "Platinum", 3, 540, 2, 3, "ingot", "#e4eaf2", "#ffffff", "#5ab88a", "Too heavy to blow in the wind."),
    ("diamond", "Diamond daisy", "Diamond", 3, 620, 2, 3, "gem", "#aef0ff", "#ffffff", "#6ac8a0", "Loves pressure."),
    ("mythril", "Mythril mint", "Mythril", 3, 660, 2, 3, "ingot", "#6ad0d8", "#e0ffff", "#3a9a9a", "Light as a leaf, hard as a dragon."),
    ("lava", "Lava lotus", "Lava", 3, 700, 2, 3, "flame", "#ff5a1a", "#ffd070", "#8a4a2a", "Floats on its own pond of magma."),
    ("void", "Void bloom", "Void particles", 4, 1500, 1, 3, "void", "#16002a", "#a04cff", "#3a2a6a", "A flower-shaped hole in the afternoon."),
    ("time", "Chrono fern", "Time fragments", 4, 1650, 1, 3, "clock", "#5aa8ff", "#e8f4ff", "#3a6ab0", "Some fronds are already tomorrow's."),
    ("plasma", "Plasma pepper", "Plasma", 4, 1800, 1, 3, "flame", "#ff4aa0", "#ffd8f0", "#7a3a8a", "Hot enough to be a different state of matter."),
    ("neutron", "Neutron nettle", "Neutron scrap", 4, 1950, 1, 3, "star", "#bfe8ff", "#ffffff", "#4a6a9a", "A teaspoon of it weighs a mountain."),
    ("dream", "Dreamcap", "Dream dust", 4, 2100, 1, 3, "orb", "#c8a8ff", "#ffffff", "#a07ad8", "Grows best while you are not looking."),
    ("storm", "Storm thistle", "Captured lightning", 4, 1600, 1, 3, "bolt", "#ffe14a", "#ffffff", "#6a8ac8", "Crackles when you water it."),
    ("ghost", "Ghost orchid", "Ectoplasm", 4, 1750, 1, 3, "drop", "#9affc8", "#ffffff", "#7ac8b8", "You see it better with your eyes closed."),
    ("nebula", "Nebula nasturtium", "Nebula gas", 4, 2000, 1, 3, "swirl", "#8a5aff", "#ff8ad8", "#6a4ab8", "Blooms in a cloud of its own colour."),
    ("antimatter", "Antimatter orchid", "Antimatter", 5, 5200, 1, 2, "swirl", "#ff3a4a", "#3affff", "#8a3a5a", "Do not plant next to the regular orchid."),
    ("dark", "Dark matter dandelion", "Dark matter", 5, 5800, 1, 2, "void", "#05050a", "#5a5aff", "#2a2a5a", "Makes up most of the garden, and nobody saw it."),
    ("aether", "Aether rose", "Aether dust", 5, 6400, 1, 2, "gem", "#9aa8ff", "#ffffff", "#7a8ae0", "Its petals are made of the sky above the clouds."),
    ("starlight", "Starlight sunflower", "Starlight", 5, 7000, 1, 2, "star", "#fff6a0", "#ffffff", "#c8d84a", "Follows the stars instead of the sun."),
    ("phoenix", "Phoenix fern", "Phoenix feathers", 5, 6000, 1, 2, "feather", "#ff7a2a", "#ffe070", "#c8643a", "Burns down every winter and comes back bigger."),
    ("dragon", "Dragonfruit tree", "Dragon scales", 5, 6600, 1, 2, "shard", "#3acf5a", "#b0ffb8", "#2a8a4a", "The fruit has a tiny, angry face."),
    ("philosopher", "Alchemist's ivy", "Philosopher's stone", 5, 7400, 1, 2, "gem", "#d0182a", "#ffd0a0", "#8a4a5a", "Turns other plants into slightly better plants."),
    ("singularity", "Singularity seed", "Singularity", 6, 16000, 1, 1, "swirl", "#000000", "#ffffff", "#5a5a6a", "A seed with all of the garden folded into it."),
    ("infinity", "Infinity bloom", "Infinity", 6, 18000, 1, 1, "infinity", "#7af0ff", "#ffffff", "#4ab8c8", "Always about to finish blooming."),
    ("reality", "Reality shard vine", "Reality shards", 6, 20000, 1, 1, "cube", "#ff5aff", "#5affff", "#7a4ac8", "If you stare, the garden stares back."),
    ("bigbang", "Big Bang bulb", "Big Bang", 6, 19000, 1, 1, "star", "#ffffff", "#ffb030", "#d8c86a", "It only ever blooms once, and loudly."),
    ("multiverse", "Multiverse vine", "Parallel worlds", 6, 21000, 1, 1, "orb", "#8a5aff", "#5affd8", "#6a5ac8", "Every leaf is from a slightly different garden."),
    ("goldcookie", "Golden cookie tree", "Golden cookies", 6, 22000, 1, 1, "cookie", "#ffd23f", "#fff0a0", "#e8c84a", "The reason for the whole garden, some say."),
)
# 36.3: sixteen more crops (the older 50 stay as they were, and everything that was worked out from them keeps its materials: see BASE_IDS)
BASE_IDS = tuple(c[0] for c in CROPS)
CROPS = CROPS + (
    ("topaz", "Topaz thistle", "Topaz", 2, 175, 2, 4, "gem", "#ffb84a", "#fff0c0", "#7ab84a", "Sun in a very small, very pointy cup."),
    ("opal", "Opal orchid", "Opal", 2, 185, 2, 4, "orb", "#e8f4ff", "#ff9ad8", "#6ac8a0", "Changes colour when you stop looking."),
    ("bronze", "Bronze bell-bush", "Bronze", 2, 165, 2, 4, "ingot", "#c8803a", "#f0b878", "#5ab070", "Rings once a week, always at breakfast."),
    ("peppermint", "Peppermint pinwheel", "Peppermint", 2, 180, 2, 4, "cookie", "#ff5a6a", "#ffffff", "#7ac86a", "Cools your hands and warms your heart."),
    ("onyx", "Onyx ivy", "Onyx", 3, 590, 2, 3, "shard", "#14141c", "#6a6a8a", "#3a6a5a", "Grows exactly as dark as it is shy."),
    ("moonstone", "Moonstone mallow", "Moonstone", 3, 630, 2, 3, "orb", "#dce8ff", "#9ab0ff", "#6ab0b0", "Only opens when the tide is in."),
    ("cobalt", "Cobalt cattail", "Cobalt", 3, 570, 2, 3, "ingot", "#2a5aff", "#a8c0ff", "#4a9a8a", "Blue as a very deep thought."),
    ("rosequartz", "Rose quartz rose", "Rose quartz", 3, 610, 2, 3, "crystal", "#ffb0c8", "#ffffff", "#6aa86a", "Smells like a postcard."),
    ("aurora", "Aurora aster", "Aurora ribbons", 4, 1850, 1, 3, "swirl", "#4affb8", "#ff7ad9", "#4a8ab8", "Wears the northern lights as a hat."),
    ("echo", "Echo fern", "Echoes", 4, 1700, 1, 3, "clock", "#a0c8ff", "#ffffff", "#5a7ab8", "Grows twice, a little later."),
    ("magma", "Magma marigold", "Magma", 4, 1950, 1, 3, "flame", "#e8421a", "#ffd23f", "#8a4a2a", "Warms the soil, and the neighbours' nerves."),
    ("comet", "Comet cactus", "Comet dust", 5, 6100, 1, 2, "star", "#bfe8ff", "#ff9a3a", "#5aa88a", "Leaves a tail wherever it goes. It does not go anywhere."),
    ("chronos", "Chronos clover", "Time loops", 5, 6900, 1, 2, "clock", "#e8c8ff", "#5aa8ff", "#7ab86a", "Four leaves, four Tuesdays."),
    ("celestial", "Celestial lily", "Heavenly light", 5, 7200, 1, 2, "star", "#fff4c0", "#ffd23f", "#c8d86a", "Opens when somebody wishes on it."),
    ("omniscient", "Omniscient orchid", "Knowledge", 6, 20500, 1, 1, "infinity", "#c8a8ff", "#ffffff", "#5a5ac8", "It already knows what you will plant next."),
    ("worldtree", "World tree seedling", "World tree sap", 6, 23000, 1, 1, "star", "#7aff8a", "#ffe14a", "#2a9a4a", "Every garden is a branch of it."),
)
CROP = {c[0]: c for c in CROPS}
CROP_IDS = tuple(c[0] for c in CROPS)
TIER_NAMES = {1: "Common", 2: "Uncommon", 3: "Rare", 4: "Epic", 5: "Legendary", 6: "Mythic"}
TIER_COLORS = {1: "#c8d0dc", 2: "#7dff8a", 3: "#5ec8ff", 4: "#c58bff", 5: "#ffb23a", 6: "#ff6bd0"}


def name(cid):
    return CROP[cid][1]


def mat_name(cid):
    return CROP[cid][2]


def tier(cid):
    return CROP[cid][3]


def by_tier(t):
    return [c[0] for c in CROPS if c[3] == t]


def by_tier_base(t):
    """The crops of a tier that the garden had before 36.3 (what things worked out in older versions use, so that their materials stay the same)."""
    return [c for c in BASE_IDS if CROP[c][3] == t]


# what two crops make (a recipe is a pair, in any order): the child is always one tier above one of its parents
RECIPES = {
    frozenset(("copper", "iron")): "silver", frozenset(("glass", "coal")): "quartz", frozenset(("cookie", "glass")): "amber",
    frozenset(("iron", "glass")): "sapphire", frozenset(("cookie", "iron")): "cheese",
    frozenset(("silver", "amber")): "gold", frozenset(("quartz", "cheese")): "meteorite", frozenset(("sapphire", "glass")): "emerald",
    frozenset(("coal", "sapphire")): "obsidian", frozenset(("amber", "cheese")): "sunstone",
    frozenset(("obsidian", "meteorite")): "void", frozenset(("gold", "sapphire")): "time", frozenset(("gold", "sunstone")): "plasma",
    frozenset(("meteorite", "emerald")): "neutron", frozenset(("emerald", "sunstone")): "dream",
    frozenset(("void", "plasma")): "antimatter", frozenset(("void", "neutron")): "dark", frozenset(("time", "dream")): "aether",
    frozenset(("plasma", "dream")): "starlight",
    frozenset(("antimatter", "dark")): "singularity", frozenset(("time", "aether")): "infinity", frozenset(("neutron", "starlight")): "reality",
    frozenset(("starlight", "cookie")): "goldcookie",
    # the newer crops
    frozenset(("copper", "clay")): "ruby", frozenset(("salt", "glass")): "pearl", frozenset(("tin", "coal")): "jade", frozenset(("sugar", "cookie")): "honey",
    frozenset(("silver", "pearl")): "platinum", frozenset(("quartz", "ruby")): "diamond", frozenset(("sapphire", "jade")): "mythril", frozenset(("ruby", "amber")): "lava",
    frozenset(("platinum", "sapphire")): "storm", frozenset(("pearl", "obsidian")): "ghost", frozenset(("diamond", "mythril")): "nebula",
    frozenset(("lava", "plasma")): "phoenix", frozenset(("lava", "neutron")): "dragon", frozenset(("platinum", "time")): "philosopher",
    frozenset(("phoenix", "starlight")): "bigbang", frozenset(("dragon", "philosopher")): "multiverse",
    # 36.3
    frozenset(("clay", "sugar")): "topaz", frozenset(("salt", "sugar")): "opal", frozenset(("copper", "tin")): "bronze", frozenset(("sugar", "tin")): "peppermint",
    frozenset(("jade", "honey")): "onyx", frozenset(("pearl", "quartz")): "moonstone", frozenset(("sapphire", "silver")): "cobalt", frozenset(("ruby", "pearl")): "rosequartz",
    frozenset(("moonstone", "diamond")): "aurora", frozenset(("cobalt", "gold")): "echo", frozenset(("lava", "sunstone")): "magma",
    frozenset(("aurora", "neutron")): "comet", frozenset(("echo", "time")): "chronos", frozenset(("aurora", "dream")): "celestial",
    frozenset(("comet", "chronos")): "omniscient", frozenset(("celestial", "dragon")): "worldtree",
}
CHILD_RECIPE = {v: tuple(sorted(k)) for k, v in RECIPES.items()}


def grow_seconds(cid):
    """How long a crop takes to grow (before the sprinklers and the prestige web)."""
    return CROP[cid][4] * GROW_MULT


def breed_seconds(a, b):
    """How long the bench needs to cross two crops: twice the average growing time of the two, so the sum of both."""
    return float(grow_seconds(a) + grow_seconds(b))


def sell_price(cid):
    """Sprouts for one material."""
    return {1: 3, 2: 11, 3: 36, 4: 120, 5: 400, 6: 1500}[tier(cid)]


# ---- the fertilizer: (id, name, price in sprouts, what it does)
FERTS = (
    ("quick", "Quick-grow", 15, "The plant grows twice as fast."),
    ("rich", "Rich soil", 25, "Twice the harvest."),
    ("lucky", "Lucky compost", 20, "The harvest always gives a seed back, and often two."),
    ("mutagen", "Mutagen", 60, "The harvest has a big chance of a seed of a rarer crop."),
    ("instant", "Instant-grow", 120, "The plant is ready at once."),
    ("turbo", "Turbo-grow", 40, "The plant grows four times as fast."),
    ("jumbo", "Jumbo soil", 75, "Three times the harvest."),
    ("seedy", "Seed magnet", 45, "The harvest always gives two seeds back."),
)
FERT = {f[0]: f for f in FERTS}
FERT_COLORS = {"quick": "#7dff8a", "rich": "#ffb23a", "lucky": "#5ec8ff", "mutagen": "#c58bff", "instant": "#ffe14a", "turbo": "#ff7a3a", "jumbo": "#ff6bd0",
               "seedy": "#9ad0ff"}

SEED_PRICE = {1: 6, 2: 45}                                # what a seed costs in sprouts, by tier
SHOP_SEEDS = ("copper", "iron", "cookie", "coal", "glass", "tin", "salt", "sugar", "clay")      # 36.2: the trader sells only the nine first-tier crops (every rarer crop is found by crossbreeding)


def shop_sells(cid):
    return cid in SHOP_SEEDS

# ---- things that are bought once or in steps: (id, name, [prices in sprouts], text)
UPGRADES = (
    ("beds", "Raised beds", [120, 300, 700], "Two more plots (three times)."),
    ("bench", "Second bench", [400], "A second place to crossbreed."),
    ("sprinkler", "Sprinklers", [150, 400, 1000], "Everything grows 10% faster (three times)."),
    ("harvester", "Auto-harvester", [500], "Ripe plants are picked by themselves."),
    ("planter", "Auto-planter", [800], "A harvested plot is planted again with the same crop, when you have the seed."),
    # 36.3
    ("seller", "Auto-seller", [350, 1500], "Sells the materials you have too many of by itself (you choose how many it keeps). Level 2 gets 20% more sprouts."),
    ("scarecrow", "Scarecrow", [200, 600, 1500, 4000], "Harvests are 10% bigger (four times)."),
    ("compost", "Compost heap", [300, 900, 2500], "Every harvest also gives 2 sprouts per level."),
    ("seedbank", "Seed bank", [500, 1500, 5000], "6% more chance of a seed of the same crop on every harvest (three times)."),
    ("hotbed", "Hotbed", [1000, 3000, 9000], "The benches work 20% faster (three times)."),
)
UPGRADE = {u[0]: u for u in UPGRADES}

# ---- 36.3: the Heirlooms: permanent farming upgrades (they are never taken away: not by an Ascend, not by a Transcend)
# (id, name, max level, first price in sprouts, price growth, effect key, value per level, text)
HEIRLOOMS = (
    ("h_roots", "Deep roots", 4, 2500, 3.0, "plots", 1, "One more plot per level."),
    ("h_sun", "Everlasting sun", 10, 800, 1.7, "speed", 0.08, "Everything grows {p}% faster."),
    ("h_fat", "Fat harvest", 10, 900, 1.75, "yield", 0.12, "Harvests are {p}% bigger."),
    ("h_stall", "Market stall", 10, 700, 1.7, "sell", 0.10, "Materials sell for {p}% more sprouts."),
    ("h_heir", "Seed heir", 8, 1200, 1.8, "seed", 0.05, "{p}% more chance of a seed of the same crop on a harvest."),
    ("h_genes", "Wild genes", 10, 1500, 1.8, "mut", 0.02, "{p}% more chance of a seed of a rarer crop."),
    ("h_bench", "Ancient bench", 8, 2000, 1.9, "bench", 0.15, "The benches work {p}% faster."),
    ("h_pocket", "Pocket sprouts", 10, 600, 1.65, "sprouts", 4, "{v} sprouts for every harvest."),
    ("h_twice", "Twice as nice", 10, 3000, 2.0, "double", 0.03, "{p}% chance that a harvest counts twice."),
    ("h_cheap", "Cheap seeds", 6, 1000, 2.0, "cheap", 0.05, "Seeds and fertilizer cost {p}% less."),
    ("h_keeper", "Golden can", 5, 5000, 2.5, "speed", 0.05, "Everything grows {p}% faster."),
    ("h_fairy", "Fertilizer fairy", 8, 2500, 1.9, "fairy", 0.04, "{p}% chance that a fertilizer is not used up."),
)
HEIR = {h[0]: h for h in HEIRLOOMS}
KEEP_CHOICES = (0, 10, 25, 50, 100, 250, 1000)


def heir_price(hid, level):
    h = HEIR[hid]
    return int(round(h[3] * h[4] ** level))


def heir_text(hid):
    h = HEIR[hid]
    return h[7].format(p="%g" % round(h[6] * 100, 3), v="%g" % h[6])

# ---- skins of the garden: (id, name, price, text)
SKINS = (
    ("meadow", "Meadow", 0, "A sunny field."),
    ("night", "Night garden", 150, "Fireflies and a big moon."),
    ("desert", "Desert oasis", 250, "Hot sand and a few palms."),
    ("winter", "Winter garden", 300, "Snow on the soil. Of course the plants don't mind."),
    ("crystal", "Crystal cave", 400, "Glowing rock and dripping light."),
    ("alien", "Alien jungle", 600, "Purple sky, two moons."),
)
SKIN = {s[0]: s for s in SKINS}


# ------------------------------------------------------------------------------------------------ what the materials are needed for
def _crop_at(tier_no, i, new=False):
    ids = by_tier(tier_no) if new else by_tier_base(tier_no)
    return ids[i % len(ids)]


def _build_costs():
    """{kind: {id: {material: count}}}: the strong upgrades (and nodes, and Aether upgrades) that need materials on top of their price."""
    from toolbox_app import slots_meta as meta
    from toolbox_app import slots_upgrades as su
    up, nodes, giga = {}, {}, {}
    last = {}
    for u in su.UPGRADES:
        last[u["family"]] = max(last.get(u["family"], 0), u["tier"])
    fam_index = {}
    for u in su.UPGRADES:                                    # (the families of 36.3 come after the older ones, so that the older ones keep their materials)
        if u["family"] not in su.NEW_FAMILY_KEYS:
            fam_index.setdefault(u["family"], len(fam_index))
    for u in su.UPGRADES:
        fam_index.setdefault(u["family"], len(fam_index))
    def tier_for(cost):                                     # the dearer the upgrade, the rarer the material
        return max(1, min(6, 1 + int(math.log10(max(10, cost)) / 11.5)))

    def mat(u, i, extra=0):
        t = tier_for(u["cost"])
        new = u["family"] in su.NEW_FAMILY_KEYS
        m = {_crop_at(t, i + extra, new): 1 + (t + 1) // 2}
        if t >= 3:                                           # the really strong ones also want a second, different material
            m[_crop_at(t - 1, i + extra + 3, new)] = 1 + t // 2
        return m
    for u in su.UPGRADES:
        fam, t, uid = u["family"], u["tier"], u["id"]
        i = fam_index[fam]
        if fam == "omega":
            up[uid] = {"void": 5, "time": 5, "dark": 3, "goldcookie": 1}
        elif uid.startswith("sym_"):
            up[uid] = {"sym_star": {"silver": 3, "glass": 4}, "sym_horseshoe": {"iron": 6, "gold": 1}, "sym_heart": {"cookie": 10, "amber": 3, "sugar": 5},
                       "sym_crown": {"gold": 4, "sunstone": 2}}[uid]
        elif fam.startswith("bey"):
            if t >= 5:
                up[uid] = mat(u, i, t)
        elif u["kind"] == "gen":
            if t >= 7:
                up[uid] = mat(u, i)
        elif fam == "refill":
            pass
        elif t == last[fam] and t >= 5:
            up[uid] = mat(u, i)
    for nid, n in su.NODES.items():
        ring, br = n["ring"], n["branch"]
        if nid == su.TRANSCEND_NODE:
            nodes[nid] = {"singularity": 1, "reality": 1, "infinity": 1}
        elif br >= 0 and ring in (7, 8):
            new = br >= su.OLD_BRANCHES                       # (the arms of 36.3 draw from all the crops)
            nodes[nid] = {_crop_at(3 if ring == 7 else 4, br, new): 2 + (ring - 7), _crop_at(2, br + ring, new): 3}
    mats = (({"gold": 3}), ({"sunstone": 3}), ({"meteorite": 3}), ({"emerald": 3}), ({"void": 2}), ({"time": 2}), ({"plasma": 2}), ({"dark": 2}),
            ({"aether": 1, "antimatter": 1}), ({"singularity": 1, "goldcookie": 1}))
    for g, m in zip(meta.GIGA_IDS, mats):
        giga[g] = m
    return {"upgrade": up, "node": nodes, "giga": giga}


_COSTS = None


def costs():
    global _COSTS
    if _COSTS is None:
        _COSTS = _build_costs()
    return _COSTS


def mats_for(kind, ident):
    """{material id: count} that something costs on top of its price ({} for most things)."""
    return costs().get(kind, {}).get(ident, {})


def mats_text(m):
    return ", ".join("%d %s" % (n, mat_name(c)) for c, n in m.items())


# ------------------------------------------------------------------------------------------------ the garden itself
class Garden:
    def __init__(self, rng=random):
        self.rng = rng
        self.harvest_hook = None                             # called with every harvest (the machine rolls a Wish ticket there)
        self.unlocked = False                                # set by the Greenhouse node of the prestige web (and kept for ever)
        self.sprouts = 30
        self.seeds = {"copper": 2, "cookie": 1}
        self.ferts = {"quick": 1}
        self.mats = {}
        self.plots = [None] * MAX_PLOTS                       # None or {"crop", "grown", "need", "ferts": [...]}
        self.bench = [None, None]                             # None or {"a", "b", "child", "left", "total"}
        self.levels = {u[0]: 0 for u in UPGRADES}
        self.heir = {h[0]: 0 for h in HEIRLOOMS}               # 36.3: the permanent upgrades
        self.keep = 25                                        # the Auto-seller keeps this many of every material
        self.auto_sold = 0                                    # sprouts the Auto-seller made
        self.skins = {"meadow"}
        self.skin = "meadow"
        self.codex = {"copper", "cookie"}                     # the crops seen so far (seeds had, or materials harvested)
        self.found = set()                                    # the recipes found (their child)
        self.harvested = 0
        self.bred = 0
        self.sold = 0
        self.best_tier = 1
        self.last_plant = {}                                  # plot index -> the crop that was planted there last (for the auto-planter)
        self.events = []                                      # strings for the screen: what the auto-harvester and the bench did
        self.at = time.time()

    # ---- numbers (the machine passes in what the prestige web adds)
    def hv(self, key):
        """What the Heirlooms add for an effect key."""
        return sum(self.heir.get(h[0], 0) * h[6] for h in HEIRLOOMS if h[5] == key)

    def plot_count(self, extra=0):
        return min(MAX_PLOTS, BASE_PLOTS + int(extra) + 2 * self.levels["beds"] + int(self.hv("plots")))

    def bench_count(self):
        return 1 + self.levels["bench"]

    def speed(self, bonus=0.0):
        return 1.0 + bonus + 0.10 * self.levels["sprinkler"] + self.hv("speed")

    # ---- planting and harvesting
    def free_plot(self, n_plots):
        for i in range(n_plots):
            if self.plots[i] is None:
                return i
        return None

    def plant(self, i, cid, n_plots):
        """Plant a seed on plot i. Returns True when it worked."""
        if not (0 <= i < n_plots) or self.plots[i] is not None or cid not in CROP or self.seeds.get(cid, 0) <= 0:
            return False
        self.seeds[cid] -= 1
        if self.seeds[cid] <= 0:
            del self.seeds[cid]
        self.plots[i] = {"crop": cid, "grown": 0.0, "need": float(grow_seconds(cid)), "ferts": []}
        self.last_plant[i] = cid
        self.codex.add(cid)
        return True

    def ready(self, i):
        p = self.plots[i]
        return p is not None and p["grown"] >= p["need"]

    def progress(self, i):
        p = self.plots[i]
        return 0.0 if p is None else min(1.0, p["grown"] / max(1.0, p["need"]))

    def fertilize(self, i, fid, n_plots):
        p = self.plots[i] if 0 <= i < n_plots else None
        if p is None or fid not in FERT or self.ferts.get(fid, 0) <= 0 or p["grown"] >= p["need"] or fid in p["ferts"]:
            return False
        if self.rng.random() >= self.hv("fairy"):
            self.ferts[fid] -= 1
            if self.ferts[fid] <= 0:
                del self.ferts[fid]
        p["ferts"].append(fid)
        if fid == "instant":
            p["grown"] = p["need"]
        return True

    def bench_speed(self, bonus=0.0, breed=0.0):
        """How fast the crossbreeding benches work: the growth speed times the crossbreeding speed (the Patient seed blessings and the like)."""
        return max(0.05, self.speed(bonus) * max(0.1, 1.0 + breed) * (1.0 + 0.20 * self.levels["hotbed"] + self.hv("bench")))

    def tick(self, dt, bonus=0.0, n_plots=BASE_PLOTS, breed=0.0):
        """Let everything grow for dt seconds (and the bench work). `bonus` is the speed the prestige web adds (0.25 = 25% faster)."""
        sp = self.speed(bonus)
        for i in range(min(n_plots, MAX_PLOTS)):
            p = self.plots[i]
            if p is not None and p["grown"] < p["need"]:
                p["grown"] = min(p["need"], p["grown"] + dt * sp * (2.0 if "quick" in p["ferts"] else 1.0) * (4.0 if "turbo" in p["ferts"] else 1.0))
        for k in range(self.bench_count()):
            b = self.bench[k]
            if b is not None and b["left"] > 0:
                b["left"] = max(0.0, b["left"] - dt * self.bench_speed(bonus, breed))

    def catch_up(self, secs, bonus=0.0, n_plots=BASE_PLOTS, breed=0.0):
        secs = max(0.0, min(OFFLINE_CAP, secs))
        if secs > 0:
            self.tick(secs, bonus, n_plots, breed)

    def harvest(self, i, yield_bonus=0.0, mut_bonus=0.0):
        """Pick a ripe plant. Returns {'crop', 'amount', 'seeds': {id: n}} or None."""
        if not self.ready(i):
            return None
        p = self.plots[i]
        cid = p["crop"]
        lo, hi = CROP[cid][5], CROP[cid][6]
        amount = self.rng.randint(lo, hi)
        mult = (2.0 if "rich" in p["ferts"] else 1.0) * (3.0 if "jumbo" in p["ferts"] else 1.0) * (1.0 + yield_bonus + 0.10 * self.levels["scarecrow"] + self.hv("yield"))
        if self.rng.random() < self.hv("double"):
            mult *= 2.0
        amount = max(1, int(round(amount * mult)))
        self.mats[cid] = self.mats.get(cid, 0) + amount
        got = {}
        lucky = "lucky" in p["ferts"]
        if lucky or self.rng.random() < DROP_SEED + 0.06 * self.levels["seedbank"] + self.hv("seed"):
            n = 1 + (1 if lucky and self.rng.random() < .5 else 0)
            got[cid] = got.get(cid, 0) + n
        if "seedy" in p["ferts"]:
            got[cid] = max(got.get(cid, 0), 2)
        chance = BASE_MUTATION + mut_bonus + self.hv("mut") + (0.30 if "mutagen" in p["ferts"] else 0.0)
        t = tier(cid)
        if t < 6 and self.rng.random() < chance:
            up = self.rng.choice(by_tier(t + 1))
            got[up] = got.get(up, 0) + 1
        for c, n in got.items():
            self.seeds[c] = self.seeds.get(c, 0) + n
            self.codex.add(c)
        self.codex.add(cid)
        self.plots[i] = None
        flat = 2 * self.levels["compost"] + int(self.hv("sprouts"))
        if flat:
            self.sprouts += flat
        self.harvested += amount
        self.best_tier = max(self.best_tier, t)
        res = {"crop": cid, "amount": amount, "seeds": got, "plot": i}
        if self.harvest_hook is not None:
            self.harvest_hook(res)
        return res

    def harvest_all(self, n_plots, yield_bonus=0.0, mut_bonus=0.0):
        out = []
        for i in range(min(n_plots, MAX_PLOTS)):
            r = self.harvest(i, yield_bonus, mut_bonus)
            if r:
                out.append(r)
        return out

    def auto_work(self, n_plots, yield_bonus=0.0, mut_bonus=0.0):
        """The auto-harvester and the auto-planter (call every second or so). Returns the harvests."""
        out = []
        if self.levels["harvester"]:
            out = self.harvest_all(n_plots, yield_bonus, mut_bonus)
        if self.levels["planter"]:
            for i in range(min(n_plots, MAX_PLOTS)):
                cid = self.last_plant.get(i)
                if self.plots[i] is None and cid and self.seeds.get(cid, 0) > 0:
                    self.plant(i, cid, n_plots)
        if self.levels["seller"]:
            self.auto_sell()
        return out

    def auto_sell(self):
        """The Auto-seller: sells every material above the amount it keeps (the rarest are sold first when the keeper's eye is on). Returns the sprouts made."""
        keep = max(0, int(self.keep))
        total = 0
        for cid in sorted(self.mats, key=lambda c: -tier(c)):
            extra = self.mats.get(cid, 0) - keep
            if extra > 0:
                total += self.sell(cid, extra, auto=True)
        self.auto_sold += total
        return total

    # ---- crossbreeding
    def child_of(self, a, b, mutation=0.0):
        """The crop that two crops make (the recipe, or a surprise)."""
        known = RECIPES.get(frozenset((a, b)))
        if known:
            return known
        lo, hi = sorted((tier(a), tier(b)))
        t = lo if self.rng.random() < 0.5 else hi
        if self.rng.random() < 0.10 + mutation and t < 6:
            t += 1
        return self.rng.choice(by_tier(t))

    def can_breed(self, a, b, slot=0):
        return (a != b and a in CROP and b in CROP and self.seeds.get(a, 0) > 0 and self.seeds.get(b, 0) > 0 and 0 <= slot < self.bench_count()
                and self.bench[slot] is None)

    def breed(self, a, b, slot=0, mutation=0.0):
        """Put two seeds on a bench. They are used up, and the bench makes the child's seeds (two of them) after a while."""
        if not self.can_breed(a, b, slot):
            return None
        for c in (a, b):
            self.seeds[c] -= 1
            if self.seeds[c] <= 0:
                del self.seeds[c]
        child = self.child_of(a, b, mutation)
        secs = breed_seconds(a, b)
        self.bench[slot] = {"a": a, "b": b, "child": child, "left": secs, "total": secs}
        return child

    def collect(self, slot=0):
        """Take what a finished bench made. Returns the child crop id (and the number of seeds) or None."""
        b = self.bench[slot] if 0 <= slot < len(self.bench) else None
        if b is None or b["left"] > 0:
            return None
        child = b["child"]
        self.seeds[child] = self.seeds.get(child, 0) + 2
        self.codex.add(child)
        new = child not in self.found and frozenset((b["a"], b["b"])) in RECIPES
        if new:
            self.found.add(child)
        self.bench[slot] = None
        self.bred += 1
        self.best_tier = max(self.best_tier, tier(child))
        return {"crop": child, "seeds": 2, "new": new}

    # ---- the shop and the market
    def sell_mult(self):
        return (1.0 + self.hv("sell")) * (1.2 if self.levels["seller"] >= 2 else 1.0)

    def sell(self, cid, n=1, auto=False):
        n = min(int(n), self.mats.get(cid, 0))
        if n <= 0:
            return 0
        self.mats[cid] -= n
        if self.mats[cid] <= 0:
            del self.mats[cid]
        gain = int(round(n * sell_price(cid) * self.sell_mult()))
        self.sprouts += gain
        self.sold += gain
        return gain

    def buy_seed(self, cid):
        price = SEED_PRICE.get(tier(cid)) if cid in SHOP_SEEDS else None
        if price is not None:
            price = max(1, int(round(price * max(0.4, 1.0 - self.hv("cheap")))))
        if price is None or self.sprouts < price:
            return None
        self.sprouts -= price
        self.seeds[cid] = self.seeds.get(cid, 0) + 1
        self.codex.add(cid)
        return price

    def buy_fert(self, fid):
        f = FERT.get(fid)
        price = None if f is None else max(1, int(round(f[2] * max(0.4, 1.0 - self.hv("cheap")))))
        if f is None or self.sprouts < price:
            return None
        self.sprouts -= price
        self.ferts[fid] = self.ferts.get(fid, 0) + 1
        return price

    def can_buy_heir(self, hid):
        h = HEIR.get(hid)
        return h is not None and self.heir.get(hid, 0) < h[2] and self.sprouts >= heir_price(hid, self.heir.get(hid, 0))

    def buy_heir(self, hid):
        if not self.can_buy_heir(hid):
            return None
        c = heir_price(hid, self.heir.get(hid, 0))
        self.sprouts -= c
        self.heir[hid] = self.heir.get(hid, 0) + 1
        return c

    def next_price(self, uid):
        u = UPGRADE.get(uid)
        lv = self.levels.get(uid, 0)
        return None if u is None or lv >= len(u[2]) else u[2][lv]

    def buy_upgrade(self, uid):
        price = self.next_price(uid)
        if price is None or self.sprouts < price:
            return None
        self.sprouts -= price
        self.levels[uid] += 1
        return price

    def buy_skin(self, sid):
        s = SKIN.get(sid)
        if s is None or sid in self.skins or self.sprouts < s[2]:
            return None
        self.sprouts -= s[2]
        self.skins.add(sid)
        return s[2]

    def set_skin(self, sid):
        if sid in self.skins:
            self.skin = sid
            return True
        return False

    # ---- materials
    def has(self, mats):
        return all(self.mats.get(c, 0) >= n for c, n in mats.items())

    def spend(self, mats):
        if not self.has(mats):
            return False
        for c, n in mats.items():
            self.mats[c] -= n
            if self.mats[c] <= 0:
                del self.mats[c]
        return True

    # ---- saving
    def to_dict(self):
        return {"unlocked": self.unlocked, "sprouts": self.sprouts, "seeds": dict(self.seeds), "ferts": dict(self.ferts), "mats": dict(self.mats),
                "plots": [dict(p, ferts=list(p["ferts"])) if p else None for p in self.plots], "bench": [dict(b) if b else None for b in self.bench],
                "levels": dict(self.levels), "heir": dict(self.heir), "keep": self.keep, "auto_sold": self.auto_sold, "skins": sorted(self.skins), "skin": self.skin, "codex": sorted(self.codex), "found": sorted(self.found),
                "harvested": self.harvested, "bred": self.bred, "sold": self.sold, "best_tier": self.best_tier,
                "last_plant": {str(k): v for k, v in self.last_plant.items()}, "at": time.time()}

    def load(self, data):
        """Read what to_dict() wrote (anything wrong is ignored)."""
        if not isinstance(data, dict):
            return

        def num(v, top=10 ** 12):
            return max(0, min(top, int(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else 0

        def counts(d, allowed):
            return {k: num(v) for k, v in d.items() if k in allowed and num(v) > 0} if isinstance(d, dict) else {}
        self.unlocked = data.get("unlocked") is True
        self.sprouts = num(data.get("sprouts", 30))
        self.seeds = counts(data.get("seeds"), CROP)
        self.ferts = counts(data.get("ferts"), FERT)
        self.mats = counts(data.get("mats"), CROP)
        lv = data.get("levels")
        for k in self.levels:
            self.levels[k] = min(len(UPGRADE[k][2]), num(lv.get(k, 0), 99)) if isinstance(lv, dict) else 0
        hl = data.get("heir")
        self.heir = {h[0]: (min(h[2], num(hl.get(h[0], 0), 99)) if isinstance(hl, dict) else 0) for h in HEIRLOOMS}
        kp = data.get("keep")
        self.keep = int(kp) if isinstance(kp, int) and not isinstance(kp, bool) and kp in KEEP_CHOICES else 25
        self.auto_sold = num(data.get("auto_sold"))
        plots = data.get("plots")
        self.plots = [None] * MAX_PLOTS
        if isinstance(plots, list):
            for i, p in enumerate(plots[:MAX_PLOTS]):
                if isinstance(p, dict) and p.get("crop") in CROP:
                    need = float(grow_seconds(p["crop"]))
                    g = p.get("grown", 0)
                    g = float(g) if isinstance(g, (int, float)) and not isinstance(g, bool) and g == g else 0.0
                    ferts = [f for f in p.get("ferts", []) if f in FERT] if isinstance(p.get("ferts"), list) else []
                    self.plots[i] = {"crop": p["crop"], "grown": max(0.0, min(need, g)), "need": need, "ferts": ferts}
        bench = data.get("bench")
        self.bench = [None, None]
        if isinstance(bench, list):
            for i, b in enumerate(bench[:2]):
                if isinstance(b, dict) and b.get("child") in CROP and b.get("a") in CROP and b.get("b") in CROP:
                    tot = breed_seconds(b["a"], b["b"])
                    left = b.get("left", tot)
                    left = float(left) if isinstance(left, (int, float)) and not isinstance(left, bool) and left == left else tot
                    self.bench[i] = {"a": b["a"], "b": b["b"], "child": b["child"], "left": max(0.0, min(tot, left)), "total": tot}
        sk = data.get("skins")
        self.skins = {s for s in sk if s in SKIN} | {"meadow"} if isinstance(sk, list) else {"meadow"}
        self.skin = data.get("skin") if data.get("skin") in self.skins else "meadow"
        cx = data.get("codex")
        self.codex = {c for c in cx if c in CROP} if isinstance(cx, list) else set()
        self.codex |= set(self.seeds) | set(self.mats)
        fd = data.get("found")
        self.found = {c for c in fd if c in RECIPES.values()} if isinstance(fd, list) else set()
        self.harvested, self.bred, self.sold = num(data.get("harvested")), num(data.get("bred")), num(data.get("sold"))
        self.best_tier = max(1, min(6, num(data.get("best_tier", 1), 6)))
        lp = data.get("last_plant")
        self.last_plant = {}
        if isinstance(lp, dict):
            for k, v in lp.items():
                if isinstance(k, str) and k.isdigit() and int(k) < MAX_PLOTS and v in CROP:
                    self.last_plant[int(k)] = v
        at = data.get("at")
        self.at = at if isinstance(at, (int, float)) and not isinstance(at, bool) else time.time()
