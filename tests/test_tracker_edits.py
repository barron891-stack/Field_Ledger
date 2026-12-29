import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grabber import web_actions
from grabber.ingest import ingest_tracker
from grabber.pokemon import (
    backfill_tracker_locations,
    mark_unobserved_tracker_locations,
    pokemon_catalog,
    stamp_new_tracker_locations,
)
from grabber.store import delete_events, insert_event
from grabber.web_session import WebSession


class TrackerEditTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.session = WebSession(self.folder / "test.sqlite", self.folder, self.folder, live=False)
        self.addCleanup(self.session.close)
        self.conn = self.session.conn
        self.visit = self.event("location", "Route 30", "Entered Route 30", {})

    def event(self, kind, subject, summary, fields):
        count = self.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        event_id = insert_event(
            self.conn, patch="test", session_file=None, kind=kind, subject=subject,
            summary=summary, fields=fields, fingerprint=f"test:{count}",
        )
        self.conn.execute("UPDATE events SET status = 'confirmed' WHERE id = ?", (event_id,))
        self.conn.commit()
        return event_id

    def tracker(self):
        return self.event(
            "tracker", "Pidgey", "Shiny tracker for Pidgey: lifetime 5. Found at Route 30.",
            {"species_id": 16, "lifetime_encounters": 5, "location": "Route 30"},
        )

    def row(self, event_id):
        row = self.conn.execute("SELECT summary, fields_json FROM events WHERE id = ?", (event_id,)).fetchone()
        return row["summary"], json.loads(row["fields_json"])

    def save(self, event_id, **changes):
        options = {"id": event_id, "subject": "Pidgey", "summary": self.row(event_id)[0], **changes}
        return web_actions.save_event(self.session, options)

    def restart(self):
        backfill_tracker_locations(self.conn)
        web_actions._restamp_after_location(self.session, [self.visit])

    def routes(self):
        return pokemon_catalog(self.conn, "Pidgey")[0]["routes"]

    def test_deleted_tracker_row_is_not_logged_again(self):
        path = self.folder / "encounter_tracker_1.json"

        def write(pidgey, geodude):
            db = {
                str(sid): {"species_id": sid, "species_name": name, "lifetime_encounters": n}
                for sid, name, n in ((16, "Pidgey", pidgey), (74, "Geodude", geodude))
            }
            path.write_text(json.dumps({"tracking_db": db, "shiny_log": ["one"]}), encoding="utf-8")

        write(5, 2)
        self.assertEqual(ingest_tracker(self.conn, self.folder), 3)
        ids = [r[0] for r in self.conn.execute("SELECT id FROM events WHERE subject IN ('Pidgey', 'Shiny log')")]
        delete_events(self.conn, ids)
        write(5, 3)
        self.assertEqual(ingest_tracker(self.conn, self.folder), 1)
        write(6, 3)
        self.assertEqual(ingest_tracker(self.conn, self.folder), 1)

    def test_edited_location_survives_restart(self):
        event_id = self.tracker()
        self.assertTrue(self.save(event_id, tracker_location="Route 29")["ok"])
        self.restart()
        summary, fields = self.row(event_id)
        self.assertEqual(fields["location"], "Route 29")
        self.assertTrue(summary.endswith("Found at Route 29."))
        self.assertEqual(self.routes(), ["Route 29"])

    def test_cleared_location_stays_clear_and_can_be_set_again(self):
        event_id = self.tracker()
        self.save(event_id, tracker_location="")
        self.restart()
        self.assertEqual(self.routes(), [])
        self.assertNotIn("Found at", self.row(event_id)[0])
        self.save(event_id, tracker_location="Dark Cave")
        self.restart()
        self.assertEqual(self.routes(), ["Dark Cave"])

    def test_location_typed_in_summary_is_kept(self):
        event_id = self.tracker()
        mark_unobserved_tracker_locations(self.conn, [event_id])
        self.save(event_id, summary="Shiny tracker for Pidgey: lifetime 5. Found at Route 33", tracker_location="")
        stamp_new_tracker_locations(self.conn, [event_id])
        self.restart()
        self.assertEqual(self.routes(), ["Route 33"])

    def test_unrelated_edit_does_not_pin_location(self):
        event_id = self.tracker()
        self.save(event_id, tracker_location="Route 30")
        self.assertNotIn("location_edited", self.row(event_id)[1])
        self.assertFalse(self.save(event_id, tracker_location="Violet City")["ok"])
