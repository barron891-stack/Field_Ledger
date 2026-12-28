"""Crafting recipes and farm plants from the local Adventurer's Journal catalog."""

from __future__ import annotations

import json
import re
from pathlib import Path

from grabber.items import item_record
from grabber.paths import data_dir

_CACHE: dict | None = None
_ROWS_CACHE: list[dict] | None = None
_ROWS_KEY: tuple | None = None
_QTY = re.compile(r"^(?:\d[\d,]*|\d+\s*-\s*\d+|\?)$")
_LEVEL = re.compile(r"^(?:\d+|\?|-)$")
_GROWTH_HOURS_AS_DAYS = re.compile(
    r"^(?P<hours>\d+(?:\.\d+)?)\s+hours\s+\((?P<span>\d+(?:\.\d+)?)\s+hours\)$",
    re.IGNORECASE,
)
_HEADER = {
    "received item",
    "received item 1",
    "received item 2",
    "lv.",
    "lv",
    "exp.",
    "exp",
    "value",
    "fuel",
    "type",
    "flux",
    "ore 1",
    "ore 2",
    "ingredient",
    "ingredient 1",
    "ingredient 2",
    "ingredient 3",
    "ingredient 4",
    "crafting ingredient",
    "qty",
    "handle",
    "tree sprite",
}
CHAPTERS = (
    "Apricorn Farming",
    "Berry Farming",
    "Carpentry",
    "Cooking",
    "Disassembly",
    "Handicraft",
    "Poké Ball Smithing",
    "Smelting",
    "Smithing",
)
BERRY_STAGES = (
    ("0", "Freshly planted seed"),
    ("1", "Seedling"),
    ("2", "Berry-specific tree without any berries"),
    ("3", "Berry tree with unripe berries"),
    ("4", "Berry tree with ripe berries, ready for harvest"),
)
ITEM_ALIASES = {
    "poké ball": "Poke Ball",
    "poke ball": "Poke Ball",
    "spent poké ball": "Spent Poke Ball",
    "spent poke ball": "Spent Poke Ball",
}
CRAFT_KINDS = {"recipe", "disassemble", "crop", "medicine"}


def crafting_path() -> Path:
    return data_dir() / "crafting.json"


def journal_path() -> Path:
    return data_dir() / "adventurer_journal.txt"


def _clean(value: str) -> str:
    return " ".join(str(value or "").replace("\u00a0", " ").split())


def _tokens(lines: list[str]) -> list[str]:
    return [_clean(line) for line in lines if _clean(line)]


def _is_qty(value: str) -> bool:
    return bool(_QTY.fullmatch(_clean(value)))


def _is_level(value: str) -> bool:
    return bool(_LEVEL.fullmatch(_clean(value)))


def _is_header(value: str) -> bool:
    return _clean(value).casefold() in _HEADER


def _slug(skill: str, name: str, kind: str) -> str:
    raw = f"{kind}-{skill}-{name}".casefold()
    raw = raw.replace("é", "e").replace("poké", "poke")
    return re.sub(r"[^a-z0-9]+", "-", raw).strip("-")


def saved_item_name(name: str) -> str:
    text = _clean(name)
    folded = text.replace("Poké", "Poke").replace("poké", "poke")
    return ITEM_ALIASES.get(folded.casefold(), folded)


def growth_text(value: str) -> str:
    text = _clean(value)
    match = _GROWTH_HOURS_AS_DAYS.fullmatch(text)
    if not match:
        return text
    hours = float(match.group("hours"))
    span = float(match.group("span"))
    if hours > 0 and abs((hours / 24) - span) <= 0.15:
        return f"{match.group('hours')} hours ({match.group('span')} days)"
    return text


def crop_item_name(name: str, skill: str) -> str:
    text = _clean(name)
    if skill == "Berry Farming" and not text.casefold().endswith(" berry"):
        return f"{text} Berry"
    if skill == "Apricorn Farming" and not text.casefold().endswith(" apricorn"):
        return f"{text} Apricorn"
    return text


def _chapter_lines(lines: list[str], title: str) -> list[str]:
    start = None
    for index, line in enumerate(lines):
        if _clean(line) == title and index > 200:
            start = index
            break
    if start is None:
        return []
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if _clean(lines[index]) == "________________":
            end = index
            break
    return lines[start:end]


def _table_tokens(lines: list[str], start: int) -> tuple[list[str], int]:
    tokens: list[str] = []
    index = start
    while index < len(lines):
        text = _clean(lines[index])
        if text == "________________":
            break
        if tokens and text == "Received Item":
            break
        if tokens and text in {"Received Item 1", "Bars", "Elemental Plates", "Disassembly of Fishing Loot"}:
            break
        if tokens and text and not _is_header(text) and text[0].isupper() and text.endswith("Recipes"):
            break
        if tokens and text in CHAPTERS:
            break
        if text:
            tokens.append(text)
        index += 1
    return tokens, index


def _skip_header(tokens: list[str]) -> tuple[list[str], list[str]]:
    header: list[str] = []
    index = 0
    while index < len(tokens) and _is_header(tokens[index]):
        header.append(tokens[index])
        index += 1
    return header, tokens[index:]


def _read_materials(tokens: list[str], index: int) -> tuple[list[dict], int]:
    materials: list[dict] = []
    while index < len(tokens):
        token = tokens[index]
        if _is_header(token) or token.endswith("Recipes") or token in CHAPTERS:
            break
        if _is_qty(token) and index + 1 < len(tokens) and not _is_qty(tokens[index + 1]) and not _is_level(tokens[index + 1]):
            materials.append({"qty": token.replace(",", ""), "item": saved_item_name(tokens[index + 1])})
            index += 2
            continue
        if materials:
            break
        if not _is_qty(token) and not _is_level(token):
            materials.append({"qty": "1", "item": saved_item_name(token)})
            index += 1
            continue
        break
    return materials, index


def _looks_like_recipe_name(token: str) -> bool:
    text = _clean(token)
    if not text or _is_header(text) or _is_qty(text) or text in {"-", "?"}:
        return False
    return bool(re.search(r"[A-Za-z]", text))


def _parse_named_recipes(tokens: list[str], skill: str, kind: str = "Recipe") -> list[dict]:
    header, body = _skip_header(tokens)
    has_type = any(item.casefold() == "type" for item in header)
    has_fuel = any(item.casefold() == "fuel" for item in header)
    has_value = any(item.casefold() == "value" for item in header)
    has_handle = any(item.casefold() == "handle" for item in header)
    recipes: list[dict] = []
    index = 0
    while index < len(body):
        if not _looks_like_recipe_name(body[index]):
            index += 1
            continue
        name = saved_item_name(body[index])
        index += 1
        plate_type = ""
        handle = ""
        if has_type and index < len(body) and not _is_level(body[index]) and not _is_qty(body[index]):
            plate_type = body[index]
            index += 1
        if has_handle and index < len(body) and not _is_level(body[index]):
            handle = "" if body[index] == "-" else body[index]
            index += 1
        elif index < len(body) and body[index] == "-":
            index += 1
        level = body[index] if index < len(body) else ""
        index += 1
        xp = body[index] if index < len(body) else ""
        index += 1
        fuel = ""
        if has_fuel:
            fuel = body[index] if index < len(body) else ""
            index += 1
        value = ""
        if has_value:
            value = body[index] if index < len(body) else ""
            index += 1
        materials, index = _read_materials(body, index)
        recipes.append({
            "id": _slug(skill, f"{name}-{handle}" if handle else name, "recipe"),
            "kind": "recipe",
            "skill": skill,
            "name": name,
            "unlock_kind": kind,
            "level": "" if level == "-" else level,
            "xp": xp,
            "value": value,
            "fuel": fuel,
            "type": plate_type,
            "handle": handle,
            "qty": "1",
            "materials": materials,
        })
    return recipes


def _starts_level_block(tokens: list[str], index: int) -> bool:
    return (
        index + 2 < len(tokens)
        and _is_level(tokens[index])
        and _is_level(tokens[index + 1])
        and (_looks_like_recipe_name(tokens[index + 2]) or _is_qty(tokens[index + 2]))
    )


def _parse_qty_recipes(tokens: list[str], skill: str, kind: str) -> list[dict]:
    _header, body = _skip_header(tokens)
    recipes: list[dict] = []
    index = 0
    while index < len(body):
        outputs: list[dict] = []
        while index < len(body) and not _starts_level_block(body, index):
            qty = "1"
            if _is_qty(body[index]) and index + 1 < len(body) and _looks_like_recipe_name(body[index + 1]):
                qty = body[index].replace(",", "")
                index += 1
            if index < len(body) and _looks_like_recipe_name(body[index]):
                outputs.append({"qty": qty, "item": saved_item_name(body[index])})
                index += 1
                continue
            index += 1
            break
        if not outputs or not _starts_level_block(body, index):
            break
        name = outputs[0]["item"]
        qty = outputs[0]["qty"]
        level = body[index]
        xp = body[index + 1]
        index += 2
        materials = []
        if index < len(body) and _is_qty(body[index]) and index + 1 < len(body) and _looks_like_recipe_name(body[index + 1]):
            materials.append({"qty": body[index].replace(",", ""), "item": saved_item_name(body[index + 1])})
            index += 2
        elif index < len(body) and _looks_like_recipe_name(body[index]):
            materials.append({"qty": "1", "item": saved_item_name(body[index])})
            index += 1
        recipes.append({
            "id": _slug(skill, f"{name}-{materials[0]['item'] if materials else qty}", "disassemble" if kind == "Disassemble" else "recipe"),
            "kind": "recipe",
            "skill": skill,
            "name": name,
            "unlock_kind": kind,
            "level": level,
            "xp": xp,
            "value": "",
            "fuel": "",
            "type": "",
            "qty": qty,
            "outputs": outputs,
            "materials": materials,
        })
    return recipes


def _parse_plants(lines: list[str], skill: str) -> list[dict]:
    tokens = _tokens(lines)
    start = 0
    for index, token in enumerate(tokens):
        if token == "+50%":
            start = index + 1
            break
    plants: list[dict] = []
    index = start
    while index + 10 < len(tokens):
        name = tokens[index]
        if not _looks_like_recipe_name(name) or name in CHAPTERS:
            break
        level, difficulty, growth = tokens[index + 1:index + 4]
        cursor = index + 4
        if cursor < len(tokens) and tokens[cursor].startswith("("):
            growth = f"{growth} {tokens[cursor]}"
            cursor += 1
        if cursor + 7 >= len(tokens):
            break
        stage, seed, yield_text, xp = tokens[cursor:cursor + 4]
        values = tokens[cursor + 4:cursor + 8]
        growth = growth_text(growth)
        growth_ok = growth == "?" or "hour" in growth.casefold() or "day" in growth.casefold()
        if not (_is_level(level) and _is_level(difficulty) and growth_ok):
            break
        crop = crop_item_name(name, skill)
        plants.append({
            "id": _slug(skill, crop, "plant"),
            "kind": "plant",
            "skill": skill,
            "name": crop,
            "unlock_kind": "Crop",
            "level": level,
            "difficulty": difficulty,
            "growth": growth,
            "stage": stage,
            "seed": seed,
            "yield": yield_text,
            "xp": xp,
            "values": values,
            "stages": [{"stage": stage_id, "label": label} for stage_id, label in BERRY_STAGES],
        })
        index = cursor + 8
    return plants


def parse_journal(text: str) -> dict:
    lines = text.splitlines()
    recipes: list[dict] = []
    plants: list[dict] = []
    plants.extend(_parse_plants(_chapter_lines(lines, "Apricorn Farming"), "Apricorn Farming"))
    plants.extend(_parse_plants(_chapter_lines(lines, "Berry Farming"), "Berry Farming"))
    for skill in ("Carpentry", "Cooking", "Handicraft", "Poké Ball Smithing", "Smithing"):
        chapter = _chapter_lines(lines, skill)
        index = 0
        while index < len(chapter):
            if _clean(chapter[index]) == "Received Item":
                tokens, index = _table_tokens(chapter, index)
                recipes.extend(_parse_named_recipes(tokens, skill))
                continue
            index += 1
    chapter = _chapter_lines(lines, "Disassembly")
    index = 0
    while index < len(chapter):
        title = _clean(chapter[index])
        if title in {"Received Item", "Received Item 1"}:
            tokens, index = _table_tokens(chapter, index)
            recipes.extend(_parse_qty_recipes(tokens, "Disassembly", "Disassemble"))
            continue
        index += 1
    chapter = _chapter_lines(lines, "Smelting")
    index = 0
    while index < len(chapter):
        if _clean(chapter[index]) == "Received Item":
            tokens, index = _table_tokens(chapter, index)
            header, _body = _skip_header(tokens)
            if header and _clean(header[0]).casefold() == "received item" and any(_is_qty(token) for token in tokens[len(header):len(header) + 1]):
                recipes.extend(_parse_qty_recipes(tokens, "Smelting", "Recipe"))
            else:
                recipes.extend(_parse_named_recipes(tokens, "Smelting"))
            continue
        index += 1
    return {
        "source": "The Adventurer's Journal",
        "recipes": recipes,
        "plants": plants,
    }


def write_catalog(journal: Path | None = None, dest: Path | None = None) -> dict:
    source = journal or journal_path()
    catalog = parse_journal(source.read_text(encoding="utf-8"))
    target = dest or crafting_path()
    target.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    return catalog


def load_catalog() -> dict:
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    path = crafting_path()
    if path.exists():
        catalog = json.loads(path.read_text(encoding="utf-8"))
        for plant in catalog.get("plants") or []:
            plant["growth"] = growth_text(plant.get("growth") or "")
        _CACHE = catalog
        return _CACHE
    journal = journal_path()
    if journal.exists():
        _CACHE = write_catalog(journal, path)
        return _CACHE
    _CACHE = {"source": "", "recipes": [], "plants": []}
    return _CACHE


def clear_cache() -> None:
    global _CACHE, _ROWS_CACHE, _ROWS_KEY
    _CACHE = None
    _ROWS_CACHE = None
    _ROWS_KEY = None


def _catalog_rows() -> list[dict]:
    catalog = load_catalog()
    return list(catalog.get("recipes") or []) + list(catalog.get("plants") or [])


def _has_table(conn, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


def _display_name(row: dict) -> str:
    name = row.get("name") or ""
    handle = str(row.get("handle") or "").strip()
    if handle:
        return f"{name} ({handle} handle)"
    return name


def _unlock_stub(skill: str, item: str, kind: str, level: str = "") -> dict:
    kind_key = _clean(kind).casefold()
    plant = kind_key == "crop"
    return {
        "id": _slug(skill, item, "unlock"),
        "kind": "plant" if plant else "recipe",
        "skill": skill,
        "name": saved_item_name(item),
        "unlock_kind": kind or ("Crop" if plant else "Recipe"),
        "level": "" if level is None else str(level),
        "xp": "",
        "value": "",
        "fuel": "",
        "type": "",
        "handle": "",
        "qty": "1",
        "materials": [],
        "journal": False,
    }


def _unlock_rows(conn) -> list[dict]:
    if conn is None or not _has_table(conn, "skill_unlocks"):
        return []
    stubs = []
    for row in conn.execute("SELECT skill, item, level, kind FROM skill_unlocks"):
        kind = str(row["kind"] or "")
        if kind.casefold() not in CRAFT_KINDS:
            continue
        skill = str(row["skill"] or "")
        item = str(row["item"] or "")
        if not skill or not item:
            continue
        if find_craft(skill, item, kind, conn=None):
            continue
        stubs.append(_unlock_stub(skill, item, kind, row["level"]))
    return stubs


def _unlock_key(conn) -> tuple | None:
    if conn is None or not _has_table(conn, "skill_unlocks"):
        return None
    return tuple(
        (row["skill"], row["item"], row["level"], row["kind"])
        for row in conn.execute("SELECT skill, item, level, kind FROM skill_unlocks ORDER BY skill, item, kind")
    )


def _rows(conn=None) -> list[dict]:
    global _ROWS_CACHE, _ROWS_KEY
    key = (id(load_catalog()), _unlock_key(conn))
    if _ROWS_CACHE is not None and _ROWS_KEY == key:
        return _ROWS_CACHE
    _ROWS_CACHE = _catalog_rows() + _unlock_rows(conn)
    _ROWS_KEY = key
    return _ROWS_CACHE


def craft_by_id(craft_id: str, conn=None) -> dict | None:
    needle = _clean(craft_id)
    for row in _rows(conn):
        if row.get("id") == needle:
            return dict(row)
    return None


def _item_keys(item: str, skill: str = "") -> set[str]:
    keys = {_clean(item).casefold(), saved_item_name(item).casefold()}
    if skill:
        keys.add(crop_item_name(item, skill).casefold())
        keys.add(crop_item_name(saved_item_name(item), skill).casefold())
    return {key for key in keys if key}


def _recipe_matches(row: dict, item_key: str) -> bool:
    row_name = saved_item_name(row.get("name") or "").casefold()
    handle = str(row.get("handle") or "").casefold()
    display = _display_name(row).casefold()
    if row_name == item_key or display == item_key:
        return True
    return bool(handle and item_key.startswith(row_name) and handle in item_key)


def find_craft(skill: str, item: str, kind: str = "", conn=None) -> dict | None:
    skill_key = _clean(skill).casefold()
    kind_key = _clean(kind).casefold()
    item_keys = _item_keys(item, skill)
    rows = _catalog_rows() if conn is None else _rows(conn)

    def match(row: dict, skill_required: bool) -> bool:
        if skill_required and str(row.get("skill") or "").casefold() != skill_key:
            return False
        if kind_key == "crop":
            return row.get("kind") == "plant" and saved_item_name(row.get("name") or "").casefold() in item_keys
        if row.get("kind") != "recipe":
            return False
        if any(_recipe_matches(row, key) for key in item_keys):
            return True
        if kind_key == "disassemble":
            return any(saved_item_name(mat.get("item") or "").casefold() in item_keys for mat in row.get("materials") or [])
        return False

    for row in rows:
        if match(row, True):
            return dict(row)
    if kind_key in {"recipe", "medicine", "disassemble", ""}:
        for row in rows:
            if match(row, False):
                return dict(row)
    return None


def _item_value(conn, name: str, fallback: str = "") -> str:
    record = item_record(conn, saved_item_name(name))
    if record.get("sell_value") is not None:
        return str(record["sell_value"])
    return fallback


def _unlock_level(conn, skill: str, item: str, handle: str = "") -> str:
    if not _has_table(conn, "skill_unlocks"):
        return ""
    names = [item, saved_item_name(item)]
    if item == "Poke Ball":
        names.append("Poké Ball")
    if handle:
        names.extend([
            f"{item} ({handle} handle)",
            f"{item} ({handle} Handle)",
            f"{saved_item_name(item)} ({handle} handle)",
        ])
    seen = set()
    for name in names:
        key = name.casefold()
        if not name or key in seen:
            continue
        seen.add(key)
        row = conn.execute(
            "SELECT level FROM skill_unlocks WHERE skill = ? COLLATE NOCASE AND item = ? COLLATE NOCASE",
            (skill, name),
        ).fetchone()
        if row is not None:
            return "" if row["level"] is None else str(row["level"])
    return ""


def _tracked_xp_each(conn, item: str) -> str:
    from grabber.items import item_found_record

    record = item_found_record(conn, saved_item_name(item))
    rates: list[int] = []
    for harvest in record.get("harvests") or []:
        xp = harvest.get("xp")
        qty = harvest.get("quantity")
        if isinstance(xp, int) and isinstance(qty, int) and qty > 0 and xp % qty == 0:
            rates.append(xp // qty)
    if not rates:
        return ""
    if len(set(rates)) == 1:
        return str(rates[0])
    return ""


def craft_card(conn, row: dict) -> dict:
    name = row.get("name") or ""
    return {
        "id": row.get("id") or "",
        "kind": row.get("kind") or "recipe",
        "name": _display_name(row),
        "skill": row.get("skill") or "",
        "level": row.get("level") or "",
        "xp": row.get("xp") or "",
        "growth": row.get("growth") or "",
        "stage": row.get("stage") or "",
        "value": _item_value(conn, name, str(row.get("value") or (row.get("values") or [""])[0] or "")),
        "materials": [mat.get("item") or "" for mat in row.get("materials") or []],
        "unlock_kind": row.get("unlock_kind") or "",
        "handle": row.get("handle") or "",
    }


def craft_detail(conn, craft_id: str) -> dict:
    row = craft_by_id(craft_id, conn)
    if row is None:
        return {}
    name = row.get("name") or ""
    detail = dict(row)
    detail["name"] = _display_name(row)
    detail["value"] = _item_value(conn, name, str(row.get("value") or ""))
    detail["unlock_level"] = _unlock_level(conn, row.get("skill") or "", name, str(row.get("handle") or ""))
    detail["item"] = saved_item_name(name)
    if row.get("kind") == "plant":
        detail["tracked_xp"] = _tracked_xp_each(conn, name)
        if not detail.get("value"):
            detail["value"] = _item_value(conn, name, str((row.get("values") or [""])[0] or ""))
    if str(row.get("skill") or "") == "Cooking":
        detail["note"] = "Listed XP is the journal Exp column. Landing in the green zone awards two thirds of that cooking XP."
    related = []
    for other in _rows(conn):
        if other.get("id") == row.get("id"):
            continue
        if str(other.get("skill") or "") == str(row.get("skill") or "") and saved_item_name(other.get("name") or "").casefold() == saved_item_name(name).casefold():
            related.append({"id": other.get("id") or "", "name": _display_name(other), "materials": [mat.get("item") or "" for mat in other.get("materials") or []]})
    detail["related"] = related
    for material in detail.get("materials") or []:
        material["item"] = saved_item_name(material.get("item") or "")
        material["value"] = _item_value(conn, material["item"])
    for output in detail.get("outputs") or []:
        output["item"] = saved_item_name(output.get("item") or "")
    return detail


def list_crafts(conn, search: str = "") -> list[dict]:
    needle = _clean(search).casefold()
    cards = [craft_card(conn, row) for row in _rows(conn)]
    if not needle:
        return cards
    kept = []
    for card in cards:
        hay = " ".join([
            card["name"],
            card["skill"],
            card["kind"],
            card.get("growth") or "",
            " ".join(card.get("materials") or []),
        ]).casefold()
        if needle in hay:
            kept.append(card)
    return kept


def crafts_for_item(item: str) -> list[dict]:
    needle = saved_item_name(item).casefold()
    found = []
    for row in _catalog_rows():
        names = [saved_item_name(row.get("name") or "").casefold()]
        names.extend(saved_item_name(mat.get("item") or "").casefold() for mat in row.get("materials") or [])
        if needle in names:
            found.append({"id": row.get("id") or "", "name": row.get("name") or "", "skill": row.get("skill") or "", "kind": row.get("kind") or ""})
    return found


def attach_unlock_crafts(skill: str, unlocks: list[dict]) -> list[dict]:
    attached = []
    for row in unlocks:
        item = dict(row)
        kind = str(item.get("kind") or "")
        craft = find_craft(skill, item.get("item") or "", kind) if kind.casefold() in CRAFT_KINDS else None
        if craft is None and kind.casefold() in CRAFT_KINDS:
            craft = _unlock_stub(skill, item.get("item") or "", kind, item.get("level"))
        item["craft_id"] = craft.get("id") if craft else ""
        attached.append(item)
    return attached
