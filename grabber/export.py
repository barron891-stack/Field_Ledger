"""Write confirmed facts as markdown packs and as harvest spreadsheets."""

from __future__ import annotations

import csv
import json
import re
import sqlite3
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from grabber.store import list_events, player_mode

_TRAIL_QTY = re.compile(r"\s+x\s*\d+$", re.IGNORECASE)


def _safe(name: str) -> str:
    cleaned = re.sub(r"[^\w .()'’-]+", "", name, flags=re.UNICODE).strip()
    return cleaned or "untitled"


def export_packs(conn, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    packs = out_dir / "packs"
    packs.mkdir(exist_ok=True)
    confirmed = [row for row in list_events(conn) if row["status"] in {"confirmed", "user"}]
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
        "Location lines mean the client loaded that map, or the player entered a named area. They are not spawn tables.",
        "Session battle counts have no species, XP, or items. Do not publish them as rates.",
        "",
    ]

    places = out_dir / "places-visited.md"
    place_lines = [
        "# Places the client loaded",
        "",
        "Grouped for wiki location pages. Each bullet is a map load from the Godot log, or a named area read from the screen. Repeat visits to the same place in one patch are listed once.",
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
            map_name = fields.get("map") or ""
            if map_name:
                place_lines.append(f"- {row['patch']}: {label} (`{map_name}`)")
            else:
                place_lines.append(f"- {row['patch']}: {label}")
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
    written.extend(export_harvests(conn, out_dir))
    written.extend(export_drafts(conn, out_dir))
    return written


def export_drafts(conn, out_dir: Path) -> list[Path]:
    """Write wiki draft pages for items, shops, locations, and Pokémon."""
    from grabber.drafts import draft_catalog

    drafts_dir = out_dir / "drafts"
    drafts_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    index_lines = [
        "# Wiki drafts",
        "",
        "These drafts are for review. Keep imported main-series text on existing pages, and add PokéForce notes separately.",
        "",
    ]
    for row in draft_catalog(conn):
        folder = drafts_dir / row["kind"].casefold()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{_safe(row['title'])}.wiki"
        path.write_text(row["text"], encoding="utf-8")
        written.append(path)
        index_lines.append(f"- {row['kind']}: [{row['title']}]({row['kind'].casefold()}/{path.name})")
    index = drafts_dir / "index.md"
    index.write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    written.append(index)
    return written


def _parse_time(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _raw_drops(fields: dict) -> list[dict]:
    drops = fields.get("drops") or []
    if drops:
        return drops
    item = fields.get("item")
    if not item:
        return []
    return [{"item": item, "quantity": fields.get("quantity"), "verb": fields.get("verb")}]


def _clean_item(name: str, known: dict[str, str]) -> str:
    cleaned = re.sub(r"\s+", " ", str(name)).strip(" .")
    cleaned = re.sub(r"^x\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = _TRAIL_QTY.sub("", cleaned).strip()
    exact = known.get(cleaned.casefold())
    if exact:
        return exact
    for item in known.values():
        extra = len(cleaned) - len(item)
        if extra in (1, 2) and cleaned.casefold().startswith(item.casefold()):
            return item
    return cleaned


def _harvest_rows(conn, statuses: tuple[str, ...] = ("confirmed",)) -> list[dict]:
    """XP rows, oldest first, with a repeated popup kept once."""
    wanted = set(statuses)
    rows = [row for row in list_events(conn) if row["kind"] == "xp" and row["status"] in wanted]
    rows.sort(key=lambda row: row["id"])
    kept: list[dict] = []
    for row in rows:
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            fields = {}
        if not isinstance(fields, dict):
            fields = {}
        skill = fields.get("skill") or row["subject"]
        amount = fields.get("amount")
        progress = fields.get("progress_current")
        target = fields.get("target") or ""
        when = _parse_time(row["created_at"])
        duplicate = False
        if when is not None and isinstance(amount, int):
            for previous in reversed(kept):
                if previous["skill"] != skill or previous["xp"] != amount:
                    continue
                if isinstance(progress, int):
                    if previous["progress"] != progress:
                        continue
                elif previous.get("target") != target:
                    continue
                earlier = _parse_time(previous["harvested_at"])
                if earlier is not None and abs((when - earlier).total_seconds()) <= 5:
                    duplicate = True
                break
        if duplicate:
            continue
        kept.append(
            {
                "event_id": row["id"],
                "harvested_at": row["created_at"],
                "skill": skill,
                "xp": amount if isinstance(amount, int) else None,
                "level": fields.get("level"),
                "progress": progress if isinstance(progress, int) else None,
                "target": target,
                "note": fields.get("note") or "",
                "drops": _raw_drops(fields),
                "summary": row["summary"],
            }
        )
    known: dict[str, str] = {}
    for harvest in kept:
        for drop in harvest["drops"]:
            raw = re.sub(r"^x\s+", "", str(drop.get("item") or ""), flags=re.IGNORECASE)
            raw = _TRAIL_QTY.sub("", raw).strip()
            if raw and raw.casefold() not in known and not re.search(r"\sx\s*\d+$", str(drop.get("item") or ""), re.I):
                known[raw.casefold()] = raw
    for harvest in kept:
        cleaned = []
        for drop in harvest["drops"]:
            item = _clean_item(str(drop.get("item") or ""), known)
            if not item:
                continue
            quantity = drop.get("quantity")
            cleaned.append(
                {
                    "item": item,
                    "quantity": quantity if isinstance(quantity, int) else None,
                    "verb": drop.get("verb"),
                }
            )
        harvest["drops"] = cleaned
    return kept


def _write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: "" if row.get(column) is None else row.get(column) for column in columns})


def export_harvests(conn, out_dir: Path) -> list[Path]:
    """Write harvest rows, one row per item, and per-item XP averages."""
    out_dir.mkdir(parents=True, exist_ok=True)
    statuses = ("raw", "confirmed") if player_mode(conn) else ("confirmed",)
    harvests = _harvest_rows(conn, statuses=statuses)
    harvest_table = []
    item_table = []
    for harvest in harvests:
        names = [drop["item"] for drop in harvest["drops"]]
        harvest_table.append(
            {
                "event_id": harvest["event_id"],
                "harvested_at": harvest["harvested_at"],
                "skill": harvest["skill"],
                "xp": harvest["xp"],
                "level": harvest["level"],
                "items": ", ".join(names),
                "item_count": len(names),
                "summary": harvest["summary"],
            }
        )
        shared = "yes" if len(names) > 1 else "no"
        for drop in harvest["drops"]:
            item_table.append(
                {
                    "item": drop["item"],
                    "quantity": drop["quantity"],
                    "xp": harvest["xp"],
                    "skill": harvest["skill"],
                    "level": harvest["level"],
                    "shared_with_other_items": shared,
                    "other_items": ", ".join(name for name in names if name != drop["item"]),
                    "harvested_at": harvest["harvested_at"],
                    "event_id": harvest["event_id"],
                    "note": harvest.get("note") or "",
                }
            )
    item_table.sort(key=lambda row: (row["item"].casefold(), row["harvested_at"], row["event_id"]))

    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in item_table:
        grouped[row["item"]].append(row)
    averages = []
    for item in sorted(grouped, key=str.casefold):
        rows = grouped[item]
        xp_rows = [row for row in rows if isinstance(row["xp"], int)]
        solo = [row for row in xp_rows if row["shared_with_other_items"] == "no"]
        quantities = [row["quantity"] for row in rows if isinstance(row["quantity"], int)]
        averages.append(
            {
                "item": item,
                "harvests": len(rows),
                "harvests_with_xp": len(xp_rows),
                "total_quantity": sum(quantities) if quantities else "",
                "average_xp": round(sum(row["xp"] for row in xp_rows) / len(xp_rows), 2) if xp_rows else "",
                "average_xp_alone": round(sum(row["xp"] for row in solo) / len(solo), 2) if solo else "",
                "min_xp": min((row["xp"] for row in xp_rows), default=""),
                "max_xp": max((row["xp"] for row in xp_rows), default=""),
            }
        )

    harvest_csv = out_dir / "harvests.csv"
    item_csv = out_dir / "harvest-items.csv"
    average_csv = out_dir / "harvest-averages.csv"
    _write_csv(
        harvest_csv,
        ["event_id", "harvested_at", "skill", "xp", "level", "items", "item_count", "summary"],
        harvest_table,
    )
    _write_csv(
        item_csv,
        [
            "item",
            "quantity",
            "xp",
            "skill",
            "level",
            "shared_with_other_items",
            "other_items",
            "harvested_at",
            "event_id",
        ],
        item_table,
    )
    _write_csv(
        average_csv,
        [
            "item",
            "harvests",
            "harvests_with_xp",
            "total_quantity",
            "average_xp",
            "average_xp_alone",
            "min_xp",
            "max_xp",
        ],
        averages,
    )

    db_path = out_dir / "harvests.sqlite"
    if db_path.exists():
        db_path.unlink()
    sheet = sqlite3.connect(db_path)
    try:
        sheet.execute(
            """
            CREATE TABLE harvests (
                event_id INTEGER, harvested_at TEXT, skill TEXT, xp INTEGER, level INTEGER,
                items TEXT, item_count INTEGER, summary TEXT
            )
            """
        )
        sheet.execute(
            """
            CREATE TABLE harvest_items (
                item TEXT, quantity INTEGER, xp INTEGER, skill TEXT, level INTEGER,
                shared_with_other_items TEXT, other_items TEXT, harvested_at TEXT, event_id INTEGER
            )
            """
        )
        sheet.execute(
            """
            CREATE TABLE item_averages (
                item TEXT, harvests INTEGER, harvests_with_xp INTEGER, total_quantity INTEGER,
                average_xp REAL, average_xp_alone REAL, min_xp INTEGER, max_xp INTEGER
            )
            """
        )
        sheet.executemany(
            "INSERT INTO harvests VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    row["event_id"],
                    row["harvested_at"],
                    row["skill"],
                    row["xp"],
                    row["level"],
                    row["items"],
                    row["item_count"],
                    row["summary"],
                )
                for row in harvest_table
            ],
        )
        sheet.executemany(
            "INSERT INTO harvest_items VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    row["item"],
                    row["quantity"],
                    row["xp"],
                    row["skill"],
                    row["level"],
                    row["shared_with_other_items"],
                    row["other_items"],
                    row["harvested_at"],
                    row["event_id"],
                )
                for row in item_table
            ],
        )
        sheet.executemany(
            "INSERT INTO item_averages VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    row["item"],
                    row["harvests"],
                    row["harvests_with_xp"],
                    row["total_quantity"] if row["total_quantity"] != "" else None,
                    row["average_xp"] if row["average_xp"] != "" else None,
                    row["average_xp_alone"] if row["average_xp_alone"] != "" else None,
                    row["min_xp"] if row["min_xp"] != "" else None,
                    row["max_xp"] if row["max_xp"] != "" else None,
                )
                for row in averages
            ],
        )
        sheet.commit()
    finally:
        sheet.close()
    workbook = _write_harvest_workbook(out_dir, harvests, item_table, averages)
    return [workbook, harvest_csv, item_csv, average_csv, db_path]


def refresh_harvest_sheet(conn, out_dir: Path) -> Path:
    """Rewrite the harvest spreadsheet. Editor mode uses confirmed XP. Player mode also uses raw XP."""
    return export_harvests(conn, out_dir)[0]


def _col_name(index: int) -> str:
    name = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _sheet_xml(columns: list[str], rows: list[list]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>',
    ]
    all_rows = [columns, *rows] if columns else list(rows)
    for row_number, values in enumerate(all_rows, start=1):
        cells = []
        for column_number, value in enumerate(values, start=1):
            ref = f"{_col_name(column_number)}{row_number}"
            if value is None or value == "":
                continue
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>')
        lines.append(f'<row r="{row_number}">{"".join(cells)}</row>')
    lines.append("</sheetData></worksheet>")
    return "".join(lines)


def _sheet_title(name: str, used: set[str]) -> str:
    """Excel and Calc sheet names are 31 characters and cannot repeat."""
    cleaned = re.sub(r'[:\\/?*\[\]]', " ", name).strip() or "Item"
    cleaned = cleaned[:31]
    candidate = cleaned
    number = 2
    while candidate.casefold() in used:
        suffix = f" {number}"
        candidate = cleaned[: 31 - len(suffix)] + suffix
        number += 1
    used.add(candidate.casefold())
    return candidate


def _item_sheet_rows(item: str, rows: list[dict], average: dict | None) -> tuple[list[str], list[list]]:
    """Average at the top, then every XP gain recorded for this item."""
    xp_values = [row["xp"] for row in rows if isinstance(row["xp"], int)]
    average_xp = average.get("average_xp") if average else ""
    if average_xp == "" and xp_values:
        average_xp = round(sum(xp_values) / len(xp_values), 2)
    summary = [
        [item, None, None, None, None, None],
        ["Average XP", average_xp if average_xp != "" else None, None, None, None, None],
        ["Harvests", len(rows), None, None, None, None],
        [None, None, None, None, None, None],
        ["XP", "Quantity", "Skill", "Level", "Harvested at", "Other items", "Note"],
    ]
    for row in rows:
        summary.append(
            [
                row["xp"],
                row["quantity"],
                row["skill"],
                row["level"],
                row["harvested_at"],
                row["other_items"],
                row.get("note") or "",
            ]
        )
    return [], summary


def _write_harvest_workbook(out_dir: Path, harvests: list[dict], item_table: list[dict], averages: list[dict]) -> Path:
    """One Calc sheet per item, with that item's XP gains and average."""
    grouped: dict[str, list[dict]] = defaultdict(list)
    labels: dict[str, str] = {}
    for row in item_table:
        key = row["item"].casefold()
        labels.setdefault(key, row["item"])
        grouped[key].append(row)
    average_by_item = {row["item"].casefold(): row for row in averages}
    no_item = []
    seen = {row["event_id"] for row in item_table}
    for harvest in harvests:
        if harvest["event_id"] in seen:
            continue
        no_item.append(
            {
                "xp": harvest["xp"],
                "quantity": None,
                "skill": harvest["skill"],
                "level": harvest["level"],
                "harvested_at": harvest["harvested_at"],
                "other_items": "",
                "note": harvest.get("note") or "",
            }
        )

    sheets: list[tuple[str, str]] = []
    used = {"averages", "failures"}
    failure_rows = [
        [harvest["skill"], harvest["xp"], harvest["level"], harvest.get("note") or "", harvest["harvested_at"]]
        for harvest in harvests
        if harvest.get("note")
    ]
    average_rows = [
        [
            row["item"],
            row["harvests"],
            row["average_xp"] if row["average_xp"] != "" else None,
            row["min_xp"] if row["min_xp"] != "" else None,
            row["max_xp"] if row["max_xp"] != "" else None,
            row["total_quantity"] if row["total_quantity"] != "" else None,
        ]
        for row in averages
    ]
    sheets.append(
        (
            "Averages",
            _sheet_xml(
                ["Item", "Harvests", "Average XP", "Lowest XP", "Highest XP", "Total quantity"],
                average_rows,
            ),
        )
    )
    for key in sorted(grouped, key=str.casefold):
        item = labels[key]
        _unused, rows = _item_sheet_rows(item, grouped[key], average_by_item.get(key))
        sheets.append((_sheet_title(item, used), _sheet_xml([], rows)))
    if no_item:
        _unused, rows = _item_sheet_rows("No item", no_item, None)
        sheets.append((_sheet_title("No item", used), _sheet_xml([], rows)))
    sheets.append(
        (
            "Failures",
            _sheet_xml(["Skill", "XP", "Level", "Failure text", "Harvested at"], failure_rows),
        )
    )

    dest = out_dir / "harvests.xlsx"
    temporary = out_dir / "harvests.xlsx.part"
    overrides = [
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    ]
    workbook_sheets = []
    workbook_rels = []
    for index, (title, _xml) in enumerate(sheets, start=1):
        overrides.append(
            f'<Override PartName="/xl/worksheets/sheet{index}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
        workbook_sheets.append(f'<sheet name="{escape(title)}" sheetId="{index}" r:id="rId{index}"/>')
        workbook_rels.append(
            f'<Relationship Id="rId{index}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{index}.xml"/>'
        )
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as book:
        book.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            + "".join(overrides)
            + "</Types>",
        )
        book.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        book.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
            + "".join(workbook_sheets)
            + "</sheets></workbook>",
        )
        book.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(workbook_rels)
            + "</Relationships>",
        )
        for index, (_title, xml) in enumerate(sheets, start=1):
            book.writestr(f"xl/worksheets/sheet{index}.xml", xml)
    try:
        temporary.replace(dest)
        return dest
    except OSError:
        fallback = out_dir / "harvests-new.xlsx"
        temporary.replace(fallback)
        return fallback
