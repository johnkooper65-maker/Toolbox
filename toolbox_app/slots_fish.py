"""Fishing for the slot machine: 54 exotic fish, a reeling minigame, Fish coins, a tree of upgrades, cosmetics, baits and an in-game stock market.
No tkinter in here (the screen is tools/slots_fish_ui.py), so everything can be tested without a window.

Fishing opens with the "Fishing licence" node of the prestige web (36.2; it stays open for ever, also after a Transcend). The rarer the fish, the more Fish coins it is worth.
The Fish coins pay for the Fish tree (UPGRADES), the baits, the cosmetics (THEMES, BOBBERS) and the stocks of the market, and for the nodes of the
Fishing branch of the prestige web (which cost Clover tokens too)."""
import math
import random
import time

TIERS = ("Common", "Uncommon", "Rare", "Epic", "Legendary", "Mythic")
TIER_COLORS = ("#b8c2cc", "#6fe08a", "#4aa3ff", "#c78bff", "#ffb23a", "#ff5a7a")
TIER_VALUE = (1, 4, 15, 70, 410, 2850)                      # Fish coins for a fish of the size 1.0 (36.2: about half of what it was, fishing is slower now)
TIER_WEIGHT = (60.0, 26.0, 9.5, 3.6, 1.2, 0.3)
OFFLINE_CAP = 12 * 3600
HOOK_WINDOW = 1.0                                           # seconds to set the hook when a fish bites (36.2: it starts hard, the Wide bobber upgrades give time back)
WAIT_LOW, WAIT_HIGH = 1.8, 4.6                              # seconds before a bite
AUTO_BASE = 30.0                                            # seconds between the catches of the auto-fisher (level 1)
SKIPS = ((0.25, "15 minutes", 400), (0.5, "30 minutes", 1800), (1.0, "1 hour", 8000), (2.0, "2 hours", 40000),
         (3.0, "3 hours", 180000), (5.0, "5 hours", 1500000))      # time skips: (hours, name, Fish coins), every one much dearer than the one before
EXCHANGE_SHARE = 0.0001                                     # one Fish coin is worth this share of your credits (36.2: 0.01%), when the prestige web opened the exchange
TREE_COST_MULT = 2.0                                        # the Fish tree is twice as dear as it was
START_HARD = (0.78, 0.80, 1.20)                             # the minigame at the start: the catcher is shorter, the catch fills slower, the fish swims faster
KEEP_FROM_TIER = 4                                          # "Sell all" keeps fish of this tier and rarer: some upgrades need them

# (id, name, shape, body, belly, fin, accent, pattern, tier, what it is, extra shape arguments)
FISH = (
    ("pebble_perch", "Pebble perch", "std", "#8a96a0", "#d0d8de", "#5a6670", "#5a6670", "spots", 1, "Looks like a rock until it blinks.", {}),
    ("puddle_minnow", "Puddle minnow", "std", "#b4c8d8", "#f0f6fa", "#7a96ac", "#6a86a0", "none", 1, "Lives in any puddle, even the ones that are not there yet.", {"rx": 6, "ry": 3, "tail": 4}),
    ("moss_carp", "Moss carp", "std", "#6a9a4a", "#c8e0a0", "#4a7a3a", "#3a5a2a", "scales", 1, "Wears a little garden on its back.", {}),
    ("rubber_goby", "Rubber goby", "round", "#e8c040", "#fff0a0", "#c89020", "#a06a10", "none", 1, "Bounces back when you drop it. Do not drop it.", {"spikes": False}),
    ("biscuit_bream", "Biscuit bream", "std", "#d8a860", "#f6dca8", "#a87838", "#a87838", "chips", 1, "Crunchy on the outside.", {}),
    ("soggy_sardine", "Soggy sardine", "pike", "#a8b4c0", "#e8eef4", "#6a7a8a", "#e8eef4", "lateral", 1, "Has seen better days.", {"snout": 0}),
    ("lantern_smelt", "Lantern smelt", "pike", "#7ac0d0", "#d0f0f8", "#4a90a0", "#fff4a0", "belly_dots", 1, "Smells. Also glows a little.", {"snout": 1}),
    ("mud_pup", "Mud pup", "eel", "#8a6a4a", "#b89a78", "#6a4a2a", "#b89a78", "none", 1, "A slimy little noodle with a lot of opinions.", {}),
    ("bobber_bluegill", "Bobber bluegill", "round", "#4a88d8", "#c0daf8", "#2a58a0", "#fff", "bands", 1, "Floats like a cork, bites like one too.", {"spikes": False}),
    ("toast_trout", "Toast trout", "std", "#c8884a", "#f0d098", "#9a6030", "#6a3a18", "stripes", 1, "Always lands butter side up.", {}),

    ("disco_guppy", "Disco guppy", "std", "#ff6ad0", "#ffd8f4", "#4ad0ff", "#ffe14a", "rainbow", 2, "Dances in the net.", {"rx": 6, "ry": 4, "tail": 6, "long_fins": True}),
    ("pajama_puffer", "Pajama pufferfish", "round", "#7ab0ff", "#e0eeff", "#4a78d0", "#ffffff", "stripes", 2, "Puffs up when you say it is bedtime.", {}),
    ("ribbon_eel", "Ribbon eel", "eel", "#3a8aff", "#a8d0ff", "#ffe14a", "#ffe14a", "bands", 2, "Wears a bow tie it did not choose.", {}),
    ("banjo_ray", "Banjo ray", "ray", "#d8b080", "#f4e0c0", "#9a7040", "#6a4a28", "patches", 2, "Plays one note when it is picked up.", {}),
    ("cinnamon_horse", "Cinnamon seahorse", "seahorse", "#c8783a", "#f0b078", "#8a4a20", "#f0b078", "bands", 2, "Smells like toast at the bottom of the sea.", {}),
    ("moonjelly", "Moonjelly", "jelly", "#d8e4ff", "#ffffff", "#9ab0e8", "#ffffff", "none", 2, "Only comes out when the moon is full, or when you are not looking.", {}),
    ("polka_squid", "Polka squid", "squid", "#ff7a8a", "#ffd0d8", "#c04a5a", "#ffffff", "spots", 2, "Cannot stop doing the polka.", {}),
    ("tuxedo_cod", "Tuxedo cod", "std", "#2a2a3a", "#ffffff", "#1a1a26", "#ffffff", "bands", 2, "Dressed for a very formal swim.", {"rx": 9, "ry": 5}),
    ("kazoo_pike", "Kazoo pike", "pike", "#e8c030", "#fff0a0", "#c08a10", "#a06a10", "zig", 2, "Makes a buzzing noise when reeled in.", {"snout": 3}),
    ("grumpy_boxfish", "Grumpy boxfish", "box", "#f0d04a", "#fff0a0", "#c0a020", "#2a2a2a", "spots", 2, "Has a square face and a square mood.", {}),

    ("saffron_lion", "Saffron lionfish", "lion", "#ff9a1a", "#ffe0a0", "#fff0d0", "#fff0d0", "stripes", 3, "Every spine is a tiny spice rack.", {}),
    ("glass_octopus", "Glass octopus", "octopus", "#b0e8f8", "#ffffff", "#78c8e0", "#ffffff", "rings", 3, "You can see its lunch.", {}),
    ("sunset_sword", "Sunset swordfish", "sword", "#ff7a4a", "#ffd8a0", "#c04a2a", "#ffd23f", "lateral", 3, "Catches the last light of the day on its nose.", {}),
    ("fangtooth", "Fangtooth viper", "viper", "#3a3a4a", "#6a6a7a", "#22222e", "#c8c8d8", "zig", 3, "All teeth, no manners.", {}),
    ("neon_angler", "Neon anglerfish", "angler", "#2a4a7a", "#4a78b0", "#1a2a50", "#4affd8", "belly_dots", 3, "Its lamp is brighter than your phone.", {}),
    ("waffle_ray", "Waffle ray", "ray", "#e8c070", "#fff0c0", "#b08840", "#b08840", "chips", 3, "Syrup not included.", {}),
    ("mirror_shark", "Mirror shark", "shark", "#d0dae4", "#ffffff", "#8a9aaa", "#ffffff", "scales", 3, "You are looking at yourself. It is looking at you too.", {}),
    ("zipper_eel", "Zipper eel", "eel", "#ffb02a", "#ffe08a", "#8a5a10", "#2a2a2a", "zig", 3, "Zips open when it yawns.", {"amp": 4}),
    ("clockwork_carp", "Clockwork carp", "std", "#c89a3a", "#f0d890", "#8a6a20", "#4a3a18", "rings", 3, "Ticks. Please do not wind it.", {"rx": 9, "ry": 6}),
    ("crystal_puffer", "Crystal pufferfish", "round", "#b8f0ff", "#ffffff", "#6ac8e8", "#ffffff", "crystals", 3, "Puffs up into a chandelier.", {"r": 7}),
    ("velvet_squid", "Velvet squid", "squid", "#7a2a9a", "#c07ae0", "#4a1a6a", "#e0a0ff", "stars", 3, "Soft to the touch and very rich.", {}),
    ("thunder_pike", "Thunder pike", "pike", "#4a6ac0", "#a0b8f0", "#2a3a80", "#ffe14a", "zig", 3, "Rumbles before it bites.", {"snout": 2}),

    ("magma_eel", "Magma eel", "eel", "#e8421a", "#ffa040", "#ffd23f", "#ffd23f", "bands", 4, "Boils the water around it, just for fun.", {"amp": 4}),
    ("aurora_jelly", "Aurora jellyfish", "jelly", "#4affb8", "#c8fff0", "#a04aff", "#ff7ad9", "rainbow", 4, "Wears the northern lights as a hat.", {"tent": 6}),
    ("abyssal_angler", "Abyssal angler", "angler", "#1a1a30", "#38385a", "#101020", "#ffe14a", "spots", 4, "Has never seen the sun and does not miss it.", {}),
    ("ghost_shark", "Ghost shark", "shark", "#e8f0f8", "#ffffff", "#a8b8d0", "#9ad0ff", "none", 4, "Swims right through your net. Sometimes you catch it anyway.", {}),
    ("cosmic_horse", "Cosmic seahorse", "seahorse", "#4a2a9a", "#8a6ae0", "#2a1a60", "#ffffff", "stars", 4, "A small piece of the night sky with a tail.", {}),
    ("prism_lion", "Prism lionfish", "lion", "#ff4aa0", "#ffd0ec", "#4affea", "#ffe14a", "rainbow", 4, "Splits light into a bad mood.", {}),
    ("void_ray", "Void ray", "ray", "#1a0a30", "#3a1a60", "#0a0418", "#a04cff", "stars", 4, "A hole in the water shaped like a fish.", {}),
    ("plasma_squid", "Plasma squid", "squid", "#ff4aa0", "#ffd8f0", "#a02a7a", "#fff0a0", "glitch", 4, "Hot enough to boil an egg through the net.", {}),
    ("obsidian_sword", "Obsidian swordfish", "sword", "#2a1a3a", "#4a3a6a", "#180e24", "#8a6cff", "lateral", 4, "Sharp enough to cut a thought in two.", {}),
    ("starry_whale", "Starry whale shark", "whale", "#2a3a8a", "#8a9ad8", "#1a2460", "#fff4a0", "stars", 4, "The spots are real constellations. One of them is a fish.", {}),

    ("golden_leviathan", "Golden leviathan", "whale", "#ffd23f", "#fff2a0", "#c98f12", "#fff8d0", "scales", 5, "Worth more than your boat and the pond it lives in.", {}),
    ("phoenix_koi", "Phoenix koi", "std", "#ff6a1a", "#ffe070", "#ffd23f", "#ffe8a0", "patches", 5, "Burns down every winter and swims back in the spring.", {"rx": 9, "ry": 6, "long_fins": True, "tail": 7}),
    ("dragon_eel", "Dragon eel", "eel", "#3acf5a", "#b0ffb8", "#ffd23f", "#b0ffb8", "scales", 5, "Has never breathed fire but is thinking about it.", {"amp": 4}),
    ("kraken_clockwork", "Clockwork kraken", "octopus", "#6a8aa0", "#b0c8d8", "#3a5060", "#ffd23f", "rings", 5, "Eight arms, ten thousand gears.", {}),
    ("celestial_jelly", "Celestial jellyfish", "jelly", "#fff4c0", "#ffffff", "#ffd23f", "#ffffff", "stars", 5, "Drifts in from somewhere above the clouds.", {"tent": 6, "rx": 8}),
    ("mythril_marlin", "Mythril marlin", "sword", "#6ad0d8", "#e0ffff", "#3a9a9a", "#ffffff", "scales", 5, "Light as a leaf, hard as a dragon.", {}),
    ("storm_shark", "Storm shark", "shark", "#4a5a7a", "#a0b0d0", "#2a3450", "#ffe14a", "zig", 5, "Brings its own weather.", {}),
    ("dream_angler", "Dream anglerfish", "angler", "#6a4ab0", "#b89aff", "#3a2a78", "#ffffff", "stars", 5, "Its lamp shows you what you dreamed last night.", {}),

    ("singularity_fish", "Singularity fish", "round", "#050508", "#1a1a2a", "#000000", "#ffffff", "stars", 6, "Everything in the pond is slowly falling towards it.", {"r": 7, "spikes": False}),
    ("traveller_trout", "Time-traveller trout", "std", "#5aa8ff", "#e8f4ff", "#3a6ab0", "#ffe14a", "rings", 6, "Was caught yesterday. Will be caught again tomorrow.", {"rx": 9, "ry": 6, "long_fins": True}),
    ("fish_of_fish", "The Fish of All Fish", "whale", "#ff4aa0", "#fff0a0", "#4affea", "#ffffff", "rainbow", 6, "All the other fish are just parts of this one.", {}),
    ("cosmic_kraken", "Cosmic kraken", "octopus", "#2a1a6a", "#6a4ae0", "#4affea", "#ff7ad9", "stars", 6, "Its arms reach to the next pond over, and the one after that.", {}),
)
# 36.3: sixteen more fish (appended, so the look and the value of the older ones stay as they were)
BASE_FISH = len(FISH)
FISH = FISH + (
    ("crouton_carp", "Crouton carp", "std", "#d8b070", "#f4e0b0", "#a88040", "#8a6030", "chips", 1, "Crispy, and floats well in soup.", {}),
    ("pond_pickle", "Pond pickle", "eel", "#6aa850", "#a8d080", "#4a7838", "#3a5a28", "spots", 1, "Green, long and slightly sour.", {}),
    ("marshmallow_bass", "Marshmallow bass", "round", "#fff0f4", "#ffffff", "#ffc0d8", "#ff9ac0", "none", 2, "Soft, sweet and surprisingly good at hide and seek.", {"spikes": False}),
    ("pixel_pike", "Pixel pike", "pike", "#4a8aff", "#c0d8ff", "#2a58c0", "#ffe14a", "glitch", 2, "Looks like it was drawn in eight colours, and it was.", {"snout": 2}),
    ("lantern_ray", "Lantern ray", "ray", "#ffd890", "#fff4d0", "#c89a40", "#ff9a3a", "belly_dots", 2, "Carries its own little lamp, which it wants back.", {}),
    ("opal_seahorse", "Opal seahorse", "seahorse", "#e8f0ff", "#ffffff", "#b0a0ff", "#ff9ad8", "rainbow", 3, "Changes colour with your mood, and yours is showing.", {}),
    ("ember_lion", "Ember lionfish", "lion", "#ff5a2a", "#ffb070", "#ffd23f", "#ffd23f", "bands", 3, "Always looks like it just left an argument.", {}),
    ("tidal_sword", "Tidal swordfish", "sword", "#3a8ae0", "#c0e0ff", "#1a5aa0", "#ffffff", "scales", 3, "Cuts through waves like a hot knife through, well, waves.", {}),
    ("eclipse_whale", "Eclipse whale shark", "whale", "#1a1a30", "#ffd23f", "#0a0a1a", "#ffe14a", "rings", 4, "Swims in front of the sun and nobody minds.", {}),
    ("thorn_angler", "Thornback angler", "angler", "#3a5a2a", "#6a9a4a", "#1a3010", "#9aff9a", "zig", 4, "The lamp is a flower. It bites anyway.", {}),
    ("glacier_squid", "Glacier squid", "squid", "#a0e0ff", "#ffffff", "#5ab0e0", "#ffffff", "crystals", 4, "Leaves a trail of tiny ice cubes.", {}),
    ("crown_koi", "Crown koi", "std", "#ffd23f", "#fff8d0", "#ff6a1a", "#ffffff", "scales", 5, "Rules the pond and has the hat to prove it.", {"rx": 9, "ry": 6, "long_fins": True, "tail": 7}),
    ("nova_jelly", "Nova jellyfish", "jelly", "#ff9ad8", "#ffffff", "#ffe14a", "#ffffff", "stars", 5, "Explodes into glitter, but only in your net.", {"tent": 6, "rx": 8}),
    ("leviathan_eel", "Leviathan eel", "eel", "#2a3a8a", "#6a7ad0", "#ffd23f", "#ffe14a", "rings", 5, "Long enough to be a coastline.", {"amp": 4}),
    ("paradox_pike", "Paradox pike", "pike", "#ffffff", "#303040", "#8a5aff", "#ff4aa0", "glitch", 6, "Is caught before it bites.", {"snout": 3}),
    ("world_fish", "The World Fish", "whale", "#2a8a5a", "#7aff9a", "#1a5a8a", "#ffe14a", "patches", 6, "It was the island you were fishing from.", {}),
)
FISH_COUNT = len(FISH)
BY_ID = {f[0]: f for f in FISH}
IDS = tuple(f[0] for f in FISH)
IN_TIER = {t: [f[0] for f in FISH if f[8] == t] for t in range(1, 7)}
IN_TIER_BASE = {t: [f[0] for f in FISH[:BASE_FISH] if f[8] == t] for t in range(1, 7)}


def tier_of(fid):
    return BY_ID[fid][8]


def spec_of(fid):
    f = BY_ID[fid]
    return {"shape": f[2], "body": f[3], "belly": f[4], "fin": f[5], "accent": f[6], "pattern": f[7], "seed": IDS.index(fid) * 7 + 3, "shape_args": f[10]}


def difficulty(fid):
    """0..1: how hard the fish is to reel in (the rarer the harder, and each fish a little different)."""
    t = tier_of(fid)
    return min(1.0, 0.08 + 0.105 * (t - 1) + ((IDS.index(fid) * 37) % 11) / 100.0)


def base_value(fid):
    """Fish coins for a fish of size 1.0 (every fish of a tier is a little different)."""
    return max(1, int(round(TIER_VALUE[tier_of(fid) - 1] * (0.85 + ((IDS.index(fid) * 53) % 31) / 100.0))))


# ================================================================ the tree of upgrades (Fish coins)
# (id, branch, depth, name, effect key, value per level, max level, first price, price growth, (required id, level), what it does)
UPGRADES = (
    ("rod1", "Rod", 0, "Better rod", "luck", 0.15, 10, 30, 1.75, None, "{p}% more chance of rare fish."),
    ("rod2", "Rod", 1, "Fine line", "zone", 0.08, 8, 90, 1.7, ("rod1", 2), "The catch bar is {p}% longer in the minigame."),
    ("rod3", "Rod", 2, "Strong rod", "tier", 1, 4, 600, 3.0, ("rod2", 3), "The auto-fisher can catch fish one tier rarer."),
    ("rod4", "Rod", 3, "Mythic rod", "luck", 0.50, 5, 9000, 2.6, ("rod3", 2), "{p}% more chance of rare fish."),
    ("reel1", "Reel", 0, "Quick hands", "wait", 0.08, 8, 40, 1.7, None, "Fish bite {p}% sooner."),
    ("reel2", "Reel", 1, "Wide bobber", "window", 0.25, 6, 110, 1.8, ("reel1", 2), "You have {v} seconds more to set the hook."),
    ("reel3", "Reel", 2, "Steady grip", "grip", 0.10, 8, 300, 1.85, ("reel2", 2), "The catch fills {p}% faster."),
    ("reel4", "Reel", 3, "Fish whisperer", "calm", 0.05, 8, 2500, 2.0, ("reel3", 3), "Fish swim {p}% slower while you reel."),
    ("bait1", "Bait", 0, "Bait box", "saver", 0.06, 8, 50, 1.7, None, "{p}% chance that a bait is not used up."),
    ("bait2", "Bait", 1, "Chum bucket", "chum", 0.10, 6, 200, 1.9, ("bait1", 2), "A free {p}% luck on every cast."),
    ("bait3", "Bait", 2, "Double hook", "double", 0.04, 8, 1200, 2.1, ("bait2", 2), "{p}% chance to land two fish with one catch."),
    ("bait4", "Bait", 3, "Treasure net", "chest", 0.03, 6, 6000, 2.3, ("bait3", 2), "{p}% chance that a catch comes with a treasure chest (about 10 fish worth of coins)."),
    ("trade1", "Trade", 0, "Haggler", "price", 0.10, 15, 40, 1.6, None, "Fish sell for {p}% more."),
    ("trade2", "Trade", 1, "Fishmonger", "price", 0.15, 10, 400, 1.9, ("trade1", 3), "Fish sell for {p}% more."),
    ("trade3", "Trade", 1, "Broker's licence", "fee", 0.004, 5, 250, 2.2, ("trade1", 2), "The market takes {p}% less when you trade."),
    ("trade4", "Trade", 2, "Insider tips", "tips", 1, 1, 4000, 1.0, ("trade3", 2), "The market shows which way every stock is heading."),
    ("trade5", "Trade", 3, "Exchange rate", "xchg", 0.15, 10, 1500, 2.0, ("trade3", 2), "Fish coins turn into {p}% more credits."),
    ("auto1", "Machines", 0, "Auto-fisher", "auto", 1, 10, 500, 2.0, None, "A little robot fishes for you (catches a fish every {v} seconds, faster with every level)."),
    ("auto2", "Machines", 1, "Night net", "night", 0.10, 5, 2000, 2.4, ("auto1", 1), "While the Toolbox is closed, {p}% of the auto-fisher's catches still come in (up to 12 hours)."),
    ("auto3", "Machines", 2, "Second line", "lines", 1, 3, 10000, 3.5, ("auto1", 3), "The auto-fisher lands one more fish at a time."),
    # 36.3: a fifth row of the tree
    ("rod5", "Rod", 4, "Abyss rod", "luck", 0.80, 5, 60000, 2.8, ("rod4", 2), "{p}% more chance of rare fish."),
    ("reel5", "Reel", 4, "Iron grip", "grip", 0.12, 8, 40000, 2.2, ("reel4", 2), "The catch fills {p}% faster."),
    ("bait5", "Bait", 4, "Triple hook", "double", 0.03, 6, 50000, 2.4, ("bait4", 2), "{p}% chance to land two fish with one catch."),
    ("trade6", "Trade", 4, "Stock whisperer", "price", 0.25, 10, 80000, 2.1, ("trade5", 2), "Fish sell for {p}% more."),
    ("auto4", "Machines", 4, "Robot fleet", "lines", 1, 2, 150000, 4.0, ("auto3", 3), "The auto-fisher lands one more fish at a time."),
    # 36.3: the Auto-seller, and two more rows
    ("auto5", "Machines", 3, "Auto-seller", "autosell", 1, 1, 20000, 1.0, ("auto2", 2), "Sells the fish you catch by itself (the Epic and rarer fish stay in your bag). You can switch it off."),
    ("rod6", "Rod", 5, "Leviathan rod", "luck", 1.20, 6, 400000, 2.9, ("rod5", 2), "{p}% more chance of rare fish."),
    ("reel6", "Reel", 5, "Time dilation", "wait", 0.05, 6, 300000, 2.4, ("reel5", 2), "Fish bite {p}% sooner."),
    ("bait6", "Bait", 5, "Chest magnet", "chest", 0.04, 6, 350000, 2.5, ("bait5", 2), "{p}% chance that a catch comes with a treasure chest."),
    ("trade7", "Trade", 5, "Hedge fund", "price", 0.35, 10, 500000, 2.2, ("trade6", 2), "Fish sell for {p}% more."),
    ("auto6", "Machines", 5, "Dream net", "night", 0.10, 5, 450000, 2.6, ("auto4", 1), "While the Toolbox is closed, {p}% more of the auto-fisher's catches still come in."),
    ("rod7", "Rod", 6, "Ocean's blessing", "zone", 0.12, 5, 2500000, 3.0, ("rod6", 2), "The catch bar is {p}% longer in the minigame."),
    ("reel7", "Reel", 6, "Giant's reach", "window", 0.30, 5, 2000000, 2.8, ("reel6", 2), "You have {v} seconds more to set the hook."),
    ("bait7", "Bait", 6, "Deep chum", "chum", 0.50, 6, 2200000, 2.7, ("bait6", 2), "A free {p}% luck on every cast."),
    ("trade8", "Trade", 6, "Tax haven", "xchg", 0.25, 10, 3000000, 2.3, ("trade7", 2), "Fish coins turn into {p}% more credits."),
    ("auto7", "Machines", 6, "Kraken crew", "lines", 1, 2, 4000000, 5.0, ("auto6", 2), "The auto-fisher lands one more fish at a time."),
)
UP = {u[0]: u for u in UPGRADES}
TREE_ROWS = 1 + max(u[2] for u in UPGRADES)
BRANCHES = ("Rod", "Reel", "Bait", "Trade", "Machines")
BRANCH_COLORS = {"Rod": "#ffb23a", "Reel": "#4aa3ff", "Bait": "#6fe08a", "Trade": "#ffd23f", "Machines": "#c78bff"}


def up_cost(uid, level):
    """The price of the next level (level = what you have)."""
    u = UP[uid]
    return int(round(u[7] * TREE_COST_MULT * u[8] ** level))


def up_text(uid, level=1):
    u = UP[uid]
    v = u[5]
    text = u[10]
    if u[4] == "auto":
        return text.format(v=int(round(auto_interval(max(1, level)))), p="")
    return text.format(p="%g" % round(v * 100, 3), v="%g" % v)


def auto_interval(level, pb_speed=0.0):
    """Seconds between the auto-fisher's catches (level 0 = it is off)."""
    if level <= 0:
        return None
    return AUTO_BASE * (0.84 ** (level - 1)) / (1.0 + pb_speed)


# ================================================================ the Ascension (36.3): max every upgrade of the tree, then start again for Pearls
# (id, name, max level, first price in Pearls, price growth, effect key, value per level, text)
PEARLS = (
    ("p_price", "Pearl merchant", 10, 2, 1.55, "price", 0.12, "Fish sell for {p}% more."),
    ("p_luck", "Pearl lure", 10, 2, 1.55, "luck", 0.20, "{p}% more chance of rare fish."),
    ("p_wait", "Pearl bell", 8, 3, 1.6, "wait", 0.015, "Fish bite {p}% sooner."),
    ("p_double", "Twin pearls", 8, 4, 1.7, "double", 0.02, "{p}% chance to land two fish with one catch."),
    ("p_chest", "Oyster vault", 8, 4, 1.7, "chest", 0.015, "{p}% chance that a catch comes with a treasure chest."),
    ("p_auto", "Pearl engine", 10, 3, 1.6, "autospeed", 0.10, "The auto-fisher is {p}% faster."),
    ("p_night", "Moon pearl", 5, 6, 1.9, "night", 0.05, "{p}% more of the night net's catches."),
    ("p_cost", "Pearl discount", 10, 5, 1.7, "cost", 0.04, "The Fish tree is {p}% cheaper."),
    ("p_gain", "Deep diver", 10, 6, 1.75, "pearls", 0.15, "{p}% more Pearls from every Ascension."),
    ("p_start", "Treasure map", 10, 3, 1.6, "start", 5000, "You start every Ascension with {v} Fish coins."),
    ("p_xchg", "Pearl exchange", 8, 4, 1.7, "xchg", 0.10, "Fish coins turn into {p}% more credits."),
    ("p_grip", "Pearl grip", 8, 3, 1.6, "grip", 0.08, "The catch fills {p}% faster."),
)
PEARL = {p[0]: p for p in PEARLS}
ASC_PRICE_BONUS = 0.25                                     # every Ascension: fish sell for this much more, for good
ASC_START_PEARLS = 3


def pearl_price(pid, level):
    p = PEARL[pid]
    return max(1, int(round(p[3] * p[4] ** level)))


def pearl_text(pid):
    p = PEARL[pid]
    return p[7].format(p="%g" % round(p[6] * 100, 3), v=format(int(p[6]), ","))


# ================================================================ baits, cosmetics
# (id, name, price, casts, luck, colour)
BAITS = (
    ("worm", "Wiggly worm", 12, 10, 0.30, "#e0907a"),
    ("glow", "Glow grub", 90, 10, 0.80, "#9aff9a"),
    ("golden", "Golden maggot", 900, 8, 2.00, "#ffd23f"),
    ("cosmic", "Cosmic krill", 12000, 6, 6.00, "#c78bff"),
    ("star", "Starlight shrimp", 60000, 6, 12.00, "#fff0a0"),
    ("void", "Void worm", 400000, 5, 24.00, "#a04cff"),
)
BAIT = {b[0]: b for b in BAITS}
# (id, name, price, sky top, sky bottom, water top, water bottom, sand/dock colour, description)
THEMES = (
    ("day", "Sunny pond", 0, "#7ac8ff", "#d8f0ff", "#2a8ad0", "#0c3a78", "#c8a060", "A calm morning."),
    ("sunset", "Sunset cove", 250, "#ff7a4a", "#ffd890", "#c0507a", "#2a1a5a", "#a87850", "Everything is orange for an hour."),
    ("night", "Moonlit lake", 600, "#0a0a2a", "#2a2a6a", "#1a3a7a", "#050a24", "#6a5a48", "Quiet, with a lot of stars."),
    ("aurora", "Aurora bay", 3000, "#0a1a3a", "#3affb0", "#1a6a9a", "#06203a", "#7a8a98", "The sky does the lights."),
    ("candy", "Candy lagoon", 9000, "#ff9ad8", "#fff0a0", "#ff6ab8", "#7a2a90", "#f0c0a0", "The water is a little too sweet."),
    ("lava", "Lava lake", 40000, "#3a0a0a", "#ff6a1a", "#e8421a", "#5a0a0a", "#3a2a2a", "Do not drop your phone."),
    ("cosmos", "Cosmic pond", 250000, "#02020a", "#3a1a6a", "#2a2a8a", "#02020e", "#5a5a7a", "A pond at the edge of the universe."),
    ("coral", "Coral reef", 1500, "#5ad0ff", "#fff0d0", "#2ad0c0", "#0a4a7a", "#e8b890", "So many colours that the fish are a bit jealous."),
    ("storm", "Storm harbour", 20000, "#2a3040", "#6a7a90", "#3a5a78", "#0a1a2e", "#5a5048", "Thunder, waves and a very damp rod."),
    ("sakura", "Cherry blossom lake", 90000, "#ffc0d8", "#fff4f8", "#6ab0d8", "#2a4a8a", "#c0a090", "Petals on the water and not a fish in a hurry."),
)
THEME = {t[0]: t for t in THEMES}
# (id, name, price, colour 1, colour 2)
BOBBERS = (
    ("classic", "Red and white", 0, "#ff4a4a", "#ffffff"),
    ("duck", "Rubber duck", 150, "#ffd23f", "#ff9a1a"),
    ("lantern", "Glow float", 800, "#9aff9a", "#2adc7a"),
    ("gold", "Golden float", 6000, "#ffd23f", "#fff2a0"),
    ("star", "Falling star", 30000, "#bfe8ff", "#ffffff"),
    ("sushi", "Sushi roll", 2500, "#ffffff", "#2a2a2a"),
    ("rainbow", "Rainbow float", 90000, "#ff6ad0", "#4affea"),
    ("void", "Void orb", 400000, "#16002a", "#a04cff"),
)
BOBBER = {b[0]: b for b in BOBBERS}


# ================================================================ the market
# (id, name, ticker, start price, volatility, pull to the average, colour)
STOCKS = (
    ("kelp", "Kelp & Co", "KELP", 40.0, 0.040, 0.015, "#6fe08a"),
    ("reel", "Reel Estate", "REEL", 120.0, 0.055, 0.012, "#4aa3ff"),
    ("hook", "Hook, Line & Sinker", "HLS", 25.0, 0.070, 0.018, "#ffb23a"),
    ("barn", "Barnacle Bank", "BARN", 300.0, 0.030, 0.010, "#ffd23f"),
    ("chum", "Chum Industries", "CHUM", 12.0, 0.090, 0.020, "#e0907a"),
    ("squid", "Squid Ink Inc", "INK", 75.0, 0.060, 0.015, "#c78bff"),
    ("pearl", "Pearl Diving Ltd", "PRL", 600.0, 0.045, 0.011, "#f4f0ff"),
    ("kraken", "Kraken Futures", "KRKN", 1500.0, 0.100, 0.022, "#ff5a7a"),
    ("tide", "Tide & Sons", "TIDE", 220.0, 0.035, 0.012, "#7ad8ff"),
    ("abyss", "Abyss Mining", "DEEP", 3500.0, 0.110, 0.024, "#8a5aff"),
)
STOCK = {s[0]: s for s in STOCKS}
TICK = 5.0                                                  # seconds between two prices
HISTORY = 72                                                # prices kept for the chart
BASE_FEE = 0.03
IMPACT_MAX = 0.30                                           # a trade of many shares moves the price by up to this much (n / (n + IMPACT_SIZE) of it)
IMPACT_SIZE = 250
NEWS = (
    ("boom", "{n} is booming: a fisherman said something nice about it.", 0.18),
    ("boom", "{n} announces a bigger net. Investors are excited.", 0.14),
    ("boom", "Rare fish spotted near {n}. Prices up.", 0.22),
    ("crash", "{n} lost a whole shipment to a seagull.", -0.18),
    ("crash", "A strange smell comes from {n}. Prices down.", -0.14),
    ("crash", "The boss of {n} was caught fishing on the job.", -0.22),
)


class Market:
    def __init__(self, rng=random):
        self.rng = rng
        self.price = {s[0]: s[3] for s in STOCKS}
        self.avg = {s[0]: s[3] for s in STOCKS}
        self.trend = {s[0]: 0.0 for s in STOCKS}
        self.hist = {s[0]: [s[3]] * 24 for s in STOCKS}
        self.held = {s[0]: 0 for s in STOCKS}                 # shares
        self.paid = {s[0]: 0.0 for s in STOCKS}               # what the shares cost in all (for the profit)
        self.acc = 0.0
        self.news = []                                        # strings (newest last)
        self.profit = 0.0                                     # Fish coins won (or lost) by trading, over all time
        self.trades = 0

    def step(self):
        """One price tick for every stock: a pull to the average, a trend that comes and goes, and noise."""
        r = self.rng
        for sid, s in STOCK.items():
            p = self.price[sid]
            self.trend[sid] *= 0.9
            if r.random() < 0.04:
                self.trend[sid] = r.uniform(-1, 1) * s[4] * 1.4
            drift = (self.avg[sid] - p) / self.avg[sid] * s[5]
            self.avg[sid] += (s[3] - self.avg[sid]) * 0.004 + self.avg[sid] * r.gauss(0, 0.012)      # the average wanders slowly around the start price
            self.avg[sid] = max(s[3] * 0.5, min(s[3] * 2.0, self.avg[sid]))
            p *= 1.0 + drift + self.trend[sid] + r.gauss(0, s[4])
            p = max(s[3] * 0.15, min(s[3] * 6.0, p))
            self.price[sid] = p
            self.hist[sid].append(p)
            if len(self.hist[sid]) > HISTORY:
                del self.hist[sid][:len(self.hist[sid]) - HISTORY]
        if r.random() < 0.025:
            kind, text, move = r.choice(NEWS)
            sid = r.choice(list(STOCK))
            self.price[sid] = max(STOCK[sid][3] * 0.15, min(STOCK[sid][3] * 6.0, self.price[sid] * (1.0 + move)))
            self.trend[sid] += move * 0.15
            self.news.append(text.format(n=STOCK[sid][1]))
            del self.news[:-6]
            return (sid, kind)
        return None

    def tick(self, dt):
        """Advance the clock; returns the events that happened (price changes are in self.price)."""
        self.acc += dt
        out = []
        n = 0
        while self.acc >= TICK and n < 400:
            self.acc -= TICK
            n += 1
            e = self.step()
            if e:
                out.append(e)
        if self.acc > TICK * 400:
            self.acc = 0.0
        return out

    def direction(self, sid):
        """+1 / -1 / 0: where the stock is heading (what the insider tips show): the trend and the pull to the average."""
        s = STOCK[sid]
        score = self.trend[sid] + (self.avg[sid] - self.price[sid]) / self.avg[sid] * s[5]
        return 1 if score > s[4] * 0.12 else (-1 if score < -s[4] * 0.12 else 0)

    def change(self, sid):
        h = self.hist[sid]
        return h[-1] / h[-2] - 1.0 if len(h) > 1 and h[-2] else 0.0

    def value(self):
        return sum(self.price[s] * self.held[s] for s in STOCK)

    def to_dict(self):
        return {"price": {k: round(v, 4) for k, v in self.price.items()}, "avg": {k: round(v, 4) for k, v in self.avg.items()},
                "trend": {k: round(v, 5) for k, v in self.trend.items()}, "hist": {k: [round(x, 3) for x in v] for k, v in self.hist.items()},
                "held": dict(self.held), "paid": {k: round(v, 3) for k, v in self.paid.items()}, "news": list(self.news),
                "profit": round(self.profit, 3), "trades": self.trades}

    def load(self, d):
        if not isinstance(d, dict):
            return

        def num(x, lo, hi, default):
            return max(lo, min(hi, float(x))) if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x else default
        for sid, s in STOCK.items():
            self.price[sid] = num((d.get("price") or {}).get(sid), s[3] * 0.15, s[3] * 6.0, s[3])
            self.avg[sid] = num((d.get("avg") or {}).get(sid), s[3] * 0.5, s[3] * 2.0, s[3])
            self.trend[sid] = num((d.get("trend") or {}).get(sid), -1.0, 1.0, 0.0)
            h = (d.get("hist") or {}).get(sid)
            if isinstance(h, list) and h:
                self.hist[sid] = [num(x, s[3] * 0.15, s[3] * 6.0, s[3]) for x in h[-HISTORY:]]
            else:
                self.hist[sid] = [self.price[sid]] * 24
            self.held[sid] = int(num((d.get("held") or {}).get(sid), 0, 10 ** 9, 0))
            self.paid[sid] = num((d.get("paid") or {}).get(sid), 0, 1e15, 0.0)
            if self.held[sid] == 0:
                self.paid[sid] = 0.0
        news = d.get("news")
        self.news = [x for x in news if isinstance(x, str)][-6:] if isinstance(news, list) else []
        self.profit = num(d.get("profit"), -1e15, 1e15, 0.0)
        self.trades = int(num(d.get("trades"), 0, 10 ** 9, 0))


# ================================================================ the reeling minigame
CHEST_FILL = 0.42                                         # the treasure meter of the minigame fills this fast (per second) while the catcher is over the chest ...
CHEST_LIFE = 7.0                                          # a chest that shows up stays in the bar this many seconds (the catch cannot end before it was caught or has gone)
CHEST_DRAIN = 0.14                                        # ... and empties this fast while it is not


class Reel:
    """The minigame: a fish swims up and down a bar; hold to lift the catcher, let go to let it sink. Keep the fish inside the catcher and the catch fills.
    Positions are 0..1 (0 = bottom). `update(dt, holding)` returns None while it goes on, "won" or "lost" at the end."""

    def __init__(self, fid, zone_bonus=0.0, grip=0.0, calm=0.0, rng=random, chest=False):
        self.rng = rng
        self.fid = fid
        d = difficulty(fid)
        self.d = d
        hs, hf, hv = START_HARD
        self.size = max(0.12, min(0.62, (0.34 - 0.17 * d) * hs * (1.0 + zone_bonus)))        # the length of the catcher
        self.fill_rate = (0.32 - 0.09 * d) * hf * (1.0 + grip)                             # catch per second while the fish is inside
        self.drain_rate = 0.16 + 0.10 * d                                             # lost per second while it is outside
        self.speed = (0.22 + 0.55 * d) * hv * max(0.2, 1.0 - calm)
        self.pos = 0.5                                                                # the catcher (bottom edge)
        self.vel = 0.0
        self.fish = 0.5
        self.target = 0.5
        self.t_next = 0.0
        self.progress = 0.30
        self.time = 0.0
        self.inside = False
        self.limit = 45.0
        # a treasure chest (a Wish ticket) shows up in the bar after a while: keep the catcher over it until its meter is full, like in Stardew Valley
        self.chest = {"at": rng.uniform(0.6, 2.5), "pos": rng.uniform(0.12, 0.88), "fill": 0.0, "shown": False, "got": False} if chest else None

    def update(self, dt, holding):
        self.time += dt
        dt = min(dt, 0.05)
        # the fish picks a place to go to, and swims there
        self.t_next -= dt
        if self.t_next <= 0:
            self.target = self.rng.random() * (1.0 - 0.1) + 0.05
            jump = abs(self.target - self.fish)
            self.t_next = self.rng.uniform(0.5, 1.5) * (1.3 - self.d) * (0.6 + jump)
        step = self.speed * dt * (1.0 + 0.6 * self.d)
        if abs(self.target - self.fish) <= step:
            self.fish = self.target
        else:
            self.fish += step if self.target > self.fish else -step
        # the catcher: lifted while held, pulled down by gravity, bounces softly at the edges
        acc = 2.6 if holding else -2.2
        self.vel = max(-1.1, min(1.1, self.vel + acc * dt))
        if not holding and self.vel > 0:
            self.vel *= 0.94
        self.pos += self.vel * dt
        top = 1.0 - self.size
        if self.pos < 0:
            self.pos, self.vel = 0.0, max(0.0, -self.vel * 0.3)
        elif self.pos > top:
            self.pos, self.vel = top, min(0.0, -self.vel * 0.3)
        self.inside = self.pos - 0.02 <= self.fish <= self.pos + self.size + 0.02
        ch = self.chest
        if ch is not None and not ch["got"]:
            if not ch["shown"] and self.time >= ch["at"]:
                ch["shown"] = True
            if ch["shown"] and self.time >= ch["at"] + CHEST_LIFE:
                ch["gone"] = True                                       # (nobody got it: it sinks)
            if ch["shown"] and not ch.get("gone"):
                over = self.pos <= ch["pos"] <= self.pos + self.size
                ch["fill"] = max(0.0, min(1.0, ch["fill"] + (CHEST_FILL if over else -CHEST_DRAIN) * dt))
                if ch["fill"] >= 1.0:
                    ch["got"] = True
        self.progress += (self.fill_rate if self.inside else -self.drain_rate) * dt
        self.progress = max(0.0, min(1.0, self.progress))
        pending = ch is not None and ch["shown"] and not ch["got"] and not ch.get("gone")      # (the catch is full, but the chest is still in the bar: keep going for it)
        if self.progress >= 1.0 and not pending:
            return "won"
        if self.progress <= 0.0 or self.time >= self.limit:
            return "lost"
        return None


# ================================================================ the fishing state
class Fishing:
    def __init__(self, rng=random):
        self.rng = rng
        self.unlocked = False                                 # the Fishing licence was bought once (kept for ever)
        self.coins = 0
        self.coins_total = 0
        self.levels = {}                                      # upgrade id -> level
        self.caught = {}                                      # fish id -> how many were caught in all
        self.best = {}                                        # fish id -> the biggest size (1.0 = average)
        self.bag = {}                                         # fish id -> [count, total coins they sell for]
        self.baits = {}                                       # bait id -> how many you hold
        self.bait = None                                      # the bait that is on the hook
        self.bait_left = 0
        self.themes = {"day"}
        self.theme = "day"
        self.bobbers = {"classic"}
        self.bobber = "classic"
        self.market = Market(rng)
        self.casts = 0
        self.fish_total = 0
        self.sold_total = 0
        self.chests = 0
        self.escaped = 0
        self.exchanged = 0                                    # Fish coins turned into credits
        self.streak = 0                                       # fish caught in a row without losing one (the minigame)
        self.best_streak = 0
        self.auto_acc = 0.0
        self.asc = 0                                          # 36.3: the Ascensions done
        self.pearls = 0
        self.pearls_total = 0
        self.pearl_lv = {}
        self.autosell = True                                  # the Auto-seller (when the Auto-seller upgrade is bought) can be switched off
        self.auto_sold = 0                                    # Fish coins the Auto-seller made
        self.events = []
        self.at = time.time()

    # ---- numbers
    def lv(self, uid):
        return self.levels.get(uid, 0)

    def total(self, key):
        """The sum of (level x value) of all the upgrades with this effect key."""
        return sum(self.lv(u[0]) * u[5] for u in UPGRADES if u[4] == key) + sum(self.pearl_lv.get(p[0], 0) * p[6] for p in PEARLS if p[5] == key)

    def luck(self, pb=0.0):
        """Everything that makes rare fish likelier (the rod, the chum, the bait, the prestige web)."""
        b = BAIT[self.bait][4] if self.bait and self.bait_left > 0 else 0.0
        return self.total("luck") + self.total("chum") + b + pb

    def wait_time(self, pb_speed=0.0):
        t = self.rng.uniform(WAIT_LOW, WAIT_HIGH)
        return t * max(0.25, 1.0 - self.total("wait") - pb_speed)

    def hook_window(self):
        return HOOK_WINDOW + self.total("window")

    def price_mult(self, pb_coin=0.0):
        return (1.0 + self.total("price")) * (1.0 + pb_coin) * (1.0 + ASC_PRICE_BONUS * self.asc)

    def cost(self, uid):
        """What the next level of a tree upgrade costs now (the Pearl discount counts)."""
        return max(1, int(round(up_cost(uid, self.lv(uid)) * max(0.3, 1.0 - self.total("cost")))))

    def autosell_on(self):
        return self.lv("auto5") > 0 and self.autosell

    def fee(self):
        return max(0.002, BASE_FEE - self.total("fee"))

    def tips(self):
        return self.lv("trade4") > 0

    def auto_level(self):
        return self.lv("auto1")

    def max_auto_tier(self):
        return 2 + int(self.total("tier"))

    # ---- fish
    def roll(self, luck=0.0, max_tier=6):
        """Pick a fish. The weight of tier t is TIER_WEIGHT x (1 + luck) ^ (t - 1)."""
        w = [TIER_WEIGHT[t - 1] * (1.0 + max(0.0, luck)) ** (t - 1) if t <= max_tier else 0.0 for t in range(1, 7)]
        x = self.rng.random() * sum(w)
        tier = 1
        for t in range(1, 7):
            x -= w[t - 1]
            if x <= 0:
                tier = t
                break
        else:
            tier = max_tier
        return self.rng.choice(IN_TIER[tier])

    def roll_size(self):
        """1.0 is average; mostly 0.7..1.4, now and then a monster."""
        s = self.rng.triangular(0.65, 1.5, 0.95)
        if self.rng.random() < 0.03:
            s *= self.rng.uniform(1.3, 1.8)
        return round(s, 2)

    def land(self, fid, size=None, pb=None, auto=False):
        """The fish is in the bag. Returns {fish, size, value, new, record, chest, double, coins_chest}."""
        pb = pb or {}
        size = self.roll_size() if size is None else size
        value = max(1, int(round(base_value(fid) * (0.6 + 0.4 * size) * self.price_mult(pb.get("fish_coin", 0.0)))))
        new = self.caught.get(fid, 0) == 0
        record = size > self.best.get(fid, 0.0)
        n = 1
        if self.rng.random() < self.total("double"):
            n = 2
        self.caught[fid] = self.caught.get(fid, 0) + n
        self.fish_total += n
        if record:
            self.best[fid] = size
        b = self.bag.setdefault(fid, [0, 0])
        b[0] += n
        b[1] += value * n
        chest = 0
        if self.rng.random() < self.total("chest"):
            chest = int(value * self.rng.uniform(6, 14))
            self.chests += 1
            self.coins += chest
            self.coins_total += chest
        res = {"fish": fid, "size": size, "value": value, "new": new, "record": record, "chest": chest, "double": n == 2, "tier": tier_of(fid), "auto": auto}
        if self.autosell_on() and tier_of(fid) < KEEP_FROM_TIER:
            self.auto_sold += self.sell(fid)
            res["sold"] = True
        return res

    def cast(self):
        """A cast uses one bait (unless the bait box saves it). Returns the bait that was on the hook (or None)."""
        self.casts += 1
        used = None
        if self.bait and self.bait_left > 0:
            used = self.bait
            if self.rng.random() >= self.total("saver"):
                self.bait_left -= 1
            if self.bait_left <= 0:
                self.bait_left = 0
                self.bait = None
        return used

    def catch_fish(self, luck_extra=0.0, pb=None, auto=False, size=None, fid=None):
        """A whole catch without the minigame (the auto-fisher, or a test): rolls a fish and lands it."""
        pb = pb or {}
        luck = self.luck(pb.get("fish_luck", 0.0)) + luck_extra
        f = fid or self.roll(luck, self.max_auto_tier() if auto else 6)
        return self.land(f, size, pb, auto)

    # ---- the bag and the shop
    def bag_value(self):
        return sum(v[1] for v in self.bag.values())

    def bag_count(self):
        return sum(v[0] for v in self.bag.values())

    def sellable(self):
        """(fish, Fish coins) that "Sell all" would sell: the Epic and rarer fish stay in the bag."""
        ids = [f for f in self.bag if tier_of(f) < KEEP_FROM_TIER]
        return sum(self.bag[f][0] for f in ids), sum(self.bag[f][1] for f in ids)

    def sell(self, fid=None, keep_new=False):
        """Sell one kind of fish (or the whole bag: that keeps the Epic and rarer fish, some upgrades need them). Returns the Fish coins made."""
        ids = [fid] if fid else [f for f in self.bag if tier_of(f) < KEEP_FROM_TIER]
        gain = 0
        for f in ids:
            b = self.bag.get(f)
            if not b:
                continue
            gain += b[1]
            self.sold_total += b[0]
            del self.bag[f]
        self.coins += gain
        self.coins_total += gain
        return gain

    def can_upgrade(self, uid):
        u = UP.get(uid)
        if not u:
            return False
        lv = self.lv(uid)
        if lv >= u[6] or self.coins < self.cost(uid):
            return False
        r = u[9]
        return r is None or self.lv(r[0]) >= r[1]

    def upgrade(self, uid):
        if not self.can_upgrade(uid):
            return None
        c = self.cost(uid)
        self.coins -= c
        self.levels[uid] = self.lv(uid) + 1
        return c

    # ---- the Ascension
    def tree_complete(self):
        return all(self.lv(u[0]) >= u[6] for u in UPGRADES)

    def tree_progress(self):
        return sum(self.lv(u[0]) for u in UPGRADES), sum(u[6] for u in UPGRADES)

    def pearl_gain(self):
        return int(round((ASC_START_PEARLS + 2 * self.asc) * (1.0 + self.total("pearls"))))

    def can_ascend(self):
        return self.unlocked and self.tree_complete()

    def ascend(self):
        """Every upgrade of the tree is maxed: start the tree again for Pearls. Returns the Pearls (0 = nothing happened)."""
        if not self.can_ascend():
            return 0
        g = self.pearl_gain()
        self.pearls += g
        self.pearls_total += g
        self.asc += 1
        self.levels = {}
        self.coins = int(self.total("start"))
        self.auto_acc = 0.0
        return g

    def can_buy_pearl(self, pid):
        p = PEARL.get(pid)
        return p is not None and self.pearl_lv.get(pid, 0) < p[2] and self.pearls >= pearl_price(pid, self.pearl_lv.get(pid, 0))

    def buy_pearl(self, pid):
        if not self.can_buy_pearl(pid):
            return None
        c = pearl_price(pid, self.pearl_lv.get(pid, 0))
        self.pearls -= c
        self.pearl_lv[pid] = self.pearl_lv.get(pid, 0) + 1
        return c

    def can_buy_bait(self, bid, n=1):
        return bid in BAIT and self.coins >= BAIT[bid][2] * n

    def buy_bait(self, bid, n=1):
        if not self.can_buy_bait(bid, n):
            return False
        self.coins -= BAIT[bid][2] * n
        self.baits[bid] = self.baits.get(bid, 0) + n
        return True

    def use_bait(self, bid):
        """Put a bait on the hook (from the ones you hold). A bait that is on the hook already stays until it is used up."""
        if self.bait and self.bait_left > 0:
            return False
        if self.baits.get(bid, 0) <= 0:
            return False
        self.baits[bid] -= 1
        if self.baits[bid] <= 0:
            del self.baits[bid]
        self.bait, self.bait_left = bid, BAIT[bid][3]
        return True

    def buy_theme(self, tid):
        t = THEME.get(tid)
        if not t or tid in self.themes or self.coins < t[2]:
            return False
        self.coins -= t[2]
        self.themes.add(tid)
        self.theme = tid
        return True

    def buy_bobber(self, bid):
        b = BOBBER.get(bid)
        if not b or bid in self.bobbers or self.coins < b[2]:
            return False
        self.coins -= b[2]
        self.bobbers.add(bid)
        self.bobber = bid
        return True

    # ---- the market
    def can_buy_stock(self, sid, n=1):
        return sid in STOCK and n > 0 and self.coins >= int(math.ceil(self.market.price[sid] * n * (1.0 + self.fee()) * (1.0 + IMPACT_MAX * n / (n + IMPACT_SIZE) / 2.0)))

    def buy_stock(self, sid, n=1):
        """Buy n shares (the fee is added). Returns the coins it cost, or None."""
        if not self.can_buy_stock(sid, n):
            return None
        cost = int(math.ceil(self.market.price[sid] * n * (1.0 + self.fee()) * (1.0 + IMPACT_MAX * n / (n + IMPACT_SIZE) / 2.0)))
        self.coins -= cost
        self.market.price[sid] *= 1.0 + IMPACT_MAX * n / (n + IMPACT_SIZE)
        self.market.held[sid] += n
        self.market.paid[sid] += cost
        self.market.trades += 1
        return cost

    def max_buy(self, sid):
        n = int(self.coins // max(0.01, self.market.price[sid] * (1.0 + self.fee())))
        while n > 0 and not self.can_buy_stock(sid, n):
            n -= max(1, n // 50)
        return max(0, n)

    def sell_stock(self, sid, n=None, pb_market=0.0):
        """Sell n shares (all of them when n is None). Returns the coins made, or None."""
        h = self.market.held.get(sid, 0)
        n = h if n is None else min(n, h)
        if n <= 0:
            return None
        imp = IMPACT_MAX * n / (n + IMPACT_SIZE)
        gain = int(self.market.price[sid] * n * (1.0 - self.fee()) * (1.0 - imp / 2.0) * (1.0 + pb_market))
        self.market.price[sid] = max(STOCK[sid][3] * 0.15, self.market.price[sid] * (1.0 - imp))
        cost_share = self.market.paid[sid] * n / float(h)
        self.market.paid[sid] -= cost_share
        self.market.held[sid] -= n
        self.market.profit += gain - cost_share
        self.market.trades += 1
        self.coins += gain
        self.coins_total += max(0, gain)
        return gain

    def exchange_share(self, pb_xchg=0.0):
        """The share of your credits that one Fish coin is worth (0.01% at the start, more with the Exchange rate upgrades and the prestige web)."""
        return min(0.02, EXCHANGE_SHARE * (1.0 + self.total("xchg") + pb_xchg))

    def exchange_value(self, n, credits, pb_xchg=0.0):
        """The credits that n Fish coins are worth now: every coin is worth a share of what is left, so a pile of coins never gives more than all of it."""
        n = max(0, min(int(n), self.coins))
        if n <= 0 or credits <= 0:
            return 0
        r = self.exchange_share(pb_xchg)
        frac = -math.expm1(n * math.log1p(-r))
        return int(credits * frac)

    def exchange(self, n, credits, pb_xchg=0.0):
        """Turn n Fish coins into credits (worked out from the credits you have now). Returns the credits."""
        n = max(0, min(int(n), self.coins))
        if n <= 0:
            return 0
        got = self.exchange_value(n, credits, pb_xchg)
        self.coins -= n
        self.exchanged += n
        return got

    # ---- things that cost Fish coins or fish on top of credits (36.2)
    def has_extra(self, need):
        """`need` = {"coins": n, "fish": {fish id: count}} (or {}): is it all there?"""
        if not need:
            return True
        if self.coins < need.get("coins", 0):
            return False
        return all(self.bag.get(f, [0, 0])[0] >= n for f, n in need.get("fish", {}).items())

    def spend_extra(self, need):
        if not self.has_extra(need):
            return False
        self.coins -= need.get("coins", 0)
        for f, n in need.get("fish", {}).items():
            b = self.bag[f]
            share = b[1] / float(b[0]) if b[0] else 0
            b[0] -= n
            b[1] = max(0, int(round(b[1] - share * n)))
            if b[0] <= 0:
                del self.bag[f]
        return True

    # ---- time
    def auto_gap(self, pb_speed=0.0):
        return auto_interval(self.auto_level(), pb_speed + self.total("autospeed"))

    def tick(self, dt, pb=None, run_auto=True):
        """Advance everything: the market, the auto-fisher. Returns the auto-fisher's catches."""
        pb = pb or {}
        self.market.tick(dt)
        out = []
        gap = self.auto_gap(pb.get("fish_auto", 0.0))
        if run_auto and gap:
            self.auto_acc += dt
            guard = 0
            while self.auto_acc >= gap and guard < 50:
                self.auto_acc -= gap
                guard += 1
                for _ in range(1 + int(self.total("lines"))):
                    out.append(self.catch_fish(pb=pb, auto=True))
            if guard >= 50:
                self.auto_acc = 0.0
        return out

    def catch_up(self, secs, pb=None):
        """The Toolbox was closed for `secs`: the market moved on a bit, and the night net caught some fish. Returns the number of fish."""
        pb = pb or {}
        secs = max(0.0, min(float(secs), OFFLINE_CAP))
        self.market.tick(min(secs, TICK * 120))
        gap = self.auto_gap(pb.get("fish_auto", 0.0))
        share = min(1.0, self.total("night") + pb.get("fish_offline", 0.0))
        n = 0
        if gap and share > 0:
            catches = int(secs / gap * share)
            for _ in range(min(catches, 600)):
                for _l in range(1 + int(self.total("lines"))):
                    self.catch_fish(pb=pb, auto=True)
                    n += 1
        return n

    # ---- the codex
    def codex_count(self):
        return sum(1 for f in IDS if self.caught.get(f, 0) > 0)

    def tier_count(self, tier):
        return sum(1 for f in IN_TIER[tier] if self.caught.get(f, 0) > 0)

    def best_tier_caught(self):
        return max([tier_of(f) for f in IDS if self.caught.get(f, 0) > 0] or [0])

    # ---- saving
    def to_dict(self):
        return {"unlocked": self.unlocked, "coins": self.coins, "coins_total": self.coins_total, "levels": dict(self.levels), "caught": dict(self.caught),
                "best": dict(self.best), "bag": {k: list(v) for k, v in self.bag.items()}, "baits": dict(self.baits), "bait": self.bait,
                "bait_left": self.bait_left, "themes": sorted(self.themes), "theme": self.theme, "bobbers": sorted(self.bobbers), "bobber": self.bobber,
                "market": self.market.to_dict(), "casts": self.casts, "fish_total": self.fish_total, "sold_total": self.sold_total, "chests": self.chests,
                "escaped": self.escaped, "exchanged": self.exchanged, "best_streak": self.best_streak, "asc": self.asc, "pearls": self.pearls,
                "pearls_total": self.pearls_total, "pearl_lv": dict(self.pearl_lv), "autosell": self.autosell, "auto_sold": self.auto_sold, "at": time.time()}

    def load(self, d):
        if not isinstance(d, dict):
            return

        def whole(key, top=10 ** 18):
            v = d.get(key, 0)
            return max(0, min(top, int(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else 0

        def table(key, ok, kind):
            t = d.get(key)
            return {k: kind(v) for k, v in t.items() if isinstance(k, str) and k in ok and isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0} \
                if isinstance(t, dict) else {}
        try:
            self.unlocked = d.get("unlocked") is True or self.unlocked
            self.coins, self.coins_total = whole("coins"), max(whole("coins_total"), whole("coins"))
            self.levels = {k: min(UP[k][6], v) for k, v in table("levels", UP, int).items()}
            self.asc, self.pearls, self.pearls_total, self.auto_sold = whole("asc", 10 ** 4), whole("pearls"), whole("pearls_total"), whole("auto_sold")
            self.pearl_lv = {k: min(PEARL[k][2], v) for k, v in table("pearl_lv", PEARL, int).items()}
            self.autosell = d.get("autosell") is not False
            self.caught = table("caught", BY_ID, int)
            self.best = table("best", BY_ID, float)
            self.baits = table("baits", BAIT, int)
            bag = d.get("bag")
            self.bag = {}
            if isinstance(bag, dict):
                for k, v in bag.items():
                    if k in BY_ID and isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v) and v[0] > 0:
                        self.bag[k] = [int(v[0]), max(0, int(v[1]))]
            self.bait = d.get("bait") if d.get("bait") in BAIT else None
            self.bait_left = min(BAIT[self.bait][3], whole("bait_left")) if self.bait else 0
            if self.bait_left <= 0:
                self.bait, self.bait_left = None, 0
            th = d.get("themes")
            self.themes = {x for x in th if isinstance(x, str) and x in THEME} | {"day"} if isinstance(th, list) else {"day"}
            self.theme = d.get("theme") if d.get("theme") in self.themes else "day"
            bo = d.get("bobbers")
            self.bobbers = {x for x in bo if isinstance(x, str) and x in BOBBER} | {"classic"} if isinstance(bo, list) else {"classic"}
            self.bobber = d.get("bobber") if d.get("bobber") in self.bobbers else "classic"
            self.market.load(d.get("market"))
            self.casts, self.fish_total, self.sold_total = whole("casts"), whole("fish_total"), whole("sold_total")
            self.chests, self.escaped, self.exchanged = whole("chests"), whole("escaped"), whole("exchanged")
            self.best_streak = whole("best_streak")
            self.fish_total = max(self.fish_total, sum(self.caught.values()))
        except (TypeError, ValueError, OverflowError):
            pass


# ================================================================ the Fishing branch of the prestige web
# Fish coins a node of the Fishing branch costs on top of its Clover tokens (ring 1..8; the licence is free: you cannot fish before it)
NODE_COINS = (0, 200, 800, 3000, 12000, 50000, 200000, 1000000)
OTHER_NODE_COINS = {7: 2500, 8: 12000}                      # the outer nodes of the other branches cost some Fish coins as well
THRESHOLD_COINS = 150000                                    # and so does the Threshold


def node_coins(ring):
    return NODE_COINS[ring - 1]


def other_node_coins(ring):
    return OTHER_NODE_COINS.get(ring, 0)


# ================================================================ upgrades that need Fish coins or a rare fish on top of their credits (36.2)
_EXTRA = None


def _fish_at(tier, i, new=False):
    ids = (IN_TIER if new else IN_TIER_BASE)[tier]
    return ids[i % len(ids)]


def _build_extra():
    from toolbox_app import slots_upgrades as su
    from toolbox_app import slots_meta as meta
    out = {"upgrade": {}, "giga": {}}
    fam_index = {}
    last = {}
    for u in su.UPGRADES:                                    # (the families of 36.3 are numbered after the older ones, so the older ones keep what they needed)
        if u["family"] not in su.NEW_FAMILY_KEYS:
            fam_index.setdefault(u["family"], len(fam_index))
    for u in su.UPGRADES:
        fam_index.setdefault(u["family"], len(fam_index))
        last[u["family"]] = max(last.get(u["family"], 0), u["tier"])
    for u in su.UPGRADES:
        uid, fam, t = u["id"], u["family"], u["tier"]
        i = fam_index[fam]
        new = fam in su.NEW_FAMILY_KEYS
        need = None
        if fam == "omega":
            need = {"coins": 120000, "fish": {_fish_at(5, 0): 1}}
        elif uid.startswith("sym_"):
            need = {"coins": {"sym_star": 0, "sym_horseshoe": 250, "sym_heart": 1500, "sym_crown": 9000}[uid]}
        elif fam.startswith("bey"):
            if t >= 8:
                need = {"coins": 4000 * 3 ** (t - 8), "fish": {_fish_at(4, i + t, new): 1}}
            elif t >= 5:
                need = {"coins": 600 * 2 ** (t - 5)}
        elif u["kind"] == "gen":
            gn = int(fam[3:]) if fam[3:].isdigit() else 0                        # (the number of the generator, 0 = the first)
            if t == 8 and gn >= 3:
                need = {"fish": {_fish_at(3, i, new): 1}}
            if t == 8 and gn >= 6:
                need = {"coins": 150 * 3 ** (gn - 6), "fish": {_fish_at(4, i, new): 1}}
        elif fam in ("refill", "vertical", "hairtrigger") or last[fam] < 8:
            pass
        elif t == last[fam] and last[fam] >= 10:
            need = {"coins": 3000 * (1 + (i % 5)), "fish": {_fish_at(4 if i % 2 else 3, i, new): 1}}
        elif t == last[fam] - 1 and last[fam] >= 10:
            need = {"coins": 800 * (1 + (i % 5))}
        elif t == last[fam] - 2 and last[fam] >= 12:
            need = {"coins": 250 * (1 + (i % 3))}
        if need and (need.get("coins") or need.get("fish")):
            out["upgrade"][uid] = need
    for k, gid in enumerate(meta.GIGA_IDS):
        if k >= 3:
            out["giga"][gid] = {"coins": 20000 * 3 ** (k - 3), "fish": {_fish_at(5 if k >= 7 else 4, k): 1}}
    return out


def extra_cost(kind, ident):
    """{"coins": n, "fish": {id: n}} that an upgrade (kind "upgrade" / "giga") needs on top of its price, or {} (nodes have their own: SlotMachine.node_coins)."""
    global _EXTRA
    if _EXTRA is None:
        _EXTRA = _build_extra()
    return _EXTRA.get(kind, {}).get(ident, {})


def extra_text(need):
    parts = []
    if need.get("coins"):
        parts.append("%s Fish coins" % format(need["coins"], ","))
    for f, n in need.get("fish", {}).items():
        parts.append("%d x %s" % (n, BY_ID[f][1]))
    return ", ".join(parts)
