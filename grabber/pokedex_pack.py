"""Import Pokédex species, learnsets, and evolutions from the installed game pack."""

from __future__ import annotations

import json
import re
from pathlib import Path

from grabber.pokedex import pokedex_record, save_pokedex_record
from grabber.pfck import default_clientlib_path, default_pack_path, load_entry, read_pack

# The in-game Pokédex currently stops at Genesect.
GAME_POKEDEX_MAX = 649

_MOVE_NAME = re.compile(r'"([a-z0-9]+)"\s*:\s*\{\s*"name"\s*:\s*"([^"]+)"')
_COMPACT = re.compile(r"[^a-z0-9]+")
_STAT_LABELS = (
    ("hp", "HP"),
    ("attack", "Attack"),
    ("defense", "Defense"),
    ("sp_attack", "Sp. Atk"),
    ("sp_defense", "Sp. Def"),
    ("speed", "Speed"),
)


def dex_number_value(record: dict) -> int:
    digits = re.sub(r"\D", "", str((record or {}).get("dex_number") or ""))
    return int(digits) if digits else 0


def import_pokedex_pack(conn, pack_path: Path | None = None, clientlib_path: Path | None = None) -> dict:
    """Write packed Pokédex records through #649 into the grabber database."""
    records = [
        record
        for record in packed_pokedex_records(pack_path, clientlib_path)
        if dex_number_value(record) <= GAME_POKEDEX_MAX
    ]
    saved = 0
    kept_descriptions = 0
    for record in records:
        current = pokedex_record(conn, record["species"])
        if current.get("description") and not record.get("description"):
            record["description"] = current["description"]
            kept_descriptions += 1
        save_pokedex_record(conn, record["species"], record)
        from grabber.spoilers import tag_spoiler

        tag_spoiler(conn, "pokemon", record["species"], "pack")
        saved += 1
    conn.commit()
    return {"saved": saved, "kept_descriptions": kept_descriptions}


def import_pokedex_file(conn, path: Path) -> dict:
    """Write Pokédex records from a saved JSON file."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        records = payload.get("species") or payload.get("records") or []
    else:
        records = payload
    if not isinstance(records, list):
        raise ValueError("The Pokédex file does not contain a species list.")
    saved = 0
    for record in records:
        if not isinstance(record, dict):
            continue
        species = str(record.get("species") or "").strip()
        if not species:
            continue
        save_pokedex_record(conn, species, record)
        from grabber.spoilers import tag_spoiler

        tag_spoiler(conn, "pokemon", species, "file")
        saved += 1
    conn.commit()
    return {"saved": saved}


def packed_pokedex_records(pack_path: Path | None = None, clientlib_path: Path | None = None) -> list[dict]:
    data, entries = read_pack(pack_path or default_pack_path())
    by_name = {entry["name"]: entry for entry in entries}
    move_names = _move_display_names(clientlib_path or default_clientlib_path())
    moves = _load_moves(data, entries, move_names)
    items = _load_items(data, entries)
    species_rows = []
    by_id: dict[int, str] = {}
    for entry in entries:
        if not entry["name"].startswith("definitions/26/species/"):
            continue
        raw = load_entry(data, entry)
        if not isinstance(raw, dict) or not raw.get("name"):
            continue
        species_rows.append((entry["name"].rsplit("/", 1)[-1], raw))
        number = raw.get("pokedex_number")
        if isinstance(number, int):
            by_id[number] = str(raw["name"])
    learnsets = _load_learnsets(data, entries)
    evolutions = _load_evolutions(data, entries)
    records = []
    for key, raw in species_rows:
        name = str(raw["name"])
        number = raw.get("pokedex_number")
        learn = learnsets.get(key) or (learnsets.get(str(number)) if number is not None else None) or {}
        evo = evolutions.get(key) or (evolutions.get(str(number)) if number is not None else None) or {}
        records.append(_record_from_pack(name, raw, learn, evo, moves, items, by_id))
    records.sort(key=lambda item: (int(re.sub(r"\D", "", item["dex_number"]) or 0), item["species"].casefold()))
    return records


def _record_from_pack(name: str, raw: dict, learn: dict, evo: dict, moves: dict, items: dict, by_id: dict) -> dict:
    stats = raw.get("base_stats") if isinstance(raw.get("base_stats"), dict) else {}
    abilities = [str(item) for item in (raw.get("normal_abilities") or []) if item]
    male = raw.get("percentage_male")
    female = "" if male is None else _percent(100 - float(male))
    return {
        "species": name,
        "dex_number": _dex(raw.get("pokedex_number")),
        "types": "/".join(str(item).replace("_", " ").title() for item in (raw.get("type") or []) if item),
        "category": str(raw.get("classification") or ""),
        "height": _metric(raw.get("height_m"), "m"),
        "weight": _metric(raw.get("weight_kg"), "kg"),
        "gender_male": "" if male is None else _percent(male),
        "gender_female": female,
        "hp": _num(stats.get("hp")),
        "attack": _num(stats.get("attack")),
        "defense": _num(stats.get("defense")),
        "spatk": _num(stats.get("sp_attack")),
        "spdef": _num(stats.get("sp_defense")),
        "speed": _num(stats.get("speed")),
        "ability": _ability(abilities[0]) if abilities else "",
        "ability2": _ability(abilities[1]) if len(abilities) > 1 else "",
        "hidden_ability": _ability(raw.get("hidden_ability")),
        "ev_yield": _ev_yield(raw.get("ev_yield")),
        "catch_rate": _num(raw.get("capture_rate")),
        "description": "",
        "moves": {
            "level_up": _level_moves(learn.get("moves") or [], moves),
            "tm": _tm_moves(learn.get("machine_moves") or [], moves, items),
        },
        "evolution": _evolution_rows(name, evo.get("evolutions") or [], by_id, items, moves),
    }


def _load_moves(data: bytes, entries: list[dict], names: dict[str, str]) -> dict[str, dict]:
    found = {}
    for entry in entries:
        if not entry["name"].startswith("definitions/9/"):
            continue
        raw = load_entry(data, entry)
        if not isinstance(raw, dict):
            continue
        identifier = str(raw.get("identifier") or "")
        if not identifier:
            continue
        compact = _compact(identifier)
        found[compact] = {
            "name": names.get(compact) or _title_identifier(identifier),
            "power": _dash(raw.get("power")),
            "accuracy": _dash(raw.get("accuracy")),
            "pp": _num(raw.get("pp")),
        }
    return found


def _load_items(data: bytes, entries: list[dict]) -> dict:
    by_id = {}
    tm_labels = {}
    for entry in entries:
        if not entry["name"].startswith("definitions/0/"):
            continue
        raw = load_entry(data, entry)
        if not isinstance(raw, dict):
            continue
        item_id = raw.get("id")
        if isinstance(item_id, int):
            by_id[item_id] = str(raw.get("display_name") or "")
        tm_move = raw.get("tm_move")
        label = str(raw.get("display_name") or "")
        if tm_move and label:
            tm_labels[_compact(str(tm_move))] = label
    return {"by_id": by_id, "tm_labels": tm_labels}


def _load_learnsets(data: bytes, entries: list[dict]) -> dict[str, dict]:
    found = {}
    for entry in entries:
        if not entry["name"].startswith("definitions/27/learnsets/"):
            continue
        raw = load_entry(data, entry)
        if isinstance(raw, dict):
            found[entry["name"].rsplit("/", 1)[-1]] = raw
    return found


def _load_evolutions(data: bytes, entries: list[dict]) -> dict[str, dict]:
    found = {}
    for entry in entries:
        if not entry["name"].startswith("definitions/28/evolutions/"):
            continue
        raw = load_entry(data, entry)
        if isinstance(raw, dict):
            found[entry["name"].rsplit("/", 1)[-1]] = raw
    return found


def _level_moves(rows: list, moves: dict) -> list[dict]:
    cleaned = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("move"):
            continue
        info = _move_info(str(row["move"]), moves)
        cleaned.append(
            {
                "level": _num(row.get("level")),
                "move": info["name"],
                "power": info["power"],
                "accuracy": info["accuracy"],
                "pp": info["pp"],
                "tm": "",
            }
        )
    return cleaned


def _tm_moves(names: list, moves: dict, items: dict) -> list[dict]:
    cleaned = []
    labels = items.get("tm_labels") or {}
    for raw in names:
        info = _move_info(str(raw), moves)
        cleaned.append(
            {
                "level": "",
                "move": info["name"],
                "power": info["power"],
                "accuracy": info["accuracy"],
                "pp": info["pp"],
                "tm": labels.get(_compact(str(raw))) or "TM",
            }
        )
    cleaned.sort(key=_tm_sort)
    return cleaned


def _tm_sort(row: dict) -> tuple:
    digits = re.sub(r"\D", "", str(row.get("tm") or ""))
    return (int(digits) if digits else 999, str(row.get("move") or ""))


def _evolution_rows(name: str, rows: list, by_id: dict, items: dict, moves: dict) -> list[dict]:
    cleaned = []
    item_names = items.get("by_id") or {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        target = by_id.get(row.get("to")) or ""
        if not target:
            continue
        cleaned.append({"from": name, "to": target, "condition": _evolution_condition(row, item_names, moves)})
    return cleaned


def _evolution_condition(row: dict, item_names: dict, moves: dict) -> str:
    method = str(row.get("method") or "")
    if method == "level-up" and row.get("level"):
        text = f"Level {row['level']}"
    elif method == "level-up" and row.get("location"):
        text = "Level up at " + str(row["location"]).replace("-", " ")
    elif method == "use-item":
        text = item_names.get(row.get("item")) or "Use item"
    elif method == "trade" and row.get("held_item"):
        held = item_names.get(row.get("held_item")) or "held item"
        text = f"Trade holding {held}"
    elif method == "trade":
        text = "Trade"
    elif method == "friendship":
        text = "Friendship"
        if row.get("time"):
            text += f" ({row['time']})"
    elif method == "use-move":
        move = _move_info(str(row.get("move") or ""), moves)["name"]
        text = f"Use {move}" if move else "Use move"
    else:
        text = method.replace("-", " ").title()
    if row.get("gender"):
        text += f", {row['gender']}"
    return text


def _move_display_names(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    text = path.read_bytes().decode("latin1")
    return {compact: name for compact, name in _MOVE_NAME.findall(text)}


def _move_info(raw: str, moves: dict) -> dict:
    compact = _compact(raw)
    found = moves.get(compact)
    if found:
        return found
    return {"name": _title_identifier(raw), "power": "", "accuracy": "", "pp": ""}


def _ability(value) -> str:
    text = " ".join(str(value or "").split())
    if text == "Lightningrod":
        return "Lightning Rod"
    if text == "Compoundeyes":
        return "Compound Eyes"
    return text


def _ev_yield(raw) -> str:
    if not isinstance(raw, dict):
        return ""
    parts = []
    for key, label in _STAT_LABELS:
        amount = raw.get(key) or 0
        if amount:
            parts.append(f"{amount} {label}")
    return ", ".join(parts)


def _metric(value, unit: str) -> str:
    if value in (None, ""):
        return ""
    return f"{float(value):.1f} {unit}"


def _percent(value) -> str:
    return f"{float(value):.1f}%"


def _dex(value) -> str:
    if value in (None, ""):
        return ""
    return f"{int(value):03d}"


def _num(value) -> str:
    if value in (None, ""):
        return ""
    return str(int(value)) if float(value).is_integer() else str(value)


def _dash(value) -> str:
    if not value:
        return "—"
    return _num(value)


def _compact(value: str) -> str:
    return _COMPACT.sub("", str(value or "").casefold())


def _title_identifier(value: str) -> str:
    text = str(value or "").replace("_", " ").replace("-", " ")
    return " ".join(part.capitalize() for part in text.split())
