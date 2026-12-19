"""Crop item sprites out of harvest loot pictures."""

from __future__ import annotations

from pathlib import Path

from PIL import Image


def crop_loot_icons(path: Path) -> list[Image.Image]:
    """Return one sprite crop for each loot sentence in a loot picture."""
    return [icon for _brightness, icon in crop_loot_toasts(path)]


def crop_loot_toasts(path: Path) -> list[tuple[float, Image.Image]]:
    """Return sprite crops with the brightness of each toast sentence."""
    with Image.open(path) as source:
        image = source.convert("RGB")
    bands = _merge_wrapped_bands(_sentence_bands(image))
    found = []
    for index, band in enumerate(bands):
        next_top = bands[index + 1][1] if index + 1 < len(bands) else None
        crop = _crop_icon(image, *band, next_top=next_top)
        if crop is not None:
            found.append((_band_brightness(image, band), crop))
    return found


def crop_current_loot_icon(path: Path) -> Image.Image | None:
    """Return the sprite from the brightest current loot toast."""
    toasts = crop_loot_toasts(path)
    if not toasts:
        return None
    return max(toasts, key=lambda row: row[0])[1]


def _sentence_bands(image: Image.Image) -> list[tuple[int, int, int, int]]:
    found = _bands_from_mask(image, _white_text)
    if found:
        return found
    return _bands_from_mask(image, _faded_text)


def _white_text(pixel: tuple[int, int, int]) -> bool:
    return pixel[0] > 210 and pixel[1] > 210 and pixel[2] > 210


def _faded_text(pixel: tuple[int, int, int]) -> bool:
    red, green, blue = pixel
    return min(pixel) > 125 and max(pixel) - min(pixel) < 45 and red + green + blue > 380


def _bands_from_mask(image: Image.Image, match) -> list[tuple[int, int, int, int]]:
    width, height = image.size
    pixels = image.load()
    rows = []
    start_y = int(height * 0.35) if height < 900 else int(height * 0.55)
    start_x = int(width * 0.35) if width < 1800 else int(width * 0.45)
    for y in range(start_y, height - 4):
        xs = [x for x in range(start_x, width) if match(pixels[x, y])]
        if len(xs) >= 20:
            rows.append((y, xs))
    if not rows:
        return []
    groups = [[rows[0]]]
    for row in rows[1:]:
        if row[0] > groups[-1][-1][0] + 4:
            groups.append([row])
        else:
            groups[-1].append(row)
    found = []
    for band in groups:
        if band[-1][0] - band[0][0] < 16:
            continue
        upper = band[: max(1, len(band) // 3)]
        left = min(min(xs) for _y, xs in upper)
        sentence_rows = [(y, [x for x in xs if x >= left - 2]) for y, xs in band]
        sentence_rows = [(y, xs) for y, xs in sentence_rows if len(xs) >= 12]
        if not sentence_rows:
            continue
        top = sentence_rows[0][0]
        bottom = sentence_rows[-1][0]
        right = max(max(xs) for _y, xs in sentence_rows)
        if right - left < 120 or bottom - top < 16:
            continue
        found.append((left, top, right, bottom))
    return found


def _merge_wrapped_bands(bands: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """Join a loot sentence that wrapped onto a second line."""
    if not bands:
        return []
    merged = [list(bands[0])]
    for left, top, right, bottom in bands[1:]:
        previous = merged[-1]
        line_h = previous[3] - previous[1] + 1
        gap = top - previous[3]
        if gap <= max(28, int(line_h * 1.5)):
            previous[0] = min(previous[0], left)
            previous[2] = max(previous[2], right)
            previous[3] = bottom
        else:
            merged.append([left, top, right, bottom])
    return [tuple(band) for band in merged]


def _band_brightness(image: Image.Image, band: tuple[int, int, int, int]) -> float:
    left, top, right, bottom = band
    pixels = image.load()
    total = 0
    count = 0
    for y in range(top, bottom + 1):
        for x in range(left, right + 1):
            red, green, blue = pixels[x, y]
            if red > 210 and green > 210 and blue > 210:
                total += red + green + blue
                count += 1
    return total / count if count else 0.0


def _components(mask: list[list[bool]], width: int, height: int) -> list[list[tuple[int, int]]]:
    seen = set()
    found: list[list[tuple[int, int]]] = []
    for y in range(height):
        for x in range(width):
            if not mask[y][x] or (x, y) in seen:
                continue
            stack = [(x, y)]
            seen.add((x, y))
            component = []
            while stack:
                cx, cy = stack.pop()
                component.append((cx, cy))
                for nx, ny in (
                    (cx - 1, cy),
                    (cx + 1, cy),
                    (cx, cy - 1),
                    (cx, cy + 1),
                    (cx - 1, cy - 1),
                    (cx + 1, cy - 1),
                    (cx - 1, cy + 1),
                    (cx + 1, cy + 1),
                ):
                    if 0 <= nx < width and 0 <= ny < height and mask[ny][nx] and (nx, ny) not in seen:
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            found.append(component)
    return found


def _sprite_component(
    mask: list[list[bool]],
    width: int,
    height: int,
    search_top: int,
    band_top: int,
    band_bottom: int,
) -> list[tuple[int, int]]:
    """Pick the item sprite, skipping toast border lines and faded leftovers."""
    best: list[tuple[int, int]] = []
    best_score = 0
    for component in _components(mask, width, height):
        if len(component) < 40:
            continue
        xs = [point[0] for point in component]
        ys = [point[1] for point in component]
        box_w = max(xs) - min(xs) + 1
        box_h = max(ys) - min(ys) + 1
        if box_w < 12 or box_h < 16:
            continue
        if box_h < 28 and box_w > box_h * 3.2:
            continue
        top = search_top + min(ys)
        bottom = search_top + max(ys)
        overlap = min(bottom, band_bottom + 8) - max(top, band_top - 8)
        score = len(component) + max(0, overlap) * 12
        if score > best_score:
            best = component
            best_score = score
    return best


def _grow_sprite(
    mask: list[list[bool]],
    width: int,
    height: int,
    component: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Attach nearby sprite pieces such as a stem or root."""
    if not component:
        return component
    owned = set(component)
    changed = True
    while changed:
        changed = False
        for x, y in list(owned):
            for ny in range(max(0, y - 3), min(height, y + 4)):
                for nx in range(max(0, x - 3), min(width, x + 4)):
                    if mask[ny][nx] and (nx, ny) not in owned:
                        owned.add((nx, ny))
                        changed = True
    return list(owned)


def _drop_quantity_badge(
    image: Image.Image,
    component: list[tuple[int, int]],
    toast_left: int,
    toast_top: int,
) -> list[tuple[int, int]]:
    """Remove the white xN badge under a stacked item sprite."""
    if not component:
        return component
    pixels = image.load()
    colored = []
    for x, y in component:
        red, green, blue = pixels[toast_left + x, toast_top + y]
        if min(red, green, blue) <= 200:
            colored.append((x, y))
    if len(colored) < 40:
        return component
    right = max(x for x, _y in colored)
    kept = []
    for x, y in component:
        red, green, blue = pixels[toast_left + x, toast_top + y]
        if min(red, green, blue) > 200 and x > right + 2:
            continue
        kept.append((x, y))
    return kept if len(kept) >= 40 else component


def _dark_toast(pixel: tuple[int, int, int]) -> bool:
    return pixel[0] + pixel[1] + pixel[2] < 100


def _toast_box(
    image: Image.Image,
    left: int,
    top: int,
    bottom: int,
    next_top: int | None,
) -> tuple[int, int, int, int] | None:
    """Find the dark loot panel around one sentence."""
    pixels = image.load()
    mid = (top + bottom) // 2
    seed = None
    for x in range(left - 6, max(0, left - 90), -1):
        if _dark_toast(pixels[x, mid]):
            seed = (x, mid)
            break
    if seed is None:
        return None
    stack = [seed]
    seen = {seed}
    limit_bottom = image.size[1] - 1 if next_top is None else min(image.size[1] - 1, next_top - 4)
    while stack:
        x, y = stack.pop()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if not (0 <= nx < image.size[0] and 0 <= ny < image.size[1]) or (nx, ny) in seen:
                continue
            if ny < top - 48 or ny > min(limit_bottom, bottom + 88) or nx > left - 2 or nx < left - 340:
                continue
            if not _dark_toast(pixels[nx, ny]):
                continue
            seen.add((nx, ny))
            stack.append((nx, ny))
    if len(seen) < 80:
        return None
    xs = [point[0] for point in seen]
    ys = [point[1] for point in seen]
    return min(xs) + 3, min(ys) + 2, left - 6, max(ys) - 2


def _crop_icon(
    image: Image.Image,
    left: int,
    top: int,
    right: int,
    bottom: int,
    next_top: int | None = None,
) -> Image.Image | None:
    del right
    pixels = image.load()
    toast = _toast_box(image, left, top, bottom, next_top)
    if toast is None:
        return None
    toast_left, toast_top, search_right, toast_bottom = toast
    if search_right - toast_left < 16 or toast_bottom - toast_top < 16:
        return None
    samples = []
    for y in range(toast_top, toast_bottom + 1, 2):
        for x in range(toast_left, search_right, 2):
            pixel = pixels[x, y]
            if _dark_toast(pixel):
                samples.append(sum(pixel))
    if not samples:
        return None
    samples.sort()
    background = samples[len(samples) // 2]
    width = search_right - toast_left
    height = toast_bottom - toast_top + 1
    mask = []
    for y in range(toast_top, toast_bottom + 1):
        row = []
        for x in range(toast_left, search_right):
            row.append(sum(pixels[x, y]) >= background + 55)
        mask.append(row)
    component = _sprite_component(mask, width, height, toast_top, top, bottom)
    component = _grow_sprite(mask, width, height, component)
    component = _drop_quantity_badge(image, component, toast_left, toast_top)
    if len(component) < 40:
        return None
    xs = [point[0] for point in component]
    ys = [point[1] for point in component]
    box_w = max(xs) - min(xs) + 1
    box_h = max(ys) - min(ys) + 1
    if box_w > 120 or box_h > 120:
        return None
    pad = 2
    crop_left = max(0, toast_left + min(xs) - pad)
    crop_top = max(0, toast_top + min(ys) - pad)
    crop_right = min(image.size[0], toast_left + max(xs) + pad + 1)
    crop_bottom = min(image.size[1], toast_top + max(ys) + pad + 1)
    crop = Image.new("RGB", (crop_right - crop_left, crop_bottom - crop_top), (24, 24, 24))
    wanted = {(toast_left + x, toast_top + y) for x, y in component}
    source = image.load()
    dest = crop.load()
    for y in range(crop_top, crop_bottom):
        for x in range(crop_left, crop_right):
            if (x, y) in wanted:
                dest[x - crop_left, y - crop_top] = source[x, y]
    if crop.size[0] < 12 or crop.size[1] < 12:
        return None
    return crop


def _on_toast(crop: Image.Image) -> bool:
    """Reject a crop that spilled onto terrain or the hotbar."""
    pixels = crop.load()
    width, height = crop.size
    bright = 0
    edge = 0
    for x in range(width):
        for y in (0, height - 1):
            edge += 1
            red, green, blue = pixels[x, y]
            if red + green + blue > 220:
                bright += 1
    for y in range(height):
        for x in (0, width - 1):
            edge += 1
            red, green, blue = pixels[x, y]
            if red + green + blue > 220:
                bright += 1
    return edge == 0 or bright / edge < 0.28


def _trim_quantity(crop: Image.Image, background: int) -> Image.Image:
    """Drop the white xN badge under a stacked item sprite."""
    pixels = crop.load()
    width, height = crop.size
    white_rows = []
    for y in range(height):
        white = 0
        for x in range(width):
            red, green, blue = pixels[x, y]
            if min(red, green, blue) > 200:
                white += 1
        if white >= 4:
            white_rows.append(y)
    if not white_rows:
        return crop
    first_white = white_rows[0]
    if white_rows[-1] < height - 3 or first_white < height * 0.4:
        return crop
    if first_white < 8:
        return crop
    return crop.crop((0, 0, width, first_white))


def _trim_empty_edges(crop: Image.Image, background: int) -> Image.Image:
    pixels = crop.load()
    width, height = crop.size

    def row_body(y: int) -> int:
        count = 0
        for x in range(width):
            red, green, blue = pixels[x, y]
            if red + green + blue >= background + 40:
                count += 1
        return count

    def col_body(x: int, bottom: int) -> int:
        count = 0
        for y in range(bottom):
            red, green, blue = pixels[x, y]
            if red + green + blue >= background + 40:
                count += 1
        return count

    top = 0
    bottom = height
    left = 0
    right = width
    while top < bottom - 8 and row_body(top) < 3:
        top += 1
    while bottom > top + 8 and row_body(bottom - 1) < 3:
        bottom -= 1
    while left < right - 8 and col_body(left, bottom) < 3:
        left += 1
    while right > left + 8 and col_body(right - 1, bottom) < 3:
        right -= 1
    pad = 2
    box = (
        max(0, left - pad),
        max(0, top - pad),
        min(width, right + pad),
        min(height, bottom + pad),
    )
    if box[2] - box[0] < 12 or box[3] - box[1] < 12:
        return crop
    return crop.crop(box)
