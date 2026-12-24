"""Import legitimate item records and sprites from the installed game pack."""

from __future__ import annotations

from pathlib import Path

from grabber.items import item_record, rename_item, save_item_record, thumbnail_dest
from grabber.pfck import default_pack_path, entry_bytes, load_entry, read_pack
from grabber.skills import connection_db_path
from grabber.spoilers import tag_spoiler

_WOODS = ("oak", "elm", "birch", "rowan", "juniper", "sycamore", "magnolia")
_QUALITIES = {"Bronze", "Silver", "Gold"}


def import_item_pack(conn, pack_path: Path | None = None) -> dict:
    """Write legitimate pack items, descriptions, values, and sprites into the grabber."""
    db_path = connection_db_path(conn)
    collapse_repeated_item_names(conn, db_path)
    records, skipped = packed_item_records(pack_path)
    saved = 0
    sprites = 0
    for record in records:
        current = item_record(conn, record["item"])
        thumbnail = current["thumbnail"]
        source = current["thumbnail_source"]
        keep_saved = source in {"user", "scan"} and thumbnail and Path(thumbnail).is_file()
        if record.get("sprite") and not keep_saved:
            dest = thumbnail_dest(db_path, record["item"])
            dest.write_bytes(record["sprite"])
            thumbnail = str(dest)
            source = "pack"
            sprites += 1
        save_item_record(
            conn,
            record["item"],
            description=record["description"] or current["description"],
            thumbnail=thumbnail,
            wiki_page=current["wiki_page"],
            thumbnail_source=source or None,
            thumbnail_rank=current["thumbnail_rank"],
            category=record["category"] or current["category"],
            sell_value=record["sell_value"] if record["sell_value"] is not None else current["sell_value"],
            shops=current["shops"],
            media_license=current["media_license"] or None,
        )
        tag_spoiler(conn, "item", record["item"], "pack")
        saved += 1
    conn.commit()
    from grabber.icon_copyright import tag_item_icons

    tag_item_icons(conn, db_path)
    return {"saved": saved, "skipped": skipped, "sprites": sprites}


def collapse_repeated_item_names(conn, db_path: Path) -> int:
    """Rename items whose names repeat the same word twice in a row."""
    renamed = 0
    rows = [row["item"] for row in conn.execute("SELECT item FROM item_info")]
    for name in rows:
        cleaned = _collapse_repeated_words(name)
        if cleaned == name:
            continue
        rename_item(conn, db_path, name, cleaned)
        renamed += 1
    return renamed


def packed_item_records(pack_path: Path | None = None) -> tuple[list[dict], int]:
    """Return legitimate pack items and the number of shell or duplicate records left out."""
    data, entries = read_pack(pack_path or default_pack_path())
    by_name = {entry["name"]: entry for entry in entries}
    raw_items = []
    for entry in entries:
        if not entry["name"].startswith("definitions/0/"):
            continue
        record = load_entry(data, entry)
        if isinstance(record, dict):
            raw_items.append(record)
    kept = []
    skipped = 0
    seen = {}
    for record in raw_items:
        if _is_shell(record):
            skipped += 1
            continue
        key = _duplicate_key(record)
        current = seen.get(key)
        if current is None or _better_record(record, current):
            if current is not None:
                skipped += 1
            seen[key] = record
        else:
            skipped += 1
    for record in seen.values():
        sprite = b""
        handle = record.get("sprite_handle") if isinstance(record.get("sprite_handle"), dict) else {}
        asset = by_name.get(str(handle.get("key") or ""))
        if asset is not None:
            sprite = entry_bytes(data, asset)
        sell = record.get("sell_price")
        kept.append(
            {
                "item": _item_name(record),
                "description": str(record.get("description") or "").strip(),
                "category": _category(record.get("categories")),
                "sell_value": int(sell) if isinstance(sell, int) else None,
                "sprite": sprite,
                "identifier": str(record.get("identifier") or ""),
            }
        )
    kept.sort(key=lambda item: item["item"].casefold())
    return kept, skipped


def _is_shell(record: dict) -> bool:
    name = str(record.get("display_name") or "").strip()
    ident = str(record.get("identifier") or "").strip()
    description = str(record.get("description") or "").strip()
    if not name or not ident or not description:
        return True
    if name == "Masterball" and "relic_key" in ident:
        return True
    return False


def _duplicate_key(record: dict) -> tuple:
    sell = record.get("sell_price")
    buy = record.get("purchase_price")
    return (
        str(record.get("display_name") or "").strip().casefold(),
        str(record.get("quality") or ""),
        str(record.get("description") or "").strip(),
        str(record.get("categories") or "").strip().casefold(),
        int(sell) if isinstance(sell, int) else None,
        int(buy) if isinstance(buy, int) else None,
        _item_name(record).casefold(),
    )


def _better_record(candidate: dict, current: dict) -> bool:
    return _record_rank(candidate) < _record_rank(current)


def _record_rank(record: dict) -> tuple:
    ident = str(record.get("identifier") or "")
    trailing = ident.rsplit("_", 1)[-1].isdigit()
    return (trailing, len(ident), int(record.get("id") or 0))


def _item_name(record: dict) -> str:
    name = " ".join(str(record.get("display_name") or "").split())
    ident = str(record.get("identifier") or "")
    wood = ident.split("_", 1)[0]
    if wood in _WOODS and not _starts_with_wood(name, wood):
        name = f"{wood.title()} {name}"
    quality = str(record.get("quality") or "")
    if quality in _QUALITIES:
        name = f"{name} {quality} quality"
    return _collapse_repeated_words(name)


def _starts_with_wood(name: str, wood: str) -> bool:
    folded = name.casefold()
    prefix = wood.casefold()
    return folded == prefix or folded.startswith(prefix + " ")


def _collapse_repeated_words(name: str) -> str:
    kept = []
    for part in name.split():
        if kept and kept[-1].casefold() == part.casefold():
            continue
        kept.append(part)
    return " ".join(kept)


def _category(raw) -> str:
    parts = [part.strip() for part in str(raw or "").split(",") if part.strip()]
    return ", ".join(parts)
