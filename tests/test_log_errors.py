import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grabber import log_errors
from grabber.store import connect, insert_event


class LogErrorTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.db_path = self.folder / "grabber.sqlite"
        self.conn = connect(self.db_path)
        self.addCleanup(self.conn.close)
        (self.folder / "screenshots").mkdir()
        log_errors._CACHE["names"] = (
            {
                "gastly": "Gastly",
                "fuel-grade charcoal": "Fuel-Grade Charcoal",
                "rowan log": "Rowan Log",
                "stone": "Stone",
                "tumblestone": "Tumblestone",
                "sand": "Sand",
            },
            {"gastly": "Gastly", "qwilfish": "Qwilfish", "onix": "Onix", "nidoran m": "Nidoran♂", "nidoran f": "Nidoran♀"},
        )
        self.addCleanup(log_errors._CACHE.clear)

    def add(self, kind, subject, summary, fields, fingerprint):
        event_id = insert_event(
            self.conn,
            patch="test",
            session_file=None,
            kind=kind,
            subject=subject,
            summary=summary,
            fields=fields,
            fingerprint=fingerprint,
        )
        self.conn.commit()
        return event_id

    def test_spelling_and_double_name_can_be_fixed(self):
        battle_id = self.add(
            "battle",
            "Smeargle",
            "Smeargle gained 10 Exp. Points. Wild battle: Gastiy.",
            {"species": "Smeargle", "amount": 10, "wild_seen": ["Gastiy"]},
            "gastiy",
        )
        item_id = self.add(
            "xp",
            "Mining",
            "Mining gained 12 XP. You mined 1 Fuel-Grade Charcoal Charcoal.",
            {
                "skill": "Mining",
                "amount": 12,
                "item": "Fuel-Grade Charcoal Charcoal",
                "loot": "You mined 1 Fuel-Grade Charcoal Charcoal.",
                "drops": [{"item": "Fuel-Grade Charcoal Charcoal", "quantity": 1, "verb": "mined"}],
            },
            "double",
        )
        issues = log_errors.check_log_errors(self.conn)
        spelling = next(issue for issue in issues if issue["found"] == "Gastiy")
        doubled = next(issue for issue in issues if issue["kind"] == "double_name")
        self.assertEqual(spelling["suggestion"], "Gastly")
        result = log_errors.apply_log_errors(self.conn, self.db_path, [spelling["id"], doubled["id"]], "fix")
        self.assertEqual(result["fixed"], 2)
        battle = self.conn.execute("SELECT summary, fields_json FROM events WHERE id = ?", (battle_id,)).fetchone()
        item = self.conn.execute("SELECT fields_json FROM events WHERE id = ?", (item_id,)).fetchone()
        self.assertIn("Gastly", battle["summary"])
        self.assertIn("Fuel-Grade Charcoal", item["fields_json"])
        self.assertNotIn("Charcoal Charcoal", item["fields_json"])

    def test_comma_loot_is_not_treated_as_one_misspelled_item(self):
        self.add(
            "xp",
            "Mining",
            "Mining gained 10 XP. You mined 1 Stone. You mined 1 Tumblestone.",
            {
                "skill": "Mining",
                "amount": 10,
                "item": "Stone, Tumblestone",
                "loot": "You mined 1 Stone. You mined 1 Tumblestone.",
                "drops": [
                    {"item": "Stone", "quantity": 1, "verb": "mined"},
                    {"item": "Tumblestone", "quantity": 1, "verb": "mined"},
                ],
            },
            "comma-loot",
        )
        unix_id = self.add(
            "battle",
            "Magnemite",
            "Magnemite gained 32 Exp. Points. Wild battle: Unix, Onix.",
            {"species": "Magnemite", "amount": 32, "wild_seen": ["Unix", "Onix"]},
            "unix",
        )
        issues = log_errors.check_log_errors(self.conn)
        self.assertFalse(any(issue["found"] == "Stone, Tumblestone" for issue in issues))
        unix = next(issue for issue in issues if issue["found"] == "Unix")
        self.assertEqual(unix["suggestion"], "Onix")
        log_errors.apply_log_errors(self.conn, self.db_path, [unix["id"]], "fix")
        row = self.conn.execute("SELECT summary, fields_json FROM events WHERE id = ?", (unix_id,)).fetchone()
        self.assertIn("Onix, Onix", row["summary"])
        self.assertNotIn("Unix", row["fields_json"])

    def test_short_item_name_does_not_rewrite_a_longer_item(self):
        log_errors._CACHE["names"][0]["bronze sea reel"] = "Bronze Sea Reel"
        event_id = self.add(
            "xp",
            "Handicraft",
            "Your Bronze Sea Reel is ready to collect. You collect 1 x Bronze Sea.",
            {
                "skill": "Handicraft",
                "amount": 30,
                "item": "Bronze Sea",
                "loot": "You collect 1 x Bronze Sea.",
                "note": "Your Bronze Sea Reel is ready to collect.",
                "drops": [{"item": "Bronze Sea", "quantity": 1, "verb": "collect"}],
            },
            "bronze-sea",
        )
        issue = next(issue for issue in log_errors.check_log_errors(self.conn) if issue["found"] == "Bronze Sea")
        self.assertEqual(issue["suggestion"], "Bronze Sea Reel")
        log_errors.apply_log_errors(self.conn, self.db_path, [issue["id"]], "fix")
        row = self.conn.execute("SELECT summary, fields_json FROM events WHERE id = ?", (event_id,)).fetchone()
        self.assertIn("Bronze Sea Reel is ready", row["summary"])
        self.assertNotIn("Reel Reel", row["summary"])
        self.assertIn("Bronze Sea Reel", row["fields_json"])

    def test_missing_harvest_item_and_nonsense_can_be_deleted(self):
        missing_id = self.add(
            "xp",
            "Mining",
            "Mining gained 10 XP.",
            {"skill": "Mining", "amount": 10},
            "missing",
        )
        kept_id = self.add(
            "xp",
            "Foraging",
            "Foraging gained 1 XP. The fronds shred as you pull them free.",
            {"skill": "Foraging", "amount": 1, "note": "The fronds shred as you pull them free."},
            "failed",
        )
        nonsense_id = self.add(
            "battle",
            "y",
            "y gained 10 Exp. Points.",
            {"species": "y", "amount": 10, "wild_seen": ["Bidoof"]},
            "nonsense",
        )
        issues = log_errors.check_log_errors(self.conn)
        kinds = {issue["event_id"]: issue["kind"] for issue in issues}
        self.assertEqual(kinds[missing_id], "missing_item")
        self.assertNotIn(kept_id, kinds)
        chosen = [issue["id"] for issue in issues if issue["event_id"] in {missing_id, nonsense_id}]
        result = log_errors.apply_log_errors(self.conn, self.db_path, chosen, "delete")
        self.assertEqual(result["deleted"], 2)
        left = {row["id"] for row in self.conn.execute("SELECT id FROM events")}
        self.assertEqual(left, {kept_id})

    def test_farming_panel_labels_do_not_excuse_missing_loot(self):
        log_errors._CACHE["names"][0]["pink apricorn"] = "Pink Apricorn"
        panel = "spent • Watered for 18h Apricorn Farming Tier 2 Planting level 21 "

        def farm(text, fingerprint, target="", shown=panel):
            summary = f"Apricorn Farming gained 150 XP. {target}On screen: {shown}{text} Found at Route 33."
            return self.add("xp", "Apricorn Farming", summary, {"skill": "Apricorn Farming", "amount": 150, "action": shown + text}, fingerprint)

        bare = farm("No usable items in your bag.", "bare")
        harvest = farm("Harvest complete. This plant is spent: clear it and plant No usable items in your bag.", "harvest", "Target: Pink Apricorn. ")
        stale = farm("No usable items in your bag. Seed planted. Water it and check its care.", "stale", "Target: Pink Apricorn. ")
        farm("Seed planted. Water it and check its care.", "planted", "Target: Pink Apricorn. ", "")
        farm("Plot watered. Current stress is relieved.", "watered", "Target: Pink Apricorn. ", "")
        issues = {issue["event_id"]: issue for issue in log_errors.check_log_errors(self.conn)}
        self.assertEqual(set(issues), {bare, harvest, stale})
        self.assertEqual(issues[bare]["kind"], "missing_item")
        self.assertEqual(issues[harvest]["suggestion"], "Pink Apricorn")
        self.assertTrue(issues[stale]["can_fix"])
        log_errors.apply_log_errors(self.conn, self.db_path, [issues[stale]["id"]], "fix")
        row = self.conn.execute("SELECT summary, fields_json FROM events WHERE id = ?", (stale,)).fetchone()
        self.assertIn('"item": "Pink Apricorn"', row["fields_json"])
        self.assertTrue(row["summary"].endswith("You gathered 1 Pink Apricorn. Found at Route 33."))
        self.assertEqual({issue["event_id"] for issue in log_errors.check_log_errors(self.conn)}, {bare, harvest})

    def test_no_crop_farm_action_does_not_keep_a_guessed_crop(self):
        log_errors._CACHE["names"][0]["pink apricorn"] = "Pink Apricorn"
        help_text = "You gather one item. The plant needs one growth stage to "
        failed = help_text + "No crop this time. Water or fertilise to rel"
        summary = f"Apricorn Farming gained 50 XP. Target: Pink Apricorn. On screen: {failed} Found at Route 30."
        base = {"skill": "Apricorn Farming", "amount": 50, "target": "Pink Apricorn", "action": failed, "verb": None}
        guessed = self.add("xp", "Apricorn Farming", summary, {
            **base, "item": "Pink Apricorn", "quantity": 1, "loot": "You gathered 1 Pink Apricorn.",
            "drops": [{"item": "Pink Apricorn", "quantity": 1, "verb": "gathered"}],
        }, "guessed")
        plain = help_text + "recover."
        harvest = self.add("xp", "Apricorn Farming", f"Apricorn Farming gained 200 XP. Target: Pink Apricorn. On screen: {plain}",
                           {**base, "action": plain}, "plain")
        issues = {issue["event_id"]: issue for issue in log_errors.check_log_errors(self.conn)}
        self.assertEqual(issues[guessed]["kind"], "wrong_item")
        self.assertEqual(issues[harvest]["suggestion"], "Pink Apricorn")
        result = log_errors.apply_log_errors(self.conn, self.db_path, [issue["id"] for issue in issues.values()], "fix")
        self.assertEqual(result["fixed"], 2)
        self.assertEqual(log_errors.check_log_errors(self.conn), [])
        row = self.conn.execute("SELECT fields_json FROM events WHERE id = ?", (guessed,)).fetchone()
        self.assertNotIn("gathered", row["fields_json"])

    def test_repeated_loot_line_is_flagged_and_collapsed(self):
        import json

        stone = {"verb": "mined", "quantity": 1, "item": "Stone", "times": False}
        pebble = {"verb": "mined", "quantity": 2, "item": "Tumblestone", "times": False}
        loot = "You mined 1 Stone. You mined 1 stone."
        both = self.add("xp", "Mining", f"Mining gained 5 XP. {loot} Found at Route 31.",
                        {"skill": "Mining", "item": "Stone, Stone", "quantity": None, "verb": "mined", "drops": [stone, stone], "loot": loot}, "both")
        text = self.add("xp", "Mining", "Mining gained 9 XP. You gather 2 Tumblestone. You mined 2 Tumblestone. You gather 2 . You mined 2 Tumblestone. Found at Route 31.",
                        {"skill": "Mining", "item": "Tumblestone", "quantity": 2, "verb": "mined", "drops": [pebble], "loot": "You mined 2 Tumblestone."}, "text")
        mixed = self.add("xp", "Mining", "Mining gained 7 XP. You mined 1 Stone. You mined 2 Stone.",
                 {"skill": "Mining", "item": "Stone, Stone", "verb": "mined", "drops": [stone, {**stone, "quantity": 2}],
                  "loot": "You mined 1 Stone. You mined 2 Stone."}, "different")
        issues = log_errors.check_log_errors(self.conn)
        self.assertEqual({(issue["event_id"], issue["kind"]) for issue in issues},
                         {(both, "duplicate_loot"), (text, "duplicate_loot"), (mixed, "duplicate_loot")})
        unsure = next(issue for issue in issues if issue["event_id"] == mixed)
        self.assertIn("Stone (1 and 2)", unsure["detail"])
        self.assertFalse(unsure["can_fix"])
        result = log_errors.apply_log_errors(self.conn, self.db_path, [issue["id"] for issue in issues], "fix")
        self.assertEqual(result["fixed"], 2)
        row = self.conn.execute("SELECT summary, fields_json FROM events WHERE id = ?", (both,)).fetchone()
        fields = json.loads(row["fields_json"])
        self.assertEqual(row["summary"], "Mining gained 5 XP. You mined 1 Stone. Found at Route 31.")
        self.assertEqual((fields["item"], fields["quantity"], fields["drops"], fields["loot"]), ("Stone", 1, [stone], "You mined 1 Stone."))
        row = self.conn.execute("SELECT summary FROM events WHERE id = ?", (text,)).fetchone()
        self.assertEqual(row["summary"], "Mining gained 9 XP. You mined 2 Tumblestone. Found at Route 31.")
        self.assertEqual([issue["event_id"] for issue in log_errors.check_log_errors(self.conn)], [mixed])

    def test_choice_reports_stale_rows_and_does_not_need_the_session_lock_to_scan(self):
        import threading
        from types import SimpleNamespace

        from grabber import web_actions

        first = self.add("xp", "Apricorn Farming", "Apricorn Farming gained 50 XP.", {"skill": "Apricorn Farming", "amount": 50}, "a1")
        second = self.add("xp", "Apricorn Farming", "Apricorn Farming gained 60 XP.", {"skill": "Apricorn Farming", "amount": 60}, "a2")
        lock = threading.Lock()
        session = SimpleNamespace(_lock=lock, conn=self.conn, db_path=self.db_path, out_dir=self.folder / "out")
        original = log_errors.scan_log_errors

        def scan(rows, names):
            self.assertFalse(lock.locked())
            return original(rows, names)

        log_errors.scan_log_errors = scan
        try:
            issues = {issue["event_id"]: issue["id"] for issue in web_actions.check_log_errors(session)["issues"]}
        finally:
            log_errors.scan_log_errors = original
        unfixable = web_actions.apply_log_error_choice(session, {"action": "fix", "ids": [issues[first]]})
        self.assertIn("No automatic fix", unfixable["message"])
        self.assertEqual([issue["event_id"] for issue in unfixable["remaining"]], [first])
        deleted = web_actions.apply_log_error_choice(session, {"action": "delete", "ids": [issues[first]]})
        self.assertEqual(deleted["message"], "Deleted 1.")
        self.assertEqual(deleted["changed_ids"], [first])
        self.assertEqual(deleted["remaining"], [])
        again = web_actions.apply_log_error_choice(session, {"action": "delete", "ids": [issues[first]]})
        self.assertEqual(again["message"], "Those rows were already removed or updated.")
        self.assertEqual(again["stale_ids"], [first])
        self.assertFalse((self.folder / "out").exists())
        self.assertIn(second, {row["id"] for row in self.conn.execute("SELECT id FROM events")})
