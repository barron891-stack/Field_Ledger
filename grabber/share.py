"""Pack confirmed log rows so another player can email them to the wiki admin."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import urllib.parse
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

from grabber.export import export_harvests
from grabber.store import list_events

SHARE_EMAIL = "BarronDevWorks@gmail.com"
_SHOT_KEYS = ("screenshot", "action_screenshot", "loot_screenshot")
_MACRO_MARKERS = ("vbaproject", "macrosheet", "macroenabled", "vbadata")


def write_confirmed_share(conn, out_dir: Path, sender: str = "") -> tuple[Path, int]:
    """Write a zip of confirmed rows. Pictures, raw rows, rejected rows, and User rows stay out."""
    rows = [row for row in list_events(conn, "confirmed")]
    rows.sort(key=lambda row: row["id"])
    if not rows:
        raise ValueError("There are no confirmed rows to send.")

    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    zip_path = out_dir / f"confirmed-logs-{stamp}.zip"
    events = []

    for row in rows:
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            fields = {}
        if not isinstance(fields, dict):
            fields = {}
        packed_fields = {key: value for key, value in fields.items() if key not in _SHOT_KEYS}
        evidence = row["evidence"]
        if evidence and str(evidence).lower().endswith((".png", ".webp")):
            evidence = None
        session_file = Path(row["session_file"]).name if row["session_file"] else None
        events.append(
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "patch": row["patch"],
                "session_file": session_file,
                "kind": row["kind"],
                "subject": row["subject"],
                "summary": row["summary"],
                "fields": packed_fields,
                "evidence": evidence,
                "status": row["status"],
            }
        )

    manifest = {
        "app": "PokéForce wiki grabber",
        "sent_at": datetime.now().isoformat(timespec="seconds"),
        "sender": sender.strip(),
        "recipient": SHARE_EMAIL,
        "confirmed_rows": len(events),
        "macros": "off",
        "note": "Confirmed rows only. Pictures, raw rows, rejected rows, and User rows are not included. Spreadsheet macros are turned off.",
    }

    with tempfile.TemporaryDirectory(prefix="pokeforce-share-") as temporary:
        harvest_dir = Path(temporary)
        harvest_files = export_harvests(conn, harvest_dir)
        safe_dir = harvest_dir / "safe"
        safe_dir.mkdir()
        safe_files = [_macro_free_file(path, safe_dir) for path in harvest_files if path.is_file()]
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            archive.writestr("confirmed-events.json", json.dumps(events, ensure_ascii=False, indent=2))
            for path in safe_files:
                archive.write(path, path.name)
    return zip_path, len(events)


def _macro_free_file(source: Path, dest_dir: Path) -> Path:
    """Copy a spreadsheet into the share folder with macros removed."""
    dest = dest_dir / source.name
    suffix = source.suffix.lower()
    if suffix in {".csv", ".sqlite"}:
        dest.write_bytes(source.read_bytes())
        return dest
    if suffix != ".xlsx":
        raise ValueError(f"Refusing to send {source.name}. Only macro-free .xlsx, .csv, and .sqlite files are packed.")
    if _xlsx_has_macros(source):
        _write_macro_free_xlsx(source, dest)
    else:
        dest.write_bytes(source.read_bytes())
    return dest


def _xlsx_has_macros(source: Path) -> bool:
    with zipfile.ZipFile(source) as book:
        names = " ".join(book.namelist()).lower()
        if any(marker in names for marker in _MACRO_MARKERS):
            return True
        for name in book.namelist():
            lowered = name.lower()
            if lowered != "[content_types].xml" and not lowered.endswith(".rels"):
                continue
            text = book.read(name).decode("utf-8", "replace").lower()
            if any(marker in text for marker in _MACRO_MARKERS):
                return True
    return False


def _write_macro_free_xlsx(source: Path, dest: Path) -> None:
    """Rewrite an .xlsx without VBA, macro sheets, or macro-enabled content types."""
    with zipfile.ZipFile(source) as incoming, zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as outgoing:
        for info in incoming.infolist():
            lowered = info.filename.lower()
            if any(marker in lowered for marker in _MACRO_MARKERS):
                continue
            data = incoming.read(info.filename)
            if lowered == "[content_types].xml":
                data = _strip_macro_content_types(data)
            elif lowered.endswith(".rels"):
                data = _strip_macro_relationships(data)
            outgoing.writestr(info.filename, data)


def _strip_macro_content_types(data: bytes) -> bytes:
    root = ElementTree.fromstring(data)
    for child in list(root):
        blob = " ".join(
            [
                child.attrib.get("PartName", ""),
                child.attrib.get("ContentType", ""),
                child.attrib.get("Extension", ""),
            ]
        ).lower()
        if any(marker in blob for marker in _MACRO_MARKERS):
            root.remove(child)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def _strip_macro_relationships(data: bytes) -> bytes:
    root = ElementTree.fromstring(data)
    for child in list(root):
        blob = " ".join([child.attrib.get("Type", ""), child.attrib.get("Target", "")]).lower()
        if any(marker in blob for marker in _MACRO_MARKERS):
            root.remove(child)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def open_share_draft(zip_path: Path, row_count: int, sender: str = "") -> str:
    """Open a draft to the wiki admin. Return how the draft was opened."""
    who = sender.strip() or "a PokéForce player"
    subject = f"PokéForce confirmed logs from {who}"
    body = (
        f"{who} is sending {row_count} confirmed PokéForce log rows.\n\n"
        f"Please attach this file if it is not already attached:\n{zip_path}\n"
    )
    if _outlook_draft(zip_path, subject, body):
        return "outlook"
    query = urllib.parse.urlencode({"subject": subject, "body": body})
    os.startfile(f"mailto:{SHARE_EMAIL}?{query}")
    subprocess.run(["explorer", "/select,", str(zip_path)], check=False)
    return "mail"


def _outlook_draft(zip_path: Path, subject: str, body: str) -> bool:
    """Open an Outlook draft with the zip attached. Return False when Outlook is unavailable."""
    script = Path(tempfile.gettempdir()) / "pokeforce-share-outlook.ps1"
    script.write_text(
        "\n".join(
            [
                '$ErrorActionPreference = "Stop"',
                "try {",
                "  $outlook = New-Object -ComObject Outlook.Application",
                "  $mail = $outlook.CreateItem(0)",
                f"  $mail.To = {json.dumps(SHARE_EMAIL)}",
                f"  $mail.Subject = {json.dumps(subject)}",
                f"  $mail.Body = {json.dumps(body)}",
                f"  $mail.Attachments.Add({json.dumps(str(zip_path))}) | Out-Null",
                "  $mail.Display()",
                "  exit 0",
                "} catch {",
                "  exit 1",
                "}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return False
    finally:
        script.unlink(missing_ok=True)
    return completed.returncode == 0
