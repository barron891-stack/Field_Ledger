"""Writable grabber actions for the live web window."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import threading
import webbrowser
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from grabber.battles import associate_battles, refresh_battles
from grabber.export import export_packs, refresh_harvest_sheet
from grabber.hotkey import parse_hotkey
from grabber.items import (
    add_item_shop,
    add_shop_service,
    confirmed_item_catalog,
    delete_item,
    fill_base_thumbnails_from_quality,
    is_item_thumbnail,
    item_delete_plan,
    item_found_record,
    item_record,
    keep_item_thumbnails,
    known_locations,
    location_source_before,
    location_visit_ids,
    named_place,
    parse_buy_cost,
    remember_loot_icons_for,
    remove_item_shop,
    rename_item,
    rewrite_location_event,
    save_item_record,
    save_thumbnail,
    stamp_confirmed_battle_items,
    stamp_harvest_items,
    stamp_harvest_location,
)
from grabber.moves import apply_pack_move, delete_move, move_catalog, move_record, save_move_record
from grabber.paths import frozen, readme_path, source_root
from grabber.pokedex import (
    evolution_text,
    moves_text,
    parse_evolution_text,
    parse_moves_text,
    pokedex_record,
    save_pokedex_record,
)
from grabber.pokemon import (
    backfill_tracker_locations,
    delete_pokemon,
    drop_johto_tracker_rows,
    is_tracker_species,
    no_pokemon_spawn,
    pokemon_catalog,
    pokemon_delete_ids,
    reject_settlement_pokemon_rows,
    set_tracker_location,
    stamp_tracker_location,
    summary_route,
)
from grabber.screenshot import (
    capture,
    drop_unreferenced_pictures,
    expire_player_pictures,
    pictures_for_event,
    pictures_for_tracker,
    release_pictures,
)
from grabber.share import open_share_draft, write_confirmed_share
from grabber.skills import (
    add_skill_unlock,
    delete_skill,
    delete_skill_unlocks,
    save_skill_details,
    save_skill_unlock,
    skill_record,
)
from grabber.spoilers import (
    JOURNAL_MODE,
    WIKI_MODE,
    hold_back_spoilers,
    journal_mode,
    set_hide_spoilers,
    set_hold_back_spoilers,
    set_player_view,
)
from grabber.store import (
    EDITOR_MODE,
    PLAYER_MODE,
    auto_screenshot_kinds,
    delete_events,
    get_setting,
    insert_event,
    player_mode,
    set_auto_screenshot_kinds,
    set_setting,
    set_status,
    update_event,
    utc_now,
)
from grabber.update import check_for_update, current_version, fetch_latest
from grabber.wiki_auth import clear_login, reserved_account, save_login, saved_username
from grabber.wiki_cache import refresh_item_snapshots
from grabber.wiki_index import align_subjects, canonical_title, place_title, refresh_pages, title_index
from grabber.wiki_publish import (
    MEDIA_LICENSE_LABELS,
    Wiki,
    copyright_item_names,
    publish_page_preview,
    publish_plan,
    publish_total,
    resolve_media_license,
)
from grabber.xp_watch import apply_loot_edit
from grabber.items import fill_empty_item_wiki_pages

KINDS = ("encounter", "loot", "craft", "xp", "shop", "note")
AUTO_SHOTS = (
    ("location", "Location"),
    ("tracker", "Shiny tracker"),
    ("encounter", "Encounter"),
    ("loot", "Loot"),
    ("craft", "Craft"),
    ("xp", "XP"),
    ("shop", "Shop"),
    ("note", "Note"),
)
PUBLISH_KEYS = (
    "creates",
    "updates",
    "shop_creates",
    "shop_updates",
    "location_updates",
    "pokemon_updates",
    "skill_creates",
    "skill_updates",
    "skills_updates",
    "move_creates",
    "move_updates",
)


def _ok(message: str, **extra) -> dict:
    payload = {"ok": True, "message": message}
    payload.update(extra)
    return payload


def _fail(message: str) -> dict:
    return {"ok": False, "message": message, "error": message}


def _count(number, word: str) -> str:
    return f"{number} {word}" + ("" if number == 1 else "s")


@contextmanager
def _busy(session, message: str):
    session.action_busy = True
    session.watch_message = message
    try:
        yield
    finally:
        session.action_busy = False


@contextmanager
def _wiki_busy(session, message: str):
    if session._wiki_lock.locked():
        raise RuntimeError("Another wiki job is still running. Wait for it to finish.")
    with _busy(session, message):
        yield


def _ids(options: dict | None) -> list[int]:
    raw = (options or {}).get("ids") or (options or {}).get("id")
    if raw is None:
        return []
    if isinstance(raw, list):
        return [int(item) for item in raw]
    return [int(raw)]


def get_event(session, options: dict | None = None) -> dict:
    event_id = int((options or {}).get("id") or 0)
    with session._lock:
        row = session.conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        if row is None:
            return {}
        fields = {}
        try:
            parsed = json.loads(row["fields_json"] or "{}")
            if isinstance(parsed, dict):
                fields = parsed
        except json.JSONDecodeError:
            fields = {}
        pictures = [
            {"label": label, "path": str(path), "url": session.media_url(path)}
            for label, path in pictures_for_event(row["evidence"], row["fields_json"])
            if path.is_file()
        ]
        if not pictures and row["kind"] == "tracker":
            pictures = [
                {"label": label, "path": str(path), "url": session.media_url(path)}
                for label, path in pictures_for_tracker(session.conn, row)
                if path.is_file()
            ]
        locations = known_locations(session.conn, session._index or title_index(session.conn))
        tracker = is_tracker_species(row, fields)
        return {
            "note_detail": str(fields.get("detail") or "") if _has_note_detail(row, fields) else None,
            "tracker_location": str(fields.get("location") or "") if tracker else None,
            "id": row["id"],
            "kind": row["kind"],
            "subject": row["subject"],
            "summary": row["summary"],
            "status": row["status"],
            "fields": fields,
            "pictures": pictures,
            "locations": locations,
            "place": named_place(row["subject"] or "", row["summary"] or "") if row["kind"] == "location" else "",
        }


_DETAIL_KINDS = {"encounter", "loot", "craft", "shop", "note"}


def _has_note_detail(row, fields: dict) -> bool:
    return "detail" in fields or row["kind"] in _DETAIL_KINDS


def mark_events(session, options: dict | None = None) -> dict:
    ids = _ids(options)
    status = str((options or {}).get("status") or "").strip()
    if not ids or status not in {"raw", "user", "confirmed", "rejected"}:
        return _fail("Choose a log row and a mark.")
    if player_mode(session.conn) and status != "rejected":
        return _fail("Player mode keeps confirm tools hidden.")
    with session._lock:
        set_status(session.conn, ids, status)
        session.conn.commit()
        removed = 0
        matched = 0
        if status == "confirmed":
            remember_loot_icons_for(session.conn, session.db_path, ids)
            stamp_confirmed_battle_items(session.conn, ids)
            session.conn.commit()
            keep_item_thumbnails(session.conn, session.db_path)
            fill_base_thumbnails_from_quality(session.conn, session.db_path)
            removed = release_pictures(session.conn, session.db_path.parent / "screenshots", ids)
            matched, extra = session._confirm_matching_rows()
            removed += extra
        refresh_harvest_sheet(session.conn, session.out_dir)
    if status == "confirmed":
        total = len(ids) + matched
        return _ok(
            f"Confirmed {total} row" + ("s" if total != 1 else "")
            + f" and removed {removed} picture" + ("s." if removed != 1 else ".")
        )
    return _ok(f"Marked {len(ids)} row" + ("s" if len(ids) != 1 else "") + f" as {status}.")


def delete_log_events(session, options: dict | None = None) -> dict:
    ids = _ids(options)
    if not ids:
        return _fail("Choose a log row to delete.")
    with session._lock:
        delete_events(session.conn, ids)
        session.conn.commit()
        drop_unreferenced_pictures(session.conn, session.db_path.parent / "screenshots")
        refresh_harvest_sheet(session.conn, session.out_dir)
    return _ok(f"Deleted {len(ids)} event" + ("s." if len(ids) != 1 else "."))


def save_event(session, options: dict | None = None) -> dict:
    options = options or {}
    event_id = int(options.get("id") or 0)
    with session._lock:
        row = session.conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        if row is None:
            return _fail("That log row is gone.")
        if row["kind"] == "location":
            return _save_location(session, row, options)
        fields = {}
        try:
            parsed = json.loads(row["fields_json"] or "{}")
            if isinstance(parsed, dict):
                fields = parsed
        except json.JSONDecodeError:
            fields = {}
        subject = str(options.get("subject") or "").strip()
        summary = str(options.get("summary") or "").strip()
        if not subject or not summary:
            return _fail("Enter the wiki page and the summary.")
        updated = dict(fields)
        if row["kind"] == "xp":
            updated["skill"] = subject
            drops = []
            old_drops = [drop for drop in fields.get("drops") or [] if isinstance(drop, dict) and drop.get("verb")]
            old_verbs = {str(drop.get("item") or "").casefold(): drop["verb"] for drop in old_drops}
            usual_verb = fields.get("verb") or (old_drops[0]["verb"] if old_drops else "gathered")
            for drop in options.get("drops") or []:
                item = str(drop.get("item") or "").strip()
                raw_qty = str(drop.get("quantity") or "").strip()
                if not item and not raw_qty:
                    continue
                if not item or not raw_qty.isdigit() or int(raw_qty) < 1:
                    return _fail("Each loot line needs an item name and a whole number of at least 1.")
                verb = drop.get("verb") or old_verbs.get(item.casefold()) or usual_verb
                drops.append({"verb": verb, "quantity": int(raw_qty), "item": item})
            amount = None
            raw_amount = str(options.get("amount") or "").strip().replace(",", "")
            if raw_amount:
                if not raw_amount.isdigit():
                    return _fail("XP needs to be a whole number.")
                amount = int(raw_amount)
            level = None
            raw_level = str(options.get("level") or "").strip()
            if raw_level:
                if not raw_level.isdigit():
                    return _fail("Level needs to be a whole number.")
                level = int(raw_level)
            updated, summary = apply_loot_edit(updated, summary, drops, amount, level, str(options.get("note") or "").strip())
        if is_tracker_species(row, fields):
            saved_place = " ".join(str(fields.get("location") or "").split())
            in_summary = summary_route(summary)
            chosen = saved_place
            if "tracker_location" in options:
                chosen = " ".join(str(options.get("tracker_location") or "").split())
            # The Location field wins; otherwise honor an edit made in the summary.
            if chosen == saved_place and in_summary != summary_route(row["summary"] or ""):
                chosen = in_summary
            if chosen != saved_place:
                if chosen:
                    index = session._index or title_index(session.conn)
                    chosen = (place_title(chosen, index) if index else chosen).strip()
                    if not named_place(chosen) or no_pokemon_spawn(chosen):
                        return _fail(f"{chosen} can't be a wild encounter location. Choose another, or leave it blank.")
                summary, updated = set_tracker_location(summary, updated, chosen)
                if not summary:
                    return _fail("Enter the summary.")
        if row["kind"] == "battle":
            if summary != (row["summary"] or "").strip():
                updated["summary_edited"] = True
            if subject != (row["subject"] or "").strip():
                updated["subject_edited"] = True
        if "detail" in options and _has_note_detail(row, fields):
            detail = str(options.get("detail") or "").strip()
            if detail:
                updated["detail"] = detail
            else:
                updated.pop("detail", None)
        update_event(session.conn, event_id, subject=subject, summary=summary, fields=updated)
        stamp_harvest_location(session.conn, event_id)
        stamp_harvest_items(session.conn, event_id)
        session.conn.commit()
        refresh_harvest_sheet(session.conn, session.out_dir)
    return _ok(f"Updated event {event_id}.")


def _save_location(session, row, options: dict) -> dict:
    fields = {}
    try:
        parsed = json.loads(row["fields_json"] or "{}")
        if isinstance(parsed, dict):
            fields = parsed
    except json.JSONDecodeError:
        fields = {}
    current = named_place(row["subject"] or "", row["summary"] or "")
    index = session._index or title_index(session.conn)
    place = place_title(str(options.get("place") or ""), index) if index else str(options.get("place") or "").strip()
    place = place.strip()
    if not place:
        return _fail("Choose a location from the list.")
    updated = dict(fields)
    updated["area"] = place
    updated["label"] = place
    subject = canonical_title(place, index) if index else place
    summary = rewrite_location_event(row["summary"] or "", place)
    visit_ids = location_visit_ids(session.conn, int(row["id"]))
    update_event(session.conn, int(row["id"]), subject=subject, summary=summary, fields=updated)
    for visit_id in visit_ids:
        if visit_id == int(row["id"]):
            continue
        other = session.conn.execute("SELECT * FROM events WHERE id = ?", (visit_id,)).fetchone()
        if other is None:
            continue
        other_place = named_place(other["subject"] or "", other["summary"] or "")
        if current and other_place.casefold() != current.casefold():
            continue
        other_fields = {}
        try:
            parsed = json.loads(other["fields_json"] or "{}")
            if isinstance(parsed, dict):
                other_fields = parsed
        except json.JSONDecodeError:
            other_fields = {}
        other_fields["area"] = place
        other_fields["label"] = place
        update_event(
            session.conn,
            visit_id,
            subject=subject,
            summary=rewrite_location_event(other["summary"] or "", place),
            fields=other_fields,
        )
    changed = _restamp_after_location(session, visit_ids)
    session.conn.commit()
    refresh_harvest_sheet(session.conn, session.out_dir)
    return _ok(
        f"Updated location {row['id']} to {place}. Restamped {changed} later "
        + ("entry." if changed == 1 else "entries.")
    )


def _restamp_after_location(session, location_ids: list[int]) -> int:
    if not location_ids:
        return 0
    changed = 0
    start_id = min(location_ids)
    visit = set(location_ids)
    for row in session.conn.execute(
        """
        SELECT id, kind, fields_json FROM events
        WHERE id > ? AND kind IN ('xp', 'tracker', 'battle')
        ORDER BY id
        """,
        (start_id,),
    ):
        source_place, source_id = location_source_before(session.conn, int(row["id"]))
        if source_id not in visit:
            continue
        if row["kind"] == "xp":
            before = ""
            try:
                fields = json.loads(row["fields_json"] or "{}")
            except json.JSONDecodeError:
                fields = {}
            if isinstance(fields, dict):
                before = str(fields.get("location") or "")
            stamp_harvest_location(session.conn, int(row["id"]))
            if before != source_place:
                changed += 1
        elif row["kind"] == "tracker":
            before = ""
            try:
                fields = json.loads(row["fields_json"] or "{}")
            except json.JSONDecodeError:
                fields = {}
            if isinstance(fields, dict):
                if fields.get("location_edited"):
                    continue
                before = str(fields.get("location") or "")
            stamp_tracker_location(session.conn, int(row["id"]), location=source_place)
            if before != source_place:
                changed += 1
        elif row["kind"] == "battle":
            changed += 1
    associate_battles(session.conn)
    reject_settlement_pokemon_rows(session.conn)
    return changed


def add_note(session, options: dict | None = None) -> dict:
    options = options or {}
    index = session._index or title_index(session.conn)
    subject = canonical_title(str(options.get("subject") or ""), index)
    summary = str(options.get("summary") or "").strip()
    if not subject or not summary:
        return _fail("Enter the wiki page title and what you saw.")
    kind = str(options.get("kind") or "note")
    if kind not in KINDS:
        kind = "note"
    evidence = None
    with session._lock:
        auto = auto_screenshot_kinds(session.conn)
        if options.get("screenshot") or kind in auto:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            dest = session.db_path.parent / "screenshots" / f"{stamp}-{kind}.png"
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                capture(dest)
            except Exception as exc:  # noqa: BLE001
                return _fail(f"Screenshot failed: {exc}")
            from grabber.screenshot import keep_log_picture

            evidence = str(keep_log_picture(dest))
        detail = str(options.get("detail") or "").strip()
        fields = {"detail": detail} if detail else {}
        if evidence:
            fields["screenshot"] = evidence
        insert_event(
            session.conn,
            patch="2026-12 public test",
            session_file=None,
            kind=kind,
            subject=subject,
            summary=summary,
            fields=fields,
            evidence=evidence,
            status="raw",
            fingerprint=f"manual:{utc_now()}:{subject}:{summary}",
        )
        session.conn.commit()
    return _ok(f"Saved a {kind} note for {subject}.")


def open_picture(session, options: dict | None = None) -> dict:
    path = Path(str((options or {}).get("path") or ""))
    allowed = session.allowed_media(str(path))
    if allowed is None:
        return _fail("That picture is no longer saved.")
    os.startfile(allowed)
    return _ok("Opened the picture.")


_LOG_ERROR_LOCK = threading.Lock()


def _warm_log_error_names(session, load):
    """Read rows under the session lock, then scan without blocking other tabs."""
    from grabber.log_errors import scan_log_errors, stored_names

    with session._lock:
        rows = load(session.conn)
        names = stored_names(session.conn)
    return scan_log_errors(rows, names)


def check_log_errors(session, options: dict | None = None) -> dict:
    from grabber.log_errors import log_error_rows

    del options
    with _LOG_ERROR_LOCK:
        issues = _warm_log_error_names(session, log_error_rows)
    if not issues:
        return _ok("No log errors found.", issues=[])
    return _ok(
        f"Found {len(issues)} suspected log mistake" + ("s." if len(issues) != 1 else "."),
        issues=issues,
    )


def apply_log_error_choice(session, options: dict | None = None) -> dict:
    from grabber.log_errors import apply_log_errors, issue_event_ids, log_error_rows, touches_harvest_sheet

    options = options or {}
    action = str(options.get("action") or "").strip()
    ids = [str(issue_id) for issue_id in options.get("ids") or [] if str(issue_id)]
    if action not in {"fix", "delete", "reject"} or not ids:
        return _fail("Choose suspected mistakes and an action.")
    with _LOG_ERROR_LOCK:
        _warm_log_error_names(session, lambda conn: log_error_rows(conn, issue_event_ids(ids)))
        with session._lock:
            sheet = touches_harvest_sheet(session.conn, ids)
            result = apply_log_errors(session.conn, session.db_path, ids, action)
            changed = result["fixed"] or result["deleted"] or result["rejected"]
            if sheet and changed:
                refresh_harvest_sheet(session.conn, session.out_dir)
    parts = []
    if result["fixed"]:
        parts.append(f"fixed {result['fixed']}")
    if result["deleted"]:
        parts.append(f"deleted {result['deleted']}")
    if result["rejected"]:
        parts.append(f"rejected {result['rejected']}")
    if parts:
        message = ", ".join(parts).capitalize() + "."
    elif not result["checked"]:
        message = "Those rows were already removed or updated."
    else:
        message = "No automatic fix for those rows. Use Delete or Reject instead."
    return _ok(message, **result)


def clean_up_battles(session, options: dict | None = None) -> dict:
    with _busy(session, "Cleaning up battles..."):
        with session._lock:
            refresh_battles(session.conn)
            reject_settlement_pokemon_rows(session.conn)
            session.conn.commit()
        session.watch_message = "Battle cleanup finished."
        return _ok("Battle cleanup finished.")


def save_auto_screenshots(session, options: dict | None = None) -> dict:
    kinds = {str(kind) for kind in (options or {}).get("kinds") or []}
    with session._lock:
        set_auto_screenshot_kinds(session.conn, kinds)
    return _ok("Saved auto screenshot choices.")


def open_data_folder(session, options: dict | None = None) -> dict:
    folder = session.db_path.parent
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "screenshots").mkdir(exist_ok=True)
    os.startfile(folder)
    return _ok("Opened the data folder.")


def open_spreadsheet(session, options: dict | None = None) -> dict:
    with session._lock:
        path = refresh_harvest_sheet(session.conn, session.out_dir)
    os.startfile(path)
    return _ok(f"Spreadsheet is {path}")


def open_readme(session, options: dict | None = None) -> dict:
    path = readme_path()
    if path is None:
        return _fail("README.txt was not found.")
    os.startfile(path)
    return _ok("Opened the readme.")


def check_updates(session, options: dict | None = None) -> dict:
    with _busy(session, "Checking GitHub for a new version..."):
        try:
            latest = fetch_latest()
            update = check_for_update(latest)
        except Exception as exc:  # noqa: BLE001
            session.watch_message = str(exc)
            return _fail(str(exc))
        if update is None:
            version = (latest or {}).get("version") or current_version()
            message = f"This grabber is up to date ({version})."
            session.watch_message = message
            return _ok(message, update=None)
        message = f"Version {update['version']} is available."
        session.watch_message = message
        return _ok(message, update=update)


def open_update(session, options: dict | None = None) -> dict:
    url = str((options or {}).get("url") or "")
    if not url:
        return _fail("No update page was given.")
    webbrowser.open(url)
    return _ok("Opened the update page.")


def set_app_mode(session, options: dict | None = None) -> dict:
    mode = str((options or {}).get("mode") or EDITOR_MODE)
    view = str((options or {}).get("player_view") or "")
    with session._lock:
        if mode == PLAYER_MODE:
            if view == WIKI_MODE:
                set_player_view(session.conn, WIKI_MODE)
            else:
                set_player_view(session.conn, JOURNAL_MODE)
                set_hide_spoilers(session.conn, True)
            set_setting(session.conn, "app_mode", PLAYER_MODE)
        else:
            set_setting(session.conn, "app_mode", EDITOR_MODE)
            session._confirm_matching_rows()
        refresh_harvest_sheet(session.conn, session.out_dir)
    if mode == PLAYER_MODE:
        if view == WIKI_MODE:
            return _ok("Wiki mode can show imported data you have not seen yet.")
        return _ok("Journal mode shows only what you have encountered.")
    return _ok("Editor mode keeps confirm, drafts, and wiki publishing.")


def set_compact_wheel_flag(session, options: dict | None = None) -> dict:
    from grabber.compact_wheel import set_compact_wheel_flag as save_flag

    enabled = bool((options or {}).get("enabled"))
    with session._lock:
        save_flag(session.conn, enabled)
        session.conn.commit()
    overlay = getattr(session, "overlay", None)
    if overlay is not None:
        overlay.schedule_enabled(enabled)
    if enabled:
        return _ok("Compact Wheel is on. The wheel stays above the game, and a tab click opens that tab.")
    return _ok("Compact Wheel is off. The full Field Ledger window is back.")


def open_compact_tab(session, options: dict | None = None) -> dict:
    from grabber.compact_wheel import ALLOWED_VIEWS

    view = str((options or {}).get("view") or "").strip()
    if view not in ALLOWED_VIEWS:
        raise ValueError("Choose a Field Ledger tab.")
    overlay = getattr(session, "overlay", None)
    if overlay is not None:
        view = overlay.schedule_tab(view)
    return _ok(f"Opened {view}.", view=view)


def collapse_compact_wheel(session, options: dict | None = None) -> dict:
    overlay = getattr(session, "overlay", None)
    if overlay is not None:
        overlay.collapse()
    return _ok("Compact Wheel is ready.")


def move_compact_wheel(session, options: dict | None = None) -> dict:
    overlay = getattr(session, "overlay", None)
    if overlay is not None:
        overlay.move_by(int((options or {}).get("dx") or 0), int((options or {}).get("dy") or 0))
    return _ok("Moved Compact Wheel.")


def set_hide_spoilers_flag(session, options: dict | None = None) -> dict:
    hidden = bool((options or {}).get("enabled"))
    with session._lock:
        if journal_mode(session.conn) and not hidden:
            set_player_view(session.conn, WIKI_MODE)
        set_hide_spoilers(session.conn, hidden)
        if journal_mode(session.conn):
            set_hide_spoilers(session.conn, True)
            hidden = True
    if hidden:
        return _ok("Hide Spoilers is on. Unseen items, Pokémon, and moves stay hidden.")
    return _ok("Hide Spoilers is off. Imported and starter entries can show before you encounter them.")


def set_picture_retention(session, options: dict | None = None) -> dict:
    key = str((options or {}).get("key") or "1d")
    if key not in {"none", "1h", "1d", "3d"}:
        key = "1d"
    with session._lock:
        set_setting(session.conn, "picture_retention", key)
        removed = expire_player_pictures(session.conn, session.db_path.parent / "screenshots", session.db_path)
    session.note_picture_schedule()
    label = {"none": "not saved", "1h": "1 hour", "1d": "1 day", "3d": "3 days"}[key]
    if key == "none":
        if player_mode(session.conn):
            return _ok(f"Player pictures are not saved. Removed {removed}.")
        return _ok("Keep pictures is set to not save them in Player mode.")
    if player_mode(session.conn):
        return _ok(f"Player pictures are kept for {label}. Removed {removed}.")
    return _ok(f"Keep pictures is set to {label}.")


def set_preserve_photos(session, options: dict | None = None) -> dict:
    enabled = bool((options or {}).get("enabled"))
    with session._lock:
        set_setting(session.conn, "preserve_editor_photos", "1" if enabled else "0")
        removed = expire_player_pictures(session.conn, session.db_path.parent / "screenshots", session.db_path)
    session.note_picture_schedule()
    if enabled:
        return _ok("Editor photos are preserved in Player mode.")
    return _ok(f"Editor photos can expire in Player mode. Removed {removed}.")


def rescan_client(session, options: dict | None = None) -> dict:
    from grabber.ingest import scan_logs

    if session.client is None or not session.client.is_dir():
        return _fail("Game client folder not found.")
    with _busy(session, "Rescanning client files..."):
        try:
            with session._lock:
                added = scan_logs(session.conn, session.client, from_start=True)
                backfill_tracker_locations(session.conn)
                drop_johto_tracker_rows(session.conn)
                refresh_battles(session.conn)
                reject_settlement_pokemon_rows(session.conn)
                session.conn.commit()
        except Exception as exc:  # noqa: BLE001
            session.watch_message = str(exc)
            return _fail(str(exc))
        message = f"Rescan stored {added} new or updated facts."
        session.watch_message = message
        return _ok(message)


def export_local_packs(session, options: dict | None = None) -> dict:
    with _busy(session, "Writing local packs..."):
        with session._lock:
            paths = export_packs(session.conn, session.out_dir)
        message = f"Wrote {len(paths)} files to {session.out_dir}"
        session.watch_message = message
        return _ok(message)


def download_wiki_pages(session, options: dict | None = None) -> dict:
    if session._wiki_lock.locked():
        return _fail("Another wiki job is still running. Wait for it to finish.")
    with _busy(session, "Downloading the wiki page list..."):
        try:
            with session._lock:
                count = refresh_pages(session.conn)
                aligned = align_subjects(session.conn)
                session.conn.commit()
                fill_empty_item_wiki_pages(session.conn, title_index(session.conn))
                titles = [row["item"] for row in confirmed_item_catalog(session.conn, title_index(session.conn))]
                titles.extend(row["species"] for row in pokemon_catalog(session.conn))
                titles.extend(row.get("wiki_page") or row["name"] for row in move_catalog(session.conn))
                session.watch_message = "Checking wiki item, Pokémon, and move pages..."
            with session.wiki_connection() as side:
                checked = refresh_item_snapshots(side, titles)
            with session._lock:
                session._index = title_index(session.conn)
        except Exception as exc:  # noqa: BLE001
            session.watch_message = str(exc)
            return _fail(str(exc))
        message = (
            f"Cached {count} wiki pages and checked {checked} item, Pokémon, and move pages. Updated {aligned} notes to those titles."
        )
        session.watch_message = message
        return _ok(message)


def import_wiki(session, options: dict | None = None) -> dict:
    from grabber.wiki_import import import_from_wiki

    kinds = [str(kind) for kind in (options or {}).get("kinds") or []]
    if not kinds:
        return _fail("Choose at least one kind of data.")
    if session._wiki_lock.locked():
        return _fail("Another wiki job is still running. Wait for it to finish.")
    with _busy(session, "Importing from the wiki..."):
        try:
            with session.wiki_connection() as side:
                try:
                    result = import_from_wiki(
                        session.conn,
                        kinds,
                        progress=lambda message: setattr(session, "watch_message", message),
                        download_conn=side,
                        lock=session._lock,
                    )
                finally:
                    with session._lock:
                        session._index = title_index(session.conn)
        except Exception as exc:  # noqa: BLE001
            session.watch_message = str(exc)
            return _fail(str(exc))
        saved = result or {}
        message = (
            "Imported wiki data: "
            f"{_count(saved.get('items', 0), 'item')}, "
            f"{saved.get('pokemon', 0)} Pokémon, "
            f"{_count(saved.get('skills', 0), 'skill')}, "
            f"{_count(saved.get('moves', 0), 'move')}."
        )
        session.watch_message = message
        return _ok(message)


def wiki_login(session, options: dict | None = None) -> dict:
    username = str((options or {}).get("username") or "").strip()
    password = str((options or {}).get("password") or "")
    if reserved_account(username):
        return _fail("The grabber will not publish as BarronDevWorksBot. Sign in with your own wiki account's bot password.")
    try:
        wiki = Wiki()
        signed_in = wiki.login(username, password)
        save_login(username, password)
    except Exception as exc:  # noqa: BLE001
        return _fail(str(exc))
    return _ok(f"Wiki login saved for {signed_in}.")


def wiki_logout(session, options: dict | None = None) -> dict:
    clear_login()
    return _ok("Wiki login cleared on this computer.")


def publish_preview(session, options: dict | None = None) -> dict:
    if player_mode(session.conn):
        return _fail("Publish wiki changes is available in Editor mode.")
    if not saved_username():
        return _fail("Sign in with Wiki login before publishing.")
    try:
        with _wiki_busy(session, "Checking pages ready to publish..."):
            plan = session.publish_plan()
    except Exception as exc:  # noqa: BLE001
        return _fail(str(exc))
    ready = {key: list(plan.get(key) or []) for key in PUBLISH_KEYS}
    if publish_total(ready) == 0:
        skips = plan.get("skips") or []
        return _fail(
            "No wiki pages are ready to create or update. "
            f"{len(skips)} page" + ("s were" if len(skips) != 1 else " was") + " skipped."
        )
    return {
        "ok": True,
        "username": saved_username(),
        "hold_spoilers": hold_back_spoilers(session.conn),
        "plan": ready,
        "spoilers": plan.get("spoilers") or {},
        "skips": plan.get("skips") or [],
    }


def publish_progress_text(done: int, total: int, current: str = "") -> str:
    """Status line for a wiki publish, including the current page and percent."""
    percent = int(round((done / total) * 100)) if total else 100
    text = f"Publishing wiki item pages... {done} of {total} completed. {percent}%"
    if current and done < total:
        text = f"Publishing wiki item pages... {current}. {done} of {total} completed. {percent}%"
    return text


def publish_selected(session, options: dict | None = None) -> dict:
    if player_mode(session.conn):
        return _fail("Publish wiki changes is available in Editor mode.")
    chosen = {key: list((options or {}).get(key) or []) for key in PUBLISH_KEYS}
    total = publish_total(chosen)
    if total == 0:
        return _fail("Choose at least one page to publish.")
    hold = (options or {}).get("hold_spoilers")
    if hold is not None:
        with session._lock:
            set_hold_back_spoilers(session.conn, bool(hold))
    if session._wiki_lock.locked():
        return _fail("Another wiki job is still running. Wait for it to finish.")
    with _busy(session, publish_progress_text(0, total)):
        try:
            with session.wiki_connection() as side:
                overrides = (options or {}).get("overrides") or {}
                if not isinstance(overrides, dict):
                    overrides = {}

                def note_progress(done: int, total: int, current: str = "") -> None:
                    session.watch_message = publish_progress_text(done, total, current)

                result = publish_plan(side, chosen, progress=note_progress, overrides=overrides)
        except Exception as exc:  # noqa: BLE001
            session.watch_message = str(exc)
            return _fail(str(exc))
        finally:
            with session._lock:
                session.clear_publish_plan()
    created = len(result.get("created") or []) + len(result.get("shop_created") or [])
    updated = len(result.get("updated") or []) + len(result.get("shop_updated") or [])
    message = f"Published wiki changes. Created {created}. Updated {updated}."
    session.watch_message = message
    return _ok(message)


def send_confirmed(session, options: dict | None = None) -> dict:
    if player_mode(session.conn):
        return _fail("Send confirmed logs is available in Editor mode.")
    sender = str((options or {}).get("name") or "").strip()
    try:
        with session._lock:
            zip_path, count = write_confirmed_share(session.conn, session.out_dir, sender)
    except ValueError as exc:
        return _fail(str(exc))
    except OSError as exc:
        return _fail(str(exc))
    opened = open_share_draft(zip_path, count, sender)
    extra = "" if opened == "outlook" else f" Attach this file before sending: {zip_path}"
    from grabber.share import SHARE_EMAIL

    return _ok(
        f"Packed {count} confirmed rows into {zip_path}.{extra}",
        zip_path=str(zip_path),
        share_email=SHARE_EMAIL,
    )


def save_hotkey(session, options: dict | None = None) -> dict:
    which = str((options or {}).get("which") or "")
    binding = str((options or {}).get("binding") or "").strip()
    setting = {
        "screenshot": "screenshot_hotkey",
        "item_scan": "item_scan_hotkey",
        "pokedex_scan": "pokedex_scan_hotkey",
    }.get(which)
    if not setting:
        return _fail("Choose a hotkey to save.")
    try:
        parse_hotkey(binding)
    except ValueError as exc:
        return _fail(str(exc))
    with session._lock:
        set_setting(session.conn, setting, binding)
    session.start_hotkeys()
    if binding:
        return _ok(f"{which.replace('_', ' ')} key is {binding}.")
    return _ok(f"{which.replace('_', ' ')} key is off.")


def save_item(session, options: dict | None = None) -> dict:
    options = options or {}
    name = " ".join(str(options.get("item") or "").split())
    if not name:
        return _fail("Choose an item first.")
    value_text = str(options.get("sell_value") or "").strip().replace(",", "").replace("¥", "")
    if value_text and not value_text.isdigit():
        return _fail("Value needs to be a whole number.")
    with session._lock:
        record = item_record(session.conn, name)
        from grabber.wiki_index import canonical_title, title_index

        wiki_page = canonical_title(name, title_index(session.conn))
        save_item_record(
            session.conn,
            name,
            description=str(options.get("description") or ""),
            thumbnail=record["thumbnail"],
            wiki_page=wiki_page,
            category=str(options.get("category") or ""),
            sell_value=int(value_text) if value_text else None,
            clear_value=not value_text,
            media_license=resolve_media_license(
                str(options.get("media_license") or record.get("media_license") or ""),
                name,
                copyright_item_names(),
            ),
        )
        session.conn.commit()
    return _ok(f"Saved notes for {name}.", item=name)


def rename_saved_item(session, options: dict | None = None) -> dict:
    old = " ".join(str((options or {}).get("item") or "").split())
    new = " ".join(str((options or {}).get("name") or "").split())
    if not old or not new:
        return _fail("Enter the item name.")
    try:
        with session._lock:
            saved = rename_item(session.conn, session.db_path, old, new)
            refresh_harvest_sheet(session.conn, session.out_dir)
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Renamed {old} to {saved}.", item=saved)


def _rows_text(count: int) -> str:
    return f"{count} log row" + ("" if count == 1 else "s")


def delete_preview(session, options: dict | None = None) -> dict:
    """Confirmation text that says what deleting an item or Pokémon removes."""
    options = options or {}
    with session._lock:
        if options.get("item"):
            name = " ".join(str(options["item"]).split())
            ids, shared = item_delete_plan(session.conn, name)
            parts = [f"Delete {name}?"]
            if ids:
                parts.append(f"This permanently deletes {_rows_text(len(ids))}.")
            if shared:
                parts.append(f"{_rows_text(len(shared))} with other loot will be kept without {name}.")
            return {"ok": True, "message": " ".join(parts)}
        name = str(options.get("species") or "").strip()
        if not name:
            return _fail("Choose an entry to delete.")
        count = len(pokemon_delete_ids(session.conn, name))
        what = f"its Pokédex details, its notes, and {_rows_text(count)}" if count else "its Pokédex details and notes"
        return {"ok": True, "message": f"Delete {name}? This permanently deletes {what}."}


def delete_saved_item(session, options: dict | None = None) -> dict:
    name = " ".join(str((options or {}).get("item") or "").split())
    if not name:
        return _fail("Choose an item first.")
    with session._lock:
        removed = delete_item(session.conn, session.db_path, name)
        drop_unreferenced_pictures(session.conn, session.db_path.parent / "screenshots")
        refresh_harvest_sheet(session.conn, session.out_dir)
    return _ok(f"Deleted {name}" + (f" and {_rows_text(removed)}." if removed else "."))


def set_item_picture(session, options: dict | None = None) -> dict:
    options = options or {}
    name = " ".join(str(options.get("item") or "").split())
    raw = str(options.get("data") or "")
    filename = str(options.get("filename") or "thumb.png")
    if not name or not raw:
        return _fail("Choose an item picture.")
    suffix = Path(filename).suffix or ".png"
    handle, temp_name = tempfile.mkstemp(suffix=suffix)
    os.close(handle)
    temp_path = Path(temp_name)
    try:
        temp_path.write_bytes(base64.b64decode(raw))
        with session._lock:
            dest = save_thumbnail(session.db_path, name, temp_path)
            record = item_record(session.conn, name)
            save_item_record(
                session.conn,
                name,
                description=record["description"],
                thumbnail=str(dest),
                wiki_page=record["wiki_page"],
                thumbnail_source="user",
                thumbnail_rank=3,
                media_license=record.get("media_license") or "",
            )
            fill_base_thumbnails_from_quality(session.conn, session.db_path)
    except Exception as exc:  # noqa: BLE001
        return _fail(str(exc))
    finally:
        temp_path.unlink(missing_ok=True)
    return _ok(f"Saved thumbnail for {name}.")


def clear_item_picture(session, options: dict | None = None) -> dict:
    name = " ".join(str((options or {}).get("item") or "").split())
    if not name:
        return _fail("Choose an item first.")
    with session._lock:
        record = item_record(session.conn, name)
        thumb = record["thumbnail"]
        save_item_record(
            session.conn,
            name,
            description=record["description"],
            thumbnail="",
            wiki_page=record["wiki_page"],
            thumbnail_source="user",
            thumbnail_rank=3,
        )
        if thumb and is_item_thumbnail(Path(thumb), session.db_path):
            Path(thumb).unlink(missing_ok=True)
        session.conn.commit()
    return _ok(f"Cleared the picture for {name}.")


def add_seller(session, options: dict | None = None) -> dict:
    options = options or {}
    try:
        cost = parse_buy_cost(options.get("cost"))
        with session._lock:
            if options.get("service"):
                saved = add_shop_service(
                    session.conn,
                    str(options.get("item") or ""),
                    str(options.get("store") or ""),
                    cost,
                    f"{str(options.get('item') or '').strip()} is a purchase unlock, not an inventory item.",
                )
                return _ok(f"Saved {saved} as a shop unlock.", item=saved, service=True)
            saved = add_item_shop(session.conn, str(options.get("item") or ""), str(options.get("store") or ""), cost)
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Saved seller for {saved}.", item=saved)


def remove_seller(session, options: dict | None = None) -> dict:
    try:
        with session._lock:
            remove_item_shop(session.conn, str((options or {}).get("item") or ""), str((options or {}).get("store") or ""))
    except ValueError as exc:
        return _fail(str(exc))
    return _ok("Removed that seller.")


def save_skill(session, options: dict | None = None) -> dict:
    options = options or {}
    try:
        with session._lock:
            saved = save_skill_details(
                session.conn,
                str(options.get("skill") or ""),
                str(options.get("category") or ""),
                str(options.get("general_info") or ""),
                str(options.get("name") or options.get("skill") or ""),
            )
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Saved {saved}.", skill=saved)


def delete_saved_skill(session, options: dict | None = None) -> dict:
    skill = str((options or {}).get("skill") or "")
    try:
        with session._lock:
            saved = delete_skill(session.conn, skill)
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Deleted {saved}.")


def _unlock_level(value):
    text = str("" if value is None else value).strip()
    if not text:
        return None
    if not text.isdecimal():
        raise ValueError("Level needs to be a whole number, such as 5, or blank when there is no level requirement.")
    return int(text)


def add_unlock(session, options: dict | None = None) -> dict:
    options = options or {}
    try:
        level = _unlock_level(options.get("level"))
        with session._lock:
            saved = add_skill_unlock(
                session.conn,
                str(options.get("skill") or ""),
                str(options.get("item") or ""),
                level,
                str(options.get("kind") or ""),
                str(options.get("description") or ""),
            )
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Added {saved}.")


def save_unlock(session, options: dict | None = None) -> dict:
    options = options or {}
    try:
        level = _unlock_level(options.get("level"))
        with session._lock:
            saved = save_skill_unlock(
                session.conn,
                str(options.get("skill") or ""),
                str(options.get("old_item") or options.get("item") or ""),
                str(options.get("item") or ""),
                level,
                str(options.get("kind") or ""),
                str(options.get("description") or ""),
            )
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Saved {saved}.")


def delete_unlocks(session, options: dict | None = None) -> dict:
    options = options or {}
    items = [str(item) for item in options.get("items") or []]
    with session._lock:
        count = delete_skill_unlocks(session.conn, str(options.get("skill") or ""), items)
    return _ok(f"Deleted {count} unlock" + ("s." if count != 1 else "."))


def get_pokedex_edit(session, options: dict | None = None) -> dict:
    species = " ".join(str((options or {}).get("species") or "").split())
    with session._lock:
        record = pokedex_record(session.conn, species)
    record["level_up_text"] = moves_text((record.get("moves") or {}).get("level_up") or [], "level_up")
    record["tm_text"] = moves_text((record.get("moves") or {}).get("tm") or [], "tm")
    record["evolution_text"] = evolution_text(record.get("evolution") or [])
    return record


_DEX_NUMBERS = {
    "dex_number": ("Pokédex number", 2000),
    "hp": ("HP", 255),
    "attack": ("Attack", 255),
    "defense": ("Defense", 255),
    "spatk": ("Sp. Atk", 255),
    "spdef": ("Sp. Def", 255),
    "speed": ("Speed", 255),
    "catch_rate": ("Catch rate", 255),
}


def _check_dex_numbers(current: dict, options: dict) -> None:
    def changed(key):
        text = str(options.get(key) if options.get(key) is not None else "").strip()
        return text if text != str(current.get(key) or "").strip() else ""

    for key, (label, top) in _DEX_NUMBERS.items():
        text = changed(key)
        if text and not (text.isdecimal() and int(text) <= top):
            raise ValueError(f"{label} needs to be a whole number up to {top}.")
    for key, label in (("gender_male", "Male gender ratio"), ("gender_female", "Female gender ratio")):
        text = changed(key)
        if not text:
            continue
        try:
            share = float(text.rstrip("%").strip())
        except ValueError:
            share = -1
        if not 0 <= share <= 100:
            raise ValueError(f"{label} needs to be a percentage from 0 to 100.")


def save_pokedex(session, options: dict | None = None) -> dict:
    options = options or {}
    species = str(options.get("species") or "")
    try:
        with session._lock:
            _check_dex_numbers(pokedex_record(session.conn, species), options)
            saved = save_pokedex_record(
                session.conn,
                species,
                {
                    **options,
                    "moves": {
                        "level_up": parse_moves_text(str(options.get("level_up_text") or ""), "level_up"),
                        "tm": parse_moves_text(str(options.get("tm_text") or ""), "tm"),
                    },
                    "evolution": parse_evolution_text(str(options.get("evolution_text") or "")),
                },
            )
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Saved Pokédex details for {saved}.", species=saved)


def save_pokemon_spawn_note(session, options: dict | None = None) -> dict:
    from grabber.pokemon_notes import save_spawn_note

    options = options or {}
    try:
        with session._lock:
            saved = save_spawn_note(
                session.conn,
                str(options.get("species") or ""),
                str(options.get("location") or ""),
                str(options.get("method") or ""),
                str(options.get("note") or ""),
            )
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Saved a local note for {saved}.", species=saved)


def add_pokemon_note(session, options: dict | None = None) -> dict:
    from grabber.pokemon_notes import add_free_note

    options = options or {}
    try:
        with session._lock:
            saved = add_free_note(session.conn, str(options.get("species") or ""), str(options.get("note") or ""))
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Saved a local note for {saved}.", species=saved)


def save_pokemon_note(session, options: dict | None = None) -> dict:
    from grabber.pokemon_notes import save_free_note

    options = options or {}
    try:
        with session._lock:
            saved = save_free_note(session.conn, int(options.get("id") or 0), str(options.get("note") or ""))
    except (TypeError, ValueError) as exc:
        return _fail(str(exc))
    return _ok(f"Saved a local note for {saved}.", species=saved)


def delete_pokemon_note(session, options: dict | None = None) -> dict:
    from grabber.pokemon_notes import delete_free_note, save_spawn_note

    options = options or {}
    try:
        with session._lock:
            if options.get("spawn_key"):
                location, _, method = str(options.get("spawn_key") or "").partition("\t")
                saved = save_spawn_note(
                    session.conn,
                    str(options.get("species") or ""),
                    location,
                    method,
                    "",
                )
            else:
                saved = delete_free_note(session.conn, int(options.get("id") or 0))
    except (TypeError, ValueError) as exc:
        return _fail(str(exc))
    return _ok(f"Deleted a local note for {saved}.", species=saved)


def delete_saved_pokemon(session, options: dict | None = None) -> dict:
    species = str((options or {}).get("species") or "")
    with session._lock:
        delete_pokemon(session.conn, species)
    return _ok(f"Deleted {species}.")


def get_move_edit(session, options: dict | None = None) -> dict:
    name = str((options or {}).get("name") or "")
    with session._lock:
        return move_record(session.conn, name)


_MOVE_NUMBERS = {
    "power": ("Power", 0, ""),
    "accuracy": ("Accuracy", 0, "%"),
    "pp": ("PP", 0, ""),
    "priority": ("Priority", -10, ""),
    "generation": ("Generation", 1, ""),
    "ailment_chance": ("Ailment chance", 0, "%"),
    "effect_chance": ("Effect chance", 0, "%"),
}


def _checked_move(options: dict) -> dict:
    cleaned = dict(options)
    if "name" in options and not str(options.get("name") or "").strip():
        raise ValueError("Enter the move name.")
    if "description" in options and not str(options.get("description") or "").strip():
        raise ValueError("Enter a description. Moves need one to stay in Move Sets.")
    for key, (label, low, suffix) in _MOVE_NUMBERS.items():
        if key not in options:
            continue
        value = options.get(key)
        text = str("" if value is None else value).strip()
        if suffix and text.endswith(suffix):
            text = text[:-1].strip()
        if not text:
            cleaned[key] = None
            continue
        digits = text[1:] if text[:1] in "+-" else text
        if not digits.isdecimal() or int(text) < low or (suffix and int(text) > 100):
            limit = " from 0 to 100" if suffix else ""
            raise ValueError(f"{label} needs to be a whole number{limit}, or blank.")
        cleaned[key] = int(text)
    if "contact" in options and isinstance(options["contact"], str):
        text = options["contact"].strip().casefold()
        if text not in {"", "1", "0", "yes", "no", "true", "false", "contact"}:
            raise ValueError("Contact needs to be yes or no.")
    return cleaned


def save_move(session, options: dict | None = None) -> dict:
    options = options or {}
    identifier = str(options.get("identifier") or options.get("name") or "")
    try:
        with session._lock:
            options = _checked_move(options)
            saved = save_move_record(session.conn, identifier, options)
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Saved {saved}.", identifier=saved)


def restore_pack_move(session, options: dict | None = None) -> dict:
    identifier = str((options or {}).get("identifier") or "")
    try:
        with session._lock:
            apply_pack_move(session.conn, identifier)
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Restored pack values for {identifier}.")


def delete_saved_move(session, options: dict | None = None) -> dict:
    identifier = str((options or {}).get("identifier") or "")
    with session._lock:
        saved = delete_move(session.conn, identifier)
    return _ok(f"Deleted {saved}.")


def get_draft(session, options: dict | None = None) -> dict:
    title = str((options or {}).get("title") or "")
    kind = str((options or {}).get("kind") or "")
    return session.draft_page(title, kind)


def merge_publish_page(session, options: dict | None = None) -> dict:
    if player_mode(session.conn):
        return _fail("Publish wiki changes is available in Editor mode.")
    from grabber.wiki_text import merge_item_page

    key = str((options or {}).get("key") or "")
    title = str((options or {}).get("title") or "")
    choices = (options or {}).get("choices") or {}
    if key not in {"creates", "updates"}:
        return _fail("Merge is available for item pages.")
    if not isinstance(choices, dict):
        return _fail("Choose which item details to keep.")
    try:
        with session._lock:
            from grabber.wiki_cache import cached_item
            from grabber.wiki_text import wiki_item_source

            preview = publish_page_preview(
                session.conn,
                key,
                title,
                session.publish_observations_locked(),
            )
            snapshot = cached_item(session.conn, title)
            current = snapshot["wikitext"] if snapshot and not snapshot.get("missing") else ""
            text = merge_item_page(wiki_item_source(current), preview.get("proposed") or "", choices)
    except Exception as exc:  # noqa: BLE001
        return _fail(str(exc))
    return {"ok": True, "text": text}


def preview_publish_page(session, options: dict | None = None) -> dict:
    if player_mode(session.conn):
        return _fail("Publish wiki changes is available in Editor mode.")
    key = str((options or {}).get("key") or "")
    title = str((options or {}).get("title") or "")
    try:
        with session._lock:
            preview = publish_page_preview(
                session.conn,
                key,
                title,
                session.publish_observations_locked(),
            )
    except Exception as exc:  # noqa: BLE001
        return _fail(str(exc))
    if not preview:
        return _fail("Choose a checked page to view.")
    return {"ok": True, **preview}


def compare_draft(session, options: dict | None = None) -> dict:
    """Return the grabber draft beside the cached wiki page text."""
    from grabber.wiki_cache import cached_item

    draft = get_draft(session, options)
    title = str(draft.get("title") or (options or {}).get("title") or "")
    if not title:
        return {}
    with session._lock:
        snapshot = cached_item(session.conn, title)
    current = ""
    status = "unchecked"
    if snapshot is None:
        current = "Wiki text has not been checked yet. Use Wiki → Update wiki pages."
    elif snapshot.get("missing"):
        status = "missing"
        current = "No current wiki text to show."
    else:
        status = "cached"
        current = snapshot.get("wikitext") or "No current wiki text to show."
    return {
        "kind": draft.get("kind") or "",
        "title": title,
        "proposed": draft.get("text") or "",
        "current": current,
        "status": status,
    }


def open_draft_page(session, options: dict | None = None) -> dict:
    title = str((options or {}).get("title") or "").strip()
    if not title:
        return _fail("Choose a draft first.")
    webbrowser.open("https://pokeforce.fandom.com/wiki/" + title.replace(" ", "_"))
    return _ok(f"Opened the wiki page for {title}.")


def restart_command() -> tuple[list[str], str]:
    import sys

    extra = list(sys.argv[1:])
    if frozen():
        exe = Path(sys.executable).resolve()
        return [str(exe), *extra], str(exe.parent)
    script = Path(sys.argv[0])
    if script.suffix.lower() == ".py" and script.is_file():
        script = script.resolve()
    else:
        script = source_root() / "grabber.py"
    return [sys.executable, str(script), *extra], str(source_root())


def launch_restart(command: list[str], cwd: str) -> None:
    import subprocess
    import sys

    kwargs: dict = {
        "cwd": cwd,
        "close_fds": True,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(command, **kwargs)


def license_labels() -> list[str]:
    return list(MEDIA_LICENSE_LABELS)


def save_item_layout(session, options: dict | None = None) -> dict:
    from grabber.store import set_setting

    options = options or {}
    with session._lock:
        if "category" in options:
            set_setting(session.conn, "item_category_filter", str(options.get("category") or "All categories"))
        if "sort" in options:
            set_setting(session.conn, "item_sort_column", str(options.get("sort") or "item"))
        if "reverse" in options:
            set_setting(session.conn, "item_sort_reverse", "1" if options.get("reverse") else "0")
        if "split" in options:
            try:
                split = int(options.get("split") or 0)
            except (TypeError, ValueError):
                split = 0
            if split >= 240:
                set_setting(session.conn, "item_split", str(split))
        if isinstance(options.get("columns"), dict):
            widths = {}
            for key, value in options["columns"].items():
                try:
                    width = int(value)
                except (TypeError, ValueError):
                    continue
                if width >= 36:
                    widths[str(key)] = width
            set_setting(session.conn, "item_column_widths", json.dumps(widths))
        if isinstance(options.get("fields"), dict):
            heights = {}
            for key, value in options["fields"].items():
                try:
                    height = int(value)
                except (TypeError, ValueError):
                    continue
                if 48 <= height <= 480:
                    heights[str(key)] = height
            set_setting(session.conn, "item_field_heights", json.dumps(heights))
        session.conn.commit()
    return _ok("Saved the Items layout.")


def preview_item_wiki(session, options: dict | None = None) -> dict:
    from grabber.review import clean_description
    from grabber.skills import item_skill_unlocks
    from grabber.wiki_cache import cached_item
    from grabber.wiki_text import (
        item_image_name,
        item_page_text,
        keep_wiki_item_extras,
        publish_item_types,
    )

    name = " ".join(str((options or {}).get("item") or "").split())
    if not name:
        return _fail("Choose an item first.")
    with session._lock:
        record = item_record(session.conn, name)
        found = item_found_record(session.conn, name)
        snapshot = cached_item(session.conn, name)
        current = ""
        if snapshot and snapshot.get("wikitext"):
            current = snapshot["wikitext"]
        item_type, wiki_category = publish_item_types(record["category"], current)
        proposed = item_page_text(
            name,
            clean_description(record["description"]),
            item_type,
            record["sell_value"],
            record["shops"],
            item_image_name(name, record["thumbnail"]),
            wiki_category,
            found.get("found_places") or [],
            found.get("battle_loot") or [],
            item_skill_unlocks(session.conn, name),
        )
        if current:
            proposed = keep_wiki_item_extras(proposed, current)
        elif snapshot and snapshot.get("missing"):
            current = "This page is not on the wiki yet."
        else:
            current = "Wiki text has not been checked yet. Use Wiki → Update wiki pages."
    return {"ok": True, "title": name, "proposed": proposed, "current": current}


def check_item_wiki(session, options: dict | None = None) -> dict:
    from grabber.wiki_cache import cached_item, refresh_item_snapshots

    name = " ".join(str((options or {}).get("item") or "").split())
    if not name:
        return _fail("Choose an item first.")
    if session._wiki_lock.locked():
        return _fail("Another wiki job is still running. Wait for it to finish.")
    with _busy(session, f"Checking the wiki page for {name}..."):
        try:
            with session.wiki_connection() as side:
                refresh_item_snapshots(side, [name])
            with session._lock:
                snapshot = cached_item(session.conn, name)
        except Exception as exc:  # noqa: BLE001
            session.watch_message = str(exc)
            return _fail(str(exc))
    if snapshot is None:
        return _fail(f"Wiki check for {name} did not save a result.")
    if snapshot.get("missing"):
        return _ok(f"{name} is not on the wiki yet.")
    return _ok(f"Checked the wiki page for {name}.")


def check_item_errors(session, options: dict | None = None) -> dict:
    from grabber.review import declined_move_words, item_review_flags, misspelled_item_moves

    name = " ".join(str((options or {}).get("item") or "").split())
    if not name:
        return _fail("Choose an item first.")
    with session._lock:
        record = item_record(session.conn, name)
        declined = declined_move_words(session.conn, "item", name)
        flags = item_review_flags(
            name,
            record.get("description") or "",
            has_thumbnail=bool(record.get("thumbnail")),
            declined_moves=declined,
            check_moves=True,
        )
        issues = misspelled_item_moves(name, record.get("description") or "", declined)
        session._error_checks[("item", name.casefold())] = list(flags)
    if issues:
        message = f"Found {len(issues)} misspelled move" + ("" if len(issues) == 1 else "s") + "."
    elif flags:
        message = "Needs review: " + "; ".join(flags)
    else:
        message = "No errors found."
    return {"ok": True, "message": message, "item": name, "flags": flags, "issues": issues}


def accept_item_move_fix(session, options: dict | None = None) -> dict:
    from grabber.review import apply_item_move_fix, forget_declined_move_fix

    options = options or {}
    owner = " ".join(str(options.get("item") or "").split())
    original = " ".join(str(options.get("word") or "").split())
    replacement = " ".join(str(options.get("replacement") or "").split())
    if not owner or not original:
        return _fail("Choose an item first.")
    if not replacement:
        return _fail("Enter the correct move.")
    if replacement == original:
        return decline_item_move_fix(session, {"item": owner, "word": original})
    try:
        with session._lock:
            record = item_record(session.conn, owner)
            new_name, new_description = apply_item_move_fix(owner, record.get("description") or "", original, replacement)
            saved = owner
            if new_name != owner:
                saved = rename_item(session.conn, session.db_path, owner, new_name)
                record = item_record(session.conn, saved)
                _, new_description = apply_item_move_fix(saved, record.get("description") or "", original, replacement)
            save_item_record(
                session.conn,
                saved,
                description=new_description,
                thumbnail=record["thumbnail"],
                wiki_page=record["wiki_page"],
                category=record["category"],
                sell_value=record["sell_value"],
                shops=record["shops"],
                media_license=record.get("media_license") or "",
            )
            forget_declined_move_fix(session.conn, "item", saved, original)
            session.conn.commit()
    except ValueError as exc:
        return _fail(str(exc))
    checked = check_item_errors(session, {"item": saved})
    checked["message"] = f"Changed {original} to {replacement}."
    checked["item"] = saved
    return checked


def decline_item_move_fix(session, options: dict | None = None) -> dict:
    from grabber.review import decline_move_fix

    owner = " ".join(str((options or {}).get("item") or "").split())
    word = " ".join(str((options or {}).get("word") or "").split())
    if not owner or not word:
        return _fail("Choose a scanned move first.")
    with session._lock:
        decline_move_fix(session.conn, "item", owner, word)
        session.conn.commit()
    checked = check_item_errors(session, {"item": owner})
    checked["message"] = f"Kept {word}."
    return checked


def publish_item(session, options: dict | None = None) -> dict:
    if player_mode(session.conn):
        return _fail("Publish wiki changes is available in Editor mode.")
    name = " ".join(str((options or {}).get("item") or "").split())
    if not name:
        return _fail("Choose an item first.")
    if not saved_username():
        return _fail("Sign in with Wiki login before publishing.")
    from grabber.spoilers import is_spoiler
    from grabber.wiki_cache import cached_item, refresh_item_snapshots
    from grabber.wiki_publish import item_publish_choice

    try:
        with _wiki_busy(session, f"Checking {name} before publish..."):
            with session.wiki_connection() as side:
                bucket, reason = item_publish_choice(side, name, session._index)
                if reason == "wiki text has not been checked yet":
                    refresh_item_snapshots(side, [name])
                    snapshot = cached_item(side, name)
                    if snapshot is None:
                        return _fail(f"Wiki check for {name} did not save a result.")
                    bucket, reason = item_publish_choice(side, name, session._index)
            with session._lock:
                spoiler = is_spoiler(session.conn, "item", name)
    except Exception as exc:  # noqa: BLE001
        return _fail(str(exc))
    chosen = {key: [] for key in PUBLISH_KEYS}
    if bucket in {"creates", "updates"}:
        chosen[bucket] = [name]
    if publish_total(chosen) == 0:
        detail = f"{name} is not ready to publish."
        if reason:
            detail += f" {reason}."
        return _fail(detail)
    if not (options or {}).get("confirm"):
        prompt = f"Publish {name} to the wiki as {saved_username()}?"
        if spoiler and hold_back_spoilers(session.conn):
            prompt = (
                f"{name} is still tagged as a spoiler because it has not been encountered in game. "
                f"Publish {name} to the wiki as {saved_username()} anyway?"
            )
        return {"ok": True, "needs_confirm": True, "message": prompt, "item": name}
    return publish_selected(session, chosen)


def dismiss_loot_notice(session, options: dict | None = None) -> dict:
    from grabber.store import set_setting

    with session._lock:
        set_setting(session.conn, "loot_duration_notice", "1")
    return _ok("Loot popup notice saved.")


def dismiss_tour_notice(session, options: dict | None = None) -> dict:
    from grabber.store import set_setting

    with session._lock:
        set_setting(session.conn, "tour_notice", "1")
    return _ok("Tour message saved.")


def start_shunt(session, options: dict | None = None) -> dict:
    from grabber.shunting import check_shunt_name, start_shunt as begin_shunt

    name = " ".join(str((options or {}).get("species") or "").split())
    try:
        with session._lock:
            if name:
                known, close = check_shunt_name(session.conn, name)
                if known:
                    name = known
                elif not (options or {}).get("force"):
                    hint = f" Did you mean {close}?" if close else ""
                    return {
                        "ok": True,
                        "needs_confirm": True,
                        "suggestion": close,
                        "message": f"{name} is not a known Pokémon name.{hint}",
                    }
            saved = begin_shunt(session.conn, name)
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Started a shunt for {saved}.", species=saved)


def stop_shunt(session, options: dict | None = None) -> dict:
    from grabber.shunting import stop_shunt as end_shunt

    name = " ".join(str((options or {}).get("species") or "").split())
    try:
        with session._lock:
            saved = end_shunt(session.conn, name)
    except ValueError as exc:
        return _fail(str(exc))
    count = int(saved.get("encounters") or 0)
    if saved.get("discarded"):
        return _ok(f"Stopped the {saved['species']} shunt. It had no encounters, so it was not kept.",
                   species=saved["species"], encounters=0)
    return _ok(
        f"Stopped the {saved['species']} shunt at {count} encounter" + ("" if count == 1 else "s") + ".",
        species=saved["species"],
        encounters=count,
    )


def delete_shunt(session, options: dict | None = None) -> dict:
    from grabber.shunting import delete_shunt as remove_shunt

    try:
        shunt_id = int((options or {}).get("id") or 0)
        with session._lock:
            species = remove_shunt(session.conn, shunt_id)
    except (TypeError, ValueError) as exc:
        return _fail(str(exc))
    return _ok(f"Deleted that {species} shunt.", species=species)


def adjust_shunt(session, options: dict | None = None) -> dict:
    from grabber.shunting import adjust_shunt as change_shunt

    options = options or {}
    name = " ".join(str(options.get("species") or "").split())
    try:
        delta = int(options.get("delta") or 0)
    except (TypeError, ValueError):
        return _fail("Adjust needs a whole number.")
    try:
        with session._lock:
            now = change_shunt(session.conn, name, delta)
    except ValueError as exc:
        return _fail(str(exc))
    return _ok(f"Now is {now}.", species=name, now=now)


def note_form_meta(session) -> dict:
    with session._lock:
        kinds = list(KINDS)
        auto = sorted(auto_screenshot_kinds(session.conn))
        pages = [
            str(row["title"])
            for row in session.conn.execute("SELECT title FROM wiki_pages ORDER BY title")
        ] if session._table("wiki_pages") else []
    return {"kinds": kinds, "auto_shots": [{"id": key, "label": label} for key, label in AUTO_SHOTS], "auto_on": auto, "pages": pages[:2000], "licenses": license_labels()}


def open_bot_passwords(session, options: dict | None = None) -> dict:
    webbrowser.open("https://pokeforce.fandom.com/wiki/Special:BotPasswords")
    return _ok("Opened the bot passwords page.")


def save_browse_sort(session, options: dict | None = None) -> dict:
    from grabber.store import set_setting

    options = options or {}
    kind = str(options.get("kind") or "")
    if kind not in {"pokemon", "move"}:
        return _fail("Choose Pokémon or Move Sets.")
    prefix = "pokemon" if kind == "pokemon" else "move"
    fallback = "dex" if kind == "pokemon" else "name"
    with session._lock:
        if "sort" in options:
            set_setting(session.conn, f"{prefix}_sort_column", str(options.get("sort") or fallback))
        if "reverse" in options:
            set_setting(session.conn, f"{prefix}_sort_reverse", "1" if options.get("reverse") else "0")
        session.conn.commit()
    return _ok("Saved the sort.")


def _wiki_current(session, title: str) -> str:
    from grabber.wiki_cache import cached_item

    snapshot = cached_item(session.conn, title)
    if snapshot and snapshot.get("wikitext"):
        return snapshot["wikitext"]
    if snapshot and snapshot.get("missing"):
        return "This page is not on the wiki yet."
    return "Wiki text has not been checked yet. Use Wiki → Update wiki pages."


def preview_pokemon_wiki(session, options: dict | None = None) -> dict:
    from grabber.drafts import find_observations, pokemon_update_text

    name = " ".join(str((options or {}).get("species") or "").split())
    if not name:
        return _fail("Choose a Pokémon first.")
    with session._lock:
        observations = find_observations(session.conn)
        entry = (observations.get("pokemon") or {}).get(name) or {"routes": [], "battle": [], "pokedex": {}}
        current = _wiki_current(session, name)
        proposed = pokemon_update_text(
            "" if current.startswith("This page") or current.startswith("Wiki text") else current,
            name,
            entry.get("routes") or [],
            entry.get("battle") or [],
            entry.get("pokedex") or {},
            session.conn,
        )
    return {"ok": True, "title": name, "proposed": proposed, "current": current}


def preview_move_wiki(session, options: dict | None = None) -> dict:
    from grabber.moves import default_move_wiki_page, move_record
    from grabber.wiki_text import move_page_text

    name = " ".join(str((options or {}).get("move") or "").split())
    if not name:
        return _fail("Choose a move first.")
    with session._lock:
        record = move_record(session.conn, name)
        if not record.get("name"):
            return _fail("Choose a move first.")
        title = record.get("wiki_page") or default_move_wiki_page(session.conn, record["name"])
        if title.casefold() == record["name"].casefold():
            title = default_move_wiki_page(session.conn, record["name"])
        learners = record.get("learners")
        hidden = False
        # Editors see the full wiki text that would be published.
        if player_mode(session.conn) and session._hide_unseen():
            seen = session._encountered("pokemon")
            filtered = {}
            for group, rows in (learners or {}).items():
                if isinstance(rows, list):
                    filtered[group] = [
                        row for row in rows if str(row.get("species") or "").casefold() in seen
                    ]
                    hidden = hidden or len(filtered[group]) != len(rows)
                else:
                    filtered[group] = rows
            learners = filtered
        proposed = move_page_text(record, learners)
        current = _wiki_current(session, title)
        if hidden:
            proposed += "\n\n(Pokémon you have not seen are left out while Hide Spoilers is on.)"
    return {"ok": True, "title": title, "proposed": proposed, "current": current}


def check_catalog_wiki(session, options: dict | None = None) -> dict:
    from grabber.wiki_cache import cached_item, refresh_item_snapshots

    title = " ".join(str((options or {}).get("title") or "").split())
    if not title:
        return _fail("Choose a wiki page first.")
    if session._wiki_lock.locked():
        return _fail("Another wiki job is still running. Wait for it to finish.")
    with _busy(session, f"Checking the wiki page for {title}..."):
        try:
            with session.wiki_connection() as side:
                refresh_item_snapshots(side, [title])
            with session._lock:
                snapshot = cached_item(session.conn, title)
                if session._table("pokedex_info") and session.conn.execute(
                    "SELECT 1 FROM pokedex_info WHERE species = ? COLLATE NOCASE",
                    (title,),
                ).fetchone():
                    from grabber.drafts import pokemon_wiki_observation
                    from grabber.pokedex import pokedex_record

                    record = pokedex_record(session.conn, title)
                    routes = session._pokemon_routes(title)
                    status, reasons = session._pokemon_wiki_compare(
                        title,
                        {"routes": routes},
                        pokemon_wiki_observation(session.conn, title, routes, record),
                    )
                    session._remember_pokemon_wiki(title, status, reasons)
        except Exception as exc:  # noqa: BLE001
            session.watch_message = str(exc)
            return _fail(str(exc))
    if snapshot is None:
        return _fail(f"Wiki check for {title} did not save a result.")
    if snapshot.get("missing"):
        return _ok(f"{title} is not on the wiki yet.")
    return _ok(f"Checked the wiki page for {title}.")


def _store_pokemon_errors(session, species: str) -> tuple[list[str], list[dict]]:
    from grabber.pokedex import pokedex_record, pokemon_dex_number
    from grabber.review import declined_move_words, misspelled_pokemon_moves, pokemon_review_flags

    record = pokedex_record(session.conn, species)
    declined = declined_move_words(session.conn, "pokemon", species)
    flags = pokemon_review_flags(
        species,
        pokemon_dex_number(session.conn, species, record),
        record,
        declined_moves=declined,
        check_moves=True,
        check_spelling=True,
    )
    issues = misspelled_pokemon_moves(record, declined)
    session._error_checks[("pokemon", species.casefold())] = list(flags)
    return flags, issues


def check_pokemon_errors(session, options: dict | None = None) -> dict:
    name = " ".join(str((options or {}).get("species") or "").split())
    if not name:
        return _fail("Choose a Pokémon first.")
    with session._lock:
        flags, issues = _store_pokemon_errors(session, name)
    if issues:
        message = f"Found {len(issues)} misspelled move" + ("" if len(issues) == 1 else "s") + "."
    elif flags:
        message = "Needs review: " + "; ".join(flags)
    else:
        message = "No errors found."
    return {"ok": True, "message": message, "species": name, "flags": flags, "issues": issues}


def check_all_pokemon_wiki(session, options: dict | None = None) -> dict:
    """Compare listed Pokémon with the cached wiki pages. This does not download."""
    checked = 0
    differs = 0
    missing = 0
    with session._lock:
        if not session._table("pokedex_info"):
            return {"ok": True, "message": "No Pokémon are saved yet.", "checked": 0, "differs": 0, "missing": 0}
        hide = session._hide_unseen()
        session._seen_pokemon = session._encountered("pokemon") if hide else set()
        observations = session._pokemon_observations()
        route_map = session._pokemon_route_map()
        try:
            for row in session.conn.execute(
                "SELECT species FROM pokedex_info ORDER BY CAST(dex_number AS INTEGER), species COLLATE NOCASE"
            ):
                species = str(row["species"] or "")
                if hide and not session._pokemon_visible(species):
                    continue
                routes = route_map.get(species.casefold(), [])
                status, reasons = session._pokemon_wiki_compare(species, {"routes": routes}, observations)
                session._remember_pokemon_wiki(species, status, reasons)
                checked += 1
                if status == "differs":
                    differs += 1
                elif status == "missing":
                    missing += 1
        finally:
            session._seen_pokemon = None
    parts = [f"Checked {checked} Pokémon against the cached wiki."]
    if differs:
        parts.append(f"{differs} " + ("differs." if differs == 1 else "differ."))
    if missing:
        parts.append(f"{missing} missing.")
    if not differs and not missing:
        parts.append("No wiki differences found.")
    return {"ok": True, "message": " ".join(parts), "checked": checked, "differs": differs, "missing": missing}


def check_all_pokemon_errors(session, options: dict | None = None) -> dict:
    from grabber.pokemon import pokemon_catalog

    results = []
    with session._lock:
        catalog = [row for row in pokemon_catalog(session.conn) if session._pokemon_visible(row["species"])]
        for row in catalog:
            species = row["species"]
            flags, issues = _store_pokemon_errors(session, species)
            if flags or issues:
                results.append({"species": species, "flags": flags, "issues": issues})
        checked = len(catalog)
    flagged = len(results)
    if flagged:
        message = f"Checked {checked} Pokémon. {flagged} need" + ("s" if flagged == 1 else "") + " review."
    else:
        message = f"Checked {checked} Pokémon. No errors found."
    return {"ok": True, "message": message, "results": results}


def accept_pokemon_move_fix(session, options: dict | None = None) -> dict:
    from grabber.pokedex import pokedex_has_data, pokedex_record, save_pokedex_record
    from grabber.review import apply_pokemon_move_fix, forget_declined_move_fix

    options = options or {}
    owner = " ".join(str(options.get("species") or "").split())
    original = " ".join(str(options.get("word") or "").split())
    replacement = " ".join(str(options.get("replacement") or "").split())
    if not owner or not original:
        return _fail("Choose a Pokémon first.")
    if not replacement:
        return _fail("Enter the correct move.")
    if replacement == original:
        return decline_pokemon_move_fix(session, {"species": owner, "word": original})
    try:
        with session._lock:
            record = pokedex_record(session.conn, owner)
            if not pokedex_has_data(record):
                return _fail("No Pokédex scan is saved for this Pokémon.")
            save_pokedex_record(session.conn, owner, apply_pokemon_move_fix(record, original, replacement))
            forget_declined_move_fix(session.conn, "pokemon", owner, original)
            session.conn.commit()
    except ValueError as exc:
        return _fail(str(exc))
    checked = check_pokemon_errors(session, {"species": owner})
    checked["message"] = f"Changed {original} to {replacement}."
    return checked


def decline_pokemon_move_fix(session, options: dict | None = None) -> dict:
    from grabber.review import decline_move_fix

    owner = " ".join(str((options or {}).get("species") or "").split())
    word = " ".join(str((options or {}).get("word") or "").split())
    if not owner or not word:
        return _fail("Choose a scanned move first.")
    with session._lock:
        decline_move_fix(session.conn, "pokemon", owner, word)
        session.conn.commit()
    checked = check_pokemon_errors(session, {"species": owner})
    checked["message"] = f"Kept {word}."
    return checked


def declined_pokemon_moves(session, options: dict | None = None) -> dict:
    from grabber.review import declined_move_list

    name = " ".join(str((options or {}).get("species") or "").split())
    if not name:
        return _fail("Choose a Pokémon first.")
    with session._lock:
        words = declined_move_list(session.conn, "pokemon", name)
    return {"ok": True, "species": name, "words": words}


def undo_declined_pokemon_move(session, options: dict | None = None) -> dict:
    from grabber.review import forget_declined_move_fix

    owner = " ".join(str((options or {}).get("species") or "").split())
    word = " ".join(str((options or {}).get("word") or "").split())
    if not owner or not word:
        return _fail("Choose a declined move first.")
    with session._lock:
        forget_declined_move_fix(session.conn, "pokemon", owner, word)
        session.conn.commit()
        _store_pokemon_errors(session, owner)
    return declined_pokemon_moves(session, {"species": owner})


def check_move_errors(session, options: dict | None = None) -> dict:
    from grabber.moves import move_record
    from grabber.review import move_review_flags

    name = " ".join(str((options or {}).get("move") or "").split())
    if not name:
        return _fail("Choose a move first.")
    with session._lock:
        record = move_record(session.conn, name)
        if not record.get("name"):
            return _fail("Choose a move first.")
        flags = move_review_flags(record, check_spelling=True)
        session._error_checks[("move", record["identifier"].casefold())] = list(flags)
    message = "Needs review: " + "; ".join(flags) if flags else "No errors found."
    return {"ok": True, "message": message, "move": record["identifier"], "flags": flags}


def check_all_move_errors(session, options: dict | None = None) -> dict:
    from grabber.moves import move_catalog
    from grabber.review import move_review_flags

    results = []
    with session._lock:
        catalog = move_catalog(session.conn)
        if session._hide_unseen():
            learners = session._move_learners()
            seen_pokemon = session._encountered("pokemon")
            seen_moves = session._encountered("move")
            catalog = [
                record for record in catalog
                if session._move_visible(record.get("name") or "", learners, seen_pokemon, seen_moves)
            ]
        for record in catalog:
            flags = move_review_flags(record, check_spelling=True)
            session._error_checks[("move", record["identifier"].casefold())] = list(flags)
            if flags:
                results.append({"name": record.get("name") or record["identifier"], "flags": flags})
        checked = len(catalog)
    flagged = len(results)
    if flagged:
        message = f"Checked {checked} move{'' if checked == 1 else 's'}. {flagged} need" + ("s" if flagged == 1 else "") + " review."
    else:
        message = f"Checked {checked} move{'' if checked == 1 else 's'}. No errors found."
    return {"ok": True, "message": message, "results": results}


def publish_catalog_page(session, options: dict | None = None) -> dict:
    if player_mode(session.conn):
        return _fail("Publish wiki changes is available in Editor mode.")
    options = options or {}
    kind = str(options.get("kind") or "")
    name = " ".join(str(options.get("name") or "").split())
    if kind not in {"pokemon", "move"} or not name:
        return _fail("Choose a page first.")
    if not saved_username():
        return _fail("Sign in with Wiki login before publishing.")
    keys = ("pokemon_updates",) if kind == "pokemon" else ("move_creates", "move_updates")
    try:
        with _wiki_busy(session, "Checking pages ready to publish..."):
            plan = session.publish_plan()
        with session._lock:
            title = name
            if kind == "move":
                from grabber.moves import default_move_wiki_page, move_record

                record = move_record(session.conn, name)
                title = record.get("wiki_page") or default_move_wiki_page(session.conn, record.get("name") or name)
                if title.casefold() == (record.get("name") or name).casefold():
                    title = default_move_wiki_page(session.conn, record.get("name") or name)
    except Exception as exc:  # noqa: BLE001
        return _fail(str(exc))
    chosen = {key: [] for key in PUBLISH_KEYS}
    for key in keys:
        if any(str(item).casefold() == title.casefold() for item in plan.get(key) or []):
            chosen[key] = [title]
    if publish_total(chosen) == 0:
        reason = ""
        for skip in plan.get("skips") or []:
            if str(skip.get("item") or "").casefold() == title.casefold():
                reason = str(skip.get("reason") or "")
                break
        detail = f"{title} is not ready to publish."
        if reason:
            detail += f" {reason}"
        return _fail(detail)
    spoiler = False
    for names in (plan.get("spoilers") or {}).values():
        if any(str(item).casefold() == title.casefold() for item in names):
            spoiler = True
            break
    if not options.get("confirm"):
        prompt = f"Publish {title} to the wiki as {saved_username()}?"
        if spoiler:
            from grabber.spoilers import hold_back_spoilers

            if hold_back_spoilers(session.conn):
                prompt = (
                    f"{title} is still tagged as a spoiler because it has not been encountered in game. "
                    f"Publish {title} to the wiki as {saved_username()} anyway?"
                )
        return {"ok": True, "needs_confirm": True, "message": prompt, "name": title}
    return publish_selected(session, chosen)
