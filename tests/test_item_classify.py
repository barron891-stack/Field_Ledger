import unittest

from grabber.wiki_text import classify, merge_item_page, publish_item_types


class ItemClassifyTests(unittest.TestCase):
    def test_pack_categories_keep_wiki_types(self):
        self.assertEqual(classify("healing"), ("Medicine", "Medicine"))
        self.assertEqual(classify("ball"), ("Catching", "Catching Items"))
        self.assertEqual(classify("seed, berry"), ("Farming", "Farming"))
        self.assertEqual(classify("tool"), ("Utility", "Utility Items"))
        self.assertEqual(classify("fertilizer"), ("Farming", "Farming"))
        self.assertEqual(classify("Healing"), ("Medicine", "Medicine"))

    def test_unknown_pack_tag_keeps_current_wiki_type(self):
        current = "{{Infobox Item\n|name=Experience Book\n|image=Experience Book.png\n|type=Utility\n}}\n\nA book.\n\n{{stub}}\n[[Category:Items]]\n[[Category:Utility Items]]\n"
        self.assertEqual(publish_item_types("level", current), ("Utility", "Utility Items"))

    def test_merge_can_keep_wiki_type_and_drop_shops(self):
        current = "{{Infobox Item\n|name=Potion\n|image=Potion.png\n|type=Medicine\n|value=200\n}}\n\nOld text.\n\n== Shops ==\n* Sold at [[Silph Co Department Store]] for 300.\n\n{{stub}}\n[[Category:Items]]\n[[Category:Medicine]]\n"
        proposed = "{{Infobox Item\n|name=Potion\n|image=Potion.png\n|value=200\n}}\n\nA topical medicine.\n\n{{stub}}\n[[Category:Items]]\n"
        merged = merge_item_page(current, proposed, {"type": "wiki", "categories": "wiki", "shops": "omit", "description": "grabber"})
        self.assertIn("|type=Medicine", merged)
        self.assertIn("[[Category:Medicine]]", merged)
        self.assertIn("A topical medicine.", merged)
        self.assertNotIn("== Shops ==", merged)

    def test_update_keeps_wiki_only_infobox_fields(self):
        from grabber.wiki_text import keep_wiki_item_extras

        current = "{{Infobox Item\n|name=Potion\n|image=Potion.png\n|type=Medicine\n|rarity=Common\n|value=200\n}}\n\nOld text.\n\n{{stub}}\n[[Category:Items]]\n[[Category:Medicine]]\n"
        proposed = "{{Infobox Item\n|name=Potion\n|image=Potion.png\n|type=Medicine\n|value=200\n}}\n\nA topical medicine.\n\n{{stub}}\n[[Category:Items]]\n[[Category:Medicine]]\n"
        kept = keep_wiki_item_extras(proposed, current)
        self.assertIn("|rarity=Common", kept)
        self.assertIn("A topical medicine.", kept)

    def test_update_restores_wiki_type_and_category_when_draft_dropped_them(self):
        from grabber.wiki_text import keep_wiki_item_extras

        current = "{{Infobox Item\n|name=Potion\n|image=Potion.png\n|type=Medicine\n|value=200\n}}\n\nOld text.\n\n{{stub}}\n[[Category:Items]]\n[[Category:Medicine]]\n"
        proposed = "{{Infobox Item\n|name=Potion\n|image=Potion.png\n|value=200\n}}\n\nA topical medicine.\n\n{{stub}}\n[[Category:Items]]\n"
        kept = keep_wiki_item_extras(proposed, current)
        self.assertIn("|type=Medicine", kept)
        self.assertIn("[[Category:Medicine]]", kept)
        self.assertIn("A topical medicine.", kept)

