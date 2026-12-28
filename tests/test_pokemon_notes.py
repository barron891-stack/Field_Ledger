import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from grabber.availability import build_catalog, location_section_lines
from grabber.pokemon_notes import (
    add_free_note,
    delete_free_note,
    free_notes,
    save_free_note,
    save_spawn_note,
    spawn_note_map,
)
from grabber.store import connect
from grabber.wiki_text import pokemon_page_text


CATERPIE = {
    "dex": "010",
    "name": "Caterpie",
    "availability": "Obtainable",
    "cells": ["Route 33", "Tall Grass", "M", "D", "Route 29", "Trees", "M", "D", "N", "Oak trees"],
}


class PokemonNoteTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.path = folder / "pokemon_availability.json"
        self.path.write_text(json.dumps(build_catalog([CATERPIE])), encoding="utf-8")
        self.enterContext(patch("grabber.availability.availability_path", return_value=self.path))
        from grabber import availability
        availability._CACHE = None
        self.db = folder / "grabber.sqlite"
        self.conn = connect(self.db)
        self.conn.execute(
            "INSERT INTO pokedex_info (species, dex_number, types, category, description) VALUES (?, ?, ?, ?, ?)",
            ("Caterpie", "010", "Bug", "Worm Pokemon", ""),
        )
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def test_journal_notes_seed_locally_and_stay_out_of_wiki_text(self):
        notes = spawn_note_map(self.conn, "Caterpie")
        self.assertEqual(notes.get("Route 29\tTrees"), "Oak trees")
        text = pokemon_page_text("Caterpie", ["Route 46"], [], {"species": "Caterpie", "dex_number": "10", "types": "Bug"})
        self.assertNotIn("Oak trees", text)
        self.assertNotIn("!! Notes", text)
        self.assertIn("Trees", "\n".join(location_section_lines("Caterpie", ["Route 46"])))

    def test_player_can_edit_and_delete_local_notes(self):
        save_spawn_note(self.conn, "Caterpie", "Route 29", "Trees", "Check oak trees at night")
        self.assertEqual(spawn_note_map(self.conn, "Caterpie").get("Route 29\tTrees"), "Check oak trees at night")
        edited = pokemon_page_text("Caterpie", ["Route 46"], [], {"species": "Caterpie", "dex_number": "10", "types": "Bug"})
        self.assertNotIn("Check oak trees at night", edited)
        self.assertNotIn("Oak trees", edited)
        save_spawn_note(self.conn, "Caterpie", "Route 29", "Trees", "")
        self.assertEqual(spawn_note_map(self.conn, "Caterpie").get("Route 29\tTrees"), "")
        add_free_note(self.conn, "Caterpie", "Trees on the left hill")
        saved = free_notes(self.conn, "Caterpie")
        self.assertEqual(saved[0]["note"], "Trees on the left hill")
        save_free_note(self.conn, saved[0]["id"], "Left hill oaks")
        self.assertEqual(free_notes(self.conn, "Caterpie")[0]["note"], "Left hill oaks")
        delete_free_note(self.conn, saved[0]["id"])
        self.assertEqual(free_notes(self.conn, "Caterpie"), [])
        again = spawn_note_map(self.conn, "Caterpie")
        self.assertEqual(again.get("Route 29\tTrees"), "")

    def test_later_journal_spawn_notes_fill_in_without_reseeding_free_notes(self):
        spawn_note_map(self.conn, "Caterpie")
        self.path.write_text(json.dumps(build_catalog([{
            "dex": "010",
            "name": "Caterpie",
            "availability": "Obtainable",
            "cells": [
                "Route 33", "Tall Grass", "M", "D",
                "Route 29", "Trees", "M", "D", "N", "Oak trees",
                "South Cherry Cape", "Tall Grass", "N",
                "Grass patch between beach and Old Bark Forest den",
            ],
        }])), encoding="utf-8")
        from grabber import availability
        availability._CACHE = None
        notes = spawn_note_map(self.conn, "Caterpie")
        self.assertEqual(notes.get("South Cherry Cape\tTall Grass"), "Grass patch between beach and Old Bark Forest den")
        self.assertEqual(free_notes(self.conn, "Caterpie"), [])

    def test_dark_cave_f1_notes_move_onto_dark_cave(self):
        from grabber.pokemon_notes import remap_spawn_note_places, spawn_key
        from grabber.store import utc_now

        self.path.write_text(json.dumps(build_catalog([{
            "dex": "041",
            "name": "Zubat",
            "availability": "Obtainable",
            "cells": ["Dark Cave F1", "Cave Floor", "N", "Room 1 top right corner, Room 2"],
        }])), encoding="utf-8")
        from grabber import availability
        availability._CACHE = None
        self.conn.execute(
            "INSERT INTO pokedex_info (species, dex_number, types, category, description) VALUES (?, ?, ?, ?, ?)",
            ("Zubat", "041", "Poison", "Bat Pokemon", ""),
        )
        self.conn.execute(
            """
            INSERT INTO pokemon_spawn_notes (species, spawn_key, note, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            ("Zubat", "Dark Cave F1\tCave Floor", "Room 1 top right corner, Room 2", utc_now()),
        )
        self.conn.commit()
        remap_spawn_note_places(self.conn, "Zubat")
        notes = spawn_note_map(self.conn, "Zubat")
        self.assertEqual(notes.get(spawn_key("Dark Cave F1", "Cave Floor")), "Room 1 top right corner, Room 2")
        self.assertNotIn("Dark Cave F1\tCave Floor", notes)

    def test_union_cave_f1_notes_move_onto_union_cave(self):
        from grabber.pokemon_notes import remap_spawn_note_places, spawn_key
        from grabber.store import utc_now

        self.path.write_text(json.dumps(build_catalog([{
            "dex": "194",
            "name": "Wooper",
            "availability": "Obtainable",
            "cells": ["Union Cave F1", "Cave Floor", "N", "Near center lake"],
        }])), encoding="utf-8")
        from grabber import availability
        availability._CACHE = None
        self.conn.execute(
            "INSERT INTO pokedex_info (species, dex_number, types, category, description) VALUES (?, ?, ?, ?, ?)",
            ("Wooper", "194", "Water", "Water Fish Pokemon", ""),
        )
        self.conn.execute(
            """
            INSERT INTO pokemon_spawn_notes (species, spawn_key, note, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            ("Wooper", "Union Cave F1\tCave Floor", "Near center lake", utc_now()),
        )
        self.conn.commit()
        remap_spawn_note_places(self.conn, "Wooper")
        notes = spawn_note_map(self.conn, "Wooper")
        self.assertEqual(notes.get(spawn_key("Union Cave F1", "Cave Floor")), "Near center lake")
        self.assertNotIn("Union Cave F1\tCave Floor", notes)
