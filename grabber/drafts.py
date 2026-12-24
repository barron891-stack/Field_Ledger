"""Draft wiki sections from grabber locations, shops, Pokémon, items, skills, and moves."""

from __future__ import annotations

from grabber.battles import battle_item_rows
from grabber.items import confirmed_item_catalog, item_record, parse_shops, shop_services
from grabber.skills import connection_db_path, item_skill_unlocks, skill_catalog, skill_record, skill_thumbnail
from grabber.moves import move_catalog
from grabber.pokedex import pokedex_has_data, pokedex_record
from grabber.pokemon import pokemon_catalog
from grabber.review import clean_description
from grabber.wiki_cache import cached_item
from grabber.wiki_text import (
    DEFAULT_SKILLS_PAGE,
    classify,
    item_image_name,
    item_page_text,
    location_page_text,
    merge_pokeforce_section,
    move_page_text,
    pokemon_page_text,
    pokeforce_location_text,
    pokeforce_pokemon_text,
    shop_page_text,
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


def shop_catalog(conn, index: dict[str, str] | None = None) -> dict[str, list[dict]]:
    """Scanned shop inventories keyed by store name."""
    observations = find_observations(conn, index)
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


def draft_catalog(conn, index: dict[str, str] | None = None) -> list[dict]:
    """One draft page per item, shop, location, Pokémon, and skill the grabber knows."""
    observations = find_observations(conn, index)
    drafts = []

    for row in observations["items"].values():
        record = item_record(conn, row["item"])
        item_type, wiki_category = classify(record["category"])
        drafts.append({
            "kind": "Item",
            "title": row["item"],
            "text": item_page_text(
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
            ),
        })

    for store, rows in shop_catalog(conn, index).items():
        drafts.append({
            "kind": "Shop",
            "title": shop_wiki_title(store),
            "text": shop_page_text(store, rows),
        })

    for place, entry in observations["locations"].items():
        drafts.append({
            "kind": "Location",
            "title": place,
            "text": location_page_text(place, entry["pokemon"], entry["items"], entry["battle"]),
        })

    for species, entry in observations["pokemon"].items():
        if not entry["routes"] and not entry["battle"] and not pokedex_has_data(entry.get("pokedex")):
            continue
        drafts.append({
            "kind": "Pokémon",
            "title": species,
            "text": pokemon_page_text(species, entry["routes"], entry["battle"], entry.get("pokedex"), conn),
        })

    skill_records = skill_draft_records(conn)
    if skill_records:
        drafts.append({
            "kind": "Skill",
            "title": "Skills",
            "text": skills_overview_text(conn, skill_records),
        })
        for record in skill_records:
            drafts.append({
                "kind": "Skill",
                "title": record["skill"],
                "text": skill_page_text(
                    record,
                    skill_image_name(record["skill"], record.get("thumbnail") or ""),
                ),
            })

    for record in move_catalog(conn):
        drafts.append({
            "kind": "Move",
            "title": record.get("wiki_page") or record["name"],
            "text": move_page_text(record, record.get("learners")),
        })

    drafts.sort(key=lambda row: (row["kind"], row["title"].casefold()))
    return drafts


def location_update_text(current: str, place: str, pokemon: list[str], items: list[str], battle_loot: list[dict]) -> str:
    section = pokeforce_location_text(place, pokemon, items, battle_loot)
    if not section.strip():
        return current
    return merge_pokeforce_section(current, section)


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
