"""Live grabber data and watch loop for the web window."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from grabber import __version__
from grabber.hotkey import (
    DEFAULT_ITEM_SCAN_HOTKEY,
    DEFAULT_POKEDEX_SCAN_HOTKEY,
    DEFAULT_SCREENSHOT_HOTKEY,
)
from grabber.items import _item_is_new, average_xp_per_hour, item_found_record, item_log_entries, named_place, parse_shops
from grabber.wiki_cache import wiki_cache_map
from grabber.review import item_review_flags, move_review_flags
from grabber.paths import data_dir, readme_path
from grabber.spoilers import HIDE_SPOILERS_KEY, JOURNAL_MODE, PLAYER_VIEW_KEY, WIKI_MODE, player_view
from grabber.store import (
    EDITOR_MODE,
    PLAYER_MODE,
    app_mode,
    connect,
    get_setting,
    picture_retention_key,
    player_mode,
    preserve_editor_photos,
)
from grabber.wiki_auth import saved_username

_SAFE_SKILL = re.compile(r"[^\w .()-]+", re.UNICODE)


def _skill_thumb(db_path: Path, skill: str) -> Path:
    safe = _SAFE_SKILL.sub("", skill or "").strip() or "skill"
    return Path(db_path).parent / "skill_thumbs" / f"{safe}.png"


def _json_fields(raw: str) -> dict:
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _file_url(path: str | Path | None) -> str:
    if not path:
        return ""
    file_path = Path(path)
    if not file_path.is_file():
        return ""
    return file_path.resolve().as_uri()


def _ago(stamp: str) -> str:
    text = (stamp or "").strip()
    if not text:
        return ""
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    seconds = max(0, int((datetime.now(timezone.utc) - when).total_seconds()))
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{seconds // 60} min ago"
    if seconds < 86400:
        hours = seconds // 3600
        return f"{hours} hour ago" if hours == 1 else f"{hours} hours ago"
    days = seconds // 86400
    return f"{days} day ago" if days == 1 else f"{days} days ago"


class HudZoneCheck:
    """Require a matching HUD reading on the first fact of each visit."""

    def __init__(self) -> None:
        self.verified_visit: tuple[int, str] | None = None
        self.hud = ""
        self.read_at = 0.0

    def observe(self, name: str, read_at: float) -> None:
        self.hud = name.casefold()
        self.read_at = read_at
        if self.hud and self.verified_visit and self.hud != self.verified_visit[1]:
            self.verified_visit = None

    def matches(self, conn) -> bool:
        from grabber.pokemon import latest_area
        from grabber.wiki_index import place_title

        row = conn.execute("SELECT MAX(id) FROM events WHERE kind = 'location'").fetchone()
        area = place_title(latest_area(conn), {}).casefold()
        visit = (row[0], area)
        if not area:
            return False
        if self.verified_visit == visit:
            return True  # Combat can hide the HUD after a verified entry.
        if not self.hud or time.monotonic() - self.read_at > 4 or self.hud != area:
            return False
        self.verified_visit = visit
        return True


class WebSession:
    """Open the grabber database for the live web window."""

    def __init__(self, db_path: Path, out_dir: Path, client: Path | None, *, live: bool = True):
        self.db_path = Path(db_path)
        self.out_dir = Path(out_dir)
        self.client = Path(client) if client else None
        self.media_mode = "file"
        self.live = live
        self._lock = threading.Lock()
        self.conn = self._open()
        self.watching = False
        self.watch_xp = get_setting(self.conn, "watch_xp", "1") != "0"
        self._watch_message = "Ready."
        self.watch_seq = 0
        self.action_busy = False
        self._last_status: dict | None = None
        self._watch_stop = threading.Event()
        self._watch_thread: threading.Thread | None = None
        self._xp_watch = None
        self._zone_check = HudZoneCheck()
        self._index: dict[str, str] = {}
        self.restart_requested = False
        self.item_scan_on = False
        self.skill_scan_on = False
        self.pokedex_scan_on = False
        self._scan_stop = threading.Event()
        self._scan_thread: threading.Thread | None = None
        self._item_scan_last = ""
        self._skill_scan_last = ""
        self._pokedex_scan_last = ""
        self._hotkeys: dict[str, object] = {}
        if self.live:
            self._prepare_live()
            self.set_watching(True)
            self.start_hotkeys()

    @property
    def watch_message(self) -> str:
        return self._watch_message

    @watch_message.setter
    def watch_message(self, message: str) -> None:
        # Bump even when the text is unchanged so a second identical scan is visible.
        self._watch_message = message
        self.watch_seq += 1

    def _open(self) -> sqlite3.Connection:
        return connect(self.db_path, check_same_thread=False)

    def _prepare_live(self) -> None:
        from grabber.battles import refresh_battles
        from grabber.items import (
            backfill_harvest_locations,
            backfill_loot_thumbnails,
            clean_shop_stores,
            fill_base_thumbnails_from_quality,
            keep_item_thumbnails,
        )
        from grabber.pokemon import (
            backfill_tracker_locations,
            drop_johto_tracker_rows,
            reject_settlement_pokemon_rows,
        )
        from grabber.screenshot import drop_unreferenced_pictures
        from grabber.store import backfill_editor_picture_marks, confirm_session_rows
        from grabber.wiki_index import title_index

        backfill_harvest_locations(self.conn)
        backfill_tracker_locations(self.conn)
        drop_johto_tracker_rows(self.conn)
        reject_settlement_pokemon_rows(self.conn)
        drop_unreferenced_pictures(self.conn, self.db_path.parent / "screenshots")
        keep_item_thumbnails(self.conn, self.db_path)
        backfill_loot_thumbnails(self.conn, self.db_path)
        keep_item_thumbnails(self.conn, self.db_path)
        fill_base_thumbnails_from_quality(self.conn, self.db_path)
        backfill_editor_picture_marks(self.conn)
        confirm_session_rows(self.conn)
        clean_shop_stores(self.conn)
        refresh_battles(self.conn)
        self.conn.commit()
        self._index = title_index(self.conn)

    def close(self) -> None:
        self.set_watching(False)
        self._stop_scans()
        self._stop_hotkeys()
        with self._lock:
            self.conn.close()

    def start_hotkeys(self) -> None:
        from grabber.hotkey import (
            DEFAULT_ITEM_SCAN_HOTKEY,
            DEFAULT_POKEDEX_SCAN_HOTKEY,
            DEFAULT_SCREENSHOT_HOTKEY,
            GlobalHotkey,
        )

        if not self.live:
            return
        self._stop_hotkeys()
        specs = (
            ("screenshot", "screenshot_hotkey", DEFAULT_SCREENSHOT_HOTKEY, self._hotkey_screenshot, 1),
            ("item_scan", "item_scan_hotkey", DEFAULT_ITEM_SCAN_HOTKEY, lambda: self.toggle_scan("item"), 2),
            ("pokedex_scan", "pokedex_scan_hotkey", DEFAULT_POKEDEX_SCAN_HOTKEY, lambda: self.toggle_scan("pokedex"), 3),
        )
        for which, setting, default, callback, hotkey_id in specs:
            binding = get_setting(self.conn, setting, default).strip()
            if not binding:
                continue
            hotkey = GlobalHotkey(
                binding,
                callback,
                lambda message: setattr(self, "watch_message", message),
                hotkey_id=hotkey_id,
                thread_name=f"{which}-hotkey",
            )
            hotkey.start()
            self._hotkeys[which] = hotkey

    def _stop_hotkeys(self) -> None:
        for hotkey in self._hotkeys.values():
            try:
                hotkey.stop()
            except Exception:
                pass
        self._hotkeys = {}

    def _hotkey_screenshot(self) -> None:
        from datetime import datetime

        from grabber.screenshot import capture
        from grabber.store import insert_event
        from grabber.wiki_index import canonical_title

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        dest = self.db_path.parent / "screenshots" / f"{stamp}-hotkey.png"
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            capture(dest)
            with self._lock:
                insert_event(
                    self.conn,
                    patch="2026-12 public test",
                    session_file=None,
                    kind="note",
                    subject=canonical_title("Screenshot", self._index) if self._index else "Screenshot",
                    summary="Hotkey screenshot",
                    fields={"screenshot": str(dest)},
                    evidence=str(dest),
                    status="user",
                    fingerprint=f"hotkey:{stamp}",
                )
                self.conn.commit()
            self.watch_message = "Saved a hotkey screenshot."
        except Exception as exc:  # noqa: BLE001
            self.watch_message = f"Screenshot failed: {exc}"

    def toggle_scan(self, kind: str) -> dict:
        kind = (kind or "").strip()
        if kind not in {"item", "skill", "pokedex"}:
            return {"ok": False, "message": "Choose item, skill, or Pokédex scan."}
        current = {
            "item": self.item_scan_on,
            "skill": self.skill_scan_on,
            "pokedex": self.pokedex_scan_on,
        }[kind]
        self._stop_scans()
        if current:
            self.watch_message = f"{kind} scan off."
            return {"ok": True, "message": self.watch_message, "item_scan": False, "skill_scan": False, "pokedex_scan": False}
        self.item_scan_on = kind == "item"
        self.skill_scan_on = kind == "skill"
        self.pokedex_scan_on = kind == "pokedex"
        self._item_scan_last = ""
        self._skill_scan_last = ""
        self._pokedex_scan_last = ""
        self._scan_stop.clear()
        self._scan_thread = threading.Thread(target=self._scan_loop, daemon=True)
        self._scan_thread.start()
        labels = {
            "item": "Item scan on. Mouse over a bank or inventory item, or select a shop item.",
            "skill": "Skill scan on. Open a skill, then show General Info or scroll Unlocks.",
            "pokedex": "Pokédex scan on. Open a Pokémon's details, then show Stats & Abilities, Moveset, and Evolution.",
        }
        self.watch_message = labels[kind]
        return {
            "ok": True,
            "message": self.watch_message,
            "item_scan": self.item_scan_on,
            "skill_scan": self.skill_scan_on,
            "pokedex_scan": self.pokedex_scan_on,
        }

    def _stop_scans(self) -> None:
        self.item_scan_on = False
        self.skill_scan_on = False
        self.pokedex_scan_on = False
        self._scan_stop.set()
        self._scan_thread = None

    def _scan_loop(self) -> None:
        while not self._scan_stop.is_set() and (self.item_scan_on or self.skill_scan_on or self.pokedex_scan_on):
            try:
                if self.item_scan_on:
                    self._poll_item_scan()
                    wait = 0.7
                elif self.skill_scan_on:
                    self._poll_skill_scan()
                    wait = 0.9
                else:
                    self._poll_pokedex_scan()
                    wait = 1.2
            except Exception as exc:  # noqa: BLE001
                self.watch_message = f"Scan error: {exc}"
                wait = 1.2
            if self._scan_stop.wait(wait):
                return

    def _poll_item_scan(self) -> None:
        from grabber.item_scan import read_hovered_item
        from grabber.items import fill_base_thumbnails_from_quality, remember_scanned_item, resolve_store_name

        found = read_hovered_item()
        if not found:
            self._item_scan_last = ""
            return
        name = str(found.get("item") or "")
        with self._lock:
            store = resolve_store_name(self.conn, str(found.get("store") or ""))
            buy_cost = found.get("buy_cost") if isinstance(found.get("buy_cost"), int) else None
            if found.get("shop_picture") and (not store or buy_cost is None):
                self._item_scan_last = ""
                return
            scan_key = name.casefold() if not store else f"{name.casefold()}@{store.casefold()}"
            if not name or scan_key == self._item_scan_last:
                return
            saved = remember_scanned_item(
                self.conn,
                self.db_path,
                name,
                str(found.get("description") or ""),
                found.get("icon"),
                str(found.get("category") or ""),
                found.get("value") if isinstance(found.get("value"), int) else None,
                store,
                buy_cost,
                bool(found.get("shop_picture")),
            )
            fill_base_thumbnails_from_quality(self.conn, self.db_path)
            self.conn.commit()
        self._item_scan_last = scan_key
        self.watch_message = f"Saved {saved} from {store}." if store else f"Saved {saved} from the item tooltip."

    def _poll_skill_scan(self) -> None:
        from grabber.skill_scan import read_open_skill
        from grabber.skills import save_skill_scan

        found = read_open_skill()
        if not found:
            self._skill_scan_last = ""
            return
        skill = str(found.get("skill") or "")
        view = str(found.get("view") or "")
        unlocks = found.get("unlocks") or []
        scan_key = skill.casefold() + "|" + view
        if view == "unlocks":
            scan_key += "|" + ",".join(f"{row.get('item')}:{row.get('level')}" for row in unlocks)
        elif view == "general":
            scan_key += "|" + str(found.get("general_info") or "")
        if not skill or scan_key == self._skill_scan_last:
            return
        with self._lock:
            saved = save_skill_scan(self.conn, found)
            self.conn.commit()
        self._skill_scan_last = scan_key
        if view == "unlocks":
            self.watch_message = f"Saved {len(unlocks)} unlock" + ("" if len(unlocks) == 1 else "s") + f" for {saved}."
        else:
            self.watch_message = f"Saved general info for {saved}."

    def _poll_pokedex_scan(self) -> None:
        from grabber.pokedex import save_pokedex_scan
        from grabber.pokedex_scan import read_open_pokedex

        found = read_open_pokedex()
        if not found:
            self._pokedex_scan_last = ""
            return
        species = str(found.get("species") or "")
        tab = str(found.get("tab") or "")
        if not species and not str(found.get("dex_number") or ""):
            return
        scan_key = "|".join(
            [
                species.casefold(),
                tab,
                str(found.get("dex_number") or ""),
                str(found.get("types") or ""),
                str(found.get("hp") or ""),
                str(found.get("ability") or ""),
                str(found.get("ability2") or ""),
                str(found.get("hidden_ability") or ""),
                str(found.get("catch_rate") or ""),
                str(found.get("ev_yield") or ""),
                str((found.get("moves") or {}).get("level_up") or ""),
                str((found.get("moves") or {}).get("tm") or ""),
                str(found.get("evolution") or ""),
            ]
        )
        if scan_key == self._pokedex_scan_last:
            return
        with self._lock:
            saved = save_pokedex_scan(self.conn, found)
            self.conn.commit()
        self._pokedex_scan_last = scan_key
        self.watch_message = f"Saved Pokédex scan for {saved}."

    def set_watching(self, enabled: bool) -> dict:
        enabled = bool(enabled) and self.live
        if enabled and not self.watching:
            from grabber.xp_watch import XpWatch

            self._watch_stop.clear()
            self._zone_check = HudZoneCheck()
            self._xp_watch = XpWatch()
            self._xp_watch.start()
            self.watching = True
            self._watch_thread = threading.Thread(target=self._watch_loop, daemon=True)
            self._watch_thread.start()
            self.watch_message = "Watching while playing."
        elif not enabled and self.watching:
            self.watching = False
            self._watch_stop.set()
            if self._xp_watch is not None:
                self._xp_watch.stop()
                self._xp_watch = None
            self.watch_message = "Watch stopped."
        return {"watching": self.watching, "message": self.watch_message}

    def set_watch_xp(self, enabled: bool) -> dict:
        from grabber.store import set_setting

        self.watch_xp = bool(enabled)
        with self._lock:
            set_setting(self.conn, "watch_xp", "1" if self.watch_xp else "0")
            self.conn.commit()
        return {"watch_xp": self.watch_xp, "watching": self.watching}

    def _watch_loop(self) -> None:
        if self._watch_stop.wait(1.5):
            return
        while not self._watch_stop.is_set() and self.watching:
            if self.action_busy:
                if self._watch_stop.wait(0.4):
                    return
                continue
            try:
                self._poll_once()
                if str(self.watch_message).startswith("Watch error:"):
                    self.watch_message = "Watching while playing."
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).casefold():
                    self.watch_message = f"Watch error: {exc}"
            except Exception as exc:  # noqa: BLE001
                self.watch_message = f"Watch error: {exc}"
            if self._watch_stop.wait(2):
                return

    def _poll_once(self) -> None:
        from grabber.battles import refresh_battles, store_battle_loot
        from grabber.ingest import watch_once
        from grabber.items import latest_map_place
        from grabber.pokemon import (
            drop_johto_tracker_rows,
            latest_area,
            reject_settlement_pokemon_rows,
            stamp_new_tracker_locations,
        )
        from grabber.screenshot import capture_for_events, capture_for_tracker_events
        from grabber.xp_watch import (
            attach_loot,
            attach_note,
            discard_shots,
            fill_xp,
            store_area,
            store_battles,
            store_xp,
        )

        new_ids = []
        taken = 0
        error = ""
        xp_notes = []
        with self._lock:
            if self.action_busy:
                return
            if self.client is None or not self.client.is_dir():
                self.watch_message = "Game client folder not found."
                return
            new_ids = watch_once(self.conn, self.client)
            tracker_ids = []
            for event_id in new_ids:
                row = self.conn.execute("SELECT kind, subject FROM events WHERE id = ?", (event_id,)).fetchone()
                if row is None:
                    continue
                if row["kind"] == "location":
                    # A reading cached before a map load cannot verify a return visit.
                    self._zone_check = HudZoneCheck()
                elif row["kind"] == "tracker" and row["subject"] != "Shiny log":
                    tracker_ids.append(event_id)
            place = latest_area(self.conn)
            if place and self._xp_watch is not None:
                self._xp_watch._tracker.area = place
            taken, error = capture_for_events(self.conn, new_ids, self.db_path.parent / "screenshots")
            tracker_taken, tracker_error = capture_for_tracker_events(
                self.conn, new_ids, self.db_path.parent / "screenshots"
            )
            taken += tracker_taken
            if tracker_error and not error:
                error = tracker_error
            xp_notes = []
            battles_changed = False
            if self._xp_watch is not None:
                folder = self.db_path.parent / "screenshots"
                for kind, *payload in self._xp_watch.drain(include_hud=True):
                    if kind == "hud":
                        self._zone_check.observe(*payload)
                        continue
                    if kind == "error":
                        self._zone_check.observe("", 0)
                        xp_notes.append(f"XP read error: {payload[0]}")
                        continue
                    if kind == "area":
                        parsed, shot = payload
                        interior = latest_map_place(self.conn)
                        hud_name = str(parsed.get("area") or "")
                        if interior and hud_name.casefold() != interior.casefold():
                            discard_shots([shot])
                            continue
                        if store_area(self.conn, parsed, shot, folder, self._index):
                            xp_notes.append(parsed["summary"])
                        continue
                    if not self.watch_xp:
                        if kind in {"battle", "battle_loot"}:
                            discard_shots([payload[1]])
                        else:
                            discard_shots(payload[1])
                        continue
                    if kind == "battle":
                        events, shot = payload
                        if store_battles(
                            self.conn, events, shot, folder, self._index,
                            zone_verified=self._zone_check.matches(self.conn),
                        ):
                            battles_changed = True
                            xp_notes.extend(event["summary"] for event in events)
                        continue
                    if kind == "battle_loot":
                        drops, shot, species = payload
                        stored = store_battle_loot(
                            self.conn, drops, shot, folder, species, self._index,
                            zone_verified=self._zone_check.matches(self.conn),
                        )
                        if stored:
                            battles_changed = True
                            xp_notes.extend(stored)
                        continue
                    parsed, images = payload
                    if kind == "xp_note":
                        stored = attach_note(self.conn, parsed, images, folder)
                    elif kind == "xp_loot":
                        stored = attach_loot(self.conn, parsed, images, folder)
                    elif kind == "xp_fill":
                        stored = fill_xp(self.conn, parsed, images, folder)
                    else:
                        parsed["location_unverified"] = not self._zone_check.matches(self.conn)
                        stored = store_xp(self.conn, parsed, images, folder, self._index)
                    if stored:
                        xp_notes.append(parsed["summary"])
            if new_ids:
                if tracker_ids:
                    stamp_new_tracker_locations(self.conn, tracker_ids, zone_verified=self._zone_check.matches(self.conn))
                drop_johto_tracker_rows(self.conn)
            if battles_changed:
                refresh_battles(self.conn)
            if new_ids or battles_changed:
                reject_settlement_pokemon_rows(self.conn)
            self.conn.commit()
        if new_ids or taken or error or xp_notes:
            message = f"Watch added {len(new_ids)} facts."
            if taken:
                message += f" Saved {taken} screenshot(s)."
            if error:
                message += f" Screenshot error: {error}"
            if xp_notes:
                message = xp_notes[-1]
            self.watch_message = message

    def media_url(self, path: str | Path | None) -> str:
        file_path = Path(path) if path else None
        if file_path is None or not file_path.is_file():
            return ""
        resolved = file_path.resolve()
        if self.media_mode == "http":
            return "/media?path=" + resolved.as_posix()
        return resolved.as_uri()

    def allowed_media(self, raw: str) -> Path | None:
        try:
            path = Path(raw).resolve()
        except OSError:
            return None
        roots = [self.db_path.parent.resolve(), data_dir().resolve()]
        if not path.is_file():
            return None
        for root in roots:
            try:
                path.relative_to(root)
                return path
            except ValueError:
                continue
        return None

    def _table(self, name: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (name,),
        ).fetchone()
        return row is not None

    def _hide_unseen(self) -> bool:
        if player_mode(self.conn) and get_setting(self.conn, PLAYER_VIEW_KEY, JOURNAL_MODE) != WIKI_MODE:
            return True
        return get_setting(self.conn, HIDE_SPOILERS_KEY, "1") != "0"

    def _encountered(self, kind: str) -> set[str]:
        if not self._table("encountered"):
            return set()
        return {
            str(row["name"]).casefold()
            for row in self.conn.execute("SELECT name FROM encountered WHERE kind = ?", (kind,))
        }

    def _item_visible(self, name: str, row: sqlite3.Row | None = None) -> bool:
        if not self._hide_unseen():
            return True
        label = " ".join((name or "").split())
        if not label:
            return False
        seen = getattr(self, "_seen_items", None)
        if seen is None:
            seen = self._encountered("item")
        if label.casefold() in seen:
            return True
        if row is None:
            row = self.conn.execute(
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
        if str(row["thumbnail_source"] or "").strip().casefold() in {"scan", "user"}:
            return True
        shops = str(row["shops"] or "").strip()
        return shops not in {"", "[]"}

    def _pokemon_visible(self, name: str) -> bool:
        if not self._hide_unseen():
            return True
        seen = getattr(self, "_seen_pokemon", None)
        if seen is None:
            seen = self._encountered("pokemon")
        return " ".join((name or "").split()).casefold() in seen

    def _learnset_entries(self):
        if not self._table("pokedex_info"):
            return
        for row in self.conn.execute("SELECT species, moves_json FROM pokedex_info"):
            species = str(row["species"] or "").strip()
            try:
                moves = json.loads(row["moves_json"] or "{}")
            except json.JSONDecodeError:
                continue
            if not isinstance(moves, dict):
                continue
            for group in ("level_up", "tm"):
                for entry in moves.get(group) or []:
                    if not isinstance(entry, dict):
                        continue
                    move = " ".join(str(entry.get("move") or "").split()).casefold()
                    if move and species:
                        yield move, species, group, entry

    def _move_learners(self) -> dict[str, set[str]]:
        found: dict[str, set[str]] = {}
        for move, species, _, _ in self._learnset_entries():
            found.setdefault(move, set()).add(species.casefold())
        return found

    def _move_visible(self, name: str, learners: dict[str, set[str]], seen_pokemon: set[str], seen_moves: set[str]) -> bool:
        if not self._hide_unseen():
            return True
        key = " ".join((name or "").split()).casefold()
        if key in seen_moves:
            return True
        return bool(learners.get(key, set()) & seen_pokemon)

    def status(self) -> dict:
        if self.action_busy and self._last_status is not None:
            payload = dict(self._last_status)
            payload["watch_message"] = self.watch_message
            payload["watch_seq"] = self.watch_seq
            return payload
        with self._lock:
            # total_changes covers this connection; data_version covers other writers.
            revision = f"{self.conn.total_changes}:{self.conn.execute('PRAGMA data_version').fetchone()[0]}"
            counts = {"events": 0, "raw": 0, "confirmed": 0, "user": 0, "rejected": 0}
            kinds: dict[str, int] = {}
            for row in self.conn.execute("SELECT kind, status, COUNT(*) AS n FROM events GROUP BY kind, status"):
                counts["events"] += row["n"]
                counts[row["status"]] = counts.get(row["status"], 0) + row["n"]
                kinds[row["kind"]] = kinds.get(row["kind"], 0) + row["n"]
            wiki_pages = self.conn.execute("SELECT COUNT(*) FROM wiki_pages").fetchone()[0] if self._table("wiki_pages") else 0
            wiki_updated = ""
            if wiki_pages:
                stamp = self.conn.execute("SELECT MAX(fetched_at) FROM wiki_pages").fetchone()[0]
                wiki_updated = _ago(stamp or "")
            progress = self._progress_counts()
            items = progress["items"]
            skills = progress["skills"]
            pokemon = progress["pokemon"]
            moves = progress["moves"]
            locations = progress["locations"]
            skill_ready = progress["skills_ready"]
            item_ready = progress["items_ready"]
            pokemon_ready = progress["pokemon_ready"]
            db_size = self.db_path.stat().st_size if self.db_path.is_file() else 0
            payload = {
                "version": __version__,
                "revision": revision,
                "test_mode": False,
                "read_only": False,
                "watching": self.watching,
                "watch_message": self.watch_message,
                "watch_seq": self.watch_seq,
                "live": self.live,
                "player_mode": player_mode(self.conn),
                "item_scan": self.item_scan_on,
                "skill_scan": self.skill_scan_on,
                "pokedex_scan": self.pokedex_scan_on,
                "app_mode": app_mode(self.conn),
                "player_mode": player_mode(self.conn),
                "hide_spoilers": get_setting(self.conn, HIDE_SPOILERS_KEY, "1") != "0",
                "hide_locations": get_setting(self.conn, "hide_locations", "0") == "1",
                "hide_sessions": get_setting(self.conn, "hide_sessions", "0") == "1",
                "wiki_pages": wiki_pages,
                "wiki_updated": wiki_updated or "not cached",
                "wiki_online": wiki_pages > 0,
                "db_path": str(self.db_path),
                "db_size": db_size,
                "db_size_label": f"{db_size / (1024 * 1024):.0f} MB",
                "client": str(self.client) if self.client else "",
                "counts": counts,
                "kinds": kinds,
                "catalogs": {
                    "items": items,
                    "skills": skills,
                    "pokemon": pokemon,
                    "moves": moves,
                    "locations": locations,
                },
                "progress": {
                    "pokemon": _percent(pokemon_ready, pokemon),
                    "skills": _percent(skill_ready, skills),
                    "items": _percent(item_ready, items),
                    "locations": min(100, locations),
                    "pokemon_ready": pokemon_ready,
                    "skills_ready": skill_ready,
                    "items_ready": item_ready,
                },
                "recent_logs": self._log_rows("all", "all", "", 8, respect_hidden=True),
            }
            self._last_status = payload
            return payload

    def list_logs(self, options: dict | None = None) -> list[dict]:
        options = options or {}
        with self._lock:
            hide_locations = options.get("hide_locations")
            hide_sessions = options.get("hide_sessions")
            return self._log_rows(
                str(options.get("status") or "all"),
                str(options.get("kind") or "all"),
                str(options.get("search") or ""),
                int(options.get("limit") or 250),
                respect_hidden=bool(options.get("respect_hidden", True)),
                hide_locations=None if hide_locations is None else bool(hide_locations),
                hide_sessions=None if hide_sessions is None else bool(hide_sessions),
                event_id=options.get("event_id"),
            )

    def log_filters(self) -> dict:
        with self._lock:
            kinds = [
                str(row["kind"])
                for row in self.conn.execute("SELECT DISTINCT kind FROM events ORDER BY kind")
                if row["kind"]
            ]
            skills = [
                str(row["subject"])
                for row in self.conn.execute(
                    """
                    SELECT DISTINCT subject FROM events
                    WHERE kind = 'xp' AND subject NOT LIKE '%.png'
                    ORDER BY subject
                    """
                )
                if row["subject"]
            ]
            return {"kinds": kinds, "skills": skills}

    def list_items(self, options: dict | None = None) -> list[dict]:
        with self._lock:
            return self._item_cards(str((options or {}).get("search") or ""))

    def get_item(self, name: str) -> dict:
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM item_info WHERE item = ? COLLATE NOCASE",
                (" ".join((name or "").split()),),
            ).fetchone()
            if row is None:
                return {}
            shops = []
            try:
                parsed = json.loads(row["shops"] or "[]")
                if isinstance(parsed, list):
                    shops = parsed
            except json.JSONDecodeError:
                shops = []
            logs = item_log_entries(self.conn, row["item"])
            record = item_found_record(self.conn, row["item"], entries=logs)
            from grabber.wiki_publish import MEDIA_LICENSE_LABELS, copyright_item_names, media_license_label

            return {
                "item": row["item"],
                "description": row["description"] or "",
                "category": row["category"] or "",
                "sell_value": row["sell_value"],
                "wiki_page": row["wiki_page"] or "",
                "shops": shops,
                "thumbnail_url": self.media_url(row["thumbnail"]),
                "first_seen_at": row["first_seen_at"] or "",
                "media_license": media_license_label(
                    row["media_license"] or "",
                    row["item"],
                    copyright_item_names(),
                ),
                "media_license_choices": MEDIA_LICENSE_LABELS,
                "locations": _item_found_lines(record),
                "average_xp_hour": average_xp_per_hour(record["harvests"]),
                "log_entries": logs,
            }

    def list_skills(self, options: dict | None = None) -> list[dict]:
        with self._lock:
            return self._skill_cards(str((options or {}).get("search") or ""))

    def get_skill(self, name: str) -> dict:
        with self._lock:
            if not self._table("skill_info"):
                return {}
            row = self.conn.execute(
                "SELECT * FROM skill_info WHERE skill = ? COLLATE NOCASE",
                (" ".join((name or "").split()),),
            ).fetchone()
            if row is None:
                return {}
            unlocks = []
            if self._table("skill_unlocks"):
                unlocks = [
                    dict(item)
                    for item in self.conn.execute(
                        """
                        SELECT item, level, kind, description
                        FROM skill_unlocks
                        WHERE skill = ? COLLATE NOCASE
                        ORDER BY level IS NULL, level, item COLLATE NOCASE
                        """,
                        (row["skill"],),
                    )
                ]
            thumb = _skill_thumb(self.db_path, row["skill"])
            return {
                "skill": row["skill"],
                "category": row["category"] or "",
                "dominion": row["dominion"] or "",
                "tools": row["tools"] or "",
                "station": row["station"] or "",
                "nodes": row["nodes"] or "",
                "passive_buffs": row["passive_buffs"] or "",
                "passive_effects": row["passive_effects"] or "",
                "general_info": row["general_info"] or "",
                "unlocks": unlocks,
                "thumbnail_url": self.media_url(thumb),
            }

    def list_pokemon(self, options: dict | None = None) -> list[dict]:
        with self._lock:
            return self._pokemon_cards(str((options or {}).get("search") or ""))

    def get_pokemon(self, name: str) -> dict:
        with self._lock:
            species = " ".join((name or "").split())
            if not species or not self._pokemon_visible(species) or not self._table("pokedex_info"):
                return {}
            row = self.conn.execute(
                "SELECT * FROM pokedex_info WHERE species = ? COLLATE NOCASE",
                (species,),
            ).fetchone()
            if row is None:
                return {}
            from grabber.pokedex import height_label, pokedex_has_data, pokedex_record, weight_label
            from grabber.pokemon import pokemon_catalog, pokemon_log_entries

            record = pokedex_record(self.conn, row["species"])
            catalog_row = next(
                (
                    entry
                    for entry in pokemon_catalog(self.conn)
                    if str(entry.get("species") or "").casefold() == str(row["species"]).casefold()
                ),
                None,
            ) or {}
            routes = list(catalog_row.get("routes") or []) or self._pokemon_routes(row["species"])
            logs = pokemon_log_entries(self.conn, row["species"])
            return {
                "species": row["species"],
                "dex_number": record.get("dex_number") or row["dex_number"] or "",
                "types": record.get("types") or "",
                "category": record.get("category") or "",
                "height": height_label(str(record.get("height") or "")),
                "weight": weight_label(str(record.get("weight") or "")),
                "gender_male": record.get("gender_male") or "",
                "gender_female": record.get("gender_female") or "",
                "ability": record.get("ability") or "",
                "ability2": record.get("ability2") or "",
                "hidden_ability": record.get("hidden_ability") or "",
                "hp": record.get("hp") or "",
                "attack": record.get("attack") or "",
                "defense": record.get("defense") or "",
                "spatk": record.get("spatk") or "",
                "spdef": record.get("spdef") or "",
                "speed": record.get("speed") or "",
                "stat_total": record.get("stat_total") or "",
                "ev_yield": record.get("ev_yield") or "",
                "catch_rate": record.get("catch_rate") or "",
                "description": record.get("description") or "",
                "moves": record.get("moves") or {"level_up": [], "tm": []},
                "evolution": record.get("evolution") or [],
                "has_pokedex": pokedex_has_data(record),
                "encounters": int(catalog_row.get("encounters") or 0),
                "routes": routes,
                "sightings": catalog_row.get("sightings") or [],
                "battles": catalog_row.get("battles") or [],
                "items": catalog_row.get("items") or [],
                "log_entries": logs,
                "review_flags": catalog_row.get("review_flags") or [],
            }

    def list_moves(self, options: dict | None = None) -> list[dict]:
        with self._lock:
            return self._move_cards(str((options or {}).get("search") or ""))

    def get_move(self, name: str) -> dict:
        with self._lock:
            if not self._table("move_info"):
                return {}
            row = self.conn.execute(
                """
                SELECT * FROM move_info
                WHERE identifier = ? OR name = ? COLLATE NOCASE
                """,
                (" ".join((name or "").split()), " ".join((name or "").split())),
            ).fetchone()
            if row is None:
                return {}
            key = " ".join(row["name"].split()).casefold()
            hide = self._hide_unseen()
            seen = self._encountered("pokemon") if hide else set()
            learners: dict[str, list[str]] = {}
            for move, species, group, entry in self._learnset_entries():
                if move != key or (hide and species.casefold() not in seen):
                    continue
                if group == "tm":
                    method = str(entry.get("tm") or "TM")
                else:
                    level = entry.get("level")
                    method = f"Level {level}" if level not in (None, "") else "Level up"
                methods = learners.setdefault(species, [])
                if method not in methods:
                    methods.append(method)
            if hide and not learners and key not in self._encountered("move"):
                return {}
            return {
                "learners": [
                    {"species": species, "method": ", ".join(learners[species])}
                    for species in sorted(learners, key=str.casefold)
                ],
                "identifier": row["identifier"],
                "name": row["name"],
                "type": row["type"] or "",
                "category": row["category"] or "",
                "power": row["power"],
                "accuracy": row["accuracy"],
                "pp": row["pp"],
                "description": row["description"] or "",
                "wiki_page": row["wiki_page"] or "",
            }

    def list_locations(self, options: dict | None = None) -> list[dict]:
        with self._lock:
            return self._location_cards(str((options or {}).get("search") or ""))

    def list_drafts(self, options: dict | None = None) -> list[dict]:
        from grabber.drafts import draft_catalog
        from grabber.wiki_index import title_index

        search = str((options or {}).get("search") or "").casefold()
        with self._lock:
            drafts = [
                {"kind": row.get("kind") or "", "title": row.get("title") or "", "detail": (row.get("text") or "").splitlines()[0] if row.get("text") else ""}
                for row in draft_catalog(self.conn, self._index or title_index(self.conn))
            ]
            if search:
                drafts = [
                    row
                    for row in drafts
                    if search in row["title"].casefold() or search in row["kind"].casefold()
                ]
            return drafts[:400]

    def search_all(self, query: str) -> dict:
        text = " ".join((query or "").split())
        if not text:
            return {"logs": [], "items": [], "skills": [], "pokemon": [], "moves": [], "locations": []}
        options = {"search": text, "limit": 8, "respect_hidden": False}
        return {
            "logs": self.list_logs(options),
            "items": self.list_items({"search": text})[:8],
            "skills": self.list_skills({"search": text})[:8],
            "pokemon": self.list_pokemon({"search": text})[:8],
            "moves": self.list_moves({"search": text})[:8],
            "locations": self.list_locations({"search": text})[:8],
        }

    def settings(self) -> dict:
        with self._lock:
            readme = readme_path()
            username = saved_username()
            return {
                "version": __version__,
                "test_mode": False,
                "read_only": False,
                "watching": self.watching,
                "watch_xp": self.watch_xp,
                "app_mode": app_mode(self.conn),
                "player_view": player_view(self.conn),
                "hide_spoilers": get_setting(self.conn, HIDE_SPOILERS_KEY, "1") != "0",
                "hide_locations": get_setting(self.conn, "hide_locations", "0") == "1",
                "hide_sessions": get_setting(self.conn, "hide_sessions", "0") == "1",
                "picture_retention": picture_retention_key(self.conn),
                "preserve_editor_photos": preserve_editor_photos(self.conn),
                "live": self.live,
                "player_mode": player_mode(self.conn),
                "item_scan": self.item_scan_on,
                "skill_scan": self.skill_scan_on,
                "pokedex_scan": self.pokedex_scan_on,
                "show_pack_imports": False,
                "screenshot_hotkey": get_setting(self.conn, "screenshot_hotkey", DEFAULT_SCREENSHOT_HOTKEY),
                "item_scan_hotkey": get_setting(self.conn, "item_scan_hotkey", DEFAULT_ITEM_SCAN_HOTKEY),
                "pokedex_scan_hotkey": get_setting(self.conn, "pokedex_scan_hotkey", DEFAULT_POKEDEX_SCAN_HOTKEY),
                "wiki_username": username,
                "wiki_login_saved": bool(username),
                "db_path": str(self.db_path),
                "data_dir": str(self.db_path.parent),
                "out_dir": str(self.out_dir),
                "readme": str(readme) if readme else "",
                "client": str(self.client) if self.client else "",
                "editor_mode": EDITOR_MODE,
                "player_mode_name": PLAYER_MODE,
            }

    def _wiki_snapshots(self) -> dict[str, dict]:
        if not self._table("wiki_item_cache"):
            return {}
        return wiki_cache_map(self.conn)

    def _progress_counts(self) -> dict[str, int]:
        hide = self._hide_unseen()
        self._seen_items = self._encountered("item") if hide else set()
        self._seen_pokemon = self._encountered("pokemon") if hide else set()
        items = 0
        items_ready = 0
        if self._table("item_info"):
            for row in self.conn.execute(
                "SELECT item, description, first_seen_at, shops, thumbnail_source FROM item_info"
            ):
                if hide and not self._item_visible(row["item"], row):
                    continue
                items += 1
                if str(row["description"] or "").strip():
                    items_ready += 1
        skills = 0
        skills_ready = 0
        if self._table("skill_info"):
            unlock_counts = {}
            if self._table("skill_unlocks"):
                for row in self.conn.execute("SELECT skill, COUNT(*) AS n FROM skill_unlocks GROUP BY skill"):
                    unlock_counts[str(row["skill"]).casefold()] = row["n"]
            for row in self.conn.execute("SELECT skill FROM skill_info"):
                skills += 1
                if unlock_counts.get(str(row["skill"]).casefold(), 0):
                    skills_ready += 1
        pokemon = 0
        pokemon_ready = 0
        if self._table("pokedex_info"):
            for row in self.conn.execute("SELECT species, types FROM pokedex_info"):
                if hide and not self._pokemon_visible(row["species"]):
                    continue
                pokemon += 1
                if str(row["types"] or "").strip():
                    pokemon_ready += 1
        moves = 0
        if self._table("move_info"):
            if hide:
                learners = self._move_learners()
                seen_moves = self._encountered("move")
                for row in self.conn.execute("SELECT name FROM move_info"):
                    if self._move_visible(row["name"], learners, self._seen_pokemon, seen_moves):
                        moves += 1
            else:
                moves = self.conn.execute("SELECT COUNT(*) FROM move_info").fetchone()[0]
        places = set()
        for row in self.conn.execute(
            "SELECT subject, summary FROM events WHERE kind = 'location'"
        ):
            place = named_place(row["subject"] or "", row["summary"] or "")
            if place:
                places.add(place.casefold())
        locations = len(places)
        self._seen_items = None
        self._seen_pokemon = None
        return {
            "items": items,
            "items_ready": items_ready,
            "skills": skills,
            "skills_ready": skills_ready,
            "pokemon": pokemon,
            "pokemon_ready": pokemon_ready,
            "moves": moves,
            "locations": locations,
        }

    def _wiki_status(self, title: str, snapshots: dict[str, dict], description: str = "") -> str:
        snapshot = snapshots.get((title or "").casefold())
        if snapshot is None:
            return "unchecked"
        if snapshot["missing"]:
            return "missing"
        if snapshot["custom"]:
            return "custom"
        grab_desc = " ".join((description or "").split())
        wiki_desc = " ".join((snapshot["description"] or "").split())
        wiki_text = snapshot["wikitext"] or ""
        if grab_desc and wiki_desc and grab_desc != wiki_desc and grab_desc not in wiki_text:
            return "differs"
        if grab_desc and not wiki_desc and grab_desc not in wiki_text:
            return "differs"
        return "matches"

    def _log_rows(
        self,
        status: str,
        kind: str,
        search: str,
        limit: int,
        *,
        respect_hidden: bool,
        hide_locations: bool | None = None,
        hide_sessions: bool | None = None,
        event_id=None,
    ) -> list[dict]:
        limit = max(1, min(int(limit or 250), 500))
        clauses = []
        args: list[object] = []
        if status and status != "all":
            clauses.append("status = ?")
            args.append(status)
        skill_filter = ""
        if kind and kind != "all":
            known = {
                str(row["kind"])
                for row in self.conn.execute("SELECT DISTINCT kind FROM events")
                if row["kind"]
            }
            if kind in known:
                clauses.append("kind = ?")
                args.append(kind)
            else:
                clauses.append("kind = 'xp'")
                skill_filter = kind
        if respect_hidden and (not kind or kind == "all"):
            hide_location_rows = (
                get_setting(self.conn, "hide_locations", "0") == "1"
                if hide_locations is None
                else hide_locations
            )
            hide_session_rows = (
                get_setting(self.conn, "hide_sessions", "0") == "1"
                if hide_sessions is None
                else hide_sessions
            )
            if hide_location_rows:
                clauses.append("kind != 'location'")
            if hide_session_rows:
                clauses.append("kind != 'session'")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.conn.execute(
            f"SELECT id, created_at, kind, subject, summary, status, fields_json FROM events {where} ORDER BY id DESC",
            args,
        )
        needle = search.casefold().strip()
        found = []
        for row in rows:
            fields = _json_fields(row["fields_json"])
            hay = " ".join(
                [
                    row["kind"] or "",
                    row["subject"] or "",
                    row["summary"] or "",
                    row["status"] or "",
                    str(fields.get("location") or ""),
                    str(fields.get("skill") or ""),
                ]
            ).casefold()
            if skill_filter and str(row["subject"] or "") != skill_filter:
                continue
            if needle and needle not in hay:
                continue
            found.append(
                {
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "ago": _ago(row["created_at"]),
                    "kind": row["kind"],
                    "subject": row["subject"],
                    "summary": row["summary"],
                    "status": row["status"],
                    "location": str(fields.get("location") or ""),
                    "skill": str(fields.get("skill") or ""),
                }
            )
            if len(found) >= limit:
                break
        wanted = str(event_id or "").strip()
        if wanted and not any(str(row["id"]) == wanted for row in found):
            extra = self.conn.execute(
                "SELECT id, created_at, kind, subject, summary, status, fields_json FROM events WHERE id = ?",
                (wanted,),
            ).fetchone()
            if extra is not None:
                fields = _json_fields(extra["fields_json"])
                found.insert(
                    0,
                    {
                        "id": extra["id"],
                        "created_at": extra["created_at"],
                        "ago": _ago(extra["created_at"]),
                        "kind": extra["kind"],
                        "subject": extra["subject"],
                        "summary": extra["summary"],
                        "status": extra["status"],
                        "location": str(fields.get("location") or ""),
                        "skill": str(fields.get("skill") or ""),
                    },
                )
        return found

    def _item_cards(self, search: str) -> list[dict]:
        if not self._table("item_info"):
            return []
        needle = search.casefold().strip()
        snapshots = self._wiki_snapshots()
        hide = self._hide_unseen()
        self._seen_items = self._encountered("item") if hide else set()
        cards = []
        for row in self.conn.execute(
            """
            SELECT item, description, thumbnail, wiki_page, thumbnail_source, category, sell_value, shops, first_seen_at
            FROM item_info
            ORDER BY item COLLATE NOCASE
            """
        ):
            if hide and not self._item_visible(row["item"], row):
                continue
            hay = f"{row['item']} {row['category']} {row['description']} {row['wiki_page']}".casefold()
            if needle and needle not in hay:
                continue
            thumbnail_url = self.media_url(row["thumbnail"])
            has_thumbnail = bool(thumbnail_url)
            has_description = bool((row["description"] or "").strip())
            flags = item_review_flags(
                row["item"],
                row["description"] or "",
                has_thumbnail=has_thumbnail,
            )
            wiki_page = row["wiki_page"] or row["item"]
            cards.append(
                {
                    "item": row["item"],
                    "category": row["category"] or "",
                    "description": row["description"] or "",
                    "sell_value": row["sell_value"],
                    "wiki_page": row["wiki_page"] or "",
                    "has_description": has_description,
                    "has_thumbnail": has_thumbnail,
                    "is_new": _item_is_new(row["first_seen_at"] or ""),
                    "needs_review": bool(flags),
                    "wiki_status": self._wiki_status(wiki_page, snapshots, row["description"] or ""),
                    "thumbnail_url": thumbnail_url,
                }
            )
        self._seen_items = None
        return cards

    def _skill_cards(self, search: str) -> list[dict]:
        if not self._table("skill_info"):
            return []
        needle = search.casefold().strip()
        unlock_counts: dict[str, int] = {}
        if self._table("skill_unlocks"):
            for row in self.conn.execute("SELECT skill, COUNT(*) AS n FROM skill_unlocks GROUP BY skill"):
                unlock_counts[str(row["skill"]).casefold()] = row["n"]
        cards = []
        for row in self.conn.execute(
            "SELECT skill, category, general_info FROM skill_info ORDER BY skill COLLATE NOCASE"
        ):
            hay = f"{row['skill']} {row['category']} {row['general_info']}".casefold()
            if needle and needle not in hay:
                continue
            thumb = _skill_thumb(self.db_path, row["skill"])
            cards.append(
                {
                    "skill": row["skill"],
                    "category": row["category"] or "",
                    "general_info": row["general_info"] or "",
                    "unlocks": unlock_counts.get(str(row["skill"]).casefold(), 0),
                    "thumbnail_url": self.media_url(thumb),
                }
            )
        return cards

    def _pokemon_route_map(self) -> dict[str, list[str]]:
        routes: dict[str, list[str]] = {}
        for row in self.conn.execute(
            """
            SELECT subject, fields_json, summary FROM events
            WHERE kind = 'tracker' AND status IN ('raw', 'confirmed')
            ORDER BY id
            """
        ):
            species = " ".join(str(row["subject"] or "").split()).casefold()
            if not species:
                continue
            fields = _json_fields(row["fields_json"])
            place = named_place(str(fields.get("location") or ""), row["summary"] or "")
            found = routes.setdefault(species, [])
            if place and place not in found:
                found.append(place)
        return routes

    def _pokemon_routes(self, species: str) -> list[str]:
        return list(self._pokemon_route_map().get(" ".join((species or "").split()).casefold(), []))

    def _pokemon_stolen(self) -> set[str]:
        stolen: set[str] = set()
        for row in self.conn.execute(
            """
            SELECT subject, fields_json FROM events
            WHERE kind = 'battle' AND status IN ('raw', 'confirmed')
            """
        ):
            fields = _json_fields(row["fields_json"])
            if not fields.get("item"):
                continue
            if str(fields.get("method") or "").casefold() != "stolen":
                continue
            species = " ".join(str(fields.get("species") or "").split()).casefold()
            if species:
                stolen.add(species)
        from grabber.starter import starter_pokemon_rows

        for sample in starter_pokemon_rows(self.conn):
            species = " ".join(str(sample.get("species") or "").split()).casefold()
            if not species:
                continue
            if any(
                isinstance(item, dict) and str(item.get("method") or "").casefold() == "stolen"
                for item in sample.get("items") or []
            ):
                stolen.add(species)
        return stolen

    def _pokemon_encounters(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for row in self.conn.execute(
            """
            SELECT subject, fields_json FROM events
            WHERE kind = 'tracker' AND status IN ('raw', 'confirmed')
            """
        ):
            name = " ".join(str(row["subject"] or "").split()).casefold()
            if not name:
                continue
            fields = _json_fields(row["fields_json"])
            lifetime = int(fields.get("lifetime_encounters") or 0)
            counts[name] = max(counts.get(name, 0), lifetime)
        return counts

    def _pokemon_cards(self, search: str) -> list[dict]:
        if not self._table("pokedex_info"):
            return []
        needle = search.casefold().strip()
        snapshots = self._wiki_snapshots()
        encounters = self._pokemon_encounters()
        route_map = self._pokemon_route_map()
        stolen = self._pokemon_stolen()
        hide = self._hide_unseen()
        self._seen_pokemon = self._encountered("pokemon") if hide else set()
        cards = []
        for row in self.conn.execute(
            """
            SELECT species, dex_number, types, category, description
            FROM pokedex_info
            ORDER BY CAST(dex_number AS INTEGER), species COLLATE NOCASE
            """
        ):
            if hide and not self._pokemon_visible(row["species"]):
                continue
            routes = route_map.get(str(row["species"] or "").casefold(), [])
            hay = f"{row['species']} {row['dex_number']} {row['types']} {row['category']} {' '.join(routes)}".casefold()
            if needle and needle not in hay:
                continue
            needs_review = not str(row["dex_number"] or "").strip() or not str(row["types"] or "").strip()
            cards.append(
                {
                    "species": row["species"],
                    "dex_number": row["dex_number"] or "",
                    "types": row["types"] or "",
                    "category": row["category"] or "",
                    "description": row["description"] or "",
                    "routes": routes,
                    "encounters": encounters.get(str(row["species"]).casefold(), 0),
                    "has_stolen": str(row["species"] or "").casefold() in stolen,
                    "needs_review": needs_review,
                    "wiki_status": self._wiki_status(row["species"], snapshots, row["description"] or ""),
                }
            )
        self._seen_pokemon = None
        return cards

    def _move_cards(self, search: str) -> list[dict]:
        if not self._table("move_info"):
            return []
        needle = search.casefold().strip()
        learners = self._move_learners()
        seen_pokemon = self._encountered("pokemon")
        seen_moves = self._encountered("move")
        snapshots = self._wiki_snapshots()
        cards = []
        for row in self.conn.execute(
            """
            SELECT identifier, name, type, category, power, accuracy, pp, priority, description, wiki_page
            FROM move_info
            ORDER BY name COLLATE NOCASE
            """
        ):
            if not self._move_visible(row["name"], learners, seen_pokemon, seen_moves):
                continue
            hay = f"{row['name']} {row['type']} {row['category']} {row['description']}".casefold()
            if needle and needle not in hay:
                continue
            flags = move_review_flags(
                {
                    "name": row["name"],
                    "type": row["type"] or "",
                    "category": row["category"] or "",
                    "power": row["power"],
                    "accuracy": row["accuracy"],
                    "pp": row["pp"],
                    "priority": row["priority"],
                    "description": row["description"] or "",
                }
            )
            wiki_page = row["wiki_page"] or row["name"]
            cards.append(
                {
                    "identifier": row["identifier"],
                    "name": row["name"],
                    "type": row["type"] or "",
                    "category": row["category"] or "",
                    "power": row["power"],
                    "accuracy": row["accuracy"],
                    "pp": row["pp"],
                    "priority": row["priority"],
                    "description": row["description"] or "",
                    "needs_review": bool(flags),
                    "wiki_status": self._wiki_status(wiki_page, snapshots, row["description"] or ""),
                }
            )
        return cards

    def _location_cards(self, search: str) -> list[dict]:
        needle = search.casefold().strip()
        grouped: dict[str, dict] = {}
        for row in self.conn.execute(
            """
            SELECT subject, summary, created_at
            FROM events
            WHERE kind = 'location'
            ORDER BY id DESC
            """
        ):
            place = named_place(row["subject"] or "", row["summary"] or "")
            if not place:
                continue
            key = place.casefold()
            entry = grouped.get(key)
            if entry is None:
                grouped[key] = {
                    "place": place,
                    "visits": 1,
                    "last_seen": row["created_at"],
                    "ago": _ago(row["created_at"]),
                    "summary": row["summary"],
                }
            else:
                entry["visits"] += 1
        cards = list(grouped.values())
        if needle:
            cards = [row for row in cards if needle in row["place"].casefold()]
        cards.sort(key=lambda row: row["place"].casefold())
        return cards


def _item_found_lines(row: dict) -> list[str]:
    """Readable harvest places and battle loot for the Items detail panel."""
    from grabber.wiki_text import location_lines

    lines = []
    for line in location_lines(row.get("found_places") or [], row.get("battle_loot") or []):
        text = line.lstrip("* ").replace("[[", "").replace("]]", "").rstrip(".")
        if text:
            lines.append(text)
    return lines


def _percent(part: int, whole: int) -> int:
    if whole <= 0:
        return 0
    return max(0, min(100, round(100 * part / whole)))
