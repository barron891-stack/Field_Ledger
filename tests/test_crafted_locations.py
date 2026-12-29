import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grabber.items import confirmed_item_catalog, item_found_record, item_log_entries, without_crafting_place
from grabber.store import connect, insert_event


class CraftedLocationTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.conn = connect(folder / "grabber.sqlite")
        self.addCleanup(self.conn.close)
        self.count = 0

    def add(self, kind, subject, summary, fields):
        self.count += 1
        event_id = insert_event(
            self.conn,
            patch="test",
            session_file=None,
            kind=kind,
            subject=subject,
            summary=summary,
            fields=fields,
            fingerprint=f"row-{self.count}",
        )
        self.conn.execute("UPDATE events SET status = 'confirmed' WHERE id = ?", (event_id,))
        self.conn.commit()
        return event_id

    def xp(self, skill, verb, place):
        fields = {"skill": skill, "amount": 10, "drops": [{"item": "Bronze Bar", "quantity": 1, "verb": verb}]}
        tail = ""
        if place:
            fields["location"] = place
            tail = f" Found at {place}."
        return self.add("xp", skill, f"{skill} gained 10 XP. You {verb} 1 Bronze Bar.{tail}", fields)

    def catalog(self):
        return next(row for row in confirmed_item_catalog(self.conn) if row["item"] == "Bronze Bar")

    def test_crafted_rows_add_no_place(self):
        self.xp("Smelting", "collect", "Route 37")
        self.xp("Poké Ball Smithing", "gathered", "Route 38")
        record = item_found_record(self.conn, "Bronze Bar")
        self.assertEqual(record["found_places"], [])
        self.assertEqual([row["location"] for row in record["harvests"]], ["", ""])
        self.assertEqual(self.catalog()["found_places"], [])
        entry = item_log_entries(self.conn, "Bronze Bar")[0]
        self.assertNotIn("Route 37", without_crafting_place(entry))
        self.assertIn("Route 37", entry["summary"])

    def test_later_loot_of_same_item_keeps_places(self):
        self.xp("Smithing", "collect", "Route 37")
        self.xp("Fishing", "hooked", "Route 32")
        self.xp("Digging", "collected", "Route 37")
        self.add("battle", "Onix", "Wild Onix dropped a Bronze Bar!",
                 {"species": "Onix", "item": "Bronze Bar", "method": "dropped", "location": "Union Cave"})
        for record in (item_found_record(self.conn, "Bronze Bar"), self.catalog()):
            self.assertEqual(record["found_places"], ["Route 32", "Route 37"])
            self.assertEqual([row["location"] for row in record["battle_loot"]], ["Union Cave"])


if __name__ == "__main__":
    unittest.main()
