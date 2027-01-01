"""Import item, Pokémon, skill, and move details from the PokéForce wiki."""

from __future__ import annotations

import os
import re
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path

from grabber.items import item_record, save_item_record, thumbnail_dest
from grabber.moves import default_move_wiki_page, move_catalog, move_record, save_move_record
from grabber.national_dex import NATIONAL_DEX
from grabber.pokedex import pokedex_record, save_pokedex_record
from grabber.skills import (
    add_skill_unlock,
    connection_db_path,
    ensure_skill_tables,
    skill_record,
    skill_thumbnail_path,
)
from grabber.spoilers import tag_spoiler
from grabber.store import connection_state
from grabber.wiki_cache import cached_item, download_wiki_bytes, invalidate_wiki_cache, refresh_item_snapshots, wiki_image_urls
from grabber.wiki_index import load_pages, refresh_pages
from grabber.wiki_text import file_name, parse_item_page, skill_file_name

_FILE_LINK = re.compile(r"\[\[File:([^|\]]+)", re.I)

_BOX = re.compile(r"\{\{Pok[eé]monBox\s*\n(.*?)\n\}\}", re.S | re.I)
_MOVE_BOX = re.compile(r"\{\{MoveInfobox\s*\n(.*?)\n\}\}", re.S)
_LINK = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")
_STAT_ROW = re.compile(
    r"^\|\s*([0-9]+)\s*\|\|\s*([0-9]+)\s*\|\|\s*([0-9]+)\s*\|\|\s*([0-9]+)\s*\|\|\s*([0-9]+)\s*\|\|\s*([0-9]+)",
    re.M,
)
_LEVEL_MOVE = re.compile(
    r"^\|\s*([0-9]+)\s*\|\|\s*\[\[([^\]|]+)(?:\|[^\]]+)?\]\]\s*\|\|\s*([^|\n]*)\|\|\s*([^|\n]*)\|\|\s*([^|\n]*)",
    re.M,
)
_TM_MOVE = re.compile(
    r"^\|\s*(TM[0-9]+|HM[0-9]+)\s*\|\|\s*\[\[([^\]|]+)(?:\|[^\]]+)?\]\]\s*\|\|\s*([^|\n]*)\|\|\s*([^|\n]*)\|\|\s*([^|\n]*)",
    re.M,
)
_UNLOCK_ROW = re.compile(
    r"^\|\s*([0-9]*)\s*\|\|\s*(.*?)\s*\|\|\s*(.*?)\s*$",
    re.M,
)
_EVOLVES_PAIR = re.compile(
    r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\] evolves into \[\[([^\]|]+)(?:\|[^\]]+)?\]\](?: at ([^.]+))?",
    re.I,
)
_EVOLVES_INTO = re.compile(
    r"Evolves into \[\[([^\]|]+)(?:\|[^\]]+)?\]\](?: at ([^.]+))?",
    re.I,
)


BATCH_SECONDS = 0.1


class _ImportWriter:
    """Holds the app lock only for short batches of database writes."""

    def __init__(self, conn, lock=None):
        self.conn = conn
        self.lock = lock

    def _take(self):
        if self.lock is not None:
            self.lock.acquire()

    def _release(self):
        if self.lock is None:
            return
        try:
            self.conn.commit()
        finally:
            self.lock.release()

    @contextmanager
    def hold(self):
        self._take()
        try:
            yield self.conn
        finally:
            self._release()

    def batches(self, rows):
        """Yield rows under the lock, letting other work in between batches."""
        rows = iter(rows)
        done = object()
        while True:
            with self.hold():
                deadline = time.monotonic() + BATCH_SECONDS
                while True:
                    row = next(rows, done)
                    if row is done:
                        return
                    yield row
                    if self.lock is not None and time.monotonic() >= deadline:
                        break
            time.sleep(0.01)  # Let waiting readers in.


def import_from_wiki(conn, kinds: list[str], progress=None, *, download_conn=None, lock=None) -> dict:
    """Pull the chosen wiki records into the grabber without marking them encountered.

    With download_conn and lock, network work runs outside the lock and records
    are saved in short batches. Each record and its spoiler tag share one batch.
    """
    fetch = download_conn if download_conn is not None else conn
    writer = _ImportWriter(conn, lock)
    wanted = {kind.casefold() for kind in kinds}
    if progress:
        progress("Downloading the wiki page list...")
    refresh_pages(fetch)
    pages = load_pages(fetch)
    with writer.hold():
        titles = _titles_for_kinds(conn, pages, wanted)
    if progress:
        progress(f"Downloading {len(titles)} wiki pages...")
    refresh_item_snapshots(fetch, titles)
    if fetch is not conn:
        with writer.hold():
            invalidate_wiki_cache(conn)
            connection_state(conn).pop("wiki_store_names", None)
    result = {"items": 0, "pokemon": 0, "skills": 0, "moves": 0, "abilities": 0}
    if "items" in wanted:
        result["items"] = _import_items(writer, pages, progress)
    if "pokemon" in wanted:
        result["pokemon"] = _import_pokemon(writer, progress)
    if "skills" in wanted:
        result["skills"] = _import_skills(writer, pages, progress)
    if "moves" in wanted or "move sets" in wanted:
        result["moves"] = _import_moves(writer, pages, progress)
    if "abilities" in wanted or "pokemon" in wanted:
        result["abilities"] = _import_abilities(writer, progress)
    return result


def _titles_for_kinds(conn, pages: list[tuple[str, list[str]]], wanted: set[str]) -> list[str]:
    titles = []
    seen = set()

    def add(title: str) -> None:
        name = " ".join(str(title or "").split())
        key = name.casefold()
        if name and key not in seen:
            titles.append(name)
            seen.add(key)

    for title, categories in pages:
        groups = {name.casefold() for name in categories}
        if "items" in wanted and "items" in groups:
            add(title)
        if "skills" in wanted and "skills" in groups and title != "Skills":
            add(title)
        if ("moves" in wanted or "move sets" in wanted) and (
            "moves" in groups or title.endswith(" (move)")
        ):
            add(title)
    if "pokemon" in wanted or "moves" in wanted or "move sets" in wanted:
        for name in NATIONAL_DEX:
            add(name)
    if "moves" in wanted or "move sets" in wanted:
        for row in move_catalog(conn):
            add(row.get("wiki_page") or default_move_wiki_page(conn, row.get("name") or ""))
    return titles


def _import_items(writer, pages: list[tuple[str, list[str]]], progress) -> int:
    conn = writer.conn
    added = []
    saved = 0
    with closing(writer.batches(pages)) as batch:
        for title, categories in batch:
            if "Items" not in categories and "items" not in {name.casefold() for name in categories}:
                continue
            snapshot = cached_item(conn, title)
            if snapshot is None or snapshot.get("missing") or not snapshot.get("wikitext"):
                continue
            parsed = parse_item_page(snapshot["wikitext"])
            current = item_record(conn, title)
            description = current["description"] or parsed.get("description") or ""
            if description == "The in-game description for this item has not been recorded yet.":
                description = current["description"]
            save_item_record(
                conn,
                title,
                description=description,
                thumbnail=current["thumbnail"],
                wiki_page=current["wiki_page"] or title,
                thumbnail_source=current["thumbnail_source"],
                thumbnail_rank=current["thumbnail_rank"],
                category=current["category"] or parsed.get("item_type") or "",
                sell_value=current["sell_value"] if current["sell_value"] is not None else parsed.get("sell_value"),
                shops=current["shops"] or parsed.get("shops") or [],
                media_license=current["media_license"] or None,
            )
            tag_spoiler(conn, "item", title, "wiki")
            added.append(title)
            saved += 1
            if progress and saved % 25 == 0:
                progress(f"Imported {saved} wiki items...")
    _import_item_images(writer, added, progress)
    with writer.hold():
        conn.commit()
    return saved


def _import_pokemon(writer, progress) -> int:
    conn = writer.conn
    saved = 0
    with closing(writer.batches(NATIONAL_DEX)) as batch:
        for name in batch:
            snapshot = cached_item(conn, name)
            if snapshot is None or snapshot.get("missing") or not snapshot.get("wikitext"):
                continue
            parsed = parse_pokemon_page(name, snapshot["wikitext"])
            if not parsed:
                continue
            current = pokedex_record(conn, name)
            merged = dict(current)
            for key, value in parsed.items():
                if key in {"moves", "evolution", "species"}:
                    continue
                if not str(merged.get(key) or "").strip() and value:
                    merged[key] = value
            current_moves = merged.get("moves") or {"level_up": [], "tm": []}
            parsed_moves = parsed.get("moves") or {"level_up": [], "tm": []}
            if not current_moves.get("level_up") and parsed_moves.get("level_up"):
                current_moves = dict(current_moves)
                current_moves["level_up"] = parsed_moves["level_up"]
            if not current_moves.get("tm") and parsed_moves.get("tm"):
                current_moves = dict(current_moves)
                current_moves["tm"] = parsed_moves["tm"]
            merged["moves"] = current_moves
            if not merged.get("evolution") and parsed.get("evolution"):
                merged["evolution"] = parsed["evolution"]
            save_pokedex_record(conn, name, merged)
            tag_spoiler(conn, "pokemon", name, "wiki")
            saved += 1
            if progress and saved % 25 == 0:
                progress(f"Imported {saved} wiki Pokémon...")
    return saved


def _import_skills(writer, pages: list[tuple[str, list[str]]], progress) -> int:
    conn = writer.conn
    with writer.hold():
        ensure_skill_tables(conn)
    saved = 0
    with closing(writer.batches(pages)) as batch:
        for title, categories in batch:
            if "Skills" not in categories and "skills" not in {name.casefold() for name in categories}:
                continue
            if title == "Skills":
                continue
            snapshot = cached_item(conn, title)
            if snapshot is None or snapshot.get("missing") or not snapshot.get("wikitext"):
                continue
            parsed = parse_skill_page(title, snapshot["wikitext"])
            if not parsed:
                continue
            current = skill_record(conn, title)
            conn.execute(
                """
                INSERT INTO skill_info (
                    skill, category, dominion, tools, station, nodes, passive_buffs, passive_effects, general_info
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(skill) DO UPDATE SET
                    category = CASE WHEN skill_info.category = '' THEN excluded.category ELSE skill_info.category END,
                    dominion = CASE WHEN skill_info.dominion = '' THEN excluded.dominion ELSE skill_info.dominion END,
                    tools = CASE WHEN skill_info.tools = '' THEN excluded.tools ELSE skill_info.tools END,
                    station = CASE WHEN skill_info.station = '' THEN excluded.station ELSE skill_info.station END,
                    nodes = CASE WHEN skill_info.nodes = '' THEN excluded.nodes ELSE skill_info.nodes END,
                    passive_buffs = CASE WHEN skill_info.passive_buffs = '' THEN excluded.passive_buffs ELSE skill_info.passive_buffs END,
                    passive_effects = CASE WHEN skill_info.passive_effects = '' THEN excluded.passive_effects ELSE skill_info.passive_effects END,
                    general_info = CASE WHEN skill_info.general_info = '' THEN excluded.general_info ELSE skill_info.general_info END
                """,
                (
                    current.get("skill") or title,
                    parsed.get("category") or "",
                    parsed.get("dominion") or "",
                    parsed.get("tools") or "",
                    parsed.get("station") or "",
                    parsed.get("nodes") or "",
                    parsed.get("passive_buffs") or "",
                    parsed.get("passive_effects") or "",
                    parsed.get("general_info") or "",
                ),
            )
            existing = {row["item"].casefold() for row in current.get("unlocks") or []}
            for unlock in parsed.get("unlocks") or []:
                if unlock["item"].casefold() in existing:
                    continue
                try:
                    add_skill_unlock(
                        conn,
                        current.get("skill") or title,
                        unlock["item"],
                        unlock.get("level"),
                        unlock.get("kind") or "",
                        unlock.get("description") or "",
                    )
                except ValueError:
                    continue
            tag_spoiler(conn, "skill", current.get("skill") or title, "wiki")
            saved += 1
            if progress and saved % 10 == 0:
                progress(f"Imported {saved} wiki skills...")
    _import_skill_images(writer, pages, progress)
    with writer.hold():
        conn.commit()
    return saved


def _import_abilities(writer, progress) -> int:
    """Fill Generation 7 ability text for the names already on Pokédex rows."""
    from grabber.abilities import pokedex_ability_index
    from grabber.ability_info import ensure_ability_cache, refresh_ability_info

    ensure_ability_cache()
    with writer.hold():
        names = [record["name"] for record in pokedex_ability_index(writer.conn).values()]
    if progress:
        progress(f"Importing {len(names)} ability descriptions...")
    result = refresh_ability_info(names)
    return int(result.get("saved") or 0)


def _import_moves(writer, pages: list[tuple[str, list[str]]], progress) -> int:
    conn = writer.conn
    saved = 0
    seen = set()
    titles = []
    for title, categories in pages:
        groups = {name.casefold() for name in categories}
        if "moves" in groups or title.endswith(" (move)"):
            titles.append(title)
    with writer.hold():
        for row in move_catalog(conn):
            titles.append(row.get("wiki_page") or default_move_wiki_page(conn, row.get("name") or ""))
    with closing(writer.batches(titles)) as batch:
        for title in batch:
            snapshot = cached_item(conn, title)
            if snapshot is None or snapshot.get("missing") or not snapshot.get("wikitext"):
                continue
            parsed = parse_move_page(title, snapshot["wikitext"])
            if not parsed:
                continue
            if _save_imported_move(conn, parsed):
                saved += 1
                seen.add((parsed.get("name") or title).casefold())
            if progress and saved % 25 == 0:
                progress(f"Imported {saved} wiki moves...")
    with closing(writer.batches(NATIONAL_DEX)) as batch:
        for name in batch:
            snapshot = cached_item(conn, name)
            if snapshot is None or snapshot.get("missing") or not snapshot.get("wikitext"):
                continue
            parsed = parse_pokemon_page(name, snapshot["wikitext"])
            for row in (parsed.get("moves") or {}).get("level_up") or []:
                saved += _save_learnset_move(conn, row, seen)
            for row in (parsed.get("moves") or {}).get("tm") or []:
                saved += _save_learnset_move(conn, row, seen)
            if progress and saved and saved % 25 == 0:
                progress(f"Imported {saved} wiki moves...")
    with writer.hold():
        conn.commit()
    return saved


def _save_learnset_move(conn, row: dict, seen: set[str]) -> int:
    name = " ".join(str(row.get("move") or "").split())
    if not name or name.casefold() in seen:
        return 0
    current = move_record(conn, name)
    payload = {
        "name": name,
        "power": _int_or_none(row.get("power")),
        "accuracy": _int_or_none(row.get("accuracy")),
        "pp": _int_or_none(row.get("pp")),
        "wiki_page": current.get("wiki_page") or default_move_wiki_page(conn, name),
    }
    if _save_imported_move(conn, payload):
        seen.add(name.casefold())
        return 1
    seen.add(name.casefold())
    return 0


def _save_imported_move(conn, parsed: dict) -> bool:
    name = " ".join(str(parsed.get("name") or "").split())
    if not name:
        return False
    current = move_record(conn, name)
    identifier = current.get("identifier") or _move_identifier(name)
    payload = dict(current) if current.get("name") or current.get("source") else {"identifier": identifier, "name": name}
    changed = not (current.get("name") or current.get("source"))
    for key, value in parsed.items():
        if key in {"name", "wiki_page"}:
            continue
        if value in (None, "", []):
            continue
        if current.get(key) in (None, "", []):
            payload[key] = value
            changed = True
    wiki_page = parsed.get("wiki_page") or current.get("wiki_page") or default_move_wiki_page(conn, name)
    if wiki_page and wiki_page != (current.get("wiki_page") or ""):
        payload["wiki_page"] = wiki_page
        changed = True
    if not changed:
        return False
    description = " ".join(str(payload.get("description") or current.get("description") or "").split())
    if not description:
        from grabber.moves import park_move_record

        park_move_record({**payload, "identifier": identifier, "name": name, "description": ""})
        return False
    save_move_record(conn, identifier, payload, source=current.get("source") or "wiki")
    tag_spoiler(conn, "move", name, "wiki")
    return True


def parse_pokemon_page(name: str, wikitext: str) -> dict:
    text = (wikitext or "").replace("\r\n", "\n")
    if "{{PokémonBox" not in text and "{{PokemonBox" not in text:
        return {}
    box = {}
    match = _BOX.search(text)
    if match:
        for line in match.group(1).splitlines():
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            box[key.strip().lstrip("|").strip()] = value.strip()
    types = "/".join(part for part in (box.get("type1"), box.get("type2")) if part)
    stats = _STAT_ROW.search(text)
    record = {
        "species": name,
        "dex_number": box.get("ndex") or "",
        "types": types,
        "category": box.get("species") or "",
        "height": f"{box['height_m']} m" if box.get("height_m") else "",
        "weight": f"{box['weight_kg']} kg" if box.get("weight_kg") else "",
        "gender_male": box.get("gender_m") or "",
        "gender_female": box.get("gender_f") or "",
        "ability": box.get("ability1") or "",
        "ability2": box.get("ability2") or "",
        "hidden_ability": box.get("hidden_ability") or "",
        "description": "",
        "moves": {"level_up": [], "tm": []},
        "evolution": _parse_evolution(name, text, box.get("evolution") or ""),
    }
    if stats:
        record.update(
            {
                "hp": stats.group(1),
                "attack": stats.group(2),
                "defense": stats.group(3),
                "spatk": stats.group(4),
                "spdef": stats.group(5),
                "speed": stats.group(6),
            }
        )
    ev = re.search(r"EV yield:\s*(.+)", text)
    catch = re.search(r"Catch rate:\s*([0-9]+)", text)
    if ev:
        record["ev_yield"] = ev.group(1).strip()
    if catch:
        record["catch_rate"] = catch.group(1)
    for row in _LEVEL_MOVE.finditer(text):
        record["moves"]["level_up"].append(
            {
                "level": row.group(1),
                "move": row.group(2).strip(),
                "power": _dash(row.group(3)),
                "accuracy": _dash(row.group(4)),
                "pp": _dash(row.group(5)),
                "tm": "",
            }
        )
    for row in _TM_MOVE.finditer(text):
        record["moves"]["tm"].append(
            {
                "level": "",
                "move": row.group(2).strip(),
                "power": _dash(row.group(3)),
                "accuracy": _dash(row.group(4)),
                "pp": _dash(row.group(5)),
                "tm": row.group(1),
            }
        )
    return record


def _missing_item_thumb(record: dict) -> bool:
    thumbnail = str(record.get("thumbnail") or "")
    return not thumbnail or not Path(thumbnail).is_file()


def _save_wiki_png(data: bytes, dest: Path) -> bool:
    if not data:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
        temp_path = Path(handle.name)
        handle.write(data)
    try:
        from PIL import Image

        with Image.open(temp_path) as image:
            image.convert("RGBA").save(dest)
        return dest.is_file()
    except Exception:
        return False
    finally:
        temp_path.unlink(missing_ok=True)


@contextmanager
def _downloaded_icon(url: str, dest: Path):
    """Fetch and convert an icon next to its destination without replacing it yet."""
    data = download_wiki_bytes(url)
    if not data:
        yield None
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".png", dir=dest.parent, delete=False) as handle:
        staged = Path(handle.name)
    try:
        yield staged if _save_wiki_png(data, staged) else None
    finally:
        staged.unlink(missing_ok=True)


def _import_item_images(writer, titles: list[str], progress) -> None:
    conn = writer.conn
    with writer.hold():
        db_path = connection_db_path(conn)
    needed: list[tuple[str, str]] = []
    with closing(writer.batches(titles)) as batch:
        for title in batch:
            snapshot = cached_item(conn, title)
            if snapshot is None or snapshot.get("missing") or not snapshot.get("wikitext"):
                continue
            if not _missing_item_thumb(item_record(conn, title)):
                continue
            parsed = parse_item_page(snapshot["wikitext"])
            image = str(parsed.get("image") or "").strip() or file_name(title)
            if not image or image.casefold() == "monster001.png":
                continue
            needed.append((title, image))
    if not needed:
        return
    if progress:
        progress(f"Downloading {len(needed)} wiki item icons...")
    urls = wiki_image_urls([image for _title, image in needed])
    saved = 0
    for title, image in needed:
        url = urls.get(image.casefold())
        if not url:
            continue
        dest = thumbnail_dest(db_path, title)
        with _downloaded_icon(url, dest) as staged:
            if staged is None:
                continue
            with writer.hold():
                # The user may have deleted the item or given it a picture during the download.
                if conn.execute("SELECT 1 FROM item_info WHERE item = ? COLLATE NOCASE", (title,)).fetchone() is None:
                    continue
                current = item_record(conn, title)
                if not _missing_item_thumb(current):
                    continue
                os.replace(staged, dest)
                save_item_record(
                    conn,
                    current["item"] or title,
                    description=current["description"],
                    thumbnail=str(dest),
                    wiki_page=current["wiki_page"] or title,
                    thumbnail_source="wiki",
                    thumbnail_rank=current["thumbnail_rank"],
                    category=current["category"],
                    sell_value=current["sell_value"],
                    shops=current["shops"],
                    media_license=current["media_license"] or None,
                )
        saved += 1
        if progress and saved % 25 == 0:
            progress(f"Downloaded {saved} wiki item icons...")


def _import_skill_images(writer, pages: list[tuple[str, list[str]]], progress) -> None:
    conn = writer.conn
    with writer.hold():
        db_path = connection_db_path(conn)
    needed: list[tuple[str, str]] = []
    with closing(writer.batches(pages)) as batch:
        for title, categories in batch:
            if "skills" not in {name.casefold() for name in categories} or title == "Skills":
                continue
            snapshot = cached_item(conn, title)
            if snapshot is None or snapshot.get("missing") or not snapshot.get("wikitext"):
                continue
            if skill_thumbnail_path(db_path, title).is_file():
                continue
            match = _FILE_LINK.search(snapshot["wikitext"] or "")
            image = match.group(1).strip() if match else skill_file_name(title)
            if image:
                needed.append((title, image))
    if not needed:
        return
    if progress:
        progress(f"Downloading {len(needed)} wiki skill icons...")
    urls = wiki_image_urls([image for _title, image in needed])
    saved = 0
    for title, image in needed:
        url = urls.get(image.casefold())
        if not url:
            continue
        dest = skill_thumbnail_path(db_path, title)
        with _downloaded_icon(url, dest) as staged:
            if staged is None:
                continue
            with writer.hold():
                if dest.is_file():
                    continue
                os.replace(staged, dest)
        saved += 1
        if progress and saved % 10 == 0:
            progress(f"Downloaded {saved} wiki skill icons...")


def parse_skill_page(name: str, wikitext: str) -> dict:
    text = (wikitext or "").replace("\r\n", "\n")
    if "[[Category:Skills]]" not in text and "== General info ==" not in text:
        return {}
    fields = {
        "skill": name,
        "category": _skill_field(text, "Category"),
        "dominion": _skill_field(text, "Dominion"),
        "tools": _skill_field(text, "Tools"),
        "station": _skill_field(text, "Skill Station"),
        "nodes": _skill_field(text, "Nodes"),
        "passive_buffs": _skill_section_notes(text, "=== Passive buffs ==="),
        "passive_effects": _skill_section_notes(text, "=== Passive effects ==="),
        "unlocks": [],
    }
    fields["general_info"] = "\n".join(
        line
        for line in (
            f"Category: {fields['category']}" if fields["category"] else "",
            f"Dominion: {fields['dominion']}" if fields["dominion"] else "",
            f"Tools: {fields['tools']}" if fields["tools"] else "",
            f"Skill Station: {fields['station']}" if fields["station"] else "",
            f"Nodes: {fields['nodes']}" if fields["nodes"] else "",
        )
        if line
    )
    unlock_block = _section_after(text, "== Unlocks ==")
    for row in _UNLOCK_ROW.finditer(unlock_block):
        item = _plain_wiki(row.group(2))
        if not item or item.casefold() in {"unlock", "level"}:
            continue
        level = int(row.group(1)) if row.group(1).isdigit() else None
        fields["unlocks"].append(
            {
                "item": item,
                "level": level,
                "kind": _plain_wiki(row.group(3)),
                "description": "",
            }
        )
    return fields


def parse_move_page(title: str, wikitext: str) -> dict:
    text = (wikitext or "").replace("\r\n", "\n")
    if "{{MoveInfobox" not in text:
        return {}
    box = {}
    match = _MOVE_BOX.search(text)
    if match:
        for line in match.group(1).splitlines():
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            box[key.strip().lstrip("|").strip()] = value.strip()
    name = box.get("name") or title.replace(" (move)", "")
    description = ""
    for line in text.splitlines():
        cleaned = line.strip()
        if not cleaned or cleaned.startswith(("{{", "|", "}}", "==", "[[", "*")):
            continue
        if cleaned.startswith("'''") and "move in" in cleaned.casefold():
            continue
        description = re.sub(r"'{2,}", "", cleaned)
        break
    contact = box.get("contact")
    return {
        "name": name,
        "type": box.get("type") or "",
        "category": box.get("category") or "",
        "power": _int_or_none(box.get("power")),
        "accuracy": _int_or_none(box.get("accuracy")),
        "pp": _int_or_none(box.get("pp")),
        "priority": _int_or_none(box.get("priority")),
        "contact": True if contact == "1" else (False if contact == "0" else None),
        "generation": _int_or_none(box.get("gen")),
        "description": description,
        "wiki_page": title,
    }


def _parse_evolution(name: str, text: str, box_text: str) -> list[dict]:
    rows = []
    seen = set()
    blob = "\n".join((_section_after(text, "==Evolution=="), box_text))
    for match in _EVOLVES_PAIR.finditer(blob):
        start, end, condition = match.group(1).strip(), match.group(2).strip(), (match.group(3) or "").strip()
        if start.casefold() != name.casefold():
            continue
        key = (start.casefold(), end.casefold())
        if key in seen:
            continue
        seen.add(key)
        rows.append({"from": start, "to": end, "condition": condition})
    for match in _EVOLVES_INTO.finditer(blob):
        end, condition = match.group(1).strip(), (match.group(2) or "").strip()
        key = (name.casefold(), end.casefold())
        if key in seen:
            continue
        seen.add(key)
        rows.append({"from": name, "to": end, "condition": condition})
    return rows


def _skill_field(text: str, label: str) -> str:
    match = re.search(rf"^\*\s*{re.escape(label)}:\s*(.+)$", text, re.M)
    return match.group(1).strip() if match else ""


def _skill_section_notes(text: str, heading: str) -> str:
    block = _section_after(text, heading)
    lines = []
    for raw in block.splitlines():
        line = raw.strip()
        if line.startswith("* "):
            lines.append(line[2:].strip())
    return "\n".join(lines)


def _section_after(text: str, heading: str) -> str:
    if heading not in text:
        return ""
    rest = text.split(heading, 1)[1]
    nxt = re.search(r"^==", rest, re.M)
    return rest[: nxt.start()] if nxt else rest


def _plain_wiki(text: str) -> str:
    cleaned = _LINK.sub(r"\1", text or "")
    cleaned = re.sub(r"<br\s*/?>", " ", cleaned, flags=re.I)
    return " ".join(cleaned.split())


def _dash(value: str) -> str:
    text = " ".join(str(value or "").split())
    return "" if text in {"—", "-", "–"} else text


def _int_or_none(value):
    text = str(value or "").strip()
    if not text or text in {"—", "-"}:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def _move_identifier(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.casefold()) or "move"
