"""Save skill details and the item unlocks shown in the skills panel."""

from __future__ import annotations

import re
import sqlite3
from difflib import SequenceMatcher
from pathlib import Path

_SAFE_SKILL = re.compile(r"[^\w .()-]+", re.UNICODE)


def ensure_skill_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS skill_info (
            skill TEXT PRIMARY KEY,
            category TEXT NOT NULL DEFAULT '',
            dominion TEXT NOT NULL DEFAULT '',
            tools TEXT NOT NULL DEFAULT '',
            station TEXT NOT NULL DEFAULT '',
            nodes TEXT NOT NULL DEFAULT '',
            passive_buffs TEXT NOT NULL DEFAULT '',
            passive_effects TEXT NOT NULL DEFAULT '',
            general_info TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS skill_unlocks (
            skill TEXT NOT NULL,
            item TEXT NOT NULL,
            level INTEGER,
            kind TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (skill, item)
        )
        """
    )


def skill_thumb_folder(db_path: Path) -> Path:
    folder = Path(db_path).parent / "skill_thumbs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def skill_thumbnail_path(db_path: Path, skill: str) -> Path:
    safe = _SAFE_SKILL.sub("", skill or "").strip() or "skill"
    return skill_thumb_folder(db_path) / f"{safe}.png"


def skill_thumbnail(db_path: Path, skill: str) -> str:
    path = skill_thumbnail_path(db_path, skill)
    return str(path) if path.is_file() else ""


def connection_db_path(conn) -> Path:
    row = conn.execute("PRAGMA database_list").fetchone()
    if row is None:
        raise RuntimeError("No grabber database is open.")
    path = row["file"] if isinstance(row, sqlite3.Row) else row[2]
    return Path(path)


def skill_record(conn, skill: str) -> dict:
    ensure_skill_tables(conn)
    row = conn.execute("SELECT * FROM skill_info WHERE skill = ? COLLATE NOCASE", (skill,)).fetchone()
    if row is None:
        return {
            "skill": skill,
            "category": "",
            "dominion": "",
            "tools": "",
            "station": "",
            "nodes": "",
            "passive_buffs": "",
            "passive_effects": "",
            "general_info": "",
            "unlocks": [],
        }
    record = dict(row)
    record["unlocks"] = skill_unlocks(conn, record["skill"])
    return record


def skill_unlocks(conn, skill: str) -> list[dict]:
    ensure_skill_tables(conn)
    rows = conn.execute(
        """
        SELECT item, level, kind, description
        FROM skill_unlocks
        WHERE skill = ? COLLATE NOCASE
        ORDER BY level IS NULL, level, item COLLATE NOCASE
        """,
        (skill,),
    ).fetchall()
    return [dict(row) for row in rows]


def skill_catalog(conn) -> list[dict]:
    ensure_skill_tables(conn)
    rows = conn.execute(
        """
        SELECT skill, category, general_info
        FROM skill_info
        ORDER BY skill COLLATE NOCASE
        """
    ).fetchall()
    catalog = []
    for row in rows:
        unlocks = skill_unlocks(conn, row["skill"])
        catalog.append(
            {
                "skill": row["skill"],
                "category": row["category"],
                "unlocks": len(unlocks),
                "general_info": row["general_info"],
            }
        )
    return catalog


def base_skill_item(item: str) -> str:
    """Return the unlock item behind a bronze or silver quality name."""
    name = " ".join((item or "").split())
    folded = name.casefold()
    for suffix in (" bronze quality", " silver quality"):
        if folded.endswith(suffix):
            return name[: -len(suffix)].strip()
    return name


def item_skill_unlocks(conn, item: str) -> list[dict]:
    """Return the skills that unlock this item, with the level requirement."""
    ensure_skill_tables(conn)
    names = []
    for candidate in (item, base_skill_item(item)):
        key = " ".join((candidate or "").split())
        if key and key.casefold() not in {name.casefold() for name in names}:
            names.append(key)
    for name in names:
        rows = conn.execute(
            """
            SELECT skill, item, level, kind
            FROM skill_unlocks
            WHERE item = ? COLLATE NOCASE
            ORDER BY skill COLLATE NOCASE, level
            """,
            (name,),
        ).fetchall()
        if rows:
            return [dict(row) for row in rows]
    return []


def item_skill_unlock_text(conn, item: str) -> str:
    lines = []
    for row in item_skill_unlocks(conn, item):
        level = row.get("level")
        if isinstance(level, int):
            lines.append(f"{row['skill']} — Level {level}")
        else:
            lines.append(row["skill"])
    return "\n".join(lines)


def save_skill_scan(conn, found: dict) -> str:
    """Save the open skill's general info or the unlocks currently on screen."""
    ensure_skill_tables(conn)
    skill = " ".join(str(found.get("skill") or "").split())
    if not skill:
        raise ValueError("No skill name was read.")
    skill = _canonical_saved_skill_name(skill)
    current = skill_record(conn, skill)
    saved_skill = current["skill"] or skill
    if saved_skill != skill and _canonical_saved_skill_name(saved_skill) == skill:
        conn.execute(
            "UPDATE skill_unlocks SET skill = ? WHERE skill = ? COLLATE NOCASE",
            (skill, saved_skill),
        )
        conn.execute(
            "UPDATE skill_info SET skill = ? WHERE skill = ? COLLATE NOCASE",
            (skill, saved_skill),
        )
        saved_skill = skill
        current = skill_record(conn, saved_skill)
    category = str(found.get("category") or current["category"] or "")
    info = found.get("info") if isinstance(found.get("info"), dict) else {}
    general_info = str(found.get("general_info") or current["general_info"] or "")
    conn.execute(
        """
        INSERT INTO skill_info (
            skill, category, dominion, tools, station, nodes, passive_buffs, passive_effects, general_info
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(skill) DO UPDATE SET
            category = CASE WHEN excluded.category != '' THEN excluded.category ELSE skill_info.category END,
            dominion = CASE WHEN excluded.dominion != '' THEN excluded.dominion ELSE skill_info.dominion END,
            tools = CASE WHEN excluded.tools != '' THEN excluded.tools ELSE skill_info.tools END,
            station = CASE WHEN excluded.station != '' THEN excluded.station ELSE skill_info.station END,
            nodes = CASE WHEN excluded.nodes != '' THEN excluded.nodes ELSE skill_info.nodes END,
            passive_buffs = CASE WHEN excluded.passive_buffs != '' THEN excluded.passive_buffs ELSE skill_info.passive_buffs END,
            passive_effects = CASE WHEN excluded.passive_effects != '' THEN excluded.passive_effects ELSE skill_info.passive_effects END,
            general_info = CASE WHEN excluded.general_info != '' THEN excluded.general_info ELSE skill_info.general_info END
        """,
        (
            saved_skill,
            category,
            str(info.get("dominion") or ""),
            str(info.get("tools") or ""),
            str(info.get("station") or ""),
            str(info.get("nodes") or ""),
            str(info.get("passive_buffs") or ""),
            str(info.get("passive_effects") or ""),
            general_info,
        ),
    )
    existing = {
        row["item"].casefold(): row.get("description") or ""
        for row in skill_unlocks(conn, saved_skill)
    }
    for unlock in found.get("unlocks") or []:
        item = " ".join(str(unlock.get("item") or "").split())
        level = unlock.get("level")
        if not item:
            continue
        if level is not None and (not isinstance(level, int) or level < 1):
            continue
        previous = existing.get(item.casefold(), "")
        incoming = str(unlock.get("description") or "")
        description = _kept_unlock_description(previous, incoming)
        if previous and description != " ".join(previous.split()) and _misreads_catalog_text(conn, previous, incoming):
            description = " ".join(previous.split())
        conn.execute(
            """
            INSERT INTO skill_unlocks (skill, item, level, kind, description)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(skill, item) DO UPDATE SET
                level = CASE WHEN excluded.level IS NOT NULL THEN excluded.level ELSE skill_unlocks.level END,
                kind = CASE WHEN excluded.kind != '' THEN excluded.kind ELSE skill_unlocks.kind END,
                description = CASE WHEN excluded.description != '' THEN excluded.description ELSE skill_unlocks.description END
            """,
            (
                saved_skill,
                item,
                level,
                str(unlock.get("kind") or ""),
                description,
            ),
        )
    conn.commit()
    from grabber.spoilers import mark_encountered

    mark_encountered(conn, "skill", saved_skill)
    return saved_skill


def _saved_skill_name(conn, skill: str) -> str:
    row = conn.execute("SELECT skill FROM skill_info WHERE skill = ? COLLATE NOCASE", (skill or "",)).fetchone()
    return str(row[0]) if row else ""


def save_skill_details(conn, skill: str, category: str, general_info: str, new_skill: str = "") -> str:
    """Save a hand-edited skill name, category, and general info."""
    ensure_skill_tables(conn)
    saved_skill = _saved_skill_name(conn, skill)
    if not saved_skill:
        raise ValueError("Choose a saved skill first.")
    renamed = " ".join((new_skill or saved_skill).split())
    if not renamed:
        raise ValueError("Enter the skill name.")
    if renamed.casefold() != saved_skill.casefold():
        clash = _saved_skill_name(conn, renamed)
        if clash:
            raise ValueError(f"{clash} is already saved.")
        conn.execute(
            "UPDATE skill_unlocks SET skill = ? WHERE skill = ? COLLATE NOCASE",
            (renamed, saved_skill),
        )
        conn.execute(
            "UPDATE skill_info SET skill = ? WHERE skill = ? COLLATE NOCASE",
            (renamed, saved_skill),
        )
        saved_skill = renamed
    elif renamed != saved_skill:
        conn.execute(
            "UPDATE skill_unlocks SET skill = ? WHERE skill = ? COLLATE NOCASE",
            (renamed, saved_skill),
        )
        conn.execute(
            "UPDATE skill_info SET skill = ? WHERE skill = ? COLLATE NOCASE",
            (renamed, saved_skill),
        )
        saved_skill = renamed
    info_text = (general_info or "").strip()
    conn.execute(
        """
        UPDATE skill_info
        SET category = ?, general_info = ?
        WHERE skill = ? COLLATE NOCASE
        """,
        (" ".join((category or "").split()), info_text, saved_skill),
    )
    conn.commit()
    return saved_skill


def _kept_unlock_description(old: str, new: str) -> str:
    previous = " ".join((old or "").split())
    incoming = " ".join((new or "").split())
    if not incoming:
        return previous
    if previous and _unlock_description_score(incoming) + 4 < _unlock_description_score(previous):
        return previous
    return incoming


def _misreads_catalog_text(conn, old: str, new: str) -> bool:
    """True when a scan looks like a rough rereading of saved text an item confirms."""
    previous = " ".join((old or "").split()).casefold()
    incoming = " ".join((new or "").split()).casefold()
    if not previous or not incoming or previous == incoming or len(incoming) > len(previous) + 10:
        return False
    if SequenceMatcher(None, incoming, previous[: len(incoming) + 6]).ratio() < 0.6:
        return False
    try:
        rows = conn.execute("SELECT description FROM item_info WHERE description != ''").fetchall()
    except sqlite3.OperationalError:
        return False
    return any(" ".join(str(row[0]).split()).casefold() == previous for row in rows)


def _unlock_description_score(text: str) -> int:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return 0
    letters = sum(char.isalpha() for char in cleaned)
    words = [word.strip(".,;:'\"") for word in cleaned.split() if word.strip(".,;:'\"")]
    common = {"a", "an", "of", "to", "in", "on", "or", "it", "is", "at", "by", "as"}
    junk = sum(1 for word in words if len(word) <= 2 and word.casefold() not in common)
    return letters - junk * 4


def _canonical_saved_skill_name(name: str) -> str:
    words = []
    for word in " ".join((name or "").split()).split():
        if any(char.isupper() for char in word[1:]):
            words.append(word[:1].upper() + word[1:].lower())
        else:
            words.append(word)
    return " ".join(words)


def saved_unlock_name(item: str, description: str = "", level=None, kind: str = "") -> str:
    """Return the name stored for an unlock, including Dig Sites and other non-item unlocks."""
    name = " ".join((item or "").split())
    if name:
        return name
    for line in (description or "").splitlines():
        cleaned = " ".join(line.split())
        if cleaned:
            return cleaned
    kind_name = " ".join((kind or "").split())
    if kind_name and isinstance(level, int):
        return f"{kind_name} level {level}"
    if kind_name:
        return kind_name
    if isinstance(level, int):
        return f"Level {level}"
    return ""


def add_skill_unlock(
    conn,
    skill: str,
    item: str,
    level,
    kind: str,
    description: str,
) -> str:
    """Add one unlock by hand when a scan missed it."""
    ensure_skill_tables(conn)
    row = conn.execute(
        "SELECT skill FROM skill_info WHERE skill = ? COLLATE NOCASE",
        (skill,),
    ).fetchone()
    if row is None:
        raise ValueError("Choose a saved skill first.")
    saved_skill = row["skill"]
    new_name = saved_unlock_name(item, description, level, kind)
    if not new_name:
        raise ValueError("Enter the unlock name, or fill in the level, kind, or description.")
    if level is not None and (not isinstance(level, int) or level < 1):
        raise ValueError("Level needs to be a whole number, or blank when there is no level requirement.")
    clash = conn.execute(
        """
        SELECT item FROM skill_unlocks
        WHERE skill = ? COLLATE NOCASE AND item = ? COLLATE NOCASE
        """,
        (saved_skill, new_name),
    ).fetchone()
    if clash is not None:
        raise ValueError(f"{saved_skill} already has {clash['item']}.")
    conn.execute(
        """
        INSERT INTO skill_unlocks (skill, item, level, kind, description)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            saved_skill,
            new_name,
            level,
            " ".join((kind or "").split()),
            (description or "").strip(),
        ),
    )
    conn.commit()
    return new_name


def save_skill_unlock(
    conn,
    skill: str,
    old_item: str,
    item: str,
    level,
    kind: str,
    description: str,
) -> str:
    """Save a hand-edited unlock, including a corrected item name."""
    ensure_skill_tables(conn)
    current = skill_record(conn, skill)
    saved_skill = current["skill"]
    if not saved_skill:
        raise ValueError("Choose a saved skill first.")
    old_name = " ".join((old_item or "").split())
    new_name = saved_unlock_name(item, description, level, kind)
    if not old_name:
        raise ValueError("Choose an unlock first.")
    if not new_name:
        raise ValueError("Enter the unlock name, or fill in the level, kind, or description.")
    if level is not None and (not isinstance(level, int) or level < 1):
        raise ValueError("Level needs to be a whole number, or blank when there is no level requirement.")
    row = conn.execute(
        """
        SELECT item FROM skill_unlocks
        WHERE skill = ? COLLATE NOCASE AND item = ? COLLATE NOCASE
        """,
        (saved_skill, old_name),
    ).fetchone()
    if row is None:
        raise ValueError(f"{old_name} is not saved for {saved_skill}.")
    if new_name.casefold() != row["item"].casefold():
        clash = conn.execute(
            """
            SELECT item FROM skill_unlocks
            WHERE skill = ? COLLATE NOCASE AND item = ? COLLATE NOCASE
            """,
            (saved_skill, new_name),
        ).fetchone()
        if clash is not None:
            raise ValueError(f"{saved_skill} already has {clash['item']}.")
    conn.execute(
        """
        UPDATE skill_unlocks
        SET item = ?, level = ?, kind = ?, description = ?
        WHERE skill = ? COLLATE NOCASE AND item = ? COLLATE NOCASE
        """,
        (
            new_name,
            level,
            " ".join((kind or "").split()),
            (description or "").strip(),
            saved_skill,
            row["item"],
        ),
    )
    conn.commit()
    return new_name


def delete_skill_unlocks(conn, skill: str, items: list[str]) -> int:
    """Delete the chosen unlocks from one skill."""
    ensure_skill_tables(conn)
    current = skill_record(conn, skill)
    saved_skill = current["skill"]
    if not saved_skill:
        raise ValueError("Choose a saved skill first.")
    removed = 0
    for item in items:
        name = " ".join((item or "").split())
        if not name:
            continue
        cursor = conn.execute(
            "DELETE FROM skill_unlocks WHERE skill = ? COLLATE NOCASE AND item = ? COLLATE NOCASE",
            (saved_skill, name),
        )
        removed += cursor.rowcount
    conn.commit()
    return removed


def delete_skill(conn, skill: str) -> str:
    """Delete a saved skill and its unlocks."""
    ensure_skill_tables(conn)
    current = skill_record(conn, skill)
    saved_skill = current["skill"]
    if not saved_skill:
        raise ValueError("Choose a saved skill first.")
    conn.execute("DELETE FROM skill_unlocks WHERE skill = ? COLLATE NOCASE", (saved_skill,))
    conn.execute("DELETE FROM skill_info WHERE skill = ? COLLATE NOCASE", (saved_skill,))
    conn.commit()
    return saved_skill


def rename_skill_unlock_item(conn, old: str, new: str) -> None:
    ensure_skill_tables(conn)
    rows = conn.execute(
        "SELECT skill, item, level, kind, description FROM skill_unlocks WHERE item = ? COLLATE NOCASE",
        (old,),
    ).fetchall()
    for row in rows:
        conn.execute("DELETE FROM skill_unlocks WHERE skill = ? AND item = ?", (row["skill"], row["item"]))
        conn.execute(
            """
            INSERT INTO skill_unlocks (skill, item, level, kind, description)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(skill, item) DO UPDATE SET
                level = excluded.level,
                kind = excluded.kind,
                description = excluded.description
            """,
            (row["skill"], new, row["level"], row["kind"], row["description"]),
        )
