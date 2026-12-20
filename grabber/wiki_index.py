"""Local cache of page titles from the PokéForce wiki."""

from __future__ import annotations

import difflib
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from grabber.maps import best_page, humanize, wiki_subject
from grabber.store import utc_now

API = "https://pokeforce.fandom.com/api.php"
USER_AGENT = "PokeForceWikiGrabber/0.2 (personal wiki page-title cache)"

PREFERRED_GROUPS = (
    "All pages",
    "Shop Inventories",
    "Towns",
    "Routes",
    "Locations",
    "Gyms",
    "Game Mechanics",
    "Skills",
    "Items",
    "Pokémon and other pages",
)

# The wiki leaves most articles uncategorized, so these groups are filled from the title.
_LOCATION_TITLES = {
    "Bell Tower",
    "Brass Tower",
    "Burned Tower",
    "Cliff Cave",
    "Cliff Edge Gate",
    "Dark Cave",
    "Dragon's Den",
    "Embedded Tower",
    "Ice Path",
    "Ilex Forest",
    "Indigo Plateau",
    "Lake of Rage",
    "Mt. Mortar",
    "Mt. Silver",
    "Mt. Silver Cave",
    "National Park",
    "Ruins of Alph",
    "Slowpoke Well",
    "Sprout Tower",
    "Union Cave",
    "Whirl Islands",
    "Victory Road",
    "Tohjo Falls",
}

# Names from the wiki's Johto list. Routes are stored as "Route 32", which is what the game shows.
_WIKI_PLACES = (
    "Azalea Town",
    "Blackthorn City",
    "Cherrygrove City",
    "Cianwood City",
    "Ecruteak City",
    "Goldenrod City",
    "Mahogany Town",
    "New Bark Town",
    "Olivine City",
    "Violet City",
    "Bell Tower",
    "Burned Tower",
    "Cliff Cave",
    "Cliff Edge Gate",
    "Dark Cave",
    "Dragon's Den",
    "Embedded Tower",
    "Ice Path",
    "Ilex Forest",
    "Indigo Plateau",
    "Lake of Rage",
    "Mt. Mortar",
    "Mt. Silver",
    "Mt. Silver Cave",
    "National Park",
    "Ruins of Alph",
    "Slowpoke Well",
    "Sprout Tower",
    "Team Rocket HQ",
    "Union Cave",
    "Victory Road",
    "Whirl Islands",
    *(f"Route {number}" for number in range(29, 49)),
)


def title_index(conn) -> dict[str, str]:
    """Map a case-folded title to the wiki's exact title."""
    rows = conn.execute("SELECT title FROM wiki_pages").fetchall()
    return {row["title"].casefold(): row["title"] for row in rows}


def canonical_title(name: str, index: dict[str, str]) -> str:
    cleaned = name.strip()
    return index.get(cleaned.casefold(), cleaned)


def _norm_place(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.casefold())


def _place_names(index: dict[str, str]) -> list[str]:
    """Town, route, and location titles from the wiki cache, plus the Johto list."""
    names: list[str] = []
    seen: set[str] = set()
    for title in index.values():
        if title.endswith(" Gym"):
            continue
        groups = groups_for(title, [])
        if not any(group in groups for group in ("Towns", "Routes", "Locations")):
            continue
        key = title.casefold()
        if key not in seen:
            names.append(title)
            seen.add(key)
    for title in _WIKI_PLACES:
        spelled = index.get(title.casefold(), title)
        key = spelled.casefold()
        if key not in seen:
            names.append(spelled)
            seen.add(key)
    return names


def place_title(name: str, index: dict[str, str]) -> str:
    """Use the wiki spelling when the on-screen area name matches a place page."""
    cleaned = re.sub(r"\s+", " ", name).strip()
    if not cleaned:
        return cleaned
    exact = index.get(cleaned.casefold())
    if exact:
        return exact
    route = re.fullmatch(r"(?:route\s*)?(\d{1,2})", cleaned, re.IGNORECASE)
    if route:
        titled = f"Route {int(route.group(1))}"
        return index.get(titled.casefold(), titled)
    places = _place_names(index)
    wanted = _norm_place(cleaned)
    for title in places:
        if _norm_place(title) == wanted:
            return title
    best = ""
    best_score = 0.0
    second = 0.0
    for title in places:
        score = difflib.SequenceMatcher(None, wanted, _norm_place(title)).ratio()
        if score > best_score:
            second = best_score
            best_score = score
            best = title
        elif score > second:
            second = score
    if (
        best
        and best_score >= 0.88
        and best_score - second >= 0.04
        and abs(len(wanted) - len(_norm_place(best))) <= 2
    ):
        return best
    return cleaned


def page_count(conn) -> int:
    return int(conn.execute("SELECT COUNT(*) AS n FROM wiki_pages").fetchone()["n"])


def load_pages(conn) -> list[tuple[str, list[str]]]:
    rows = conn.execute("SELECT title, categories FROM wiki_pages ORDER BY title").fetchall()
    pages = []
    for row in rows:
        try:
            categories = json.loads(row["categories"])
        except json.JSONDecodeError:
            categories = []
        if not isinstance(categories, list):
            categories = []
        pages.append((row["title"], [str(item) for item in categories]))
    return pages


def groups_for(title: str, categories: list[str]) -> list[str]:
    """Wiki categories, plus groups inferred from the title.

    Most articles on this wiki have no category. Towns, routes, shops, and
    the remaining Pokémon pages still need a place in the dropdown.
    """
    groups: list[str] = []
    if title.startswith("Route "):
        groups.append("Routes")
    if title.endswith(" Gym"):
        groups.append("Gyms")
    if title.endswith(" Town") or title.endswith(" City") or title in {"Johto", "Towns"}:
        groups.append("Towns")
    if title in _LOCATION_TITLES or title.endswith((" Cave", " Tower", " Forest", " Path", " Well")):
        groups.append("Locations")
    if "/Inventory" in title or title in {"Poké Mart", "Pokémon Center", "Shop", "Pokémon Lab", "Elm Pokémon Lab"}:
        groups.append("Shop Inventories")
    structural = list(groups)
    for name in categories:
        if name not in groups:
            groups.append(name)
    wiki_groups = [name for name in categories if name != "Stubs"]
    if not structural and not wiki_groups:
        groups.append("Pokémon and other pages")
    return groups


def category_names(pages: list[tuple[str, list[str]]]) -> list[str]:
    found: set[str] = set()
    for title, categories in pages:
        found.update(groups_for(title, categories))
    ordered = ["All pages"]
    for name in PREFERRED_GROUPS:
        if name in found and name not in ordered:
            ordered.append(name)
    for name in sorted(found):
        if name not in ordered:
            ordered.append(name)
    return ordered


def titles_in_group(pages: list[tuple[str, list[str]]], group: str) -> list[str]:
    if group == "All pages":
        return [title for title, _categories in pages]
    chosen = []
    for title, categories in pages:
        if group in groups_for(title, categories):
            chosen.append(title)
    return chosen


def refresh_pages(conn) -> int:
    """Replace the cached title list with the current wiki pages."""
    fetched = _fetch_pages()
    now = utc_now()
    conn.execute("DELETE FROM wiki_pages")
    conn.executemany(
        "INSERT INTO wiki_pages (title, categories, fetched_at) VALUES (?, ?, ?)",
        [(title, json.dumps(categories, ensure_ascii=False), now) for title, categories in fetched],
    )
    conn.commit()
    return len(fetched)


def align_subjects(conn) -> int:
    """Point automatic log rows at a real wiki title when one matches."""
    index = title_index(conn)
    if not index:
        return 0
    changed = 0
    rows = conn.execute("SELECT id, kind, subject, fields_json FROM events").fetchall()
    for row in rows:
        updated = _aligned_subject(row["kind"], row["subject"], row["fields_json"], index)
        if updated and updated != row["subject"]:
            conn.execute("UPDATE events SET subject = ? WHERE id = ?", (updated, row["id"]))
            changed += 1
    return changed


def _aligned_subject(kind: str, subject: str, fields_json: str, index: dict[str, str]) -> str | None:
    if kind == "location":
        try:
            fields = json.loads(fields_json)
        except json.JSONDecodeError:
            return None
        if fields.get("area") and not fields.get("map"):
            area = fields["area"]
            return canonical_title(area, index) if area.casefold() in index else None
        map_name = fields.get("map")
        if not map_name:
            return None
        automatic = {wiki_subject(map_name), humanize(map_name)}
        if subject not in automatic:
            return canonical_title(subject, index) if subject.casefold() in index else None
        return best_page(map_name, index)
    if subject.casefold() in index:
        return index[subject.casefold()]
    return None


def _fetch_pages() -> list[tuple[str, list[str]]]:
    pages: dict[str, list[str]] = {}
    continuation: dict[str, str] = {}
    # Category lists continue separately from page titles. A later batch can
    # return the same titles with no categories, so those names are merged.
    for request_no in range(1, 201):
        params = {
            "action": "query",
            "format": "json",
            "generator": "allpages",
            "gapnamespace": "0",
            "gaplimit": "500",
            "gapfilterredir": "nonredirects",
            "prop": "categories",
            "cllimit": "500",
            "clshow": "!hidden",
        }
        params.update(continuation)
        payload = _get(params)
        raw_pages = (payload.get("query") or {}).get("pages") or {}
        batch = raw_pages.values() if isinstance(raw_pages, dict) else raw_pages
        for page in batch:
            title = page.get("title")
            if not title:
                continue
            categories = pages.setdefault(title, [])
            for category in page.get("categories") or []:
                name = str(category.get("title") or "")
                if name.startswith("Category:"):
                    name = name[len("Category:") :]
                if name and name not in categories:
                    categories.append(name)
        continuation = payload.get("continue") or {}
        if not continuation:
            break
    else:
        raise RuntimeError(f"Wiki page list was still incomplete after {request_no} requests.")
    return sorted(pages.items(), key=lambda item: item[0].casefold())


def _get(params: dict) -> dict:
    url = API + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach the wiki: {exc.reason}") from exc
