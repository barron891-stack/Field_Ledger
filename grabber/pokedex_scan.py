"""Read the open Pokédex details screen: stats, moveset, or evolution."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

from grabber.item_scan import _CAPTURE_SCRIPT, _ocr_crop

_DEX = re.compile(r"#\s*0*(\d{1,4})\b")
_HEADER = re.compile(r"#\s*0*(\d{1,4})\s+(.+)$")
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_HEIGHT = re.compile(r"(\d+(?:\.\d+)?)\s*m\b", re.IGNORECASE)
_WEIGHT = re.compile(r"(\d+(?:\.\d+)?)\s*kg\b", re.IGNORECASE)
_TOTAL = re.compile(r"total\s*:\s*(\d+)", re.IGNORECASE)
_CATCH = re.compile(r"catch\s*rate\s*:?\s*(\d+)", re.IGNORECASE)
_EV = re.compile(r"(\d+)\s*(HP|Attack|Defense|Sp\.?\s*Atk|Sp\.?\s*Def|Speed|SpA|SpD|Atk|Def|Spe)\b", re.IGNORECASE)
_LEVEL = re.compile(r"^(?:lv\.?|level)\s*(\d+)\b", re.IGNORECASE)
_NUMBER = re.compile(r"^\d+$")
_MOVE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9'’.\- ]{1,28}$")
_TYPES = {
    "normal": "Normal",
    "fire": "Fire",
    "water": "Water",
    "electric": "Electric",
    "grass": "Grass",
    "ice": "Ice",
    "fighting": "Fighting",
    "poison": "Poison",
    "ground": "Ground",
    "flying": "Flying",
    "psychic": "Psychic",
    "bug": "Bug",
    "rock": "Rock",
    "ghost": "Ghost",
    "dragon": "Dragon",
    "dark": "Dark",
    "steel": "Steel",
    "fairy": "Fairy",
}
_STAT_LABELS = (
    ("hp", re.compile(r"^hp$", re.IGNORECASE)),
    ("attack", re.compile(r"^attack$", re.IGNORECASE)),
    ("defense", re.compile(r"^defense$", re.IGNORECASE)),
    ("spatk", re.compile(r"^sp\.?\s*atk$", re.IGNORECASE)),
    ("spdef", re.compile(r"^sp\.?\s*def$", re.IGNORECASE)),
    ("speed", re.compile(r"^speed$", re.IGNORECASE)),
)
_SKIP_MOVES = {
    "level up",
    "tm / hm",
    "tm/hm",
    "lvl",
    "lvi",
    "move",
    "pwr",
    "acc",
    "pp",
    "moveset",
    "stats & abilities",
    "evolution",
}
_SKIP_EVO = {
    "evolutionary line",
    "evolution",
    "stats & abilities",
    "moveset",
    "normal",
    "shiny",
    "cry",
    "hunt target",
    "back",
}


def read_open_pokedex() -> dict | None:
    """Capture the game window and read the open Pokédex details screen."""
    handle, name = tempfile.mkstemp(prefix="grabber-pokedex-", suffix=".png")
    shot = Path(name)
    try:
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
            env={**os.environ, "GRAB_OUT": str(shot)},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=6,
            check=False,
        )
        if completed.returncode != 0 or not shot.is_file():
            return None
        with Image.open(shot) as image:
            return read_pokedex_image(image.convert("RGB"))
    except subprocess.TimeoutExpired:
        return None
    finally:
        shot.unlink(missing_ok=True)


def read_pokedex_image(image: Image.Image) -> dict | None:
    """Read whichever Pokédex details tab is showing in a game-window picture."""
    layout = find_pokedex_layout(image)
    if layout is None:
        return None
    header_lines = _ocr_light(image.crop(layout["header"]), "grabber-dex-header-", 3)
    species, dex_number = _parse_header(header_lines)
    if not species:
        return None
    found = {
        "species": species,
        "dex_number": dex_number,
        "tab": layout["tab"],
        "types": _read_types(image, layout),
    }
    ev_crop = image.crop(layout["ev"])
    ev_lines = _ocr_ev(ev_crop)
    found.update(_parse_ev(ev_lines))
    if not found.get("ev_yield"):
        glyph_yield = _read_ev_yield_glyphs(ev_crop)
        if glyph_yield:
            found["ev_yield"] = glyph_yield
    tab = layout["tab"]
    right = image.crop(layout["right"])
    if tab == "stats":
        plain = _parse_stats(_ocr_crop(right, "grabber-dex-stats-", 2) or [])
        light = _parse_stats(_ocr_light(right, "grabber-dex-stats-light-", 3))
        found.update(_merge_stats(plain, light))
    elif tab == "moves":
        found["moves"] = _read_moves(image, layout)
    elif tab == "evolution":
        found["evolution"] = _parse_evolution(
            _ocr_crop(right, "grabber-dex-evo-", 2) or [],
            species,
        )
    return found


def find_pokedex_layout(image: Image.Image) -> dict | None:
    """Find the Pokédex details panel, sprite card, and current tab."""
    badges = _badge_boxes(image)
    if not badges:
        return None
    width, height = image.size
    for badge in badges:
        card = _card_above_badge(image, badge)
        if card is None:
            continue
        ev = _ev_box_below_card(image, card)
        if ev is None:
            continue
        ev_lines = _ocr_ev(image.crop(ev))
        joined = " ".join(ev_lines).casefold()
        if "catch rate" not in joined and "ev yield" not in joined:
            continue
        right = _right_panel(image, card, ev)
        header = (
            max(0, card[0] - 8),
            max(0, card[1] - int((card[3] - card[1]) * 0.18) - 12),
            min(width, card[0] + int((right[2] - card[0]) * 0.55)),
            min(height, card[1] + 4),
        )
        tabs = (
            right[0],
            max(0, card[1] - 8),
            right[2],
            min(height, card[1] + int((card[3] - card[1]) * 0.16)),
        )
        tab = _detect_tab(_ocr_crop(image.crop(tabs), "grabber-dex-tabs-", 2) or [], image.crop(right))
        return {
            "badge": badge,
            "badges": [box for box in badges if _near_card(box, card)],
            "card": card,
            "ev": ev,
            "right": right,
            "header": header,
            "tabs": tabs,
            "tab": tab,
        }
    return None


def _badge_boxes(image: Image.Image) -> list[tuple[int, int, int, int]]:
    width, height = image.size
    pixels = image.load()
    whites = []
    for y in range(int(height * 0.16), int(height * 0.94), 2):
        for x in range(int(width * 0.03), int(width * 0.58), 2):
            if _badge_text(pixels[x, y]):
                whites.append((x, y))
    used = set()
    boxes = []
    for start in whites:
        if start in used:
            continue
        cluster = _cluster_white(pixels, width, height, start, used)
        if cluster is None:
            continue
        box = _expand_badge(pixels, width, height, cluster)
        if box is None or not _looks_like_badge(image, box):
            continue
        if box not in boxes:
            boxes.append(box)
    boxes.sort(key=lambda box: (box[1], box[0]))
    return boxes


def _cluster_white(pixels, width: int, height: int, start: tuple[int, int], used: set) -> tuple[int, int, int, int] | None:
    stack = [start]
    used.add(start)
    xs = [start[0]]
    ys = [start[1]]
    while stack and len(xs) < 8000:
        cx, cy = stack.pop()
        for nx in range(cx - 14, cx + 15, 2):
            for ny in range(cy - 8, cy + 9, 2):
                if nx < 0 or ny < 0 or nx >= width or ny >= height or (nx, ny) in used:
                    continue
                if _badge_text(pixels[nx, ny]):
                    used.add((nx, ny))
                    stack.append((nx, ny))
                    xs.append(nx)
                    ys.append(ny)
    box = (min(xs), min(ys), max(xs), max(ys))
    if box[2] - box[0] < 12 or box[3] - box[1] < 6:
        return None
    if box[2] - box[0] > 180 or box[3] - box[1] > 40:
        return None
    return box


def _expand_badge(pixels, width: int, height: int, text_box: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    box = [text_box[0], text_box[1], text_box[2], text_box[3]]
    for _ in range(36):
        grew = False
        y = max(0, box[1] - 1)
        if any(_badge_fill(pixels[x, y]) for x in range(box[0], min(width, box[2] + 1))):
            box[1] = y
            grew = True
        y = min(height - 1, box[3] + 1)
        if any(_badge_fill(pixels[x, y]) for x in range(box[0], min(width, box[2] + 1))):
            box[3] = y
            grew = True
        x = max(0, box[0] - 1)
        if any(_badge_fill(pixels[x, y]) for y in range(box[1], min(height, box[3] + 1))):
            box[0] = x
            grew = True
        x = min(width - 1, box[2] + 1)
        if any(_badge_fill(pixels[x, y]) for y in range(box[1], min(height, box[3] + 1))):
            box[2] = x
            grew = True
        if not grew:
            break
    box_w = box[2] - box[0]
    box_h = box[3] - box[1]
    if box_w < 28 or box_h < 12 or box_w > 240 or box_h > 80 or box_w < box_h:
        return None
    return (box[0], box[1], min(width, box[2] + 1), min(height, box[3] + 1))


def _badge_fill(color: tuple[int, int, int]) -> bool:
    r, g, b = color
    return max(r, g, b) - min(r, g, b) > 40 and max(r, g, b) > 140 and (r + g + b) > 260


def _badge_text(color: tuple[int, int, int]) -> bool:
    r, g, b = color
    return r > 220 and g > 220 and b > 220


def _looks_like_badge(image: Image.Image, box: tuple[int, int, int, int]) -> bool:
    crop = image.crop(box)
    pixels = crop.load()
    fill = text = 0
    total = max(1, crop.width * crop.height)
    for y in range(crop.height):
        for x in range(crop.width):
            color = pixels[x, y]
            if _badge_fill(color):
                fill += 1
            elif _badge_text(color) or (color[0] > 200 and color[1] > 200 and color[2] > 200):
                text += 1
    return fill / total > 0.22 and text / total > 0.015


def _card_above_badge(image: Image.Image, badge: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    width, height = image.size
    pixels = image.load()
    left = max(0, badge[0] - 24)
    right_limit = min(width - 1, badge[0] + int(width * 0.38))
    top_limit = max(0, badge[1] - int(height * 0.72))
    # Expand to the illustrated card that holds the badge.
    card_left = badge[0]
    card_right = badge[2]
    card_top = badge[1]
    card_bottom = min(height - 1, badge[3] + 8)
    for y in range(badge[1], top_limit, -2):
        colorful = 0
        xs = []
        for x in range(left, right_limit, 2):
            r, g, b = pixels[x, y]
            if max(r, g, b) - min(r, g, b) > 18 and (r + g + b) > 70:
                colorful += 1
                xs.append(x)
        if colorful < 12:
            if badge[1] - y > 40:
                break
            continue
        card_top = y
        if xs:
            card_left = min(card_left, xs[0])
            card_right = max(card_right, xs[-1])
    if card_bottom - card_top < 80 or card_right - card_left < 80:
        return None
    # Tighten the right edge to the card, not the dark stats panel.
    right = card_right
    dark_run = 0
    for x in range(card_left + 40, min(width, card_right + 40)):
        dark = 0
        total = 0
        for y in range(card_top + 10, min(height, badge[1] - 8), 3):
            r, g, b = pixels[x, y]
            total += 1
            if r + g + b < 80:
                dark += 1
        if total and dark / total > 0.72:
            dark_run += 1
            if dark_run >= 6:
                right = x - 10
                break
        else:
            dark_run = 0
    return (max(0, card_left - 2), max(0, card_top - 2), min(width, right + 2), min(height, card_bottom))


def _ev_box_below_card(image: Image.Image, card: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    width, height = image.size
    pixels = image.load()
    start = None
    bottom = None
    gap = 0
    limit = min(height, card[3] + max(80, int((card[3] - card[1]) * 0.45)))
    for y in range(min(height - 1, card[3] - 4), limit):
        dark = 0
        total = 0
        for x in range(card[0] + 4, max(card[0] + 5, card[2] - 4), 3):
            r, g, b = pixels[x, y]
            total += 1
            if r + g + b < 90:
                dark += 1
        is_dark = bool(total and dark / total > 0.55)
        if start is None:
            if is_dark:
                start = y
                bottom = y
            continue
        if is_dark:
            bottom = y
            gap = 0
            continue
        gap += 1
        if gap >= 8:
            break
    if start is None or bottom is None or bottom - start < 36:
        return None
    return (card[0], start, min(width, card[2]), min(height, bottom + 4))


def _right_panel(image: Image.Image, card: tuple[int, int, int, int], ev: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    width, height = image.size
    pixels = image.load()
    left = min(width - 2, card[2] + 4)
    right = min(width - 1, left + int(width * 0.62))
    dark_run = 0
    for x in range(left, width):
        dark = 0
        total = 0
        for y in range(card[1], ev[3], 4):
            r, g, b = pixels[min(x, width - 1), y]
            total += 1
            if r + g + b < 100:
                dark += 1
        if total and dark / total > 0.35:
            dark_run = 0
            right = x
        else:
            dark_run += 1
            if dark_run >= 10 and x - left > 120:
                break
    top = max(0, card[1] - int((card[3] - card[1]) * 0.08))
    return (left, top, min(width, right + 8), ev[3])


def _near_card(badge: tuple[int, int, int, int], card: tuple[int, int, int, int]) -> bool:
    return badge[0] >= card[0] - 8 and badge[2] <= card[2] + 8 and badge[1] >= card[1] and badge[3] <= card[3] + 12


def _detect_tab(tab_lines: list[str], right: Image.Image) -> str:
    text = " ".join(tab_lines).casefold()
    right_lines = _ocr_crop(right, "grabber-dex-right-", 2) or []
    right_text = " ".join(right_lines).casefold()
    if "evolutionary line" in right_text or "evolutionary line" in text:
        return "evolution"
    if "level up" in right_text or "tm / hm" in right_text or "tm/hm" in right_text or "moveset" in text and "pokémon data" not in right_text and "pokemon data" not in right_text:
        if "pokémon data" not in right_text and "pokemon data" not in right_text and "base stats" not in right_text:
            return "moves"
    if "pokémon data" in right_text or "pokemon data" in right_text or "base stats" in right_text:
        return "stats"
    if "evolution" in text and "stats" not in text:
        return "evolution"
    if "moveset" in text:
        return "moves"
    return "stats"


def _ocr_light(crop: Image.Image, prefix: str, scale: int = 3) -> list[str]:
    gray = ImageOps.grayscale(crop)
    lifted = gray.point(lambda p: 0 if p < 40 else (255 if p > 70 else int((p - 40) * 255 / 30)))
    return _ocr_crop(lifted.convert("RGB"), prefix, scale) or []


def _ocr_ev(crop: Image.Image) -> list[str]:
    lines = _ocr_crop(crop, "grabber-dex-ev-", 3) or []
    mask = Image.new("RGB", crop.size, (255, 255, 255))
    src = crop.load()
    dest = mask.load()
    for y in range(crop.height):
        for x in range(crop.width):
            r, g, b = src[x, y]
            if r + g + b > 90:
                dest[x, y] = (0, 0, 0)
    extra = _ocr_crop(mask, "grabber-dex-ev-mask-", 4) or []
    for line in extra:
        if line not in lines:
            lines.append(line)
    return lines


def _parse_header(lines: list[str]) -> tuple[str, str]:
    cleaned = [" ".join(line.split()) for line in lines if line and line.strip()]
    dex_number = ""
    species = ""
    for line in cleaned:
        match = _HEADER.search(line)
        if match:
            return _clean_species(match.group(2)), match.group(1).zfill(3)
        number = _DEX.search(line)
        if number and not dex_number:
            dex_number = number.group(1).zfill(3)
            rest = _DEX.sub("", line).strip(" -:")
            if rest:
                species = _clean_species(rest)
    if not species:
        for line in cleaned:
            if _DEX.search(line) or line.casefold() in {"normal", "shiny", "cry", "back"}:
                continue
            name = _clean_species(line)
            if name and name.casefold() not in {"stats & abilities", "moveset", "evolution"}:
                species = name
                break
    return species, dex_number


def _clean_species(text: str) -> str:
    name = " ".join(str(text or "").replace("♂", "").replace("♀", "").split())
    name = re.sub(r"[^A-Za-z0-9'’.\-♀♂ ]+", "", name).strip()
    return name


def _read_types(image: Image.Image, layout: dict) -> str:
    names = []
    for box in layout.get("badges") or [layout["badge"]]:
        crop = image.crop(box)
        white = Image.new("RGB", crop.size, (255, 255, 255))
        src = crop.load()
        dest = white.load()
        for y in range(crop.height):
            for x in range(crop.width):
                r, g, b = src[x, y]
                if r > 200 and g > 200 and b > 200:
                    dest[x, y] = (0, 0, 0)
        padded = Image.new("RGB", (white.width + 40, white.height + 40), (255, 255, 255))
        padded.paste(white, (20, 20))
        lines = _ocr_crop(padded, "grabber-dex-type-", 6) or []
        lines += _ocr_crop(crop, "grabber-dex-type-raw-", 8) or []
        matched = ""
        for line in lines:
            key = re.sub(r"[^a-z]", "", line.casefold())
            if key in _TYPES:
                matched = _TYPES[key]
                break
        if not matched:
            matched = _type_from_color(crop)
        if matched and matched not in names:
            names.append(matched)
    return " / ".join(names)


_TYPE_COLORS = {
    "Normal": (168, 168, 120),
    "Fire": (240, 128, 48),
    "Water": (104, 144, 240),
    "Electric": (248, 208, 48),
    "Grass": (120, 200, 80),
    "Ice": (152, 216, 216),
    "Fighting": (192, 48, 40),
    "Poison": (160, 64, 160),
    "Ground": (224, 192, 104),
    "Flying": (168, 144, 240),
    "Psychic": (248, 88, 136),
    "Bug": (168, 184, 32),
    "Rock": (184, 160, 56),
    "Ghost": (112, 88, 152),
    "Dragon": (112, 56, 248),
    "Dark": (112, 88, 72),
    "Steel": (184, 184, 208),
    "Fairy": (238, 153, 172),
}


def _type_from_color(crop: Image.Image) -> str:
    pixels = crop.load()
    samples = []
    for y in range(crop.height):
        for x in range(crop.width):
            color = pixels[x, y]
            if _badge_fill(color):
                samples.append(color)
    if not samples:
        return ""
    avg = tuple(sum(channel[i] for channel in samples) // len(samples) for i in range(3))
    best = ""
    best_score = 10**9
    for name, color in _TYPE_COLORS.items():
        score = sum((avg[i] - color[i]) ** 2 for i in range(3))
        if score < best_score:
            best_score = score
            best = name
    return best if best_score < 3500 else ""


def _parse_ev(lines: list[str]) -> dict:
    found = {}
    cleaned = [" ".join(line.split()) for line in lines if line and line.strip()]
    joined = " ".join(cleaned)
    catch = _CATCH.search(joined)
    if catch:
        found["catch_rate"] = catch.group(1)
    else:
        for index, line in enumerate(cleaned):
            if "catch rate" in line.casefold():
                digits = re.search(r"(\d+)", line)
                if digits:
                    found["catch_rate"] = digits.group(1)
                elif index + 1 < len(cleaned) and _NUMBER.match(cleaned[index + 1]):
                    found["catch_rate"] = cleaned[index + 1]
    ev = _EV.search(joined.replace("IHP", "1 HP").replace("lHP", "1 HP"))
    if ev:
        stat = ev.group(2)
        stat = {
            "hp": "HP",
            "attack": "Attack",
            "atk": "Attack",
            "defense": "Defense",
            "def": "Defense",
            "speed": "Speed",
            "spe": "Speed",
        }.get(re.sub(r"[^a-z]", "", stat.casefold()), stat)
        if "atk" in stat.casefold() and "sp" in joined.casefold():
            pass
        found["ev_yield"] = f"{ev.group(1)} {stat}"
    else:
        for line in cleaned:
            text = line.replace("IHP", "1 HP").replace("lHP", "1 HP").replace("|HP", "1 HP")
            match = _EV.search(text)
            if match:
                found["ev_yield"] = f"{match.group(1)} {match.group(2)}"
                break
    if not found.get("ev_yield"):
        joined_fix = joined.replace("IHP", "1 HP").replace("lHP", "1 HP").replace("|HP", "1 HP")
        ev = _EV.search(joined_fix)
        if ev:
            found["ev_yield"] = f"{ev.group(1)} {ev.group(2)}"
    return found


def _read_ev_yield_glyphs(crop: Image.Image) -> str:
    pixels = crop.load()
    width, height = crop.size
    ink = []
    text_bottom = int(height * 0.55)
    for y in range(int(height * 0.12), height):
        dark = 0
        total = 0
        for x in range(0, width, 4):
            r, g, b = pixels[x, y]
            total += 1
            if r + g + b < 90:
                dark += 1
        if y > height * 0.35 and total and dark / total < 0.45:
            text_bottom = y
            break
    for y in range(int(height * 0.12), text_bottom):
        for x in range(int(width * 0.45), width):
            r, g, b = pixels[x, y]
            if max(r, g, b) - min(r, g, b) > 28 and max(r, g, b) > 90:
                ink.append((x, y, (r, g, b)))
    if len(ink) < 12:
        return ""
    glyphs = _glyph_boxes(crop, lambda color: max(color) - min(color) > 28 and max(color) > 90)
    glyphs = [box for box in glyphs if box[1] < crop.height * 0.62 and box[0] > crop.width * 0.45 and box[3] < crop.height * 0.75]
    if not glyphs:
        return ""
    digits = []
    letters = []
    prev_right = None
    for box in glyphs:
        gw = box[2] - box[0]
        gh = box[3] - box[1]
        if gh < 8:
            continue
        gap = 0 if prev_right is None else box[0] - prev_right
        prev_right = box[2]
        if letters or (digits and gap >= max(4, int(gh * 0.28))):
            letters.append(box)
            continue
        if gw <= max(10, int(gh * 0.45)):
            digits.append("1")
        else:
            digits.append(_classify_digit_glyph(crop.crop(box)) or "")
    number = "".join(part for part in digits if part)
    if not number:
        return ""
    avg = tuple(sum(pixel[2][i] for pixel in ink) // len(ink) for i in range(3))
    stat = _ev_stat_from_color(avg)
    if letters and not stat:
        stat = "HP" if len(letters) == 2 else ""
    if not stat:
        return ""
    return f"{number} {stat}"


def _ev_stat_from_color(color: tuple[int, int, int]) -> str:
    r, g, b = color
    if b > r + 30 and b > g:
        return "HP"
    if r > 180 and g < 120 and b < 120:
        return "Attack"
    if r > 180 and g > 140 and b < 100:
        return "Defense"
    if r > 140 and b > 140 and g < 120:
        return "Sp. Atk"
    if g > r + 20 and g > b:
        return "Sp. Def"
    if r > 180 and g > 80 and b > 140:
        return "Speed"
    return ""


def _glyph_boxes(crop: Image.Image, ink_fn) -> list[tuple[int, int, int, int]]:
    pixels = crop.load()
    width, height = crop.size
    seen = set()
    boxes = []
    for y in range(height):
        for x in range(width):
            if (x, y) in seen or not ink_fn(pixels[x, y]):
                continue
            stack = [(x, y)]
            seen.add((x, y))
            blob = []
            while stack:
                cx, cy = stack.pop()
                blob.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if (nx, ny) in seen or not (0 <= nx < width and 0 <= ny < height):
                        continue
                    if ink_fn(pixels[nx, ny]):
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if len(blob) < 12:
                continue
            box = (
                min(point[0] for point in blob),
                min(point[1] for point in blob),
                max(point[0] for point in blob) + 1,
                max(point[1] for point in blob) + 1,
            )
            if box[3] - box[1] >= 8:
                boxes.append(box)
    boxes.sort(key=lambda box: box[0])
    return boxes


def _classify_digit_glyph(glyph: Image.Image) -> str:
    gray = glyph.convert("L").resize((10, 16), Image.Resampling.NEAREST)
    pixels = gray.load()
    bits = [[1 if pixels[x, y] > 80 else 0 for x in range(10)] for y in range(16)]
    width_ratio = glyph.width / max(1, glyph.height)
    if width_ratio < 0.45:
        return "1"
    ink = sum(sum(row) for row in bits)
    top = sum(bits[1])
    mid = sum(bits[8])
    bot = sum(bits[14])
    left = sum(bits[y][1] for y in range(16))
    right = sum(bits[y][8] for y in range(16))
    hole = bits[8][5] == 0 and bits[4][5] == 0 and bits[12][5] == 0
    if hole and mid <= 4:
        return "0"
    if top >= 6 and bot >= 6 and mid >= 6 and left >= 6 and right >= 6:
        return "8"
    if top >= 6 and mid >= 5 and bot <= 4 and right >= 6:
        return "9"
    if top >= 6 and mid >= 5 and bot >= 6 and left >= 6:
        return "6"
    if top >= 6 and right >= 8 and left <= 5:
        return "7" if bot <= 5 else "3"
    if top >= 6 and mid >= 5 and bot >= 6 and right >= 5 and left <= 6:
        return "5" if bits[4][2] else "2"
    if left >= 6 and right >= 6 and mid >= 6 and top <= 5:
        return "4"
    if ink > 40:
        return "8"
    return ""


def _merge_stats(plain: dict, light: dict) -> dict:
    merged = dict(plain)
    for key, value in light.items():
        if not value:
            continue
        if key in {"gender_male", "gender_female", "category", "height", "weight", "description"} and merged.get(key):
            continue
        if key == "category" and str(value).casefold() in {"weight", "height", "gender", "category"}:
            continue
        merged[key] = value
    if str(merged.get("category") or "").casefold() in {"weight", "height", "gender", "category"}:
        merged["category"] = plain.get("category") or light.get("category") or ""
        if str(merged.get("category") or "").casefold() in {"weight", "height", "gender", "category"}:
            merged["category"] = ""
    if merged.get("ability") and str(merged.get("ability")).isdigit():
        merged["ability"] = light.get("ability") if light.get("ability") and not str(light.get("ability")).isdigit() else plain.get("ability")
        if str(merged.get("ability") or "").isdigit():
            merged["ability"] = ""
    return merged


def _parse_stats(lines: list[str]) -> dict:
    found: dict = {}
    cleaned = [" ".join(line.split()) for line in lines if line and line.strip()]
    joined = " | ".join(cleaned)
    total = _TOTAL.search(joined)
    if total:
        found["stat_total"] = total.group(1)
    height = _HEIGHT.search(joined)
    if height:
        found["height"] = f"{height.group(1)} m"
    weight = _WEIGHT.search(joined)
    if weight:
        found["weight"] = f"{weight.group(1)} kg"
    percents = _PERCENT.findall(joined)
    if len(percents) >= 2:
        found["gender_male"] = f"{percents[0]}%"
        found["gender_female"] = f"{percents[1]}%"
    skip_category = {"weight", "height", "gender", "category", "pokémon data", "pokemon data"}
    for index, line in enumerate(cleaned):
        folded = line.casefold()
        if folded.startswith("category ") and not found.get("category"):
            found["category"] = line.split(" ", 1)[1]
        elif folded == "category":
            for later in cleaned[index + 1:index + 4]:
                if later.casefold() in skip_category:
                    continue
                if later.casefold().endswith("pokémon") or later.casefold().endswith("pokemon"):
                    found["category"] = later
                    break
    if not found.get("category"):
        for line in cleaned:
            if line.casefold().endswith("pokémon") or line.casefold().endswith("pokemon"):
                found["category"] = line
                break
    numbers = []
    labels = []
    in_stats = False
    abilities = []
    in_abilities = False
    description = []
    for line in cleaned:
        folded = line.casefold()
        if "base stats" in folded:
            in_stats = True
            in_abilities = False
            continue
        if folded == "abilities":
            in_stats = False
            in_abilities = True
            continue
        if in_abilities:
            if _NUMBER.match(line):
                numbers.append(line)
            else:
                abilities.append(line)
            continue
        if in_stats:
            matched = False
            for key, pattern in _STAT_LABELS:
                if pattern.match(line):
                    labels.append(key)
                    matched = True
                    break
            if matched:
                continue
            if _NUMBER.match(line):
                numbers.append(line)
            continue
        if found.get("category") and line == found.get("category"):
            continue
        if any(token in folded for token in ("category", "weight", "height", "gender", "pokémon data", "pokemon data")):
            continue
        if _HEIGHT.search(line) or _WEIGHT.search(line) or _PERCENT.search(line):
            continue
        if len(line) > 40:
            description.append(line)
    if labels and numbers and len(numbers) >= len(labels):
        for key, value in zip(labels, numbers):
            found[key] = value
    if len(numbers) >= 6:
        for key, value in zip(("hp", "attack", "defense", "spatk", "spdef", "speed"), numbers[:6]):
            found[key] = value
    elif len(numbers) == 5:
        for key, value in zip(("hp", "attack", "defense", "spatk", "spdef"), numbers):
            found[key] = value
    regular = []
    hidden = ""
    for line in abilities:
        if "(hidden)" in line.casefold():
            hidden = re.sub(r"\s*\(hidden\)\s*", "", line, flags=re.IGNORECASE).strip()
        elif line.casefold() not in {"abilities"}:
            regular.append(line)
    if regular:
        found["ability"] = regular[0]
    if hidden:
        found["hidden_ability"] = hidden
    if description:
        found["description"] = " ".join(description)
    return found


def _read_moves(image: Image.Image, layout: dict) -> dict:
    right = layout["right"]
    panel = image.crop(right)
    table = panel.crop((0, int(panel.height * 0.16), panel.width, int(panel.height * 0.62)))
    lines = _ocr_crop(table, "grabber-dex-moves-", 2) or []
    if len(lines) < 4:
        lines = _ocr_crop(panel, "grabber-dex-moves-full-", 2) or []
    text = " ".join(lines).casefold()
    kind = "level_up"
    if ("tm / hm" in text or "tm/hm" in text) and "lvl" not in text and "lvi" not in text and "level up" not in text:
        kind = "tm"
    parsed = _parse_move_table(lines, kind)
    if not parsed:
        parsed = _move_rows(panel)
        last_level = ""
        filled = []
        for row in parsed:
            if kind == "level_up":
                if row.get("level"):
                    last_level = row["level"]
                elif last_level:
                    row["level"] = last_level
            filled.append(row)
        parsed = filled
    return {kind: parsed, "level_up" if kind == "tm" else "tm": []}


def _parse_move_table(lines: list[str], kind: str) -> list[dict]:
    cleaned = [" ".join(line.split()) for line in lines if line and line.strip()]
    names = []
    levels = []
    powers = []
    accs = []
    pps = []
    section = ""
    for line in cleaned:
        folded = line.casefold().replace("ioo", "100")
        if folded in {"lvl", "lvi"}:
            section = "lvl"
            continue
        if folded == "move":
            section = "move"
            continue
        if folded == "pwr":
            section = "pwr"
            continue
        if folded == "acc":
            section = "acc"
            continue
        if folded == "pp":
            section = "pp"
            continue
        if folded in _SKIP_MOVES or folded in {"normal", "shiny", "cry", "back", "< back", "+ hunt target", "level", "up"}:
            continue
        if section == "lvl" and _NUMBER.match(folded):
            levels.append(folded)
            continue
        if section == "move" and _MOVE_NAME.match(line) and folded not in _SKIP_MOVES:
            names.append(line)
            continue
        value = "100" if folded == "ioo" else folded
        if section == "pwr" and (_NUMBER.match(value) or value in {"—", "-", "–"}):
            if _NUMBER.match(value) and int(value) >= 90 and len(powers) >= max(1, len(names) - 1) and not accs:
                section = "acc"
                accs.append(value)
            else:
                powers.append("—" if value in {"—", "-", "–"} else value)
            continue
        if section == "acc" and (_NUMBER.match(value) or value in {"—", "-", "–"}):
            accs.append("—" if value in {"—", "-", "–"} else value)
            continue
        if section == "pp" and _NUMBER.match(value):
            pps.append(value)
    if not names:
        return []
    if kind == "level_up" and levels and len(levels) < len(names):
        filled = []
        remaining = list(levels)
        last = remaining[0]
        for index in range(len(names)):
            leftover_slots = len(names) - index
            if remaining and (index == 0 or len(remaining) == leftover_slots):
                last = remaining.pop(0)
            filled.append(last)
        levels = filled
    if len(powers) == len(names) - 1:
        powers = _insert_missing_dash(powers, names)
    if not accs and len(powers) > len(names):
        extra = powers[len(names) - 1:]
        powers = powers[:len(names) - 1]
        accs = extra
    rows = []
    for index, name in enumerate(names):
        rows.append({
            "level": levels[index] if kind == "level_up" and index < len(levels) else "",
            "move": name,
            "power": powers[index] if index < len(powers) else "",
            "accuracy": accs[index] if index < len(accs) else "",
            "pp": pps[index] if index < len(pps) else "",
        })
    return rows


def _insert_missing_dash(powers: list[str], names: list[str]) -> list[str]:
    # Status moves show a dash for power. Put the missing dash on the first gap.
    if len(powers) >= len(names):
        return powers
    filled = list(powers)
    filled.insert(1 if len(names) > 1 else 0, "—")
    return filled[:len(names)]


def _move_rows(panel: Image.Image) -> list[dict]:
    pixels = panel.load()
    width, height = panel.size
    bands = []
    start = None
    for y in range(int(height * 0.12), int(height * 0.95)):
        bright = 0
        for x in range(0, width, 3):
            r, g, b = pixels[x, y]
            if r > 170 and g > 170 and b > 170:
                bright += 1
        if bright > 6:
            if start is None:
                start = y
            end = y
        elif start is not None:
            if end - start >= 6:
                bands.append((start, end))
            start = None
    if start is not None:
        bands.append((start, end))
    rows = []
    for top, bottom in bands:
        crop = panel.crop((0, max(0, top - 6), width, min(height, bottom + 8)))
        lines = _ocr_crop(crop, "grabber-dex-move-row-", 3) or []
        left = _ocr_crop(crop.crop((0, 0, int(width * 0.55), crop.height)), "grabber-dex-move-left-", 3) or []
        nums = _ocr_crop(
            crop.crop((int(width * 0.62), 0, width, crop.height)).resize(
                (max(1, int(width * 0.38) * 8), max(1, crop.height * 8)),
                Image.Resampling.BICUBIC,
            ),
            "grabber-dex-move-nums-",
            1,
        ) or []
        parsed = _parse_move_row(left + lines, nums)
        if parsed:
            rows.append(parsed)
    return rows


def _parse_move_row(lines: list[str], nums: list[str]) -> dict | None:
    cleaned = [" ".join(line.split()) for line in lines + nums if line and line.strip()]
    level = ""
    move = ""
    values = []
    for line in cleaned:
        folded = line.casefold().replace("ioo", "100")
        if folded in _SKIP_MOVES:
            continue
        if _NUMBER.match(folded) or folded in {"—", "-", "–"}:
            if not level and not move and _NUMBER.match(folded) and int(folded) <= 100:
                level = folded
            else:
                values.append("—" if folded in {"—", "-", "–"} else folded)
            continue
        if _MOVE_NAME.match(line) and line.casefold() not in _SKIP_MOVES:
            move = line
    if not move:
        return None
    power = values[0] if len(values) > 0 else ""
    accuracy = values[1] if len(values) > 1 else ""
    pp = values[2] if len(values) > 2 else ""
    if power == "" and accuracy and pp:
        power = "—"
    return {"level": level, "move": move, "power": power, "accuracy": accuracy, "pp": pp}


def _parse_move_lines(lines: list[str], kind: str) -> list[dict]:
    cleaned = [" ".join(line.split()) for line in lines if line and line.strip()]
    names = []
    levels = []
    values = []
    for line in cleaned:
        folded = line.casefold().replace("ioo", "100")
        if folded in _SKIP_MOVES:
            continue
        if _NUMBER.match(folded):
            if kind == "level_up" and not names and int(folded) <= 100:
                levels.append(folded)
            else:
                values.append(folded)
            continue
        if _MOVE_NAME.match(line):
            names.append(line)
    rows = []
    last_level = ""
    for index, name in enumerate(names):
        level = levels[index] if index < len(levels) else last_level
        if level:
            last_level = level
        chunk = values[index * 3:(index + 1) * 3]
        rows.append({
            "level": level if kind == "level_up" else "",
            "move": name,
            "power": chunk[0] if len(chunk) > 0 else "",
            "accuracy": chunk[1] if len(chunk) > 1 else "",
            "pp": chunk[2] if len(chunk) > 2 else "",
        })
    return rows


def _parse_evolution(lines: list[str], species: str) -> list[dict]:
    cleaned = [" ".join(line.split()) for line in lines if line and line.strip()]
    names = []
    conditions = []
    for line in cleaned:
        folded = line.casefold()
        if folded in _SKIP_EVO or folded.startswith("#"):
            continue
        if _LEVEL.match(line) or "stone" in folded or "trade" in folded or "friend" in folded or folded.startswith("use "):
            conditions.append(line)
            continue
        if folded in {"evolutlon", "evolutionary", "line"}:
            continue
        if _MOVE_NAME.match(line) and line.casefold() not in _SKIP_EVO:
            names.append(line)
    ordered = []
    for name in names:
        if name.casefold() not in {item.casefold() for item in ordered}:
            ordered.append(name)
    if species and species.casefold() in {name.casefold() for name in ordered}:
        start = next(name for name in ordered if name.casefold() == species.casefold())
        rest = [name for name in ordered if name.casefold() != species.casefold()]
        ordered = [start, *rest]
    elif species:
        ordered = [species, *ordered]
    rows = []
    for index in range(len(ordered) - 1):
        condition = conditions[index] if index < len(conditions) else ""
        rows.append({"from": ordered[index], "to": ordered[index + 1], "condition": condition})
    return rows
