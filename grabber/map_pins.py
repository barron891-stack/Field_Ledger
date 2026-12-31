"""Local map markers for blockages, harvestable trees, and ores."""

from __future__ import annotations

import math
import sqlite3

from grabber.store import utc_now

MAP_ID_LIMIT = 80

MAP_PINS = """
CREATE TABLE IF NOT EXISTS map_pins (
    id INTEGER PRIMARY KEY,
    map_id TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    kind TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
"""

# Display catalog for markers the map editor can drop. Levels match the
# shipped blockage markers and the scanned Mining and Woodcutting unlocks.
KINDS = [
    {"id": "cut_tree", "k": "cut_tree", "group": "Blockages", "n": "Tree Blockage", "tool": "Axe", "skill": "Woodcutting", "lvl": 10, "tier": 1, "img": "map/nodes/obstacles/cut_tree.png"},
    {"id": "cut_tree_tier2", "k": "cut_tree", "group": "Blockages", "n": "Tier 2 Tree Blockage", "tool": "Axe", "skill": "Woodcutting", "lvl": 20, "tier": 2, "img": "map/nodes/obstacles/cut_tree_tier2.png"},
    {"id": "cut_tree_tier3", "k": "cut_tree", "group": "Blockages", "n": "Tier 3 Tree Blockage", "tool": "Axe", "skill": "Woodcutting", "lvl": 35, "tier": 3, "img": "map/nodes/obstacles/cut_tree_tier3.png"},
    {"id": "cut_tree_tier4", "k": "cut_tree", "group": "Blockages", "n": "Tier 4 Tree Blockage", "tool": "Axe", "skill": "Woodcutting", "lvl": None, "tier": 4, "img": "map/nodes/obstacles/cut_tree_tier4.png"},
    {"id": "rocksmash", "k": "rock_smash", "group": "Blockages", "n": "Rock Blockage", "tool": "Pickaxe", "skill": "Mining", "lvl": 10, "tier": 1, "img": "map/nodes/obstacles/rocksmash.png"},
    {"id": "rocksmash_tier2", "k": "rock_smash", "group": "Blockages", "n": "Tier 2 Rock Blockage", "tool": "Pickaxe", "skill": "Mining", "lvl": 20, "tier": 2, "img": "map/nodes/obstacles/rocksmash_tier2.png"},
    {"id": "rocksmash_tier3", "k": "rock_smash", "group": "Blockages", "n": "Tier 3 Rock Blockage", "tool": "Pickaxe", "skill": "Mining", "lvl": 35, "tier": 3, "img": "map/nodes/obstacles/rocksmash_tier3.png"},
    {"id": "rocksmash_tier4", "k": "rock_smash", "group": "Blockages", "n": "Tier 4 Rock Blockage", "tool": "Pickaxe", "skill": "Mining", "lvl": 50, "tier": 4, "img": "map/nodes/obstacles/rocksmash_tier4.png"},
    {"id": "rocksmash_tier5", "k": "rock_smash", "group": "Blockages", "n": "Tier 5 Rock Blockage", "tool": "Pickaxe", "skill": "Mining", "lvl": None, "tier": 5, "img": "map/nodes/obstacles/rocksmash_tier5.png"},
    {"id": "bamboo", "k": "tree", "group": "Harvestable trees", "n": "Bamboo", "tool": "Axe", "skill": "Woodcutting", "lvl": 1, "tier": None, "img": "map/nodes/trees/bamboo.png"},
    {"id": "oak_small", "k": "tree", "group": "Harvestable trees", "n": "Small Oak Tree", "tool": "Axe", "skill": "Woodcutting", "lvl": 1, "tier": None, "img": "map/nodes/trees/oak_small.png"},
    {"id": "oak_large", "k": "tree", "group": "Harvestable trees", "n": "Large Oak Tree", "tool": "Axe", "skill": "Woodcutting", "lvl": 1, "tier": None, "img": "map/nodes/trees/oak_large.png"},
    {"id": "elm_small", "k": "tree", "group": "Harvestable trees", "n": "Small Elm Tree", "tool": "Axe", "skill": "Woodcutting", "lvl": 14, "tier": None, "img": "map/nodes/trees/elm_small.png"},
    {"id": "elm_large", "k": "tree", "group": "Harvestable trees", "n": "Large Elm Tree", "tool": "Axe", "skill": "Woodcutting", "lvl": 14, "tier": None, "img": "map/nodes/trees/elm_large.png"},
    {"id": "birch_small", "k": "tree", "group": "Harvestable trees", "n": "Small Birch Tree", "tool": "Axe", "skill": "Woodcutting", "lvl": 28, "tier": None, "img": "map/nodes/trees/birch_small.png"},
    {"id": "birch_large", "k": "tree", "group": "Harvestable trees", "n": "Large Birch Tree", "tool": "Axe", "skill": "Woodcutting", "lvl": 28, "tier": None, "img": "map/nodes/trees/birch_large.png"},
    {"id": "rowan", "k": "tree", "group": "Harvestable trees", "n": "Rowan Tree", "tool": "Axe", "skill": "Woodcutting", "lvl": 44, "tier": None, "img": "map/nodes/trees/rowan.png"},
    {"id": "node_copper", "k": "ore", "group": "Ores", "n": "Copper Ore", "tool": "Pickaxe", "skill": "Mining", "lvl": 1, "tier": None, "img": "map/nodes/ores/node_copper.png"},
    {"id": "node_tin", "k": "ore", "group": "Ores", "n": "Tin Ore", "tool": "Pickaxe", "skill": "Mining", "lvl": 1, "tier": None, "img": "map/nodes/ores/node_tin.png"},
    {"id": "node_iron", "k": "ore", "group": "Ores", "n": "Iron Ore", "tool": "Pickaxe", "skill": "Mining", "lvl": 20, "tier": None, "img": "map/nodes/ores/node_iron.png"},
    {"id": "node_coal", "k": "ore", "group": "Ores", "n": "Coal Ore", "tool": "Pickaxe", "skill": "Mining", "lvl": 25, "tier": None, "img": "map/nodes/ores/node_coal.png"},
    {"id": "node_silver", "k": "ore", "group": "Ores", "n": "Silver Ore", "tool": "Pickaxe", "skill": "Mining", "lvl": 45, "tier": None, "img": "map/nodes/ores/node_silver.png"},
    {"id": "node_gold", "k": "ore", "group": "Ores", "n": "Gold Ore", "tool": "Pickaxe", "skill": "Mining", "lvl": 45, "tier": None, "img": "map/nodes/ores/node_gold.png"},
    {"id": "node_platinum", "k": "ore", "group": "Ores", "n": "Platinum Ore", "tool": "Pickaxe", "skill": "Mining", "lvl": 60, "tier": None, "img": "map/nodes/ores/node_platinum.png"},
    {"id": "node_mithril", "k": "ore", "group": "Ores", "n": "Mithril Ore", "tool": "Pickaxe", "skill": "Mining", "lvl": 70, "tier": None, "img": "map/nodes/ores/node_mithril.png"},
    {"id": "node_adamantine", "k": "ore", "group": "Ores", "n": "Adamantine Ore", "tool": "Pickaxe", "skill": "Mining", "lvl": 90, "tier": None, "img": "map/nodes/ores/node_adamantine.png"},
    {"id": "wallnode_copper", "k": "ore", "group": "Ores", "n": "Copper Ore Wall", "tool": "Pickaxe", "skill": "Mining", "lvl": 1, "tier": None, "img": "map/nodes/ore-walls/wallnode_copper.png"},
    {"id": "wallnode_tin", "k": "ore", "group": "Ores", "n": "Tin Ore Wall", "tool": "Pickaxe", "skill": "Mining", "lvl": 1, "tier": None, "img": "map/nodes/ore-walls/wallnode_tin.png"},
    {"id": "wallnode_iron", "k": "ore", "group": "Ores", "n": "Iron Ore Wall", "tool": "Pickaxe", "skill": "Mining", "lvl": 20, "tier": None, "img": "map/nodes/ore-walls/wallnode_iron.png"},
    {"id": "wallnode_coal", "k": "ore", "group": "Ores", "n": "Coal Ore Wall", "tool": "Pickaxe", "skill": "Mining", "lvl": 25, "tier": None, "img": "map/nodes/ore-walls/wallnode_coal.png"},
    {"id": "wallnode_silver", "k": "ore", "group": "Ores", "n": "Silver Ore Wall", "tool": "Pickaxe", "skill": "Mining", "lvl": 45, "tier": None, "img": "map/nodes/ore-walls/wallnode_silver.png"},
    {"id": "wallnode_gold", "k": "ore", "group": "Ores", "n": "Gold Ore Wall", "tool": "Pickaxe", "skill": "Mining", "lvl": 45, "tier": None, "img": "map/nodes/ore-walls/wallnode_gold.png"},
    {"id": "wallnode_platinum", "k": "ore", "group": "Ores", "n": "Platinum Ore Wall", "tool": "Pickaxe", "skill": "Mining", "lvl": 60, "tier": None, "img": "map/nodes/ore-walls/wallnode_platinum.png"},
    {"id": "wallnode_mithril", "k": "ore", "group": "Ores", "n": "Mithril Ore Wall", "tool": "Pickaxe", "skill": "Mining", "lvl": 70, "tier": None, "img": "map/nodes/ore-walls/wallnode_mithril.png"},
    {"id": "wallnode_adamantine", "k": "ore", "group": "Ores", "n": "Adamantine Ore Wall", "tool": "Pickaxe", "skill": "Mining", "lvl": 90, "tier": None, "img": "map/nodes/ore-walls/wallnode_adamantine.png"},
]

KIND_BY_ID = {row["id"]: row for row in KINDS}


def ensure_map_pin_tables(conn: sqlite3.Connection) -> None:
    conn.execute(MAP_PINS)


def catalog() -> list[dict]:
    return [dict(row) for row in KINDS]


def _map_id(value: object) -> str:
    text = str(value or "").strip()
    if not text or len(text) > MAP_ID_LIMIT or any(not (ch.isalnum() or ch in "_-") for ch in text):
        raise ValueError("Choose a map for this marker.")
    return text


def _point(x: object, y: object) -> tuple[float, float]:
    try:
        px, py = float(x), float(y)
    except (TypeError, ValueError) as exc:
        raise ValueError("Place the marker on the map.") from exc
    if not math.isfinite(px) or not math.isfinite(py) or abs(px) > 100000 or abs(py) > 100000:
        raise ValueError("Place the marker on the map.")
    return round(px, 2), round(py, 2)


def _kind(value: object) -> str:
    kind = " ".join(str(value or "").split())
    if kind not in KIND_BY_ID:
        raise ValueError("Choose a blockage, harvestable tree, or ore.")
    return kind


def _row(row: sqlite3.Row) -> dict:
    return {
        "id": int(row["id"]),
        "map": row["map_id"],
        "x": float(row["x"]),
        "y": float(row["y"]),
        "kind": row["kind"],
    }


def list_map_pins(conn: sqlite3.Connection) -> list[dict]:
    ensure_map_pin_tables(conn)
    rows = conn.execute("SELECT id, map_id, x, y, kind FROM map_pins ORDER BY id").fetchall()
    return [_row(row) for row in rows]


def save_map_pin(conn: sqlite3.Connection, options: dict | None = None) -> dict:
    ensure_map_pin_tables(conn)
    options = options or {}
    now = utc_now()
    pin_id = options.get("id")
    if pin_id in (None, ""):
        map_id = _map_id(options.get("map"))
        kind = _kind(options.get("kind"))
        x, y = _point(options.get("x"), options.get("y"))
        cur = conn.execute(
            "INSERT INTO map_pins (map_id, x, y, kind, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (map_id, x, y, kind, now, now),
        )
        conn.commit()
        row = conn.execute("SELECT id, map_id, x, y, kind FROM map_pins WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _row(row)
    try:
        pin_id = int(pin_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("That marker is missing.") from exc
    row = conn.execute("SELECT id, map_id, x, y, kind FROM map_pins WHERE id = ?", (pin_id,)).fetchone()
    if row is None:
        raise ValueError("That marker is missing.")
    kind = _kind(options.get("kind", row["kind"]))
    x, y = float(row["x"]), float(row["y"])
    if "x" in options or "y" in options:
        x, y = _point(options.get("x", x), options.get("y", y))
    conn.execute(
        "UPDATE map_pins SET x = ?, y = ?, kind = ?, updated_at = ? WHERE id = ?",
        (x, y, kind, now, pin_id),
    )
    conn.commit()
    saved = conn.execute("SELECT id, map_id, x, y, kind FROM map_pins WHERE id = ?", (pin_id,)).fetchone()
    return _row(saved)


def delete_map_pin(conn: sqlite3.Connection, pin_id: object) -> None:
    ensure_map_pin_tables(conn)
    try:
        pin_id = int(pin_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("That marker is missing.") from exc
    cur = conn.execute("DELETE FROM map_pins WHERE id = ?", (pin_id,))
    conn.commit()
    if cur.rowcount < 1:
        raise ValueError("That marker is missing.")
