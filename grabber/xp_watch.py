"""Read the on-screen skill XP popup and store each new gain.

The client shows awards such as "Woodcutting +15 XP" and does not write them to
the log. The skill banner is the top popup. The item and amount, such as
"You chopped 5 Oak Log.", is the popup in the bottom-right corner.
"""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

from grabber.store import insert_event
from grabber.wiki_index import canonical_title

_AMOUNT = re.compile(r"\+(\d[\d,]*)\s*xp\b", re.IGNORECASE)
_LEVEL = re.compile(r"\blv\.?\s*(\d+)\b", re.IGNORECASE)
_PROGRESS = re.compile(r"(\d[\d,]*)\s*/\s*(\d[\d,]*)\s*xp\b", re.IGNORECASE)
_LEVEL_UP = re.compile(r"level\s*up", re.IGNORECASE)
_LOOT = re.compile(
    r"(?:you|ou)\s*([a-z]{3,14})\s+(?:(\d[\d,]*)|[Il|]|an|a)\s+"
    r"([A-Za-z][\w']*(?:\s+(?!you\b|ou\b)[A-Za-z][\w']*){0,4})",
    re.IGNORECASE,
)
_SKILL_VERBS = {
    "mining": {"mined"},
    "foraging": {"foraged"},
    "woodcutting": {"chopped"},
    "fishing": {"fished", "caught"},
}
_VERB_SKILLS = {
    "mined": "Mining",
    "foraged": "Foraging",
    "chopped": "Woodcutting",
    "fished": "Fishing",
    "caught": "Fishing",
}
_BATTLE_NOISE = re.compile(r"entered the battle|wild .+ appeared|battle log", re.IGNORECASE)
_NOT_SKILL = re.compile(r"\.(?:png|jpe?g)\b|file explorer|clipchamp|visual search", re.IGNORECASE)

_READ_SCRIPT = r"""
Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public class GrabXp {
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
    try { SetProcessDpiAwareness(2); } catch { SetProcessDPIAware(); }
  }
  public static bool Find(IntPtr hWnd, IntPtr lParam) {
    if (!IsWindowVisible(hWnd) || IsIconic(hWnd)) return true;
    var sb = new StringBuilder(512);
    GetWindowText(hWnd, sb, sb.Capacity);
    if (sb.ToString().IndexOf("game-client", StringComparison.OrdinalIgnoreCase) >= 0) {
      GameWindow = hWnd;
      return false;
    }
    return true;
  }
}
"@
[GrabXp]::EnableDpi()
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
$callback = [GrabXp+EnumProc] { param($hwnd, $lparam) [GrabXp]::Find($hwnd, $lparam) }
[void][GrabXp]::EnumWindows($callback, [IntPtr]::Zero)
if ([GrabXp]::GameWindow -eq [IntPtr]::Zero) { exit 0 }
$rect = New-Object GrabXp+RECT
[void][GrabXp]::GetWindowRect([GrabXp]::GameWindow, [ref]$rect)
$winW = $rect.Right - $rect.Left
$winH = $rect.Bottom - $rect.Top
if ($winW -lt 50 -or $winH -lt 50) { exit 0 }
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await([object]$WinRtTask, [type]$ResultType) {
  $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
  $netTask = $asTask.Invoke($null, @($WinRtTask))
  $netTask.Wait(-1) | Out-Null
  $netTask.Result
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { throw 'Windows OCR is not available.' }
function Read-Region($fx, $fy, $fw, $fh, $outPath, $prefix, $scale) {
  $x = $rect.Left + [int]($winW * $fx)
  $y = $rect.Top + [int]($winH * $fy)
  $w = [Math]::Max(20, [int]($winW * $fw))
  $h = [Math]::Max(20, [int]($winH * $fh))
  $shot = New-Object System.Drawing.Bitmap $w, $h
  $shotGraphics = [System.Drawing.Graphics]::FromImage($shot)
  $shotGraphics.CopyFromScreen($x, $y, 0, 0, (New-Object System.Drawing.Size $w, $h))
  $shotGraphics.Dispose()
  $scaledW = $w * $scale
  $scaledH = $h * $scale
  $scaled = New-Object System.Drawing.Bitmap $scaledW, $scaledH
  $graphics = [System.Drawing.Graphics]::FromImage($scaled)
  $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::NearestNeighbor
  $graphics.DrawImage($shot, 0, 0, $scaledW, $scaledH)
  $graphics.Dispose()
  $shot.Dispose()
  $scaled.Save($outPath, [System.Drawing.Imaging.ImageFormat]::Png)
  $scaled.Dispose()
  $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($outPath)) ([Windows.Storage.StorageFile])
  $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
  foreach ($line in $result.Lines) { Write-Output ($prefix + $line.Text) }
}
Read-Region 0.68 0.78 0.32 0.22 $env:GRAB_LOOT 'LOOT|' 2
Read-Region 0.28 0.02 0.38 0.18 $env:GRAB_CROP 'XP|' 3
Read-Region 0.25 0.40 0.50 0.28 $env:GRAB_ACTION 'ACT|' 2
"""


def _number(text: str) -> int:
    return int(text.replace(",", ""))


_SKIP_CONTEXT = (
    "difficulty",
    "fertiliser",
    "fertilizer",
    "harvest:",
    "stress",
    "expected",
    "stage",
    "growing",
    "clear with",
)


def _context(lines: list[str]) -> tuple[str | None, str]:
    """Target name and the result sentence shown with the popup."""
    target = None
    actions: list[str] = []
    for raw in lines:
        text = " ".join(raw.split())
        if not text or not any(character.isalpha() for character in text):
            continue
        lowered = text.lower()
        if any(lowered.startswith(prefix) for prefix in _SKIP_CONTEXT) or _BATTLE_NOISE.search(text):
            continue
        words = text.split()
        if target is None and 1 <= len(words) <= 4 and ":" not in text and not text.endswith("."):
            target = text
            continue
        if len(text) >= 18:
            actions.append(text)
    return target, " ".join(actions)


def _loot_record(drops: list[dict]) -> dict:
    sentences = [f"You {drop['verb']} {drop['quantity']} {drop['item']}." for drop in drops]
    one = len(drops) == 1
    return {
        "verb": drops[0]["verb"],
        "quantity": drops[0]["quantity"] if one else None,
        "item": drops[0]["item"] if one else ", ".join(drop["item"] for drop in drops),
        "drops": drops,
        "loot": " ".join(sentences),
    }


def parse_loot(lines: list[str]) -> dict | None:
    """Read every gather line, such as a Tumblestone toast and a Stone toast together."""
    text = " ".join(" ".join(raw.split()) for raw in lines)
    drops = []
    seen: set[tuple[str, int, str]] = set()
    for match in _LOOT.finditer(text):
        item = match.group(3).strip(" !.")
        if not item or "xp" in item.lower():
            continue
        quantity = _number(match.group(2)) if match.group(2) else 1
        verb = match.group(1).lower()
        key = (verb, quantity, item.casefold())
        if key in seen:
            continue
        seen.add(key)
        drops.append({"verb": verb, "quantity": quantity, "item": item})
    if not drops:
        return None
    return _loot_record(drops)


def _prefer_skill_drops(loot: dict, skill: str) -> dict:
    """Keep the lines for this skill when a leftover toast from another skill is still up."""
    verbs = _SKILL_VERBS.get(skill.casefold())
    if not verbs:
        return loot
    matched = [drop for drop in loot["drops"] if drop["verb"] in verbs]
    if not matched or len(matched) == len(loot["drops"]):
        return loot
    return _loot_record(matched)


def parse_toast(
    lines: list[str],
    action_lines: list[str] | None = None,
    loot_lines: list[str] | None = None,
) -> dict | None:
    """Turn the skill banner, plus the on-screen action, into one XP fact.

    The banner always carries a skill and an amount. The amount changes, and the
    banner does not name the harvest, catch, or other action that caused it.
    """
    amount = None
    level = None
    leveled_up = False
    progress = None
    skill = None
    for line in lines:
        text = " ".join(line.split())
        if not text:
            continue
        if _LEVEL_UP.search(text):
            leveled_up = True
        found_level = _LEVEL.search(text)
        if found_level:
            level = int(found_level.group(1))
        found_progress = _PROGRESS.search(text)
        if found_progress and not text.strip().startswith("+"):
            progress = (_number(found_progress.group(1)), _number(found_progress.group(2)))
        found_amount = _AMOUNT.search(text)
        if found_amount:
            amount = _number(found_amount.group(1))
            if text.strip().startswith("+"):
                continue
            remainder = _AMOUNT.sub("", text).strip(" -")
            if remainder and any(character.isalpha() for character in remainder) and not _NOT_SKILL.search(remainder):
                skill = skill or remainder
            continue
        if found_level or found_progress:
            continue
        if _NOT_SKILL.search(text):
            continue
        if any(character.isalpha() for character in text):
            skill = skill or text
    target, action = _context(action_lines or [])
    loot = parse_loot(loot_lines or [])
    if amount is None:
        if not loot:
            return None
        skill = _VERB_SKILLS.get(loot["verb"], skill or "XP")
        return {
            "skill": skill,
            "amount": None,
            "level": level,
            "leveled_up": leveled_up,
            "progress_current": progress[0] if progress else None,
            "progress_next": progress[1] if progress else None,
            "target": target,
            "action": action,
            "item": loot["item"],
            "quantity": loot["quantity"],
            "verb": loot["verb"],
            "drops": loot["drops"],
            "loot": loot["loot"],
            "summary": loot["loot"],
            "signature": f"loot|{loot['loot']}",
            "banner_key": f"loot|{loot['loot']}",
        }
    skill = skill or (loot["item"] if loot else None) or target or "XP"
    if loot:
        loot = _prefer_skill_drops(loot, skill)
    level_text = f" at level {level}" if level else ""
    up_text = ", level up" if leveled_up else ""
    progress_text = ""
    if progress:
        progress_text = f" Skill XP {progress[0]:,} / {progress[1]:,}."
    cause = ""
    if loot:
        cause += f" {loot['loot']}"
    elif target:
        cause += f" Target: {target}."
    if action and not loot:
        cause += f" On screen: {action}"
    summary = f"{skill} gained {amount:,} XP{level_text}{up_text}.{progress_text}{cause}"
    progress_key = f"{progress[0]}|{progress[1]}" if progress else ""
    banner_key = f"{skill}|{amount}|{level}|{progress_key}"
    return {
        "skill": skill,
        "amount": amount,
        "level": level,
        "leveled_up": leveled_up,
        "progress_current": progress[0] if progress else None,
        "progress_next": progress[1] if progress else None,
        "target": target,
        "action": action,
        "item": loot["item"] if loot else None,
        "quantity": loot["quantity"] if loot else None,
        "verb": loot["verb"] if loot else None,
        "drops": loot["drops"] if loot else [],
        "loot": loot["loot"] if loot else "",
        "summary": summary.strip(),
        "signature": banner_key,
        "banner_key": banner_key,
    }


def _temp_png(prefix: str) -> Path:
    handle, name = tempfile.mkstemp(prefix=prefix, suffix=".png")
    os.close(handle)
    return Path(name)


def _discard(paths: list[Path | None]) -> None:
    for path in paths:
        if path is not None:
            path.unlink(missing_ok=True)


def read_toast() -> tuple[list[str], list[str], list[str], list[Path]]:
    """OCR the skill banner, the center panel, and the bottom-right loot popup."""
    banner = _temp_png("grabber-xp-")
    action = _temp_png("grabber-act-")
    loot = _temp_png("grabber-loot-")
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", _READ_SCRIPT],
        capture_output=True,
        text=True,
        env={
            **dict(**os.environ),
            "GRAB_CROP": str(banner),
            "GRAB_ACTION": str(action),
            "GRAB_LOOT": str(loot),
        },
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    images = [banner, action, loot]
    if completed.returncode != 0:
        _discard(images)
        message = (completed.stderr or completed.stdout or "XP read failed").strip()
        raise RuntimeError(message.splitlines()[-1] if message else "XP read failed")
    banner_lines = [line[3:] for line in completed.stdout.splitlines() if line.startswith("XP|")]
    action_lines = [line[4:] for line in completed.stdout.splitlines() if line.startswith("ACT|")]
    loot_lines = [line[5:] for line in completed.stdout.splitlines() if line.startswith("LOOT|")]
    return banner_lines, action_lines, loot_lines, images


def _save_images(images: list[Path | None], folder: Path, stamp: str) -> list[str | None]:
    """Move crops into the screenshot folder. Slots stay aligned: banner, action, loot."""
    folder.mkdir(parents=True, exist_ok=True)
    saved: list[str | None] = []
    for label, path in zip(("banner", "action", "loot"), images):
        if path is None or not path.is_file():
            if path is not None:
                path.unlink(missing_ok=True)
            saved.append(None)
            continue
        dest = folder / f"{stamp}-xp-{label}.png"
        path.replace(dest)
        saved.append(str(dest))
    for path in images[3:]:
        if path is not None:
            path.unlink(missing_ok=True)
    return saved


def _xp_fields(parsed: dict, saved: list[str | None]) -> dict:
    return {
        "skill": parsed["skill"],
        "amount": parsed["amount"],
        "level": parsed["level"],
        "leveled_up": parsed["leveled_up"],
        "progress_current": parsed["progress_current"],
        "progress_next": parsed["progress_next"],
        "target": parsed.get("target"),
        "action": parsed.get("action"),
        "item": parsed.get("item"),
        "quantity": parsed.get("quantity"),
        "verb": parsed.get("verb"),
        "drops": parsed.get("drops") or [],
        "loot": parsed.get("loot") or "",
        "screenshot": saved[0] if saved else None,
        "action_screenshot": saved[1] if len(saved) > 1 else None,
        "loot_screenshot": saved[2] if len(saved) > 2 else None,
    }


def _rewrite_summary(parsed: dict) -> None:
    """Rebuild the row text once the XP amount is known."""
    amount = parsed.get("amount")
    skill = parsed.get("skill") or "XP"
    loot = parsed.get("loot") or ""
    if amount is None:
        parsed["summary"] = loot or skill
        return
    level_text = f" at level {parsed['level']}" if parsed.get("level") else ""
    up_text = ", level up" if parsed.get("leveled_up") else ""
    progress_text = ""
    if parsed.get("progress_current") is not None and parsed.get("progress_next") is not None:
        progress_text = f" Skill XP {parsed['progress_current']:,} / {parsed['progress_next']:,}."
    summary = f"{skill} gained {amount:,} XP{level_text}{up_text}.{progress_text}"
    if loot:
        summary = f"{summary} {loot}"
    parsed["summary"] = summary.strip()
    progress_key = ""
    if parsed.get("progress_current") is not None:
        progress_key = f"{parsed['progress_current']}|{parsed.get('progress_next') or ''}"
    parsed["banner_key"] = f"{skill}|{amount}|{parsed.get('level')}|{progress_key}"
    parsed["signature"] = parsed["banner_key"]


def _amount_from_progress(conn, parsed: dict, before_id: int | None = None) -> int | None:
    """The +N label is easy to miss. The skill bar still shows the new total."""
    current = parsed.get("progress_current")
    skill = parsed.get("skill")
    if not isinstance(current, int) or not skill:
        return None
    sql = "SELECT id, fields_json FROM events WHERE kind = 'xp'"
    args: list[int] = []
    if before_id is not None:
        sql += " AND id < ?"
        args.append(before_id)
    sql += " ORDER BY id DESC LIMIT 30"
    rows = conn.execute(sql, args).fetchall()
    for row in rows:
        fields = json.loads(row["fields_json"])
        if fields.get("skill") != skill:
            continue
        previous = fields.get("progress_current")
        if not isinstance(previous, int):
            continue
        gained = current - previous
        if 0 < gained <= 100_000:
            return gained
        return None
    return None


def store_xp(conn, parsed: dict, images: list[Path | None], folder: Path, index: dict[str, str]) -> bool:
    """Save one XP gain. Pictures are kept only when the row is new."""
    if parsed.get("amount") is None:
        gained = _amount_from_progress(conn, parsed)
        if gained is not None:
            parsed["amount"] = gained
            _rewrite_summary(parsed)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    subject = canonical_title(parsed["skill"], index) if index else parsed["skill"]
    saved = _save_images(images, folder, stamp)
    evidence = next((path for path in saved if path), None)
    stored = insert_event(
        conn,
        patch="2026-12 public test",
        session_file=None,
        kind="xp",
        subject=subject,
        summary=parsed["summary"],
        fields=_xp_fields(parsed, saved),
        evidence=evidence,
        fingerprint=f"xp-popup:{parsed['signature']}:{stamp}",
    )
    if stored:
        conn.commit()
        return True
    _discard([Path(path) for path in saved if path])
    return False


def _same_popup(fields: dict, parsed: dict) -> bool:
    return (
        fields.get("skill") == parsed["skill"]
        and fields.get("amount") == parsed["amount"]
        and fields.get("level") == parsed["level"]
        and fields.get("progress_current") == parsed["progress_current"]
    )


def _merge_drops(fields: dict, parsed: dict) -> dict | None:
    """Add loot lines that were not on the row yet. Return None when nothing is new."""
    stored = list(fields.get("drops") or [])
    if not stored and fields.get("loot"):
        previous = parse_loot([fields["loot"]])
        stored = previous["drops"] if previous else []
    seen = {(drop["verb"], drop["quantity"], drop["item"].casefold()) for drop in stored}
    merged = list(stored)
    for drop in parsed.get("drops") or []:
        key = (drop["verb"], drop["quantity"], drop["item"].casefold())
        if key in seen:
            continue
        seen.add(key)
        merged.append(drop)
    if not merged or len(merged) == len(stored):
        return None
    return _loot_record(merged)


def attach_loot(conn, parsed: dict, images: list[Path | None], folder: Path) -> bool:
    """Add loot lines to the XP row for this popup, including a second item that appears later."""
    if not parsed.get("loot"):
        _discard(images)
        return False
    rows = conn.execute(
        """
        SELECT id, summary, fields_json FROM events
        WHERE kind = 'xp'
        ORDER BY id DESC
        LIMIT 8
        """
    ).fetchall()
    match = None
    fields = None
    for row in rows:
        current = json.loads(row["fields_json"])
        if _same_popup(current, parsed):
            match = row
            fields = current
            break
    record = _merge_drops(fields, parsed) if fields is not None else None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    saved = _save_images(images, folder, stamp)
    loot_shot = saved[2] if len(saved) > 2 else None
    _discard([Path(path) for path in saved[:2] if path])
    if match is None or fields is None or record is None:
        if loot_shot:
            Path(loot_shot).unlink(missing_ok=True)
        return False
    fields["item"] = record["item"]
    fields["quantity"] = record["quantity"]
    fields["verb"] = record["verb"]
    fields["drops"] = record["drops"]
    old_loot = fields.get("loot") or ""
    fields["loot"] = record["loot"]
    if loot_shot:
        fields["loot_screenshot"] = loot_shot
    summary = match["summary"].rstrip()
    if old_loot and old_loot in summary:
        summary = summary.replace(old_loot, "").rstrip()
    summary = f"{summary} {record['loot']}".strip()
    conn.execute(
        "UPDATE events SET summary = ?, fields_json = ? WHERE id = ?",
        (summary, json.dumps(fields, ensure_ascii=False), match["id"]),
    )
    conn.commit()
    parsed["summary"] = summary
    return True


def fill_xp(conn, parsed: dict, images: list[Path | None], folder: Path) -> bool:
    """Add the XP banner onto a harvest already stored from its loot line."""
    del folder
    if parsed.get("amount") is None:
        _discard(images)
        return False
    rows = conn.execute(
        """
        SELECT id, summary, fields_json FROM events
        WHERE kind = 'xp'
        ORDER BY id DESC
        LIMIT 8
        """
    ).fetchall()
    match = None
    fields = None
    incoming = parsed.get("loot") or ""
    for row in rows:
        current = json.loads(row["fields_json"])
        if current.get("amount") not in (None, ""):
            continue
        stored = current.get("loot") or ""
        if not stored:
            continue
        if incoming and stored not in incoming and incoming not in stored:
            continue
        match = row
        fields = current
        break
    _discard(images)
    if match is None or fields is None:
        return False
    loot = incoming or fields.get("loot") or ""
    summary = parsed["summary"].rstrip()
    if loot and loot not in summary:
        summary = f"{summary} {loot}".strip()
    fields["skill"] = parsed["skill"]
    fields["amount"] = parsed["amount"]
    fields["level"] = parsed["level"]
    fields["leveled_up"] = parsed["leveled_up"]
    fields["progress_current"] = parsed["progress_current"]
    fields["progress_next"] = parsed["progress_next"]
    fields["loot"] = loot
    if parsed.get("drops"):
        fields["drops"] = parsed["drops"]
        fields["item"] = parsed.get("item")
        fields["quantity"] = parsed.get("quantity")
        fields["verb"] = parsed.get("verb")
    conn.execute(
        "UPDATE events SET summary = ?, fields_json = ? WHERE id = ?",
        (summary, json.dumps(fields, ensure_ascii=False), match["id"]),
    )
    conn.commit()
    parsed["summary"] = summary
    return True


def _drop_keys(parsed: dict) -> set[tuple[str, int, str]]:
    return {
        (drop["verb"], drop["quantity"], drop["item"].casefold())
        for drop in parsed.get("drops") or []
    }


class XpTracker:
    """One harvest stays one row while its popup is still on screen."""

    def __init__(self) -> None:
        self.banner_key = ""
        self.loot = ""
        self.drops: set[tuple[str, int, str]] = set()
        self.progress: int | None = None
        self.misses = 0

    def _remember(self, parsed: dict, drops: set[tuple[str, int, str]]) -> None:
        self.banner_key = parsed["banner_key"]
        self.loot = parsed.get("loot") or self.loot
        self.drops = drops
        if parsed.get("progress_current") is not None:
            self.progress = parsed["progress_current"]
        self.misses = 0

    def take(self, parsed: dict | None, images: list[Path]) -> tuple[str, dict, list[Path]] | None:
        if parsed is None:
            self.misses += 1
            if self.misses >= 2:
                self.banner_key = ""
                self.loot = ""
                self.drops = set()
                self.progress = None
            _discard(images)
            return None
        drops = _drop_keys(parsed)
        progress = parsed.get("progress_current")
        new_rock = progress is not None and self.progress is not None and progress != self.progress
        same = bool(self.drops and drops and not new_rock and (drops & self.drops))
        if same and parsed["banner_key"] == self.banner_key:
            if drops > self.drops:
                self._remember(parsed, self.drops | drops)
                return ("xp_loot", parsed, images)
            self.misses = 0
            _discard(images)
            return None
        if same and self.banner_key.startswith("loot|") and parsed.get("amount") is not None:
            self._remember(parsed, self.drops | drops)
            return ("xp_fill", parsed, images)
        if same and (parsed.get("amount") is None or drops <= self.drops):
            if drops > self.drops:
                self._remember(parsed, self.drops | drops)
                return ("xp_loot", parsed, images)
            self.misses = 0
            _discard(images)
            return None
        self._remember(parsed, drops or self.drops)
        return ("xp", parsed, images)


class XpWatch:
    """Poll the popup on a background thread so the window stays responsive."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._tracker = XpTracker()
        self._queue: queue.Queue = queue.Queue()

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._tracker = XpTracker()
        self._thread = threading.Thread(target=self._run, name="xp-watch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def drain(self) -> list[tuple[str, object]]:
        items = []
        while True:
            try:
                items.append(self._queue.get_nowait())
            except queue.Empty:
                return items

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                banner_lines, action_lines, loot_lines, images = read_toast()
            except Exception as exc:  # noqa: BLE001 - report and keep watching
                self._queue.put(("error", str(exc)))
                self._stop.wait(2)
                continue
            parsed = parse_toast(banner_lines, action_lines, loot_lines)
            decision = self._tracker.take(parsed, images)
            if decision is not None:
                self._queue.put(decision)
            self._stop.wait(0.15)
