"""Read an item tooltip, or the selected item in an open shop."""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from grabber.xp_watch import ocr_saved_image

_VALUE = re.compile(r"^value\s*:", re.IGNORECASE)
_VALUE_LINE = re.compile(r"^value\s*:\s*(.*)$", re.IGNORECASE)
_CATEGORY = re.compile(r"^category\s*:\s*(.+)$", re.IGNORECASE)
_STATE_LINE = re.compile(r"^(Durability:|Attachments\b|Reel:|Lure:|Bait:)", re.IGNORECASE)
_COUNT = re.compile(r"^\d+$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9' .+\-()]{1,56}$")
_PRICE = re.compile(r"\d[\d,]*")
_SHOP_SKIP = {
    "buy",
    "total",
    "inventory",
    "bank",
    "max",
    "after",
    "+5",
    "+10",
}
_SKIP_NAMES = {
    "inventory",
    "bank",
    "tools & gear",
    "tools & equipment",
    "wood & fuel",
    "ores & metals",
    "battle & pokemon",
    "battle & pokémon",
    "farming & food",
    "crafting materials",
    "key items",
    "poke balls",
    "poké balls",
    "medicine & consumables",
    "treasure & other",
}

_CAPTURE_SCRIPT = r"""
Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public class GrabItemScan {
  [DllImport("shcore.dll")] static extern int SetProcessDpiAwareness(int awareness);
  [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
  public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc lpEnumFunc, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
  [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT point);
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
[GrabItemScan]::EnableDpi()
Add-Type -AssemblyName System.Drawing
$callback = [GrabItemScan+EnumProc] { param($hwnd, $lparam) [GrabItemScan]::Find($hwnd, $lparam) }
[void][GrabItemScan]::EnumWindows($callback, [IntPtr]::Zero)
if ([GrabItemScan]::GameWindow -eq [IntPtr]::Zero) { exit 0 }
$rect = New-Object GrabItemScan+RECT
[void][GrabItemScan]::GetWindowRect([GrabItemScan]::GameWindow, [ref]$rect)
$point = New-Object GrabItemScan+POINT
[void][GrabItemScan]::GetCursorPos([ref]$point)
$width = $rect.Right - $rect.Left
$height = $rect.Bottom - $rect.Top
if ($width -lt 50 -or $height -lt 50) { exit 0 }
$bmp = New-Object System.Drawing.Bitmap $width, $height
$graphics = [System.Drawing.Graphics]::FromImage($bmp)
$graphics.CopyFromScreen($rect.Left, $rect.Top, 0, 0, (New-Object System.Drawing.Size $width, $height))
$bmp.Save($env:GRAB_OUT, [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose()
$bmp.Dispose()
Write-Output ("CURSOR {0} {1}" -f ($point.X - $rect.Left), ($point.Y - $rect.Top))
"""


def read_hovered_item() -> dict | None:
    """Capture the game window and read the hovered tooltip or the open shop."""
    handle, name = tempfile.mkstemp(prefix="grabber-item-", suffix=".png")
    shot = Path(name)
    try:
        import os

        os.close(handle)
    except OSError:
        pass
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", _CAPTURE_SCRIPT],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**dict(**__import__("os").environ), "GRAB_OUT": str(shot)},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=6,
            check=False,
        )
        cursor = _cursor_from_output(completed.stdout or "")
        if completed.returncode != 0 or not shot.is_file() or cursor is None:
            return None
        with Image.open(shot) as image:
            return read_tooltip_image(image.convert("RGB"), cursor)
    except subprocess.TimeoutExpired:
        return None
    finally:
        shot.unlink(missing_ok=True)


def read_tooltip_image(image: Image.Image, cursor: tuple[int, int]) -> dict | None:
    """Read one item tooltip, or the selected shop item, from a game-window picture."""
    box = find_tooltip_box(image, cursor)
    if box is not None:
        tooltip = image.crop(box)
        parsed = _ocr_crop(tooltip, "grabber-tip-")
        parsed = parse_tooltip(parsed) if parsed is not None else None
        if parsed is not None:
            parsed["icon"] = crop_tooltip_icon(tooltip)
            return parsed
    return read_shop_image(image, cursor)


_shop_cache_key = None
_shop_cache_result = None


def read_shop_image(image: Image.Image, cursor: tuple[int, int] | None = None) -> dict | None:
    """Read only the selected shop item, not the rest of the visible list."""
    global _shop_cache_key, _shop_cache_result
    layout = find_shop_layout(image, cursor)
    if layout is None:
        _shop_cache_key = None
        _shop_cache_result = None
        return None
    row_key = _shop_row_key(image, layout["selected"])
    if row_key == _shop_cache_key and _shop_cache_result is not None:
        return dict(_shop_cache_result)
    selected_lines = _shop_row_lines(image, layout["selected"])
    title_lines = _ocr_crop(image.crop(layout["title"]), "grabber-shop-title-")
    description_lines = (
        _ocr_crop(image.crop(layout["description"]), "grabber-shop-desc-")
        if layout.get("description")
        else []
    )
    if selected_lines is None or title_lines is None:
        return None
    chosen = parse_shop_selection(selected_lines)
    if chosen is None:
        price_box = (
            layout["selected"][0] + int((layout["selected"][2] - layout["selected"][0]) * 0.50),
            layout["selected"][1],
            layout["selected"][2],
            layout["selected"][3],
        )
        price_lines = _ocr_crop(image.crop(price_box), "grabber-shop-price-") or []
        chosen = parse_shop_selection(list(selected_lines) + price_lines)
    if chosen is None:
        name = ""
        for line in selected_lines:
            cleaned = _clean_shop_item_name(line)
            if cleaned and not name:
                name = cleaned
        cost = _shop_price_from_glyphs(image, layout["selected"])
        if name and cost is not None:
            chosen = {"item": name, "buy_cost": cost}
    store = parse_shop_title(title_lines)
    if chosen is None or not store:
        return None
    description = parse_shop_description(description_lines or [], chosen["item"])
    found = {
        "item": chosen["item"],
        "category": "",
        "value": None,
        "buy_cost": chosen["buy_cost"],
        "store": store,
        "description": description,
        "icon": crop_shop_icon(image, layout["picture"]),
        "shop_picture": True,
    }
    _shop_cache_key = row_key
    _shop_cache_result = found
    return dict(found)


def find_shop_layout(image: Image.Image, cursor: tuple[int, int] | None = None) -> dict | None:
    """Find the selected shop row, title, description, and item picture."""
    selected = _selected_shop_row(image, cursor)
    if selected is None:
        return None
    picture = _shop_picture_box(image, selected)
    title = _shop_title_box(image, selected, picture)
    description = _shop_description_box(image, selected)
    if title[2] - title[0] < 80 or title[3] - title[1] < 24:
        return None
    return {
        "selected": selected,
        "title": title,
        "description": description,
        "picture": picture or (
            max(0, selected[0] - 420),
            selected[1],
            selected[0] - 12,
            min(image.size[1], selected[1] + 520),
        ),
    }


def parse_shop_selection(lines: list[str]) -> dict | None:
    """Read the item name and buy cost from the selected shop row."""
    lines_cleaned = [" ".join(line.split()) for line in lines if line and line.strip()]
    name = ""
    cost = None
    for line in lines_cleaned:
        price = _shop_price(line)
        label = _shop_price_label(line)
        if price is not None:
            cost = price
            item_name = _clean_shop_item_name(label)
            if item_name and not name:
                name = item_name
            continue
        item_name = _clean_shop_item_name(line)
        if item_name and not name:
            name = item_name
    if not name or cost is None:
        return None
    return {"item": name, "buy_cost": cost}


def parse_shop_title(lines: list[str]) -> str:
    """Read the shop name from the title above the item list."""
    for line in lines:
        text = " ".join(line.split()).strip(" .()[]")
        if not text or _shop_price(text) is not None:
            continue
        if text.casefold() in _SHOP_SKIP:
            continue
        if _NAME.match(text) or re.match(r"^[A-Za-z][A-Za-z0-9' .+\-]{1,56}$", text):
            return text
    return ""


def parse_shop_description(lines: list[str], item_name: str = "") -> str:
    """Read the selected item's shop description."""
    cleaned = []
    wanted = item_name.strip().casefold()
    for line in lines:
        text = " ".join(line.split()).strip()
        folded = text.casefold().lstrip("•- ").strip()
        if not text or folded in _SHOP_SKIP or folded.startswith("total") or folded.startswith("in bag"):
            continue
        if wanted and folded == wanted:
            continue
        if _shop_price(text) is not None and len(text) < 12:
            continue
        cleaned.append(text)
    sentences = [text for text in cleaned if "." in text or len(text) > 28]
    body = sentences or [
        text
        for text in cleaned
        if not (text.lstrip().startswith(("•", "-")) or (len(text) <= 24 and text.replace(" ", "").isalpha()))
    ]
    if not body:
        body = cleaned
    description = _join_description(body)
    return (
        description.replace("Pok\ufffdmon", "Pokémon")
        .replace("Pokmon", "Pokémon")
        .replace("Pokemon", "Pokémon")
    )


def crop_shop_icon(image: Image.Image, picture: tuple[int, int, int, int]) -> Image.Image | None:
    """Crop the large shop sprite from the item picture panel."""
    left, top, right, bottom = picture
    crt = _shop_crt_screen(image, picture)
    if crt is not None:
        left, top, right, bottom = crt
        screen_bottom = bottom
        inset = 4
    else:
        screen_bottom = top + max(40, int((bottom - top) * 0.58))
        inset = 28
    pixels = image.load()
    colored: set[tuple[int, int]] = set()
    bright: set[tuple[int, int]] = set()
    for y in range(top + inset, min(image.size[1], screen_bottom - 8)):
        for x in range(left + inset, min(image.size[0], right - inset)):
            red, green, blue = pixels[x, y]
            if _shop_frame(red, green, blue) or _shop_crt_bezel(red, green, blue):
                continue
            chroma = max(red, green, blue) - min(red, green, blue)
            if chroma > 24:
                colored.add((x, y))
            elif max(red, green, blue) > 140:
                bright.add((x, y))
    found = _shop_sprite_pixels(colored, bright)
    if len(found) < 20:
        return None
    box = (
        max(0, min(point[0] for point in found) - 2),
        max(0, min(point[1] for point in found) - 2),
        min(image.size[0], max(point[0] for point in found) + 3),
        min(image.size[1], max(point[1] for point in found) + 3),
    )
    width = box[2] - box[0]
    height = box[3] - box[1]
    if width < 16 or height < 16 or height > width * 4 or width > height * 4:
        return None
    return image.crop(box)


def _shop_sprite_pixels(colored: set[tuple[int, int]], bright: set[tuple[int, int]]) -> list[tuple[int, int]]:
    """Keep the colored shop sprite and the pale pixels attached to it."""
    if not colored:
        return []
    unused = set(colored)
    best: list[tuple[int, int]] = []
    while unused:
        start = unused.pop()
        blob = [start]
        stack = [start]
        while stack:
            x, y = stack.pop()
            for nx in range(x - 2, x + 3):
                for ny in range(y - 2, y + 3):
                    point = (nx, ny)
                    if point in unused:
                        unused.remove(point)
                        blob.append(point)
                        stack.append(point)
        if len(blob) > len(best):
            best = blob
    sprite = set(best)
    grown = set(best)
    changed = True
    while changed:
        changed = False
        for x, y in list(bright):
            if (x, y) in grown:
                continue
            if any((x + dx, y + dy) in grown for dx in range(-2, 3) for dy in range(-2, 3)):
                grown.add((x, y))
                bright.remove((x, y))
                changed = True
    if grown:
        left = min(point[0] for point in grown)
        top = min(point[1] for point in grown)
        right = max(point[0] for point in grown)
        bottom = max(point[1] for point in grown)
        pad_x = max(20, (right - left) // 2)
        pad_y = max(48, int((bottom - top) * 1.8))
        for point in list(bright) + list(colored):
            x, y = point
            if left - pad_x <= x <= right + pad_x and top - pad_y <= y <= bottom + pad_y:
                grown.add(point)
    return list(grown or sprite)


def _ocr_crop(
    crop: Image.Image,
    prefix: str,
    scale: int = 3,
    resample: int = Image.Resampling.NEAREST,
) -> list[str] | None:
    scaled = crop.resize((max(1, crop.width * scale), max(1, crop.height * scale)), resample)
    handle, name = tempfile.mkstemp(prefix=prefix, suffix=".png")
    path = Path(name)
    try:
        import os

        os.close(handle)
        scaled.save(path)
        return ocr_saved_image(path, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return None
    finally:
        path.unlink(missing_ok=True)


def _selected_shop_row(image: Image.Image, cursor: tuple[int, int] | None = None) -> tuple[int, int, int, int] | None:
    gold_row = _gold_outline_row(image) or _gold_selected_row(image)
    if gold_row is not None:
        return gold_row
    width, height = image.size
    pixels = image.load()
    bands: list[list[int]] = []
    in_band = False
    for y in range(height):
        run = _wide_selected_run(pixels, y, width)
        if run and not in_band:
            bands.append([y, y, run[0], run[1]])
            in_band = True
        elif run and in_band:
            bands[-1][1] = y
            bands[-1][2] = min(bands[-1][2], run[0])
            bands[-1][3] = max(bands[-1][3], run[1])
        else:
            in_band = False
    rows = []
    for top, bottom, left, right in bands:
        row_height = bottom - top
        if right - left < 500:
            continue
        if 40 <= row_height <= 140:
            rows.append((left, top, right + 1, bottom + 1))
            continue
        if row_height > 140:
            rows.extend(_split_shop_rows(top, bottom, left, right))
    if not rows:
        return None
    if cursor is not None:
        cursor_x, cursor_y = cursor
        for row in rows:
            if row[0] - 12 <= cursor_x <= row[2] + 12 and row[1] - 8 <= cursor_y <= row[3] + 8:
                return row
    return rows[0]


def _split_shop_rows(top: int, bottom: int, left: int, right: int) -> list[tuple[int, int, int, int]]:
    """Keep one shop row when a selected band is taller than a single item."""
    rows = []
    start = top
    while start <= bottom:
        end = min(bottom, start + 100)
        if end - start >= 40:
            rows.append((left, start, right + 1, end + 1))
        start = end + 1
    return rows


def _shop_row_key(image: Image.Image, selected: tuple[int, int, int, int]) -> bytes:
    """Identify the selected shop row so an unchanged item is not read again."""
    return image.crop(selected).resize((48, 12)).tobytes()


def _wide_selected_run(pixels, y: int, width: int) -> tuple[int, int] | None:
    """Find the selected shop row, allowing gaps where the item name is drawn."""
    xs = [x for x in range(width) if _shop_selected(*pixels[x, y])]
    if not xs:
        return None
    start = xs[0]
    previous = xs[0]
    best = None
    for x in xs[1:]:
        if x - previous > 36:
            if previous - start >= 500 and (best is None or previous - start > best[1] - best[0]):
                best = (start, previous)
            start = x
        previous = x
    if previous - start >= 500 and (best is None or previous - start > best[1] - best[0]):
        best = (start, previous)
    return best


def _shop_picture_box(image: Image.Image, selected: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    pixels = image.load()
    left_limit = max(0, selected[0] - 520)
    top = max(0, selected[1] - 640)
    bottom = min(image.size[1], selected[1] + 560)
    found = {
        (x, y)
        for y in range(top, bottom)
        for x in range(left_limit, selected[0])
        if _shop_orange(*pixels[x, y])
    }
    frame = _largest_orange_frame(found)
    if frame is None:
        return _shop_crt_box(image, selected)
    left, top, right, bottom = frame
    below = [
        point
        for point in found
        if left - 24 <= point[0] <= right + 24 and bottom <= point[1] <= bottom + 240
    ]
    if below:
        left = min(left, min(point[0] for point in below))
        right = max(right, max(point[0] for point in below) + 1)
        bottom = max(bottom, max(point[1] for point in below) + 1)
    return (left, top, right, bottom)


def _largest_orange_frame(found: set[tuple[int, int]]) -> tuple[int, int, int, int] | None:
    """Keep the shop picture frame and ignore stray orange pixels elsewhere."""
    unused = set(found)
    best = None
    best_area = 0
    while unused:
        start = unused.pop()
        blob = [start]
        stack = [start]
        while stack:
            x, y = stack.pop()
            for point in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if point in unused:
                    unused.remove(point)
                    blob.append(point)
                    stack.append(point)
        if len(blob) < 80:
            continue
        left = min(point[0] for point in blob)
        top = min(point[1] for point in blob)
        right = max(point[0] for point in blob) + 1
        bottom = max(point[1] for point in blob) + 1
        area = (right - left) * (bottom - top)
        if right - left < 80 or bottom - top < 80:
            continue
        if area > best_area:
            best_area = area
            best = (left, top, right, bottom)
    return best


def _shop_row_lines(image: Image.Image, selected: tuple[int, int, int, int]) -> list[str] | None:
    """OCR the selected shop row, skipping the item icon that can confuse the name."""
    left, top, right, bottom = selected
    width = right - left
    name_lines = _shop_name_lines(image, selected)
    price_box = (left + int(width * 0.50), top, right, bottom)
    price_lines = _ocr_crop(image.crop(price_box), "grabber-shop-price-")
    if name_lines is None and price_lines is None:
        return None
    return list(name_lines or []) + list(price_lines or [])


def _shop_name_lines(image: Image.Image, selected: tuple[int, int, int, int]) -> list[str] | None:
    """Read the selected shop item name, retrying when a short name such as HP Up is missed."""
    left, top, right, bottom = selected
    width = right - left
    name_right = left + int(width * 0.62)
    attempts = (
        (left + max(72, width // 10), 3, Image.Resampling.NEAREST),
        (left + 72, 3, Image.Resampling.NEAREST),
        (left + 64, 3, Image.Resampling.NEAREST),
        (left + max(72, width // 10), 4, Image.Resampling.LANCZOS),
        (left + 56, 4, Image.Resampling.LANCZOS),
        (left + 72, 4, Image.Resampling.LANCZOS),
    )
    seen: set[tuple[int, int, int]] = set()
    last_lines: list[str] | None = None
    for start, scale, resample in attempts:
        key = (start, scale, resample)
        if key in seen or start >= name_right:
            continue
        seen.add(key)
        lines = _ocr_crop(image.crop((start, top, name_right, bottom)), "grabber-shop-name-", scale, resample)
        if lines is None:
            continue
        last_lines = lines
        if _shop_name_from_lines(lines):
            return lines
    return last_lines


def _shop_name_from_lines(lines: list[str]) -> str:
    """Return the first usable shop item name in OCR lines."""
    for line in lines:
        name = _clean_shop_item_name(line)
        if name and name.casefold() != "up":
            return name
    return ""


def _price_like_name(text: str) -> bool:
    """Return True when OCR text is a shop price rather than an item name."""
    cleaned = " ".join((text or "").split()).strip(" .")
    return bool(re.fullmatch(r"(?:₽|[Pp])?\s*[\dOo,]+", cleaned))


def _clean_shop_item_name(text: str) -> str:
    """Drop OCR junk in front of a shop item name, such as a misread icon."""
    raw = _restore_shop_item_spacing(_shop_price_label(text))
    if not raw or _price_like_name(raw):
        return ""
    parts = raw.split()
    if len(parts) >= 2 and (not parts[0][:1].isalnum() or "'" in parts[0] or "`" in parts[0]):
        rest = _restore_shop_item_spacing(" ".join(parts[1:]).strip(" .'`\""))
        if _usable_shop_item_name(rest):
            return rest
    if len(parts) >= 2 and len(parts[0]) == 1 and parts[0].casefold() != "x":
        rest = _restore_shop_item_spacing(" ".join(parts[1:]).strip(" .'`\""))
        if _usable_shop_item_name(rest):
            return rest
    cleaned = raw.strip(" .'`\"")
    if _usable_shop_item_name(cleaned):
        return cleaned
    stripped = re.sub(r"^[^A-Za-z0-9]+", "", cleaned)
    if stripped != cleaned and _usable_shop_item_name(stripped):
        return stripped
    return ""


def _restore_shop_item_spacing(text: str) -> str:
    """Put back the space OCR drops from short shop names such as HP Up."""
    spaced = " ".join((text or "").split())
    spaced = re.sub(r"\bHP\s*Up\b", "HP Up", spaced, flags=re.IGNORECASE)
    spaced = re.sub(r"\bPP\s*Up\b", "PP Up", spaced, flags=re.IGNORECASE)
    return spaced


def _usable_shop_item_name(text: str) -> bool:
    return bool(
        text
        and not _price_like_name(text)
        and _NAME.match(text)
        and text.casefold() not in _SKIP_NAMES
        and text.casefold() not in _SHOP_SKIP
    )


def _shop_list_bottom(image: Image.Image, selected: tuple[int, int, int, int]) -> int:
    """Return the bottom of the shop list, including rows below the selection."""
    left, _top, right, bottom = selected
    pixels = image.load()
    price_left = left + int((right - left) * 0.55)
    last = bottom
    gap = 0
    for y in range(bottom, min(image.size[1], bottom + 900)):
        gold = sum(1 for x in range(price_left, right) if _shop_gold(*pixels[x, y]))
        if gold >= 4:
            last = y
            gap = 0
        else:
            gap += 1
            if last > bottom and gap > 48:
                break
    return last


def _shop_panel_below(
    image: Image.Image,
    selected: tuple[int, int, int, int],
    search_top: int,
) -> tuple[int, int, int, int] | None:
    pixels = image.load()
    left, _top, right, _bottom = selected
    search_bottom = min(image.size[1] - 4, search_top + 980)
    borders: list[int] = []
    for y in range(max(0, search_top), search_bottom):
        hits = sum(1 for x in range(left, right) if _shop_panel_border(*pixels[x, y]))
        if hits > (right - left) * 0.45:
            if not borders or y - borders[-1] > 3:
                borders.append(y)
    for index, border_y in enumerate(borders):
        end_y = None
        for later in borders[index + 1 :]:
            if 80 <= later - border_y <= 280:
                end_y = later
        if end_y is None:
            continue
        return (left, border_y, right, end_y)
    return None


def _shop_description_box(image: Image.Image, selected: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    immediate = _shop_panel_below(image, selected, selected[3] + 4)
    list_bottom = _shop_list_bottom(image, selected)
    if immediate is not None and immediate[1] <= list_bottom + 8:
        return immediate
    below_list = _shop_panel_below(image, selected, list_bottom + 4)
    return below_list or immediate


def _shop_price(line: str) -> int | None:
    """Read a shop price without treating item names such as HP Up as a cost."""
    text = " ".join(line.replace(",", "").split())
    if not text:
        return None
    marked = re.search(r"(?:₽|(?<![A-Za-z])[Pp]|buy|cost)\s*([\dOo]+)\s*$", text, re.IGNORECASE)
    if marked is not None:
        digits = marked.group(1)
    elif re.fullmatch(r"[\dOo]+", text):
        digits = text
    else:
        return None
    digits = digits.replace("O", "0").replace("o", "0")
    if not digits.isdigit():
        return None
    return int(digits)


def _shop_price_label(line: str) -> str:
    text = " ".join((line or "").split())
    text = re.sub(r"(?:₽|(?<![A-Za-z])[Pp]|buy|cost)\s*[\dOo,]+\s*$", "", text, flags=re.IGNORECASE).strip(" .")
    text = re.sub(r"\s+[\dOo,]+\s*$", "", text).strip(" .")
    return text


_SHOP_GLYPHS = {
    "P": (
        "001111111000",
        "001111111110",
        "001110000111",
        "001110000011",
        "001110000011",
        "001110000011",
        "001110000011",
        "001110011110",
        "111111111000",
        "001110000000",
        "001110000000",
        "111111111000",
        "111111111000",
        "001110000000",
        "001110000000",
        "001110000000",
    ),
    "0": (
        "000011110000",
        "011111111110",
        "111100001111",
        "111000000011",
        "111000000011",
        "111000000011",
        "111000000011",
        "111000000011",
        "111000000011",
        "111000000011",
        "111000000011",
        "111000000011",
        "111000000011",
        "111100001111",
        "011111111110",
        "000011110000",
    ),
    "1": (
        "000001111111",
        "111111111111",
        "111000011111",
        "000000011111",
        "000000011111",
        "000000011111",
        "000000011111",
        "000000011111",
        "000000011111",
        "000000011111",
        "000000011111",
        "000000011111",
        "000000011111",
        "000000011111",
        "000000011111",
        "000000011111",
    ),
    "2": (
        "000011100000",
        "011111111100",
        "111000001110",
        "110000000110",
        "110000000110",
        "000000001110",
        "000000001110",
        "000000011100",
        "000000111000",
        "000001110000",
        "000111100000",
        "000111000000",
        "001110000000",
        "111100000000",
        "111111111111",
        "111111111111",
    ),
    "3": (
        "011111111111",
        "011111111111",
        "000000001110",
        "000000011100",
        "000000111000",
        "000001110000",
        "000011111000",
        "000001011110",
        "000000000111",
        "000000000111",
        "000000000011",
        "111000000011",
        "011000000111",
        "011100000110",
        "001111111110",
        "000011110000",
    ),
    "4": (
        "000001100000",
        "000011100000",
        "000111000000",
        "000111000000",
        "000110000000",
        "000110000000",
        "001100001100",
        "001100001100",
        "011000001100",
        "011000001100",
        "111111111111",
        "111111111111",
        "000000001100",
        "000000001100",
        "000000001100",
        "000000001100",
    ),
    "5": (
        "111111111110",
        "111111111110",
        "110000000000",
        "110000000000",
        "110000000000",
        "110000000000",
        "111111111100",
        "111111111100",
        "111000001110",
        "000000000110",
        "000000000111",
        "000000000111",
        "111000000110",
        "011100001110",
        "011111111100",
        "000011110000",
    ),
    "6": (
        "000011110000",
        "011111111100",
        "111000001110",
        "111000000110",
        "111000000000",
        "111000000000",
        "111011111000",
        "111111111100",
        "111000001110",
        "111000000110",
        "111000000111",
        "111000000111",
        "111000000111",
        "011100001110",
        "011111111100",
        "000011110000",
    ),
    "7": (
        "111111111111",
        "111111111111",
        "110000000111",
        "000000001110",
        "000000001110",
        "000000001100",
        "000000011100",
        "000000011100",
        "000000111000",
        "000000111000",
        "000001110000",
        "000001110000",
        "000001100000",
        "000011100000",
        "000011000000",
        "000111000000",
    ),
    "8": (
        "000011110000",
        "011111111110",
        "111100001111",
        "111000000111",
        "111000000111",
        "111000000111",
        "011100011110",
        "001111111100",
        "011100001111",
        "111000001111",
        "110000000111",
        "110000000111",
        "111000000111",
        "111100001111",
        "011111111110",
        "000011110000",
    ),
    "9": (
        "000011110000",
        "011111111110",
        "011100001110",
        "111000000111",
        "111000000111",
        "111000000111",
        "111000000111",
        "011100001111",
        "001111111111",
        "000011100111",
        "000000000111",
        "011000000111",
        "011000000111",
        "011100001111",
        "011111111110",
        "000011110000",
    ),
}


def _shop_gold(red: int, green: int, blue: int) -> bool:
    return red > 180 and green > 150 and blue < 120


def _gold_outline_row(image: Image.Image) -> tuple[int, int, int, int] | None:
    """Find a shop row drawn with one continuous gold outline."""
    pixels = image.load()
    width, height = image.size
    points = [
        (x, y)
        for y in range(height)
        for x in range(width)
        if _shop_gold(*pixels[x, y])
    ]
    if len(points) < 40:
        return None
    unused = set(points)
    best = None
    while unused:
        start = unused.pop()
        blob = [start]
        stack = [start]
        while stack:
            x, y = stack.pop()
            for point in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if point in unused:
                    unused.remove(point)
                    blob.append(point)
                    stack.append(point)
        if len(blob) < 80:
            continue
        left = min(point[0] for point in blob)
        top = min(point[1] for point in blob)
        right = max(point[0] for point in blob) + 1
        bottom = max(point[1] for point in blob) + 1
        row_width = right - left
        row_height = bottom - top
        if row_width < 500 or not 40 <= row_height <= 140:
            continue
        if len(blob) > row_width * row_height * 0.28:
            continue
        row = (left, top, right, bottom)
        if best is None or row_width > best[2] - best[0]:
            best = row
    return best


def _gold_selected_row(image: Image.Image) -> tuple[int, int, int, int] | None:
    """Find the shop row outlined in gold."""
    pixels = image.load()
    width, height = image.size
    points = [
        (x, y)
        for y in range(height)
        for x in range(width)
        if _shop_gold(*pixels[x, y])
    ]
    if len(points) < 40:
        return None
    unused = set(points)
    corners: list[tuple[int, int, int, int]] = []
    while unused:
        start = unused.pop()
        blob = [start]
        stack = [start]
        while stack:
            x, y = stack.pop()
            for point in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if point in unused:
                    unused.remove(point)
                    blob.append(point)
                    stack.append(point)
        if len(blob) < 18:
            continue
        left = min(point[0] for point in blob)
        top = min(point[1] for point in blob)
        right = max(point[0] for point in blob) + 1
        bottom = max(point[1] for point in blob) + 1
        if 18 <= right - left <= 28 and 18 <= bottom - top <= 28:
            corners.append((left, top, right, bottom))
    if len(corners) < 4:
        return None
    best = None
    for index, first in enumerate(corners):
        for second in corners[index + 1 :]:
            if abs(first[0] - second[0]) > 8:
                continue
            top = min(first[1], second[1])
            bottom = max(first[3], second[3])
            if not 40 <= bottom - top <= 140:
                continue
            side_left = min(first[0], second[0])
            partners = [
                corner
                for corner in corners
                if corner[0] > side_left + 400 and top - 8 <= corner[1] <= bottom
            ]
            if len(partners) < 2:
                partners = [
                    corner
                    for corner in corners
                    if corner[2] < side_left - 400 and top - 8 <= corner[1] <= bottom
                ]
                if len(partners) < 2:
                    continue
                left = min(corner[0] for corner in partners)
                right = max(first[2], second[2])
            else:
                left = side_left
                right = max(corner[2] for corner in partners)
            if right - left < 500:
                continue
            row = (left, top, right, bottom)
            if best is None or (row[2] - row[0]) > (best[2] - best[0]):
                best = row
    return best


def _shop_list_top(
    image: Image.Image,
    selected: tuple[int, int, int, int],
    picture: tuple[int, int, int, int] | None,
) -> int:
    """Return the top of the shop list, even when a lower row is selected."""
    top = selected[1]
    if picture is not None:
        top = min(top, picture[1])
    left, _selected_top, right, _bottom = selected
    pixels = image.load()
    price_left = left + int((right - left) * 0.55)
    search_top = max(0, selected[1] - 640)
    bands: list[tuple[int, int]] = []
    band_top = None
    band_bottom = None
    for y in range(search_top, selected[1]):
        gold = sum(1 for x in range(price_left, right) if _shop_gold(*pixels[x, y]))
        if gold >= 4:
            if band_top is None:
                band_top = y
            band_bottom = y
        elif band_top is not None and band_bottom is not None:
            bands.append((band_top, band_bottom))
            band_top = None
            band_bottom = None
    if band_top is not None and band_bottom is not None:
        bands.append((band_top, band_bottom))
    kept_top = None
    previous_top = selected[1]
    for band_top, band_bottom in reversed(bands):
        if previous_top - band_bottom > 90:
            break
        if picture is not None and band_top < picture[1] - 40:
            break
        kept_top = band_top
        previous_top = band_top
    if kept_top is not None:
        top = min(top, max(0, kept_top - 24))
    return top


def _shop_title_box(
    image: Image.Image,
    selected: tuple[int, int, int, int],
    picture: tuple[int, int, int, int] | None,
) -> tuple[int, int, int, int]:
    """Find the shop name above the item list."""
    left = max(0, (picture[0] if picture else selected[0] - 420) - 48)
    right = min(image.size[0], selected[0] + 80)
    list_top = _shop_list_top(image, selected, picture)
    search_bottom = max(1, list_top - 8)
    search_top = max(0, list_top - 220)
    pixels = image.load()
    bright_rows = []
    for y in range(search_top, max(search_top + 1, search_bottom)):
        bright = sum(
            1
            for x in range(left, right, 2)
            if (
                pixels[x, y][0] > 180 and pixels[x, y][1] > 180 and pixels[x, y][2] > 180
            )
            or _shop_gold(*pixels[x, y])
        )
        if bright >= 8:
            bright_rows.append(y)
    if not bright_rows:
        return (left, max(0, search_bottom - 160), right, max(24, search_bottom))
    bands: list[tuple[int, int]] = []
    band_top = bright_rows[0]
    band_bottom = bright_rows[0]
    for y in bright_rows[1:]:
        if y - band_bottom > 12:
            bands.append((band_top, band_bottom))
            band_top = y
        band_bottom = y
    bands.append((band_top, band_bottom))
    band_top, band_bottom = bands[-1]
    return (left, max(0, band_top - 8), right, min(image.size[1], band_bottom + 10))


def _shop_price_from_glyphs(image: Image.Image, selected: tuple[int, int, int, int]) -> int | None:
    """Read the gold shop price from the selected row when OCR misses it."""
    left, top, right, bottom = selected
    crop = image.crop((left + int((right - left) * 0.55), top + 8, right - 10, bottom - 8))
    pixels = crop.load()
    seen: set[tuple[int, int]] = set()
    glyphs: list[tuple[int, Image.Image]] = []
    for y in range(crop.size[1]):
        for x in range(crop.size[0]):
            if (x, y) in seen or not _shop_gold(*pixels[x, y]):
                continue
            stack = [(x, y)]
            seen.add((x, y))
            blob = []
            while stack:
                cx, cy = stack.pop()
                blob.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if (nx, ny) in seen or not (0 <= nx < crop.size[0] and 0 <= ny < crop.size[1]):
                        continue
                    if _shop_gold(*pixels[nx, ny]):
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if len(blob) < 16:
                continue
            glyph_left = min(point[0] for point in blob)
            glyph_top = min(point[1] for point in blob)
            glyph_right = max(point[0] for point in blob) + 1
            glyph_bottom = max(point[1] for point in blob) + 1
            if glyph_right - glyph_left > 18 or glyph_bottom - glyph_top < 12:
                continue
            glyphs.append((glyph_left, crop.crop((glyph_left, glyph_top, glyph_right, glyph_bottom))))
    if not glyphs:
        return None
    glyphs.sort(key=lambda item: item[0])
    chars = []
    for _x, glyph in glyphs:
        label = _classify_shop_glyph(glyph)
        if not label:
            return None
        chars.append(label)
    text = "".join(chars)
    if text.startswith("P"):
        text = text[1:]
    if not text.isdigit():
        return None
    return int(text)


def _classify_shop_glyph(glyph: Image.Image) -> str:
    gray = Image.new("L", glyph.size, 0)
    src = glyph.convert("RGB").load()
    dst = gray.load()
    for y in range(glyph.size[1]):
        for x in range(glyph.size[0]):
            if _shop_gold(*src[x, y]):
                dst[x, y] = 255
    scaled = gray.resize((12, 16), Image.Resampling.NEAREST)
    bits = []
    pixels = scaled.load()
    for y in range(16):
        bits.append("".join("1" if pixels[x, y] else "0" for x in range(12)))
    best = ""
    best_score = 999
    for label, template in _SHOP_GLYPHS.items():
        score = sum(a != b for row_a, row_b in zip(bits, template) for a, b in zip(row_a, row_b))
        if score < best_score:
            best_score = score
            best = label
    if best_score > 48:
        return ""
    return best


def _shop_selected(red: int, green: int, blue: int) -> bool:
    if 32 <= red <= 48 and 22 <= green <= 40 and 45 <= blue <= 65 and blue >= red + 8:
        return True
    return 48 <= red <= 70 and 44 <= green <= 64 and 26 <= blue <= 44 and red >= green and green > blue + 8


def _shop_orange(red: int, green: int, blue: int) -> bool:
    return red > 170 and 60 <= green <= 170 and blue < 80 and red > green + 40


def _shop_frame(red: int, green: int, blue: int) -> bool:
    """Match the orange shop picture frame, including its darker edge."""
    if _shop_orange(red, green, blue):
        return True
    if 140 <= red <= 190 and 50 <= green <= 100 and blue < 30 and red > green + 50:
        return True
    return red > 220 and 160 <= green <= 210 and 50 <= blue <= 100 and red > green + 30


def _shop_crt_bezel(red: int, green: int, blue: int) -> bool:
    """Match the light gray Azalea Market monitor frame."""
    return 160 <= red <= 200 and 175 <= green <= 215 and 185 <= blue <= 225 and blue >= red


def _shop_crt_box(image: Image.Image, selected: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    """Find the gray monitor that shows the selected shop item."""
    pixels = image.load()
    left_limit = max(0, selected[0] - 520)
    top = max(0, selected[1] - 640)
    bottom = min(image.size[1], selected[1] + 560)
    found = {
        (x, y)
        for y in range(top, bottom)
        for x in range(left_limit, selected[0])
        if _shop_crt_bezel(*pixels[x, y])
    }
    frame = _largest_orange_frame(found)
    if frame is None:
        return None
    left, top, right, bottom = frame
    if right - left < 180 or bottom - top < 180:
        return None
    return frame


def _shop_crt_screen(image: Image.Image, picture: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    """Return the inner CRT screen when the picture box is the gray monitor."""
    left, top, right, bottom = picture
    if right - left < 180 or bottom - top < 180:
        return None
    pixels = image.load()
    bezel = 0
    samples = 0
    for x in range(left, right, 4):
        for y in (top + 2, bottom - 3):
            if 0 <= x < image.size[0] and 0 <= y < image.size[1]:
                samples += 1
                if _shop_crt_bezel(*pixels[x, y]):
                    bezel += 1
    if samples == 0 or bezel < samples * 0.35:
        return None
    inner_left = left
    inner_right = right
    inner_top = top
    inner_bottom = bottom
    mid_y = (top + bottom) // 2
    mid_x = (left + right) // 2
    for x in range(left, right):
        if not _shop_crt_bezel(*pixels[x, mid_y]):
            inner_left = x
            break
    for x in range(right - 1, left, -1):
        if not _shop_crt_bezel(*pixels[x, mid_y]):
            inner_right = x + 1
            break
    for y in range(top, bottom):
        if not _shop_crt_bezel(*pixels[mid_x, y]):
            inner_top = y
            break
    for y in range(bottom - 1, top, -1):
        if not _shop_crt_bezel(*pixels[mid_x, y]):
            inner_bottom = y + 1
            break
    if inner_right - inner_left < 80 or inner_bottom - inner_top < 80:
        return None
    return (inner_left, inner_top, inner_right, inner_bottom)


def _shop_panel_border(red: int, green: int, blue: int) -> bool:
    return 40 <= red <= 70 and abs(red - green) <= 6 and abs(green - blue) <= 6


def find_tooltip_box(image: Image.Image, cursor: tuple[int, int]) -> tuple[int, int, int, int] | None:
    """Find the gold-bordered item tooltip nearest the pointer."""
    width, height = image.size
    cursor_x, cursor_y = cursor
    left = max(0, cursor_x - 560)
    top = max(0, cursor_y - 360)
    right = min(width, cursor_x + 560)
    bottom = min(height, cursor_y + 560)
    pixels = image.load()
    edges: list[tuple[int, int, int]] = []
    for y in range(top, bottom):
        start = None
        for x in range(left, right + 1):
            bordered = x < right and _tooltip_border(*pixels[x, y])
            if bordered and start is None:
                start = x
            elif not bordered and start is not None:
                if x - start >= 140:
                    edges.append((y, start, x - 1))
                start = None
    boxes = []
    for index, (top_y, left_x, right_x) in enumerate(edges):
        for bottom_y, other_left, other_right in edges[index + 1 :]:
            height = bottom_y - top_y
            if height < 80:
                continue
            if height > 640:
                break
            if abs(other_left - left_x) > 8 or abs(other_right - right_x) > 8:
                continue
            box_left = _side_border(pixels, min(left_x, other_left), top_y, bottom_y, image.size[0])
            box_right = _side_border(pixels, max(right_x, other_right), top_y, bottom_y, image.size[0])
            if box_left is None or box_right is None or box_right <= box_left:
                continue
            boxes.append((box_left, top_y, box_right + 1, bottom_y + 1))
    if not boxes:
        return None
    return min(boxes, key=lambda box: _box_distance(box, cursor))


def parse_tooltip(lines: list[str]) -> dict | None:
    """Read the item name, category, and description from tooltip OCR lines."""
    cleaned = [" ".join(line.split()) for line in lines if line and line.strip()]
    value_at = next((index for index, line in enumerate(cleaned) if _VALUE.match(line)), None)
    category_at = next((index for index, line in enumerate(cleaned) if _CATEGORY.match(line)), None)
    if value_at is None or category_at is None or category_at <= value_at or value_at == 0:
        return None
    name = ""
    for line in reversed(cleaned[:value_at]):
        if _COUNT.match(line):
            continue
        name = line.strip(" .")
        break
    if not _NAME.match(name) or name.casefold() in _SKIP_NAMES:
        return None
    category = _CATEGORY.match(cleaned[category_at]).group(1).strip(" .")
    body: list[str] = []
    for line in cleaned[category_at + 1 :]:
        if _STATE_LINE.match(line):
            break
        if _COUNT.match(line) or _VALUE.match(line) or _CATEGORY.match(line):
            continue
        body.append(line)
    description = _join_description(body)
    if not description:
        return None
    description = (
        description.replace("Pok\ufffdmon", "Pokémon")
        .replace("Pokmon", "Pokémon")
        .replace("Pokemon", "Pokémon")
    )
    return {
        "item": name,
        "category": category,
        "value": _tooltip_value(cleaned[value_at]),
        "description": description,
    }


def _tooltip_value(line: str) -> int | None:
    """Read the sell value from a tooltip Value line."""
    match = _VALUE_LINE.match(line)
    if match is None:
        return None
    text = match.group(1).replace(",", "")
    text = re.sub(r"[Oo]", "0", text)
    found = re.findall(r"\d+", text)
    if not found:
        return None
    return int(found[-1])


def crop_tooltip_icon(tooltip: Image.Image) -> Image.Image | None:
    """Crop the item sprite from the upper-right of the tooltip."""
    image = tooltip.convert("RGB")
    width, height = image.size
    divider = _header_bottom(image)
    pixels = image.load()
    columns: dict[int, list[tuple[int, int]]] = {}
    for y in range(4, max(5, divider - 2)):
        for x in range(int(width * 0.45), width - 4):
            red, green, blue = pixels[x, y]
            if _tooltip_border(red, green, blue):
                continue
            if max(red, green, blue) < 48:
                continue
            columns.setdefault(x, []).append((x, y))
    found = _rightmost_icon_pixels(columns)
    if len(found) < 12:
        return None
    left = max(0, min(point[0] for point in found) - 2)
    top = max(0, min(point[1] for point in found) - 2)
    right = min(width, max(point[0] for point in found) + 3)
    bottom = min(height, max(point[1] for point in found) + 3)
    if right - left < 8 or bottom - top < 8:
        return None
    return image.crop((left, top, right, bottom))


def _rightmost_icon_pixels(columns: dict[int, list[tuple[int, int]]]) -> list[tuple[int, int]]:
    """Keep the sprite on the right, past the gap after the category text."""
    if not columns:
        return []
    xs = sorted(columns)
    start = xs[-1]
    previous = start
    for x in reversed(xs):
        if previous - x >= 6:
            break
        start = x
        previous = x
    found: list[tuple[int, int]] = []
    for x in xs:
        if x >= start:
            found.extend(columns[x])
    return found


def _header_bottom(image: Image.Image) -> int:
    width, height = image.size
    pixels = image.load()
    for y in range(20, height - 8):
        mid = 0
        for x in range(8, width - 8):
            red, green, blue = pixels[x, y]
            if 40 < red < 90 and abs(red - green) < 8 and abs(green - blue) < 8:
                mid += 1
        if mid > width * 0.4:
            return y
    return min(height, 90)


def _join_description(lines: list[str]) -> str:
    if not lines:
        return ""
    parts: list[str] = []
    current = lines[0]
    for line in lines[1:]:
        if current.endswith((".", "!", "?")):
            parts.append(current)
            current = line
        else:
            current = f"{current} {line}"
    parts.append(current)
    return "\n".join(parts).strip()


def _side_border(pixels, x: int, top: int, bottom: int, width: int) -> int | None:
    best = None
    best_hits = 0
    checked = max(1, bottom - top + 1)
    for sample in range(max(0, x - 6), min(width, x + 7)):
        hits = sum(1 for y in range(top, bottom + 1) if _tooltip_border(*pixels[sample, y]))
        if hits > best_hits:
            best_hits = hits
            best = sample
    if best is None or best_hits < checked * 0.45:
        return None
    return best


def _box_distance(box: tuple[int, int, int, int], cursor: tuple[int, int]) -> int:
    center_x = (box[0] + box[2]) // 2
    center_y = (box[1] + box[3]) // 2
    return abs(center_x - cursor[0]) + abs(center_y - cursor[1])


def _tooltip_border(red: int, green: int, blue: int) -> bool:
    return 190 <= red <= 240 and 165 <= green <= 215 and 30 <= blue <= 80 and green > blue + 80


def _cursor_from_output(text: str) -> tuple[int, int] | None:
    for line in text.splitlines():
        if not line.startswith("CURSOR "):
            continue
        parts = line.split()
        if len(parts) != 3:
            return None
        try:
            return int(parts[1]), int(parts[2])
        except ValueError:
            return None
    return None
