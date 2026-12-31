"""Local encounter-area traces for places that do not have a map zone yet."""

from __future__ import annotations

import json
import math
import sqlite3

from grabber.store import utc_now

MAP_ID_LIMIT = 80
PLACE_LIMIT = 80
POINT_LIMIT = 400

MAP_TRACES = """
CREATE TABLE IF NOT EXISTS map_traces (
    id INTEGER PRIMARY KEY,
    map_id TEXT NOT NULL,
    place TEXT NOT NULL,
    poly_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(map_id, place)
)
"""


def ensure_map_trace_tables(conn: sqlite3.Connection) -> None:
    conn.execute(MAP_TRACES)


def _map_id(value: object) -> str:
    text = str(value or "").strip()
    if not text or len(text) > MAP_ID_LIMIT or any(not (ch.isalnum() or ch in "_-") for ch in text):
        raise ValueError("Choose a map for this area.")
    return text


def _place(value: object) -> str:
    text = " ".join(str(value or "").split())
    if not text or len(text) > PLACE_LIMIT:
        raise ValueError("Choose an area to trace.")
    return text


def _poly(value: object) -> list[list[float]]:
    if not isinstance(value, list) or len(value) < 3 or len(value) > POINT_LIMIT:
        raise ValueError("Trace at least three points around the area.")
    pts = []
    for point in value:
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            raise ValueError("Trace at least three points around the area.")
        try:
            x, y = float(point[0]), float(point[1])
        except (TypeError, ValueError) as exc:
            raise ValueError("Trace at least three points around the area.") from exc
        if not math.isfinite(x) or not math.isfinite(y) or abs(x) > 100000 or abs(y) > 100000:
            raise ValueError("Trace the area on the map.")
        pts.append([round(x, 2), round(y, 2)])
    return pts


def _row(row: sqlite3.Row) -> dict:
    try:
        poly = json.loads(row["poly_json"] or "[]")
    except json.JSONDecodeError:
        poly = []
    return {
        "id": int(row["id"]),
        "map": row["map_id"],
        "place": row["place"],
        "poly": poly if isinstance(poly, list) else [],
    }


def list_map_traces(conn: sqlite3.Connection) -> list[dict]:
    ensure_map_trace_tables(conn)
    rows = conn.execute(
        "SELECT id, map_id, place, poly_json FROM map_traces ORDER BY id"
    ).fetchall()
    return [_row(row) for row in rows]


def save_map_trace(conn: sqlite3.Connection, options: dict | None = None) -> dict:
    ensure_map_trace_tables(conn)
    options = options or {}
    map_id = _map_id(options.get("map"))
    place = _place(options.get("place"))
    poly = _poly(options.get("poly"))
    now = utc_now()
    conn.execute(
        """
        INSERT INTO map_traces (map_id, place, poly_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(map_id, place) DO UPDATE SET
            poly_json = excluded.poly_json,
            updated_at = excluded.updated_at
        """,
        (map_id, place, json.dumps(poly), now, now),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id, map_id, place, poly_json FROM map_traces WHERE map_id = ? AND place = ?",
        (map_id, place),
    ).fetchone()
    return _row(row)


def delete_map_trace(conn: sqlite3.Connection, trace_id: object) -> None:
    ensure_map_trace_tables(conn)
    try:
        trace_id = int(trace_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("That area trace is missing.") from exc
    cur = conn.execute("DELETE FROM map_traces WHERE id = ?", (trace_id,))
    conn.commit()
    if cur.rowcount < 1:
        raise ValueError("That area trace is missing.")
