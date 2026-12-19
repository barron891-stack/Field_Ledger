"""Write a simple grabber icon for the Windows app and installer."""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
dest = ROOT / "grabber.ico"
sizes = [16, 24, 32, 48, 64, 128, 256]
images = []
for size in sizes:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = max(1, size // 16)
    draw.ellipse((margin, margin, size - margin - 1, size - margin - 1), fill=(196, 48, 48, 255))
    band = size // 2
    thickness = max(1, size // 12)
    draw.rectangle((margin, band - thickness // 2, size - margin - 1, band + thickness // 2), fill=(32, 32, 32, 255))
    draw.pieslice((margin, margin, size - margin - 1, size - margin - 1), 0, 180, fill=(236, 236, 236, 255))
    draw.rectangle((margin, band - thickness // 2, size - margin - 1, band + thickness // 2), fill=(32, 32, 32, 255))
    button = max(2, size // 6)
    draw.ellipse(
        (size // 2 - button, size // 2 - button, size // 2 + button, size // 2 + button),
        fill=(236, 236, 236, 255),
        outline=(32, 32, 32, 255),
        width=max(1, size // 32),
    )
    images.append(image)
images[0].save(dest, format="ICO", sizes=[(size, size) for size in sizes], append_images=images[1:])
print(dest)
