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
_COUNT = re.compile(r"^\d+$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9' .+\-()]{1,56}$")
_PRICE = re.compile(r"\d[\d,]*")
_SHOP_SKIP = {
    "buy",
    "total",
    "inventory",
    "bank",
}
_SKIP_NAMES = {
    "inventory",
    "bank",
    "tools & gear",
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
    description_lines = _ocr_crop(image.crop(layout["description"]), "grabber-shop-desc-")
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
    store = parse_shop_title(title_lines)
    if chosen is None or not store:
        return None
    description = parse_shop_description(description_lines or [])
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
    title_left = picture[0] - 90 if picture else selected[0] - 520
    title_bottom = (picture[1] - 8) if picture else selected[1] - 8
    title = (
        max(0, title_left),
        max(0, title_bottom - 150),
        selected[0] + 40,
        max(0, title_bottom),
    )
    description = _shop_description_box(image, selected)
    if title[2] - title[0] < 80 or title[3] - title[1] < 24 or description is None:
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
            if item_name:
                name = item_name
            continue
        item_name = _clean_shop_item_name(line)
        if item_name:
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


def parse_shop_description(lines: list[str]) -> str:
    """Read the selected item's shop description."""
    body = []
    for line in lines:
        text = " ".join(line.split()).strip()
        if not text or text.casefold() in _SHOP_SKIP or text.casefold().startswith("total"):
            continue
        if _shop_price(text) is not None and len(text) < 12:
            continue
        body.append(text)
    description = _join_description(body)
    return (
        description.replace("Pok\ufffdmon", "Pokémon")
        .replace("Pokmon", "Pokémon")
        .replace("Pokemon", "Pokémon")
    )


def crop_shop_icon(image: Image.Image, picture: tuple[int, int, int, int]) -> Image.Image | None:
    """Crop the large shop sprite from the item picture panel."""
    left, top, right, bottom = picture
    screen_bottom = top + max(40, int((bottom - top) * 0.58))
    inset = 28
    pixels = image.load()
    colored: set[tuple[int, int]] = set()
    bright: set[tuple[int, int]] = set()
    for y in range(top + inset, min(image.size[1], screen_bottom - 8)):
        for x in range(left + inset, min(image.size[0], right - inset)):
            red, green, blue = pixels[x, y]
            if _shop_frame(red, green, blue):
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


def _ocr_crop(crop: Image.Image, prefix: str) -> list[str] | None:
    scaled = crop.resize((max(1, crop.width * 3), max(1, crop.height * 3)), Image.Resampling.NEAREST)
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
        return None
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
    name_box = (left + max(72, width // 10), top, left + int(width * 0.62), bottom)
    price_box = (left + int(width * 0.50), top, right, bottom)
    name_lines = _ocr_crop(image.crop(name_box), "grabber-shop-name-")
    price_lines = _ocr_crop(image.crop(price_box), "grabber-shop-price-")
    if name_lines is None and price_lines is None:
        return None
    return list(name_lines or []) + list(price_lines or [])


def _clean_shop_item_name(text: str) -> str:
    """Drop OCR junk in front of a shop item name, such as a misread icon."""
    raw = " ".join((text or "").split()).strip(" .")
    parts = raw.split()
    if len(parts) >= 2 and (not parts[0][:1].isalnum() or "'" in parts[0] or "`" in parts[0]):
        rest = " ".join(parts[1:]).strip(" .'`\"")
        if _NAME.match(rest) and rest.casefold() not in _SKIP_NAMES and rest.casefold() not in _SHOP_SKIP:
            return rest
    cleaned = raw.strip(" .'`\"")
    if _NAME.match(cleaned) and cleaned.casefold() not in _SKIP_NAMES and cleaned.casefold() not in _SHOP_SKIP:
        return cleaned
    stripped = re.sub(r"^[^A-Za-z0-9]+", "", cleaned)
    if stripped != cleaned and _NAME.match(stripped) and stripped.casefold() not in _SKIP_NAMES:
        return stripped
    return ""


def _shop_description_box(image: Image.Image, selected: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    pixels = image.load()
    left, _top, right, bottom = selected
    search_top = min(image.size[1] - 8, bottom + 4)
    search_bottom = min(image.size[1] - 4, bottom + 820)
    border_y = None
    for y in range(search_top, search_bottom):
        hits = sum(1 for x in range(left, right) if _shop_panel_border(*pixels[x, y]))
        if hits > (right - left) * 0.45:
            border_y = y
            break
    if border_y is None:
        return None
    end_y = min(image.size[1], border_y + 180)
    for y in range(border_y + 40, min(image.size[1] - 2, border_y + 220)):
        hits = sum(1 for x in range(left, right) if _shop_panel_border(*pixels[x, y]))
        if hits > (right - left) * 0.45:
            end_y = y
            break
    if end_y - border_y < 36:
        return None
    return (left, border_y, right, end_y)


def _shop_price(line: str) -> int | None:
    """Read a shop price without treating item names such as Potion as a cost."""
    text = " ".join(line.replace(",", "").split())
    if not text:
        return None
    marked = re.search(r"(?:₽|[Pp]|buy|cost)\s*([\dOo]+)\s*$", text, re.IGNORECASE)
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
    text = re.sub(r"[₽Pp]\s*[\dOo,]+.*$", "", line).strip(" .")
    return text


def _shop_selected(red: int, green: int, blue: int) -> bool:
    return 32 <= red <= 48 and 22 <= green <= 40 and 45 <= blue <= 65 and blue >= red + 8


def _shop_orange(red: int, green: int, blue: int) -> bool:
    return red > 170 and 60 <= green <= 170 and blue < 80 and red > green + 40


def _shop_frame(red: int, green: int, blue: int) -> bool:
    """Match the orange shop picture frame, including its darker edge."""
    if _shop_orange(red, green, blue):
        return True
    if 140 <= red <= 190 and 50 <= green <= 100 and blue < 30 and red > green + 50:
        return True
    return red > 220 and 160 <= green <= 210 and 50 <= blue <= 100 and red > green + 30


def _shop_panel_border(red: int, green: int, blue: int) -> bool:
    return 40 <= red <= 70 and abs(red - green) <= 6 and abs(green - blue) <= 6


def find_tooltip_box(image: Image.Image, cursor: tuple[int, int]) -> tuple[int, int, int, int] | None:
    """Find the gold-bordered item tooltip nearest the pointer."""
    width, height = image.size
    cursor_x, cursor_y = cursor
    left = max(0, cursor_x - 520)
    top = max(0, cursor_y - 280)
    right = min(width, cursor_x + 520)
    bottom = min(height, cursor_y + 360)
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
            if height > 480:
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
        if current.endswith((".", "!", "?")) or line[:1].isupper():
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
