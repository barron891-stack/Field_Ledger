"""Confirmed harvest items, their locations, and wiki notes."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from grabber.export import _harvest_rows
from grabber.store import delete_events, update_event, utc_now
from grabber.skills import rename_skill_unlock_item
from grabber.wiki_index import canonical_title, title_index

_SAFE_NAME = re.compile(r"[^\w .()-]+", re.UNICODE)
_STORE_ALIASES = {
    "violet silph": "Silph Co Department Store",
    "silph": "Silph Co Department Store",
    "silph co": "Silph Co Department Store",
    "silph co.": "Silph Co Department Store",
    "silph department store": "Silph Co Department Store",
    "silph co department store": "Silph Co Department Store",
    "silph co. department store": "Silph Co Department Store",
    "azalea market": "Azalea Farmers Market",
    "bike shop": "Bike Shop",
    "cherrygrove bike shop": "Bike Shop",
    "cherrygrove local shop": "Bike Shop",
    "boat house": "Cherrygrove Boat House",
    "cherrygrove boat house": "Cherrygrove Boat House",
    "cherrygrove boat house shop": "Cherrygrove Boat House",
}


def thumb_folder(db_path: Path) -> Path:
    folder = db_path.parent / "item_thumbs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def is_item_thumbnail(path: Path, db_path: Path) -> bool:
    """Item icons live apart from harvest screenshots and stay after those pictures are removed."""
    try:
        resolved = os.path.normcase(os.path.abspath(path))
        folder = os.path.normcase(os.path.abspath(thumb_folder(db_path)))
    except OSError:
        return False
    parent = os.path.dirname(resolved)
    return parent == folder or parent.startswith(folder + os.sep)


_GENERIC_PLACES = {"johto", "johto overworld"}


def is_pokemon_center(location: str) -> bool:
    """Pokémon Centers are instanced rooms. They have no spawns and no harvests."""
    place = " ".join(named_place(location).casefold().replace("é", "e").split())
    return place == "pokemon center" or place.endswith(" pokemon center")


def named_place(subject: str, summary: str = "") -> str:
    """Return a named place. A bare Johto map load is not a place."""
    place = (subject or "").strip()
    text = (summary or "").strip()
    if not place:
        if text.startswith("Entered ") or text.startswith("In "):
            place = text.split(" ", 1)[-1]
        elif text.startswith("Client loaded "):
            place = text[len("Client loaded ") :]
    if place.endswith("/Inventory"):
        if text.startswith("Client loaded "):
            place = text[len("Client loaded ") :]
        else:
            place = place[: -len("/Inventory")]
    if place.casefold() in _GENERIC_PLACES:
        return ""
    return place


def latest_map_place(conn) -> str:
    """Return the named place from the latest map load. Johto overworld is blank."""
    row = conn.execute(
        """
        SELECT subject, summary FROM events
        WHERE kind = 'location' AND summary LIKE 'Client loaded %'
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return ""
    return named_place(row["subject"] or "", row["summary"] or "")


def location_source_before(conn, event_id: int) -> tuple[str, int | None]:
    """Return the place and location-row id the player was in before this log row."""
    rows = conn.execute(
        """
        SELECT id, subject, summary FROM events
        WHERE kind = 'location' AND id < ?
        ORDER BY id DESC
        """,
        (event_id,),
    )
    left_interior = False
    for row in rows:
        summary = (row["summary"] or "").strip()
        if summary.startswith("Entered ") or summary.startswith("In "):
            place = named_place(row["subject"] or "", summary)
            if place:
                return place, int(row["id"])
            continue
        if not summary.startswith("Client loaded "):
            continue
        place = named_place(row["subject"] or "", summary)
        if not place:
            left_interior = True
            continue
        if left_interior:
            continue
        return place, int(row["id"])
    return "", None


def location_before(conn, event_id: int) -> str:
    """Return the place the player was in before this log row.

    Entered and In lines count, and so does a named map load such as Union Cave.
    A Johto overworld load means the player left that cave or building, so the
    earlier indoor map is not used. The previous outdoor route stays in use.
    """
    # A later backfill or restart must not undo a failed live HUD check,
    # and must not guess a route for a tracker count the grabber did not watch.
    row = conn.execute(
        "SELECT fields_json FROM events WHERE id = ?",
        (event_id,),
    ).fetchone()
    if row is not None:
        fields = _event_fields(row)
        if fields.get("location_unverified") or fields.get("location_unobserved"):
            return ""
    place, _source = location_source_before(conn, event_id)
    return place


def rewrite_location_event(summary: str, place: str) -> str:
    """Keep the location-row wording and swap in the chosen place."""
    text = (summary or "").strip()
    if text.startswith("In "):
        return f"In {place}"
    if text.startswith("Client loaded "):
        return f"Client loaded {place}"
    return f"Entered {place}"


def location_visit_ids(conn, location_id: int) -> list[int]:
    """Location rows from the same stay as this one, until the next different place."""
    row = conn.execute(
        "SELECT id, subject, summary FROM events WHERE id = ? AND kind = 'location'",
        (location_id,),
    ).fetchone()
    if row is None:
        return []
    old_place = named_place(row["subject"] or "", row["summary"] or "")
    ids = [int(row["id"])]

    def consider(event) -> bool:
        if event["kind"] == "session":
            return False
        if event["kind"] != "location":
            return True
        summary = (event["summary"] or "").strip()
        place = named_place(event["subject"] or "", summary)
        if summary.startswith("Entered ") or summary.startswith("In "):
            if place and old_place and place.casefold() != old_place.casefold():
                return False
            if place and (not old_place or place.casefold() == old_place.casefold()):
                ids.append(int(event["id"]))
            return True
        if not place:
            return True
        if old_place and place.casefold() == old_place.casefold():
            ids.append(int(event["id"]))
            return True
        return False

    for event in conn.execute(
        "SELECT id, kind, subject, summary FROM events WHERE id < ? ORDER BY id DESC",
        (location_id,),
    ):
        if not consider(event):
            break
    for event in conn.execute(
        "SELECT id, kind, subject, summary FROM events WHERE id > ? ORDER BY id",
        (location_id,),
    ):
        if event["kind"] == "location":
            summary = (event["summary"] or "").strip()
            place = named_place(event["subject"] or "", summary)
            if (summary.startswith("Entered ") or summary.startswith("In ")) and place and old_place:
                if place.casefold() != old_place.casefold():
                    break
        if not consider(event):
            break
    return sorted(set(ids))


def known_locations(conn, index: dict[str, str] | None = None) -> list[str]:
    """Places the location editor can offer, from the wiki list and saved rows."""
    from grabber.wiki_index import place_names

    names: list[str] = []
    seen: set[str] = set()
    for title in place_names(index or {}):
        key = title.casefold()
        if key not in seen:
            names.append(title)
            seen.add(key)
    for row in conn.execute("SELECT subject, summary FROM events WHERE kind = 'location'"):
        place = named_place(row["subject"] or "", row["summary"] or "")
        key = place.casefold()
        if place and key not in seen:
            names.append(place)
            seen.add(key)
    names.sort(key=str.casefold)
    return names


def stamp_harvest_location(conn, event_id: int) -> str:
    """Save the previous area onto one XP row and mention it in the summary."""
    row = conn.execute(
        "SELECT id, kind, summary, fields_json FROM events WHERE id = ?",
        (event_id,),
    ).fetchone()
    if row is None or row["kind"] != "xp":
        return ""
    location = location_before(conn, event_id)
    if is_pokemon_center(location):
        location = ""
    try:
        fields = json.loads(row["fields_json"] or "{}")
    except json.JSONDecodeError:
        fields = {}
    if not isinstance(fields, dict):
        fields = {}
    summary = row["summary"] or ""
    cleaned = summary
    saved_place = str(fields.get("location") or "").strip()
    if saved_place:
        cleaned = cleaned.replace(f"Found at {saved_place}.", "").strip()
    cleaned = re.sub(r"\s*Found at (?:(?:Mt|Mr|St)\.|S\.S\.|[^.])*\.", "", cleaned).strip()
    if not location:
        if fields.get("location") or cleaned != summary:
            fields.pop("location", None)
            conn.execute(
                "UPDATE events SET summary = ?, fields_json = ? WHERE id = ?",
                (cleaned, json.dumps(fields, ensure_ascii=False), event_id),
            )
        return ""
    marker = f"Found at {location}."
    updated = f"{cleaned} {marker}".strip()
    changed = fields.get("location") != location or updated != summary
    fields["location"] = location
    if changed:
        conn.execute(
            "UPDATE events SET summary = ?, fields_json = ? WHERE id = ?",
            (updated, json.dumps(fields, ensure_ascii=False), event_id),
        )
    return location


def stamp_latest_harvest(conn) -> None:
    row = conn.execute("SELECT id FROM events WHERE kind = 'xp' ORDER BY id DESC LIMIT 1").fetchone()
    if row is not None:
        stamp_harvest_location(conn, int(row["id"]))
        conn.commit()


def backfill_harvest_locations(conn) -> int:
    """Fill or correct harvest locations from the place the player was in."""
    updated = 0
    for row in conn.execute("SELECT id, fields_json, summary FROM events WHERE kind = 'xp' ORDER BY id"):
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            fields = {}
        location = fields.get("location") if isinstance(fields, dict) else ""
        current = location_before(conn, int(row["id"]))
        if is_pokemon_center(str(current or "")):
            current = ""
        marker = f"Found at {location}." if location else ""
        if location and not is_pokemon_center(str(location)) and location == current and marker in (row["summary"] or ""):
            continue
        if not location and not current and "Found at " not in (row["summary"] or ""):
            continue
        before = location
        stamp_harvest_location(conn, int(row["id"]))
        if before != current or (location and not current):
            updated += 1
    if updated:
        conn.commit()
    return updated


def item_record(conn, item: str) -> dict:
    row = conn.execute(
        """
        SELECT item, description, thumbnail, wiki_page, thumbnail_source, thumbnail_rank, category, sell_value, shops, first_seen_at, media_license
        FROM item_info WHERE item = ? COLLATE NOCASE
        """,
        (item,),
    ).fetchone()
    if row is None:
        return {
            "item": item,
            "description": "",
            "thumbnail": "",
            "wiki_page": "",
            "thumbnail_source": "",
            "thumbnail_rank": 0,
            "category": "",
            "sell_value": None,
            "shops": [],
            "first_seen_at": "",
            "media_license": "",
        }
    return {
        "item": row["item"],
        "description": row["description"] or "",
        "thumbnail": row["thumbnail"] or "",
        "wiki_page": row["wiki_page"] or "",
        "thumbnail_source": row["thumbnail_source"] or "",
        "thumbnail_rank": int(row["thumbnail_rank"] or 0),
        "category": row["category"] or "",
        "sell_value": None if row["sell_value"] is None else int(row["sell_value"]),
        "shops": parse_shops(row["shops"]),
        "first_seen_at": row["first_seen_at"] or "",
        "media_license": row["media_license"] or "",
    }


def save_item_record(
    conn,
    item: str,
    *,
    description: str,
    thumbnail: str,
    wiki_page: str,
    thumbnail_source: str | None = None,
    thumbnail_rank: int | None = None,
    category: str | None = None,
    sell_value: int | None = None,
    clear_value: bool = False,
    shops: list[dict] | None = None,
    media_license: str | None = None,
) -> None:
    current = item_record(conn, item)
    source = current["thumbnail_source"] if thumbnail_source is None else thumbnail_source
    rank = current["thumbnail_rank"] if thumbnail_rank is None else thumbnail_rank
    saved_category = current["category"] if category is None else category.strip()
    saved_license = current["media_license"] if media_license is None else media_license.strip()
    if clear_value:
        saved_value = None
    elif sell_value is None:
        saved_value = current["sell_value"]
    else:
        saved_value = int(sell_value)
    saved_shops = current["shops"] if shops is None else parse_shops(shops)
    wiki_page = (wiki_page or "").strip()
    if wiki_page and wiki_page.casefold() != item.strip().casefold():
        wiki_page = matched_item_wiki_page(conn, item)  # An item's wiki page is always its name.
    conn.execute(
        """
        INSERT INTO item_info (
            item, description, thumbnail, wiki_page, thumbnail_source, thumbnail_rank, category, sell_value, shops, media_license
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(item) DO UPDATE SET
            description = excluded.description,
            thumbnail = excluded.thumbnail,
            wiki_page = excluded.wiki_page,
            thumbnail_source = excluded.thumbnail_source,
            thumbnail_rank = excluded.thumbnail_rank,
            category = excluded.category,
            sell_value = excluded.sell_value,
            shops = excluded.shops,
            media_license = excluded.media_license
        """,
        (
            item,
            description.strip(),
            thumbnail or None,
            wiki_page.strip(),
            source or None,
            int(rank or 0),
            saved_category,
            saved_value,
            json.dumps(saved_shops, ensure_ascii=False),
            saved_license,
        ),
    )
    if shops is not None:
        from grabber.store import connection_state

        connection_state(conn).pop("wiki_store_names", None)
    conn.commit()


def save_thumbnail(db_path: Path, item: str, source: Path) -> Path:
    """Copy a chosen picture into the item thumbnail folder."""
    from PIL import Image

    folder = thumb_folder(db_path)
    safe = _SAFE_NAME.sub("", item).strip() or "item"
    dest = folder / f"{safe}.png"
    with Image.open(source) as image:
        image.convert("RGBA").save(dest)
    return dest


def save_thumbnail_image(db_path: Path, item: str, image) -> Path:
    """Save a cropped loot sprite as the item thumbnail."""
    folder = thumb_folder(db_path)
    safe = _SAFE_NAME.sub("", item).strip() or "item"
    dest = folder / f"{safe}.png"
    image.convert("RGBA").save(dest)
    return dest


def thumbnail_dest(db_path: Path, item: str) -> Path:
    safe = _SAFE_NAME.sub("", item).strip() or "item"
    return thumb_folder(db_path) / f"{safe}.png"


_QUALITY_SUFFIX = re.compile(r"\s+\S+\s+quality$", re.IGNORECASE)
_QUALITY_RANK = {"silver": 0, "bronze": 1, "gold": 2}


def quality_base_item(item: str) -> str:
    """Return the base item behind a bronze, silver, or other quality name."""
    name = " ".join((item or "").split())
    match = _QUALITY_SUFFIX.search(name)
    if not match:
        return name
    return name[: match.start()].strip() or name


def _quality_thumb_rank(item: str) -> int:
    folded = item.casefold()
    for label, rank in _QUALITY_RANK.items():
        if folded.endswith(f" {label} quality"):
            return rank
    return 3


def _item_has_thumbnail(record: dict, db_path: Path) -> bool:
    thumbnail = record.get("thumbnail") or ""
    if thumbnail and Path(thumbnail).is_file():
        return True
    return thumbnail_dest(db_path, record.get("item") or "").is_file()


def fill_base_thumbnails_from_quality(conn, db_path: Path) -> int:
    """Copy a quality thumbnail onto the base item when the base has none."""
    rows = conn.execute(
        "SELECT item, thumbnail, thumbnail_source, thumbnail_rank, media_license FROM item_info"
    ).fetchall()
    chosen: dict[str, dict] = {}
    for row in rows:
        item = str(row["item"] or "").strip()
        base = quality_base_item(item)
        if not item or base.casefold() == item.casefold():
            continue
        source = Path(row["thumbnail"] or "")
        if not source.is_file():
            source = thumbnail_dest(db_path, item)
        if not source.is_file():
            continue
        current = chosen.get(base.casefold())
        rank = _quality_thumb_rank(item)
        if current is None or rank < current["rank"]:
            chosen[base.casefold()] = {
                "base": base,
                "source": source,
                "rank": rank,
                "thumbnail_source": row["thumbnail_source"] or "scan",
                "thumbnail_rank": int(row["thumbnail_rank"] or 2),
                "media_license": row["media_license"] or "",
            }
    filled = 0
    for entry in chosen.values():
        base = entry["base"]
        record = item_record(conn, base)
        record["item"] = record["item"] or base
        if _item_has_thumbnail(record, db_path):
            if not (record.get("thumbnail") and Path(record["thumbnail"]).is_file()):
                dest = thumbnail_dest(db_path, base)
                if dest.is_file() and record.get("item"):
                    save_item_record(
                        conn,
                        record["item"],
                        description=record["description"],
                        thumbnail=str(dest),
                        wiki_page=record["wiki_page"] or matched_item_wiki_page(conn, base),
                        thumbnail_source=record["thumbnail_source"] or entry["thumbnail_source"],
                        thumbnail_rank=record["thumbnail_rank"] or entry["thumbnail_rank"],
                    )
                    filled += 1
            continue
        dest = save_thumbnail(db_path, base, entry["source"])
        save_item_record(
            conn,
            record["item"] or base,
            description=record["description"],
            thumbnail=str(dest),
            wiki_page=record["wiki_page"] or matched_item_wiki_page(conn, base),
            thumbnail_source=entry["thumbnail_source"],
            thumbnail_rank=entry["thumbnail_rank"],
            media_license=record["media_license"] or entry["media_license"] or None,
        )
        filled += 1
    if filled:
        conn.commit()
    return filled


def _same_saved_path(saved: str, dest: Path) -> bool:
    """Windows can spell the same thumbnail path with a different drive-letter case."""
    if not saved:
        return False
    try:
        return os.path.normcase(os.path.abspath(saved)) == os.path.normcase(os.path.abspath(dest))
    except OSError:
        return saved == str(dest)


def keep_item_thumbnails(conn, db_path: Path) -> int:
    """Copy saved item icons into item_thumbs and restore a missing path when the file is still there."""
    kept = 0
    folder = thumb_folder(db_path)
    present = set()
    try:
        present = {entry.name.casefold() for entry in folder.iterdir() if entry.is_file()}
    except OSError:
        present = set()
    rows = conn.execute(
        "SELECT item, description, thumbnail, wiki_page, thumbnail_source, thumbnail_rank FROM item_info"
    ).fetchall()
    for row in rows:
        item = row["item"]
        thumbnail = row["thumbnail"] or ""
        safe = _SAFE_NAME.sub("", item).strip() or "item"
        dest = folder / f"{safe}.png"
        dest_name = dest.name.casefold()
        if dest_name in present and _same_saved_path(thumbnail, dest):
            continue
        source_path = Path(thumbnail) if thumbnail else None
        if source_path is not None and source_path.is_file():
            try:
                same = source_path.resolve() == dest.resolve()
            except OSError:
                same = False
            if not same:
                save_thumbnail(db_path, item, source_path)
                save_item_record(
                    conn,
                    item,
                    description=row["description"] or "",
                    thumbnail=str(dest),
                    wiki_page=row["wiki_page"] or "",
                    thumbnail_source=row["thumbnail_source"],
                    thumbnail_rank=int(row["thumbnail_rank"] or 0),
                )
                kept += 1
            elif not _same_saved_path(thumbnail, dest):
                save_item_record(
                    conn,
                    item,
                    description=row["description"] or "",
                    thumbnail=str(dest),
                    wiki_page=row["wiki_page"] or "",
                    thumbnail_source=row["thumbnail_source"],
                    thumbnail_rank=int(row["thumbnail_rank"] or 0),
                )
                kept += 1
            continue
        if dest_name in present:
            save_item_record(
                conn,
                item,
                description=row["description"] or "",
                thumbnail=str(dest),
                wiki_page=row["wiki_page"] or "",
                thumbnail_source=row["thumbnail_source"] or "loot",
                thumbnail_rank=int(row["thumbnail_rank"] or 1),
            )
            kept += 1
    return kept


def _drops_from_fields(fields: dict) -> list[dict]:
    drops = fields.get("drops") or []
    if drops:
        return [drop for drop in drops if drop.get("item")]
    item = fields.get("item")
    if item:
        return [{"item": item, "quantity": fields.get("quantity") or 1}]
    return []


def _can_take_loot_thumbnail(record: dict) -> bool:
    """Use the first loot sprite only when the item still has no thumbnail."""
    source = record.get("thumbnail_source") or ""
    thumbnail = record.get("thumbnail") or ""
    has_file = bool(thumbnail and Path(thumbnail).is_file())
    if source == "user" or has_file:
        return False
    return True


def remember_scanned_item(
    conn,
    db_path: Path,
    item: str,
    description: str,
    icon,
    category: str = "",
    value: int | None = None,
    store: str = "",
    buy_cost: int | None = None,
    shop_picture: bool = False,
) -> str:
    """Save a bank, inventory, or shop scan onto the Items tab."""
    name = _known_item_name(conn, item)
    record = item_record(conn, name)
    existing = record["description"].strip()
    incoming = description.strip()
    text = incoming if (not existing or "\ufffd" in existing) else existing
    saved_category = record["category"].strip() or category.strip()
    saved_value = record["sell_value"] if record["sell_value"] is not None else value
    thumbnail = record["thumbnail"] or ""
    source = record["thumbnail_source"] or ""
    rank = int(record["thumbnail_rank"] or 0)
    has_file = bool(thumbnail and Path(thumbnail).is_file())
    shops = list(record["shops"])
    if store.strip() and (not shop_picture or isinstance(buy_cost, int)):
        shops = merge_shop(shops, resolve_store_name(conn, store), buy_cost)
    replace_picture = icon is not None and not (source == "user" and has_file)
    if shop_picture:
        replace_picture = icon is not None and not has_file
    if replace_picture:
        dest = save_thumbnail_image(db_path, name, icon)
        thumbnail = str(dest)
        source = "scan"
        rank = 2
    wiki_page = record["wiki_page"] or matched_item_wiki_page(conn, name)
    save_item_record(
        conn,
        name,
        description=text,
        thumbnail=thumbnail,
        wiki_page=wiki_page,
        thumbnail_source=source,
        thumbnail_rank=rank,
        category=saved_category,
        sell_value=saved_value,
        clear_value=saved_value is None,
        shops=shops,
    )
    mark_item_seen(conn, name)
    conn.commit()
    return name


def matched_item_wiki_page(conn, item: str, index: dict[str, str] | None = None) -> str:
    """Return the wiki title that matches this item name."""
    name = (item or "").strip()
    if not name:
        return ""
    pages = index if index is not None else title_index(conn)
    return canonical_title(name, pages or {})


def assign_item_wiki_pages(conn, index: dict[str, str] | None = None) -> int:
    """Point each Items-tab item at the wiki page with the same name."""
    pages = index if index is not None else title_index(conn)
    changed = 0
    names = [row["item"] for row in confirmed_item_catalog(conn, pages)]
    seen = {name.casefold() for name in names}
    for row in conn.execute("SELECT item FROM item_info"):
        item = row["item"]
        if item.casefold() not in seen:
            names.append(item)
            seen.add(item.casefold())
    for item in names:
        wanted = matched_item_wiki_page(conn, item, pages)
        record = item_record(conn, item)
        if (record["wiki_page"] or "").strip() == wanted:
            continue
        save_item_record(
            conn,
            record["item"] or item,
            description=record["description"],
            thumbnail=record["thumbnail"],
            wiki_page=wanted,
            thumbnail_source=record["thumbnail_source"],
            thumbnail_rank=record["thumbnail_rank"],
            category=record["category"],
            sell_value=record["sell_value"],
            clear_value=record["sell_value"] is None,
            shops=record["shops"],
            media_license=record["media_license"],
        )
        changed += 1
    if changed:
        conn.commit()
    return changed


def fill_empty_item_wiki_pages(conn, index: dict[str, str] | None = None) -> int:
    """Point each Items-tab item at its same-name wiki page."""
    pages = index if index is not None else title_index(conn)
    changed = 0
    for row in confirmed_item_catalog(conn, pages):
        item = row["item"]
        record = item_record(conn, item)
        saved = (record["wiki_page"] or "").strip()
        wanted = matched_item_wiki_page(conn, item, pages)
        if saved == wanted:
            continue
        save_item_record(
            conn,
            record["item"] or item,
            description=record["description"],
            thumbnail=record["thumbnail"],
            wiki_page=wanted,
            thumbnail_source=record["thumbnail_source"],
            thumbnail_rank=record["thumbnail_rank"],
            category=record["category"],
            sell_value=record["sell_value"],
            clear_value=record["sell_value"] is None,
            shops=record["shops"],
            media_license=record["media_license"],
        )
        changed += 1
    if changed:
        conn.commit()
    return changed


def mark_item_seen(conn, item: str, seen_at: str | None = None) -> None:
    """Remember when this item first appeared from the user's own play."""
    name = (item or "").strip()
    if not name:
        return
    from grabber.spoilers import mark_encountered

    mark_encountered(conn, "item", name, seen_at)
    row = conn.execute(
        "SELECT item, first_seen_at, wiki_page FROM item_info WHERE item = ? COLLATE NOCASE",
        (name,),
    ).fetchone()
    stamp = (seen_at or utc_now()).strip()
    wiki_page = matched_item_wiki_page(conn, name)
    if row is None:
        conn.execute(
            "INSERT INTO item_info (item, first_seen_at, wiki_page) VALUES (?, ?, ?)",
            (name, stamp, wiki_page),
        )
        return
    if not (row["wiki_page"] or "").strip() and wiki_page:
        conn.execute(
            "UPDATE item_info SET wiki_page = ? WHERE item = ?",
            (wiki_page, row["item"]),
        )
    if row["first_seen_at"]:
        return
    conn.execute(
        "UPDATE item_info SET first_seen_at = ? WHERE item = ?",
        (stamp, row["item"]),
    )


def stamp_harvest_items(conn, event_id: int) -> None:
    """Stamp items that just appeared on the Items tab from a harvest."""
    row = conn.execute(
        "SELECT kind, created_at, fields_json FROM events WHERE id = ?",
        (event_id,),
    ).fetchone()
    if row is None or row["kind"] != "xp":
        return
    try:
        fields = json.loads(row["fields_json"] or "{}")
    except json.JSONDecodeError:
        return
    if not isinstance(fields, dict):
        return
    for drop in _drops_from_fields(fields):
        mark_item_seen(conn, str(drop.get("item") or ""), row["created_at"])


def stamp_confirmed_battle_items(conn, event_ids: list[int]) -> None:
    """Stamp battle loot when confirmation first puts it on the Items tab."""
    for event_id in event_ids:
        row = conn.execute(
            "SELECT kind, status, fields_json FROM events WHERE id = ?",
            (event_id,),
        ).fetchone()
        if row is None or row["kind"] != "battle":
            continue
        from grabber.store import player_mode

        allowed = {"raw", "confirmed"} if player_mode(conn) else {"confirmed"}
        if row["status"] not in allowed:
            continue
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            continue
        if not isinstance(fields, dict):
            continue
        item = str(fields.get("item") or "").strip()
        if item:
            mark_item_seen(conn, item)


def keep_first_seen(conn, item: str, *seen_at: str) -> None:
    """Keep the earliest first-seen time after a rename or merge."""
    parsed = [value for value in (_parse_seen(text) for text in seen_at) if value is not None]
    if not parsed:
        return
    earliest = min(parsed).isoformat()
    row = conn.execute(
        "SELECT item FROM item_info WHERE item = ? COLLATE NOCASE",
        (item,),
    ).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO item_info (item, first_seen_at, wiki_page) VALUES (?, ?, ?)",
            (item, earliest, matched_item_wiki_page(conn, item)),
        )
        return
    conn.execute(
        "UPDATE item_info SET first_seen_at = ? WHERE item = ?",
        (earliest, row["item"]),
    )


def parse_shops(value) -> list[dict]:
    """Read the saved store list for one item."""
    if isinstance(value, list):
        raw = value
    else:
        try:
            raw = json.loads(value or "[]")
        except (TypeError, json.JSONDecodeError):
            raw = []
    shops = []
    if not isinstance(raw, list):
        return shops
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        store = str(entry.get("store") or "").strip()
        if not store:
            continue
        cost = entry.get("cost")
        shops.append({"store": store, "cost": int(cost) if isinstance(cost, int) else None})
    return shops


def parse_buy_cost(value) -> int | None:
    """Read a typed shop price such as 250000 or 250,000."""
    text = str(value or "").strip().replace(",", "").replace("¥", "").replace("₱", "").replace("$", "")
    if not text:
        return None
    if not text.isdigit():
        raise ValueError("Buy cost needs to be a whole number.")
    return int(text)


def ensure_shop_services_table(conn) -> None:
    """Shop unlocks that are paid for but never sit in an inventory slot."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS shop_services (
            store TEXT NOT NULL,
            offer TEXT NOT NULL,
            cost INTEGER,
            note TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (store, offer)
        )
        """
    )
    conn.commit()


def shop_services(conn) -> list[dict]:
    """Saved shop unlocks, such as the Cherrygrove boat purchase."""
    ensure_shop_services_table(conn)
    rows = conn.execute(
        "SELECT store, offer, cost, note FROM shop_services ORDER BY store COLLATE NOCASE, offer COLLATE NOCASE"
    ).fetchall()
    return [
        {
            "store": row["store"],
            "offer": row["offer"],
            "cost": row["cost"] if isinstance(row["cost"], int) else None,
            "note": row["note"] or "",
        }
        for row in rows
    ]


def add_shop_service(conn, offer: str, store: str, cost: int | None, note: str = "") -> str:
    """Save a shop unlock that is not an inventory item."""
    name = " ".join((offer or "").split())
    if not name:
        raise ValueError("Enter the unlock or purchase name.")
    seller = resolve_store_name(conn, store)
    if not seller:
        raise ValueError("Enter the seller or shop name.")
    ensure_shop_services_table(conn)
    saved_note = " ".join((note or "").split())
    conn.execute(
        """
        INSERT INTO shop_services (store, offer, cost, note)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(store, offer) DO UPDATE SET
            cost = excluded.cost,
            note = CASE WHEN excluded.note != '' THEN excluded.note ELSE shop_services.note END
        """,
        (seller, name, cost, saved_note),
    )
    conn.commit()
    return name


def add_item_shop(conn, item: str, store: str, cost: int | None) -> str:
    """Save a seller and price for an item, including NPC sellers with no shop window."""
    name = _known_item_name(conn, (item or "").strip())
    if not name:
        raise ValueError("Enter the item name.")
    seller = resolve_store_name(conn, store)
    if not seller:
        raise ValueError("Enter the seller or shop name.")
    record = item_record(conn, name)
    save_item_record(
        conn,
        name,
        description=record["description"],
        thumbnail=record["thumbnail"],
        wiki_page=record["wiki_page"],
        thumbnail_source=record["thumbnail_source"],
        thumbnail_rank=record["thumbnail_rank"],
        category=record["category"],
        sell_value=record["sell_value"],
        clear_value=record["sell_value"] is None,
        shops=merge_shop(record["shops"], seller, cost),
    )
    mark_item_seen(conn, name)
    conn.commit()
    return name


def remove_item_shop(conn, item: str, store: str) -> None:
    """Remove one seller from an item."""
    name = (item or "").strip()
    seller = (store or "").strip()
    if not name or not seller:
        raise ValueError("Choose the item and seller to remove.")
    record = item_record(conn, name)
    shops = [entry for entry in record["shops"] if entry["store"].casefold() != seller.casefold()]
    if len(shops) == len(record["shops"]):
        raise ValueError(f"{name} is not saved as sold by {seller}.")
    save_item_record(
        conn,
        name,
        description=record["description"],
        thumbnail=record["thumbnail"],
        wiki_page=record["wiki_page"],
        thumbnail_source=record["thumbnail_source"],
        thumbnail_rank=record["thumbnail_rank"],
        category=record["category"],
        sell_value=record["sell_value"],
        clear_value=record["sell_value"] is None,
        shops=shops,
    )
    conn.commit()


def merge_shop(shops: list[dict], store: str, cost: int | None) -> list[dict]:
    """Add a store, or update the buy cost already saved for that store."""
    name = store.strip()
    if not name:
        return parse_shops(shops)
    merged = []
    found = False
    for entry in parse_shops(shops):
        if entry["store"].casefold() == name.casefold():
            saved_cost = cost if cost is not None else entry.get("cost")
            merged.append({"store": entry["store"], "cost": saved_cost})
            found = True
        else:
            merged.append(entry)
    if not found:
        merged.append({"store": name, "cost": cost})
    return merged


def shared_buy_cost(shops: list[dict]) -> int | None:
    """Return the buy cost when every saved store sells the item for the same price."""
    costs = [entry.get("cost") for entry in parse_shops(shops) if isinstance(entry.get("cost"), int)]
    if costs and len(set(costs)) == 1:
        return costs[0]
    return None


def buy_cost_label(shops: list[dict]) -> str:
    """Show one buy cost, or 'varies' when stores sell the item for different prices."""
    costs = [entry.get("cost") for entry in parse_shops(shops) if isinstance(entry.get("cost"), int)]
    if not costs:
        return ""
    unique = sorted(set(costs))
    if len(unique) == 1:
        return str(unique[0])
    return "varies"


def shops_text(shops: list[dict]) -> str:
    """Show each store and the buy cost recorded there."""
    lines = []
    for entry in parse_shops(shops):
        cost = entry.get("cost")
        if isinstance(cost, int):
            lines.append(f"{entry['store']} — {cost}")
        else:
            lines.append(entry["store"])
    return "\n".join(lines)


def shops_summary(shops: list[dict]) -> str:
    """Show each store and its buy cost on one line."""
    parts = []
    for entry in parse_shops(shops):
        cost = entry.get("cost")
        if isinstance(cost, int):
            parts.append(f"{entry['store']} ({cost})")
        else:
            parts.append(entry["store"])
    return "; ".join(parts)


def resolve_store_name(conn, title: str) -> str:
    """Match an on-screen shop title to the wiki store name when one is known."""
    cleaned = " ".join((title or "").split()).strip(" .")
    if not cleaned:
        return ""
    key = cleaned.casefold()
    if key in _STORE_ALIASES:
        return _STORE_ALIASES[key]
    stores = _wiki_store_names(conn)
    for store in stores:
        if store.casefold() == key:
            return store
    for store in stores:
        folded = store.casefold()
        if len(key) >= 8 and (key in folded or folded in key):
            return store
    if "silph" in key:
        return "Silph Co Department Store"
    if "violet market" in key:
        return "Violet Market"
    if "azalea" in key and "market" in key:
        return "Azalea Farmers Market"
    if key in {"cherrygrove", "cherrygrove mart", "cherrygrove poke mart", "cherrygrove pokemart", "cherrygrove poké mart"}:
        return "Cherrygrove Mart"
    return usable_store_name(cleaned)


def usable_store_name(title: str) -> str:
    """Keep a newly scanned shop title when it looks like a store name."""
    cleaned = " ".join((title or "").split()).strip(" .")
    if len(cleaned) < 3 or len(cleaned) > 60:
        return ""
    if not any(ch.isalpha() for ch in cleaned):
        return ""
    if cleaned.casefold() in {"shop", "store", "mart", "market", "buy", "sell", "inventory"}:
        return ""
    return cleaned


def clean_shop_stores(conn) -> int:
    """Keep wiki store names, and keep a newly scanned shop title when it looks usable."""
    changed = 0
    rows = conn.execute("SELECT item, shops FROM item_info").fetchall()
    for row in rows:
        item = row["item"]
        raw = row["shops"]
        shops = parse_shops(raw)
        cleaned: list[dict] = []
        dropped_cost = None
        for entry in shops:
            store = resolve_store_name(conn, entry.get("store") or "")
            cost = entry.get("cost") if isinstance(entry.get("cost"), int) else None
            if not store:
                if dropped_cost is None:
                    dropped_cost = cost
                continue
            cleaned = merge_shop(cleaned, store, cost)
        if not cleaned and dropped_cost is not None and _market_item(item):
            cleaned = [{"store": "Azalea Farmers Market", "cost": dropped_cost}]
        if cleaned != shops:
            record = item_record(conn, item)
            save_item_record(
                conn,
                item,
                description=record["description"],
                thumbnail=record["thumbnail"],
                wiki_page=record["wiki_page"],
                thumbnail_source=record["thumbnail_source"],
                thumbnail_rank=record["thumbnail_rank"],
                category=record["category"],
                sell_value=record["sell_value"],
                clear_value=record["sell_value"] is None,
                shops=cleaned,
            )
            changed += 1
    return changed


def _market_item(item: str) -> bool:
    folded = (item or "").casefold()
    return folded.endswith(" seed") or folded.endswith(" apricorn")


def _wiki_store_names(conn) -> list[str]:
    from grabber.store import connection_state

    state = connection_state(conn)
    cached = state.get("wiki_store_names")
    if isinstance(cached, list):
        return cached
    names = []
    try:
        rows = conn.execute("SELECT title FROM wiki_pages")
    except Exception:
        return names
    for row in rows:
        title = str(row[0] if not isinstance(row, dict) else row["title"])
        if title.endswith("/Inventory"):
            names.append(title[: -len("/Inventory")])
        elif title in {"Goldenrod Department Store", "Poké Mart"}:
            names.append(title)
    try:
        for row in conn.execute("SELECT shops FROM item_info"):
            for shop in parse_shops(row["shops"]):
                store = shop.get("store") or ""
                if store and store not in names:
                    names.append(store)
        for service in shop_services(conn):
            store = service.get("store") or ""
            if store and store not in names:
                names.append(store)
    except Exception:
        pass
    state["wiki_store_names"] = names
    return names


def _known_item_name(conn, item: str) -> str:
    row = conn.execute("SELECT item FROM item_info WHERE item = ? COLLATE NOCASE", (item,)).fetchone()
    if row is not None:
        return row["item"]
    return item


def offer_loot_thumbnail(conn, db_path: Path, item: str, image) -> bool:
    """Save the first loot sprite when the item has no thumbnail yet."""
    record = item_record(conn, item)
    if not _can_take_loot_thumbnail(record):
        return False
    dest = save_thumbnail_image(db_path, item, image)
    save_item_record(
        conn,
        record["item"] or item,
        description=record["description"],
        thumbnail=str(dest),
        wiki_page=record["wiki_page"],
        thumbnail_source="loot",
        thumbnail_rank=1,
    )
    return True


def remember_loot_icons_from_shot(conn, db_path: Path, drops: list[dict], shot: Path) -> int:
    """Crop item sprites from one loot picture and fill missing thumbnails."""
    from grabber.loot_icon import crop_current_loot_icon, crop_loot_icons

    if not drops or not shot.is_file():
        return 0
    try:
        icons = crop_loot_icons(shot)
        current = crop_current_loot_icon(shot)
    except OSError:
        return 0
    if len(drops) == 1:
        if current is None:
            return 0
        pairs = [(drops[0], current)]
    elif len(icons) >= len(drops):
        pairs = list(zip(drops, icons[-len(drops) :]))
    else:
        return 0
    filled = 0
    for drop, icon in pairs:
        if offer_loot_thumbnail(conn, db_path, drop["item"], icon):
            filled += 1
    return filled


def remember_loot_icons(conn, db_path: Path, event_id: int) -> int:
    """Crop item sprites from one harvest loot picture and fill missing thumbnails."""
    row = conn.execute(
        "SELECT kind, fields_json FROM events WHERE id = ?",
        (event_id,),
    ).fetchone()
    if row is None or row["kind"] != "xp":
        return 0
    try:
        fields = json.loads(row["fields_json"] or "{}")
    except json.JSONDecodeError:
        return 0
    if not isinstance(fields, dict):
        return 0
    shot = fields.get("loot_screenshot")
    drops = _drops_from_fields(fields)
    if not shot or not drops:
        return 0
    if fields.get("loot_icons_checked"):
        return 0
    if not any(_can_take_loot_thumbnail(item_record(conn, drop["item"])) for drop in drops):
        return 0
    shot_path = Path(shot)
    if not shot_path.is_file():
        return 0
    filled = remember_loot_icons_from_shot(conn, db_path, drops, shot_path)
    fields["loot_icons_checked"] = True
    conn.execute(
        "UPDATE events SET fields_json = ? WHERE id = ?",
        (json.dumps(fields, ensure_ascii=False), event_id),
    )
    return filled


def remember_loot_icons_for(conn, db_path: Path, event_ids: list[int]) -> int:
    filled = 0
    for event_id in event_ids:
        filled += remember_loot_icons(conn, db_path, event_id)
    return filled


def backfill_loot_thumbnails(conn, db_path: Path) -> int:
    """Fill missing item thumbnails from loot pictures that are still saved."""
    ready: dict[str, bool] = {}

    def needs_icon(item: str) -> bool:
        key = item.casefold()
        if not key:
            return False
        cached = ready.get(key)
        if cached is None:
            cached = _can_take_loot_thumbnail(item_record(conn, item))
            ready[key] = cached
        return cached

    rows = conn.execute(
        """
        SELECT id, fields_json FROM events
        WHERE kind = 'xp'
        ORDER BY id
        """
    ).fetchall()
    filled = 0
    for row in rows:
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            continue
        if not isinstance(fields, dict) or not fields.get("loot_screenshot") or fields.get("loot_icons_checked"):
            continue
        drops = _drops_from_fields(fields)
        if not drops or not any(needs_icon(str(drop.get("item") or "")) for drop in drops):
            continue
        added = remember_loot_icons(conn, db_path, int(row["id"]))
        if added:
            for drop in drops:
                ready.pop(str(drop.get("item") or "").casefold(), None)
        filled += added
    return filled


def confirmed_item_catalog(conn, index: dict[str, str] | None = None, only: set[str] | None = None) -> list[dict]:
    """One summary per item from raw and confirmed XP harvests.

    Pass casefolded names in `only` to skip the per-item details for the rest.
    """
    from grabber.review import declined_move_words, item_review_flags
    from grabber.wiki_cache import item_wiki_compare

    grouped: dict[str, dict] = {}
    from grabber.battles import battle_item_rows

    for harvest in _harvest_rows(conn, statuses=("raw", "confirmed")):
        location = _harvest_location(conn, harvest["event_id"])
        skill = harvest["skill"]
        for drop in harvest["drops"]:
            item = drop["item"]
            key = item.casefold()
            entry = grouped.get(key)
            if entry is None:
                record = item_record(conn, item)
                wiki_page = record["wiki_page"] or canonical_title(item, index or {})
                entry = {
                    "item": item,
                    "skill": skill,
                    "wiki_page": wiki_page,
                    "description": record["description"],
                    "thumbnail": record["thumbnail"],
                    "harvests": [],
                    "locations": [],
                }
                grouped[key] = entry
            entry["harvests"].append(
                {
                    "event_id": harvest["event_id"],
                    "xp": harvest["xp"],
                    "quantity": drop.get("quantity"),
                    "skill": skill,
                    "location": location,
                    "harvested_at": harvest["harvested_at"],
                    "summary": harvest["summary"],
                }
            )
            if location and location not in entry["locations"]:
                entry["locations"].append(location)
    for drop in battle_item_rows(conn):
        item = drop["item"]
        if not item:
            continue
        key = item.casefold()
        entry = grouped.get(key)
        location = drop["location"]
        if entry is None:
            record = item_record(conn, item)
            entry = {
                "item": item,
                "skill": "Battle",
                "wiki_page": record["wiki_page"] or canonical_title(item, index or {}),
                "description": record["description"],
                "thumbnail": record["thumbnail"],
                "harvests": [],
                "locations": [],
            }
            grouped[key] = entry
        entry["harvests"].append(
            {
                "event_id": drop["event_id"],
                "xp": None,
                "quantity": drop.get("quantity") if isinstance(drop.get("quantity"), int) else 1,
                "skill": "Battle",
                "location": location,
                "harvested_at": drop["found_at"],
                "summary": drop["summary"],
            }
        )
        if location and location not in entry["locations"]:
            entry["locations"].append(location)
        entry.setdefault("battle_loot", []).append({
            "species": drop.get("species") or "",
            "method": drop.get("method") or "",
            "location": location,
        })
    for row in conn.execute("SELECT item, description, thumbnail, wiki_page, shops FROM item_info"):
        item = row["item"]
        key = item.casefold()
        if key in grouped:
            continue
        thumbnail = row["thumbnail"] or ""
        description = row["description"] or ""
        shops = parse_shops(row["shops"])
        if not description.strip() and not (thumbnail and Path(thumbnail).is_file()) and not shops:
            continue
        grouped[key] = {
            "item": item,
            "skill": "Scan",
            "wiki_page": row["wiki_page"] or canonical_title(item, index or {}),
            "description": description,
            "thumbnail": thumbnail,
            "harvests": [],
            "locations": [],
        }
    from grabber.starter import starter_item_locations

    starter_names = {name.casefold() for name in starter_item_locations(conn)}
    for item, locations in starter_item_locations(conn).items():
        key = item.casefold()
        entry = grouped.get(key)
        if entry is None:
            record = item_record(conn, item)
            entry = {
                "item": record["item"] or item,
                "skill": "Starter",
                "wiki_page": record["wiki_page"] or canonical_title(item, index or {}),
                "description": record["description"],
                "thumbnail": record["thumbnail"],
                "harvests": [],
                "locations": [],
            }
            grouped[key] = entry
        for location in locations:
            if location and location not in entry["locations"]:
                entry["locations"].append(location)
    catalog = []
    for key, entry in grouped.items():
        if only is not None and key not in only:
            continue
        xp_values = [row["xp"] for row in entry["harvests"] if isinstance(row["xp"], int)]
        entry["harvest_count"] = len(entry["harvests"])
        entry["total_xp"] = sum(xp_values) if xp_values else 0
        entry["average_xp"] = round(sum(xp_values) / len(xp_values), 2) if xp_values else ""
        entry["average_xp_hour"] = average_xp_per_hour(entry["harvests"])
        record = item_record(conn, entry["item"])
        entry["category"] = record["category"]
        entry["sell_value"] = record["sell_value"]
        entry["shops"] = record["shops"]
        entry["buy_cost"] = buy_cost_label(record["shops"])
        entry["has_thumbnail"] = bool(entry["thumbnail"] and Path(entry["thumbnail"]).is_file())
        entry["has_description"] = bool(entry["description"].strip())
        entry["battle_loot"] = _unique_loot(entry.get("battle_loot") or [])
        battle_places = {row.get("location") for row in entry["battle_loot"] if row.get("location")}
        found = []
        for harvest in entry["harvests"]:
            if harvest.get("skill") == "Battle":
                continue
            place = harvest.get("location") or ""
            if place and place not in found:
                found.append(place)
        for place in entry["locations"]:
            if place and place not in found and place not in battle_places:
                found.append(place)
        entry["found_places"] = found
        entry["first_seen_at"] = _item_first_seen(conn, entry, record, starter_names)
        entry["is_new"] = _item_is_new(entry["first_seen_at"])

        entry["review_flags"] = item_review_flags(
            entry["item"],
            entry["description"],
            has_thumbnail=entry["has_thumbnail"],
            declined_moves=declined_move_words(conn, "item", entry["item"]),
        )
        entry["needs_review"] = bool(entry["review_flags"])
        entry["wiki_status"], entry["wiki_diff"] = item_wiki_compare(
            conn,
            entry["item"],
            entry["description"],
            entry["sell_value"],
            entry["shops"],
            entry["found_places"],
            entry["battle_loot"],
        )
        catalog.append(entry)
    catalog.sort(key=lambda row: row["item"].casefold())
    return catalog


def _unique_loot(rows: list[dict]) -> list[dict]:
    seen = set()
    unique = []
    for row in rows:
        key = (
            (row.get("species") or "").casefold(),
            (row.get("method") or "").casefold(),
            (row.get("location") or "").casefold(),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return unique


NEW_ITEM_HOURS = 6
FARM_SESSION_GAP = timedelta(minutes=15)


def average_xp_per_hour(harvests: list[dict]) -> float | str:
    """Average XP per hour from harvest stretches. A gap over 15 minutes starts a new stretch."""
    timed: list[tuple[datetime, int]] = []
    for harvest in harvests:
        if not isinstance(harvest.get("xp"), int):
            continue
        parsed = _parse_seen(str(harvest.get("harvested_at") or ""))
        if parsed is None:
            continue
        timed.append((parsed, harvest["xp"]))
    if len(timed) < 2:
        return ""
    timed.sort(key=lambda row: row[0])
    active_seconds = 0.0
    counted_xp = 0
    start = timed[0][0]
    last = timed[0][0]
    session_xp = timed[0][1]
    session_count = 1
    for when, amount in timed[1:]:
        if when - last > FARM_SESSION_GAP:
            if session_count >= 2:
                active_seconds += (last - start).total_seconds()
                counted_xp += session_xp
            start = when
            session_xp = 0
            session_count = 0
        last = when
        session_xp += amount
        session_count += 1
    if session_count >= 2:
        active_seconds += (last - start).total_seconds()
        counted_xp += session_xp
    if active_seconds <= 0 or counted_xp <= 0:
        return ""
    return round(counted_xp / (active_seconds / 3600), 1)


def _parse_seen(value: str) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _item_first_seen(conn, entry: dict, record: dict, starter_names: set[str]) -> str:
    """First time this item showed up from the user's play. Starter samples are not new."""
    if str(entry.get("item") or "").casefold() in starter_names:
        return ""
    stamped = _parse_seen(str(record.get("first_seen_at") or ""))
    if stamped is not None:
        return stamped.isoformat()
    times = []
    for harvest in entry.get("harvests") or []:
        parsed = _parse_seen(str(harvest.get("harvested_at") or ""))
        if parsed is not None:
            times.append(parsed)
    if not times:
        return ""
    return min(times).isoformat()


def _item_is_new(first_seen_at: str, now: datetime | None = None) -> bool:
    parsed = _parse_seen(first_seen_at)
    if parsed is None:
        return False
    current = now or datetime.now(timezone.utc)
    return current - parsed <= timedelta(hours=NEW_ITEM_HOURS)


# Skills whose output is made at a workstation the player picks.
CRAFTING_SKILLS = {
    "alchemy",
    "carpentry",
    "catering",
    "cooking",
    "deco crafting",
    "disassembly",
    "handicraft",
    "pokeball smithing",
    "smelting",
    "smithing",
    "synthesis",
}


def is_crafting_row(subject: str, fields: dict) -> bool:
    """True when this XP row's skill is a crafting skill.

    Decided per row, so the same item gathered or looted elsewhere keeps its place.
    """
    for value in (fields.get("skill"), subject):
        skill = " ".join(str(value or "").split()).casefold().replace("é", "e").replace("poke ball", "pokeball")
        if skill:
            return skill in CRAFTING_SKILLS or skill.endswith(("smithing", "crafting"))
    return False


def without_crafting_place(row: dict) -> str:
    """Log text for the Items page, without the place a crafted item was made."""
    return re.sub(r"\s*Found at (?:(?:Mt|Mr|St)\.|S\.S\.|[^.])*\.", "", row["summary"] or "").strip() if row.get("crafted") else row["summary"]


def _harvest_location(conn, event_id: int) -> str:
    row = conn.execute("SELECT kind, subject, fields_json FROM events WHERE id = ?", (event_id,)).fetchone()
    if row is not None:
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            fields = {}
        if row["kind"] == "xp" and isinstance(fields, dict) and is_crafting_row(row["subject"], fields):
            return ""
        if isinstance(fields, dict) and fields.get("location"):
            return str(fields["location"])
    return location_before(conn, event_id)


def _event_fields(row) -> dict:
    try:
        fields = json.loads(row["fields_json"] or "{}")
    except json.JSONDecodeError:
        fields = {}
    return fields if isinstance(fields, dict) else {}


def _item_name_matches(value, item: str) -> bool:
    return str(value or "").strip().casefold() == item.strip().casefold()


def _row_has_item(row, item: str) -> bool:
    fields = _event_fields(row)
    if _item_name_matches(fields.get("item"), item):
        return True
    for drop in fields.get("drops") or []:
        if isinstance(drop, dict) and _item_name_matches(drop.get("item"), item):
            return True
    return False


def item_log_entries(conn, item: str) -> list[dict]:
    """Harvest and battle rows that recorded this item."""
    name = item.strip()
    if not name:
        return []
    needle = f"%{name}%"
    entries = []
    for row in conn.execute(
        """
        SELECT id, status, kind, subject, summary, fields_json, created_at
        FROM events
        WHERE kind IN ('xp', 'battle')
          AND (
            summary LIKE ? COLLATE NOCASE
            OR fields_json LIKE ? COLLATE NOCASE
            OR subject LIKE ? COLLATE NOCASE
          )
        ORDER BY id
        """,
        (needle, needle, needle),
    ):
        if not _row_has_item(row, name):
            continue
        crafted = row["kind"] == "xp" and is_crafting_row(row["subject"], _event_fields(row))
        entries.append(
            {
                "event_id": int(row["id"]),
                "status": row["status"],
                "kind": row["kind"],
                "subject": row["subject"],
                "summary": row["summary"],
                "created_at": row["created_at"],
                "crafted": crafted,
            }
        )
    return entries


def item_found_record(conn, item: str, *, entries: list[dict] | None = None) -> dict:
    """Harvest places, battle loot, and harvest XP for one item."""
    name = item.strip()
    places: list[str] = []
    battle_loot: list[dict] = []
    harvests: list[dict] = []
    if not name:
        return {"found_places": places, "battle_loot": battle_loot, "harvests": harvests}
    if entries is None:
        entries = item_log_entries(conn, name)
    for entry in entries:
        if entry["status"] == "rejected":
            continue
        row = conn.execute(
            "SELECT id, kind, subject, summary, fields_json, created_at FROM events WHERE id = ?",
            (entry["event_id"],),
        ).fetchone()
        if row is None:
            continue
        fields = _event_fields(row)
        crafted = row["kind"] == "xp" and is_crafting_row(row["subject"], fields)
        location = "" if crafted else (str(fields.get("location") or "").strip() or _harvest_location(conn, int(row["id"])))
        if row["kind"] == "battle":
            battle_loot.append(
                {
                    "species": str(fields.get("species") or row["subject"] or ""),
                    "method": str(fields.get("method") or ""),
                    "location": location,
                }
            )
            continue
        if location and location not in places:
            places.append(location)
        quantity = None
        for drop in fields.get("drops") or []:
            if isinstance(drop, dict) and _item_name_matches(drop.get("item"), name):
                quantity = drop.get("quantity")
                break
        harvests.append(
            {
                "event_id": int(row["id"]),
                "xp": fields.get("amount", fields.get("xp")),
                "quantity": quantity,
                "location": location,
                "crafted": crafted,
                "harvested_at": row["created_at"] or "",
            }
        )
    from grabber.starter import starter_item_locations

    for saved, locations in starter_item_locations(conn).items():
        if saved.casefold() != name.casefold():
            continue
        for location in locations:
            if location and location not in places:
                places.append(location)
    unique_loot = []
    seen_loot = set()
    for row in battle_loot:
        key = (
            str(row.get("species") or "").casefold(),
            str(row.get("method") or "").casefold(),
            str(row.get("location") or "").casefold(),
        )
        if key in seen_loot:
            continue
        seen_loot.add(key)
        unique_loot.append(row)
    battle_places = {row.get("location") for row in unique_loot if row.get("location")}
    found = [place for place in places if place and place not in battle_places]
    return {"found_places": found, "battle_loot": unique_loot, "harvests": harvests}


def _replace_item_name(text: str, old: str, new: str) -> str:
    if not text or not old:
        return text
    return re.sub(rf"(?<!\w){re.escape(old)}(?!\w)", new, text, flags=re.IGNORECASE)


def _rename_event_item(conn, row, old: str, new: str) -> None:
    from grabber.xp_watch import _loot_record

    fields = _event_fields(row)
    summary = row["summary"] or ""
    changed = False
    drops = []
    for drop in fields.get("drops") or []:
        if not isinstance(drop, dict):
            continue
        updated = dict(drop)
        if _item_name_matches(updated.get("item"), old):
            updated["item"] = new
            changed = True
        drops.append(updated)
    if drops:
        fields["drops"] = drops
        if changed and all(drop.get("item") and drop.get("verb") and isinstance(drop.get("quantity"), int) for drop in drops):
            fields.update(_loot_record(drops))
        elif changed and fields.get("loot"):
            fields["loot"] = _replace_item_name(str(fields["loot"]), old, new)
    if _item_name_matches(fields.get("item"), old):
        fields["item"] = new
        changed = True
    elif changed and isinstance(fields.get("item"), str):
        fields["item"] = _replace_item_name(fields["item"], old, new)
    rewritten = _replace_item_name(summary, old, new)
    if rewritten != summary:
        summary = rewritten
        changed = True
    if changed:
        if row["kind"] == "battle":
            fields["item_renamed"] = True
        update_event(conn, int(row["id"]), subject=row["subject"], summary=summary, fields=fields)


def _saved_item_name(conn, item: str) -> str:
    row = conn.execute("SELECT item FROM item_info WHERE item = ? COLLATE NOCASE", (item,)).fetchone()
    return row["item"] if row is not None else ""


def _move_item_thumbnail(db_path: Path, old: str, new: str, thumbnail: str) -> str:
    source = Path(thumbnail) if thumbnail else thumbnail_dest(db_path, old)
    dest = thumbnail_dest(db_path, new)
    if source.is_file():
        if source.resolve() != dest.resolve() and not dest.is_file():
            dest.write_bytes(source.read_bytes())
        if is_item_thumbnail(source, db_path) and source.resolve() != dest.resolve():
            source.unlink(missing_ok=True)
    if dest.is_file():
        return str(dest)
    return thumbnail if thumbnail and Path(thumbnail).is_file() else ""


def rename_item(conn, db_path: Path, old: str, new: str) -> str:
    """Rename an item, and merge it when the new name is already saved."""
    from grabber.spoilers import item_seen_in_game, mark_encountered, rename_encountered

    seen = item_seen_in_game(conn, old)
    saved = _rename_item(conn, db_path, old, new)
    if saved != old.strip():
        rename_encountered(conn, "item", old, saved)
        # A merge can keep the other item's picture source, so keep visibility explicitly.
        if seen and not item_seen_in_game(conn, saved):
            mark_encountered(conn, "item", saved)
        conn.commit()
    return saved


def _rename_item(conn, db_path: Path, old: str, new: str) -> str:
    old_name = old.strip()
    new_name = " ".join(new.split())
    if not old_name or not new_name:
        raise ValueError("Enter the item name.")
    if old_name == new_name:
        return old_name
    for row in conn.execute(
        "SELECT id, kind, subject, summary, fields_json FROM events WHERE kind IN ('xp', 'battle')"
    ):
        if _row_has_item(row, old_name):
            _rename_event_item(conn, row, old_name, new_name)
    old_saved = _saved_item_name(conn, old_name)
    new_saved = _saved_item_name(conn, new_name)
    old_record = item_record(conn, old_saved or old_name)
    if new_saved and new_saved.casefold() != old_name.casefold():
        kept = item_record(conn, new_saved)
        shops = list(kept["shops"])
        for shop in old_record["shops"]:
            shops = merge_shop(shops, shop.get("store") or "", shop.get("cost"))
        thumbnail = kept["thumbnail"]
        source = kept["thumbnail_source"]
        rank = kept["thumbnail_rank"]
        if not (thumbnail and Path(thumbnail).is_file()) and old_record["thumbnail"]:
            thumbnail = _move_item_thumbnail(db_path, old_name, new_saved, old_record["thumbnail"])
            source = old_record["thumbnail_source"]
            rank = old_record["thumbnail_rank"]
        elif old_record["thumbnail"]:
            old_thumb = Path(old_record["thumbnail"])
            if is_item_thumbnail(old_thumb, db_path) and old_thumb.is_file():
                kept_thumb = Path(thumbnail) if thumbnail else None
                if kept_thumb is None or old_thumb.resolve() != kept_thumb.resolve():
                    old_thumb.unlink(missing_ok=True)
        save_item_record(
            conn,
            new_saved,
            description=kept["description"] or old_record["description"],
            thumbnail=thumbnail,
            wiki_page=kept["wiki_page"] or old_record["wiki_page"],
            thumbnail_source=source,
            thumbnail_rank=rank,
            category=kept["category"] or old_record["category"],
            sell_value=kept["sell_value"] if kept["sell_value"] is not None else old_record["sell_value"],
            clear_value=kept["sell_value"] is None and old_record["sell_value"] is None,
            shops=shops,
            media_license=kept["media_license"] or old_record["media_license"],
        )
        keep_first_seen(conn, new_saved, kept["first_seen_at"], old_record["first_seen_at"])
        if old_saved:
            conn.execute("DELETE FROM item_info WHERE item = ?", (old_saved,))
        rename_skill_unlock_item(conn, old_name, new_saved)
        conn.commit()
        return new_saved
    thumbnail = _move_item_thumbnail(db_path, old_name, new_name, old_record["thumbnail"])
    wiki_page = matched_item_wiki_page(conn, new_name) if old_record["wiki_page"] else ""
    if old_saved:
        conn.execute("DELETE FROM item_info WHERE item = ?", (old_saved,))
    if old_saved or old_record["description"] or thumbnail or old_record["shops"]:
        save_item_record(
            conn,
            new_name,
            description=old_record["description"],
            thumbnail=thumbnail,
            wiki_page=wiki_page,
            thumbnail_source=old_record["thumbnail_source"],
            thumbnail_rank=old_record["thumbnail_rank"],
            category=old_record["category"],
            sell_value=old_record["sell_value"],
            clear_value=old_record["sell_value"] is None,
            shops=old_record["shops"],
            media_license=old_record["media_license"],
        )
        keep_first_seen(conn, new_name, old_record["first_seen_at"])
        rename_skill_unlock_item(conn, old_name, new_name)
        conn.commit()
    else:
        rename_skill_unlock_item(conn, old_name, new_name)
        conn.commit()
    return new_name


def item_delete_plan(conn, item: str) -> tuple[list[int], list[tuple]]:
    """Rows to delete, and shared harvest rows that keep their other drops."""
    ids: list[int] = []
    shared: list[tuple] = []
    for entry in item_log_entries(conn, item):
        event_id = int(entry["event_id"])
        if entry["kind"] == "xp":
            row = conn.execute(
                "SELECT id, subject, summary, fields_json FROM events WHERE id = ?", (event_id,)
            ).fetchone()
            fields = _event_fields(row)
            drops = [drop for drop in fields.get("drops") or [] if isinstance(drop, dict)]
            kept = [drop for drop in drops if drop.get("item") and not _item_name_matches(drop.get("item"), item)]
            if kept:
                shared.append((row, fields, drops, kept))
                continue
        ids.append(event_id)
    return ids, shared


def _strip_item_from_row(conn, row, fields: dict, drops: list[dict], kept: list[dict]) -> None:
    from grabber.xp_watch import _drop_sentence, apply_loot_edit

    def clean(drop: dict) -> dict:
        return {**drop, "verb": drop.get("verb") or fields.get("verb") or "gathered", "quantity": drop.get("quantity") or 1}

    old_drops = [clean(drop) for drop in drops if drop.get("item")]
    new_drops = [clean(drop) for drop in kept]
    summary = row["summary"] or ""
    old_loot = str(fields.get("loot") or "")
    new_loot = " ".join(_drop_sentence(drop) for drop in new_drops)
    if old_loot and old_loot in summary and all(str(drop["item"]) in old_loot for drop in old_drops):
        # Swap in place so the remaining loot stays ahead of the location.
        summary = summary.replace(old_loot, new_loot, 1)
    fields = {**fields, "drops": old_drops}
    updated, summary = apply_loot_edit(
        fields, summary, new_drops, fields.get("amount"), fields.get("level"), str(fields.get("note") or "")
    )
    update_event(conn, int(row["id"]), subject=row["subject"], summary=summary, fields=updated)


def delete_item(conn, db_path: Path, item: str) -> int:
    """Remove an item. Rows only about it are deleted; shared harvest rows keep their other drops."""
    name = item.strip()
    if not name:
        raise ValueError("Choose an item to delete.")
    ids, shared = item_delete_plan(conn, name)
    for row, fields, drops, kept in shared:
        _strip_item_from_row(conn, row, fields, drops, kept)
    if ids:
        delete_events(conn, ids)
    record = item_record(conn, name)
    saved = _saved_item_name(conn, name)
    if saved:
        conn.execute("DELETE FROM item_info WHERE item = ?", (saved,))
    conn.commit()
    thumbs = []
    if record["thumbnail"]:
        thumbs.append(Path(record["thumbnail"]))
    thumbs.append(thumbnail_dest(db_path, name))
    seen = set()
    for thumb in thumbs:
        try:
            resolved = thumb.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        if thumb.is_file() and is_item_thumbnail(thumb, db_path):
            thumb.unlink(missing_ok=True)
    return len(ids)
