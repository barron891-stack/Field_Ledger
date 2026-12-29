import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grabber.confirm_match import confirm_matching_rows
from grabber.store import connect, insert_event, set_setting


class ConfirmMatchTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.db_path = self.folder / "grabber.sqlite"
        self.conn = connect(self.db_path)
        self.addCleanup(self.conn.close)
        (self.folder / "screenshots").mkdir()

    def add(self, kind, subject, summary, fields, status, fingerprint):
        event_id = insert_event(
            self.conn,
            patch="test",
            session_file=None,
            kind=kind,
            subject=subject,
            summary=summary,
            fields=fields,
            status=status,
            fingerprint=fingerprint,
        )
        self.conn.commit()
        return event_id

    def test_matching_harvest_is_confirmed_and_picture_removed(self):
        shot = self.folder / "screenshots" / "repeat.webp"
        shot.write_bytes(b"picture")
        self.add(
            "xp",
            "Mining",
            "Mining gained 12 XP. You mined 1 Tumblestone. Found at Union Cave.",
            {
                "skill": "Mining",
                "amount": 12,
                "drops": [{"item": "Tumblestone", "quantity": 1, "verb": "mined"}],
                "loot": "You mined 1 Tumblestone.",
                "location": "Union Cave",
            },
            "confirmed",
            "confirmed-harvest",
        )
        raw_id = self.add(
            "xp",
            "Mining",
            "Mining gained 18 XP. You mined 1 Tumblestone. Found at Union Cave.",
            {
                "skill": "Mining",
                "amount": 18,
                "drops": [{"item": "Tumblestone", "quantity": 1, "verb": "mined"}],
                "loot": "You mined 1 Tumblestone.",
                "location": "Union Cave",
                "screenshot": str(shot),
            },
            "raw",
            "raw-harvest",
        )
        self.conn.execute("UPDATE events SET evidence = ? WHERE id = ?", (str(shot), raw_id))
        self.conn.commit()
        confirmed, removed = confirm_matching_rows(self.conn, self.db_path)
        self.assertEqual(confirmed, 1)
        self.assertEqual(removed, 1)
        row = self.conn.execute("SELECT status, evidence FROM events WHERE id = ?", (raw_id,)).fetchone()
        self.assertEqual(row["status"], "confirmed")
        self.assertIsNone(row["evidence"])
        self.assertFalse(shot.exists())

    def test_missed_loot_and_rejected_match_stay_raw(self):
        self.add(
            "xp",
            "Mining",
            "Mining gained 12 XP.",
            {"skill": "Mining", "amount": 12, "location": "Union Cave"},
            "confirmed",
            "confirmed-empty",
        )
        empty_id = self.add(
            "xp",
            "Mining",
            "Mining gained 14 XP.",
            {"skill": "Mining", "amount": 14, "location": "Union Cave"},
            "raw",
            "raw-empty",
        )
        battle_fields = {
            "species": "Ursaring",
            "amount": 20,
            "caught": False,
            "location": "Route 29",
            "wild_seen": ["Duskull"],
            "battle_type": "wild",
        }
        self.add(
            "battle",
            "Ursaring",
            "Ursaring gained 20 Exp. Points. Route 29.",
            battle_fields,
            "confirmed",
            "confirmed-battle",
        )
        self.add(
            "battle",
            "Ursaring",
            "Ursaring gained 22 Exp. Points. Route 29.",
            {**battle_fields, "amount": 22},
            "rejected",
            "rejected-battle",
        )
        battle_id = self.add(
            "battle",
            "Ursaring",
            "Ursaring gained 40 Exp. Points. Route 29.",
            {
                "species": "Ursaring",
                "amount": 40,
                "caught": False,
                "location": "Route 29",
                "wild_seen": ["Duskull"],
                "battle_type": "wild",
            },
            "raw",
            "raw-battle",
        )
        confirmed, _removed = confirm_matching_rows(self.conn, self.db_path)
        self.assertEqual(confirmed, 0)
        statuses = {
            row["id"]: row["status"]
            for row in self.conn.execute("SELECT id, status FROM events WHERE id IN (?, ?)", (empty_id, battle_id))
        }
        self.assertEqual(statuses[empty_id], "raw")
        self.assertEqual(statuses[battle_id], "raw")

    def test_player_mode_leaves_matching_rows_raw(self):
        set_setting(self.conn, "app_mode", "player")
        self.add(
            "xp",
            "Fishing",
            "Fishing gained 10 XP. You fished 1 Magikarp.",
            {
                "skill": "Fishing",
                "amount": 10,
                "drops": [{"item": "Magikarp", "quantity": 1, "verb": "fished"}],
                "location": "Route 32",
            },
            "confirmed",
            "player-confirmed",
        )
        raw_id = self.add(
            "xp",
            "Fishing",
            "Fishing gained 11 XP. You fished 1 Magikarp.",
            {
                "skill": "Fishing",
                "amount": 11,
                "drops": [{"item": "Magikarp", "quantity": 1, "verb": "fished"}],
                "location": "Route 32",
            },
            "raw",
            "player-raw",
        )
        confirmed, _removed = confirm_matching_rows(self.conn, self.db_path)
        self.assertEqual(confirmed, 0)
        status = self.conn.execute("SELECT status FROM events WHERE id = ?", (raw_id,)).fetchone()["status"]
        self.assertEqual(status, "raw")
