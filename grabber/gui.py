"""Small review window for log facts and notes taken while playing."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import END, BOTH, LEFT, HORIZONTAL, BooleanVar, Menu, Menubutton, RIGHT, TOP, VERTICAL, WORD, X, Y, Canvas, Frame, PanedWindow, StringVar, Text, Tk, Toplevel, filedialog, ttk, messagebox

from PIL import Image, ImageTk

from grabber.drafts import draft_catalog, find_observations, pokemon_update_text
from grabber.moves import (
    apply_pack_move,
    delete_move,
    move_catalog,
    move_record,
    save_move_record,
)
from grabber.paths import frozen, readme_path, source_root
from grabber.export import export_harvests, export_packs, refresh_harvest_sheet
from grabber.review import (
    apply_item_move_fix,
    apply_pokemon_move_fix,
    clean_description,
    decline_move_fix,
    declined_move_list,
    declined_move_words,
    forget_declined_move_fix,
    item_review_flags,
    misspelled_item_moves,
    misspelled_pokemon_moves,
    move_review_flags,
    pokemon_review_flags,
)
from grabber.wiki_cache import (
    cached_item,
    refresh_item_snapshots,
    wiki_pokemon_diff_reasons,
    wiki_pokemon_status,
)
from grabber.wiki_auth import clear_login, reserved_account, save_login, saved_username
from grabber.wiki_publish import (
    MEDIA_LICENSE_BY_LABEL,
    MEDIA_LICENSE_LABELS,
    Wiki,
    copyright_item_names,
    media_license_label,
    plan_publish,
    publish_plan,
    publish_total,
    resolve_media_license,
)
from grabber.wiki_text import item_image_name, item_page_text, keep_wiki_item_extras, move_page_text, publish_item_types

MATCH_NAME_CHOICE = "Match name"
from grabber.items import (
    backfill_harvest_locations,
    backfill_loot_thumbnails,
    clean_shop_stores,
    confirmed_item_catalog,
    delete_item,
    is_item_thumbnail,
    item_log_entries,
    item_record,
    fill_base_thumbnails_from_quality,
    fill_empty_item_wiki_pages,
    keep_item_thumbnails,
    known_locations,
    latest_map_place,
    location_source_before,
    location_visit_ids,
    named_place,
    parse_shops,
    rewrite_location_event,
    stamp_harvest_location,
    remember_loot_icons_for,
    remember_scanned_item,
    stamp_confirmed_battle_items,
    rename_item,
    resolve_store_name,
    save_item_record,
    save_thumbnail,
    shops_summary,
    shops_text,
    add_item_shop,
    add_shop_service,
    parse_buy_cost,
    remove_item_shop,
)
from grabber.item_scan import read_hovered_item
from grabber.pokedex_scan import read_open_pokedex
from grabber.skill_scan import read_open_skill
from grabber.skills import (
    add_skill_unlock,
    delete_skill,
    delete_skill_unlocks,
    item_skill_unlock_text,
    item_skill_unlocks,
    save_skill_details,
    save_skill_scan,
    save_skill_unlock,
    skill_catalog,
    skill_record,
    skill_thumbnail,
)
from grabber.battles import refresh_battles, store_battle_loot
from grabber.pokedex import (
    evolution_text,
    height_label,
    moves_text,
    parse_evolution_text,
    parse_moves_text,
    STAT_KEYS,
    computed_stat_total,
    pokedex_has_data,
    pokedex_record,
    pokemon_dex_number,
    save_pokedex_record,
    save_pokedex_scan,
    weight_label,
)
from grabber.pokemon import (
    backfill_tracker_locations,
    drop_johto_tracker_rows,
    latest_area,
    delete_pokemon,
    pokemon_catalog,
    pokemon_log_entries,
    reject_settlement_pokemon_rows,
    stamp_new_tracker_locations,
    stamp_tracker_location,
)
from grabber.share import SHARE_EMAIL, open_share_draft, write_confirmed_share
from grabber.hotkey import (
    DEFAULT_ITEM_SCAN_HOTKEY,
    DEFAULT_POKEDEX_SCAN_HOTKEY,
    DEFAULT_SCREENSHOT_HOTKEY,
    GlobalHotkey,
    binding_from_keycode,
    parse_hotkey,
)
from grabber.ingest import client_root, scan_logs, watch_once
from grabber.screenshot import (
    capture,
    capture_for_events,
    drop_unreferenced_pictures,
    expire_player_pictures,
    pictures_for_event,
    release_pictures,
)
from grabber.spoilers import (
    JOURNAL_MODE,
    WIKI_MODE,
    hide_spoilers,
    hide_unseen,
    hold_back_spoilers,
    journal_mode,
    player_view,
    set_hide_spoilers,
    set_hold_back_spoilers,
    set_player_view,
    visible_item,
    visible_move,
    visible_pokemon,
    visible_skill,
)
from grabber.store import backfill_editor_picture_marks
from grabber.store import (
    EDITOR_MODE,
    PLAYER_MODE,
    app_mode,
    auto_screenshot_kinds,
    connect,
    get_setting,
    counts,
    delete_events,
    confirm_session_rows,
    insert_event,
    list_events,
    picture_retention_key,
    player_mode,
    preserve_editor_photos,
    set_auto_screenshot_kinds,
    set_setting,
    set_status,
    update_event,
    utc_now,
)
from grabber.xp_watch import (
    XpWatch,
    apply_loot_edit,
    attach_loot,
    attach_note,
    discard_shots,
    fill_xp,
    store_area,
    store_battles,
    store_xp,
)
from grabber.update import INSTALLER_URL, check_for_update, current_version, fetch_latest
from grabber.tour import TourGuide
from grabber.wiki_index import (
    align_subjects,
    canonical_title,
    category_names,
    groups_for,
    load_pages,
    place_title,
    refresh_pages,
    title_index,
    titles_in_group,
)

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


class GrabberApp:
    def __init__(self, root: Tk, db_path: Path, out_dir: Path, client: Path | None):
        self.root = root
        self.db_path = db_path
        self.out_dir = out_dir
        self.client = client_root(client)
        self.conn = connect(db_path)
        self.watching = StringVar(value="1")
        self._watch_caught_up = False
        self._watch_armed = False
        saved_status = get_setting(self.conn, "status_filter", "")
        if saved_status not in {"all", "confirmed", "raw", "rejected", "user"}:
            has_raw = self.conn.execute("SELECT 1 FROM events WHERE status = 'raw' LIMIT 1").fetchone()
            saved_status = "raw" if has_raw else "all"
        self.status_filter = StringVar(value=saved_status)
        self.view_filter = StringVar(value="all")
        self.search_var = StringVar()
        self.hide_locations = get_setting(self.conn, "hide_locations", "0") == "1"
        self.hide_sessions = get_setting(self.conn, "hide_sessions", "0") == "1"
        self.kind_var = StringVar(value="loot")
        self.category_var = StringVar(value="All pages")
        self.subject_var = StringVar()
        self.summary_var = StringVar()
        self.detail_var = StringVar()
        self.shot_var = StringVar(value="0")
        self.page_hint_var = StringVar()
        self.status_var = StringVar()
        self.pages: list[tuple[str, list[str]]] = []
        self.index: dict[str, str] = {}
        self.hotkey: GlobalHotkey | None = None
        self.item_scan_hotkey: GlobalHotkey | None = None
        self.pokedex_scan_hotkey: GlobalHotkey | None = None
        self._shot_busy = False
        self._closing = False
        self.xp_watch = XpWatch()
        self.xp_var = StringVar(value=get_setting(self.conn, "watch_xp", "1"))
        self.item_scan_on = False
        self._item_scan_busy = False
        self._item_scan_last = ""
        self.skill_scan_on = False
        self._skill_scan_busy = False
        self._skill_scan_last = ""
        self.pokedex_scan_on = False
        self._pokedex_scan_busy = False
        self._pokedex_scan_last = ""
        self._update_info: dict | None = None
        self._update_checking = False
        self.tour: TourGuide | None = None
        self._geometry_ready = False
        self._geometry_save_after: str | None = None
        self._window_geometry = ""

        root.title(f"Field Ledger {current_version()}")
        self._restore_window_geometry()
        self.item_choice = StringVar()
        self.item_name_var = StringVar()
        self.item_missing_only = StringVar(value="0")
        self.item_review_only = StringVar(value="0")
        self.item_wiki_diff_only = StringVar(value="0")
        self.item_review_var = StringVar()
        self.draft_kind = StringVar(value="All drafts")
        self.draft_choice = StringVar()
        self._draft_catalog: list[dict] = []
        self._publish_busy = False
        self._wiki_import_busy = False
        self.dark_mode = BooleanVar(value=get_setting(self.conn, "dark_mode", "0") == "1")
        self._native_theme = ttk.Style().theme_use()
        self.item_category_filter = StringVar(value=get_setting(self.conn, "item_category_filter", "All categories"))
        self.item_search = StringVar()
        self._item_sort_column = get_setting(self.conn, "item_sort_column", "item")
        self._item_sort_reverse = get_setting(self.conn, "item_sort_reverse", "0") == "1"
        self.item_wiki_var = StringVar()
        self.item_hint_var = StringVar()
        self.item_stats_var = StringVar()
        self.item_seen_var = StringVar(value="0 items seen")
        self.skill_choice = StringVar()
        self.skill_seen_var = StringVar(value="0 skills saved")
        self.skill_stats_var = StringVar()
        self._skill_catalog: list[dict] = []
        self._skill_syncing = False
        self.pokemon_choice = StringVar()
        self.pokemon_stats_var = StringVar()
        self.pokemon_seen_var = StringVar(value="0 Pokémon seen")
        self.pokemon_route_filter = StringVar(value=get_setting(self.conn, "pokemon_route_filter", "All routes"))
        self.pokemon_search = StringVar()
        self.pokemon_wiki_diff_only = StringVar(value="0")
        self.pokemon_review_only = StringVar(value="0")
        self.move_choice = StringVar()
        self.move_stats_var = StringVar()
        self.move_seen_var = StringVar(value="0 moves saved")
        self.move_search = StringVar()
        self.move_type_filter = StringVar(value="All types")
        self.move_category_filter = StringVar(value="All categories")
        self.move_wiki_diff_only = StringVar(value="0")
        self.move_review_only = StringVar(value="0")
        self._move_sort_column = get_setting(self.conn, "move_sort_column", "name")
        self._move_sort_reverse = get_setting(self.conn, "move_sort_reverse", "0") == "1"
        self._move_catalog: list[dict] = []
        self._move_syncing = False
        self._pokemon_sort_column = get_setting(self.conn, "pokemon_sort_column", "species")
        self._pokemon_sort_reverse = get_setting(self.conn, "pokemon_sort_reverse", "0") == "1"
        self._thumb_photo = None
        self._item_catalog: list[dict] = []
        self._pokemon_catalog: list[dict] = []
        self._error_checks: dict[tuple[str, str], list[str]] = {}
        self._build()
        self.status_var.set("Loading saved notes...")
        self.root.update_idletasks()
        backfill_harvest_locations(self.conn)
        backfill_tracker_locations(self.conn)
        drop_johto_tracker_rows(self.conn)
        reject_settlement_pokemon_rows(self.conn)
        drop_unreferenced_pictures(self.conn, self.db_path.parent / "screenshots")
        backfill_loot_thumbnails(self.conn, self.db_path)
        keep_item_thumbnails(self.conn, self.db_path)
        fill_base_thumbnails_from_quality(self.conn, self.db_path)
        backfill_editor_picture_marks(self.conn)
        confirm_session_rows(self.conn)
        self._confirm_matching_rows()
        clean_shop_stores(self.conn)
        self._start_hotkey()
        self._start_scan_hotkeys()
        self._load_cached_pages()
        root.after(1, self._finish_startup)
        if not self.pages:
            root.after(300, self.download_pages)
        elif self.conn.execute("SELECT 1 FROM wiki_item_cache LIMIT 1").fetchone() is None:
            root.after(400, self._refresh_wiki_item_cache)
        root.after(250, self._startup_notices)
        root.after(60000, self._refresh_new_items)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Configure>", self._on_root_configure, add="+")
        self._arm_watch()

    def _finish_startup(self) -> None:
        if self._closing:
            return
        self._refresh_items_tab()
        self._refresh_skills_tab()
        self._refresh_pokemon_tab()
        self._refresh_moves_tab()
        self.root.after(1, self._refresh_drafts_tab)
        self.root.after(1, self._refresh_sheet)
        self.root.after(50, self._finish_window_geometry)
        self.status_var.set("Ready.")

    def _build(self) -> None:
        self._apply_theme()
        menu_bar = ttk.Frame(self.root, padding=(6, 2, 6, 0))
        menu_bar.pack(fill=X)
        self.file_menu = Menu(menu_bar, tearoff=0)
        self.file_menu.add_command(label="Open data folder", command=self._open_data_folder)
        self.file_menu.add_command(label="Open spreadsheet", command=self.export_sheet)
        self.file_menu.add_command(label="Open readme", command=self._open_readme)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Check for updates", command=lambda: self.check_updates(manual=True))
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Restart tool", command=self.restart_tool)
        self.view_menu = Menu(menu_bar, tearoff=0)
        self.view_menu.add_checkbutton(label="Dark mode", variable=self.dark_mode, command=self._toggle_dark_mode)
        self.mode_var = StringVar(value=app_mode(self.conn))
        self.player_view_var = StringVar(value=player_view(self.conn))
        self.hide_spoilers_var = BooleanVar(value=hide_spoilers(self.conn) or journal_mode(self.conn))
        self.retention_var = StringVar(value=picture_retention_key(self.conn))
        self.preserve_editor_var = BooleanVar(value=preserve_editor_photos(self.conn))
        self.view_menu.add_separator()
        self.player_menu = Menu(self.view_menu, tearoff=0)
        self.player_menu.add_radiobutton(
            label="Journal Mode",
            variable=self.player_view_var,
            value=JOURNAL_MODE,
            command=self._set_journal_mode,
        )
        self.player_menu.add_radiobutton(
            label="Wiki Mode",
            variable=self.player_view_var,
            value=WIKI_MODE,
            command=self._set_wiki_play_mode,
        )
        self.view_menu.add_cascade(label="Player mode", menu=self.player_menu)
        self.view_menu.add_radiobutton(
            label="Editor mode",
            variable=self.mode_var,
            value=EDITOR_MODE,
            command=self._set_app_mode,
        )
        self.view_menu.add_separator()
        self.view_menu.add_radiobutton(
            label="Do not save pictures",
            variable=self.retention_var,
            value="none",
            command=self._set_picture_retention,
        )
        self.view_menu.add_radiobutton(
            label="Keep pictures for 1 hour",
            variable=self.retention_var,
            value="1h",
            command=self._set_picture_retention,
        )
        self.view_menu.add_radiobutton(
            label="Keep pictures for 1 day",
            variable=self.retention_var,
            value="1d",
            command=self._set_picture_retention,
        )
        self.view_menu.add_radiobutton(
            label="Keep pictures for 3 days",
            variable=self.retention_var,
            value="3d",
            command=self._set_picture_retention,
        )
        self.view_menu.add_checkbutton(
            label="Preserve editor photos",
            variable=self.preserve_editor_var,
            command=self._set_preserve_editor_photos,
        )
        self.client_menu = Menu(menu_bar, tearoff=0)
        self.client_menu.add_command(label="Rescan client files", command=self.rescan)
        self.client_menu.add_command(label="Import Pokédex", command=self.import_pokedex_pack)
        self.client_menu.add_command(label="Import items", command=self.import_item_pack)
        self.client_menu.add_command(label="Import moves", command=self.import_move_pack)
        self.client_menu.add_command(label="Export packs", command=self.export)
        self.client_menu.add_separator()
        self.client_menu.add_checkbutton(
            label="Watch while playing",
            variable=self.watching,
            onvalue="1",
            offvalue="0",
            command=self._arm_watch,
        )
        self.client_menu.add_checkbutton(
            label="Read on-screen XP",
            variable=self.xp_var,
            onvalue="1",
            offvalue="0",
            command=self._toggle_xp,
        )
        self.wiki_menu = Menu(menu_bar, tearoff=0)
        self.wiki_menu.add_command(label="Update wiki pages", command=self.download_pages)
        self.wiki_menu.add_command(label="Import from Wiki", command=self.import_from_wiki)
        self.wiki_menu.add_command(label="Publish wiki changes", command=self.publish_wiki)
        self.wiki_menu.add_command(label="Send confirmed logs", command=self.send_confirmed)
        self.wiki_menu.add_separator()
        self.wiki_menu.add_command(label="Wiki login", command=self.wiki_login)
        self.wiki_menu.add_command(label="Wiki logout", command=self.wiki_logout)
        self.help_menu = Menu(menu_bar, tearoff=0)
        self.help_menu.add_command(label="Start tour", command=self.start_tour)
        self.hotkeys_menu = Menu(menu_bar, tearoff=0)
        self._hotkey_submenus: list[Menu] = []
        self._refresh_hotkeys_menu()
        self._menus = (
            self.file_menu,
            self.view_menu,
            self.client_menu,
            self.wiki_menu,
            self.hotkeys_menu,
            self.help_menu,
            self.player_menu,
            *self._hotkey_submenus,
        )
        self.menu_bar = menu_bar
        self.file_button = self._add_menu_button(menu_bar, "File", self.file_menu)
        self.view_button = self._add_menu_button(menu_bar, "View", self.view_menu)
        self.client_button = self._add_menu_button(menu_bar, "Client", self.client_menu)
        self.wiki_button = self._add_menu_button(menu_bar, "Wiki", self.wiki_menu)
        self.hotkeys_button = self._add_menu_button(menu_bar, "Hotkeys", self.hotkeys_menu)
        self.help_button = self._add_menu_button(menu_bar, "Help", self.help_menu)
        self.root.bind("<Alt-f>", lambda event: self._open_menu(self.file_button, self.file_menu, event))
        self.root.bind("<Alt-F>", lambda event: self._open_menu(self.file_button, self.file_menu, event))
        self.root.bind("<Alt-v>", lambda event: self._open_menu(self.view_button, self.view_menu, event))
        self.root.bind("<Alt-V>", lambda event: self._open_menu(self.view_button, self.view_menu, event))
        self.root.bind("<Alt-c>", lambda event: self._open_menu(self.client_button, self.client_menu, event))
        self.root.bind("<Alt-C>", lambda event: self._open_menu(self.client_button, self.client_menu, event))
        self.root.bind("<Alt-w>", lambda event: self._open_menu(self.wiki_button, self.wiki_menu, event))
        self.root.bind("<Alt-W>", lambda event: self._open_menu(self.wiki_button, self.wiki_menu, event))
        self.root.bind("<Alt-h>", lambda event: self._open_menu(self.help_button, self.help_menu, event))
        self.root.bind("<Alt-H>", lambda event: self._open_menu(self.help_button, self.help_menu, event))

        bar = ttk.Frame(self.root, padding=8)
        bar.pack(fill=X)
        self.watch_check = ttk.Checkbutton(
            bar, text="Watch while playing", variable=self.watching, onvalue="1", offvalue="0", command=self._arm_watch
        )
        self.watch_check.pack(side=LEFT)
        self.xp_check = ttk.Checkbutton(
            bar, text="Read on-screen XP", variable=self.xp_var, onvalue="1", offvalue="0", command=self._toggle_xp
        )
        self.xp_check.pack(side=LEFT, padx=8)
        self.publish_button = ttk.Button(bar, text="Publish wiki changes", command=self.publish_wiki)
        self.publish_button.pack(side=LEFT)
        self.tour_button = ttk.Button(bar, text="Tour", command=self.start_tour)
        self.tour_button.pack(side=LEFT, padx=(8, 0))
        self.spoiler_button = ttk.Checkbutton(
            bar,
            text="Hide Spoilers",
            variable=self.hide_spoilers_var,
            command=self._toggle_hide_spoilers,
        )
        self.spoiler_button.pack(side=RIGHT)

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=BOTH, expand=True)
        log_tab = ttk.Frame(notebook)
        items_tab = ttk.Frame(notebook)
        skills_tab = ttk.Frame(notebook)
        pokemon_tab = ttk.Frame(notebook)
        moves_tab = ttk.Frame(notebook)
        drafts_tab = ttk.Frame(notebook)
        self.drafts_tab = drafts_tab
        notebook.add(log_tab, text="Log")
        notebook.add(items_tab, text="Items")
        notebook.add(skills_tab, text="Skills")
        notebook.add(pokemon_tab, text="Pokémon")
        notebook.add(moves_tab, text="Move Sets")
        notebook.add(drafts_tab, text="Drafts")
        notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self.notebook = notebook
        self._style_notebook_tabs()
        self._item_syncing = False
        self._pokemon_syncing = False
        self._draft_syncing = False

        filters = ttk.Frame(log_tab, padding=(8, 0, 8, 6))
        filters.pack(fill=X)
        self.log_filters = filters
        ttk.Label(filters, text="Status").pack(side=LEFT)
        status_box = ttk.Combobox(
            filters, textvariable=self.status_filter, values=("raw", "user", "confirmed", "rejected", "all"), width=12, state="readonly"
        )
        status_box.pack(side=LEFT, padx=(6, 12))
        status_box.bind("<<ComboboxSelected>>", lambda _event: self._save_status_filter())
        ttk.Label(filters, text="Filter").pack(side=LEFT)
        self.view_box = ttk.Combobox(filters, textvariable=self.view_filter, values=("all",), width=18, state="readonly")
        self.view_box.pack(side=LEFT, padx=(6, 8))
        self.view_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Label(filters, text="Search").pack(side=LEFT, padx=(8, 4))
        search = ttk.Entry(filters, textvariable=self.search_var, width=28)
        search.pack(side=LEFT)
        search.bind("<KeyRelease>", lambda _event: self.refresh())
        self.location_button = ttk.Button(filters, command=self._toggle_locations)
        self.location_button.pack(side=LEFT, padx=(8, 0))
        self._label_location_button()
        self.session_button = ttk.Button(filters, command=self._toggle_sessions)
        self.session_button.pack(side=LEFT, padx=(8, 0))
        self._label_session_button()
        self.battle_cleanup_button = ttk.Button(filters, text="Clean up battles", command=self._clean_up_battles)
        self.battle_cleanup_button.pack(side=LEFT, padx=(8, 0))

        body = ttk.Frame(log_tab, padding=(8, 0, 8, 8))
        body.pack(fill=BOTH, expand=True)
        columns = ("status", "patch", "kind", "subject", "wiki", "summary")
        self.tree = ttk.Treeview(body, columns=columns, show="headings", selectmode="extended")
        headings = {
            "status": ("Status", 80),
            "patch": ("Patch", 140),
            "kind": ("Kind", 80),
            "subject": ("Wiki page", 180),
            "wiki": ("On wiki", 70),
            "summary": ("Summary", 400),
        }
        for key, (label, width) in headings.items():
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, stretch=key == "summary")
        scroll = ttk.Scrollbar(body, orient=VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill=Y)
        self.tree.bind("<<TreeviewSelect>>", self._fill_from_selection)
        self.tree.bind("<Button-3>", self._event_menu)
        self.tree.bind("<Delete>", lambda _event: self._delete_selected())

        actions = ttk.Frame(log_tab, padding=(8, 0, 8, 4))
        actions.pack(fill=X)
        self.log_actions = actions
        self.confirm_button = ttk.Button(actions, text="Confirm", command=lambda: self._mark("confirmed"))
        self.confirm_button.pack(side=LEFT)
        self.reject_button = ttk.Button(actions, text="Reject", command=lambda: self._mark("rejected"))
        self.reject_button.pack(side=LEFT, padx=6)
        self.mark_raw_button = ttk.Button(actions, text="Mark raw", command=lambda: self._mark("raw"))
        self.mark_raw_button.pack(side=LEFT)
        self.mark_user_button = ttk.Button(actions, text="Mark user", command=lambda: self._mark("user"))
        self.mark_user_button.pack(side=LEFT, padx=6)

        form = ttk.LabelFrame(log_tab, text="Add a note from the game", padding=8)
        form.pack(fill=X, padx=8, pady=(0, 8))
        self.note_form = form
        ttk.Label(form, text="Kind").grid(row=0, column=0, sticky="w")
        kind_box = ttk.Combobox(form, textvariable=self.kind_var, values=KINDS, width=12, state="readonly")
        kind_box.grid(row=0, column=1, sticky="w")
        kind_box.bind("<<ComboboxSelected>>", self._apply_kind_category)
        ttk.Label(form, text="Category").grid(row=0, column=2, sticky="w", padx=(12, 4))
        self.category_box = ttk.Combobox(form, textvariable=self.category_var, width=24, state="readonly")
        self.category_box.grid(row=0, column=3, sticky="w")
        self.category_box.bind("<<ComboboxSelected>>", self._on_category)
        ttk.Label(form, text="Wiki page").grid(row=0, column=4, sticky="w", padx=(12, 4))
        self.page_box = ttk.Combobox(form, textvariable=self.subject_var, width=36)
        self.page_box.grid(row=0, column=5, sticky="we")
        self.page_box.bind("<KeyRelease>", self._on_page_key)
        self.page_box.bind("<<ComboboxSelected>>", lambda _event: self._update_hint())
        ttk.Label(form, text="Summary").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(form, textvariable=self.summary_var).grid(row=1, column=1, columnspan=5, sticky="we", pady=(6, 0))
        ttk.Label(form, text="Detail").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(form, textvariable=self.detail_var).grid(row=2, column=1, columnspan=5, sticky="we", pady=(6, 0))
        ttk.Checkbutton(form, text="Save a screenshot with this note", variable=self.shot_var, onvalue="1", offvalue="0").grid(
            row=3, column=1, columnspan=2, sticky="w", pady=(6, 0)
        )
        ttk.Label(form, textvariable=self.page_hint_var).grid(row=3, column=3, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Button(form, text="Add note", command=self.add_note).grid(row=3, column=5, sticky="e", pady=(6, 0))
        form.columnconfigure(5, weight=1)

        auto = ttk.LabelFrame(log_tab, text="Auto screenshot when this is recorded", padding=8)
        auto.pack(fill=X, padx=8, pady=(0, 8))
        self.auto_shot_frame = auto
        saved = auto_screenshot_kinds(self.conn)
        self.auto_vars = {}
        for kind, label in AUTO_SHOTS:
            var = StringVar(value="1" if kind in saved else "0")
            self.auto_vars[kind] = var
            ttk.Checkbutton(auto, text=label, variable=var, onvalue="1", offvalue="0", command=self._save_auto).pack(
                side=LEFT, padx=(0, 8)
            )
        hotkey_row = ttk.Frame(auto)
        hotkey_row.pack(fill=X, pady=(8, 0))
        ttk.Label(hotkey_row, text="Screenshot key").pack(side=LEFT)
        self.hotkey_var = StringVar(value=get_setting(self.conn, "screenshot_hotkey", DEFAULT_SCREENSHOT_HOTKEY))
        ttk.Entry(hotkey_row, textvariable=self.hotkey_var, width=18).pack(side=LEFT, padx=(8, 8))
        ttk.Button(hotkey_row, text="Apply key", command=self._apply_hotkey).pack(side=LEFT)
        ttk.Label(hotkey_row, text="Default is Shift+~ . Clear the box and apply to turn it off.").pack(side=LEFT, padx=(8, 0))

        self._build_items_tab(items_tab)
        self._build_skills_tab(skills_tab)
        self._build_pokemon_tab(pokemon_tab)
        self._build_moves_tab(moves_tab)
        self._build_drafts_tab(drafts_tab)
        self.update_bar = ttk.Frame(self.root, padding=(8, 0, 8, 6))
        self.update_text = StringVar()
        ttk.Label(self.update_bar, textvariable=self.update_text).pack(side=LEFT)
        ttk.Button(self.update_bar, text="Download", command=self.open_update).pack(side=LEFT, padx=(8, 0))
        ttk.Button(self.update_bar, text="Later", command=self.dismiss_update).pack(side=LEFT, padx=(6, 0))
        self.status_label = ttk.Label(self.root, textvariable=self.status_var, padding=(8, 0, 8, 8))
        self.status_label.pack(fill=X)
        self._apply_theme()
        self._theme_widget_tree(self.root)
        for menu in self._menus:
            self._theme_menu(menu)
        self.root.after(200, self._apply_title_bar_theme)
        self._apply_app_mode()
        self.root.after(60000, self._expire_player_pictures)

    def _build_items_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent, padding=8)
        top.pack(fill=X)
        self.item_top = top
        ttk.Label(top, text="Item").pack(side=LEFT)
        self.item_box = ttk.Combobox(top, textvariable=self.item_choice, width=28, state="readonly")
        self.item_box.pack(side=LEFT, padx=(6, 12))
        self.item_box.bind("<<ComboboxSelected>>", lambda _event: self._show_selected_item())
        ttk.Label(top, text="Category").pack(side=LEFT)
        self.item_category_box = ttk.Combobox(
            top,
            textvariable=self.item_category_filter,
            width=22,
            state="readonly",
        )
        self.item_category_box.pack(side=LEFT, padx=(6, 12))
        self.item_category_box.bind("<<ComboboxSelected>>", lambda _event: self._on_item_category_filter())
        ttk.Label(top, text="Search").pack(side=LEFT)
        item_search = ttk.Entry(top, textvariable=self.item_search, width=22)
        item_search.pack(side=LEFT, padx=(6, 12))
        item_search.bind("<KeyRelease>", lambda _event: self._refresh_items_tab(rebuild=False))
        ttk.Checkbutton(
            top,
            text="Show only items missing a thumbnail or description",
            variable=self.item_missing_only,
            onvalue="1",
            offvalue="0",
            command=lambda: self._refresh_items_tab(rebuild=False),
        ).pack(side=LEFT)
        ttk.Checkbutton(
            top,
            text="Needs review",
            variable=self.item_review_only,
            onvalue="1",
            offvalue="0",
            command=lambda: self._refresh_items_tab(rebuild=False),
        ).pack(side=LEFT, padx=(8, 0))
        ttk.Checkbutton(
            top,
            text="Wiki differs",
            variable=self.item_wiki_diff_only,
            onvalue="1",
            offvalue="0",
            command=lambda: self._refresh_items_tab(rebuild=False),
        ).pack(side=LEFT, padx=(8, 0))
        self.item_scan_button = ttk.Button(top, text="Item scan", command=self._toggle_item_scan)
        self.item_scan_button.pack(side=LEFT, padx=(12, 0))
        ttk.Button(top, text="Add seller", command=self._add_item_seller).pack(side=LEFT, padx=(8, 0))
        ttk.Label(top, textvariable=self.item_seen_var).pack(side=RIGHT)

        body = ttk.Frame(parent, padding=(8, 0, 8, 8))
        body.pack(fill=BOTH, expand=True)
        self.item_split = PanedWindow(body, orient=HORIZONTAL, sashwidth=8, sashpad=1, sashrelief="raised")
        self.item_split.pack(fill=BOTH, expand=True)

        list_pane = ttk.Frame(self.item_split)
        columns = ("item", "category", "value", "buy", "stores", "harvests", "average", "thumbnail", "description", "review", "wiki", "wiki_status")
        self.item_tree = ttk.Treeview(list_pane, columns=columns, show="headings", selectmode="browse", height=10)
        self._item_headings = {
            "item": ("Item", 160),
            "category": ("Category", 140),
            "value": ("Value", 60),
            "buy": ("Buy", 70),
            "stores": ("Stores", 360),
            "harvests": ("Harvests", 70),
            "average": ("Average XP", 80),
            "thumbnail": ("Thumbnail", 80),
            "description": ("Description", 90),
            "review": ("Review", 90),
            "wiki": ("Wiki page", 140),
            "wiki_status": ("Wiki status", 90),
        }
        saved_widths = self._saved_item_column_widths()
        for key, (label, width) in self._item_headings.items():
            self.item_tree.heading(key, text=label, command=lambda column=key: self._sort_items_by(column))
            self.item_tree.column(
                key,
                width=saved_widths.get(key, width),
                minwidth=36,
                stretch=False,
            )
        self.item_tree.bind("<ButtonRelease-1>", self._save_item_column_widths, add="+")
        item_scroll = ttk.Scrollbar(list_pane, orient=VERTICAL, command=self.item_tree.yview)
        item_xscroll = ttk.Scrollbar(list_pane, orient=HORIZONTAL, command=self.item_tree.xview)
        self.item_tree.configure(yscrollcommand=item_scroll.set, xscrollcommand=item_xscroll.set)
        list_pane.rowconfigure(0, weight=1)
        list_pane.columnconfigure(0, weight=1)
        self.item_tree.grid(row=0, column=0, sticky="nsew")
        item_scroll.grid(row=0, column=1, sticky="ns")
        item_xscroll.grid(row=1, column=0, sticky="ew")
        self.item_tree.bind("<<TreeviewSelect>>", self._pick_item_from_list)
        self.item_tree.bind("<Button-3>", self._item_menu)
        self.item_split.add(list_pane, stretch="always", minsize=240)

        detail_pane = ttk.Frame(self.item_split)
        detail_pane.columnconfigure(0, weight=1)
        detail_pane.rowconfigure(0, weight=1)
        self.item_detail_canvas = Canvas(detail_pane, highlightthickness=0, borderwidth=0)
        detail_scroll = ttk.Scrollbar(detail_pane, orient=VERTICAL, command=self.item_detail_canvas.yview)
        self.item_detail_canvas.configure(yscrollcommand=detail_scroll.set)
        self.item_detail_canvas.grid(row=0, column=0, sticky="nsew")
        detail_scroll.grid(row=0, column=1, sticky="ns")
        detail = ttk.Frame(self.item_detail_canvas, padding=(12, 0, 8, 8))
        self._item_detail_window = self.item_detail_canvas.create_window((0, 0), window=detail, anchor="nw")
        detail.bind("<Configure>", self._sync_item_detail_scroll)
        self.item_detail_canvas.bind("<Configure>", self._sync_item_detail_scroll)
        detail_pane.bind("<Enter>", lambda _event: self.item_detail_canvas.bind_all("<MouseWheel>", self._scroll_item_detail))
        detail_pane.bind("<Leave>", lambda _event: self.item_detail_canvas.unbind_all("<MouseWheel>"))
        self.item_split.add(detail_pane, stretch="always", minsize=260)
        self.item_split.bind("<ButtonRelease-1>", self._save_item_split)
        self.root.after(200, self._restore_item_split)
        self.thumb_label = ttk.Label(detail, text="No thumbnail", anchor="center")
        self.thumb_label.pack(anchor="w")
        thumb_buttons = ttk.Frame(detail)
        thumb_buttons.pack(anchor="w", pady=(6, 8))
        ttk.Button(thumb_buttons, text="Set picture", command=self._set_item_picture).pack(side=LEFT)
        ttk.Button(thumb_buttons, text="Clear picture", command=self._clear_item_picture).pack(side=LEFT, padx=(6, 0))
        ttk.Button(thumb_buttons, text="Show in log", command=self._show_item_in_log).pack(side=LEFT, padx=(12, 0))
        ttk.Button(thumb_buttons, text="Edit entry", command=self._edit_item_log_entry).pack(side=LEFT, padx=(6, 0))
        ttk.Button(thumb_buttons, text="Preview wiki page", command=self._preview_selected_item).pack(side=LEFT, padx=(12, 0))
        license_row = ttk.Frame(detail)
        license_row.pack(fill=X, pady=(0, 8))
        ttk.Label(license_row, text="Media license").pack(side=LEFT)
        self.item_media_license_var = StringVar()
        self.item_media_license_box = ttk.Combobox(
            license_row,
            textvariable=self.item_media_license_var,
            values=MEDIA_LICENSE_LABELS,
            state="readonly",
            width=16,
        )
        self.item_media_license_box.pack(side=LEFT, padx=(6, 0))
        self.item_media_license_box.bind("<<ComboboxSelected>>", lambda _event: self._save_item_media_license())

        name_row = ttk.Frame(detail)
        name_row.pack(fill=X, pady=(0, 8))
        ttk.Label(name_row, text="Item name").pack(side=LEFT)
        ttk.Entry(name_row, textvariable=self.item_name_var, width=18).pack(side=LEFT, fill=X, expand=True, padx=(6, 6))
        ttk.Button(name_row, text="Rename", command=self._rename_selected_item).pack(side=LEFT)
        ttk.Button(name_row, text="Delete", command=self._delete_selected_item).pack(side=LEFT, padx=(6, 0))

        facts = ttk.Frame(detail)
        facts.pack(fill=X, pady=(0, 8))
        category_row = ttk.Frame(facts)
        category_row.pack(fill=X)
        ttk.Label(category_row, text="Category").pack(side=LEFT)
        self.item_category_var = StringVar()
        ttk.Entry(category_row, textvariable=self.item_category_var, width=16).pack(side=LEFT, fill=X, expand=True, padx=(6, 0))
        value_row = ttk.Frame(facts)
        value_row.pack(fill=X, pady=(4, 0))
        ttk.Label(value_row, text="Value").pack(side=LEFT)
        self.item_value_var = StringVar()
        ttk.Entry(value_row, textvariable=self.item_value_var, width=8).pack(side=LEFT, padx=(6, 0))

        ttk.Label(detail, text="Description").pack(anchor="w")
        self.item_description = Text(detail, height=5, width=20, wrap=WORD)
        self._pack_resizable_field(detail, self.item_description, "item", "description", 96)
        ttk.Button(detail, text="Save description", command=self._save_item_notes).pack(anchor="w", pady=(6, 0))
        self.item_review_label = ttk.Label(detail, textvariable=self.item_review_var, wraplength=420, justify=LEFT)
        self.item_review_label.pack(anchor="w", pady=(6, 0))
        self.item_show_fixes_button = ttk.Button(detail, text="Check for Errors", command=self._show_item_move_fixes)
        self.item_show_fixes_button.pack(anchor="w", pady=(6, 0))
        self.item_show_fixes_button.state(["disabled"])

        wiki_row = ttk.Frame(detail)
        wiki_row.pack(fill=X, pady=(10, 0))
        ttk.Label(wiki_row, text="Wiki page").pack(side=LEFT)
        self.item_wiki_box = ttk.Combobox(wiki_row, textvariable=self.item_wiki_var, width=16, state="disabled")
        self.item_wiki_box.pack(side=LEFT, fill=X, expand=True, padx=(6, 0))
        self.item_wiki_box.bind("<KeyRelease>", self._on_item_wiki_key)
        self.item_wiki_box.bind("<<ComboboxSelected>>", self._on_item_wiki_selected)
        ttk.Label(detail, textvariable=self.item_hint_var).pack(anchor="w", pady=(4, 0))
        self.item_stats_label = ttk.Label(detail, textvariable=self.item_stats_var, wraplength=420, justify=LEFT)
        self.item_stats_label.pack(anchor="w", pady=(8, 0))

        ttk.Label(detail, text="Sold at").pack(anchor="w", pady=(10, 0))
        self.item_shops = Text(detail, height=6, width=28, wrap=WORD)
        self._pack_resizable_field(detail, self.item_shops, "item", "shops", 110)
        self.item_shops.configure(state="disabled")
        seller_buttons = ttk.Frame(detail)
        seller_buttons.pack(anchor="w", pady=(6, 0))
        ttk.Button(seller_buttons, text="Add seller", command=self._add_item_seller).pack(side=LEFT)
        ttk.Button(seller_buttons, text="Remove seller", command=self._remove_item_seller).pack(side=LEFT, padx=(6, 0))

        ttk.Label(detail, text="Locations found").pack(anchor="w", pady=(10, 0))
        self.item_locations = Text(detail, height=5, width=20, wrap=WORD)
        self._pack_resizable_field(detail, self.item_locations, "item", "locations", 90)
        self.item_locations.configure(state="disabled")

        ttk.Label(detail, text="Unlocked by").pack(anchor="w", pady=(10, 0))
        self.item_skills = Text(detail, height=3, width=20, wrap=WORD)
        self._pack_resizable_field(detail, self.item_skills, "item", "skills", 64)
        self.item_skills.configure(state="disabled")

        ttk.Label(detail, text="Harvest XP").pack(anchor="w", pady=(10, 0))
        harvest_columns = ("xp", "quantity", "location", "when")
        self.item_harvests = ttk.Treeview(detail, columns=harvest_columns, show="headings", height=8)
        for key, label, width in (
            ("xp", "XP", 70),
            ("quantity", "Quantity", 70),
            ("location", "Location", 140),
            ("when", "Harvested at", 160),
        ):
            self.item_harvests.heading(key, text=label)
            self.item_harvests.column(key, width=width, stretch=key == "location")
        self._pack_resizable_field(detail, self.item_harvests, "item", "harvests", 168)
        self.item_harvests.bind("<Double-1>", self._edit_item_harvest)

        ttk.Label(detail, text="Log entries").pack(anchor="w", pady=(10, 0))
        log_columns = ("status", "kind", "summary")
        self.item_log_tree = ttk.Treeview(detail, columns=log_columns, show="headings", height=6, selectmode="browse")
        for key, label, width in (
            ("status", "Status", 80),
            ("kind", "Kind", 70),
            ("summary", "Summary", 280),
        ):
            self.item_log_tree.heading(key, text=label)
            self.item_log_tree.column(key, width=width, stretch=key == "summary")
        self._pack_resizable_field(detail, self.item_log_tree, "item", "logs", 132)
        self.item_log_tree.bind("<Double-1>", self._edit_item_log_entry)
        self.item_log_hint_var = StringVar()
        self.item_log_hint_label = ttk.Label(detail, textvariable=self.item_log_hint_var, wraplength=420, justify=LEFT)
        self.item_log_hint_label.pack(anchor="w", pady=(4, 0))
        self._refresh_items_tab()

    def _saved_item_column_widths(self) -> dict[str, int]:
        raw = get_setting(self.conn, "item_column_widths", "")
        if not raw:
            return {}
        try:
            saved = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        widths = {}
        if not isinstance(saved, dict):
            return {}
        for key, value in saved.items():
            if isinstance(value, int) and value >= 36:
                widths[str(key)] = value
        return widths

    def _save_item_column_widths(self, _event=None) -> None:
        if not hasattr(self, "item_tree"):
            return
        widths = {
            key: int(self.item_tree.column(key, "width"))
            for key in self._item_headings
        }
        set_setting(self.conn, "item_column_widths", json.dumps(widths))

    def _on_item_category_filter(self) -> None:
        set_setting(self.conn, "item_category_filter", self.item_category_filter.get())
        self._refresh_items_tab(rebuild=False)

    def _sort_items_by(self, column: str) -> None:
        if self._item_sort_column == column:
            self._item_sort_reverse = not self._item_sort_reverse
        else:
            self._item_sort_column = column
            self._item_sort_reverse = False
        set_setting(self.conn, "item_sort_column", self._item_sort_column)
        set_setting(self.conn, "item_sort_reverse", "1" if self._item_sort_reverse else "0")
        self._refresh_items_tab(rebuild=False)

    def _item_category_names(self, catalog: list[dict]) -> list[str]:
        names = set()
        blank = False
        for row in catalog:
            parts = [part.strip() for part in str(row.get("category") or "").split(",") if part.strip()]
            if not parts:
                blank = True
                continue
            names.update(parts)
        ordered = ["All categories", "New", *sorted(names, key=str.casefold)]
        if blank:
            ordered.append("(No category)")
        return ordered

    def _item_matches_category(self, row: dict, chosen: str) -> bool:
        if chosen in {"", "All categories"}:
            return True
        if chosen == "New":
            return bool(row.get("is_new"))
        parts = [part.strip() for part in str(row.get("category") or "").split(",") if part.strip()]
        if chosen == "(No category)":
            return not parts
        return any(part.casefold() == chosen.casefold() for part in parts)

    def _item_matches_search(self, row: dict, needle: str) -> bool:
        if not needle:
            return True
        haystack = " ".join(
            (
                row.get("item") or "",
                row.get("category") or "",
                row.get("wiki_page") or "",
                row.get("wiki_status") or "",
                row.get("description") or "",
            )
        ).casefold()
        return needle in haystack

    def _item_sort_key(self, row: dict):
        column = self._item_sort_column
        if column == "item":
            value = row["item"].casefold()
        elif column == "category":
            value = (row.get("category") or "").casefold()
        elif column == "value":
            value = row["sell_value"] if isinstance(row.get("sell_value"), int) else -1
        elif column == "buy":
            buy = row.get("buy_cost")
            if isinstance(buy, int):
                value = buy
            elif str(buy).isdigit():
                value = int(buy)
            elif str(buy) == "varies":
                value = 10**9
            else:
                value = -1
        elif column == "stores":
            value = shops_summary(row.get("shops") or []).casefold()
        elif column == "harvests":
            value = row.get("harvest_count") or 0
        elif column == "average":
            average = row.get("average_xp")
            value = average if isinstance(average, (int, float)) else -1
        elif column == "thumbnail":
            value = 1 if row.get("has_thumbnail") else 0
        elif column == "description":
            value = 1 if row.get("has_description") else 0
        elif column == "review":
            value = 1 if row.get("needs_review") else 0
        elif column == "wiki":
            value = (row.get("wiki_page") or "").casefold()
        elif column == "wiki_status":
            value = (row.get("wiki_status") or "").casefold()
        else:
            value = row["item"].casefold()
        return (value, row["item"].casefold())

    def _update_item_headings(self) -> None:
        for key, (label, _width) in self._item_headings.items():
            mark = ""
            if key == self._item_sort_column:
                mark = " ▼" if self._item_sort_reverse else " ▲"
            self.item_tree.heading(key, text=f"{label}{mark}", command=lambda column=key: self._sort_items_by(column))

    def _field_holders(self, group: str) -> dict:
        name = f"_{group}_field_holders"
        holders = getattr(self, name, None)
        if holders is None:
            holders = {}
            setattr(self, name, holders)
        return holders

    def _field_setting(self, group: str) -> str:
        return "item_field_heights" if group == "item" else "pokemon_field_heights"

    def _saved_field_heights(self, group: str) -> dict[str, int]:
        raw = get_setting(self.conn, self._field_setting(group), "")
        if not raw:
            return {}
        try:
            saved = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        heights = {}
        if not isinstance(saved, dict):
            return {}
        for key, value in saved.items():
            if isinstance(value, int) and 48 <= value <= 480:
                heights[str(key)] = value
        return heights

    def _pack_resizable_field(self, parent: ttk.Frame, widget, group: str, key: str, default: int) -> None:
        holders = self._field_holders(group)
        height = self._saved_field_heights(group).get(key, default)
        if group == "pokemon" and key == "pokedex" and height < 260:
            height = default
        bg = self._theme_bg()
        holder = Frame(parent, height=height, highlightthickness=0, borderwidth=0, bg=bg)
        holder.pack(fill=X, pady=(4, 0))
        holder.pack_propagate(False)
        widget.pack(in_=holder, fill=BOTH, expand=True)
        widget.lift()
        holders[key] = holder
        grip = Frame(parent, height=8, cursor="sb_v_double_arrow", highlightthickness=0, borderwidth=0, bg=bg)
        grip.pack(fill=X, pady=(1, 0))
        grip.pack_propagate(False)
        bar = ttk.Separator(grip, orient=HORIZONTAL)
        bar.pack(fill=X, pady=3)
        for target in (grip, bar):
            target.bind("<ButtonPress-1>", lambda event, tab=group, field=key: self._start_field_resize(event, tab, field))
            target.bind("<B1-Motion>", self._drag_field_resize)
            target.bind("<ButtonRelease-1>", self._finish_field_resize)

    def _start_field_resize(self, event, group: str, key: str) -> None:
        holder = self._field_holders(group).get(key)
        if holder is None:
            return
        self._field_resize = (group, key, event.y_root, holder.winfo_height())

    def _drag_field_resize(self, event) -> None:
        resize = getattr(self, "_field_resize", None)
        if not resize:
            return
        group, key, start_y, start_height = resize
        holder = self._field_holders(group).get(key)
        if holder is None:
            return
        height = max(48, min(480, start_height + event.y_root - start_y))
        holder.configure(height=height)
        if group == "item":
            self._sync_item_detail_scroll()
        else:
            self._sync_pokemon_detail_scroll()

    def _finish_field_resize(self, _event=None) -> None:
        resize = getattr(self, "_field_resize", None)
        self._field_resize = None
        self.root.update_idletasks()
        if resize:
            self._save_field_heights(resize[0])

    def _save_field_heights(self, group: str) -> None:
        holders = getattr(self, f"_{group}_field_holders", None)
        if not holders:
            return
        heights = {key: holder.winfo_height() for key, holder in holders.items()}
        set_setting(self.conn, self._field_setting(group), json.dumps(heights))

    def _save_item_field_heights(self) -> None:
        self._save_field_heights("item")
        self._save_field_heights("pokemon")

    def _sync_canvas_scroll(self, canvas, window_id, frame=None) -> None:
        """Keep an embedded canvas window pinned to the top-left of its scroll area."""
        if canvas is None or not canvas.winfo_exists():
            return
        flag = f"_syncing_canvas_{id(canvas)}"
        if getattr(self, flag, False):
            return
        setattr(self, flag, True)
        try:
            width = max(1, canvas.winfo_width())
            canvas.itemconfigure(window_id, width=width)
            canvas.coords(window_id, 0, 0)
            canvas.update_idletasks()
            height = 1
            if frame is not None and frame.winfo_exists():
                height = max(frame.winfo_reqheight(), frame.winfo_height(), 1)
            bbox = canvas.bbox(window_id)
            if bbox:
                height = max(height, bbox[3] - min(bbox[1], 0), 1)
            canvas.configure(scrollregion=(0, 0, width, height))
            self._clamp_canvas_view(canvas)
        finally:
            setattr(self, flag, False)

    def _clamp_canvas_view(self, canvas) -> None:
        if canvas is None or not canvas.winfo_exists():
            return
        canvas.update_idletasks()
        view_height = max(1, canvas.winfo_height())
        region = str(canvas.cget("scrollregion") or "")
        parts = region.split()
        content_height = float(parts[3]) if len(parts) == 4 else float(view_height)
        if content_height <= view_height + 1:
            canvas.yview_moveto(0.0)
            return
        top, bottom = canvas.yview()
        if top <= 0.0:
            canvas.yview_moveto(0.0)
        elif bottom >= 1.0:
            canvas.yview_moveto(max(0.0, 1.0 - (bottom - top)))

    def _scroll_canvas(self, canvas, event) -> None:
        if canvas is None or not canvas.winfo_exists():
            return
        steps = int(-event.delta / 120)
        if steps == 0:
            steps = -1 if event.delta > 0 else 1
        canvas.yview_scroll(steps, "units")
        self._clamp_canvas_view(canvas)

    def _sync_item_detail_scroll(self, _event=None) -> None:
        if not hasattr(self, "item_detail_canvas"):
            return
        children = self.item_detail_canvas.winfo_children()
        detail = children[0] if children else None
        self._sync_canvas_scroll(self.item_detail_canvas, self._item_detail_window, detail)
        width = max(1, self.item_detail_canvas.winfo_width())
        if hasattr(self, "item_stats_label"):
            self.item_stats_label.configure(wraplength=max(180, width - 28))
        if hasattr(self, "item_log_hint_label"):
            self.item_log_hint_label.configure(wraplength=max(180, width - 28))

    def _scroll_item_detail(self, event) -> None:
        if not hasattr(self, "item_detail_canvas"):
            return
        self._scroll_canvas(self.item_detail_canvas, event)

    def _sync_pokemon_detail_scroll(self, _event=None) -> None:
        if not hasattr(self, "pokemon_detail_canvas"):
            return
        children = self.pokemon_detail_canvas.winfo_children()
        detail = children[0] if children else None
        self._sync_canvas_scroll(self.pokemon_detail_canvas, self._pokemon_detail_window, detail)
        width = max(1, self.pokemon_detail_canvas.winfo_width())
        if hasattr(self, "pokemon_stats_label"):
            self.pokemon_stats_label.configure(wraplength=max(180, width - 28))
        hint = getattr(self, "pokemon_log_hint_label", None)
        if hint is not None and bool(hint.winfo_exists()) and self._pokemon_window_open(getattr(self, "pokemon_log_dialog", None)):
            hint.configure(wraplength=max(180, self.pokemon_log_dialog.winfo_width() - 28))

    def _scroll_pokemon_detail(self, event) -> None:
        if not hasattr(self, "pokemon_detail_canvas"):
            return
        if hasattr(self, "pokemon_pokedex_canvas") and self._pointer_over(self.pokemon_pokedex_canvas, event):
            self._scroll_canvas(self.pokemon_pokedex_canvas, event)
            return
        self._scroll_canvas(self.pokemon_detail_canvas, event)

    def _pointer_over(self, widget, event) -> bool:
        if widget is None or not widget.winfo_exists():
            return False
        left = widget.winfo_rootx()
        top = widget.winfo_rooty()
        right = left + max(1, widget.winfo_width())
        bottom = top + max(1, widget.winfo_height())
        return left <= event.x_root < right and top <= event.y_root < bottom

    def _sync_pokedex_scroll(self, _event=None) -> None:
        if not hasattr(self, "pokemon_pokedex_canvas"):
            return
        self._sync_canvas_scroll(
            self.pokemon_pokedex_canvas,
            self._pokemon_pokedex_window,
            getattr(self, "pokemon_pokedex_form", None),
        )
        width = max(1, self.pokemon_pokedex_canvas.winfo_width())
        wrap = max(140, width - 160)
        if hasattr(self, "pokemon_pokedex_form"):
            for child in self.pokemon_pokedex_form.winfo_children():
                if child.winfo_class() != "TLabel":
                    continue
                info = child.grid_info()
                if str(info.get("column")) != "1":
                    continue
                try:
                    child.configure(wraplength=wrap)
                except Exception:
                    pass
        self.root.after_idle(self._sync_pokemon_detail_scroll)

    def _restore_item_split(self) -> None:
        if not hasattr(self, "item_split"):
            return
        saved = get_setting(self.conn, "item_split", "")
        try:
            if saved.isdigit():
                self.item_split.sash_place(0, int(saved), 0)
                return
            width = self.item_split.winfo_width()
            if width > 520:
                self.item_split.sash_place(0, max(280, width - 380), 0)
        except Exception:
            return

    def _save_item_split(self, _event=None) -> None:
        if not hasattr(self, "item_split"):
            return
        try:
            set_setting(self.conn, "item_split", str(self.item_split.sash_coord(0)[0]))
        except Exception:
            return

    def _restore_pokemon_split(self) -> None:
        if not hasattr(self, "pokemon_split"):
            return
        saved = get_setting(self.conn, "pokemon_split", "")
        try:
            if saved:
                self.pokemon_split.sash_place(0, int(saved), 0)
                return
            width = self.pokemon_split.winfo_width()
            if width > 520:
                self.pokemon_split.sash_place(0, max(280, width - 380), 0)
        except Exception:
            return

    def _save_pokemon_split(self, _event=None) -> None:
        if not hasattr(self, "pokemon_split"):
            return
        try:
            set_setting(self.conn, "pokemon_split", str(self.pokemon_split.sash_coord(0)[0]))
        except Exception:
            return

    def _build_skills_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent, padding=8)
        top.pack(fill=X)
        self.skill_top = top
        ttk.Label(top, text="Skill").pack(side=LEFT)
        self.skill_box = ttk.Combobox(top, textvariable=self.skill_choice, width=28, state="readonly")
        self.skill_box.pack(side=LEFT, padx=(6, 12))
        self.skill_box.bind("<<ComboboxSelected>>", lambda _event: self._show_selected_skill())
        self.skill_scan_button = ttk.Button(top, text="Skill scan", command=self._toggle_skill_scan)
        self.skill_scan_button.pack(side=LEFT)
        ttk.Label(top, textvariable=self.skill_seen_var).pack(side=RIGHT)

        body = ttk.Frame(parent, padding=(8, 0, 8, 8))
        body.pack(fill=BOTH, expand=True)
        split = PanedWindow(body, orient=HORIZONTAL, sashwidth=8, sashpad=1, sashrelief="raised")
        split.pack(fill=BOTH, expand=True)

        list_pane = ttk.Frame(split)
        columns = ("skill", "category", "unlocks")
        self.skill_tree = ttk.Treeview(list_pane, columns=columns, show="headings", selectmode="browse")
        for key, label, width in (
            ("skill", "Skill", 180),
            ("category", "Category", 160),
            ("unlocks", "Unlocks", 80),
        ):
            self.skill_tree.heading(key, text=label)
            self.skill_tree.column(key, width=width, stretch=key == "skill")
        skill_scroll = ttk.Scrollbar(list_pane, orient=VERTICAL, command=self.skill_tree.yview)
        self.skill_tree.configure(yscrollcommand=skill_scroll.set)
        list_pane.rowconfigure(0, weight=1)
        list_pane.columnconfigure(0, weight=1)
        self.skill_tree.grid(row=0, column=0, sticky="nsew")
        skill_scroll.grid(row=0, column=1, sticky="ns")
        self.skill_tree.bind("<<TreeviewSelect>>", self._pick_skill_from_list)
        split.add(list_pane, stretch="always", minsize=240)

        detail = ttk.Frame(split, padding=(12, 0, 8, 8))
        split.add(detail, stretch="always", minsize=260)
        self.skill_thumb_label = ttk.Label(detail, text="No thumbnail", anchor="center")
        self.skill_thumb_label.pack(anchor="w")
        ttk.Label(detail, textvariable=self.skill_stats_var, wraplength=420, justify=LEFT).pack(anchor="w", pady=(8, 0))
        skill_buttons = ttk.Frame(detail)
        skill_buttons.pack(anchor="w", pady=(8, 0))
        ttk.Button(skill_buttons, text="Edit general info", command=self._edit_skill_details).pack(side=LEFT)
        ttk.Button(skill_buttons, text="Delete skill", command=self._delete_selected_skill).pack(side=LEFT, padx=(6, 0))
        ttk.Label(detail, text="General info").pack(anchor="w", pady=(10, 0))
        self.skill_info = Text(detail, height=14, wrap=WORD)
        self.skill_info.pack(fill=BOTH, expand=False, pady=(4, 0))
        self.skill_info.configure(state="disabled")
        ttk.Label(detail, text="Unlocks").pack(anchor="w", pady=(10, 0))
        unlock_buttons = ttk.Frame(detail)
        unlock_buttons.pack(anchor="w", pady=(4, 0))
        ttk.Button(unlock_buttons, text="Add unlock", command=self._add_skill_unlock).pack(side=LEFT)
        ttk.Button(unlock_buttons, text="Edit", command=self._edit_selected_skill_unlock).pack(side=LEFT, padx=(6, 0))
        ttk.Button(unlock_buttons, text="Delete", command=self._delete_selected_skill_unlocks).pack(side=LEFT, padx=(6, 0))
        ttk.Button(unlock_buttons, text="Open item", command=self._open_skill_unlock_item).pack(side=LEFT, padx=(6, 0))
        unlock_columns = ("level", "item", "kind")
        self.skill_unlocks = ttk.Treeview(detail, columns=unlock_columns, show="headings", height=12, selectmode="extended")
        for key, label, width in (
            ("level", "Level", 70),
            ("item", "Unlock", 200),
            ("kind", "Kind", 120),
        ):
            self.skill_unlocks.heading(key, text=label)
            self.skill_unlocks.column(key, width=width, stretch=key == "item")
        self.skill_unlocks.pack(fill=BOTH, expand=True, pady=(4, 0))
        self.skill_unlocks.bind("<Double-1>", self._open_skill_unlock_item)
        self.skill_unlocks.bind("<Delete>", lambda _event: self._delete_selected_skill_unlocks())
        self.skill_unlocks.bind("<Button-3>", self._skill_unlock_menu)
        self.skill_tree.bind("<Button-3>", self._skill_menu)

    def _refresh_skills_tab(self) -> None:
        if not hasattr(self, "skill_tree"):
            return
        self._skill_catalog = [
            row for row in skill_catalog(self.conn) if visible_skill(self.conn, row["skill"])
        ]
        names = [row["skill"] for row in self._skill_catalog]
        self.skill_box.configure(values=names)
        self.skill_seen_var.set(f"{len(names)} skill" + ("" if len(names) == 1 else "s") + " saved")
        chosen = self.skill_choice.get()
        if chosen not in names:
            chosen = names[0] if names else ""
            self.skill_choice.set(chosen)
        self.skill_tree.delete(*self.skill_tree.get_children())
        for row in self._skill_catalog:
            self.skill_tree.insert(
                "",
                END,
                iid=row["skill"],
                values=(row["skill"], row["category"], row["unlocks"]),
            )
        if chosen:
            self._show_selected_skill()
        else:
            self._clear_skill_detail()

    def _pick_skill_from_list(self, _event=None) -> None:
        if self._skill_syncing:
            return
        selected = self.skill_tree.selection()
        if not selected or selected[0] == self.skill_choice.get():
            return
        self.skill_choice.set(selected[0])
        self._show_selected_skill()

    def _show_selected_skill(self) -> None:
        skill = self.skill_choice.get()
        if not skill:
            self._clear_skill_detail()
            return
        if self.skill_tree.exists(skill) and self.skill_tree.selection() != (skill,):
            self._skill_syncing = True
            self.skill_tree.selection_set(skill)
            self.skill_tree.see(skill)
            self._skill_syncing = False
        record = skill_record(self.conn, skill)
        unlocks = [
            row
            for row in (record.get("unlocks") or [])
            if self._visible_skill_unlock(row.get("item") or "")
        ]
        category = record.get("category") or "No category saved yet"
        restore_unlocks = getattr(self, "_skill_unlock_skill", "") == skill
        selected_items = self._selected_skill_unlock_items() if restore_unlocks else []
        self._skill_unlock_skill = skill
        self.skill_stats_var.set(f"{skill}  ·  {category}  ·  {len(unlocks)} unlock" + ("" if len(unlocks) == 1 else "s"))
        self._show_skill_thumbnail(skill_thumbnail(self.db_path, skill))
        self.skill_info.configure(state="normal")
        self.skill_info.delete("1.0", END)
        self.skill_info.insert("1.0", record.get("general_info") or "No general info saved yet.")
        self.skill_info.configure(state="disabled")
        self.skill_unlocks.delete(*self.skill_unlocks.get_children())
        for row in unlocks:
            item = row.get("item") or ""
            if not item:
                continue
            level = row.get("level")
            self.skill_unlocks.insert(
                "",
                END,
                iid=item,
                values=("" if level is None else level, item, row.get("kind") or ""),
            )
        keep = [item for item in selected_items if self.skill_unlocks.exists(item)]
        if keep:
            self.skill_unlocks.selection_set(keep)
            self.skill_unlocks.see(keep[0])

    def _clear_skill_detail(self) -> None:
        self._skill_unlock_skill = ""
        self.skill_stats_var.set("No skills saved yet. Open a skill in the game and start Skill scan.")
        self._show_skill_thumbnail("")
        self.skill_info.configure(state="normal")
        self.skill_info.delete("1.0", END)
        self.skill_info.configure(state="disabled")
        self.skill_unlocks.delete(*self.skill_unlocks.get_children())

    def _selected_skill_unlock_items(self) -> list[str]:
        items = []
        for iid in self.skill_unlocks.selection():
            values = self.skill_unlocks.item(iid, "values")
            item = str(values[1] if values else iid or "")
            if item and item not in items:
                items.append(item)
        return items

    def _refresh_skill_views(self) -> None:
        self._refresh_skills_tab()
        self._refresh_items_tab()
        self._refresh_drafts_tab()

    def _open_skill_unlock_item(self, _event=None) -> None:
        items = self._selected_skill_unlock_items()
        if not items:
            return
        item = items[0]
        names = [row["item"] for row in self._item_catalog]
        match = next((name for name in names if name.casefold() == item.casefold()), "")
        if not match:
            self.status_var.set(f"{item} is not on the Items tab yet.")
            return
        self.notebook.select(1)
        self.item_choice.set(match)
        self._show_selected_item()
        self.status_var.set(f"Showing {match} on the Items tab.")

    def _skill_menu(self, event) -> None:
        row_id = self.skill_tree.identify_row(event.y)
        if not row_id:
            return
        self.skill_tree.selection_set(row_id)
        self.skill_choice.set(row_id)
        self._show_selected_skill()
        menu = Menu(self.root, tearoff=0)
        self._theme_menu(menu)
        menu.add_command(label="Edit general info", command=self._edit_skill_details)
        menu.add_command(label="Add unlock", command=self._add_skill_unlock)
        menu.add_command(label="Delete skill", command=self._delete_selected_skill)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _skill_unlock_menu(self, event) -> None:
        if not self.skill_choice.get():
            return
        row_id = self.skill_unlocks.identify_row(event.y)
        if row_id and row_id not in self.skill_unlocks.selection():
            self.skill_unlocks.selection_set(row_id)
        menu = Menu(self.root, tearoff=0)
        self._theme_menu(menu)
        menu.add_command(label="Add unlock", command=self._add_skill_unlock)
        if row_id:
            menu.add_command(label="Edit", command=self._edit_selected_skill_unlock)
            menu.add_command(label="Open item", command=self._open_skill_unlock_item)
            menu.add_command(label="Delete", command=self._delete_selected_skill_unlocks)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _edit_skill_details(self) -> None:
        skill = self.skill_choice.get()
        if not skill:
            self.status_var.set("Choose a saved skill first.")
            return
        record = skill_record(self.conn, skill)
        if not record.get("skill"):
            self.status_var.set("Choose a saved skill first.")
            return
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Edit skill")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("560x480")
        skill_var = StringVar(value=record.get("skill") or "")
        category_var = StringVar(value=record.get("category") or "")
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(body, text="Skill").grid(row=0, column=0, sticky="w")
        ttk.Entry(body, textvariable=skill_var).grid(row=0, column=1, sticky="we", pady=2)
        ttk.Label(body, text="Category").grid(row=1, column=0, sticky="w")
        ttk.Entry(body, textvariable=category_var).grid(row=1, column=1, sticky="we", pady=2)
        ttk.Label(body, text="General info").grid(row=2, column=0, sticky="nw", pady=(6, 0))
        info_box = Text(body, height=16, wrap=WORD)
        info_box.grid(row=2, column=1, sticky="nsew", pady=(6, 0))
        info_box.insert("1.0", record.get("general_info") or "")

        def save() -> None:
            try:
                saved = save_skill_details(
                    self.conn,
                    record["skill"],
                    category_var.get(),
                    info_box.get("1.0", END),
                    skill_var.get(),
                )
            except ValueError as exc:
                messagebox.showwarning("Could not save skill", str(exc), parent=dialog)
                return
            dialog.destroy()
            self.skill_choice.set(saved)
            self._refresh_skill_views()
            self.status_var.set(f"Saved {saved}.")

        buttons = ttk.Frame(body)
        buttons.grid(row=3, column=1, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side=LEFT)
        ttk.Button(buttons, text="Save", command=save).pack(side=LEFT, padx=(8, 0))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(2, weight=1)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def _delete_selected_skill(self) -> None:
        skill = self.skill_choice.get()
        if not skill:
            return
        record = skill_record(self.conn, skill)
        if not record.get("skill"):
            return
        unlocks = record.get("unlocks") or []
        if unlocks:
            count = len(unlocks)
            noun = "unlock" if count == 1 else "unlocks"
            prompt = (
                f"Are you sure you want to delete {record['skill']}?\n\n"
                f"This also deletes {count} saved {noun}."
            )
        else:
            prompt = f"Are you sure you want to delete {record['skill']}?"
        if not messagebox.askyesno("Delete skill", prompt, parent=self.root):
            return
        try:
            saved = delete_skill(self.conn, record["skill"])
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        self.skill_choice.set("")
        self._refresh_skill_views()
        self.status_var.set(f"Deleted {saved}.")

    def _add_skill_unlock(self) -> None:
        skill = self.skill_choice.get()
        if not skill:
            self.status_var.set("Choose a saved skill first.")
            return
        record = skill_record(self.conn, skill)
        if skill not in [row["skill"] for row in getattr(self, "_skill_catalog", [])]:
            self.status_var.set("Choose a saved skill first.")
            return
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Add unlock")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("520x320")
        item_var = StringVar()
        level_var = StringVar()
        kind_var = StringVar()
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(body, text="Skill").grid(row=0, column=0, sticky="w")
        ttk.Label(body, text=record["skill"]).grid(row=0, column=1, sticky="w", pady=2)
        ttk.Label(body, text="Unlock").grid(row=1, column=0, sticky="w")
        ttk.Entry(body, textvariable=item_var).grid(row=1, column=1, sticky="we", pady=2)
        ttk.Label(body, text="Level").grid(row=2, column=0, sticky="w")
        ttk.Entry(body, textvariable=level_var, width=12).grid(row=2, column=1, sticky="w", pady=2)
        ttk.Label(body, text="Kind").grid(row=3, column=0, sticky="w")
        ttk.Entry(body, textvariable=kind_var).grid(row=3, column=1, sticky="we", pady=2)
        ttk.Label(body, text="Description").grid(row=4, column=0, sticky="nw", pady=(6, 0))
        description_box = Text(body, height=5, wrap=WORD)
        description_box.grid(row=4, column=1, sticky="nsew", pady=(6, 0))

        def save() -> None:
            raw_level = level_var.get().strip()
            level = None
            if raw_level:
                if not raw_level.isdigit() or int(raw_level) < 1:
                    messagebox.showwarning(
                        "Check the level",
                        "Level needs to be a whole number, or blank when there is no level requirement.",
                        parent=dialog,
                    )
                    return
                level = int(raw_level)
            try:
                saved_item = add_skill_unlock(
                    self.conn,
                    record["skill"],
                    item_var.get(),
                    level,
                    kind_var.get(),
                    description_box.get("1.0", END),
                )
            except ValueError as exc:
                messagebox.showwarning("Could not add unlock", str(exc), parent=dialog)
                return
            dialog.destroy()
            self._refresh_skill_views()
            if self.skill_unlocks.exists(saved_item):
                self.skill_unlocks.selection_set(saved_item)
                self.skill_unlocks.see(saved_item)
            self.status_var.set(f"Added {saved_item} to {record['skill']}.")

        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=1, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side=LEFT)
        ttk.Button(buttons, text="Save", command=save).pack(side=LEFT, padx=(8, 0))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(4, weight=1)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def _edit_selected_skill_unlock(self) -> None:
        skill = self.skill_choice.get()
        items = self._selected_skill_unlock_items()
        if not skill or not items:
            self.status_var.set("Choose an unlock first.")
            return
        if len(items) != 1:
            self.status_var.set("Choose one unlock to edit.")
            return
        record = skill_record(self.conn, skill)
        row = next((unlock for unlock in record.get("unlocks") or [] if unlock.get("item") == items[0]), None)
        if row is None:
            row = next(
                (
                    unlock
                    for unlock in record.get("unlocks") or []
                    if str(unlock.get("item") or "").casefold() == items[0].casefold()
                ),
                None,
            )
        if row is None:
            self.status_var.set("Choose an unlock first.")
            return
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Edit unlock")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("520x320")
        item_var = StringVar(value=row.get("item") or "")
        level_var = StringVar(value="" if row.get("level") is None else str(row.get("level")))
        kind_var = StringVar(value=row.get("kind") or "")
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(body, text="Skill").grid(row=0, column=0, sticky="w")
        ttk.Label(body, text=record["skill"]).grid(row=0, column=1, sticky="w", pady=2)
        ttk.Label(body, text="Unlock").grid(row=1, column=0, sticky="w")
        ttk.Entry(body, textvariable=item_var).grid(row=1, column=1, sticky="we", pady=2)
        ttk.Label(body, text="Level").grid(row=2, column=0, sticky="w")
        ttk.Entry(body, textvariable=level_var, width=12).grid(row=2, column=1, sticky="w", pady=2)
        ttk.Label(body, text="Kind").grid(row=3, column=0, sticky="w")
        ttk.Entry(body, textvariable=kind_var).grid(row=3, column=1, sticky="we", pady=2)
        ttk.Label(body, text="Description").grid(row=4, column=0, sticky="nw", pady=(6, 0))
        description_box = Text(body, height=5, wrap=WORD)
        description_box.grid(row=4, column=1, sticky="nsew", pady=(6, 0))
        description_box.insert("1.0", row.get("description") or "")

        def save() -> None:
            raw_level = level_var.get().strip()
            level = None
            if raw_level:
                if not raw_level.isdigit() or int(raw_level) < 1:
                    messagebox.showwarning(
                        "Check the level",
                        "Level needs to be a whole number, or blank when there is no level requirement.",
                        parent=dialog,
                    )
                    return
                level = int(raw_level)
            try:
                saved_item = save_skill_unlock(
                    self.conn,
                    record["skill"],
                    row["item"],
                    item_var.get(),
                    level,
                    kind_var.get(),
                    description_box.get("1.0", END),
                )
            except ValueError as exc:
                messagebox.showwarning("Could not save unlock", str(exc), parent=dialog)
                return
            dialog.destroy()
            self._refresh_skill_views()
            if self.skill_unlocks.exists(saved_item):
                self.skill_unlocks.selection_set(saved_item)
                self.skill_unlocks.see(saved_item)
            self.status_var.set(f"Saved {saved_item} for {record['skill']}.")

        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=1, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side=LEFT)
        ttk.Button(buttons, text="Save", command=save).pack(side=LEFT, padx=(8, 0))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(4, weight=1)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def _delete_selected_skill_unlocks(self) -> None:
        skill = self.skill_choice.get()
        items = self._selected_skill_unlock_items()
        if not skill or not items:
            return
        if len(items) == 1:
            prompt = f"Delete this unlock?\n\n{items[0]}"
        else:
            prompt = f"Delete these {len(items)} unlocks?"
        if not messagebox.askyesno("Delete unlock", prompt, parent=self.root):
            return
        try:
            removed = delete_skill_unlocks(self.conn, skill, items)
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        self._refresh_skill_views()
        noun = "unlock" if removed == 1 else "unlocks"
        self.status_var.set(f"Deleted {removed} {noun} from {skill}.")

    def _toggle_skill_scan(self) -> None:
        self.skill_scan_on = not self.skill_scan_on
        self.skill_scan_button.configure(text="Stop skill scan" if self.skill_scan_on else "Skill scan")
        if self.skill_scan_on:
            if self.item_scan_on:
                self.item_scan_on = False
                self.item_scan_button.configure(text="Item scan")
            if self.pokedex_scan_on:
                self.pokedex_scan_on = False
                if hasattr(self, "pokedex_scan_button"):
                    self.pokedex_scan_button.configure(text="Pokédex scan")
            self._skill_scan_last = ""
            self.status_var.set("Skill scan on. Open a skill, then show General Info or scroll Unlocks.")
            self._poll_skill_scan()
            return
        self.status_var.set("Skill scan off.")

    def _poll_skill_scan(self) -> None:
        if self._closing or not self.skill_scan_on:
            return
        if not self._skill_scan_busy:
            self._skill_scan_busy = True
            threading.Thread(target=self._run_skill_scan, name="skill-scan", daemon=True).start()
        self.root.after(900, self._poll_skill_scan)

    def _run_skill_scan(self) -> None:
        try:
            found = read_open_skill()
        except Exception as exc:  # noqa: BLE001 - keep the scan running
            found = exc
        self.root.after(0, lambda result=found: self._finish_skill_scan(result))

    def _finish_skill_scan(self, found) -> None:
        self._skill_scan_busy = False
        if self._closing or not self.skill_scan_on:
            return
        if isinstance(found, Exception):
            self.status_var.set(f"Skill scan failed: {found}")
            return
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
        try:
            saved = save_skill_scan(self.conn, found)
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        self._skill_scan_last = scan_key
        self._refresh_skills_tab()
        self.skill_choice.set(saved)
        self._show_selected_skill()
        if self.item_choice.get():
            self._show_selected_item()
        if view == "unlocks":
            self.status_var.set(f"Saved {len(unlocks)} unlock" + ("" if len(unlocks) == 1 else "s") + f" for {saved}.")
        else:
            self.status_var.set(f"Saved general info for {saved}.")

    def _build_pokemon_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent, padding=8)
        top.pack(fill=X)
        self.pokemon_top = top
        ttk.Label(top, text="Pokémon").pack(side=LEFT)
        self.pokemon_box = ttk.Combobox(top, textvariable=self.pokemon_choice, width=28, state="readonly")
        self.pokemon_box.pack(side=LEFT, padx=(6, 12))
        self.pokemon_box.bind("<<ComboboxSelected>>", lambda _event: self._show_selected_pokemon())
        ttk.Label(top, text="Route").pack(side=LEFT)
        self.pokemon_route_box = ttk.Combobox(
            top,
            textvariable=self.pokemon_route_filter,
            width=22,
            state="readonly",
        )
        self.pokemon_route_box.pack(side=LEFT, padx=(6, 12))
        self.pokemon_route_box.bind("<<ComboboxSelected>>", lambda _event: self._on_pokemon_route_filter())
        ttk.Label(top, text="Search").pack(side=LEFT)
        pokemon_search = ttk.Entry(top, textvariable=self.pokemon_search, width=22)
        pokemon_search.pack(side=LEFT, padx=(6, 12))
        pokemon_search.bind("<KeyRelease>", lambda _event: self._refresh_pokemon_tab(rebuild=False))
        ttk.Checkbutton(
            top,
            text="Wiki differs",
            variable=self.pokemon_wiki_diff_only,
            onvalue="1",
            offvalue="0",
            command=lambda: self._refresh_pokemon_tab(rebuild=False),
        ).pack(side=LEFT, padx=(8, 0))
        ttk.Checkbutton(
            top,
            text="Needs review",
            variable=self.pokemon_review_only,
            onvalue="1",
            offvalue="0",
            command=lambda: self._refresh_pokemon_tab(rebuild=False),
        ).pack(side=LEFT, padx=(8, 0))
        self.pokemon_check_all_button = ttk.Button(
            top,
            text="Check all entries for errors",
            command=self._check_all_pokemon_errors,
        )
        self.pokemon_check_all_button.pack(side=LEFT, padx=(8, 0))
        self.pokedex_scan_button = ttk.Button(top, text="Pokédex scan", command=self._toggle_pokedex_scan)
        self.pokedex_scan_button.pack(side=LEFT, padx=(6, 0))
        ttk.Label(top, textvariable=self.pokemon_seen_var).pack(side=RIGHT)

        body = ttk.Frame(parent, padding=(8, 0, 8, 8))
        body.pack(fill=BOTH, expand=True)
        self.pokemon_split = PanedWindow(body, orient=HORIZONTAL, sashwidth=8, sashpad=1, sashrelief="raised")
        self.pokemon_split.pack(fill=BOTH, expand=True)

        list_pane = ttk.Frame(self.pokemon_split)
        columns = ("dex", "species", "encounters", "routes", "review", "wiki", "wiki_status")
        self.pokemon_tree = ttk.Treeview(list_pane, columns=columns, show="headings", selectmode="browse")
        self._pokemon_headings = {
            "dex": ("No.", 64),
            "species": ("Pokémon", 160),
            "encounters": ("Encounters", 90),
            "routes": ("Routes found", 220),
            "review": ("Review", 70),
            "wiki": ("Wiki page", 140),
            "wiki_status": ("Wiki status", 90),
        }
        for key, (label, width) in self._pokemon_headings.items():
            self.pokemon_tree.heading(key, text=label, command=lambda column=key: self._sort_pokemon_by(column))
            self.pokemon_tree.column(key, width=width, minwidth=36, stretch=False)
        pokemon_scroll = ttk.Scrollbar(list_pane, orient=VERTICAL, command=self.pokemon_tree.yview)
        pokemon_xscroll = ttk.Scrollbar(list_pane, orient=HORIZONTAL, command=self.pokemon_tree.xview)
        self.pokemon_tree.configure(yscrollcommand=pokemon_scroll.set, xscrollcommand=pokemon_xscroll.set)
        list_pane.rowconfigure(0, weight=1)
        list_pane.columnconfigure(0, weight=1)
        self.pokemon_tree.grid(row=0, column=0, sticky="nsew")
        pokemon_scroll.grid(row=0, column=1, sticky="ns")
        pokemon_xscroll.grid(row=1, column=0, sticky="ew")
        self.pokemon_tree.bind("<<TreeviewSelect>>", self._pick_pokemon_from_list)
        self.pokemon_tree.bind("<Button-3>", self._pokemon_menu)
        self.pokemon_split.add(list_pane, stretch="always", minsize=240)

        detail_pane = ttk.Frame(self.pokemon_split)
        detail_pane.columnconfigure(0, weight=1)
        detail_pane.rowconfigure(0, weight=1)
        self.pokemon_detail_canvas = Canvas(detail_pane, highlightthickness=0, borderwidth=0)
        pokemon_detail_scroll = ttk.Scrollbar(detail_pane, orient=VERTICAL, command=self.pokemon_detail_canvas.yview)
        self.pokemon_detail_canvas.configure(yscrollcommand=pokemon_detail_scroll.set)
        self.pokemon_detail_canvas.grid(row=0, column=0, sticky="nsew")
        pokemon_detail_scroll.grid(row=0, column=1, sticky="ns")
        detail = ttk.Frame(self.pokemon_detail_canvas, padding=(12, 0, 8, 8))
        self._pokemon_detail_window = self.pokemon_detail_canvas.create_window((0, 0), window=detail, anchor="nw")
        detail.bind("<Configure>", self._sync_pokemon_detail_scroll)
        self.pokemon_detail_canvas.bind("<Configure>", self._sync_pokemon_detail_scroll)
        detail_pane.bind("<Enter>", lambda _event: self.pokemon_detail_canvas.bind_all("<MouseWheel>", self._scroll_pokemon_detail))
        detail_pane.bind("<Leave>", lambda _event: self.pokemon_detail_canvas.unbind_all("<MouseWheel>"))
        self.pokemon_stats_label = ttk.Label(detail, textvariable=self.pokemon_stats_var, wraplength=420, justify=LEFT)
        self.pokemon_stats_label.pack(anchor="w")
        ttk.Label(detail, text="Pokédex").pack(anchor="w", pady=(10, 0))
        self.pokemon_pokedex_panel = ttk.Frame(detail)
        self._pack_resizable_field(detail, self.pokemon_pokedex_panel, "pokemon", "pokedex", 280)
        self.pokemon_pokedex_canvas = Canvas(self.pokemon_pokedex_panel, highlightthickness=0, borderwidth=0)
        pokedex_scroll = ttk.Scrollbar(self.pokemon_pokedex_panel, orient=VERTICAL, command=self.pokemon_pokedex_canvas.yview)
        self.pokemon_pokedex_canvas.configure(yscrollcommand=pokedex_scroll.set)
        self.pokemon_pokedex_canvas.pack(side=LEFT, fill=BOTH, expand=True)
        pokedex_scroll.pack(side=RIGHT, fill=Y)
        self.pokemon_pokedex_form = ttk.Frame(self.pokemon_pokedex_canvas, padding=(4, 2, 8, 4))
        self._pokemon_pokedex_window = self.pokemon_pokedex_canvas.create_window(
            (0, 0), window=self.pokemon_pokedex_form, anchor="nw"
        )
        self.pokemon_pokedex_form.bind("<Configure>", self._sync_pokedex_scroll)
        self.pokemon_pokedex_canvas.bind("<Configure>", self._sync_pokedex_scroll)
        self.pokemon_pokedex_panel.bind("<Double-1>", self._edit_pokedex_entry)
        pokedex_buttons = ttk.Frame(detail)
        pokedex_buttons.pack(anchor="w", pady=(6, 0))
        self.edit_pokedex_button = ttk.Button(pokedex_buttons, text="Edit Pokédex", command=self._edit_pokedex_entry)
        self.edit_pokedex_button.pack(side=LEFT)
        self.pokemon_show_fixes_button = ttk.Button(pokedex_buttons, text="Check for Errors", command=self._show_pokemon_move_fixes)
        self.pokemon_show_fixes_button.pack(side=LEFT, padx=(6, 0))
        self.pokemon_show_fixes_button.state(["disabled"])
        self.pokemon_show_declined_button = ttk.Button(
            pokedex_buttons, text="Show Declined", command=self._show_declined_pokemon_moves
        )
        self.pokemon_show_declined_button.pack(side=LEFT, padx=(6, 0))
        self.pokemon_show_declined_button.state(["disabled"])
        ttk.Button(pokedex_buttons, text="Preview wiki draft", command=self._preview_selected_pokemon).pack(side=LEFT, padx=(6, 0))
        ttk.Label(detail, text="Routes found").pack(anchor="w", pady=(10, 0))
        self.pokemon_routes = Text(detail, height=8, wrap=WORD)
        self._pack_resizable_field(detail, self.pokemon_routes, "pokemon", "routes", 140)
        self.pokemon_routes.configure(state="disabled")
        history_buttons = ttk.Frame(detail)
        history_buttons.pack(anchor="w", pady=(10, 0))
        self.pokemon_tracker_button = ttk.Button(history_buttons, text="Tracker updates", command=self._open_pokemon_tracker_updates)
        self.pokemon_tracker_button.pack(side=LEFT)
        self.pokemon_log_button = ttk.Button(history_buttons, text="Log entries", command=self._open_pokemon_log_entries)
        self.pokemon_log_button.pack(side=LEFT, padx=(6, 0))
        ttk.Button(history_buttons, text="Edit entry", command=self._edit_pokemon_log_entry).pack(side=LEFT, padx=(6, 0))
        self.pokemon_tracker_dialog = None
        self.pokemon_log_dialog = None

        ttk.Label(detail, text="Wild battles").pack(anchor="w", pady=(10, 0))
        battle_columns = ("ally", "xp", "opponents", "location", "when")
        self.pokemon_battles = ttk.Treeview(detail, columns=battle_columns, show="headings", height=6)
        for key, label, width in (
            ("ally", "Your Pokémon", 110),
            ("xp", "Exp.", 50),
            ("opponents", "Wild Pokémon", 140),
            ("location", "Route", 100),
            ("when", "Logged at", 150),
        ):
            self.pokemon_battles.heading(key, text=label)
            self.pokemon_battles.column(key, width=width, stretch=key == "opponents")
        self._pack_resizable_field(detail, self.pokemon_battles, "pokemon", "battles", 140)
        self.pokemon_battles.bind("<Double-1>", self._edit_pokemon_battle)

        ttk.Label(detail, text="Battle items").pack(anchor="w", pady=(10, 0))
        item_columns = ("item", "method", "location", "when")
        self.pokemon_items = ttk.Treeview(detail, columns=item_columns, show="headings", height=4)
        for key, label, width in (
            ("item", "Item", 120),
            ("method", "How", 80),
            ("location", "Route", 100),
            ("when", "Logged at", 150),
        ):
            self.pokemon_items.heading(key, text=label)
            self.pokemon_items.column(key, width=width, stretch=key == "item")
        self._pack_resizable_field(detail, self.pokemon_items, "pokemon", "items", 100)
        self.pokemon_items.bind("<Double-1>", self._edit_pokemon_item)
        self.pokemon_log_hint_var = StringVar()
        self.pokemon_split.add(detail_pane, stretch="always", minsize=260)
        self.pokemon_split.bind("<ButtonRelease-1>", self._save_pokemon_split)
        self.root.after(200, self._restore_pokemon_split)

    def _build_moves_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent, padding=8)
        top.pack(fill=X)
        self.move_top = top
        ttk.Label(top, text="Move").pack(side=LEFT)
        self.move_box = ttk.Combobox(top, textvariable=self.move_choice, width=24, state="readonly")
        self.move_box.pack(side=LEFT, padx=(6, 12))
        self.move_box.bind("<<ComboboxSelected>>", lambda _event: self._show_selected_move())
        ttk.Label(top, text="Type").pack(side=LEFT)
        self.move_type_box = ttk.Combobox(top, textvariable=self.move_type_filter, width=12, state="readonly")
        self.move_type_box.pack(side=LEFT, padx=(6, 12))
        self.move_type_box.bind("<<ComboboxSelected>>", lambda _event: self._refresh_moves_tab(rebuild=False))
        ttk.Label(top, text="Category").pack(side=LEFT)
        self.move_category_box = ttk.Combobox(top, textvariable=self.move_category_filter, width=12, state="readonly")
        self.move_category_box.pack(side=LEFT, padx=(6, 12))
        self.move_category_box.bind("<<ComboboxSelected>>", lambda _event: self._refresh_moves_tab(rebuild=False))
        ttk.Label(top, text="Search").pack(side=LEFT)
        move_search = ttk.Entry(top, textvariable=self.move_search, width=20)
        move_search.pack(side=LEFT, padx=(6, 12))
        move_search.bind("<KeyRelease>", lambda _event: self._refresh_moves_tab(rebuild=False))
        ttk.Checkbutton(
            top,
            text="Wiki differs",
            variable=self.move_wiki_diff_only,
            onvalue="1",
            offvalue="0",
            command=lambda: self._refresh_moves_tab(rebuild=False),
        ).pack(side=LEFT, padx=(8, 0))
        ttk.Checkbutton(
            top,
            text="Needs review",
            variable=self.move_review_only,
            onvalue="1",
            offvalue="0",
            command=lambda: self._refresh_moves_tab(rebuild=False),
        ).pack(side=LEFT, padx=(8, 0))
        self.move_check_all_button = ttk.Button(
            top,
            text="Check all entries for errors",
            command=self._check_all_move_errors,
        )
        self.move_check_all_button.pack(side=LEFT, padx=(8, 0))
        ttk.Label(top, textvariable=self.move_seen_var).pack(side=RIGHT)

        body = ttk.Frame(parent, padding=(8, 0, 8, 8))
        body.pack(fill=BOTH, expand=True)
        self.move_split = PanedWindow(body, orient=HORIZONTAL, sashwidth=8, sashpad=1, sashrelief="raised")
        self.move_split.pack(fill=BOTH, expand=True)

        list_pane = ttk.Frame(self.move_split)
        columns = ("name", "type", "category", "power", "accuracy", "pp", "priority", "review", "wiki_status")
        self.move_tree = ttk.Treeview(list_pane, columns=columns, show="headings", selectmode="browse")
        self._move_headings = {
            "name": ("Move", 160),
            "type": ("Type", 80),
            "category": ("Category", 80),
            "power": ("Power", 60),
            "accuracy": ("Accuracy", 70),
            "pp": ("PP", 50),
            "priority": ("Priority", 70),
            "review": ("Review", 70),
            "wiki_status": ("Wiki status", 90),
        }
        for key, (label, width) in self._move_headings.items():
            self.move_tree.heading(key, text=label, command=lambda column=key: self._sort_moves_by(column))
            self.move_tree.column(key, width=width, minwidth=36, stretch=False)
        move_scroll = ttk.Scrollbar(list_pane, orient=VERTICAL, command=self.move_tree.yview)
        move_xscroll = ttk.Scrollbar(list_pane, orient=HORIZONTAL, command=self.move_tree.xview)
        self.move_tree.configure(yscrollcommand=move_scroll.set, xscrollcommand=move_xscroll.set)
        list_pane.rowconfigure(0, weight=1)
        list_pane.columnconfigure(0, weight=1)
        self.move_tree.grid(row=0, column=0, sticky="nsew")
        move_scroll.grid(row=0, column=1, sticky="ns")
        move_xscroll.grid(row=1, column=0, sticky="ew")
        self.move_tree.bind("<<TreeviewSelect>>", self._pick_move_from_list)
        self.move_tree.bind("<Button-3>", self._move_menu)
        self.move_split.add(list_pane, stretch="always", minsize=240)

        detail = ttk.Frame(self.move_split, padding=(12, 0, 8, 8))
        self.move_split.add(detail, stretch="always", minsize=260)
        ttk.Label(detail, textvariable=self.move_stats_var, wraplength=420, justify=LEFT).pack(anchor="w")
        move_buttons = ttk.Frame(detail)
        move_buttons.pack(anchor="w", pady=(8, 0))
        ttk.Button(move_buttons, text="Edit move", command=self._edit_selected_move).pack(side=LEFT)
        ttk.Button(move_buttons, text="Check for Errors", command=self._check_selected_move_errors).pack(side=LEFT, padx=(6, 0))
        ttk.Button(move_buttons, text="Preview wiki page", command=self._preview_selected_move).pack(side=LEFT, padx=(6, 0))
        ttk.Button(move_buttons, text="Check Wiki", command=self._check_selected_move_wiki).pack(side=LEFT, padx=(6, 0))
        self.move_publish_button = ttk.Button(move_buttons, text="Publish to wiki", command=self._publish_selected_move)
        self.move_publish_button.pack(side=LEFT, padx=(6, 0))
        ttk.Button(move_buttons, text="Delete", command=self._delete_selected_move).pack(side=LEFT, padx=(6, 0))
        ttk.Label(detail, text="Description").pack(anchor="w", pady=(10, 0))
        self.move_description = Text(detail, height=5, wrap=WORD)
        self.move_description.pack(fill=X, pady=(4, 0))
        ttk.Button(detail, text="Save description", command=self._save_selected_move_description).pack(anchor="w", pady=(6, 0))
        ttk.Label(detail, text="Learned by").pack(anchor="w", pady=(10, 0))
        self.move_learners = Text(detail, height=12, wrap=WORD)
        self.move_learners.pack(fill=BOTH, expand=True, pady=(4, 0))
        self.move_learners.configure(state="disabled")
        self.move_split.bind("<ButtonRelease-1>", self._save_move_split)
        self.root.after(200, self._restore_move_split)

    def _restore_move_split(self) -> None:
        if not hasattr(self, "move_split"):
            return
        saved = get_setting(self.conn, "move_split", "")
        try:
            if saved:
                self.move_split.sash_place(0, int(saved), 0)
                return
            width = self.move_split.winfo_width()
            if width > 520:
                self.move_split.sash_place(0, max(280, width - 380), 0)
        except Exception:
            return

    def _save_move_split(self, _event=None) -> None:
        if not hasattr(self, "move_split"):
            return
        try:
            set_setting(self.conn, "move_split", str(self.move_split.sash_coord(0)[0]))
        except Exception:
            return

    def _sort_moves_by(self, column: str) -> None:
        if self._move_sort_column == column:
            self._move_sort_reverse = not self._move_sort_reverse
        else:
            self._move_sort_column = column
            self._move_sort_reverse = False
        set_setting(self.conn, "move_sort_column", self._move_sort_column)
        set_setting(self.conn, "move_sort_reverse", "1" if self._move_sort_reverse else "0")
        self._refresh_moves_tab(rebuild=False)

    def _move_sort_key(self, row: dict):
        column = self._move_sort_column
        if column in {"power", "accuracy", "pp", "priority"}:
            value = row.get(column)
            number = value if isinstance(value, int) else -1
            return (number, (row.get("name") or "").casefold())
        if column == "review":
            return (1 if row.get("needs_review") else 0, (row.get("name") or "").casefold())
        if column == "wiki_status":
            return ((row.get("wiki_status") or "").casefold(), (row.get("name") or "").casefold())
        if column in {"type", "category"}:
            return ((row.get(column) or "").casefold(), (row.get("name") or "").casefold())
        return ((row.get("name") or "").casefold(), row.get("identifier") or "")

    def _update_move_headings(self) -> None:
        for key, (label, _width) in self._move_headings.items():
            mark = ""
            if key == self._move_sort_column:
                mark = " ▼" if self._move_sort_reverse else " ▲"
            self.move_tree.heading(key, text=f"{label}{mark}", command=lambda column=key: self._sort_moves_by(column))

    def _move_matches_search(self, row: dict, needle: str) -> bool:
        if not needle:
            return True
        haystack = " ".join(
            (
                row.get("name") or "",
                row.get("identifier") or "",
                row.get("type") or "",
                row.get("category") or "",
                row.get("description") or "",
                row.get("wiki_page") or "",
                row.get("wiki_status") or "",
                " ".join(row.get("review_flags") or []),
            )
        ).casefold()
        return needle in haystack

    def _refresh_moves_tab(self, rebuild: bool = True) -> None:
        if not hasattr(self, "move_tree"):
            return
        if rebuild or not self._move_catalog:
            self._move_catalog = move_catalog(self.conn)
            self._apply_error_checks("move", self._move_catalog, "identifier")
        shown_moves = [row for row in self._move_catalog if visible_move(self.conn, row)]
        types = ["All types", *sorted({row.get("type") for row in shown_moves if row.get("type")}, key=str.casefold)]
        categories = [
            "All categories",
            *sorted({row.get("category") for row in shown_moves if row.get("category")}, key=str.casefold),
        ]
        self.move_type_box.configure(values=types)
        self.move_category_box.configure(values=categories)
        if self.move_type_filter.get() not in types:
            self.move_type_filter.set("All types")
        if self.move_category_filter.get() not in categories:
            self.move_category_filter.set("All categories")
        chosen_type = self.move_type_filter.get()
        chosen_category = self.move_category_filter.get()
        wiki_diff_only = self.move_wiki_diff_only.get() == "1"
        review_only = self.move_review_only.get() == "1"
        needle = self.move_search.get().strip().casefold()
        visible = [
            row
            for row in shown_moves
            if (chosen_type in {"", "All types"} or (row.get("type") or "") == chosen_type)
            and (chosen_category in {"", "All categories"} or (row.get("category") or "") == chosen_category)
            and (not wiki_diff_only or row.get("wiki_status") in {"differs", "missing"})
            and (not review_only or row.get("needs_review"))
            and self._move_matches_search(row, needle)
        ]
        visible.sort(key=self._move_sort_key, reverse=self._move_sort_reverse)
        self._update_move_headings()
        names = [self._move_choice_label(row) for row in visible]
        self.move_box.configure(values=names)
        self.move_tree.delete(*self.move_tree.get_children())
        for row in visible:
            self.move_tree.insert(
                "",
                END,
                iid=row["identifier"],
                values=(
                    row.get("name") or row["identifier"],
                    row.get("type") or "",
                    row.get("category") or "",
                    self._move_stat_text(row.get("power")),
                    self._move_stat_text(row.get("accuracy")),
                    "" if row.get("pp") is None else str(row.get("pp")),
                    "" if row.get("priority") is None else str(row.get("priority")),
                    "yes" if row.get("needs_review") else "no",
                    row.get("wiki_status") or "unchecked",
                ),
            )
        chosen = self._selected_move_identifier()
        visible_ids = {row["identifier"] for row in visible}
        if chosen not in visible_ids:
            chosen = visible[0]["identifier"] if visible else ""
        if chosen:
            label = self._move_choice_label(next(row for row in visible if row["identifier"] == chosen))
            self.move_choice.set(label)
            self._show_selected_move()
        else:
            self.move_choice.set("")
            self._clear_move_detail()
        total = len(shown_moves)
        shown = len(visible)
        if shown == total:
            self.move_seen_var.set(f"{total} move" + ("" if total == 1 else "s") + " saved")
        else:
            self.move_seen_var.set(f"{shown} shown · {total} moves saved")
        if player_mode(self.conn):
            self.move_publish_button.pack_forget()
        elif not self.move_publish_button.winfo_ismapped():
            self.move_publish_button.pack(side=LEFT, padx=(6, 0))

    def _move_choice_label(self, row: dict) -> str:
        name = row.get("name") or row.get("identifier") or ""
        matches = [item for item in self._move_catalog if (item.get("name") or "") == name]
        if len(matches) > 1:
            return f"{name} ({row.get('identifier')})"
        return name

    def _move_stat_text(self, value) -> str:
        if value in (None, ""):
            return ""
        if value == 0:
            return "—"
        return str(value)

    def _selected_move_identifier(self) -> str:
        label = self.move_choice.get().strip()
        if not label:
            selected = self.move_tree.selection() if hasattr(self, "move_tree") else ()
            return selected[0] if selected else ""
        if label.endswith(")") and " (" in label:
            return label.rsplit(" (", 1)[-1][:-1]
        for row in self._move_catalog:
            if (row.get("name") or "") == label or row.get("identifier") == label:
                return row["identifier"]
        return ""

    def _selected_move_row(self) -> dict | None:
        identifier = self._selected_move_identifier()
        for row in self._move_catalog:
            if row["identifier"] == identifier:
                return row
        return None

    def _pick_move_from_list(self, _event=None) -> None:
        if self._move_syncing:
            return
        selected = self.move_tree.selection()
        if not selected:
            return
        row = next((item for item in self._move_catalog if item["identifier"] == selected[0]), None)
        if row is None:
            return
        self.move_choice.set(self._move_choice_label(row))
        self._show_selected_move()

    def _show_selected_move(self) -> None:
        row = self._selected_move_row()
        if row is None:
            self._clear_move_detail()
            return
        self._move_syncing = True
        try:
            if self.move_tree.exists(row["identifier"]) and self.move_tree.selection() != (row["identifier"],):
                self.move_tree.selection_set(row["identifier"])
                self.move_tree.see(row["identifier"])
        finally:
            self._move_syncing = False
        contact = "Yes" if row.get("contact") is True else ("No" if row.get("contact") is False else "")
        flags = ", ".join(row.get("review_flags") or [])
        lines = [
            row.get("name") or row["identifier"],
            f"Type: {row.get('type') or '—'}",
            f"Category: {row.get('category') or '—'}",
            f"Power: {self._move_stat_text(row.get('power')) or '—'}",
            f"Accuracy: {self._move_stat_text(row.get('accuracy')) or '—'}",
            f"PP: {row.get('pp') if row.get('pp') is not None else '—'}",
            f"Priority: {row.get('priority') if row.get('priority') is not None else '—'}",
            f"Contact: {contact or '—'}",
            f"Target: {row.get('target') or '—'}",
            f"Wiki: {row.get('wiki_page') or row.get('name')} ({row.get('wiki_status') or 'unchecked'})",
        ]
        if flags:
            lines.append("Needs review: " + flags)
        if row.get("pack_diff"):
            lines.append("Saved values differ: " + ", ".join(row["pack_diff"]))
        self.move_stats_var.set("\n".join(lines))
        self.move_description.delete("1.0", END)
        self.move_description.insert("1.0", row.get("description") or "")
        learners = row.get("learners") or {}
        learned = []
        for item in learners.get("level_up") or []:
            level = item.get("level") or ""
            learned.append(f"{item.get('species')} learns it at level {level}" if level else f"{item.get('species')} learns it")
        for item in learners.get("tm") or []:
            learned.append(f"{item.get('species')} learns it from {item.get('tm') or 'TM'}")
        self.move_learners.configure(state="normal")
        self.move_learners.delete("1.0", END)
        self.move_learners.insert("1.0", "\n".join(learned) if learned else "No saved Pokédex learnset lists this move yet.")
        self.move_learners.configure(state="disabled")

    def _clear_move_detail(self) -> None:
        self.move_stats_var.set("Choose a move, or import moves.")
        self.move_description.delete("1.0", END)
        self.move_learners.configure(state="normal")
        self.move_learners.delete("1.0", END)
        self.move_learners.configure(state="disabled")

    def _save_selected_move_description(self) -> None:
        row = self._selected_move_row()
        if row is None:
            self.status_var.set("Choose a move first.")
            return
        record = move_record(self.conn, row["identifier"])
        record["description"] = self.move_description.get("1.0", END).strip()
        save_move_record(self.conn, row["identifier"], record)
        self._refresh_moves_tab()
        self.status_var.set(f"Saved {record.get('name') or row['identifier']}.")

    def _edit_selected_move(self) -> None:
        row = self._selected_move_row()
        if row is None:
            self.status_var.set("Choose a move first.")
            return
        record = move_record(self.conn, row["identifier"])
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title(f"Edit move: {record.get('name') or record['identifier']}")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("560x640")
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        canvas = Canvas(body, highlightthickness=0, borderwidth=0)
        scroll = ttk.Scrollbar(body, orient=VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill=Y)
        form = ttk.Frame(canvas, padding=(0, 0, 8, 0))
        form_window = canvas.create_window((0, 0), window=form, anchor="nw")

        def sync_scroll(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfigure(form_window, width=max(1, canvas.winfo_width()))

        form.bind("<Configure>", sync_scroll)
        canvas.bind("<Configure>", sync_scroll)
        fields = {}
        labels = (
            ("Name", "name"),
            ("Type", "type"),
            ("Category", "category"),
            ("Power", "power"),
            ("Accuracy", "accuracy"),
            ("PP", "pp"),
            ("Priority", "priority"),
            ("Contact", "contact"),
            ("Generation", "generation"),
            ("Target", "target"),
            ("Ailment", "ailment"),
            ("Ailment chance", "ailment_chance"),
            ("Effect chance", "effect_chance"),
            ("Wiki page", "wiki_page"),
        )
        for index, (label, key) in enumerate(labels):
            value = record.get(key)
            if key == "contact":
                text = "Yes" if value is True else ("No" if value is False else "")
            else:
                text = "" if value is None else str(value)
            var = StringVar(value=text)
            ttk.Label(form, text=label).grid(row=index, column=0, sticky="w", pady=2)
            ttk.Entry(form, textvariable=var, width=32).grid(row=index, column=1, sticky="we", pady=2)
            fields[key] = var
        ttk.Label(form, text="Description").grid(row=len(labels), column=0, sticky="nw", pady=(6, 0))
        description_box = Text(form, height=6, wrap=WORD)
        description_box.grid(row=len(labels), column=1, sticky="nsew", pady=(6, 0))
        description_box.insert("1.0", record.get("description") or "")
        if record.get("pack_diff"):
            ttk.Label(
                form,
                text="Saved values differ: " + ", ".join(record["pack_diff"]),
                wraplength=360,
            ).grid(row=len(labels) + 1, column=1, sticky="w", pady=(8, 0))

        def save() -> None:
            payload = dict(record)
            for key, var in fields.items():
                payload[key] = var.get()
            payload["description"] = description_box.get("1.0", END).strip()
            try:
                save_move_record(self.conn, record["identifier"], payload)
            except ValueError as exc:
                messagebox.showwarning("Could not save move", str(exc), parent=dialog)
                return
            dialog.destroy()
            self._refresh_moves_tab()
            self.status_var.set(f"Saved {payload.get('name') or record['identifier']}.")

        def use_pack() -> None:
            try:
                apply_pack_move(self.conn, record["identifier"])
            except ValueError as exc:
                messagebox.showwarning("Could not restore imported values", str(exc), parent=dialog)
                return
            dialog.destroy()
            self._refresh_moves_tab()
            self.status_var.set(f"Restored imported values for {record.get('name') or record['identifier']}.")

        buttons = ttk.Frame(form)
        buttons.grid(row=len(labels) + 2, column=1, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side=LEFT)
        if record.get("pack_values"):
            ttk.Button(buttons, text="Use imported values", command=use_pack).pack(side=LEFT, padx=(8, 0))
        ttk.Button(buttons, text="Save", command=save).pack(side=LEFT, padx=(8, 0))
        form.columnconfigure(1, weight=1)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def _delete_selected_move(self) -> None:
        row = self._selected_move_row()
        if row is None:
            return
        if not messagebox.askyesno(
            "Delete move",
            f"Are you sure you want to delete {row.get('name') or row['identifier']}?",
            parent=self.root,
        ):
            return
        try:
            saved = delete_move(self.conn, row["identifier"])
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        self.move_choice.set("")
        self._refresh_moves_tab()
        self._refresh_drafts_tab()
        self.status_var.set(f"Deleted {saved}.")

    def _move_menu(self, event) -> None:
        row_id = self.move_tree.identify_row(event.y)
        if not row_id:
            return
        self.move_tree.selection_set(row_id)
        self.move_tree.focus(row_id)
        row = next((item for item in self._move_catalog if item["identifier"] == row_id), None)
        if row is None:
            return
        self.move_choice.set(self._move_choice_label(row))
        self._show_selected_move()
        menu = Menu(self.root, tearoff=0)
        self._theme_menu(menu)
        menu.add_command(label="Edit move", command=self._edit_selected_move)
        menu.add_command(label="Preview wiki page", command=self._preview_selected_move)
        menu.add_command(label="Check for errors", command=self._check_selected_move_errors)
        menu.add_command(label="Check Wiki", command=self._check_selected_move_wiki)
        if not player_mode(self.conn):
            menu.add_command(label="Publish to wiki", command=self._publish_selected_move)
        menu.add_command(label="Delete", command=self._delete_selected_move)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _check_selected_move_wiki(self) -> None:
        row = self._selected_move_row()
        if row is None:
            self.status_var.set("Choose a move first.")
            return
        self._check_wiki_title(row.get("wiki_page") or row["name"])

    def _preview_selected_move(self) -> None:
        row = self._selected_move_row()
        if row is None:
            return
        record = move_record(self.conn, row["identifier"])
        title = record.get("wiki_page") or record.get("name") or row["identifier"]
        proposed = move_page_text(record, record.get("learners"))
        snapshot = cached_item(self.conn, title)
        current = ""
        if snapshot and snapshot.get("wikitext"):
            current = snapshot["wikitext"]
        elif snapshot and snapshot.get("missing"):
            current = "This page is not on the wiki yet."
        else:
            current = "Wiki text has not been checked yet. Use Wiki → Update wiki pages."
        self._show_preview_window(f"Wiki preview: {title}", proposed, current, title)

    def _publish_selected_move(self) -> None:
        row = self._selected_move_row()
        if row is None:
            self.status_var.set("Choose a move first.")
            return
        self._publish_one_page("move", row.get("wiki_page") or row["name"])

    def _check_selected_move_errors(self) -> None:
        row = self._selected_move_row()
        if row is None:
            self.status_var.set("Choose a move first.")
            return
        flags = self._store_move_error_check(row["identifier"])
        self._refresh_moves_tab()
        if flags:
            self.status_var.set("Needs review: " + "; ".join(flags))
            return
        self.status_var.set("No errors found.")

    def _check_all_move_errors(self) -> None:
        self.status_var.set("Checking all moves for errors...")
        self.root.update_idletasks()
        catalog = move_catalog(self.conn)
        results = []
        for row in catalog:
            flags = self._store_move_error_check(row["identifier"])
            if flags:
                results.append({"name": row.get("name") or row["identifier"], "flags": flags})
        self._refresh_moves_tab()
        checked = len(catalog)
        flagged = len(results)
        if flagged:
            self.status_var.set(
                f"Checked {checked} moves. {flagged} need"
                + ("s" if flagged == 1 else "")
                + " review."
            )
            self._open_all_move_error_dialog(results)
            return
        self.status_var.set(f"Checked {checked} moves. No errors found.")

    def _store_move_error_check(self, identifier: str) -> list[str]:
        record = move_record(self.conn, identifier)
        flags = move_review_flags(record, check_spelling=True)
        self._error_checks[("move", identifier.casefold())] = list(flags)
        return flags

    def _open_all_move_error_dialog(self, results: list[dict]) -> None:
        existing = getattr(self, "move_error_dialog", None)
        if existing is not None and existing.winfo_exists():
            existing.destroy()
        dialog = Toplevel(self.root)
        self.move_error_dialog = dialog
        self._theme_window(dialog)
        dialog.title("Check all entries for errors")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("560x480")
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        canvas = Canvas(body, highlightthickness=0, borderwidth=0)
        scroll = ttk.Scrollbar(body, orient=VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill=Y)
        form = ttk.Frame(canvas, padding=(0, 0, 8, 0))
        form_window = canvas.create_window((0, 0), window=form, anchor="nw")

        def sync_scroll(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfigure(form_window, width=max(1, canvas.winfo_width()))

        form.bind("<Configure>", sync_scroll)
        canvas.bind("<Configure>", sync_scroll)
        for index, row in enumerate(results):
            ttk.Label(form, text=row["name"]).grid(row=index, column=0, sticky="nw", pady=3)
            ttk.Label(form, text="; ".join(row["flags"]), wraplength=340).grid(row=index, column=1, sticky="w", pady=3)
        ttk.Button(body, text="Close", command=dialog.destroy).pack(anchor="e", pady=(8, 0))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def _build_drafts_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent, padding=8)
        top.pack(fill=X)
        self.draft_top = top
        ttk.Label(top, text="Kind").pack(side=LEFT)
        self.draft_kind_box = ttk.Combobox(
            top,
            textvariable=self.draft_kind,
            values=("All drafts", "Item", "Shop", "Location", "Pokémon", "Skill", "Move"),
            width=16,
            state="readonly",
        )
        self.draft_kind_box.pack(side=LEFT, padx=(6, 12))
        self.draft_kind_box.bind("<<ComboboxSelected>>", lambda _event: self._refresh_drafts_tab())
        ttk.Label(top, text="Page").pack(side=LEFT)
        self.draft_box = ttk.Combobox(top, textvariable=self.draft_choice, width=32, state="readonly")
        self.draft_box.pack(side=LEFT, padx=(6, 12))
        self.draft_box.bind("<<ComboboxSelected>>", lambda _event: self._show_selected_draft())
        ttk.Button(top, text="Copy draft", command=self._copy_selected_draft).pack(side=LEFT)
        ttk.Button(top, text="Open wiki page", command=self._open_selected_draft).pack(side=LEFT, padx=(8, 0))

        body = ttk.Frame(parent, padding=(8, 0, 8, 8))
        body.pack(fill=BOTH, expand=True)
        columns = ("kind", "title")
        self.draft_tree = ttk.Treeview(body, columns=columns, show="headings", selectmode="browse")
        self.draft_tree.heading("kind", text="Kind")
        self.draft_tree.heading("title", text="Page")
        self.draft_tree.column("kind", width=100, stretch=False)
        self.draft_tree.column("title", width=240, stretch=True)
        draft_scroll = ttk.Scrollbar(body, orient=VERTICAL, command=self.draft_tree.yview)
        self.draft_tree.configure(yscrollcommand=draft_scroll.set)
        self.draft_tree.pack(side=LEFT, fill=Y)
        draft_scroll.pack(side=LEFT, fill=Y)
        self.draft_tree.bind("<<TreeviewSelect>>", self._pick_draft_from_list)
        self.draft_text = Text(body, wrap=WORD)
        self.draft_text.pack(side=LEFT, fill=BOTH, expand=True, padx=(8, 0))

    def _on_pokemon_route_filter(self) -> None:
        set_setting(self.conn, "pokemon_route_filter", self.pokemon_route_filter.get())
        self._refresh_pokemon_tab(rebuild=False)

    def _sort_pokemon_by(self, column: str) -> None:
        if self._pokemon_sort_column == column:
            self._pokemon_sort_reverse = not self._pokemon_sort_reverse
        else:
            self._pokemon_sort_column = column
            self._pokemon_sort_reverse = False
        set_setting(self.conn, "pokemon_sort_column", self._pokemon_sort_column)
        set_setting(self.conn, "pokemon_sort_reverse", "1" if self._pokemon_sort_reverse else "0")
        self._refresh_pokemon_tab(rebuild=False)

    def _pokemon_route_names(self, catalog: list[dict]) -> list[str]:
        names = set()
        for row in catalog:
            names.update(route for route in row.get("routes") or [] if route)
        return ["All routes", *sorted(names, key=str.casefold)]

    def _pokemon_matches_route(self, row: dict, chosen: str) -> bool:
        if chosen in {"", "All routes"}:
            return True
        return any(route.casefold() == chosen.casefold() for route in row.get("routes") or [])

    def _pokemon_matches_search(self, row: dict, needle: str) -> bool:
        if not needle:
            return True
        haystack = " ".join(
            (
                str(row.get("dex_number") or ""),
                f"#{row['dex_number']}" if row.get("dex_number") else "",
                row.get("species") or "",
                " ".join(row.get("routes") or []),
                row.get("wiki_page") or "",
                row.get("wiki_status") or "",
                " ".join(row.get("review_flags") or []),
            )
        ).casefold()
        return needle in haystack

    def _pokemon_sort_key(self, row: dict):
        column = self._pokemon_sort_column
        if column == "dex":
            digits = "".join(ch for ch in str(row.get("dex_number") or "") if ch.isdigit())
            value = int(digits) if digits else 10**9
        elif column == "encounters":
            value = row.get("encounters") if isinstance(row.get("encounters"), int) else -1
        elif column == "routes":
            value = ", ".join(row.get("routes") or []).casefold()
        elif column == "review":
            value = 1 if row.get("needs_review") else 0
        elif column == "wiki":
            value = (row.get("wiki_page") or "").casefold()
        elif column == "wiki_status":
            value = (row.get("wiki_status") or "").casefold()
        else:
            value = row["species"].casefold()
        return (value, row["species"].casefold())

    def _update_pokemon_headings(self) -> None:
        for key, (label, _width) in self._pokemon_headings.items():
            mark = ""
            if key == self._pokemon_sort_column:
                mark = " ▼" if self._pokemon_sort_reverse else " ▲"
            self.pokemon_tree.heading(key, text=f"{label}{mark}", command=lambda column=key: self._sort_pokemon_by(column))

    def _attach_pokemon_wiki(self, catalog: list[dict]) -> None:
        observations = find_observations(
            self.conn,
            self.index,
            items=self._item_catalog or None,
            pokemon_rows=self._pokemon_catalog or None,
        )["pokemon"]
        for row in catalog:
            species = row["species"]
            title = canonical_title(species, self.index) if self.index else species
            entry = observations.get(species) or {
                "routes": row.get("routes") or [],
                "battle": [],
                "pokedex": {},
            }
            proposed = pokemon_update_text(
                "",
                species,
                entry.get("routes") or [],
                entry.get("battle") or [],
                entry.get("pokedex"),
                self.conn,
            )
            row["wiki_page"] = title
            row["wiki_status"] = wiki_pokemon_status(self.conn, title, proposed)
            row["wiki_diff"] = wiki_pokemon_diff_reasons(self.conn, title, proposed)

    def _refresh_pokemon_tab(self, rebuild: bool = True) -> None:
        if not hasattr(self, "pokemon_tree") or not hasattr(self, "pokemon_route_box"):
            return
        if rebuild or not self._pokemon_catalog:
            self._pokemon_catalog = pokemon_catalog(self.conn)
            self._apply_error_checks("pokemon", self._pokemon_catalog, "species")
            self._attach_pokemon_wiki(self._pokemon_catalog)
        shown_pokemon = [row for row in self._pokemon_catalog if visible_pokemon(self.conn, row["species"])]
        route_names = self._pokemon_route_names(shown_pokemon)
        self.pokemon_route_box.configure(values=route_names)
        if self.pokemon_route_filter.get() not in route_names:
            self.pokemon_route_filter.set("All routes")
        chosen_route = self.pokemon_route_filter.get()
        wiki_diff_only = self.pokemon_wiki_diff_only.get() == "1"
        review_only = self.pokemon_review_only.get() == "1"
        needle = self.pokemon_search.get().strip().casefold()
        visible = [
            row
            for row in shown_pokemon
            if self._pokemon_matches_route(row, chosen_route)
            and (not wiki_diff_only or row.get("wiki_status") in {"differs", "missing"})
            and (not review_only or row.get("needs_review"))
            and self._pokemon_matches_search(row, needle)
        ]
        visible.sort(key=self._pokemon_sort_key, reverse=self._pokemon_sort_reverse)
        total = len(shown_pokemon)
        shown = len(visible)
        if shown == total:
            self.pokemon_seen_var.set(f"{total} Pokémon seen")
        else:
            self.pokemon_seen_var.set(f"{shown} shown · {total} Pokémon seen")
        self._update_pokemon_headings()
        names = [row["species"] for row in visible]
        self.pokemon_box.configure(values=names)
        self.pokemon_tree.delete(*self.pokemon_tree.get_children())
        for row in visible:
            self.pokemon_tree.insert(
                "",
                END,
                iid=row["species"],
                values=(
                    f"#{row['dex_number']}" if row.get("dex_number") else "",
                    row["species"],
                    row["encounters"],
                    ", ".join(row["routes"]) or "No route logged",
                    "yes" if row.get("needs_review") else "no",
                    row.get("wiki_page") or row["species"],
                    row.get("wiki_status") or "unchecked",
                ),
            )
        chosen = self.pokemon_choice.get()
        if chosen not in names:
            chosen = names[0] if names else ""
            self.pokemon_choice.set(chosen)
        if chosen:
            self._show_selected_pokemon()
        else:
            self._clear_pokemon_detail()

    def _pick_pokemon_from_list(self, _event=None) -> None:
        if self._pokemon_syncing:
            return
        selected = self.pokemon_tree.selection()
        if not selected or selected[0] == self.pokemon_choice.get():
            return
        self.pokemon_choice.set(selected[0])
        self._show_selected_pokemon()

    def _selected_pokemon_row(self) -> dict | None:
        name = self.pokemon_choice.get()
        for row in self._pokemon_catalog:
            if row["species"] == name:
                return row
        return None

    def _show_selected_pokemon(self) -> None:
        row = self._selected_pokemon_row()
        if row is None:
            self._clear_pokemon_detail()
            return
        if self.pokemon_tree.exists(row["species"]) and self.pokemon_tree.selection() != (row["species"],):
            self._pokemon_syncing = True
            self.pokemon_tree.selection_set(row["species"])
            self.pokemon_tree.see(row["species"])
            self._pokemon_syncing = False
        routes = row["routes"] or ["No area entry was logged before these tracker updates."]
        wiki_status = row.get("wiki_status") or "unchecked"
        wiki_note = ""
        if wiki_status == "unchecked":
            wiki_note = " Wiki text has not been checked yet."
        elif wiki_status == "matches":
            wiki_note = " Wiki page matches the grabber."
        elif row.get("wiki_diff"):
            wiki_note = " Wiki: " + "; ".join(row["wiki_diff"]) + "."
        else:
            wiki_note = f" Wiki status: {wiki_status}."
        review_flags = row.get("review_flags") or []
        review_note = ""
        if review_flags:
            review_note = " Needs review: " + "; ".join(review_flags) + "."
        self.pokemon_stats_var.set(
            f"{row['species']}: {row['encounters']} lifetime encounter"
            + ("s" if row["encounters"] != 1 else "")
            + f", found at {len(row['routes'])} route"
            + ("s" if len(row["routes"]) != 1 else "")
            + "."
            + wiki_note
            + review_note
        )
        self._update_pokemon_show_fixes(row["species"])
        self._show_pokemon_pokedex(row["species"])
        self.pokemon_routes.configure(state="normal")
        self.pokemon_routes.delete("1.0", END)
        self.pokemon_routes.insert("1.0", "\n".join(routes))
        self.pokemon_routes.configure(state="disabled")
        self._update_pokemon_history_buttons(row)
        self._fill_pokemon_sightings(row)
        self.pokemon_battles.delete(*self.pokemon_battles.get_children())
        for battle in row.get("battles") or []:
            event_id = battle.get("id")
            insert_args = {"values": (
                battle["ally"],
                battle["amount"],
                ", ".join(battle["opponents"]),
                battle["location"],
                battle["logged_at"],
            )}
            if event_id:
                insert_args["iid"] = str(event_id)
            self.pokemon_battles.insert("", END, **insert_args)
        self.pokemon_items.delete(*self.pokemon_items.get_children())
        for item in row.get("items") or []:
            event_id = item.get("id")
            insert_args = {"values": (
                item["item"],
                item["method"],
                item["location"],
                item["logged_at"],
            )}
            if event_id:
                insert_args["iid"] = str(event_id)
            self.pokemon_items.insert("", END, **insert_args)
        self._fill_pokemon_log_entries(row["species"])

    def _show_pokemon_pokedex(self, species: str) -> None:
        if not hasattr(self, "pokemon_pokedex_form"):
            return
        for child in self.pokemon_pokedex_form.winfo_children():
            child.destroy()
        record = pokedex_record(self.conn, species) if species else {}
        if not species or not pokedex_has_data(record):
            empty = ttk.Label(self.pokemon_pokedex_form, text="No Pokédex scan saved yet.")
            empty.grid(row=0, column=0, sticky="w")
            empty.bind("<Double-1>", self._edit_pokedex_entry)
            self._sync_pokedex_scroll()
            return
        row = 0

        def add_value(label: str, value: str) -> None:
            nonlocal row
            name = ttk.Label(self.pokemon_pokedex_form, text=label)
            shown = ttk.Label(self.pokemon_pokedex_form, text=value or "—", wraplength=220, justify=LEFT)
            name.grid(row=row, column=0, sticky="nw", pady=2, padx=(0, 10))
            shown.grid(row=row, column=1, sticky="we", pady=2)
            name.bind("<Double-1>", self._edit_pokedex_entry)
            shown.bind("<Double-1>", self._edit_pokedex_entry)
            row += 1

        add_value("Pokémon", species)
        add_value("Pokédex number", str(record.get("dex_number") or ""))
        add_value("Type", str(record.get("types") or ""))
        add_value("Category", str(record.get("category") or ""))
        add_value("Height", height_label(str(record.get("height") or "")))
        add_value("Weight", weight_label(str(record.get("weight") or "")))
        add_value("Male %", str(record.get("gender_male") or ""))
        add_value("Female %", str(record.get("gender_female") or ""))
        add_value("HP", str(record.get("hp") or ""))
        add_value("Attack", str(record.get("attack") or ""))
        add_value("Defense", str(record.get("defense") or ""))
        add_value("Sp. Atk", str(record.get("spatk") or ""))
        add_value("Sp. Def", str(record.get("spdef") or ""))
        add_value("Speed", str(record.get("speed") or ""))
        add_value("Total", str(record.get("stat_total") or ""))
        add_value("Ability", str(record.get("ability") or ""))
        add_value("Ability 2", str(record.get("ability2") or ""))
        add_value("Hidden ability", str(record.get("hidden_ability") or ""))
        add_value("EV yield", str(record.get("ev_yield") or ""))
        add_value("Catch rate", str(record.get("catch_rate") or ""))
        add_value("Description", str(record.get("description") or ""))
        moves = record.get("moves") or {}
        row = self._add_pokedex_move_table(
            row,
            "Level-up moves",
            ("Level", "Move", "Power", "Accuracy", "PP"),
            [
                (
                    str(item.get("level") or "—"),
                    str(item.get("move") or "—"),
                    str(item.get("power") or "—"),
                    str(item.get("accuracy") or "—"),
                    str(item.get("pp") or "—"),
                )
                for item in (moves.get("level_up") or [])
                if isinstance(item, dict) and str(item.get("move") or "").strip()
            ],
        )
        row = self._add_pokedex_move_table(
            row,
            "TM / HM moves",
            ("TM", "Move", "Power", "Accuracy", "PP"),
            [
                (
                    str(item.get("tm") or "—"),
                    str(item.get("move") or "—"),
                    str(item.get("power") or "—"),
                    str(item.get("accuracy") or "—"),
                    str(item.get("pp") or "—"),
                )
                for item in (moves.get("tm") or [])
                if isinstance(item, dict) and str(item.get("move") or "").strip()
            ],
        )
        self._add_pokedex_move_table(
            row,
            "Evolution",
            ("From", "Condition", "To"),
            [
                (
                    str(item.get("from") or "—"),
                    str(item.get("condition") or "—"),
                    str(item.get("to") or "—"),
                )
                for item in (record.get("evolution") or [])
                if isinstance(item, dict) and (str(item.get("to") or "").strip() or str(item.get("from") or "").strip())
            ],
        )
        self.pokemon_pokedex_form.columnconfigure(1, weight=1)
        self.pokemon_pokedex_form.bind("<Double-1>", self._edit_pokedex_entry)
        self._theme_widget_tree(self.pokemon_pokedex_form)
        self._sync_pokedex_scroll()
        self._sync_pokemon_detail_scroll()

    def _add_pokedex_move_table(self, row: int, title: str, headings: tuple[str, ...], rows: list[tuple[str, ...]]) -> int:
        heading = ttk.Label(self.pokemon_pokedex_form, text=title)
        heading.grid(row=row, column=0, columnspan=2, sticky="w", pady=(8, 2))
        heading.bind("<Double-1>", self._edit_pokedex_entry)
        row += 1
        if not rows:
            empty = ttk.Label(self.pokemon_pokedex_form, text="—")
            empty.grid(row=row, column=1, sticky="w", pady=2)
            empty.bind("<Double-1>", self._edit_pokedex_entry)
            return row + 1
        table = ttk.Frame(self.pokemon_pokedex_form)
        table.grid(row=row, column=0, columnspan=2, sticky="we", pady=(0, 2))
        table.bind("<Double-1>", self._edit_pokedex_entry)
        for column, text in enumerate(headings):
            cell = ttk.Label(table, text=text)
            cell.grid(row=0, column=column, sticky="w", padx=(0, 10), pady=1)
            cell.bind("<Double-1>", self._edit_pokedex_entry)
        for index, values in enumerate(rows, start=1):
            for column, text in enumerate(values):
                cell = ttk.Label(table, text=text or "—")
                cell.grid(row=index, column=column, sticky="w", padx=(0, 10), pady=1)
                cell.bind("<Double-1>", self._edit_pokedex_entry)
        return row + 1

    def _edit_pokedex_entry(self, _event=None) -> None:
        species = self.pokemon_choice.get()
        if not species:
            self.status_var.set("Choose a Pokémon first.")
            return
        record = pokedex_record(self.conn, species)
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title(f"Edit Pokédex: {species}")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("640x720")
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        canvas = Canvas(body, highlightthickness=0, borderwidth=0)
        scroll = ttk.Scrollbar(body, orient=VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill=Y)
        form = ttk.Frame(canvas, padding=(0, 0, 8, 0))
        form_window = canvas.create_window((0, 0), window=form, anchor="nw")

        def sync_scroll(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfigure(form_window, width=max(1, canvas.winfo_width()))

        def scroll_form(event) -> None:
            canvas.yview_scroll(int(-event.delta / 120), "units")

        def bind_wheel_tree(widget) -> None:
            if widget.winfo_class() != "Text":
                widget.bind("<MouseWheel>", scroll_form)
            for child in widget.winfo_children():
                bind_wheel_tree(child)

        form.bind("<Configure>", sync_scroll)
        canvas.bind("<Configure>", sync_scroll)

        fields = {}
        row = 0

        def add_entry(label: str, key: str, width: int = 28) -> StringVar:
            nonlocal row
            var = StringVar(value=str(record.get(key) or ""))
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", pady=2)
            ttk.Entry(form, textvariable=var, width=width).grid(row=row, column=1, sticky="we", pady=2)
            fields[key] = var
            row += 1
            return var

        ttk.Label(form, text="Pokémon").grid(row=row, column=0, sticky="w", pady=2)
        ttk.Label(form, text=species).grid(row=row, column=1, sticky="w", pady=2)
        row += 1
        add_entry("Pokédex number", "dex_number", 12)
        add_entry("Type", "types")
        add_entry("Category", "category")
        height_var = add_entry("Height", "height", 16)
        height_hint = StringVar()
        ttk.Label(form, textvariable=height_hint).grid(row=row, column=1, sticky="w")
        row += 1
        weight_var = add_entry("Weight", "weight", 16)
        weight_hint = StringVar()
        ttk.Label(form, textvariable=weight_hint).grid(row=row, column=1, sticky="w")
        row += 1
        add_entry("Male %", "gender_male", 12)
        add_entry("Female %", "gender_female", 12)
        add_entry("HP", "hp", 12)
        add_entry("Attack", "attack", 12)
        add_entry("Defense", "defense", 12)
        add_entry("Sp. Atk", "spatk", 12)
        add_entry("Sp. Def", "spdef", 12)
        add_entry("Speed", "speed", 12)
        total_var = StringVar()
        ttk.Label(form, text="Total").grid(row=row, column=0, sticky="w", pady=2)
        ttk.Label(form, textvariable=total_var).grid(row=row, column=1, sticky="w", pady=2)
        row += 1
        add_entry("Ability", "ability")
        add_entry("Ability 2", "ability2")
        add_entry("Hidden ability", "hidden_ability")
        add_entry("EV yield", "ev_yield")
        add_entry("Catch rate", "catch_rate", 12)
        ttk.Label(form, text="Description").grid(row=row, column=0, sticky="nw", pady=(6, 0))
        description_box = Text(form, height=3, wrap=WORD)
        description_box.grid(row=row, column=1, sticky="we", pady=(6, 0))
        description_box.insert("1.0", record.get("description") or "")
        row += 1
        ttk.Label(form, text="Level-up moves").grid(row=row, column=0, sticky="nw", pady=(8, 0))
        ttk.Label(form, text="One move per line: level | move | power | accuracy | PP").grid(
            row=row, column=1, sticky="w", pady=(8, 0)
        )
        row += 1
        level_box = Text(form, height=7, wrap=WORD)
        level_box.grid(row=row, column=1, sticky="we", pady=(2, 0))
        level_box.insert("1.0", moves_text((record.get("moves") or {}).get("level_up") or [], "level_up"))
        row += 1
        ttk.Label(form, text="TM / HM moves").grid(row=row, column=0, sticky="nw", pady=(8, 0))
        ttk.Label(form, text="One move per line: TM | move | power | accuracy | PP").grid(
            row=row, column=1, sticky="w", pady=(8, 0)
        )
        row += 1
        tm_box = Text(form, height=6, wrap=WORD)
        tm_box.grid(row=row, column=1, sticky="we", pady=(2, 0))
        tm_box.insert("1.0", moves_text((record.get("moves") or {}).get("tm") or [], "tm"))
        row += 1
        ttk.Label(form, text="Evolution").grid(row=row, column=0, sticky="nw", pady=(8, 0))
        ttk.Label(form, text="One step per line: from | condition | to").grid(
            row=row, column=1, sticky="w", pady=(8, 0)
        )
        row += 1
        evolution_box = Text(form, height=4, wrap=WORD)
        evolution_box.grid(row=row, column=1, sticky="we", pady=(2, 0))
        evolution_box.insert("1.0", evolution_text(record.get("evolution") or []))
        row += 1

        def refresh_units(*_args) -> None:
            height_text = height_label(height_var.get())
            weight_text = weight_label(weight_var.get())
            height_hint.set(height_text if height_text and height_text != height_var.get().strip() else "")
            weight_hint.set(weight_text if weight_text and weight_text != weight_var.get().strip() else "")

        def refresh_total(*_args) -> None:
            total_var.set(
                computed_stat_total({key: fields[key].get() for key in STAT_KEYS}) or "—"
            )

        height_var.trace_add("write", refresh_units)
        weight_var.trace_add("write", refresh_units)
        refresh_units()
        for key in STAT_KEYS:
            fields[key].trace_add("write", refresh_total)
        refresh_total()

        def save() -> None:
            try:
                saved = save_pokedex_record(
                    self.conn,
                    species,
                    {
                        **{key: var.get() for key, var in fields.items()},
                        "description": description_box.get("1.0", END),
                        "moves": {
                            "level_up": parse_moves_text(level_box.get("1.0", END), "level_up"),
                            "tm": parse_moves_text(tm_box.get("1.0", END), "tm"),
                        },
                        "evolution": parse_evolution_text(evolution_box.get("1.0", END)),
                    },
                )
            except ValueError as exc:
                messagebox.showwarning("Could not save Pokédex", str(exc), parent=dialog)
                return
            dialog.destroy()
            self._refresh_pokemon_tab()
            self.pokemon_choice.set(saved)
            self._show_selected_pokemon()
            self._refresh_drafts_tab()
            self.status_var.set(f"Saved Pokédex details for {saved}.")

        form.columnconfigure(1, weight=1)
        buttons = ttk.Frame(dialog, padding=(10, 0, 10, 10))
        buttons.pack(fill=X)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side=RIGHT)
        ttk.Button(buttons, text="Save", command=save).pack(side=RIGHT, padx=(0, 8))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self._theme_window(dialog)
        bind_wheel_tree(dialog)

    def _toggle_pokedex_scan(self) -> None:
        self.pokedex_scan_on = not self.pokedex_scan_on
        self.pokedex_scan_button.configure(text="Stop Pokédex scan" if self.pokedex_scan_on else "Pokédex scan")
        if self.pokedex_scan_on:
            if self.item_scan_on:
                self.item_scan_on = False
                self.item_scan_button.configure(text="Item scan")
            if self.skill_scan_on:
                self.skill_scan_on = False
                if hasattr(self, "skill_scan_button"):
                    self.skill_scan_button.configure(text="Skill scan")
            self._pokedex_scan_last = ""
            self.status_var.set("Pokédex scan on. Open a Pokémon's details, then show Stats & Abilities, Moveset, and Evolution.")
            self._poll_pokedex_scan()
            return
        self.status_var.set("Pokédex scan off.")

    def _poll_pokedex_scan(self) -> None:
        if self._closing or not self.pokedex_scan_on:
            return
        if not self._pokedex_scan_busy:
            self._pokedex_scan_busy = True
            threading.Thread(target=self._run_pokedex_scan, name="pokedex-scan", daemon=True).start()
        self.root.after(1200, self._poll_pokedex_scan)

    def _run_pokedex_scan(self) -> None:
        try:
            found = read_open_pokedex()
        except Exception as exc:  # noqa: BLE001 - keep the scan running
            found = exc
        self.root.after(0, lambda result=found: self._finish_pokedex_scan(result))

    def _finish_pokedex_scan(self, found) -> None:
        self._pokedex_scan_busy = False
        if self._closing or not self.pokedex_scan_on:
            return
        if isinstance(found, Exception):
            self.status_var.set(f"Pokédex scan failed: {found}")
            return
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
        try:
            saved = save_pokedex_scan(self.conn, found)
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        self._pokedex_scan_last = scan_key
        self._refresh_pokemon_tab()
        self.pokemon_choice.set(saved)
        self._show_selected_pokemon()
        tab_label = {"stats": "Stats & Abilities", "moves": "Moveset", "evolution": "Evolution"}.get(tab, tab)
        self.status_var.set(f"Saved Pokédex {tab_label} for {saved}.")

    def _clear_pokemon_detail(self) -> None:
        self.pokemon_stats_var.set("No Pokémon tracker rows yet.")
        self._update_pokemon_show_fixes("")
        self._show_pokemon_pokedex("")
        self.pokemon_routes.configure(state="normal")
        self.pokemon_routes.delete("1.0", END)
        self.pokemon_routes.configure(state="disabled")
        self._update_pokemon_history_buttons(None)
        self._fill_pokemon_sightings(None)
        if hasattr(self, "pokemon_battles"):
            self.pokemon_battles.delete(*self.pokemon_battles.get_children())
        if hasattr(self, "pokemon_items"):
            self.pokemon_items.delete(*self.pokemon_items.get_children())
        self._fill_pokemon_log_entries("")

    def _pokemon_window_open(self, window) -> bool:
        return window is not None and bool(window.winfo_exists())

    def _pokemon_tree_alive(self, tree) -> bool:
        return tree is not None and bool(tree.winfo_exists())

    def _update_pokemon_history_buttons(self, row: dict | None) -> None:
        tracker_count = 0 if row is None else len(row.get("sightings") or [])
        log_count = 0 if row is None else len(pokemon_log_entries(self.conn, row["species"]))
        if hasattr(self, "pokemon_tracker_button"):
            self.pokemon_tracker_button.configure(text=f"Tracker updates ({tracker_count})")
        if hasattr(self, "pokemon_log_button"):
            self.pokemon_log_button.configure(text=f"Log entries ({log_count})")
        if self._pokemon_window_open(getattr(self, "pokemon_tracker_dialog", None)):
            species = "" if row is None else row["species"]
            self.pokemon_tracker_dialog.title(f"Tracker updates: {species}" if species else "Tracker updates")
        if self._pokemon_window_open(getattr(self, "pokemon_log_dialog", None)):
            species = "" if row is None else row["species"]
            self.pokemon_log_dialog.title(f"Log entries: {species}" if species else "Log entries")

    def _fill_pokemon_sightings(self, row: dict | None) -> None:
        if not self._pokemon_tree_alive(getattr(self, "pokemon_sightings", None)) or not self._pokemon_window_open(getattr(self, "pokemon_tracker_dialog", None)):
            return
        self.pokemon_sightings.delete(*self.pokemon_sightings.get_children())
        if row is None:
            return
        for sighting in row["sightings"]:
            self.pokemon_sightings.insert(
                "",
                END,
                iid=str(sighting["id"]),
                values=(
                    sighting["location"],
                    sighting["lifetime"],
                    sighting["chain"],
                    sighting["shinies"],
                    sighting["logged_at"],
                ),
            )

    def _fill_pokemon_log_entries(self, species: str) -> None:
        if hasattr(self, "pokemon_log_hint_var"):
            self.pokemon_log_hint_var.set("")
        if not self._pokemon_tree_alive(getattr(self, "pokemon_log_tree", None)) or not self._pokemon_window_open(getattr(self, "pokemon_log_dialog", None)):
            return
        self.pokemon_log_tree.delete(*self.pokemon_log_tree.get_children())
        entries = pokemon_log_entries(self.conn, species) if species else []
        for entry in entries:
            status = "User" if entry["status"] == "user" else entry["status"]
            self.pokemon_log_tree.insert(
                "",
                END,
                iid=str(entry["event_id"]),
                values=(status, entry["kind"], entry["summary"]),
            )
        if not species:
            self.pokemon_log_hint_var.set("Choose a Pokémon first.")
        elif entries:
            self.pokemon_log_hint_var.set("Select a log entry, then edit it or show it on the Log tab.")
        else:
            self.pokemon_log_hint_var.set("No log row recorded this Pokémon. It was saved from the starter pack.")

    def _open_pokemon_tracker_updates(self) -> None:
        row = self._selected_pokemon_row()
        if row is None:
            self.status_var.set("Choose a Pokémon first.")
            return
        if self._pokemon_window_open(self.pokemon_tracker_dialog):
            self.pokemon_tracker_dialog.lift()
            self.pokemon_tracker_dialog.focus_set()
            self._fill_pokemon_sightings(row)
            return
        dialog = Toplevel(self.root)
        self.pokemon_tracker_dialog = dialog
        self._theme_window(dialog)
        dialog.title(f"Tracker updates: {row['species']}")
        dialog.transient(self.root)
        dialog.geometry("720x420")
        dialog.protocol("WM_DELETE_WINDOW", self._close_pokemon_tracker_updates)
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(body, text="Double-click a tracker update to edit it.").pack(anchor="w")
        table = ttk.Frame(body)
        table.pack(fill=BOTH, expand=True, pady=(8, 0))
        sighting_columns = ("location", "lifetime", "chain", "shinies", "when")
        self.pokemon_sightings = ttk.Treeview(table, columns=sighting_columns, show="headings", height=14)
        for key, label, width in (
            ("location", "Route", 140),
            ("lifetime", "Lifetime", 70),
            ("chain", "Chain", 60),
            ("shinies", "Shinies", 70),
            ("when", "Logged at", 160),
        ):
            self.pokemon_sightings.heading(key, text=label)
            self.pokemon_sightings.column(key, width=width, stretch=key == "location")
        scroll = ttk.Scrollbar(table, orient=VERTICAL, command=self.pokemon_sightings.yview)
        self.pokemon_sightings.configure(yscrollcommand=scroll.set)
        self.pokemon_sightings.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill=Y)
        self.pokemon_sightings.bind("<Double-1>", self._edit_pokemon_sighting)
        buttons = ttk.Frame(body)
        buttons.pack(anchor="w", pady=(8, 0))
        ttk.Button(buttons, text="Edit entry", command=self._edit_pokemon_sighting).pack(side=LEFT)
        ttk.Button(buttons, text="Close", command=self._close_pokemon_tracker_updates).pack(side=LEFT, padx=(6, 0))
        self._theme_window(dialog)
        self._fill_pokemon_sightings(row)

    def _close_pokemon_tracker_updates(self) -> None:
        if self._pokemon_window_open(self.pokemon_tracker_dialog):
            self.pokemon_tracker_dialog.destroy()
        self.pokemon_tracker_dialog = None
        self.pokemon_sightings = None

    def _open_pokemon_log_entries(self) -> None:
        row = self._selected_pokemon_row()
        if row is None:
            self.status_var.set("Choose a Pokémon first.")
            return
        if self._pokemon_window_open(self.pokemon_log_dialog):
            self.pokemon_log_dialog.lift()
            self.pokemon_log_dialog.focus_set()
            self._fill_pokemon_log_entries(row["species"])
            return
        dialog = Toplevel(self.root)
        self.pokemon_log_dialog = dialog
        self._theme_window(dialog)
        dialog.title(f"Log entries: {row['species']}")
        dialog.transient(self.root)
        dialog.geometry("680x420")
        dialog.protocol("WM_DELETE_WINDOW", self._close_pokemon_log_entries)
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        table = ttk.Frame(body)
        table.pack(fill=BOTH, expand=True)
        log_columns = ("status", "kind", "summary")
        self.pokemon_log_tree = ttk.Treeview(table, columns=log_columns, show="headings", height=12, selectmode="browse")
        for key, label, width in (
            ("status", "Status", 80),
            ("kind", "Kind", 70),
            ("summary", "Summary", 280),
        ):
            self.pokemon_log_tree.heading(key, text=label)
            self.pokemon_log_tree.column(key, width=width, stretch=key == "summary")
        scroll = ttk.Scrollbar(table, orient=VERTICAL, command=self.pokemon_log_tree.yview)
        self.pokemon_log_tree.configure(yscrollcommand=scroll.set)
        self.pokemon_log_tree.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill=Y)
        self.pokemon_log_tree.bind("<Double-1>", self._edit_pokemon_log_entry)
        self.pokemon_log_hint_label = ttk.Label(body, textvariable=self.pokemon_log_hint_var, wraplength=640, justify=LEFT)
        self.pokemon_log_hint_label.pack(anchor="w", pady=(8, 0))
        buttons = ttk.Frame(body)
        buttons.pack(anchor="w", pady=(8, 0))
        ttk.Button(buttons, text="Show in log", command=self._show_pokemon_in_log).pack(side=LEFT)
        ttk.Button(buttons, text="Edit entry", command=self._edit_pokemon_log_entry).pack(side=LEFT, padx=(6, 0))
        ttk.Button(buttons, text="Close", command=self._close_pokemon_log_entries).pack(side=LEFT, padx=(6, 0))
        self._theme_window(dialog)
        self._fill_pokemon_log_entries(row["species"])

    def _close_pokemon_log_entries(self) -> None:
        if self._pokemon_window_open(self.pokemon_log_dialog):
            self.pokemon_log_dialog.destroy()
        self.pokemon_log_dialog = None
        self.pokemon_log_tree = None
        self.pokemon_log_hint_label = None

    def _selected_pokemon_log_id(self) -> int | None:
        if self._pokemon_tree_alive(getattr(self, "pokemon_log_tree", None)) and self._pokemon_window_open(getattr(self, "pokemon_log_dialog", None)):
            selected = self.pokemon_log_tree.selection()
            if selected and str(selected[0]).isdigit():
                return int(selected[0])
        for tree, dialog in (
            (getattr(self, "pokemon_sightings", None), getattr(self, "pokemon_tracker_dialog", None)),
            (getattr(self, "pokemon_battles", None), None),
            (getattr(self, "pokemon_items", None), None),
        ):
            if not self._pokemon_tree_alive(tree):
                continue
            if dialog is not None and not self._pokemon_window_open(dialog):
                continue
            if tree is getattr(self, "pokemon_sightings", None) and not self._pokemon_window_open(getattr(self, "pokemon_tracker_dialog", None)):
                continue
            selected = tree.selection()
            if selected and str(selected[0]).isdigit():
                return int(selected[0])
        if self._pokemon_tree_alive(getattr(self, "pokemon_log_tree", None)) and self._pokemon_window_open(getattr(self, "pokemon_log_dialog", None)):
            children = self.pokemon_log_tree.get_children()
            if len(children) == 1 and str(children[0]).isdigit():
                return int(children[0])
        return None

    def _edit_pokemon_tree_row(self, tree) -> None:
        selected = tree.selection()
        if not selected or not str(selected[0]).isdigit():
            self.status_var.set("Choose a log entry first.")
            return
        self._edit_event(int(selected[0]))

    def _edit_pokemon_sighting(self, _event=None) -> None:
        if not self._pokemon_tree_alive(getattr(self, "pokemon_sightings", None)):
            self.status_var.set("Choose a log entry first.")
            return
        self._edit_pokemon_tree_row(self.pokemon_sightings)

    def _edit_pokemon_battle(self, _event=None) -> None:
        self._edit_pokemon_tree_row(self.pokemon_battles)

    def _edit_pokemon_item(self, _event=None) -> None:
        self._edit_pokemon_tree_row(self.pokemon_items)

    def _edit_pokemon_log_entry(self, _event=None) -> None:
        event_id = self._selected_pokemon_log_id()
        if event_id is None:
            self.status_var.set("Choose a log entry first.")
            return
        self._edit_event(event_id)

    def _show_pokemon_in_log(self) -> None:
        row = self._selected_pokemon_row()
        if row is None:
            return
        entries = pokemon_log_entries(self.conn, row["species"])
        if not entries:
            self.status_var.set(f"{row['species']} has no log row. It was saved from the starter pack.")
            return
        self.status_filter.set("all")
        set_setting(self.conn, "status_filter", "all")
        self.view_filter.set("all")
        self.search_var.set(row["species"])
        self.notebook.select(0)
        self.refresh()
        ids = [str(entry["event_id"]) for entry in entries if self.tree.exists(str(entry["event_id"]))]
        selected = self._selected_pokemon_log_id()
        if selected is not None and str(selected) in ids:
            ids = [str(selected), *[event_id for event_id in ids if event_id != str(selected)]]
        if ids:
            self.tree.selection_set(ids)
            self.tree.focus(ids[0])
            self.tree.see(ids[0])
            self._fill_from_selection()
        self.status_var.set(
            f"Showing {len(ids)} log row" + ("s" if len(ids) != 1 else "") + f" for {row['species']}."
        )

    def _items_notes_dirty(self) -> bool:
        row = self._selected_item_row()
        if row is None or not hasattr(self, "item_description"):
            return False
        record = item_record(self.conn, row["item"])
        typed = self.item_description.get("1.0", END).strip()
        wiki = self.item_wiki_var.get().strip()
        if wiki == MATCH_NAME_CHOICE:
            wiki = self._matched_item_wiki_title(row["item"])
        saved_wiki = (record["wiki_page"] or row["wiki_page"] or "").strip()
        category = self.item_category_var.get().strip()
        value = self.item_value_var.get().strip()
        saved_value = "" if record["sell_value"] is None else str(record["sell_value"])
        typed_name = self.item_name_var.get().strip()
        return (
            typed != (record["description"] or "").strip()
            or wiki != saved_wiki
            or category != (record["category"] or "").strip()
            or value != saved_value
            or (typed_name and typed_name != row["item"])
        )

    def _refresh_items_tab_if_idle(self) -> None:
        if not hasattr(self, "notebook"):
            return
        if self.notebook.tab(self.notebook.select(), "text") != "Items":
            return
        if self._items_notes_dirty():
            row = self._selected_item_row()
            if row is not None:
                record = item_record(self.conn, row["item"])
                self._show_item_thumbnail(record["thumbnail"])
            return
        self._refresh_items_tab()

    def _refresh_new_items(self) -> None:
        if self._closing:
            return
        if (
            hasattr(self, "notebook")
            and self.notebook.tab(self.notebook.select(), "text") == "Items"
            and self.item_category_filter.get() == "New"
        ):
            self._refresh_items_tab_if_idle()
        self.root.after(60000, self._refresh_new_items)

    def _refresh_items_tab(self, rebuild: bool = True) -> None:
        if not hasattr(self, "item_tree") or not hasattr(self, "item_category_box"):
            return
        if rebuild or not self._item_catalog:
            self._item_catalog = confirmed_item_catalog(self.conn, self.index)
            self._apply_error_checks("item", self._item_catalog, "item")
        shown_items = [row for row in self._item_catalog if visible_item(self.conn, row["item"])]
        category_names = self._item_category_names(shown_items)
        self.item_category_box.configure(values=category_names)
        if self.item_category_filter.get() not in category_names:
            self.item_category_filter.set("All categories")
        chosen_category = self.item_category_filter.get()
        missing_only = self.item_missing_only.get() == "1"
        review_only = self.item_review_only.get() == "1"
        wiki_diff_only = self.item_wiki_diff_only.get() == "1"
        needle = self.item_search.get().strip().casefold()
        visible = [
            row
            for row in shown_items
            if (not missing_only or not row["has_thumbnail"] or not row["has_description"])
            and (not review_only or row.get("needs_review"))
            and (not wiki_diff_only or row.get("wiki_status") in {"differs", "missing"})
            and self._item_matches_category(row, chosen_category)
            and self._item_matches_search(row, needle)
        ]
        visible.sort(key=self._item_sort_key, reverse=self._item_sort_reverse)
        total = len(shown_items)
        shown = len(visible)
        if shown == total:
            self.item_seen_var.set(f"{total} item" + ("s" if total != 1 else "") + " seen")
        else:
            self.item_seen_var.set(f"{shown} shown · {total} items seen")
        self._update_item_headings()
        names = [row["item"] for row in visible]
        self.item_box.configure(values=names)
        self.item_tree.delete(*self.item_tree.get_children())
        for row in visible:
            self.item_tree.insert(
                "",
                END,
                iid=row["item"],
                values=(
                    row["item"],
                    row["category"],
                    "" if row["sell_value"] is None else row["sell_value"],
                    row.get("buy_cost") or "",
                    shops_summary(row.get("shops") or []),
                    row["harvest_count"],
                    row["average_xp"],
                    "yes" if row["has_thumbnail"] else "no",
                    "yes" if row["has_description"] else "no",
                    "yes" if row.get("needs_review") else "no",
                    row["wiki_page"],
                    row.get("wiki_status") or "unchecked",
                ),
            )
        chosen = self.item_choice.get()
        if chosen not in names:
            chosen = names[0] if names else ""
            self.item_choice.set(chosen)
        if chosen:
            self._show_selected_item()
        else:
            self._clear_item_detail()

    def _on_tab_changed(self, _event=None) -> None:
        tab = self.notebook.tab(self.notebook.select(), "text")
        if tab == "Items":
            self._refresh_items_tab()
        elif tab == "Skills":
            self._refresh_skills_tab()
        elif tab == "Pokémon":
            self._refresh_pokemon_tab()
        elif tab == "Move Sets":
            self._refresh_moves_tab()
        elif tab == "Drafts":
            self._refresh_drafts_tab()

    def _pick_item_from_list(self, _event=None) -> None:
        if self._item_syncing:
            return
        selected = self.item_tree.selection()
        if not selected or selected[0] == self.item_choice.get():
            return
        self.item_choice.set(selected[0])
        self._show_selected_item()

    def _selected_item_row(self) -> dict | None:
        name = self.item_choice.get()
        for row in self._item_catalog:
            if row["item"] == name:
                return row
        return None

    def _show_selected_item(self) -> None:
        row = self._selected_item_row()
        if row is None:
            self._clear_item_detail()
            return
        if self.item_tree.exists(row["item"]) and self.item_tree.selection() != (row["item"],):
            self._item_syncing = True
            self.item_tree.selection_set(row["item"])
            self.item_tree.see(row["item"])
            self._item_syncing = False
        record = item_record(self.conn, row["item"])
        wiki_page = record["wiki_page"] or row["wiki_page"]
        self.item_name_var.set(row["item"])
        self.item_wiki_var.set(wiki_page)
        self.item_wiki_box.configure(values=self._item_wiki_choices())
        self._update_item_hint()
        self.item_category_var.set(record["category"])
        self.item_value_var.set("" if record["sell_value"] is None else str(record["sell_value"]))
        self.item_description.delete("1.0", END)
        self.item_description.insert("1.0", record["description"])
        self._show_item_review(row)
        self._show_item_thumbnail(record["thumbnail"])
        self.item_media_license_var.set(
            media_license_label(record.get("media_license") or "", row["item"], copyright_item_names())
        )
        shops = shops_text(record["shops"]) or "No store scan saved yet."
        self.item_shops.configure(state="normal")
        self.item_shops.delete("1.0", END)
        self.item_shops.insert("1.0", shops)
        self.item_shops.configure(state="disabled")
        locations = row["locations"] or ["No harvest location logged yet."]
        self.item_locations.configure(state="normal")
        self.item_locations.delete("1.0", END)
        self.item_locations.insert("1.0", "\n".join(locations))
        self.item_locations.configure(state="disabled")
        unlocks = item_skill_unlock_text(self.conn, row["item"]) or "No skill unlock saved yet."
        self.item_skills.configure(state="normal")
        self.item_skills.delete("1.0", END)
        self.item_skills.insert("1.0", unlocks)
        self.item_skills.configure(state="disabled")
        self.item_harvests.delete(*self.item_harvests.get_children())
        for index, harvest in enumerate(row["harvests"]):
            event_id = harvest.get("event_id")
            self.item_harvests.insert(
                "",
                END,
                iid=f"{event_id}:{index}" if event_id is not None else None,
                values=(
                    "" if harvest["xp"] is None else harvest["xp"],
                    "" if harvest["quantity"] is None else harvest["quantity"],
                    harvest["location"],
                    harvest["harvested_at"],
                ),
            )
        self._fill_item_log_entries(row["item"])
        average = row["average_xp"] if row["average_xp"] != "" else "n/a"
        hourly = row.get("average_xp_hour")
        hourly_text = hourly if hourly != "" and hourly is not None else "n/a"
        self.item_stats_var.set(
            f"{row['harvest_count']} harvests  ·  total XP {row['total_xp']}  ·  average XP {average}  ·  skill {row['skill']}  ·  Average Xp/Hr: {hourly_text}"
        )

    def _clear_item_detail(self) -> None:
        self.item_stats_var.set("No confirmed item harvests yet.")
        self.item_hint_var.set("")
        self.item_wiki_var.set("")
        self.item_category_var.set("")
        self.item_value_var.set("")
        self.item_description.delete("1.0", END)
        self.item_review_var.set("")
        self._update_item_show_fixes("")
        self._show_item_thumbnail("")
        if hasattr(self, "item_media_license_var"):
            self.item_media_license_var.set("")
        self.item_shops.configure(state="normal")
        self.item_shops.delete("1.0", END)
        self.item_shops.configure(state="disabled")
        self.item_locations.configure(state="normal")
        self.item_locations.delete("1.0", END)
        self.item_locations.configure(state="disabled")
        if hasattr(self, "item_skills"):
            self.item_skills.configure(state="normal")
            self.item_skills.delete("1.0", END)
            self.item_skills.configure(state="disabled")
        self.item_harvests.delete(*self.item_harvests.get_children())
        self.item_name_var.set("")
        if hasattr(self, "item_log_tree"):
            self.item_log_tree.delete(*self.item_log_tree.get_children())
        if hasattr(self, "item_log_hint_var"):
            self.item_log_hint_var.set("")

    def _fill_item_log_entries(self, item: str) -> None:
        self.item_log_tree.delete(*self.item_log_tree.get_children())
        entries = item_log_entries(self.conn, item)
        for entry in entries:
            status = "User" if entry["status"] == "user" else entry["status"]
            self.item_log_tree.insert(
                "",
                END,
                iid=str(entry["event_id"]),
                values=(status, entry["kind"], entry["summary"]),
            )
        if entries:
            self.item_log_hint_var.set("Select a log entry, then edit it or show it on the Log tab.")
        else:
            self.item_log_hint_var.set("No log row recorded this item. It was saved from an item scan. Rename it here if the scan cut off the name.")

    def _selected_item_log_id(self) -> int | None:
        selected = self.item_log_tree.selection()
        if selected:
            return int(selected[0])
        children = self.item_log_tree.get_children()
        if len(children) == 1:
            return int(children[0])
        return None

    def _edit_item_harvest(self, _event=None) -> None:
        selected = self.item_harvests.selection()
        if not selected:
            return
        event_id = selected[0].split(":", 1)[0]
        if event_id.isdigit():
            self._edit_event(int(event_id))

    def _edit_item_log_entry(self, _event=None) -> None:
        event_id = self._selected_item_log_id()
        if event_id is None:
            self.status_var.set("Choose a log entry first.")
            return
        self._edit_event(event_id)

    def _show_item_in_log(self) -> None:
        row = self._selected_item_row()
        if row is None:
            return
        entries = item_log_entries(self.conn, row["item"])
        if not entries:
            self.status_var.set(f"{row['item']} has no log row. It was saved from an item scan.")
            return
        self.status_filter.set("all")
        set_setting(self.conn, "status_filter", "all")
        self.view_filter.set("all")
        self.search_var.set(row["item"])
        self.notebook.select(0)
        self.refresh()
        ids = [str(entry["event_id"]) for entry in entries if self.tree.exists(str(entry["event_id"]))]
        if ids:
            self.tree.selection_set(ids)
            self.tree.focus(ids[0])
            self.tree.see(ids[0])
            self._fill_from_selection()
        self.status_var.set(
            f"Showing {len(ids)} log row" + ("s" if len(ids) != 1 else "") + f" for {row['item']}."
        )

    def _rename_selected_item(self) -> None:
        row = self._selected_item_row()
        if row is None:
            return
        new_name = " ".join(self.item_name_var.get().split())
        if not new_name:
            self.status_var.set("Enter the item name.")
            return
        if new_name == row["item"]:
            self.status_var.set(f"{row['item']} is already saved under that name.")
            return
        existing = ""
        for saved in self._item_catalog:
            if saved["item"].casefold() == new_name.casefold() and saved["item"] != row["item"]:
                existing = saved["item"]
                break
        if existing and not messagebox.askyesno(
            "Merge items",
            f"{existing} is already on the Items tab. Merge {row['item']} into {existing}?",
            parent=self.root,
        ):
            return
        try:
            saved_name = rename_item(self.conn, self.db_path, row["item"], existing or new_name)
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        self.item_choice.set(saved_name)
        self._refresh_sheet()
        self.refresh()
        self._refresh_items_tab()
        self._refresh_skills_tab()
        self._refresh_pokemon_tab()
        self.status_var.set(f"Renamed {row['item']} to {saved_name}.")

    def _delete_selected_item(self) -> None:
        row = self._selected_item_row()
        if row is None:
            return
        entries = item_log_entries(self.conn, row["item"])
        if entries:
            count = len(entries)
            noun = "entry" if count == 1 else "entries"
            prompt = (
                f"Are you sure you want to delete {row['item']}?\n\n"
                f"This also deletes {count} connected log {noun}."
            )
        else:
            prompt = f"Are you sure you want to delete {row['item']}?"
        if not messagebox.askyesno("Delete item", prompt, parent=self.root):
            return
        try:
            removed = delete_item(self.conn, self.db_path, row["item"])
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        drop_unreferenced_pictures(self.conn, self.db_path.parent / "screenshots")
        self.item_choice.set("")
        self._refresh_sheet()
        self.refresh()
        self._refresh_items_tab()
        self._refresh_pokemon_tab()
        if removed:
            self.status_var.set(
                f"Deleted {row['item']} and {removed} connected log "
                + ("entry." if removed == 1 else "entries.")
            )
        else:
            self.status_var.set(f"Deleted {row['item']}.")

    def _item_menu(self, event) -> None:
        row_id = self.item_tree.identify_row(event.y)
        if not row_id:
            return
        self.item_tree.selection_set(row_id)
        self.item_tree.focus(row_id)
        self.item_choice.set(row_id)
        self._show_selected_item()
        menu = Menu(self.root, tearoff=0)
        self._theme_menu(menu)
        menu.add_command(label="Add seller", command=self._add_item_seller)
        menu.add_command(label="Show in log", command=self._show_item_in_log)
        menu.add_command(label="Preview wiki page", command=self._preview_selected_item)
        menu.add_command(label="Check for errors", command=self._show_item_move_fixes)
        menu.add_command(label="Check Wiki", command=self._check_selected_item_wiki)
        if not player_mode(self.conn):
            menu.add_command(label="Publish to wiki", command=self._publish_selected_item)
        menu.add_command(label="Delete", command=self._delete_selected_item)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _pokemon_menu(self, event) -> None:
        row_id = self.pokemon_tree.identify_row(event.y)
        if not row_id:
            return
        self.pokemon_tree.selection_set(row_id)
        self.pokemon_tree.focus(row_id)
        self.pokemon_choice.set(row_id)
        self._show_selected_pokemon()
        menu = Menu(self.root, tearoff=0)
        self._theme_menu(menu)
        menu.add_command(label="Show in Log", command=self._show_pokemon_in_log)
        menu.add_command(label="Edit Pokédex", command=self._edit_pokedex_entry)
        menu.add_command(label="Check for errors", command=self._show_pokemon_move_fixes)
        menu.add_command(label="Check Wiki", command=self._check_selected_pokemon_wiki)
        if not player_mode(self.conn):
            menu.add_command(label="Publish to wiki", command=self._publish_selected_pokemon)
        menu.add_command(label="Delete", command=self._delete_selected_pokemon)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _check_selected_item_wiki(self) -> None:
        row = self._selected_item_row()
        if row is None:
            self.status_var.set("Choose an item first.")
            return
        self._check_wiki_title(row["item"])

    def _check_selected_pokemon_wiki(self) -> None:
        row = self._selected_pokemon_row()
        if row is None:
            self.status_var.set("Choose a Pokémon first.")
            return
        self._check_wiki_title(row["species"])

    def _check_wiki_title(self, title: str) -> None:
        self.status_var.set(f"Checking the wiki page for {title}...")
        self.root.update_idletasks()
        try:
            refresh_item_snapshots(self.conn, [title])
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Check Wiki", str(exc), parent=self.root)
            return
        self._refresh_items_tab()
        self._refresh_pokemon_tab()
        self._refresh_moves_tab()
        self._refresh_drafts_tab()
        snapshot = cached_item(self.conn, title)
        if snapshot is None:
            self.status_var.set(f"Wiki check for {title} did not save a result.")
        elif snapshot.get("missing"):
            self.status_var.set(f"{title} is not on the wiki yet.")
        else:
            self.status_var.set(f"Checked the wiki page for {title}.")

    def _publish_selected_item(self) -> None:
        row = self._selected_item_row()
        if row is None:
            self.status_var.set("Choose an item first.")
            return
        self._publish_one_page("item", row["item"])

    def _publish_selected_pokemon(self) -> None:
        row = self._selected_pokemon_row()
        if row is None:
            self.status_var.set("Choose a Pokémon first.")
            return
        self._publish_one_page("pokemon", row["species"])

    def _publish_one_page(self, kind: str, name: str) -> None:
        if player_mode(self.conn):
            self.status_var.set("Editor mode keeps wiki publishing.")
            return
        if self._publish_busy:
            return
        username = saved_username()
        if not username:
            if not self.wiki_login():
                return
            username = saved_username()
        if not username:
            return
        try:
            plan = plan_publish(self.conn, self.index)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Publish to wiki", str(exc), parent=self.root)
            return
        chosen = {
            "creates": [],
            "updates": [],
            "shop_creates": [],
            "shop_updates": [],
            "location_updates": [],
            "pokemon_updates": [],
            "skill_creates": [],
            "skill_updates": [],
            "skills_updates": [],
            "move_creates": [],
            "move_updates": [],
            "skips": plan.get("skips") or [],
        }
        if kind == "item":
            if name in (plan.get("creates") or []):
                chosen["creates"] = [name]
            elif name in (plan.get("updates") or []):
                chosen["updates"] = [name]
        elif kind == "move":
            if name in (plan.get("move_creates") or []):
                chosen["move_creates"] = [name]
            elif name in (plan.get("move_updates") or []):
                chosen["move_updates"] = [name]
        elif name in (plan.get("pokemon_updates") or []):
            chosen["pokemon_updates"] = [name]
        if publish_total(chosen) == 0:
            reason = ""
            for skip in plan.get("skips") or []:
                if str(skip.get("item") or "").casefold() == name.casefold():
                    reason = str(skip.get("reason") or "")
                    break
            detail = f"{name} is not ready to publish."
            if reason:
                detail += f"\n\n{reason}"
            messagebox.showinfo("Publish to wiki", detail, parent=self.root)
            return
        spoiler = False
        spoiler_map = plan.get("spoilers") or {}
        for names in spoiler_map.values():
            if any(str(item).casefold() == name.casefold() for item in names):
                spoiler = True
                break
        prompt = f"Publish {name} to the wiki as {username}?"
        if spoiler and hold_back_spoilers(self.conn):
            prompt = (
                f"{name} is still tagged as a spoiler because it has not been encountered in game.\n\n"
                f"Publish {name} to the wiki as {username} anyway?"
            )
        if not messagebox.askyesno(
            "Publish to wiki",
            prompt,
            parent=self.root,
        ):
            return
        self._publish_busy = True
        self.publish_button.configure(state="disabled")
        total = publish_total(chosen)
        self._show_publish_progress(0, total)
        threading.Thread(target=self._publish_wiki_worker, args=(chosen,), daemon=True).start()

    def _delete_selected_pokemon(self) -> None:
        row = self._selected_pokemon_row()
        if row is None:
            return
        entries = pokemon_log_entries(self.conn, row["species"])
        if entries:
            count = len(entries)
            noun = "entry" if count == 1 else "entries"
            prompt = (
                f"Are you sure you want to delete {row['species']}?\n\n"
                f"This also deletes {count} connected log {noun} that only belong to that Pokémon."
            )
        else:
            prompt = f"Are you sure you want to delete {row['species']}?"
        if not messagebox.askyesno("Delete Pokémon", prompt, parent=self.root):
            return
        try:
            removed = delete_pokemon(self.conn, row["species"])
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        drop_unreferenced_pictures(self.conn, self.db_path.parent / "screenshots")
        self.pokemon_choice.set("")
        self._refresh_sheet()
        self.refresh()
        self._refresh_items_tab()
        self._refresh_pokemon_tab()
        if removed:
            self.status_var.set(
                f"Deleted {row['species']} and {removed} connected log "
                + ("entry." if removed == 1 else "entries.")
            )
        else:
            self.status_var.set(f"Deleted {row['species']}.")

    def _show_skill_thumbnail(self, path: str) -> None:
        self._skill_thumb_photo = None
        if path and Path(path).is_file():
            with Image.open(path) as image:
                preview = image.convert("RGBA")
                preview.thumbnail((96, 96))
                self._skill_thumb_photo = ImageTk.PhotoImage(preview)
            self.skill_thumb_label.configure(image=self._skill_thumb_photo, text="")
            return
        self.skill_thumb_label.configure(image="", text="No thumbnail")

    def _show_item_thumbnail(self, path: str) -> None:
        self._thumb_photo = None
        if path and Path(path).is_file():
            with Image.open(path) as image:
                preview = image.convert("RGBA")
                preview.thumbnail((96, 96))
                self._thumb_photo = ImageTk.PhotoImage(preview)
            self.thumb_label.configure(image=self._thumb_photo, text="")
            return
        self.thumb_label.configure(image="", text="No thumbnail")

    def _set_item_picture(self) -> None:
        row = self._selected_item_row()
        if row is None:
            return
        chosen = filedialog.askopenfilename(
            parent=self.root,
            title="Choose an item thumbnail",
            filetypes=(("Images", "*.png;*.gif;*.jpg;*.jpeg;*.webp"), ("All files", "*.*")),
        )
        if not chosen:
            return
        try:
            dest = save_thumbnail(self.db_path, row["item"], Path(chosen))
        except OSError as exc:
            messagebox.showerror("Item thumbnail", str(exc), parent=self.root)
            return
        record = item_record(self.conn, row["item"])
        save_item_record(
            self.conn,
            row["item"],
            description=self.item_description.get("1.0", END),
            thumbnail=str(dest),
            wiki_page=self._resolved_item_wiki_page(row["item"]),
            thumbnail_source="user",
            thumbnail_rank=3,
            media_license=resolve_media_license(
                self.item_media_license_var.get(),
                row["item"],
                copyright_item_names(),
            ),
        )
        fill_base_thumbnails_from_quality(self.conn, self.db_path)
        self._refresh_items_tab()
        self.status_var.set(f"Saved thumbnail for {row['item']}.")

    def _clear_item_picture(self) -> None:
        row = self._selected_item_row()
        if row is None:
            return
        record = item_record(self.conn, row["item"])
        thumb = record["thumbnail"]
        save_item_record(
            self.conn,
            row["item"],
            description=self.item_description.get("1.0", END),
            thumbnail="",
            wiki_page=self._resolved_item_wiki_page(row["item"]),
            thumbnail_source="user",
            thumbnail_rank=3,
        )
        if thumb and is_item_thumbnail(Path(thumb), self.db_path):
            Path(thumb).unlink(missing_ok=True)
        self._refresh_items_tab()

    def _add_item_seller(self) -> None:
        row = self._selected_item_row()
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Add seller")
        dialog.transient(self.root)
        dialog.grab_set()
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill=BOTH, expand=True)
        item_var = StringVar(value=row["item"] if row else "")
        seller_var = StringVar()
        cost_var = StringVar()
        service_var = BooleanVar(value=False)
        note_var = StringVar(value="Use this for an NPC seller that has no shop window.")
        ttk.Label(body, text="Item").grid(row=0, column=0, sticky="w")
        ttk.Entry(body, textvariable=item_var, width=32).grid(row=0, column=1, sticky="we", padx=(8, 0))
        ttk.Label(body, text="Seller").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(body, textvariable=seller_var, width=32).grid(row=1, column=1, sticky="we", padx=(8, 0), pady=(8, 0))
        ttk.Label(body, text="Buy cost").grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(body, textvariable=cost_var, width=32).grid(row=2, column=1, sticky="we", padx=(8, 0), pady=(8, 0))
        ttk.Checkbutton(
            body,
            text="Not an inventory item",
            variable=service_var,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(body, textvariable=note_var, wraplength=360).grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))
        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12, 0))

        def cancel() -> None:
            dialog.destroy()

        def accept() -> None:
            try:
                cost = parse_buy_cost(cost_var.get())
                seller = resolve_store_name(self.conn, seller_var.get())
                is_service = bool(service_var.get())
                if is_service:
                    saved = add_shop_service(
                        self.conn,
                        item_var.get(),
                        seller_var.get(),
                        cost,
                        f"{item_var.get().strip()} is a purchase unlock, not an inventory item.",
                    )
                else:
                    saved = add_item_shop(self.conn, item_var.get(), seller_var.get(), cost)
            except ValueError as exc:
                note_var.set(str(exc))
                return
            dialog.destroy()
            if not is_service:
                self.item_choice.set(saved)
                self._refresh_items_tab()
            self._refresh_drafts_tab()
            if is_service:
                self.status_var.set(f"Saved {saved} as a {seller} unlock.")
            else:
                self.status_var.set(f"Saved {saved} as sold by {seller}.")

        ttk.Button(buttons, text="Cancel", command=cancel).pack(side=RIGHT)
        ttk.Button(buttons, text="Save", command=accept).pack(side=RIGHT, padx=(0, 8))
        dialog.bind("<Return>", lambda _event: accept())
        dialog.bind("<Escape>", lambda _event: cancel())
        dialog.wait_window()

    def _remove_item_seller(self) -> None:
        row = self._selected_item_row()
        if row is None:
            return
        shops = parse_shops(row.get("shops") or item_record(self.conn, row["item"])["shops"])
        if not shops:
            self.status_var.set(f"{row['item']} has no seller saved.")
            return
        seller = shops[0]["store"]
        if len(shops) > 1:
            dialog = Toplevel(self.root)
            self._theme_window(dialog)
            dialog.title("Remove seller")
            dialog.transient(self.root)
            dialog.grab_set()
            body = ttk.Frame(dialog, padding=12)
            body.pack(fill=BOTH, expand=True)
            choice = StringVar(value=seller)
            ttk.Label(body, text=f"Remove a seller from {row['item']}").pack(anchor="w")
            box = ttk.Combobox(body, textvariable=choice, values=[entry["store"] for entry in shops], state="readonly", width=32)
            box.pack(fill=X, pady=(8, 0))
            picked = {"store": ""}

            def cancel() -> None:
                dialog.destroy()

            def accept() -> None:
                picked["store"] = choice.get()
                dialog.destroy()

            buttons = ttk.Frame(body)
            buttons.pack(anchor="e", pady=(12, 0))
            ttk.Button(buttons, text="Cancel", command=cancel).pack(side=RIGHT)
            ttk.Button(buttons, text="Remove", command=accept).pack(side=RIGHT, padx=(0, 8))
            dialog.wait_window()
            seller = picked["store"]
            if not seller:
                return
        elif not messagebox.askyesno("Remove seller", f"Remove {seller} from {row['item']}?", parent=self.root):
            return
        try:
            remove_item_shop(self.conn, row["item"], seller)
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        self._refresh_items_tab()
        self._refresh_drafts_tab()
        self.status_var.set(f"Removed {seller} from {row['item']}.")

    def _save_item_notes(self) -> None:
        row = self._selected_item_row()
        if row is None:
            return
        record = item_record(self.conn, row["item"])
        value_text = self.item_value_var.get().strip().replace(",", "")
        if value_text and not value_text.isdigit():
            self.status_var.set("Value needs to be a whole number.")
            return
        save_item_record(
            self.conn,
            row["item"],
            description=self.item_description.get("1.0", END),
            thumbnail=record["thumbnail"],
            wiki_page=self._resolved_item_wiki_page(row["item"]),
            category=self.item_category_var.get(),
            sell_value=int(value_text) if value_text else None,
            clear_value=not value_text,
            media_license=resolve_media_license(
                self.item_media_license_var.get(),
                row["item"],
                copyright_item_names(),
            ),
        )
        self._update_item_hint()
        self._refresh_items_tab()
        self._refresh_drafts_tab()
        self.status_var.set(f"Saved notes for {row['item']}.")

    def _save_item_media_license(self) -> None:
        row = self._selected_item_row()
        if row is None:
            return
        label = self.item_media_license_var.get().strip()
        license_key = MEDIA_LICENSE_BY_LABEL.get(label)
        if not license_key:
            self.status_var.set("Choose a wiki media license for this item picture.")
            return
        record = item_record(self.conn, row["item"])
        save_item_record(
            self.conn,
            row["item"],
            description=record["description"],
            thumbnail=record["thumbnail"],
            wiki_page=record["wiki_page"],
            thumbnail_source=record["thumbnail_source"],
            thumbnail_rank=record["thumbnail_rank"],
            category=record["category"],
            sell_value=record["sell_value"],
            clear_value=record["sell_value"] is None,
            shops=record["shops"],
            media_license=license_key,
        )
        self.status_var.set(f"Saved {label} as the media license for {row['item']}.")

    def _item_wiki_choices(self, typed: str = "") -> list[str]:
        titles = [title for title, _categories in self.pages]
        needle = typed.strip().casefold()
        if needle and needle != MATCH_NAME_CHOICE.casefold():
            titles = [title for title in titles if needle in title.casefold()]
        return [MATCH_NAME_CHOICE, *titles]

    def _matched_item_wiki_title(self, item: str) -> str:
        return canonical_title(item, self.index) if self.index else item.strip()

    def _resolved_item_wiki_page(self, item: str) -> str:
        title = self.item_wiki_var.get().strip()
        if title == MATCH_NAME_CHOICE:
            title = self._matched_item_wiki_title(item)
            self.item_wiki_var.set(title)
        return title

    def _on_item_wiki_key(self, _event=None) -> None:
        self.item_wiki_box.configure(values=self._item_wiki_choices(self.item_wiki_var.get()))
        self._update_item_hint()

    def _on_item_wiki_selected(self, _event=None) -> None:
        row = self._selected_item_row()
        if row is None:
            return
        if self.item_wiki_var.get().strip() == MATCH_NAME_CHOICE:
            matched = self._matched_item_wiki_title(row["item"])
            self.item_wiki_var.set(matched)
            if self.index and row["item"].casefold() in self.index:
                self.status_var.set(f"Matched {row['item']} to the wiki page {matched}.")
            else:
                self.status_var.set(f"No wiki page named {row['item']} yet.")
        self._save_item_notes()

    def _update_item_hint(self) -> None:
        title = self.item_wiki_var.get().strip()
        row = self._selected_item_row()
        if title == MATCH_NAME_CHOICE and row is not None:
            title = self._matched_item_wiki_title(row["item"])
        if not title:
            self.item_hint_var.set("")
            return
        if not self.index:
            self.item_hint_var.set("Wiki page list is not loaded yet.")
            return
        if title.casefold() in self.index:
            self.item_hint_var.set("This page exists on the wiki.")
        else:
            self.item_hint_var.set("No wiki page with this title yet.")

    def _open_data_folder(self) -> None:
        folder = self.db_path.parent
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "screenshots").mkdir(exist_ok=True)
        os.startfile(folder)

    def _open_readme(self) -> None:
        path = readme_path()
        if path is None:
            messagebox.showinfo("Open readme", "README.txt was not found.", parent=self.root)
            return
        os.startfile(path)

    def restart_tool(self) -> None:
        command, cwd = _restart_command()
        starter = Path(command[0])
        if not starter.is_file():
            messagebox.showerror("Restart tool", f"Could not find {starter}.", parent=self.root)
            return
        if len(command) > 1 and command[1].endswith(".py") and not Path(command[1]).is_file():
            messagebox.showerror("Restart tool", f"Could not find {command[1]}.", parent=self.root)
            return
        self.close()
        try:
            _launch_restart(command, cwd)
        except OSError:
            return

    def selected_ids(self) -> list[int]:
        return [int(item) for item in self.tree.selection()]

    def _label_location_button(self) -> None:
        self.location_button.configure(text="Show locations" if self.hide_locations else "Hide locations")

    def _toggle_locations(self) -> None:
        self.hide_locations = not self.hide_locations
        set_setting(self.conn, "hide_locations", "1" if self.hide_locations else "0")
        self._label_location_button()
        self.refresh()

    def _label_session_button(self) -> None:
        self.session_button.configure(text="Show sessions" if self.hide_sessions else "Hide sessions")

    def _toggle_sessions(self) -> None:
        self.hide_sessions = not self.hide_sessions
        set_setting(self.conn, "hide_sessions", "1" if self.hide_sessions else "0")
        self._label_session_button()
        self.refresh()

    def _clean_up_battles(self) -> None:
        if self._closing:
            return
        self.battle_cleanup_button.configure(state="disabled")
        self.status_var.set("Cleaning up battles...")
        self.root.update_idletasks()
        try:
            refresh_battles(self.conn)
            reject_settlement_pokemon_rows(self.conn)
            self.refresh()
            self._refresh_items_tab()
            self._refresh_pokemon_tab()
            if hasattr(self, "draft_tree"):
                self._refresh_drafts_tab()
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Clean up battles", str(exc))
            return
        finally:
            if not self._closing:
                self.battle_cleanup_button.configure(state="normal")
        self.status_var.set("Battle cleanup finished.")

    def _filter_choices(self) -> tuple[str, ...]:
        kinds = [
            row["kind"]
            for row in self.conn.execute("SELECT DISTINCT kind FROM events ORDER BY kind")
        ]
        skills = [
            row["subject"]
            for row in self.conn.execute(
                """
                SELECT DISTINCT subject FROM events
                WHERE kind = 'xp' AND subject NOT LIKE '%.png'
                ORDER BY subject
                """
            )
        ]
        return ("all", *kinds, *skills)

    def refresh(self) -> None:
        choices = self._filter_choices()
        self.view_box.configure(values=choices)
        if self.view_filter.get() not in choices:
            self.view_filter.set("all")
        chosen = self.status_filter.get()
        view = self.view_filter.get()
        needle = self.search_var.get().strip().casefold()
        rows = list_events(self.conn, None if chosen == "all" else chosen)
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            if self.hide_locations and row["kind"] == "location" and view != "location":
                continue
            if self.hide_sessions and row["kind"] == "session" and view != "session":
                continue
            if view != "all" and row["kind"] != view and not (row["kind"] == "xp" and row["subject"] == view):
                continue
            if needle and needle not in " ".join(
                (row["status"], row["kind"], row["subject"], row["summary"])
            ).casefold():
                continue
            on_wiki = "yes" if row["subject"].casefold() in self.index else "no"
            self.tree.insert(
                "",
                END,
                iid=str(row["id"]),
                values=(
                    "User" if row["status"] == "user" else row["status"],
                    row["patch"],
                    row["kind"],
                    row["subject"],
                    on_wiki,
                    row["summary"],
                ),
            )
        tally = counts(self.conn)
        client_note = "" if self.client.is_dir() else "  ·  game client folder not found"
        self.status_var.set(
            f"{tally.get('events', 0)} stored facts  ·  client {self.client}  ·  db {self.db_path}{client_note}"
        )

    def rescan(self) -> None:
        try:
            added = scan_logs(self.conn, self.client, from_start=True)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Rescan failed", str(exc))
            return
        backfill_tracker_locations(self.conn)
        drop_johto_tracker_rows(self.conn)
        refresh_battles(self.conn)
        reject_settlement_pokemon_rows(self.conn)
        self.refresh()
        self._refresh_items_tab()
        self._refresh_pokemon_tab()
        self.status_var.set(f"Rescan stored {added} new or updated facts.")

    def import_pokedex_pack(self) -> None:
        from grabber.pokedex_pack import import_pokedex_pack

        if not messagebox.askyesno(
            "Import Pokédex",
            "Import stats, moves, and evolutions?\n\n"
            "This fills species #001 through #649. Saved Pokédex descriptions are kept.",
        ):
            return
        try:
            result = import_pokedex_pack(self.conn)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Import Pokédex failed", str(exc))
            return
        self._refresh_pokemon_tab()
        self.status_var.set(
            f"Imported Pokédex data for {result['saved']} species."
        )

    def import_item_pack(self) -> None:
        from grabber.item_pack import import_item_pack

        if not messagebox.askyesno(
            "Import items",
            "Import legitimate items and sprites?\n\n"
            "Empty shell records and duplicate leftovers are left out. Saved shop prices are kept.",
        ):
            return
        try:
            result = import_item_pack(self.conn)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Import items failed", str(exc))
            return
        self._refresh_items_tab()
        self.status_var.set(
            f"Imported {result['saved']} items. Left out {result['skipped']} shell or duplicate records. "
            "Items whose names match a main-series item, including renamed official items, are tagged Copyright."
        )

    def import_move_pack(self) -> None:
        from grabber.move_pack import import_move_pack

        if not messagebox.askyesno(
            "Import moves",
            "Import move stats and descriptions?\n\n"
            "Edited moves keep their saved fields. A later catalog change is flagged so you can review it.",
        ):
            return
        try:
            result = import_move_pack(self.conn)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Import moves failed", str(exc))
            return
        self._refresh_moves_tab()
        self._refresh_drafts_tab()
        self.status_var.set(
            f"Imported {result['saved']} moves. "
            f"{result['missing_descriptions']} moves with no description were saved to moves-without-descriptions.json."
        )

    def export(self) -> None:
        paths = export_packs(self.conn, self.out_dir)
        self.status_var.set(f"Wrote {len(paths)} files to {self.out_dir}")
        messagebox.showinfo("Export", f"Wrote packs to\n{self.out_dir}")

    def send_confirmed(self) -> None:
        sender = self._ask_share_details()
        if sender is None:
            return
        try:
            zip_path, count = write_confirmed_share(self.conn, self.out_dir, sender)
        except ValueError as exc:
            messagebox.showwarning("Send confirmed logs", str(exc), parent=self.root)
            return
        except OSError as exc:
            messagebox.showerror("Send confirmed logs", str(exc), parent=self.root)
            return
        opened = open_share_draft(zip_path, count, sender)
        if opened == "outlook":
            detail = f"An Outlook draft to {SHARE_EMAIL} is open with the file attached."
        else:
            detail = (
                f"A mail draft to {SHARE_EMAIL} is open.\n"
                f"Attach this file before you send it:\n{zip_path}"
            )
        self.status_var.set(f"Packed {count} confirmed rows into {zip_path.name}.")
        self._show_share_ready(detail)

    def _ask_share_details(self) -> str | None:
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Send confirmed logs")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        result: dict[str, str | None] = {"sender": None}
        name_var = StringVar()
        note_var = StringVar(value=f"Send confirmed logs to {SHARE_EMAIL}.")

        body = ttk.Frame(dialog, padding=12)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(body, text="Your name, so the wiki admin knows who sent the logs.").pack(anchor="w")
        ttk.Entry(body, textvariable=name_var, width=42).pack(fill=X, pady=(6, 8))
        ttk.Label(body, textvariable=note_var).pack(anchor="w")

        buttons = ttk.Frame(body)
        buttons.pack(fill=X, pady=(12, 0))

        def copy_email() -> None:
            self.root.clipboard_clear()
            self.root.clipboard_append(SHARE_EMAIL)
            self.root.update()
            note_var.set(f"Copied {SHARE_EMAIL}.")
            self.status_var.set(f"Copied {SHARE_EMAIL}.")

        def accept() -> None:
            result["sender"] = name_var.get()
            dialog.destroy()

        def cancel() -> None:
            dialog.destroy()

        ttk.Button(buttons, text="Copy email", command=copy_email).pack(side=LEFT)
        ttk.Button(buttons, text="Cancel", command=cancel).pack(side=RIGHT)
        ttk.Button(buttons, text="Send", command=accept).pack(side=RIGHT, padx=(0, 8))
        dialog.bind("<Return>", lambda _event: accept())
        dialog.bind("<Escape>", lambda _event: cancel())
        dialog.protocol("WM_DELETE_WINDOW", cancel)
        dialog.wait_window()
        return result["sender"]

    def _show_share_ready(self, detail: str) -> None:
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Send confirmed logs")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(body, text=detail, wraplength=420, justify=LEFT).pack(anchor="w")
        buttons = ttk.Frame(body)
        buttons.pack(fill=X, pady=(12, 0))

        def copy_email() -> None:
            self.root.clipboard_clear()
            self.root.clipboard_append(SHARE_EMAIL)
            self.root.update()
            self.status_var.set(f"Copied {SHARE_EMAIL}.")

        ttk.Button(buttons, text="Copy email", command=copy_email).pack(side=LEFT)
        ttk.Button(buttons, text="OK", command=dialog.destroy).pack(side=RIGHT)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.wait_window()

    def _refresh_sheet(self) -> None:
        try:
            refresh_harvest_sheet(self.conn, self.out_dir)
        except OSError as exc:
            self.status_var.set(f"Spreadsheet not updated: {exc}")

    def export_sheet(self) -> None:
        path = refresh_harvest_sheet(self.conn, self.out_dir)
        self.status_var.set(f"Spreadsheet is {path}")
        os.startfile(path)

    def _event_menu(self, event) -> None:
        row_id = self.tree.identify_row(event.y)
        if not row_id:
            return
        if row_id not in self.tree.selection():
            self.tree.selection_set(row_id)
            self.tree.focus(row_id)
        menu = Menu(self.root, tearoff=0)
        self._theme_menu(menu)
        pictures = self._row_pictures(int(row_id))
        if len(pictures) == 1:
            menu.add_command(label="Open picture", command=lambda: self._open_picture(pictures[0][1]))
        elif pictures:
            picture_menu = Menu(menu, tearoff=0)
            self._theme_menu(picture_menu)
            for label, path in pictures:
                picture_menu.add_command(label=label, command=lambda chosen=path: self._open_picture(chosen))
            menu.add_cascade(label="Open picture", menu=picture_menu)
        else:
            menu.add_command(label="Open picture", state="disabled")
        menu.add_command(label="Edit", command=lambda: self._edit_event(int(row_id)))
        if not player_mode(self.conn):
            menu.add_command(label="Confirm", command=lambda: self._mark("confirmed"))
            menu.add_command(label="Mark raw", command=lambda: self._mark("raw"))
            menu.add_command(label="Mark user", command=lambda: self._mark("user"))
        menu.add_command(label="Delete", command=self._delete_selected)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _delete_selected(self) -> None:
        ids = self.selected_ids()
        if not ids:
            return
        if len(ids) == 1:
            row = self.conn.execute("SELECT summary FROM events WHERE id = ?", (ids[0],)).fetchone()
            detail = row["summary"] if row is not None else ""
            if len(detail) > 180:
                detail = detail[:177] + "..."
            prompt = f"Delete this event?\n\n{detail}"
        else:
            prompt = f"Delete these {len(ids)} events?"
        if not messagebox.askyesno("Delete", prompt, parent=self.root):
            return
        delete_events(self.conn, ids)
        self.conn.commit()
        drop_unreferenced_pictures(self.conn, self.db_path.parent / "screenshots")
        self._refresh_sheet()
        self.refresh()
        self._refresh_items_tab()
        self._refresh_pokemon_tab()
        self.status_var.set(f"Deleted {len(ids)} event" + ("s." if len(ids) != 1 else "."))

    def _edit_event(self, event_id: int) -> None:
        row = self.conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        if row is None:
            return
        if row["kind"] == "location":
            self._edit_location_event(row)
            return
        fields = json.loads(row["fields_json"] or "{}")
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Edit event")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("640x520")

        subject_var = StringVar(value=row["subject"])
        amount_var = StringVar(value="" if fields.get("amount") is None else str(fields.get("amount")))
        level_var = StringVar(value="" if fields.get("level") is None else str(fields.get("level")))
        note_var = StringVar(value=fields.get("note") or "")
        show_loot = row["kind"] == "xp"

        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(body, text="Wiki page").grid(row=0, column=0, sticky="w")
        ttk.Entry(body, textvariable=subject_var).grid(row=0, column=1, sticky="we", pady=2)
        ttk.Label(body, text="Summary").grid(row=1, column=0, sticky="nw", pady=(6, 0))
        summary_box = Text(body, height=5, wrap=WORD)
        summary_box.grid(row=1, column=1, sticky="we", pady=(6, 0))
        summary_box.insert("1.0", row["summary"])

        next_row = 2
        if show_loot:
            ttk.Label(body, text="XP").grid(row=next_row, column=0, sticky="w", pady=(8, 0))
            ttk.Entry(body, textvariable=amount_var, width=12).grid(row=next_row, column=1, sticky="w", pady=(8, 0))
            next_row += 1
            ttk.Label(body, text="Level").grid(row=next_row, column=0, sticky="w")
            ttk.Entry(body, textvariable=level_var, width=12).grid(row=next_row, column=1, sticky="w", pady=2)
            next_row += 1
            ttk.Label(body, text="Note").grid(row=next_row, column=0, sticky="w")
            ttk.Entry(body, textvariable=note_var).grid(row=next_row, column=1, sticky="we", pady=2)
            next_row += 1
            ttk.Label(body, text="Loot").grid(row=next_row, column=0, sticky="nw", pady=(8, 0))
            loot_frame = ttk.Frame(body)
            loot_frame.grid(row=next_row, column=1, sticky="we", pady=(8, 0))
            next_row += 1
        else:
            loot_frame = None

        loot_rows: list[dict] = []

        def default_verb() -> str:
            if loot_rows:
                return loot_rows[0]["verb"]
            existing = fields.get("drops") or []
            if existing:
                return existing[0].get("verb") or "gathered"
            skill = (fields.get("skill") or row["subject"] or "").casefold()
            return {
                "foraging": "foraged",
                "mining": "mined",
                "woodcutting": "chopped",
                "fishing": "fished",
            }.get(skill, "gathered")

        def add_loot_row(quantity: str = "", item: str = "", verb: str = "") -> None:
            if loot_frame is None:
                return
            line = ttk.Frame(loot_frame)
            line.pack(fill=X, pady=2)
            qty_var = StringVar(value=quantity)
            item_var = StringVar(value=item)
            ttk.Entry(line, textvariable=qty_var, width=6).pack(side=LEFT)
            ttk.Entry(line, textvariable=item_var).pack(side=LEFT, fill=X, expand=True, padx=6)
            record = {"frame": line, "qty": qty_var, "item": item_var, "verb": verb or default_verb()}
            loot_rows.append(record)

            def remove() -> None:
                line.destroy()
                if record in loot_rows:
                    loot_rows.remove(record)

            ttk.Button(line, text="Remove", command=remove).pack(side=LEFT)

        if show_loot:
            for drop in fields.get("drops") or []:
                add_loot_row(str(drop.get("quantity") or ""), drop.get("item") or "", drop.get("verb") or "")
            if not fields.get("drops") and fields.get("item"):
                add_loot_row(str(fields.get("quantity") or ""), fields.get("item") or "", fields.get("verb") or "")
            ttk.Button(body, text="Add loot line", command=lambda: add_loot_row()).grid(
                row=next_row, column=1, sticky="w", pady=(4, 0)
            )
            next_row += 1

        def save() -> None:
            subject = subject_var.get().strip()
            summary = summary_box.get("1.0", END).strip()
            if not subject or not summary:
                messagebox.showwarning("Need a page and a summary", "Enter the wiki page and the summary.", parent=dialog)
                return
            updated = dict(fields)
            if row["kind"] == "xp":
                updated["skill"] = subject
            if show_loot:
                drops = []
                for record in loot_rows:
                    item = record["item"].get().strip()
                    raw_qty = record["qty"].get().strip()
                    if not item and not raw_qty:
                        continue
                    if not item or not raw_qty.isdigit() or int(raw_qty) < 1:
                        messagebox.showwarning(
                            "Check the loot",
                            "Each loot line needs an item name and a whole number of at least 1.",
                            parent=dialog,
                        )
                        return
                    drops.append({"verb": record["verb"], "quantity": int(raw_qty), "item": item})
                amount = None
                raw_amount = amount_var.get().strip().replace(",", "")
                if raw_amount:
                    if not raw_amount.isdigit():
                        messagebox.showwarning("Check the XP", "XP needs to be a whole number.", parent=dialog)
                        return
                    amount = int(raw_amount)
                level = None
                raw_level = level_var.get().strip()
                if raw_level:
                    if not raw_level.isdigit():
                        messagebox.showwarning("Check the level", "Level needs to be a whole number.", parent=dialog)
                        return
                    level = int(raw_level)
                updated, summary = apply_loot_edit(updated, summary, drops, amount, level, note_var.get().strip())
            update_event(self.conn, event_id, subject=subject, summary=summary, fields=updated)
            from grabber.items import stamp_harvest_items, stamp_harvest_location

            stamp_harvest_location(self.conn, event_id)
            stamp_harvest_items(self.conn, event_id)
            self.conn.commit()
            dialog.destroy()
            self._refresh_sheet()
            self.refresh()
            self._refresh_items_tab()
            self._refresh_pokemon_tab()
            self.status_var.set(f"Updated event {event_id}.")

        buttons = ttk.Frame(body)
        buttons.grid(row=next_row, column=1, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side=LEFT)
        ttk.Button(buttons, text="Save", command=save).pack(side=LEFT, padx=(8, 0))
        body.columnconfigure(1, weight=1)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def _edit_location_event(self, row) -> None:
        fields = json.loads(row["fields_json"] or "{}")
        if not isinstance(fields, dict):
            fields = {}
        current = named_place(row["subject"] or "", row["summary"] or "")
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Edit location")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("460x180")
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(body, text=row["summary"]).pack(anchor="w")
        ttk.Label(body, text="Location").pack(anchor="w", pady=(10, 0))
        place_var = StringVar(value=current)
        choices = known_locations(self.conn, self.index)
        if current and current not in choices:
            choices = [current, *choices]
        place_box = ttk.Combobox(body, textvariable=place_var, values=choices, width=36)
        place_box.pack(fill=X, pady=(4, 0))
        place_box.focus_set()

        def save() -> None:
            place = place_title(place_var.get(), self.index) if self.index else place_var.get().strip()
            place = place.strip()
            if not place:
                messagebox.showwarning("Need a location", "Choose a location from the list.", parent=dialog)
                return
            updated = dict(fields)
            updated["area"] = place
            updated["label"] = place
            subject = canonical_title(place, self.index) if self.index else place
            summary = rewrite_location_event(row["summary"] or "", place)
            visit_ids = location_visit_ids(self.conn, int(row["id"]))
            update_event(self.conn, int(row["id"]), subject=subject, summary=summary, fields=updated)
            for visit_id in visit_ids:
                if visit_id == int(row["id"]):
                    continue
                other = self.conn.execute("SELECT * FROM events WHERE id = ?", (visit_id,)).fetchone()
                if other is None:
                    continue
                other_place = named_place(other["subject"] or "", other["summary"] or "")
                if current and other_place.casefold() != current.casefold():
                    continue
                other_fields = json.loads(other["fields_json"] or "{}")
                if not isinstance(other_fields, dict):
                    other_fields = {}
                other_fields["area"] = place
                other_fields["label"] = place
                update_event(
                    self.conn,
                    visit_id,
                    subject=subject,
                    summary=rewrite_location_event(other["summary"] or "", place),
                    fields=other_fields,
                )
            changed = self._restamp_after_location(visit_ids)
            self.conn.commit()
            dialog.destroy()
            self._refresh_sheet()
            self.refresh()
            self._refresh_items_tab()
            self._refresh_pokemon_tab()
            if hasattr(self, "draft_tree"):
                self._refresh_drafts_tab()
            self.status_var.set(
                f"Updated location {row['id']} to {place}. Restamped {changed} later "
                + ("entry." if changed == 1 else "entries.")
            )

        buttons = ttk.Frame(body)
        buttons.pack(anchor="e", pady=(14, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side=LEFT)
        ttk.Button(buttons, text="Save", command=save).pack(side=LEFT, padx=(8, 0))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", lambda _event: save())

    def _restamp_after_location(self, location_ids: list[int]) -> int:
        """Restamp later harvest, tracker, and battle rows that used this location."""
        from grabber.battles import associate_battles

        if not location_ids:
            return 0
        changed = 0
        start_id = min(location_ids)
        visit = set(location_ids)
        for row in self.conn.execute(
            """
            SELECT id, kind, fields_json FROM events
            WHERE id > ? AND kind IN ('xp', 'tracker', 'battle')
            ORDER BY id
            """,
            (start_id,),
        ):
            source_place, source_id = location_source_before(self.conn, int(row["id"]))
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
                stamp_harvest_location(self.conn, int(row["id"]))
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
                stamp_tracker_location(self.conn, int(row["id"]), location=source_place)
                if before != source_place:
                    changed += 1
            elif row["kind"] == "battle":
                changed += 1
        associate_battles(self.conn)
        reject_settlement_pokemon_rows(self.conn)
        return changed

    def _save_status_filter(self) -> None:
        set_setting(self.conn, "status_filter", self.status_filter.get())
        self.refresh()

    def _row_pictures(self, event_id: int) -> list[tuple[str, Path]]:
        row = self.conn.execute(
            "SELECT evidence, fields_json FROM events WHERE id = ?",
            (event_id,),
        ).fetchone()
        if row is None:
            return []
        return [(label, path) for label, path in pictures_for_event(row["evidence"], row["fields_json"]) if path.is_file()]

    def _open_picture(self, path: Path) -> None:
        if not path.is_file():
            messagebox.showinfo("Open picture", "That picture is no longer saved.", parent=self.root)
            return
        os.startfile(path)

    def _confirm_matching_rows(self, recent_seconds: int | None = None) -> tuple[int, int]:
        from grabber.confirm_match import confirm_matching_rows, watch_holds

        hold_xp, hold_battle = watch_holds(self.xp_watch)
        return confirm_matching_rows(
            self.conn,
            self.db_path,
            recent_seconds=recent_seconds,
            hold_xp=hold_xp,
            hold_battle_prefix=hold_battle,
        )

    def _mark(self, status: str) -> None:
        ids = self.selected_ids()
        if not ids:
            return
        set_status(self.conn, ids, status)
        self.conn.commit()
        removed = 0
        matched = 0
        if status == "confirmed":
            remember_loot_icons_for(self.conn, self.db_path, ids)
            stamp_confirmed_battle_items(self.conn, ids)
            self.conn.commit()
            keep_item_thumbnails(self.conn, self.db_path)
            fill_base_thumbnails_from_quality(self.conn, self.db_path)
            removed = release_pictures(self.conn, self.db_path.parent / "screenshots", ids)
            matched, extra = self._confirm_matching_rows()
            removed += extra
        self._refresh_sheet()
        self.refresh()
        self._refresh_items_tab()
        self._refresh_pokemon_tab()
        if status == "confirmed":
            total = len(ids) + matched
            self.status_var.set(
                f"Confirmed {total} row" + ("s" if total != 1 else "") + f" and removed {removed} picture" + ("s." if removed != 1 else ".")
            )

    def add_note(self) -> None:
        subject = canonical_title(self.subject_var.get(), self.index)
        summary = self.summary_var.get().strip()
        if not subject or not summary:
            messagebox.showwarning("Need a page and a summary", "Enter the wiki page title and what you saw.")
            return
        evidence = None
        kind = self.kind_var.get()
        if self.shot_var.get() == "1" or self.auto_vars.get(kind, StringVar(value="0")).get() == "1":
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            dest = self.db_path.parent / "screenshots" / f"{stamp}-{kind}.png"
            try:
                capture(dest)
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("Screenshot failed", str(exc))
                return
            from grabber.screenshot import keep_log_picture

            evidence = str(keep_log_picture(dest))
        detail = self.detail_var.get().strip()
        fields = {"detail": detail} if detail else {}
        if evidence:
            fields["screenshot"] = evidence
        insert_event(
            self.conn,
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
        self.conn.commit()
        self.subject_var.set(subject)
        self.summary_var.set("")
        self.detail_var.set("")
        self.shot_var.set("0")
        self._update_hint()
        self.refresh()

    def _load_cached_pages(self) -> None:
        self.pages = load_pages(self.conn)
        self.index = title_index(self.conn)
        names = category_names(self.pages) if self.pages else ["All pages"]
        self.category_box["values"] = names
        if self.category_var.get() not in names:
            self.category_var.set("All pages")
        self._on_category()
        self.refresh()

    def import_from_wiki(self) -> None:
        if self._wiki_import_busy:
            return
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Import from Wiki")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(
            body,
            text="Choose which wiki records to pull into the grabber. Imported items, Pokémon, and moves stay hidden until you encounter them if Hide Spoilers or Journal Mode is on. Skills stay visible.",
            wraplength=420,
        ).pack(anchor="w")
        choices = {
            "items": BooleanVar(value=True),
            "pokemon": BooleanVar(value=True),
            "skills": BooleanVar(value=True),
            "moves": BooleanVar(value=True),
            "abilities": BooleanVar(value=True),
        }
        for key, label in (
            ("items", "Items"),
            ("pokemon", "Pokémon"),
            ("skills", "Skills"),
            ("moves", "Move Sets"),
            ("abilities", "Abilities"),
        ):
            ttk.Checkbutton(body, text=label, variable=choices[key]).pack(anchor="w", pady=(6, 0))

        def start() -> None:
            kinds = [key for key, flag in choices.items() if flag.get()]
            if not kinds:
                messagebox.showwarning("Import from Wiki", "Choose at least one kind of data.", parent=dialog)
                return
            dialog.destroy()
            self._wiki_import_busy = True
            self.status_var.set("Importing from the wiki...")
            threading.Thread(target=self._wiki_import_worker, args=(kinds,), daemon=True).start()

        buttons = ttk.Frame(body)
        buttons.pack(anchor="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side=LEFT)
        ttk.Button(buttons, text="Import", command=start).pack(side=LEFT, padx=(8, 0))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def _wiki_import_worker(self, kinds: list[str]) -> None:
        error = ""
        result = None
        conn = None
        try:
            from grabber.store import connect
            from grabber.wiki_import import import_from_wiki

            conn = connect(self.db_path)

            def progress(text: str) -> None:
                self.root.after(0, lambda message=text: self.status_var.set(message))

            result = import_from_wiki(conn, kinds, progress=progress)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            error = str(exc)
        finally:
            if conn is not None:
                conn.close()
        self.root.after(0, lambda: self._finish_wiki_import(result, error))

    def _finish_wiki_import(self, result: dict | None, error: str) -> None:
        self._wiki_import_busy = False
        if error:
            messagebox.showerror("Import from Wiki", error, parent=self.root)
            self.status_var.set(error)
            return
        saved = result or {}
        self._refresh_catalog_tabs()
        self.status_var.set(
            "Imported wiki data: "
            f"{saved.get('items', 0)} items, "
            f"{saved.get('pokemon', 0)} Pokémon, "
            f"{saved.get('skills', 0)} skills, "
            f"{saved.get('moves', 0)} moves, "
            f"{saved.get('abilities', 0)} abilities."
        )

    def download_pages(self) -> None:
        self.status_var.set("Downloading the wiki page list...")
        self.root.update_idletasks()
        try:
            count = refresh_pages(self.conn)
            aligned = align_subjects(self.conn)
            self.conn.commit()
            fill_empty_item_wiki_pages(self.conn, title_index(self.conn))
            titles = [row["item"] for row in confirmed_item_catalog(self.conn, title_index(self.conn))]
            titles.extend(row["species"] for row in pokemon_catalog(self.conn))
            titles.extend(row.get("wiki_page") or row["name"] for row in move_catalog(self.conn))
            checked = refresh_item_snapshots(self.conn, titles)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Wiki page list", str(exc))
            return
        self._load_cached_pages()
        self._refresh_items_tab()
        self._refresh_pokemon_tab()
        self._refresh_moves_tab()
        self._refresh_drafts_tab()
        self.status_var.set(
            f"Cached {count} wiki pages and checked {checked} item, Pokémon, and move pages. Updated {aligned} notes to those titles."
        )

    def _on_category(self, _event=None) -> None:
        self.page_box["values"] = titles_in_group(self.pages, self.category_var.get())
        self._update_hint()

    def _on_page_key(self, _event=None) -> None:
        typed = self.subject_var.get().strip().casefold()
        titles = titles_in_group(self.pages, self.category_var.get())
        if typed:
            titles = [title for title in titles if typed in title.casefold()]
        self.page_box["values"] = titles
        self._update_hint()

    def _apply_kind_category(self, _event=None) -> None:
        hints = {
            "encounter": ("pokédex", "pokedex", "pokémon", "pokemon"),
            "shop": ("shop inventories", "item"),
            "loot": ("item",),
            "craft": ("item", "skill"),
            "xp": ("skill",),
        }
        names = list(self.category_box["values"])
        for hint in hints.get(self.kind_var.get(), ()):
            for name in names:
                if hint in name.casefold():
                    self.category_var.set(name)
                    self._on_category()
                    return

    def _category_for(self, title: str) -> str:
        folded = title.casefold()
        for page, categories in self.pages:
            if page.casefold() != folded:
                continue
            groups = groups_for(page, categories)
            for preferred in (
                "Shop Inventories",
                "Towns",
                "Routes",
                "Locations",
                "Gyms",
                "Game Mechanics",
                "Skills",
                "Items",
                "Pokémon and other pages",
            ):
                if preferred in groups:
                    return preferred
            return groups[0]
        return "All pages"

    def _fill_from_selection(self, _event=None) -> None:
        ids = self.selected_ids()
        if len(ids) != 1:
            return
        row = self.conn.execute("SELECT kind, subject FROM events WHERE id = ?", (ids[0],)).fetchone()
        if row is None:
            return
        self.category_var.set(self._category_for(row["subject"]))
        self._on_category()
        self.subject_var.set(self.index.get(row["subject"].casefold(), row["subject"]))
        if row["kind"] == "tracker":
            self.kind_var.set("encounter")
        elif row["kind"] in KINDS:
            self.kind_var.set(row["kind"])
        self._update_hint()

    def _update_hint(self) -> None:
        title = self.subject_var.get().strip()
        if not title:
            self.page_hint_var.set("")
            return
        if not self.index:
            self.page_hint_var.set("Wiki page list is not loaded yet.")
            return
        if title.casefold() in self.index:
            self.page_hint_var.set("This page exists on the wiki.")
        else:
            self.page_hint_var.set("No wiki page with this title yet. The note is still saved.")

    def _toggle_xp(self) -> None:
        set_setting(self.conn, "watch_xp", self.xp_var.get())
        self._sync_xp_watch()

    def _sync_xp_watch(self) -> None:
        if self.watching.get() == "1":
            self.xp_watch.start()
        else:
            self.xp_watch.stop()

    def _arm_watch(self) -> None:
        self._sync_xp_watch()
        if self.watching.get() == "1":
            if not self._watch_armed:
                self._watch_caught_up = False
            self._watch_armed = True
            self.root.after(1500, self._poll)
        else:
            self._watch_armed = False

    def _poll(self) -> None:
        if self.watching.get() != "1":
            return
        try:
            new_ids = watch_once(self.conn, self.client)
            place = latest_area(self.conn)
            if place:
                self.xp_watch._tracker.area = place
            taken, error = capture_for_events(self.conn, new_ids, self.db_path.parent / "screenshots")
        except Exception as exc:  # noqa: BLE001
            self.status_var.set(f"Watch error: {exc}")
            self.root.after(4000, self._poll)
            return
        xp_notes = []
        try:
            drained = self.xp_watch.drain()
            for kind, *payload in drained:
                if kind == "error":
                    xp_notes.append(f"XP read error: {payload[0]}")
                    continue
                folder = self.db_path.parent / "screenshots"
                if kind == "area":
                    parsed, shot = payload
                    interior = latest_map_place(self.conn)
                    hud_name = str(parsed.get("area") or "")
                    if interior and hud_name.casefold() != interior.casefold():
                        discard_shots([shot])
                        continue
                    if store_area(self.conn, parsed, shot, folder, self.index):
                        xp_notes.append(parsed["summary"])
                    continue
                if self.xp_var.get() != "1":
                    if kind == "battle":
                        discard_shots([payload[1]])
                    elif kind == "battle_loot":
                        discard_shots([payload[1]])
                    else:
                        discard_shots(payload[1])
                    continue
                if kind == "battle":
                    events, shot = payload
                    saved_ids = store_battles(self.conn, events, shot, folder, self.index)
                    if saved_ids:
                        from grabber.battles import refresh_saved_battles

                        refresh_saved_battles(self.conn, saved_ids)
                        reject_settlement_pokemon_rows(self.conn)
                        xp_notes.extend(event["summary"] for event in events)
                        self._refresh_items_tab_if_idle()
                        if self.notebook.tab(self.notebook.select(), "text") == "Pokémon":
                            self._refresh_pokemon_tab()
                    continue
                if kind == "battle_loot":
                    drops, shot, species = payload
                    before = self.conn.execute("SELECT MAX(id) FROM events").fetchone()[0] or 0
                    stored = store_battle_loot(self.conn, drops, shot, folder, species, self.index)
                    if stored:
                        from grabber.battles import refresh_saved_battles

                        refresh_saved_battles(
                            self.conn,
                            [
                                int(row["id"])
                                for row in self.conn.execute(
                                    "SELECT id FROM events WHERE kind = 'battle' AND id > ?",
                                    (before,),
                                )
                            ],
                        )
                        reject_settlement_pokemon_rows(self.conn)
                        xp_notes.extend(stored)
                        self._refresh_items_tab_if_idle()
                    continue
                parsed, images = payload
                if kind == "xp_note":
                    stored = attach_note(self.conn, parsed, images, folder)
                elif kind == "xp_loot":
                    stored = attach_loot(self.conn, parsed, images, folder)
                elif kind == "xp_fill":
                    stored = fill_xp(self.conn, parsed, images, folder)
                else:
                    stored = store_xp(self.conn, parsed, images, folder, self.index)
                if stored:
                    xp_notes.append(parsed["summary"])
                    self._refresh_sheet()
                    self._refresh_items_tab_if_idle()
        except Exception as exc:  # noqa: BLE001
            self.status_var.set(f"XP read error: {exc}")
            self.root.after(2000, self._poll)
            return
        if new_ids:
            if self._watch_caught_up:
                stamp_new_tracker_locations(self.conn, new_ids)
            else:
                from grabber.pokemon import mark_unobserved_tracker_locations

                mark_unobserved_tracker_locations(self.conn, new_ids)
            drop_johto_tracker_rows(self.conn)
            reject_settlement_pokemon_rows(self.conn)
            if self.notebook.tab(self.notebook.select(), "text") == "Pokémon":
                self._refresh_pokemon_tab()
        self._watch_caught_up = True
        confirmed, _removed = self._confirm_matching_rows(recent_seconds=180)
        if confirmed:
            self._refresh_sheet()
        if new_ids or taken or error or xp_notes or confirmed:
            self.refresh()
            message = f"Watch added {len(new_ids)} facts."
            if taken:
                message += f" Saved {taken} screenshot(s)."
            if error:
                message += f" Screenshot error: {error}"
            if xp_notes:
                message = xp_notes[-1]
            if confirmed:
                note = f"Confirmed {confirmed} matching row" + ("s." if confirmed != 1 else ".")
                message = f"{message} {note}" if (new_ids or taken or error or xp_notes) else note
            self.status_var.set(message)
        self.root.after(2000, self._poll)

    def _save_auto(self) -> None:
        kinds = {kind for kind, var in self.auto_vars.items() if var.get() == "1"}
        set_auto_screenshot_kinds(self.conn, kinds)

    def _apply_hotkey(self) -> None:
        binding = self.hotkey_var.get().strip()
        try:
            parse_hotkey(binding)
        except ValueError as exc:
            messagebox.showerror("Screenshot key", str(exc))
            return
        set_setting(self.conn, "screenshot_hotkey", binding)
        self._start_hotkey()
        self._refresh_hotkeys_menu()
        if binding:
            self.status_var.set(f"Screenshot key is {binding}.")
        else:
            self.status_var.set("Screenshot key is off.")

    def _start_hotkey(self) -> None:
        if self.hotkey is not None:
            self.hotkey.stop()
            self.hotkey = None
        binding = self.hotkey_var.get().strip()
        if not binding:
            return
        self.hotkey = GlobalHotkey(
            binding,
            lambda: self.root.after(0, self._hotkey_screenshot),
            lambda message: self.root.after(0, lambda: self.status_var.set(message)),
        )
        self.hotkey.start()

    def _hotkey_specs(self) -> tuple[tuple[str, str, str], ...]:
        return (
            ("screenshot", "Screenshot", "screenshot_hotkey"),
            ("item_scan", "Item scan", "item_scan_hotkey"),
            ("pokedex_scan", "Pokédex scan", "pokedex_scan_hotkey"),
        )

    def _hotkey_default(self, which: str) -> str:
        return {
            "screenshot": DEFAULT_SCREENSHOT_HOTKEY,
            "item_scan": DEFAULT_ITEM_SCAN_HOTKEY,
            "pokedex_scan": DEFAULT_POKEDEX_SCAN_HOTKEY,
        }[which]

    def _hotkey_binding(self, which: str) -> str:
        if which == "screenshot" and hasattr(self, "hotkey_var"):
            return self.hotkey_var.get().strip()
        setting = {
            "screenshot": "screenshot_hotkey",
            "item_scan": "item_scan_hotkey",
            "pokedex_scan": "pokedex_scan_hotkey",
        }[which]
        return get_setting(self.conn, setting, self._hotkey_default(which)).strip()

    def _refresh_hotkeys_menu(self) -> None:
        if not hasattr(self, "hotkeys_menu"):
            return
        self.hotkeys_menu.delete(0, END)
        self._hotkey_submenus = []
        for which, title, _setting in self._hotkey_specs():
            binding = self._hotkey_binding(which) or "Off"
            submenu = Menu(self.hotkeys_menu, tearoff=0)
            submenu.add_command(label="Rebind", command=lambda current=which: self._rebind_hotkey(current))
            self._theme_menu(submenu)
            self.hotkeys_menu.add_cascade(label=f"{title}    {binding}", menu=submenu)
            self._hotkey_submenus.append(submenu)
        self._theme_menu(self.hotkeys_menu)
        if hasattr(self, "_menus"):
            self._menus = (
                self.file_menu,
                self.view_menu,
                self.client_menu,
                self.wiki_menu,
                self.hotkeys_menu,
                self.help_menu,
                self.player_menu,
                *self._hotkey_submenus,
            )

    def _rebind_hotkey(self, which: str) -> None:
        titles = {key: title for key, title, _setting in self._hotkey_specs()}
        title = titles[which]
        self._stop_hotkeys_for_rebind()
        dialog = Toplevel(self.root)
        dialog.title(f"Rebind {title}")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(body, text=f"Press the new shortcut for {title}.").pack(anchor="w")
        ttk.Label(body, text="Esc cancels.").pack(anchor="w", pady=(4, 0))
        status = StringVar(value="")
        ttk.Label(body, textvariable=status).pack(anchor="w", pady=(8, 0))

        def finish() -> None:
            try:
                dialog.grab_release()
            except Exception:
                pass
            dialog.destroy()
            self._start_hotkey()
            self._start_scan_hotkeys()

        def cancel(_event=None) -> None:
            finish()
            self.status_var.set(f"{title} key was not changed.")

        def on_key(event) -> str | None:
            if event.keysym == "Escape":
                cancel()
                return "break"
            try:
                binding = binding_from_keycode(event.keycode, event.state, event.keysym)
            except ValueError as exc:
                status.set(str(exc))
                return "break"
            if not binding:
                return "break"
            try:
                parse_hotkey(binding)
            except ValueError as exc:
                status.set(str(exc))
                return "break"
            for other, other_title, _setting in self._hotkey_specs():
                if other != which and self._hotkey_binding(other).casefold() == binding.casefold():
                    status.set(f"{binding} is already used by {other_title}.")
                    return "break"
            self._save_hotkey_binding(which, binding)
            finish()
            self._refresh_hotkeys_menu()
            self.status_var.set(f"{title} key is {binding}.")
            return "break"

        dialog.bind("<KeyPress>", on_key)
        dialog.bind("<Escape>", cancel)
        dialog.protocol("WM_DELETE_WINDOW", cancel)
        self._theme_window(dialog)
        dialog.grab_set()
        dialog.focus_force()

    def _save_hotkey_binding(self, which: str, binding: str) -> None:
        if which == "screenshot":
            self.hotkey_var.set(binding)
            set_setting(self.conn, "screenshot_hotkey", binding)
            return
        setting = {
            "item_scan": "item_scan_hotkey",
            "pokedex_scan": "pokedex_scan_hotkey",
        }[which]
        set_setting(self.conn, setting, binding)

    def _stop_hotkeys_for_rebind(self) -> None:
        if self.hotkey is not None:
            self.hotkey.stop()
            self.hotkey = None
        self._stop_scan_hotkeys()

    def _start_scan_hotkeys(self) -> None:
        self._stop_scan_hotkeys()
        self.item_scan_hotkey = GlobalHotkey(
            self._hotkey_binding("item_scan"),
            lambda: self.root.after(0, self._hotkey_item_scan),
            lambda message: self.root.after(0, lambda: self.status_var.set(message)),
            hotkey_id=2,
            thread_name="item-scan-hotkey",
        )
        self.pokedex_scan_hotkey = GlobalHotkey(
            self._hotkey_binding("pokedex_scan"),
            lambda: self.root.after(0, self._hotkey_pokedex_scan),
            lambda message: self.root.after(0, lambda: self.status_var.set(message)),
            hotkey_id=3,
            thread_name="pokedex-scan-hotkey",
        )
        self.item_scan_hotkey.start()
        self.pokedex_scan_hotkey.start()

    def _stop_scan_hotkeys(self) -> None:
        if self.item_scan_hotkey is not None:
            self.item_scan_hotkey.stop()
            self.item_scan_hotkey = None
        if self.pokedex_scan_hotkey is not None:
            self.pokedex_scan_hotkey.stop()
            self.pokedex_scan_hotkey = None

    def _hotkey_item_scan(self) -> None:
        if self._closing:
            return
        self._toggle_item_scan()

    def _hotkey_pokedex_scan(self) -> None:
        if self._closing:
            return
        self._toggle_pokedex_scan()

    def _hotkey_screenshot(self) -> None:
        if self._shot_busy or self._closing:
            return
        self._shot_busy = True
        try:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            dest = self.db_path.parent / "screenshots" / f"{stamp}-hotkey.png"
            capture(dest)
            from grabber.screenshot import keep_log_picture

            dest = keep_log_picture(dest)
            typed = canonical_title(self.subject_var.get(), self.index).strip()
            subject = typed or "Screenshot"
            insert_event(
                self.conn,
                patch="2026-12 public test",
                session_file=None,
                kind="note",
                subject=subject,
                summary="Hotkey screenshot",
                fields={"screenshot": str(dest)},
                evidence=str(dest),
                status="user",
                fingerprint=f"hotkey:{stamp}",
            )
            self.conn.commit()
            self.refresh()
            self.status_var.set(f"Saved screenshot for {subject}.")
        except Exception as exc:  # noqa: BLE001
            self.status_var.set(f"Screenshot failed: {exc}")
        finally:
            self._shot_busy = False

    def _toggle_item_scan(self) -> None:
        self.item_scan_on = not self.item_scan_on
        self.item_scan_button.configure(text="Stop item scan" if self.item_scan_on else "Item scan")
        if self.item_scan_on:
            if self.skill_scan_on:
                self.skill_scan_on = False
                if hasattr(self, "skill_scan_button"):
                    self.skill_scan_button.configure(text="Skill scan")
            if self.pokedex_scan_on:
                self.pokedex_scan_on = False
                if hasattr(self, "pokedex_scan_button"):
                    self.pokedex_scan_button.configure(text="Pokédex scan")
            self._item_scan_last = ""
            self.status_var.set("Item scan on. Mouse over a bank or inventory item, or select a shop item.")
            self._poll_item_scan()
            return
        self.status_var.set("Item scan off.")

    def _poll_item_scan(self) -> None:
        if self._closing or not self.item_scan_on:
            return
        if not self._item_scan_busy:
            self._item_scan_busy = True
            threading.Thread(target=self._run_item_scan, name="item-scan", daemon=True).start()
        self.root.after(700, self._poll_item_scan)

    def _run_item_scan(self) -> None:
        try:
            found = read_hovered_item()
        except Exception as exc:  # noqa: BLE001 - keep the scan running
            found = exc
        self.root.after(0, lambda result=found: self._finish_item_scan(result))

    def _finish_item_scan(self, found) -> None:
        self._item_scan_busy = False
        if self._closing or not self.item_scan_on:
            return
        if isinstance(found, Exception):
            self.status_var.set(f"Item scan failed: {found}")
            return
        if not found:
            self._item_scan_last = ""
            return
        name = str(found.get("item") or "")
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
        self._item_scan_last = scan_key
        fill_base_thumbnails_from_quality(self.conn, self.db_path)
        self._refresh_items_tab()
        self.item_choice.set(saved)
        self._show_selected_item()
        if store:
            self.status_var.set(f"Saved {saved} from {store}.")
        else:
            self.status_var.set(f"Saved {saved} from the item tooltip.")

    def _startup_notices(self) -> None:
        if self._closing:
            return
        self._show_loot_duration_notice()
        self._show_wiki_setup_notice()
        self.check_updates(manual=False)

    def _show_loot_duration_notice(self) -> None:
        if get_setting(self.conn, "loot_duration_notice", "") == "1":
            return
        messagebox.showinfo(
            "Loot popup duration",
            "Set the in-game loot popup fade time before you start watching play.\n\n"
            "Open Settings in the game, choose Gameplay, and set Loot popup duration "
            "to about 1.7 seconds. A time from 1.5 to 2 seconds lets the grabber read "
            "the loot and keeps it from being saved with the next action. "
            "The game default is 9.2 seconds.",
            parent=self.root,
        )
        set_setting(self.conn, "loot_duration_notice", "1")

    def _show_wiki_setup_notice(self) -> None:
        if get_setting(self.conn, "wiki_setup_notice", "") == "1":
            return
        messagebox.showinfo(
            "Wiki catalogs",
            "First time users should do this to get full functionality:\n\n"
            "Dashboard > Wiki > Update wiki pages & Import from Wiki",
            parent=self.root,
        )
        set_setting(self.conn, "wiki_setup_notice", "1")

    def check_updates(self, manual: bool = False) -> None:
        if self._closing or self._update_checking:
            return
        self._update_checking = True
        if manual:
            self.status_var.set("Checking GitHub for a new version...")
        threading.Thread(target=self._check_updates_worker, args=(manual,), daemon=True).start()

    def _check_updates_worker(self, manual: bool) -> None:
        error = ""
        latest = None
        update = None
        try:
            latest = fetch_latest()
            update = check_for_update(latest)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            error = str(exc)
        self.root.after(0, lambda: self._finish_update_check(manual, latest, update, error))

    def _finish_update_check(self, manual: bool, latest: dict | None, update: dict | None, error: str) -> None:
        self._update_checking = False
        if self._closing:
            return
        if error:
            if manual:
                messagebox.showerror("Check for updates", error, parent=self.root)
                self.status_var.set(error)
            return
        if update is None:
            self._hide_update_bar()
            if manual:
                version = (latest or {}).get("version") or current_version()
                self.status_var.set(f"This grabber is up to date ({version}).")
            return
        self._update_info = update
        dismissed = get_setting(self.conn, "update_dismissed", "")
        if manual or dismissed != update["version"]:
            self._show_update_bar(update)
            if manual:
                self._offer_update(update)

    def _show_update_bar(self, update: dict) -> None:
        self.update_text.set(
            f"Version {update['version']} is available on GitHub. This copy is {current_version()}."
        )
        if not self.update_bar.winfo_ismapped():
            self.update_bar.pack(fill=X, before=self.status_label)
        self.status_var.set(f"A new grabber version is available: {update['version']}.")

    def _hide_update_bar(self) -> None:
        if self.update_bar.winfo_ismapped():
            self.update_bar.pack_forget()

    def _offer_update(self, update: dict) -> None:
        notes = update.get("notes") or "Download the new installer from GitHub, then run it to update."
        if messagebox.askyesno(
            "Update available",
            f"Version {update['version']} is available on GitHub.\n"
            f"This copy is {current_version()}.\n\n"
            f"{notes}\n\n"
            "Open the download page now?",
            parent=self.root,
        ):
            self.open_update()
        else:
            self.dismiss_update()

    def open_update(self) -> None:
        url = INSTALLER_URL
        if self._update_info:
            url = self._update_info.get("installer") or self._update_info.get("page") or INSTALLER_URL
        webbrowser.open(url)
        self.status_var.set("Opened the GitHub download for the new installer.")

    def dismiss_update(self) -> None:
        if self._update_info:
            set_setting(self.conn, "update_dismissed", self._update_info["version"])
            self.conn.commit()
        self._hide_update_bar()

    def _show_item_review(self, row: dict) -> None:
        flags = row.get("review_flags") or []
        wiki_status = row.get("wiki_status") or "unchecked"
        wiki_diff = row.get("wiki_diff") or []
        parts = []
        if flags:
            parts.append("Needs review: " + "; ".join(flags))
        else:
            parts.append("Review looks clear.")
        if wiki_status == "unchecked":
            parts.append("Wiki text has not been checked yet. Use Wiki → Update wiki pages.")
        elif wiki_status == "matches":
            parts.append("Wiki page matches the grabber.")
        elif wiki_status == "custom":
            parts.append("Wiki page is a custom article and will be left unchanged.")
        elif wiki_diff:
            parts.append("Wiki: " + "; ".join(wiki_diff))
        else:
            parts.append(f"Wiki status: {wiki_status}.")
        self.item_review_var.set(" ".join(parts))
        self._update_item_show_fixes(row.get("item") or "")

    def _update_item_show_fixes(self, item: str) -> None:
        if not hasattr(self, "item_show_fixes_button"):
            return
        self.item_show_fixes_button.state(["!disabled"] if item else ["disabled"])

    def _update_pokemon_show_fixes(self, species: str) -> None:
        if not hasattr(self, "pokemon_show_fixes_button"):
            return
        enabled = ["!disabled"] if species else ["disabled"]
        self.pokemon_show_fixes_button.state(enabled)
        if hasattr(self, "pokemon_show_declined_button"):
            self.pokemon_show_declined_button.state(enabled)

    def _apply_error_checks(self, scope: str, rows: list[dict], key: str) -> None:
        for row in rows:
            name = " ".join(str(row.get(key) or "").split())
            saved = self._error_checks.get((scope, name.casefold()))
            if saved is None:
                continue
            row["review_flags"] = list(saved)
            row["needs_review"] = bool(saved)

    def _pending_move_fixes(self, scope: str, owner: str) -> list[dict]:
        name = " ".join(str(owner or "").split())
        if not name:
            return []
        declined = declined_move_words(self.conn, scope, name)
        if scope == "pokemon":
            return misspelled_pokemon_moves(pokedex_record(self.conn, name), declined)
        record = item_record(self.conn, name)
        return misspelled_item_moves(name, record.get("description") or "", declined)

    def _show_item_move_fixes(self) -> None:
        row = self._selected_item_row()
        if row is None:
            self.status_var.set("Choose an item first.")
            return
        self._check_selected_errors("item", row["item"])

    def _show_pokemon_move_fixes(self) -> None:
        row = self._selected_pokemon_row()
        if row is None:
            self.status_var.set("Choose a Pokémon first.")
            return
        self._check_selected_errors("pokemon", row["species"])

    def _show_declined_pokemon_moves(self) -> None:
        row = self._selected_pokemon_row()
        if row is None:
            self.status_var.set("Choose a Pokémon first.")
            return
        species = row["species"]
        words = declined_move_list(self.conn, "pokemon", species)
        if not words:
            self.status_var.set(f"No declined moves for {species}.")
            return
        self._open_declined_moves_dialog(species)

    def _open_declined_moves_dialog(self, species: str) -> None:
        existing = getattr(self, "declined_moves_dialog", None)
        if existing is not None and existing.winfo_exists():
            existing.destroy()
        dialog = Toplevel(self.root)
        self.declined_moves_dialog = dialog
        dialog.title("Show Declined")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("460x320")
        dialog.declined_species = species
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        form = ttk.Frame(body)
        form.pack(fill=BOTH, expand=True)
        dialog.declined_form = form
        buttons = ttk.Frame(dialog, padding=(10, 0, 10, 10))
        buttons.pack(fill=X)
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side=RIGHT)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self._theme_window(dialog)
        self._fill_declined_moves_dialog(dialog)

    def _fill_declined_moves_dialog(self, dialog) -> None:
        form = dialog.declined_form
        for child in form.winfo_children():
            child.destroy()
        species = dialog.declined_species
        words = declined_move_list(self.conn, "pokemon", species)
        if not words:
            dialog.destroy()
            self.status_var.set(f"No declined moves left for {species}.")
            return
        ttk.Label(
            form,
            text=f"Declined move spellings for {species}. Undo puts that word back into Check for Errors.",
            wraplength=420,
            justify=LEFT,
        ).pack(anchor="w")
        for word in words:
            row = ttk.Frame(form, padding=(0, 8, 0, 0))
            row.pack(fill=X)
            ttk.Label(row, text=word).pack(side=LEFT)
            ttk.Button(
                row,
                text="Undo",
                command=lambda current=word: self._undo_declined_pokemon_move(dialog, current),
            ).pack(side=RIGHT)

    def _undo_declined_pokemon_move(self, dialog, word: str) -> None:
        species = dialog.declined_species
        forget_declined_move_fix(self.conn, "pokemon", species, word)
        self._store_error_check("pokemon", species)
        self._refresh_pokemon_tab()
        self.pokemon_choice.set(species)
        self._show_selected_pokemon()
        self.status_var.set(f"Restored {word} for {species}.")
        if dialog.winfo_exists():
            self._fill_declined_moves_dialog(dialog)

    def _store_error_check(self, scope: str, owner: str) -> list[str]:
        name = " ".join(str(owner or "").split())
        declined = declined_move_words(self.conn, scope, name)
        if scope == "pokemon":
            record = pokedex_record(self.conn, name)
            flags = pokemon_review_flags(
                name,
                pokemon_dex_number(self.conn, name, record),
                record,
                declined_moves=declined,
                check_moves=True,
                check_spelling=True,
            )
        else:
            record = item_record(self.conn, name)
            flags = item_review_flags(
                name,
                record.get("description") or "",
                has_thumbnail=bool(record.get("thumbnail")),
                declined_moves=declined,
                check_moves=True,
            )
        self._error_checks[(scope, name.casefold())] = list(flags)
        return flags

    def _check_all_pokemon_errors(self) -> None:
        self.status_var.set("Checking all Pokémon for errors...")
        self.root.update_idletasks()
        catalog = pokemon_catalog(self.conn)
        results = []
        for row in catalog:
            species = row["species"]
            flags = self._store_error_check("pokemon", species)
            issues = self._pending_move_fixes("pokemon", species)
            if flags or issues:
                results.append({"species": species, "flags": flags, "issues": issues})
        selected = self.pokemon_choice.get().strip()
        self._refresh_pokemon_tab()
        if selected:
            self.pokemon_choice.set(selected)
            self._show_selected_pokemon()
        checked = len(catalog)
        flagged = len(results)
        if flagged:
            self.status_var.set(
                f"Checked {checked} Pokémon. {flagged} need"
                + ("s" if flagged == 1 else "")
                + " review."
            )
            self._open_all_pokemon_error_dialog()
            return
        self.status_var.set(f"Checked {checked} Pokémon. No errors found.")

    def _check_selected_errors(self, scope: str, owner: str) -> None:
        name = " ".join(str(owner or "").split())
        if not name:
            return
        self.status_var.set("Checking for errors...")
        self.root.update_idletasks()
        flags = self._store_error_check(scope, name)
        if scope == "pokemon":
            self._refresh_pokemon_tab()
            self.pokemon_choice.set(name)
            self._show_selected_pokemon()
        else:
            self._refresh_items_tab()
            self.item_choice.set(name)
            self._show_selected_item()
        issues = self._pending_move_fixes(scope, name)
        if issues:
            self.status_var.set(
                f"Found {len(issues)} misspelled move" + ("" if len(issues) == 1 else "s") + "."
            )
            self._open_move_fix_dialog(scope, name)
            return
        if flags:
            self.status_var.set("Needs review: " + "; ".join(flags))
            return
        self.status_var.set("No errors found.")

    def _open_all_pokemon_error_dialog(self) -> None:
        existing = getattr(self, "move_fix_dialog", None)
        if existing is not None and existing.winfo_exists():
            existing.destroy()
        dialog = Toplevel(self.root)
        self.move_fix_dialog = dialog
        dialog.title("Check all entries for errors")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("560x480")
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        canvas = Canvas(body, highlightthickness=0, borderwidth=0)
        scroll = ttk.Scrollbar(body, orient=VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill=Y)
        form = ttk.Frame(canvas, padding=(0, 0, 8, 0))
        form_window = canvas.create_window((0, 0), window=form, anchor="nw")

        def sync_scroll(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfigure(form_window, width=max(1, canvas.winfo_width()))

        form.bind("<Configure>", sync_scroll)
        canvas.bind("<Configure>", sync_scroll)
        dialog.move_fix_form = form
        dialog.move_fix_scope = "pokemon"
        dialog.move_fix_owner = ""
        dialog.move_fix_all = True
        buttons = ttk.Frame(dialog, padding=(10, 0, 10, 10))
        buttons.pack(fill=X)
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side=RIGHT)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self._theme_window(dialog)
        self._fill_all_pokemon_error_dialog(dialog)

    def _fill_all_pokemon_error_dialog(self, dialog) -> None:
        form = dialog.move_fix_form
        for child in form.winfo_children():
            child.destroy()
        results = []
        for row in self._pokemon_catalog:
            species = row["species"]
            flags = list(row.get("review_flags") or [])
            issues = self._pending_move_fixes("pokemon", species)
            if flags or issues:
                results.append({"species": species, "flags": flags, "issues": issues})
        if not results:
            dialog.destroy()
            self.status_var.set("No Pokémon errors left to fix.")
            return
        ttk.Label(
            form,
            text="These Pokémon need review. Accept a suggestion, decline it, or type the correct move.",
            wraplength=500,
            justify=LEFT,
        ).pack(anchor="w")
        for result in results:
            block = ttk.Frame(form, padding=(0, 12, 0, 0))
            block.pack(fill=X)
            ttk.Label(block, text=result["species"]).pack(anchor="w")
            if result["flags"]:
                ttk.Label(block, text="; ".join(result["flags"]), wraplength=500, justify=LEFT).pack(anchor="w")
            for issue in result["issues"]:
                move_block = ttk.Frame(block, padding=(12, 6, 0, 0))
                move_block.pack(fill=X)
                ttk.Label(move_block, text=f"Scanned move: {issue['word']}").pack(anchor="w")
                suggestions = issue.get("suggestions") or []
                if suggestions:
                    ttk.Label(move_block, text="Suggestions: " + ", ".join(suggestions)).pack(anchor="w")
                else:
                    ttk.Label(move_block, text="No close match. Type the correct move.").pack(anchor="w")
                choice = StringVar(value=issue.get("suggestion") or issue["word"])
                box = ttk.Combobox(move_block, textvariable=choice, values=suggestions, width=28)
                box.pack(anchor="w", pady=(4, 0), fill=X)
                actions = ttk.Frame(move_block)
                actions.pack(anchor="w", pady=(6, 0))
                ttk.Button(
                    actions,
                    text="Accept",
                    command=lambda owner=result["species"], current=issue["word"], picked=choice: self._accept_move_fix(
                        dialog, current, picked.get(), owner
                    ),
                ).pack(side=LEFT)
                ttk.Button(
                    actions,
                    text="Decline",
                    command=lambda owner=result["species"], current=issue["word"]: self._decline_move_fix(
                        dialog, current, owner
                    ),
                ).pack(side=LEFT, padx=(6, 0))
        self._theme_window(dialog)

    def _open_move_fix_dialog(self, scope: str, owner: str) -> None:
        issues = self._pending_move_fixes(scope, owner)
        if not issues:
            self.status_var.set("No misspelled moves to fix.")
            return
        existing = getattr(self, "move_fix_dialog", None)
        if existing is not None and existing.winfo_exists():
            existing.destroy()
        dialog = Toplevel(self.root)
        self.move_fix_dialog = dialog
        dialog.title("Check for Errors")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("520x420")
        body = ttk.Frame(dialog, padding=10)
        body.pack(fill=BOTH, expand=True)
        canvas = Canvas(body, highlightthickness=0, borderwidth=0)
        scroll = ttk.Scrollbar(body, orient=VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill=Y)
        form = ttk.Frame(canvas, padding=(0, 0, 8, 0))
        form_window = canvas.create_window((0, 0), window=form, anchor="nw")

        def sync_scroll(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfigure(form_window, width=max(1, canvas.winfo_width()))

        form.bind("<Configure>", sync_scroll)
        canvas.bind("<Configure>", sync_scroll)
        dialog.move_fix_form = form
        dialog.move_fix_scope = scope
        dialog.move_fix_owner = owner
        dialog.move_fix_all = False
        buttons = ttk.Frame(dialog, padding=(10, 0, 10, 10))
        buttons.pack(fill=X)
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side=RIGHT)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self._theme_window(dialog)
        self._fill_move_fix_dialog(dialog)

    def _fill_move_fix_dialog(self, dialog) -> None:
        form = dialog.move_fix_form
        for child in form.winfo_children():
            child.destroy()
        scope = dialog.move_fix_scope
        owner = dialog.move_fix_owner
        issues = self._pending_move_fixes(scope, owner)
        if not issues:
            dialog.destroy()
            self.status_var.set("No misspelled moves left to fix.")
            return
        ttk.Label(
            form,
            text="Accept a suggestion, decline it, or type the correct move.",
            wraplength=460,
            justify=LEFT,
        ).pack(anchor="w")
        for issue in issues:
            block = ttk.Frame(form, padding=(0, 10, 0, 0))
            block.pack(fill=X)
            ttk.Label(block, text=f"Scanned move: {issue['word']}").pack(anchor="w")
            suggestions = issue.get("suggestions") or []
            if suggestions:
                ttk.Label(block, text="Suggestions: " + ", ".join(suggestions)).pack(anchor="w")
            else:
                ttk.Label(block, text="No close match. Type the correct move.").pack(anchor="w")
            choice = StringVar(value=issue.get("suggestion") or issue["word"])
            box = ttk.Combobox(block, textvariable=choice, values=suggestions, width=28)
            box.pack(anchor="w", pady=(4, 0), fill=X)
            actions = ttk.Frame(block)
            actions.pack(anchor="w", pady=(6, 0))
            ttk.Button(
                actions,
                text="Accept",
                command=lambda current=issue["word"], picked=choice: self._accept_move_fix(dialog, current, picked.get()),
            ).pack(side=LEFT)
            ttk.Button(
                actions,
                text="Decline",
                command=lambda current=issue["word"]: self._decline_move_fix(dialog, current),
            ).pack(side=LEFT, padx=(6, 0))
        self._theme_window(dialog)

    def _accept_move_fix(self, dialog, old: str, new: str, owner: str | None = None) -> None:
        scope = dialog.move_fix_scope
        owner = owner or dialog.move_fix_owner
        replacement = " ".join(str(new or "").split())
        original = " ".join(str(old or "").split())
        if not replacement:
            messagebox.showwarning("Check for Errors", "Enter the correct move.", parent=dialog)
            return
        if replacement == original:
            self._decline_move_fix(dialog, original, owner)
            return
        try:
            owner = self._save_move_fix(scope, owner, original, replacement)
        except ValueError as exc:
            messagebox.showwarning("Check for Errors", str(exc), parent=dialog)
            return
        forget_declined_move_fix(self.conn, scope, owner, original)
        dialog.move_fix_owner = owner
        self._store_error_check(scope, owner)
        self._refresh_after_move_fix(scope, owner)
        self.status_var.set(f"Changed {original} to {replacement}.")
        if dialog.winfo_exists():
            if getattr(dialog, "move_fix_all", False):
                self._fill_all_pokemon_error_dialog(dialog)
            else:
                self._fill_move_fix_dialog(dialog)

    def _decline_move_fix(self, dialog, word: str, owner: str | None = None) -> None:
        scope = dialog.move_fix_scope
        owner = owner or dialog.move_fix_owner
        decline_move_fix(self.conn, scope, owner, word)
        self._store_error_check(scope, owner)
        self._refresh_after_move_fix(scope, owner)
        self.status_var.set(f"Kept {word}.")
        if dialog.winfo_exists():
            if getattr(dialog, "move_fix_all", False):
                self._fill_all_pokemon_error_dialog(dialog)
            else:
                self._fill_move_fix_dialog(dialog)

    def _save_move_fix(self, scope: str, owner: str, old: str, new: str) -> str:
        if scope == "pokemon":
            record = pokedex_record(self.conn, owner)
            if not pokedex_has_data(record):
                raise ValueError("No Pokédex scan is saved for this Pokémon.")
            save_pokedex_record(self.conn, owner, apply_pokemon_move_fix(record, old, new))
            return owner
        record = item_record(self.conn, owner)
        new_name, new_description = apply_item_move_fix(owner, record.get("description") or "", old, new)
        saved = owner
        if new_name != owner:
            saved = rename_item(self.conn, self.db_path, owner, new_name)
            record = item_record(self.conn, saved)
            _, new_description = apply_item_move_fix(saved, record.get("description") or "", old, new)
        save_item_record(
            self.conn,
            saved,
            description=new_description,
            thumbnail=record["thumbnail"],
            wiki_page=record["wiki_page"],
            category=record["category"],
            sell_value=record["sell_value"],
            shops=record["shops"],
            media_license=record.get("media_license") or "",
        )
        return saved

    def _refresh_after_move_fix(self, scope: str, owner: str) -> None:
        if scope == "pokemon":
            self._refresh_pokemon_tab()
            self.pokemon_choice.set(owner)
            self._show_selected_pokemon()
            self._refresh_drafts_tab()
            return
        self.item_choice.set(owner)
        self._refresh_items_tab()
        self._refresh_drafts_tab()
        self._show_selected_item()

    def _preview_selected_item(self) -> None:
        row = self._selected_item_row()
        if row is None:
            return
        record = item_record(self.conn, row["item"])
        snapshot = cached_item(self.conn, row["item"])
        current = ""
        if snapshot and snapshot.get("wikitext"):
            current = snapshot["wikitext"]
        item_type, wiki_category = publish_item_types(record["category"], current)
        proposed = item_page_text(
            row["item"],
            clean_description(record["description"]),
            item_type,
            record["sell_value"],
            record["shops"],
            item_image_name(row["item"], record["thumbnail"]),
            wiki_category,
            row.get("found_places") or [],
            row.get("battle_loot") or [],
            item_skill_unlocks(self.conn, row["item"]),
        )
        if current:
            proposed = keep_wiki_item_extras(proposed, current)
        elif snapshot and snapshot.get("missing"):
            current = "This page is not on the wiki yet."
        else:
            current = "Wiki text has not been checked yet. Use Wiki → Update wiki pages."
        self._show_preview_window(f"Wiki preview: {row['item']}", proposed, current, row["item"])

    def _preview_selected_pokemon(self) -> None:
        name = self.pokemon_choice.get()
        if not name:
            return
        entry = find_observations(self.conn, self.index)["pokemon"].get(name)
        if entry is None or (not entry["routes"] and not entry["battle"] and not entry.get("pokedex")):
            return
        snapshot = cached_item(self.conn, name)
        if snapshot is None:
            try:
                refresh_item_snapshots(self.conn, [name])
            except Exception as exc:  # noqa: BLE001 - show the failure in the window
                messagebox.showerror("Wiki preview", str(exc), parent=self.root)
                return
            snapshot = cached_item(self.conn, name)
        current = ""
        if snapshot and snapshot.get("wikitext"):
            current = snapshot["wikitext"]
        elif snapshot and snapshot.get("missing"):
            current = "This page is not on the wiki yet."
        else:
            current = "Wiki text has not been checked yet. Use Wiki → Update wiki pages."
        proposed = pokemon_update_text(
            current if snapshot and snapshot.get("wikitext") else "",
            name,
            entry["routes"],
            entry["battle"],
            entry.get("pokedex"),
            self.conn,
        )
        self._show_preview_window(f"Wiki preview: {name}", proposed, current, name)

    def _refresh_wiki_item_cache(self) -> None:
        self.status_var.set("Checking wiki item pages...")
        self.root.update_idletasks()
        try:
            titles = [row["item"] for row in confirmed_item_catalog(self.conn, self.index)]
            checked = refresh_item_snapshots(self.conn, titles)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Wiki item pages", str(exc))
            return
        self._refresh_items_tab()
        self.status_var.set(f"Checked {checked} wiki item pages.")

    def _refresh_drafts_tab(self) -> None:
        if not hasattr(self, "draft_tree"):
            return
        self._draft_catalog = draft_catalog(self.conn, self.index)
        kind = self.draft_kind.get()
        visible = [row for row in self._draft_catalog if kind in {"", "All drafts"} or row["kind"] == kind]
        labels = [f"{row['kind']}: {row['title']}" for row in visible]
        self.draft_box.configure(values=labels)
        self.draft_tree.delete(*self.draft_tree.get_children())
        for row in visible:
            iid = f"{row['kind']}|{row['title']}"
            self.draft_tree.insert("", END, iid=iid, values=(row["kind"], row["title"]))
        chosen = self.draft_choice.get()
        if chosen not in labels:
            chosen = labels[0] if labels else ""
            self.draft_choice.set(chosen)
        if chosen:
            self._show_selected_draft()
        else:
            self.draft_text.delete("1.0", END)

    def _selected_draft(self) -> dict | None:
        label = self.draft_choice.get()
        if ": " not in label:
            return None
        kind, title = label.split(": ", 1)
        for row in self._draft_catalog:
            if row["kind"] == kind and row["title"] == title:
                return row
        return None

    def _pick_draft_from_list(self, _event=None) -> None:
        if self._draft_syncing:
            return
        selected = self.draft_tree.selection()
        if not selected:
            return
        kind, title = selected[0].split("|", 1)
        label = f"{kind}: {title}"
        if label == self.draft_choice.get():
            return
        self.draft_choice.set(label)
        self._show_selected_draft()

    def _show_selected_draft(self) -> None:
        row = self._selected_draft()
        self.draft_text.delete("1.0", END)
        if row is None:
            return
        self.draft_text.insert("1.0", row["text"])
        iid = f"{row['kind']}|{row['title']}"
        if self.draft_tree.exists(iid) and self.draft_tree.selection() != (iid,):
            self._draft_syncing = True
            self.draft_tree.selection_set(iid)
            self.draft_tree.see(iid)
            self._draft_syncing = False

    def _copy_selected_draft(self) -> None:
        row = self._selected_draft()
        if row is None:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(row["text"])
        self.status_var.set(f"Copied the {row['kind']} draft for {row['title']}.")

    def _open_selected_draft(self) -> None:
        row = self._selected_draft()
        if row is None:
            return
        webbrowser.open("https://pokeforce.fandom.com/wiki/" + row["title"].replace(" ", "_"))

    def _show_preview_window(self, title: str, proposed: str, current: str, page: str) -> None:
        window = Toplevel(self.root)
        self._theme_window(window)
        window.title(title)
        window.geometry("900x640")
        panes = PanedWindow(window, orient=HORIZONTAL, sashwidth=8, sashpad=1, sashrelief="raised")
        panes.pack(fill=BOTH, expand=True, padx=8, pady=8)
        left = ttk.Frame(panes)
        right = ttk.Frame(panes)
        panes.add(left, stretch="always")
        panes.add(right, stretch="always")
        ttk.Label(left, text="Grabber draft").pack(anchor="w")
        proposed_box = Text(left, wrap=WORD)
        proposed_box.pack(fill=BOTH, expand=True)
        proposed_box.insert("1.0", proposed)
        ttk.Label(right, text="Current wiki text").pack(anchor="w")
        current_box = Text(right, wrap=WORD)
        current_box.pack(fill=BOTH, expand=True)
        current_box.insert("1.0", current or "No current wiki text to show.")
        buttons = ttk.Frame(window, padding=(8, 0, 8, 8))
        buttons.pack(fill=X)
        def copy_draft() -> None:
            self.root.clipboard_clear()
            self.root.clipboard_append(proposed)
            self.status_var.set(f"Copied the wiki draft for {page}.")
        ttk.Button(buttons, text="Copy draft", command=copy_draft).pack(side=LEFT)
        ttk.Button(
            buttons,
            text="Open wiki page",
            command=lambda: webbrowser.open("https://pokeforce.fandom.com/wiki/" + page.replace(" ", "_")),
        ).pack(side=LEFT, padx=(8, 0))
        ttk.Button(buttons, text="Close", command=window.destroy).pack(side=RIGHT)

    def wiki_login(self) -> bool:
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Wiki login")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        result = {"ok": False}
        user_var = StringVar(value=saved_username())
        pass_var = StringVar()
        note_var = StringVar(
            value="Fandom does not accept a Google password or your normal wiki password here. Create a bot password, then sign in with that."
        )

        body = ttk.Frame(dialog, padding=12)
        body.pack(fill=BOTH, expand=True)
        ttk.Label(
            body,
            text="Sign in on the wiki with Google first. Then open Bot passwords, create a password named Grabber, and copy the generated username and password. The username looks like YourName@Grabber. Edits still show under your wiki name. The grabber will not publish as BarronDevWorksBot.",
            wraplength=460,
            justify=LEFT,
        ).pack(anchor="w")
        ttk.Label(body, text="Bot username").pack(anchor="w", pady=(10, 0))
        ttk.Entry(body, textvariable=user_var, width=46).pack(fill=X, pady=(4, 0))
        ttk.Label(body, text="Bot password").pack(anchor="w", pady=(8, 0))
        ttk.Entry(body, textvariable=pass_var, width=46, show="*").pack(fill=X, pady=(4, 0))
        ttk.Label(body, textvariable=note_var, wraplength=460, justify=LEFT).pack(anchor="w", pady=(8, 0))

        buttons = ttk.Frame(body)
        buttons.pack(fill=X, pady=(12, 0))

        def cancel() -> None:
            dialog.destroy()

        def accept() -> None:
            username = user_var.get().strip()
            password = pass_var.get()
            if reserved_account(username):
                note_var.set(
                    "The grabber will not publish as BarronDevWorksBot. Sign in with your own wiki account's bot password."
                )
                return
            try:
                wiki = Wiki()
                signed_in = wiki.login(username, password)
                save_login(username, password)
            except Exception as exc:  # noqa: BLE001 - show the failure in the dialog
                note_var.set(str(exc))
                return
            result["ok"] = True
            self.status_var.set(f"Wiki login saved for {signed_in}.")
            dialog.destroy()

        def open_bot_passwords() -> None:
            webbrowser.open("https://pokeforce.fandom.com/wiki/Special:BotPasswords")

        ttk.Button(buttons, text="Open bot passwords", command=open_bot_passwords).pack(side=LEFT)
        ttk.Button(buttons, text="Cancel", command=cancel).pack(side=RIGHT)
        ttk.Button(buttons, text="Sign in", command=accept).pack(side=RIGHT, padx=(0, 8))
        dialog.bind("<Return>", lambda _event: accept())
        dialog.bind("<Escape>", lambda _event: cancel())
        dialog.protocol("WM_DELETE_WINDOW", cancel)
        dialog.wait_window()
        return bool(result["ok"])

    def wiki_logout(self) -> None:
        clear_login()
        self.status_var.set("Wiki login cleared on this computer.")

    def publish_wiki(self) -> None:
        if self._publish_busy:
            return
        username = saved_username()
        if not username:
            if not self.wiki_login():
                return
            username = saved_username()
        if not username:
            return
        try:
            plan = plan_publish(self.conn, self.index)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Publish wiki changes", str(exc), parent=self.root)
            return
        creates = plan.get("creates") or []
        updates = plan.get("updates") or []
        shop_creates = plan.get("shop_creates") or []
        shop_updates = plan.get("shop_updates") or []
        location_updates = plan.get("location_updates") or []
        pokemon_updates = plan.get("pokemon_updates") or []
        skill_creates = plan.get("skill_creates") or []
        skill_updates = plan.get("skill_updates") or []
        skills_updates = plan.get("skills_updates") or []
        move_creates = plan.get("move_creates") or []
        move_updates = plan.get("move_updates") or []
        skips = plan.get("skips") or []
        if not creates and not updates and not shop_creates and not shop_updates and not location_updates and not pokemon_updates and not skill_creates and not skill_updates and not skills_updates and not move_creates and not move_updates:
            messagebox.showinfo(
                "Publish wiki changes",
                "No wiki pages are ready to create or update.\n"
                f"{len(skips)} page" + ("s were" if len(skips) != 1 else " was") + " skipped.",
                parent=self.root,
            )
            return
        chosen = self._choose_publish_plan(plan, username)
        if chosen is None:
            return
        self._publish_busy = True
        self.publish_button.configure(state="disabled")
        total = publish_total(chosen)
        self._show_publish_progress(0, total)
        threading.Thread(target=self._publish_wiki_worker, args=(chosen,), daemon=True).start()

    def _choose_publish_plan(self, plan: dict, username: str) -> dict | None:
        """Let the editor check which ready wiki pages to publish."""
        groups = (
            ("creates", "Create item pages"),
            ("updates", "Update item pages"),
            ("shop_creates", "Create shop pages"),
            ("shop_updates", "Update shop pages"),
            ("location_updates", "Update location pages"),
            ("pokemon_updates", "Replace Pokémon pages"),
            ("skills_updates", "Update Skills page"),
            ("skill_creates", "Create skill pages"),
            ("skill_updates", "Update skill pages"),
            ("move_creates", "Create move pages"),
            ("move_updates", "Update move pages"),
        )
        categories = (
            ("Items", ("creates", "updates")),
            ("Shops", ("shop_creates", "shop_updates")),
            ("Locations", ("location_updates",)),
            ("Pokémon", ("pokemon_updates",)),
            ("Skills", ("skills_updates", "skill_creates", "skill_updates")),
            ("Moves", ("move_creates", "move_updates")),
        )
        heading_for = {key: heading for key, heading in groups}
        dialog = Toplevel(self.root)
        self._theme_window(dialog)
        dialog.title("Publish wiki changes")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("560x640")
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill=BOTH, expand=True)
        hold_var = BooleanVar(value=hold_back_spoilers(self.conn))
        spoiler_map = plan.get("spoilers") or {}
        spoiler_names = {
            (key, str(name).casefold())
            for key, names in spoiler_map.items()
            for name in names
        }
        ttk.Checkbutton(
            body,
            text="Hold back spoilers",
            variable=hold_var,
        ).pack(anchor="w")
        ttk.Label(
            body,
            text=(
                "On by default. Imported or starter data you have not encountered stays unchecked, "
                "so it is not published unless you select that page yourself. "
                "Items, Pokémon, and moves logged in game are no longer spoilers and can publish. Skills are not spoilers."
            ),
            wraplength=520,
            justify=LEFT,
        ).pack(anchor="w", pady=(2, 8))
        ttk.Label(
            body,
            text=(
                f"Publish grabber finds to the wiki as {username}. "
                "Those edits will be listed under that wiki account. "
                "Check a category to include its pages, or open the category to pick individual pages."
            ),
            wraplength=520,
            justify=LEFT,
        ).pack(anchor="w")
        ttk.Label(
            body,
            text=(
                "Existing shop inventory pages stay unchanged. "
                "Location pages keep their existing text. "
                "Pokémon pages keep the PokémonBox and usual layout, filled with the grabber's scanned details, routes, and battle loot. "
                "The Skills page keeps its Skill System and leaderboard sections. "
                "A new item or skill picture is uploaded only with the Information box and a Screenshot license for skill icons."
            ),
            wraplength=520,
            justify=LEFT,
        ).pack(anchor="w", pady=(6, 8))

        list_frame = ttk.Frame(body)
        list_frame.pack(fill=BOTH, expand=True)
        canvas = Canvas(list_frame, highlightthickness=0, borderwidth=0)
        scroll = ttk.Scrollbar(list_frame, orient=VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill=Y)
        checks = ttk.Frame(canvas)
        canvas_window = canvas.create_window((0, 0), window=checks, anchor="nw")
        selected: dict[tuple[str, str], bool] = {}
        page_vars: dict[tuple[str, str], BooleanVar] = {}
        category_vars: dict[str, BooleanVar] = {}
        category_boxes: dict[str, ttk.Frame] = {}
        category_open: dict[str, bool] = {}
        category_buttons: dict[str, ttk.Button] = {}

        def sync_scroll(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfigure(canvas_window, width=canvas.winfo_width())

        def scroll_list(event) -> None:
            canvas.yview_scroll(int(-event.delta / 120), "units")

        checks.bind("<Configure>", sync_scroll)
        canvas.bind("<Configure>", sync_scroll)
        canvas.bind("<Enter>", lambda _event: canvas.bind_all("<MouseWheel>", scroll_list))
        canvas.bind("<Leave>", lambda _event: canvas.unbind_all("<MouseWheel>"))

        def is_spoiler_page(key: str, name: str) -> bool:
            return (key, str(name).casefold()) in spoiler_names

        def category_pages(keys: tuple[str, ...]) -> list[tuple[str, str]]:
            pages = []
            for key in keys:
                for name in plan.get(key) or []:
                    pages.append((key, name))
            return pages

        def refresh_category(label: str, keys: tuple[str, ...]) -> None:
            pages = category_pages(keys)
            if not pages:
                return
            relevant = [
                (key, name)
                for key, name in pages
                if not (hold_var.get() and is_spoiler_page(key, name))
            ]
            if not relevant:
                category_vars[label].set(False)
                return
            category_vars[label].set(all(selected.get((key, name)) for key, name in relevant))

        def set_page(key: str, name: str, value: bool) -> None:
            selected[(key, name)] = value
            var = page_vars.get((key, name))
            if var is not None:
                var.set(value)

        def fill_category(label: str, keys: tuple[str, ...]) -> None:
            box = category_boxes[label]
            for child in box.winfo_children():
                child.destroy()
            for key in keys:
                names = plan.get(key) or []
                if not names:
                    continue
                ttk.Label(box, text=f"{heading_for[key]} ({len(names)})").pack(anchor="w", pady=(6, 2))
                for name in names:
                    spoiler = is_spoiler_page(key, name)
                    var = BooleanVar(value=bool(selected.get((key, name))))
                    page_vars[(key, name)] = var
                    text = f"{name} (spoiler)" if spoiler else name
                    ttk.Checkbutton(
                        box,
                        text=text,
                        variable=var,
                        command=lambda page_key=key, page_name=name, page_var=var, category=label, group=keys: (
                            selected.__setitem__((page_key, page_name), bool(page_var.get())),
                            refresh_category(category, group),
                        ),
                    ).pack(anchor="w")
            sync_scroll()

        def toggle_category_pages(label: str, keys: tuple[str, ...]) -> None:
            opening = not category_open.get(label)
            category_open[label] = opening
            if opening:
                fill_category(label, keys)
                category_boxes[label].pack(fill=X, padx=(18, 0), pady=(0, 4))
                category_buttons[label].configure(text="Hide pages")
            else:
                category_boxes[label].pack_forget()
                category_buttons[label].configure(text="Show pages")
                for key, name in category_pages(keys):
                    page_vars.pop((key, name), None)
            sync_scroll()

        def set_category(label: str, keys: tuple[str, ...], value: bool) -> None:
            for key, name in category_pages(keys):
                if value and hold_var.get() and is_spoiler_page(key, name):
                    set_page(key, name, False)
                    continue
                set_page(key, name, value)
            refresh_category(label, keys)

        for label, keys in categories:
            pages = category_pages(keys)
            if not pages:
                continue
            for key, name in pages:
                selected[(key, name)] = not (hold_var.get() and is_spoiler_page(key, name))
            row = ttk.Frame(checks)
            row.pack(fill=X, pady=(8, 0))
            category_vars[label] = BooleanVar(value=False)
            ttk.Checkbutton(
                row,
                text=f"{label} ({len(pages)})",
                variable=category_vars[label],
                command=lambda category=label, group=keys: set_category(
                    category, group, bool(category_vars[category].get())
                ),
            ).pack(side=LEFT)
            category_buttons[label] = ttk.Button(
                row,
                text="Show pages",
                command=lambda category=label, group=keys: toggle_category_pages(category, group),
            )
            category_buttons[label].pack(side=RIGHT)
            category_boxes[label] = ttk.Frame(checks)
            category_open[label] = False
            refresh_category(label, keys)

        skips = plan.get("skips") or []
        ttk.Label(
            body,
            text=f"Skip {len(skips)} page" + ("s" if len(skips) != 1 else "") + ", including pages that still need review or are custom articles.",
            wraplength=520,
            justify=LEFT,
        ).pack(anchor="w", pady=(8, 0))

        result: dict[str, dict | None] = {"plan": None}

        def apply_hold() -> None:
            set_hold_back_spoilers(self.conn, bool(hold_var.get()))
            if hold_var.get():
                for key, name in list(selected):
                    if is_spoiler_page(key, name):
                        set_page(key, name, False)
            for label, keys in categories:
                if label in category_vars:
                    refresh_category(label, keys)

        def set_all(value: bool) -> None:
            for key, name in list(selected):
                if value and hold_var.get() and is_spoiler_page(key, name):
                    set_page(key, name, False)
                    continue
                set_page(key, name, value)
            for label, keys in categories:
                if label in category_vars:
                    refresh_category(label, keys)

        hold_var.trace_add("write", lambda *_args: apply_hold())

        def cancel() -> None:
            canvas.unbind_all("<MouseWheel>")
            dialog.destroy()

        def accept() -> None:
            chosen = {
                "creates": [],
                "updates": [],
                "shop_creates": [],
                "shop_updates": [],
                "location_updates": [],
                "pokemon_updates": [],
                "skill_creates": [],
                "skill_updates": [],
                "skills_updates": [],
                "move_creates": [],
                "move_updates": [],
                "skips": skips,
            }
            for key, name in selected:
                if selected[(key, name)]:
                    chosen[key].append(name)
            if not any(chosen[key] for key, _heading in groups):
                messagebox.showinfo("Publish wiki changes", "Check at least one page to publish.", parent=dialog)
                return
            result["plan"] = chosen
            canvas.unbind_all("<MouseWheel>")
            dialog.destroy()

        buttons = ttk.Frame(body)
        buttons.pack(fill=X, pady=(10, 0))
        ttk.Button(buttons, text="Select all", command=lambda: set_all(True)).pack(side=LEFT)
        ttk.Button(buttons, text="Select none", command=lambda: set_all(False)).pack(side=LEFT, padx=(6, 0))
        ttk.Button(buttons, text="Cancel", command=cancel).pack(side=RIGHT)
        ttk.Button(buttons, text="Publish selected", command=accept).pack(side=RIGHT, padx=(0, 8))
        dialog.bind("<Escape>", lambda _event: cancel())
        dialog.protocol("WM_DELETE_WINDOW", cancel)
        dialog.wait_window()
        return result["plan"]

    def _publish_wiki_worker(self, plan: dict) -> None:
        error = ""
        result = None
        conn = None
        try:
            from grabber.store import connect

            conn = connect(self.db_path)
            result = publish_plan(conn, plan, dry_run=False, progress=self._queue_publish_progress)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            error = str(exc)
        finally:
            if conn is not None:
                conn.close()
        self.root.after(0, lambda: self._finish_publish(result, error))

    def _queue_publish_progress(self, done: int, total: int, current: str = "") -> None:
        self.root.after(0, lambda: self._show_publish_progress(done, total, current))

    def _show_publish_progress(self, done: int, total: int, current: str = "") -> None:
        percent = int(round((done / total) * 100)) if total else 100
        text = f"Publishing wiki item pages... {done} of {total} completed. {percent}%"
        if current and done < total:
            text = f"Publishing wiki item pages... {current}. {done} of {total} completed. {percent}%"
        self.status_var.set(text)

    def _finish_publish(self, result: dict | None, error: str) -> None:
        self._publish_busy = False
        self.publish_button.configure(state="normal")
        if error:
            messagebox.showerror("Publish wiki changes", error, parent=self.root)
            self.status_var.set(error)
            return
        created = (result or {}).get("created") or []
        updated = (result or {}).get("updated") or []
        shop_created = (result or {}).get("shop_created") or []
        shop_updated = (result or {}).get("shop_updated") or []
        location_updated = (result or {}).get("location_updated") or []
        pokemon_updated = (result or {}).get("pokemon_updated") or []
        skill_created = (result or {}).get("skill_created") or []
        skill_updated = (result or {}).get("skill_updated") or []
        skills_updated = (result or {}).get("skills_updated") or []
        move_created = (result or {}).get("move_created") or []
        move_updated = (result or {}).get("move_updated") or []
        self._refresh_items_tab()
        self._refresh_pokemon_tab()
        self._refresh_moves_tab()
        self._refresh_drafts_tab()
        self.status_var.set(
            f"Published {len(created)} new item page" + ("s" if len(created) != 1 else "")
            + f", updated {len(updated)} item page" + ("s" if len(updated) != 1 else "")
            + f", created {len(shop_created)} shop page" + ("s" if len(shop_created) != 1 else "")
            + f", updated {len(shop_updated)} shop page" + ("s" if len(shop_updated) != 1 else "")
            + f", {len(location_updated)} location page" + ("s" if len(location_updated) != 1 else "")
            + f", {len(pokemon_updated)} Pokémon page" + ("s" if len(pokemon_updated) != 1 else "")
            + f", {len(skills_updated)} Skills page" + ("s" if len(skills_updated) != 1 else "")
            + f", created {len(skill_created)} skill page" + ("s" if len(skill_created) != 1 else "")
            + f", updated {len(skill_updated)} skill page" + ("s" if len(skill_updated) != 1 else "")
            + f", created {len(move_created)} move page" + ("s" if len(move_created) != 1 else "")
            + f", and updated {len(move_updated)} move page" + ("s" if len(move_updated) != 1 else "") + "."
        )

    def _window_hwnd(self, window) -> int:
        import ctypes

        window.update_idletasks()
        hwnd = int(window.winfo_id())
        parent = ctypes.windll.user32.GetParent(hwnd)
        return parent or hwnd

    def _apply_title_bar_theme(self, window=None) -> None:
        window = self.root if window is None else window
        try:
            import ctypes

            hwnd = self._window_hwnd(window)
            dark = self.dark_mode.get()
            immersive = ctypes.c_int(1 if dark else 0)
            dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
            if dwm(hwnd, 20, ctypes.byref(immersive), ctypes.sizeof(immersive)) != 0:
                dwm(hwnd, 19, ctypes.byref(immersive), ctypes.sizeof(immersive))
            if dark:
                caption = ctypes.c_int(0x000A0A0A)
                text = ctypes.c_int(0x00F5F5F5)
                border = ctypes.c_int(0x00797979)
            else:
                caption = ctypes.c_int(0xFFFFFFFF)
                text = ctypes.c_int(0xFFFFFFFF)
                border = ctypes.c_int(0xFFFFFFFF)
            dwm(hwnd, 35, ctypes.byref(caption), ctypes.sizeof(caption))
            dwm(hwnd, 36, ctypes.byref(text), ctypes.sizeof(text))
            dwm(hwnd, 34, ctypes.byref(border), ctypes.sizeof(border))
        except Exception:
            pass

    def _add_menu_button(self, menu_bar, text: str, menu: Menu) -> Menubutton:
        button = Menubutton(menu_bar, text=text, menu=menu, relief="flat", padx=8, pady=2)
        button.pack(side=LEFT)
        button.bind("<Button-1>", lambda event, current=button, popup=menu: self._open_menu(current, popup, event))
        self._theme_menu(menu)
        return button

    def _open_menu(self, button: Menubutton, menu: Menu, _event=None):
        button.focus_set()
        menu.tk_popup(
            button.winfo_rootx(),
            button.winfo_rooty() + button.winfo_height(),
        )
        return "break"

    def _theme_bg(self) -> str:
        return "#0A0A0A" if self.dark_mode.get() else (ttk.Style().lookup("TFrame", "background") or "#f0f0f0")

    def _theme_colors(self) -> dict[str, str]:
        if self.dark_mode.get():
            return {
                "bg": "#0A0A0A",
                "panel": "#0A0A0A",
                "fg": "#F5F5F5",
                "muted": "#C8C8C8",
                "entry": "#0A0A0A",
                "select": "#4C9BFE",
                "select_fg": "#0A0A0A",
                "border": "#797979",
                "tab": "#0A0A0A",
                "tab_active": "#1C1C1C",
                "button": "#1C1C1C",
            }
        return {
            "bg": "#f0f0f0",
            "panel": "#ffffff",
            "fg": "#000000",
            "muted": "#333333",
            "entry": "#ffffff",
            "select": "#0078d7",
            "select_fg": "#ffffff",
            "border": "#adadad",
            "tab": "#e1e1e1",
            "tab_active": "#ffffff",
            "button": "#e1e1e1",
        }

    def _style_notebook_tabs(self) -> None:
        style = ttk.Style()
        style.configure("TNotebook.Tab", padding=(48, 1), width=12, anchor="center")
        style.layout(
            "TNotebook.Tab",
            [
                (
                    "Notebook.tab",
                    {
                        "sticky": "nswe",
                        "children": [
                            (
                                "Notebook.padding",
                                {
                                    "side": "top",
                                    "sticky": "nswe",
                                    "children": [("Notebook.label", {"side": "top", "sticky": "", "expand": "1"})],
                                },
                            )
                        ],
                    },
                )
            ],
        )

    def _toggle_dark_mode(self) -> None:
        set_setting(self.conn, "dark_mode", "1" if self.dark_mode.get() else "0")
        self.conn.commit()
        self._apply_theme()
        self._theme_widget_tree(self.root)
        for menu in self._menus:
            self._theme_menu(menu)
        self.root.after(200, self._apply_title_bar_theme)
        for child in self.root.winfo_children():
            if child.winfo_class() == "Toplevel" and not self._is_tour_widget(child):
                self._theme_widget_tree(child)
                self._apply_title_bar_theme(child)
        if self.tour is not None:
            self.tour.refresh()

    def _apply_theme(self) -> None:
        colors = self._theme_colors()
        style = ttk.Style()
        if self.dark_mode.get():
            style.theme_use("clam")
        else:
            style.theme_use(self._native_theme)
        style.configure(".", background=colors["bg"], foreground=colors["fg"], fieldbackground=colors["entry"])
        style.configure("TFrame", background=colors["bg"])
        style.configure("TLabel", background=colors["bg"], foreground=colors["fg"])
        style.configure(
            "TButton",
            background=colors["button"],
            foreground=colors["fg"],
            focuscolor=colors["button"],
            bordercolor=colors["border"],
            lightcolor=colors["border"],
            darkcolor=colors["border"],
        )
        style.map(
            "TButton",
            background=[("active", colors["tab_active"]), ("pressed", colors["tab_active"])],
            foreground=[("active", colors["fg"]), ("pressed", colors["fg"])],
        )
        style.configure(
            "TCheckbutton",
            background=colors["bg"],
            foreground=colors["fg"],
            focuscolor=colors["bg"],
            indicatorbackground=colors["entry"],
            indicatorforeground=colors["fg"],
        )
        style.map(
            "TCheckbutton",
            background=[
                ("active", colors["bg"]),
                ("focus", colors["bg"]),
                ("selected", colors["bg"]),
                ("!disabled", colors["bg"]),
            ],
            foreground=[
                ("active", colors["fg"]),
                ("focus", colors["fg"]),
                ("selected", colors["fg"]),
                ("!disabled", colors["fg"]),
            ],
            indicatorbackground=[("selected", colors["select"]), ("!selected", colors["entry"])],
        )
        style.configure(
            "TRadiobutton",
            background=colors["bg"],
            foreground=colors["fg"],
            focuscolor=colors["bg"],
            indicatorbackground=colors["entry"],
        )
        style.map(
            "TRadiobutton",
            background=[("active", colors["bg"]), ("focus", colors["bg"]), ("!disabled", colors["bg"])],
            foreground=[("active", colors["fg"]), ("focus", colors["fg"]), ("!disabled", colors["fg"])],
        )
        style.configure("TLabelframe", background=colors["bg"], foreground=colors["fg"], bordercolor=colors["border"])
        style.configure("TLabelframe.Label", background=colors["bg"], foreground=colors["fg"])
        style.configure(
            "TEntry",
            fieldbackground=colors["entry"],
            foreground=colors["fg"],
            insertcolor=colors["fg"],
            bordercolor=colors["border"],
            lightcolor=colors["border"],
            darkcolor=colors["border"],
        )
        style.map(
            "TEntry",
            fieldbackground=[("readonly", colors["entry"]), ("!disabled", colors["entry"])],
            foreground=[("readonly", colors["fg"]), ("!disabled", colors["fg"])],
        )
        style.configure(
            "TCombobox",
            fieldbackground=colors["entry"],
            foreground=colors["fg"],
            background=colors["tab"],
            arrowcolor=colors["fg"],
            insertcolor=colors["fg"],
            bordercolor=colors["border"],
            lightcolor=colors["border"],
            darkcolor=colors["border"],
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", colors["entry"]), ("!disabled", colors["entry"])],
            foreground=[("readonly", colors["fg"]), ("!disabled", colors["fg"])],
            selectbackground=[("readonly", colors["select"])],
            selectforeground=[("readonly", colors["select_fg"])],
            background=[("readonly", colors["tab"]), ("active", colors["tab_active"])],
        )
        style.configure("TNotebook", background=colors["bg"], borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=colors["tab"],
            foreground=colors["fg"],
            padding=(48, 1),
            width=12,
            bordercolor=colors["border"],
            lightcolor=colors["border"],
            darkcolor=colors["border"],
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", colors["tab_active"]), ("active", colors["tab_active"])],
            foreground=[("selected", colors["fg"])],
            padding=[("selected", (48, 1))],
        )
        self._style_notebook_tabs()
        style.configure(
            "Treeview",
            background=colors["panel"],
            fieldbackground=colors["panel"],
            foreground=colors["fg"],
            bordercolor=colors["border"],
            lightcolor=colors["border"],
            darkcolor=colors["border"],
        )
        style.map(
            "Treeview",
            background=[("selected", colors["select"])],
            foreground=[("selected", colors["select_fg"]), ("!selected", colors["fg"])],
        )
        style.configure("Treeview.Heading", background=colors["tab"], foreground=colors["fg"])
        style.map("Treeview.Heading", background=[("active", colors["tab_active"])])
        style.configure("TScrollbar", background=colors["tab"], troughcolor=colors["bg"], bordercolor=colors["border"])
        style.configure("TSeparator", background=colors["border"])
        style.configure("TPanedwindow", background=colors["bg"])
        self.root.configure(bg=colors["bg"])
        self._apply_title_bar_theme()
        self.root.option_add("*Text.Background", colors["panel"])
        self.root.option_add("*Text.Foreground", colors["fg"])
        self.root.option_add("*Text.InsertBackground", colors["fg"])
        self.root.option_add("*Text.SelectBackground", colors["select"])
        self.root.option_add("*Text.SelectForeground", colors["select_fg"])
        self.root.option_add("*Canvas.Background", colors["bg"])
        self.root.option_add("*Menu.Background", colors["panel"])
        self.root.option_add("*Menu.Foreground", colors["fg"])
        self.root.option_add("*Menu.ActiveBackground", colors["select"])
        self.root.option_add("*Menu.ActiveForeground", colors["select_fg"])
        self.root.option_add("*Menu.SelectColor", colors["fg"])
        self.root.option_add("*Listbox.Background", colors["panel"])
        self.root.option_add("*Listbox.Foreground", colors["fg"])
        self.root.option_add("*Listbox.SelectBackground", colors["select"])
        self.root.option_add("*Listbox.SelectForeground", colors["select_fg"])

    def _theme_menu(self, menu: Menu) -> None:
        colors = self._theme_colors()
        menu.configure(
            background=colors["panel"],
            foreground=colors["fg"],
            activebackground=colors["select"],
            activeforeground=colors["select_fg"],
            selectcolor=colors["fg"],
        )

    def _theme_window(self, window) -> None:
        window.configure(bg=self._theme_bg())
        self._theme_widget_tree(window)
        window.after_idle(lambda: self._theme_widget_tree(window))
        window.after(50, lambda current=window: self._apply_title_bar_theme(current))

    def _is_tour_widget(self, widget) -> bool:
        overlay = None if self.tour is None else self.tour.overlay
        if overlay is None:
            return False
        current = widget
        while current is not None:
            if current is overlay:
                return True
            current = getattr(current, "master", None)
        return False

    def _theme_widget_tree(self, widget) -> None:
        if self._is_tour_widget(widget):
            return
        colors = self._theme_colors()
        kind = widget.winfo_class()
        try:
            if kind in {"Text"}:
                widget.configure(
                    background=colors["panel"],
                    foreground=colors["fg"],
                    insertbackground=colors["fg"],
                    selectbackground=colors["select"],
                    selectforeground=colors["select_fg"],
                    highlightbackground=colors["border"],
                )
            elif kind in {"Canvas", "Frame", "PanedWindow", "Toplevel", "Tk"}:
                widget.configure(background=colors["bg"])
            elif kind == "Menu":
                self._theme_menu(widget)
            elif kind == "Menubutton":
                widget.configure(
                    background=colors["bg"],
                    foreground=colors["fg"],
                    activebackground=colors["tab_active"],
                    activeforeground=colors["fg"],
                    highlightthickness=0,
                    relief="flat",
                )
        except Exception:
            pass
        for child in widget.winfo_children():
            self._theme_widget_tree(child)

    def _set_app_mode(self) -> None:
        mode = PLAYER_MODE if self.mode_var.get() == PLAYER_MODE else EDITOR_MODE
        set_setting(self.conn, "app_mode", mode)
        if mode == EDITOR_MODE:
            self._confirm_matching_rows()
        self._apply_app_mode()
        self.refresh()
        self._refresh_catalog_tabs()
        self._refresh_sheet()
        if mode == PLAYER_MODE:
            if journal_mode(self.conn):
                self.status_var.set("Journal mode shows only what you have encountered.")
            else:
                self.status_var.set("Wiki mode can show imported data you have not seen yet.")
        else:
            self.status_var.set("Editor mode keeps confirm, drafts, and wiki publishing.")

    def _set_journal_mode(self) -> None:
        set_player_view(self.conn, JOURNAL_MODE)
        set_hide_spoilers(self.conn, True)
        self.hide_spoilers_var.set(True)
        self.mode_var.set(PLAYER_MODE)
        self._set_app_mode()

    def _set_wiki_play_mode(self) -> None:
        set_player_view(self.conn, WIKI_MODE)
        self.mode_var.set(PLAYER_MODE)
        self._set_app_mode()

    def _toggle_hide_spoilers(self) -> None:
        hidden = bool(self.hide_spoilers_var.get())
        if journal_mode(self.conn) and not hidden:
            set_player_view(self.conn, WIKI_MODE)
            self.player_view_var.set(WIKI_MODE)
        set_hide_spoilers(self.conn, hidden)
        if journal_mode(self.conn):
            self.hide_spoilers_var.set(True)
            set_hide_spoilers(self.conn, True)
        self._refresh_catalog_tabs()
        if hide_unseen(self.conn):
            self.status_var.set("Hide Spoilers is on. Unseen items, Pokémon, and moves stay hidden.")
        else:
            self.status_var.set("Hide Spoilers is off. Imported and starter entries can show before you encounter them.")

    def _refresh_catalog_tabs(self) -> None:
        self._refresh_items_tab(rebuild=False)
        self._refresh_skills_tab()
        self._refresh_pokemon_tab(rebuild=False)
        self._refresh_moves_tab(rebuild=False)

    def _visible_skill_unlock(self, item: str) -> bool:
        name = " ".join(str(item or "").split())
        if not name or not hide_unseen(self.conn):
            return True
        known = self.conn.execute(
            "SELECT 1 FROM item_info WHERE item = ? COLLATE NOCASE",
            (name,),
        ).fetchone()
        if known is None:
            return True
        return visible_item(self.conn, name)

    def _set_picture_retention(self) -> None:
        key = self.retention_var.get()
        if key not in {"none", "1h", "1d", "3d"}:
            key = "1d"
            self.retention_var.set(key)
        set_setting(self.conn, "picture_retention", key)
        removed = self._expire_player_pictures(schedule=False)
        if player_mode(self.conn) and key == "none":
            self.status_var.set(f"Player pictures are not saved. Removed {removed}.")
        elif player_mode(self.conn):
            self.status_var.set(f"Player pictures are kept for {self._retention_label(key)}. Removed {removed}.")

    def _set_preserve_editor_photos(self) -> None:
        set_setting(self.conn, "preserve_editor_photos", "1" if self.preserve_editor_var.get() else "0")
        removed = self._expire_player_pictures(schedule=False)
        if self.preserve_editor_var.get():
            self.status_var.set("Editor photos are preserved in Player mode.")
        else:
            self.status_var.set(f"Editor photos can expire in Player mode. Removed {removed}.")

    def _retention_label(self, key: str) -> str:
        return {"none": "not saved", "1h": "1 hour", "1d": "1 day", "3d": "3 days"}.get(key, "1 day")

    def _apply_app_mode(self) -> None:
        player = player_mode(self.conn)
        self.mode_var.set(PLAYER_MODE if player else EDITOR_MODE)
        self.player_view_var.set(player_view(self.conn))
        if journal_mode(self.conn):
            self.hide_spoilers_var.set(True)
        else:
            self.hide_spoilers_var.set(hide_spoilers(self.conn))
        if player:
            self.publish_button.pack_forget()
            self.log_actions.pack_forget()
            if hasattr(self, "move_publish_button"):
                self.move_publish_button.pack_forget()
            try:
                self.notebook.hide(self.drafts_tab)
            except Exception:
                pass
            if self.notebook.tab(self.notebook.select(), "text") == "Drafts":
                self.notebook.select(0)
            self.status_filter.set("all")
        else:
            if not self.publish_button.winfo_ismapped():
                self.publish_button.pack(side=LEFT, before=self.tour_button)
            if not self.log_actions.winfo_ismapped():
                self.log_actions.pack(fill=X, before=self.note_form)
            if hasattr(self, "move_publish_button") and not self.move_publish_button.winfo_ismapped():
                self.move_publish_button.pack(side=LEFT, padx=(6, 0))
            try:
                self.notebook.add(self.drafts_tab, text="Drafts")
            except Exception:
                pass
        self._fill_wiki_menu()
        self._expire_player_pictures(schedule=False)

    def _fill_wiki_menu(self) -> None:
        self.wiki_menu.delete(0, "end")
        self.wiki_menu.add_command(label="Update wiki pages", command=self.download_pages)
        self.wiki_menu.add_command(label="Import from Wiki", command=self.import_from_wiki)
        if not player_mode(self.conn):
            self.wiki_menu.add_command(label="Publish wiki changes", command=self.publish_wiki)
            self.wiki_menu.add_command(label="Send confirmed logs", command=self.send_confirmed)
            self.wiki_menu.add_separator()
            self.wiki_menu.add_command(label="Wiki login", command=self.wiki_login)
            self.wiki_menu.add_command(label="Wiki logout", command=self.wiki_logout)
        self._theme_menu(self.wiki_menu)

    def _expire_player_pictures(self, schedule: bool = True) -> int:
        removed = 0
        if not self._closing and player_mode(self.conn):
            removed = expire_player_pictures(
                self.conn,
                self.db_path.parent / "screenshots",
                self.db_path,
            )
        if schedule and not self._closing:
            self.root.after(60000, self._expire_player_pictures)
        return removed

    def start_tour(self) -> None:
        if self.tour is not None and self.tour.active:
            self.tour.lift()
            return
        self.tour = TourGuide(self)
        self.tour.start()

    def select_tab(self, title: str) -> None:
        for tab_id in self.notebook.tabs():
            if self.notebook.tab(tab_id, "text") == title:
                self.notebook.select(tab_id)
                return

    def tour_target(self, name: str):
        return getattr(self, name, None)

    def _usable_window_geometry(self, value: str) -> str:
        match = re.fullmatch(r"(\d+)x(\d+)((?:[+-]\d+){2})?", (value or "").strip())
        if match is None:
            return ""
        width = int(match.group(1))
        height = int(match.group(2))
        if width < 640 or height < 480:
            return ""
        place = match.group(3) or ""
        return f"{width}x{height}{place}"

    def _finish_window_geometry(self) -> None:
        if self._closing:
            return
        self._restore_window_geometry()
        self._geometry_ready = True

    def _restore_window_geometry(self) -> None:
        saved = self._usable_window_geometry(get_setting(self.conn, "window_geometry", ""))
        geometry = saved or "1180x900"
        try:
            self.root.geometry(geometry)
            if get_setting(self.conn, "window_state", "") == "zoomed":
                self.root.state("zoomed")
        except Exception:
            self.root.geometry("1180x900")
        self._window_geometry = geometry

    def _on_root_configure(self, event) -> None:
        if event.widget is not self.root or self._closing or not self._geometry_ready:
            return
        if self._geometry_save_after is not None:
            try:
                self.root.after_cancel(self._geometry_save_after)
            except Exception:
                pass
        self._geometry_save_after = self.root.after(400, self._save_window_geometry)

    def _save_window_geometry(self) -> None:
        self._geometry_save_after = None
        if self._closing:
            return
        try:
            state = str(self.root.state() or "")
        except Exception:
            return
        if state == "zoomed":
            set_setting(self.conn, "window_state", "zoomed")
            if self._window_geometry:
                set_setting(self.conn, "window_geometry", self._window_geometry)
            return
        geometry = self._usable_window_geometry(self.root.geometry())
        if not geometry:
            return
        self._window_geometry = geometry
        set_setting(self.conn, "window_geometry", geometry)
        set_setting(self.conn, "window_state", "normal")

    def close(self) -> None:
        if self.tour is not None:
            self.tour.stop()
        if self._geometry_save_after is not None:
            try:
                self.root.after_cancel(self._geometry_save_after)
            except Exception:
                pass
            self._geometry_save_after = None
        self._save_window_geometry()
        self._save_item_split()
        self._save_pokemon_split()
        self._save_item_field_heights()
        self._closing = True
        self.item_scan_on = False
        self.skill_scan_on = False
        self.pokedex_scan_on = False
        self.watching.set("0")
        self.xp_watch.stop()
        if self.hotkey is not None:
            self.hotkey.stop()
            self.hotkey = None
        self._stop_scan_hotkeys()
        self.conn.close()
        self.root.destroy()


def _restart_command() -> tuple[list[str], str]:
    """Command and working folder that start this same grabber again."""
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


def _launch_restart(command: list[str], cwd: str) -> None:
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


def run_gui(db_path: Path, out_dir: Path, client: Path | None) -> None:
    root = Tk()
    GrabberApp(root, db_path, out_dir, client)
    root.mainloop()
