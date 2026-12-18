"""Command line entry for the PokéForce wiki grabber."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from grabber.export import export_packs
from grabber.ingest import client_root, scan_logs, watch_once
from grabber.store import connect, counts
from grabber.wiki_index import align_subjects, refresh_pages

ROOT = Path(__file__).resolve().parent.parent


def _db_and_out(args: argparse.Namespace) -> tuple[Path, Path]:
    db_path = Path(args.db) if args.db else ROOT / "data" / "grabber.sqlite"
    out_dir = Path(args.out) if args.out else ROOT / "out"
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
    client = client_root(Path(args.client) if args.client else None)
    conn = connect(db_path)

    if command == "scan":
        added = scan_logs(conn, client, from_start=True)
        tally = counts(conn)
        print(f"Stored {added} new or updated facts. Total rows: {tally.get('events', 0)}.")
        print(f"Database: {db_path}")
        return
    if command == "export":
        scan_logs(conn, client, from_start=False)
        paths = export_packs(conn, out_dir)
        print(f"Wrote {len(paths)} files to {out_dir}")
        return
    if command == "watch":
        from grabber.wiki_index import title_index
        from grabber.xp_watch import XpTracker, attach_loot, fill_xp, parse_toast, read_toast, store_xp

        print(f"Watching {client}. Stop with Ctrl+C.")
        tracker = XpTracker()
        try:
            while True:
                new_ids = watch_once(conn, client)
                try:
                    banner_lines, action_lines, loot_lines, images = read_toast()
                    decision = tracker.take(parse_toast(banner_lines, action_lines, loot_lines), images)
                    if decision is not None:
                        kind, xp_parsed, shots = decision
                        folder = db_path.parent / "screenshots"
                        if kind == "xp_loot":
                            stored = attach_loot(conn, xp_parsed, shots, folder)
                        elif kind == "xp_fill":
                            stored = fill_xp(conn, xp_parsed, shots, folder)
                        else:
                            stored = store_xp(conn, xp_parsed, shots, folder, title_index(conn))
                        if stored:
                            print(xp_parsed["summary"])
                except RuntimeError as exc:
                    print(f"XP read error: {exc}")
                if new_ids:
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
