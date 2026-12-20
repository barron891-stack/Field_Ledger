"""Build wiki stub text for items, shops, locations, and Pokémon drafts."""

from __future__ import annotations

import re
from pathlib import Path

TYPE_RULES = (
    ("Ball", "Catching", "Catching Items"),
    ("Mail", "Mail", "Mail"),
    ("Vehicle", "Vehicle", "Vehicles"),
    ("Evolution", "Evolution", "Evolution Items"),
    ("Battle", "Battle", "Battle Items"),
    ("Healing", "Medicine", "Medicine"),
    ("Food", "Food", "Food"),
    ("Cooking", "Food", "Food"),
    ("Seed", "Farming", "Farming"),
    ("Berry", "Farming", "Farming"),
    ("Apricorn", "Farming", "Farming"),
    ("Farming", "Farming", "Farming"),
    ("Tool", "Utility", "Utility Items"),
    ("Equipment", "Utility", "Utility Items"),
    ("Fishing", "Utility", "Utility Items"),
    ("Mining", "Material", "Materials"),
    ("Forge", "Material", "Materials"),
    ("Smithing", "Material", "Materials"),
    ("Crafting", "Material", "Materials"),
    ("Loot", "Treasure", "Treasures"),
    ("Archaeology", "Treasure", "Treasures"),
)

INFOBOX = re.compile(r"\{\{Infobox Item\n(.*?)\n\}\}", re.S)
SHOP_LINE = re.compile(
    r"^\*\s*Sold at \[\[([^\]|]+)(?:\|[^\]]+)?\]\](?: for ([0-9,]+))?\.\s*$",
    re.IGNORECASE,
)
PLACEHOLDER_DESC = "The in-game description for this item has not been recorded yet."
MANAGED_HEADINGS = {"Shops", "Locations"}
SECTION_END = ("== Shops ==", "== Locations ==", "{{stub}}", "[[Category:")


def tags_of(category: str) -> list[str]:
    parts = re.split(r"[,+]", category or "")
    return [part.strip() for part in parts if part.strip()]


def classify(category: str) -> tuple[str, str]:
    tags = set(tags_of(category))
    for needle, item_type, wiki_category in TYPE_RULES:
        if needle in tags:
            return item_type, wiki_category
    return "", ""


def file_name(item: str) -> str:
    safe = item.replace("/", "-").replace("\\", "-").replace(":", " -")
    return f"{safe}.png"


def loot_phrase(method: str, species: str = "", place: str = "") -> str:
    """Readable wiki phrase for stolen or dropped battle loot."""
    kind = (method or "").strip().casefold()
    if kind == "stolen" and species:
        text = f"Stolen from [[{species}]]"
    elif kind == "dropped" and species:
        text = f"Dropped by [[{species}]]"
    elif species:
        text = f"Battle loot from [[{species}]]"
    elif kind == "stolen":
        text = "Stolen in battle"
    elif kind == "dropped":
        text = "Dropped in battle"
    else:
        text = "Battle loot"
    if place:
        text += f" at [[{place}]]"
    return text


def location_lines(places: list[str], battle_loot: list[dict] | None = None) -> list[str]:
    """Wiki lines for harvest places and battle loot."""
    lines = [f"* Found at [[{place}]]." for place in places if place]
    for row in battle_loot or []:
        species = (row.get("species") or "").strip()
        place = (row.get("location") or "").strip()
        method = (row.get("method") or "").strip()
        if species or place or method:
            lines.append("* " + loot_phrase(method, species, place) + ".")
    return lines


def item_page_text(
    item: str,
    description: str,
    item_type: str,
    sell,
    shops: list,
    image: str,
    wiki_category: str,
    places: list[str] | None = None,
    battle_loot: list[dict] | None = None,
) -> str:
    fields = [f"|name={item}", f"|image={image}"]
    if item_type:
        fields.append(f"|type={item_type}")
    if sell is not None:
        fields.append(f"|value={sell}")
    lines = ["{{Infobox Item", *fields, "}}", ""]
    if description:
        lines.append(description)
        lines.append("")
    else:
        lines.append(PLACEHOLDER_DESC)
        lines.append("")
    shop_lines = []
    for shop in shops:
        store = (shop.get("store") or "").strip()
        cost = shop.get("cost")
        if store and cost is not None:
            shop_lines.append(f"* Sold at [[{store}]] for {cost}.")
        elif store:
            shop_lines.append(f"* Sold at [[{store}]].")
    found = location_lines(places or [], battle_loot)
    if found:
        lines.append("== Locations ==")
        lines.extend(found)
        lines.append("")
    if shop_lines:
        lines.append("== Shops ==")
        lines.extend(shop_lines)
        lines.append("")
    lines.append("{{stub}}")
    lines.append("[[Category:Items]]")
    if wiki_category:
        lines.append(f"[[Category:{wiki_category}]]")
    lines.append("")
    return "\n".join(lines)


def item_image_name(item: str, thumbnail: str) -> str:
    if thumbnail and Path(thumbnail).is_file():
        return file_name(item)
    return "Monster001.png"


def parse_item_page(wikitext: str) -> dict:
    """Read the grabber-managed fields from an item page."""
    text = wikitext or ""
    custom = "{{Infobox Item" not in text
    headings = re.findall(r"^==\s*(.+?)\s*==", text, re.M)
    extra = [heading for heading in headings if heading not in MANAGED_HEADINGS]
    if extra:
        custom = True
    sell = None
    image = ""
    item_type = ""
    match = INFOBOX.search(text)
    if match:
        for line in match.group(1).splitlines():
            if line.startswith("|value="):
                raw = line.split("=", 1)[1].strip().replace(",", "")
                if raw.isdigit():
                    sell = int(raw)
            elif line.startswith("|image="):
                image = line.split("=", 1)[1].strip()
            elif line.startswith("|type="):
                item_type = line.split("=", 1)[1].strip()
    body = INFOBOX.sub("", text, count=1) if match else text
    for marker in SECTION_END:
        body = body.split(marker, 1)[0]
    description = re.sub(r"\s+", " ", body).strip()
    shops = []
    shop_block = _section(text, "== Shops ==")
    if shop_block:
        for line in shop_block.splitlines():
            found = SHOP_LINE.match(line.strip())
            if not found:
                continue
            cost = found.group(2)
            shops.append({
                "store": found.group(1).strip(),
                "cost": int(cost.replace(",", "")) if cost else None,
            })
    return {
        "custom": custom,
        "description": description,
        "sell_value": sell,
        "shops": shops,
        "locations": _bullet_lines(_section(text, "== Locations ==")),
        "image": image,
        "item_type": item_type,
    }


def _section(text: str, heading: str) -> str:
    if heading not in text:
        return ""
    block = text.split(heading, 1)[1]
    for marker in SECTION_END:
        if marker == heading:
            continue
        block = block.split(marker, 1)[0]
    return block


def _bullet_lines(block: str) -> list[str]:
    return [line.strip() for line in (block or "").splitlines() if line.strip().startswith("* ")]


SHOP_SCAN_NOTE = "recorded from PokéForce"


def shop_wiki_title(store: str) -> str:
    """Wiki inventory title used by existing PokéForce shop pages."""
    name = (store or "").strip()
    if not name:
        return ""
    if name.endswith("/Inventory"):
        return name
    return f"{name}/Inventory"


def shop_store_name(title: str) -> str:
    name = (title or "").strip()
    if name.endswith("/Inventory"):
        return name[: -len("/Inventory")]
    return name


def shop_page_text(store: str, items: list[dict]) -> str:
    name = shop_store_name(store)
    lines = [
        "__NOTOC__",
        f"== {name} Full Inventory ==",
        f"The following table lists goods {SHOP_SCAN_NOTE} at {name}.",
    ]
    notes = []
    for row in items:
        if not row.get("service"):
            continue
        note = " ".join((row.get("note") or "").split())
        if not note:
            offer = (row.get("item") or "").strip() or "This purchase"
            note = f"{offer} is a purchase unlock, not an inventory item."
        if note not in notes:
            notes.append(note)
    if notes:
        lines.extend(notes)
    lines.extend([
        "",
        '{| class="wikitable sortable" style="text-align: left; width: 100%;"',
        "! Item !! Category !! Cost",
    ])
    for row in items:
        item = (row.get("item") or "").strip()
        if not item:
            continue
        category = (row.get("category") or "").strip() or ("Service" if row.get("service") else "Other")
        cost = row.get("cost")
        price = f"₱{cost:,}" if isinstance(cost, int) else ""
        lines.extend(["|-", f"| {item} || {category} || {price}"])
    lines.extend(["|}", "", "[[Category:Shop Inventories]]", ""])
    return "\n".join(lines)


def is_grabber_shop_page(wikitext: str) -> bool:
    return SHOP_SCAN_NOTE in (wikitext or "")


def pokeforce_location_text(place: str, pokemon: list[str], items: list[str], battle_loot: list[dict]) -> str:
    lines = [f"PokéForce finds recorded at {place}.", ""]
    if pokemon:
        lines.append("===Pokémon===")
        lines.extend(f"* [[{name}]]" for name in pokemon)
        lines.append("")
    if items:
        lines.append("===Items===")
        lines.extend(f"* [[{name}]]" for name in items)
        lines.append("")
    loot_lines = []
    for row in battle_loot:
        item = (row.get("item") or "").strip()
        species = (row.get("species") or "").strip()
        method = (row.get("method") or "").strip()
        if item and species:
            kind = method.casefold()
            if kind == "stolen":
                loot_lines.append(f"* [[{item}]] stolen from [[{species}]]")
            elif kind == "dropped":
                loot_lines.append(f"* [[{item}]] dropped by [[{species}]]")
            else:
                loot_lines.append(f"* [[{item}]] from [[{species}]]")
        elif item:
            loot_lines.append(f"* [[{item}]]")
        elif species:
            loot_lines.append(f"* from [[{species}]]")
    if loot_lines:
        lines.append("===Battle loot===")
        lines.extend(loot_lines)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def pokeforce_pokemon_text(species: str, routes: list[str], battle_loot: list[dict]) -> str:
    lines = [f"PokéForce finds recorded for {species}.", ""]
    if routes:
        lines.append("===Routes===")
        lines.extend(f"* [[{route}]]" for route in routes)
        lines.append("")
    loot_lines = []
    for row in battle_loot:
        item = (row.get("item") or "").strip()
        place = (row.get("location") or "").strip()
        method = (row.get("method") or "").strip().casefold()
        if item and method == "stolen":
            text = f"* [[{item}]] stolen"
        elif item and method == "dropped":
            text = f"* [[{item}]] dropped"
        elif item:
            text = f"* [[{item}]]"
        elif place:
            text = "* Battle loot"
        else:
            continue
        if place:
            text += f" at [[{place}]]"
        loot_lines.append(text)
    if loot_lines:
        lines.append("===Battle loot===")
        lines.extend(loot_lines)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def location_page_text(place: str, pokemon: list[str], items: list[str], battle_loot: list[dict] | None = None) -> str:
    section = pokeforce_location_text(place, pokemon, items, battle_loot or [])
    return merge_pokeforce_section("", section)


def pokemon_page_text(species: str, routes: list[str], battle_loot: list[dict] | None = None) -> str:
    section = pokeforce_pokemon_text(species, routes, battle_loot or [])
    return merge_pokeforce_section("", section)


def merge_pokeforce_section(wikitext: str, section_body: str) -> str:
    """Add or replace the PokéForce section and leave the rest of the page in place."""
    body = (section_body or "").strip()
    if not body:
        return wikitext or ""
    section = f"==PokéForce==\n{body}\n"
    text = (wikitext or "").replace("\r\n", "\n")
    pattern = re.compile(r"^==\s*PokéForce\s*==\s*\n.*?(?=^==(?!=)|\Z)", re.S | re.M)
    if pattern.search(text):
        return pattern.sub(section, text, count=1).rstrip() + "\n"
    if not text.strip():
        return section
    return text.rstrip() + "\n\n" + section
