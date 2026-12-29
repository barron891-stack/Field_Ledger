"""Read PokéForce client logs and the shiny-hunt tracker.

The client stores these under Godot's user folder. This module never opens
the roms directory, audio, or map caches.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from grabber.items import named_place
from grabber.maps import best_page, humanize
from grabber.paths import default_client
from grabber.store import insert_event, upsert_summary
from grabber.wiki_index import align_subjects, canonical_title, title_index

MAP_RE = re.compile(r"\[ChunkManager\] preparing tileset map=([A-Za-z0-9_]+)")
CAPTURE_MARK = "[Battle] Room created: capture:"
BATTLE_MARK = "[Battle] Room created:"


def _last_entered(conn) -> str:
    """Return the latest Entered or In place."""
    rows = conn.execute(
        """
        SELECT subject, summary FROM events
        WHERE kind = 'location'
        ORDER BY id DESC
        """
    )
    for row in rows:
        summary = (row["summary"] or "").strip()
        if summary.startswith("Entered ") or summary.startswith("In "):
            return named_place(row["subject"] or "", summary)
    return ""


def _enter_named_map(conn, subject: str, patch: str, session_file: str, path: Path, line_no: int) -> int | None:
    """Record Entered when a named cave or building map loads and the HUD did not."""
    place = named_place(subject)
    if not place:
        return None
    previous = _last_entered(conn)
    if previous.casefold() == place.casefold():
        return None
    summary = f"Entered {place}" if previous else f"In {place}"
    return insert_event(
        conn,
        patch=patch,
        session_file=session_file,
        kind="location",
        subject=place,
        summary=summary,
        fields={"area": place, "label": place, "source": "map"},
        evidence=f"{path.name}:{line_no}",
        status="confirmed",
        fingerprint=f"area-map:{path}:{line_no}:{place}",
    )

def client_root(path: Path | None = None) -> Path:
    """Return the game-client folder. A missing default folder still opens the window."""
    if path is not None:
        if not path.is_dir():
            raise FileNotFoundError(f"Game client folder not found: {path}")
        return path
    return default_client()


def iter_logs(root: Path) -> list[Path]:
    log_dir = root / "logs"
    if not log_dir.is_dir():
        return []
    files = [path for path in log_dir.rglob("*.log") if path.is_file() and path.stat().st_size > 0]
    return sorted(files, key=lambda path: path.stat().st_mtime)


def patch_for(path: Path) -> str:
    match = re.search(r"(20\d\d)-(\d\d)", path.name)
    if match:
        year, month = match.group(1), match.group(2)
        if year == "2026" and month == "12":
            return "2026-12 public test"
        return f"{year}-{month} playtest"
    stamp = datetime.fromtimestamp(path.stat().st_mtime)
    if stamp.year == 2026 and stamp.month == 12:
        return "2026-12 public test"
    return stamp.strftime("%Y-%m") + " playtest"


def _cursor(conn, path: Path) -> tuple[int, str | None]:
    row = conn.execute(
        "SELECT offset, last_map FROM file_cursor WHERE path = ?", (str(path),)
    ).fetchone()
    if row is None:
        return 0, None
    return int(row["offset"]), row["last_map"]


def _save_cursor(conn, path: Path, offset: int, last_map: str | None) -> None:
    conn.execute(
        """
        INSERT INTO file_cursor (path, offset, last_map)
        VALUES (?, ?, ?)
        ON CONFLICT(path) DO UPDATE SET offset = excluded.offset, last_map = excluded.last_map
        WHERE file_cursor.offset IS NOT excluded.offset OR file_cursor.last_map IS NOT excluded.last_map
        """,
        (str(path), offset, last_map),
    )


def ingest_log(
    conn,
    path: Path,
    from_start: bool = False,
    index: dict[str, str] | None = None,
    new_ids: list[int] | None = None,
) -> int:
    """Parse new lines from one log. Returns how many new events were stored."""
    titles = index or {}
    offset, last_map = (0, None) if from_start else _cursor(conn, path)
    patch = patch_for(path)
    session_file = str(path)
    added = 0
    captures = 0
    battles = 0
    data = path.read_bytes()
    # A shrink means the live log was rotated and a new godot.log started.
    # Do not add the previous file's totals onto this one.
    reset = offset > len(data)
    if from_start or reset:
        offset = 0
        last_map = None
    end = len(data)
    if path.name == "godot.log" and end > offset and not data.endswith(b"\n"):
        last_nl = data.rfind(b"\n", offset)
        if last_nl == -1:
            return 0
        end = last_nl + 1
    chunk = data[offset:end]
    text = chunk.decode("utf-8", errors="replace")
    line_base = data[:offset].count(b"\n")
    for index, line in enumerate(text.splitlines()):
        line_no = line_base + index + 1
        map_match = MAP_RE.search(line)
        if map_match:
            map_name = map_match.group(1)
            if map_name != last_map:
                label = humanize(map_name)
                stored = insert_event(
                    conn,
                    patch=patch,
                    session_file=session_file,
                    kind="location",
                    subject=best_page(map_name, titles),
                    summary=f"Client loaded {label}",
                    fields={"map": map_name, "label": label, "line": line_no},
                    evidence=f"{path.name}:{line_no}",
                    status="confirmed",
                    fingerprint=f"loc:{path}:{line_no}:{map_name}",
                )
                if stored:
                    added += 1
                    if new_ids is not None:
                        new_ids.append(stored)
                    entered = _enter_named_map(conn, best_page(map_name, titles), patch, session_file, path, line_no)
                    if entered:
                        added += 1
                        if new_ids is not None:
                            new_ids.append(entered)
                last_map = map_name
            continue
        if CAPTURE_MARK in line:
            captures += 1
            continue
        if BATTLE_MARK in line:
            battles += 1

    if not from_start and not reset and (captures or battles):
        previous = conn.execute(
            "SELECT fields_json FROM events WHERE fingerprint = ?",
            (f"session:{path}",),
        ).fetchone()
        if previous:
            old = json.loads(previous["fields_json"])
            captures += int(old.get("captures", 0))
            battles += int(old.get("battles", 0))

    if captures or battles:
        before = conn.execute(
            "SELECT summary FROM events WHERE fingerprint = ?",
            (f"session:{path}",),
        ).fetchone()
        upsert_summary(
            conn,
            patch=patch,
            session_file=session_file,
            captures=captures,
            battles=battles,
            fingerprint=f"session:{path}",
        )
        after = conn.execute(
            "SELECT summary FROM events WHERE fingerprint = ?",
            (f"session:{path}",),
        ).fetchone()
        if before is None or (after and before["summary"] != after["summary"]):
            added += 1

    _save_cursor(conn, path, end, last_map)
    return added


def scan_logs(conn, root: Path, from_start: bool = True) -> int:
    index = title_index(conn)
    added = 0
    for path in iter_logs(root):
        added += ingest_log(conn, path, from_start=from_start, index=index)
    tracker_ids: list[int] = []
    added += ingest_tracker(conn, root, index, new_ids=tracker_ids)
    from grabber.pokemon import mark_unobserved_tracker_locations

    mark_unobserved_tracker_locations(conn, tracker_ids)
    added += align_subjects(conn)
    conn.commit()
    return added


def watch_once(conn, root: Path) -> list[int]:
    """Read newly appended log bytes and any tracker change.

    Returns the ids of facts inserted during this pass. A full rescan does not
    use this, so old log lines are not treated as something happening now.
    """
    index = title_index(conn)
    new_ids: list[int] = []
    for path in iter_logs(root):
        ingest_log(conn, path, from_start=False, index=index, new_ids=new_ids)
    ingest_tracker(conn, root, index, new_ids=new_ids)
    conn.commit()
    return new_ids


def _tracker_files(root: Path) -> list[Path]:
    return sorted(root.glob("encounter_tracker_*.json"))


def ingest_tracker(conn, root: Path, index: dict[str, str] | None = None, new_ids: list[int] | None = None) -> int:
    added = 0
    for path in _tracker_files(root):
        try:
            snapshot = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        canonical = json.dumps(snapshot, sort_keys=True, ensure_ascii=False)
        previous = conn.execute(
            "SELECT snapshot_json FROM tracker_state WHERE path = ?",
            (str(path),),
        ).fetchone()
        if previous and previous["snapshot_json"] == canonical:
            continue
        if not isinstance(snapshot, dict):
            continue
        before = {}
        if previous:
            try:
                before = json.loads(previous["snapshot_json"] or "{}")
            except json.JSONDecodeError:
                before = {}
        added += _store_tracker_snapshot(
            conn, path, snapshot, index or {}, new_ids, before if isinstance(before, dict) else {}
        )
        conn.execute(
            """
            INSERT INTO tracker_state (path, snapshot_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
                snapshot_json = excluded.snapshot_json,
                updated_at = excluded.updated_at
            """,
            (str(path), canonical, datetime.now().isoformat(timespec="seconds")),
        )
    return added


def _tracker_counts(row: dict) -> tuple[int, int, int, int]:
    return tuple(
        int(row.get(key) or 0)
        for key in ("lifetime_encounters", "session_encounters", "active_chain", "shinies_found")
    )


def _store_tracker_snapshot(
    conn,
    path: Path,
    snapshot: dict,
    index: dict[str, str],
    new_ids: list[int] | None = None,
    previous: dict | None = None,
) -> int:
    character = path.stem.replace("encounter_tracker_", "")
    added = 0
    tracking = snapshot.get("tracking_db") or {}
    if not isinstance(tracking, dict):
        return 0
    previous = previous or {}
    seen = previous.get("tracking_db")
    seen = seen if isinstance(seen, dict) else {}
    for species_id, row in tracking.items():
        if not isinstance(row, dict):
            continue
        # Unchanged counts were already logged. Recreating one the user
        # deleted would stamp an old encounter with the current route.
        old = seen.get(species_id)
        if isinstance(old, dict) and _tracker_counts(old) == _tracker_counts(row):
            continue
        name = canonical_title(str(row.get("species_name") or f"Species {species_id}"), index)
        lifetime = int(row.get("lifetime_encounters") or 0)
        session = int(row.get("session_encounters") or 0)
        chain = int(row.get("active_chain") or 0)
        shinies = int(row.get("shinies_found") or 0)
        summary = (
            f"Shiny tracker for {name}: lifetime {lifetime}, "
            # The game usually repeats the lifetime count as the session count.
            + (f"this session {session}, " if session != lifetime else "")
            + f"chain {chain}, shinies {shinies}."
        )
        fingerprint = f"tracker:{character}:{species_id}:{lifetime}:{session}:{chain}:{shinies}"
        stored = insert_event(
            conn,
            patch=patch_for(path),
            session_file=str(path),
            kind="tracker",
            subject=name,
            summary=summary,
            fields={
                "character_file": character,
                "species_id": row.get("species_id", species_id),
                "lifetime_encounters": lifetime,
                "session_encounters": session,
                "active_chain": chain,
                "shinies_found": shinies,
                "active_target": snapshot.get("active_target_id") == row.get("species_id"),
            },
            evidence=path.name,
            status="confirmed",
            fingerprint=fingerprint,
        )
        if stored:
            added += 1
            if new_ids is not None:
                new_ids.append(stored)
    shiny_log = snapshot.get("shiny_log") or []
    old_shiny = previous.get("shiny_log")
    old_shiny = old_shiny if isinstance(old_shiny, list) else []
    if isinstance(shiny_log, list):
        for index, entry in enumerate(shiny_log):
            if index < len(old_shiny) and old_shiny[index] == entry:
                continue
            payload = entry if isinstance(entry, str) else json.dumps(entry, ensure_ascii=False)
            stored = insert_event(
                conn,
                patch=patch_for(path),
                session_file=str(path),
                kind="tracker",
                subject="Shiny log",
                summary=f"Shiny log entry {index + 1}: {payload}",
                fields={"entry": entry},
                evidence=path.name,
                status="confirmed",
                fingerprint=f"shiny:{character}:{index}:{payload}",
            )
            if stored:
                added += 1
                if new_ids is not None:
                    new_ids.append(stored)
    return added
