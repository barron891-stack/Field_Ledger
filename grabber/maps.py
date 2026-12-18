"""Turn client map ids into wiki page titles and readable labels."""

from __future__ import annotations

import re

_TOKENS = {
    "newbark": "New Bark",
    "cherrygrove": "Cherrygrove",
    "darkcave": "Dark Cave",
    "unioncave": "Union Cave",
    "pokecenter": "Pokémon Center",
    "pokemart": "Poké Mart",
    "miningco": "Mining Co.",
    "battleclub": "Battle Club",
    "boathouse": "Boathouse",
    "ranger": "Ranger",
    "station": "Station",
    "artisan": "Artisan",
    "grand": "Grand",
    "workshop": "Workshop",
    "department": "Department Store",
    "glens": "Glen's",
    "kurt": "Kurt's",
    "charcoal": "Charcoal",
    "house": "House",
    "lab": "Lab",
    "shop": "Shop",
    "market": "Market",
    "bank": "Bank",
    "cafe": "Café",
    "academy": "Academy",
    "haunted": "Haunted House",
    "violet": "Violet",
    "azalea": "Azalea",
}

_TOWNS = (
    ("newbark", "New Bark Town"),
    ("cherrygrove", "Cherrygrove City"),
    ("violet", "Violet City"),
    ("azalea", "Azalea Town"),
    ("darkcave", "Dark Cave"),
    ("unioncave", "Union Cave"),
)


def humanize(map_name: str) -> str:
    if map_name == "johto_production":
        return "Johto overworld"
    parts = map_name.split("_")
    out: list[str] = []
    index = 0
    while index < len(parts):
        part = parts[index]
        route = re.fullmatch(r"r(\d+)", part)
        if route:
            out.append(f"Route {int(route.group(1))}")
            index += 1
            continue
        floor = re.fullmatch(r"floor(\d+)", part)
        if floor:
            out.append(f"Floor {int(floor.group(1))}")
            index += 1
            continue
        if part in {"floor", "room", "basement", "house"} and index + 1 < len(parts) and parts[index + 1].isdigit():
            label = {"floor": "Floor", "room": "Room", "basement": "Basement", "house": "House"}[part]
            out.append(f"{label} {int(parts[index + 1])}")
            index += 2
            continue
        out.append(_TOKENS.get(part, part.replace("-", " ").capitalize()))
        index += 1
    return " ".join(out)


def wiki_subject(map_name: str) -> str:
    """Fallback page when the wiki has no more specific article."""
    if map_name == "johto_production":
        return "Johto"
    if map_name.startswith("artisan_"):
        return "Grand Workshop"
    route = re.match(r"r(\d+)_", map_name)
    if route:
        return f"Route {int(route.group(1))}"
    for prefix, title in _TOWNS:
        if map_name.startswith(prefix):
            return title
    return humanize(map_name)


# Tried in order. A name is used only when that page exists on the wiki.
_MAP_HINTS = {
    "azalea_market": ["Azalea Farmers Market/Inventory", "Azalea Farmers Market"],
    "cherrygrove_pokemart": ["Cherrygrove Mart/Inventory"],
    "violet_market": ["Violet Market/Inventory"],
    "newbark_lab_floor_1": ["Elm Pokémon Lab", "Pokémon Lab"],
    "violet_department_floor1": ["Violet Department Store/Inventory"],
    "violet_department_floor2": ["Violet Department Store/Inventory"],
}


def page_candidates(map_name: str) -> list[str]:
    names = list(_MAP_HINTS.get(map_name, []))
    for name in (wiki_subject(map_name), humanize(map_name)):
        if name not in names:
            names.append(name)
    return names


def best_page(map_name: str, index: dict[str, str]) -> str:
    """Pick a real wiki title for a map, or the fallback name if none exists."""
    for name in page_candidates(map_name):
        hit = index.get(name.casefold())
        if hit:
            return hit
    return wiki_subject(map_name)
