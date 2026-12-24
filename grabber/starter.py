"""Starter Pokémon, items, and skills that ship with the installer."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from grabber.items import item_record, save_item_record, thumbnail_dest
from grabber.paths import frozen, source_root
from grabber.pokemon import usable_route
from grabber.skills import ensure_skill_tables, skill_thumbnail_path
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
    """Folder that holds starter.json and the sample item and skill icons."""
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


def _skills_saved(conn) -> bool:
    ensure_skill_tables(conn)
    return conn.execute("SELECT 1 FROM skill_info LIMIT 1").fetchone() is not None


def _copy_thumb(source: Path, dest: Path) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, dest)
    return str(dest)


def _apply_items(conn, db_path: Path, pack: Path, item_rows: list) -> None:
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
            thumbnail = _copy_thumb(source, thumbnail_dest(db_path, name))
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
            media_license=str(row.get("media_license") or ""),
        )
        from grabber.spoilers import tag_spoiler

        tag_spoiler(conn, "item", name, "starter")
        locations = [str(place) for place in (row.get("locations") or []) if str(place).strip()]
        conn.execute(
            """
            INSERT INTO starter_items (item, locations_json) VALUES (?, ?)
            ON CONFLICT(item) DO UPDATE SET locations_json = excluded.locations_json
            """,
            (name, json.dumps(locations, ensure_ascii=False)),
        )


def _apply_pokemon(conn, pokemon_rows: list) -> None:
    for row in pokemon_rows:
        if not isinstance(row, dict):
            continue
        species = str(row.get("species") or "").strip()
        if not species:
            continue
        routes = [usable_route(str(place)) for place in (row.get("routes") or []) if usable_route(str(place))]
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
        from grabber.spoilers import tag_spoiler

        tag_spoiler(conn, "pokemon", species, "starter")


def _apply_skills(conn, db_path: Path, pack: Path, skill_rows: list) -> None:
    ensure_skill_tables(conn)
    thumb_dir = pack / "skill_thumbs"
    for row in skill_rows:
        if not isinstance(row, dict):
            continue
        skill = str(row.get("skill") or "").strip()
        if not skill:
            continue
        conn.execute(
            """
            INSERT INTO skill_info (
                skill, category, dominion, tools, station, nodes, passive_buffs, passive_effects, general_info
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(skill) DO UPDATE SET
                category = excluded.category,
                dominion = excluded.dominion,
                tools = excluded.tools,
                station = excluded.station,
                nodes = excluded.nodes,
                passive_buffs = excluded.passive_buffs,
                passive_effects = excluded.passive_effects,
                general_info = excluded.general_info
            """,
            (
                skill,
                str(row.get("category") or ""),
                str(row.get("dominion") or ""),
                str(row.get("tools") or ""),
                str(row.get("station") or ""),
                str(row.get("nodes") or ""),
                str(row.get("passive_buffs") or ""),
                str(row.get("passive_effects") or ""),
                str(row.get("general_info") or ""),
            ),
        )
        for unlock in row.get("unlocks") or []:
            if not isinstance(unlock, dict):
                continue
            item = " ".join(str(unlock.get("item") or "").split())
            if not item:
                continue
            level = unlock.get("level")
            if level is not None:
                try:
                    level = int(level)
                except (TypeError, ValueError):
                    level = None
            conn.execute(
                """
                INSERT INTO skill_unlocks (skill, item, level, kind, description)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(skill, item) DO UPDATE SET
                    level = excluded.level,
                    kind = excluded.kind,
                    description = excluded.description
                """,
                (
                    skill,
                    item,
                    level,
                    str(unlock.get("kind") or ""),
                    str(unlock.get("description") or ""),
                ),
            )
        thumb_name = str(row.get("thumbnail") or "").strip()
        source = thumb_dir / thumb_name if thumb_name else None
        if source is not None and source.is_file():
            _copy_thumb(source, skill_thumbnail_path(db_path, skill))
        from grabber.spoilers import tag_spoiler

        tag_spoiler(conn, "skill", skill, "starter")


def _item_saved(conn, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM item_info WHERE item = ? COLLATE NOCASE",
        (name,),
    ).fetchone()
    return row is not None


def _fill_missing_item_thumbs(conn, db_path: Path, pack: Path, item_rows: list) -> int:
    thumb_dir = pack / "item_thumbs"
    filled = 0
    for row in item_rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("item") or "").strip()
        thumb_name = str(row.get("thumbnail") or "").strip()
        if not name or not thumb_name or not _item_saved(conn, name):
            continue
        current = item_record(conn, name)
        saved = Path(current.get("thumbnail") or "")
        if saved.is_file():
            continue
        source = thumb_dir / thumb_name
        if not source.is_file():
            continue
        thumbnail = _copy_thumb(source, thumbnail_dest(db_path, name))
        save_item_record(
            conn,
            name,
            description=current.get("description") or "",
            thumbnail=thumbnail,
            wiki_page=current.get("wiki_page") or "",
            thumbnail_source=current.get("thumbnail_source") or None,
            thumbnail_rank=int(current.get("thumbnail_rank") or 0),
            category=current.get("category") or "",
            sell_value=current.get("sell_value"),
            shops=current.get("shops") if isinstance(current.get("shops"), list) else [],
            media_license=current.get("media_license") or str(row.get("media_license") or ""),
        )
        filled += 1
    return filled


def _fill_missing_skill_thumbs(conn, db_path: Path, pack: Path, skill_rows: list) -> int:
    ensure_skill_tables(conn)
    thumb_dir = pack / "skill_thumbs"
    filled = 0
    for row in skill_rows:
        if not isinstance(row, dict):
            continue
        skill = str(row.get("skill") or "").strip()
        thumb_name = str(row.get("thumbnail") or "").strip()
        if not skill or not thumb_name:
            continue
        saved = conn.execute(
            "SELECT 1 FROM skill_info WHERE skill = ? COLLATE NOCASE",
            (skill,),
        ).fetchone()
        if saved is None:
            continue
        dest = skill_thumbnail_path(db_path, skill)
        if dest.is_file():
            continue
        source = thumb_dir / thumb_name
        if not source.is_file():
            continue
        _copy_thumb(source, dest)
        filled += 1
    return filled


def apply_starter(conn, db_path: Path) -> bool:
    """Load the sample pack into an empty database. Existing logs stay untouched."""
    ensure_starter_tables(conn)
    pack = starter_root()
    payload = _read_json(pack / "starter.json")
    pokemon_rows = payload.get("pokemon") or []
    item_rows = payload.get("items") or []
    skill_rows = payload.get("skills") or []
    if not pokemon_rows and not item_rows and not skill_rows:
        return False

    applied = get_setting(conn, "starter_applied") == "1"
    fresh = _fresh_database(conn)
    changed = False

    if not applied and fresh:
        _apply_items(conn, db_path, pack, item_rows)
        _apply_pokemon(conn, pokemon_rows)
        _apply_skills(conn, db_path, pack, skill_rows)
        set_setting(conn, "starter_applied", "1")
        changed = True
    else:
        if item_rows and _fill_missing_item_thumbs(conn, db_path, pack, item_rows):
            changed = True
        if skill_rows and not _skills_saved(conn):
            _apply_skills(conn, db_path, pack, skill_rows)
            changed = True
        elif skill_rows and _fill_missing_skill_thumbs(conn, db_path, pack, skill_rows):
            changed = True

    if changed:
        conn.commit()
    return changed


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

