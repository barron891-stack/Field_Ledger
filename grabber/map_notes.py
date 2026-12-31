"""Local map note markers. These stay on this computer."""

from __future__ import annotations

import math
import sqlite3

from grabber.store import utc_now

NOTE_LIMIT = 2000
MAP_ID_LIMIT = 80

MAP_NOTES = """
CREATE TABLE IF NOT EXISTS map_notes (
    id INTEGER PRIMARY KEY,
    map_id TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
"""


def ensure_map_note_tables(conn: sqlite3.Connection) -> None:
    conn.execute(MAP_NOTES)


def _map_id(value: object) -> str:
    text = str(value or "").strip()
    if not text or len(text) > MAP_ID_LIMIT or any(not (ch.isalnum() or ch in "_-") for ch in text):
        raise ValueError("Choose a map for this note.")
    return text


def _point(x: object, y: object) -> tuple[float, float]:
    try:
        px, py = float(x), float(y)
    except (TypeError, ValueError) as exc:
        raise ValueError("Place the note on the map.") from exc
    if not math.isfinite(px) or not math.isfinite(py) or abs(px) > 100000 or abs(py) > 100000:
        raise ValueError("Place the note on the map.")
    return round(px, 2), round(py, 2)


def _note(value: object) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) > NOTE_LIMIT:
        raise ValueError("That note is too long.")
    return text


def _row(row: sqlite3.Row) -> dict:
    return {"id": int(row["id"]), "map": row["map_id"], "x": float(row["x"]), "y": float(row["y"]), "note": row["note"] or ""}


def list_map_notes(conn: sqlite3.Connection) -> list[dict]:
    ensure_map_note_tables(conn)
    rows = conn.execute("SELECT id, map_id, x, y, note FROM map_notes ORDER BY id").fetchall()
    return [_row(row) for row in rows]


def save_map_note(conn: sqlite3.Connection, options: dict | None = None) -> dict:
    ensure_map_note_tables(conn)
    options = options or {}
    note = _note(options.get("note"))
    now = utc_now()
    note_id = options.get("id")
    if note_id in (None, ""):
        map_id = _map_id(options.get("map"))
        x, y = _point(options.get("x"), options.get("y"))
        cur = conn.execute(
            "INSERT INTO map_notes (map_id, x, y, note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (map_id, x, y, note, now, now),
        )
        conn.commit()
        row = conn.execute("SELECT id, map_id, x, y, note FROM map_notes WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _row(row)
    try:
        note_id = int(note_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("That note marker is missing.") from exc
    row = conn.execute("SELECT id, map_id, x, y, note FROM map_notes WHERE id = ?", (note_id,)).fetchone()
    if row is None:
        raise ValueError("That note marker is missing.")
    x, y = float(row["x"]), float(row["y"])
    if "x" in options or "y" in options:
        x, y = _point(options.get("x", x), options.get("y", y))
    conn.execute(
        "UPDATE map_notes SET x = ?, y = ?, note = ?, updated_at = ? WHERE id = ?",
        (x, y, note, now, note_id),
    )
    conn.commit()
    saved = conn.execute("SELECT id, map_id, x, y, note FROM map_notes WHERE id = ?", (note_id,)).fetchone()
    return _row(saved)


def delete_map_note(conn: sqlite3.Connection, note_id: object) -> None:
    ensure_map_note_tables(conn)
    try:
        note_id = int(note_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("That note marker is missing.") from exc
    cur = conn.execute("DELETE FROM map_notes WHERE id = ?", (note_id,))
    conn.commit()
    if cur.rowcount < 1:
        raise ValueError("That note marker is missing.")
