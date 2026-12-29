import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from grabber import moves, web_actions
from grabber.battles import associate_battles, drop_bad_battle_items
from grabber.items import confirmed_item_catalog, delete_item, rename_item, save_item_record
from grabber.pokedex import pokedex_record, save_pokedex_record
from grabber.pokemon import delete_pokemon
from grabber.skills import ensure_skill_tables, save_skill_details
from grabber.spoilers import is_encountered, mark_encountered, set_hide_spoilers, spoiler_names, tag_spoiler
from grabber.store import connect, insert_event
from grabber.web_session import WebSession
from grabber.xp_watch import _loot_record


class QaFixTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.folder / "test.sqlite"
        self.enterContext(mock.patch.object(moves, "incomplete_moves_path", return_value=self.folder / "held.json"))
        self.session = WebSession(self.db, self.folder, self.folder, live=False)
        self.addCleanup(self.session.close)
        self.conn = self.session.conn
        self.count = 0
        self.event("location", "Route 30", "Entered Route 30", {})

    def event(self, kind, subject, summary, fields, status="confirmed"):
        self.count += 1
        event_id = insert_event(
            self.conn, patch="test", session_file=None, kind=kind, subject=subject,
            summary=summary, fields=fields, fingerprint=f"qa:{self.count}",
        )
        self.conn.execute("UPDATE events SET status = ? WHERE id = ?", (status, event_id))
        self.conn.commit()
        return event_id

    def row(self, event_id):
        row = self.conn.execute("SELECT summary, fields_json FROM events WHERE id = ?", (event_id,)).fetchone()
        return (row["summary"], json.loads(row["fields_json"])) if row else (None, None)

    def harvest(self, *items, amount=10):
        loot = _loot_record([{"verb": "mined", "quantity": 1, "item": item} for item in items])
        fields = {"skill": "Mining", "amount": amount, "level": 3, "location": "Route 30", "note": "", **loot}
        return self.event("xp", "Mining", f"Mining gained {amount} XP at level 3. {loot['loot']} Found at Route 30.", fields)

    def loot(self, item, status="confirmed"):
        return self.event(
            "battle", "Spinarak", f"Ursaring stole Spinarak's {item}. Route 30.",
            {"species": "Spinarak", "item": item, "method": "stolen", "thief": "Ursaring", "wild_seen": ["Spinarak"]},
            status,
        )

    def item(self, name):
        save_item_record(self.conn, name, description="A thing.", thumbnail="", wiki_page=name, thumbnail_source="pack")
        self.conn.commit()

    def test_update_wiki_pages_runs(self):
        with mock.patch.object(web_actions, "refresh_pages", return_value=0), \
                mock.patch.object(web_actions, "refresh_item_snapshots", return_value=0):
            result = web_actions.download_wiki_pages(self.session)
        self.assertTrue(result["ok"], result)

    def test_rename_skill(self):
        ensure_skill_tables(self.conn)
        for name in ("Delving", "Diving"):
            self.conn.execute("INSERT INTO skill_info (skill) VALUES (?)", (name,))
        self.assertEqual(save_skill_details(self.conn, "Delving", "", "", "Spelunking"), "Spelunking")
        with self.assertRaises(ValueError):
            save_skill_details(self.conn, "Spelunking", "", "", "diving")

    def test_battle_edit_survives_cleanup(self):
        event_id = self.event("battle", "Ursaring", "x", {"species": "Ursaring", "amount": 20, "wild_seen": ["Oddish"]})
        associate_battles(self.conn)
        self.assertIn("Oddish", self.row(event_id)[0])
        web_actions.save_event(self.session, {"id": event_id, "subject": "Ursaring", "summary": "My note"})
        associate_battles(self.conn)
        summary, fields = self.row(event_id)
        self.assertEqual(summary, "My note")
        self.assertEqual(fields["location"], "Route 30")

    def test_cleanup_keeps_confirmed_and_renamed_loot(self):
        long_name = "A Very Long Hand Written Item Name Indeed"
        confirmed = self.loot("Silk")
        rename_item(self.conn, self.db, "Silk", long_name)
        raw = self.loot("Sticky Web", "raw")
        rename_item(self.conn, self.db, "Sticky Web", long_name)
        kept = self.loot("fainted")
        junk = self.loot("appeared", "raw")
        self.assertEqual(drop_bad_battle_items(self.conn), 1)
        self.assertIsNone(self.row(junk)[0])
        for event_id in (confirmed, raw, kept):
            self.assertIsNotNone(self.row(event_id)[0])

    def test_delete_item_keeps_shared_rows(self):
        alone = self.harvest("Stone")
        shared = self.harvest("Stone", "Copper Chunk", amount=11)
        self.item("Stone")
        preview = web_actions.delete_preview(self.session, {"item": "Stone"})["message"]
        self.assertIn("deletes 1 log row.", preview)
        self.assertIn("1 log row with other loot", preview)
        self.assertEqual(delete_item(self.conn, self.db, "Stone"), 1)
        self.assertIsNone(self.row(alone)[0])
        summary, fields = self.row(shared)
        self.assertEqual(summary, "Mining gained 11 XP at level 3. You mined 1 Copper Chunk. Found at Route 30.")
        self.assertEqual(fields["item"], "Copper Chunk")

    def test_validation(self):
        self.assertFalse(web_actions.add_unlock(self.session, {"skill": "Mining", "item": "Ore", "level": "Lv 5"})["ok"])
        moves.save_move_record(self.conn, "zap", {"name": "Zap", "power": 40, "description": "Zaps."})
        save = lambda **kw: web_actions.save_move(self.session, {"identifier": "zap", **kw})
        self.assertFalse(save(power="lots")["ok"])
        self.assertFalse(save(accuracy="9.5")["ok"])
        self.assertFalse(save(description=" ")["ok"])
        self.assertFalse(save(contact="maybe")["ok"])
        self.assertEqual(moves.move_record(self.conn, "zap")["power"], 40)
        self.assertTrue(save(power="", accuracy="90%", priority="-1", contact="true")["ok"])
        record = moves.move_record(self.conn, "zap")
        self.assertEqual((record["power"], record["accuracy"], record["priority"]), (None, 90, -1))
        save_pokedex_record(self.conn, "Oddish", {"hp": "45"})
        self.assertFalse(web_actions.save_pokedex(self.session, {"species": "Oddish", "hp": "abc"})["ok"])
        self.assertEqual(pokedex_record(self.conn, "Oddish")["hp"], "45")
        self.assertTrue(web_actions.save_pokedex(self.session, {"species": "Oddish", "hp": "50"})["ok"])

    def test_user_move_without_description_is_kept(self):
        moves.save_move_record(self.conn, "zap", {"name": "Zap"})
        moves.save_move_record(self.conn, "zap", {"name": "Zap", "description": ""})
        self.assertEqual(moves.park_incomplete_moves(self.conn), 0)

    def test_rename_keeps_item_visible(self):
        set_hide_spoilers(self.conn, True)
        for name in ("Berry A", "Berry B"):
            self.item(name)
        mark_encountered(self.conn, "item", "Berry A")
        tag_spoiler(self.conn, "item", "Berry B")
        self.conn.commit()
        rename_item(self.conn, self.db, "Berry A", "Berry C")
        self.assertTrue(is_encountered(self.conn, "item", "berry c"))
        self.assertIn("Berry C", [card["item"] for card in self.session.list_items({})])
        rename_item(self.conn, self.db, "Berry C", "Berry B")
        self.assertTrue(is_encountered(self.conn, "item", "Berry B"))
        self.assertNotIn("berry b", spoiler_names(self.conn, "item"))

    def test_note_detail(self):
        web_actions.add_note(self.session, {"kind": "note", "subject": "Oddish", "summary": "Seen", "detail": "By the pond"})
        rows = self.session.list_logs({"search": "pond"})
        self.assertEqual(rows[0]["detail"], "By the pond")
        event_id = rows[0]["id"]
        self.assertEqual(web_actions.get_event(self.session, {"id": event_id})["note_detail"], "By the pond")
        web_actions.save_event(self.session, {"id": event_id, "subject": "Oddish", "summary": "Seen", "detail": "Near a tree"})
        self.assertEqual(self.row(event_id)[1]["detail"], "Near a tree")

    def test_unlock_links_only_saved_items(self):
        ensure_skill_tables(self.conn)
        self.conn.execute("INSERT INTO skill_info (skill) VALUES ('Delving')")
        self.item("Delver Ore")
        for name in ("Delver Ore", "Delver Rock"):
            web_actions.add_unlock(self.session, {"skill": "Delving", "item": name, "level": "2"})
        links = {row["item"]: row["has_item"] for row in self.session.get_skill("Delving")["unlocks"]}
        self.assertEqual(links, {"Delver Ore": True, "Delver Rock": False})

    def test_learner_cache_follows_edits(self):
        moves.learner_index(self.conn)
        learn = {"moves": {"level_up": [{"level": "5", "move": "Zap Zap"}]}}
        save_pokedex_record(self.conn, "Oddish", learn)
        self.assertIn("zap zap", moves.learner_index(self.conn))
        other = connect(self.db)
        save_pokedex_record(other, "Oddish", {"moves": {"level_up": [{"level": "5", "move": "Zip Zip"}]}})
        other.close()
        self.assertIn("zip zip", moves.learner_index(self.conn))
        delete_pokemon(self.conn, "Oddish")
        self.assertNotIn("zip zip", moves.learner_index(self.conn))

    def test_item_cache_and_subset(self):
        self.harvest("Stone")
        self.item("Stone")
        self.item("Pebble")
        full = [entry for entry in confirmed_item_catalog(self.conn) if entry["item"] == "Stone"]
        self.assertEqual(confirmed_item_catalog(self.conn, None, {"stone"}), full)
        set_hide_spoilers(self.conn, False)
        self.assertIn("Pebble", [card["item"] for card in self.session.list_items({"search": "peb"})])
        delete_item(self.conn, self.db, "Pebble")
        self.assertEqual(self.session.list_items({"search": "peb"}), [])


if __name__ == "__main__":
    unittest.main()
