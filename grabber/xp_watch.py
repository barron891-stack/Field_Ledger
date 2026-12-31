"""Read the on-screen skill XP popup and store each new gain.

The client shows awards such as "Woodcutting +15 XP" and does not write them to
the log. The skill banner is the top popup. The item and amount, such as
"You chopped 5 Oak Log.", is the popup in the bottom-right corner.
"""

from __future__ import annotations

import difflib
import json
import os
import queue
import re
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from grabber.availability import normalize_place
from grabber.battle_levels import LEVEL_FIELDS, BattleLevels, parse_plate_lines, with_level, with_plate_reader
from grabber.store import connect, insert_event, stamp_picture_mode, update_event
from grabber.wiki_index import canonical_title, place_title, title_index

_AMOUNT = re.compile(r"\+(\d[\d,]*)\s*xp\b", re.IGNORECASE)
_LEVEL = re.compile(r"\blv\.?\s*(\d+)\b", re.IGNORECASE)
_PROGRESS = re.compile(r"(\d[\d,]*)\s*/\s*(\d[\d,]*)\s*xp\b", re.IGNORECASE)
_LEVEL_UP = re.compile(r"level\s*up", re.IGNORECASE)
_LOOT = re.compile(
    r"(?:you|ou)\s+"
    r"([a-z]{3,14})\s+"
    r"(?:(\d[\d,]*)\s+x|(\d[\d,]*)|[Il|]|an|a)\s+"
    r"([A-Za-z][\w'-]*(?:\s+(?!you\b|ou\b)[A-Za-z][\w'-]*){0,5})",
    re.IGNORECASE,
)
_LOOT_START = re.compile(
    r"^(?:you|ou)\s*(?:foraged|mined|chopped|fished|caught|gather(?:ed)?|collect(?:ed)?|harvested)\b",
    re.IGNORECASE,
)
_TIMES_VERBS = {"gather", "gathered", "collect", "collected"}
_FARM_SKILLS = {"berry farming", "apricorn farming", "trim"}
KNOWN_SKILLS = {
    "foraging",
    "mining",
    "woodcutting",
    "fishing",
    "berry farming",
    "apricorn farming",
    "trim",
}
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
_BATTLE_NOISE = re.compile(
    r"entered the battle|wild .+ appeared|battle log|exp\.?\s*points|was caught",
    re.IGNORECASE,
)
_BATTLE_EXP = re.compile(
    r"([A-Za-z][A-Za-z']*)\s+gained\s+(\d+)\s+exp\.?(?:\s+points)?",
    re.IGNORECASE,
)
_BATTLE_CAUGHT = re.compile(
    r"([A-Za-z][A-Za-z']*)\s+was\s+caught\b",
    re.IGNORECASE,
)
_BATTLE_CAUGHT_GENERIC = re.compile(r"pok[eé]mon\s+was\s+caught", re.IGNORECASE)
_BATTLE_NAME = r"[A-Za-z][A-Za-z0-9'♂♀.-]*"
# OCR often reads the possessive as Ns or Rs, such as OddisNs.
_BATTLE_POSSESSIVE = r"(?:'s|Ns|Rs)"
_BATTLE_STOLE = re.compile(
    rf"(?:({_BATTLE_NAME})\s+)?stole\s+({_BATTLE_NAME}){_BATTLE_POSSESSIVE}\s+(.+?)(?:!|$)",
    re.IGNORECASE,
)
_BATTLE_DROPPED = re.compile(
    rf"(?:the\s+wild\s+)?({_BATTLE_NAME})\s+dropped\s+(?:an?\s+|the\s+)?(.+?)(?:!|$)",
    re.IGNORECASE,
)
_BATTLE_WILD = re.compile(
    rf"\bwild\s+({_BATTLE_NAME})\b",
    re.IGNORECASE,
)
_GENERIC_CATCH = {"pokemon", "pokémon", "the", "mon", "a"}
_NOT_WILD = _GENERIC_CATCH | {"horde", "hordes"}
_GRABBER_UI = (
    "add a note from the game",
    "save a screenshot",
    "auto screenshot",
    "add loot line",
    "shiny tracker",
    "mark raw",
    "mark user",
    "wiki page",
    "confirm reject",
    "summary detail",
)
_NOT_SKILL = re.compile(r"\.(?:png|jpe?g)\b|file explorer|clipchamp|visual search", re.IGNORECASE)
_CLOCK = re.compile(r"\b\d{1,2}:\d{2}\s*[ap]m\b", re.IGNORECASE)
_WEATHER = re.compile(r"weather\s*:", re.IGNORECASE)
_PLACE = re.compile(r"^[A-Za-z][A-Za-z0-9 .'\-]{1,38}$")
_FLOOR_HUD = re.compile(r"^(.+?)(?:\s*:\s*|\s+)(?:([FBfb])([1lI|])|([1lI|])([FBfb]))$")
_NOT_PLACE = {
    "mining",
    "woodcutting",
    "foraging",
    "fishing",
    "cooking",
    "team",
    "report a bug",
    "weather",
    "day",
    "night",
}

def decode_powershell(data: bytes | str | None) -> str:
    """Read PowerShell output that may be UTF-8 or the Windows code page."""
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    for encoding in ("utf-8", "cp1252", "mbcs"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


_READ_SCRIPT = r"""
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8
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
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out int processId);
  [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(POINT point);
  [DllImport("user32.dll")] public static extern IntPtr GetAncestor(IntPtr hWnd, uint flags);
  [StructLayout(LayoutKind.Sequential)]
  public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
  [StructLayout(LayoutKind.Sequential)]
  public struct POINT { public int X; public int Y; }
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
function Test-Covered([int]$x, [int]$y, [int]$w, [int]$h) {
  # A grabber window behind the game still has a rectangle over these crops.
  # Skip the crop only when the game is not the window actually on top.
  $point = New-Object GrabXp+POINT
  $point.X = $x + [int]($w / 2)
  $point.Y = $y + [int]($h / 2)
  $hit = [GrabXp]::WindowFromPoint($point)
  if ($hit -eq [IntPtr]::Zero) { return $true }
  $root = [GrabXp]::GetAncestor($hit, 2)
  if ($root -eq [IntPtr]::Zero) { $root = $hit }
  return $root -ne [GrabXp]::GameWindow
}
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
  if (Test-Covered $x $y $w $h) { return }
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
Read-Region 0.00 0.04 0.18 0.92 $env:GRAB_BATTLE 'BAT|' 3
Read-Region 0.00 0.02 0.18 0.10 $env:GRAB_HUD 'HUD|' 3
Read-Region 0.34 0.01 0.32 0.12 $env:GRAB_AREA 'AREA|' 4
"""
_READ_PLATES_SCRIPT = with_plate_reader(_READ_SCRIPT)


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


def _keep_target(skill: str | None, target: str | None) -> bool:
    """Plant names are harvest targets. A nearby player name is not."""
    if not skill or not target or skill.casefold() not in _FARM_SKILLS:
        return False
    lowered = target.casefold()
    return "berry" in lowered or "apricorn" in lowered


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


def _drop_sentence(drop: dict) -> str:
    quantity = drop["quantity"]
    item = drop["item"]
    if drop.get("times") or str(drop.get("verb") or "").casefold() in _TIMES_VERBS:
        return f"You {drop['verb']} {quantity} x {item}."
    return f"You {drop['verb']} {quantity} {item}."


def _loot_record(drops: list[dict]) -> dict:
    sentences = [_drop_sentence(drop) for drop in drops]
    one = len(drops) == 1
    return {
        "verb": drops[0]["verb"],
        "quantity": drops[0]["quantity"] if one else None,
        "item": drops[0]["item"] if one else ", ".join(drop["item"] for drop in drops),
        "drops": drops,
        "loot": " ".join(sentences),
    }


_TIP = re.compile(r"\btip\b\s*:", re.IGNORECASE)
_CORNER_NOISE = {"options", "send", "type a message...", "chat"}
_NOTE_JUNK = re.compile(r"[^A-Za-zÀ-ÿ0-9\s.,!?'\-]")
_NOTE_WORD = re.compile(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'\-]*")


def _clean_failure_line(text: str) -> str:
    """Drop a stray OCR mark in front of an otherwise readable failure line."""
    text = " ".join(text.split()).strip(" -")
    text = re.sub(r"^[^A-Za-zÀ-ÿ]+", "", text).strip()
    if re.match(r"^[A-Za-zÀ-ÿ]\s+[A-ZÀ-Ý]", text):
        text = text.split(" ", 1)[1]
    return text


def _readable_failure(note: str, *, sentence: bool = True) -> bool:
    """Hotbar icons and a faded toast turn into symbols. Those lines are not a sentence."""
    if _NOTE_JUNK.search(note):
        return False
    words = note.replace(".", " ").replace("!", " ").replace("?", " ").replace(",", " ").split()
    if not words:
        return False
    readable = [word for word in words if _NOTE_WORD.fullmatch(word.strip(".,!?'-"))]
    if len(readable) != len(words):
        return False
    return len(readable) >= 3 if sentence else True


def parse_failure_note(lines: list[str]) -> str:
    """Text in the loot corner when a harvest fails. Tip boxes are left out."""
    parts = []
    for raw in lines:
        text = _clean_failure_line(raw)
        if not text or _TIP.match(text) or text.casefold() in _CORNER_NOISE:
            continue
        if _LOOT_START.match(text) or parse_loot([text]):
            continue
        if re.fullmatch(r"[\d\W]+", text):
            continue
        if not _readable_failure(text, sentence=False):
            continue
        parts.append(text)
    note = re.sub(r"\s+", " ", " ".join(parts)).strip()
    note = _TIP.sub("", note).strip(" .")
    note = _clean_failure_line(note)
    if len(note.split()) < 3 or len(note) < 12 or not _readable_failure(note):
        return ""
    if not note.endswith((".", "!", "?")):
        note += "."
    return note


def _space_loot(text: str) -> str:
    """OCR sometimes drops the spaces in a line such as You gather3xNomel Berry."""
    text = " ".join(text.split())
    text = re.sub(r"([A-Za-z])(\d)", r"\1 \2", text)
    text = re.sub(r"(\d)\s*[xX]\s*", r"\1 x ", text)
    return text


_BATTLE_LOOT_VERB = re.compile(
    r"\b(?:received|obtained|got|found|gained|picked(?:\s+up)?|collected|dropped)\b",
    re.IGNORECASE,
)
_SHARD_NAME = re.compile(
    r"\b([A-Za-z][A-Za-z']*(?:\s+[A-Za-z][A-Za-z']*){0,2}\s+Shard)\b",
    re.IGNORECASE,
)
_BATTLE_LOOT_SECONDS = 8.0


def known_item_names(conn) -> list[str]:
    """Saved item names used to read a post-battle loot popup."""
    names: list[str] = []
    seen: set[str] = set()
    for row in conn.execute("SELECT item FROM item_info"):
        name = str(row["item"] or "").strip()
        key = name.casefold()
        if not name or key in seen:
            continue
        seen.add(key)
        names.append(name)
    names.sort(key=len, reverse=True)
    return names


def _loot_quantity(text: str, item: str) -> int | None:
    escaped = re.escape(item)
    match = re.search(rf"(\d[\d,]*)\s*(?:x\s*)?{escaped}", text, re.IGNORECASE) or re.search(
        rf"{escaped}\s*x\s*(\d[\d,]*)",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    return _number(match.group(1))


def _item_title(name: str) -> str:
    return " ".join(part[:1].upper() + part[1:] for part in name.split() if part)


def _known_spelling(name: str, known_items: list[str]) -> str:
    folded = name.casefold()
    for known in known_items:
        if known.casefold() == folded:
            return known
    close = difflib.get_close_matches(folded, [item.casefold() for item in known_items], n=1, cutoff=0.86)
    if close:
        return next(item for item in known_items if item.casefold() == close[0])
    return _item_title(name)


def parse_battle_loot(lines: list[str], known_items: list[str]) -> list[dict]:
    """Read post-battle loot, such as a Sky Shard or Power Shard popup."""
    text = _space_loot(" ".join(lines))
    if not text or grabber_ui_text(text):
        return []
    harvest = parse_loot(lines)
    harvest_items = {str(drop.get("item") or "").casefold() for drop in (harvest or {}).get("drops") or []}
    folded = text.casefold()
    drops: list[dict] = []
    seen: set[str] = set()

    def add(name: str) -> None:
        spelled = _known_spelling(name, known_items)
        key = spelled.casefold()
        if key in seen:
            return
        seen.add(key)
        drops.append({"item": spelled, "quantity": _loot_quantity(text, spelled) or _loot_quantity(text, name) or 1})

    for name in known_items:
        key = name.casefold()
        if key in seen or key not in folded:
            continue
        is_shard = key.endswith(" shard")
        quantity = _loot_quantity(text, name)
        has_verb = bool(_BATTLE_LOOT_VERB.search(text))
        if key in harvest_items and not is_shard:
            continue
        if not is_shard and not has_verb and quantity is None:
            continue
        add(name)
        folded = folded.replace(key, " ")
    for match in _SHARD_NAME.finditer(text):
        add(match.group(1))
    if not any(drop["item"].casefold().endswith(" shard") for drop in drops):
        shards = [name for name in known_items if name.casefold().endswith(" shard")]
        for raw in lines:
            piece = " ".join(raw.split())
            if len(piece) < 5:
                continue
            match = difflib.get_close_matches(piece.casefold(), [name.casefold() for name in shards], n=1, cutoff=0.78)
            if not match:
                continue
            spelled = next(name for name in shards if name.casefold() == match[0])
            add(spelled)
    return drops


def parse_loot(lines: list[str]) -> dict | None:
    """Read every gather line, such as a Tumblestone toast and a Stone toast together."""
    text = _space_loot(" ".join(lines))
    drops = []
    seen: set[tuple[str, int, str]] = set()
    for match in _LOOT.finditer(text):
        item = match.group(4).strip(" !.")
        if item.casefold().startswith("x "):
            item = item[2:].strip()
        if not item or "xp" in item.lower():
            continue
        if match.group(2):
            quantity = _number(match.group(2))
            times = True
        elif match.group(3):
            quantity = _number(match.group(3))
            times = False
        else:
            quantity = 1
            times = False
        verb = match.group(1).lower()
        key = (verb, quantity, item.casefold())
        if key in seen:
            continue
        seen.add(key)
        drops.append({"verb": verb, "quantity": quantity, "item": item, "times": times})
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
    candidates: list[str] = []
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
                candidates.append(remainder)
            continue
        if found_level or found_progress:
            continue
        if _NOT_SKILL.search(text):
            continue
        if any(character.isalpha() for character in text):
            candidates.append(text)
    skill = next((text for text in candidates if text.casefold() in KNOWN_SKILLS), None)
    if skill is None:
        skill = next(
            (
                text
                for text in candidates
                if 1 <= len(text.split()) <= 3 and not any(character.isdigit() for character in text)
            ),
            None,
        )
    target, action = _context(action_lines or [])
    loot = parse_loot(loot_lines or [])
    note = "" if loot else parse_failure_note(loot_lines or [])
    if skill and skill.casefold() not in KNOWN_SKILLS:
        if progress is not None:
            KNOWN_SKILLS.add(skill.casefold())
        elif loot:
            skill = _VERB_SKILLS.get(loot["verb"])
        else:
            return None
    if not _keep_target(skill, target):
        target = None
    if amount is None and not loot:
        if not progress or not skill:
            return None
        progress_key = f"{progress[0]}|{progress[1]}"
        level_text = f" at level {level}" if level else ""
        summary = f"{skill} gained XP{level_text}. Skill XP {progress[0]:,} / {progress[1]:,}."
        banner_key = f"{skill}|bar|{level}|{progress_key}"
        return {
            "skill": skill,
            "amount": None,
            "level": level,
            "leveled_up": leveled_up,
            "progress_current": progress[0],
            "progress_next": progress[1],
            "target": target,
            "action": action,
            "item": None,
            "quantity": None,
            "verb": None,
            "drops": [],
            "loot": "",
            "note": note,
            "summary": f"{summary} {note}".strip() if note else summary,
            "signature": banner_key,
            "banner_key": banner_key,
        }
    if amount is None:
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
            "note": "",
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
    elif note:
        cause += f" {note}"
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
        "note": note,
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


def _clean_battle_name(name: str) -> str:
    cleaned = name.strip(" .!:-")
    if cleaned.casefold() in _GENERIC_CATCH:
        return ""
    return cleaned


def _clean_wild_name(name: str) -> str:
    cleaned = _clean_battle_name(name)
    if cleaned.casefold() in _NOT_WILD:
        return ""
    return cleaned


def _species_from_ocr(name: str, candidates: list[str]) -> str:
    """Repair a steal or drop name when OCR ate the last letter, such as OddisNs."""
    folded = name.casefold()
    if not folded:
        return name
    for candidate in candidates:
        if candidate.casefold() == folded:
            return candidate
    prefix_hits = [
        candidate
        for candidate in candidates
        if len(folded) >= 3 and candidate.casefold().startswith(folded)
    ]
    if len(prefix_hits) == 1:
        return prefix_hits[0]
    return name


def match_catch_species(caught: str, tracker: str) -> str:
    """Use the shiny-tracker name when the catch OCR is a close misspelling of it."""
    name = (caught or "").strip()
    known = (tracker or "").strip()
    if not name or not known or name == "Caught Pokémon":
        return name
    if name.casefold() == known.casefold():
        return known
    repaired = _species_from_ocr(name, [known])
    if repaired.casefold() == known.casefold():
        return known
    ratio = difflib.SequenceMatcher(None, name.casefold(), known.casefold()).ratio()
    if ratio >= 0.72:
        return known
    return name


def last_tracker_species(conn, before_id: int | None = None) -> str:
    """Species from the latest shiny-tracker row, optionally before one log id."""
    if before_id is None:
        row = conn.execute(
            """
            SELECT subject FROM events
            WHERE kind = 'tracker' AND subject != 'Shiny log'
            ORDER BY id DESC LIMIT 1
            """
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT subject FROM events
            WHERE kind = 'tracker' AND subject != 'Shiny log' AND id < ?
            ORDER BY id DESC LIMIT 1
            """,
            (before_id,),
        ).fetchone()
    return "" if row is None else str(row["subject"] or "").strip()


def tracker_species_for_catch(conn, catch_id: int, catch_at: str) -> list[str]:
    """Tracker names from this catch's fight, including a tracker row saved just after it."""
    names: list[str] = []
    before = last_tracker_species(conn, catch_id)
    if before:
        names.append(before)
    catch_time = None
    try:
        catch_time = datetime.fromisoformat(catch_at)
    except (TypeError, ValueError):
        catch_time = None
    for row in conn.execute(
        """
        SELECT subject, created_at FROM events
        WHERE kind = 'tracker' AND subject != 'Shiny log' AND id > ?
        ORDER BY id
        """,
        (catch_id,),
    ):
        if catch_time is None:
            break
        try:
            stamp = datetime.fromisoformat(row["created_at"])
        except (TypeError, ValueError):
            break
        if (stamp - catch_time).total_seconds() > 90:
            break
        name = str(row["subject"] or "").strip()
        if name and name not in names:
            names.append(name)
        break
    return names


def correct_catch_event(conn, event: dict) -> dict:
    """Correct a named catch from the latest shiny-tracker species when they match."""
    if not event.get("caught"):
        return event
    caught = str(event.get("species") or event.get("subject") or "").strip()
    matched = match_catch_species(caught, last_tracker_species(conn))
    if not matched or matched == caught:
        return event
    event["species"] = matched
    event["subject"] = matched
    event["summary"] = f"{matched} was caught."
    wild = []
    for name in event.get("wild_seen") or []:
        wild.append(match_catch_species(str(name), matched) if name else name)
    event["wild_seen"] = wild
    return event


def grabber_ui_text(text: str) -> bool:
    """True when OCR read the grabber window instead of the game."""
    lowered = " ".join(text.casefold().split())
    return any(marker in lowered for marker in _GRABBER_UI)


_STAT_CHANGE = re.compile(
    r"^(?:special\s+)?(?:attack|defense|speed|accuracy|evasion)"
    r"(?:\s+(?:fell|rose)(?:\s+(?:sharply|harshly|severely))?)?$"
    r"|^(?:fell|rose)(?:\s+(?:sharply|harshly|severely))?$",
    re.IGNORECASE,
)
_BATTLE_STATUS = re.compile(
    r"\b(?:is full|lost some|was hurt|was restored|fainted|poisoned|badly poisoned)\b",
    re.IGNORECASE,
)


def usable_battle_item(name: str) -> bool:
    cleaned = " ".join(name.split())
    if not cleaned or len(cleaned) > 40 or len(cleaned.split()) > 4:
        return False
    if cleaned.casefold() in {"", "hp", "the", "a", "an"}:
        return False
    # HP restore lines such as "Gloom's HP is full!" are not items. HP Up is.
    if re.search(r"\bhp\b", cleaned, re.IGNORECASE) and cleaned.casefold() != "hp up":
        return False
    if _BATTLE_STATUS.search(cleaned):
        return False
    if _STAT_CHANGE.fullmatch(cleaned):
        return False
    if grabber_ui_text(cleaned):
        return False
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9'’.\-() ]*", cleaned))


def _clean_battle_item(name: str) -> str:
    cleaned = " ".join(name.strip(" .!:-").split())
    if not usable_battle_item(cleaned):
        return ""
    return cleaned


def parse_battle(lines: list[str]) -> list[dict]:
    """Read catch, Exp. Points, and item lines from the left combat log."""
    text = " ".join(" ".join(line.split()) for line in lines)
    if grabber_ui_text(text):
        return []
    events: list[dict] = []
    seen: set[str] = set()
    wild_seen: list[str] = []
    for match in _BATTLE_WILD.finditer(text):
        name = _clean_wild_name(match.group(1))
        if name and name not in wild_seen:
            wild_seen.append(name)
    exp_counts: dict[tuple[str, int], int] = {}
    for match in _BATTLE_EXP.finditer(text):
        name = _clean_battle_name(match.group(1))
        amount = int(match.group(2))
        if not name:
            continue
        count_key = (name.casefold(), amount)
        exp_counts[count_key] = exp_counts.get(count_key, 0) + 1
        key = f"exp|{name.casefold()}|{amount}|{exp_counts[count_key]}"
        if key in seen:
            continue
        seen.add(key)
        events.append(
            {
                "key": key,
                "subject": name,
                "summary": f"{name} gained {amount} Exp. Points.",
                "amount": amount,
                "caught": False,
                "species": name,
                "wild_seen": wild_seen,
            }
        )
    named_catch = False
    for match in _BATTLE_CAUGHT.finditer(text):
        name = _clean_battle_name(match.group(1))
        if not name:
            continue
        key = f"catch|{name.casefold()}"
        if key in seen:
            continue
        seen.add(key)
        named_catch = True
        events.append(
            {
                "key": key,
                "subject": name,
                "summary": f"{name} was caught.",
                "amount": None,
                "caught": True,
                "species": name,
                "wild_seen": wild_seen,
            }
        )
    if not named_catch and _BATTLE_CAUGHT_GENERIC.search(text):
        events.append(
            {
                "key": "catch|pokemon",
                "subject": "Caught Pokémon",
                "summary": "A Pokémon was caught.",
                "amount": None,
                "caught": True,
                "species": None,
                "wild_seen": wild_seen,
            }
        )
    for match in _BATTLE_STOLE.finditer(text):
        thief = _clean_battle_name(match.group(1) or "")
        species = _species_from_ocr(_clean_battle_name(match.group(2)), wild_seen)
        item = _clean_battle_item(match.group(3))
        if not species or not item:
            continue
        key = f"steal|{thief.casefold()}|{species.casefold()}|{item.casefold()}"
        if key in seen:
            continue
        seen.add(key)
        who = f"{thief} stole " if thief else "Stole "
        events.append(
            {
                "key": key,
                "subject": species,
                "summary": f"{who}{species}'s {item}.",
                "amount": None,
                "caught": False,
                "species": species,
                "item": item,
                "method": "stolen",
                "thief": thief,
                "wild_seen": wild_seen or [species],
            }
        )
    for match in _BATTLE_DROPPED.finditer(text):
        species = _species_from_ocr(_clean_battle_name(match.group(1)), wild_seen)
        item = _clean_battle_item(match.group(2))
        if not species or not item:
            continue
        key = f"drop|{species.casefold()}|{item.casefold()}"
        if key in seen:
            continue
        seen.add(key)
        events.append(
            {
                "key": key,
                "subject": species,
                "summary": f"{species} dropped {item}.",
                "amount": None,
                "caught": False,
                "species": species,
                "item": item,
                "method": "dropped",
                "thief": "",
                "wild_seen": wild_seen or [species],
            }
        )
    for event in events:
        event["wild_seen"] = list(event.get("wild_seen") or wild_seen)
    return events


def _clean_place(text: str) -> str | None:
    cleaned = re.sub(r"\s+", " ", text).strip(" .")
    floor = _FLOOR_HUD.fullmatch(cleaned)
    if floor:
        letter = (floor.group(2) or floor.group(5) or "").upper()
        cleaned = f"{floor.group(1)} {letter}1"
    if not _PLACE.match(cleaned):
        return None
    if cleaned.casefold() in _NOT_PLACE:
        return None
    if _CLOCK.search(cleaned) or _WEATHER.search(cleaned):
        return None
    if re.search(r"\bxp\b", cleaned, re.IGNORECASE):
        return None
    return cleaned


def hud_place(hud_lines: list[str]) -> str:
    """Only the top-left name above the clock can verify a location."""
    for index, line in enumerate(hud_lines):
        if index == 0 or not _CLOCK.search(line):
            continue
        hud_name = _clean_place(hud_lines[index - 1])
        if hud_name:
            return place_title(normalize_place(hud_name), {})
    return ""


def parse_area(hud_lines: list[str], area_lines: list[str]) -> dict | None:
    """Read the named area from the top-left HUD, or from the entry banner."""
    hud_name = hud_place(hud_lines)
    banner_name = None
    if any(_WEATHER.search(line) for line in area_lines):
        for line in area_lines:
            if _WEATHER.search(line):
                continue
            banner_name = _clean_place(line)
            if banner_name:
                break
    name = hud_name or banner_name
    if not name:
        return None
    name = place_title(name, {})
    source = "hud" if hud_name else "banner"
    banner = bool(banner_name and banner_name.casefold() == name.casefold())
    if banner:
        source = "banner"
    return {"area": name, "source": source, "banner": banner}


_OCR_FILE_SCRIPT = r"""
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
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
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:OCR_PATH)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
foreach ($line in $result.Lines) { Write-Output $line.Text }
"""


def ocr_saved_image(path: Path, timeout: float | None = None) -> list[str]:
    """Read text from a saved combat-log crop."""
    if not path.is_file():
        return []
    ocr_path = path
    temp_png = None
    if path.suffix.lower() != ".png":
        try:
            from PIL import Image

            temp_png = _temp_png("grabber-ocr-")
            with Image.open(path) as image:
                image.convert("RGB").save(temp_png, "PNG")
            ocr_path = temp_png
        except OSError:
            if temp_png is not None:
                temp_png.unlink(missing_ok=True)
            return []
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", _OCR_FILE_SCRIPT],
            capture_output=True,
            env={**dict(**os.environ), "OCR_PATH": str(ocr_path)},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return []
    finally:
        if temp_png is not None:
            temp_png.unlink(missing_ok=True)
    if completed.returncode != 0:
        return []
    stdout = decode_powershell(completed.stdout)
    return [line.strip() for line in stdout.splitlines() if line.strip()]


def read_toast(plates: list[dict] | None = None) -> tuple[list[str], list[str], list[str], list[str], list[Path], Path, list[str], list[str], Path, Path]:
    """OCR the skill banner, loot popup, combat log, and the current area name.

    When a list is passed, battle nameplate levels read from the same frame are added to it.
    """
    banner = _temp_png("grabber-xp-")
    action = _temp_png("grabber-act-")
    loot = _temp_png("grabber-loot-")
    battle = _temp_png("grabber-battle-")
    hud = _temp_png("grabber-hud-")
    area = _temp_png("grabber-area-")
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command",
         _READ_SCRIPT if plates is None else _READ_PLATES_SCRIPT],
        capture_output=True,
        env={
            **dict(**os.environ),
            "GRAB_CROP": str(banner),
            "GRAB_ACTION": str(action),
            "GRAB_LOOT": str(loot),
            "GRAB_BATTLE": str(battle),
            "GRAB_HUD": str(hud),
            "GRAB_AREA": str(area),
            "GRAB_PLATES": str(battle.with_suffix("")) + "-plate-",
        },
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    images = [banner, action, loot]
    stdout = decode_powershell(completed.stdout)
    stderr = decode_powershell(completed.stderr)
    if completed.returncode != 0:
        _discard([*images, battle, hud, area])
        message = (stderr or stdout or "XP read failed").strip()
        raise RuntimeError(message.splitlines()[-1] if message else "XP read failed")
    banner_lines = [line[3:] for line in stdout.splitlines() if line.startswith("XP|")]
    action_lines = [line[4:] for line in stdout.splitlines() if line.startswith("ACT|")]
    loot_lines = [line[5:] for line in stdout.splitlines() if line.startswith("LOOT|")]
    battle_lines = [line[4:] for line in stdout.splitlines() if line.startswith("BAT|")]
    hud_lines = [line[4:] for line in stdout.splitlines() if line.startswith("HUD|")]
    area_lines = [line[5:] for line in stdout.splitlines() if line.startswith("AREA|")]
    if plates is not None:
        plates.extend(parse_plate_lines(stdout))
    return banner_lines, action_lines, loot_lines, battle_lines, images, battle, hud_lines, area_lines, hud, area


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
        **({"location_unverified": True} if parsed.get("location_unverified") else {}),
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
        "note": parsed.get("note") or "",
        "screenshot": saved[0] if saved else None,
        "action_screenshot": saved[1] if len(saved) > 1 else None,
        "loot_screenshot": saved[2] if len(saved) > 2 else None,
    }


def _rewrite_summary(parsed: dict) -> None:
    """Rebuild the row text once the XP amount is known."""
    amount = parsed.get("amount")
    skill = parsed.get("skill") or "XP"
    loot = parsed.get("loot") or ""
    note = parsed.get("note") or ""
    if amount is None:
        parsed["summary"] = " ".join(part for part in (loot or skill, note) if part).strip()
        return
    level_text = f" at level {parsed['level']}" if parsed.get("level") else ""
    up_text = ", level up" if parsed.get("leveled_up") else ""
    progress_text = ""
    if parsed.get("progress_current") is not None and parsed.get("progress_next") is not None:
        progress_text = f" Skill XP {parsed['progress_current']:,} / {parsed['progress_next']:,}."
    summary = f"{skill} gained {amount:,} XP{level_text}{up_text}.{progress_text}"
    if loot:
        summary = f"{summary} {loot}"
    if note and note not in summary:
        summary = f"{summary} {note}"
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
    pending = 0
    for row in rows:
        fields = json.loads(row["fields_json"])
        if fields.get("skill") != skill:
            continue
        previous = fields.get("progress_current")
        if isinstance(previous, int):
            gained = current - previous - pending
            if 0 < gained <= 100_000:
                return gained
            return None
        amount = fields.get("amount")
        if isinstance(amount, int) and amount > 0:
            pending += amount
            continue
        return None
    return None


def store_xp(conn, parsed: dict, images: list[Path | None], folder: Path, index: dict[str, str]) -> bool:
    """Save one XP gain. Pictures are kept only when the row is new."""
    if parsed.get("amount") is None and parsed.get("progress_current") is None:
        _discard(images)
        return False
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
        from grabber.items import remember_loot_icons, stamp_harvest_items, stamp_harvest_location

        stamp_harvest_location(conn, stored)
        stamp_harvest_items(conn, stored)
        remember_loot_icons(conn, folder.parent / "grabber.sqlite", stored)
        from grabber.screenshot import compress_event_pictures

        compress_event_pictures(conn, [stored])
        conn.commit()
        return True
    _discard([Path(path) for path in saved if path])
    return False


def _battle_row_for_key(conn, battle_key: str):
    for row in conn.execute(
        "SELECT id, subject, summary, fields_json, evidence, status FROM events WHERE kind = 'battle' ORDER BY id DESC"
    ):
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            fields = {}
        if isinstance(fields, dict) and fields.get("battle_key") == battle_key:
            return row, fields
    return None, {}


def store_battles(conn, events: list[dict], image: Path | None, folder: Path, index: dict[str, str],
                  *, zone_verified: bool = True) -> list[int]:
    """Save new catch, battle-XP, and battle-item lines from the combat log."""
    if not events:
        _discard([image])
        return []
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    saved = None
    if image is not None and image.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"{stamp}-battle.png"
        image.replace(dest)
        saved = str(dest)
    elif image is not None:
        image.unlink(missing_ok=True)
    saved_ids: list[int] = []
    stale_shots: set[str] = set()
    for event in events:
        correct_catch_event(conn, event)
        subject = canonical_title(event["subject"], index) if index else event["subject"]
        battle_key = str(event["key"])
        fields = {
            "species": event.get("species"),
            "amount": event.get("amount"),
            "caught": event.get("caught"),
            "item": event.get("item"),
            "method": event.get("method"),
            "thief": event.get("thief"),
            "wild_seen": event.get("wild_seen") or [],
            "screenshot": saved,
            "battle_key": battle_key,
        }
        existing, old_fields = _battle_row_for_key(conn, battle_key)
        source = event if event.get("foe_level") or not old_fields.get("foe_level") else old_fields
        for name in LEVEL_FIELDS:
            value = (source if name.startswith("foe") else event).get(name)
            if value is None and not name.startswith("foe"):
                value = old_fields.get(name)
            if value is not None:
                fields[name] = value
        # Re-reading a combat line must not move the original battle into a new zone.
        if old_fields.get("location_unverified") or (existing is None and not zone_verified):
            fields["location_unverified"] = True
        summary = with_level(event["summary"], fields.get("level"))
        if existing is not None and existing["status"] == "raw":
            if old_fields.get("summary_edited"):
                fields["summary_edited"] = True
                summary = existing["summary"]
            if old_fields.get("subject_edited"):
                fields["subject_edited"] = True
                subject = existing["subject"]
            old_shot = str(old_fields.get("screenshot") or existing["evidence"] or "")
            if old_shot and saved and old_shot != saved:
                stale_shots.add(old_shot)
            update_event(
                conn,
                int(existing["id"]),
                subject=subject,
                summary=summary,
                fields=fields,
                evidence=saved,
            )
            saved_ids.append(int(existing["id"]))
            continue
        stored = insert_event(
            conn,
            patch="2026-12 public test",
            session_file=None,
            kind="battle",
            subject=subject,
            summary=summary,
            fields=fields,
            evidence=saved,
            fingerprint=f"battle:{battle_key}",
        )
        if stored:
            saved_ids.append(int(stored))
        else:
            row = conn.execute(
                "SELECT id FROM events WHERE fingerprint = ?",
                (f"battle:{battle_key}",),
            ).fetchone()
            if row is not None:
                saved_ids.append(int(row["id"]))
    if saved_ids:
        conn.commit()
        from grabber.screenshot import compress_event_pictures

        compress_event_pictures(conn, saved_ids)
        kept = set()
        for row in conn.execute("SELECT fields_json, evidence FROM events WHERE kind = 'battle'"):
            try:
                fields = json.loads(row["fields_json"] or "{}")
            except json.JSONDecodeError:
                fields = {}
            if isinstance(fields, dict):
                kept.add(str(fields.get("screenshot") or row["evidence"] or ""))
            elif row["evidence"]:
                kept.add(str(row["evidence"]))
        if saved:
            # Re-read lines that were already reviewed do not use the new picture.
            stale_shots.add(saved)
        for shot in stale_shots:
            if not shot:
                continue
            shot_path = Path(shot)
            for candidate in (shot_path, shot_path.with_suffix(".webp"), shot_path.with_suffix(".png")):
                if str(candidate) not in kept:
                    candidate.unlink(missing_ok=True)
        return saved_ids
    if saved:
        Path(saved).unlink(missing_ok=True)
    return []


def store_area(conn, parsed: dict, image: Path | None, folder: Path, index: dict[str, str]) -> bool:
    """Save one area entry. The banner picture is discarded after the row is stored."""
    del folder
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    if image is not None:
        image.unlink(missing_ok=True)
    name = place_title(parsed["area"], index) if index else parsed["area"]
    if name != parsed["area"]:
        parsed["summary"] = parsed["summary"].replace(parsed["area"], name)
        parsed["area"] = name
    subject = canonical_title(name, index) if index else name
    stored = insert_event(
        conn,
        patch="2026-12 public test",
        session_file=None,
        kind="location",
        subject=subject,
        summary=parsed["summary"],
        fields={
            "area": name,
            "label": name,
            "source": parsed.get("source"),
        },
        status="confirmed",
        fingerprint=f"area:{stamp}:{name}",
    )
    if stored:
        conn.commit()
        return True
    return False


def discard_shots(paths: list[Path | None]) -> None:
    _discard(paths)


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
        SELECT id, summary, fields_json, status FROM events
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
    confirmed = match is not None and match["status"] == "confirmed"
    if confirmed:
        loot_image = images[2] if len(images) > 2 else None
        _discard([path for path in images[:2]])
        saved = [None, None, str(loot_image) if loot_image is not None and loot_image.is_file() else None]
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        saved = _save_images(images, folder, stamp)
    loot_shot = saved[2] if len(saved) > 2 else None
    if not confirmed:
        _discard([Path(path) for path in saved[:2] if path])
    db_path = folder.parent / "grabber.sqlite"
    if match is None or fields is None or record is None:
        if confirmed and fields is not None and loot_shot:
            from grabber.items import _drops_from_fields, remember_loot_icons_from_shot

            remember_loot_icons_from_shot(conn, db_path, _drops_from_fields(fields), Path(loot_shot))
        if loot_shot:
            Path(loot_shot).unlink(missing_ok=True)
        return False
    fields["item"] = record["item"]
    fields["quantity"] = record["quantity"]
    fields["verb"] = record["verb"]
    fields["drops"] = record["drops"]
    old_loot = fields.get("loot") or ""
    fields["loot"] = record["loot"]
    if loot_shot and not confirmed:
        fields["loot_screenshot"] = loot_shot
    summary = match["summary"].rstrip()
    if old_loot and old_loot in summary:
        summary = summary.replace(old_loot, "").rstrip()
    summary = f"{summary} {record['loot']}".strip()
    fields = stamp_picture_mode(conn, fields)
    conn.execute(
        "UPDATE events SET summary = ?, fields_json = ? WHERE id = ?",
        (summary, json.dumps(fields, ensure_ascii=False), match["id"]),
    )
    from grabber.items import remember_loot_icons, remember_loot_icons_from_shot, stamp_harvest_items, stamp_harvest_location

    stamp_harvest_location(conn, int(match["id"]))
    stamp_harvest_items(conn, int(match["id"]))
    if confirmed and loot_shot:
        remember_loot_icons_from_shot(conn, db_path, record["drops"], Path(loot_shot))
        Path(loot_shot).unlink(missing_ok=True)
    else:
        remember_loot_icons(conn, db_path, int(match["id"]))
        from grabber.screenshot import compress_event_pictures

        compress_event_pictures(conn, [int(match["id"])])
    conn.commit()
    parsed["summary"] = summary
    return True


def attach_note(conn, parsed: dict, images: list[Path | None], folder: Path) -> bool:
    """Add a failed-harvest sentence to the XP row for the popup that is still open."""
    note = parsed.get("note") or ""
    if not note:
        _discard(images)
        return False
    rows = conn.execute(
        """
        SELECT id, summary, fields_json, status FROM events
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
    confirmed = match is not None and match["status"] == "confirmed"
    if confirmed:
        loot_image = images[2] if len(images) > 2 else None
        _discard([path for path in images[:2]])
        saved = [None, None, str(loot_image) if loot_image is not None and loot_image.is_file() else None]
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        saved = _save_images(images, folder, stamp)
    loot_shot = saved[2] if len(saved) > 2 else None
    if not confirmed:
        _discard([Path(path) for path in saved[:2] if path])
    db_path = folder.parent / "grabber.sqlite"
    if match is None or fields is None or note.casefold() in (fields.get("note") or "").casefold():
        if confirmed and fields is not None and loot_shot:
            from grabber.items import _drops_from_fields, remember_loot_icons_from_shot

            remember_loot_icons_from_shot(conn, db_path, _drops_from_fields(fields), Path(loot_shot))
        if loot_shot:
            Path(loot_shot).unlink(missing_ok=True)
        return False
    fields["note"] = note
    if loot_shot and not confirmed:
        fields["loot_screenshot"] = loot_shot
    summary = match["summary"].rstrip()
    if note not in summary:
        summary = f"{summary} {note}".strip()
    fields = stamp_picture_mode(conn, fields)
    conn.execute(
        "UPDATE events SET summary = ?, fields_json = ? WHERE id = ?",
        (summary, json.dumps(fields, ensure_ascii=False), match["id"]),
    )
    from grabber.items import remember_loot_icons, remember_loot_icons_from_shot, stamp_harvest_location, _drops_from_fields

    stamp_harvest_location(conn, int(match["id"]))
    if confirmed and loot_shot:
        remember_loot_icons_from_shot(conn, db_path, _drops_from_fields(fields), Path(loot_shot))
        Path(loot_shot).unlink(missing_ok=True)
    else:
        remember_loot_icons(conn, db_path, int(match["id"]))
        from grabber.screenshot import compress_event_pictures

        compress_event_pictures(conn, [int(match["id"])])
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
        same_gain = (
            current.get("skill") == parsed.get("skill")
            and current.get("amount") == parsed.get("amount")
            and parsed.get("amount") is not None
        )
        if current.get("amount") not in (None, "") and not (
            same_gain and current.get("progress_current") is None and parsed.get("progress_current") is not None
        ):
            continue
        if same_gain and current.get("progress_current") is None and parsed.get("progress_current") is not None:
            match = row
            fields = current
            break
        if (
            parsed.get("progress_current") is not None
            and current.get("skill") == parsed.get("skill")
            and current.get("progress_current") == parsed.get("progress_current")
        ):
            match = row
            fields = current
            break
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
    fields = stamp_picture_mode(conn, fields)
    conn.execute(
        "UPDATE events SET summary = ?, fields_json = ? WHERE id = ?",
        (summary, json.dumps(fields, ensure_ascii=False), match["id"]),
    )
    from grabber.items import stamp_harvest_location

    stamp_harvest_location(conn, int(match["id"]))
    conn.commit()
    parsed["summary"] = summary
    return True


def _drop_keys(parsed: dict) -> set[tuple[str, int, str]]:
    return {
        (drop["verb"], int(drop["quantity"]), drop["item"].casefold())
        for drop in parsed.get("drops") or []
    }


def _apply_drop_list(parsed: dict, drops: list[dict]) -> dict:
    """Replace the loot on a reading and rebuild its summary."""
    updated = dict(parsed)
    if drops:
        updated.update(_loot_record(drops))
    else:
        updated["drops"] = []
        updated["loot"] = ""
        updated["item"] = None
        updated["quantity"] = None
        updated["verb"] = None
    _rewrite_summary(updated)
    return updated


def apply_loot_edit(
    fields: dict,
    summary: str,
    drops: list[dict],
    amount: int | None,
    level: int | None,
    note: str,
) -> tuple[dict, str]:
    """Apply a hand correction and keep the summary lined up with the loot."""
    old_drops = list(fields.get("drops") or [])
    old_loot = fields.get("loot") or ""
    old_amount = fields.get("amount")
    old_level = fields.get("level")
    old_note = fields.get("note") or ""
    updated = dict(fields)
    if drops:
        updated.update(_loot_record(drops))
    else:
        updated["drops"] = []
        updated["loot"] = ""
        updated["item"] = None
        updated["quantity"] = None
        updated["verb"] = None
    if amount is not None:
        updated["amount"] = amount
    if level is not None:
        updated["level"] = level
    updated["note"] = note
    new_loot = updated.get("loot") or ""
    if old_loot and old_loot != new_loot:
        summary = summary.replace(old_loot, "")
    for drop in old_drops:
        sentence = _drop_sentence(drop)
        if sentence not in new_loot:
            summary = summary.replace(sentence, "")
    if isinstance(old_amount, int) and amount is not None and old_amount != amount:
        summary = summary.replace(f"gained {old_amount:,} XP", f"gained {amount:,} XP", 1)
    if isinstance(old_level, int) and level is not None and old_level != level:
        summary = summary.replace(f"at level {old_level}", f"at level {level}", 1)
    if old_note and old_note not in note:
        summary = summary.replace(old_note, note)
    elif note and note not in summary:
        summary = f"{summary} {note}".strip()
    summary = re.sub(r"\s{2,}", " ", summary).strip()
    if new_loot and new_loot not in summary:
        summary = f"{summary} {new_loot}".strip()
    return updated, summary


class XpTracker:
    """One harvest stays one row while its popup is still on screen."""

    def __init__(self) -> None:
        self.banner_key = ""
        self.loot = ""
        self.drops: set[tuple[str, int, str]] = set()
        self.progress: int | None = None
        self.open_skill = ""
        self.open_amount: int | None = None
        self.open_target = ""
        self.note = ""
        self.misses = 0
        self.stale_drops: set[tuple[str, int, str]] = set()
        self.seen_loot: set[tuple[str, int, str]] = set()
        self.loot_misses = 0
        self.seen_battle: set[str] = set()
        self.battle_misses = 0
        # Start from the clock so keys never repeat those of an earlier session.
        self.battle_serial = int(time.time() * 1000)
        self.battle_open = False
        self.battle_signature = ""
        self.battle_image: Path | None = None
        self.battle_loot_until = 0.0
        self.battle_loot_seen: set[str] = set()
        self.battle_loot_saved = False
        self.pending_loot_image: Path | None = None
        self.last_battle_species = ""
        self.battle_levels = BattleLevels()
        self.area = ""
        self.area_candidate = ""
        self.area_hits = 0

    def watching_battle_loot(self) -> bool:
        """True while a fight is open, and for a few seconds after it ends."""
        return self.battle_open or time.monotonic() < self.battle_loot_until

    def remember_battle_species(self, events: list[dict]) -> None:
        for event in events:
            if event.get("caught") and event.get("species"):
                self.last_battle_species = str(event["species"])
                return
        for event in events:
            wild = [str(name) for name in (event.get("wild_seen") or []) if name]
            if wild:
                self.last_battle_species = wild[-1]
                return
            # XP lines name the player's own Pokémon, which never drops loot.
            if event.get("species") and event.get("item"):
                self.last_battle_species = str(event["species"])
                return

    def _keep_loot_image(self, image: Path | None) -> bool:
        """Hold the loot-log crop until the post-battle window is saved."""
        if image is None or not image.is_file():
            return False
        if self.pending_loot_image is not None and self.pending_loot_image != image:
            self.pending_loot_image.unlink(missing_ok=True)
        self.pending_loot_image = image
        return True

    def take_battle_loot(
        self, lines: list[str], image: Path | None, known_items: list[str]
    ) -> tuple[list[dict], Path | None] | None:
        """Keep the loot-log picture after a fight, and any shard it names."""
        if not self.watching_battle_loot():
            if self.pending_loot_image is not None and not self.battle_loot_saved:
                shot = self.pending_loot_image
                self.pending_loot_image = None
                self.battle_loot_saved = True
                return [], shot
            return None
        held = self._keep_loot_image(image)
        drops = [
            drop
            for drop in parse_battle_loot(lines, known_items)
            if drop["item"].casefold() not in self.battle_loot_seen
        ]
        if not drops:
            return ([], None) if held else None
        for drop in drops:
            self.battle_loot_seen.add(drop["item"].casefold())
        shot = self.pending_loot_image
        self.pending_loot_image = None
        self.battle_loot_saved = True
        return drops, shot

    def _remember(self, parsed: dict, drops: set[tuple[str, int, str]]) -> None:
        self.banner_key = parsed["banner_key"]
        self.loot = parsed.get("loot") or self.loot
        self.drops = drops
        if parsed.get("progress_current") is not None:
            self.progress = parsed["progress_current"]
        if parsed.get("skill"):
            self.open_skill = parsed["skill"]
        if parsed.get("amount") is not None:
            self.open_amount = parsed["amount"]
        if parsed.get("target"):
            self.open_target = parsed["target"]
        if parsed.get("note"):
            self.note = parsed["note"]
        if drops:
            self.seen_loot |= drops
            self.loot_misses = 0
        self.misses = 0

    def _same_open_harvest(self, parsed: dict) -> bool:
        """The same skill banner is still up, even when the progress bar was not read."""
        if not self.banner_key or not self.open_skill:
            return False
        skill = parsed.get("skill") or ""
        if skill and skill != self.open_skill:
            return False
        amount = parsed.get("amount")
        if amount is not None and self.open_amount is not None and amount != self.open_amount:
            return False
        target = parsed.get("target") or ""
        if target and self.open_target and target != self.open_target:
            return False
        return True

    def take(self, parsed: dict | None, images: list[Path]) -> tuple[str, dict, list[Path]] | None:
        if parsed is None:
            self.misses += 1
            self.loot_misses += 1
            if self.loot_misses >= 8:
                self.seen_loot = set()
            if self.misses >= 4:
                self.banner_key = ""
                self.loot = ""
                self.drops = set()
                self.progress = None
                self.open_skill = ""
                self.open_amount = None
                self.open_target = ""
                self.note = ""
                self.stale_drops = set()
            _discard(images)
            return None
        raw_keys = _drop_keys(parsed)
        progress = parsed.get("progress_current")
        new_rock = progress is not None and self.progress is not None and progress != self.progress
        # A loot popup stays up for several seconds. Lines from the previous
        # harvest are still in that corner when the next one starts.
        if new_rock or (self.open_skill and not self._same_open_harvest(parsed)):
            self.stale_drops |= set(self.drops)
        self.stale_drops &= raw_keys
        if self.stale_drops:
            kept = [
                drop
                for drop in parsed.get("drops") or []
                if (drop["verb"], int(drop["quantity"]), drop["item"].casefold()) not in self.stale_drops
            ]
            if len(kept) != len(parsed.get("drops") or []):
                parsed = _apply_drop_list(parsed, kept)
        drops = _drop_keys(parsed)
        if drops:
            self.loot_misses = 0
        else:
            self.loot_misses += 1
            if self.loot_misses >= 8:
                self.seen_loot = set()
        if (
            parsed.get("amount") is None
            and parsed.get("progress_current") is None
            and not drops
            and not parsed.get("note")
        ):
            _discard(images)
            return None
        if (
            parsed.get("amount") is None
            and parsed.get("progress_current") is None
            and drops
            and drops <= self.seen_loot
        ):
            _discard(images)
            return None
        progress = parsed.get("progress_current")
        new_rock = progress is not None and self.progress is not None and progress != self.progress
        if not new_rock and self.progress is not None and progress == self.progress:
            if "|bar|" in self.banner_key and parsed.get("amount") is not None:
                self._remember(parsed, drops or self.drops)
                return ("xp_fill", parsed, images)
            if drops and not drops <= self.drops:
                self._remember(parsed, self.drops | drops)
                return ("xp_loot", parsed, images)
            self.misses = 0
            _discard(images)
            return None
        if not new_rock and self._same_open_harvest(parsed):
            adds_amount = parsed.get("amount") is not None and self.open_amount is None
            adds_progress = progress is not None and self.progress is None
            adds_loot = bool(drops) and not self.drops
            note = parsed.get("note") or ""
            adds_note = bool(note) and note.casefold() not in (self.note or "").casefold()
            if adds_amount or adds_progress:
                self._remember(parsed, drops or self.drops)
                return ("xp_fill", parsed, images)
            if adds_note:
                self._remember(parsed, drops or self.drops)
                return ("xp_note", parsed, images)
            if adds_loot:
                self._remember(parsed, drops)
                return ("xp_loot", parsed, images)
            self.misses = 0
            _discard(images)
            return None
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
        # A harvest, including a failed one, always shows an XP gain.
        # Loot or a failure sentence with no XP is a leftover popup.
        if parsed.get("amount") is None and parsed.get("progress_current") is None:
            _discard(images)
            return None
        self._remember(parsed, drops)
        return ("xp", parsed, images)

    def take_battle(
        self, events: list[dict], battle_lines: list[str], image: Path | None,
        plates: list[dict] | None = None,
    ) -> tuple[list[dict], Path | None]:
        """Keep the open combat log current, including later horde XP lines."""
        log_text = " ".join(battle_lines).casefold()
        if plates is not None and not grabber_ui_text(log_text):
            self.battle_levels.observe(battle_lines, plates)
            events = self.battle_levels.attach(events)
        if not events:
            self.battle_misses += 1
            if image is not None:
                image.unlink(missing_ok=True)
            if self.battle_misses >= 3:
                self.seen_battle.clear()
                self.battle_signature = ""
                if self.battle_open:
                    self.battle_loot_until = time.monotonic() + _BATTLE_LOOT_SECONDS
                self.battle_open = False
                if self.battle_image is not None:
                    self.battle_image.unlink(missing_ok=True)
                    self.battle_image = None
            return [], None
        self.battle_misses = 0
        if not self.battle_open:
            self.battle_serial += 1
            self.battle_open = True
            self.battle_loot_seen.clear()
            self.battle_loot_saved = False
            self.last_battle_species = ""
            self.seen_battle.clear()
            self.battle_signature = ""
        self.remember_battle_species(events)
        keyed = []
        for event in events:
            row = dict(event)
            row["key"] = f"{self.battle_serial}|{event['key']}"
            keyed.append(row)
        signature = json.dumps(
            [
                {
                    "key": row["key"],
                    "summary": row.get("summary"),
                    "wild_seen": row.get("wild_seen") or [],
                    "levels": [row.get("level"), row.get("foe_level"), row.get("grew_to")],
                }
                for row in keyed
            ],
            ensure_ascii=False,
        )
        if signature == self.battle_signature:
            if image is not None:
                image.unlink(missing_ok=True)
            return [], None
        self.battle_signature = signature
        if self.battle_image is not None:
            self.battle_image.unlink(missing_ok=True)
        self.battle_image = image
        return keyed, image

    def take_area(
        self, parsed: dict | None, hud_image: Path | None, area_image: Path | None
    ) -> tuple[str, dict, Path | None] | None:
        """Log an area once, after the same name is read again or the banner names it."""
        image = area_image if parsed and parsed.get("source") == "banner" else hud_image
        other = hud_image if image is area_image else area_image
        if parsed is None:
            self.area_candidate = ""
            self.area_hits = 0
            _discard([hud_image, area_image])
            return None
        _discard([other])
        name = parsed["area"]
        if self.area and name.casefold() == self.area.casefold():
            self.area_candidate = ""
            self.area_hits = 0
            _discard([image])
            return None
        if name.casefold() != self.area_candidate.casefold():
            self.area_candidate = name
            self.area_hits = 1
        else:
            self.area_hits += 1
        needed = 1 if parsed.get("banner") else 2
        if self.area_hits < needed:
            _discard([image])
            return None
        previous = self.area
        self.area = name
        self.area_candidate = ""
        self.area_hits = 0
        parsed["summary"] = f"Entered {name}" if previous else f"In {name}"
        return ("area", parsed, image)


def load_known_skills() -> None:
    """Skills already stored with an XP banner stay recognized after a restart."""
    from grabber.paths import db_path as default_db_path

    db_path = default_db_path()
    if not db_path.is_file():
        return
    conn = connect(db_path, prepare=False)
    try:
        rows = conn.execute("SELECT subject, fields_json FROM events WHERE kind = 'xp'").fetchall()
    finally:
        conn.close()
    for row in rows:
        name = (row["subject"] or "").strip()
        if not name or name.casefold() in {"xp", "arcade"} or name.lower().endswith(".png"):
            continue
        try:
            fields = json.loads(row["fields_json"])
        except json.JSONDecodeError:
            continue
        if fields.get("amount") is not None or fields.get("progress_current") is not None:
            KNOWN_SKILLS.add(name.casefold())


def _known_battle_loot_items() -> list[str]:
    from grabber.paths import db_path as default_db_path

    db_path = default_db_path()
    if not db_path.is_file():
        return []
    conn = connect(db_path, prepare=False)
    try:
        return known_item_names(conn)
    finally:
        conn.close()


def _wiki_places() -> tuple[dict[str, str], str]:
    """Wiki titles and the last area already logged, so a restart does not repeat it."""
    from grabber.paths import db_path as default_db_path

    db_path = default_db_path()
    if not db_path.is_file():
        return {}, ""
    conn = connect(db_path, prepare=False)
    try:
        index = title_index(conn)
        from grabber.pokemon import latest_area

        last = latest_area(conn)
        if last:
            last = place_title(last, index)
        return index, last
    finally:
        conn.close()


def _known_exp_bonuses() -> dict[str, int]:
    """Each Pokémon's latest EXP bonus, learned from fights where both levels were read."""
    from grabber.battle_exp import species_key
    from grabber.paths import db_path as default_db_path

    db_path = default_db_path()
    if not db_path.is_file():
        return {}
    conn = connect(db_path, prepare=False)
    try:
        rows = conn.execute(
            "SELECT subject, fields_json FROM events WHERE kind = 'battle' AND fields_json LIKE '%exp_bonus%' "
            "ORDER BY id DESC LIMIT 200"
        ).fetchall()
    finally:
        conn.close()
    found: dict[str, int] = {}
    for row in rows:
        try:
            bonus = json.loads(row["fields_json"]).get("exp_bonus")
        except (json.JSONDecodeError, AttributeError):
            continue
        if isinstance(bonus, int):
            found.setdefault(species_key(row["subject"] or ""), bonus)
    return found


class XpWatch:
    """Poll the popup on a background thread so the window stays responsive."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._tracker = XpTracker()
        self._queue: queue.Queue = queue.Queue()
        self._index: dict[str, str] = {}
        self._known_items: list[str] = []

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._tracker = XpTracker()
        self._index, last_area = _wiki_places()
        self._known_items = _known_battle_loot_items()
        load_known_skills()
        self._tracker.area = last_area
        self._tracker.battle_levels.bonus.update(_known_exp_bonuses())
        self._thread = threading.Thread(target=self._run, name="xp-watch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def drain(self, *, include_hud: bool = False) -> list[tuple]:
        items = []
        while True:
            try:
                item = self._queue.get_nowait()
                if include_hud or item[0] != "hud":
                    items.append(item)
            except queue.Empty:
                return items

    def _run(self) -> None:
        while not self._stop.is_set():
            plates: list[dict] = []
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
                ) = read_toast(plates)
            except Exception as exc:  # noqa: BLE001 - report and keep watching
                self._queue.put(("error", str(exc)))
                self._stop.wait(2)
                continue
            # Keep each reading in capture order, even when the area tracker
            # suppresses a repeated zone or is waiting for a second OCR hit.
            self._queue.put(("hud", hud_place(hud_lines), time.monotonic()))
            seen = parse_area(hud_lines, area_lines)
            if seen is not None:
                seen["area"] = place_title(seen["area"], self._index)
            area = self._tracker.take_area(seen, hud_image, area_image)
            if area is not None:
                self._queue.put(area)
            fresh_battle, battle_shot = self._tracker.take_battle(
                parse_battle(battle_lines), battle_lines, battle_image, plates
            )
            if fresh_battle:
                self._queue.put(("battle", fresh_battle, battle_shot))
            if self._tracker.watching_battle_loot():
                self._known_items = _known_battle_loot_items()
            loot_image = images[2] if len(images) > 2 else None
            battle_loot = self._tracker.take_battle_loot(loot_lines, loot_image, self._known_items)
            if battle_loot is not None:
                if len(images) > 2 and images[2] is loot_image:
                    images[2] = None
                drops, shot = battle_loot
                if drops or shot is not None:
                    self._queue.put(("battle_loot", drops, shot, self._tracker.last_battle_species))
            parsed = parse_toast(banner_lines, action_lines, loot_lines)
            decision = self._tracker.take(parsed, images)
            if decision is not None:
                self._queue.put(decision)
            self._stop.wait(0.15)
