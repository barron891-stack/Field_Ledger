"""Full shop catalogs used by map clerks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from grabber.paths import frozen, source_root

_CACHE: dict[str, list[dict]] | None = None


def shop_inventory_path() -> Path:
    """Bundled full shop lists that ship with the app."""
    if frozen():
        bundle = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        packed = bundle / "grabber" / "shop_inventories.json"
        if packed.is_file():
            return packed
        beside = Path(sys.executable).resolve().parent / "grabber" / "shop_inventories.json"
        if beside.is_file():
            return beside
    return source_root() / "grabber" / "shop_inventories.json"


def shop_catalogs() -> dict[str, list[dict]]:
    """Return every bundled shop catalog, keyed by store name."""
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    path = shop_inventory_path()
    loaded: dict[str, list[dict]] = {}
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        if isinstance(raw, dict):
            for store, rows in raw.items():
                name = " ".join(str(store or "").split())
                if not name or not isinstance(rows, list):
                    continue
                cleaned = []
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    item = " ".join(str(row.get("item") or "").split())
                    if not item:
                        continue
                    cost = row.get("cost")
                    cleaned.append({
                        "item": item,
                        "category": str(row.get("category") or "").strip(),
                        "cost": int(cost) if isinstance(cost, int) else None,
                        "service": bool(row.get("service")),
                    })
                loaded[name] = cleaned
    _CACHE = loaded
    return loaded


def is_shop_catalog_item(name: str) -> bool:
    """True when a bundled shop catalog sells this item."""
    key = " ".join((name or "").split()).casefold()
    if not key:
        return False
    for rows in shop_catalogs().values():
        for row in rows:
            if not row.get("service") and str(row.get("item") or "").casefold() == key:
                return True
    return False


def catalog_for_store(store: str) -> list[dict]:
    """Full catalog rows for one store name."""
    wanted = " ".join((store or "").split()).casefold()
    if not wanted:
        return []
    for name, rows in shop_catalogs().items():
        if name.casefold() == wanted:
            return list(rows)
    return []
