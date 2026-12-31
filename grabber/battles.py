"""Wild and trainer battles, and items taken from those fights."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from grabber.battle_levels import foe_labels, with_level
from grabber.items import location_before, named_place
from grabber.pokemon import usable_route
from grabber.store import delete_events, insert_event, player_mode, update_event
from grabber.wiki_index import canonical_title
from grabber.xp_watch import (
    _species_from_ocr,
    grabber_ui_text,
    match_catch_species,
    ocr_saved_image,
    parse_battle,
    tracker_species_for_catch,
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


def xp_battle_summary(subject: str, amount, battle_type: str, wild: list[str], location: str,
                      fields: dict | None = None) -> str:
    fields = fields or {}
    who = with_level(subject, fields.get("level"))
    if battle_type == "wild":
        summary = f"{who} gained {amount} Exp. Points. Wild battle: {', '.join(foe_labels(wild, fields))}."
    else:
        foes = [str(f["name"]) for f in fields.get("foe_levels") or [] if isinstance(f, dict) and f.get("name")]
        foes = list(dict.fromkeys(foes))
        against = f": {', '.join(foe_labels(foes, fields))}" if foes else ""
        summary = f"{who} gained {amount} Exp. Points. Trainer battle{against}."
    return with_zone(summary, location)


def item_battle_summary(row, fields: dict, location: str) -> str:
    species = str(fields.get("species") or row["subject"] or "").strip()
    item = str(fields.get("item") or "").strip()
    method = str(fields.get("method") or "").strip().casefold()
    thief = str(fields.get("thief") or "").strip()
    if fields.get("post_battle"):
        quantity = fields.get("quantity")
        amount = f"{quantity} " if isinstance(quantity, int) and quantity > 1 else ""
        if species and species not in {item, "Caught Pokémon"}:
            summary = f"{species} dropped {amount}{item} after battle."
        else:
            summary = f"{amount}{item} dropped after battle."
    elif method == "dropped" or (row["summary"] or "").casefold().find(" dropped ") >= 0:
        summary = f"{species} dropped {item}."
    else:
        who = f"{thief} stole " if thief else "Stole "
        summary = f"{who}{species}'s {item}."
    return with_zone(summary, location)


def catch_battle_summary(row, fields: dict, location: str) -> str:
    species = str(fields.get("species") or row["subject"] or "").strip()
    if species and species != "Caught Pokémon":
        summary = f"{with_level(species, fields.get('level'))} was caught."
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


def _related_battle_ids(conn, only_ids: set[int] | None) -> set[int] | None:
    """Include other rows from the same combat-log picture as the saved fight."""
    if only_ids is None:
        return None
    targets = {int(event_id) for event_id in only_ids}
    if not targets:
        return targets
    shots: set[str] = set()
    rows = list(
        conn.execute(
            "SELECT id, fields_json, evidence FROM events WHERE kind = 'battle'"
        )
    )
    for row in rows:
        if int(row["id"]) not in targets:
            continue
        fields = _fields(row)
        shot = str(fields.get("screenshot") or row["evidence"] or "")
        if shot:
            shots.add(shot)
        source = fields.get("source_battle_id")
        if source:
            targets.add(int(source))
    if not shots:
        return targets
    for row in rows:
        fields = _fields(row)
        shot = str(fields.get("screenshot") or row["evidence"] or "")
        if shot and shot in shots:
            targets.add(int(row["id"]))
    return targets


def recover_battle_items(conn, only_ids: set[int] | None = None) -> int:
    """Read missed item lines from saved combat-log crops."""
    added = 0
    known_items = set()
    shot_battle: dict[str, dict] = {}
    targets = _related_battle_ids(conn, only_ids)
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
            if targets is not None and int(row["id"]) not in targets:
                continue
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
                    "source_battle_id": battle["id"],
                    "location_unverified": bool(battle["fields"].get("location_unverified")),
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


def _wild_from_saved_log(shot: str) -> list[str]:
    """Read wild species from a saved combat-log picture, including later 'The wild X used' lines."""
    path = Path(shot)
    if not path.is_file():
        return []
    names: list[str] = []
    for event in parse_battle(ocr_saved_image(path, timeout=8)):
        for name in event.get("wild_seen") or []:
            cleaned = str(name or "").strip()
            if cleaned and cleaned not in names and cleaned.casefold() not in {"horde", "hordes"}:
                names.append(cleaned)
    return names


def _wild_from_nearby_fight(battles, row, previous_xp_at: str | None) -> list[str]:
    """Keep a later horde or catch XP row wild when the first lines already named the fight."""
    battle_time = _when(row["created_at"])
    if battle_time is None:
        return []
    names: list[str] = []
    previous_time = _when(previous_xp_at) if previous_xp_at else None
    for other in battles:
        if int(other["id"]) == int(row["id"]):
            continue
        other_fields = _fields(other)
        other_time = _when(other["created_at"])
        if other_time is None:
            continue
        gap = abs((battle_time - other_time).total_seconds())
        if _is_catch_battle(other, other_fields) and gap <= 30:
            species = str(other_fields.get("species") or other["subject"] or "").strip()
            if species and species != "Caught Pokémon" and species not in names:
                names.append(species)
        if (
            _is_xp_battle(other, other_fields)
            and other_fields.get("battle_type") == "wild"
            and previous_time is not None
            and other_time == previous_time
            and 0 <= (battle_time - other_time).total_seconds() <= 90
        ):
            for name in other_fields.get("wild_species") or other_fields.get("wild_seen") or []:
                cleaned = str(name or "").strip()
                if cleaned and cleaned not in names:
                    names.append(cleaned)
        if not names and _is_item_battle(other, other_fields) and gap <= 30:
            species = str(other_fields.get("species") or other["subject"] or "").strip()
            if species and species not in names:
                names.append(species)
    return names


def associate_battles(conn, only_ids: set[int] | None = None) -> int:
    """Mark battle XP as wild or trainer and save the route."""
    trackers = _tracker_increases(conn)
    battles = list(
        conn.execute(
            """
            SELECT id, kind, subject, summary, fields_json, created_at, status, evidence
            FROM events
            WHERE kind = 'battle' AND status IN ('raw', 'confirmed')
            ORDER BY id
            """
        )
    )
    targets = _related_battle_ids(conn, only_ids)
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
        if targets is not None and int(row["id"]) not in targets:
            if _is_xp_battle(row, fields):
                previous_xp_at = row["created_at"]
            continue
        shot = str(fields.get("screenshot") or "")
        linked = shot_battle.get(shot)
        origin = fields.get("source_battle_id") or row["id"]
        location = "" if fields.get("location_unverified") else named_place(location_before(conn, int(origin)))
        if not location and linked is not None and not fields.get("location_unverified"):
            location = named_place(location_before(conn, int(linked["row"]["id"])))
        if _is_item_battle(row, fields):
            summary = row["summary"] if fields.get("summary_edited") else item_battle_summary(row, fields, location)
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
            subject = row["subject"]
            if row["status"] == "raw" and not (fields.get("subject_edited") or fields.get("summary_edited")):
                caught = str(fields.get("species") or row["subject"] or "").strip()
                matched = caught
                for tracker_name in tracker_species_for_catch(conn, int(row["id"]), row["created_at"]):
                    matched = match_catch_species(caught, tracker_name)
                    if matched != caught:
                        break
                if matched and matched != caught:
                    fields["species"] = matched
                    subject = matched
                    wild = []
                    for name in fields.get("wild_seen") or []:
                        wild.append(match_catch_species(str(name), matched) if name else name)
                    fields["wild_seen"] = wild
            summary = row["summary"] if fields.get("summary_edited") else catch_battle_summary(row, fields, location)
            changed = subject != row["subject"]
            if (fields.get("location") or "") != location:
                if location:
                    fields["location"] = location
                else:
                    fields.pop("location", None)
                changed = True
            if row["summary"] != summary:
                changed = True
            if changed:
                update_event(conn, int(row["id"]), subject=subject, summary=summary, fields=fields)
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
        shot = str(fields.get("screenshot") or row["evidence"] or "")
        if not wild and shot:
            wild = _wild_from_saved_log(shot)
            if wild:
                fields["wild_seen"] = wild
        named = []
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
        # In a horde the faint line before this award names the opponent that gave it.
        if fields.get("foe") and fields.get("foe_level_estimated") and fields["foe"] not in wild:
            wild = [*wild, fields["foe"]]
        if not wild:
            wild = _wild_from_nearby_fight(battles, row, previous_xp_at)
        battle_type = "wild" if wild else "trainer"
        amount = fields.get("amount")
        summary = row["summary"] if fields.get("summary_edited") else xp_battle_summary(row["subject"], amount, battle_type, wild, location, fields)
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


def drop_bad_battle_items(conn, only_ids: set[int] | None = None) -> int:
    doomed = []
    targets = _related_battle_ids(conn, only_ids)
    for row in conn.execute("SELECT id, kind, status, summary, fields_json, evidence FROM events WHERE kind = 'battle'"):
        if targets is not None and int(row["id"]) not in targets:
            continue
        fields = _fields(row)
        # Reviewed, renamed, and hand-edited rows are never deleted by cleanup.
        if row["status"] in ("confirmed", "user") or any(
            fields.get(key) for key in ("item_renamed", "summary_edited", "subject_edited")
        ):
            continue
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
        if (
            item
            and row["status"] == "raw"
            and path is not None
            and path.is_file()
            and not fields.get("post_battle")
        ):
            lines = ocr_saved_image(path, timeout=8)
            if lines and not _item_line_present(lines):
                doomed.append(int(row["id"]))
    if doomed:
        delete_events(conn, doomed)
        conn.commit()
    return len(doomed)


def _save_battle_loot_picture(conn, image: Path | None, folder: Path) -> list[str]:
    """Keep the loot-log picture on the latest battle row when the item name was missed.

    A row that is confirmed, or is about to be confirmed automatically, gets no picture.
    """
    from grabber.confirm_match import will_auto_confirm

    if image is None or not image.is_file():
        if image is not None:
            image.unlink(missing_ok=True)
        return []
    row = conn.execute(
        """
        SELECT id, subject, summary, fields_json, evidence, status
        FROM events
        WHERE kind = 'battle'
        ORDER BY id DESC LIMIT 1
        """
    ).fetchone()
    if row is None or row["status"] == "confirmed" or will_auto_confirm(conn, int(row["id"])):
        image.unlink(missing_ok=True)
        return []
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{stamp}-battle-loot.png"
    image.replace(dest)
    fields = _fields(row)
    fields["loot_screenshot"] = str(dest)
    update_event(
        conn,
        int(row["id"]),
        subject=row["subject"],
        summary=row["summary"],
        fields=fields,
        evidence=row["evidence"],
    )
    from grabber.screenshot import compress_event_pictures

    compress_event_pictures(conn, [int(row["id"])])
    conn.commit()
    return ["Saved the post-battle loot picture."]


def store_battle_loot(
    conn,
    drops: list[dict],
    image: Path | None,
    folder: Path,
    species: str,
    index: dict[str, str],
    *,
    zone_verified: bool = True,
) -> list[str]:
    """Save post-battle loot from the bottom-right loot popup."""
    if not drops:
        return _save_battle_loot_picture(conn, image, folder)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    saved = None
    if image is not None and image.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"{stamp}-battle-loot.png"
        image.replace(dest)
        saved = str(dest)
    elif image is not None:
        image.unlink(missing_ok=True)
    stored_summaries: list[str] = []
    who = (species or "").strip()
    if not who:
        latest = conn.execute(
            """
            SELECT subject FROM events
            WHERE kind = 'tracker' AND subject != 'Shiny log'
            ORDER BY id DESC LIMIT 1
            """
        ).fetchone()
        if latest is not None:
            who = str(latest["subject"] or "").strip()
    for drop in drops:
        item = str(drop.get("item") or "").strip()
        if not item or not usable_battle_item(item):
            continue
        quantity = drop.get("quantity") if isinstance(drop.get("quantity"), int) else 1
        subject = canonical_title(item, index) if index else item
        fields = {
            "species": who,
            "item": item,
            "quantity": quantity,
            "method": "dropped",
            "thief": "",
            "caught": False,
            "post_battle": True,
            "location_unverified": not zone_verified,
            "screenshot": saved,
            "loot_screenshot": saved,
            "wild_seen": [who] if who else [],
        }
        summary = item_battle_summary({"subject": who, "summary": ""}, fields, "")
        stored = insert_event(
            conn,
            patch="2026-12 public test",
            session_file=None,
            kind="battle",
            subject=subject,
            summary=summary,
            fields=fields,
            evidence=saved,
            fingerprint=f"battle-loot:{stamp}:{item.casefold()}",
        )
        if stored:
            stored_summaries.append(summary)
            from grabber.items import mark_item_seen, remember_loot_icons_from_shot

            if player_mode(conn):
                mark_item_seen(conn, item)
            if saved:
                remember_loot_icons_from_shot(
                    conn,
                    folder.parent / "grabber.sqlite",
                    [{"item": item, "quantity": quantity, "verb": "dropped"}],
                    Path(saved),
                )
            from grabber.screenshot import compress_event_pictures

            compress_event_pictures(conn, [int(stored)])
    if stored_summaries:
        conn.commit()
        return stored_summaries
    if saved:
        Path(saved).unlink(missing_ok=True)
    return []


def recent_catch_battle_ids(conn, within_seconds: int = 90) -> list[int]:
    """Raw catch rows that a tracker update just after the fight can still correct."""
    found: list[int] = []
    now = datetime.now(timezone.utc)
    for row in conn.execute(
        """
        SELECT id, kind, subject, fields_json, created_at, status
        FROM events
        WHERE kind = 'battle' AND status = 'raw'
        ORDER BY id DESC
        """
    ):
        fields = _fields(row)
        if not _is_catch_battle(row, fields):
            continue
        stamp = _when(row["created_at"])
        if stamp is None:
            continue
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        age = (now - stamp).total_seconds()
        if age > within_seconds:
            break
        found.append(int(row["id"]))
    return found


def refresh_battles(conn) -> None:
    associate_battles(conn)
    recover_battle_items(conn)
    drop_bad_battle_items(conn)
    associate_battles(conn)


def refresh_saved_battles(conn, event_ids) -> None:
    """Link the fight Watch just saved, without rebuilding the rest of the battle log."""
    ids = {int(event_id) for event_id in event_ids if event_id}
    if not ids:
        return
    associate_battles(conn, ids)
    before = conn.execute("SELECT MAX(id) FROM events").fetchone()[0] or 0
    recover_battle_items(conn, ids)
    recovered = {
        int(row["id"])
        for row in conn.execute("SELECT id FROM events WHERE kind = 'battle' AND id > ?", (before,))
    }
    linked = ids | recovered
    drop_bad_battle_items(conn, linked)
    associate_battles(conn, linked)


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
                "quantity": fields.get("quantity") if isinstance(fields.get("quantity"), int) else 1,
                "found_at": row["created_at"],
                "summary": row["summary"],
            }
        )
    return rows
