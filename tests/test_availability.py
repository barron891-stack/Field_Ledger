import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from grabber.availability import (
    build_catalog,
    group_cells,
    location_section_lines,
    merged_location_rows,
    normalize_place,
    places_match,
    time_text,
)
from grabber.wiki_text import pokemon_page_text


CATERPIE = {
    "dex": "010",
    "name": "Caterpie",
    "availability": "Obtainable",
    "cells": ["Route 33", "Tall Grass", "M", "D", "Route 29", "Trees", "M", "D", "N", "Oak trees"],
}


class AvailabilityTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.path = folder / "pokemon_availability.json"
        self.path.write_text(json.dumps(build_catalog([CATERPIE])), encoding="utf-8")
        self.enterContext(patch("grabber.availability.availability_path", return_value=self.path))
        from grabber import availability
        availability._CACHE = None

    def test_groups_method_time_and_notes(self):
        spawns, notes = group_cells([
            "Route 33", "Tall Grass", "M", "D",
            "Route 29", "Trees", "M", "D", "N", "Oak trees",
            "Possible Questionnaire starter",
        ])
        self.assertEqual(notes, ["Possible Questionnaire starter"])
        self.assertEqual(spawns[0]["method"], "Tall Grass")
        self.assertEqual(spawns[0]["times"], ["M", "D"])
        self.assertEqual(spawns[1]["notes"], "Oak trees")
        self.assertEqual(time_text(["M", "D"]), "Dawn & Morning, Day")
        tree_spawns, tree_notes = group_cells(["Route 32", "Tree", "D", "Oak trees"])
        self.assertEqual(tree_notes, [])
        self.assertEqual(tree_spawns[0]["method"], "Trees")
        self.assertEqual(tree_spawns[0]["times"], ["D"])
        freeform, leftover = group_cells(["Route 38, Tall Grass, Morning confirmed, left part of route."])
        self.assertEqual(leftover, [])
        self.assertEqual(freeform[0]["location"], "Route 38")
        self.assertEqual(freeform[0]["method"], "Tall Grass")
        self.assertEqual(freeform[0]["times"], ["M"])
        vigoroth, vigoroth_notes = group_cells([
            "Used to be a rare spawn in Union Forest (Tall Grass). Has not been seen anymore since encounters became enraged in Union Forest.",
            "Evolve Slakoth (Lv. 18)",
        ])
        self.assertEqual(vigoroth, [])
        self.assertEqual(len(vigoroth_notes), 2)
        venomoth, venomoth_notes = group_cells([
            "South Cherry Cape", "Tall Grass", "N",
            "Grass patch between beach and Old Bark Forest den",
            "Old Bark Forest", "Enraged", "N", "Den near South Cherry Cape",
            "Evolve Venonat (Lv. 31)",
        ])
        self.assertEqual([row["location"] for row in venomoth], ["South Cherry Cape", "Old Bark Forest"])
        self.assertEqual(venomoth[0]["notes"], "Grass patch between beach and Old Bark Forest den")
        self.assertEqual(venomoth[1]["notes"], "Den near South Cherry Cape")
        self.assertEqual(venomoth_notes, ["Evolve Venonat (Lv. 31)"])
        golbat, _golbat_notes = group_cells([
            "Route 32", "Trees", "D",
            "Oak, Elm trees, left of Cherry Bay, in front of cave entrance at end of hidden forest path",
        ])
        self.assertEqual(golbat[0]["location"], "Route 32")
        self.assertEqual(golbat[0]["notes"], "Oak, Elm trees, left of Cherry Bay, in front of cave entrance at end of hidden forest path")
        forretress, _forretress_notes = group_cells([
            "Route 46", "Trees", "D", "N",
            "Elm trees in hidden glade, coming from New Bark via hidden path",
        ])
        self.assertEqual(forretress[0]["location"], "Route 46")
        self.assertEqual(forretress[0]["notes"], "Elm trees in hidden glade, coming from New Bark via hidden path")
        golbat_cave, _golbat_cave_notes = group_cells([
            "Dark Cave F1", "Cave Floor", "N", "Room 1 top right corner, Room 2",
            "Dark Cave B1", "Mud Tiles", "N", "Right side",
        ])
        self.assertEqual([row["location"] for row in golbat_cave], ["Dark Cave", "Dark Cave B1"])

    def test_wiki_locations_keep_play_routes_separate(self):
        text = "\n".join(location_section_lines("Caterpie", ["Route 33", "Route 46"]))
        self.assertIn('{| class="wikitable sortable"', text)
        self.assertIn("Tall Grass", text)
        self.assertIn("Dawn & Morning, Day", text)
        self.assertNotIn("Oak trees", text)
        self.assertNotIn("Notes", text)
        self.assertIn("====Recorded in play====", text)
        self.assertIn("[[Route 46]]", text)

    def test_app_locations_merge_journal_and_play_routes(self):
        rows = merged_location_rows(
            [
                {"location": "Route 33", "method": "Tall Grass", "times": ["M", "D"]},
                {"location": "Route 29", "method": "Trees", "times": ["M", "D", "N"]},
                {"location": "Union Cave F1", "method": "Cave Floor", "times": ["D"]},
            ],
            ["Route 33", "Route 46", "Union Cave"],
        )
        labels = [row["label"] for row in rows]
        self.assertEqual(labels, [
            "Route 33 (AJ) (FL)",
            "Route 29 (AJ)",
            "Union Cave (AJ) (FL)",
            "Route 46 (FL)",
        ])
        self.assertTrue(places_match("Union Cave", "Union Cave F1"))
        self.assertFalse(places_match("Union Forest", "South Union Forest"))
        self.assertEqual(normalize_place("Union Cave F1"), "Union Cave")
        self.assertEqual(normalize_place("Dark Cave F1"), "Dark Cave")
        self.assertEqual(normalize_place("Dark Cave B1"), "Dark Cave B1")
        self.assertTrue(places_match("Dark Cave", "Dark Cave F1"))
        self.assertFalse(places_match("Dark Cave", "Dark Cave B1"))
        cave_rows = merged_location_rows(
            [
                {"location": "Dark Cave F1", "method": "Cave Floor", "times": ["N"]},
                {"location": "Dark Cave B1", "method": "Mud Tiles", "times": ["N"]},
            ],
            ["Dark Cave"],
        )
        self.assertEqual(
            [row["label"] for row in cave_rows],
            ["Dark Cave (AJ) (FL)", "Dark Cave B1 (AJ)"],
        )

    def test_pokemon_page_uses_availability_table(self):
        text = pokemon_page_text("Caterpie", ["Route 46"], [], {"species": "Caterpie", "dex_number": "10", "types": "Bug"})
        self.assertIn("===Locations===", text)
        self.assertIn("Trees", text)
        self.assertIn("Recorded in play", text)
        self.assertIn("[[Route 46]]", text)
        self.assertNotIn("Oak trees", text)
