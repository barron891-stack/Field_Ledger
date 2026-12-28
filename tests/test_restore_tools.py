import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grabber.store import set_setting
from grabber.web_session import WebSession
from grabber.wiki_text import is_grabber_skill_page, skill_page_text, skills_page_text


GRABBER_SKILL = """[[File:Alchemy skill.png|64px]]

'''Alchemy''' is a [[Crafting]] skill in [[Skills|PokéForce]].

== General info ==
* Category: Crafting

== Unlocks ==
This skill has no level unlocks yet.

[[Category:Skills]]
{{stub}}
"""

CUSTOM_SKILL = """__NOTOC__
[[File:Smelting skill.png|64px]]

== The Smelting Skill ==
'''Smelting''' is a production skill.

== General info ==
* Category: Crafting

== Unlocks ==
Saved unlocks.

== Mechanics ==
Fuel notes.

[[Category:Skills]]
"""


class RestoreToolTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.session = WebSession(folder / "test.sqlite", folder, folder, live=False)
        self.addCleanup(self.session.close)

    def test_skills_list_keeps_wiki_status_and_milking_note(self):
        current = """== List of Skills ==
Below is a complete breakdown of all 35 skills found in PokéForce, organized alphabetically. 

=== A ===
* '''[[Alchemy]]''' – ''(Status: TBD)'' (SPECULATED) Brewing potions, elixirs, and other magical or chemical substances.

=== M ===
* '''[[Milking]]''' – ''(Status: TBD)'' Extracting milk from certain Pokémon (like Miltank) for culinary use. (Active for Curious Tomes)

=== S ===
* '''[[Synthesis]]''' – ''(Status: TBD)'' Combining type shards from Pokémon captures into plates..

=== T ===
* '''[[Taming]]''' – ''(Status: TBD)'' (SPECULATED) Calming or befriending wild/aggressive Pokémon.

== Total Level & Leaderboards ==
Leaderboard notes.
"""
        records = [
            {"skill": "Alchemy", "unlocks": []},
            {"skill": "Milking", "unlocks": []},
            {"skill": "Synthesis", "unlocks": [{"item": "Normal Plate"}]},
            {"skill": "Taming", "unlocks": []},
        ]
        images = {
            "Alchemy": "Alchemy skill.png",
            "Milking": "Milking skill.png",
            "Synthesis": "Synthesis skill.png",
            "Taming": "Taming skill.png",
        }
        proposed = skills_page_text(current, records, images)
        self.assertIn("organized alphabetically. \n", proposed)
        self.assertIn(
            "* [[File:Alchemy skill.png|32px]] '''[[Alchemy]]''' – ''(Status: TBD)'' (SPECULATED) Brewing potions, elixirs, and other magical or chemical substances.",
            proposed,
        )
        self.assertIn("(Active for Curious Tomes)", proposed)
        self.assertIn("''(Status: TBD)'' Extracting milk", proposed)
        self.assertIn("into plates.", proposed)
        self.assertNotIn("into plates..", proposed)
        self.assertIn("wild or aggressive", proposed)
        self.assertNotIn("Status: <span", proposed)
        self.assertNotIn("Active</span>", proposed)

    def test_custom_skill_article_is_not_a_grabber_page(self):
        self.assertTrue(is_grabber_skill_page(GRABBER_SKILL))
        self.assertTrue(is_grabber_skill_page(skill_page_text({"skill": "Alchemy", "category": "Crafting", "unlocks": []})))
        self.assertFalse(is_grabber_skill_page(CUSTOM_SKILL))

    def test_browse_sort_is_remembered(self):
        from grabber.web_actions import save_browse_sort

        saved = save_browse_sort(self.session, {"kind": "pokemon", "sort": "species", "reverse": True})
        self.assertTrue(saved["ok"])
        settings = self.session.settings()
        self.assertEqual(settings["pokemon_sort"], "species")
        self.assertTrue(settings["pokemon_sort_reverse"])
        self.assertEqual(settings["share_email"], "BarronDevWorks@gmail.com")

    def test_player_mode_settings_stay_available(self):
        set_setting(self.session.conn, "app_mode", "player")
        self.session.conn.commit()
        settings = self.session.settings()
        self.assertTrue(settings["player_mode"])


if __name__ == "__main__":
    unittest.main()
