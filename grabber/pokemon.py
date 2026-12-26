"""Pokémon tracker rows and the routes they were found at."""

from __future__ import annotations

import json
import re

from grabber.items import location_before, named_place
from grabber.store import delete_events, set_status

_FOUND_AT = re.compile(r"\s*Found at [^.]*\.", re.IGNORECASE)


_SHOP_NAMES = {
    "azalea farmers market",
    "azalea market",
    "bike shop",
    "cherrygrove mart",
    "goldenrod department store",
    "poké mart",
    "poke mart",
    "silph co department store",
    "silph co. department store",
    "violet market",
}
_SHOP_ENDINGS = (" market", " mart", " shop", " store")


def is_settlement(location: str) -> bool:
    """Cities and towns do not have Pokémon spawns."""
    place = named_place(location).casefold()
    return place.endswith(" city") or place.endswith(" town")


def is_shop(location: str) -> bool:
    """Shops do not have Pokémon spawns."""
    place = named_place(location).casefold()
    if not place:
        return False
    if place in _SHOP_NAMES or place.endswith("/inventory"):
        return True
    return place.endswith(_SHOP_ENDINGS) or " department store" in place


def usable_route(location: str) -> str:
    """Return a spawn route. Johto map loads, cities, towns, and shops are not routes."""
    place = named_place(location)
    if not place or is_settlement(place) or is_shop(place):
        return ""
    return place


def latest_area(conn) -> str:
    """Return the place the player is in now, including a named cave map load."""
    row = conn.execute("SELECT MAX(id) AS id FROM events").fetchone()
    if row is None or row["id"] is None:
        return ""
    return location_before(conn, int(row["id"]) + 1)


def _fields(row) -> dict:
    try:
        fields = json.loads(row["fields_json"] or "{}")
    except json.JSONDecodeError:
        fields = {}
    return fields if isinstance(fields, dict) else {}


def _is_species_row(row, fields: dict) -> bool:
    subject = (row["subject"] or "").strip()
    return row["kind"] == "tracker" and subject and subject != "Shiny log" and "species_id" in fields


def tracker_summary_with_route(summary: str, location: str) -> str:
    """Put the route on a tracker summary the same way harvest rows do."""
    cleaned = _FOUND_AT.sub("", summary or "").strip()
    place = named_place(location)
    if not place:
        return cleaned
    return f"{cleaned} Found at {place}.".strip()


def stamp_tracker_location(conn, event_id: int, location: str | None = None) -> str:
    """Save the route onto one species tracker row and mention it in the summary."""
    row = conn.execute(
        "SELECT id, kind, subject, summary, fields_json FROM events WHERE id = ?",
        (event_id,),
    ).fetchone()
    if row is None:
        return ""
    fields = _fields(row)
    if not _is_species_row(row, fields):
        return ""
    place = named_place(location or "") or named_place(location_before(conn, event_id))
    summary = tracker_summary_with_route(row["summary"] or "", place)
    if not place:
        if fields.get("location") or summary != (row["summary"] or ""):
            fields.pop("location", None)
            conn.execute(
                "UPDATE events SET summary = ?, fields_json = ? WHERE id = ?",
                (summary, json.dumps(fields, ensure_ascii=False), event_id),
            )
        return ""
    if fields.get("location") == place and summary == (row["summary"] or ""):
        return place
    fields["location"] = place
    conn.execute(
        "UPDATE events SET summary = ?, fields_json = ? WHERE id = ?",
        (summary, json.dumps(fields, ensure_ascii=False), event_id),
    )
    return place


def stamp_new_tracker_locations(conn, event_ids: list[int], *, zone_verified: bool = True) -> int:
    """Stamp tracker rows from this watch pass with the area the player is in now."""
    place = latest_area(conn)
    updated = 0
    for event_id in event_ids:
        if not zone_verified:
            row = conn.execute("SELECT kind, subject, fields_json FROM events WHERE id = ?", (event_id,)).fetchone()
            if row is not None and _is_species_row(row, fields := _fields(row)):
                fields["location_unverified"] = True
                conn.execute(
                    "UPDATE events SET fields_json = ? WHERE id = ?",
                    (json.dumps(fields, ensure_ascii=False), event_id),
                )
                updated += 1
            continue
        if stamp_tracker_location(conn, int(event_id), location=place or None):
            updated += 1
    if updated:
        conn.commit()
    return updated


def backfill_tracker_locations(conn) -> int:
    """Fill location on species tracker rows that do not have it yet."""
    updated = 0
    for row in conn.execute(
        "SELECT id, kind, subject, summary, fields_json FROM events WHERE kind = 'tracker' ORDER BY id"
    ):
        fields = _fields(row)
        if not _is_species_row(row, fields):
            continue
        saved = named_place(str(fields.get("location") or "").strip())
        summary = row["summary"] or ""
        if saved:
            wanted = tracker_summary_with_route(summary, saved)
            if str(fields.get("location") or "").strip() != saved or summary != wanted:
                stamp_tracker_location(conn, int(row["id"]), location=saved)
                updated += 1
            continue
        current = named_place(location_before(conn, int(row["id"])))
        wanted = tracker_summary_with_route(summary, current)
        if not current:
            if summary != wanted:
                stamp_tracker_location(conn, int(row["id"]), location="")
                updated += 1
            continue
        if stamp_tracker_location(conn, int(row["id"]), location=current):
            updated += 1
    if updated:
        conn.commit()
    return updated


def drop_johto_tracker_rows(conn) -> int:
    """Delete species tracker rows whose only associated place is Johto."""
    doomed: list[int] = []
    for row in conn.execute(
        "SELECT id, kind, subject, fields_json FROM events WHERE kind = 'tracker' ORDER BY id"
    ):
        fields = _fields(row)
        if not _is_species_row(row, fields):
            continue
        place = str(fields.get("location") or "").strip() or location_before(conn, int(row["id"]))
        if place and not named_place(place):
            doomed.append(int(row["id"]))
    if doomed:
        delete_events(conn, doomed)
        conn.commit()
    return len(doomed)


def _battle_names_pokemon(row, fields: dict) -> bool:
    if fields.get("item") and str(fields.get("species") or row["subject"] or "").strip():
        return True
    if fields.get("caught"):
        return True
    wild = [name for name in (fields.get("wild_species") or fields.get("wild_seen") or []) if name]
    return bool(wild) or str(fields.get("battle_type") or "").casefold() == "wild"


def reject_settlement_pokemon_rows(conn) -> int:
    """Reject tracker and battle rows that attribute a Pokémon to a city, town, or shop."""
    doomed: list[int] = []
    for row in conn.execute(
        """
        SELECT id, kind, subject, summary, fields_json, status
        FROM events
        WHERE kind IN ('tracker', 'battle') AND status != 'rejected'
        ORDER BY id
        """
    ):
        fields = _fields(row)
        place = named_place(str(fields.get("location") or "").strip()) or named_place(
            location_before(conn, int(row["id"]))
        )
        if not is_settlement(place) and not is_shop(place):
            continue
        if row["kind"] == "tracker" and _is_species_row(row, fields):
            doomed.append(int(row["id"]))
        elif row["kind"] == "battle" and _battle_names_pokemon(row, fields):
            doomed.append(int(row["id"]))
    if doomed:
        set_status(conn, doomed, "rejected")
        conn.commit()
    return len(doomed)


def pokemon_catalog(conn) -> list[dict]:
    """Group species tracker rows by Pokémon and the routes they were found at."""
    grouped: dict[str, dict] = {}
    for row in conn.execute(
        """
        SELECT id, kind, subject, summary, fields_json, created_at, status
        FROM events
        WHERE kind = 'tracker' AND status IN ('raw', 'confirmed')
        ORDER BY id
        """
    ):
        fields = _fields(row)
        if not _is_species_row(row, fields):
            continue
        lifetime = int(fields.get("lifetime_encounters") or 0)
        if lifetime <= 0:
            continue
        name = (row["subject"] or "").strip()
        location = usable_route(str(fields.get("location") or "").strip() or location_before(conn, int(row["id"])))
        if not location:
            continue
        entry = grouped.setdefault(
            name,
            {
                "species": name,
                "encounters": 0,
                "routes": [],
                "sightings": [],
                "battles": [],
                "items": [],
            },
        )
        entry["encounters"] = max(entry["encounters"], lifetime)
        if location and location not in entry["routes"]:
            entry["routes"].append(location)
        entry["sightings"].append(
            {
                "id": int(row["id"]),
                "location": location,
                "lifetime": lifetime,
                "session": int(fields.get("session_encounters") or 0),
                "chain": int(fields.get("active_chain") or 0),
                "shinies": int(fields.get("shinies_found") or 0),
                "logged_at": row["created_at"] or "",
                "status": row["status"],
                "summary": row["summary"],
            }
        )
    for row in conn.execute(
        """
        SELECT id, subject, summary, fields_json, created_at, status
        FROM events
        WHERE kind = 'battle' AND status IN ('raw', 'confirmed')
        ORDER BY id
        """
    ):
        fields = _fields(row)
        wild = [name for name in (fields.get("wild_species") or fields.get("wild_seen") or []) if name]
        if fields.get("item"):
            species = str(fields.get("species") or row["subject"] or "").strip()
            entry = grouped.get(species)
            if entry is None:
                continue
            entry["items"].append(
                {
                    "id": int(row["id"]),
                    "item": fields.get("item"),
                    "method": fields.get("method") or "",
                    "location": usable_route(str(fields.get("location") or "")),
                    "summary": row["summary"],
                    "logged_at": row["created_at"] or "",
                    "status": row["status"],
                }
            )
            continue
        if fields.get("amount") is None:
            continue
        for species in wild:
            entry = grouped.get(species)
            if entry is None:
                continue
            entry["battles"].append(
                {
                    "id": int(row["id"]),
                    "ally": row["subject"],
                    "amount": fields.get("amount"),
                    "battle_type": fields.get("battle_type") or "wild",
                    "opponents": wild,
                    "location": usable_route(str(fields.get("location") or "")),
                    "logged_at": row["created_at"] or "",
                    "summary": row["summary"],
                    "status": row["status"],
                }
            )
    from grabber.pokedex import pokedex_catalog
    from grabber.starter import starter_pokemon_rows

    for sample in starter_pokemon_rows(conn):
        name = sample["species"]
        routes = [usable_route(place) for place in sample["routes"] if usable_route(place)]
        if not name or not routes:
            continue
        entry = grouped.get(name)
        if entry is None:
            entry = {
                "species": name,
                "encounters": 0,
                "routes": [],
                "sightings": [],
                "battles": [],
                "items": [],
            }
            grouped[name] = entry
        for route in routes:
            if route not in entry["routes"]:
                entry["routes"].append(route)
        seen_items = {
            (str(item.get("item") or ""), str(item.get("method") or ""), str(item.get("location") or ""))
            for item in entry["items"]
        }
        for item in sample["items"]:
            if not isinstance(item, dict) or not item.get("item"):
                continue
            key = (str(item.get("item") or ""), str(item.get("method") or ""), str(item.get("location") or ""))
            if key in seen_items:
                continue
            entry["items"].append(
                {
                    "item": item.get("item"),
                    "method": item.get("method") or "",
                    "location": usable_route(str(item.get("location") or "")),
                    "summary": item.get("summary") or "",
                    "logged_at": item.get("logged_at") or "Starter sample",
                }
            )
            seen_items.add(key)
    for record in pokedex_catalog(conn):
        name = record.get("species") or ""
        if not name:
            continue
        grouped.setdefault(
            name,
            {
                "species": name,
                "encounters": 0,
                "routes": [],
                "sightings": [],
                "battles": [],
                "items": [],
            },
        )
    from grabber.pokedex import pokedex_record, pokemon_dex_number
    from grabber.review import declined_move_words, pokemon_review_flags

    catalog = list(grouped.values())
    for entry in catalog:
        record = pokedex_record(conn, entry["species"])
        entry["dex_number"] = pokemon_dex_number(conn, entry["species"], record)
        entry["review_flags"] = pokemon_review_flags(
            entry["species"],
            entry["dex_number"],
            record,
            declined_moves=declined_move_words(conn, "pokemon", entry["species"]),
        )
        entry["needs_review"] = bool(entry["review_flags"])
    catalog.sort(key=lambda item: item["species"].casefold())
    return catalog


def pokemon_log_entries(conn, species: str) -> list[dict]:
    """Tracker and battle rows that recorded this Pokémon."""
    name = (species or "").strip()
    if not name:
        return []
    entries = []
    seen: set[int] = set()
    for row in conn.execute(
        """
        SELECT id, status, kind, subject, summary, fields_json, created_at
        FROM events
        WHERE kind IN ('tracker', 'battle') AND status IN ('raw', 'confirmed', 'user')
        ORDER BY id
        """
    ):
        fields = _fields(row)
        event_id = int(row["id"])
        matched = False
        if row["kind"] == "tracker" and _is_species_row(row, fields) and (row["subject"] or "").strip() == name:
            matched = True
        elif row["kind"] == "battle":
            wild = [str(item) for item in (fields.get("wild_species") or fields.get("wild_seen") or []) if item]
            species_name = str(fields.get("species") or "").strip()
            subject = (row["subject"] or "").strip()
            if fields.get("item") and (species_name == name or subject == name):
                matched = True
            elif fields.get("caught") and (species_name == name or subject == name):
                matched = True
            elif name in wild:
                matched = True
        if not matched or event_id in seen:
            continue
        seen.add(event_id)
        entries.append(
            {
                "event_id": event_id,
                "status": row["status"],
                "kind": row["kind"],
                "subject": row["subject"],
                "summary": row["summary"],
                "created_at": row["created_at"],
            }
        )
    return entries


def delete_pokemon(conn, species: str) -> int:
    """Remove a Pokémon from the tab, its Pokédex scan, and its own log rows."""
    name = (species or "").strip()
    if not name:
        raise ValueError("Choose a Pokémon to delete.")
    ids = []
    for entry in pokemon_log_entries(conn, name):
        event_id = int(entry["event_id"])
        row = conn.execute(
            "SELECT kind, subject, fields_json FROM events WHERE id = ?",
            (event_id,),
        ).fetchone()
        if row is None:
            continue
        if row["kind"] == "tracker":
            ids.append(event_id)
            continue
        fields = _fields(row)
        wild = [str(item) for item in (fields.get("wild_species") or fields.get("wild_seen") or []) if item]
        others = [item for item in wild if item != name]
        if others:
            continue
        ids.append(event_id)
    if ids:
        delete_events(conn, ids)
    from grabber.pokedex import ensure_pokedex_tables
    from grabber.starter import ensure_starter_tables

    ensure_pokedex_tables(conn)
    ensure_starter_tables(conn)
    conn.execute("DELETE FROM pokedex_info WHERE species = ? COLLATE NOCASE", (name,))
    conn.execute("DELETE FROM starter_pokemon WHERE species = ? COLLATE NOCASE", (name,))
    conn.commit()
    return len(ids)
