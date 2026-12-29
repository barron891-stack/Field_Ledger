import json
import sqlite3
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

from grabber import moves, web_actions, wiki_cache
from grabber.backup import rotate_backup
from grabber.confirm_match import confirm_matching_rows, match_key
from grabber.items import add_item_shop, item_record, rename_item, save_item_record, stamp_harvest_location
from grabber.pokemon import _FOUND_AT
from grabber.spoilers import backfill_encountered, is_spoiler, item_seen_in_game, tag_spoiler, mark_encountered
from grabber.store import connection_state, get_setting, insert_event, set_setting
from grabber.web_session import WebSession
from grabber.xp_watch import XpTracker


class AuditFollowupTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.folder / "test.sqlite"
        self.enterContext(mock.patch.object(moves, "incomplete_moves_path", return_value=self.folder / "held.json"))
        self.session = WebSession(self.db, self.folder, self.folder, live=False)
        self.addCleanup(self.session.close)
        self.conn = self.session.conn
        self.count = 0

    def event(self, kind, subject, summary, fields, status="confirmed"):
        self.count += 1
        event_id = insert_event(self.conn, patch="t", session_file=None, kind=kind, subject=subject,
                                summary=summary, fields=fields, fingerprint=f"f:{self.count}")
        self.conn.execute("UPDATE events SET status = ? WHERE id = ?", (status, event_id))
        self.conn.commit()
        return event_id

    def item(self, name, page=None, **extra):
        save_item_record(self.conn, name, description="A thing.", thumbnail="",
                         wiki_page=name if page is None else page, thumbnail_source="pack", **extra)
        self.conn.commit()

    def drop(self, quantity=1, status="raw"):
        fields = {"species": "Duskull", "item": "Milk", "quantity": quantity, "method": "dropped",
                  "post_battle": True, "wild_seen": ["Duskull"], "location": "Dark Cave", "battle_type": "wild"}
        return self.event("battle", "Milk", f"Duskull dropped {quantity} Milk after battle.", fields, status)

    def test_battle_state(self):
        self.assertGreater(XpTracker().battle_serial, 10**12)
        state = SimpleNamespace(last_battle_species="")
        XpTracker.remember_battle_species(state, [{"species": "Ursaring", "amount": 20}])
        self.assertEqual(state.last_battle_species, "")
        XpTracker.remember_battle_species(state, [{"species": "Oddish", "item": "Milk"}])
        self.assertEqual(state.last_battle_species, "Oddish")

    def test_loot_confirmation(self):
        set_setting(self.conn, "app_mode", "editor")
        self.drop(1, "confirmed")
        self.drop(300, "confirmed")
        self.drop(300)
        self.drop(1)
        self.assertEqual(confirm_matching_rows(self.conn, self.db, hold_battle_prefix="5|")[0], 0)
        self.assertEqual(confirm_matching_rows(self.conn, self.db)[0], 1)

    def test_old_tracker_summary_still_matches(self):
        old = "Shiny tracker for Oddish: lifetime 3, this session 3, chain 1, shinies 0."
        new = "Shiny tracker for Oddish: lifetime 3, chain 1, shinies 0."
        self.assertEqual(match_key("tracker", "Oddish", old, {}), match_key("tracker", "Oddish", new, {}))

    def test_abbreviated_place(self):
        self.assertEqual(_FOUND_AT.sub("", "Got XP. Found at Mt. Mortar."), "Got XP.")
        self.event("location", "Mt. Mortar", "Entered Mt. Mortar", {})
        event_id = self.event("xp", "Mining", "Mining gained 5 XP. Found at Mt. Silver.",
                              {"amount": 5, "location": "Mt. Silver"})
        place = stamp_harvest_location(self.conn, event_id)
        summary = self.conn.execute("SELECT summary FROM events WHERE id = ?", (event_id,)).fetchone()[0]
        self.assertEqual(summary, f"Mining gained 5 XP. Found at {place}.")

    def test_imported_sellers_stay_hidden(self):
        set_setting(self.conn, "hide_spoilers", "1")
        self.item("Odd Stone", shops=[{"store": "Shop", "cost": 5}])
        tag_spoiler(self.conn, "item", "Odd Stone", "wiki")
        backfill_encountered(self.conn)
        self.assertTrue(is_spoiler(self.conn, "item", "Odd Stone"))
        self.assertFalse(item_seen_in_game(self.conn, "Odd Stone"))
        self.assertFalse(self.session._item_visible("Odd Stone"))
        add_item_shop(self.conn, "Odd Stone", "Other Shop", 6)
        self.assertTrue(self.session._item_visible("Odd Stone"))

    def test_moves_respect_spoilers_and_link(self):
        self.conn.execute("DELETE FROM move_info")
        learn = json.dumps({"level_up": [{"move": "Test Move", "level": "5"}], "tm": []})
        other = json.dumps({"level_up": [{"move": "Secret Move", "level": "5"}], "tm": []})
        self.conn.execute("INSERT INTO move_info(identifier,name) VALUES ('test','Test Move'), ('secret','Secret Move')")
        self.conn.execute("INSERT INTO pokedex_info(species,moves_json,evolution_json) VALUES (?,?,?)",
                          ("Seenmon", learn, json.dumps([{"from": "Seenmon", "to": "Hiddenmon", "condition": "Lv 9"}])))
        self.conn.execute("INSERT INTO pokedex_info(species,moves_json) VALUES ('Hiddenmon',?)", (learn,))
        self.conn.execute("INSERT INTO pokedex_info(species,moves_json) VALUES ('Thirdmon',?)", (other,))
        set_setting(self.conn, "hide_spoilers", "1")
        connection_state(self.conn).pop("move_learners", None)
        mark_encountered(self.conn, "pokemon", "Seenmon")
        with mock.patch.object(web_actions, "player_mode", return_value=True):
            preview = web_actions.preview_move_wiki(self.session, {"move": "test"})["proposed"]
        self.assertIn("Seenmon", preview)
        self.assertNotIn("Hiddenmon", preview)
        with mock.patch.object(web_actions, "player_mode", return_value=False):
            preview = web_actions.preview_move_wiki(self.session, {"move": "test"})["proposed"]
        self.assertIn("Hiddenmon", preview)
        self.assertTrue(web_actions.check_all_move_errors(self.session)["message"].startswith("Checked 1 move."))
        links = self.session.get_pokemon("Seenmon")["links"]
        self.assertEqual(links["move"], {"Test Move": "test"})
        self.assertEqual(links["pokemon"], {})

    def test_item_wiki_page_follows_name(self):
        from grabber.store import connect

        def page(name):
            return item_record(self.conn, name)["wiki_page"]

        self.item("Znc")
        rename_item(self.conn, self.db, "Znc", "Zinc")
        self.assertEqual(page("Zinc"), "Zinc")
        self.item("Other Thing", page="")
        rename_item(self.conn, self.db, "Zinc", "Other Thing")
        self.assertEqual(page("Other Thing"), "Other Thing")
        self.item("Antidote", page="Alakazam")
        self.assertEqual(page("Antidote"), "Antidote")
        web_actions.save_item(self.session, {"item": "Antidote", "wiki_page": "Alakazam", "description": "Cures."})
        self.assertEqual(page("Antidote"), "Antidote")
        self.conn.execute("UPDATE item_info SET wiki_page = 'Bulbasaur' WHERE item = 'Antidote'")
        self.conn.commit()
        connection = connect(self.db)
        connection.close()
        self.assertEqual(page("Antidote"), "Antidote")

    def test_review_flags_expire(self):
        self.item("Thing")
        web_actions.check_item_errors(self.session, {"item": "Thing"})
        key = ("item", "thing")
        self.assertIsNotNone(self.session._error_checks.get(key))
        self.conn.execute("UPDATE item_info SET description = 'Changed.' WHERE item = 'Thing'")
        self.assertIsNone(self.session._error_checks.get(key))

    def test_publishing_frees_the_lock(self):
        seen = {}

        def publish(conn, *args, **kwargs):
            seen["locked"] = self.session._lock.locked()
            conn.execute("INSERT INTO wiki_item_cache(title, fetched_at) VALUES ('Fresh', 'now')")
            self.assertFalse(conn.in_transaction)
            seen["second"] = web_actions.publish_selected(self.session, {"updates": ["B"]})
            return {"updated": ["Fresh"]}

        self.assertIsNone(wiki_cache.cached_item(self.conn, "Fresh"))
        with mock.patch.object(web_actions, "player_mode", return_value=False), \
                mock.patch.object(web_actions, "publish_plan", side_effect=publish):
            self.assertTrue(web_actions.publish_selected(self.session, {"updates": ["Fresh"]})["ok"])
        self.assertFalse(seen["locked"])
        self.assertFalse(seen["second"]["ok"])
        self.assertIsNotNone(wiki_cache.cached_item(self.conn, "Fresh"))

    def test_plan_runs_on_side_connection(self):
        with mock.patch("grabber.wiki_publish.refresh_item_snapshots", return_value=0):
            self.assertIn("skips", self.session.publish_plan())

    def test_backups_rotate(self):
        set_setting(self.conn, "marker", "yes")
        self.conn.commit()
        for day in (1, 2, 3):
            path = rotate_backup(self.db, date(2026, 1, day), keep=2)
        self.assertIsNone(rotate_backup(self.db, date(2026, 1, 3), keep=2))
        self.assertEqual(sorted(p.name for p in path.parent.iterdir()), ["test-2026-01-02.sqlite", "test-2026-01-03.sqlite"])
        with closing(sqlite3.connect(path)) as copy:
            copy.row_factory = sqlite3.Row
            self.assertEqual(get_setting(copy, "marker", ""), "yes")

    def test_shunts(self):
        set_setting(self.conn, "hide_spoilers", "0")
        result = web_actions.start_shunt(self.session, {"species": "Pikachoo"})
        self.assertEqual(result["suggestion"], "Pikachu")
        self.assertEqual(web_actions.start_shunt(self.session, {"species": "pikachu"})["species"], "Pikachu")
        web_actions.stop_shunt(self.session, {"species": "Pikachu"})
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM shunts").fetchone()[0], 0)
        web_actions.start_shunt(self.session, {"species": "Pikachu"})
        web_actions.adjust_shunt(self.session, {"species": "Pikachu", "delta": 2})
        web_actions.stop_shunt(self.session, {"species": "Pikachu"})
        shunt_id = self.session.get_shunt("Pikachu")["recent_shunts"][0]["id"]
        self.assertTrue(web_actions.delete_shunt(self.session, {"id": shunt_id})["ok"])
        self.assertFalse(web_actions.delete_shunt(self.session, {"id": shunt_id})["ok"])

    def test_named_wiki_differences(self):
        page = "{{Box\n| type1 = Grass\n| type2 = Poison\n}}\nIntro.\n\n==Stats==\n| 1\n* Catch rate: 5\n==Locations==\n* A"
        changed = page.replace("Poison", "Fire").replace(": 5", ": 9")
        self.assertEqual(wiki_cache.changed_wiki_parts(page, changed), ["Type", "Catch rate"])

    def test_wiki_import_runs_in_background(self):
        import io
        from PIL import Image
        from grabber import wiki_import
        from grabber.items import thumbnail_dest

        buffer = io.BytesIO()
        Image.new("RGBA", (4, 4), "red").save(buffer, "PNG")
        names = ["Alpha Ore", "Beta Ore", "Gamma Ore"]
        self.conn.execute("DELETE FROM wiki_pages")
        self.conn.executemany("INSERT INTO wiki_pages VALUES (?, '[\"Items\"]', 'now')", [(n,) for n in names])
        self.conn.execute("INSERT INTO wiki_pages VALUES ('Mining', '[\"Skills\"]', 'now')")
        self.conn.commit()
        wiki_cache.cached_item(self.conn, "Alpha Ore")  # Prime the main connection's cache.
        seen = []

        def fetch(side, titles):
            seen.append(self.session._lock.locked())
            self.session.status()
            self.assertFalse(web_actions.import_wiki(self.session, {"kinds": ["items"]})["ok"])
            self.assertFalse(web_actions.check_item_wiki(self.session, {"item": "Alpha Ore"})["ok"])
            self.assertTrue(self.session.action_busy)
            save_item_record(self.conn, "Alpha Ore", description="Mine.", thumbnail="", wiki_page="Alpha Ore")
            side.executemany("INSERT OR REPLACE INTO wiki_item_cache(title, wikitext, fetched_at) VALUES (?, 'x', 'now')",
                             [(t,) for t in titles])

        mine = self.folder / "mine.png"
        mine.write_bytes(b"mine")

        def download(url):
            seen.append(self.session._lock.locked())
            if url == "beta ore.png":
                save_item_record(self.conn, "Beta Ore", description="Wiki.", thumbnail=str(mine), wiki_page="Beta Ore")
            if url == "gamma ore.png":
                self.conn.execute("DELETE FROM item_info WHERE item = 'Gamma Ore'")
                self.conn.commit()
            return buffer.getvalue()

        tagged = []
        real_tag = wiki_import.tag_spoiler

        def tag(conn, kind, name, source):
            tagged.append(self.session._lock.locked())
            real_tag(conn, kind, name, source)

        with mock.patch.multiple(
            wiki_import,
            BATCH_SECONDS=0,
            refresh_item_snapshots=fetch,
            parse_item_page=lambda text: {"description": "Wiki.", "sell_value": 7},
            parse_skill_page=lambda title, text: {"category": "Gathering"},
            parse_pokemon_page=lambda name, text: {"types": "Normal"},
            parse_move_page=lambda title, text: {},
            NATIONAL_DEX=["Bulbasaur"],
            wiki_image_urls=lambda files: {f.casefold(): f.casefold() for f in files},
            download_wiki_bytes=download,
            tag_spoiler=tag,
        ):
            result = web_actions.import_wiki(self.session, {"kinds": ["items", "pokemon", "skills", "moves"]})
        self.assertTrue(result["ok"], result)
        self.assertIn("3 items, 1 Pok", result["message"])
        self.assertEqual(seen, [False] * 5)
        self.assertTrue(tagged and all(tagged))
        alpha = item_record(self.conn, "Alpha Ore")
        self.assertEqual((alpha["description"], alpha["sell_value"], alpha["thumbnail_source"]), ("Mine.", 7, "wiki"))
        self.assertEqual(item_record(self.conn, "Beta Ore")["thumbnail"], str(mine))
        self.assertFalse(thumbnail_dest(self.db, "Gamma Ore").exists())
        self.assertIsNone(self.conn.execute("SELECT 1 FROM item_info WHERE item = 'Gamma Ore'").fetchone())
        self.assertTrue(wiki_import.skill_thumbnail_path(self.db, "Mining").is_file())
        self.assertEqual(len(list(thumbnail_dest(self.db, "x").parent.iterdir())), 1)
        self.assertFalse(self.session._lock.locked() or self.session._wiki_lock.locked())

    def test_failed_wiki_import_frees_locks(self):
        from grabber import wiki_import

        self.conn.execute("INSERT OR REPLACE INTO wiki_pages VALUES ('Alpha Ore', '[\"Items\"]', 'now')")
        self.conn.execute("INSERT OR REPLACE INTO wiki_item_cache(title, wikitext, fetched_at) VALUES ('Alpha Ore', 'x', 'now')")
        self.conn.commit()
        with mock.patch.object(wiki_import, "refresh_item_snapshots"), \
                mock.patch.object(wiki_import, "parse_item_page", side_effect=ValueError("bad page")):
            self.assertFalse(web_actions.import_wiki(self.session, {"kinds": ["items"]})["ok"])
        self.assertFalse(self.session._lock.locked() or self.session._wiki_lock.locked())
        self.assertEqual(wiki_import.import_from_wiki(self.conn, []), {"items": 0, "pokemon": 0, "skills": 0, "moves": 0})

    def test_rescan_keeps_confirmed_unlock_text(self):
        from grabber.skills import save_skill_scan, skill_record

        clean = "A bitter remedy that heals 60HP but slightly lowers friendship."
        save_item_record(self.conn, "Remedy", description=clean, thumbnail="", wiki_page="Remedy")

        def scan(text):
            save_skill_scan(self.conn, {"skill": "Handicraft", "unlocks": [{"item": "Remedy", "level": 5, "description": text}]})
            return skill_record(self.conn, "Handicraft")["unlocks"][0]["description"]

        scan(clean)
        self.assertEqual(scan("A bitter remmedy that heals 68HP but slightly lowers friendship."), clean)
        other = "Completely different wording for this unlock that was written later."
        self.assertEqual(scan(other), other)
