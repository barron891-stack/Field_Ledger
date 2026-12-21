"""Read the open skills panel: general info, or the unlocks currently on screen."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from grabber.item_scan import _CAPTURE_SCRIPT, _ocr_crop

_LEVEL = re.compile(r"^level\s+(\d+)\b", re.IGNORECASE)
_SKILL_NAME = re.compile(r"^[^\W\d_][\w' .+\-]{1,56}$", re.UNICODE)
_UNLOCK_NAME = re.compile(r"^[^\W\d_][\w' .+\-()&]{1,72}$", re.UNICODE)
_DESCRIPTION_WORDS = {"that", "with", "from", "this", "hard", "shelled", "fruit"}
_BERRY_NAMES = (
    "Aguav Berry", "Apicot Berry", "Aspear Berry", "Babiri Berry", "Belue Berry", "Bluk Berry",
    "Charti Berry", "Cheri Berry", "Chesto Berry", "Chilan Berry", "Chople Berry", "Coba Berry",
    "Colbur Berry", "Cornn Berry", "Custap Berry", "Durin Berry", "Enigma Berry", "Figy Berry",
    "Ganlon Berry", "Grepa Berry", "Haban Berry", "Hondew Berry", "Iapapa Berry", "Jaboca Berry",
    "Kasib Berry", "Kebia Berry", "Kee Berry", "Kelpsy Berry", "Lansat Berry", "Leppa Berry",
    "Liechi Berry", "Lum Berry", "Mago Berry", "Magost Berry", "Maranga Berry", "Micle Berry",
    "Nanab Berry", "Nomel Berry", "Occa Berry", "Oran Berry", "Pamtre Berry", "Passho Berry",
    "Payapa Berry", "Pecha Berry", "Persim Berry", "Petaya Berry", "Pinap Berry", "Pomeg Berry",
    "Qualot Berry", "Rabuta Berry", "Rawst Berry", "Razz Berry", "Rindo Berry", "Roseli Berry",
    "Rowap Berry", "Salac Berry", "Shuca Berry", "Sitrus Berry", "Spelon Berry", "Starf Berry",
    "Tamato Berry", "Tanga Berry", "Wacan Berry", "Watmel Berry", "Wepear Berry", "Wiki Berry",
    "Yache Berry",
)
_CARPENTRY_NAMES = (
    "Bronze Nails", "Oak Plank", "Elm Plank", "Birch Plank", "Glass Vial",
    "Juniper Plank", "Rowan Plank", "Sycamore Plank", "Magnolia Plank",
    "Iron Nails", "Steel Nails", "Mithril Nails",
)
_DISASSEMBLY_NAMES = (
    "Broken Spoon", "Bronze Bar", "Pewter Crunchies Bag", "Rusty Chain",
    "Seaweed", "Spent Poké Ball", "Tin Can", "Broken Glasses", "Broken Lens",
    "Busted Specs", "Empty Spray", "Spent Great Ball", "Tattered Scarf",
    "Used Potion", "Iron Bar", "Broken TM", "Busted Bone Club",
    "Busted Zoom Lens", "Spent Ultra Ball", "Crushed Terrain Extender",
    "Gold Bar", "Rusty Bike", "Platinum Bar", "Destroyed Master Ball",
    "Mithril Bar", "Adamantine Bar",
)
_POKEBALL_NAMES = (
    "Poké Ball", "Blank Ball", "Dive Ball", "Friend Ball", "Love Ball",
    "Garden Ball", "Nest Ball", "Tidal Ball", "Net Ball", "Swarm Ball",
    "Wing Ball", "Dusk Ball", "Level Ball", "Venom Ball", "Earth Ball",
    "Heal Ball", "Stone Ball", "Lure Ball", "Flare Ball", "Bolt Ball",
    "Great Ball", "Power Ball", "Heavy Ball", "Mystic Ball", "Freeze Ball",
    "Ferro Ball", "Timer Ball", "Fast Ball", "Shade Ball", "Grave Ball",
    "Scale Ball", "Repeat Ball", "Pixie Ball", "Quick Ball", "Moon Ball",
    "Ultra Ball", "Luxury Ball", "Master Ball",
)
_SMELTING_NAMES = (
    "Bronze Bar", "Copper Bar", "Fuel-Grade Charcoal", "Glass", "Tin Bar",
    "Iron Bar", "Steel Bar", "Silver Bar", "Gold Bar", "Platinum Bar",
    "Mithril Bar", "Adamantine Bar", "Mithrantine Bar",
)
_CARPENTRY_DESCRIPTIONS = {
    "Bronze Nails": "A set of Bronze Nails crafted from a Bronze Bar.",
    "Oak Plank": "A sturdy structural plank of an Oak tree, with a wide variety of uses.",
    "Elm Plank": "A sturdy structural plank of an Elm tree, with a wide variety of uses.",
    "Birch Plank": "A sturdy structural plank of an Birch tree, with a wide variety of uses.",
    "Glass Vial": "A small glass vial, used for storing liquids.",
    "Juniper Plank": "A sturdy structural plank of an Juniper tree, with a wide variety of uses.",
    "Rowan Plank": "A sturdy structural plank of an Rowan tree, with a wide variety of uses.",
    "Sycamore Plank": "A sturdy structural plank of an Sycamore tree, with a wide variety of uses.",
    "Magnolia Plank": "A sturdy structural plank of an Magnolia tree, with a wide variety of uses.",
    "Iron Nails": "A set of Iron Nails crafted from an Iron Bar.",
    "Steel Nails": "A set of Steel Nails crafted from a Steel Bar.",
    "Mithril Nails": "A set of Mithril Nails crafted from a Mithril Bar.",
}
_SKILL_CATEGORIES = {
    "gathering": "Gathering",
    "farming & ranching": "Farming & Ranching",
    "crafting": "Crafting",
    "pokémon care": "Pokémon Care",
    "pokemon care": "Pokémon Care",
    "trainer skills": "Trainer Skills",
}
_INFO_LABELS = {
    "dominion": "dominion",
    "tools": "tools",
    "skill station": "station",
    "nodes": "nodes",
}
_SKIP_INFO = {
    "skills",
    "general info",
    "passive buffs",
    "passive effects",
    "next milestone",
    "view all unlocks",
    "back to skills",
    "all skills",
    "search unlockable items...",
    "no information available",
}
_DIGIT_TEMPLATES = {
    "0": (
        "0001111111111000",
        "0001111111111000",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110111111111",
        "1111110111111111",
        "1111111111111111",
        "1111111111111111",
        "1111111111111111",
        "1111111110111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "0001111111111000",
        "0001111111111000",
    ),
    "1": (
        "0000000111111111",
        "0000000111111111",
        "0000011111111111",
        "0000011111111111",
        "0000011111111111",
        "1111111111111111",
        "1111111111111111",
        "1111100111111111",
        "1111100111111111",
        "0000000111111111",
        "0000000111111111",
        "0000000111111111",
        "0000000111111111",
        "0000000111111111",
        "0000000111111111",
        "0000000111111111",
        "0000000111111111",
        "0000000111111111",
        "0000000111111111",
        "0000000111111111",
    ),
    "2": (
        "0001111111111000",
        "0001111111111000",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000111111000",
        "0000000111111000",
        "0000001111000000",
        "0000001111000000",
        "0001111111000000",
        "0001111110000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111111111111111",
        "1111111111111111",
    ),
    "3": (
        "0001111111111000",
        "0001111111111000",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000001111111000",
        "0000001111111000",
        "0000001111111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "0001111111111000",
        "0001111111111000",
    ),
    "4": (
        "0000000000111111",
        "0000000000111111",
        "0000000111111111",
        "0000000111111111",
        "0000000111111111",
        "0000001111111111",
        "0000001111111111",
        "0001111110111111",
        "0001111110111111",
        "1111110000111111",
        "1111110000111111",
        "1111111111111111",
        "1111111111111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
    ),
    "5": (
        "1111111111111111",
        "1111111111111111",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111111111111000",
        "1111111111111000",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "0001111111111000",
        "0001111111111000",
    ),
    "6": (
        "0001111111111000",
        "0001111111111000",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111111111111000",
        "1111111111111000",
        "1111111111111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "0001111111111000",
        "0001111111111000",
    ),
    "7": (
        "1111111111111111",
        "1111111111111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "0000000111111000",
        "0000000111111000",
        "0000001111000000",
        "0000001111000000",
        "0001111111000000",
        "0001111110000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
        "1111110000000000",
    ),
    "8": (
        "0001111111111000",
        "0001111111111000",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "0001111111111000",
        "0001111111111000",
        "1111111111111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "0001111111111000",
        "0001111111111000",
    ),
    "9": (
        "0001111111111000",
        "0001111111111000",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "0001111111111111",
        "0001111111111111",
        "0001111111111111",
        "0000000000111111",
        "0000000000111111",
        "0000000000111111",
        "1111110000111111",
        "1111110000111111",
        "1111110000111111",
        "0001111111111000",
        "0001111111111000",
    ),
}

_KIND_TEMPLATES = {
    "Crop": (
        "1111110000111111000000000000000000000000000000000000000000011111",
        "1111110000111111000000000000000000000000000000000000000000011111",
        "1100000001100000110000000000000000000000000000000000000000000011",
        "1100000001100000110000000000000000000000000000000000000000000011",
        "1100000001100000000001100011110000111111000001111111000000000011",
        "1100000001100000000001101111110001111111110001111111110000000011",
        "1100000001100000000001101100000001100000110001100000110000000011",
        "1100000001100000000001110000000001100000110001100000110000000011",
        "1100000001100000000001110000000001100000110001100000110000000011",
        "1100000001100000000001100000000001100000110001100000110000000011",
        "1100000001100000000001100000000001100000110001100000110000000011",
        "1100000001100000000001100000000001100000110001100000110000000011",
        "1100000001100000110001100000000001100000110001100000110000000011",
        "1100000001100000110001100000000001100000110001100000110000000011",
        "1111110000111111000001100000000000111111000001111111000000011111",
        "1111110000111111000001100000000000111111000001111111000000011111",
    ),
    "Recipe": (
        "111111000111111100000000000000000000000000000011000000000000000000000000000000011111",
        "111111000111111100000000000000000000000000000011000000000000000000000000000000011111",
        "110000000110000011000000000000000000000000000000000000000000000000000000000000000011",
        "110000000110000011000000000000000000000000000000000000000000000000000000000000000011",
        "110000000110000011000011111100000011111100000011000000011111110000001111110000000011",
        "110000000110000011000111111111000111111111000011000000011111111100011111111100000011",
        "110000000110000011000110000011000110000011000011000000011000001100011000001100000011",
        "110000000111111100000110000011000110000000000011000000011000001100011000001100000011",
        "110000000111111100000110000011000110000000000011000000011000001100011000001100000011",
        "110000000110110000000111111111000110000000000011000000011000001100011111111100000011",
        "110000000110110000000111111111000110000000000011000000011000001100011111111100000011",
        "110000000110001100000110000000000110000000000011000000011000001100011000000000000011",
        "110000000110001111000110000011000110000011000011000000011000001100011000001100000011",
        "110000000110000011000110000011000110000011000011000000011000001100011000001100000011",
        "111111000110000011000011111100000011111100000011000000011111110000001111110000011111",
        "111111000110000011000011111100000011111100000011000000011111110000001111110000011111",
    ),
    "Mining node": (
        "11111100011000000001100000110000000000000000001100000000000000000000000000000000000000000000000000000000000000000000001100000000000000011111",
        "11111100011000000001100000110000000000000000001100000000000000000000000000000000000000000000000000000000000000000000001100000000000000011111",
        "11000000011000000001100000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001100000000000000000011",
        "11000000011000000001100000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001100000000000000000011",
        "11000000011100000111100000110000011111110000001100000001111111000000111111110000000001111111000000001111110000001111111100001111110000000011",
        "11000000011111001111100000110000011111111100001100000001111111110001111111110000000001111111110000011111111100011111111100011111111100000011",
        "11000000011011001101100000110000011000001100001100000001100000110001100000110000000001100000110000011000001100011000001100011000001100000011",
        "11000000011000110001100000110000011000001100001100000001100000110001100000110000000001100000110000011000001100011000001100011000001100000011",
        "11000000011000110001100000110000011000001100001100000001100000110001100000110000000001100000110000011000001100011000001100011000001100000011",
        "11000000011000000001100000110000011000001100001100000001100000110001100000110000000001100000110000011000001100011000001100011111111100000011",
        "11000000011000000001100000110000011000001100001100000001100000110001100000110000000001100000110000011000001100011000001100011111111100000011",
        "11000000011000000001100000110000011000001100001100000001100000110001100000110000000001100000110000011000001100011000001100011000000000000011",
        "11000000011000000001100000110000011000001100001100000001100000110001100000110000000001100000110000011000001100011000001100011000001100000011",
        "11000000011000000001100000110000011000001100001100000001100000110000111111110000000001100000110000011000001100011000001100011000001100000011",
        "11111100011000000001100000110000011000001100001100000001100000110000000000110000000001100000110000001111110000001111111100001111110000011111",
        "11111100011000000001100000110000011000001100001100000001100000110000000000110000000001100000110000001111110000001111111100001111110000011111",
    ),
    "Tool": (
        "111111000111111111000000000000000000000000000011000000011111",
        "111111000111111111000000000000000000000000000011000000011111",
        "110000000000110000000000000000000000000000000011000000000011",
        "110000000000110000000000000000000000000000000011000000000011",
        "110000000000110000000011111100000011111100000011000000000011",
        "110000000000110000000111111111000111111111000011000000000011",
        "110000000000110000000110000011000110000011000011000000000011",
        "110000000000110000000110000011000110000011000011000000000011",
        "110000000000110000000110000011000110000011000011000000000011",
        "110000000000110000000110000011000110000011000011000000000011",
        "110000000000110000000110000011000110000011000011000000000011",
        "110000000000110000000110000011000110000011000011000000000011",
        "110000000000110000000110000011000110000011000011000000000011",
        "110000000000110000000110000011000110000011000011000000000011",
        "111111000000110000000011111100000011111100000000110000011111",
        "111111000000110000000011111100000011111100000000110000011111",
    ),
    "Gather": (
        "11111100001111110000000000000000000000000000011000000000000000000000000000000000011111",
        "11111100001111110000000000000000000000000000011000000000000000000000000000000000011111",
        "11000000011000001100000000000000001100000000011000000000000000000000000000000000000011",
        "11000000011000001100000000000000001100000000011000000000000000000000000000000000000011",
        "11000000011000000000001111110000011111110000011111110000001111110000011000111100000011",
        "11000000011000000000011111111100011111110000011111111100011111111100011011111100000011",
        "11000000011000000000011000001100001100000000011000001100011000001100011011000000000011",
        "11000000011000111100000000001100001100000000011000001100011000001100011100000000000011",
        "11000000011000111100000000001100001100000000011000001100011000001100011100000000000011",
        "11000000011000001100001111111100001100000000011000001100011111111100011000000000000011",
        "11000000011000001100001111111100001100000000011000001100011111111100011000000000000011",
        "11000000011000001100011000001100001100000000011000001100011000000000011000000000000011",
        "11000000011000001100011000001100001100000000011000001100011000001100011000000000000011",
        "11000000011000001100011000001100001100000000011000001100011000001100011000000000000011",
        "11111100001111111100001111111100000011110000011000001100001111110000011000000000011111",
        "11111100001111111100001111111100000011110000011000001100001111110000011000000000011111",
    ),
    "Tackle": (
        "111111000111111111000000000000000000000000000110000000000000110000000000000000011111",
        "111111000111111111000000000000000000000000000110000000000000110000000000000000011111",
        "110000000000110000000000000000000000000000000110000000000000110000000000000000000011",
        "110000000000110000000000000000000000000000000110000000000000110000000000000000000011",
        "110000000000110000000011111100000011111100000110000011000000110000001111110000000011",
        "110000000000110000000111111111000111111111000110001111000000110000011111111100000011",
        "110000000000110000000110000011000110000011000110001100000000110000011000001100000011",
        "110000000000110000000000000011000110000000000110110000000000110000011000001100000011",
        "110000000000110000000000000011000110000000000110110000000000110000011000001100000011",
        "110000000000110000000011111111000110000000000111000000000000110000011111111100000011",
        "110000000000110000000011111111000110000000000111000000000000110000011111111100000011",
        "110000000000110000000110000011000110000000000110110000000000110000011000000000000011",
        "110000000000110000000110000011000110000011000110111100000000110000011000001100000011",
        "110000000000110000000110000011000110000011000110001100000000110000011000001100000011",
        "111111000000110000000011111111000011111100000110000011000000001100001111110000011111",
        "111111000000110000000011111111000011111100000110000011000000001100001111110000011111",
    ),
    "Rod": (
        "11111100011111110000000000000000000000001100011111",
        "11111100011111110000000000000000000000001100011111",
        "11000000011000001100000000000000000000001100000011",
        "11000000011000001100000000000000000000001100000011",
        "11000000011000001100001111110000001111111100000011",
        "11000000011000001100011111111100011111111100000011",
        "11000000011000001100011000001100011000001100000011",
        "11000000011111110000011000001100011000001100000011",
        "11000000011111110000011000001100011000001100000011",
        "11000000011011000000011000001100011000001100000011",
        "11000000011011000000011000001100011000001100000011",
        "11000000011000110000011000001100011000001100000011",
        "11000000011000111100011000001100011000001100000011",
        "11000000011000001100011000001100011000001100000011",
        "11111100011000001100001111110000001111111100011111",
        "11111100011000001100001111110000001111111100011111",
    ),
    "Disassemble": (
        "11111100011111110000001100000000000000000000000000000000000000000000000000000000000000000000000000000000000110000000000011000000000000000000011111",
        "11111100011111110000001100000000000000000000000000000000000000000000000000000000000000000000000000000000000110000000000011000000000000000000011111",
        "11000000011000001100000000000000000000000000000000000000000000000000000000000000000000000000000000000000000110000000000011000000000000000000000011",
        "11000000011000001100000000000000000000000000000000000000000000000000000000000000000000000000000000000000000110000000000011000000000000000000000011",
        "11000000011000001100001100000000111111000000111111000000111111000000111111000000111111000001111100111000000111111100000011000000001111110000000011",
        "11000000011000001100001100000001111111110001111111110001111111110001111111110001111111110001111111111110000111111111000011000000011111111100000011",
        "11000000011000001100001100000001100000110001100000110001100000110001100000110001100000110001100011000110000110000011000011000000011000001100000011",
        "11000000011000001100001100000001100000000000000000110001100000000001100000000001100000110001100011000110000110000011000011000000011000001100000011",
        "11000000011000001100001100000001100000000000000000110001100000000001100000000001100000110001100011000110000110000011000011000000011000001100000011",
        "11000000011000001100001100000000111111000000111111110000111111000000111111000001111111110001100011000110000110000011000011000000011111111100000011",
        "11000000011000001100001100000000111111000000111111110000111111000000111111000001111111110001100011000110000110000011000011000000011111111100000011",
        "11000000011000001100001100000000000000110001100000110000000000110000000000110001100000000001100011000110000110000011000011000000011000000000000011",
        "11000000011000001100001100000001100000110001100000110001100000110001100000110001100000110001100011000110000110000011000011000000011000001100000011",
        "11000000011000001100001100000001100000110001100000110001100000110001100000110001100000110001100000000110000110000011000011000000011000001100000011",
        "11111100011111110000001100000000111111000000111111110000111111000000111111000000111111000001100000000110000111111100000000110000001111110000011111",
        "11111100011111110000001100000000111111000000111111110000111111000000111111000000111111000001100000000110000111111100000000110000001111110000011111",
    ),
    "Medicine": (
        "111111000110000000011000000000000000000000001100001100000000000000000000110000000000000000000000000000011111",
        "111111000110000000011000000000000000000000001100001100000000000000000000110000000000000000000000000000011111",
        "110000000110000000011000000000000000000000001100000000000000000000000000000000000000000000000000000000000011",
        "110000000110000000011000000000000000000000001100000000000000000000000000000000000000000000000000000000000011",
        "110000000111000001111000001111110000001111111100001100000000111111000000110000011111110000001111110000000011",
        "110000000111110011111000011111111100011111111100001100000001111111110000110000011111111100011111111100000011",
        "110000000110110011011000011000001100011000001100001100000001100000110000110000011000001100011000001100000011",
        "110000000110001100011000011000001100011000001100001100000001100000000000110000011000001100011000001100000011",
        "110000000110001100011000011000001100011000001100001100000001100000000000110000011000001100011000001100000011",
        "110000000110000000011000011111111100011000001100001100000001100000000000110000011000001100011111111100000011",
        "110000000110000000011000011111111100011000001100001100000001100000000000110000011000001100011111111100000011",
        "110000000110000000011000011000000000011000001100001100000001100000000000110000011000001100011000000000000011",
        "110000000110000000011000011000001100011000001100001100000001100000110000110000011000001100011000001100000011",
        "110000000110000000011000011000001100011000001100001100000001100000110000110000011000001100011000001100000011",
        "111111000110000000011000001111110000001111111100001100000000111111000000110000011000001100001111110000011111",
        "111111000110000000011000001111110000001111111100001100000000111111000000110000011000001100001111110000011111",
    ),
}


def read_open_skill() -> dict | None:
    """Capture the game window and read the open skill detail panel."""
    handle, name = tempfile.mkstemp(prefix="grabber-skill-", suffix=".png")
    shot = Path(name)
    try:
        os.close(handle)
    except OSError:
        pass
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", _CAPTURE_SCRIPT],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "GRAB_OUT": str(shot)},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=6,
            check=False,
        )
        if completed.returncode != 0 or not shot.is_file():
            return None
        with Image.open(shot) as image:
            return read_skill_image(image.convert("RGB"))
    except subprocess.TimeoutExpired:
        return None
    finally:
        shot.unlink(missing_ok=True)


def read_skill_image(image: Image.Image) -> dict | None:
    """Read general info or visible unlocks from a skills-panel picture."""
    panel = _skill_panel_box(image)
    if panel is None:
        return None
    lines = _ocr_crop(image.crop(panel), "grabber-skill-panel-", 2) or []
    skill = _skill_name(lines)
    if not skill:
        return None
    unlocks = _read_unlocks(image, panel)
    if unlocks:
        return {
            "skill": skill,
            "category": _skill_category(image, panel, lines),
            "view": "unlocks",
            "unlocks": unlocks,
            "info": {},
            "general_info": "",
        }
    if not _looks_like_general_info(lines):
        return None
    info = _parse_general_info(lines)
    buffs = _ocr_passive_card(image, panel, left=True)
    effects = _ocr_passive_card(image, panel, left=False)
    if len(buffs) > len(info["passive_buffs"]):
        info["passive_buffs"] = buffs
    if len(effects) > len(info["passive_effects"]):
        info["passive_effects"] = effects
    return {
        "skill": skill,
        "category": _skill_category(image, panel, lines),
        "view": "general",
        "unlocks": [],
        "info": info,
        "general_info": _general_info_text(skill, info),
    }


def _skill_panel_box(image: Image.Image) -> tuple[int, int, int, int] | None:
    width, height = image.size
    left = int(width * 0.12)
    top = int(height * 0.08)
    right = int(width * 0.92)
    bottom = int(height * 0.92)
    if right - left < 400 or bottom - top < 300:
        return None
    return (left, top, right, bottom)


def _skill_name(lines: list[str]) -> str:
    cleaned = [" ".join(line.split()) for line in lines if line and line.strip()]
    for index, line in enumerate(cleaned):
        if _LEVEL.match(line) and index > 0:
            name = _clean_skill_text(cleaned[index - 1])
            if _SKILL_NAME.match(name) and name.casefold() not in _SKIP_INFO:
                return _canonical_skill_name(name)
    for line in cleaned:
        name = _clean_skill_text(line)
        if name.casefold().endswith(" farming") or name.casefold().endswith(" smithing"):
            return _canonical_skill_name(name)
    return ""


def _canonical_skill_name(name: str) -> str:
    words = []
    for word in " ".join((name or "").split()).split():
        if any(char.isupper() for char in word[1:]):
            words.append(word[:1].upper() + word[1:].lower())
        else:
            words.append(word)
    return " ".join(words)


def _skill_category(image: Image.Image, panel: tuple[int, int, int, int], lines: list[str]) -> str:
    return _selected_skill_category(image, panel)


def _selected_skill_category(image: Image.Image, panel: tuple[int, int, int, int]) -> str:
    pixels = image.load()
    left, top, _right, bottom = panel
    search_left = max(0, left - 40)
    search_right = min(image.size[0], left + 280)
    rows = []
    for y in range(top + 80, min(bottom, top + 700)):
        bright = 0
        total = 0
        for x in range(search_left, search_right):
            red, green, blue = pixels[x, y]
            value = (red + green + blue) // 3
            if value >= 190:
                bright += 1
                total += value
        if bright >= 8:
            rows.append((y, total / bright))
    if not rows:
        return ""
    clusters = []
    start = prev = rows[0][0]
    score = rows[0][1]
    count = 1
    for y, brightness in rows[1:]:
        if y - prev <= 3:
            prev = y
            score += brightness
            count += 1
            continue
        clusters.append((start, prev, score / count))
        start = prev = y
        score = brightness
        count = 1
    clusters.append((start, prev, score / count))
    clusters = [cluster for cluster in clusters if 10 <= cluster[1] - cluster[0] <= 36]
    if not clusters:
        return ""
    best = max(clusters, key=lambda cluster: cluster[2])
    crop = image.crop(
        (
            search_left,
            max(panel[1], best[0] - 8),
            search_right,
            min(panel[3], best[1] + 10),
        )
    )
    for line in _ocr_crop(crop, "grabber-skill-category-", 3) or []:
        matched = _match_skill_category(line, loose=True)
        if matched:
            return matched
    return ""


def _match_skill_category(text: str, loose: bool = False) -> str:
    key = " ".join((text or "").split()).casefold()
    if not key or key in {"skills", "all skills", "back to skills"}:
        return ""
    if key in _SKILL_CATEGORIES:
        return _SKILL_CATEGORIES[key]
    matches = []
    for alias, label in _SKILL_CATEGORIES.items():
        if alias in key or (loose and len(key) >= 4 and alias.endswith(key)):
            if label not in matches:
                matches.append(label)
    if len(matches) == 1:
        return matches[0]
    if not loose:
        return ""
    compact = key.replace(" ", "")
    best = ""
    best_dist = 99
    second = 99
    seen = set()
    for alias, label in _SKILL_CATEGORIES.items():
        if label in seen:
            continue
        seen.add(label)
        dist = _edit_distance(compact, alias.replace(" ", ""))
        if dist < best_dist:
            second = best_dist
            best_dist = dist
            best = label
        elif dist < second:
            second = dist
    if best_dist <= 2 and best_dist < second:
        return best
    return ""


def _looks_like_general_info(lines: list[str]) -> bool:
    folded = {" ".join(line.split()).casefold() for line in lines}
    return "dominion" in folded or "passive buffs" in folded or "skill station" in folded


def _parse_general_info(lines: list[str]) -> dict:
    cleaned = [" ".join(line.split()) for line in lines if line and line.strip()]
    info = {
        "dominion": "",
        "tools": "",
        "station": "",
        "nodes": "",
        "passive_buffs": "",
        "passive_effects": "",
    }
    index = 0
    while index < len(cleaned):
        key = cleaned[index].casefold().rstrip(":")
        field = _INFO_LABELS.get(key)
        if field and index + 1 < len(cleaned):
            value = cleaned[index + 1]
            if value.casefold() not in _INFO_LABELS and value.casefold() not in _SKIP_INFO:
                info[field] = _clean_skill_text(value)
                index += 2
                continue
        index += 1
    info["passive_buffs"], info["passive_effects"] = _passive_lines(cleaned)
    return info


def _passive_lines(lines: list[str]) -> tuple[str, str]:
    buffs = []
    effects = []
    section = ""
    for line in lines:
        folded = line.casefold()
        if folded == "passive buffs":
            section = "buffs"
            continue
        if folded == "passive effects":
            section = "effects"
            continue
        if folded.startswith("next milestone") or folded.startswith("view all") or folded in _INFO_LABELS:
            section = ""
            if folded.startswith("view all"):
                break
            continue
        if line.lstrip().startswith(("•", "-")):
            text = line.lstrip("•- ").strip()
            if not text or text.casefold() in _SKIP_INFO or text.casefold() in {"level", "system", "all"}:
                continue
            if section == "buffs" or text.casefold().startswith(("increases ", "skill ", "higher levels")):
                buffs.append(text)
            else:
                effects.append(text)
            continue
        text = line.strip()
        if not text or not (buffs or effects):
            continue
        if section == "buffs" and buffs:
            buffs[-1] = f"{buffs[-1]} {text}"
        elif effects:
            effects[-1] = f"{effects[-1]} {text}"
        elif buffs:
            buffs[-1] = f"{buffs[-1]} {text}"
    return "\n".join(buffs), "\n".join(effects)


def _general_info_text(skill: str, info: dict) -> str:
    lines = [skill]
    labels = (
        ("Dominion", info.get("dominion")),
        ("Tools", info.get("tools")),
        ("Skill Station", info.get("station")),
        ("Nodes", info.get("nodes")),
    )
    for label, value in labels:
        if value:
            lines.append(f"{label}: {value}")
    if info.get("passive_buffs"):
        lines.append("Passive Buffs")
        lines.append(info["passive_buffs"])
    if info.get("passive_effects"):
        lines.append("Passive Effects")
        lines.append(info["passive_effects"])
    return "\n".join(lines)


def _read_unlocks(image: Image.Image, panel: tuple[int, int, int, int]) -> list[dict]:
    unlocks = []
    seen = set()
    badges = _level_badges(image, panel)
    bands = _kind_bands(image, panel)
    rows = []
    if badges:
        for index, badge in enumerate(badges):
            if index == len(badges) - 1 and (
                badge[3] - badge[1] < 10 or badge[3] > panel[3] - 40
            ):
                continue
            level = _badge_level(image, badge)
            if not isinstance(level, int) or level < 1:
                continue
            rows.append((badge, level, _kind_band_for_row(bands, badge[1], badge[3])))
    if not rows:
        typical = sorted(band[3] - band[1] for band in bands)[len(bands) // 2] if bands else 0
        for index, band in enumerate(bands):
            if index == len(bands) - 1 and typical and band[3] - band[1] < typical:
                continue
            if index == len(bands) - 1 and band[3] > panel[3] - 90:
                continue
            rows.append((None, None, band))
    for badge, level, band in rows:
        name_starts = []
        if badge is not None:
            _left, top, right, bottom = badge
            name_starts = [right + 16, right + 32, right + 48, right + 64, right + 80]
            name_top = max(panel[1], top - 24)
            name_bottom = min(panel[3], bottom + 8)
            desc_top = min(panel[3] - 8, bottom - 2)
            desc_bottom = min(panel[3], bottom + 58)
        elif band is not None:
            name_top = max(panel[1], band[1] - 20)
            name_bottom = min(panel[3], band[3] + 8)
            detected = _unlock_name_left(image, panel, name_top, name_bottom, band[0] - 24)
            name_starts = []
            for start in (
                panel[0] + 480,
                panel[0] + 500,
                detected,
                detected - 16 if detected else 0,
                detected + 16 if detected else 0,
            ):
                if start and start not in name_starts:
                    name_starts.append(start)
            desc_top = min(panel[3] - 8, band[3] + 2)
            desc_bottom = min(panel[3], band[3] + 64)
        else:
            continue
        item = ""
        name_left = name_starts[0]
        name_right = panel[2] - 280
        if band is not None:
            name_right = min(name_right, band[0] - 16)
        for candidate_left in name_starts:
            name_box = (
                candidate_left,
                name_top,
                min(name_right, candidate_left + 920),
                name_bottom,
            )
            lines = _ocr_unlock_lines(image.crop(name_box))
            found_name = _unlock_item_name(lines)
            if not found_name:
                narrow = (
                    candidate_left,
                    name_top,
                    min(name_right, candidate_left + 480),
                    name_bottom,
                )
                lines = _ocr_unlock_lines(image.crop(narrow))
                found_name = _unlock_item_name(lines)
            if not found_name:
                wider = (
                    candidate_left,
                    max(panel[1], name_top - 8),
                    min(name_right, candidate_left + 920),
                    min(panel[3], name_bottom + 20),
                )
                lines = _ocr_unlock_lines(image.crop(wider))
                found_name = _unlock_item_name(lines)
            if found_name and not item:
                item = found_name
                name_left = candidate_left
            elif found_name and len(found_name) > len(item) and (
                found_name.casefold().startswith(item.casefold())
                or found_name.casefold().endswith(item.casefold())
            ):
                item = found_name
                name_left = candidate_left
        if not item or item.casefold() in seen:
            continue
        seen.add(item.casefold())
        desc_right = panel[2] - 200
        if band is not None:
            desc_right = min(desc_right, band[0] - 12)
        desc_box = (
            name_left,
            desc_top,
            max(name_left + 80, desc_right),
            desc_bottom,
        )
        desc_lines = _ocr_unlock_lines(image.crop(desc_box))
        unlocks.append(
            {
                "item": item,
                "level": level,
                "kind": _read_kind(image, band),
                "description": _snap_unlock_description(item, _unlock_description(desc_lines, item)),
            }
        )
    return unlocks


def _level_badges(image: Image.Image, panel: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
    pixels = image.load()
    left, top, right, bottom = panel
    search_left = left + int((right - left) * 0.16)
    search_right = left + int((right - left) * 0.38)
    rows = []
    for y in range(top + 480, bottom - 20):
        xs = [x for x in range(search_left, search_right) if _badge_ink(*pixels[x, y])]
        if len(xs) < 8:
            continue
        run_left = run_right = xs[0]
        found = None
        for x in xs[1:]:
            if x - run_right <= 40:
                run_right = x
                continue
            if 40 <= run_right - run_left + 1 <= 110:
                found = (run_left, run_right)
                break
            run_left = run_right = x
        if found is None and 40 <= run_right - run_left + 1 <= 110:
            found = (run_left, run_right)
        if found is None and xs and 40 <= xs[-1] - xs[0] + 1 <= 110:
            found = (xs[0], xs[-1])
        if found:
            rows.append((y, found[0], found[1]))
    boxes = []
    if not rows:
        return boxes
    start = prev = rows[0]
    box_left, box_right = rows[0][1], rows[0][2]
    for y, row_left, row_right in rows[1:]:
        if y - prev[0] <= 6 and abs(row_left - box_left) <= 16:
            box_left = min(box_left, row_left)
            box_right = max(box_right, row_right)
            prev = (y, row_left, row_right)
            continue
        if 10 <= prev[0] - start[0] <= 28 and 40 <= box_right - box_left <= 110:
            boxes.append((box_left, start[0], box_right + 1, prev[0] + 1))
        start = prev = (y, row_left, row_right)
        box_left, box_right = row_left, row_right
    if 10 <= prev[0] - start[0] <= 28 and 40 <= box_right - box_left <= 110:
        boxes.append((box_left, start[0], box_right + 1, prev[0] + 1))
    return boxes


def _badge_level(image: Image.Image, box: tuple[int, int, int, int]) -> int | None:
    left, top, right, bottom = box
    glyphs = _badge_glyphs(image, (left - 2, top - 2, right + 6, bottom + 2))
    if len(glyphs) < 3:
        return None
    digits = []
    for glyph in glyphs[2:]:
        label = _classify_digit(glyph)
        if not label:
            return None
        digits.append(label)
    if not digits:
        return None
    return int("".join(digits))


def _badge_glyphs(image: Image.Image, box: tuple[int, int, int, int]) -> list[Image.Image]:
    crop = image.crop(box)
    pixels = crop.load()
    seen: set[tuple[int, int]] = set()
    found: list[tuple[int, Image.Image]] = []
    for y in range(crop.size[1]):
        for x in range(crop.size[0]):
            if (x, y) in seen or not _badge_ink(*pixels[x, y]):
                continue
            stack = [(x, y)]
            seen.add((x, y))
            blob = []
            while stack:
                cx, cy = stack.pop()
                blob.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if (nx, ny) in seen or not (0 <= nx < crop.size[0] and 0 <= ny < crop.size[1]):
                        continue
                    if _badge_ink(*pixels[nx, ny]):
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if len(blob) < 6:
                continue
            glyph_left = min(point[0] for point in blob)
            glyph_top = min(point[1] for point in blob)
            glyph_right = max(point[0] for point in blob) + 1
            glyph_bottom = max(point[1] for point in blob) + 1
            if glyph_bottom - glyph_top < 10:
                continue
            found.append((glyph_left, crop.crop((glyph_left, glyph_top, glyph_right, glyph_bottom))))
    found.sort(key=lambda item: item[0])
    return [glyph for _x, glyph in found]


def _classify_digit(glyph: Image.Image) -> str:
    bits = _glyph_bits(glyph)
    best = ""
    best_score = 999
    for label, template in _DIGIT_TEMPLATES.items():
        score = sum(a != b for row_a, row_b in zip(bits, template) for a, b in zip(row_a, row_b))
        if score < best_score:
            best_score = score
            best = label
    if best_score > 85:
        return ""
    if best == "0" and any(row.count("1") <= 11 for row in bits[7:12]):
        return "8"
    return best


def _glyph_bits(glyph: Image.Image) -> tuple[str, ...]:
    gray = Image.new("L", glyph.size, 0)
    src = glyph.convert("RGB").load()
    dst = gray.load()
    for y in range(glyph.size[1]):
        for x in range(glyph.size[0]):
            if _badge_ink(*src[x, y]):
                dst[x, y] = 255
    scaled = gray.resize((16, 20), Image.Resampling.NEAREST)
    pixels = scaled.load()
    return tuple("".join("1" if pixels[x, y] else "0" for x in range(16)) for y in range(20))


def _badge_ink(red: int, green: int, blue: int) -> bool:
    if red >= 210 and green >= 170 and blue <= 100 and red > green and green > blue + 80:
        return True
    return 96 <= red <= 120 and abs(red - green) <= 8 and abs(green - blue) <= 8


def _unlock_name_left(
    image: Image.Image,
    panel: tuple[int, int, int, int],
    top: int,
    bottom: int,
    right_limit: int,
) -> int:
    pixels = image.load()
    left = panel[0] + 400
    right = min(panel[2] - 280, max(left + 40, right_limit))
    for x in range(left, right):
        for y in range(top, bottom):
            red, green, blue = pixels[x, y]
            if red > 200 and green > 200 and blue > 180:
                return max(left, x - 8)
    return 0


def _ocr_unlock_lines(crop: Image.Image) -> list[str]:
    lines = _ocr_crop(crop, "grabber-skill-unlock-", 3) or []
    if lines:
        return lines
    gray = crop.convert("L").point(lambda pixel: 255 if pixel > 140 else 0)
    return _ocr_crop(gray.convert("RGB"), "grabber-skill-unlock-", 4) or []


def _unlock_item_name(lines: list[str]) -> str:
    best = ""
    for line in lines:
        if "." in (line or "") or "," in (line or ""):
            continue
        name = _clean_skill_text(line)
        if name[:1].islower():
            name = name[0].upper() + name[1:]
            name = _clean_skill_text(name)
        if name.startswith("LlJ"):
            name = "W" + name[3:]
            name = _clean_skill_text(name)
        name = re.sub(r"\s*\(?required skill level:\s*\d+\)?\s*$", "", name, flags=re.IGNORECASE).strip()
        if not name or name.casefold() in _SKIP_INFO:
            continue
        if name.casefold().startswith("required skill"):
            continue
        if "discover recipe" in name.casefold() or "through capture" in name.casefold():
            continue
        words = name.split()
        if len(name) < 4 or len(name) > 72 or "." in name or len(words) > 8:
            continue
        if any(len(word) == 1 and word != "&" for word in words):
            continue
        folded = name.casefold()
        if name.isdigit() or re.fullmatch(r"(?:lv\.?|level)\s*\d*", folded):
            continue
        snapped_site = _snap_dig_site(name)
        if snapped_site:
            name = snapped_site
        elif "explorer" in folded or folded.startswith("equip") or folded.startswith("ip "):
            continue
        elif not name[0].isupper():
            continue
        elif _UNLOCK_NAME.match(name):
            name = _snap_unlock_name(name)
            if name not in _DISASSEMBLY_NAMES and any(
                word.casefold().strip(".,") in _DESCRIPTION_WORDS for word in name.split()
            ):
                continue
        else:
            continue
        if len(name) > len(best):
            best = name
    return best


def _snap_dig_site(name: str) -> str:
    folded = " ".join((name or "").casefold().replace("ulg", "dig").replace("0ig", "dig").split())
    if "site" not in folded and "dig" not in folded and "tier" not in folded:
        return ""
    match = re.search(r"([1-9])\D{0,10}site", folded)
    if not match:
        return ""
    return f"Tier {match.group(1)} Dig Site"


_COOKING_NAMES = (
    "Baked Potato", "Balm Mushroom Skewer", "Boiled Egg", "Carrot Skewer",
    "Double Carrot Skewer", "Double Parsnip Skewer", "Double Radish Skewer",
    "Egg on Toast", "Grilled Cheese Sandwich", "Mixed Mushroom Skewer",
    "Mixed Root Skewer", "Mushroom Skewer", "Parsnip Skewer", "Radish Skewer",
    "Berry Juice", "Fresh Pasta", "Master Carrot Skewer", "Omelet",
    "Angry Drink", "Delighted Drink", "Master Radish Skewer", "Master Parsnip Skewer",
    "Pancakes", "Cheese", "Master Mushroom Skewer", "Master Mixed Mushroom Skewer",
    "Moomoo Cheese", "Mushroom Soup", "Master Balm Mushroom Skewer",
    "Tinfoil Dinner", "Master Mixed Root Skewer",
)


def _snap_unlock_name(name: str) -> str:
    words = []
    for word in name.split():
        words.append(_snap_food_word(word))
    name = " ".join(words)
    snapped = _snap_cooking_name(name)
    if snapped != name:
        return snapped
    snapped = _snap_known_name(name, _BERRY_NAMES, " berry")
    if snapped != name:
        return snapped
    snapped = _snap_known_name(name, _SMELTING_NAMES, "")
    if snapped != name or name in _SMELTING_NAMES:
        return snapped
    snapped = _snap_known_name(name, _DISASSEMBLY_NAMES, "")
    if snapped != name:
        return snapped
    snapped = _snap_known_name(name, _POKEBALL_NAMES, " ball")
    if snapped != name:
        return snapped
    aux = {
        "Power": "Aux Power",
        "Guard": "Aux Guard",
        "Evasion": "Aux Evasion",
        "Powerguard": "Aux Powerguard",
    }
    if name in aux:
        return aux[name]
    return _snap_known_name(name, _CARPENTRY_NAMES, "")


def _snap_cooking_name(name: str) -> str:
    compact = name.casefold().replace(" ", "")
    best = name
    best_dist = 99
    second = 99
    for candidate in _COOKING_NAMES:
        dist = _edit_distance(compact, candidate.casefold().replace(" ", ""))
        if dist < best_dist:
            second = best_dist
            best_dist = dist
            best = candidate
        elif dist < second:
            second = dist
    if best_dist <= 3 and best_dist < second:
        return best
    return name


def _snap_food_word(word: str) -> str:
    folded = word.casefold().strip(".,")
    for target in ("skewer", "sandwich"):
        if folded == target:
            return word
        if folded.startswith(target[:2]) and _edit_distance(folded, target) <= 2:
            return target[:1].upper() + target[1:]
    return word


def _snap_berry_name(name: str) -> str:
    return _snap_known_name(name, _BERRY_NAMES, " berry")


def _snap_known_name(name: str, known: tuple[str, ...], suffix: str) -> str:
    if suffix and not name.casefold().endswith(suffix):
        return name
    compact = name.casefold().replace(" ", "")
    best = name
    best_dist = 99
    second = 99
    for candidate in known:
        dist = _edit_distance(compact, candidate.casefold().replace(" ", ""))
        if dist < best_dist:
            second = best_dist
            best_dist = dist
            best = candidate
        elif dist < second:
            second = dist
    if best_dist <= 2 and best_dist < second:
        return best
    return name


def _edit_distance(left: str, right: str) -> int:
    if left == right:
        return 0
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, start=1):
        current = [i]
        for j, right_char in enumerate(right, start=1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (left_char != right_char),
                )
            )
        previous = current
    return previous[-1]


def _unlock_description(lines: list[str], item: str) -> str:
    body = []
    for line in lines:
        text = " ".join(line.split())
        if not text or text.casefold() == item.casefold():
            continue
        folded = text.casefold()
        if folded.startswith("[") or "level met" in folded or "level needed" in folded or "no level gate" in folded:
            continue
        cleaned = _clean_unlock_description(text)
        if not _usable_unlock_description(cleaned) and not _usable_unlock_description(text):
            continue
        if body and len(text) >= 8:
            body.append(text)
            continue
        if len(text) >= 18:
            body.append(text)
    cleaned = _clean_unlock_description(" ".join(body))
    return cleaned if _usable_unlock_description(cleaned) else ""


def _clean_unlock_description(text: str) -> str:
    cleaned = " ".join((text or "").split())
    cleaned = cleaned.replace("liqui ds", "liquids").replace("staring", "storing")
    cleaned = cleaned.replace("used far storing", "used for storing")
    cleaned = cleaned.replace("lags uial", "glass vial").replace("uial", "vial")
    cleaned = cleaned.replace("Iran Nails", "Iron Nails").replace("Iran Bar", "Iron Bar")
    cleaned = cleaned.replace("Mi thril", "Mithril")
    cleaned = cleaned.replace(" of a Birch ", " of an Birch ")
    cleaned = cleaned.replace(" of a Juniper ", " of an Juniper ")
    cleaned = cleaned.replace(" of a Rowan ", " of an Rowan ")
    cleaned = cleaned.replace("Rawan", "Rowan")
    if cleaned[:1] in {"G", "g"} and cleaned[1:].casefold().startswith(" sturdy "):
        cleaned = "A" + cleaned[1:]
    if cleaned[:1].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    starters = ("set of ", "sturdy ", "small ")
    if cleaned.casefold().startswith(starters):
        cleaned = "A " + cleaned[0].lower() + cleaned[1:]
    return cleaned


def _usable_unlock_description(text: str) -> bool:
    cleaned = " ".join((text or "").split())
    if len(cleaned) < 16:
        return False
    letters = sum(char.isalpha() for char in cleaned)
    if letters < 12 or letters < len(cleaned) * 0.55:
        return False
    words = [word.strip(".,;:'\"") for word in cleaned.split() if word.strip(".,;:'\"")]
    if len(words) < 3:
        return False
    common = {"a", "an", "of", "to", "in", "on", "or", "it", "is", "at", "by", "as"}
    short = sum(1 for word in words if len(word) <= 2 and word.casefold() not in common)
    if short >= 3:
        return False
    vowels = sum(char.casefold() in "aeiou" for char in cleaned)
    return vowels >= 3


def _snap_unlock_description(item: str, description: str) -> str:
    if item.endswith(" Dig Site"):
        folded = description.casefold()
        if "kit" in folded and ("explorer" in folded or "equip" in folded):
            return "Equip an Explorer's Kit"
    known = _CARPENTRY_DESCRIPTIONS.get(item, "")
    cleaned = _clean_unlock_description(description)
    if not known:
        return cleaned if _usable_unlock_description(cleaned) else ""
    if not _usable_unlock_description(cleaned):
        return known
    folded = cleaned.casefold()
    known_folded = known.casefold()
    if known_folded in folded or _edit_distance(folded, known_folded) <= 10:
        return known
    if len(cleaned) > len(known) + 12:
        return known
    return cleaned


def _ocr_passive_card(image: Image.Image, panel: tuple[int, int, int, int], left: bool) -> str:
    left_edge, top_edge, right_edge, bottom_edge = panel
    panel_width = right_edge - left_edge
    panel_height = bottom_edge - top_edge
    card_top = top_edge + int(panel_height * 0.58)
    card_bottom = top_edge + int(panel_height * 0.82)
    mid = left_edge + int(panel_width * 0.58)
    if left:
        box = (left_edge + 380, card_top, mid, card_bottom)
    else:
        box = (mid, card_top, right_edge - 40, card_bottom)
    box = (
        max(panel[0], box[0]),
        max(panel[1], box[1]),
        min(panel[2], box[2]),
        min(panel[3], box[3]),
    )
    if box[2] - box[0] < 80 or box[3] - box[1] < 40:
        return ""
    lines = _ocr_crop(image.crop(box), "grabber-skill-passive-", 3) or []
    body = []
    for line in lines:
        raw = " ".join(line.split())
        if raw.lstrip().startswith(("•", "-")):
            text = raw.lstrip("•- ").strip()
            folded = text.casefold()
            if not text or folded in _SKIP_INFO or folded.startswith("passive ") or folded == "level":
                continue
            if folded.startswith("next milestone") or folded.startswith("view all"):
                break
            body.append(text)
            continue
        text = raw.strip()
        folded = text.casefold()
        if not text or not body:
            continue
        if folded in _SKIP_INFO or folded.startswith("passive ") or folded.startswith("next milestone") or folded.startswith("view all"):
            break
        body[-1] = f"{body[-1]} {text}"
    return "\n".join(body)


def _kind_ink(red: int, green: int, blue: int) -> bool:
    gold = 140 <= red <= 210 and 120 <= green <= 185 and 50 <= blue <= 120 and red > green > blue
    dim = 90 <= red <= 140 and 75 <= green <= 125 and 35 <= blue <= 80 and red > green > blue
    return gold or dim


def _kind_bands(image: Image.Image, panel: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
    pixels = image.load()
    left, top, right, bottom = panel
    rows = []
    for y in range(top + 480, bottom - 8):
        xs = [x for x in range(right - 520, right - 16) if _kind_ink(*pixels[x, y])]
        if len(xs) >= 8:
            rows.append((y, min(xs), max(xs)))
    bands = []
    if not rows:
        return bands
    start = prev = rows[0]
    box_left, box_right = rows[0][1], rows[0][2]
    for y, row_left, row_right in rows[1:]:
        if y - prev[0] <= 3:
            box_left = min(box_left, row_left)
            box_right = max(box_right, row_right)
            prev = (y, row_left, row_right)
            continue
        if 12 <= prev[0] - start[0] <= 24 and 40 <= box_right - box_left <= 180:
            bands.append((box_left, start[0], box_right + 1, prev[0] + 1))
        start = prev = (y, row_left, row_right)
        box_left, box_right = row_left, row_right
    if 12 <= prev[0] - start[0] <= 24 and 40 <= box_right - box_left <= 180:
        bands.append((box_left, start[0], box_right + 1, prev[0] + 1))
    return bands


def _kind_band_for_row(
    bands: list[tuple[int, int, int, int]],
    top: int,
    bottom: int,
) -> tuple[int, int, int, int] | None:
    best = None
    best_gap = 999
    mid = (top + bottom) // 2
    for band in bands:
        band_mid = (band[1] + band[3]) // 2
        gap = abs(band_mid - mid)
        if gap < best_gap and gap <= 28:
            best = band
            best_gap = gap
    return best


def _kind_mask(image: Image.Image, box: tuple[int, int, int, int]) -> tuple[str, ...]:
    crop = image.crop(box)
    pixels = crop.load()
    return tuple(
        "".join("1" if _kind_ink(*pixels[x, y]) else "0" for x in range(crop.size[0]))
        for y in range(crop.size[1])
    )


def _match_kind(mask: tuple[str, ...]) -> str:
    if not mask or not mask[0]:
        return ""
    best = ""
    best_score = 9999
    second = 9999
    for label, template in _KIND_TEMPLATES.items():
        if len(mask) != len(template) or len(mask[0]) != len(template[0]):
            continue
        score = sum(a != b for row_a, row_b in zip(mask, template) for a, b in zip(row_a, row_b))
        if score < best_score:
            second = best_score
            best_score = score
            best = label
        elif score < second:
            second = score
    if best and best_score <= 16 and best_score + 40 <= second:
        return best
    return ""


def _read_kind(image: Image.Image, band: tuple[int, int, int, int] | None) -> str:
    if band is None:
        return ""
    matched = _match_kind(_kind_mask(image, band))
    if matched:
        return matched
    pad = 8
    crop = image.crop(
        (
            max(0, band[0] - pad),
            max(0, band[1] - pad),
            min(image.size[0], band[2] + pad),
            min(image.size[1], band[3] + pad),
        )
    )
    lines = _ocr_crop(crop, "grabber-skill-kind-", 4) or []
    return _unlock_kind(lines)


def _unlock_kind(lines: list[str]) -> str:
    aliases = {
        "crop": "Crop",
        "recipe": "Recipe",
        "reci pe": "Recipe",
        "reci pel": "Recipe",
        "item": "Item",
        "tool": "Tool",
        "gather": "Gather",
        "gat her": "Gather",
        "tackle": "Tackle",
        "tack le": "Tackle",
        "tack e": "Tackle",
        "rod": "Rod",
        "mining node": "Mining node",
        "mini ng node": "Mining node",
        "lini ng node": "Mining node",
        "miningnode": "Mining node",
        "dig site": "Dig site",
        "digsite": "Dig site",
        "olg site": "Dig site",
        "dig sile": "Dig site",
        "disassemble": "Disassemble",
        "dis assemble": "Disassemble",
        "oi sassemble": "Disassemble",
        "oisassemble": "Disassemble",
        "di sassemble": "Disassemble",
        "disassemb le": "Disassemble",
        "medicine": "Medicine",
        "medi cine": "Medicine",
        "medi": "Medicine",
    }
    for line in lines:
        text = " ".join(line.replace("[", " ").replace("]", " ").split())
        folded = text.casefold()
        if folded in aliases:
            return aliases[folded]
        compact = folded.replace(" ", "")
        for key, label in aliases.items():
            if compact == key.replace(" ", ""):
                return label
        if "site" in compact:
            return "Dig site"
        if "assembl" in compact:
            return "Disassemble"
        if "medic" in compact or compact.startswith("medi"):
            return "Medicine"
    return ""


def _clean_skill_text(text: str) -> str:
    cleaned = " ".join((text or "").split())
    cleaned = cleaned.replace("Rpricorn", "Apricorn").replace("rpricorn", "Apricorn")
    cleaned = cleaned.replace("R Apricorn", "Red Apricorn")
    cleaned = cleaned.replace("Broun", "Brown").replace("Loue Ball", "Love Ball").replace("Poke Ball", "Poké Ball")
    cleaned = cleaned.replace("Uhite", "White").replace("Yelloo", "Yellow").replace("Apricarn", "Apricorn")
    cleaned = cleaned.replace("In Apricorn", "Pink Apricorn").replace("Rink Apricorn", "Pink Apricorn")
    cleaned = cleaned.replace("topper Rock", "Copper Rock").replace("Ipper Rock", "Copper Rock")
    cleaned = cleaned.replace("Topper Bar", "Copper Bar").replace("topper Bar", "Copper Bar")
    cleaned = cleaned.replace("Rmethgst Rock", "Amethyst Rock").replace("Amethust Rock", "Amethyst Rock")
    cleaned = cleaned.replace("Roby Rock", "Ruby Rock").replace("RIIhu Rnr-k", "Ruby Rock")
    if cleaned.endswith(" Pickax"):
        cleaned = cleaned + "e"
    cleaned = cleaned.replace("Skeoer", "Skewer").replace("Skeoel", "Skewer").replace("Skeuer", "Skewer")
    cleaned = cleaned.replace("skeoer", "Skewer").replace("skeoel", "Skewer").replace("skeuer", "Skewer")
    cleaned = cleaned.replace("Sandoich", "Sandwich").replace("sandoich", "Sandwich")
    cleaned = cleaned.replace("BamDoo", "Bamboo").replace("uarmboo", "Bamboo")
    cleaned = cleaned.replace("RUStY Axe", "Rusty Axe").replace("E 1m Log", "Elm Log").replace("LJIUe Ball", "Dive Ball")
    cleaned = cleaned.replace("Berru", "Berry").replace("Rauav Berry", "Aguav Berry").replace("Rguau Berry", "Aguav Berry")
    cleaned = cleaned.replace("Aquav Berry", "Aguav Berry").replace("Rpicot Berry", "Apicot Berry")
    cleaned = cleaned.replace("Apricot Berry", "Apicot Berry").replace("HPIcot Berry", "Apicot Berry")
    cleaned = cleaned.replace("Asoear Berry", "Aspear Berry").replace("Rspear Berry", "Aspear Berry")
    cleaned = cleaned.replace("Chi Ian Berry", "Chilan Berry")
    cleaned = cleaned.replace("Blok Berry", "Bluk Berry").replace("Jk Berry", "Bluk Berry").replace("CUStap Berry", "Custap Berry")
    cleaned = cleaned.replace("Agapa Berry", "Payapa Berry").replace("Etaga Berry", "Petaya Berry").replace("Ooap Berry", "Rowap Berry")
    cleaned = cleaned.replace("Figg Berry", "Figy Berry").replace("Hondeu Berry", "Hondew Berry")
    cleaned = cleaned.replace("Hondeo Berry", "Hondew Berry").replace("Lapapa Berry", "Iapapa Berry")
    cleaned = cleaned.replace("lapapa Berry", "Iapapa Berry").replace("LlJacan Berry", "Wacan Berry")
    cleaned = cleaned.replace("Weoear Berry", "Wepear Berry").replace("LlJeoear Berry", "Wepear Berry")
    cleaned = cleaned.replace("Rdamantine", "Adamantine").replace("Rduanced Rod", "Advanced Rod").replace("Rdvanced Rod", "Advanced Rod")
    cleaned = cleaned.replace("Gold 6 Silver Rod", "Gold & Silver Rod").replace("Gold and Silver Rod", "Gold & Silver Rod")
    cleaned = cleaned.replace("Peoter", "Pewter").replace("peoter", "Pewter")
    cleaned = cleaned.replace("Seaueed", "Seaweed").replace("seau eed", "Seaweed")
    cleaned = cleaned.replace("Tin tan", "Tin Can").replace("Tin Tan", "Tin Can")
    cleaned = cleaned.replace("Hails", "Nails").replace("Uial", "Vial").replace("Uak Plank", "Oak Plank")
    cleaned = cleaned.replace("Rouan Plank", "Rowan Plank").replace("Ragnalia Plank", "Magnolia Plank")
    cleaned = cleaned.replace("RUX ", "Aux ").replace("AUX ", "Aux ").replace("Rux ", "Aux ")
    cleaned = cleaned.replace("Pooerguard", "Powerguard").replace("Pouer", "Power").replace("Pooer", "Power")
    cleaned = cleaned.replace("Trooel", "Trowel").replace("Trouel", "Trowel")
    cleaned = cleaned.replace("Screo", "Screw").replace("Screu", "Screw")
    cleaned = cleaned.replace("Split-tane", "Split-Cane").replace("Split-cane", "Split-Cane")
    cleaned = cleaned.replace("Rouan", "Rowan").replace("Tuine", "Twine")
    cleaned = cleaned.replace("Topper Reel", "Copper Reel").replace("Steet ", "Steel ")
    cleaned = cleaned.replace("llJire", "Wire").replace("Uire", "Wire")
    cleaned = cleaned.replace("Battery Ul", "Battery V1").replace("Battery U1", "Battery V1")
    cleaned = cleaned.replace("Battery U2", "Battery V2").replace("Battery U3", "Battery V3")
    cleaned = cleaned.replace("Rspear", "Aspear").replace("Theri", "Cheri").replace("Raust", "Rawst")
    cleaned = cleaned.replace("It-on Keel", "Iron Reel").replace("Poke 0011", "Poke Doll")
    cleaned = cleaned.replace("Pouder", "Powder").replace("Soeet", "Sweet")
    cleaned = cleaned.replace("Urg Bait", "Dry Bait")
    cleaned = cleaned.replace("Bugoort", "Bugwort").replace("Taster Fern", "Caster Fern")
    cleaned = cleaned.replace("Soordcap", "Swordcap").replace("Ting Mushroom", "Tiny Mushroom")
    cleaned = cleaned.replace("U101cnoke", "Vivichoke").replace("Uiuichoke", "Vivichoke")
    cleaned = cleaned.replace("Hest Ball", "Nest Ball").replace("Het Ball", "Net Ball")
    cleaned = cleaned.replace("Soarm Ball", "Swarm Ball").replace("Uing Ball", "Wing Ball")
    cleaned = cleaned.replace("Qqua Plate", "Aqua Plate").replace("Soarm Plate", "Swarm Plate")
    cleaned = cleaned.replace("U I ng Ball", "Wing Ball").replace("Uenom Ball", "Venom Ball")
    return cleaned.strip(" .")
