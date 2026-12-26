import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from grabber.battles import refresh_battles
from grabber.ingest import _save_cursor
from grabber.items import backfill_harvest_locations
from grabber.pokemon import backfill_tracker_locations
from grabber.spoilers import mark_encountered
from grabber.store import insert_event, set_setting
from grabber.web_session import WebSession
from grabber.xp_watch import XpWatch, hud_place


class LiveCatalogTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.session = WebSession(folder / "test.sqlite", folder, folder, live=False)
        self.addCleanup(self.session.close)
        self.conn = self.session.conn
        self.sequence = 0

    def event(self, kind, name, fields):
        self.sequence += 1
        return insert_event(
            self.conn, patch="test", session_file=None, kind=kind, subject=name,
            summary=f"Entered {name}" if kind == "location" else name, fields=fields,
            fingerprint=f"test:{self.sequence}",
        )

    def test_identical_status_messages_still_advance_the_task_counter(self):
        first = self.session.status()["watch_seq"]
        self.session.watch_message = "Saved Pokédex scan for Caterpie."
        second = self.session.status()
        self.assertEqual(second["watch_message"], "Saved Pokédex scan for Caterpie.")
        self.assertGreater(second["watch_seq"], first)
        self.session.watch_message = "Saved Pokédex scan for Caterpie."
        self.assertGreater(self.session.status()["watch_seq"], second["watch_seq"])

    def test_revision_changes_on_update_not_idle_poll(self):
        event_id = self.event("tracker", "Caterpie", {"species_id": 10})
        _save_cursor(self.conn, Path("test.log"), 1, None)
        revision = self.session.status()["revision"]
        _save_cursor(self.conn, Path("test.log"), 1, None)
        self.assertEqual(revision, self.session.status()["revision"])
        self.conn.execute("UPDATE events SET summary='Updated' WHERE id=?", (event_id,))
        self.assertNotEqual(revision, self.session.status()["revision"])

    def test_item_rate_uses_amount_and_excludes_rejections_and_idle_gaps(self):
        self.conn.execute("INSERT INTO item_info(item) VALUES ('Test Berry')")
        for minute in (0, 1, 2, 35):
            event_id = self.event("xp", "Foraging", {"amount": 25, "item": "Test Berry"})
            self.conn.execute(
                "UPDATE events SET created_at=?, status=? WHERE id=?",
                (f"2026-12-26T12:{minute:02}:00Z", "rejected" if minute == 2 else "raw", event_id),
            )
        self.assertEqual(self.session.get_item("Test Berry")["average_xp_hour"], 3000)

    def test_learners_combine_methods_and_respect_spoilers(self):
        self.conn.execute("INSERT INTO move_info(identifier,name) VALUES ('test','Test Move')")
        moves = {"level_up": [{"move": "Test Move", "level": 5}], "tm": [{"move": "test move", "tm": "TM01"}]}
        for species in ("Seen", "Unseen"):
            self.conn.execute("INSERT INTO pokedex_info(species,moves_json) VALUES(?,?)", (species, json.dumps(moves)))
        set_setting(self.conn, "hide_spoilers", "1")
        mark_encountered(self.conn, "pokemon", "Seen")
        self.assertEqual(self.session.get_move("test")["learners"], [{"species": "Seen", "method": "Level 5, TM01"}])

    def test_first_fact_checks_hud_and_backfills_cannot_guess_a_zone(self):
        watch = self.session._xp_watch = XpWatch()
        self.session.watch_xp = True
        self.enterContext(patch("grabber.screenshot.capture_for_events", return_value=(0, "")))
        self.enterContext(patch("grabber.screenshot.capture_for_tracker_events", return_value=(0, "")))
        self.assertEqual(hud_place(["Route 33"]), "")
        for zone, hud, expected in [
            ("Route 33", "Route 30", ""),
            ("", "Route 33", "Route 33"),
            ("", "", "Route 33"),
            ("Route 31", "", ""),
            ("", "Route 31", "Route 31"),
        ]:
            if zone:
                self.event("location", zone, {})
            first = self.event("tracker", "Caterpie", {"species_id": 10})
            watch._queue.put(("hud", hud_place([hud, "2:30 PM"]), time.monotonic()))
            watch._queue.put(("xp", {
                "skill": "Foraging", "amount": 10, "level": 1, "leveled_up": False,
                "progress_current": 1, "progress_next": 2, "signature": str(first),
                "summary": "Foraged", "item": "Test Berry",
            }, [None] * 3))
            watch._queue.put(("battle", [{
                "key": str(first), "subject": "Caterpie", "summary": "Caterpie dropped Silk.",
                "method": "dropped", "species": "Caterpie", "item": "Silk", "wild_seen": ["Caterpie"],
            }], None))
            watch._queue.put(("battle_loot", [{"item": "Silk", "quantity": 1}], None, "Caterpie"))
            with patch("grabber.ingest.watch_once", return_value=[first]):
                self.session._poll_once()
            backfill_harvest_locations(self.conn)
            backfill_tracker_locations(self.conn)
            refresh_battles(self.conn)
            rows = self.conn.execute("SELECT fields_json FROM events WHERE id>=?", (first,))
            self.assertEqual([json.loads(row[0]).get("location", "") for row in rows], [expected] * 4)
