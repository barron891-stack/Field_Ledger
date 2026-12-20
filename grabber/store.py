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


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    _ensure_item_info_columns(conn)
    from grabber.wiki_cache import ensure_cache_table

    ensure_cache_table(conn)
    from grabber.starter import apply_starter

    apply_starter(conn, db_path)
    return conn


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
            json.dumps(fields or {}, ensure_ascii=False),
            evidence,
            status,
            fingerprint,
        ),
    )
    if cur.rowcount != 1:
        return None
    return int(cur.lastrowid)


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
        "SELECT id FROM events WHERE fingerprint = ?", (fingerprint,)
    ).fetchone()
    if existing:
        conn.execute(
            """
            UPDATE events
            SET summary = ?, fields_json = ?, patch = ?
            WHERE fingerprint = ?
            """,
            (summary, json.dumps(fields), patch, fingerprint),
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
        fingerprint=fingerprint,
    )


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
