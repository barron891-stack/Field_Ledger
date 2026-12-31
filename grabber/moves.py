"""Save move records imported from the game pack and edited in the grabber."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from grabber.paths import data_dir, frozen, source_root
from grabber.pokedex import pokedex_catalog
from grabber.review import move_review_flags
from grabber.skills import skill_catalog
from grabber.store import connection_state, utc_now
from grabber.wiki_cache import wiki_move_status
from grabber.wiki_text import is_grabber_move_page, move_page_text

EDITABLE_FIELDS = (
    "name",
    "type",
    "category",
    "power",
    "accuracy",
    "pp",
    "priority",
    "contact",
    "generation",
    "target",
    "description",
    "ailment",
    "ailment_chance",
    "effect_chance",
    "flags",
    "wiki_page",
)
PACK_FIELDS = (
    "name",
    "type",
    "category",
    "power",
    "accuracy",
    "pp",
    "priority",
    "contact",
    "generation",
    "target",
    "description",
    "ailment",
    "ailment_chance",
    "effect_chance",
    "flags",
)


def ensure_move_tables(conn: sqlite3.Connection) -> None:
    if connection_state(conn).get("move_tables_ready"):
        return
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS move_info (
            identifier TEXT PRIMARY KEY,
            move_id INTEGER,
            name TEXT NOT NULL DEFAULT '',
            type TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT '',
            power INTEGER,
            accuracy INTEGER,
            pp INTEGER,
            priority INTEGER,
            contact INTEGER,
            generation INTEGER,
            target TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            ailment TEXT NOT NULL DEFAULT '',
            ailment_chance INTEGER,
            effect_chance INTEGER,
            flags TEXT NOT NULL DEFAULT '[]',
            wiki_page TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT 'pack',
            in_pack INTEGER NOT NULL DEFAULT 1,
            pack_snapshot TEXT NOT NULL DEFAULT '{}'
        )
        """
    )
    connection_state(conn)["move_tables_ready"] = True


def move_catalog(conn) -> list[dict]:
    """Return every saved move with review flags and wiki status."""
    ensure_move_tables(conn)
    learners = learner_index(conn)
    rows = []
    for raw in conn.execute("SELECT * FROM move_info ORDER BY name COLLATE NOCASE, identifier"):
        record = _row_to_record(raw)
        record["learners"] = learners.get(record["name"].casefold()) or {"level_up": [], "tm": []}
        flags = move_review_flags(record)
        record["review_flags"] = flags
        record["needs_review"] = bool(flags)
        title = record["wiki_page"] or default_move_wiki_page(conn, record["name"])
        if title.casefold() == (record["name"] or "").casefold():
            title = default_move_wiki_page(conn, record["name"])
        record["wiki_page"] = title
        record["wiki_status"] = wiki_move_status(conn, title, move_page_text(record, record["learners"]))
        rows.append(record)
    return rows


def move_record(conn, identifier: str) -> dict:
    ensure_move_tables(conn)
    key = " ".join(str(identifier or "").split())
    if not key:
        return _empty_record("")
    row = conn.execute("SELECT * FROM move_info WHERE identifier = ?", (key,)).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT * FROM move_info WHERE name = ? COLLATE NOCASE",
            (key,),
        ).fetchone()
    if row is None:
        return _empty_record(key)
    record = _row_to_record(row)
    record["learners"] = learner_index(conn).get(record["name"].casefold()) or {"level_up": [], "tm": []}
    return record


def save_move_record(conn, identifier: str, record: dict, *, source: str | None = None) -> str:
    """Write one move. Editing a pack move marks it as a user edit."""
    ensure_move_tables(conn)
    key = " ".join(str(identifier or record.get("identifier") or "").split())
    if not key:
        raise ValueError("A move needs an identifier.")
    current = move_record(conn, key)
    exists = bool(current.get("name") or current.get("source"))
    name = " ".join(str(record.get("name") or current.get("name") or key).split())
    if not name:
        raise ValueError("A move needs a name.")
    if source:
        saved_source = source
    elif exists:
        saved_source = "user"
    else:
        saved_source = "pack"
    values = {
        "identifier": key,
        "move_id": _int_or_none(record.get("move_id", current.get("move_id"))),
        "name": name,
        "type": _title(record.get("type", current.get("type"))),
        "category": _title(record.get("category", current.get("category"))),
        "power": _int_or_none(record.get("power", current.get("power"))),
        "accuracy": _int_or_none(record.get("accuracy", current.get("accuracy"))),
        "pp": _int_or_none(record.get("pp", current.get("pp"))),
        "priority": _int_or_none(record.get("priority", current.get("priority"))),
        "contact": _contact_value(record.get("contact", current.get("contact"))),
        "generation": _int_or_none(record.get("generation", current.get("generation"))),
        "target": _label(record.get("target", current.get("target"))),
        "description": str(record.get("description", current.get("description") or "")).strip(),
        "ailment": _label(record.get("ailment", current.get("ailment"))),
        "ailment_chance": _int_or_none(record.get("ailment_chance", current.get("ailment_chance"))),
        "effect_chance": _int_or_none(record.get("effect_chance", current.get("effect_chance"))),
        "flags": json.dumps(_flag_list(record.get("flags", current.get("flags"))), ensure_ascii=False),
        "wiki_page": " ".join(str(record.get("wiki_page", current.get("wiki_page") or "")).split())
        or default_move_wiki_page(conn, name),
        "source": saved_source,
        "in_pack": 1 if record.get("in_pack", current.get("in_pack", 1)) else 0,
        "pack_snapshot": current.get("pack_snapshot") or record.get("pack_snapshot") or "{}",
    }
    if isinstance(values["pack_snapshot"], dict):
        values["pack_snapshot"] = json.dumps(values["pack_snapshot"], ensure_ascii=False)
    conn.execute(
        """
        INSERT INTO move_info (
            identifier, move_id, name, type, category, power, accuracy, pp, priority,
            contact, generation, target, description, ailment, ailment_chance, effect_chance,
            flags, wiki_page, source, in_pack, pack_snapshot
        ) VALUES (
            :identifier, :move_id, :name, :type, :category, :power, :accuracy, :pp, :priority,
            :contact, :generation, :target, :description, :ailment, :ailment_chance, :effect_chance,
            :flags, :wiki_page, :source, :in_pack, :pack_snapshot
        )
        ON CONFLICT(identifier) DO UPDATE SET
            move_id = excluded.move_id,
            name = excluded.name,
            type = excluded.type,
            category = excluded.category,
            power = excluded.power,
            accuracy = excluded.accuracy,
            pp = excluded.pp,
            priority = excluded.priority,
            contact = excluded.contact,
            generation = excluded.generation,
            target = excluded.target,
            description = excluded.description,
            ailment = excluded.ailment,
            ailment_chance = excluded.ailment_chance,
            effect_chance = excluded.effect_chance,
            flags = excluded.flags,
            wiki_page = excluded.wiki_page,
            source = excluded.source,
            in_pack = excluded.in_pack,
            pack_snapshot = excluded.pack_snapshot
        """,
        values,
    )
    conn.commit()
    connection_state(conn).pop("move_learners", None)
    return key


def save_pack_move(conn, record: dict) -> str:
    """Write a pack move, keeping user edits and updating the pack snapshot."""
    ensure_move_tables(conn)
    identifier = str(record.get("identifier") or "").strip()
    current = move_record(conn, identifier)
    snapshot = {field: record.get(field) for field in PACK_FIELDS}
    snapshot_text = json.dumps(snapshot, ensure_ascii=False, sort_keys=True)
    if current.get("identifier") and current.get("source") == "user":
        conn.execute(
            """
            UPDATE move_info
            SET pack_snapshot = ?, in_pack = 1, move_id = COALESCE(?, move_id)
            WHERE identifier = ?
            """,
            (snapshot_text, record.get("move_id"), identifier),
        )
        conn.commit()
        return identifier
    payload = dict(record)
    payload["pack_snapshot"] = snapshot_text
    payload["in_pack"] = 1
    payload["wiki_page"] = current.get("wiki_page") or default_move_wiki_page(conn, record.get("name") or identifier)
    return save_move_record(conn, identifier, payload, source="pack")


def mark_missing_pack_moves(conn, identifiers: set[str]) -> int:
    ensure_move_tables(conn)
    missing = 0
    for row in conn.execute("SELECT identifier FROM move_info"):
        identifier = row["identifier"]
        in_pack = 1 if identifier in identifiers else 0
        conn.execute("UPDATE move_info SET in_pack = ? WHERE identifier = ?", (in_pack, identifier))
        if not in_pack:
            missing += 1
    conn.commit()
    return missing


def apply_pack_move(conn, identifier: str) -> str:
    """Replace a user-edited move with the last imported pack values."""
    record = move_record(conn, identifier)
    snapshot = record.get("pack_values") or {}
    if not snapshot:
        raise ValueError("This move has no saved imported values.")
    payload = dict(record)
    payload.update(snapshot)
    payload["wiki_page"] = record.get("wiki_page") or snapshot.get("name") or record.get("name")
    payload["pack_snapshot"] = json.dumps(snapshot, ensure_ascii=False, sort_keys=True)
    payload["in_pack"] = record.get("in_pack", 1)
    return save_move_record(conn, record["identifier"], payload, source="pack")


def incomplete_moves_path() -> Path:
    """JSON file that holds moves with no description until they look complete."""
    if frozen():
        return data_dir() / "moves-without-descriptions.json"
    return source_root() / "moves-without-descriptions.json"


def load_incomplete_moves() -> list[dict]:
    path = incomplete_moves_path()
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows = payload.get("moves") if isinstance(payload, dict) else payload
    return [row for row in rows or [] if isinstance(row, dict)]


def save_incomplete_moves(records: list[dict]) -> Path:
    path = incomplete_moves_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    by_id = {}
    for row in records:
        identifier = str(row.get("identifier") or "").strip()
        if identifier:
            by_id[identifier] = row
    payload = {
        "note": "Moves with no description are held here until they look complete enough for the grabber.",
        "saved_at": utc_now(),
        "moves": sorted(by_id.values(), key=lambda row: str(row.get("name") or row.get("identifier") or "").casefold()),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def park_incomplete_moves(conn, db_path: Path | None = None) -> int:
    """Move blank-description moves out of the grabber and into the JSON hold file."""
    ensure_move_tables(conn)
    parked = {str(row.get("identifier") or ""): row for row in load_incomplete_moves()}
    moved = 0
    for raw in conn.execute("SELECT * FROM move_info"):
        record = _row_to_record(raw)
        identifier = record.get("identifier") or ""
        description = " ".join(str(record.get("description") or "").split())
        if description:
            parked.pop(identifier, None)
            continue
        if record.get("source") == "user":
            continue  # Never hide a move the user edited by hand.
        parked[identifier] = {
            key: record.get(key)
            for key in (
                "identifier",
                "move_id",
                "name",
                "type",
                "category",
                "power",
                "accuracy",
                "pp",
                "priority",
                "contact",
                "generation",
                "target",
                "description",
                "ailment",
                "ailment_chance",
                "effect_chance",
                "flags",
                "wiki_page",
                "source",
                "in_pack",
                "pack_snapshot",
            )
        }
        conn.execute("DELETE FROM move_info WHERE identifier = ?", (identifier,))
        moved += 1
    if moved:
        save_incomplete_moves(list(parked.values()))
        conn.commit()
        connection_state(conn).pop("move_learners", None)
    elif parked:
        save_incomplete_moves(list(parked.values()))
    return moved


def park_move_record(record: dict) -> None:
    """Keep one incomplete move in the JSON hold file."""
    identifier = str(record.get("identifier") or "").strip()
    if not identifier:
        return
    parked = {str(row.get("identifier") or ""): row for row in load_incomplete_moves()}
    parked[identifier] = dict(record)
    save_incomplete_moves(list(parked.values()))


def delete_move(conn, identifier: str) -> str:
    record = move_record(conn, identifier)
    if not record.get("identifier"):
        raise ValueError("Choose a saved move first.")
    conn.execute("DELETE FROM move_info WHERE identifier = ?", (record["identifier"],))
    conn.commit()
    connection_state(conn).pop("move_learners", None)
    return record["name"] or record["identifier"]


def learner_index(conn) -> dict[str, dict]:
    state = connection_state(conn)
    cached = state.get("move_learners")
    # Writes from another connection, such as a background scan, bump data_version.
    version = conn.execute("PRAGMA data_version").fetchone()[0]
    if isinstance(cached, dict):
        if state.get("move_learners_version") == version:
            return cached
        state["move_learners_version"] = version
        if state.get("move_learners_source") == _learnset_source(conn):
            return cached
    state["move_learners_version"] = version
    found: dict[str, dict] = {}
    for record in pokedex_catalog(conn):
        species = record.get("species") or ""
        moves = record.get("moves") or {}
        for row in moves.get("level_up") or []:
            name = " ".join(str(row.get("move") or "").split())
            if not name:
                continue
            entry = found.setdefault(name.casefold(), {"level_up": [], "tm": []})
            item = {"species": species, "level": str(row.get("level") or "")}
            if item not in entry["level_up"]:
                entry["level_up"].append(item)
        for row in moves.get("tm") or []:
            name = " ".join(str(row.get("move") or "").split())
            if not name:
                continue
            entry = found.setdefault(name.casefold(), {"level_up": [], "tm": []})
            item = {"species": species, "tm": str(row.get("tm") or "TM")}
            if item not in entry["tm"]:
                entry["tm"].append(item)
    for entry in found.values():
        entry["level_up"].sort(key=lambda row: (row["species"].casefold(), _level_sort(row.get("level"))))
        entry["tm"].sort(key=lambda row: (row["species"].casefold(), row.get("tm") or ""))
    state["move_learners"] = found
    state["move_learners_source"] = _learnset_source(conn)
    return found


def _learnset_source(conn) -> list[tuple]:
    return [tuple(row) for row in conn.execute("SELECT species, moves_json FROM pokedex_info ORDER BY species")]


def default_move_wiki_page(conn, name: str) -> str:
    """Use 'Name (move)' when the move name already belongs to another wiki page."""
    title = " ".join(str(name or "").split())
    if not title:
        return ""
    if _move_title_taken(conn, title):
        return f"{title} (move)"
    return title


def refresh_move_wiki_pages(conn) -> int:
    """Point colliding move pages at a disambiguated wiki title."""
    ensure_move_tables(conn)
    changed = 0
    for row in conn.execute("SELECT identifier, name, wiki_page FROM move_info"):
        wanted = default_move_wiki_page(conn, row["name"])
        current = row["wiki_page"] or row["name"]
        if current.casefold() == (row["name"] or "").casefold() and wanted != current:
            conn.execute("UPDATE move_info SET wiki_page = ? WHERE identifier = ?", (wanted, row["identifier"]))
            changed += 1
    if changed:
        conn.commit()
    return changed


def _move_title_taken(conn, title: str) -> bool:
    return title.casefold() in _reserved_wiki_titles(conn)


def _reserved_wiki_titles(conn) -> set[str]:
    state = connection_state(conn)
    cached = state.get("reserved_wiki_titles")
    if isinstance(cached, set):
        return cached
    titles = set()
    for row in skill_catalog(conn):
        name = " ".join(str(row.get("skill") or "").split())
        if name:
            titles.add(name.casefold())
    for row in conn.execute("SELECT item FROM item_info"):
        name = " ".join(str(row["item"] or "").split())
        if name:
            titles.add(name.casefold())
    for row in conn.execute("SELECT species FROM pokedex_info"):
        name = " ".join(str(row["species"] or "").split())
        if name:
            titles.add(name.casefold())
    for row in conn.execute("SELECT title, wikitext, missing FROM wiki_item_cache"):
        if row["missing"]:
            continue
        if is_grabber_move_page(row["wikitext"] or ""):
            continue
        name = " ".join(str(row["title"] or "").split())
        if name:
            titles.add(name.casefold())
    state["reserved_wiki_titles"] = titles
    return titles


def pack_diff_fields(record: dict) -> list[str]:
    snapshot = record.get("pack_values") or {}
    if not snapshot:
        return []
    changed = []
    for field in PACK_FIELDS:
        current = _compare_value(field, record.get(field))
        packed = _compare_value(field, snapshot.get(field))
        if current != packed:
            changed.append(field)
    return changed


def _row_to_record(row: sqlite3.Row) -> dict:
    flags = []
    try:
        loaded = json.loads(row["flags"] or "[]")
        if isinstance(loaded, list):
            flags = [str(item) for item in loaded if str(item).strip()]
    except json.JSONDecodeError:
        flags = []
    snapshot = {}
    try:
        loaded = json.loads(row["pack_snapshot"] or "{}")
        if isinstance(loaded, dict):
            snapshot = loaded
    except json.JSONDecodeError:
        snapshot = {}
    record = {
        "identifier": row["identifier"],
        "move_id": row["move_id"],
        "name": row["name"] or "",
        "type": row["type"] or "",
        "category": row["category"] or "",
        "power": row["power"],
        "accuracy": row["accuracy"],
        "pp": row["pp"],
        "priority": row["priority"],
        "contact": None if row["contact"] is None else bool(row["contact"]),
        "generation": row["generation"],
        "target": row["target"] or "",
        "description": row["description"] or "",
        "ailment": row["ailment"] or "",
        "ailment_chance": row["ailment_chance"],
        "effect_chance": row["effect_chance"],
        "flags": flags,
        "wiki_page": row["wiki_page"] or row["name"] or "",
        "source": row["source"] or "pack",
        "in_pack": bool(row["in_pack"]),
        "pack_snapshot": row["pack_snapshot"] or "{}",
        "pack_values": snapshot,
    }
    record["pack_diff"] = pack_diff_fields(record)
    return record


def _empty_record(identifier: str) -> dict:
    return {
        "identifier": identifier,
        "move_id": None,
        "name": "",
        "type": "",
        "category": "",
        "power": None,
        "accuracy": None,
        "pp": None,
        "priority": None,
        "contact": None,
        "generation": None,
        "target": "",
        "description": "",
        "ailment": "",
        "ailment_chance": None,
        "effect_chance": None,
        "flags": [],
        "wiki_page": "",
        "source": "",
        "in_pack": False,
        "pack_snapshot": "{}",
        "pack_values": {},
        "pack_diff": [],
        "learners": {"level_up": [], "tm": []},
    }


def _int_or_none(value):
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return int(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        text = str(value).strip()
        if text in {"—", "-", "–"}:
            return 0
        try:
            return int(float(text))
        except ValueError:
            return None


def _contact_value(value):
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return 1 if value else 0
    text = str(value).strip().casefold()
    if text in {"1", "yes", "true", "contact"}:
        return 1
    if text in {"0", "no", "false"}:
        return 0
    return None


def _flag_list(value) -> list[str]:
    if isinstance(value, str):
        try:
            loaded = json.loads(value)
        except json.JSONDecodeError:
            loaded = [part.strip() for part in value.split(",") if part.strip()]
        value = loaded
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _title(value) -> str:
    text = " ".join(str(value or "").replace("_", " ").split())
    return text[:1].upper() + text[1:] if text else ""


def _label(value) -> str:
    return " ".join(str(value or "").replace("_", " ").split())


def _compare_value(field: str, value):
    if field == "flags":
        return tuple(_flag_list(value))
    if field == "contact":
        contact = _contact_value(value)
        return contact
    if field in {"power", "accuracy", "pp", "priority", "generation", "ailment_chance", "effect_chance"}:
        return _int_or_none(value)
    return " ".join(str(value or "").split())


def _level_sort(value) -> int:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return int(digits) if digits else 10**6
