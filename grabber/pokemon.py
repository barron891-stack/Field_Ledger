"""Pokémon tracker rows and the routes they were found at."""

from __future__ import annotations

import json

from grabber.items import location_before, named_place
from grabber.store import delete_events


def usable_route(location: str) -> str:
    """Return a named route. A bare Johto map load is not a route."""
    return named_place(location)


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


def stamp_tracker_location(conn, event_id: int, location: str | None = None) -> str:
    """Save the route onto one species tracker row."""
    row = conn.execute(
        "SELECT id, kind, subject, fields_json FROM events WHERE id = ?",
        (event_id,),
    ).fetchone()
    if row is None:
        return ""
    fields = _fields(row)
    if not _is_species_row(row, fields):
        return ""
    place = usable_route(location or "") or usable_route(location_before(conn, event_id))
    if not place:
        return ""
    if fields.get("location") == place:
        return place
    fields["location"] = place
    conn.execute(
        "UPDATE events SET fields_json = ? WHERE id = ?",
        (json.dumps(fields, ensure_ascii=False), event_id),
    )
    return place


def stamp_new_tracker_locations(conn, event_ids: list[int]) -> int:
    """Stamp tracker rows from this watch pass with the area the player is in now."""
    place = latest_area(conn)
    updated = 0
    for event_id in event_ids:
        if stamp_tracker_location(conn, int(event_id), location=place or None):
            updated += 1
    if updated:
        conn.commit()
    return updated


def backfill_tracker_locations(conn) -> int:
    """Fill location on species tracker rows that do not have it yet."""
    updated = 0
    for row in conn.execute(
        "SELECT id, kind, subject, fields_json FROM events WHERE kind = 'tracker' ORDER BY id"
    ):
        fields = _fields(row)
        if not _is_species_row(row, fields):
            continue
        saved = str(fields.get("location") or "").strip()
        current = usable_route(location_before(conn, int(row["id"])))
        if saved and usable_route(saved) and saved == current:
            continue
        if not current:
            if saved:
                fields.pop("location", None)
                conn.execute(
                    "UPDATE events SET fields_json = ? WHERE id = ?",
                    (json.dumps(fields, ensure_ascii=False), int(row["id"])),
                )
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
        if place and not usable_route(place):
            doomed.append(int(row["id"]))
    if doomed:
        delete_events(conn, doomed)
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
    catalog = list(grouped.values())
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
