"""JavaScript bridge for the grabber web window."""

from __future__ import annotations

from grabber import web_actions
from grabber.web_session import WebSession


class GrabberApi:
    """Methods pywebview exposes as window.pywebview.api."""

    def __init__(self, session: WebSession):
        self._session = session

    def get_status(self) -> dict:
        return self._session.status()

    def list_logs(self, options: dict | None = None) -> list[dict]:
        return self._session.list_logs(options)

    def list_log_filters(self, options: dict | None = None) -> dict:
        return self._session.log_filters()

    def list_items(self, options: dict | None = None) -> list[dict]:
        return self._session.list_items(options)

    def list_shop_inventory(self, options: dict | None = None) -> dict:
        return self._session.list_shop_inventory(options)

    def list_map_notes(self, options: dict | None = None) -> dict:
        return self._session.list_map_notes(options)

    def save_map_note(self, options: dict | None = None) -> dict:
        return self._session.save_map_note(options)

    def delete_map_note(self, options: dict | None = None) -> dict:
        return self._session.delete_map_note(options)

    def list_map_pins(self, options: dict | None = None) -> dict:
        return self._session.list_map_pins(options)

    def save_map_pin(self, options: dict | None = None) -> dict:
        return self._session.save_map_pin(options)

    def delete_map_pin(self, options: dict | None = None) -> dict:
        return self._session.delete_map_pin(options)

    def list_map_traces(self, options: dict | None = None) -> dict:
        return self._session.list_map_traces(options)

    def save_map_trace(self, options: dict | None = None) -> dict:
        return self._session.save_map_trace(options)

    def delete_map_trace(self, options: dict | None = None) -> dict:
        return self._session.delete_map_trace(options)

    def get_item(self, name: str) -> dict:
        return self._session.get_item(name)

    def wiki_pages(self, options: dict | None = None) -> list[str]:
        return self._session.wiki_pages(options)

    def wiki_page_hint(self, options: dict | None = None) -> dict:
        return self._session.wiki_page_hint(options)

    def list_skills(self, options: dict | None = None) -> list[dict]:
        return self._session.list_skills(options)

    def get_skill(self, name: str) -> dict:
        return self._session.get_skill(name)

    def list_crafts(self, options: dict | None = None) -> list[dict]:
        return self._session.list_crafts(options)

    def get_craft(self, name: str) -> dict:
        return self._session.get_craft(name)

    def list_pokemon(self, options: dict | None = None) -> list[dict]:
        return self._session.list_pokemon(options)

    def get_pokemon(self, name: str) -> dict:
        return self._session.get_pokemon(name)

    def save_pokemon_spawn_note(self, options: dict | None = None) -> dict:
        return web_actions.save_pokemon_spawn_note(self._session, options)

    def add_pokemon_note(self, options: dict | None = None) -> dict:
        return web_actions.add_pokemon_note(self._session, options)

    def save_pokemon_note(self, options: dict | None = None) -> dict:
        return web_actions.save_pokemon_note(self._session, options)

    def delete_pokemon_note(self, options: dict | None = None) -> dict:
        return web_actions.delete_pokemon_note(self._session, options)

    def list_training(self, options: dict | None = None) -> dict:
        return self._session.list_training(options)

    def get_training(self, options: dict | None = None) -> dict:
        return self._session.get_training(options)

    def save_training(self, options: dict | None = None) -> dict:
        return self._session.save_training(options)

    def list_shunts(self, options: dict | None = None) -> list[dict]:
        return self._session.list_shunts(options)

    def get_shunt(self, name: str) -> dict:
        return self._session.get_shunt(name)

    def start_shunt(self, options: dict | None = None) -> dict:
        return web_actions.start_shunt(self._session, options)

    def delete_shunt(self, options: dict | None = None) -> dict:
        return web_actions.delete_shunt(self._session, options)

    def stop_shunt(self, options: dict | None = None) -> dict:
        return web_actions.stop_shunt(self._session, options)

    def adjust_shunt(self, options: dict | None = None) -> dict:
        return web_actions.adjust_shunt(self._session, options)

    def list_moves(self, options: dict | None = None) -> list[dict]:
        return self._session.list_moves(options)

    def get_move(self, name: str) -> dict:
        return self._session.get_move(name)

    def list_abilities(self, options: dict | None = None) -> list[dict]:
        return self._session.list_abilities(options)

    def get_ability(self, name: str) -> dict:
        return self._session.get_ability(name)

    def list_locations(self, options: dict | None = None) -> list[dict]:
        return self._session.list_locations(options)

    def list_drafts(self, options: dict | None = None) -> list[dict]:
        return self._session.list_drafts(options)

    def search_all(self, query: str) -> dict:
        return self._session.search_all(query)

    def get_settings(self) -> dict:
        return self._session.settings()

    def set_watching(self, options: dict | None = None) -> dict:
        options = options or {}
        return self._session.set_watching(bool(options.get("enabled", True)))

    def set_watch_xp(self, options: dict | None = None) -> dict:
        options = options or {}
        return self._session.set_watch_xp(bool(options.get("enabled", True)))

    def get_event(self, options: dict | None = None) -> dict:
        return web_actions.get_event(self._session, options)

    def mark_events(self, options: dict | None = None) -> dict:
        return web_actions.mark_events(self._session, options)

    def delete_log_events(self, options: dict | None = None) -> dict:
        return web_actions.delete_log_events(self._session, options)

    def save_event(self, options: dict | None = None) -> dict:
        return web_actions.save_event(self._session, options)

    def add_note(self, options: dict | None = None) -> dict:
        return web_actions.add_note(self._session, options)

    def open_picture(self, options: dict | None = None) -> dict:
        return web_actions.open_picture(self._session, options)

    def clean_up_battles(self, options: dict | None = None) -> dict:
        return web_actions.clean_up_battles(self._session, options)

    def check_log_errors(self, options: dict | None = None) -> dict:
        return web_actions.check_log_errors(self._session, options)

    def apply_log_error_choice(self, options: dict | None = None) -> dict:
        return web_actions.apply_log_error_choice(self._session, options)

    def save_auto_screenshots(self, options: dict | None = None) -> dict:
        return web_actions.save_auto_screenshots(self._session, options)

    def note_form_meta(self, options: dict | None = None) -> dict:
        return web_actions.note_form_meta(self._session)

    def dismiss_loot_notice(self, options: dict | None = None) -> dict:
        return web_actions.dismiss_loot_notice(self._session, options)

    def dismiss_wiki_setup_notice(self, options: dict | None = None) -> dict:
        return web_actions.dismiss_wiki_setup_notice(self._session, options)

    def dismiss_tour_notice(self, options: dict | None = None) -> dict:
        return web_actions.dismiss_tour_notice(self._session, options)

    def open_data_folder(self, options: dict | None = None) -> dict:
        return web_actions.open_data_folder(self._session, options)

    def open_spreadsheet(self, options: dict | None = None) -> dict:
        return web_actions.open_spreadsheet(self._session, options)

    def open_readme(self, options: dict | None = None) -> dict:
        return web_actions.open_readme(self._session, options)

    def open_bug_report(self, options: dict | None = None) -> dict:
        return web_actions.open_bug_report(self._session, options)

    def check_updates(self, options: dict | None = None) -> dict:
        return web_actions.check_updates(self._session, options)

    def open_update(self, options: dict | None = None) -> dict:
        return web_actions.open_update(self._session, options)

    def restart_tool(self, options: dict | None = None) -> dict:
        self._session.restart_requested = True
        try:
            import webview

            for window in webview.windows:
                window.destroy()
        except Exception:
            pass
        return {"ok": True, "message": "Restarting the grabber."}

    def set_app_mode(self, options: dict | None = None) -> dict:
        return web_actions.set_app_mode(self._session, options)

    def set_hide_spoilers(self, options: dict | None = None) -> dict:
        return web_actions.set_hide_spoilers_flag(self._session, options)

    def set_compact_wheel(self, options: dict | None = None) -> dict:
        return web_actions.set_compact_wheel_flag(self._session, options)

    def open_compact_tab(self, options: dict | None = None) -> dict:
        return web_actions.open_compact_tab(self._session, options)

    def collapse_compact_wheel(self, options: dict | None = None) -> dict:
        return web_actions.collapse_compact_wheel(self._session, options)

    def move_compact_wheel(self, options: dict | None = None) -> dict:
        return web_actions.move_compact_wheel(self._session, options)

    def set_picture_retention(self, options: dict | None = None) -> dict:
        return web_actions.set_picture_retention(self._session, options)

    def set_preserve_photos(self, options: dict | None = None) -> dict:
        return web_actions.set_preserve_photos(self._session, options)

    def rescan_client(self, options: dict | None = None) -> dict:
        return web_actions.rescan_client(self._session, options)

    def export_local_packs(self, options: dict | None = None) -> dict:
        return web_actions.export_local_packs(self._session, options)

    def download_wiki_pages(self, options: dict | None = None) -> dict:
        return web_actions.download_wiki_pages(self._session, options)

    def import_wiki(self, options: dict | None = None) -> dict:
        return web_actions.import_wiki(self._session, options)

    def wiki_login(self, options: dict | None = None) -> dict:
        return web_actions.wiki_login(self._session, options)

    def wiki_logout(self, options: dict | None = None) -> dict:
        return web_actions.wiki_logout(self._session, options)

    def publish_preview(self, options: dict | None = None) -> dict:
        return web_actions.publish_preview(self._session, options)

    def preview_publish_page(self, options: dict | None = None) -> dict:
        return web_actions.preview_publish_page(self._session, options)

    def merge_publish_page(self, options: dict | None = None) -> dict:
        return web_actions.merge_publish_page(self._session, options)

    def publish_selected(self, options: dict | None = None) -> dict:
        return web_actions.publish_selected(self._session, options)

    def send_confirmed(self, options: dict | None = None) -> dict:
        return web_actions.send_confirmed(self._session, options)

    def open_bot_passwords(self, options: dict | None = None) -> dict:
        return web_actions.open_bot_passwords(self._session, options)

    def save_browse_sort(self, options: dict | None = None) -> dict:
        return web_actions.save_browse_sort(self._session, options)

    def save_hotkey(self, options: dict | None = None) -> dict:
        return web_actions.save_hotkey(self._session, options)

    def toggle_scan(self, options: dict | None = None) -> dict:
        return self._session.toggle_scan(str((options or {}).get("kind") or ""))

    def save_item(self, options: dict | None = None) -> dict:
        return web_actions.save_item(self._session, options)

    def rename_saved_item(self, options: dict | None = None) -> dict:
        return web_actions.rename_saved_item(self._session, options)

    def delete_preview(self, options: dict | None = None) -> dict:
        return web_actions.delete_preview(self._session, options)

    def delete_saved_item(self, options: dict | None = None) -> dict:
        return web_actions.delete_saved_item(self._session, options)

    def set_item_picture(self, options: dict | None = None) -> dict:
        return web_actions.set_item_picture(self._session, options)

    def clear_item_picture(self, options: dict | None = None) -> dict:
        return web_actions.clear_item_picture(self._session, options)

    def add_seller(self, options: dict | None = None) -> dict:
        return web_actions.add_seller(self._session, options)

    def save_item_layout(self, options: dict | None = None) -> dict:
        return web_actions.save_item_layout(self._session, options)

    def preview_item_wiki(self, options: dict | None = None) -> dict:
        return web_actions.preview_item_wiki(self._session, options)

    def check_item_wiki(self, options: dict | None = None) -> dict:
        return web_actions.check_item_wiki(self._session, options)

    def check_item_errors(self, options: dict | None = None) -> dict:
        return web_actions.check_item_errors(self._session, options)

    def accept_item_move_fix(self, options: dict | None = None) -> dict:
        return web_actions.accept_item_move_fix(self._session, options)

    def decline_item_move_fix(self, options: dict | None = None) -> dict:
        return web_actions.decline_item_move_fix(self._session, options)

    def publish_item(self, options: dict | None = None) -> dict:
        return web_actions.publish_item(self._session, options)

    def preview_pokemon_wiki(self, options: dict | None = None) -> dict:
        return web_actions.preview_pokemon_wiki(self._session, options)

    def preview_move_wiki(self, options: dict | None = None) -> dict:
        return web_actions.preview_move_wiki(self._session, options)

    def check_catalog_wiki(self, options: dict | None = None) -> dict:
        return web_actions.check_catalog_wiki(self._session, options)

    def check_pokemon_errors(self, options: dict | None = None) -> dict:
        return web_actions.check_pokemon_errors(self._session, options)

    def check_all_pokemon_errors(self, options: dict | None = None) -> dict:
        return web_actions.check_all_pokemon_errors(self._session, options)

    def check_all_pokemon_wiki(self, options: dict | None = None) -> dict:
        return web_actions.check_all_pokemon_wiki(self._session, options)

    def accept_pokemon_move_fix(self, options: dict | None = None) -> dict:
        return web_actions.accept_pokemon_move_fix(self._session, options)

    def decline_pokemon_move_fix(self, options: dict | None = None) -> dict:
        return web_actions.decline_pokemon_move_fix(self._session, options)

    def declined_pokemon_moves(self, options: dict | None = None) -> dict:
        return web_actions.declined_pokemon_moves(self._session, options)

    def undo_declined_pokemon_move(self, options: dict | None = None) -> dict:
        return web_actions.undo_declined_pokemon_move(self._session, options)

    def check_move_errors(self, options: dict | None = None) -> dict:
        return web_actions.check_move_errors(self._session, options)

    def check_all_move_errors(self, options: dict | None = None) -> dict:
        return web_actions.check_all_move_errors(self._session, options)

    def publish_catalog_page(self, options: dict | None = None) -> dict:
        return web_actions.publish_catalog_page(self._session, options)

    def remove_seller(self, options: dict | None = None) -> dict:
        return web_actions.remove_seller(self._session, options)

    def save_skill(self, options: dict | None = None) -> dict:
        return web_actions.save_skill(self._session, options)

    def delete_saved_skill(self, options: dict | None = None) -> dict:
        return web_actions.delete_saved_skill(self._session, options)

    def add_unlock(self, options: dict | None = None) -> dict:
        return web_actions.add_unlock(self._session, options)

    def save_unlock(self, options: dict | None = None) -> dict:
        return web_actions.save_unlock(self._session, options)

    def delete_unlocks(self, options: dict | None = None) -> dict:
        return web_actions.delete_unlocks(self._session, options)

    def get_pokedex_edit(self, options: dict | None = None) -> dict:
        return web_actions.get_pokedex_edit(self._session, options)

    def save_pokedex(self, options: dict | None = None) -> dict:
        return web_actions.save_pokedex(self._session, options)

    def delete_saved_pokemon(self, options: dict | None = None) -> dict:
        return web_actions.delete_saved_pokemon(self._session, options)

    def get_move_edit(self, options: dict | None = None) -> dict:
        return web_actions.get_move_edit(self._session, options)

    def save_move(self, options: dict | None = None) -> dict:
        return web_actions.save_move(self._session, options)

    def restore_pack_move(self, options: dict | None = None) -> dict:
        return web_actions.restore_pack_move(self._session, options)

    def delete_saved_move(self, options: dict | None = None) -> dict:
        return web_actions.delete_saved_move(self._session, options)

    def get_draft(self, options: dict | None = None) -> dict:
        return web_actions.get_draft(self._session, options)

    def compare_draft(self, options: dict | None = None) -> dict:
        return web_actions.compare_draft(self._session, options)

    def open_draft_page(self, options: dict | None = None) -> dict:
        return web_actions.open_draft_page(self._session, options)
