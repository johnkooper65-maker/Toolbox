"""The Mini arcade's achievements: things to do in every game ("Win FreeCell without free cells"), each worth stars, and a few that also unlock
a small reward (a menu theme or a title style for the arcade's game-select screen). No Tk in here, so it can be tested without a window.

The games report what happens with `record(state, game, key, value, add)`: a number that only counts the best it has been ("score", "tile") or a
counter that adds up ("wins", "apples"). An achievement is reached when one of those numbers gets to its target. The state is a plain dict
({"stats": {game: {key: number}}, "earned": {achievement id: day}}) that the arcade keeps in its settings."""
import datetime

# (id, game, title, what to do, the number it is about, target, stars, reward)
# Rewards: "theme:<id>" (a menu theme, THEMES) or "title:<id>" (the style of the MINI ARCADE letters, TITLES). Every achievement gives stars as well.
ACHIEVEMENTS = (
    # ---- 2048
    ("2048_256", "2048", "Warming up", "Make a 256 tile.", "tile", 256, 1, None),
    ("2048_1024", "2048", "Four digits", "Make a 1024 tile.", "tile", 1024, 2, None),
    ("2048_2048", "2048", "The big one", "Make the 2048 tile.", "tile", 2048, 3, "theme:ocean"),
    ("2048_4096", "2048", "Beyond the limit", "Make a 4096 tile.", "tile", 4096, 3, None),
    ("2048_moves", "2048", "Sliding is cardio", "Slide the tiles 1,000 times (all games together).", "moves", 1000, 1, None),
    # ---- Snake
    ("snake_10", "snake", "Nibble", "Eat 10 apples in one game.", "apples_game", 10, 1, None),
    ("snake_30", "snake", "Hungry", "Eat 30 apples in one game.", "apples_game", 30, 2, None),
    ("snake_60", "snake", "Python", "Eat 60 apples in one game.", "apples_game", 60, 3, "title:neon"),
    ("snake_apples", "snake", "An apple a day", "Eat 150 apples (all games together).", "apples", 150, 2, None),
    # ---- Minesweeper
    ("mines_win", "mines", "Clear!", "Clear a minefield.", "wins", 1, 1, None),
    ("mines_fast", "mines", "Lightning", "Clear a Beginner field in 30 seconds or less.", "fast_beginner", 1, 2, None),
    ("mines_mid", "mines", "Getting serious", "Clear an Intermediate field.", "win_intermediate", 1, 2, None),
    ("mines_expert", "mines", "Expert sweeper", "Clear an Expert field.", "win_expert", 1, 3, "theme:forest"),
    ("mines_10", "mines", "Bomb squad", "Clear 10 minefields.", "wins", 10, 2, None),
    # ---- Pong
    ("pong_win", "pong", "Serve and win", "Beat the computer.", "wins_cpu", 1, 1, None),
    ("pong_hard", "pong", "No mercy", "Beat the computer on Hard.", "win_hard", 1, 2, None),
    ("pong_shutout", "pong", "Shutout", "Win a match without letting the computer score.", "shutout", 1, 3, None),
    ("pong_10", "pong", "Table champion", "Win 10 matches against the computer.", "wins_cpu", 10, 2, None),
    # ---- Pinball
    ("pin_5000", "pinball", "Pocket money", "Score 5,000 in one game.", "score", 5000, 1, None),
    ("pin_25000", "pinball", "Silver ball", "Score 25,000 in one game.", "score", 25000, 2, None),
    ("pin_100000", "pinball", "Wizard", "Score 100,000 in one game.", "score", 100000, 3, "theme:midnight"),
    ("pin_bumpers", "pinball", "Bumper car", "Hit the bumpers 300 times (all games together).", "bumpers", 300, 1, None),
    ("pin_lanes", "pinball", "Lane keeper", "Light all the lanes 5 times (all games together).", "lanes", 5, 2, None),
    # ---- Pac-Man
    ("pac_1000", "pacman", "Waka waka", "Score 1,000 in one game.", "score", 1000, 1, None),
    ("pac_5000", "pacman", "Maze master", "Score 5,000 in one game.", "score", 5000, 2, None),
    ("pac_clear", "pacman", "Board cleared", "Eat every dot of a maze.", "clears", 1, 2, None),
    ("pac_ghosts", "pacman", "Ghost buster", "Eat 25 ghosts (all games together).", "ghosts", 25, 2, "title:ice"),
    ("pac_fruit", "pacman", "Fruit salad", "Eat 5 pieces of fruit (all games together).", "fruit", 5, 1, None),
    # ---- Space Invaders
    ("inv_500", "invaders", "First contact", "Score 500 in one game.", "score", 500, 1, None),
    ("inv_2000", "invaders", "Defender", "Score 2,000 in one game.", "score", 2000, 2, None),
    ("inv_wave3", "invaders", "Third wave", "Reach wave 3.", "wave", 3, 2, None),
    ("inv_ufo", "invaders", "Flying saucer", "Shoot the red saucer 3 times (all games together).", "ufo", 3, 2, None),
    # ---- Slot machine
    ("slots_spins", "slots", "Spinner", "Spin the reels 50 times.", "spins", 50, 1, None),
    ("slots_big", "slots", "Big win", "Get a big win.", "big", 1, 2, None),
    ("slots_1000", "slots", "Four figures", "Win 1,000 credits with one spin.", "biggest", 1000, 2, None),
    ("slots_jackpot", "slots", "Jackpot!", "Hit a jackpot.", "jackpot", 1, 3, "theme:candy"),
    ("slots_spins_500", "slots", "Reel regular", "Spin the reels 500 times.", "spins", 500, 2, None),
    ("slots_bank_1k", "slots", "Pocket money", "Hold 1,000 credits at once.", "peak", 1000, 1, None),
    ("slots_bank_10k", "slots", "Small stash", "Hold 10,000 credits at once.", "peak", 10000, 1, None),
    ("slots_bank_100k", "slots", "Six figures", "Hold 100,000 credits at once.", "peak", 100000, 2, None),
    ("slots_bank_1m", "slots", "Millionaire", "Hold 1,000,000 credits at once.", "peak", 1000000, 2, None),
    ("slots_bank_10m", "slots", "Multi-millionaire", "Hold 10,000,000 credits at once.", "peak", 10000000, 2, None),
    ("slots_bank_100m", "slots", "Tycoon", "Hold 100,000,000 credits at once.", "peak", 100000000, 3, None),
    ("slots_bank_1t", "slots", "Trillionaire", "Hold 1,000,000,000,000 credits at once.", "peak", 10 ** 12, 3, None),
    ("slots_bank_1qa", "slots", "Quadrillionaire", "Hold a quadrillion credits at once.", "peak", 10 ** 15, 3, None),
    ("slots_bank_1sx", "slots", "Sextillionaire", "Hold a sextillion credits at once.", "peak", 10 ** 21, 3, None),
    ("slots_bank_1b", "slots", "Billionaire", "Hold 1,000,000,000 credits at once.", "peak", 1000000000, 3, None),
    ("slots_up_1", "slots", "First upgrade", "Buy an upgrade for the slot machine.", "upgrades", 1, 1, None),
    ("slots_up_10", "slots", "Tinkerer", "Own 10 upgrades at the same time.", "upgrades", 10, 2, None),
    ("slots_up_50", "slots", "Machinist", "Own 50 upgrades at the same time.", "upgrades", 50, 2, None),
    ("slots_up_100", "slots", "Collector", "Own 100 upgrades at the same time.", "upgrades", 100, 3, None),
    ("slots_maxed", "slots", "Fully upgraded", "Own every upgrade of the shop at the same time.", "maxed", 1, 3, None),
    ("slots_golden", "slots", "Omega machine", "Buy the Omega machine (999 duovigintillion credits).", "golden", 1, 3, None),
    ("slots_income", "slots", "Money while you sleep", "Buy your first generator (they make credits by themselves).", "income", 1, 1, None),
    ("slots_income10", "slots", "Printing money", "Own 10 generators.", "income", 10, 2, None),
    ("slots_income50", "slots", "Money empire", "Own 50 generators.", "income", 50, 3, None),
    ("slots_loan_1", "slots", "Vinnie's customer", "Take out a loan when you can't bet any more.", "loans", 1, 1, None),
    ("slots_repaid_1", "slots", "Good for it", "Pay back a loan.", "repaid", 1, 1, None),
    ("slots_repaid_10", "slots", "Reliable borrower", "Pay back 10 loans.", "repaid", 10, 2, None),
    ("slots_repo", "slots", "Repossessed", "Lose your machine to the loan sharks.", "games_lost", 1, 1, None),
    ("slots_lucky", "slots", "Lucky double", "Double 5 wins with the Lucky spin upgrade.", "lucky", 5, 2, None),
    ("slots_bet1k", "slots", "High roller", "Spin with a total bet of 1,000 or more.", "bet", 1000, 2, None),
    ("slots_bet1m", "slots", "Whale", "Spin with a total bet of 1,000,000 or more.", "bet", 1000000, 3, None),
    ("slots_asc_1", "slots", "Ascended", "Ascend for the first time.", "ascensions", 1, 2, None),
    ("slots_asc_5", "slots", "Reborn", "Ascend 5 times.", "ascensions", 5, 2, None),
    ("slots_asc_25", "slots", "Eternal", "Ascend 25 times.", "ascensions", 25, 3, None),
    ("slots_tok_10", "slots", "Clover collector", "Earn 10 Clover tokens in all.", "tokens", 10, 1, None),
    ("slots_tok_100", "slots", "Clover farmer", "Earn 100 Clover tokens in all.", "tokens", 100, 2, None),
    ("slots_tok_1000", "slots", "Clover baron", "Earn 1,000 Clover tokens in all.", "tokens", 1000, 3, None),
    ("slots_node_1", "slots", "First strand", "Buy a node of the prestige web.", "nodes", 1, 1, None),
    ("slots_node_20", "slots", "Weaver", "Own 20 nodes of the prestige web.", "nodes", 20, 2, None),
    ("slots_node_40", "slots", "Spider queen", "Own 40 nodes of the prestige web.", "nodes", 40, 3, None),
    ("slots_web", "slots", "The whole web", "Own every node of the prestige web.", "webmaster", 1, 3, None),
    # ---- Slot machine: power-ups, Transcend, skins and the Toolbox unlocks
    ("slots_orb_1", "slots", "Got it!", "Click your first power-up orb.", "orbs", 1, 1, None),
    ("slots_orb_10", "slots", "Orb hunter", "Click 10 power-up orbs.", "orbs", 10, 2, None),
    ("slots_orb_50", "slots", "Orb collector", "Click 50 power-up orbs.", "orbs", 50, 2, None),
    ("slots_orb_200", "slots", "Orb tamer", "Click 200 power-up orbs.", "orbs", 200, 3, None),
    ("slots_orb_kinds", "slots", "One of each", "Use all 6 kinds of power-up at least once.", "orb_kinds", 6, 2, None),
    ("slots_up_250", "slots", "Hoarder", "Own 250 upgrades at the same time.", "upgrades", 250, 3, None),
    ("slots_up_350", "slots", "Nearly everything", "Own 350 upgrades at the same time.", "upgrades", 350, 3, None),
    ("slots_bank_1ocx", "slots", "Sextillion and beyond", "Hold 100 sextillion credits at once.", "peak", 10 ** 23, 3, None),
    ("slots_bank_1un", "slots", "Beyond counting", "Hold a septillion credits at once.", "peak", 10 ** 24, 3, None),
    ("slots_winrun5", "slots", "Hot streak", "Win 5 spins in a row.", "winrun", 5, 2, None),
    ("slots_winrun10", "slots", "On fire", "Win 10 spins in a row.", "winrun", 10, 3, None),
    ("slots_free10", "slots", "Free ride", "Get 10 spins that cost nothing.", "freespins", 10, 2, None),
    ("slots_x5", "slots", "Times five", "Make a win pay 5 times as much with the Jackpot chance upgrades.", "mult5", 1, 2, None),
    ("slots_node_60", "slots", "Galaxy weaver", "Own 60 nodes of the prestige web in one cycle.", "nodes", 60, 3, None),
    ("slots_tr_1", "slots", "Transcended", "Transcend for the first time.", "transcends", 1, 3, None),
    ("slots_tr_3", "slots", "Beyond the beyond", "Transcend 3 times.", "transcends", 3, 3, None),
    ("slots_tr_5", "slots", "Cosmic habit", "Transcend 5 times.", "transcends", 5, 3, None),
    ("slots_tr_10", "slots", "Singularity", "Transcend 10 times. Watch what happens.", "transcends", 10, 3, None),
    ("slots_giga_1", "slots", "Beyond the clouds", "Buy your first Aether upgrade.", "giga", 1, 2, None),
    ("slots_giga_5", "slots", "Halfway up", "Buy 5 Aether upgrades.", "giga", 5, 3, None),
    ("slots_giga_10", "slots", "All the way up", "Buy all 10 Aether upgrades.", "giga", 10, 3, None),
    ("slots_aether_10", "slots", "Aether touched", "Earn 10 Aether in all.", "aether", 10, 2, None),
    ("slots_aether_100", "slots", "Aether river", "Earn 100 Aether in all.", "aether", 100, 3, None),
    ("slots_skin_4", "slots", "Wardrobe", "Unlock 4 skins for the machine.", "skins", 4, 2, None),
    ("slots_skin_8", "slots", "Fashion victim", "Unlock all 8 skins for the machine.", "skins", 8, 3, None),
    ("slots_fx_1", "slots", "Special effects", "Unlock an effect with an upgrade.", "effects", 1, 1, None),
    ("slots_fx_7", "slots", "Light show", "Unlock all 7 effects.", "effects", 7, 3, None),
    ("slots_xmas", "slots", "Merry spins", "Spin 100 times with the Christmas skin on.", "xmas", 100, 2, None),
    ("slots_unl_1", "slots", "A gift for the Toolbox", "Unlock something for the rest of the Toolbox with the slot machine.", "unlocks", 1, 1, None),
    ("slots_unl_6", "slots", "Toolbox tinkerer", "Unlock 6 things for the Toolbox with the slot machine.", "unlocks", 6, 2, None),
    ("slots_unl_all", "slots", "Everything unlocked", "Unlock every Toolbox reward of the slot machine.", "unlocks", 24, 3, None),
    ("slots_sym_10", "slots", "More to win with", "Have 10 different symbols on the reels.", "symbols", 10, 2, None),
    ("slots_sym_14", "slots", "Full house", "Have all 14 symbols on the reels.", "symbols", 14, 3, None),
    ("slots_grid_5", "slots", "Wider reels", "Grow the machine to 5 reels wide.", "grid_cols", 5, 2, None),
    ("slots_grid_7", "slots", "Seven wide", "Grow the machine to 7 reels wide.", "grid_cols", 7, 3, None),
    ("slots_grid_35", "slots", "The big board", "Grow the machine to 7 by 5 (35 cells).", "grid_cells", 35, 3, None),
    ("slots_up_450", "slots", "Nearly the whole shop", "Own 450 upgrades at the same time.", "upgrades", 450, 3, None),
    ("slots_bank_1dc", "slots", "Decillionaire", "Hold a decillion credits at once.", "peak", 10 ** 33, 3, None),
    ("slots_bank_1vg", "slots", "Vigintillionaire", "Hold a vigintillion credits at once.", "peak", 10 ** 63, 3, None),
    ("slots_pity_1", "slots", "Luck finds a way", "Have your luck break a streak of dead spins (soft pity).", "pity", 1, 1, None),
    ("slots_pity_25", "slots", "Rescued 25 times", "Have your luck break a dead streak 25 times.", "pity", 25, 2, None),
    ("slots_g_h1", "slots", "Green thumb", "Harvest your first exotic crop.", "g_harvested", 1, 1, None),
    ("slots_g_h100", "slots", "Moon farmer", "Harvest 100 materials in the garden.", "g_harvested", 100, 2, None),
    ("slots_g_h1000", "slots", "Agricultural giant", "Harvest 1,000 materials in the garden.", "g_harvested", 1000, 3, None),
    ("slots_g_b1", "slots", "Cross your fingers", "Crossbreed two crops.", "g_bred", 1, 1, None),
    ("slots_g_b20", "slots", "Mad botanist", "Crossbreed 20 times.", "g_bred", 20, 2, None),
    ("slots_g_c15", "slots", "Seed collector", "See 15 different crops.", "g_codex", 15, 2, None),
    ("slots_g_c30", "slots", "Living catalogue", "See 30 different crops.", "g_codex", 30, 3, None),
    ("slots_g_c48", "slots", "Every last sprout", "See 48 different crops.", "g_codex", 48, 3, None),
    ("slots_g_t4", "slots", "Something rare", "Grow an Epic crop (tier 4).", "g_tier", 4, 2, None),
    ("slots_g_t6", "slots", "Mythic gardener", "Grow a Mythic crop (tier 6).", "g_tier", 6, 3, None),
    ("slots_f_c1", "slots", "First bite", "Catch your first fish.", "f_caught", 1, 1, None),
    ("slots_f_c100", "slots", "Reel deal", "Catch 100 fish.", "f_caught", 100, 2, None),
    ("slots_f_c1000", "slots", "Old man and the sea", "Catch 1,000 fish.", "f_caught", 1000, 3, None),
    ("slots_f_d15", "slots", "Fish collector", "See 15 different fish.", "f_codex", 15, 1, None),
    ("slots_f_d30", "slots", "Aquarium", "See 30 different fish.", "f_codex", 30, 2, None),
    ("slots_f_d54", "slots", "Gotta catch them all", "See 54 different fish.", "f_codex", 54, 3, None),
    ("slots_f_t4", "slots", "Something big", "Catch an Epic fish.", "f_tier", 4, 2, None),
    ("slots_f_t6", "slots", "The one that did not get away", "Catch a Mythic fish.", "f_tier", 6, 3, None),
    ("slots_f_k1", "slots", "Coin collector", "Earn 1,000 Fish coins in all.", "f_coins", 1000, 1, None),
    ("slots_f_k2", "slots", "Fish tycoon", "Earn 1,000,000 Fish coins in all.", "f_coins", 1000000, 3, None),
    ("slots_f_p1", "slots", "Wolf of the sea", "Make 1,000 Fish coins of profit on the market.", "f_profit", 1000, 2, None),
    ("slots_f_x1", "slots", "Treasure hunter", "Find 5 treasure chests.", "f_chests", 5, 2, None),
    ("slots_f_s10", "slots", "Steady hands", "Reel in 10 fish in a row without losing one.", "f_streak", 10, 2, None),
    ("slots_c_1", "slots", "Apprentice smith", "Make your first trinket at the Workbench.", "c_made", 1, 1, None),
    ("slots_c_10", "slots", "Trinket hoard", "Make 10 different trinkets.", "c_made", 10, 2, None),
    ("slots_c_30", "slots", "Master crafter", "Make 30 different trinkets.", "c_made", 30, 3, None),
    ("slots_w_1", "slots", "Make a wish", "Make your first wish at the Shrine.", "w_wishes", 1, 1, None),
    ("slots_w_100", "slots", "A hundred wishes", "Make 100 wishes at the Shrine.", "w_wishes", 100, 2, None),
    ("slots_w_5", "slots", "Five stars!", "Wish for a 5-star blessing.", "w_five", 1, 2, None),
    ("slots_w_b10", "slots", "Blessed", "Wish for 10 different divine blessings.", "w_blessings", 10, 2, None),
    ("slots_w_b30", "slots", "Divine collection", "Wish for 30 different divine blessings.", "w_blessings", 30, 3, None),
    ("slots_skip", "slots", "Time is money", "Buy a time skip with Fish coins.", "s_skips", 1, 1, None),
    ("slots_up_600", "slots", "Shop owner", "Own 600 upgrades at the same time.", "upgrades", 600, 3, None),
    ("slots_up_750", "slots", "The whole catalogue", "Own 750 upgrades at the same time.", "upgrades", 750, 3, None),
    ("slots_g_c64", "slots", "Botanical garden", "See all 64 crops of the garden.", "g_codex", 64, 3, None),
    ("slots_f_d70", "slots", "Deep sea complete", "See all 70 fish of the Codex.", "f_codex", 70, 3, None),
    ("slots_c_50", "slots", "Grand artificer", "Make 50 different trinkets.", "c_made", 50, 3, None),
    ("slots_w_b40", "slots", "Half a pantheon", "Wish for 40 different divine blessings.", "w_blessings", 40, 3, None),
    ("slots_c_70", "slots", "The complete workshop", "Make all 70 trinkets.", "c_made", 70, 3, None),
    ("slots_w_b50", "slots", "The full pantheon", "Wish for all 50 divine blessings.", "w_blessings", 50, 3, None),
    ("slots_f_asc1", "slots", "Ascended angler", "Ascend your Fish tree for the first time.", "f_asc", 1, 2, None),
    ("slots_f_asc5", "slots", "Pearl diver", "Ascend your Fish tree 5 times.", "f_asc", 5, 3, None),
    ("slots_g_heir1", "slots", "Family heirloom", "Buy a permanent Heirloom for the garden.", "g_heir", 1, 1, None),
    ("slots_g_heir40", "slots", "Old money", "Own 40 levels of garden Heirlooms.", "g_heir", 40, 3, None),
    ("slots_a_r100", "slots", "Game night", "Let the Arcade play 100 rounds.", "a_rounds", 100, 1, None),
    ("slots_a_r5000", "slots", "Never leaves the arcade", "Let the Arcade play 5,000 rounds.", "a_rounds", 5000, 3, None),
    ("slots_a_chips", "slots", "Chip millionaire", "Win 1,000,000 Chips in the Arcade in all.", "a_chips", 1000000, 3, None),
    ("slots_a_jack", "slots", "Jackpot!", "Get 10 big rewards from the Arcade.", "a_rewards", 10, 2, None),
    ("slots_h_b25", "slots", "Bricklayer", "Have 25 bricks in your house.", "h_bricks", 25, 1, None),
    ("slots_h_b200", "slots", "Skyscraper", "Have 200 bricks in your house.", "h_bricks", 200, 3, None),
    ("slots_h_reno", "slots", "Renovator", "Renovate your house for the first time.", "h_reno", 1, 2, None),
    ("slots_h_alpha", "slots", "Alpha male", "Earn 1,000 Alpha coins in all.", "h_alpha", 1000, 3, None),
    ("slots_mastery_1", "slots", "Specialist", "Own your first Mastery node of the prestige web.", "mastery", 1, 2, None),
    ("slots_mastery_24", "slots", "Jack of all trades", "Own 24 Mastery nodes in one cycle.", "mastery", 24, 3, None),
    ("slots_mastery_48", "slots", "Grandmaster", "Own all 48 Mastery nodes in one cycle.", "mastery", 48, 3, None),
    ("slots_bank_1qv", "slots", "Past every name", "Hold 10 duovigintillion credits at once.", "peak", 10 ** 70, 3, None),
    # ---- Tic-tac-toe
    ("ttt_win", "tictactoe", "Three in a row", "Win a game against the computer.", "wins_cpu", 1, 1, None),
    ("ttt_draw", "tictactoe", "Stalemate", "Draw 3 games (all games together).", "draws", 3, 1, None),
    ("ttt_hard", "tictactoe", "Unbeatable?", "Win against the Impossible level.", "win_impossible", 1, 3, None),
    ("ttt_10", "tictactoe", "Noughts and crosses", "Win 10 games against the computer.", "wins_cpu", 10, 2, None),
    # ---- Klondike
    ("solitaire_win", "solitaire", "Klondike clear", "Win a game of Klondike.", "wins", 1, 1, None),
    ("solitaire_noundo", "solitaire", "No take-backs", "Win Klondike without using Undo.", "win_noundo", 1, 2, None),
    ("solitaire_hard", "solitaire", "Draw three", "Win Klondike on Hard.", "win_hard", 1, 3, "title:fire"),
    ("solitaire_fast", "solitaire", "Quick hands", "Win Klondike in under 5 minutes.", "win_fast", 1, 2, None),
    ("solitaire_10", "solitaire", "Patience", "Win 10 games of Klondike.", "wins", 10, 2, None),
    # ---- FreeCell
    ("freecell_win", "freecell", "Free the cells", "Win a game of FreeCell.", "wins", 1, 1, None),
    ("freecell_nocells", "freecell", "No cells needed", "Win FreeCell without using a free cell.", "win_nocells", 1, 3, "theme:sunset"),
    ("freecell_noundo", "freecell", "No take-backs", "Win FreeCell without using Undo.", "win_noundo", 1, 2, None),
    ("freecell_hard", "freecell", "Three cells", "Win FreeCell on Hard.", "win_hard", 1, 3, None),
    ("freecell_10", "freecell", "Cell block", "Win 10 games of FreeCell.", "wins", 10, 2, None),
    # ---- Spider
    ("spider_win", "spider", "Web complete", "Win a game of Spider.", "wins", 1, 1, None),
    ("spider_noundo", "spider", "Steady legs", "Win Spider without using Undo.", "win_noundo", 1, 2, None),
    ("spider_hard", "spider", "Four suits", "Win Spider on Hard.", "win_hard", 1, 3, None),
    ("spider_10", "spider", "Arachnophile", "Win 10 games of Spider.", "wins", 10, 2, None),
    # ---- Pyramid
    ("pyramid_win", "pyramid", "Pharaoh", "Win a game of Pyramid.", "wins", 1, 1, None),
    ("pyramid_noundo", "pyramid", "Sealed tomb", "Win Pyramid without using Undo.", "win_noundo", 1, 2, None),
    ("pyramid_hard", "pyramid", "One time through", "Win Pyramid on Hard.", "win_hard", 1, 3, None),
    ("pyramid_10", "pyramid", "Dynasty", "Win 10 games of Pyramid.", "wins", 10, 2, None),
    # ---- TriPeaks
    ("tripeaks_win", "tripeaks", "Peak performance", "Win a game of TriPeaks.", "wins", 1, 1, None),
    ("tripeaks_noundo", "tripeaks", "Surefooted", "Win TriPeaks without using Undo.", "win_noundo", 1, 2, None),
    ("tripeaks_hard", "tripeaks", "No wrapping", "Win TriPeaks on Hard.", "win_hard", 1, 3, None),
    ("tripeaks_10", "tripeaks", "Mountaineer", "Win 10 games of TriPeaks.", "wins", 10, 2, None),
    # ---- Blackjack
    ("blackjack_win", "blackjack", "Beat the dealer", "Win a hand of Blackjack.", "wins", 1, 1, None),
    ("blackjack_natural", "blackjack", "Blackjack!", "Be dealt a blackjack (an ace and a ten).", "naturals", 1, 1, None),
    ("blackjack_streak5", "blackjack", "On a roll", "Win 5 hands in a row.", "streak", 5, 2, None),
    ("blackjack_streak10", "blackjack", "Hot table", "Win 10 hands in a row.", "streak", 10, 3, None),
    ("blackjack_100", "blackjack", "Card shark", "Play 100 hands.", "hands", 100, 2, None),
    # ---- Higher or Lower
    ("highlow_5", "highlow", "Good guess", "Guess right 5 times in a row.", "streak", 5, 1, None),
    ("highlow_10", "highlow", "Gut feeling", "Guess right 10 times in a row.", "streak", 10, 2, None),
    ("highlow_15", "highlow", "Mind reader", "Guess right 15 times in a row.", "streak", 15, 3, "title:mono"),
    ("highlow_200", "highlow", "Gambler", "Make 200 guesses (all games together).", "guesses", 200, 1, None),
    # ---- Breakout
    ("breakout_300", "breakout", "Brick by brick", "Score 300 in one game.", "score", 300, 1, None),
    ("breakout_1500", "breakout", "Wall breaker", "Score 1,500 in one game.", "score", 1500, 2, None),
    ("breakout_level3", "breakout", "Third wall", "Clear 2 walls and reach level 3.", "level", 3, 2, None),
    ("breakout_level6", "breakout", "Demolition crew", "Reach level 6.", "level", 6, 3, "theme:gold"),
    ("breakout_bricks", "breakout", "Rubble", "Break 500 bricks (all games together).", "bricks", 500, 2, None),
    # ---- Blocks
    ("blocks_10", "blocks", "Tidy up", "Clear 10 lines in one game.", "lines", 10, 1, None),
    ("blocks_40", "blocks", "Line cook", "Clear 40 lines in one game.", "lines", 40, 2, None),
    ("blocks_four", "blocks", "Four at once", "Clear four lines with one piece.", "lines_at_once", 4, 2, "title:rainbow"),
    ("blocks_10000", "blocks", "Stacker", "Score 10,000 in one game.", "score", 10000, 3, None),
    # ---- Flap
    ("flap_10", "flap", "Off the ground", "Fly through 10 pipes.", "score", 10, 1, None),
    ("flap_25", "flap", "Sky high", "Fly through 25 pipes.", "score", 25, 2, None),
    ("flap_50", "flap", "Ace of the sky", "Fly through 50 pipes.", "score", 50, 3, None),
    ("flap_500", "flap", "Tired wings", "Flap 500 times (all games together).", "flaps", 500, 1, None),
    # ---- Hopper
    ("hopper_home", "hopper", "Home safe", "Get a frog home.", "homes", 1, 1, None),
    ("hopper_30", "hopper", "Frog fan", "Get 30 frogs home (all games together).", "homes", 30, 2, None),
    ("hopper_level2", "hopper", "Whole pond", "Get all five frogs home and reach level 2.", "level", 2, 2, None),
    ("hopper_1000", "hopper", "Road runner", "Score 1,000 in one game.", "score", 1000, 2, None),
    # ---- the arcade itself
    ("arcade_5", "arcade", "Tourist", "Open 5 different games.", "visited", 5, 1, None),
    ("arcade_12", "arcade", "Globetrotter", "Open 12 different games.", "visited", 12, 2, None),
    ("arcade_all", "arcade", "Arcade regular", "Open every game in the arcade.", "visited", 20, 3, None),
    ("arcade_25", "arcade", "Trophy hunter", "Earn 25 achievements.", "earned", 25, 2, None),
    ("arcade_60", "arcade", "Trophy cabinet", "Earn 60 achievements.", "earned", 60, 3, None),
)
ACH = {a[0]: a for a in ACHIEVEMENTS}

# (id, name) of the games in the order of the achievements list; "arcade" is the arcade itself
GAMES = (("2048", "2048"), ("snake", "Snake"), ("mines", "Minesweeper"), ("pong", "Pong"), ("pinball", "Pinball"), ("pacman", "Pac-Man"),
         ("invaders", "Space Invaders"), ("slots", "Slot machine"), ("tictactoe", "Tic-tac-toe"), ("solitaire", "Klondike"),
         ("freecell", "FreeCell"), ("spider", "Spider"), ("pyramid", "Pyramid"), ("tripeaks", "TriPeaks"), ("blackjack", "Blackjack"),
         ("highlow", "Higher or Lower"), ("breakout", "Breakout"), ("blocks", "Blocks"), ("flap", "Flap"), ("hopper", "Hopper"),
         ("arcade", "The arcade"))
GAME_NAMES = dict(GAMES)
PLAYABLE = tuple(g for g, _n in GAMES if g != "arcade")          # the 20 games (the "visited" counter counts these)

THEMES = {                                                    # id -> (name, the four bands of the sky, the background, the edge of the covers)
    "classic": ("Classic night", ("#0b0f3a", "#0d1347", "#101657", "#131a66"), "#070a28", "#2a2f6e"),
    "ocean": ("Deep ocean", ("#04202e", "#06304a", "#0a4468", "#0e5a85"), "#02131c", "#2a6a8a"),
    "forest": ("Pine forest", ("#06200f", "#0a2c16", "#0f3a1d", "#154a26"), "#04140a", "#2f6b3f"),
    "midnight": ("Midnight", ("#05050a", "#08080f", "#0b0b16", "#0f0f1e"), "#020205", "#3a3a5a"),
    "candy": ("Candy floss", ("#3a0f3a", "#5a1a52", "#7a2a6a", "#9a3a84"), "#240a24", "#b05aa0"),
    "sunset": ("Sunset", ("#2a0a3a", "#4a1040", "#7a1f3f", "#a8343a"), "#1a0624", "#7a3a5e"),
    "gold": ("Gold rush", ("#2a2008", "#3a2d0a", "#4a380c", "#5c460e"), "#1a1405", "#8a6d1c"),
}
TITLES = {                                                    # id -> (name, the colours of the letters of MINI ARCADE)
    "classic": ("Classic", ("#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b", "#4ac8ff", "#a06bff", "#ff6bd0", "#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b")),
    "neon": ("Neon", ("#00ffd5", "#00e5ff", "#ff2bd6", "#b3ff00")),
    "ice": ("Ice", ("#e6f6ff", "#9fdcff", "#6ab8ff", "#4a8cff")),
    "fire": ("Fire", ("#ff3b1f", "#ff7a1a", "#ffb03a", "#ffe94a")),
    "mono": ("Silver", ("#ffffff", "#c8c8d8", "#9a9ab0")),
    "rainbow": ("Rainbow", ("#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b", "#4ac8ff", "#a06bff", "#ff6bd0")),   # the letters themselves scroll through every hue: title_letter()
}
RANKS = ((0, "Rookie"), (5, "Player"), (15, "Gamer"), (30, "Pro"), (50, "Expert"), (80, "Master"), (120, "Champion"), (165, "Legend"))   # (stars, title)


# ---------------------------------------------------------------- the state
def day_of(d=None):
    d = d or datetime.date.today()
    return d.isoformat() if hasattr(d, "isoformat") else str(d)


def clean(raw):
    """The state, made safe to use whatever was in the file."""
    out = {"stats": {}, "earned": {}}
    if not isinstance(raw, dict):
        return out
    stats = raw.get("stats")
    if isinstance(stats, dict):
        for g, d in stats.items():
            if isinstance(g, str) and isinstance(d, dict):
                out["stats"][g] = {k: v for k, v in d.items() if isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0}
    earned = raw.get("earned")
    if isinstance(earned, dict):
        out["earned"] = {k: str(v) for k, v in earned.items() if k in ACH}
    return out


def stat(state, game, key):
    return state["stats"].get(game, {}).get(key, 0)


def record(state, game, key, value=1, add=False, day=None):
    """Something happened in a game. `value` is the number to keep when it is the best so far, or what to add (add=True).
    Returns the ids of the achievements this earned (it can be several, and earning some can earn the trophy ones)."""
    if game not in GAME_NAMES or not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        return []
    d = state["stats"].setdefault(game, {})
    old = d.get(key, 0)
    new = old + value if add else max(old, value)
    if new == old:
        return []
    d[key] = new
    return check(state, day)


def visit(state, game, day=None):
    """A game was opened: counts the different games opened."""
    if game not in PLAYABLE:
        return []
    seen = state["stats"].setdefault("arcade", {})
    k = "seen_" + game
    if seen.get(k):
        return []
    seen[k] = 1
    seen["visited"] = sum(1 for g in PLAYABLE if seen.get("seen_" + g))
    return check(state, day)


def check(state, day=None):
    """Look at every achievement that is not earned yet. Returns the ids that were earned now."""
    out = []
    day = day_of(day)
    again = True
    while again:                                           # earning some counts towards the "trophy" achievements
        again = False
        for a in ACHIEVEMENTS:
            aid, game, _t, _x, key, target = a[:6]
            if aid in state["earned"]:
                continue
            if stat(state, game, key) >= target:
                state["earned"][aid] = day
                out.append(aid)
                st = state["stats"].setdefault("arcade", {})
                if st.get("earned", 0) != len(state["earned"]):
                    st["earned"] = len(state["earned"])
                    again = True
    return out


# ---------------------------------------------------------------- what is earned
def earned_ids(state):
    return [a[0] for a in ACHIEVEMENTS if a[0] in state["earned"]]


def stars(state):
    return sum(a[6] for a in ACHIEVEMENTS if a[0] in state["earned"])


def max_stars():
    return sum(a[6] for a in ACHIEVEMENTS)


def rank(state):
    s = stars(state)
    name = RANKS[0][1]
    for need, title in RANKS:
        if s >= need:
            name = title
    return name


def next_rank(state):
    """(stars needed, title) of the next rank, or None."""
    s = stars(state)
    return next(((n, t) for n, t in RANKS if n > s), None)


def of_game(game):
    return [a for a in ACHIEVEMENTS if a[1] == game]


def progress(state, aid):
    """(what it is now, the target) of an achievement, the first never above the second."""
    a = ACH[aid]
    return min(stat(state, a[1], a[4]), a[5]), a[5]


def game_progress(state, game):
    """(achievements earned, achievements in all) of a game."""
    mine = of_game(game)
    return sum(1 for a in mine if a[0] in state["earned"]), len(mine)


def medal(state, game):
    """The medal a game's cover wears: None, "bronze" (one earned), "silver" (half) or "gold" (all)."""
    got, total = game_progress(state, game)
    if total == 0 or got == 0:
        return None
    if got >= total:
        return "gold"
    return "silver" if got * 2 >= total else "bronze"


MEDAL_COLOURS = {"bronze": "#c8814a", "silver": "#cfd8de", "gold": "#ffd23a"}


# ---------------------------------------------------------------- the rewards
def reward_of(aid):
    return ACH[aid][7]


def reward_name(reward):
    """A reward as words ("Menu theme: Deep ocean")."""
    if not reward:
        return ""
    kind, _, key = reward.partition(":")
    if kind == "theme" and key in THEMES:
        return "Menu theme: " + THEMES[key][0]
    if kind == "title" and key in TITLES:
        return "Title style: " + TITLES[key][0]
    return ""


def unlocked(state, kind):
    """The ids of the themes ("theme") or title styles ("title") that can be used: the free one and those whose achievement is earned."""
    out = ["classic"]
    for a in ACHIEVEMENTS:
        r = a[7]
        if r and r.startswith(kind + ":") and a[0] in state["earned"]:
            out.append(r.split(":", 1)[1])
    return out


def achievement_for(reward):
    return next((a for a in ACHIEVEMENTS if a[7] == reward), None)


def pick(table, wanted, state, kind):
    return wanted if wanted in table and wanted in unlocked(state, kind) else "classic"


def theme(state, wanted):
    return THEMES[pick(THEMES, wanted, state, "theme")]


def title_colours(state, wanted):
    return TITLES[pick(TITLES, wanted, state, "title")][1]


def rainbow_colour(i, t):
    """The colour of letter number i at time t (seconds) of a scrolling rainbow: the hue moves along the letters and with time."""
    import colorsys
    r, g, b = colorsys.hsv_to_rgb((t * 0.3 - i * 0.075) % 1.0, 0.7, 1.0)
    return "#%02x%02x%02x" % (int(r * 255 + 0.5), int(g * 255 + 0.5), int(b * 255 + 0.5))


def title_letter(state, wanted, i, t):
    """The colour of letter number i of the arcade's title at time t. Every style is a fixed list of colours handed out letter by letter,
    except Rainbow, which scrolls."""
    key = pick(TITLES, wanted, state, "title")
    if key == "rainbow":
        return rainbow_colour(i, t)
    cols = TITLES[key][1]
    return cols[i % len(cols)]
