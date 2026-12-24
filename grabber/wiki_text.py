"""Build wiki stub text for items, shops, locations, Pokémon, skills, and moves."""

from __future__ import annotations

import re
from pathlib import Path

from grabber.national_dex import NATIONAL_DEX
from grabber.pokedex import ensure_pokedex_tables, height_imperial, pokedex_catalog, weight_imperial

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
MANAGED_HEADINGS = {"Shops", "Locations", "Skills"}
SECTION_END = ("== Shops ==", "== Locations ==", "== Skills ==", "{{stub}}", "[[Category:")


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


def skill_lines(unlocks: list[dict] | None = None) -> list[str]:
    """Wiki lines for the skills that unlock an item."""
    lines = []
    for row in unlocks or []:
        skill = (row.get("skill") or "").strip()
        level = row.get("level")
        if not skill:
            continue
        if isinstance(level, int):
            lines.append(f"* Unlocked by [[{skill}]] at Level {level}.")
        else:
            lines.append(f"* Unlocked by [[{skill}]].")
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
    skill_unlocks: list[dict] | None = None,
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
    unlocked = skill_lines(skill_unlocks)
    if unlocked:
        lines.append("== Skills ==")
        lines.extend(unlocked)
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


SKILL_PAGE_HEADINGS = {"General info", "Unlocks"}
SKILL_BLURBS = {
    "Apricorn Farming": "Farming and harvesting Apricorns to use in Poké Ball crafting.",
    "Alchemy": "Brewing potions, elixirs, and other magical or chemical substances.",
    "Archaeology": "Excavating for fossils, artifacts, and historical items.",
    "Battling": "Engaging in combat against wild Pokémon, NPCs, and other trainers.",
    "Berry Farming": "Planting, watering, and harvesting various types of Berries.",
    "Bonding": "Increasing your friendship, trust, and connection with your party Pokémon.",
    "Breeding": "Pairing Pokémon together at daycares to produce Eggs with unique stats or moves.",
    "Carpentry": "Crafting wooden items, structures, or furniture.",
    "Catering": "Preparing large amounts of food or hosting service-related culinary activities.",
    "Commerce": "Trading, market interactions, and improving economic transactions.",
    "Cooking": "Preparing meals and dishes that provide healing to trainers and Pokémon.",
    "Crop Farming": "Traditional agriculture focused on growing crops and vegetables.",
    "Deco Crafting": "Creating decorative items for secret bases, houses, or guilds.",
    "Digging": "Shoveling or excavating the ground for hidden items and treasures. Sand collection.",
    "Disassembly": "Breaking down existing equipment or items into basic crafting materials.",
    "Egg Gathering": "Collecting eggs, potentially linked with breeding or wild exploration.",
    "Fishing": "Using a fishing rod to catch water-type Pokémon and aquatic items.",
    "Foraging": "Gathering wild plants, herbs, and materials from nature.",
    "Handicraft": "General crafting of miscellaneous trinkets, tools, or items.",
    "Honey Harvesting": "Attracting Pokémon and or gathering the resource honey.",
    "Milking": "Extracting milk from certain Pokémon (like Miltank) for culinary use.",
    "Mining": "Excavating rocks and caves for ores, stones, and Tumblestones.",
    "Paint Harvesting": "Extracting colors or dyes from the environment or specific Smeargle-related resources.",
    "Poké Ball Catching": "Your proficiency and success metrics when capturing wild Pokémon.",
    "Poké Ball Smithing": "Hand-crafting custom Poké Balls using Apricorns and components.",
    "Powder Harvesting": "Collecting status powders, spores, or crushed ingredients.",
    "Shearing": "Collecting wool from Pokémon like Mareep.",
    "Silk Harvesting": "Gathering silk from bug-type Pokémon like Spinarak or Caterpie.",
    "Smelting": "Processing raw ores found via Mining into usable metal bars.",
    "Smithing": "Forging metal bars into tools, gear, or items.",
    "Synthesis": "Combining type shards from Pokémon captures into plates.",
    "Taming": "Calming or befriending wild or aggressive Pokémon.",
    "Tracking": "Following footprints or clues to find rare, elusive, or legendary Pokémon.",
    "Training": "Leveling up and improving the base stats, effort values, or combat capabilities of your Pokémon.",
    "Woodcutting": "Chopping down trees to gather various tiers of logs and lumber for wood.",
}
DEFAULT_SKILLS_PAGE = """== Skill System ==
The Skill System consists of a wide range of gameplay mechanics designed to expand how players experience and interact with the world. Inspired by traditional “Life Skills” found in many MMOs, this system allows players to grow their characters beyond combat, rewarding time and dedication in various professions and activities. At launch, players will be able to master 35 skills. Each one offers their own progression path, resources to gather, and benefits to unlock, giving every adventurer a unique way to shape their journey. By using a skill, you earn experience points (XP) for it. The more XP you gain, the higher your level in that skill will grow. As players level up their skills, they’ll advance through tiered milestones, each granting distinctive bonuses, improved efficiency, and exclusive rewards.

Those who reach the pinnacle of mastery may even earn special cosmetic items to showcase their accomplishments to the world.

A trainer's '''Overall Rank''' on the [https://pokeforce.org/leaderboards leaderboards] is determined by their total level combined across all 35 skills.

[[Trainer rank]] is determined by completing quests from the [[Job Board]]. It does not count towards your total skill level.

''<small>Note: PokéForce is currently in Alpha testing. Several of the skills listed below are not available currently for training in the live test builds.</small>''

== List of Skills ==
Below is a complete breakdown of all 35 skills found in PokéForce, organized alphabetically.

== Total Level & Leaderboards ==
A player's cumulative level across all 35 skills dictates their standing on the **Overall Leaderboard**.
* If two players have the same Total Level, the player with the higher **Total XP** wins the tie-breaker.
* Note that **Trainer Rank** and standard achievement counters are separate and do not count toward this Total Level.

== References == <references group="Offical Source - PokeForce"/>
[[Category:Skills]]
[[Category:Game Mechanics]]
{{stub}}
"""


def skill_file_name(skill: str) -> str:
    safe = (skill or "").replace("/", "-").replace("\\", "-").replace(":", " -")
    return f"{safe} skill.png"


def skill_image_name(skill: str, thumbnail: str) -> str:
    if thumbnail and Path(thumbnail).is_file():
        return skill_file_name(skill)
    return ""


def _clean_unlock_description(description: str) -> str:
    text = " ".join((description or "").split())
    folded = text.casefold()
    if not text:
        return ""
    if "handi" in folded and "recipe" in folded:
        return "Handicraft recipe"
    if folded.startswith("discover recipe"):
        return "Discover recipe through capture"
    if folded.startswith("berry farming"):
        return text
    return ""


def _skill_field_lines(record: dict) -> list[str]:
    lines = []
    for label, key in (
        ("Category", "category"),
        ("Dominion", "dominion"),
        ("Tools", "tools"),
        ("Skill Station", "station"),
        ("Nodes", "nodes"),
    ):
        value = " ".join(str(record.get(key) or "").split())
        if value:
            lines.append(f"* {label}: {value}")
    return lines


def _skill_note_lines(text: str) -> list[str]:
    lines = []
    for raw in (text or "").splitlines():
        line = " ".join(raw.split())
        if line:
            lines.append(f"* {line}")
    return lines


def skill_page_text(record: dict, image: str = "") -> str:
    """Wiki text for one skill page, using the saved Skill Book details."""
    skill = record.get("skill") or ""
    lines = []
    if image:
        lines.append(f"[[File:{image}|64px]]")
        lines.append("")
    category = " ".join(str(record.get("category") or "").split())
    if category:
        lines.append(f"'''{skill}''' is a [[{category}]] skill in [[Skills|PokéForce]].")
    else:
        lines.append(f"'''{skill}''' is a skill in [[Skills|PokéForce]].")
    lines.append("")
    lines.append("== General info ==")
    fields = _skill_field_lines(record)
    lines.extend(fields or ["* No general info saved yet."])
    buffs = _skill_note_lines(record.get("passive_buffs") or "")
    effects = _skill_note_lines(record.get("passive_effects") or "")
    if buffs:
        lines.append("")
        lines.append("=== Passive buffs ===")
        lines.extend(buffs)
    if effects:
        lines.append("")
        lines.append("=== Passive effects ===")
        lines.extend(effects)
    lines.append("")
    lines.append("== Unlocks ==")
    unlocks = record.get("unlocks") or []
    if not unlocks:
        lines.append("This skill has no level unlocks yet.")
    else:
        lines.append('{| class="wikitable"')
        lines.append("! Level !! Unlock !! Kind")
        for row in unlocks:
            item = " ".join(str(row.get("item") or "").split())
            if not item:
                continue
            level = row.get("level")
            level_text = str(level) if isinstance(level, int) else ""
            kind = " ".join(str(row.get("kind") or "").split())
            note = _clean_unlock_description(row.get("description") or "")
            unlock = f"[[{item}]]"
            if note:
                unlock = f"{unlock}<br />{note}"
            lines.append("|-")
            lines.append(f"| {level_text} || {unlock} || {kind}")
        lines.append("|}")
    lines.append("")
    lines.append("[[Category:Skills]]")
    lines.append("{{stub}}")
    lines.append("")
    return "\n".join(lines)


def move_page_text(record: dict, learners: dict | None = None) -> str:
    """Wiki text for one move page, using the saved battle details."""
    name = " ".join(str(record.get("name") or "").split()) or "Move"
    move_type = _move_label(record.get("type")) or "???"
    category = _move_label(record.get("category")) or "Status"
    learners = learners if isinstance(learners, dict) else (record.get("learners") or {})
    lines = [
        "{{MoveInfobox",
        f"|name={name}",
        f"|type={move_type}",
        f"|category={category}",
        f"|power={_move_stat(record.get('power'))}",
        f"|accuracy={_move_stat(record.get('accuracy'))}",
        f"|pp={_move_stat(record.get('pp'), zero_ok=True)}",
        f"|priority={_move_priority(record.get('priority'))}",
        f"|contact={_move_contact(record.get('contact'))}",
    ]
    if record.get("generation") not in (None, ""):
        lines.append(f"|gen={record.get('generation')}")
    lines.append("}}")
    lines.append("")
    lines.append(f"'''{name}''' is a {move_type}-type {category} move in [[PokéForce]].")
    lines.append("")
    description = " ".join(str(record.get("description") or "").split())
    lines.append(description or "The in-game description for this move has not been recorded yet.")
    lines.append("")
    lines.append("== Battle data ==")
    lines.extend(_move_battle_lines(record))
    level_rows = learners.get("level_up") or []
    tm_rows = learners.get("tm") or []
    if level_rows or tm_rows:
        lines.append("")
        lines.append("== Learnset ==")
        if level_rows:
            lines.append("=== Level up ===")
            for row in level_rows:
                species = row.get("species") or ""
                level = row.get("level") or ""
                if not species:
                    continue
                if level:
                    lines.append(f"* [[{species}]] at level {level}")
                else:
                    lines.append(f"* [[{species}]]")
        if tm_rows:
            lines.append("=== TM / HM ===")
            for row in tm_rows:
                species = row.get("species") or ""
                tm = row.get("tm") or "TM"
                if species:
                    lines.append(f"* [[{species}]] ({tm})")
    lines.append("")
    lines.append("[[Category:Moves]]")
    lines.append("{{stub}}")
    lines.append("")
    return "\n".join(lines)


def is_grabber_move_page(wikitext: str) -> bool:
    return "{{MoveInfobox" in (wikitext or "")


def is_grabber_skill_page(wikitext: str) -> bool:
    text = wikitext or ""
    headings = set(re.findall(r"^==\s*(.+?)\s*==", text, re.M))
    return SKILL_PAGE_HEADINGS.issubset(headings) and "[[Category:Skills]]" in text


def skills_list_section(records: list[dict], images: dict[str, str] | None = None) -> str:
    """Alphabetical Skills list with each saved skill icon."""
    images = images or {}
    by_name = {row.get("skill"): row for row in records if row.get("skill")}
    names = sorted(set(SKILL_BLURBS) | set(by_name), key=str.casefold)
    lines = [
        "== List of Skills ==",
        "Below is a complete breakdown of all 35 skills found in PokéForce, organized alphabetically.",
        "",
    ]
    current_letter = ""
    for name in names:
        letter = name[:1].upper()
        if letter != current_letter:
            if current_letter:
                lines.append("")
            lines.append(f"=== {letter} ===")
            current_letter = letter
        record = by_name.get(name) or {}
        image = images.get(name) or ""
        icon = f"[[File:{image}|32px]] " if image else ""
        status = "Active" if name in by_name else "TBD"
        status_text = (
            f"(Status: <span style=\"color:green;\">{status}</span>)"
            if status == "Active"
            else f"(Status: {status})"
        )
        blurb = SKILL_BLURBS.get(name) or "Skill details from the Skill Book."
        lines.append(f"* {icon}'''[[{name}]]''' – ''{status_text}'' {blurb}")
    lines.append("")
    return "\n".join(lines)


def skills_page_text(current: str, records: list[dict], images: dict[str, str] | None = None) -> str:
    """Replace the Skills list and leave the rest of the Skills page in place."""
    text = (current or DEFAULT_SKILLS_PAGE).replace("\r\n", "\n")
    section = skills_list_section(records, images).rstrip() + "\n"
    pattern = re.compile(r"^==\s*List of Skills\s*==\s*\n.*?(?=^==(?!=)|\Z)", re.S | re.M)
    if pattern.search(text):
        return pattern.sub(section, text, count=1).rstrip() + "\n"
    if not text.strip():
        return DEFAULT_SKILLS_PAGE.replace("== List of Skills ==\nBelow is a complete breakdown of all 35 skills found in PokéForce, organized alphabetically.\n", section)
    return text.rstrip() + "\n\n" + section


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
        "skills": _bullet_lines(_section(text, "== Skills ==")),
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


def pokeforce_pokemon_text(
    species: str,
    routes: list[str],
    battle_loot: list[dict],
    pokedex: dict | None = None,
    conn=None,
) -> str:
    """Pokémon page in the wiki box format, filled with grabber data."""
    record = dict(pokedex or {})
    name = " ".join(str(species or record.get("species") or "").split()) or "Pokémon"
    if conn is not None:
        record["evolves_from"] = evolves_from_links(conn, name, record)
    types = _pokemon_types(record.get("types") or "")
    lines = [_pokemon_box(name, record, types), ""]
    lines.append(_pokemon_intro(name, types))
    lines.append("")
    evolution_lines = _pokemon_evolution_lines(record, name)
    if evolution_lines:
        lines.append("==Evolution==")
        lines.extend(evolution_lines)
        lines.append("")
    game_lines = _pokemon_game_info_lines(record, routes, battle_loot)
    if game_lines:
        lines.append("==Game info==")
        lines.extend(game_lines)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def location_page_text(place: str, pokemon: list[str], items: list[str], battle_loot: list[dict] | None = None) -> str:
    section = pokeforce_location_text(place, pokemon, items, battle_loot or [])
    return merge_pokeforce_section("", section)


def pokemon_page_text(
    species: str,
    routes: list[str],
    battle_loot: list[dict] | None = None,
    pokedex: dict | None = None,
    conn=None,
) -> str:
    return pokeforce_pokemon_text(species, routes, battle_loot or [], pokedex, conn)


def _pokemon_types(raw: str) -> list[str]:
    text = str(raw or "").replace(",", "/")
    found = []
    for part in text.split("/"):
        name = " ".join(part.split())
        if name and name not in found:
            found.append(name)
    return found


def _pokemon_number(raw: str) -> str:
    match = re.search(r"(\d+(?:\.\d+)?)", str(raw or ""))
    return match.group(1) if match else ""


def _pokemon_ndex(raw: str) -> str:
    digits = re.sub(r"\D", "", str(raw or ""))
    if not digits:
        return ""
    return digits.zfill(4) if len(digits) <= 4 else digits


def _pokemon_box(name: str, record: dict, types: list[str]) -> str:
    evolution = " ".join(_pokemon_box_evolution_lines(record, name)).strip()
    previous, following = national_dex_neighbors(name, record.get("dex_number") or "")
    rows = [
        ("ndex", _pokemon_ndex(record.get("dex_number") or "") or NATIONAL_DEX.get(name, "")),
        ("name", name),
        ("prev", previous),
        ("next", following),
        ("type1", types[0] if types else ""),
        ("type2", types[1] if len(types) > 1 else ""),
        ("species", str(record.get("category") or "").strip()),
        ("gender_m", _pokemon_number(record.get("gender_male") or "")),
        ("gender_f", _pokemon_number(record.get("gender_female") or "")),
        ("evolution", evolution),
        ("height_m", _pokemon_number(record.get("height") or "")),
        ("height_ft", height_imperial(record.get("height") or "")),
        ("weight_kg", _pokemon_number(record.get("weight") or "")),
        ("weight_lbs", weight_imperial(record.get("weight") or "")),
        ("ability1", str(record.get("ability") or "").strip()),
        ("ability2", str(record.get("ability2") or "").strip()),
        ("hidden_ability", str(record.get("hidden_ability") or "").strip()),
    ]
    lines = ["{{PokémonBox"]
    for key, value in rows:
        if value:
            lines.append(f"| {key} = {value}")
    lines.append("}}")
    return "\n".join(lines)


def _pokemon_intro(name: str, types: list[str]) -> str:
    if len(types) >= 2:
        type_text = f"{types[0]}/{types[1]}-type"
    elif types:
        type_text = f"{types[0]}-type"
    else:
        type_text = ""
    if type_text:
        return f"'''{name}''' is a {type_text} Pokémon in PokéForce."
    return f"'''{name}''' is a Pokémon in PokéForce."


def _pokemon_evolution_lines(record: dict, name: str = "") -> list[str]:
    lines = []
    for row in record.get("evolves_from") or []:
        if not isinstance(row, dict):
            continue
        start = str(row.get("from") or "").strip()
        condition = str(row.get("condition") or "").strip()
        if start and condition:
            lines.append(f"Evolves from [[{start}]] at {condition}.")
        elif start:
            lines.append(f"Evolves from [[{start}]].")
    for row in record.get("evolution") or []:
        if not isinstance(row, dict):
            continue
        start = str(row.get("from") or "").strip()
        end = str(row.get("to") or "").strip()
        condition = str(row.get("condition") or "").strip()
        if name and end and end.casefold() == name.casefold():
            continue
        if start and end and condition:
            lines.append(f"[[{start}]] evolves into [[{end}]] at {condition}.")
        elif end and condition:
            lines.append(f"Evolves into [[{end}]] at {condition}.")
        elif end:
            lines.append(f"Evolves into [[{end}]].")
    return lines


def _pokemon_box_evolution_lines(record: dict, name: str = "") -> list[str]:
    lines = []
    for row in record.get("evolves_from") or []:
        if not isinstance(row, dict):
            continue
        start = str(row.get("from") or "").strip()
        if start:
            lines.append(f"Evolves from [[{start}]].")
    for row in record.get("evolution") or []:
        if not isinstance(row, dict):
            continue
        start = str(row.get("from") or "").strip()
        end = str(row.get("to") or "").strip()
        condition = str(row.get("condition") or "").strip()
        if not end:
            continue
        if name and end.casefold() == name.casefold():
            continue
        if name and start and start.casefold() != name.casefold() and end.casefold() != name.casefold():
            continue
        if condition:
            lines.append(f"Evolves into [[{end}]] at {condition}.")
        else:
            lines.append(f"Evolves into [[{end}]].")
    return lines


def national_dex_neighbors(name: str, dex_number: str = "") -> tuple[str, str]:
    """Return the previous and next National Pokédex species."""
    by_number = {int(number): species for species, number in NATIONAL_DEX.items() if str(number).isdigit()}
    current = NATIONAL_DEX.get(name) or _pokemon_ndex(dex_number)
    if not current or not str(current).isdigit():
        return "", ""
    number = int(current)
    previous = ""
    following = ""
    for delta in range(1, 30):
        if not previous and (number - delta) in by_number:
            previous = by_number[number - delta]
        if not following and (number + delta) in by_number:
            following = by_number[number + delta]
        if previous and following:
            break
    return previous, following


def evolves_from_links(conn, species: str, record: dict | None = None) -> list[dict]:
    """Find saved evolution rows that lead into this Pokémon."""
    name = " ".join(str(species or "").split())
    if not name:
        return []
    found = []
    seen = set()
    for row in _evolution_predecessors(conn).get(name.casefold(), []):
        start = str(row.get("from") or "").strip()
        key = start.casefold()
        if not start or key in seen:
            continue
        seen.add(key)
        found.append({"from": start, "condition": str(row.get("condition") or "").strip()})
    if isinstance(record, dict):
        for row in record.get("evolution") or []:
            if not isinstance(row, dict):
                continue
            start = str(row.get("from") or "").strip()
            end = str(row.get("to") or "").strip()
            key = start.casefold()
            if not start or end.casefold() != name.casefold() or start.casefold() == name.casefold() or key in seen:
                continue
            seen.add(key)
            found.append({"from": start, "condition": str(row.get("condition") or "").strip()})
    return found


def _evolution_predecessors(conn) -> dict[str, list[dict]]:
    if conn is None:
        return {}
    ensure_pokedex_tables(conn)
    stamp_row = conn.execute(
        "SELECT COUNT(*), TOTAL(LENGTH(COALESCE(evolution_json, ''))) FROM pokedex_info"
    ).fetchone()
    stamp = tuple(stamp_row) if stamp_row is not None else (0, 0)
    from grabber.store import connection_state

    cached = connection_state(conn).get("evolution_predecessors")
    if cached and cached[0] == stamp:
        return cached[1]
    mapping: dict[str, list[dict]] = {}
    seen: dict[str, set[str]] = {}
    for saved in pokedex_catalog(conn):
        for row in saved.get("evolution") or []:
            if not isinstance(row, dict):
                continue
            start = str(row.get("from") or "").strip()
            end = str(row.get("to") or "").strip()
            if not start or not end or start.casefold() == end.casefold():
                continue
            key = end.casefold()
            start_key = start.casefold()
            used = seen.setdefault(key, set())
            if start_key in used:
                continue
            used.add(start_key)
            mapping.setdefault(key, []).append(
                {"from": start, "condition": str(row.get("condition") or "").strip()}
            )
    connection_state(conn)["evolution_predecessors"] = (stamp, mapping)
    return mapping


def _pokemon_loot_lines(battle_loot: list[dict]) -> list[str]:
    lines = []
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
        lines.append(text)
    return lines


def _pokemon_move_table(rows: list[dict], first_heading: str, first_key: str) -> list[str]:
    lines = [
        '{| class="wikitable"',
        f"! {first_heading} !! Move !! Power !! Accuracy !! PP",
    ]
    for row in rows:
        if not isinstance(row, dict):
            continue
        move = str(row.get("move") or "").strip()
        if not move:
            continue
        lines.append("|-")
        lines.append(
            "| "
            + " || ".join(
                [
                    str(row.get(first_key) or "").strip() or "—",
                    f"[[{move}]]",
                    str(row.get("power") or "").strip() or "—",
                    str(row.get("accuracy") or "").strip() or "—",
                    str(row.get("pp") or "").strip() or "—",
                ]
            )
        )
    lines.append("|}")
    return lines if len(lines) > 3 else []


def _pokemon_game_info_lines(record: dict, routes: list[str], battle_loot: list[dict]) -> list[str]:
    lines: list[str] = []
    if routes:
        lines.append("===Locations===")
        lines.extend(f"* [[{route}]]" for route in routes)
        lines.append("")
    stats = [
        ("HP", record.get("hp")),
        ("Attack", record.get("attack")),
        ("Defense", record.get("defense")),
        ("Sp. Atk", record.get("spatk")),
        ("Sp. Def", record.get("spdef")),
        ("Speed", record.get("speed")),
        ("Total", record.get("stat_total")),
    ]
    if any(str(value or "").strip() for _label, value in stats):
        lines.append("===Stats===")
        lines.append('{| class="wikitable"')
        lines.append("! " + " !! ".join(label for label, _value in stats))
        lines.append("|-")
        lines.append("| " + " || ".join(str(value or "").strip() or "—" for _label, value in stats))
        lines.append("|}")
        if record.get("ev_yield"):
            lines.append(f"* EV yield: {record['ev_yield']}")
        if record.get("catch_rate"):
            lines.append(f"* Catch rate: {record['catch_rate']}")
        lines.append("")
    moves = record.get("moves") or {}
    level_up = [row for row in (moves.get("level_up") or []) if isinstance(row, dict)]
    tm_moves = [row for row in (moves.get("tm") or []) if isinstance(row, dict)]
    if level_up or tm_moves:
        lines.append("===Learnset===")
        if level_up:
            lines.append("====By leveling up====")
            lines.extend(_pokemon_move_table(level_up, "Level", "level"))
            lines.append("")
        if tm_moves:
            lines.append("====By TM/HM====")
            lines.extend(_pokemon_move_table(tm_moves, "TM", "tm"))
            lines.append("")
    loot_lines = _pokemon_loot_lines(battle_loot)
    if loot_lines:
        lines.append("===Battle loot===")
        lines.extend(loot_lines)
        lines.append("")
    return lines


def _move_label(value) -> str:
    return " ".join(str(value or "").replace("_", " ").split())


def _move_stat(value, *, zero_ok: bool = False) -> str:
    if value in (None, ""):
        return "—"
    try:
        number = int(value)
    except (TypeError, ValueError):
        text = str(value).strip()
        return text or "—"
    if number == 0 and not zero_ok:
        return "—"
    return str(number)


def _move_priority(value) -> str:
    if value in (None, ""):
        return "0"
    try:
        return str(int(value))
    except (TypeError, ValueError):
        return str(value)


def _move_contact(value) -> str:
    if value in (True, 1, "1", "Yes", "yes"):
        return "1"
    if value in (False, 0, "0", "No", "no"):
        return "0"
    return ""


def _move_battle_lines(record: dict) -> list[str]:
    rows = [
        ("Type", _move_label(record.get("type"))),
        ("Category", _move_label(record.get("category"))),
        ("Power", _move_stat(record.get("power"))),
        ("Accuracy", _move_stat(record.get("accuracy"))),
        ("PP", _move_stat(record.get("pp"), zero_ok=True)),
        ("Priority", _move_priority(record.get("priority"))),
        ("Contact", "Yes" if record.get("contact") in (True, 1) else ("No" if record.get("contact") in (False, 0) else "")),
        ("Target", _move_label(record.get("target"))),
        ("Generation", "" if record.get("generation") in (None, "") else str(record.get("generation"))),
        ("Ailment", _move_label(record.get("ailment"))),
        ("Ailment chance", "" if record.get("ailment_chance") in (None, "", 0) else f"{record.get('ailment_chance')}%"),
        ("Effect chance", "" if record.get("effect_chance") in (None, "", 0) else f"{record.get('effect_chance')}%"),
    ]
    flags = record.get("flags") or []
    if flags:
        rows.append(("Flags", ", ".join(str(item) for item in flags)))
    lines = []
    for label, value in rows:
        if value:
            lines.append(f"* {label}: {value}")
    return lines or ["* No battle data saved yet."]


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
