"""Pokémon tracker rows and the routes they were found at."""

from __future__ import annotations

import json

from grabber.items import location_before
from grabber.store import delete_events

_GENERIC_PLACES = {"johto", "johto overworld"}


def usable_route(location: str) -> str:
    """Return a named route. A bare Johto map load is not a route."""
    place = (location or "").strip()
    if place.casefold() in _GENERIC_PLACES:
        return ""
    return place


def latest_area(conn) -> str:
    """Return the most recent entered area, or a map-load name if none exists."""
    rows = conn.execute(
        """
        SELECT subject, summary FROM events
        WHERE kind = 'location'
        ORDER BY id DESC
        """
    )
    fallback = ""
    for row in rows:
        summary = (row["summary"] or "").strip()
        subject = (row["subject"] or "").strip()
        if summary.startswith("Entered ") or summary.startswith("In "):
            return usable_route(subject or summary.split(" ", 1)[-1])
        if not fallback:
            fallback = usable_route(subject)
    return fallback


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
        if saved and usable_route(saved):
            continue
        if saved and not usable_route(saved):
            fields.pop("location", None)
            conn.execute(
                "UPDATE events SET fields_json = ? WHERE id = ?",
                (json.dumps(fields, ensure_ascii=False), int(row["id"])),
            )
        if stamp_tracker_location(conn, int(row["id"])):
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
                    "item": fields.get("item"),
                    "method": fields.get("method") or "",
                    "location": usable_route(str(fields.get("location") or "")),
                    "summary": row["summary"],
                    "logged_at": row["created_at"] or "",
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
                    "ally": row["subject"],
                    "amount": fields.get("amount"),
                    "battle_type": fields.get("battle_type") or "wild",
                    "opponents": wild,
                    "location": usable_route(str(fields.get("location") or "")),
                    "logged_at": row["created_at"] or "",
                    "summary": row["summary"],
                }
            )
    catalog = list(grouped.values())
    catalog.sort(key=lambda item: item["species"].casefold())
    return catalog
