"""Build the static PF Map site in docs/ from the shipped map and local catalog."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DOCS = ROOT / "docs"
WEB = ROOT / "web"
MAX_FILES = 20000
MAX_BYTES = 25 * 1024 * 1024
STATS = (("hp", "HP"), ("attack", "Attack"), ("defense", "Defense"),
         ("spatk", "Sp. Atk"), ("spdef", "Sp. Def"), ("speed", "Speed"))


def copy_tree(src: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)


def load_map_data() -> dict:
    raw = (WEB / "map" / "data.js").read_text(encoding="utf-8")
    return json.loads(raw.split("=", 1)[1].rstrip().rstrip(";"))


def shop_payload() -> dict:
    from grabber.shop_stock import shop_catalogs

    payload = {}
    for store, rows in shop_catalogs().items():
        items, services = [], []
        for row in rows:
            if row.get("service"):
                services.append({"offer": row["item"], "cost": row.get("cost"), "note": ""})
            else:
                items.append({"item": row["item"], "cost": row.get("cost")})
        payload[store] = {"store": store, "items": items, "services": services}
    return payload


def areas_from_map(data: dict) -> dict[str, list[str]]:
    areas: dict[str, list[str]] = defaultdict(list)
    for place, mons in (data.get("spawns") or {}).items():
        for name in mons:
            if place not in areas[name]:
                areas[name].append(place)
    group_places = {}
    for mmap in (data.get("maps") or {}).values():
        for zone in mmap.get("zones") or []:
            group = str(zone.get("g") or "")
            place = str(zone.get("p") or "")
            if group and place:
                group_places[group] = place
    for group, mons in (data.get("groups") or {}).items():
        place = group_places.get(group)
        if not place:
            continue
        for name in mons:
            if place not in areas[name]:
                areas[name].append(place)
    return {name: sorted(places) for name, places in sorted(areas.items())}


def _int(value, default=0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def export_training(data: dict) -> dict | None:
    db = ROOT / "data" / "grabber.sqlite"
    if not db.is_file():
        existing = DOCS / "data" / "training.json"
        return json.loads(existing.read_text(encoding="utf-8")) if existing.is_file() else None

    from grabber.training import species_index, mon_key

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    index = species_index(conn)
    moves = {}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='move_info'").fetchone():
        for row in conn.execute("SELECT * FROM move_info"):
            moves[mon_key(row["name"])] = row
    dex = {}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pokedex_info'").fetchone():
        for row in conn.execute("SELECT * FROM pokedex_info"):
            dex[mon_key(row["species"])] = row

    species = []
    for key, info in sorted(index.items(), key=lambda item: (item[1].get("dex") or 9999, item[1]["name"])):
        if not info.get("dex") or info["dex"] > 649:
            continue
        record = dex.get(key) or dex.get(mon_key(info["name"]))
        learnset = []
        evolutions = []
        category = ""
        abilities = []
        hidden = ""
        if record is not None:
            category = record["category"] or ""
            abilities = [a for a in (record["ability"], record["ability2"]) if a]
            hidden = record["hidden_ability"] or ""
            try:
                packed_moves = json.loads(record["moves_json"] or "{}")
            except json.JSONDecodeError:
                packed_moves = {}
            for entry in (packed_moves.get("level_up") or []) if isinstance(packed_moves, dict) else []:
                if not isinstance(entry, dict) or not entry.get("move"):
                    continue
                known = moves.get(mon_key(entry["move"]))
                learnset.append({
                    "level": _int(entry.get("level")),
                    "label": str(entry.get("level") or ""),
                    "name": entry["move"],
                    "type": known["type"] if known else "",
                    "category": known["category"] if known else "",
                    "power": (known["power"] if known and known["power"] not in (None, "") else _int(entry.get("power"))) or 0,
                })
            learnset.sort(key=lambda m: m["level"])
            try:
                evo_rows = json.loads(record["evolution_json"] or "[]")
            except json.JSONDecodeError:
                evo_rows = []
            for evo in evo_rows if isinstance(evo_rows, list) else []:
                if not isinstance(evo, dict) or mon_key(evo.get("from")) != key:
                    continue
                hit = re.search(r"level\s*(\d+)", str(evo.get("condition") or ""), re.I)
                evolutions.append({
                    "to": str(evo.get("to") or ""),
                    "condition": str(evo.get("condition") or ""),
                    "level": int(hit.group(1)) if hit else 0,
                })
        species.append({
            "name": info["name"],
            "dex": info["dex"],
            "types": info["types"],
            "category": category,
            "curve": info["curve"],
            "curve_label": info["curve_label"],
            "base": info["base"],
            "stats": [{"label": label, "value": info["stats"][field]} for field, label in STATS],
            "abilities": abilities,
            "hidden_ability": hidden,
            "evolutions": evolutions,
            "learnset": learnset,
        })
    conn.close()
    blob = json.dumps({"species": species, "areas": areas_from_map(data)}, ensure_ascii=False, separators=(",", ":"))
    version = hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]
    return {"version": version, "species": species, "areas": areas_from_map(data)}


def patch_map_js(text: str) -> str:
    text = text.replace(
        '          <button type="button" id="map-add-note">Add note</button>\n',
        "",
    )
    text = text.replace(
        '          <button type="button" id="map-trace" hidden>Trace area</button>\n',
        "",
    )
    text = text.replace(', note: ["Notes", "#f6c453", "✎"]', "")
    text = text.replace(
        "Add note places a marker with your own note. See objects shows blockage, tree, and ore images. Double-click an entrance to go inside.",
        "See objects shows blockage, tree, and ore images. Double-click an entrance to go inside.",
    )
    old_stock = '''    if (!window.GrabberApi) { paint("<p>No inventory saved for this shop yet.</p>"); return; }
    GrabberApi.call("list_shop_inventory", { store }).then((data) => {
      const byPrice = (a, b) => ((a.cost == null || a.cost === "") ? Infinity : Number(a.cost)) - ((b.cost == null || b.cost === "") ? Infinity : Number(b.cost)) || String(a.item || a.offer || "").localeCompare(String(b.item || b.offer || ""));
      const items = (data.items || []).slice().sort(byPrice), services = (data.services || []).slice().sort(byPrice);
      if (!items.length && !services.length) { paint(`<h3>${esc(store)}</h3><p>No inventory saved for this shop yet.</p>`); return; }
      let h = `<h3>${esc(data.store || store)}</h3><div class="map-stock">`;
      for (const row of services) h += `<div class="map-stock-row"><span>${esc(row.offer)}</span><span>${esc(yen(row.cost))}</span></div>${row.note ? `<p class="map-stock-note">${esc(row.note)}</p>` : ""}`;
      for (const row of items) h += `<div class="map-stock-row"><span>${esc(row.item)}</span><span>${esc(yen(row.cost))}</span></div>`;
      paint(h + "</div>");
    }).catch(() => paint("<p>Inventory could not be loaded.</p>"));'''
    new_stock = '''    const data = (window.FL_SHOPS || {})[store];
    if (!data) { paint("<p>No inventory saved for this shop yet.</p>"); return; }
    const byPrice = (a, b) => ((a.cost == null || a.cost === "") ? Infinity : Number(a.cost)) - ((b.cost == null || b.cost === "") ? Infinity : Number(b.cost)) || String(a.item || a.offer || "").localeCompare(String(b.item || b.offer || ""));
    const items = (data.items || []).slice().sort(byPrice), services = (data.services || []).slice().sort(byPrice);
    if (!items.length && !services.length) { paint(`<h3>${esc(store)}</h3><p>No inventory saved for this shop yet.</p>`); return; }
    let h = `<h3>${esc(data.store || store)}</h3><div class="map-stock">`;
    for (const row of services) h += `<div class="map-stock-row"><span>${esc(row.offer)}</span><span>${esc(yen(row.cost))}</span></div>${row.note ? `<p class="map-stock-note">${esc(row.note)}</p>` : ""}`;
    for (const row of items) h += `<div class="map-stock-row"><span>${esc(row.item)}</span><span>${esc(yen(row.cost))}</span></div>`;
    paint(h + "</div>");'''
    if old_stock not in text:
        raise SystemExit("Could not patch shop inventory loading in map.js")
    text = text.replace(old_stock, new_stock)
    text = text.replace('$("map-add-note").onclick', '($("map-add-note") || {}).onclick')
    text = text.replace('$("map-trace").onclick', '($("map-trace") || {}).onclick')
    if "list_shop_inventory" in text or "GrabberApi.call(\"list_shop_inventory\"" in text:
        raise SystemExit("Public map.js still loads shops from the local API")
    return text


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def stamp_assets() -> None:
    digest = hashlib.sha256()
    stamped = (
        sorted((DOCS / "css").glob("*"))
        + sorted((DOCS / "js").glob("*"))
        + [DOCS / "map" / "data.js", DOCS / "map" / "edits.js", DOCS / "map" / "outline.js", DOCS / "map" / "pins.js", DOCS / "data" / "shops.js"]
    )
    for path in stamped:
        if path.is_file():
            digest.update(path.read_bytes())
    version = digest.hexdigest()[:10]
    for page in DOCS.glob("*.html"):
        html = page.read_text(encoding="utf-8")
        html = re.sub(r'((?:href|src)="(?:css|js|map|data)/[^"?]+)\?v=[0-9a-f]+"', r'\1"', html)
        html = re.sub(r'(href|src)="((?:css|js|map|data)/[^"?]+)"', rf'\1="\2?v={version}"', html)
        page.write_text(html, encoding="utf-8")
    write_text(DOCS / "data" / "manifest.json", json.dumps({"version": version}, separators=(",", ":")))


def validate() -> None:
    files = [path for path in DOCS.rglob("*") if path.is_file()]
    if len(files) > MAX_FILES:
        raise SystemExit(f"docs/ has {len(files)} files; Cloudflare Pages allows {MAX_FILES}")
    too_big = [path for path in files if path.stat().st_size > MAX_BYTES]
    if too_big:
        raise SystemExit("File over 25 MiB: " + ", ".join(str(path.relative_to(DOCS)) for path in too_big))
    required = [
        DOCS / "index.html", DOCS / "map.html", DOCS / "training.html", DOCS / "ledger.html", DOCS / "wiki.html", DOCS / "contact.html",
        DOCS / "map" / "data.js", DOCS / "map" / "overworld.png", DOCS / "data" / "training.json",
        DOCS / "data" / "shops.js", DOCS / "js" / "map.js", DOCS / "_headers",
    ]
    missing = [str(path.relative_to(DOCS)) for path in required if not path.is_file()]
    if missing:
        raise SystemExit("Missing site files: " + ", ".join(missing))
    public_map = (DOCS / "js" / "map.js").read_text(encoding="utf-8")
    if 'id="map-add-note"' in public_map or 'id="map-add-pin"' in public_map or ">Trace area</button>" in public_map:
        raise SystemExit("Public map still includes editor tools")
    if 'id="map-see-objects"' not in public_map:
        raise SystemExit("Public map is missing See objects")
    if 'note: ["Notes"' in public_map:
        raise SystemExit("Public map still includes the Notes filter")
    if "list_shop_inventory" in public_map:
        raise SystemExit("Public map still loads shops from the local API")
    catalog = json.loads((DOCS / "data" / "training.json").read_text(encoding="utf-8"))
    if len(catalog.get("species") or []) < 100:
        raise SystemExit("Training catalog is too small")
    print(f"Validated {len(files)} files in docs/")


def main() -> None:
    data = load_map_data()
    copy_tree(WEB / "map", DOCS / "map")
    (DOCS / "css").mkdir(parents=True, exist_ok=True)
    (DOCS / "js").mkdir(parents=True, exist_ok=True)
    (DOCS / "data").mkdir(parents=True, exist_ok=True)
    for name in ("app.css", "map.css", "training.css"):
        shutil.copy2(WEB / "css" / name, DOCS / "css" / name)
    shutil.copy2(WEB / "logo.png", DOCS / "logo.png")
    from grabber.map_pins import catalog

    write_text(DOCS / "map" / "pins.js", "window.FL_PIN_KINDS=" + json.dumps(catalog(), ensure_ascii=False, separators=(",", ":")) + ";\n")
    write_text(DOCS / "js" / "map.js", patch_map_js((WEB / "js" / "map.js").read_text(encoding="utf-8")))
    shops = shop_payload()
    write_text(DOCS / "data" / "shops.js", "window.FL_SHOPS=" + json.dumps(shops, ensure_ascii=False, separators=(",", ":")) + ";\n")
    catalog = export_training(data)
    if not catalog:
        raise SystemExit("Training catalog could not be exported. Run this on a machine with the local Pokédex database.")
    write_text(DOCS / "data" / "training.json", json.dumps(catalog, ensure_ascii=False, separators=(",", ":")))
    stamp_assets()
    validate()


if __name__ == "__main__":
    main()
