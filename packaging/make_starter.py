"""Build the installer starter pack from the local grabber database."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from grabber.items import named_place, parse_shops, thumbnail_dest
from grabber.pokemon import usable_route
from grabber.skills import skill_thumbnail_path

DB_PATH = ROOT / "data" / "grabber.sqlite"
OUT_DIR = ROOT / "packaging" / "starter"
THUMB_OUT = OUT_DIR / "item_thumbs"
SKILL_THUMB_OUT = OUT_DIR / "skill_thumbs"
ITEM_THUMB_DIR = ROOT / "data" / "item_thumbs"
SKILL_THUMB_DIR = ROOT / "data" / "skill_thumbs"


def _fields(row: sqlite3.Row) -> dict:
    try:
        fields = json.loads(row["fields_json"] or "{}")
    except json.JSONDecodeError:
        fields = {}
    return fields if isinstance(fields, dict) else {}


_ITEM_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9' .+\-()]{1,56}")


def _usable_item(name: str) -> bool:
    cleaned = " ".join(str(name or "").split())
    return bool(
        cleaned
        and "," not in cleaned
        and re.search(r"[A-Za-z]", cleaned)
        and _ITEM_NAME.fullmatch(cleaned)
    )


def _add_place(bucket: dict[str, set[str]], name: str, place: str) -> None:
    route = named_place(place)
    if name and route:
        bucket.setdefault(name, set()).add(route)


def _item_thumb_source(name: str, thumbnail: str | None) -> Path | None:
    source = Path(thumbnail) if thumbnail else None
    if source is not None and source.is_file():
        return source
    fallback = ITEM_THUMB_DIR / thumbnail_dest(DB_PATH, name).name
    return fallback if fallback.is_file() else None


def _skill_thumb_source(skill: str) -> Path | None:
    source = SKILL_THUMB_DIR / skill_thumbnail_path(DB_PATH, skill).name
    return source if source.is_file() else None


def _reset_folder(folder: Path) -> None:
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)


def build_starter() -> Path:
    if not DB_PATH.is_file():
        raise SystemExit(f"No local database at {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    pokemon: dict[str, dict] = {}
    for row in conn.execute(
        "SELECT subject, fields_json FROM events WHERE kind = 'tracker' AND subject != 'Shiny log' ORDER BY id"
    ):
        fields = _fields(row)
        if "species_id" not in fields:
            continue
        species = str(row["subject"] or "").strip()
        route = usable_route(str(fields.get("location") or ""))
        if not species or not route:
            continue
        entry = pokemon.setdefault(species, {"species": species, "routes": set(), "items": []})
        entry["routes"].add(route)

    item_locations: dict[str, set[str]] = {}
    for row in conn.execute(
        "SELECT fields_json FROM events WHERE kind = 'xp' AND status IN ('raw', 'confirmed')"
    ):
        fields = _fields(row)
        place = str(fields.get("location") or "")
        names = []
        if _usable_item(str(fields.get("item") or "")):
            names.append(str(fields.get("item")).strip())
        for drop in fields.get("drops") or []:
            if isinstance(drop, dict) and _usable_item(str(drop.get("item") or "")):
                names.append(str(drop.get("item")).strip())
        for name in names:
            _add_place(item_locations, name, place)

    for row in conn.execute(
        "SELECT subject, fields_json FROM events WHERE kind = 'battle' AND status = 'confirmed'"
    ):
        fields = _fields(row)
        item = str(fields.get("item") or "").strip()
        if not _usable_item(item):
            continue
        species = str(fields.get("species") or row["subject"] or "").strip()
        place = usable_route(str(fields.get("location") or ""))
        _add_place(item_locations, item, place)
        if species in pokemon:
            sample = {
                "item": item,
                "method": str(fields.get("method") or ""),
                "location": place,
                "summary": f"Starter sample: {item}.",
                "logged_at": "Starter sample",
            }
            existing = {
                (entry.get("item"), entry.get("method"), entry.get("location"))
                for entry in pokemon[species]["items"]
            }
            key = (sample["item"], sample["method"], sample["location"])
            if key not in existing:
                pokemon[species]["items"].append(sample)

    items = []
    seen: set[str] = set()
    _reset_folder(THUMB_OUT)

    for row in conn.execute(
        """
        SELECT item, description, thumbnail, wiki_page, thumbnail_source, thumbnail_rank,
               category, sell_value, shops, media_license
        FROM item_info
        ORDER BY item COLLATE NOCASE
        """
    ):
        name = str(row["item"] or "").strip()
        if not _usable_item(name):
            continue
        thumb_name = ""
        source = _item_thumb_source(name, row["thumbnail"])
        if source is not None:
            thumb_name = f"{name}.png"
            shutil.copy2(source, THUMB_OUT / thumb_name)
        items.append(
            {
                "item": name,
                "description": row["description"] or "",
                "wiki_page": row["wiki_page"] or "",
                "thumbnail": thumb_name,
                "thumbnail_source": row["thumbnail_source"] or "",
                "thumbnail_rank": int(row["thumbnail_rank"] or 0),
                "category": row["category"] or "",
                "sell_value": None if row["sell_value"] is None else int(row["sell_value"]),
                "shops": parse_shops(row["shops"]),
                "media_license": row["media_license"] or "",
                "locations": sorted(item_locations.get(name, set())),
            }
        )
        seen.add(name.casefold())

    for name, places in sorted(item_locations.items(), key=lambda pair: pair[0].casefold()):
        if name.casefold() in seen:
            continue
        items.append(
            {
                "item": name,
                "description": "",
                "wiki_page": "",
                "thumbnail": "",
                "thumbnail_source": "",
                "thumbnail_rank": 0,
                "category": "",
                "sell_value": None,
                "shops": [],
                "media_license": "",
                "locations": sorted(places),
            }
        )

    skills = []
    _reset_folder(SKILL_THUMB_OUT)
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    if "skill_info" in tables:
        for row in conn.execute("SELECT * FROM skill_info ORDER BY skill COLLATE NOCASE"):
            skill = str(row["skill"] or "").strip()
            if not skill:
                continue
            thumb_name = ""
            source = _skill_thumb_source(skill)
            if source is not None:
                thumb_name = source.name
                shutil.copy2(source, SKILL_THUMB_OUT / thumb_name)
            unlocks = []
            if "skill_unlocks" in tables:
                for unlock in conn.execute(
                    """
                    SELECT item, level, kind, description
                    FROM skill_unlocks
                    WHERE skill = ? COLLATE NOCASE
                    ORDER BY level IS NULL, level, item COLLATE NOCASE
                    """,
                    (skill,),
                ):
                    unlocks.append(
                        {
                            "item": unlock["item"] or "",
                            "level": unlock["level"],
                            "kind": unlock["kind"] or "",
                            "description": unlock["description"] or "",
                        }
                    )
            skills.append(
                {
                    "skill": skill,
                    "category": row["category"] or "",
                    "dominion": row["dominion"] or "",
                    "tools": row["tools"] or "",
                    "station": row["station"] or "",
                    "nodes": row["nodes"] or "",
                    "passive_buffs": row["passive_buffs"] or "",
                    "passive_effects": row["passive_effects"] or "",
                    "general_info": row["general_info"] or "",
                    "thumbnail": thumb_name,
                    "unlocks": unlocks,
                }
            )

    payload = {
        "note": (
            "Sample Pokémon, items, and skills already found. "
            "Personal encounter counts and log rows are not included."
        ),
        "pokemon": [
            {
                "species": entry["species"],
                "routes": sorted(entry["routes"]),
                "items": entry["items"],
            }
            for entry in sorted(pokemon.values(), key=lambda row: row["species"].casefold())
        ],
        "items": items,
        "skills": skills,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "starter.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Wrote {len(payload['pokemon'])} Pokemon, {len(payload['items'])} items, "
        f"and {len(payload['skills'])} skills to {out_path}"
    )
    return out_path


if __name__ == "__main__":
    build_starter()
