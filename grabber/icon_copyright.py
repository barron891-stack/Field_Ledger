"""Tag item icons whose names match main-series Pokémon items."""

from __future__ import annotations

import json
import re
import shutil
import unicodedata
from pathlib import Path

from grabber.items import quality_base_item, thumbnail_dest
from grabber.paths import data_dir
from grabber.wiki_publish import copyright_matches_path

QUALITY = re.compile(r"\s+\S+\s+quality$", re.I)
TEMP_REFS = Path.home() / "AppData" / "Local" / "Temp" / "pokeapi-sprites" / "sprites" / "items"
REF_FOLDERS = ("", "gen3", "gen5", "gen8", "gen9", "berries", "dream-world", "underground")
KEPT_LICENSES = {"cc0", "cc-by-sa", "wikimedia", "fairuse"}

# PokeForce names for items that exist in the main series under another name.
ALIAS_REFS = {
    "Aqua Plate": "splash-plate",
    "Bird Fossil": "fossilized-bird",
    "Brown Apricorn": "red-apricorn",
    "Dino Fossil": "fossilized-dino",
    "Drake Fossil": "fossilized-drake",
    "Ember Plate": "flame-plate",
    "Fish Fossil": "fossilized-fish",
    "Frost Plate": "icicle-plate",
    "Gold Apricorn": "yellow-apricorn",
    "Golden Nanab": "golden-nanab-berry",
    "Golden Pinap": "golden-pinap-berry",
    "Golden Razz": "golden-razz-berry",
    "Leaf Plate": "meadow-plate",
    "Master Apricorn": "black-apricorn",
    "N Lunarizer": "n-lunarizer--merge",
    "N Solarizer": "n-solarizer--merge",
    "Orange Apricorn": "yellow-apricorn",
    "Power Plate": "zap-plate",
    "Purple Apricorn": "pink-apricorn",
    "Rotom Bike 1": "rotom-bike",
    "Rotom Bike 2": "rotom-bike--water-mode",
    "Rotom Bike 3": "rotom-bike--sparkling-white",
    "Rotom Bike 4": "rotom-bike--glistening-black",
    "Silver Apricorn": "white-apricorn",
    "Silver Nanab": "silver-nanab-berry",
    "Silver Pinap": "silver-pinap-berry",
    "Silver Razz": "silver-razz-berry",
    "Spent Great Ball": "great-ball",
    "Spent Poke Ball": "poke-ball",
    "Spent Ultra Ball": "ultra-ball",
    "Spirit Plate": "spooky-plate",
    "Swarm Plate": "insect-plate",
    "Used Potion": "potion",
    "Watering Can (Lotad)": "sprinklotad",
    "Watering Can (Psyduck)": "sprayduck",
    "Watering Can (Squirtle)": "squirt-bottle",
    "Lapapa Berry": "iapapa-berry",
}

NAME_ALIASES = {
    "poke ball": "poke-ball",
    "pokeball": "poke-ball",
    "x sp atk": "x-sp-atk",
    "x sp def": "x-sp-def",
    "up grade": "up-grade",
    "up-grade": "up-grade",
}


def main_series_sprite_dir() -> Path:
    packed = data_dir() / "main-series-item-sprites"
    if packed.is_dir() and any(packed.rglob("*.png")):
        return packed
    return TEMP_REFS


def ensure_main_series_sprites() -> Path:
    """Keep a local copy of the main-series item sprites used for copyright checks."""
    dest = data_dir() / "main-series-item-sprites"
    if dest.is_dir() and any(dest.rglob("*.png")):
        return dest
    if TEMP_REFS.is_dir() and any(TEMP_REFS.rglob("*.png")):
        shutil.copytree(TEMP_REFS, dest, dirs_exist_ok=True)
        return dest
    return dest


def fold_name(name: str) -> str:
    text = unicodedata.normalize("NFKD", name or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def name_key(name: str) -> str:
    text = fold_name(name or "").casefold()
    text = QUALITY.sub("", text).strip()
    text = text.replace("'", "").replace("’", "").replace(".", "")
    return re.sub(r"[^a-z0-9]+", "", text)


def kebab(name: str) -> str:
    text = QUALITY.sub("", fold_name(name)).strip()
    folded = re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()
    if folded in NAME_ALIASES:
        return NAME_ALIASES[folded]
    text = text.replace("'", "").replace(".", "").replace("’", "")
    text = text.replace("(", "").replace(")", "")
    text = text.replace(" ", "-").replace("_", "-")
    return text.lower()


def base_name(item: str) -> str:
    return quality_base_item(item)


ALIAS_KEYS = {name_key(name): stem for name, stem in ALIAS_REFS.items()}


def tag_item_icons(conn, db_path: Path | None = None) -> dict:
    """Tag icons whose item names appear in the main-series item list."""
    refs = ensure_main_series_sprites()
    index = sprite_index(refs)
    db = Path(db_path) if db_path else data_dir() / "grabber.sqlite"
    thumbs = data_dir() / "item_thumbs"
    rows = conn.execute("SELECT item, thumbnail FROM item_info").fetchall()

    matches = []
    checked = 0
    same_name = 0
    for row in rows:
        item = row["item"]
        path = _thumb_path(item, row["thumbnail"], db, thumbs)
        if path is not None and path.is_file():
            checked += 1
        reason = match_reason(item, index)
        if find_refs(kebab(base_name(item)), refs, index):
            same_name += 1
        if not reason:
            _clear_auto_copyright(conn, item)
            continue
        matches.append({
            "item": item,
            "file": path.name if path is not None and path.is_file() else "",
            "match": reason,
        })
        _save_copyright(conn, item)

    matches.sort(key=lambda row: row["item"].casefold())
    copyright_matches_path().write_text(json.dumps(matches, indent=2), encoding="utf-8")
    conn.commit()
    return {
        "checked": checked,
        "same_name": same_name,
        "copyright": len(matches),
        "matches_path": str(copyright_matches_path()),
    }


def match_reason(item: str, index: dict[str, str]) -> str:
    base = base_name(item)
    found = lookup_ref(base, index)
    if found:
        if item != base:
            return f"{found} (quality variant of {base})"
        return found
    alias = ALIAS_KEYS.get(name_key(base))
    if alias:
        found = index.get(alias) or index.get(name_key(alias.replace("--", " ")))
        if found:
            if item != base:
                return f"{found} (quality variant of {base})"
            return found
    return ""


def sprite_index(refs: Path) -> dict[str, str]:
    index: dict[str, str] = {}
    if not refs.is_dir():
        return index
    folders = [refs / folder if folder else refs for folder in REF_FOLDERS]
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.png")):
            rel = str(path.relative_to(refs)).replace("\\", "/")
            stem = path.stem
            index.setdefault(stem, rel)
            index.setdefault(name_key(stem.replace("--", " ")), rel)
            index.setdefault(name_key(stem.replace("--", " ").replace("-", " ")), rel)
    return index


def lookup_ref(item: str, index: dict[str, str]) -> str:
    stem = kebab(item)
    if stem in index:
        return index[stem]
    dashed = stem.replace("(", "").replace(")", "")
    if dashed in index:
        return index[dashed]
    keyed = name_key(item)
    return index.get(keyed, "")


def find_refs(stem: str, refs: Path, index: dict[str, str] | None = None) -> list[Path]:
    found = []
    if not stem or not refs.is_dir():
        return found
    for folder in REF_FOLDERS:
        path = (refs / folder / f"{stem}.png") if folder else (refs / f"{stem}.png")
        if path.is_file():
            found.append(path)
    if found:
        return found
    if index:
        rel = index.get(stem) or index.get(name_key(stem.replace("-", " ")))
        if rel:
            path = refs / rel
            if path.is_file():
                return [path]
    return found


def _thumb_path(item: str, thumbnail: str, db_path: Path, thumbs: Path) -> Path | None:
    if thumbnail:
        path = Path(thumbnail)
        if path.is_file():
            return path
    dest = thumbnail_dest(db_path, item)
    if dest.is_file():
        return dest
    fallback = thumbs / f"{item}.png"
    return fallback if fallback.is_file() else None


def _license_row(conn, item: str):
    return conn.execute(
        "SELECT item, media_license FROM item_info WHERE item = ?",
        (item,),
    ).fetchone()


def _save_copyright(conn, item: str) -> None:
    row = _license_row(conn, item)
    if row is None:
        return
    saved = (row["media_license"] or "").strip().casefold()
    if saved in KEPT_LICENSES or saved == "copyright":
        return
    conn.execute(
        "UPDATE item_info SET media_license = ? WHERE item = ?",
        ("copyright", item),
    )


def _clear_auto_copyright(conn, item: str) -> None:
    row = _license_row(conn, item)
    if row is None:
        return
    if (row["media_license"] or "").strip().casefold() != "copyright":
        return
    conn.execute(
        "UPDATE item_info SET media_license = ? WHERE item = ?",
        ("", item),
    )
