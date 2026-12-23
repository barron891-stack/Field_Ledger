"""Command line entry for the PokéForce wiki grabber."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from grabber.export import export_packs, refresh_harvest_sheet
from grabber.ingest import client_root, scan_logs, watch_once
from grabber.paths import data_dir, out_dir as default_out_dir
from grabber.store import connect, counts
from grabber.wiki_index import align_subjects, refresh_pages


def _db_and_out(args: argparse.Namespace) -> tuple[Path, Path]:
    db_path = Path(args.db) if args.db else data_dir() / "grabber.sqlite"
    out_dir = Path(args.out) if args.out else default_out_dir()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    return db_path, out_dir


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Collect PokéForce notes for the wiki.")
    parser.add_argument("--client", help="Path to the Godot game-client folder")
    parser.add_argument("--db", help="SQLite file to write")
    parser.add_argument("--out", help="Export folder")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("scan", help="Read logs and the encounter tracker")
    sub.add_parser("pages", help="Download the wiki's page titles into the local database")
    sub.add_parser("export", help="Write markdown packs from confirmed facts")
    send = sub.add_parser("send", help="Pack confirmed rows and open an email to the wiki admin")
    send.add_argument("--name", default="", help="Name to put on the email")
    sub.add_parser("watch", help="Keep reading the live log until you stop it")
    sub.add_parser("gui", help="Open the review window")
    args = parser.parse_args(argv)
    command = args.command or "gui"
    db_path, out_dir = _db_and_out(args)
    if command == "pages":
        conn = connect(db_path)
        try:
            count = refresh_pages(conn)
            aligned = align_subjects(conn)
            conn.commit()
        except RuntimeError as exc:
            raise SystemExit(str(exc)) from exc
        print(f"Cached {count} wiki pages. Pointed {aligned} notes at those titles.")
        print(f"Database: {db_path}")
        conn.close()
        return
    try:
        client = client_root(Path(args.client) if args.client else None)
    except FileNotFoundError as exc:
        raise SystemExit(str(exc)) from exc
    conn = connect(db_path)

    if command == "scan":
        added = scan_logs(conn, client, from_start=True)
        from grabber.battles import refresh_battles
        from grabber.pokemon import backfill_tracker_locations, drop_johto_tracker_rows, reject_settlement_pokemon_rows

        backfill_tracker_locations(conn)
        drop_johto_tracker_rows(conn)
        refresh_battles(conn)
        reject_settlement_pokemon_rows(conn)
        tally = counts(conn)
        print(f"Stored {added} new or updated facts. Total rows: {tally.get('events', 0)}.")
        print(f"Database: {db_path}")
        return
    if command == "export":
        scan_logs(conn, client, from_start=False)
        paths = export_packs(conn, out_dir)
        print(f"Wrote {len(paths)} files to {out_dir}")
        print("Harvest spreadsheet: harvest-items.csv, harvest-averages.csv, harvests.sqlite")
        return
    if command == "send":
        from grabber.share import SHARE_EMAIL, open_share_draft, write_confirmed_share

        try:
            zip_path, count = write_confirmed_share(conn, out_dir, args.name)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        opened = open_share_draft(zip_path, count, args.name)
        print(f"Packed {count} confirmed rows into {zip_path}")
        print(f"Email draft to {SHARE_EMAIL}: {opened}")
        if opened != "outlook":
            print(f"Attach this file before sending: {zip_path}")
        return
    if command == "watch":
        from grabber.wiki_index import title_index
        from grabber.xp_watch import (
            XpTracker,
            attach_loot,
            attach_note,
            fill_xp,
            parse_area,
            parse_battle,
            parse_toast,
            read_toast,
            store_area,
            store_battles,
            store_xp,
        )
        from grabber.wiki_index import place_title

        print(f"Watching {client}. Stop with Ctrl+C.")
        from grabber.items import backfill_loot_thumbnails, keep_item_thumbnails
        from grabber.battles import refresh_battles
        from grabber.pokemon import (
            backfill_tracker_locations,
            drop_johto_tracker_rows,
            reject_settlement_pokemon_rows,
            stamp_new_tracker_locations,
        )

        keep_item_thumbnails(conn, db_path)
        backfill_loot_thumbnails(conn, db_path)
        keep_item_thumbnails(conn, db_path)
        backfill_tracker_locations(conn)
        drop_johto_tracker_rows(conn)
        refresh_battles(conn)
        reject_settlement_pokemon_rows(conn)
        tracker = XpTracker()
        from grabber.xp_watch import _wiki_places, load_known_skills

        load_known_skills()
        _index, tracker.area = _wiki_places()
        try:
            while True:
                new_ids = watch_once(conn, client)
                try:
                    (
                        banner_lines,
                        action_lines,
                        loot_lines,
                        battle_lines,
                        images,
                        battle_image,
                        hud_lines,
                        area_lines,
                        hud_image,
                        area_image,
                    ) = read_toast()
                    seen = parse_area(hud_lines, area_lines)
                    if seen is not None:
                        seen["area"] = place_title(seen["area"], title_index(conn))
                    area = tracker.take_area(seen, hud_image, area_image)
                    if area is not None:
                        _kind, area_parsed, area_shot = area
                        if store_area(
                            conn, area_parsed, area_shot, db_path.parent / "screenshots", title_index(conn)
                        ):
                            print(area_parsed["summary"])
                    fresh_battle, battle_shot = tracker.take_battle(
                        parse_battle(battle_lines), battle_lines, battle_image
                    )
                    if fresh_battle and store_battles(
                        conn, fresh_battle, battle_shot, db_path.parent / "screenshots", title_index(conn)
                    ):
                        refresh_battles(conn)
                        reject_settlement_pokemon_rows(conn)
                        for event in fresh_battle:
                            print(event["summary"])
                    decision = tracker.take(parse_toast(banner_lines, action_lines, loot_lines), images)
                    if decision is not None:
                        kind, xp_parsed, shots = decision
                        folder = db_path.parent / "screenshots"
                        if kind == "xp_note":
                            stored = attach_note(conn, xp_parsed, shots, folder)
                        elif kind == "xp_loot":
                            stored = attach_loot(conn, xp_parsed, shots, folder)
                        elif kind == "xp_fill":
                            stored = fill_xp(conn, xp_parsed, shots, folder)
                        else:
                            stored = store_xp(conn, xp_parsed, shots, folder, title_index(conn))
                        if stored:
                            print(xp_parsed["summary"])
                            refresh_harvest_sheet(conn, out_dir)
                except RuntimeError as exc:
                    print(f"XP read error: {exc}")
                if new_ids:
                    stamp_new_tracker_locations(conn, new_ids)
                    drop_johto_tracker_rows(conn)
                    reject_settlement_pokemon_rows(conn)
                    from grabber.screenshot import capture_for_events

                    taken, error = capture_for_events(conn, new_ids, db_path.parent / "screenshots")
                    message = f"Added {len(new_ids)}"
                    if taken:
                        message += f", screenshots {taken}"
                    if error:
                        message += f" ({error})"
                    print(message)
                time.sleep(2)
        except KeyboardInterrupt:
            print("Stopped.")
        return
    conn.close()
    from grabber.gui import run_gui

    run_gui(db_path, out_dir, client)


if __name__ == "__main__":
    main()
