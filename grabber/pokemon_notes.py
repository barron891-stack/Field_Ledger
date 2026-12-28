"""Local Pokémon notes. These stay on this computer and are never drafted or published."""

from __future__ import annotations

import sqlite3

from grabber.availability import availability_for, normalize_place
from grabber.store import utc_now

SPAWN_NOTES = """
CREATE TABLE IF NOT EXISTS pokemon_spawn_notes (
    species TEXT NOT NULL,
    spawn_key TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (species, spawn_key)
)
"""
FREE_NOTES = """
CREATE TABLE IF NOT EXISTS pokemon_free_notes (
    id INTEGER PRIMARY KEY,
    species TEXT NOT NULL,
    note TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
"""
SEEDED = """
CREATE TABLE IF NOT EXISTS pokemon_notes_seeded (
    species TEXT PRIMARY KEY,
    seeded_at TEXT NOT NULL
)
"""


def spawn_key(location: str, method: str) -> str:
    place = normalize_place(location)
    how = " ".join(str(method or "").split())
    return f"{place}\t{how}"


def remap_spawn_note_places(conn: sqlite3.Connection, species: str = "") -> None:
    """Move saved spawn notes onto the current place name, such as Union Cave for Union Cave F1."""
    ensure_pokemon_note_tables(conn)
    if species:
        rows = conn.execute(
            "SELECT species, spawn_key, note, updated_at FROM pokemon_spawn_notes WHERE species = ? COLLATE NOCASE",
            (species,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT species, spawn_key, note, updated_at FROM pokemon_spawn_notes",
        ).fetchall()
    for row in rows:
        old_key = str(row["spawn_key"] or "")
        place, _, method = old_key.partition("\t")
        new_key = spawn_key(place, method)
        if new_key == old_key:
            continue
        existing = conn.execute(
            """
            SELECT note FROM pokemon_spawn_notes
            WHERE species = ? COLLATE NOCASE AND spawn_key = ?
            """,
            (row["species"], new_key),
        ).fetchone()
        if existing is None:
            conn.execute(
                """
                UPDATE pokemon_spawn_notes
                SET spawn_key = ?
                WHERE species = ? COLLATE NOCASE AND spawn_key = ?
                """,
                (new_key, row["species"], old_key),
            )
            continue
        kept = " ".join(str(existing["note"] or "").split()) or " ".join(str(row["note"] or "").split())
        conn.execute(
            """
            UPDATE pokemon_spawn_notes
            SET note = ?, updated_at = ?
            WHERE species = ? COLLATE NOCASE AND spawn_key = ?
            """,
            (kept, row["updated_at"] or utc_now(), row["species"], new_key),
        )
        conn.execute(
            "DELETE FROM pokemon_spawn_notes WHERE species = ? COLLATE NOCASE AND spawn_key = ?",
            (row["species"], old_key),
        )
    conn.commit()


def ensure_pokemon_note_tables(conn: sqlite3.Connection) -> None:
    conn.execute(SPAWN_NOTES)
    conn.execute(FREE_NOTES)
    conn.execute(SEEDED)
    conn.commit()


def _species_name(conn: sqlite3.Connection, species: str) -> str:
    name = " ".join(str(species or "").split())
    if not name:
        return ""
    row = conn.execute(
        "SELECT species FROM pokedex_info WHERE species = ? COLLATE NOCASE",
        (name,),
    ).fetchone()
    return str(row["species"]) if row else name


def seed_pokemon_notes(conn: sqlite3.Connection, species: str) -> str:
    """Copy journal notes into the local notes tables the first time a Pokémon is opened."""
    ensure_pokemon_note_tables(conn)
    name = _species_name(conn, species)
    if not name:
        return ""
    remap_spawn_note_places(conn, name)
    seeded = conn.execute(
        "SELECT species FROM pokemon_notes_seeded WHERE species = ? COLLATE NOCASE",
        (name,),
    ).fetchone()
    journal = availability_for(name)
    stamp = utc_now()
    existing = {
        str(row["spawn_key"])
        for row in conn.execute(
            "SELECT spawn_key FROM pokemon_spawn_notes WHERE species = ? COLLATE NOCASE",
            (name,),
        )
    }
    for spawn in journal.get("spawns") or []:
        note = " ".join(str(spawn.get("notes") or "").split())
        key = spawn_key(spawn.get("location") or "", spawn.get("method") or "")
        if not note or key in existing:
            continue
        conn.execute(
            """
            INSERT OR IGNORE INTO pokemon_spawn_notes (species, spawn_key, note, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (name, key, note, stamp),
        )
        existing.add(key)
    if not seeded:
        for note in journal.get("notes") or []:
            text = " ".join(str(note or "").split())
            if not text:
                continue
            conn.execute(
                """
                INSERT INTO pokemon_free_notes (species, note, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (name, text, stamp, stamp),
            )
        conn.execute(
            "INSERT OR IGNORE INTO pokemon_notes_seeded (species, seeded_at) VALUES (?, ?)",
            (name, stamp),
        )
    conn.commit()
    return name


def spawn_note_map(conn: sqlite3.Connection, species: str) -> dict[str, str]:
    name = seed_pokemon_notes(conn, species)
    rows = conn.execute(
        "SELECT spawn_key, note FROM pokemon_spawn_notes WHERE species = ? COLLATE NOCASE",
        (name,),
    ).fetchall()
    return {str(row["spawn_key"]): str(row["note"] or "") for row in rows}


def free_notes(conn: sqlite3.Connection, species: str) -> list[dict]:
    name = seed_pokemon_notes(conn, species)
    rows = conn.execute(
        """
        SELECT id, note FROM pokemon_free_notes
        WHERE species = ? COLLATE NOCASE
        ORDER BY id
        """,
        (name,),
    ).fetchall()
    return [{"id": int(row["id"]), "note": str(row["note"] or "")} for row in rows]


def local_notes_payload(conn: sqlite3.Connection, species: str) -> dict:
    notes = spawn_note_map(conn, species)
    journal = availability_for(species)
    spawns = []
    for spawn in journal.get("spawns") or []:
        key = spawn_key(spawn.get("location") or "", spawn.get("method") or "")
        spawns.append({
            "location": spawn.get("location") or "",
            "method": spawn.get("method") or "",
            "times": list(spawn.get("times") or []),
            "notes": notes.get(key, ""),
            "spawn_key": key,
        })
    return {
        "spawns": spawns,
        "notes": free_notes(conn, species),
        "spawn_notes": [
            {
                "spawn_key": key,
                "location": key.split("\t", 1)[0],
                "method": key.split("\t", 1)[1] if "\t" in key else "",
                "note": note,
            }
            for key, note in notes.items()
            if note
        ],
    }


def notes_search_text(conn: sqlite3.Connection, species: str) -> str:
    payload = local_notes_payload(conn, species)
    parts = [row["note"] for row in payload["notes"]]
    parts.extend(row["note"] for row in payload["spawn_notes"])
    return " ".join(part for part in parts if part)


def save_spawn_note(conn: sqlite3.Connection, species: str, location: str, method: str, note: str) -> str:
    name = seed_pokemon_notes(conn, species)
    if not name:
        raise ValueError("Choose a Pokémon first.")
    text = " ".join(str(note or "").split())
    key = spawn_key(location, method)
    if not key.strip("\t"):
        raise ValueError("Choose a spawn location first.")
    conn.execute(
        """
        INSERT INTO pokemon_spawn_notes (species, spawn_key, note, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(species, spawn_key) DO UPDATE SET note = excluded.note, updated_at = excluded.updated_at
        """,
        (name, key, text, utc_now()),
    )
    conn.commit()
    return name


def add_free_note(conn: sqlite3.Connection, species: str, note: str) -> str:
    name = seed_pokemon_notes(conn, species)
    text = " ".join(str(note or "").split())
    if not name:
        raise ValueError("Choose a Pokémon first.")
    if not text:
        raise ValueError("Enter a note.")
    stamp = utc_now()
    conn.execute(
        """
        INSERT INTO pokemon_free_notes (species, note, created_at, updated_at)
        VALUES (?, ?, ?, ?)
        """,
        (name, text, stamp, stamp),
    )
    conn.commit()
    return name


def save_free_note(conn: sqlite3.Connection, note_id: int, note: str) -> str:
    ensure_pokemon_note_tables(conn)
    text = " ".join(str(note or "").split())
    if not text:
        raise ValueError("Enter a note.")
    row = conn.execute("SELECT species FROM pokemon_free_notes WHERE id = ?", (int(note_id),)).fetchone()
    if row is None:
        raise ValueError("That note is no longer saved.")
    conn.execute(
        "UPDATE pokemon_free_notes SET note = ?, updated_at = ? WHERE id = ?",
        (text, utc_now(), int(note_id)),
    )
    conn.commit()
    return str(row["species"])


def delete_free_note(conn: sqlite3.Connection, note_id: int) -> str:
    ensure_pokemon_note_tables(conn)
    row = conn.execute("SELECT species FROM pokemon_free_notes WHERE id = ?", (int(note_id),)).fetchone()
    if row is None:
        raise ValueError("That note is no longer saved.")
    conn.execute("DELETE FROM pokemon_free_notes WHERE id = ?", (int(note_id),))
    conn.commit()
    return str(row["species"])
