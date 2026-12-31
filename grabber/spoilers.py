"""Hide items and Pokémon the player has not encountered yet."""

from __future__ import annotations

import json
import sqlite3

from grabber.store import connection_state, get_setting, player_mode, set_setting, utc_now

JOURNAL_MODE = "journal"
WIKI_MODE = "wiki"
HIDE_SPOILERS_KEY = "hide_spoilers"
PLAYER_VIEW_KEY = "player_view"
HOLD_BACK_SPOILERS_KEY = "hold_back_spoilers"


def ensure_spoiler_tables(conn: sqlite3.Connection) -> None:
    if connection_state(conn).get("spoiler_tables_ready"):
        return
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS encountered (
            kind TEXT NOT NULL,
            name TEXT NOT NULL,
            encountered_at TEXT NOT NULL,
            PRIMARY KEY (kind, name)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS spoiler_tags (
            kind TEXT NOT NULL,
            name TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT '',
            tagged_at TEXT NOT NULL,
            PRIMARY KEY (kind, name)
        )
        """
    )
    connection_state(conn)["spoiler_tables_ready"] = True


def hide_spoilers(conn) -> bool:
    return get_setting(conn, HIDE_SPOILERS_KEY, "1") != "0"


def set_hide_spoilers(conn, hidden: bool) -> None:
    set_setting(conn, HIDE_SPOILERS_KEY, "1" if hidden else "0")


def player_view(conn) -> str:
    view = get_setting(conn, PLAYER_VIEW_KEY, JOURNAL_MODE)
    return WIKI_MODE if view == WIKI_MODE else JOURNAL_MODE


def set_player_view(conn, view: str) -> None:
    set_setting(conn, PLAYER_VIEW_KEY, WIKI_MODE if view == WIKI_MODE else JOURNAL_MODE)


def journal_mode(conn) -> bool:
    return player_mode(conn) and player_view(conn) == JOURNAL_MODE


def wiki_play_mode(conn) -> bool:
    return player_mode(conn) and player_view(conn) == WIKI_MODE


def hold_back_spoilers(conn) -> bool:
    return get_setting(conn, HOLD_BACK_SPOILERS_KEY, "1") != "0"


def set_hold_back_spoilers(conn, held: bool) -> None:
    set_setting(conn, HOLD_BACK_SPOILERS_KEY, "1" if held else "0")


def hide_unseen(conn) -> bool:
    """Journal mode always hides unseen entries. Wiki and Editor modes follow Hide Spoilers."""
    if journal_mode(conn):
        return True
    return hide_spoilers(conn)


def mark_encountered(conn, kind: str, name: str, seen_at: str | None = None) -> None:
    ensure_spoiler_tables(conn)
    label = " ".join(str(name or "").split())
    group = " ".join(str(kind or "").split()).casefold()
    if not label or group not in {"item", "pokemon", "skill", "move"}:
        return
    encountered_names(conn, group)
    cached_names = connection_state(conn).get("encountered_sets") or {}
    if label.casefold() in cached_names.get(group, set()):
        return
    conn.execute(
        """
        INSERT INTO encountered (kind, name, encountered_at)
        VALUES (?, ?, ?)
        ON CONFLICT(kind, name) DO NOTHING
        """,
        (group, label, (seen_at or utc_now()).strip()),
    )
    conn.execute(
        "DELETE FROM spoiler_tags WHERE kind = ? AND name = ? COLLATE NOCASE",
        (group, label),
    )
    state = connection_state(conn)
    cached = state.get("encountered_sets")
    if isinstance(cached, dict):
        cached.setdefault(group, set()).add(label.casefold())
    else:
        state.pop("encountered_sets", None)
    spoilers = state.get("spoiler_sets")
    if isinstance(spoilers, dict):
        spoilers.get(group, set()).discard(label.casefold())
    else:
        state.pop("spoiler_sets", None)


def rename_encountered(conn, kind: str, old: str, new: str) -> None:
    """Move an entry's encountered record and spoiler tag to its new name."""
    ensure_spoiler_tables(conn)
    old, new = " ".join(old.split()), " ".join(new.split())
    seen = conn.execute(
        "SELECT encountered_at FROM encountered WHERE kind = ? AND name = ? COLLATE NOCASE", (kind, old)
    ).fetchone()
    tag = conn.execute(
        "SELECT source, tagged_at FROM spoiler_tags WHERE kind = ? AND name = ? COLLATE NOCASE", (kind, old)
    ).fetchone()
    for table in ("encountered", "spoiler_tags"):
        conn.execute(f"DELETE FROM {table} WHERE kind = ? AND name = ? COLLATE NOCASE", (kind, old))
    known = conn.execute(
        "SELECT 1 FROM encountered WHERE kind = ? AND name = ? COLLATE NOCASE", (kind, new)
    ).fetchone()
    if seen:
        if not known:
            conn.execute("INSERT INTO encountered (kind, name, encountered_at) VALUES (?, ?, ?)", (kind, new, seen[0]))
        conn.execute("DELETE FROM spoiler_tags WHERE kind = ? AND name = ? COLLATE NOCASE", (kind, new))
    elif tag and not known:
        tagged = conn.execute(
            "SELECT 1 FROM spoiler_tags WHERE kind = ? AND name = ? COLLATE NOCASE", (kind, new)
        ).fetchone()
        if not tagged:
            conn.execute(
                "INSERT INTO spoiler_tags (kind, name, source, tagged_at) VALUES (?, ?, ?, ?)",
                (kind, new, tag[0], tag[1]),
            )
    state = connection_state(conn)
    state.pop("encountered_sets", None)
    state.pop("spoiler_sets", None)


def encountered_names(conn, kind: str) -> set[str]:
    ensure_spoiler_tables(conn)
    state = connection_state(conn)
    cached = state.get("encountered_sets")
    if not isinstance(cached, dict):
        cached = {}
        for row in conn.execute("SELECT kind, name FROM encountered"):
            cached.setdefault(row["kind"], set()).add(str(row["name"]).casefold())
        state["encountered_sets"] = cached
    return set(cached.get(kind, set()))


def is_encountered(conn, kind: str, name: str) -> bool:
    label = " ".join(str(name or "").split())
    if not label:
        return False
    encountered_names(conn, kind)
    cached = connection_state(conn).get("encountered_sets") or {}
    return label.casefold() in cached.get(kind, set())


def tag_spoiler(conn, kind: str, name: str, source: str = "import") -> None:
    """Mark imported or starter data as a spoiler until this player encounters it."""
    ensure_spoiler_tables(conn)
    label = " ".join(str(name or "").split())
    group = " ".join(str(kind or "").split()).casefold()
    if not label or group not in {"item", "pokemon", "move"}:
        return
    if _already_known(conn, group, label):
        clear_spoiler(conn, group, label)
        return
    conn.execute(
        """
        INSERT INTO spoiler_tags (kind, name, source, tagged_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(kind, name) DO UPDATE SET
            source = CASE WHEN spoiler_tags.source = '' THEN excluded.source ELSE spoiler_tags.source END
        """,
        (group, label, " ".join(str(source or "").split()), utc_now()),
    )
    connection_state(conn).pop("spoiler_sets", None)


def clear_spoiler(conn, kind: str, name: str) -> None:
    ensure_spoiler_tables(conn)
    label = " ".join(str(name or "").split())
    group = " ".join(str(kind or "").split()).casefold()
    if not label or not group:
        return
    conn.execute(
        "DELETE FROM spoiler_tags WHERE kind = ? AND name = ? COLLATE NOCASE",
        (group, label),
    )
    connection_state(conn).pop("spoiler_sets", None)


def is_spoiler(conn, kind: str, name: str, record: dict | None = None) -> bool:
    """True when this entry has not been encountered in the player's own game."""
    group = " ".join(str(kind or "").split()).casefold()
    label = " ".join(str(name or "").split())
    if not label:
        return False
    if group == "move":
        return False
    if group == "item":
        return not item_seen_in_game(conn, label)
    if group == "skill":
        return False
    return not is_encountered(conn, group, label)


def item_seen_in_game(conn, name: str) -> bool:
    """True when this item was scanned, bought, harvested, or otherwise seen in play."""
    label = " ".join(str(name or "").split())
    if not label:
        return False
    if is_encountered(conn, "item", label):
        return True
    from grabber.shop_stock import is_shop_catalog_item

    if is_shop_catalog_item(label):
        return True
    row = conn.execute(
        """
        SELECT first_seen_at, shops, thumbnail_source
        FROM item_info WHERE item = ? COLLATE NOCASE
        """,
        (label,),
    ).fetchone()
    if row is None:
        return False
    if str(row["first_seen_at"] or "").strip():
        return True
    # Sellers alone prove nothing, since wiki imports fill them in. Scans and
    # hand-added sellers mark the item seen themselves.
    return str(row["thumbnail_source"] or "").strip().casefold() in {"scan", "user"}


def spoiler_names(conn, kind: str) -> set[str]:
    ensure_spoiler_tables(conn)
    state = connection_state(conn)
    cached = state.get("spoiler_sets")
    if not isinstance(cached, dict):
        cached = {}
        for row in conn.execute("SELECT kind, name FROM spoiler_tags"):
            cached.setdefault(row["kind"], set()).add(str(row["name"]).casefold())
        state["spoiler_sets"] = cached
    return set(cached.get(kind, set()))


def visible_item(conn, name: str) -> bool:
    return (not hide_unseen(conn)) or not is_spoiler(conn, "item", name)


def visible_pokemon(conn, name: str) -> bool:
    return (not hide_unseen(conn)) or not is_spoiler(conn, "pokemon", name)


def visible_skill(conn, name: str) -> bool:
    """Skills stay visible. The Skill Book and the official site already list them."""
    return True


def visible_move(conn, record: dict) -> bool:
    """Move lists stay visible. Spoilers only keep the Items and Pokémon tabs short."""
    return True


def move_known(conn, record: dict) -> bool:
    name = record.get("name") or record.get("identifier") or ""
    if is_encountered(conn, "move", name):
        return True
    learners = record.get("learners") or {}
    seen = encountered_names(conn, "pokemon")
    for row in (learners.get("level_up") or []) + (learners.get("tm") or []):
        species = str(row.get("species") or "").casefold()
        if species and species in seen:
            return True
    return False


def backfill_spoilers(conn) -> int:
    """Tag catalog rows that this player has not encountered yet."""
    ensure_spoiler_tables(conn)
    before = conn.execute("SELECT COUNT(*) FROM spoiler_tags").fetchone()[0]
    for row in conn.execute("SELECT item FROM item_info"):
        tag_spoiler(conn, "item", row["item"], "catalog")
    for row in conn.execute("SELECT species FROM pokedex_info"):
        tag_spoiler(conn, "pokemon", row["species"], "catalog")
    clear_skill_spoilers(conn)
    clear_move_spoilers(conn)
    conn.commit()
    after = conn.execute("SELECT COUNT(*) FROM spoiler_tags").fetchone()[0]
    return max(0, after - before)


def clear_skill_spoilers(conn) -> None:
    """Drop skill spoiler tags. Skills are public in the game and on the official site."""
    ensure_spoiler_tables(conn)
    conn.execute("DELETE FROM spoiler_tags WHERE kind = 'skill'")
    connection_state(conn).pop("spoiler_sets", None)


def clear_move_spoilers(conn) -> None:
    """Drop move spoiler tags. Move Sets stay visible."""
    ensure_spoiler_tables(conn)
    conn.execute("DELETE FROM spoiler_tags WHERE kind = 'move'")
    connection_state(conn).pop("spoiler_sets", None)


def _already_known(conn, kind: str, name: str) -> bool:
    if kind == "move":
        from grabber.moves import move_record

        return move_known(conn, move_record(conn, name))
    if kind == "item":
        return item_seen_in_game(conn, name)
    return is_encountered(conn, kind, name)


def backfill_encountered(conn) -> int:
    """Mark entries already seen in this player's logs, scans, and harvests."""
    ensure_spoiler_tables(conn)
    before = conn.execute("SELECT COUNT(*) FROM encountered").fetchone()[0]
    for row in conn.execute("SELECT item, first_seen_at FROM item_info WHERE first_seen_at IS NOT NULL AND first_seen_at != ''"):
        mark_encountered(conn, "item", row["item"], row["first_seen_at"])
    # Once, keep items that an older version showed only because they had sellers.
    legacy_shops = get_setting(conn, "shop_items_migrated", "") != "1"
    for row in conn.execute(
        """
        SELECT item, first_seen_at, shops, thumbnail_source
        FROM item_info
        """
    ):
        source = str(row["thumbnail_source"] or "").strip().casefold()
        shops = str(row["shops"] or "").strip()
        if source in {"scan", "user"} or (legacy_shops and shops not in {"", "[]"}):
            mark_encountered(conn, "item", row["item"], row["first_seen_at"] or None)
    for row in conn.execute(
        """
        SELECT kind, subject, fields_json, created_at, status
        FROM events
        WHERE status IN ('raw', 'confirmed', 'user')
        """
    ):
        _mark_event(conn, row)
    if legacy_shops:
        set_setting(conn, "shop_items_migrated", "1")
    conn.commit()
    after = conn.execute("SELECT COUNT(*) FROM encountered").fetchone()[0]
    return max(0, after - before)


def note_event_encounters(conn, kind: str, subject: str, fields: dict | None, seen_at: str | None = None) -> None:
    _mark_event(
        conn,
        {
            "kind": kind,
            "subject": subject,
            "fields_json": json.dumps(fields or {}, ensure_ascii=False),
            "created_at": seen_at or utc_now(),
            "status": "raw",
        },
    )


def _mark_event(conn, row) -> None:
    kind = row["kind"] if not isinstance(row, dict) else row.get("kind")
    subject = row["subject"] if not isinstance(row, dict) else row.get("subject")
    created = row["created_at"] if not isinstance(row, dict) else row.get("created_at")
    raw = row["fields_json"] if not isinstance(row, dict) else row.get("fields_json")
    try:
        fields = json.loads(raw or "{}")
    except (TypeError, json.JSONDecodeError):
        fields = {}
    if not isinstance(fields, dict):
        fields = {}
    if kind == "tracker":
        lifetime = int(fields.get("lifetime_encounters") or 0)
        if lifetime > 0 and subject:
            mark_encountered(conn, "pokemon", subject, created)
        return
    if kind == "battle":
        for species in fields.get("wild_species") or fields.get("wild_seen") or []:
            if species:
                mark_encountered(conn, "pokemon", str(species), created)
        item = str(fields.get("item") or "").strip()
        if item:
            mark_encountered(conn, "item", item, created)
        return
    if kind == "xp":
        skill = str(fields.get("skill") or subject or "").strip()
        if skill:
            mark_encountered(conn, "skill", skill, created)
        for drop in fields.get("drops") or fields.get("items") or []:
            if isinstance(drop, dict) and drop.get("item"):
                mark_encountered(conn, "item", str(drop["item"]), created)
            elif isinstance(drop, str) and drop.strip():
                mark_encountered(conn, "item", drop, created)
        item = str(fields.get("item") or "").strip()
        if item:
            mark_encountered(conn, "item", item, created)
