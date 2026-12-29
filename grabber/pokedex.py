"""Save Pokédex details scanned from the in-game summary screen."""

from __future__ import annotations

import json
import re
import sqlite3

_NUMBER = re.compile(r"(\d+(?:\.\d+)?)")
_NDEX = re.compile(r"\|\s*ndex\s*=\s*([^\n|}]+)", re.IGNORECASE)
STAT_KEYS = ("hp", "attack", "defense", "spatk", "spdef", "speed")
_METERS_TO_INCHES = 39.3700787402
_KG_TO_LBS = 2.2046226218
_NIDORAN_ALIASES = {
    "nidoranm": "Nidoran♂",
    "nidoran-m": "Nidoran♂",
    "nidoran m": "Nidoran♂",
    "nidoran male": "Nidoran♂",
    "nidoranf": "Nidoran♀",
    "nidoran-f": "Nidoran♀",
    "nidoran f": "Nidoran♀",
    "nidoran female": "Nidoran♀",
}


def canonical_pokedex_species(species: str, dex_number: str = "", record: dict | None = None) -> str:
    """Keep Nidoran scans on the wiki names Nidoran♀ and Nidoran♂."""
    name = " ".join(str(species or "").split())
    if not name:
        return ""
    folded = name.casefold()
    alias = _NIDORAN_ALIASES.get(folded)
    if alias:
        return alias
    bare = folded.replace("♀", "").replace("♂", "").replace("-", " ").strip()
    if bare != "nidoran":
        return name
    digits = re.sub(r"\D", "", str(dex_number or (record or {}).get("dex_number") or ""))
    number = digits.lstrip("0") or digits
    if number == "29":
        return "Nidoran♀"
    if number == "32":
        return "Nidoran♂"
    details = record if isinstance(record, dict) else {}
    male = str(details.get("gender_male") or "")
    female = str(details.get("gender_female") or "")
    if male.startswith("0") and female.startswith("100"):
        return "Nidoran♀"
    if male.startswith("100") and female.startswith("0"):
        return "Nidoran♂"
    if "♀" in name:
        return "Nidoran♀"
    if "♂" in name:
        return "Nidoran♂"
    return name


def ensure_pokedex_tables(conn: sqlite3.Connection) -> None:
    from grabber.store import connection_state

    if connection_state(conn).get("pokedex_tables_ready"):
        return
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
            ability2 TEXT NOT NULL DEFAULT '',
            hidden_ability TEXT NOT NULL DEFAULT '',
            ev_yield TEXT NOT NULL DEFAULT '',
            catch_rate TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            moves_json TEXT NOT NULL DEFAULT '',
            evolution_json TEXT NOT NULL DEFAULT ''
        )
        """
    )
    columns = {row[1] for row in conn.execute("PRAGMA table_info(pokedex_info)")}
    if "ability2" not in columns:
        conn.execute("ALTER TABLE pokedex_info ADD COLUMN ability2 TEXT NOT NULL DEFAULT ''")
    _repair_stat_totals(conn)
    connection_state(conn)["pokedex_tables_ready"] = True


def computed_stat_total(record: dict | None) -> str:
    """Add the six scanned base stats. The in-game Pokédex total is ignored."""
    if not isinstance(record, dict):
        return ""
    values = []
    for key in STAT_KEYS:
        raw = str(record.get(key) or "").strip()
        if not raw.isdigit():
            return ""
        values.append(int(raw))
    return str(sum(values))


def _repair_stat_totals(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        "SELECT species, hp, attack, defense, spatk, spdef, speed, stat_total FROM pokedex_info"
    ).fetchall()
    changed = False
    for row in rows:
        total = computed_stat_total({key: row[key] for key in STAT_KEYS})
        if (row["stat_total"] or "") == total:
            continue
        conn.execute(
            "UPDATE pokedex_info SET stat_total = ? WHERE species = ?",
            (total, row["species"]),
        )
        changed = True
    if changed:
        conn.commit()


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
        "ability2": "",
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
    record["stat_total"] = computed_stat_total(record)
    return record


def format_wiki_dex_number(raw: str) -> str:
    """Return the four-digit Pokédex number the wiki PokémonBox uses."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if not digits:
        return ""
    value = int(digits)
    if value <= 0:
        return ""
    return f"{value:04d}" if value <= 9999 else str(value)


def wiki_dex_number(conn, species: str) -> str:
    """Read ndex from the cached wiki page, ignoring the placeholder 000."""
    from grabber.wiki_cache import cached_item

    name = " ".join(str(species or "").split())
    if not name:
        return ""
    snapshot = cached_item(conn, name)
    if snapshot is None or snapshot.get("missing"):
        return ""
    match = _NDEX.search(snapshot.get("wikitext") or "")
    return format_wiki_dex_number(match.group(1) if match else "")


def national_dex_number(species: str) -> str:
    """Return the wiki-style national number for a species name."""
    from grabber.national_dex import NATIONAL_DEX

    name = " ".join(str(species or "").split())
    if not name:
        return ""
    if name in NATIONAL_DEX:
        return NATIONAL_DEX[name]
    folded = name.casefold()
    alias = _NIDORAN_ALIASES.get(folded)
    if alias:
        return NATIONAL_DEX.get(alias, "")
    for key, number in NATIONAL_DEX.items():
        if key.casefold() == folded:
            return number
    return ""


def pokemon_dex_number(conn, species: str, record: dict | None = None) -> str:
    """Pokédex number for the grabber list, matching the wiki when that page has one."""
    saved = record if isinstance(record, dict) else pokedex_record(conn, species)
    scanned = format_wiki_dex_number(saved.get("dex_number") or "")
    return wiki_dex_number(conn, species) or scanned or national_dex_number(species)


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
        "ability2",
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
        incoming_names = {
            str(row.get("move") or "").casefold()
            for row in rows
            if isinstance(row, dict) and str(row.get("move") or "").strip()
        }
        merged[key] = [
            row
            for row in merged[key]
            if isinstance(row, dict) and str(row.get("move") or "").casefold() not in incoming_names
        ]
        seen = set()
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


def _species_for_dex(conn, dex_number: str) -> str:
    digits = re.sub(r"\D", "", str(dex_number or ""))
    if not digits:
        return ""
    wanted = {digits, digits.lstrip("0") or "0", digits.zfill(3), digits.zfill(4)}
    from grabber.pokedex_scan import valid_species_name

    for row in conn.execute("SELECT species, dex_number FROM pokedex_info"):
        current = re.sub(r"\D", "", str(row["dex_number"] or ""))
        if not current:
            continue
        if current not in wanted and current.zfill(3) not in wanted and current.zfill(4) not in wanted:
            continue
        name = str(row["species"] or "").strip()
        if valid_species_name(name):
            return canonical_pokedex_species(name, str(row["dex_number"] or dex_number))
    return ""


def save_pokedex_scan(conn, found: dict) -> str:
    """Merge one Pokédex tab into the saved species record."""
    from grabber.pokedex_scan import valid_species_name

    ensure_pokedex_tables(conn)
    species = " ".join(str(found.get("species") or "").split())
    if not valid_species_name(species):
        species = _species_for_dex(conn, str(found.get("dex_number") or ""))
    species = canonical_pokedex_species(species, str(found.get("dex_number") or ""), found)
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
        "stat_total": "",
        "ability": _keep_ability(found.get("ability"), current["ability"], current["ability2"]),
        "ability2": _keep_ability2(found, current),
        "hidden_ability": _keep(found.get("hidden_ability"), current["hidden_ability"]),
        "ev_yield": _keep(found.get("ev_yield"), current["ev_yield"]),
        "catch_rate": _keep(found.get("catch_rate"), current["catch_rate"]),
        "description": _keep(found.get("description"), current["description"]),
    }
    fields["stat_total"] = computed_stat_total(fields)
    moves = _merge_moves(current.get("moves") or {}, found.get("moves") or {})
    evolution = _merge_evolution(current.get("evolution") or [], found.get("evolution") or [])
    conn.execute(
        """
        INSERT INTO pokedex_info (
            species, dex_number, types, category, height, weight, gender_male, gender_female,
            hp, attack, defense, spatk, spdef, speed, stat_total, ability, ability2, hidden_ability,
            ev_yield, catch_rate, description, moves_json, evolution_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            ability2 = excluded.ability2,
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
            fields["ability2"],
            fields["hidden_ability"],
            fields["ev_yield"],
            fields["catch_rate"],
            fields["description"],
            json.dumps(moves, ensure_ascii=False),
            json.dumps(evolution, ensure_ascii=False),
        ),
    )
    conn.commit()
    forget_move_learners(conn)
    from grabber.spoilers import mark_encountered

    mark_encountered(conn, "pokemon", saved)
    return saved


def forget_move_learners(conn) -> None:
    """Drop the cached list of who learns each move after a learnset changes."""
    from grabber.store import connection_state

    connection_state(conn).pop("move_learners", None)


def _clean(value) -> str:
    return " ".join(str(value or "").split())


def _keep_ability(found, current: str, current2: str) -> str:
    incoming = _clean(found)
    saved = _clean(current)
    second = _clean(current2)
    if incoming and second and incoming.casefold() == second.casefold() and saved:
        return saved
    return incoming or saved


def _keep_ability2(found: dict, current: dict) -> str:
    incoming = _clean(found.get("ability2"))
    incoming_first = _clean(found.get("ability"))
    saved = _clean(current.get("ability2"))
    saved_first = _clean(current.get("ability"))
    if incoming_first and saved and incoming_first.casefold() == saved.casefold():
        return saved
    if incoming and saved_first and incoming.casefold() == saved_first.casefold():
        return saved
    return incoming or saved


def _normalize_moves(moves) -> dict:
    incoming = moves if isinstance(moves, dict) else {}
    cleaned = {"level_up": [], "tm": []}
    for key in ("level_up", "tm"):
        for row in incoming.get(key) or []:
            if not isinstance(row, dict):
                continue
            move = _clean(row.get("move"))
            if not move:
                continue
            cleaned[key].append(
                {
                    "level": _clean(row.get("level")),
                    "move": move,
                    "power": _clean(row.get("power")),
                    "accuracy": _clean(row.get("accuracy")),
                    "pp": _clean(row.get("pp")),
                    "tm": _clean(row.get("tm")),
                }
            )
    return cleaned


def _normalize_evolution(rows) -> list[dict]:
    cleaned = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        start = _clean(row.get("from"))
        end = _clean(row.get("to"))
        condition = _clean(row.get("condition"))
        if not end and not start:
            continue
        cleaned.append({"from": start, "to": end, "condition": condition})
    return cleaned


def save_pokedex_record(conn, species: str, record: dict) -> str:
    """Replace the saved Pokédex details for one species."""
    ensure_pokedex_tables(conn)
    name = _clean(species)
    if not name:
        raise ValueError("Choose a Pokémon first.")
    current = pokedex_record(conn, name)
    saved = current["species"] or name
    incoming = record if isinstance(record, dict) else {}
    fields = {
        "dex_number": _clean(incoming.get("dex_number")),
        "types": _clean(incoming.get("types")),
        "category": _clean(incoming.get("category")),
        "height": _clean(incoming.get("height")),
        "weight": _clean(incoming.get("weight")),
        "gender_male": _clean(incoming.get("gender_male")),
        "gender_female": _clean(incoming.get("gender_female")),
        "hp": _clean(incoming.get("hp")),
        "attack": _clean(incoming.get("attack")),
        "defense": _clean(incoming.get("defense")),
        "spatk": _clean(incoming.get("spatk")),
        "spdef": _clean(incoming.get("spdef")),
        "speed": _clean(incoming.get("speed")),
        "stat_total": "",
        "ability": _clean(incoming.get("ability")),
        "ability2": _clean(incoming.get("ability2")),
        "hidden_ability": _clean(incoming.get("hidden_ability")),
        "ev_yield": _clean(incoming.get("ev_yield")),
        "catch_rate": _clean(incoming.get("catch_rate")),
        "description": _clean(incoming.get("description")),
    }
    fields["stat_total"] = computed_stat_total(fields)
    moves = _normalize_moves(incoming.get("moves") or {})
    evolution = _normalize_evolution(incoming.get("evolution") or [])
    conn.execute(
        """
        INSERT INTO pokedex_info (
            species, dex_number, types, category, height, weight, gender_male, gender_female,
            hp, attack, defense, spatk, spdef, speed, stat_total, ability, ability2, hidden_ability,
            ev_yield, catch_rate, description, moves_json, evolution_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            ability2 = excluded.ability2,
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
            fields["ability2"],
            fields["hidden_ability"],
            fields["ev_yield"],
            fields["catch_rate"],
            fields["description"],
            json.dumps(moves, ensure_ascii=False),
            json.dumps(evolution, ensure_ascii=False),
        ),
    )
    conn.commit()
    forget_move_learners(conn)
    return saved


def moves_text(rows: list, kind: str) -> str:
    """One move per line for the Pokédex editor."""
    lines = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        move = _clean(row.get("move"))
        if not move:
            continue
        first = _clean(row.get("tm") if kind == "tm" else row.get("level"))
        lines.append(
            " | ".join(
                [
                    first,
                    move,
                    _clean(row.get("power")),
                    _clean(row.get("accuracy")),
                    _clean(row.get("pp")),
                ]
            )
        )
    return "\n".join(lines)


def parse_moves_text(text: str, kind: str) -> list[dict]:
    """Read editor lines such as '1 | Tackle | 40 | 100 | 35'."""
    rows = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = [_clean(part) for part in line.split("|")]
        if len(parts) == 1:
            first, move, power, accuracy, pp = "", parts[0], "", "", ""
        else:
            first = parts[0]
            move = parts[1] if len(parts) > 1 else ""
            power = parts[2] if len(parts) > 2 else ""
            accuracy = parts[3] if len(parts) > 3 else ""
            pp = parts[4] if len(parts) > 4 else ""
        if not move:
            raise ValueError("Each move line needs a move name.")
        row = {
            "level": first if kind != "tm" else "",
            "tm": first if kind == "tm" else "",
            "move": move,
            "power": power,
            "accuracy": accuracy,
            "pp": pp,
        }
        rows.append(row)
    return rows


def evolution_text(rows: list) -> str:
    """One evolution step per line for the Pokédex editor."""
    lines = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        start = _clean(row.get("from"))
        condition = _clean(row.get("condition"))
        end = _clean(row.get("to"))
        if not start and not condition and not end:
            continue
        lines.append(" | ".join([start, condition, end]))
    return "\n".join(lines)


def parse_evolution_text(text: str) -> list[dict]:
    """Read editor lines such as 'Caterpie | Level 7 | Metapod'."""
    rows = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = [_clean(part) for part in line.split("|")]
        if len(parts) == 1:
            start, condition, end = "", "", parts[0]
        elif len(parts) == 2:
            start, condition, end = "", parts[0], parts[1]
        else:
            start, condition, end = parts[0], parts[1], parts[2]
        if not end:
            raise ValueError("Each evolution line needs the Pokémon it evolves into.")
        rows.append({"from": start, "condition": condition, "to": end})
    return rows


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
    abilities = [str(record.get(key) or "").strip() for key in ("ability", "ability2")]
    abilities = [name for name in abilities if name]
    if len(abilities) == 1:
        lines.append(f"Ability: {abilities[0]}")
    elif abilities:
        lines.append("Abilities: " + ", ".join(abilities))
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
