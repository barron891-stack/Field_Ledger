"""Wild and trainer battles, and items taken from those fights."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from grabber.items import location_before, named_place
from grabber.pokemon import usable_route
from grabber.store import delete_events, insert_event, player_mode, update_event
from grabber.xp_watch import (
    _species_from_ocr,
    grabber_ui_text,
    ocr_saved_image,
    parse_battle,
    usable_battle_item,
)


def _fields(row) -> dict:
    try:
        fields = json.loads(row["fields_json"] or "{}")
    except json.JSONDecodeError:
        fields = {}
    return fields if isinstance(fields, dict) else {}


def _when(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _is_xp_battle(row, fields: dict) -> bool:
    return row["kind"] == "battle" and fields.get("amount") is not None and not fields.get("item")


def _is_item_battle(row, fields: dict) -> bool:
    return row["kind"] == "battle" and bool(fields.get("item"))


def _is_catch_battle(row, fields: dict) -> bool:
    return (
        row["kind"] == "battle"
        and bool(fields.get("caught"))
        and not fields.get("item")
        and fields.get("amount") is None
    )


def with_zone(summary: str, location: str) -> str:
    """Append the named zone to a battle summary."""
    text = " ".join((summary or "").split())
    place = (location or "").strip()
    if not text:
        return place
    if not place:
        return text
    if place.casefold() in text.casefold():
        return text
    if not text.endswith("."):
        text += "."
    return f"{text} {place}."


def xp_battle_summary(subject: str, amount, battle_type: str, wild: list[str], location: str) -> str:
    if battle_type == "wild":
        summary = f"{subject} gained {amount} Exp. Points. Wild battle: {', '.join(wild)}."
    else:
        summary = f"{subject} gained {amount} Exp. Points. Trainer battle."
    return with_zone(summary, location)


def item_battle_summary(row, fields: dict, location: str) -> str:
    species = str(fields.get("species") or row["subject"] or "").strip()
    item = str(fields.get("item") or "").strip()
    method = str(fields.get("method") or "").strip().casefold()
    thief = str(fields.get("thief") or "").strip()
    if method == "dropped" or (row["summary"] or "").casefold().find(" dropped ") >= 0:
        summary = f"{species} dropped {item}."
    else:
        who = f"{thief} stole " if thief else "Stole "
        summary = f"{who}{species}'s {item}."
    return with_zone(summary, location)


def catch_battle_summary(row, fields: dict, location: str) -> str:
    species = str(fields.get("species") or row["subject"] or "").strip()
    if species and species != "Caught Pokémon":
        summary = f"{species} was caught."
    else:
        summary = "A Pokémon was caught."
    return with_zone(summary, location)


def _tracker_increases(conn) -> list[dict]:
    last: dict[str, int] = {}
    rows = []
    for row in conn.execute(
        """
        SELECT id, subject, fields_json, created_at
        FROM events
        WHERE kind = 'tracker' AND status IN ('raw', 'confirmed')
        ORDER BY id
        """
    ):
        fields = _fields(row)
        if row["subject"] == "Shiny log" or "species_id" not in fields:
            continue
        lifetime = int(fields.get("lifetime_encounters") or 0)
        previous = last.get(row["subject"])
        last[row["subject"]] = lifetime
        if lifetime <= 0:
            continue
        if previous is not None and lifetime <= previous:
            continue
        rows.append(
            {
                "id": int(row["id"]),
                "species": row["subject"],
                "created_at": row["created_at"],
                "location": usable_route(str(fields.get("location") or "") or location_before(conn, int(row["id"]))),
            }
        )
    return rows


def _species_from_tracker(trackers: list[dict], previous_battle_at: str | None, battle_at: str) -> list[str]:
    battle_time = _when(battle_at)
    previous_time = _when(previous_battle_at) if previous_battle_at else None
    if battle_time is None:
        return []
    window = []
    for row in trackers:
        stamp = _when(row["created_at"])
        if stamp is None or stamp > battle_time:
            continue
        if previous_time is not None and stamp <= previous_time:
            continue
        if (battle_time - stamp).total_seconds() > 90:
            continue
        window.append(row)
    by_time: dict[str, list[dict]] = {}
    for row in window:
        by_time.setdefault(row["created_at"], []).append(row)
    species: list[str] = []
    for group in by_time.values():
        names = []
        for row in group:
            if row["species"] not in names:
                names.append(row["species"])
        if len(names) >= 3:
            continue
        for name in names:
            if name not in species:
                species.append(name)
    return species


_BAD_ITEMS = {
    "fainted",
    "inted",
    "appeared",
    "battle",
    "points",
    "critical",
    "entered",
    "used",
    "turn",
    "hp",
    "fell",
    "rose",
    "intimidate",
}


def _item_line_present(lines: list[str]) -> bool:
    text = " ".join(lines)
    return bool(re.search(r"stole|dropped", text, re.IGNORECASE))


def _partial_item(lines: list[str]) -> str:
    text = " ".join(" ".join(line.split()) for line in lines)
    # Ability, stat, and HP lines also use "'s", such as "Ekans's Intimidate!",
    # "Ursaring's Speed fell!", and "Gloom's HP is full!". Only a steal or drop
    # line can name an item.
    if not _item_line_present(lines):
        return ""
    match = re.search(
        r"stole\s+[A-Za-z][A-Za-z0-9.-]*(?:'s|Ns|Rs)\s+(.+?)(?:!|$)",
        text,
        re.IGNORECASE,
    ) or re.search(
        r"dropped\s+(?:an?\s+|the\s+)?(.+?)(?:!|$)",
        text,
        re.IGNORECASE,
    )
    if not match:
        return ""
    item = " ".join(match.group(1).strip(" .!:-").split())
    if item.casefold() in _BAD_ITEMS or len(item) < 3 or not usable_battle_item(item):
        return ""
    return item


def recover_battle_items(conn) -> int:
    """Read missed item lines from saved combat-log crops."""
    added = 0
    known_items = set()
    shot_battle: dict[str, dict] = {}
    for row in conn.execute(
        "SELECT id, kind, subject, summary, fields_json, evidence FROM events WHERE kind = 'battle' ORDER BY id"
    ):
        fields = _fields(row)
        if fields.get("item"):
            known_items.add(
                (
                    str(fields.get("item") or "").casefold(),
                    str(fields.get("species") or row["subject"] or "").casefold(),
                )
            )
        shot = fields.get("screenshot") or row["evidence"]
        if shot and _is_xp_battle(row, fields):
            shot_battle[str(shot)] = {
                "id": int(row["id"]),
                "fields": fields,
                "subject": row["subject"],
                "summary": row["summary"],
            }
    checked = False
    for shot, battle in shot_battle.items():
        if battle["fields"].get("items_checked"):
            continue
        path = Path(shot)
        lines = ocr_saved_image(path, timeout=8) if path.is_file() else []
        events = [event for event in parse_battle(lines) if event.get("item")]
        if not events:
            item = _partial_item(lines)
            wild = [name for name in (battle["fields"].get("wild_species") or battle["fields"].get("wild_seen") or []) if name]
            if item and len(wild) != 1:
                latest = conn.execute(
                    """
                    SELECT subject FROM events
                    WHERE kind = 'tracker' AND id < ? AND subject != 'Shiny log'
                    ORDER BY id DESC LIMIT 1
                    """,
                    (battle["id"],),
                ).fetchone()
                wild = [latest["subject"]] if latest is not None else []
            if item and len(wild) == 1:
                species = wild[0]
                events = [
                    {
                        "summary": f"{battle['subject']} stole {species}'s {item}.",
                        "species": species,
                        "item": item,
                        "method": "stolen",
                        "thief": battle["subject"],
                        "wild_seen": wild,
                    }
                ]
        wild_names = [
            name
            for name in (battle["fields"].get("wild_species") or battle["fields"].get("wild_seen") or [])
            if name
        ]
        for event in events:
            item = event.get("item")
            species = _species_from_ocr(str(event.get("species") or ""), wild_names) or event.get("species")
            if species and species != event.get("species"):
                event = dict(event)
                event["species"] = species
                thief = str(event.get("thief") or "")
                if event.get("method") == "dropped":
                    event["summary"] = f"{species} dropped {item}."
                else:
                    who = f"{thief} stole " if thief else "Stole "
                    event["summary"] = f"{who}{species}'s {item}."
            if not item or not species or str(item).casefold() in _BAD_ITEMS or not usable_battle_item(str(item)):
                continue
            key = (str(item).casefold(), str(species).casefold())
            if key in known_items:
                continue
            stored = insert_event(
                conn,
                patch="2026-12 public test",
                session_file=None,
                kind="battle",
                subject=species,
                summary=event["summary"],
                fields={
                    "species": species,
                    "item": item,
                    "method": event.get("method"),
                    "thief": event.get("thief") or "",
                    "wild_seen": event.get("wild_seen") or [species],
                    "screenshot": str(path),
                    "caught": False,
                },
                evidence=str(path),
                fingerprint=f"battle-item:{path.name}:{species.casefold()}:{str(item).casefold()}",
            )
            if stored:
                added += 1
                known_items.add(key)
                if player_mode(conn):
                    from grabber.items import mark_item_seen

                    mark_item_seen(conn, str(item))
        battle["fields"]["items_checked"] = True
        update_event(
            conn,
            battle["id"],
            subject=battle["subject"],
            summary=battle["summary"],
            fields=battle["fields"],
        )
        checked = True
    if added or checked:
        conn.commit()
    return added


def associate_battles(conn) -> int:
    """Mark battle XP as wild or trainer and save the route."""
    trackers = _tracker_increases(conn)
    battles = list(
        conn.execute(
            """
            SELECT id, kind, subject, summary, fields_json, created_at
            FROM events
            WHERE kind = 'battle' AND status IN ('raw', 'confirmed')
            ORDER BY id
            """
        )
    )
    shot_battle: dict[str, dict] = {}
    for row in battles:
        fields = _fields(row)
        shot = str(fields.get("screenshot") or "")
        if shot and _is_xp_battle(row, fields):
            shot_battle[shot] = {"row": row, "fields": fields}
    updated = 0
    previous_xp_at = None
    for row in battles:
        fields = _fields(row)
        shot = str(fields.get("screenshot") or "")
        linked = shot_battle.get(shot)
        location = named_place(location_before(conn, int(row["id"])))
        if not location and linked is not None:
            location = named_place(location_before(conn, int(linked["row"]["id"])))
        if _is_item_battle(row, fields):
            summary = item_battle_summary(row, fields, location)
            changed = False
            if (fields.get("location") or "") != location:
                if location:
                    fields["location"] = location
                else:
                    fields.pop("location", None)
                changed = True
            if fields.get("battle_type") != "wild":
                fields["battle_type"] = "wild"
                changed = True
            if row["summary"] != summary:
                changed = True
            if changed:
                update_event(conn, int(row["id"]), subject=row["subject"], summary=summary, fields=fields)
                updated += 1
            continue
        if _is_catch_battle(row, fields):
            summary = catch_battle_summary(row, fields, location)
            changed = False
            if (fields.get("location") or "") != location:
                if location:
                    fields["location"] = location
                else:
                    fields.pop("location", None)
                changed = True
            if row["summary"] != summary:
                changed = True
            if changed:
                update_event(conn, int(row["id"]), subject=row["subject"], summary=summary, fields=fields)
                updated += 1
            continue
        if not _is_xp_battle(row, fields):
            continue
        wild = [
            name
            for name in (fields.get("wild_seen") or [])
            if name and str(name).casefold() not in {"horde", "hordes"}
        ]
        seen_changed = list(fields.get("wild_seen") or []) != wild
        if seen_changed:
            fields["wild_seen"] = wild
        if not wild:
            wild = _species_from_tracker(trackers, previous_xp_at, row["created_at"])
        named = []
        shot = str(fields.get("screenshot") or "")
        for item_row in battles:
            item_fields = _fields(item_row)
            if not _is_item_battle(item_row, item_fields):
                continue
            item_shot = str(item_fields.get("screenshot") or "")
            if not shot or item_shot != shot:
                continue
            species = str(item_fields.get("species") or item_row["subject"])
            if species and species not in named:
                named.append(species)
        if named:
            wild = [name for name in wild if name in named] or named
        battle_type = "wild" if wild else "trainer"
        amount = fields.get("amount")
        summary = xp_battle_summary(row["subject"], amount, battle_type, wild, location)
        changed = (
            fields.get("battle_type") != battle_type
            or fields.get("wild_species") != wild
            or seen_changed
            or (fields.get("location") or "") != location
            or row["summary"] != summary
        )
        fields["battle_type"] = battle_type
        fields["wild_species"] = wild
        if location:
            fields["location"] = location
        else:
            fields.pop("location", None)
        if changed:
            update_event(conn, int(row["id"]), subject=row["subject"], summary=summary, fields=fields)
            updated += 1
        previous_xp_at = row["created_at"]
    if updated:
        conn.commit()
    return updated


def drop_bad_battle_items(conn) -> int:
    doomed = []
    for row in conn.execute("SELECT id, kind, status, summary, fields_json, evidence FROM events WHERE kind = 'battle'"):
        fields = _fields(row)
        item = str(fields.get("item") or "")
        summary = str(row["summary"] or "")
        if item and (
            item.casefold() in _BAD_ITEMS
            or not usable_battle_item(item)
            or grabber_ui_text(item)
            or grabber_ui_text(summary)
        ):
            doomed.append(int(row["id"]))
            continue
        shot = fields.get("screenshot") or row["evidence"]
        path = Path(shot) if shot else None
        if item and row["status"] == "raw" and path is not None and path.is_file():
            lines = ocr_saved_image(path, timeout=8)
            if lines and not _item_line_present(lines):
                doomed.append(int(row["id"]))
    if doomed:
        delete_events(conn, doomed)
        conn.commit()
    return len(doomed)


def refresh_battles(conn) -> None:
    associate_battles(conn)
    recover_battle_items(conn)
    drop_bad_battle_items(conn)
    associate_battles(conn)


def battle_item_rows(conn) -> list[dict]:
    """Battle loot for the Items tab. Editor mode waits for Confirm. Player mode includes raw rows."""
    statuses = ("raw", "confirmed") if player_mode(conn) else ("confirmed",)
    placeholders = ", ".join("?" for _ in statuses)
    rows = []
    for row in conn.execute(
        f"""
        SELECT id, kind, subject, summary, fields_json, created_at, status
        FROM events
        WHERE kind = 'battle' AND status IN ({placeholders})
        ORDER BY id
        """,
        statuses,
    ):
        fields = _fields(row)
        if not _is_item_battle(row, fields):
            continue
        rows.append(
            {
                "event_id": int(row["id"]),
                "item": fields.get("item"),
                "species": fields.get("species") or row["subject"],
                "method": fields.get("method") or "",
                "location": usable_route(str(fields.get("location") or "") or location_before(conn, int(row["id"]))),
                "found_at": row["created_at"],
                "summary": row["summary"],
            }
        )
    return rows
