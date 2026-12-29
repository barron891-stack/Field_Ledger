"""Shiny-hunt sessions and encounter counts from the in-game tracker."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from grabber.items import location_before
from grabber.pokemon import usable_route
from grabber.store import utc_now

SHINY_ODDS = 8192
RECENT_SHUNTS = 3


def ensure_shunt_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS shunts (
            id INTEGER PRIMARY KEY,
            species TEXT NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            start_event_id INTEGER NOT NULL DEFAULT 0,
            start_lifetime INTEGER NOT NULL DEFAULT 0,
            start_shinies INTEGER NOT NULL DEFAULT 0,
            adjust INTEGER NOT NULL DEFAULT 0,
            end_lifetime INTEGER,
            end_shinies INTEGER,
            encounters INTEGER NOT NULL DEFAULT 0,
            shinies INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active'
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS shunts_species_status ON shunts(species COLLATE NOCASE, status, id)"
    )


def _fields(raw: str) -> dict:
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _parse_time(stamp: str) -> datetime | None:
    text = (stamp or "").strip()
    if not text:
        return None
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when


def shiny_chance(encounters: int, odds: int = SHINY_ODDS) -> str:
    count = max(0, int(encounters or 0))
    if count <= 0 or odds <= 1:
        return "0%"
    chance = 1 - ((odds - 1) / odds) ** count
    return f"{chance * 100:.2f}%"


def _pace(encounters: int, started_at: str, ended_at: str = "") -> str:
    start = _parse_time(started_at)
    end = _parse_time(ended_at) or datetime.now(timezone.utc)
    if start is None:
        return "n/a"
    hours = max((end - start).total_seconds() / 3600, 1 / 3600)
    return f"{(max(0, encounters) / hours):.1f} / h"


def _elapsed(started_at: str, ended_at: str = "") -> str:
    start = _parse_time(started_at)
    end = _parse_time(ended_at) or datetime.now(timezone.utc)
    if start is None:
        return "n/a"
    seconds = max(0, int((end - start).total_seconds()))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _dex_info(conn: sqlite3.Connection) -> dict[str, dict]:
    found: dict[str, dict] = {}
    try:
        rows = conn.execute("SELECT species, dex_number, types, category FROM pokedex_info")
    except sqlite3.OperationalError:
        return found
    for row in rows:
        found[str(row["species"] or "").casefold()] = {
            "dex_number": row["dex_number"] or "",
            "types": row["types"] or "",
            "category": row["category"] or "",
        }
    return found


def encounter_log(conn: sqlite3.Connection, species: str | None = None) -> dict[str, dict]:
    """Lifetime totals and observed encounter increments, grouped by species."""
    grouped: dict[str, dict] = {}
    sql = """
        SELECT id, subject, summary, fields_json, created_at, status
        FROM events
        WHERE kind = 'tracker' AND status IN ('raw', 'confirmed')
    """
    args: list[object] = []
    wanted = " ".join((species or "").split())
    if wanted:
        sql += " AND subject = ? COLLATE NOCASE"
        args.append(wanted)
    sql += " ORDER BY id"
    for row in conn.execute(sql, args):
        fields = _fields(row["fields_json"])
        name = " ".join(str(row["subject"] or "").split())
        if not name or name == "Shiny log" or "species_id" not in fields:
            continue
        lifetime = int(fields.get("lifetime_encounters") or 0)
        shinies = int(fields.get("shinies_found") or 0)
        session = int(fields.get("session_encounters") or 0)
        chain = int(fields.get("active_chain") or 0)
        location = usable_route(str(fields.get("location") or "").strip() or location_before(conn, int(row["id"])))
        key = name.casefold()
        entry = grouped.setdefault(
            key,
            {
                "species": name,
                "lifetime": 0,
                "shinies": 0,
                "session": 0,
                "chain": 0,
                "last_event_id": 0,
                "increments": [],
                "routes": {},
            },
        )
        previous = int(entry["lifetime"] or 0)
        seen = bool(entry["last_event_id"])
        if not seen:
            delta = 1 if lifetime == 1 else 0
            shiny_delta = 1 if shinies == 1 else 0
        elif lifetime < previous:
            delta = 0
            shiny_delta = 0
        else:
            delta = lifetime - previous
            shiny_delta = max(0, shinies - int(entry["shinies"] or 0))
        entry["species"] = name
        entry["lifetime"] = max(int(entry["lifetime"] or 0), lifetime)
        entry["shinies"] = max(int(entry["shinies"] or 0), shinies)
        entry["session"] = session
        entry["chain"] = chain
        entry["last_event_id"] = int(row["id"])
        if delta > 0:
            place = location or "No route logged"
            entry["increments"].append(
                {
                    "id": int(row["id"]),
                    "count": delta,
                    "shinies": shiny_delta,
                    "location": place,
                    "logged_at": row["created_at"] or "",
                    "lifetime": lifetime,
                }
            )
            entry["routes"][place] = int(entry["routes"].get(place) or 0) + delta
    return grouped


def _active_row(conn: sqlite3.Connection, species: str):
    return conn.execute(
        """
        SELECT * FROM shunts
        WHERE species = ? COLLATE NOCASE AND status = 'active'
        ORDER BY id DESC LIMIT 1
        """,
        (species,),
    ).fetchone()


def _recent_rows(conn: sqlite3.Connection, species: str) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """
            SELECT * FROM shunts
            WHERE species = ? COLLATE NOCASE AND status = 'done' AND (encounters > 0 OR shinies > 0)
            ORDER BY id DESC LIMIT ?
            """,
            (species, RECENT_SHUNTS),
        )
    )


def _now_count(active, lifetime: int) -> int:
    if active is None:
        return 0
    return max(0, int(lifetime or 0) - int(active["start_lifetime"] or 0) + int(active["adjust"] or 0))


def _route_counts(increments: list[dict], *, after_id: int = 0) -> list[dict]:
    counts: dict[str, int] = {}
    for row in increments:
        if after_id and int(row["id"]) <= after_id:
            continue
        place = row["location"] or "No route logged"
        counts[place] = int(counts.get(place) or 0) + int(row["count"] or 0)
    return [
        {"route": route, "count": count}
        for route, count in sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold()))
    ]


def shunt_cards(conn: sqlite3.Connection) -> list[dict]:
    ensure_shunt_tables(conn)
    log = encounter_log(conn)
    dex = _dex_info(conn)
    names = {entry["species"] for entry in log.values() if int(entry.get("lifetime") or 0) > 0}
    for row in conn.execute("SELECT DISTINCT species FROM shunts WHERE status = 'active' OR encounters > 0 OR shinies > 0"):
        if row["species"]:
            names.add(row["species"])
    cards = []
    for name in names:
        entry = log.get(name.casefold()) or {
            "species": name,
            "lifetime": 0,
            "shinies": 0,
            "session": 0,
            "chain": 0,
            "increments": [],
            "routes": {},
            "last_event_id": 0,
        }
        info = dex.get(name.casefold()) or {}
        active = _active_row(conn, name)
        recent = [int(row["encounters"] or 0) for row in _recent_rows(conn, name)]
        routes = _route_counts(entry.get("increments") or [])
        cards.append(
            {
                "species": entry.get("species") or name,
                "dex_number": info.get("dex_number") or "",
                "types": info.get("types") or "",
                "category": info.get("category") or "",
                "lifetime": int(entry.get("lifetime") or 0),
                "recent": recent,
                "now": _now_count(active, int(entry.get("lifetime") or 0)),
                "active": active is not None,
                "shinies": int(entry.get("shinies") or 0),
                "routes": [row["route"] for row in routes],
                "route_counts": routes,
            }
        )
    cards.sort(key=lambda row: (str(row.get("dex_number") or "9999").zfill(4), row["species"].casefold()))
    return cards


def shunt_detail(conn: sqlite3.Connection, species: str) -> dict:
    name = " ".join((species or "").split())
    if not name:
        return {}
    ensure_shunt_tables(conn)
    log = encounter_log(conn, name).get(name.casefold()) or {
        "species": name,
        "lifetime": 0,
        "shinies": 0,
        "session": 0,
        "chain": 0,
        "increments": [],
        "last_event_id": 0,
    }
    has_shunt = conn.execute(
        "SELECT 1 FROM shunts WHERE species = ? COLLATE NOCASE LIMIT 1",
        (name,),
    ).fetchone()
    if not int(log.get("lifetime") or 0) and has_shunt is None and _active_row(conn, name) is None:
        return {}
    info = _dex_info(conn).get(name.casefold()) or {}
    card = {
        "species": log.get("species") or name,
        "dex_number": info.get("dex_number") or "",
        "types": info.get("types") or "",
        "category": info.get("category") or "",
    }
    active = _active_row(conn, name)
    lifetime = int(log.get("lifetime") or 0)
    now = _now_count(active, lifetime)
    recent_rows = _recent_rows(conn, name)
    start_id = int(active["start_event_id"] or 0) if active is not None else 0
    started_at = active["started_at"] if active is not None else ""
    now_shinies = 0
    if active is not None:
        now_shinies = max(0, int(log.get("shinies") or 0) - int(active["start_shinies"] or 0))
    return {
        "species": (card or {}).get("species") or log.get("species") or name,
        "dex_number": (card or {}).get("dex_number") or "",
        "types": (card or {}).get("types") or "",
        "category": (card or {}).get("category") or "",
        "lifetime": lifetime,
        "recent": [int(row["encounters"] or 0) for row in recent_rows],
        "recent_shunts": [
            {
                "id": int(row["id"]),
                "encounters": int(row["encounters"] or 0),
                "shinies": int(row["shinies"] or 0),
                "started_at": row["started_at"] or "",
                "ended_at": row["ended_at"] or "",
            }
            for row in recent_rows
        ],
        "now": now,
        "active": active is not None,
        "adjust": int(active["adjust"] or 0) if active is not None else 0,
        "started_at": started_at,
        "elapsed": _elapsed(started_at) if active is not None else "",
        "pace": _pace(now, started_at) if active is not None else "",
        "shinies": int(log.get("shinies") or 0),
        "now_shinies": now_shinies,
        "session": int(log.get("session") or 0),
        "chain": int(log.get("chain") or 0),
        "odds": f"1 / {SHINY_ODDS}",
        "lifetime_chance": shiny_chance(lifetime),
        "now_chance": shiny_chance(now),
        "route_counts": _route_counts(log.get("increments") or []),
        "now_routes": _route_counts(log.get("increments") or [], after_id=start_id) if active is not None else [],
        "increments": list(reversed(log.get("increments") or [])),
    }


def check_shunt_name(conn: sqlite3.Connection, species: str) -> tuple[str, str]:
    """Return the saved spelling of a known name, or "" and the closest known name."""
    import difflib

    from grabber.national_dex import NATIONAL_DEX

    name = " ".join((species or "").split())
    known = {key.casefold(): key for key in NATIONAL_DEX}
    for (row,) in conn.execute("SELECT species FROM pokedex_info"):
        known[str(row).casefold()] = str(row)
    known.update({key: entry["species"] for key, entry in encounter_log(conn).items()})
    ensure_shunt_tables(conn)
    for (row,) in conn.execute("SELECT DISTINCT species FROM shunts"):
        known.setdefault(str(row).casefold(), str(row))
    key = name.casefold()
    if key in known:
        return known[key], ""
    close = difflib.get_close_matches(key, list(known), n=1, cutoff=0.75)
    return "", known[close[0]] if close else ""


def delete_shunt(conn: sqlite3.Connection, shunt_id: int) -> str:
    ensure_shunt_tables(conn)
    row = conn.execute("SELECT species FROM shunts WHERE id = ? AND status = 'done'", (shunt_id,)).fetchone()
    if row is None:
        raise ValueError("That finished shunt is no longer saved.")
    conn.execute("DELETE FROM shunts WHERE id = ?", (shunt_id,))
    conn.commit()
    return str(row["species"])


def start_shunt(conn: sqlite3.Connection, species: str) -> str:
    name = " ".join((species or "").split())
    if not name:
        raise ValueError("Choose a Pokémon first.")
    ensure_shunt_tables(conn)
    if _active_row(conn, name) is not None:
        raise ValueError(f"{name} already has a shunt running.")
    log = encounter_log(conn).get(name.casefold()) or {}
    conn.execute(
        """
        INSERT INTO shunts (
            species, started_at, start_event_id, start_lifetime, start_shinies, status
        ) VALUES (?, ?, ?, ?, ?, 'active')
        """,
        (
            name,
            utc_now(),
            int(log.get("last_event_id") or 0),
            int(log.get("lifetime") or 0),
            int(log.get("shinies") or 0),
        ),
    )
    conn.commit()
    return name


def stop_shunt(conn: sqlite3.Connection, species: str) -> dict:
    name = " ".join((species or "").split())
    if not name:
        raise ValueError("Choose a Pokémon first.")
    ensure_shunt_tables(conn)
    active = _active_row(conn, name)
    if active is None:
        raise ValueError(f"{name} has no shunt running.")
    log = encounter_log(conn).get(name.casefold()) or {}
    lifetime = int(log.get("lifetime") or 0)
    shinies = int(log.get("shinies") or 0)
    encounters = _now_count(active, lifetime)
    shiny_count = max(0, shinies - int(active["start_shinies"] or 0))
    if not encounters and not shiny_count:
        conn.execute("DELETE FROM shunts WHERE id = ?", (int(active["id"]),))
        conn.commit()
        return {"species": name, "encounters": 0, "shinies": 0, "discarded": True}
    conn.execute(
        """
        UPDATE shunts
        SET ended_at = ?, end_lifetime = ?, end_shinies = ?, encounters = ?, shinies = ?, status = 'done'
        WHERE id = ?
        """,
        (utc_now(), lifetime, shinies, encounters, shiny_count, int(active["id"])),
    )
    conn.commit()
    return {"species": name, "encounters": encounters, "shinies": shiny_count}


def adjust_shunt(conn: sqlite3.Connection, species: str, delta: int) -> int:
    name = " ".join((species or "").split())
    if not name:
        raise ValueError("Choose a Pokémon first.")
    ensure_shunt_tables(conn)
    active = _active_row(conn, name)
    if active is None:
        raise ValueError("Start the shunt before adjusting Now.")
    log = encounter_log(conn).get(name.casefold()) or {}
    lifetime = int(log.get("lifetime") or 0)
    next_adjust = int(active["adjust"] or 0) + int(delta)
    now = max(0, lifetime - int(active["start_lifetime"] or 0) + next_adjust)
    stored = now - max(0, lifetime - int(active["start_lifetime"] or 0))
    conn.execute("UPDATE shunts SET adjust = ? WHERE id = ?", (stored, int(active["id"])))
    conn.commit()
    return now
