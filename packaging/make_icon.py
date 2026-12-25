"""Crop the journal logo and write the Windows app and installer icon."""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
SOURCE = ROOT / "logo-source.png"
LOGO = ROOT / "logo.png"
WEB_LOGO = PROJECT / "web" / "logo.png"
DEST = ROOT / "grabber.ico"
SIZES = [16, 24, 32, 48, 64, 128, 256]
NAVY = (20, 23, 43, 255)


def _ink_box(image: Image.Image) -> tuple[int, int, int, int]:
    pixels = image.load()
    width, height = image.size
    min_x, min_y, max_x, max_y = width, height, 0, 0
    found = False
    for y in range(height):
        for x in range(width):
            r, g, b, a = pixels[x, y]
            if a < 16:
                continue
            if g >= 70 or r >= 90:
                found = True
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x)
                max_y = max(max_y, y)
    if not found:
        return (0, 0, width - 1, height - 1)
    return (min_x, min_y, max_x, max_y)


def cropped_logo(source: Path) -> Image.Image:
    image = Image.open(source).convert("RGBA")
    min_x, min_y, max_x, max_y = _ink_box(image)
    pad = max(24, (max_x - min_x) // 16)
    left = max(0, min_x - pad)
    top = max(0, min_y - pad)
    right = min(image.width, max_x + pad + 1)
    bottom = min(image.height, max_y + pad + 1)
    crop = image.crop((left, top, right, bottom))
    side = max(crop.size)
    canvas = Image.new("RGBA", (side, side), NAVY)
    canvas.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2), crop)
    return canvas


def build_icon() -> Path:
    if not SOURCE.is_file():
        raise SystemExit(f"Missing logo source at {SOURCE}")
    logo = cropped_logo(SOURCE)
    logo.save(LOGO)
    WEB_LOGO.parent.mkdir(parents=True, exist_ok=True)
    logo.save(WEB_LOGO)
    frames = [logo.resize((size, size), Image.Resampling.LANCZOS) for size in SIZES]
    frames[-1].save(DEST, format="ICO", sizes=[(size, size) for size in SIZES], append_images=frames[:-1])
    print(DEST)
    return DEST


if __name__ == "__main__":
    build_icon()
