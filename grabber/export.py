"""Write confirmed facts as markdown packs an editor can turn into wiki text."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

from grabber.store import list_events


def _safe(name: str) -> str:
    cleaned = re.sub(r"[^\w .()'’-]+", "", name, flags=re.UNICODE).strip()
    return cleaned or "untitled"


def export_packs(conn, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    packs = out_dir / "packs"
    packs.mkdir(exist_ok=True)
    confirmed = [row for row in list_events(conn) if row["status"] == "confirmed"]
    by_subject: dict[str, list] = defaultdict(list)
    sessions = []
    for row in confirmed:
        if row["kind"] == "session":
            sessions.append(row)
        else:
            by_subject[row["subject"]].append(row)

    written: list[Path] = []
    index_lines = [
        "# PokéForce grabber export",
        "",
        "Confirmed facts from the local game client and from notes added in the grabber.",
        "Location lines mean the client loaded that map. They are not spawn tables.",
        "Session battle counts have no species, XP, or items. Do not publish them as rates.",
        "",
    ]

    places = out_dir / "places-visited.md"
    place_lines = [
        "# Places the client loaded",
        "",
        "Grouped for wiki location pages. Each bullet is a map load from the Godot log, collapsed so repeat loads of the same map in a row count once.",
        "",
    ]
    for subject in sorted(by_subject):
        rows = sorted(by_subject[subject], key=lambda row: row["id"])
        if not any(row["kind"] == "location" for row in rows):
            continue
        place_lines.append(f"## {subject}")
        place_lines.append("")
        seen: set[str] = set()
        for row in rows:
            if row["kind"] != "location":
                continue
            fields = json.loads(row["fields_json"])
            label = fields.get("label") or row["summary"]
            key = f"{row['patch']}|{label}"
            if key in seen:
                continue
            seen.add(key)
            place_lines.append(f"- {row['patch']}: {label} (`{fields.get('map', '')}`)")
        place_lines.append("")
    places.write_text("\n".join(place_lines), encoding="utf-8")
    written.append(places)
    index_lines.append(f"- [Places visited]({places.name})")

    session_path = out_dir / "session-notes.md"
    session_lines = [
        "# Session log notes",
        "",
        "These numbers are room-open counts from the client log. They do not identify Pokémon, levels, XP, or loot.",
        "",
    ]
    for row in sorted(sessions, key=lambda item: item["session_file"] or ""):
        source = Path(row["session_file"] or "")
        label = f"Old Logs/{source.name}" if source.parent.name == "Old Logs" else source.name
        session_lines.append(f"- {row['patch']}: {label} — {row['summary']}")
    session_path.write_text("\n".join(session_lines) + "\n", encoding="utf-8")
    written.append(session_path)
    index_lines.append(f"- [Session notes]({session_path.name})")

    for subject in sorted(by_subject):
        rows = sorted(by_subject[subject], key=lambda row: row["id"])
        body = [
            f"# {subject}",
            "",
            "Use this pack to draft a wiki section. Keep imported main-series Pokémon text intact, and add PokéForce observations separately.",
            "Publish a crafting recipe or a shop price from a note you confirmed. Keep drop rates and XP as sample counts until the sample is large enough to label.",
            "",
        ]
        for row in rows:
            fields = json.loads(row["fields_json"])
            detail = fields.get("detail")
            extra = f" — {detail}" if detail else ""
            shot = fields.get("screenshot")
            if shot and shot != row["evidence"]:
                extra += f" — screenshot {shot}"
            evidence = f" Evidence: {row['evidence']}." if row["evidence"] else ""
            summary = row["summary"].rstrip(".")
            body.append(f"- ({row['patch']}, {row['kind']}) {summary}{extra}.{evidence}")
        path = packs / f"{_safe(subject)}.md"
        path.write_text("\n".join(body) + "\n", encoding="utf-8")
        written.append(path)
        index_lines.append(f"- packs/{path.name}")

    index = out_dir / "index.md"
    index.write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    written.append(index)
    return written
