"""Import move stats and descriptions from the installed game pack and client library."""

from __future__ import annotations

import json
import re
from pathlib import Path

from grabber.moves import (
    ensure_move_tables,
    mark_missing_pack_moves,
    park_incomplete_moves,
    park_move_record,
    refresh_move_wiki_pages,
    save_pack_move,
)
from grabber.spoilers import tag_spoiler
from grabber.pfck import default_clientlib_path, default_pack_path, load_entry, read_pack

_COMPACT = re.compile(r"[^a-z0-9]+")
_MOVE_OBJECT = re.compile(r'"([a-z0-9]+)"\s*:\s*\{')


def import_move_pack(conn, pack_path: Path | None = None, clientlib_path: Path | None = None) -> dict:
    """Write packed moves into the grabber. User-edited moves keep their saved fields."""
    ensure_move_tables(conn)
    records = packed_move_records(pack_path, clientlib_path)
    saved = 0
    kept_edits = 0
    missing_descriptions = 0
    identifiers = set()
    for record in records:
        identifiers.add(record["identifier"])
        if not str(record.get("description") or "").strip():
            park_move_record(record)
            missing_descriptions += 1
            continue
        current_source = _current_source(conn, record["identifier"])
        save_pack_move(conn, record)
        tag_spoiler(conn, "move", record.get("name") or record["identifier"], "pack")
        saved += 1
        if current_source == "user":
            kept_edits += 1
    park_incomplete_moves(conn)
    missing = mark_missing_pack_moves(conn, identifiers)
    refresh_move_wiki_pages(conn)
    return {
        "saved": saved,
        "kept_edits": kept_edits,
        "missing_descriptions": missing_descriptions,
        "missing_from_pack": missing,
    }


def packed_move_records(pack_path: Path | None = None, clientlib_path: Path | None = None) -> list[dict]:
    data, entries = read_pack(pack_path or default_pack_path())
    library = _clientlib_moves(clientlib_path or default_clientlib_path())
    records = []
    for entry in entries:
        if not entry["name"].startswith("definitions/9/"):
            continue
        raw = load_entry(data, entry)
        if not isinstance(raw, dict):
            continue
        identifier = str(raw.get("identifier") or "").strip()
        if not identifier:
            continue
        extra = library.get(_compact(identifier)) or library.get(identifier) or {}
        flags = extra.get("flags") if isinstance(extra.get("flags"), list) else []
        contact = extra_contact(flags, raw.get("makes_contact"))
        records.append(
            {
                "identifier": identifier,
                "move_id": raw.get("id") if isinstance(raw.get("id"), int) else None,
                "name": str(extra.get("name") or _title_identifier(identifier)),
                "type": _title(extra.get("type") or raw.get("type")),
                "category": _title(extra.get("category") or raw.get("damage_class")),
                "power": _int_or_none(extra.get("base_power", raw.get("power"))),
                "accuracy": _int_or_none(extra.get("accuracy", raw.get("accuracy"))),
                "pp": _int_or_none(raw.get("pp")),
                "priority": _int_or_none(extra.get("priority", raw.get("priority"))),
                "contact": contact,
                "generation": _int_or_none(raw.get("generation")),
                "target": _label(raw.get("target")),
                "description": " ".join(str(extra.get("description") or "").split()),
                "ailment": _label(raw.get("ailment") if raw.get("ailment") not in {None, "none"} else ""),
                "ailment_chance": _int_or_none(raw.get("ailment_chance")),
                "effect_chance": _int_or_none(raw.get("effect_chance")),
                "flags": [str(item) for item in flags if str(item).strip()],
            }
        )
    records.sort(key=lambda row: (row["name"].casefold(), row["identifier"]))
    return records


def extra_contact(flags: list, makes_contact) -> bool | None:
    names = {str(item).casefold() for item in flags}
    if "contact" in names:
        return True
    if flags:
        return False
    if makes_contact in (True, False):
        return bool(makes_contact)
    return None


def _clientlib_moves(path: Path) -> dict[str, dict]:
    if not path.is_file():
        return {}
    text = path.read_bytes().decode("latin1")
    found = {}
    for match in _MOVE_OBJECT.finditer(text):
        identifier = match.group(1)
        payload = _extract_object(text, match.end() - 1)
        if not isinstance(payload, dict):
            continue
        if "name" not in payload or "description" not in payload or "base_power" not in payload:
            continue
        found[identifier] = payload
        found[_compact(identifier)] = payload
    return found


def _extract_object(text: str, start: int) -> dict | None:
    if start >= len(text) or text[start] != "{":
        return None
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    loaded = json.loads(text[start : index + 1])
                except json.JSONDecodeError:
                    return None
                return loaded if isinstance(loaded, dict) else None
    return None


def _current_source(conn, identifier: str) -> str:
    row = conn.execute("SELECT source FROM move_info WHERE identifier = ?", (identifier,)).fetchone()
    return str(row["source"]) if row else ""


def _compact(value: str) -> str:
    return _COMPACT.sub("", str(value or "").casefold())


def _title_identifier(value: str) -> str:
    text = str(value or "").replace("_", " ").replace("-", " ")
    return " ".join(part.capitalize() for part in text.split())


def _title(value) -> str:
    text = " ".join(str(value or "").replace("_", " ").split())
    return text[:1].upper() + text[1:] if text else ""


def _label(value) -> str:
    return " ".join(str(value or "").replace("_", " ").split())


def _int_or_none(value):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
