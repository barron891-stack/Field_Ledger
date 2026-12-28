"""Ability catalog from the installed game pack and saved Pokédex rows."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from grabber.ability_info import load_ability_info
from grabber.pokedex_pack import _ability
from grabber.pfck import default_pack_path, load_entry, read_pack

_PACK_CACHE: dict[str, dict] | None = None
_PACK_CACHE_KEY = ""


def ability_key(name: str) -> str:
    return " ".join((name or "").split()).casefold()


def packed_ability_index(pack_path: Path | None = None) -> dict[str, dict]:
    """Return ability records keyed by casefolded name from client.pfck species rows."""
    global _PACK_CACHE, _PACK_CACHE_KEY
    path = Path(pack_path) if pack_path else default_pack_path()
    key = str(path)
    if _PACK_CACHE is not None and _PACK_CACHE_KEY == key:
        return _PACK_CACHE
    found: dict[str, dict] = {}
    if path.is_file():
        data, entries = read_pack(path)
        for entry in entries:
            if not entry["name"].startswith("definitions/26/"):
                continue
            try:
                raw = load_entry(data, entry)
            except Exception:
                continue
            if not isinstance(raw, dict):
                continue
            species = " ".join(str(raw.get("name") or "").split())
            if not species:
                continue
            dex = raw.get("pokedex_number")
            _add_species_abilities(
                found,
                species,
                str(dex) if dex not in (None, "") else "",
                [_ability(item) for item in (raw.get("normal_abilities") or []) if item],
                _ability(raw.get("hidden_ability")),
            )
    _PACK_CACHE = found
    _PACK_CACHE_KEY = key
    return found


def pokedex_ability_index(conn: sqlite3.Connection) -> dict[str, dict]:
    found: dict[str, dict] = {}
    tables = {
        str(row[0])
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    if "pokedex_info" not in tables:
        return found
    for row in conn.execute(
        "SELECT species, dex_number, ability, ability2, hidden_ability FROM pokedex_info"
    ):
        species = " ".join(str(row["species"] or "").split())
        if not species:
            continue
        regular = [
            _ability(row["ability"]),
            _ability(row["ability2"]),
        ]
        _add_species_abilities(
            found,
            species,
            str(row["dex_number"] or ""),
            [name for name in regular if name],
            _ability(row["hidden_ability"]),
        )
    return found


def ability_index(conn: sqlite3.Connection, pack_path: Path | None = None) -> dict[str, dict]:
    """Merge packed species abilities with any saved Pokédex ability names."""
    merged = {
        key: {
            "name": record["name"],
            "description": record.get("description") or "",
            "holders": [dict(holder) for holder in record.get("holders") or []],
        }
        for key, record in packed_ability_index(pack_path).items()
    }
    for key, record in pokedex_ability_index(conn).items():
        current = merged.setdefault(
            key,
            {"name": record["name"], "description": "", "holders": []},
        )
        seen = {holder["species"].casefold() for holder in current["holders"]}
        for holder in record["holders"]:
            if holder["species"].casefold() in seen:
                existing = next(
                    item for item in current["holders"] if item["species"].casefold() == holder["species"].casefold()
                )
                for method in holder["methods"]:
                    if method not in existing["methods"]:
                        existing["methods"].append(method)
                if not existing.get("dex_number") and holder.get("dex_number"):
                    existing["dex_number"] = holder["dex_number"]
                continue
            current["holders"].append(dict(holder))
            seen.add(holder["species"].casefold())
    info = load_ability_info()
    for key, record in merged.items():
        extra = info.get(key) or {}
        record["description"] = extra.get("description") or record.get("description") or ""
        record["effect"] = extra.get("effect") or ""
        record["boosts_encounters"] = boosts_encounter_rate(record["description"], record["effect"])
        record["holders"].sort(key=lambda item: (_dex_sort(item.get("dex_number")), item["species"].casefold()))
        record["pokemon_count"] = len(record["holders"])
    return merged


def boosts_encounter_rate(description: str, effect: str) -> bool:
    """True when the Generation 7 text raises encounter rate or type encounter odds."""
    text = f"{description or ''} {effect or ''}".casefold()
    if any(
        phrase in text
        for phrase in (
            "decreased by 50%",
            "prevent a random wild encounter",
            "no overworld effect",
        )
    ):
        return False
    return any(
        phrase in text
        for phrase in (
            "encounter rate of all pokémon is doubled",
            "encounter rate of all pokemon is doubled",
            "wild encounter rate is doubled",
            "encounter rate is doubled",
            "encounter rate increases by 100%",
            "raises the likelihood of meeting wild pokémon",
            "raises the likelihood of meeting wild pokemon",
            "force an encounter with",
        )
    )


def ability_record(conn: sqlite3.Connection, name: str, pack_path: Path | None = None) -> dict:
    key = ability_key(name)
    return dict(ability_index(conn, pack_path).get(key) or {})


def _add_species_abilities(
    found: dict[str, dict],
    species: str,
    dex_number: str,
    regular: list[str],
    hidden: str,
) -> None:
    slots: list[tuple[str, str]] = []
    if regular:
        slots.append((regular[0], "Ability"))
    if len(regular) > 1 and ability_key(regular[1]) != ability_key(regular[0]):
        slots.append((regular[1], "Ability 2"))
    if hidden:
        slots.append((hidden, "Hidden ability"))
    for name, method in slots:
        key = ability_key(name)
        if not key:
            continue
        record = found.setdefault(key, {"name": name, "description": "", "holders": []})
        holder = next((item for item in record["holders"] if item["species"].casefold() == species.casefold()), None)
        if holder is None:
            holder = {"species": species, "dex_number": dex_number, "methods": []}
            record["holders"].append(holder)
        if method not in holder["methods"]:
            holder["methods"].append(method)
        if not holder.get("dex_number") and dex_number:
            holder["dex_number"] = dex_number


def _dex_sort(value) -> int:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return int(digits) if digits else 9999
