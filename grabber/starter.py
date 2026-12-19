"""Starter Pokémon and items that ship with the installer."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from grabber.items import save_item_record, thumbnail_dest
from grabber.paths import frozen, source_root
from grabber.store import get_setting, set_setting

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
    """Folder that holds starter.json and the sample item icons."""
    if frozen():
        bundle = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        packed = bundle / "starter"
        if packed.is_dir():
            return packed
        return Path(sys.executable).resolve().parent / "starter"
    return source_root() / "packaging" / "starter"


def ensure_starter_tables(conn) -> None:
    conn.executescript(STARTER_TABLES)


def _read_json(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _fresh_database(conn) -> bool:
    row = conn.execute("SELECT 1 FROM events LIMIT 1").fetchone()
    return row is None


def apply_starter(conn, db_path: Path) -> bool:
    """Load the sample pack into an empty database. Existing logs stay untouched."""
    ensure_starter_tables(conn)
    if get_setting(conn, "starter_applied") == "1":
        return False
    if not _fresh_database(conn):
        return False
    pack = starter_root()
    payload = _read_json(pack / "starter.json")
    pokemon_rows = payload.get("pokemon") or []
    item_rows = payload.get("items") or []
    if not pokemon_rows and not item_rows:
        return False

    thumb_dir = pack / "item_thumbs"
    for row in item_rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("item") or "").strip()
        if not name:
            continue
        thumbnail = ""
        thumb_name = str(row.get("thumbnail") or "").strip()
        source = thumb_dir / thumb_name if thumb_name else None
        if source is not None and source.is_file():
            dest = thumbnail_dest(db_path, name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
            thumbnail = str(dest)
        save_item_record(
            conn,
            name,
            description=str(row.get("description") or ""),
            thumbnail=thumbnail,
            wiki_page=str(row.get("wiki_page") or ""),
            thumbnail_source=str(row.get("thumbnail_source") or "") or None,
            thumbnail_rank=int(row.get("thumbnail_rank") or 0),
            category=str(row.get("category") or ""),
            sell_value=None if row.get("sell_value") is None else int(row.get("sell_value")),
            shops=row.get("shops") if isinstance(row.get("shops"), list) else [],
        )
        locations = [str(place) for place in (row.get("locations") or []) if str(place).strip()]
        conn.execute(
            """
            INSERT INTO starter_items (item, locations_json) VALUES (?, ?)
            ON CONFLICT(item) DO UPDATE SET locations_json = excluded.locations_json
            """,
            (name, json.dumps(locations, ensure_ascii=False)),
        )

    for row in pokemon_rows:
        if not isinstance(row, dict):
            continue
        species = str(row.get("species") or "").strip()
        if not species:
            continue
        routes = [str(place) for place in (row.get("routes") or []) if str(place).strip()]
        items = row.get("items") if isinstance(row.get("items"), list) else []
        conn.execute(
            """
            INSERT INTO starter_pokemon (species, routes_json, items_json) VALUES (?, ?, ?)
            ON CONFLICT(species) DO UPDATE SET
                routes_json = excluded.routes_json,
                items_json = excluded.items_json
            """,
            (species, json.dumps(routes, ensure_ascii=False), json.dumps(items, ensure_ascii=False)),
        )

    set_setting(conn, "starter_applied", "1")
    conn.commit()
    return True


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
                "routes": [str(place) for place in routes if str(place).strip()],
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
