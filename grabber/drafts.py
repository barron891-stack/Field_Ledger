"""Draft wiki sections from grabber locations, shops, Pokémon, items, skills, and moves."""

from __future__ import annotations

from pathlib import Path

from grabber.battles import battle_item_rows
from grabber.items import (
    _harvest_location,
    confirmed_item_catalog,
    item_record,
    parse_shops,
    shop_services,
)
from grabber.skills import connection_db_path, item_skill_unlocks, skill_catalog, skill_record, skill_thumbnail
from grabber.moves import default_move_wiki_page, ensure_move_tables, learner_index
from grabber.pokedex import pokedex_has_data, pokedex_record
from grabber.pokemon import pokemon_catalog
from grabber.review import clean_description
from grabber.wiki_cache import cached_item
from grabber.wiki_text import (
    DEFAULT_SKILLS_PAGE,
    item_image_name,
    item_page_text,
    keep_wiki_item_extras,
    publish_item_types,
    location_page_text,
    merge_pokeforce_section,
    move_page_text,
    pokemon_page_text,
    pokeforce_location_text,
    pokeforce_pokemon_text,
    shop_page_text,
    shop_store_name,
    shop_wiki_title,
    skill_image_name,
    skill_page_text,
    skills_page_text,
)


def find_observations(
    conn,
    index: dict[str, str] | None = None,
    *,
    items: list[dict] | None = None,
    pokemon_rows: list[dict] | None = None,
) -> dict:
    """Places, Pokémon, and battle loot the grabber can list on the wiki."""
    items = list(items) if items is not None else confirmed_item_catalog(conn, index)
    item_rows = {row["item"]: row for row in items}
    locations: dict[str, dict] = {}
    pokemon: dict[str, dict] = {}

    def place_entry(name: str) -> dict:
        return locations.setdefault(name, {"pokemon": [], "items": [], "battle": []})

    def poke_entry(name: str) -> dict:
        return pokemon.setdefault(name, {"routes": [], "battle": [], "pokedex": {}})

    for row in items:
        for place in row.get("found_places") or []:
            entry = place_entry(place)
            if row["item"] not in entry["items"]:
                entry["items"].append(row["item"])
        for loot in row.get("battle_loot") or []:
            place = loot.get("location") or ""
            if place:
                entry = place_entry(place)
                entry["battle"].append({
                    "item": row["item"],
                    "species": loot.get("species") or "",
                    "method": loot.get("method") or "",
                    "location": place,
                })

    for drop in battle_item_rows(conn):
        species = (drop.get("species") or "").strip()
        if not species:
            continue
        entry = poke_entry(species)
        loot = {
            "species": species,
            "method": drop.get("method") or "",
            "location": drop.get("location") or "",
            "item": drop.get("item") or "",
        }
        if loot not in entry["battle"]:
            entry["battle"].append(loot)

    for poke in pokemon_rows if pokemon_rows is not None else pokemon_catalog(conn):
        entry = poke_entry(poke["species"])
        record = pokedex_record(conn, poke["species"])
        if pokedex_has_data(record):
            entry["pokedex"] = record
        for route in poke.get("routes") or []:
            if route and route not in entry["routes"]:
                entry["routes"].append(route)
            if not route:
                continue
            place = place_entry(route)
            if poke["species"] not in place["pokemon"]:
                place["pokemon"].append(poke["species"])

    for place, entry in locations.items():
        entry["pokemon"].sort(key=str.casefold)
        entry["items"].sort(key=str.casefold)
        entry["battle"] = _unique_place_loot(entry["battle"])
    for name, entry in pokemon.items():
        entry["routes"].sort(key=str.casefold)
        entry["battle"] = _unique_pokemon_loot(entry["battle"])
        if not pokedex_has_data(entry.get("pokedex")):
            record = pokedex_record(conn, name)
            if pokedex_has_data(record):
                entry["pokedex"] = record
    return {"items": item_rows, "locations": locations, "pokemon": pokemon}


def shop_catalog(
    conn,
    index: dict[str, str] | None = None,
    observations: dict | None = None,
) -> dict[str, list[dict]]:
    """Scanned shop inventories keyed by store name."""
    observations = observations if observations is not None else find_observations(conn, index)
    shops: dict[str, list[dict]] = {}
    for row in observations["items"].values():
        record = item_record(conn, row["item"])
        for shop in parse_shops(record["shops"]):
            shops.setdefault(shop["store"], []).append({
                "item": row["item"],
                "cost": shop.get("cost"),
                "category": record["category"] or "",
            })
    for service in shop_services(conn):
        shops.setdefault(service["store"], []).append({
            "item": service["offer"],
            "cost": service.get("cost"),
            "category": "Service",
            "service": True,
            "note": service.get("note") or "",
        })
    for rows in shops.values():
        rows.sort(key=lambda item: item["item"].casefold())
    return shops


def skill_draft_records(conn) -> list[dict]:
    """Saved skills with unlocks and thumbnail paths for wiki drafts."""
    db_path = connection_db_path(conn)
    records = []
    for row in skill_catalog(conn):
        record = skill_record(conn, row["skill"])
        record["thumbnail"] = skill_thumbnail(db_path, record["skill"])
        records.append(record)
    return records


def skill_draft_images(records: list[dict]) -> dict[str, str]:
    images = {}
    for record in records:
        image = skill_image_name(record.get("skill") or "", record.get("thumbnail") or "")
        if image:
            images[record["skill"]] = image
    return images


def skills_overview_text(conn, records: list[dict] | None = None) -> str:
    records = skill_draft_records(conn) if records is None else records
    snapshot = cached_item(conn, "Skills")
    current = snapshot["wikitext"] if snapshot and snapshot.get("wikitext") else DEFAULT_SKILLS_PAGE
    return skills_page_text(current, records, skill_draft_images(records))


def _draft_card(kind: str, title: str) -> dict:
    return {"kind": kind, "title": title, "detail": kind}


def _item_draft_page(conn, row: dict) -> dict:
    record = item_record(conn, row["item"])
    snapshot = cached_item(conn, record.get("wiki_page") or row["item"])
    current = snapshot["wikitext"] if snapshot and not snapshot.get("missing") else ""
    item_type, wiki_category = publish_item_types(record["category"], current)
    text = item_page_text(
        row["item"],
        clean_description(record["description"]),
        item_type,
        record["sell_value"],
        record["shops"],
        item_image_name(row["item"], record["thumbnail"]),
        wiki_category,
        row.get("found_places") or [],
        row.get("battle_loot") or [],
        item_skill_unlocks(conn, row["item"]),
    )
    if current:
        text = keep_wiki_item_extras(text, current)
    return {"kind": "Item", "title": row["item"], "text": text}


def _shop_draft_page(store: str, rows: list[dict]) -> dict:
    return {
        "kind": "Shop",
        "title": shop_wiki_title(store),
        "text": shop_page_text(store, rows),
    }


def _location_draft_page(place: str, entry: dict) -> dict:
    return {
        "kind": "Location",
        "title": place,
        "text": location_page_text(place, entry["pokemon"], entry["items"], entry["battle"]),
    }


def _pokemon_draft_page(conn, species: str, entry: dict) -> dict:
    return {
        "kind": "Pokémon",
        "title": species,
        "text": pokemon_page_text(species, entry["routes"], entry["battle"], entry.get("pokedex"), conn),
    }


def _skill_draft_page(record: dict) -> dict:
    return {
        "kind": "Skill",
        "title": record["skill"],
        "text": skill_page_text(
            record,
            skill_image_name(record["skill"], record.get("thumbnail") or ""),
        ),
    }


def _move_draft_title(conn, name: str, wiki_page: str = "") -> str:
    title = wiki_page or default_move_wiki_page(conn, name)
    if title.casefold() == (name or "").casefold():
        title = default_move_wiki_page(conn, name)
    return title


def _move_draft_records(conn) -> list[dict]:
    from grabber.moves import _row_to_record

    ensure_move_tables(conn)
    learners = learner_index(conn)
    records = []
    for raw in conn.execute("SELECT * FROM move_info ORDER BY name COLLATE NOCASE, identifier"):
        record = _row_to_record(raw)
        record["learners"] = learners.get(record["name"].casefold()) or {"level_up": [], "tm": []}
        record["wiki_page"] = _move_draft_title(conn, record["name"], record.get("wiki_page") or "")
        records.append(record)
    return records


def _move_draft_page(record: dict) -> dict:
    return {
        "kind": "Move",
        "title": record.get("wiki_page") or record["name"],
        "text": move_page_text(record, record.get("learners")),
    }


def _draft_item_names(conn) -> list[str]:
    """Item titles that belong on the Drafts list, without wiki compare."""
    from grabber.export import _harvest_rows
    from grabber.starter import starter_item_locations

    grouped: dict[str, str] = {}
    for harvest in _harvest_rows(conn, statuses=("raw", "confirmed")):
        for drop in harvest["drops"]:
            item = drop["item"]
            grouped.setdefault(item.casefold(), item)
    for drop in battle_item_rows(conn):
        item = drop.get("item") or ""
        if item:
            grouped.setdefault(item.casefold(), item)
    for row in conn.execute("SELECT item, description, thumbnail, shops FROM item_info"):
        item = row["item"]
        key = item.casefold()
        if key in grouped:
            continue
        thumbnail = row["thumbnail"] or ""
        description = row["description"] or ""
        shops = parse_shops(row["shops"])
        if not description.strip() and not (thumbnail and Path(thumbnail).is_file()) and not shops:
            continue
        grouped[key] = item
    for item in starter_item_locations(conn):
        grouped.setdefault(item.casefold(), item)
    return list(grouped.values())


def _draft_shop_stores(conn) -> list[str]:
    stores: list[str] = []
    seen: set[str] = set()
    for row in conn.execute("SELECT shops FROM item_info"):
        for shop in parse_shops(row["shops"]):
            store = shop.get("store") or ""
            key = store.casefold()
            if store and key not in seen:
                seen.add(key)
                stores.append(store)
    for service in shop_services(conn):
        store = service.get("store") or ""
        key = store.casefold()
        if store and key not in seen:
            seen.add(key)
            stores.append(store)
    return stores


def _draft_location_names(conn, pokemon_rows: list[dict] | None = None) -> list[str]:
    from grabber.export import _harvest_rows
    from grabber.starter import starter_item_locations

    places: list[str] = []
    seen: set[str] = set()

    def add(place: str) -> None:
        name = (place or "").strip()
        key = name.casefold()
        if name and key not in seen:
            seen.add(key)
            places.append(name)

    for harvest in _harvest_rows(conn, statuses=("raw", "confirmed")):
        add(_harvest_location(conn, harvest["event_id"]))
    for drop in battle_item_rows(conn):
        add(drop.get("location") or "")
    for locations in starter_item_locations(conn).values():
        for place in locations:
            add(place)
    for poke in pokemon_rows if pokemon_rows is not None else pokemon_catalog(conn):
        for route in poke.get("routes") or []:
            add(route)
    return places


def _draft_pokemon_names(conn, pokemon_rows: list[dict] | None = None) -> list[str]:
    battle_species = {
        (drop.get("species") or "").strip()
        for drop in battle_item_rows(conn)
        if (drop.get("species") or "").strip()
    }
    names: list[str] = []
    seen: set[str] = set()
    for poke in pokemon_rows if pokemon_rows is not None else pokemon_catalog(conn):
        species = poke["species"]
        record = pokedex_record(conn, species)
        if not (poke.get("routes") or species in battle_species or pokedex_has_data(record)):
            continue
        key = species.casefold()
        if key not in seen:
            seen.add(key)
            names.append(species)
    for species in battle_species:
        key = species.casefold()
        if key not in seen:
            seen.add(key)
            names.append(species)
    return names


def draft_index(conn, index: dict[str, str] | None = None) -> list[dict]:
    """Draft kinds and titles, without building every wiki page."""
    del index
    cards = [_draft_card("Item", item) for item in _draft_item_names(conn)]
    cards.extend(_draft_card("Shop", shop_wiki_title(store)) for store in _draft_shop_stores(conn))
    pokemon_rows = pokemon_catalog(conn)
    cards.extend(_draft_card("Location", place) for place in _draft_location_names(conn, pokemon_rows))
    cards.extend(_draft_card("Pokémon", species) for species in _draft_pokemon_names(conn, pokemon_rows))
    skill_records = skill_catalog(conn)
    if skill_records:
        cards.append(_draft_card("Skill", "Skills"))
        cards.extend(_draft_card("Skill", row["skill"]) for row in skill_records)
    ensure_move_tables(conn)
    for raw in conn.execute("SELECT name, wiki_page FROM move_info"):
        cards.append(_draft_card("Move", _move_draft_title(conn, raw["name"], raw["wiki_page"] or "")))
    cards.sort(key=lambda row: (row["kind"], row["title"].casefold()))
    return cards


def build_draft_page(
    conn,
    title: str,
    kind: str = "",
    index: dict[str, str] | None = None,
    observations: dict | None = None,
) -> dict:
    """Build one draft page. Opening a draft does not build the rest of the catalog."""
    wanted_title = (title or "").strip()
    wanted_kind = (kind or "").strip()
    if not wanted_title:
        return {}
    observations = observations if observations is not None else find_observations(conn, index)

    def match(row_kind: str, row_title: str) -> bool:
        if wanted_kind and row_kind != wanted_kind:
            return False
        return row_title == wanted_title

    if wanted_kind in {"", "Item"}:
        for row in observations["items"].values():
            if match("Item", row["item"]):
                return _item_draft_page(conn, row)
        if wanted_kind == "Item":
            return {}
    if wanted_kind in {"", "Shop"}:
        store = shop_store_name(wanted_title)
        shops = shop_catalog(conn, index, observations)
        for name, rows in shops.items():
            if match("Shop", shop_wiki_title(name)) or (wanted_kind == "Shop" and name == store):
                return _shop_draft_page(name, rows)
        if wanted_kind == "Shop":
            return {}
    if wanted_kind in {"", "Location"}:
        for place, entry in observations["locations"].items():
            if match("Location", place):
                return _location_draft_page(place, entry)
        if wanted_kind == "Location":
            return {}
    if wanted_kind in {"", "Pokémon"}:
        for species, entry in observations["pokemon"].items():
            if not entry["routes"] and not entry["battle"] and not pokedex_has_data(entry.get("pokedex")):
                continue
            if match("Pokémon", species):
                return _pokemon_draft_page(conn, species, entry)
        if wanted_kind == "Pokémon":
            return {}
    if wanted_kind in {"", "Skill"}:
        skill_records = skill_draft_records(conn)
        if skill_records and match("Skill", "Skills"):
            return {"kind": "Skill", "title": "Skills", "text": skills_overview_text(conn, skill_records)}
        for record in skill_records:
            if match("Skill", record["skill"]):
                return _skill_draft_page(record)
        if wanted_kind == "Skill":
            return {}
    if wanted_kind in {"", "Move"}:
        for record in _move_draft_records(conn):
            title_name = record.get("wiki_page") or record["name"]
            if match("Move", title_name) or (wanted_kind == "Move" and record["name"] == wanted_title):
                return _move_draft_page(record)
    return {}


def draft_catalog(conn, index: dict[str, str] | None = None) -> list[dict]:
    """One draft page per item, shop, location, Pokémon, and skill the grabber knows."""
    observations = find_observations(conn, index)
    drafts = [_item_draft_page(conn, row) for row in observations["items"].values()]
    for store, rows in shop_catalog(conn, index, observations).items():
        drafts.append(_shop_draft_page(store, rows))
    for place, entry in observations["locations"].items():
        drafts.append(_location_draft_page(place, entry))
    for species, entry in observations["pokemon"].items():
        if not entry["routes"] and not entry["battle"] and not pokedex_has_data(entry.get("pokedex")):
            continue
        drafts.append(_pokemon_draft_page(conn, species, entry))
    skill_records = skill_draft_records(conn)
    if skill_records:
        drafts.append({
            "kind": "Skill",
            "title": "Skills",
            "text": skills_overview_text(conn, skill_records),
        })
        drafts.extend(_skill_draft_page(record) for record in skill_records)
    drafts.extend(_move_draft_page(record) for record in _move_draft_records(conn))
    drafts.sort(key=lambda row: (row["kind"], row["title"].casefold()))
    return drafts


def location_update_text(current: str, place: str, pokemon: list[str], items: list[str], battle_loot: list[dict]) -> str:
    section = pokeforce_location_text(place, pokemon, items, battle_loot)
    if not section.strip():
        return current
    return merge_pokeforce_section(current, section)


def pokemon_wiki_observation(conn, species: str, routes: list[str], pokedex: dict | None = None) -> dict:
    """Wiki compare inputs for one Pokémon, without rebuilding every observation."""
    from grabber.battles import battle_item_rows

    name = " ".join((species or "").split())
    key = name.casefold()
    battle = []
    for drop in battle_item_rows(conn):
        found = (drop.get("species") or "").strip()
        if found.casefold() != key:
            continue
        loot = {
            "species": found,
            "method": drop.get("method") or "",
            "location": drop.get("location") or "",
            "item": drop.get("item") or "",
        }
        if loot not in battle:
            battle.append(loot)
    return {
        "pokemon": {
            name: {
                "routes": list(routes),
                "battle": _unique_pokemon_loot(battle),
                "pokedex": pokedex or {},
            }
        }
    }


def pokemon_update_text(
    current: str,
    species: str,
    routes: list[str],
    battle_loot: list[dict],
    pokedex: dict | None = None,
    conn=None,
) -> str:
    return pokeforce_pokemon_text(species, routes, battle_loot, pokedex, conn)


def _unique_place_loot(rows: list[dict]) -> list[dict]:
    seen = set()
    unique = []
    for row in rows:
        key = (
            (row.get("item") or "").casefold(),
            (row.get("species") or "").casefold(),
            (row.get("location") or "").casefold(),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    unique.sort(key=lambda row: ((row.get("item") or "").casefold(), (row.get("species") or "").casefold()))
    return unique


def _unique_pokemon_loot(rows: list[dict]) -> list[dict]:
    seen = set()
    unique = []
    for row in rows:
        key = (
            (row.get("item") or "").casefold(),
            (row.get("method") or "").casefold(),
            (row.get("location") or "").casefold(),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    unique.sort(key=lambda row: ((row.get("item") or "").casefold(), (row.get("location") or "").casefold()))
    return unique
