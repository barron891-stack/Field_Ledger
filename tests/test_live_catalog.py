import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from grabber.battles import refresh_battles
from grabber.ingest import _save_cursor
from grabber.items import backfill_harvest_locations, backfill_loot_thumbnails, keep_item_thumbnails, save_item_record, thumb_folder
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

    def test_draft_list_reuses_the_index_until_the_database_changes(self):
        cards = [{"kind": "Item", "title": "Potion", "detail": "Item"}]
        page = {"kind": "Item", "title": "Potion", "text": "First line\nSecond line"}
        with patch("grabber.drafts.draft_index", return_value=cards) as indexed, \
             patch("grabber.drafts.draft_catalog") as catalog, \
             patch("grabber.drafts.find_observations", return_value={"items": {}, "locations": {}, "pokemon": {}}) as observed, \
             patch("grabber.drafts.build_draft_page", return_value=page) as built:
            first = self.session.list_drafts()
            second = self.session.list_drafts()
            detail = self.session.draft_page("Potion", "Item")
            self.assertEqual(indexed.call_count, 1)
            catalog.assert_not_called()
            self.assertEqual(observed.call_count, 1)
            self.assertEqual(built.call_count, 1)
            self.assertEqual(first, cards)
            self.assertEqual(second, first)
            self.assertEqual(detail["text"], "First line\nSecond line")
            self.event("item", "Potion", {"item": "Potion"})
            self.session.list_drafts()
            self.session.draft_page("Potion", "Item")
            self.assertEqual(indexed.call_count, 2)
            self.assertEqual(observed.call_count, 2)
            catalog.assert_not_called()

    def test_draft_list_names_match_the_full_catalog_without_page_text(self):
        from grabber.drafts import build_draft_page, draft_catalog, draft_index
        from grabber.items import save_item_record

        save_item_record(
            self.conn,
            "Potion",
            description="Restores HP.",
            thumbnail="",
            wiki_page="Potion",
            category="Medicine",
            sell_value=100,
            shops=[{"store": "Cherrygrove Mart", "cost": 300}],
        )
        cards = draft_index(self.conn)
        pages = draft_catalog(self.conn)
        self.assertEqual(
            [(row["kind"], row["title"]) for row in cards],
            [(row["kind"], row["title"]) for row in pages],
        )
        self.assertTrue(all("text" not in row for row in cards))
        potion = next(row for row in pages if row["title"] == "Potion")
        opened = build_draft_page(self.conn, "Potion", "Item")
        shop = build_draft_page(self.conn, "Cherrygrove Mart/Inventory", "Shop")
        self.assertEqual(opened["text"], potion["text"])
        self.assertIn("Potion", shop["text"])
        listed = self.session.list_drafts()
        self.assertIn({"kind": "Item", "title": "Potion", "detail": "Item"}, listed)
        self.assertEqual(self.session.draft_page("Potion", "Item")["text"], potion["text"])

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

    def test_abilities_list_holders_and_respect_spoilers(self):
        self.conn.execute(
            "INSERT INTO pokedex_info(species,dex_number,ability,ability2,hidden_ability) VALUES (?,?,?,?,?)",
            ("Seen", "1", "Overgrow", "", "Chlorophyll"),
        )
        self.conn.execute(
            "INSERT INTO pokedex_info(species,dex_number,ability,ability2,hidden_ability) VALUES (?,?,?,?,?)",
            ("Unseen", "2", "Overgrow", "Chlorophyll", ""),
        )
        set_setting(self.conn, "hide_spoilers", "1")
        mark_encountered(self.conn, "pokemon", "Seen")
        names = [row["name"] for row in self.session.list_abilities()]
        self.assertIn("Overgrow", names)
        self.assertIn("Chlorophyll", names)
        detail = self.session.get_ability("Overgrow")
        self.assertEqual(detail["holders"], [{"species": "Seen", "dex_number": "1", "method": "Ability"}])
        hidden = self.session.get_ability("Chlorophyll")
        self.assertEqual(hidden["holders"], [{"species": "Seen", "dex_number": "1", "method": "Hidden ability"}])

    def test_encounter_rate_abilities_are_marked(self):
        from grabber.abilities import boosts_encounter_rate

        self.assertTrue(boosts_encounter_rate(
            "Raises the likelihood of meeting wild Pokémon by illuminating the surroundings.",
            "If the lead Pokémon has this ability, the wild encounter rate is doubled.",
        ))
        self.assertTrue(boosts_encounter_rate(
            "Prevents opposing Pokémon from fleeing.",
            "The wild Pokémon encounter rate of all Pokémon is doubled.",
        ))
        self.assertTrue(boosts_encounter_rate(
            "Prevents Steel-type Pokémon from escaping using its magnetic force.",
            "There is a 50% chance the game will force an encounter with a Steel-type Pokémon, if one is possible.",
        ))
        self.assertTrue(boosts_encounter_rate(
            "Contact with the Pokémon may paralyze the attacker.",
            "There is a 50% chance the game will force an encounter with an Electric Pokémon, if one is possible.",
        ))
        self.assertFalse(boosts_encounter_rate(
            "The Pokémon draws in all Electric-type moves.",
            "Lightning Rod has no effect outside of battle.",
        ))
        self.assertFalse(boosts_encounter_rate(
            "By releasing stench when attacking, this Pokémon may cause the target to flinch.",
            "The chance of encountering a wild Pokémon is decreased by 50%.",
        ))
        self.assertFalse(boosts_encounter_rate(
            "Powers up Bug-type moves when the Pokémon's HP is low.",
            "Swarm has no overworld effect there.",
        ))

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
            self.session._watch_caught_up = True
            with patch("grabber.ingest.watch_once", return_value=[first]):
                self.session._poll_once()
            backfill_harvest_locations(self.conn)
            backfill_tracker_locations(self.conn)
            refresh_battles(self.conn)
            rows = self.conn.execute("SELECT fields_json FROM events WHERE id>=?", (first,))
            self.assertEqual([json.loads(row[0]).get("location", "") for row in rows], [expected] * 4)

    def test_watch_links_only_the_battle_just_saved(self):
        from grabber.battles import refresh_saved_battles

        self.event("location", "Route 31", {})
        old_id = self.event(
            "battle",
            "Sentret",
            {"amount": 20, "wild_seen": ["Sentret"], "wild_species": ["Sentret"], "battle_type": "wild"},
        )
        self.conn.execute(
            "UPDATE events SET summary=?, fields_json=? WHERE id=?",
            (
                "Sentret gained 20 Exp. Points. Wild battle: Sentret.",
                json.dumps({"amount": 20, "wild_seen": ["Sentret"], "wild_species": ["Sentret"], "battle_type": "wild"}),
                old_id,
            ),
        )
        self.event("location", "Route 32", {})
        new_id = self.event(
            "battle",
            "Caterpie",
            {"amount": 15, "wild_seen": ["Caterpie"]},
        )
        refresh_saved_battles(self.conn, [new_id])
        old = json.loads(self.conn.execute("SELECT fields_json FROM events WHERE id=?", (old_id,)).fetchone()[0])
        new = self.conn.execute("SELECT summary, fields_json FROM events WHERE id=?", (new_id,)).fetchone()
        new_fields = json.loads(new["fields_json"])
        self.assertEqual(old.get("location", ""), "")
        self.assertEqual(new_fields.get("location"), "Route 32")
        self.assertIn("Route 32", new["summary"])
        refresh_battles(self.conn)
        old = json.loads(self.conn.execute("SELECT fields_json FROM events WHERE id=?", (old_id,)).fetchone()[0])
        self.assertEqual(old.get("location"), "Route 31")

    def test_watch_catch_match_after_tracker_does_not_rebuild_old_battles(self):
        from grabber.battles import recent_catch_battle_ids, refresh_saved_battles

        old_id = self.event("battle", "Weedle", {"amount": 10, "wild_seen": ["Weedle"]})
        catch_id = self.event("battle", "Ouagsire", {"caught": True, "species": "Ouagsire", "wild_seen": ["Ouagsire"]})
        self.event("tracker", "Quagsire", {"species_id": 195, "lifetime_encounters": 2})
        self.assertIn(catch_id, recent_catch_battle_ids(self.conn))
        refresh_saved_battles(self.conn, recent_catch_battle_ids(self.conn))
        catch = self.conn.execute("SELECT subject, fields_json FROM events WHERE id=?", (catch_id,)).fetchone()
        old = json.loads(self.conn.execute("SELECT fields_json FROM events WHERE id=?", (old_id,)).fetchone()[0])
        self.assertEqual(catch["subject"], "Quagsire")
        self.assertEqual(json.loads(catch["fields_json"]).get("species"), "Quagsire")
        self.assertNotEqual(old.get("battle_type"), "wild")

    def test_publish_selected_reports_page_progress(self):
        from grabber.web_actions import publish_progress_text, publish_selected

        seen = []

        def fake_publish(conn, plan, *, dry_run=False, progress=None, overrides=None):
            if progress is not None:
                progress(0, 2, "")
                seen.append(self.session.watch_message)
                progress(0, 2, "Iron Axe")
                seen.append(self.session.watch_message)
                self.session.action_busy = True
                self.session._last_status = {"watch_message": "Ready."}
                status = self.session.status()
                seen.append(status["watch_message"])
                progress(2, 2, "Potion")
                seen.append(self.session.watch_message)
            return {
                "created": [],
                "updated": ["Iron Axe", "Potion"],
                "shop_created": [],
                "shop_updated": [],
            }

        with patch("grabber.web_actions.player_mode", return_value=False), patch(
            "grabber.web_actions.publish_plan", side_effect=fake_publish
        ):
            result = publish_selected(self.session, {"updates": ["Iron Axe", "Potion"]})
        self.assertTrue(result["ok"])
        self.assertEqual(seen[0], publish_progress_text(0, 2))
        self.assertEqual(seen[1], "Publishing wiki item pages... Iron Axe. 0 of 2 completed. 0%")
        self.assertEqual(seen[2], seen[1])
        self.assertEqual(seen[3], "Publishing wiki item pages... 2 of 2 completed. 100%")

    def test_log_list_returns_every_matching_row(self):
        for index in range(260):
            self.event("note", f"Note {index}", {})
        rows = self.session.list_logs({"status": "all", "kind": "all", "search": ""})
        self.assertEqual(len(rows), 260)
        self.assertEqual(len(self.session.list_logs({"limit": 8})), 8)

    def test_raw_log_filter_drops_a_rejected_selected_row(self):
        kept = self.event("battle", "Mankey", {"location": "Ecruteak Grove"})
        rejected = self.event("battle", "Ursaring", {"location": "Ecruteak Grove"})
        self.conn.execute("UPDATE events SET status='rejected' WHERE id=?", (rejected,))
        self.conn.commit()
        raw_rows = self.session.list_logs({"status": "raw", "kind": "all", "search": "", "event_id": rejected})
        self.assertEqual([row["id"] for row in raw_rows], [kept])
        pinned = self.session.list_logs({"status": "all", "kind": "all", "search": "", "event_id": rejected})
        self.assertIn(rejected, [row["id"] for row in pinned])

    def test_picture_retention_can_skip_saving_player_pictures(self):
        from grabber.store import picture_retention_key
        from grabber.web_actions import set_picture_retention

        set_setting(self.conn, "app_mode", "player")
        result = set_picture_retention(self.session, {"key": "none"})
        self.assertTrue(result["ok"])
        self.assertEqual(picture_retention_key(self.conn), "none")
        self.assertEqual(self.session.settings()["picture_retention"], "none")

    def test_loot_notice_shows_once_on_the_live_window(self):
        from grabber.web_actions import dismiss_loot_notice

        self.session.live = True
        self.assertTrue(self.session.status()["loot_notice"])
        dismiss_loot_notice(self.session)
        self.assertFalse(self.session.status()["loot_notice"])

    def test_tour_notice_shows_until_dismissed(self):
        from grabber.web_actions import dismiss_tour_notice

        self.assertTrue(self.session.status()["tour_notice"])
        dismiss_tour_notice(self.session)
        self.assertFalse(self.session.status()["tour_notice"])

    def test_new_item_filter_rechecks_every_thirty_minutes(self):
        from datetime import datetime, timedelta, timezone

        seen = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
        self.conn.execute(
            "INSERT INTO item_info(item, first_seen_at) VALUES (?, ?)",
            ("Old Berry", (seen - timedelta(hours=5, minutes=50)).isoformat()),
        )
        self.session._new_item_now = seen
        self.session._new_item_checked = 1000
        with patch("grabber.web_session.time.monotonic", return_value=1000 + 10 * 60):
            rows = self.session.list_items()
        self.assertTrue(rows[0]["is_new"])
        later = seen + timedelta(minutes=20)
        with patch("grabber.web_session.time.monotonic", return_value=1000 + 31 * 60), patch(
            "grabber.web_session.datetime"
        ) as clock:
            clock.now.return_value = later
            clock.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            rows = self.session.list_items()
        self.assertFalse(rows[0]["is_new"])

    def tracker_row(self, species, lifetime, location, shinies=0, session=None):
        return self.event(
            "tracker",
            species,
            {
                "species_id": 1,
                "lifetime_encounters": lifetime,
                "session_encounters": lifetime if session is None else session,
                "active_chain": 0,
                "shinies_found": shinies,
                "location": location,
            },
        )

    def test_shunting_counts_routes_and_keeps_three_recent_totals(self):
        from grabber.web_actions import adjust_shunt, start_shunt, stop_shunt

        set_setting(self.conn, "hide_spoilers", "0")
        self.tracker_row("Bidoof", 106, "Route 1")
        self.tracker_row("Bidoof", 107, "Route 1")
        self.tracker_row("Bidoof", 109, "Route 2")
        cards = {row["species"]: row for row in self.session.list_shunts()}
        self.assertEqual(cards["Bidoof"]["lifetime"], 109)
        self.assertEqual(cards["Bidoof"]["now"], 0)
        self.assertFalse(cards["Bidoof"]["active"])
        routes = {row["route"]: row["count"] for row in cards["Bidoof"]["route_counts"]}
        self.assertEqual(routes["Route 1"], 1)
        self.assertEqual(routes["Route 2"], 2)
        increments = self.session.get_shunt("Bidoof")["increments"]
        self.assertEqual([row["location"] for row in increments], ["Route 2", "Route 1"])
        self.assertTrue(all(row.get("id") for row in increments))

        started = start_shunt(self.session, {"species": "Bidoof"})
        self.assertTrue(started["ok"])
        self.tracker_row("Bidoof", 112, "Route 2")
        detail = self.session.get_shunt("Bidoof")
        self.assertTrue(detail["active"])
        self.assertEqual(detail["now"], 3)
        self.assertEqual(detail["lifetime"], 112)
        now_routes = {row["route"]: row["count"] for row in detail["now_routes"]}
        self.assertEqual(now_routes["Route 2"], 3)

        adjusted = adjust_shunt(self.session, {"species": "Bidoof", "delta": -1})
        self.assertEqual(adjusted["now"], 2)
        stopped = stop_shunt(self.session, {"species": "Bidoof"})
        self.assertTrue(stopped["ok"])
        self.assertEqual(self.session.get_shunt("Bidoof")["recent"], [2])
        self.assertEqual(self.session.get_shunt("Bidoof")["now"], 0)

        for total in (4, 5, 6):
            start_shunt(self.session, {"species": "Bidoof"})
            adjust_shunt(self.session, {"species": "Bidoof", "delta": total})
            stop_shunt(self.session, {"species": "Bidoof"})
        self.assertEqual(self.session.get_shunt("Bidoof")["recent"], [6, 5, 4])

    def test_unrouted_shunt_counts_stay_on_the_opened_pokemon(self):
        set_setting(self.conn, "hide_spoilers", "0")
        self.tracker_row("Bidoof", 1, "Route 1")
        self.tracker_row("Bidoof", 3, "Route 1")
        self.tracker_row("Bidoof", 5, "")
        cards = {row["species"]: row for row in self.session.list_shunts()}
        routes = {row["route"]: row["count"] for row in cards["Bidoof"]["route_counts"]}
        self.assertEqual(routes["Route 1"], 3)
        self.assertEqual(routes["No route logged"], 2)
        detail = self.session.get_shunt("Bidoof")
        detail_routes = {row["route"]: row["count"] for row in detail["route_counts"]}
        self.assertEqual(detail_routes["No route logged"], 2)
        self.assertIn("No route logged", [row["location"] for row in detail["increments"]])

    def test_compact_wheel_setting_is_remembered(self):
        from grabber.web_api import GrabberApi

        api = GrabberApi(self.session)
        self.assertFalse(self.session.settings()["compact_wheel"])
        turned_on = api.set_compact_wheel({"enabled": True})
        self.assertTrue(turned_on["ok"])
        self.assertTrue(self.session.settings()["compact_wheel"])
        self.assertTrue(self.session.status()["compact_wheel"])
        opened = api.open_compact_tab({"view": "pokemon"})
        self.assertEqual(opened["view"], "pokemon")
        with self.assertRaises(ValueError):
            api.open_compact_tab({"view": "drafts"})
        turned_off = api.set_compact_wheel({"enabled": False})
        self.assertTrue(turned_off["ok"])
        self.assertFalse(self.session.settings()["compact_wheel"])

    def test_window_geometry_keeps_size_and_place(self):
        from grabber.web_gui import _usable_window_geometry

        self.assertEqual(_usable_window_geometry("1280x800+40+20"), (1280, 800, 40, 20))
        self.assertIsNone(_usable_window_geometry("200x200+0+0"))

    def test_item_list_and_detail_keep_harvests_unlocks_and_wiki_tools(self):
        from grabber.skills import ensure_skill_tables
        from grabber.web_actions import (
            add_seller,
            check_item_errors,
            preview_item_wiki,
            save_item,
            save_item_layout,
        )

        set_setting(self.conn, "hide_spoilers", "0")
        self.conn.execute(
            """
            INSERT INTO item_info(item, description, category, sell_value, wiki_page, shops, first_seen_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "Test Berry",
                "A sweet berry.",
                "Farming",
                20,
                "Test Berry",
                json.dumps([{"store": "Berry Shop", "cost": 40}]),
                "2026-12-27T12:00:00+00:00",
            ),
        )
        event_id = self.event("xp", "Foraging", {"amount": 25, "item": "Test Berry", "location": "Route 29"})
        ensure_skill_tables(self.conn)
        self.conn.execute("INSERT INTO skill_info(skill) VALUES ('Foraging')")
        self.conn.execute(
            "INSERT INTO skill_unlocks(skill, item, level, kind) VALUES ('Foraging', 'Test Berry', 5, 'Gather')"
        )
        self.conn.execute(
            "INSERT INTO wiki_pages(title, categories, fetched_at) VALUES ('Test Berry', '[]', '2026-12-27T12:00:00Z')"
        )
        self.conn.commit()

        rows = self.session.list_items()
        row = next(item for item in rows if item["item"] == "Test Berry")
        self.assertEqual(row["buy_cost"], "40")
        self.assertIn("Berry Shop (40)", row["stores"])
        self.assertEqual(row["harvest_count"], 1)
        self.assertEqual(row["average_xp"], 25)
        self.assertFalse(row["has_thumbnail"])
        self.assertTrue(row["has_description"])

        detail = self.session.get_item("Test Berry")
        self.assertEqual(detail["harvest_count"], 1)
        self.assertEqual(detail["total_xp"], 25)
        self.assertEqual(detail["average_xp"], 25)
        self.assertEqual(detail["skill"], "Foraging")
        self.assertEqual(detail["harvests"][0]["event_id"], event_id)
        self.assertIn("Foraging — Level 5", detail["unlocked_by"])
        self.assertEqual(detail["wiki_hint"], "This page exists on the wiki.")
        self.assertIn("Test Berry", self.session.wiki_pages())
        self.assertEqual(self.session.wiki_page_hint({"title": "Missing Page"})["hint"], "No wiki page with this title yet.")
        self.assertEqual(self.session.wiki_page_hint({"title": "Match name", "item": "Test Berry"})["title"], "Test Berry")

        saved = save_item(self.session, {"item": "Test Berry", "wiki_page": "Match name", "description": "A sweet berry."})
        self.assertTrue(saved["ok"])
        self.assertEqual(self.session.get_item("Test Berry")["wiki_page"], "Test Berry")

        seller = add_seller(self.session, {"item": "Test Berry", "store": "Other Shop", "cost": "55"})
        self.assertTrue(seller["ok"])
        self.assertIn("Other Shop (55)", self.session.list_items()[0]["stores"])
        service = add_seller(self.session, {"item": "Boat", "store": "Cherrygrove Boat House", "cost": "1000000", "service": True})
        self.assertTrue(service["ok"])
        self.assertTrue(service["service"])
        self.assertIsNone(self.conn.execute("SELECT 1 FROM item_info WHERE item = 'Boat'").fetchone())

        layout = save_item_layout(
            self.session,
            {
                "category": "Farming",
                "sort": "harvests",
                "reverse": True,
                "split": 420,
                "columns": {"item": 180, "stores": 300.0},
                "fields": {"description": 120, "harvests": 200},
            },
        )
        self.assertTrue(layout["ok"])
        remembered = self.session.settings()["item_layout"]
        self.assertEqual(remembered["category"], "Farming")
        self.assertEqual(remembered["sort"], "harvests")
        self.assertTrue(remembered["reverse"])
        self.assertEqual(remembered["split"], 420)
        self.assertEqual(remembered["columns"]["stores"], 300)
        self.assertEqual(remembered["fields"]["harvests"], 200)

        preview = preview_item_wiki(self.session, {"item": "Test Berry"})
        self.assertTrue(preview["ok"])
        self.assertIn("Test Berry", preview["proposed"])
        checked = check_item_errors(self.session, {"item": "Test Berry"})
        self.assertTrue(checked["ok"])
        self.assertIn("flags", checked)

    def test_startup_thumbnail_checks_skip_icons_that_are_already_kept(self):
        folder = thumb_folder(self.session.db_path)
        dest = folder / "Potion.png"
        dest.write_bytes(b"png")
        saved = str(dest)
        swapped = saved[:1].swapcase() + saved[1:]
        save_item_record(
            self.conn,
            "Potion",
            description="A spray.",
            thumbnail=swapped,
            wiki_page="Potion",
            thumbnail_source="loot",
            thumbnail_rank=1,
        )
        self.conn.commit()
        self.assertEqual(keep_item_thumbnails(self.conn, self.session.db_path), 0)
        kept = self.conn.execute("SELECT thumbnail FROM item_info WHERE item = 'Potion'").fetchone()[0]
        self.assertEqual(kept, swapped)

        self.event("xp", "Potion", {"loot_screenshot": str(folder / "missing.png"), "item": "Potion", "quantity": 1})
        self.conn.commit()
        self.assertEqual(backfill_loot_thumbnails(self.conn, self.session.db_path), 0)

        shot = folder / "loot.png"
        shot.write_bytes(b"png")
        event_id = self.event(
            "xp",
            "Odd Name",
            {"loot_screenshot": str(shot), "item": "Odd Name", "quantity": 1},
        )
        self.conn.commit()
        self.assertEqual(backfill_loot_thumbnails(self.conn, self.session.db_path), 0)
        saved = json.loads(self.conn.execute("SELECT fields_json FROM events WHERE id = ?", (event_id,)).fetchone()[0])
        self.assertTrue(saved.get("loot_icons_checked"))
        self.assertEqual(backfill_loot_thumbnails(self.conn, self.session.db_path), 0)

    def test_unobserved_tracker_counts_keep_no_guessed_route(self):
        from grabber.pokemon import mark_unobserved_tracker_locations, pokemon_catalog, stamp_new_tracker_locations

        self.event("location", "Route 32", {})
        first = self.event("tracker", "Caterpie", {"species_id": 10, "lifetime_encounters": 4})
        self.conn.commit()
        mark_unobserved_tracker_locations(self.conn, [first])
        stamp_new_tracker_locations(self.conn, [first])
        backfill_tracker_locations(self.conn)
        fields = json.loads(self.conn.execute("SELECT fields_json FROM events WHERE id = ?", (first,)).fetchone()[0])
        summary = self.conn.execute("SELECT summary FROM events WHERE id = ?", (first,)).fetchone()[0]
        self.assertTrue(fields.get("location_unobserved"))
        self.assertFalse(fields.get("location"))
        self.assertNotIn("Found at", summary)
        catalog = {row["species"]: row for row in pokemon_catalog(self.conn)}
        self.assertEqual(catalog["Caterpie"]["encounters"], 4)
        self.assertEqual(catalog["Caterpie"]["routes"], [])

    def test_pokemon_center_is_never_an_encounter_or_harvest_place(self):
        from grabber.items import stamp_harvest_location
        from grabber.pokemon import pokemon_catalog, reject_settlement_pokemon_rows, stamp_tracker_location, usable_route

        self.assertEqual(usable_route("Ecruteak Pokémon Center"), "")
        self.assertEqual(usable_route("Pokemon Center"), "")
        self.event("location", "Ecruteak Pokémon Center", {})
        tracker_id = self.event("tracker", "Oddish", {"species_id": 43, "lifetime_encounters": 3})
        harvest_id = self.event("xp", "Foraging", {"skill": "Foraging", "amount": 8})
        self.conn.commit()
        stamp_tracker_location(self.conn, tracker_id)
        stamp_harvest_location(self.conn, harvest_id)
        self.assertEqual(reject_settlement_pokemon_rows(self.conn), 1)
        tracker = self.conn.execute("SELECT status, fields_json FROM events WHERE id = ?", (tracker_id,)).fetchone()
        harvest = json.loads(self.conn.execute("SELECT fields_json FROM events WHERE id = ?", (harvest_id,)).fetchone()[0])
        harvest_summary = self.conn.execute("SELECT summary FROM events WHERE id = ?", (harvest_id,)).fetchone()[0]
        self.assertEqual(tracker["status"], "rejected")
        self.assertFalse(harvest.get("location"))
        self.assertNotIn("Pokémon Center", harvest_summary)
        catalog = {row["species"]: row for row in pokemon_catalog(self.conn)}
        self.assertNotIn("Oddish", catalog)

    def test_get_pokemon_reads_one_species_without_the_full_observation_catalog(self):
        from grabber.pokemon import pokemon_catalog

        self.conn.execute(
            "INSERT INTO pokedex_info(species, dex_number, types, category) VALUES (?, ?, ?, ?)",
            ("Caterpie", "10", "Bug", "Worm"),
        )
        self.conn.execute(
            "INSERT INTO pokedex_info(species, dex_number, types, category) VALUES (?, ?, ?, ?)",
            ("Weedle", "13", "Bug", "Hairy"),
        )
        self.event("location", "Route 30", {})
        self.event("tracker", "Caterpie", {"species_id": 10, "lifetime_encounters": 4, "location": "Route 30"})
        self.event("tracker", "Weedle", {"species_id": 13, "lifetime_encounters": 2, "location": "Route 30"})
        self.conn.commit()
        with patch("grabber.drafts.find_observations", side_effect=AssertionError("full observations")):
            detail = self.session.get_pokemon("Caterpie")
        self.assertEqual(detail["species"], "Caterpie")
        self.assertEqual(detail["encounters"], 4)
        self.assertEqual(detail["routes"], ["Route 30"])
        self.assertEqual([row["species"] for row in pokemon_catalog(self.conn, "Caterpie")], ["Caterpie"])

    def test_pokemon_list_waits_for_check_wiki_before_comparing_cached_pages(self):
        from grabber.web_actions import check_all_pokemon_wiki

        self.conn.execute(
            "INSERT INTO pokedex_info(species, dex_number, types, category) VALUES (?, ?, ?, ?)",
            ("Caterpie", "10", "Bug", "Worm"),
        )
        self.event("tracker", "Caterpie", {"species_id": 10, "lifetime_encounters": 4, "location": "Route 30"})
        self.conn.commit()
        mark_encountered(self.conn, "pokemon", "Caterpie")
        with patch("grabber.drafts.find_observations", side_effect=AssertionError("full observations")):
            cards = self.session.list_pokemon()
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["wiki_status"], "")
        result = check_all_pokemon_wiki(self.session)
        self.assertTrue(result["ok"])
        self.assertEqual(result["checked"], 1)
        checked = self.session.list_pokemon()
        self.assertIn(checked[0]["wiki_status"], {"matches", "differs", "missing", "unchecked"})
