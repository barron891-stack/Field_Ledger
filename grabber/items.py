"""Confirmed harvest items, their locations, and wiki notes."""

from __future__ import annotations

import json
import re
from pathlib import Path

from grabber.export import _harvest_rows
from grabber.store import delete_events, update_event
from grabber.wiki_index import canonical_title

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
}


def thumb_folder(db_path: Path) -> Path:
    folder = db_path.parent / "item_thumbs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def is_item_thumbnail(path: Path, db_path: Path) -> bool:
    """Item icons live apart from harvest screenshots and stay after those pictures are removed."""
    try:
        resolved = path.resolve()
        folder = thumb_folder(db_path).resolve()
    except OSError:
        return False
    return resolved.parent == folder or folder in resolved.parents


_GENERIC_PLACES = {"johto", "johto overworld"}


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


def location_before(conn, event_id: int) -> str:
    """Return the place the player was in before this log row.

    Entered and In lines count, and so does a named map load such as Union Cave.
    A Johto overworld load means the player left that cave or building, so the
    earlier indoor map is not used. The previous outdoor route stays in use.
    """
    rows = conn.execute(
        """
        SELECT subject, summary FROM events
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
                return place
            continue
        if not summary.startswith("Client loaded "):
            continue
        place = named_place(row["subject"] or "", summary)
        if not place:
            left_interior = True
            continue
        if left_interior:
            continue
        return place
    return ""


def stamp_harvest_location(conn, event_id: int) -> str:
    """Save the previous area onto one XP row and mention it in the summary."""
    row = conn.execute(
        "SELECT id, kind, summary, fields_json FROM events WHERE id = ?",
        (event_id,),
    ).fetchone()
    if row is None or row["kind"] != "xp":
        return ""
    location = location_before(conn, event_id)
    try:
        fields = json.loads(row["fields_json"] or "{}")
    except json.JSONDecodeError:
        fields = {}
    if not isinstance(fields, dict):
        fields = {}
    summary = row["summary"] or ""
    cleaned = re.sub(r"\s*Found at [^.]*\.", "", summary).strip()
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
        marker = f"Found at {location}." if location else ""
        if location and location == current and marker in (row["summary"] or ""):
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
        SELECT item, description, thumbnail, wiki_page, thumbnail_source, thumbnail_rank, category, sell_value, shops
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
) -> None:
    current = item_record(conn, item)
    source = current["thumbnail_source"] if thumbnail_source is None else thumbnail_source
    rank = current["thumbnail_rank"] if thumbnail_rank is None else thumbnail_rank
    saved_category = current["category"] if category is None else category.strip()
    if clear_value:
        saved_value = None
    elif sell_value is None:
        saved_value = current["sell_value"]
    else:
        saved_value = int(sell_value)
    saved_shops = current["shops"] if shops is None else parse_shops(shops)
    conn.execute(
        """
        INSERT INTO item_info (
            item, description, thumbnail, wiki_page, thumbnail_source, thumbnail_rank, category, sell_value, shops
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(item) DO UPDATE SET
            description = excluded.description,
            thumbnail = excluded.thumbnail,
            wiki_page = excluded.wiki_page,
            thumbnail_source = excluded.thumbnail_source,
            thumbnail_rank = excluded.thumbnail_rank,
            category = excluded.category,
            sell_value = excluded.sell_value,
            shops = excluded.shops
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
        ),
    )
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


def keep_item_thumbnails(conn, db_path: Path) -> int:
    """Copy saved item icons into item_thumbs and restore a missing path when the file is still there."""
    kept = 0
    rows = conn.execute(
        "SELECT item, description, thumbnail, wiki_page, thumbnail_source, thumbnail_rank FROM item_info"
    ).fetchall()
    for row in rows:
        item = row["item"]
        thumbnail = row["thumbnail"] or ""
        dest = thumbnail_dest(db_path, item)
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
            elif thumbnail != str(dest):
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
        if dest.is_file():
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
    if store.strip():
        shops = merge_shop(shops, resolve_store_name(conn, store), buy_cost)
    replace_picture = icon is not None and not (source == "user" and has_file)
    if shop_picture:
        replace_picture = icon is not None and not has_file
    if replace_picture:
        dest = save_thumbnail_image(db_path, name, icon)
        thumbnail = str(dest)
        source = "scan"
        rank = 2
    wiki_page = record["wiki_page"]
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
    return name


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
    if "cherrygrove" in key:
        return "Cherrygrove Mart"
    return ""


def clean_shop_stores(conn) -> int:
    """Drop shop titles that are not a known store, and keep the wiki store name."""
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
    if not any(_can_take_loot_thumbnail(item_record(conn, drop["item"])) for drop in drops):
        return 0
    return remember_loot_icons_from_shot(conn, db_path, drops, Path(shot))


def remember_loot_icons_for(conn, db_path: Path, event_ids: list[int]) -> int:
    filled = 0
    for event_id in event_ids:
        filled += remember_loot_icons(conn, db_path, event_id)
    return filled


def backfill_loot_thumbnails(conn, db_path: Path) -> int:
    """Fill missing item thumbnails from loot pictures that are still saved."""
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
        if not isinstance(fields, dict) or not fields.get("loot_screenshot"):
            continue
        filled += remember_loot_icons(conn, db_path, int(row["id"]))
    return filled


def confirmed_item_catalog(conn, index: dict[str, str] | None = None) -> list[dict]:
    """One summary per item from raw and confirmed XP harvests."""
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
                wiki_page = record["wiki_page"] or canonical_title(skill, index or {})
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
                "wiki_page": record["wiki_page"] or "",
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
                "quantity": 1,
                "skill": "Battle",
                "location": location,
                "harvested_at": drop["found_at"],
                "summary": drop["summary"],
            }
        )
        if location and location not in entry["locations"]:
            entry["locations"].append(location)
    for row in conn.execute("SELECT item, description, thumbnail, wiki_page FROM item_info"):
        item = row["item"]
        key = item.casefold()
        if key in grouped:
            continue
        thumbnail = row["thumbnail"] or ""
        description = row["description"] or ""
        if not description.strip() and not (thumbnail and Path(thumbnail).is_file()):
            continue
        grouped[key] = {
            "item": item,
            "skill": "Scan",
            "wiki_page": row["wiki_page"] or "",
            "description": description,
            "thumbnail": thumbnail,
            "harvests": [],
            "locations": [],
        }
    from grabber.starter import starter_item_locations

    for item, locations in starter_item_locations(conn).items():
        key = item.casefold()
        entry = grouped.get(key)
        if entry is None:
            record = item_record(conn, item)
            entry = {
                "item": record["item"] or item,
                "skill": "Starter",
                "wiki_page": record["wiki_page"] or "",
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
    for entry in grouped.values():
        xp_values = [row["xp"] for row in entry["harvests"] if isinstance(row["xp"], int)]
        entry["harvest_count"] = len(entry["harvests"])
        entry["total_xp"] = sum(xp_values) if xp_values else 0
        entry["average_xp"] = round(sum(xp_values) / len(xp_values), 2) if xp_values else ""
        record = item_record(conn, entry["item"])
        entry["category"] = record["category"]
        entry["sell_value"] = record["sell_value"]
        entry["shops"] = record["shops"]
        entry["buy_cost"] = buy_cost_label(record["shops"])
        entry["has_thumbnail"] = bool(entry["thumbnail"] and Path(entry["thumbnail"]).is_file())
        entry["has_description"] = bool(entry["description"].strip())
        catalog.append(entry)
    catalog.sort(key=lambda row: row["item"].casefold())
    return catalog


def _harvest_location(conn, event_id: int) -> str:
    row = conn.execute("SELECT fields_json FROM events WHERE id = ?", (event_id,)).fetchone()
    if row is not None:
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            fields = {}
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
    entries = []
    for row in conn.execute(
        """
        SELECT id, status, kind, subject, summary, fields_json, created_at
        FROM events
        WHERE kind IN ('xp', 'battle')
        ORDER BY id
        """
    ):
        if not _row_has_item(row, name):
            continue
        entries.append(
            {
                "event_id": int(row["id"]),
                "status": row["status"],
                "kind": row["kind"],
                "subject": row["subject"],
                "summary": row["summary"],
                "created_at": row["created_at"],
            }
        )
    return entries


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
    old_name = old.strip()
    new_name = " ".join(new.split())
    if not old_name or not new_name:
        raise ValueError("Enter the item name.")
    if old_name == new_name:
        return old_name
    for row in conn.execute(
        "SELECT id, subject, summary, fields_json FROM events WHERE kind IN ('xp', 'battle')"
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
        )
        if old_saved:
            conn.execute("DELETE FROM item_info WHERE item = ?", (old_saved,))
        conn.commit()
        return new_saved
    thumbnail = _move_item_thumbnail(db_path, old_name, new_name, old_record["thumbnail"])
    if old_saved:
        conn.execute("DELETE FROM item_info WHERE item = ?", (old_saved,))
    if old_saved or old_record["description"] or thumbnail or old_record["shops"]:
        save_item_record(
            conn,
            new_name,
            description=old_record["description"],
            thumbnail=thumbnail,
            wiki_page=old_record["wiki_page"],
            thumbnail_source=old_record["thumbnail_source"],
            thumbnail_rank=old_record["thumbnail_rank"],
            category=old_record["category"],
            sell_value=old_record["sell_value"],
            clear_value=old_record["sell_value"] is None,
            shops=old_record["shops"],
        )
    else:
        conn.commit()
    return new_name


def delete_item(conn, db_path: Path, item: str) -> int:
    """Remove an item and the harvest or battle rows that recorded it."""
    name = item.strip()
    if not name:
        raise ValueError("Choose an item to delete.")
    entries = item_log_entries(conn, name)
    ids = [entry["event_id"] for entry in entries]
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
