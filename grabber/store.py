"""SQLite storage for observed game facts."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    patch TEXT NOT NULL,
    session_file TEXT,
    kind TEXT NOT NULL,
    subject TEXT NOT NULL,
    summary TEXT NOT NULL,
    fields_json TEXT NOT NULL DEFAULT '{}',
    evidence TEXT,
    status TEXT NOT NULL DEFAULT 'raw',
    fingerprint TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS file_cursor (
    path TEXT PRIMARY KEY,
    offset INTEGER NOT NULL,
    last_map TEXT
);

CREATE TABLE IF NOT EXISTS tracker_state (
    path TEXT PRIMARY KEY,
    snapshot_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wiki_pages (
    title TEXT PRIMARY KEY,
    categories TEXT NOT NULL DEFAULT '[]',
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS item_info (
    item TEXT PRIMARY KEY,
    description TEXT NOT NULL DEFAULT '',
    thumbnail TEXT,
    wiki_page TEXT NOT NULL DEFAULT '',
    thumbnail_source TEXT,
    thumbnail_rank INTEGER NOT NULL DEFAULT 0,
    category TEXT NOT NULL DEFAULT '',
    sell_value INTEGER,
    shops TEXT NOT NULL DEFAULT '[]',
    first_seen_at TEXT,
    media_license TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS shop_services (
    store TEXT NOT NULL,
    offer TEXT NOT NULL,
    cost INTEGER,
    note TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (store, offer)
);
"""


def connect(db_path: Path, *, prepare: bool = True, check_same_thread: bool = True) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=15, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA journal_mode=WAL")
    if not prepare:
        return conn
    conn.executescript(SCHEMA)
    _ensure_item_info_columns(conn)
    from grabber.skills import ensure_skill_tables

    ensure_skill_tables(conn)
    from grabber.pokedex import ensure_pokedex_tables

    ensure_pokedex_tables(conn)
    from grabber.moves import ensure_move_tables, park_incomplete_moves

    ensure_move_tables(conn)
    park_incomplete_moves(conn, db_path)
    from grabber.wiki_cache import ensure_cache_table

    ensure_cache_table(conn)
    from grabber.starter import apply_starter

    apply_starter(conn, db_path)
    from grabber.spoilers import backfill_encountered, backfill_spoilers, ensure_spoiler_tables
    from grabber.shunting import ensure_shunt_tables

    ensure_spoiler_tables(conn)
    ensure_shunt_tables(conn)
    from grabber.pokemon_notes import ensure_pokemon_note_tables

    ensure_pokemon_note_tables(conn)
    from grabber.map_notes import ensure_map_note_tables

    ensure_map_note_tables(conn)
    from grabber.map_pins import ensure_map_pin_tables

    ensure_map_pin_tables(conn)
    from grabber.map_traces import ensure_map_trace_tables

    ensure_map_trace_tables(conn)
    _ensure_lookup_indexes(conn)
    _reset_item_wiki_pages(conn)
    backfill_encountered(conn)
    backfill_spoilers(conn)
    return conn


def _reset_item_wiki_pages(conn: sqlite3.Connection) -> None:
    """Point any older custom item wiki page back at the item's own name."""
    stale = [
        row["item"]
        for row in conn.execute("SELECT item, wiki_page FROM item_info WHERE wiki_page != ''")
        if row["wiki_page"].strip().casefold() != row["item"].strip().casefold()
    ]
    if not stale:
        return
    pages = {row["title"].casefold(): row["title"] for row in conn.execute("SELECT title FROM wiki_pages")}
    conn.executemany(
        "UPDATE item_info SET wiki_page = ? WHERE item = ?",
        [(pages.get(item.strip().casefold(), item.strip()), item) for item in stale],
    )
    conn.commit()


def _ensure_lookup_indexes(conn: sqlite3.Connection) -> None:
    """Case-insensitive lookups cannot use the normal primary-key indexes."""
    conn.executescript(
        """
        CREATE INDEX IF NOT EXISTS item_info_item_nocase ON item_info(item COLLATE NOCASE);
        CREATE INDEX IF NOT EXISTS wiki_item_cache_title_nocase ON wiki_item_cache(title COLLATE NOCASE);
        CREATE INDEX IF NOT EXISTS skill_unlocks_item_nocase ON skill_unlocks(item COLLATE NOCASE);
        CREATE INDEX IF NOT EXISTS skill_info_skill_nocase ON skill_info(skill COLLATE NOCASE);
        CREATE INDEX IF NOT EXISTS pokedex_info_species_nocase ON pokedex_info(species COLLATE NOCASE);
        CREATE INDEX IF NOT EXISTS move_info_name_nocase ON move_info(name COLLATE NOCASE);
        CREATE INDEX IF NOT EXISTS events_kind_id ON events(kind, id);
        """
    )


def _ensure_item_info_columns(conn: sqlite3.Connection) -> None:
    columns = {row[1] for row in conn.execute("PRAGMA table_info(item_info)")}
    if "thumbnail_source" not in columns:
        conn.execute("ALTER TABLE item_info ADD COLUMN thumbnail_source TEXT")
    if "thumbnail_rank" not in columns:
        conn.execute("ALTER TABLE item_info ADD COLUMN thumbnail_rank INTEGER NOT NULL DEFAULT 0")
    if "category" not in columns:
        conn.execute("ALTER TABLE item_info ADD COLUMN category TEXT NOT NULL DEFAULT ''")
    if "sell_value" not in columns:
        conn.execute("ALTER TABLE item_info ADD COLUMN sell_value INTEGER")
    if "shops" not in columns:
        conn.execute("ALTER TABLE item_info ADD COLUMN shops TEXT NOT NULL DEFAULT '[]'")
    if "first_seen_at" not in columns:
        conn.execute("ALTER TABLE item_info ADD COLUMN first_seen_at TEXT")
    if "media_license" not in columns:
        conn.execute("ALTER TABLE item_info ADD COLUMN media_license TEXT NOT NULL DEFAULT ''")
    conn.execute(
        """
        UPDATE item_info
        SET thumbnail_source = 'user'
        WHERE thumbnail IS NOT NULL AND thumbnail != ''
          AND (thumbnail_source IS NULL OR thumbnail_source = '')
        """
    )
    conn.commit()


_CONNECTION_STATE: dict[int, dict] = {}


def connection_state(conn: sqlite3.Connection) -> dict:
    """Scratch space for one open database connection.

    sqlite3.Connection cannot store custom attributes, so caches live here.
    """
    key = id(conn)
    state = _CONNECTION_STATE.get(key)
    if state is None or state.get("_conn") is not conn:
        state = {"_conn": conn}
        _CONNECTION_STATE[key] = state
    return state


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def insert_event(
    conn: sqlite3.Connection,
    *,
    patch: str,
    session_file: str | None,
    kind: str,
    subject: str,
    summary: str,
    fields: dict | None = None,
    evidence: str | None = None,
    status: str = "raw",
    fingerprint: str,
) -> int | None:
    """Insert a fact. Return the new row id, or None when it is already stored."""
    fields = stamp_picture_mode(conn, dict(fields or {}), evidence)
    cur = conn.execute(
        """
        INSERT INTO events (
            created_at, patch, session_file, kind, subject, summary,
            fields_json, evidence, status, fingerprint
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(fingerprint) DO NOTHING
        """,
        (
            utc_now(),
            patch,
            session_file,
            kind,
            subject,
            summary,
            json.dumps(fields, ensure_ascii=False),
            evidence,
            recorded_status(conn, status),
            fingerprint,
        ),
    )
    if cur.rowcount != 1:
        return None
    from grabber.spoilers import note_event_encounters

    note_event_encounters(conn, kind, subject, fields)
    return int(cur.lastrowid)


PLAYER_MODE = "player"
EDITOR_MODE = "editor"
PICTURE_RETENTION = {
    "none": 0,
    "1h": 60 * 60,
    "1d": 24 * 60 * 60,
    "3d": 3 * 24 * 60 * 60,
}


def app_mode(conn: sqlite3.Connection) -> str:
    mode = get_setting(conn, "app_mode", PLAYER_MODE)
    return PLAYER_MODE if mode == PLAYER_MODE else EDITOR_MODE


def player_mode(conn: sqlite3.Connection) -> bool:
    return app_mode(conn) == PLAYER_MODE


def picture_retention_key(conn: sqlite3.Connection) -> str:
    key = get_setting(conn, "picture_retention", "1d")
    return key if key in PICTURE_RETENTION else "1d"


def picture_retention_seconds(conn: sqlite3.Connection) -> int:
    return PICTURE_RETENTION[picture_retention_key(conn)]


def preserve_editor_photos(conn: sqlite3.Connection) -> bool:
    return get_setting(conn, "preserve_editor_photos", "1") != "0"


def stamp_picture_mode(conn: sqlite3.Connection, fields: dict, evidence: str | None = None) -> dict:
    """Mark a saved log picture with the mode that created it."""
    if not isinstance(fields, dict):
        return {}
    pictured = bool(evidence and str(evidence).lower().endswith((".png", ".webp")))
    pictured = pictured or any(fields.get(key) for key in ("screenshot", "action_screenshot", "loot_screenshot"))
    if pictured and fields.get("picture_mode") not in {PLAYER_MODE, EDITOR_MODE}:
        fields["picture_mode"] = app_mode(conn)
    return fields


def backfill_editor_picture_marks(conn: sqlite3.Connection) -> int:
    """Treat pictures saved before mode marks as editor photos."""
    changed = 0
    rows = conn.execute("SELECT id, evidence, fields_json FROM events").fetchall()
    for row in rows:
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            fields = {}
        if not isinstance(fields, dict):
            fields = {}
        pictured = bool(row["evidence"] and str(row["evidence"]).lower().endswith((".png", ".webp")))
        pictured = pictured or any(fields.get(key) for key in ("screenshot", "action_screenshot", "loot_screenshot"))
        if not pictured or fields.get("picture_mode") in {PLAYER_MODE, EDITOR_MODE}:
            continue
        fields["picture_mode"] = EDITOR_MODE
        conn.execute(
            "UPDATE events SET fields_json = ? WHERE id = ?",
            (json.dumps(fields, ensure_ascii=False), row["id"]),
        )
        changed += 1
    if changed:
        conn.commit()
    return changed


def recorded_status(conn: sqlite3.Connection, status: str) -> str:
    """Player mode keeps new log rows raw. Editor mode keeps the requested status."""
    if status == "confirmed" and player_mode(conn):
        return "raw"
    return status


def get_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return default if row is None else row["value"]


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        """
        INSERT INTO settings (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, value),
    )
    conn.commit()


def auto_screenshot_kinds(conn: sqlite3.Connection) -> set[str]:
    raw = get_setting(conn, "auto_screenshot", "[]")
    try:
        kinds = json.loads(raw)
    except json.JSONDecodeError:
        return set()
    if not isinstance(kinds, list):
        return set()
    return {str(kind) for kind in kinds}


def set_auto_screenshot_kinds(conn: sqlite3.Connection, kinds: set[str]) -> None:
    set_setting(conn, "auto_screenshot", json.dumps(sorted(kinds)))


def upsert_summary(
    conn: sqlite3.Connection,
    *,
    patch: str,
    session_file: str,
    captures: int,
    battles: int,
    fingerprint: str,
) -> None:
    summary = (
        f"Capture rooms opened: {captures}. "
        f"Other battle rooms opened: {battles}. "
        "The log has no species, level, move, XP, or item data."
    )
    fields = {"captures": captures, "battles": battles}
    existing = conn.execute(
        "SELECT id, status FROM events WHERE fingerprint = ?", (fingerprint,)
    ).fetchone()
    if existing:
        status = existing["status"]
        if status == "raw":
            status = recorded_status(conn, "confirmed")
        conn.execute(
            """
            UPDATE events
            SET summary = ?, fields_json = ?, patch = ?, status = ?
            WHERE fingerprint = ?
            """,
            (summary, json.dumps(fields), patch, status, fingerprint),
        )
        return
    insert_event(
        conn,
        patch=patch,
        session_file=session_file,
        kind="session",
        subject="Session log",
        summary=summary,
        fields=fields,
        evidence=session_file,
        status="confirmed",
        fingerprint=fingerprint,
    )


def confirm_session_rows(conn: sqlite3.Connection) -> int:
    """Confirm saved session rows in Editor mode. They have no species, XP, or items."""
    if player_mode(conn):
        return 0
    cur = conn.execute(
        "UPDATE events SET status = 'confirmed' WHERE kind = 'session' AND status = 'raw'"
    )
    conn.commit()
    return cur.rowcount


def delete_events(conn: sqlite3.Connection, event_ids: list[int]) -> None:
    conn.executemany("DELETE FROM events WHERE id = ?", [(event_id,) for event_id in event_ids])


def update_event(
    conn: sqlite3.Connection,
    event_id: int,
    *,
    subject: str,
    summary: str,
    fields: dict,
    evidence: str | None = None,
) -> None:
    fields = stamp_picture_mode(conn, dict(fields or {}), evidence)
    if evidence is None:
        conn.execute(
            """
            UPDATE events
            SET subject = ?, summary = ?, fields_json = ?
            WHERE id = ?
            """,
            (subject, summary, json.dumps(fields, ensure_ascii=False), event_id),
        )
        return
    conn.execute(
        """
        UPDATE events
        SET subject = ?, summary = ?, fields_json = ?, evidence = ?
        WHERE id = ?
        """,
        (subject, summary, json.dumps(fields, ensure_ascii=False), evidence, event_id),
    )


def set_status(conn: sqlite3.Connection, event_ids: list[int], status: str) -> None:
    if status not in {"confirmed", "rejected", "raw", "user"}:
        raise ValueError(status)
    conn.executemany(
        "UPDATE events SET status = ? WHERE id = ?",
        [(status, event_id) for event_id in event_ids],
    )


def list_events(conn: sqlite3.Connection, status: str | None = None) -> list[sqlite3.Row]:
    if status and status != "all":
        return list(
            conn.execute(
                """
                SELECT * FROM events
                WHERE status = ?
                ORDER BY id DESC
                """,
                (status,),
            )
        )
    return list(conn.execute("SELECT * FROM events ORDER BY id DESC"))


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute(
        """
        SELECT kind, status, COUNT(*) AS n
        FROM events
        GROUP BY kind, status
        """
    ).fetchall()
    out = {"events": 0}
    for row in rows:
        out["events"] += row["n"]
        out[f"{row['kind']}:{row['status']}"] = row["n"]
    return out
