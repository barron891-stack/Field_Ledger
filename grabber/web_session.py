"""Live grabber data and watch loop for the web window."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from contextlib import contextmanager
import time
from datetime import datetime, timezone
from pathlib import Path

from grabber import __version__
from grabber.hotkey import (
    DEFAULT_ITEM_SCAN_HOTKEY,
    DEFAULT_POKEDEX_SCAN_HOTKEY,
    DEFAULT_SCREENSHOT_HOTKEY,
)
from grabber.items import (
    _item_is_new,
    average_xp_per_hour,
    buy_cost_label,
    confirmed_item_catalog,
    item_found_record,
    item_log_entries,
    without_crafting_place,
    named_place,
    parse_shops,
    shop_services,
    shops_summary,
)
from grabber.wiki_cache import item_wiki_compare, wiki_cache_map
from grabber.review import declined_move_list, declined_move_words, item_review_flags, move_review_flags, pokemon_review_flags
from grabber.skills import item_skill_unlock_text
from grabber.shop_stock import catalog_for_store
from grabber.paths import data_dir, readme_path
from grabber.spoilers import HIDE_SPOILERS_KEY, PLAYER_VIEW_KEY, WIKI_MODE, player_view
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
from grabber.share import SHARE_EMAIL
from grabber.wiki_auth import saved_username

_SAFE_SKILL = re.compile(r"[^\w .()-]+", re.UNICODE)
_SHOP_ITEM_KEY = re.compile(r"[^a-z0-9]+")


def _shop_item_key(name: str) -> str:
    """Match shop names that differ only by punctuation or spacing."""
    return _SHOP_ITEM_KEY.sub("", (name or "").casefold())


def _shop_price_key(row: dict, name_key: str) -> tuple:
    """Sort shop rows from the lowest price to the highest."""
    cost = row.get("cost")
    price = cost if isinstance(cost, int) else 10**12
    return (price, str(row.get(name_key) or "").casefold())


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


class _ErrorChecks(dict):
    """Remembered Check for Errors results that expire when their record changes."""

    _TABLES = {"item": ("item_info", "item"), "pokemon": ("pokedex_info", "species"), "move": ("move_info", "identifier")}

    def __init__(self, conn):
        super().__init__()
        self.conn = conn
        self.stamps: dict = {}

    def _stamp(self, key):
        table, column = self._TABLES[key[0]]
        try:
            if key[0] == "item":
                row = self.conn.execute(
                    "SELECT item, description, COALESCE(thumbnail, '') != '' FROM item_info WHERE item = ? COLLATE NOCASE",
                    (key[1],),
                ).fetchone()
            else:
                row = self.conn.execute(f"SELECT * FROM {table} WHERE {column} = ? COLLATE NOCASE", (key[1],)).fetchone()
        except sqlite3.OperationalError:
            return None
        return tuple(row) if row else None

    def __setitem__(self, key, value):
        self.stamps[key] = self._stamp(key)
        super().__setitem__(key, value)

    def get(self, key, default=None):
        if key in self and self._stamp(key) != self.stamps.get(key):
            del self[key]
            self.stamps.pop(key, None)
        return super().get(key, default)


class WebSession:
    """Open the grabber database for the live web window."""

    def __init__(self, db_path: Path, out_dir: Path, client: Path | None, *, live: bool = True):
        self.db_path = Path(db_path)
        self.out_dir = Path(out_dir)
        self.client = Path(client) if client else None
        self.media_mode = "file"
        self.live = live
        self._lock = threading.Lock()
        self._wiki_lock = threading.Lock()
        if self.live:
            self._backup()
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
        self._watch_caught_up = False
        self._zone_check = HudZoneCheck()
        self._index: dict[str, str] = {}
        self._index_loaded = False
        self._draft_key: tuple | None = None
        self._draft_cards: list[dict] | None = None
        self._draft_obs_key: tuple | None = None
        self._draft_observations: dict | None = None
        self._publish_plan: dict | None = None
        self._publish_plan_revision: str | None = None
        self._publish_observations: dict | None = None
        self._publish_observations_revision: str | None = None
        self._ability_index_cache: dict | None = None
        self._ability_index_revision: str | None = None
        self._learnset_rows: list[tuple] | None = None
        self._learnset_revision: str | None = None
        self.restart_requested = False
        self.overlay = None
        self.item_scan_on = False
        self.skill_scan_on = False
        self.pokedex_scan_on = False
        self._scan_stop = threading.Event()
        self._scan_thread: threading.Thread | None = None
        self._item_scan_last = ""
        self._skill_scan_last = ""
        self._pokedex_scan_last = ""
        self._hotkeys: dict[str, object] = {}
        self._prepare_thread: threading.Thread | None = None
        self._picture_stop = threading.Event()
        self._picture_wake = threading.Event()
        self._picture_thread: threading.Thread | None = None
        self._new_item_now: datetime | None = None
        self._new_item_checked = 0.0
        self._error_checks: _ErrorChecks = _ErrorChecks(self.conn)
        self._pokemon_wiki: dict[str, tuple[str, list[str]]] = {}
        if self.live:
            from grabber.wiki_index import title_index

            self._index = title_index(self.conn)
            self._index_loaded = True
            self._prepare_thread = threading.Thread(target=self._prepare_live_background, daemon=True)
            self._prepare_thread.start()
            self.set_watching(True)
            self.start_hotkeys()
            self._picture_thread = threading.Thread(target=self._picture_cleanup_loop, daemon=True)
            self._picture_thread.start()

    def _backup(self) -> None:
        from grabber.backup import rotate_backup

        try:
            rotate_backup(self.db_path)
        except (OSError, sqlite3.Error):
            pass  # A failed backup must not stop the app from opening.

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

    def _prepare_steps(self):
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

        return (
            lambda: backfill_harvest_locations(self.conn),
            lambda: backfill_tracker_locations(self.conn),
            lambda: drop_johto_tracker_rows(self.conn),
            lambda: reject_settlement_pokemon_rows(self.conn),
            lambda: drop_unreferenced_pictures(self.conn, self.db_path.parent / "screenshots"),
            lambda: backfill_loot_thumbnails(self.conn, self.db_path),
            lambda: keep_item_thumbnails(self.conn, self.db_path),
            lambda: fill_base_thumbnails_from_quality(self.conn, self.db_path),
            lambda: backfill_editor_picture_marks(self.conn),
            lambda: confirm_session_rows(self.conn),
            lambda: self._confirm_matching_rows(),
            lambda: clean_shop_stores(self.conn),
        )

    def _prepare_live(self) -> None:
        from grabber.wiki_index import title_index

        for step in self._prepare_steps():
            step()
        self.conn.commit()
        self._index = title_index(self.conn)
        self._index_loaded = True

    def _prepare_live_background(self) -> None:
        from grabber.wiki_index import title_index

        try:
            for step in self._prepare_steps():
                with self._lock:
                    step()
            with self._lock:
                self.conn.commit()
                self._index = title_index(self.conn)
                self._index_loaded = True
        except Exception as exc:  # noqa: BLE001
            self.watch_message = f"Startup cleanup failed: {exc}"

    def close(self) -> None:
        self.set_watching(False)
        self._stop_scans()
        self._stop_hotkeys()
        self._picture_stop.set()
        self._picture_wake.set()
        thread = self._prepare_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=8)
        picture = self._picture_thread
        if picture is not None and picture.is_alive():
            picture.join(timeout=2)
        with self._lock:
            self.conn.close()

    def _confirm_matching_rows(self, recent_seconds: int | None = None) -> tuple[int, int]:
        from grabber.confirm_match import confirm_matching_rows, watch_holds

        hold_xp, hold_battle = watch_holds(self._xp_watch)
        return confirm_matching_rows(
            self.conn,
            self.db_path,
            recent_seconds=recent_seconds,
            hold_xp=hold_xp,
            hold_battle_prefix=hold_battle,
        )

    def note_picture_schedule(self) -> None:
        self._picture_wake.set()

    def _picture_cleanup_loop(self) -> None:
        from grabber.screenshot import expire_player_pictures
        from grabber.store import picture_retention_seconds

        first = True
        while not self._picture_stop.is_set():
            with self._lock:
                seconds = picture_retention_seconds(self.conn)
            # Check often; the first pass runs shortly after startup.
            self._picture_wake.wait(10 if first else 30 if seconds <= 0 else 300)
            first = False
            self._picture_wake.clear()
            if self._picture_stop.is_set():
                return
            self._backup()
            with self._lock:
                if not player_mode(self.conn):
                    continue
                removed = expire_player_pictures(
                    self.conn,
                    self.db_path.parent / "screenshots",
                    self.db_path,
                )
            if removed:
                self.watch_message = (
                    f"Removed {removed} expired player picture" + ("s." if removed != 1 else ".")
                )

    def _item_new_now(self) -> datetime:
        now = datetime.now(timezone.utc)
        checked = time.monotonic()
        if self._new_item_now is None or checked - self._new_item_checked >= 30 * 60:
            self._new_item_now = now
            self._new_item_checked = checked
        return self._new_item_now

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
            from grabber.screenshot import keep_log_picture

            dest = keep_log_picture(dest)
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
            self._watch_caught_up = False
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
        from grabber.battles import recent_catch_battle_ids, refresh_saved_battles, store_battle_loot
        from grabber.ingest import watch_once
        from grabber.items import latest_map_place
        from grabber.pokemon import (
            drop_johto_tracker_rows,
            latest_area,
            reject_settlement_pokemon_rows,
            mark_unobserved_tracker_locations,
            stamp_new_tracker_locations,
        )
        from grabber.screenshot import capture_for_events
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
        confirmed = 0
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
            xp_notes = []
            battles_changed = False
            saved_battle_ids: list[int] = []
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
                        saved_ids = store_battles(
                            self.conn, events, shot, folder, self._index,
                            zone_verified=self._zone_check.matches(self.conn),
                        )
                        if saved_ids:
                            battles_changed = True
                            saved_battle_ids.extend(saved_ids)
                            xp_notes.extend(event["summary"] for event in events)
                        continue
                    if kind == "battle_loot":
                        drops, shot, species = payload
                        before = self.conn.execute("SELECT MAX(id) FROM events").fetchone()[0] or 0
                        stored = store_battle_loot(
                            self.conn, drops, shot, folder, species, self._index,
                            zone_verified=self._zone_check.matches(self.conn),
                        )
                        if stored:
                            battles_changed = True
                            saved_battle_ids.extend(
                                int(row["id"])
                                for row in self.conn.execute(
                                    "SELECT id FROM events WHERE kind = 'battle' AND id > ?",
                                    (before,),
                                )
                            )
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
                    if self._watch_caught_up:
                        stamp_new_tracker_locations(self.conn, tracker_ids, zone_verified=self._zone_check.matches(self.conn))
                    else:
                        mark_unobserved_tracker_locations(self.conn, tracker_ids)
                drop_johto_tracker_rows(self.conn)
            self._watch_caught_up = True
            if tracker_ids:
                saved_battle_ids.extend(recent_catch_battle_ids(self.conn))
            if saved_battle_ids:
                refresh_saved_battles(self.conn, saved_battle_ids)
            if new_ids or battles_changed:
                reject_settlement_pokemon_rows(self.conn)
            confirmed, _removed = self._confirm_matching_rows(recent_seconds=180)
            if confirmed:
                from grabber.export import refresh_harvest_sheet

                refresh_harvest_sheet(self.conn, self.out_dir)
            if player_mode(self.conn) and picture_retention_key(self.conn) == "none":
                from grabber.screenshot import expire_player_pictures

                expire_player_pictures(
                    self.conn,
                    self.db_path.parent / "screenshots",
                    self.db_path,
                )
            self.conn.commit()
        if new_ids or taken or error or xp_notes or confirmed:
            message = f"Watch added {len(new_ids)} facts."
            if taken:
                message += f" Saved {taken} screenshot(s)."
            if error:
                message += f" Screenshot error: {error}"
            if xp_notes:
                message = xp_notes[-1]
            if confirmed:
                note = f"Confirmed {confirmed} matching row" + ("s." if confirmed != 1 else ".")
                message = f"{message} {note}" if message else note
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
        if player_mode(self.conn) and get_setting(self.conn, PLAYER_VIEW_KEY, WIKI_MODE) != WIKI_MODE:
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
        from grabber.shop_stock import is_shop_catalog_item

        if is_shop_catalog_item(label):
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
        return str(row["thumbnail_source"] or "").strip().casefold() in {"scan", "user"}

    def _pokemon_visible(self, name: str) -> bool:
        if not self._hide_unseen():
            return True
        seen = getattr(self, "_seen_pokemon", None)
        if seen is None:
            seen = self._encountered("pokemon")
        return " ".join((name or "").split()).casefold() in seen

    def _ability_index(self) -> dict:
        from grabber.abilities import ability_index

        revision = self._db_revision()
        if self._ability_index_cache is not None and self._ability_index_revision == revision:
            return self._ability_index_cache
        self._ability_index_cache = ability_index(self.conn)
        self._ability_index_revision = revision
        return self._ability_index_cache

    def _learnset_entries(self):
        revision = self._db_revision()
        if self._learnset_rows is not None and self._learnset_revision == revision:
            yield from self._learnset_rows
            return
        rows = list(self._scan_learnset_entries())
        self._learnset_rows = rows
        self._learnset_revision = revision
        yield from rows

    def _scan_learnset_entries(self):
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
        return True

    def _compact_wheel_enabled(self) -> bool:
        overlay = self.overlay
        if overlay is not None and getattr(overlay, "started", False):
            return bool(overlay.enabled)
        return get_setting(self.conn, "compact_wheel", "0") == "1"

    def status(self) -> dict:
        if self.action_busy and self._last_status is not None:
            payload = dict(self._last_status)
            payload["watch_message"] = self.watch_message
            payload["watch_seq"] = self.watch_seq
            payload["compact_wheel"] = self._compact_wheel_enabled()
            payload["compact_expanded"] = bool(self.overlay and self.overlay.expanded)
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
                "compact_wheel": self._compact_wheel_enabled(),
                "compact_expanded": bool(self.overlay and self.overlay.expanded),
                "hide_locations": get_setting(self.conn, "hide_locations", "0") == "1",
                "hide_sessions": get_setting(self.conn, "hide_sessions", "0") == "1",
                "loot_notice": self.live and get_setting(self.conn, "loot_duration_notice", "") != "1",
                "wiki_setup_notice": self.live and get_setting(self.conn, "wiki_setup_notice", "") != "1",
                "tour_notice": get_setting(self.conn, "tour_notice", "") != "1",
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
                None if options.get("limit") in (None, "") else int(options.get("limit")),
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

    def list_shop_inventory(self, options: dict | None = None) -> dict:
        """Full buy list and unlocks for one shop."""
        store = " ".join(str((options or {}).get("store") or "").split())
        if not store:
            return {"store": "", "items": [], "services": []}
        wanted = store.casefold()
        with self._lock:
            scanned = []
            if self._table("item_info"):
                rows = self.conn.execute(
                    "SELECT item, shops FROM item_info ORDER BY item COLLATE NOCASE"
                ).fetchall()
                for row in rows:
                    for shop in parse_shops(row["shops"]):
                        if str(shop.get("store") or "").casefold() != wanted:
                            continue
                        scanned.append({
                            "item": row["item"],
                            "cost": shop.get("cost"),
                        })
                        break
            services = [
                {
                    "offer": service["offer"],
                    "cost": service["cost"],
                    "note": service["note"],
                }
                for service in shop_services(self.conn)
                if str(service.get("store") or "").casefold() == wanted
            ]
        catalog = catalog_for_store(store)
        if catalog:
            scanned_by_key = {_shop_item_key(row["item"]): row for row in scanned}
            items = []
            seen_services = {_shop_item_key(row["offer"]) for row in services}
            for row in catalog:
                name = row["item"]
                key = _shop_item_key(name)
                if row.get("service"):
                    if key in seen_services:
                        continue
                    services.append({
                        "offer": name,
                        "cost": row.get("cost"),
                        "note": "",
                    })
                    seen_services.add(key)
                    continue
                match = scanned_by_key.get(key)
                cost = row.get("cost") if row.get("cost") is not None else (match.get("cost") if match else None)
                items.append({
                    "item": name,
                    "cost": cost,
                })
        else:
            items = scanned
        items.sort(key=lambda row: _shop_price_key(row, "item"))
        services.sort(key=lambda row: _shop_price_key(row, "offer"))
        return {"store": store, "items": items, "services": services}

    def list_map_notes(self, options: dict | None = None) -> dict:
        from grabber.map_notes import list_map_notes

        with self._lock:
            return {"notes": list_map_notes(self.conn)}

    def save_map_note(self, options: dict | None = None) -> dict:
        from grabber.map_notes import save_map_note

        with self._lock:
            return save_map_note(self.conn, options)

    def delete_map_note(self, options: dict | None = None) -> dict:
        from grabber.map_notes import delete_map_note

        with self._lock:
            delete_map_note(self.conn, (options or {}).get("id"))
        return {"ok": True}

    def list_map_pins(self, options: dict | None = None) -> dict:
        from grabber.map_pins import catalog, list_map_pins

        with self._lock:
            return {"pins": list_map_pins(self.conn), "kinds": catalog()}

    def save_map_pin(self, options: dict | None = None) -> dict:
        from grabber.map_pins import save_map_pin

        with self._lock:
            return save_map_pin(self.conn, options)

    def delete_map_pin(self, options: dict | None = None) -> dict:
        from grabber.map_pins import delete_map_pin

        with self._lock:
            delete_map_pin(self.conn, (options or {}).get("id"))
        return {"ok": True}

    def list_map_traces(self, options: dict | None = None) -> dict:
        from grabber.map_traces import list_map_traces

        with self._lock:
            return {"traces": list_map_traces(self.conn)}

    def save_map_trace(self, options: dict | None = None) -> dict:
        from grabber.map_traces import save_map_trace

        with self._lock:
            return save_map_trace(self.conn, options)

    def delete_map_trace(self, options: dict | None = None) -> dict:
        from grabber.map_traces import delete_map_trace

        with self._lock:
            delete_map_trace(self.conn, (options or {}).get("id"))
        return {"ok": True}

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

            harvests = record.get("harvests") or []
            xp_values = [harvest["xp"] for harvest in harvests if isinstance(harvest.get("xp"), int)]
            skill = ""
            for harvest in harvests:
                event = self.conn.execute(
                    "SELECT kind, subject FROM events WHERE id = ?",
                    (harvest.get("event_id"),),
                ).fetchone()
                if event is None:
                    continue
                harvest["skill"] = "Battle" if event["kind"] == "battle" else (event["subject"] or "")
                if harvest["skill"] and harvest["skill"] != "Battle" and not skill:
                    skill = harvest["skill"]
            if not skill and harvests:
                skill = str(harvests[0].get("skill") or "")
            thumbnail_url = self.media_url(row["thumbnail"])
            flags = item_review_flags(
                row["item"],
                row["description"] or "",
                has_thumbnail=bool(thumbnail_url),
                declined_moves=declined_move_words(self.conn, "item", row["item"]),
            )
            saved_flags = self._error_checks.get(("item", str(row["item"]).casefold()))
            if saved_flags is not None:
                flags = list(saved_flags)
            wiki_page = self._matched_wiki_title(row["item"])
            wiki_status, wiki_diff = item_wiki_compare(
                self.conn,
                row["item"],
                row["description"] or "",
                row["sell_value"],
                shops,
                record.get("found_places") or [],
                record.get("battle_loot") or [],
            )
            return {
                "item": row["item"],
                "description": row["description"] or "",
                "category": row["category"] or "",
                "sell_value": row["sell_value"],
                "wiki_page": wiki_page,
                "shops": shops,
                "thumbnail_url": thumbnail_url,
                "first_seen_at": row["first_seen_at"] or "",
                "media_license": media_license_label(
                    row["media_license"] or "",
                    row["item"],
                    copyright_item_names(),
                ),
                "media_license_choices": MEDIA_LICENSE_LABELS,
                "locations": _item_found_lines(record),
                "pokemon_links": self._pokemon_links(loot.get("species") for loot in record.get("battle_loot") or []),
                "average_xp_hour": average_xp_per_hour(harvests),
                "log_entries": [{**entry, "summary": without_crafting_place(entry)} for entry in logs],
                "harvests": harvests,
                "harvest_count": len(harvests),
                "total_xp": sum(xp_values) if xp_values else 0,
                "average_xp": round(sum(xp_values) / len(xp_values), 2) if xp_values else "",
                "skill": skill or "Scan",
                "unlocked_by": item_skill_unlock_text(self.conn, row["item"]),
                "review_flags": flags,
                "needs_review": bool(flags),
                "wiki_status": wiki_status,
                "wiki_diff": wiki_diff,
                "wiki_hint": self._wiki_page_hint(wiki_page),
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
            from grabber.crafting import attach_unlock_crafts

            unlocks = attach_unlock_crafts(row["skill"], unlocks)
            saved_items = self._saved_item_names()
            for unlock in unlocks:
                unlock["has_item"] = " ".join(str(unlock.get("item") or "").split()).casefold() in saved_items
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

    def list_crafts(self, options: dict | None = None) -> list[dict]:
        from grabber.crafting import list_crafts

        with self._lock:
            return list_crafts(self.conn, str((options or {}).get("search") or ""))

    def get_craft(self, name: str) -> dict:
        from grabber.crafting import craft_detail

        with self._lock:
            detail = craft_detail(self.conn, name)
            if detail:
                names = [detail.get("item") or detail.get("name")]
                names += [row.get("item") for key in ("materials", "outputs") for row in detail.get(key) or []]
                saved_items = self._saved_item_names()
                detail["saved_items"] = [
                    name for name in names if " ".join(str(name or "").split()).casefold() in saved_items
                ]
            return detail

    def _saved_item_names(self) -> set[str]:
        if not self._table("item_info"):
            return set()
        return {" ".join(str(row[0]).split()).casefold() for row in self.conn.execute("SELECT item FROM item_info")}

    def list_shunts(self, options: dict | None = None) -> list[dict]:
        from grabber.shunting import shunt_cards

        with self._lock:
            cards = []
            for row in shunt_cards(self.conn):
                cards.append(row)
            return cards

    def get_shunt(self, name: str) -> dict:
        from grabber.shunting import shunt_detail

        with self._lock:
            species = " ".join((name or "").split())
            if not species:
                return {}
            detail = shunt_detail(self.conn, species)
            if not detail:
                return {}
            detail["pokemon_links"] = self._pokemon_links([detail["species"]])
            return detail

    def _training_visible(self):
        return lambda name: True

    def list_training(self, options: dict | None = None) -> dict:
        from grabber.training import roster

        with self._lock:
            return roster(self.conn, self._training_visible())

    def get_training(self, options: dict | None = None) -> dict:
        from grabber.pokedex import pokedex_record
        from grabber.training import training_detail

        with self._lock:
            detail = training_detail(self.conn, str((options or {}).get("species") or ""), self._training_visible())
            if detail:
                record = pokedex_record(self.conn, detail["species"])
                links = self._pokedex_cross_links(detail["species"], record, [])
                names = [detail["species"]]
                for group in ("solo_targets", "switch_targets"):
                    names += [t["name"] for t in (detail["plan"] or {}).get(group, [])]
                links["pokemon"] = {**links["pokemon"], **self._pokemon_links(names)}
                detail["links"] = links
            return detail

    def save_training(self, options: dict | None = None) -> dict:
        from grabber.training import save_training

        with self._lock:
            return save_training(self.conn, options or {})

    def _pokemon_links(self, names) -> dict[str, str]:
        """Map names to visible Pokédex entries that can be opened."""
        links = {}
        if not self._table("pokedex_info"):
            return links
        for name in {" ".join(str(name or "").split()) for name in names}:
            if not name or not self._pokemon_visible(name):
                continue
            row = self.conn.execute("SELECT species FROM pokedex_info WHERE species = ? COLLATE NOCASE", (name,)).fetchone()
            if row:
                links[name] = row["species"]
        return links

    def _pokedex_cross_links(self, species: str, record: dict, items: list) -> dict:
        from grabber.abilities import ability_key
        from grabber.pokedex_pack import _ability

        moves, abilities, linked_items = {}, {}, {}
        learnset = record.get("moves") or {}
        if isinstance(learnset, dict) and self._table("move_info"):
            for group in ("level_up", "tm"):
                for entry in learnset.get(group) or []:
                    name = str((entry or {}).get("move") or "")
                    if name and name not in moves:
                        row = self.conn.execute(
                            "SELECT identifier FROM move_info WHERE name = ? COLLATE NOCASE", (" ".join(name.split()),)
                        ).fetchone()
                        if row:
                            moves[name] = row["identifier"]
        for key in ("ability", "ability2", "hidden_ability"):
            name = str(record.get(key) or "")
            found = self._ability_index().get(ability_key(_ability(name))) if name else None
            if found:
                abilities[name] = found["name"]
        for name in {str(entry.get("item") or "") for entry in items} - {""}:
            row = self.conn.execute("SELECT * FROM item_info WHERE item = ? COLLATE NOCASE", (name,)).fetchone()
            if row and self._item_visible(row["item"], row):
                linked_items[name] = row["item"]
        others = [
            str(entry.get(side) or "")
            for entry in record.get("evolution") or [] if isinstance(entry, dict)
            for side in ("from", "to")
        ]
        return {
            "move": moves, "ability": abilities, "item": linked_items,
            "pokemon": self._pokemon_links(n for n in others if n.casefold() != species.casefold()),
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
            catalog_rows = pokemon_catalog(self.conn, row["species"])
            catalog_row = next(
                (
                    entry
                    for entry in catalog_rows
                    if str(entry.get("species") or "").casefold() == str(row["species"]).casefold()
                ),
                None,
            ) or {}
            routes = list(catalog_row.get("routes") or []) or self._pokemon_routes(row["species"])
            from grabber.availability import availability_for, merged_location_rows, time_text
            from grabber.drafts import pokemon_wiki_observation
            from grabber.pokemon_notes import local_notes_payload

            availability = availability_for(row["species"])
            local_notes = local_notes_payload(self.conn, row["species"])
            spawn_rows = [
                {
                    "location": spawn.get("location") or "",
                    "method": spawn.get("method") or "",
                    "time": time_text(list(spawn.get("times") or [])),
                    "notes": spawn.get("notes") or "",
                    "spawn_key": spawn.get("spawn_key") or "",
                }
                for spawn in local_notes.get("spawns") or []
            ]
            logs = pokemon_log_entries(self.conn, row["species"])
            wiki_status, wiki_diff = self._pokemon_wiki_compare(
                row["species"],
                catalog_row,
                pokemon_wiki_observation(self.conn, row["species"], sorted(routes, key=str.casefold), record),
            )
            self._remember_pokemon_wiki(row["species"], wiki_status, wiki_diff)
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
                "availability": availability.get("availability") or "",
                "availability_notes": local_notes.get("notes") or [],
                "spawns": spawn_rows,
                "locations": merged_location_rows(spawn_rows, routes),
                "sightings": catalog_row.get("sightings") or [],
                "battles": catalog_row.get("battles") or [],
                "items": catalog_row.get("items") or [],
                "links": self._pokedex_cross_links(row["species"], record, catalog_row.get("items") or []),
                "log_entries": logs,
                "review_flags": self._pokemon_review(row["species"], record, catalog_row),
                "wiki_status": wiki_status,
                "wiki_diff": wiki_diff,
                "declined_moves": declined_move_list(self.conn, "pokemon", row["species"]),
            }

    def list_moves(self, options: dict | None = None) -> list[dict]:
        with self._lock:
            return self._move_cards(str((options or {}).get("search") or ""))

    def list_abilities(self, options: dict | None = None) -> list[dict]:
        with self._lock:
            return self._ability_cards(str((options or {}).get("search") or ""))

    def get_ability(self, name: str) -> dict:
        with self._lock:
            from grabber.abilities import ability_key

            key = ability_key(name)
            record = self._ability_index().get(key)
            if not record:
                return {}
            holders = []
            for holder in record.get("holders") or []:
                species = str(holder.get("species") or "")
                holders.append(
                    {
                        "species": species,
                        "dex_number": holder.get("dex_number") or "",
                        "method": ", ".join(holder.get("methods") or []),
                    }
                )
            return {
                "name": record["name"],
                "description": record.get("description") or "",
                "effect": record.get("effect") or "",
                "pokemon_count": len(holders),
                "holders": holders,
            }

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
            learners: dict[str, list[str]] = {}
            for move, species, group, entry in self._learnset_entries():
                if move != key:
                    continue
                if group == "tm":
                    method = str(entry.get("tm") or "TM")
                else:
                    level = entry.get("level")
                    method = f"Level {level}" if level not in (None, "") else "Level up"
                methods = learners.setdefault(species, [])
                if method not in methods:
                    methods.append(method)
            from grabber.moves import default_move_wiki_page, move_record
            from grabber.wiki_cache import wiki_move_status
            from grabber.wiki_text import move_page_text

            record = move_record(self.conn, row["identifier"])
            title = record.get("wiki_page") or default_move_wiki_page(self.conn, record.get("name") or row["name"])
            if title.casefold() == (record.get("name") or "").casefold():
                title = default_move_wiki_page(self.conn, record.get("name") or row["name"])
            proposed = move_page_text(record, record.get("learners"))
            wiki_status = wiki_move_status(self.conn, title, proposed)
            flags = self._move_review(record)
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
                "priority": record.get("priority"),
                "contact": record.get("contact"),
                "target": record.get("target") or "",
                "description": row["description"] or "",
                "wiki_page": title,
                "wiki_status": wiki_status,
                "wiki_diff": self._move_wiki_diff(wiki_status),
                "review_flags": flags,
                "pack_diff": list(record.get("pack_diff") or []),
            }

    def list_locations(self, options: dict | None = None) -> list[dict]:
        with self._lock:
            return self._location_cards(str((options or {}).get("search") or ""))

    def _db_revision(self) -> str:
        return f"{self.conn.total_changes}:{self.conn.execute('PRAGMA data_version').fetchone()[0]}"

    def _ensure_wiki_index_locked(self) -> None:
        from grabber.wiki_index import title_index

        if not self._index_loaded:
            self._index = title_index(self.conn)
            self._index_loaded = True

    def _draft_cache_key(self) -> tuple:
        return (self._db_revision(), id(self._index), len(self._index))

    def _draft_cards_locked(self) -> list[dict]:
        from grabber.drafts import draft_index

        self._ensure_wiki_index_locked()
        key = self._draft_cache_key()
        if self._draft_key == key and self._draft_cards is not None:
            return self._draft_cards
        self._draft_cards = draft_index(self.conn, self._index)
        self._draft_key = key
        return self._draft_cards

    def _draft_observations_locked(self) -> dict:
        from grabber.drafts import find_observations

        self._ensure_wiki_index_locked()
        key = self._draft_cache_key()
        if self._draft_obs_key == key and self._draft_observations is not None:
            return self._draft_observations
        self._draft_observations = find_observations(self.conn, self._index)
        self._draft_obs_key = key
        return self._draft_observations

    @contextmanager
    def wiki_connection(self):
        """Give slow wiki work its own connection so browsing does not wait on it."""
        from grabber.store import _CONNECTION_STATE, connection_state

        if not self._wiki_lock.acquire(blocking=False):
            raise RuntimeError("Another wiki job is still running. Wait for it to finish.")
        side = None
        try:
            with self._lock:
                self.conn.commit()
                self._ensure_wiki_index_locked()
            side = connect(self.db_path, prepare=False, check_same_thread=False)
            side.isolation_level = None  # Never hold a write lock during network calls.
            yield side
        finally:
            try:
                if side is not None:
                    _CONNECTION_STATE.pop(id(side), None)
                    side.close()
                    with self._lock:
                        state = connection_state(self.conn)
                        for key in ("wiki_item_snapshots", "wiki_store_names"):
                            state.pop(key, None)
            finally:
                self._wiki_lock.release()

    def publish_plan(self) -> dict:
        from grabber.wiki_publish import plan_publish

        with self._lock:
            before = self._db_revision()
            if self._publish_plan is not None and self._publish_plan_revision == before:
                return self._publish_plan
        with self.wiki_connection() as side:
            plan = plan_publish(side, self._index)
        with self._lock:
            # Only reuse the plan when nothing else changed while it was built.
            if self._db_revision().split(":")[0] == before.split(":")[0]:
                self._publish_plan = plan
                self._publish_plan_revision = self._db_revision()
            else:
                self.clear_publish_plan()
            self._publish_observations = None
            self._publish_observations_revision = None
        return plan

    def publish_observations_locked(self) -> dict:
        from grabber.drafts import find_observations
        from grabber.wiki_index import title_index

        revision = self._db_revision()
        if self._publish_observations is not None and self._publish_observations_revision == revision:
            return self._publish_observations
        if not self._index_loaded:
            self._index = title_index(self.conn)
            self._index_loaded = True
        self._publish_observations = find_observations(self.conn, self._index)
        self._publish_observations_revision = revision
        return self._publish_observations

    def clear_publish_plan(self) -> None:
        self._publish_plan = None
        self._publish_plan_revision = None
        self._publish_observations = None
        self._publish_observations_revision = None

    def draft_page(self, title: str, kind: str = "") -> dict:
        from grabber.drafts import build_draft_page

        with self._lock:
            observations = self._draft_observations_locked()
            return build_draft_page(self.conn, title, kind, self._index, observations)

    def list_drafts(self, options: dict | None = None) -> list[dict]:
        search = str((options or {}).get("search") or "").casefold()
        with self._lock:
            drafts = list(self._draft_cards_locked())
            if search:
                drafts = [
                    row
                    for row in drafts
                    if search in row["title"].casefold() or search in row["kind"].casefold()
                ]
            return drafts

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
                "compact_wheel": self._compact_wheel_enabled(),
                "compact_expanded": bool(self.overlay and self.overlay.expanded),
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
                "share_email": SHARE_EMAIL,
                "pokemon_sort": get_setting(self.conn, "pokemon_sort_column", "dex") or "dex",
                "pokemon_sort_reverse": get_setting(self.conn, "pokemon_sort_reverse", "0") == "1",
                "move_sort": get_setting(self.conn, "move_sort_column", "name") or "name",
                "move_sort_reverse": get_setting(self.conn, "move_sort_reverse", "0") == "1",
                "db_path": str(self.db_path),
                "data_dir": str(self.db_path.parent),
                "out_dir": str(self.out_dir),
                "readme": str(readme) if readme else "",
                "client": str(self.client) if self.client else "",
                "editor_mode": EDITOR_MODE,
                "player_mode_name": PLAYER_MODE,
                "item_layout": _item_layout(self.conn),
            }

    def wiki_pages(self, options: dict | None = None) -> list[str]:
        needle = str((options or {}).get("search") or "").strip().casefold()
        with self._lock:
            if not self._table("wiki_pages"):
                return []
            titles = [
                str(row["title"])
                for row in self.conn.execute("SELECT title FROM wiki_pages ORDER BY title")
                if row["title"]
            ]
        if needle and needle != "match name":
            titles = [title for title in titles if needle in title.casefold()]
        return titles

    def wiki_page_hint(self, options: dict | None = None) -> dict:
        title = str((options or {}).get("title") or "").strip()
        item = str((options or {}).get("item") or "").strip()
        with self._lock:
            if title.casefold() == "match name" and item:
                title = self._matched_wiki_title(item)
            return {"title": title, "hint": self._wiki_page_hint(title)}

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

    def _matched_wiki_title(self, item: str) -> str:
        from grabber.wiki_index import canonical_title, title_index

        index = self._index if self._index_loaded else title_index(self.conn)
        return canonical_title(item, index) if index else item.strip()

    def _wiki_page_hint(self, title: str) -> str:
        cleaned = (title or "").strip()
        if not cleaned:
            return ""
        if not self._table("wiki_pages"):
            return "Wiki page list is not loaded yet."
        found = self.conn.execute(
            "SELECT 1 FROM wiki_pages WHERE title = ? COLLATE NOCASE",
            (cleaned,),
        ).fetchone()
        if found:
            return "This page exists on the wiki."
        if not self.conn.execute("SELECT 1 FROM wiki_pages LIMIT 1").fetchone():
            return "Wiki page list is not loaded yet."
        return "No wiki page with this title yet."

    def _pokemon_review(self, species: str, record: dict, catalog_row: dict) -> list[str]:
        saved = self._error_checks.get(("pokemon", species.casefold()))
        if saved is not None:
            return list(saved)
        flags = list(catalog_row.get("review_flags") or [])
        if flags:
            return flags
        return pokemon_review_flags(
            species,
            str(catalog_row.get("dex_number") or record.get("dex_number") or ""),
            record,
            declined_moves=declined_move_words(self.conn, "pokemon", species),
        )

    def _pokemon_observations(self) -> dict:
        from grabber.drafts import find_observations

        return find_observations(self.conn)

    def _pokemon_wiki_compare(self, species: str, catalog_row: dict | None = None, observations: dict | None = None) -> tuple[str, list[str]]:
        from grabber.drafts import pokemon_update_text
        from grabber.pokedex import pokedex_record
        from grabber.wiki_cache import cached_item, wiki_pokemon_diff_reasons, wiki_pokemon_status

        entry = ((observations or {}).get("pokemon") or {}).get(species) or {}
        routes = list(entry.get("routes") or (catalog_row or {}).get("routes") or [])
        battle = list(entry.get("battle") or [])
        pokedex = entry.get("pokedex") or pokedex_record(self.conn, species)
        snapshot = cached_item(self.conn, species)
        current = snapshot["wikitext"] if snapshot and snapshot.get("wikitext") else ""
        proposed = pokemon_update_text(current, species, routes, battle, pokedex, self.conn)
        status = wiki_pokemon_status(self.conn, species, proposed)
        reasons = wiki_pokemon_diff_reasons(self.conn, species, proposed) if status != "matches" else []
        if status == "matches":
            reasons = []
        return status, reasons

    def _remember_pokemon_wiki(self, species: str, status: str, reasons: list[str]) -> None:
        name = " ".join(str(species or "").split()).casefold()
        if name:
            self._pokemon_wiki[name] = (status, list(reasons))

    def _cached_pokemon_wiki(self, species: str) -> tuple[str, list[str]]:
        found = self._pokemon_wiki.get(" ".join(str(species or "").split()).casefold())
        if not found:
            return "", []
        return found[0], list(found[1])

    def _move_review(self, record: dict) -> list[str]:
        saved = self._error_checks.get(("move", str(record.get("identifier") or "").casefold()))
        if saved is not None:
            return list(saved)
        return move_review_flags(record)

    def _move_wiki_diff(self, status: str) -> list[str]:
        if status == "unchecked":
            return ["wiki text has not been checked yet"]
        if status == "missing":
            return ["wiki page is missing"]
        if status == "custom":
            return ["wiki page is a custom article"]
        if status == "differs":
            return ["wiki page differs from the grabber draft"]
        return []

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
        limit: int | None,
        *,
        respect_hidden: bool,
        hide_locations: bool | None = None,
        hide_sessions: bool | None = None,
        event_id=None,
    ) -> list[dict]:
        if limit is not None:
            limit = max(1, int(limit))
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
                    str(fields.get("detail") or ""),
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
                    **({"detail": str(fields["detail"])} if fields.get("detail") else {}),
                }
            )
            if limit is not None and len(found) >= limit:
                break
        wanted = str(event_id or "").strip()
        if wanted and status in {"", "all"} and not any(str(row["id"]) == wanted for row in found):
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
                        **({"detail": str(fields["detail"])} if fields.get("detail") else {}),
                    },
                )
        return found

    def _item_cards(self, search: str) -> list[dict]:
        if not self._table("item_info"):
            return []
        needle = search.casefold().strip()
        for saved_key in list(self._error_checks):
            if saved_key[0] == "item":
                self._error_checks.get(saved_key)
        checks = tuple((key, tuple(flags)) for key, flags in self._error_checks.items() if key[0] == "item")
        key = (self._db_revision(), self._index_loaded, id(self._index), self.media_mode, checks)
        cached = getattr(self, "_item_cache", None)
        if cached is None or cached[0] != key:
            built = self._build_item_cards()
            # Building may create tables, so take the revision afterwards.
            cached = self._item_cache = ((self._db_revision(), *key[1:]), built)
        now = self._item_new_now()
        return [
            {**card, "is_new": _item_is_new(first_seen, now)}
            for hay, first_seen, card in cached[1]
            if not needle or needle in hay
        ]

    def _build_item_cards(self) -> list[tuple[str, str, dict]]:
        hide = self._hide_unseen()
        self._seen_items = self._encountered("item") if hide else set()
        index = self._index if self._index_loaded else None
        cards = []
        rows = self.conn.execute(
            """
            SELECT item, description, thumbnail, wiki_page, thumbnail_source, category, sell_value, shops, first_seen_at
            FROM item_info
            ORDER BY item COLLATE NOCASE
            """
        ).fetchall()
        rows = [row for row in rows if not hide or self._item_visible(row["item"], row)]
        catalog = {
            str(entry["item"]).casefold(): entry
            for entry in confirmed_item_catalog(self.conn, index, {str(row["item"]).casefold() for row in rows})
        }
        for row in rows:
            hay = f"{row['item']} {row['category']} {row['description']} {row['wiki_page']}".casefold()
            thumbnail_url = self.media_url(row["thumbnail"])
            has_thumbnail = bool(thumbnail_url)
            has_description = bool((row["description"] or "").strip())
            shops = parse_shops(row["shops"])
            entry = catalog.get(str(row["item"]).casefold())
            if entry:
                flags = list(entry.get("review_flags") or [])
                wiki_status = entry.get("wiki_status") or "unchecked"
                wiki_diff = list(entry.get("wiki_diff") or [])
                harvest_count = int(entry.get("harvest_count") or 0)
                average_xp = entry.get("average_xp") if entry.get("average_xp") != "" else ""
                skill = entry.get("skill") or ""
                total_xp = entry.get("total_xp") or 0
            else:
                flags = item_review_flags(
                    row["item"],
                    row["description"] or "",
                    has_thumbnail=has_thumbnail,
                )
                found = item_found_record(self.conn, row["item"])
                wiki_status, wiki_diff = item_wiki_compare(
                    self.conn,
                    row["item"],
                    row["description"] or "",
                    row["sell_value"],
                    shops,
                    found.get("found_places") or [],
                    found.get("battle_loot") or [],
                )
                harvest_count = len(found.get("harvests") or [])
                average_xp = ""
                skill = ""
                total_xp = 0
            saved_flags = self._error_checks.get(("item", str(row["item"]).casefold()))
            if saved_flags is not None:
                flags = list(saved_flags)
            cards.append((hay, row["first_seen_at"] or "",
                {
                    "item": row["item"],
                    "category": row["category"] or "",
                    "description": row["description"] or "",
                    "sell_value": row["sell_value"],
                    "wiki_page": row["wiki_page"] or "",
                    "has_description": has_description,
                    "has_thumbnail": has_thumbnail,
                    "is_new": _item_is_new(row["first_seen_at"] or "", self._item_new_now()),
                    "needs_review": bool(flags),
                    "review_flags": flags,
                    "wiki_status": wiki_status,
                    "wiki_diff": wiki_diff,
                    "thumbnail_url": thumbnail_url,
                    "buy_cost": buy_cost_label(shops),
                    "stores": shops_summary(shops),
                    "harvest_count": harvest_count,
                    "average_xp": average_xp,
                    "skill": skill,
                    "total_xp": total_xp,
                }
            ))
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
            from grabber.availability import availability_places, availability_search_text
            from grabber.pokedex import pokedex_record
            from grabber.pokemon_notes import notes_search_text

            guide_places = availability_places(row["species"])
            local_note_text = notes_search_text(self.conn, row["species"])

            record = pokedex_record(self.conn, row["species"])
            flags = self._pokemon_review(
                row["species"],
                record,
                {"dex_number": row["dex_number"] or "", "review_flags": []},
            )
            wiki_status, wiki_diff = self._cached_pokemon_wiki(row["species"])
            review_text = " ".join(flags) if flags else "clear"
            hay = (
                f"{row['species']} {row['dex_number']} {row['types']} {row['category']} "
                f"{' '.join(routes)} {' '.join(guide_places)} {availability_search_text(row['species'])} {local_note_text} {wiki_status} {review_text}"
            ).casefold()
            if needle and needle not in hay:
                continue
            cards.append(
                {
                    "species": row["species"],
                    "dex_number": row["dex_number"] or "",
                    "types": row["types"] or "",
                    "category": row["category"] or "",
                    "description": row["description"] or "",
                    "routes": routes,
                    "availability_places": guide_places,
                    "availability_search": availability_search_text(row["species"]),
                    "notes_search": local_note_text,
                    "encounters": encounters.get(str(row["species"]).casefold(), 0),
                    "has_stolen": str(row["species"] or "").casefold() in stolen,
                    "needs_review": bool(flags),
                    "review_flags": flags,
                    "review_text": review_text,
                    "wiki_status": wiki_status,
                    "wiki_diff": wiki_diff,
                }
            )
        self._seen_pokemon = None
        return cards

    def _move_cards(self, search: str) -> list[dict]:
        if not self._table("move_info"):
            return []
        from grabber.moves import move_catalog

        needle = search.casefold().strip()
        learners = self._move_learners()
        seen_pokemon = self._encountered("pokemon")
        seen_moves = self._encountered("move")
        cards = []
        for record in move_catalog(self.conn):
            if not self._move_visible(record["name"], learners, seen_pokemon, seen_moves):
                continue
            flags = self._move_review(record)
            review_text = " ".join(flags) if flags else "clear"
            wiki_page = record.get("wiki_page") or record["name"]
            wiki_status = record.get("wiki_status") or "unchecked"
            hay = (
                f"{record['name']} {record['identifier']} {record.get('type') or ''} "
                f"{record.get('category') or ''} {record.get('description') or ''} "
                f"{wiki_page} {wiki_status} {review_text}"
            ).casefold()
            if needle and needle not in hay:
                continue
            cards.append(
                {
                    "identifier": record["identifier"],
                    "name": record["name"],
                    "type": record.get("type") or "",
                    "category": record.get("category") or "",
                    "power": record.get("power"),
                    "accuracy": record.get("accuracy"),
                    "pp": record.get("pp"),
                    "priority": record.get("priority"),
                    "description": record.get("description") or "",
                    "wiki_page": wiki_page,
                    "needs_review": bool(flags),
                    "review_flags": flags,
                    "review_text": review_text,
                    "wiki_status": wiki_status,
                    "pack_diff": list(record.get("pack_diff") or []),
                }
            )
        return cards

    def _ability_cards(self, search: str) -> list[dict]:
        needle = search.casefold().strip()
        cards = []
        for record in self._ability_index().values():
            holders = list(record.get("holders") or [])
            hay = f"{record['name']} {record.get('description') or ''} {record.get('effect') or ''}".casefold()
            if needle and needle not in hay:
                continue
            cards.append(
                {
                    "name": record["name"],
                    "description": record.get("description") or "",
                    "effect": record.get("effect") or "",
                    "boosts_encounters": bool(record.get("boosts_encounters")),
                    "pokemon_count": len(holders),
                }
            )
        cards.sort(key=lambda row: row["name"].casefold())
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


def _item_layout(conn: sqlite3.Connection) -> dict:
    def parsed(key: str, fallback):
        raw = get_setting(conn, key, "")
        if not raw:
            return fallback
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            return fallback
        return value if isinstance(value, type(fallback)) else fallback

    split = get_setting(conn, "item_split", "")
    return {
        "category": get_setting(conn, "item_category_filter", "All categories") or "All categories",
        "sort": get_setting(conn, "item_sort_column", "item") or "item",
        "reverse": get_setting(conn, "item_sort_reverse", "0") == "1",
        "split": int(split) if split.isdigit() else 0,
        "columns": parsed("item_column_widths", {}),
        "fields": parsed("item_field_heights", {}),
    }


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
