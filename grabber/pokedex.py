"""Save Pokédex details scanned from the in-game summary screen."""

from __future__ import annotations

import json
import re
import sqlite3

_NUMBER = re.compile(r"(\d+(?:\.\d+)?)")
_METERS_TO_INCHES = 39.3700787402
_KG_TO_LBS = 2.2046226218


def ensure_pokedex_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS pokedex_info (
            species TEXT PRIMARY KEY,
            dex_number TEXT NOT NULL DEFAULT '',
            types TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT '',
            height TEXT NOT NULL DEFAULT '',
            weight TEXT NOT NULL DEFAULT '',
            gender_male TEXT NOT NULL DEFAULT '',
            gender_female TEXT NOT NULL DEFAULT '',
            hp TEXT NOT NULL DEFAULT '',
            attack TEXT NOT NULL DEFAULT '',
            defense TEXT NOT NULL DEFAULT '',
            spatk TEXT NOT NULL DEFAULT '',
            spdef TEXT NOT NULL DEFAULT '',
            speed TEXT NOT NULL DEFAULT '',
            stat_total TEXT NOT NULL DEFAULT '',
            ability TEXT NOT NULL DEFAULT '',
            hidden_ability TEXT NOT NULL DEFAULT '',
            ev_yield TEXT NOT NULL DEFAULT '',
            catch_rate TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            moves_json TEXT NOT NULL DEFAULT '',
            evolution_json TEXT NOT NULL DEFAULT ''
        )
        """
    )


def _empty_record(species: str) -> dict:
    return {
        "species": species,
        "dex_number": "",
        "types": "",
        "category": "",
        "height": "",
        "weight": "",
        "gender_male": "",
        "gender_female": "",
        "hp": "",
        "attack": "",
        "defense": "",
        "spatk": "",
        "spdef": "",
        "speed": "",
        "stat_total": "",
        "ability": "",
        "hidden_ability": "",
        "ev_yield": "",
        "catch_rate": "",
        "description": "",
        "moves": {"level_up": [], "tm": []},
        "evolution": [],
    }


def _load_json(text: str, fallback):
    try:
        value = json.loads(text or "")
    except json.JSONDecodeError:
        return fallback
    return value if isinstance(value, type(fallback)) else fallback


def pokedex_record(conn, species: str) -> dict:
    ensure_pokedex_tables(conn)
    name = " ".join(str(species or "").split())
    record = _empty_record(name)
    if not name:
        return record
    row = conn.execute(
        "SELECT * FROM pokedex_info WHERE species = ? COLLATE NOCASE",
        (name,),
    ).fetchone()
    if row is None:
        return record
    record.update({key: row[key] or "" for key in record if key not in {"moves", "evolution"}})
    record["species"] = row["species"] or name
    moves = _load_json(row["moves_json"], {})
    record["moves"] = {
        "level_up": list(moves.get("level_up") or []) if isinstance(moves, dict) else [],
        "tm": list(moves.get("tm") or []) if isinstance(moves, dict) else [],
    }
    evolution = _load_json(row["evolution_json"], [])
    record["evolution"] = evolution if isinstance(evolution, list) else []
    return record


def pokedex_catalog(conn) -> list[dict]:
    ensure_pokedex_tables(conn)
    rows = []
    for row in conn.execute("SELECT species FROM pokedex_info ORDER BY species COLLATE NOCASE"):
        rows.append(pokedex_record(conn, row["species"]))
    return rows


def pokedex_has_data(record: dict | None) -> bool:
    if not record:
        return False
    keys = (
        "dex_number",
        "types",
        "category",
        "height",
        "weight",
        "hp",
        "ability",
        "hidden_ability",
        "ev_yield",
        "catch_rate",
    )
    if any(str(record.get(key) or "").strip() for key in keys):
        return True
    moves = record.get("moves") or {}
    return bool((moves.get("level_up") or []) or (moves.get("tm") or []) or (record.get("evolution") or []))


def _keep(new: str, old: str) -> str:
    text = " ".join(str(new or "").split())
    return text if text else (old or "")


def _merge_moves(current: dict, found: dict) -> dict:
    merged = {
        "level_up": list((current or {}).get("level_up") or []),
        "tm": list((current or {}).get("tm") or []),
    }
    incoming = found if isinstance(found, dict) else {}
    for key in ("level_up", "tm"):
        rows = incoming.get(key)
        if not isinstance(rows, list) or not rows:
            continue
        seen = {
            (
                str(row.get("level") or ""),
                str(row.get("move") or "").casefold(),
                str(row.get("tm") or "").casefold(),
            )
            for row in merged[key]
            if isinstance(row, dict)
        }
        for row in rows:
            if not isinstance(row, dict) or not str(row.get("move") or "").strip():
                continue
            mark = (
                str(row.get("level") or ""),
                str(row.get("move") or "").casefold(),
                str(row.get("tm") or "").casefold(),
            )
            if mark in seen:
                continue
            merged[key].append(row)
            seen.add(mark)
    return merged


def _merge_evolution(current: list, found: list) -> list:
    if not found:
        return list(current or [])
    merged = []
    seen = set()
    for row in list(current or []) + list(found or []):
        if not isinstance(row, dict):
            continue
        mark = (
            str(row.get("from") or "").casefold(),
            str(row.get("to") or "").casefold(),
            str(row.get("condition") or "").casefold(),
        )
        if not mark[1] or mark in seen:
            continue
        merged.append(row)
        seen.add(mark)
    return merged


def save_pokedex_scan(conn, found: dict) -> str:
    """Merge one Pokédex tab into the saved species record."""
    ensure_pokedex_tables(conn)
    species = " ".join(str(found.get("species") or "").split())
    if not species:
        raise ValueError("No Pokémon name was read.")
    current = pokedex_record(conn, species)
    saved = current["species"] or species
    fields = {
        "dex_number": _keep(found.get("dex_number"), current["dex_number"]),
        "types": _keep(found.get("types"), current["types"]),
        "category": _keep(found.get("category"), current["category"]),
        "height": _keep(found.get("height"), current["height"]),
        "weight": _keep(found.get("weight"), current["weight"]),
        "gender_male": _keep(found.get("gender_male"), current["gender_male"]),
        "gender_female": _keep(found.get("gender_female"), current["gender_female"]),
        "hp": _keep(found.get("hp"), current["hp"]),
        "attack": _keep(found.get("attack"), current["attack"]),
        "defense": _keep(found.get("defense"), current["defense"]),
        "spatk": _keep(found.get("spatk"), current["spatk"]),
        "spdef": _keep(found.get("spdef"), current["spdef"]),
        "speed": _keep(found.get("speed"), current["speed"]),
        "stat_total": _keep(found.get("stat_total"), current["stat_total"]),
        "ability": _keep(found.get("ability"), current["ability"]),
        "hidden_ability": _keep(found.get("hidden_ability"), current["hidden_ability"]),
        "ev_yield": _keep(found.get("ev_yield"), current["ev_yield"]),
        "catch_rate": _keep(found.get("catch_rate"), current["catch_rate"]),
        "description": _keep(found.get("description"), current["description"]),
    }
    moves = _merge_moves(current.get("moves") or {}, found.get("moves") or {})
    evolution = _merge_evolution(current.get("evolution") or [], found.get("evolution") or [])
    conn.execute(
        """
        INSERT INTO pokedex_info (
            species, dex_number, types, category, height, weight, gender_male, gender_female,
            hp, attack, defense, spatk, spdef, speed, stat_total, ability, hidden_ability,
            ev_yield, catch_rate, description, moves_json, evolution_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(species) DO UPDATE SET
            dex_number = excluded.dex_number,
            types = excluded.types,
            category = excluded.category,
            height = excluded.height,
            weight = excluded.weight,
            gender_male = excluded.gender_male,
            gender_female = excluded.gender_female,
            hp = excluded.hp,
            attack = excluded.attack,
            defense = excluded.defense,
            spatk = excluded.spatk,
            spdef = excluded.spdef,
            speed = excluded.speed,
            stat_total = excluded.stat_total,
            ability = excluded.ability,
            hidden_ability = excluded.hidden_ability,
            ev_yield = excluded.ev_yield,
            catch_rate = excluded.catch_rate,
            description = excluded.description,
            moves_json = excluded.moves_json,
            evolution_json = excluded.evolution_json
        """,
        (
            saved,
            fields["dex_number"],
            fields["types"],
            fields["category"],
            fields["height"],
            fields["weight"],
            fields["gender_male"],
            fields["gender_female"],
            fields["hp"],
            fields["attack"],
            fields["defense"],
            fields["spatk"],
            fields["spdef"],
            fields["speed"],
            fields["stat_total"],
            fields["ability"],
            fields["hidden_ability"],
            fields["ev_yield"],
            fields["catch_rate"],
            fields["description"],
            json.dumps(moves, ensure_ascii=False),
            json.dumps(evolution, ensure_ascii=False),
        ),
    )
    conn.commit()
    return saved


def metric_number(raw: str) -> float | None:
    match = _NUMBER.search(str(raw or ""))
    if match is None:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def height_imperial(raw: str) -> str:
    """Convert a metric height such as 0.3 m into feet and inches."""
    meters = metric_number(raw)
    if meters is None:
        return ""
    total_inches = int(round(meters * _METERS_TO_INCHES))
    feet, inches = divmod(max(total_inches, 0), 12)
    return f"{feet}'{inches:02d}\""


def weight_imperial(raw: str) -> str:
    """Convert a metric weight such as 2.9 kg into pounds."""
    kilograms = metric_number(raw)
    if kilograms is None:
        return ""
    pounds = kilograms * _KG_TO_LBS
    text = f"{pounds:.1f}"
    return text[:-2] if text.endswith(".0") else text


def height_label(raw: str) -> str:
    metric = " ".join(str(raw or "").split())
    imperial = height_imperial(metric)
    if metric and imperial:
        return f"{metric} ({imperial})"
    return metric


def weight_label(raw: str) -> str:
    metric = " ".join(str(raw or "").split())
    imperial = weight_imperial(metric)
    if metric and imperial:
        return f"{metric} ({imperial} lbs)"
    return metric


def pokedex_summary_lines(record: dict) -> list[str]:
    """Human-readable Pokédex lines for the Pokémon tab."""
    if not pokedex_has_data(record):
        return ["No Pokédex scan saved yet."]
    lines = []
    number = str(record.get("dex_number") or "").strip()
    name = str(record.get("species") or "").strip()
    title = f"#{number} {name}".strip() if number else name
    if title:
        lines.append(title)
    if record.get("types"):
        lines.append(f"Type: {record['types']}")
    if record.get("category"):
        lines.append(record["category"])
    size = []
    if record.get("height"):
        size.append(f"Height {height_label(record['height'])}")
    if record.get("weight"):
        size.append(f"Weight {weight_label(record['weight'])}")
    if size:
        lines.append(" · ".join(size))
    if record.get("gender_male") or record.get("gender_female"):
        male = record.get("gender_male") or "?"
        female = record.get("gender_female") or "?"
        lines.append(f"Gender: {male} male, {female} female")
    stats = []
    for key, label in (
        ("hp", "HP"),
        ("attack", "Attack"),
        ("defense", "Defense"),
        ("spatk", "Sp. Atk"),
        ("spdef", "Sp. Def"),
        ("speed", "Speed"),
    ):
        if record.get(key):
            stats.append(f"{label} {record[key]}")
    if stats:
        total = f" (Total {record['stat_total']})" if record.get("stat_total") else ""
        lines.append("Base stats: " + ", ".join(stats) + total)
    if record.get("ability"):
        lines.append(f"Ability: {record['ability']}")
    if record.get("hidden_ability"):
        lines.append(f"Hidden ability: {record['hidden_ability']}")
    if record.get("ev_yield"):
        lines.append(f"EV Yield: {record['ev_yield']}")
    if record.get("catch_rate"):
        lines.append(f"Catch rate: {record['catch_rate']}")
    moves = record.get("moves") or {}
    level_up = moves.get("level_up") or []
    if level_up:
        lines.append("Level-up moves:")
        for row in level_up:
            level = str(row.get("level") or "").strip()
            move = str(row.get("move") or "").strip()
            extra = " / ".join(
                part
                for part in (
                    str(row.get("power") or "").strip(),
                    str(row.get("accuracy") or "").strip(),
                    str(row.get("pp") or "").strip(),
                )
                if part
            )
            prefix = f"{level} " if level else ""
            lines.append(f"  {prefix}{move}" + (f" ({extra})" if extra else ""))
    tm_moves = moves.get("tm") or []
    if tm_moves:
        lines.append("TM/HM moves:")
        for row in tm_moves:
            tm = str(row.get("tm") or "").strip()
            move = str(row.get("move") or "").strip()
            extra = " / ".join(
                part
                for part in (
                    str(row.get("power") or "").strip(),
                    str(row.get("accuracy") or "").strip(),
                    str(row.get("pp") or "").strip(),
                )
                if part
            )
            prefix = f"{tm} " if tm else ""
            lines.append(f"  {prefix}{move}" + (f" ({extra})" if extra else ""))
    evolution = record.get("evolution") or []
    if evolution:
        lines.append("Evolution:")
        for row in evolution:
            start = str(row.get("from") or "").strip()
            end = str(row.get("to") or "").strip()
            condition = str(row.get("condition") or "").strip()
            if start and end and condition:
                lines.append(f"  {start} → {condition} → {end}")
            elif end and condition:
                lines.append(f"  {condition} → {end}")
            elif end:
                lines.append(f"  {end}")
    if record.get("description"):
        lines.append(record["description"])
    return lines
