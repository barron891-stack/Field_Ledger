"""Save a screenshot of the game window next to a recorded fact."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from grabber.items import is_item_thumbnail
from grabber.store import (
    EDITOR_MODE,
    auto_screenshot_kinds,
    picture_retention_seconds,
    player_mode,
    preserve_editor_photos,
    stamp_picture_mode,
)

_SHOT_KEYS = ("screenshot", "action_screenshot", "loot_screenshot")
LOG_PICTURE_SUFFIXES = (".png", ".webp")
WEBP_QUALITY = 80


def is_log_picture(value: str | None) -> bool:
    return str(value or "").lower().endswith(LOG_PICTURE_SUFFIXES)


def keep_log_picture(path: Path) -> Path:
    """Save a log picture as WebP when that file is smaller than the PNG."""
    path = Path(path)
    webp = path.with_suffix(".webp")
    if path.suffix.lower() == ".webp":
        return path
    if not path.is_file():
        return webp if webp.is_file() else path
    if path.suffix.lower() != ".png":
        return path
    try:
        from PIL import Image

        with Image.open(path) as image:
            image.convert("RGB").save(webp, "WEBP", quality=WEBP_QUALITY, method=4)
    except OSError:
        webp.unlink(missing_ok=True)
        return path
    if not webp.is_file() or webp.stat().st_size <= 0 or webp.stat().st_size >= path.stat().st_size:
        webp.unlink(missing_ok=True)
        return path
    path.unlink(missing_ok=True)
    return webp


def compress_event_pictures(conn, event_ids: list[int] | None = None) -> int:
    """Rewrite saved log pictures to WebP after the row and any item crop are stored."""
    if event_ids is not None and not event_ids:
        return 0
    sql = "SELECT id, evidence, fields_json FROM events"
    args: list[object] = []
    if event_ids is not None:
        sql += f" WHERE id IN ({','.join('?' for _ in event_ids)})"
        args = [int(event_id) for event_id in event_ids]
    changed = 0
    for row in conn.execute(sql, args):
        fields = _fields(row["fields_json"])
        evidence = row["evidence"]
        updated = False
        kept_paths: dict[str, str] = {}
        for key in _SHOT_KEYS:
            value = fields.get(key)
            if not value:
                continue
            kept = keep_log_picture(Path(value))
            kept_paths[str(value)] = str(kept)
            if str(kept) != str(value):
                fields[key] = str(kept)
                updated = True
        if evidence and is_log_picture(evidence):
            kept = kept_paths.get(str(evidence)) or str(keep_log_picture(Path(evidence)))
            if kept != str(evidence):
                evidence = kept
                updated = True
        if updated:
            conn.execute(
                "UPDATE events SET fields_json = ?, evidence = ? WHERE id = ?",
                (json.dumps(fields, ensure_ascii=False), evidence, row["id"]),
            )
            changed += 1
    if changed:
        conn.commit()
    return changed


def capture(dest: Path) -> Path:
    """Capture the game window at full resolution.

    A non-DPI-aware capture only sees the scaled desktop (for example 1707x1067
    on a 2560x1600 screen) and cuts off the rest of the window.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    script = r"""
Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public class GrabCapture {
  [DllImport("shcore.dll")] static extern int SetProcessDpiAwareness(int awareness);
  [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
  public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc lpEnumFunc, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
  [StructLayout(LayoutKind.Sequential)]
  public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
  public static IntPtr GameWindow;
  public static void EnableDpi() {
    try { SetProcessDpiAwareness(2); }
    catch { SetProcessDPIAware(); }
  }
  public static bool Find(IntPtr hWnd, IntPtr lParam) {
    if (!IsWindowVisible(hWnd) || IsIconic(hWnd)) return true;
    var sb = new StringBuilder(512);
    GetWindowText(hWnd, sb, sb.Capacity);
    var title = sb.ToString();
    if (title.IndexOf("game-client", StringComparison.OrdinalIgnoreCase) >= 0) {
      GameWindow = hWnd;
      return false;
    }
    return true;
  }
}
"@
[GrabCapture]::EnableDpi()
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$callback = [GrabCapture+EnumProc] { param($hwnd, $lparam) [GrabCapture]::Find($hwnd, $lparam) }
[void][GrabCapture]::EnumWindows($callback, [IntPtr]::Zero)
$left = 0
$top = 0
$width = 0
$height = 0
if ([GrabCapture]::GameWindow -ne [IntPtr]::Zero) {
  $rect = New-Object GrabCapture+RECT
  [void][GrabCapture]::GetWindowRect([GrabCapture]::GameWindow, [ref]$rect)
  $left = $rect.Left
  $top = $rect.Top
  $width = $rect.Right - $rect.Left
  $height = $rect.Bottom - $rect.Top
}
if ($width -lt 50 -or $height -lt 50) {
  $bounds = [System.Windows.Forms.SystemInformation]::VirtualScreen
  $left = $bounds.X
  $top = $bounds.Y
  $width = $bounds.Width
  $height = $bounds.Height
}
$bmp = New-Object System.Drawing.Bitmap $width, $height
$graphics = [System.Drawing.Graphics]::FromImage($bmp)
$graphics.CopyFromScreen($left, $top, 0, 0, (New-Object System.Drawing.Size $width, $height))
$bmp.Save($env:GRAB_OUT, [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose()
$bmp.Dispose()
"""
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
        capture_output=True,
        text=True,
        env={**dict(**__import__("os").environ), "GRAB_OUT": str(dest)},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if completed.returncode != 0 or not dest.is_file():
        message = (completed.stderr or completed.stdout or "screenshot failed").strip()
        raise RuntimeError(message)
    return dest


def capture_for_events(conn, event_ids: list[int], folder: Path) -> tuple[int, str | None]:
    """Screenshot the game window for new facts whose kind is enabled.

    The picture is stored on the row. A log citation already in evidence is left as it is.
    Location rows are logged without a picture. Tracker rows get one shared picture from capture_for_tracker_events.
    """
    enabled = auto_screenshot_kinds(conn)
    taken = 0
    error = None
    for event_id in event_ids:
        row = conn.execute(
            "SELECT kind, evidence, fields_json FROM events WHERE id = ?",
            (event_id,),
        ).fetchone()
        if row is None or row["kind"] not in enabled or row["kind"] in {"location", "tracker"}:
            continue
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        dest = folder / f"{stamp}-{row['kind']}-{event_id}.png"
        try:
            capture(dest)
        except RuntimeError as exc:
            error = str(exc)
            continue
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            fields = {}
        if not isinstance(fields, dict):
            fields = {}
        fields["screenshot"] = str(dest)
        fields = stamp_picture_mode(conn, fields, row["evidence"] or str(dest))
        evidence = row["evidence"] or str(dest)
        conn.execute(
            "UPDATE events SET fields_json = ?, evidence = ? WHERE id = ?",
            (json.dumps(fields, ensure_ascii=False), evidence, event_id),
        )
        compress_event_pictures(conn, [event_id])
        taken += 1
    if taken:
        conn.commit()
    return taken, error


def capture_for_tracker_events(conn, event_ids: list[int], folder: Path) -> tuple[int, str | None]:
    """Save one game picture for new shiny-tracker rows from this watch pass."""
    rows = []
    for event_id in event_ids:
        row = conn.execute(
            "SELECT id, kind, subject, evidence, fields_json FROM events WHERE id = ?",
            (event_id,),
        ).fetchone()
        if row is None or row["kind"] != "tracker" or str(row["subject"] or "") == "Shiny log":
            continue
        fields = _fields(row["fields_json"])
        if fields.get("screenshot"):
            continue
        rows.append(row)
    if not rows:
        return 0, None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    dest = folder / f"{stamp}-tracker.png"
    try:
        capture(dest)
    except RuntimeError as exc:
        return 0, str(exc)
    taken = 0
    for row in rows:
        fields = _fields(row["fields_json"])
        fields["screenshot"] = str(dest)
        fields = stamp_picture_mode(conn, fields, row["evidence"] or str(dest))
        conn.execute(
            "UPDATE events SET fields_json = ? WHERE id = ?",
            (json.dumps(fields, ensure_ascii=False), row["id"]),
        )
        taken += 1
    if taken:
        compress_event_pictures(conn, [int(row["id"]) for row in rows])
        conn.commit()
    return taken, None


def pictures_for_event(evidence: str | None, fields_json: str | None) -> list[tuple[str, Path]]:
    """Pictures saved with one log row, labeled for the review menu."""
    fields = _fields(fields_json)
    labeled = (
        ("screenshot", "Banner"),
        ("action_screenshot", "Action"),
        ("loot_screenshot", "Loot"),
    )
    found: list[tuple[str, Path]] = []
    seen: set[Path] = set()
    for key, label in labeled:
        value = fields.get(key)
        if not value:
            continue
        path = Path(value)
        if path in seen:
            continue
        seen.add(path)
        if key == "screenshot" and not fields.get("action_screenshot") and not fields.get("loot_screenshot"):
            label = "Picture"
        found.append((label, path))
    if evidence and is_log_picture(evidence):
        path = Path(evidence)
        if path not in seen:
            found.append(("Picture", path))
    return found


def _when(value: str | None):
    try:
        return datetime.fromisoformat(str(value or ""))
    except (TypeError, ValueError):
        return None


def _battle_has_species(summary: str | None, fields: dict, species: str) -> bool:
    wanted = species.casefold()
    names: list[str] = []
    for key in ("wild_species", "wild_seen"):
        raw = fields.get(key) or []
        if isinstance(raw, list):
            names.extend(str(item) for item in raw if item)
    if any(name.casefold() == wanted for name in names):
        return True
    text = str(summary or "").casefold()
    return wanted in text and ("wild battle:" in text or "caught" in text)


def pictures_for_tracker(conn, row) -> list[tuple[str, Path]]:
    """Use the nearby battle picture for a shiny-tracker row, which is saved without its own screenshot."""
    species = str(row["subject"] or "").strip()
    if not species or species == "Shiny log":
        return []
    stamp = _when(row["created_at"] if "created_at" in row.keys() else None)
    if stamp is None:
        return []
    best: list[tuple[str, Path]] = []
    best_delta: float | None = None
    for battle in conn.execute(
        """
        SELECT created_at, summary, evidence, fields_json
        FROM events
        WHERE kind = 'battle'
        ORDER BY id DESC
        """
    ):
        fields = _fields(battle["fields_json"])
        if not _battle_has_species(battle["summary"], fields, species):
            continue
        when = _when(battle["created_at"])
        if when is None:
            continue
        delta = abs((when - stamp).total_seconds())
        if delta > 180:
            continue
        pictures = [
            (label, path)
            for label, path in pictures_for_event(battle["evidence"], battle["fields_json"])
            if path.is_file()
        ]
        if not pictures:
            continue
        if best_delta is None or delta < best_delta:
            best = pictures
            best_delta = delta
    return best


def _picture_paths(evidence: str | None, fields: dict) -> list[Path]:
    found: list[Path] = []
    values = [evidence, *(fields.get(key) for key in _SHOT_KEYS)]
    for value in values:
        if not value or not is_log_picture(value):
            continue
        path = Path(value)
        if path not in found:
            found.append(path)
    return found


def _fields(raw: str | None) -> dict:
    try:
        fields = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return fields if isinstance(fields, dict) else {}


def _user_picture(evidence: str | None, fields: dict) -> bool:
    """Hotkey screenshots are kept. The user took those on purpose."""
    values = [evidence, *(fields.get(key) for key in _SHOT_KEYS)]
    return any(value and "-hotkey." in str(value).lower() for value in values)


def release_pictures(conn, folder: Path, event_ids: list[int] | None = None) -> int:
    """Drop pictures for confirmed rows. A file stays if a raw or rejected row still uses it."""
    folder = folder.resolve()
    db_path = folder.parent / "grabber.sqlite"
    rows = conn.execute("SELECT id, status, evidence, fields_json FROM events").fetchall()
    kept: set[Path] = set()
    targets = []
    wanted = None if event_ids is None else set(event_ids)
    for row in rows:
        fields = _fields(row["fields_json"])
        paths = _picture_paths(row["evidence"], fields)
        if row["status"] != "confirmed" or _user_picture(row["evidence"], fields):
            for path in paths:
                try:
                    kept.add(path.resolve())
                except OSError:
                    kept.add(path)
            continue
        if wanted is not None and row["id"] not in wanted:
            for path in paths:
                try:
                    kept.add(path.resolve())
                except OSError:
                    kept.add(path)
            continue
        targets.append((row, fields, paths))
    deleted = 0
    for row, fields, paths in targets:
        changed = False
        for key in _SHOT_KEYS:
            if key in fields:
                fields.pop(key, None)
                changed = True
        evidence = row["evidence"]
        if evidence and is_log_picture(evidence):
            evidence = None
            changed = True
        if changed:
            conn.execute(
                "UPDATE events SET fields_json = ?, evidence = ? WHERE id = ?",
                (json.dumps(fields, ensure_ascii=False), evidence, row["id"]),
            )
        for path in paths:
            try:
                resolved = path.resolve()
            except OSError:
                resolved = path
            if resolved in kept:
                continue
            if folder not in resolved.parents and resolved.parent != folder:
                continue
            if is_item_thumbnail(resolved, db_path):
                continue
            if resolved.is_file():
                resolved.unlink()
                deleted += 1
            kept.add(resolved)
    if targets:
        conn.commit()
    return deleted


def expire_player_pictures(conn, folder: Path, db_path: Path) -> int:
    """In player mode, drop log pictures after the chosen keep time. Item thumbnails stay."""
    if not player_mode(conn):
        return 0
    from grabber.items import backfill_loot_thumbnails, fill_base_thumbnails_from_quality, keep_item_thumbnails
    from grabber.store import backfill_editor_picture_marks

    backfill_editor_picture_marks(conn)
    backfill_loot_thumbnails(conn, db_path)
    keep_item_thumbnails(conn, db_path)
    fill_base_thumbnails_from_quality(conn, db_path)
    seconds = picture_retention_seconds(conn)
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=seconds)
    folder = folder.resolve()
    rows = conn.execute("SELECT id, created_at, summary, evidence, fields_json FROM events").fetchall()
    kept: set[Path] = set()
    targets = []
    for row in rows:
        fields = _fields(row["fields_json"])
        paths = _picture_paths(row["evidence"], fields)
        created = _parse_created(row["created_at"])
        editor_photo = fields.get("picture_mode") == EDITOR_MODE
        hotkey = str(row["summary"] or "") == "Hotkey screenshot"
        still_kept = seconds > 0 and (created is None or created > cutoff)
        if hotkey or still_kept or (editor_photo and preserve_editor_photos(conn)):
            for path in paths:
                try:
                    kept.add(path.resolve())
                except OSError:
                    kept.add(path)
            continue
        targets.append((row, fields, paths))
    deleted = 0
    for row, fields, paths in targets:
        changed = False
        for key in _SHOT_KEYS:
            if key in fields:
                fields.pop(key, None)
                changed = True
        evidence = row["evidence"]
        if evidence and is_log_picture(evidence):
            evidence = None
            changed = True
        if changed:
            conn.execute(
                "UPDATE events SET fields_json = ?, evidence = ? WHERE id = ?",
                (json.dumps(fields, ensure_ascii=False), evidence, row["id"]),
            )
        for path in paths:
            try:
                resolved = path.resolve()
            except OSError:
                resolved = path
            if resolved in kept:
                continue
            if folder not in resolved.parents and resolved.parent != folder:
                continue
            from grabber.items import is_item_thumbnail

            if is_item_thumbnail(resolved, db_path):
                continue
            if resolved.is_file():
                resolved.unlink()
                deleted += 1
            kept.add(resolved)
    if targets:
        conn.commit()
    drop_unreferenced_pictures(conn, folder)
    return deleted


def _parse_created(value: str | None) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def drop_unreferenced_pictures(conn, folder: Path) -> int:
    """Delete screenshot files that no remaining row still points at."""
    db_path = folder.parent / "grabber.sqlite"
    if not folder.is_dir():
        return 0
    kept: set[str] = set()
    for row in conn.execute("SELECT evidence, fields_json FROM events"):
        for path in _picture_paths(row["evidence"], _fields(row["fields_json"])):
            kept.add(_picture_key(path))
    deleted = 0
    try:
        entries = [path for suffix in LOG_PICTURE_SUFFIXES for path in folder.glob(f"*{suffix}")]
    except OSError:
        return 0
    for path in entries:
        if _picture_key(path) in kept:
            continue
        if is_item_thumbnail(path, db_path):
            continue
        path.unlink(missing_ok=True)
        deleted += 1
    return deleted


def _picture_key(path: Path) -> str:
    try:
        return os.path.normcase(os.path.abspath(path))
    except OSError:
        return os.path.normcase(str(path))
