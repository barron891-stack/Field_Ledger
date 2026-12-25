"""Starter tables kept for older databases. New installs import catalogs from the wiki or play."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from grabber.paths import frozen, source_root
from grabber.pokemon import usable_route

STARTER_TABLES = """
CREATE TABLE IF NOT EXISTS starter_pokemon (
    species TEXT PRIMARY KEY,
    routes_json TEXT NOT NULL DEFAULT '[]',
    items_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS starter_items (
    item TEXT PRIMARY KEY,
    locations_json TEXT NOT NULL DEFAULT '[]'
);
"""


def starter_root() -> Path:
    """Folder that holds starter.json."""
    if frozen():
        bundle = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        packed = bundle / "starter"
        if packed.is_dir():
            return packed
        return Path(sys.executable).resolve().parent / "starter"
    return source_root() / "packaging" / "starter"


def ensure_starter_tables(conn) -> None:
    conn.executescript(STARTER_TABLES)


def apply_starter(conn, db_path: Path) -> bool:
    """Keep starter tables for older databases. New installs import catalogs from the wiki or play."""
    ensure_starter_tables(conn)
    return False


def starter_pokemon_rows(conn) -> list[dict]:
    ensure_starter_tables(conn)
    rows = []
    for row in conn.execute("SELECT species, routes_json, items_json FROM starter_pokemon ORDER BY species"):
        try:
            routes = json.loads(row["routes_json"] or "[]")
        except json.JSONDecodeError:
            routes = []
        try:
            items = json.loads(row["items_json"] or "[]")
        except json.JSONDecodeError:
            items = []
        rows.append(
            {
                "species": row["species"],
                "routes": [usable_route(str(place)) for place in routes if usable_route(str(place))],
                "items": items if isinstance(items, list) else [],
            }
        )
    return rows


def starter_item_locations(conn) -> dict[str, list[str]]:
    ensure_starter_tables(conn)
    found: dict[str, list[str]] = {}
    for row in conn.execute("SELECT item, locations_json FROM starter_items"):
        try:
            locations = json.loads(row["locations_json"] or "[]")
        except json.JSONDecodeError:
            locations = []
        found[row["item"]] = [str(place) for place in locations if str(place).strip()]
    return found
