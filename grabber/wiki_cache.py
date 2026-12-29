"""Cache live wiki item pages and compare them with the grabber."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from grabber.items import parse_shops
from grabber.review import clean_description
from grabber.store import connection_state, utc_now
from grabber.skills import item_skill_unlocks
from grabber.wiki_text import (
    PLACEHOLDER_DESC,
    location_lines,
    parse_item_page,
    publish_item_types,
    skill_lines,
    wiki_item_category,
)

API = "https://pokeforce.fandom.com/api.php"
USER_AGENT = "PokeForceWikiGrabber/0.2 (item page compare)"


def ensure_cache_table(conn) -> None:
    if connection_state(conn).get("wiki_cache_ready"):
        return
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS wiki_item_cache (
            title TEXT PRIMARY KEY,
            wikitext TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            sell_value INTEGER,
            shops TEXT NOT NULL DEFAULT '[]',
            custom INTEGER NOT NULL DEFAULT 0,
            missing INTEGER NOT NULL DEFAULT 0,
            fetched_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    connection_state(conn)["wiki_cache_ready"] = True


def _snapshot_from_row(row) -> dict:
    return {
        "title": row["title"],
        "wikitext": row["wikitext"] or "",
        "description": row["description"] or "",
        "sell_value": row["sell_value"],
        "shops": parse_shops(row["shops"]),
        "custom": bool(row["custom"]),
        "missing": bool(row["missing"]),
        "fetched_at": row["fetched_at"] or "",
    }


def invalidate_wiki_cache(conn) -> None:
    connection_state(conn).pop("wiki_item_snapshots", None)


def wiki_cache_map(conn) -> dict[str, dict]:
    """Return every cached wiki item page, keyed by casefolded title."""
    ensure_cache_table(conn)
    state = connection_state(conn)
    cached = state.get("wiki_item_snapshots")
    if isinstance(cached, dict):
        return cached
    cached = {}
    for row in conn.execute(
        """
        SELECT title, wikitext, description, sell_value, shops, custom, missing, fetched_at
        FROM wiki_item_cache
        """
    ):
        cached[str(row["title"] or "").casefold()] = _snapshot_from_row(row)
    state["wiki_item_snapshots"] = cached
    return cached


def cached_item(conn, title: str) -> dict | None:
    key = str(title or "").casefold()
    if not key:
        return None
    return wiki_cache_map(conn).get(key)


def _snapshot_chunk(chunk: list[str]) -> tuple[list[str], dict]:
    payload = _get({
        "action": "query",
        "prop": "revisions",
        "rvprop": "content",
        "rvslots": "main",
        "titles": "|".join(chunk),
        "format": "json",
        "formatversion": "2",
    })
    return chunk, payload


def _save_snapshot_chunk(conn, chunk: list[str], payload: dict, now: str) -> int:
    found = {title.casefold(): title for title in chunk}
    seen_titles = set()
    saved = 0
    for page in payload.get("query", {}).get("pages", []):
        title = page.get("title") or ""
        original = found.get(title.casefold(), title)
        seen_titles.add(original.casefold())
        missing = bool(page.get("missing"))
        wikitext = ""
        if not missing:
            revisions = page.get("revisions") or []
            if revisions:
                slot = (revisions[0].get("slots") or {}).get("main") or {}
                wikitext = slot.get("content") or revisions[0].get("content") or ""
        parsed = parse_item_page(wikitext) if wikitext else {
            "custom": False,
            "description": "",
            "sell_value": None,
            "shops": [],
        }
        conn.execute(
            """
            INSERT INTO wiki_item_cache (
                title, wikitext, description, sell_value, shops, custom, missing, fetched_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(title) DO UPDATE SET
                wikitext = excluded.wikitext,
                description = excluded.description,
                sell_value = excluded.sell_value,
                shops = excluded.shops,
                custom = excluded.custom,
                missing = excluded.missing,
                fetched_at = excluded.fetched_at
            """,
            (
                original,
                wikitext,
                parsed["description"],
                parsed["sell_value"],
                json.dumps(parsed["shops"], ensure_ascii=False),
                1 if parsed["custom"] else 0,
                1 if missing else 0,
                now,
            ),
        )
        saved += 1
    for title in chunk:
        if title.casefold() in seen_titles:
            continue
        conn.execute(
            """
            INSERT INTO wiki_item_cache (
                title, wikitext, description, sell_value, shops, custom, missing, fetched_at
            ) VALUES (?, '', '', NULL, '[]', 0, 1, ?)
            ON CONFLICT(title) DO UPDATE SET
                missing = 1,
                fetched_at = excluded.fetched_at
            """,
            (title, now),
        )
        saved += 1
    return saved


def refresh_item_snapshots(conn, titles: list[str]) -> int:
    """Download current item page text for the given titles."""
    ensure_cache_table(conn)
    wanted = []
    seen = set()
    for title in titles:
        name = (title or "").strip()
        key = name.casefold()
        if not name or key in seen:
            continue
        seen.add(key)
        wanted.append(name)
    now = utc_now()
    saved = 0
    chunks = [wanted[start:start + 40] for start in range(0, len(wanted), 40)]
    if len(chunks) <= 1:
        fetched = [_snapshot_chunk(chunk) for chunk in chunks]
    else:
        with ThreadPoolExecutor(max_workers=min(4, len(chunks))) as pool:
            fetched = list(pool.map(_snapshot_chunk, chunks))
    for chunk, payload in fetched:
        saved += _save_snapshot_chunk(conn, chunk, payload, now)
    conn.commit()
    invalidate_wiki_cache(conn)
    return saved


def item_wiki_compare(
    conn,
    item: str,
    description: str,
    sell_value,
    shops: list,
    places: list[str] | None = None,
    battle_loot: list[dict] | None = None,
) -> tuple[str, list[str]]:
    """Return the wiki status and the reasons the item page differs."""
    snapshot = cached_item(conn, item)
    if snapshot is None:
        return "unchecked", ["wiki text has not been checked yet"]
    if snapshot["missing"]:
        return "missing", ["wiki page is missing"]
    if snapshot["custom"]:
        return "custom", ["wiki page is a custom article"]
    parsed = parse_item_page(snapshot["wikitext"]) if snapshot["wikitext"] else {}
    reasons = []
    grab_desc = clean_description(description)
    wiki_desc = snapshot["description"]
    if not grab_desc:
        if wiki_desc and wiki_desc != PLACEHOLDER_DESC:
            reasons.append("wiki still has a description")
    elif grab_desc != wiki_desc:
        reasons.append("description differs")
    if sell_value != snapshot["sell_value"] and (sell_value is not None or snapshot["sell_value"] is not None):
        reasons.append("sell value differs")
    if _shop_key(shops) != _shop_key(snapshot["shops"]):
        reasons.append("shop list differs")
    if places is not None and location_lines(places, battle_loot) != (parsed.get("locations") or []):
        reasons.append("location list differs")
    if skill_lines(item_skill_unlocks(conn, item)) != (parsed.get("skills") or []):
        reasons.append("skill unlock list differs")
    from grabber.items import item_record

    category = item_record(conn, item).get("category") or ""
    item_type, wiki_category = publish_item_types(category, snapshot["wikitext"] or "")
    if item_type and (parsed.get("item_type") or "") != item_type:
        reasons.append("item type differs")
    if wiki_category and wiki_item_category(snapshot["wikitext"] or "") != wiki_category:
        reasons.append("wiki category differs")
    return ("matches" if not reasons else "differs"), reasons


def wiki_item_status(
    conn,
    item: str,
    description: str,
    sell_value,
    shops: list,
    places: list[str] | None = None,
    battle_loot: list[dict] | None = None,
) -> str:
    """Return missing, custom, differs, matches, or unchecked."""
    status, _reasons = item_wiki_compare(
        conn, item, description, sell_value, shops, places, battle_loot
    )
    return status


def _normalize_wiki_text(text: str) -> str:
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(line.rstrip() for line in lines).strip()


def wiki_move_status(conn, title: str, proposed: str) -> str:
    """Return missing, custom, differs, matches, or unchecked for a move page."""
    snapshot = cached_item(conn, title)
    if snapshot is None:
        return "unchecked"
    if snapshot["missing"]:
        return "missing"
    current = snapshot["wikitext"] or ""
    if current.strip() and "{{MoveInfobox" not in current:
        return "custom"
    if _normalize_wiki_text(current) == _normalize_wiki_text(proposed):
        return "matches"
    return "differs"


def wiki_pokemon_status(conn, title: str, proposed: str) -> str:
    """Return missing, differs, matches, or unchecked for a Pokémon page."""
    snapshot = cached_item(conn, title)
    if snapshot is None:
        return "unchecked"
    if snapshot["missing"]:
        return "missing"
    if _normalize_wiki_text(snapshot["wikitext"]) == _normalize_wiki_text(proposed):
        return "matches"
    return "differs"


def wiki_pokemon_diff_reasons(conn, title: str, proposed: str) -> list[str]:
    snapshot = cached_item(conn, title)
    if snapshot is None:
        return ["wiki text has not been checked yet"]
    if snapshot["missing"]:
        return ["wiki page is missing"]
    current = snapshot["wikitext"] or ""
    reasons = []
    if "{{MainGameNotice}}" in current or "{{RedactBlock}}" in current:
        reasons.append("wiki page still has main game data")
    if _normalize_wiki_text(current) != _normalize_wiki_text(proposed):
        changed = changed_wiki_parts(current, proposed)
        if changed:
            more = f" and {len(changed) - 8} more" if len(changed) > 8 else ""
            reasons.append("differs in " + ", ".join(changed[:8]) + more + ".")
        else:
            reasons.append("wiki page differs from the grabber draft")
    return reasons


_WIKI_FIELD_LABELS = {
    "ndex": "No.", "name": "Name", "prev": "Neighbor pages", "next": "Neighbor pages",
    "type1": "Type", "type2": "Type", "species": "Category",
    "gender_m": "Gender", "gender_f": "Gender", "evolution": "Evolution",
    "height_m": "Height", "height_ft": "Height", "weight_kg": "Weight", "weight_lbs": "Weight",
    "ability1": "Abilities", "ability2": "Abilities", "hidden_ability": "Hidden ability",
}


def _wiki_parts(text: str) -> dict[str, str]:
    parts: dict[str, list[str]] = {}
    section, in_box = "Intro", False
    for raw in _normalize_wiki_text(text).split("\n"):
        line = raw.strip()
        if not line:
            continue
        heading = re.fullmatch(r"(=+)\s*(.+?)\s*=+", line)
        if heading:
            section = heading.group(2)
            parts.setdefault(section, [])
            continue
        label = section
        if section == "Intro" and line.startswith("{{") and not line.endswith("}}"):
            in_box = True
            continue
        if in_box:
            if line == "}}":
                in_box = False
                continue
            field = re.match(r"\|\s*([\w ]+?)\s*=", line)
            if field:
                key = field.group(1)
                label = _WIKI_FIELD_LABELS.get(key, key.replace("_", " ").capitalize())
        elif section == "Stats":
            stat = re.match(r"\*\s*(EV yield|Catch rate):", line)
            if stat:
                label = stat.group(1)
        parts.setdefault(label, []).append(line)
    return {label: "\n".join(lines) for label, lines in parts.items() if lines}


def changed_wiki_parts(current: str, proposed: str) -> list[str]:
    """Name the infobox fields and sections that differ between two pages."""
    old, new = _wiki_parts(current), _wiki_parts(proposed)
    labels = list(new) + [label for label in old if label not in new]
    return [label for label in labels if old.get(label) != new.get(label)]


def wiki_diff_reasons(
    conn,
    item: str,
    description: str,
    sell_value,
    shops: list,
    places: list[str] | None = None,
    battle_loot: list[dict] | None = None,
) -> list[str]:
    _status, reasons = item_wiki_compare(
        conn, item, description, sell_value, shops, places, battle_loot
    )
    return reasons


def _shop_key(shops: list) -> list[tuple[str, int | None]]:
    rows = []
    for shop in parse_shops(shops):
        rows.append((shop["store"].casefold(), shop.get("cost")))
    return sorted(rows)


def wiki_image_urls(filenames: list[str]) -> dict[str, str]:
    """Return download URLs for wiki File: pages, keyed by casefolded file name."""
    wanted = []
    seen = set()
    for name in filenames:
        cleaned = " ".join(str(name or "").split())
        key = cleaned.casefold()
        if not cleaned or key in seen:
            continue
        seen.add(key)
        wanted.append(cleaned)
    found: dict[str, str] = {}
    for start in range(0, len(wanted), 40):
        chunk = wanted[start:start + 40]
        payload = _get({
            "action": "query",
            "prop": "imageinfo",
            "iiprop": "url",
            "titles": "|".join(f"File:{name}" for name in chunk),
            "format": "json",
            "formatversion": "2",
        })
        for page in payload.get("query", {}).get("pages", []):
            if page.get("missing"):
                continue
            title = str(page.get("title") or "")
            filename = title[5:] if title.lower().startswith("file:") else title
            info = (page.get("imageinfo") or [{}])[0]
            url = str(info.get("url") or "")
            if filename and url:
                found[filename.casefold()] = url
    return found


def download_wiki_bytes(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            return response.read()
    except urllib.error.URLError:
        return b""


def _get(params: dict) -> dict:
    url = API + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach the wiki: {exc.reason}") from exc
