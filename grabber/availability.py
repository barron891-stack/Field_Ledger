"""Pokémon spawn availability from the Adventurer's Journal obtainable list."""

from __future__ import annotations

import json
import re
from pathlib import Path

from grabber.paths import data_dir

TIME_LABELS = {
    "M": "Dawn & Morning",
    "D": "Day",
    "N": "Dusk & Night",
    "?": "Unconfirmed",
}
METHODS = {
    "Tall Grass",
    "Trees",
    "Tree",
    "Fishing",
    "Rafting",
    "Enraged",
    "Cave Floor",
    "Mud Tiles",
    "Sand Tiles",
    "Dust Tiles",
    "Dirt Tiles",
    "Rock Tiles",
    "Rocks",
    "Rocky Tiles",
    "Headbutt",
    "Rock Smash",
    "Surf",
    "Honey",
    "Grass",
}
METHOD_ALIASES = {"Tree": "Trees"}
PLACE_ALIASES = {
    "R38": "Route 38",
    "R37": "Route 37",
    "R36": "Route 36",
    "R33": "Route 33",
    "R32": "Route 32",
    "R31": "Route 31",
    "R30": "Route 30",
    "R29": "Route 29",
}
# Cave F1 is the first floor, the same place play logs call by the cave name.
# Dark Cave B1 is the basement and stays separate.
PLACE_FOLD_ALIASES = {
    "dark cave f1": "Dark Cave",
    "dark cave floor 1": "Dark Cave",
    "dark cave 1f": "Dark Cave",
    "union cave f1": "Union Cave",
    "union cave floor 1": "Union Cave",
    "union cave 1f": "Union Cave",
}
TIME_WORDS = (
    ("morning", "M"),
    ("dawn", "M"),
    ("day", "D"),
    ("dusk", "N"),
    ("night", "N"),
)
SOURCE_NOTE = (
    "Spawn locations, methods, and times are player observations from The Adventurer's Journal. "
    "M is Dawn and Morning, D is Day, and N is Dusk and Night. "
    "The list can be incomplete, and spawns can change."
)

_CACHE: dict | None = None
_DEX = re.compile(r"^\d{3}$")


def availability_path() -> Path:
    return data_dir() / "pokemon_availability.json"


def is_method(value: str) -> bool:
    return " ".join(str(value or "").split()) in METHODS


def normalize_method(value: str) -> str:
    text = " ".join(str(value or "").split())
    return METHOD_ALIASES.get(text, text)


def normalize_place(value: str) -> str:
    text = " ".join(str(value or "").split())
    if not text:
        return ""
    folded = text.casefold()
    if folded in PLACE_FOLD_ALIASES:
        return PLACE_FOLD_ALIASES[folded]
    return PLACE_ALIASES.get(text, text)


def is_time(value: str) -> bool:
    return " ".join(str(value or "").split()) in TIME_LABELS


def looks_like_location(value: str) -> bool:
    text = " ".join(str(value or "").split())
    if not text or is_method(text) or is_time(text):
        return False
    if "," in text or "." in text.rstrip(".") or len(text.split()) > 5:
        return False
    lowered_note = text.casefold()
    if lowered_note.startswith(("grass patch", "oak ", "elm ", "birch ", "oak,", "elm,")):
        return False
    if any(token in lowered_note for token in (" between ", " coming from ", " in front of ", " left of ", " right of ")):
        return False
    lowered = text.casefold()
    if lowered.startswith((
        "route ",
        "r3",
        "union ",
        "dark cave",
        "slowpoke",
        "ilex",
        "sprout",
        "ruins",
        "national park",
        "burned tower",
        "mt. ",
        "mt ",
        "ice path",
        "whirl",
        "tohjo",
        "victory road",
        "lake of rage",
        "south cherry",
        "new bark",
        "old bark",
        "violet city",
        "cherry bay",
        "ecruteak grove",
    )):
        return True
    return any(token in lowered for token in ("forest", "cave", "tower", "park", "path", "well", "woods", "beach", "grove"))


def time_text(times: list[str]) -> str:
    labels = [TIME_LABELS.get(item, item) for item in times if item]
    return ", ".join(labels)


def parse_freeform_spawn(value: str) -> dict | None:
    """Read a journal sentence such as 'Route 38, Tall Grass, Morning confirmed'."""
    text = " ".join(str(value or "").split()).rstrip(".")
    parts = [part.strip() for part in text.split(",") if part.strip()]
    if len(parts) < 2 or not looks_like_location(parts[0]):
        return None
    method = ""
    times: list[str] = []
    notes: list[str] = []
    for part in parts[1:]:
        folded = part.casefold()
        if not method and is_method(part):
            method = normalize_method(part)
            continue
        found = []
        for word, code in TIME_WORDS:
            if re.search(rf"\b{word}\b", folded) and code not in found:
                found.append(code)
        if found:
            for code in found:
                if code not in times:
                    times.append(code)
            if any(token in folded for token in ("confirm", "probably", "only", "half", "part", "?")):
                notes.append(part)
            continue
        notes.append(part)
    if not method and not times:
        return None
    return {
        "location": normalize_place(parts[0]),
        "method": method,
        "times": times,
        "notes": "; ".join(notes),
    }


def is_obtain_note(value: str) -> bool:
    text = " ".join(str(value or "").split())
    lowered = text.casefold()
    return lowered.startswith((
        "evolve ",
        "possible ",
        "artisan ",
        "only later",
        "unconfirmed ",
        "no location",
    )) or "appears in the wild" in lowered


def group_cells(cells: list[str]) -> tuple[list[dict], list[str]]:
    """Turn one journal row's leftover cells into spawn rows and obtain notes."""
    spawns: list[dict] = []
    notes: list[str] = []
    index = 0
    values = [" ".join(str(cell or "").split()) for cell in cells if str(cell or "").strip()]
    while index < len(values):
        cell = values[index]
        following = values[index + 1] if index + 1 < len(values) else ""
        if is_obtain_note(cell):
            notes.append(cell)
            index += 1
            continue
        if not following and ("," in cell or cell.endswith(".")):
            parsed = parse_freeform_spawn(cell)
            if parsed:
                spawns.append(parsed)
                index += 1
                continue
        starts_spawn = looks_like_location(cell) or (following and is_method(following) and not is_method(cell) and not is_time(cell))
        if starts_spawn and not following and ("," in cell or cell.endswith(".")):
            parsed = parse_freeform_spawn(cell)
            if parsed:
                spawns.append(parsed)
            else:
                notes.append(cell)
            index += 1
            continue
        if not starts_spawn:
            notes.append(cell)
            index += 1
            continue
        spawn = {"location": normalize_place(cell), "method": "", "times": [], "notes": ""}
        index += 1
        if index < len(values) and is_method(values[index]):
            spawn["method"] = normalize_method(values[index])
            index += 1
        while index < len(values) and is_time(values[index]):
            spawn["times"].append(values[index])
            index += 1
        note_parts = []
        while index < len(values):
            nxt = values[index]
            after = values[index + 1] if index + 1 < len(values) else ""
            if is_obtain_note(nxt) or looks_like_location(nxt) or (after and is_method(after) and not is_method(nxt) and not is_time(nxt)):
                break
            if is_time(nxt) or is_method(nxt):
                break
            note_parts.append(nxt)
            index += 1
        spawn["notes"] = "; ".join(note_parts)
        spawns.append(spawn)
    return spawns, notes


def build_catalog(rows: list[dict]) -> dict:
    species = {}
    for row in rows:
        name = " ".join(str(row.get("name") or "").split())
        if not name or not _DEX.match(str(row.get("dex") or "")):
            continue
        spawns, notes = group_cells(list(row.get("cells") or []))
        species[name] = {
            "dex": str(row.get("dex") or ""),
            "availability": " ".join(str(row.get("availability") or "").split()),
            "spawns": spawns,
            "notes": notes,
        }
    return {
        "source": "The Adventurer's Journal Obtainable Pokémon List",
        "note": SOURCE_NOTE,
        "species": species,
    }


def load_availability(path: Path | None = None) -> dict:
    global _CACHE
    target = path or availability_path()
    if path is None and _CACHE is not None:
        return _CACHE
    if not target.is_file():
        empty = {"source": "", "note": SOURCE_NOTE, "species": {}}
        if path is None:
            _CACHE = empty
        return empty
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    species = payload.get("species") if isinstance(payload.get("species"), dict) else {}
    for row in species.values():
        if not isinstance(row, dict):
            continue
        for spawn in row.get("spawns") or []:
            if isinstance(spawn, dict):
                spawn["location"] = normalize_place(str(spawn.get("location") or ""))
    catalog = {
        "source": str(payload.get("source") or ""),
        "note": str(payload.get("note") or SOURCE_NOTE),
        "species": species,
    }
    if path is None:
        _CACHE = catalog
    return catalog


def availability_for(species: str, path: Path | None = None) -> dict:
    name = " ".join(str(species or "").split())
    if not name:
        return {}
    catalog = load_availability(path)
    found = catalog.get("species") or {}
    if name in found:
        return dict(found[name])
    folded = name.casefold()
    for key, row in found.items():
        if str(key).casefold() == folded:
            return dict(row)
    return {}


def availability_places(species: str) -> list[str]:
    places = []
    for spawn in availability_for(species).get("spawns") or []:
        place = normalize_place(str(spawn.get("location") or ""))
        if place and place not in places:
            places.append(place)
    return places


def availability_search_text(species: str) -> str:
    row = availability_for(species)
    parts = [str(row.get("availability") or "")]
    for spawn in row.get("spawns") or []:
        parts.extend([
            str(spawn.get("location") or ""),
            str(spawn.get("method") or ""),
            time_text(list(spawn.get("times") or [])),
        ])
    return " ".join(part for part in parts if part)


_FIRST_FLOOR = re.compile(r"^(?:f1|1f|floor 1)$", re.IGNORECASE)


def place_key(value: str) -> str:
    return normalize_place(value).casefold()


def places_match(left: str, right: str) -> bool:
    """Match the same place after cave first-floor names are listed as the cave.

    A basement such as Dark Cave B1 stays a separate location.
    """
    first = place_key(left)
    second = place_key(right)
    if not first or not second:
        return False
    if first == second:
        return True
    shorter, longer = (first, second) if len(first) <= len(second) else (second, first)
    if not longer.startswith(shorter + " "):
        return False
    return bool(_FIRST_FLOOR.match(longer[len(shorter) + 1 :]))


def source_mark(from_journal: bool, from_logs: bool) -> str:
    marks = []
    if from_journal:
        marks.append("(AJ)")
    if from_logs:
        marks.append("(FL)")
    return " ".join(marks)


def merged_location_rows(spawns: list[dict], logged_routes: list[str]) -> list[dict]:
    """One locations list: journal spawns plus play routes, marked (AJ) and (FL)."""
    logged = []
    for route in logged_routes:
        place = normalize_place(str(route or ""))
        if place and place not in logged:
            logged.append(place)
    used = set()
    rows = []
    for spawn in spawns:
        location = normalize_place(str(spawn.get("location") or ""))
        matched = [route for route in logged if places_match(location, route)]
        used.update(matched)
        mark = source_mark(True, bool(matched))
        rows.append({
            "location": location,
            "label": f"{location} {mark}".strip(),
            "method": str(spawn.get("method") or ""),
            "time": str(spawn.get("time") or time_text(list(spawn.get("times") or []))),
            "notes": str(spawn.get("notes") or ""),
            "spawn_key": str(spawn.get("spawn_key") or ""),
            "source": mark,
            "from_journal": True,
            "from_logs": bool(matched),
        })
    for route in logged:
        if route in used or any(places_match(route, row["location"]) for row in rows):
            continue
        mark = source_mark(False, True)
        rows.append({
            "location": route,
            "label": f"{route} {mark}",
            "method": "",
            "time": "",
            "notes": "",
            "spawn_key": "",
            "source": mark,
            "from_journal": False,
            "from_logs": True,
        })
    return rows


def wiki_place(location: str) -> str:
    text = " ".join(str(location or "").split())
    if not text:
        return ""
    if "," in text or len(text) > 40:
        return text
    return f"[[{text}]]"


def location_section_lines(species: str, logged_routes: list[str]) -> list[str]:
    """Wiki Locations lines: journal availability, then routes recorded in play."""
    row = availability_for(species)
    spawns = list(row.get("spawns") or [])
    lines: list[str] = []
    if spawns or row.get("availability"):
        lines.append("===Locations===")
        if row.get("availability"):
            lines.append(f"* Availability: {row['availability']}")
        lines.append(SOURCE_NOTE)
        lines.append("")
        if spawns:
            lines.append('{| class="wikitable sortable"')
            lines.append("! Location !! Method !! Time")
            for spawn in spawns:
                lines.append("|-")
                lines.append(
                    "| "
                    + " || ".join([
                        wiki_place(str(spawn.get("location") or "")),
                        str(spawn.get("method") or "") or "—",
                        time_text(list(spawn.get("times") or [])) or "—",
                    ])
                )
            lines.append("|}")
            lines.append("")
    logged = []
    for route in logged_routes:
        place = normalize_place(str(route or ""))
        if place and place not in logged:
            logged.append(place)
    if logged:
        if not lines:
            lines.append("===Locations===")
        lines.append("====Recorded in play====")
        lines.extend(f"* [[{route}]]" for route in logged)
        lines.append("")
    elif not lines and logged_routes:
        lines.append("===Locations===")
        lines.extend(f"* [[{route}]]" for route in logged_routes)
        lines.append("")
    return lines
