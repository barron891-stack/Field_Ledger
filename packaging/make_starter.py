"""Write an empty starter pack. Catalog data is imported from the wiki or recorded from play."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "packaging" / "starter"
THUMB_OUT = OUT_DIR / "item_thumbs"
SKILL_THUMB_OUT = OUT_DIR / "skill_thumbs"


def _drop_sprite_folders() -> None:
    for folder in (THUMB_OUT, SKILL_THUMB_OUT):
        if folder.exists():
            shutil.rmtree(folder)


def build_starter() -> Path:
    _drop_sprite_folders()
    payload = {
        "note": (
            "The installer does not ship Pokémon, item, skill, or move catalogs. "
            "Import those from the Fandom wiki, or record them from play."
        ),
        "pokemon": [],
        "items": [],
        "skills": [],
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "starter.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote an empty starter pack to {out_path}")
    return out_path


if __name__ == "__main__":
    build_starter()
