import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from grabber.crafting import (
    attach_unlock_crafts,
    clear_cache,
    craft_detail,
    find_craft,
    list_crafts,
    growth_text,
    parse_journal,
)
from grabber.skills import ensure_skill_tables
from grabber.store import connect


JOURNAL = ("\n" * 210) + """
________________
Berry Farming
Name
Req. Lv.
Difficulty
Growth
Stage
Seed
Yield
Exp
None
Bronze
Silver
Gold
+50%
Oran
1
1
20 hours
5 hours
Yes
2 - 5
6
7
8
9
11
Occa
1
5
24 hours
(1 day)
6 hours
No
2 - 5
120
129
141
161
193
________________
Apricorn Farming
Name
Req. Lv.
Difficulty
Growth
Stage
Seed
Yield
Exp
None
Bronze
Silver
Gold
+50%
Red
1
1
22 hours
5.5 hours
Yes
3 - 6
8
9
9
11
13
Orange
49
5
?
?
Yes
2 - 5
350
360
404
460
552
________________
Handicraft
Component Crafting Recipes
Received Item
Lv.
Exp.
Value
Ingredient 1
Twine
1
5
15
2
Plant Fibre
Tool Crafting Recipes
Received Item
Handle
Lv.
Exp.
Value
Ingredient 1
Ingredient 2
Bronze Pickaxe
Oak
1
12
980
1
Bronze Pickaxe Head
1
Oak Tool Handle
________________
Poké Ball Smithing
Received Item
Lv.
Exp.
Value
Ingredient 1
Ingredient 2
Poke Ball
1
8
20
1
Red Apricorn
1
Tumblestone
________________
Disassembly
Received Item
Lv.
Exp.
Crafting Ingredient
5
Bronze Dust
1
10
1
Bronze Bar
________________
Smelting
Received Item
Qty
Lv.
Exp.
Ingredient
4
Fuel-Grade Charcoal
1
20
3
Oak Log
Received Item
Lv.
Exp.
Fuel
Value
Ore 1
Bronze Bar
1
11
10s
70
2
Sand
2
Copper Chunk
________________
Cooking
Received Item
Lv.
Exp.
Value
Ingredient 1
Boiled Egg
1
9
150
1
Egg
________________
"""


class CraftingTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.catalog_path = folder / "crafting.json"
        catalog = parse_journal(JOURNAL)
        self.catalog_path.write_text(json.dumps(catalog), encoding="utf-8")
        self.enterContext(patch("grabber.crafting.crafting_path", return_value=self.catalog_path))
        self.enterContext(patch("grabber.crafting.journal_path", return_value=folder / "missing.txt"))
        clear_cache()
        self.db = folder / "grabber.sqlite"
        self.conn = connect(self.db)
        ensure_skill_tables(self.conn)
        self.conn.execute(
            "INSERT INTO item_info (item, sell_value) VALUES (?, ?)",
            ("Twine", 15),
        )
        self.conn.execute(
            "INSERT INTO item_info (item, sell_value) VALUES (?, ?)",
            ("Oran Berry", 7),
        )
        self.conn.execute(
            "INSERT INTO skill_unlocks (skill, item, level, kind) VALUES (?, ?, ?, ?)",
            ("Handicraft", "Twine", 1, "Recipe"),
        )
        self.conn.execute(
            "INSERT INTO skill_unlocks (skill, item, level, kind) VALUES (?, ?, ?, ?)",
            ("Handicraft", "Bronze Pickaxe (Oak handle)", 1, "Recipe"),
        )
        self.conn.execute(
            "INSERT INTO skill_unlocks (skill, item, level, kind) VALUES (?, ?, ?, ?)",
            ("Poké Ball Smithing", "Poké Ball", 1, "Recipe"),
        )
        self.conn.execute(
            "INSERT INTO skill_unlocks (skill, item, level, kind) VALUES (?, ?, ?, ?)",
            ("Berry Farming", "Oran Berry", None, "Crop"),
        )
        self.conn.execute(
            "INSERT INTO skill_unlocks (skill, item, level, kind) VALUES (?, ?, ?, ?)",
            ("Disassembly", "Bronze Bar", 1, "Disassemble"),
        )
        self.conn.execute(
            "INSERT INTO skill_unlocks (skill, item, level, kind) VALUES (?, ?, ?, ?)",
            ("Alchemy", "Fine Remedy", None, "Medicine"),
        )
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        clear_cache()

    def test_parser_reads_recipes_and_split_growth(self):
        catalog = parse_journal(JOURNAL)
        names = {row["name"] for row in catalog["recipes"]}
        self.assertIn("Twine", names)
        self.assertIn("Bronze Pickaxe", names)
        self.assertIn("Poke Ball", names)
        self.assertIn("Bronze Bar", names)
        self.assertIn("Fuel-Grade Charcoal", names)
        plants = {row["name"]: row for row in catalog["plants"]}
        self.assertEqual(plants["Occa Berry"]["growth"], "24 hours (1 day)")
        self.assertEqual(plants["Orange Apricorn"]["growth"], "?")
        self.assertEqual(growth_text("64 hours (2.7 hours)"), "64 hours (2.7 days)")
        self.assertEqual(growth_text("32 hours (1.3 days)"), "32 hours (1.3 days)")
        self.assertEqual(plants["Red Apricorn"]["xp"], "8")
        twine = next(row for row in catalog["recipes"] if row["name"] == "Twine")
        self.assertEqual(twine["materials"], [{"qty": "2", "item": "Plant Fibre"}])
        pickaxe = next(row for row in catalog["recipes"] if row["name"] == "Bronze Pickaxe")
        self.assertEqual(pickaxe["handle"], "Oak")
        dust = next(row for row in catalog["recipes"] if row["name"] == "Bronze Dust")
        self.assertEqual(dust["materials"], [{"qty": "1", "item": "Bronze Bar"}])

    def test_unlocks_open_matching_crafts(self):
        self.assertEqual(find_craft("Handicraft", "Twine", "Recipe")["id"], "recipe-handicraft-twine")
        self.assertEqual(
            find_craft("Handicraft", "Bronze Pickaxe (Oak handle)", "Recipe")["handle"],
            "Oak",
        )
        self.assertEqual(find_craft("Poké Ball Smithing", "Poké Ball", "Recipe")["name"], "Poke Ball")
        self.assertEqual(find_craft("Berry Farming", "Oran Berry", "Crop")["name"], "Oran Berry")
        self.assertEqual(find_craft("Disassembly", "Bronze Bar", "Disassemble")["name"], "Bronze Dust")
        attached = attach_unlock_crafts("Alchemy", [{"item": "Fine Remedy", "kind": "Medicine", "level": None}])
        self.assertTrue(attached[0]["craft_id"].startswith("unlock-alchemy-fine-remedy"))

    def test_detail_uses_saved_sell_value(self):
        twine = craft_detail(self.conn, "recipe-handicraft-twine")
        self.assertEqual(twine["value"], "15")
        oran = craft_detail(self.conn, "plant-berry-farming-oran-berry")
        self.assertEqual(oran["value"], "7")
        self.assertEqual(oran["xp"], "6")
        cards = {row["name"]: row for row in list_crafts(self.conn)}
        self.assertEqual(cards["Twine"]["value"], "15")
        self.assertIn("Fine Remedy", cards)


if __name__ == "__main__":
    unittest.main()
