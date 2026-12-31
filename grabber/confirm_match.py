"""Confirm raw log rows that already match a confirmed entry."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from grabber.store import player_mode, set_status

_CATCH_HOLD_SECONDS = 90
_LOOT_HOLD_SECONDS = 120  # Below the 180-second auto-confirm window.
# Post-battle drops this large are usually misread numbers.
LARGE_BATTLE_DROP = 10


def large_battle_drop(fields: dict) -> bool:
    quantity = fields.get("quantity")
    return bool(fields.get("post_battle") and isinstance(quantity, int) and quantity >= LARGE_BATTLE_DROP)


def watch_holds(watch) -> tuple[bool, str]:
    """Return whether a harvest popup or fight is still open."""
    if watch is None:
        return False, ""
    tracker = getattr(watch, "_tracker", None)
    if tracker is None:
        return False, ""
    hold_xp = bool(getattr(tracker, "open_skill", "") or getattr(tracker, "banner_key", ""))
    hold_battle = bool(tracker.watching_battle_loot()) if hasattr(tracker, "watching_battle_loot") else False
    prefix = f"{getattr(tracker, 'battle_serial', 0)}|" if hold_battle else ""
    return hold_xp, prefix


def confirm_matching_rows(
    conn,
    db_path: Path,
    *,
    recent_seconds: int | None = None,
    hold_xp: bool = False,
    hold_battle_prefix: str = "",
) -> tuple[int, int]:
    """In Editor mode, confirm raw rows that match a confirmed row and release their pictures."""
    if player_mode(conn):
        return 0, 0
    from grabber.screenshot import release_leftover_pictures

    leftover = release_leftover_pictures(conn, db_path)
    confirmed_keys, rejected_keys = _known_keys(conn)
    if not confirmed_keys:
        return 0, leftover
    cutoff = None
    if recent_seconds is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=recent_seconds)
    ready: list[int] = []
    rows = conn.execute(
        """
        SELECT id, kind, subject, summary, fields_json, created_at, status
        FROM events
        WHERE status = 'raw' AND kind IN ('xp', 'battle', 'note', 'location', 'tracker')
        ORDER BY id
        """
    )
    now = datetime.now(timezone.utc)
    for row in rows:
        if cutoff is not None and not _recent(row["created_at"], cutoff):
            continue
        fields = _fields(row["fields_json"])
        if hold_xp and row["kind"] == "xp":
            continue
        if row["kind"] == "battle" and _hold_battle(fields, hold_battle_prefix, row["created_at"], now):
            continue
        key = match_key(row["kind"], row["subject"], row["summary"], fields)
        if key is None or key not in confirmed_keys or key in rejected_keys:
            continue
        ready.append(int(row["id"]))
    if not ready:
        return 0, leftover
    set_status(conn, ready, "confirmed")
    conn.commit()
    from grabber.items import (
        fill_base_thumbnails_from_quality,
        keep_item_thumbnails,
        remember_loot_icons_for,
        stamp_confirmed_battle_items,
    )
    from grabber.screenshot import release_pictures

    remember_loot_icons_for(conn, db_path, ready)
    stamp_confirmed_battle_items(conn, ready)
    conn.commit()
    keep_item_thumbnails(conn, db_path)
    fill_base_thumbnails_from_quality(conn, db_path)
    removed = release_pictures(conn, db_path.parent / "screenshots", ready)
    return len(ready), removed + leftover


def will_auto_confirm(conn, event_id: int) -> bool:
    """True when a raw row matches a confirmed row and will be confirmed without review."""
    if player_mode(conn):
        return False
    row = conn.execute(
        "SELECT kind, subject, summary, fields_json, status FROM events WHERE id = ?",
        (event_id,),
    ).fetchone()
    if row is None or row["status"] != "raw":
        return False
    key = match_key(row["kind"], row["subject"], row["summary"], _fields(row["fields_json"]))
    if key is None:
        return False
    confirmed_keys, rejected_keys = _known_keys(conn)
    return key in confirmed_keys and key not in rejected_keys


def match_key(kind: str, subject: str | None, summary: str | None, fields: dict) -> tuple | None:
    """Return the reviewed fact a later row must repeat, or None when the row still needs a look."""
    if not isinstance(fields, dict):
        return None
    if fields.get("location_unverified") or fields.get("location_unobserved"):
        return None
    if kind == "xp":
        return _xp_key(subject, fields)
    if kind == "battle":
        return _battle_key(subject, fields)
    if kind in {"note", "location", "tracker"}:
        title = (subject or "").strip()
        text = (summary or "").strip()
        if not title or not text:
            return None
        if kind == "tracker":
            text = re.sub(r"(: lifetime (\d+), )this session \2, ", r"\1", text)
        detail = str(fields.get("detail") or "").strip().casefold()
        return (kind, title.casefold(), text.casefold()) + ((detail,) if detail else ())
    return None


def _known_keys(conn) -> tuple[set[tuple], set[tuple]]:
    confirmed: set[tuple] = set()
    rejected: set[tuple] = set()
    for row in conn.execute(
        """
        SELECT kind, subject, summary, fields_json, status
        FROM events
        WHERE status IN ('confirmed', 'rejected')
          AND kind IN ('xp', 'battle', 'note', 'location', 'tracker')
        """
    ):
        key = match_key(row["kind"], row["subject"], row["summary"], _fields(row["fields_json"]))
        if key is None:
            continue
        if row["status"] == "confirmed":
            confirmed.add(key)
        else:
            rejected.add(key)
    return confirmed, rejected


def _xp_key(subject: str | None, fields: dict) -> tuple | None:
    if fields.get("amount") in (None, ""):
        return None
    drops = _drops(fields)
    note = " ".join(str(fields.get("note") or "").split())
    if not drops and not note:
        return None
    return (
        "xp",
        (subject or "").strip().casefold(),
        str(fields.get("skill") or "").strip().casefold(),
        drops,
        note.casefold(),
        str(fields.get("location") or "").strip().casefold(),
    )


def _battle_key(subject: str | None, fields: dict) -> tuple | None:
    item = str(fields.get("item") or "").strip()
    if fields.get("loot_screenshot") and not item and not fields.get("post_battle"):
        return None
    if fields.get("post_battle") and (not item or large_battle_drop(fields)):
        return None
    amount = fields.get("amount")
    caught = bool(fields.get("caught"))
    if not item and not caught and amount in (None, ""):
        return None
    wild = fields.get("wild_species") or fields.get("wild_seen") or []
    if not isinstance(wild, list):
        wild = []
    names = tuple(sorted(str(name).strip().casefold() for name in wild if str(name).strip()))
    quantity = fields.get("quantity") if item else None
    return (
        "battle",
        (subject or "").strip().casefold(),
        str(fields.get("species") or "").strip().casefold(),
        caught,
        item.casefold(),
        quantity,
        str(fields.get("method") or "").strip().casefold(),
        str(fields.get("location") or "").strip().casefold(),
        bool(fields.get("post_battle")),
        names,
        str(fields.get("battle_type") or "").strip().casefold(),
    )


def _drops(fields: dict) -> tuple:
    found = []
    drops = fields.get("drops") or []
    if isinstance(drops, list):
        for drop in drops:
            if not isinstance(drop, dict):
                continue
            item = str(drop.get("item") or "").strip()
            if not item:
                continue
            found.append((item.casefold(), drop.get("quantity"), str(drop.get("verb") or "").strip().casefold()))
    if not found and fields.get("item"):
        found.append(
            (
                str(fields.get("item") or "").strip().casefold(),
                fields.get("quantity"),
                str(fields.get("verb") or "").strip().casefold(),
            )
        )
    return tuple(sorted(found))


def _hold_battle(fields: dict, prefix: str, created_at: str | None, now: datetime) -> bool:
    key = str(fields.get("battle_key") or "")
    if prefix and key.startswith(prefix):
        return True
    if prefix and fields.get("post_battle") and _age_seconds(created_at, now) < _LOOT_HOLD_SECONDS:
        return True
    if fields.get("caught") and _age_seconds(created_at, now) < _CATCH_HOLD_SECONDS:
        return True
    return False


def _recent(created_at: str | None, cutoff: datetime) -> bool:
    stamp = _parse(created_at)
    return stamp is not None and stamp >= cutoff


def _age_seconds(created_at: str | None, now: datetime) -> float:
    stamp = _parse(created_at)
    if stamp is None:
        return 0
    return (now - stamp).total_seconds()


def _parse(value: str | None) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp


def _fields(raw: str | None) -> dict:
    try:
        fields = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return fields if isinstance(fields, dict) else {}
