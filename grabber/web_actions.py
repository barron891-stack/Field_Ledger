"""Writable grabber actions for the live web window."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import webbrowser
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from grabber.battles import associate_battles, refresh_battles
from grabber.drafts import draft_catalog
from grabber.export import export_packs, refresh_harvest_sheet
from grabber.hotkey import parse_hotkey
from grabber.items import (
    add_item_shop,
    delete_item,
    fill_base_thumbnails_from_quality,
    is_item_thumbnail,
    item_record,
    keep_item_thumbnails,
    known_locations,
    location_source_before,
    location_visit_ids,
    named_place,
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
    pokemon_catalog,
    reject_settlement_pokemon_rows,
    stamp_tracker_location,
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
    plan_publish,
    publish_plan,
    publish_total,
    resolve_media_license,
)
from grabber.xp_watch import apply_loot_edit
from grabber.items import fill_empty_item_wiki_pages, confirmed_item_catalog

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


@contextmanager
def _busy(session, message: str):
    session.action_busy = True
    session.watch_message = message
    try:
        yield
    finally:
        session.action_busy = False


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
        return {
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
        if status == "confirmed":
            remember_loot_icons_for(session.conn, session.db_path, ids)
            stamp_confirmed_battle_items(session.conn, ids)
            session.conn.commit()
            keep_item_thumbnails(session.conn, session.db_path)
            fill_base_thumbnails_from_quality(session.conn, session.db_path)
            removed = release_pictures(session.conn, session.db_path.parent / "screenshots", ids)
        refresh_harvest_sheet(session.conn, session.out_dir)
    if status == "confirmed":
        return _ok(
            f"Confirmed {len(ids)} row" + ("s" if len(ids) != 1 else "")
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
            for drop in options.get("drops") or []:
                item = str(drop.get("item") or "").strip()
                raw_qty = str(drop.get("quantity") or "").strip()
                if not item and not raw_qty:
                    continue
                if not item or not raw_qty.isdigit() or int(raw_qty) < 1:
                    return _fail("Each loot line needs an item name and a whole number of at least 1.")
                drops.append({"verb": drop.get("verb") or "gathered", "quantity": int(raw_qty), "item": item})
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
            evidence = str(dest)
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
        refresh_harvest_sheet(session.conn, session.out_dir)
    if mode == PLAYER_MODE:
        if view == WIKI_MODE:
            return _ok("Wiki mode can show imported data you have not seen yet.")
        return _ok("Journal mode shows only what you have encountered.")
    return _ok("Editor mode keeps confirm, drafts, and wiki publishing.")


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
    if key not in {"1h", "1d", "3d"}:
        key = "1d"
    with session._lock:
        set_setting(session.conn, "picture_retention", key)
        removed = expire_player_pictures(session.conn, session.db_path.parent / "screenshots", session.db_path)
    label = {"1h": "1 hour", "1d": "1 day", "3d": "3 days"}[key]
    if player_mode(session.conn):
        return _ok(f"Player pictures are kept for {label}. Removed {removed}.")
    return _ok(f"Keep pictures is set to {label}.")


def set_preserve_photos(session, options: dict | None = None) -> dict:
    enabled = bool((options or {}).get("enabled"))
    with session._lock:
        set_setting(session.conn, "preserve_editor_photos", "1" if enabled else "0")
        removed = expire_player_pictures(session.conn, session.db_path.parent / "screenshots", session.db_path)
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
                checked = refresh_item_snapshots(session.conn, titles)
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
    with _busy(session, "Importing from the wiki..."):
        try:
            with session._lock:
                result = import_from_wiki(
                    session.conn,
                    kinds,
                    progress=lambda message: setattr(session, "watch_message", message),
                )
                session._index = title_index(session.conn)
        except Exception as exc:  # noqa: BLE001
            session.watch_message = str(exc)
            return _fail(str(exc))
        saved = result or {}
        message = (
            "Imported wiki data: "
            f"{saved.get('items', 0)} items, "
            f"{saved.get('pokemon', 0)} Pokémon, "
            f"{saved.get('skills', 0)} skills, "
            f"{saved.get('moves', 0)} moves."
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
        with session._lock:
            plan = plan_publish(session.conn, session._index or title_index(session.conn))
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


def publish_selected(session, options: dict | None = None) -> dict:
    if player_mode(session.conn):
        return _fail("Publish wiki changes is available in Editor mode.")
    chosen = {key: list((options or {}).get(key) or []) for key in PUBLISH_KEYS}
    if publish_total(chosen) == 0:
        return _fail("Choose at least one page to publish.")
    hold = (options or {}).get("hold_spoilers")
    if hold is not None:
        with session._lock:
            set_hold_back_spoilers(session.conn, bool(hold))
    with _busy(session, "Publishing wiki changes..."):
        try:
            with session._lock:
                result = publish_plan(session.conn, chosen)
        except Exception as exc:  # noqa: BLE001
            session.watch_message = str(exc)
            return _fail(str(exc))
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
    return _ok(f"Packed {count} confirmed rows into {zip_path}.{extra}", zip_path=str(zip_path))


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
    value_text = str(options.get("sell_value") or "").strip().replace(",", "")
    if value_text and not value_text.isdigit():
        return _fail("Value needs to be a whole number.")
    with session._lock:
        record = item_record(session.conn, name)
        save_item_record(
            session.conn,
            name,
            description=str(options.get("description") or ""),
            thumbnail=record["thumbnail"],
            wiki_page=str(options.get("wiki_page") or record["wiki_page"] or name),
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


def delete_saved_item(session, options: dict | None = None) -> dict:
    name = " ".join(str((options or {}).get("item") or "").split())
    if not name:
        return _fail("Choose an item first.")
    with session._lock:
        delete_item(session.conn, session.db_path, name)
        drop_unreferenced_pictures(session.conn, session.db_path.parent / "screenshots")
    return _ok(f"Deleted {name}.")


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
    cost_text = str(options.get("cost") or "").strip()
    cost = int(cost_text) if cost_text.isdigit() else None
    try:
        with session._lock:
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


def add_unlock(session, options: dict | None = None) -> dict:
    options = options or {}
    raw_level = str(options.get("level") or "").strip()
    level = int(raw_level) if raw_level.isdigit() else None
    try:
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
    raw_level = str(options.get("level") or "").strip()
    level = int(raw_level) if raw_level.isdigit() else None
    try:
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


def save_pokedex(session, options: dict | None = None) -> dict:
    options = options or {}
    species = str(options.get("species") or "")
    try:
        with session._lock:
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


def delete_saved_pokemon(session, options: dict | None = None) -> dict:
    species = str((options or {}).get("species") or "")
    with session._lock:
        delete_pokemon(session.conn, species)
    return _ok(f"Deleted {species}.")


def get_move_edit(session, options: dict | None = None) -> dict:
    name = str((options or {}).get("name") or "")
    with session._lock:
        return move_record(session.conn, name)


def save_move(session, options: dict | None = None) -> dict:
    options = options or {}
    identifier = str(options.get("identifier") or options.get("name") or "")
    try:
        with session._lock:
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
    with session._lock:
        drafts = draft_catalog(session.conn, session._index or title_index(session.conn))
    for row in drafts:
        if row.get("title") == title and (not kind or row.get("kind") == kind):
            return row
    return {}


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


def note_form_meta(session) -> dict:
    with session._lock:
        kinds = list(KINDS)
        auto = sorted(auto_screenshot_kinds(session.conn))
        pages = [
            str(row["title"])
            for row in session.conn.execute("SELECT title FROM wiki_pages ORDER BY title")
        ] if session._table("wiki_pages") else []
    return {"kinds": kinds, "auto_shots": [{"id": key, "label": label} for key, label in AUTO_SHOTS], "auto_on": auto, "pages": pages[:2000], "licenses": license_labels()}
