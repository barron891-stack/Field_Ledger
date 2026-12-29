"""Guarded wiki publish for grabber item pages. Never prints the wiki password."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.cookiejar import CookieJar
from pathlib import Path

from grabber.drafts import (
    find_observations,
    location_update_text,
    pokemon_update_text,
    shop_catalog,
    skill_draft_images,
    skill_draft_records,
    skills_overview_text,
)
from grabber.items import confirmed_item_catalog, item_record, usable_store_name
from grabber.moves import move_catalog, move_record
from grabber.review import move_review_flags
from grabber.skills import item_skill_unlocks
from grabber.paths import data_dir
from grabber.spoilers import is_spoiler, move_known
from grabber.review import clean_description, declined_move_words, item_review_flags
from grabber.wiki_auth import load_login, reserved_account, wiki_account
from grabber.wiki_cache import cached_item, refresh_item_snapshots, wiki_item_status, wiki_move_status
from grabber.wiki_text import (
    file_name,
    is_grabber_move_page,
    is_grabber_shop_page,
    is_grabber_skill_page,
    move_page_text,
    item_image_name,
    item_page_text,
    item_merge_choices,
    keep_wiki_item_extras,
    publish_item_types,
    parse_item_page,
    shop_page_text,
    shop_store_name,
    shop_wiki_title,
    skill_file_name,
    skill_image_name,
    skill_page_text,
    skills_page_text,
)

MEDIA_LICENSES = {
    "screenshot": {
        "label": "Screenshot",
        "tag": "{{Screenshot}}",
        "source": "Capture of in-game gameplay. Game developed by the PokeForce team.",
        "author": "PokeForce team (game development) / Contributor ({contributor})",
        "permission": "Fair use for educational, identification, and analytical purposes on a fan wiki.",
    },
    "fairuse": {
        "label": "Fair use",
        "tag": "{{Fairuse}}",
        "source": "Item icon from PokeForce. Game developed by the PokeForce team.",
        "author": "PokeForce team (game development) / Contributor ({contributor})",
        "permission": "Fair use for identification on a fan wiki.",
    },
    "copyright": {
        "label": "Copyright",
        "tag": "{{Copyright}}",
        "source": "Item icon from PokeForce. This item uses the same name as an item from the main Pokémon series games.",
        "author": "Nintendo / Creatures Inc. / GAME FREAK Inc. / The Pokémon Company",
        "permission": "Copyrighted image belonging to the Pokémon series copyright holders. Used for identification on a fan wiki.",
    },
    "cc0": {
        "label": "CC0",
        "tag": "{{CC0}}",
        "source": "Public-domain or CC0 image supplied for the PokeForce wiki.",
        "author": "{contributor}",
        "permission": "Released under CC0.",
    },
    "cc-by-sa": {
        "label": "CC-BY-SA",
        "tag": "{{CC-BY-SA}}",
        "source": "Creative Commons Attribution-ShareAlike image supplied for the PokeForce wiki.",
        "author": "{contributor}",
        "permission": "Licensed under CC-BY-SA.",
    },
    "wikimedia": {
        "label": "Wikimedia",
        "tag": "{{Wikimedia}}",
        "source": "Sourced from Wikimedia Commons.",
        "author": "{contributor}",
        "permission": "Subject to the license listed on the Wikimedia Commons source page.",
    },
}
MEDIA_LICENSE_LABELS = [entry["label"] for entry in MEDIA_LICENSES.values()]
MEDIA_LICENSE_BY_LABEL = {entry["label"]: key for key, entry in MEDIA_LICENSES.items()}

API = "https://pokeforce.fandom.com/api.php"
SKIP_NAMES = {"300", "Medicinal", "Bronze x", "BronzeBar"}


def publish_log_path() -> Path:
    return data_dir() / "wiki-publish-log.jsonl"


def copyright_matches_path() -> Path:
    return data_dir() / "item-icon-copyright-matches.json"


class Wiki:
    def __init__(self) -> None:
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.opener.addheaders = [("User-Agent", "PokeForceWikiGrabber/0.2 (item page publisher)")]
        self.username = ""

    def get(self, params: dict) -> dict:
        url = API + "?" + urllib.parse.urlencode(params)
        with self.opener.open(url, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))

    def post(self, params: dict) -> dict:
        data = urllib.parse.urlencode(params).encode("utf-8")
        request = urllib.request.Request(API, data=data)
        with self.opener.open(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))

    def upload(self, filename: str, path: Path, text: str, comment: str, token: str) -> dict:
        boundary = uuid.uuid4().hex
        file_bytes = path.read_bytes()
        parts = []

        def field(name: str, value: str) -> None:
            parts.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n".encode("utf-8")
            )

        field("action", "upload")
        field("format", "json")
        field("filename", filename)
        field("comment", comment)
        field("text", text)
        field("token", token)
        field("ignorewarnings", "0")
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                f"Content-Type: image/png\r\n\r\n"
            ).encode("utf-8")
            + file_bytes
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode("utf-8"))
        request = urllib.request.Request(
            API,
            data=b"".join(parts),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with self.opener.open(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))

    def login(self, username: str, password: str) -> str:
        name = (username or "").strip()
        secret = password or ""
        if not name or not secret:
            raise RuntimeError("Sign in with your own wiki editor account before publishing.")
        if reserved_account(name):
            raise RuntimeError(
                "The grabber will not publish as BarronDevWorksBot. Sign in with your own wiki account's bot password."
            )
        token = self.get({"action": "query", "meta": "tokens", "type": "login", "format": "json"})
        result = self.post({
            "action": "login",
            "lgname": name,
            "lgpassword": secret,
            "lgtoken": token["query"]["tokens"]["logintoken"],
            "format": "json",
        })
        login = result.get("login", {})
        if login.get("result") != "Success":
            raise RuntimeError(f"Wiki login failed: {login.get('result')}")
        self.username = wiki_account(str(login.get("lgusername") or name))
        if reserved_account(self.username):
            raise RuntimeError(
                "The grabber will not publish as BarronDevWorksBot. Sign in with your own wiki account's bot password."
            )
        return self.username

    def csrf(self) -> str:
        data = self.get({"action": "query", "meta": "tokens", "format": "json"})
        token = data["query"]["tokens"]["csrftoken"]
        if token == "+\\":
            raise RuntimeError("Wiki login did not stick.")
        return token


def item_publish_choice(conn, name: str, index: dict[str, str] | None = None) -> tuple[str, str]:
    """Return the publish bucket and skip reason for one item."""
    wanted = " ".join(str(name or "").split())
    observations = find_observations(conn, index)
    row = next(
        (
            entry
            for entry in observations["items"].values()
            if str(entry.get("item") or "").casefold() == wanted.casefold()
        ),
        None,
    )
    if row is None:
        return "", "that item is not in the saved catalog"
    item = row["item"]
    record = item_record(conn, item)
    flags = item_review_flags(
        item,
        record["description"],
        has_thumbnail=bool(record["thumbnail"] and Path(record["thumbnail"]).is_file()),
        declined_moves=declined_move_words(conn, "item", item),
    )
    status = wiki_item_status(
        conn,
        item,
        record["description"],
        record["sell_value"],
        record["shops"],
        row.get("found_places") or [],
        row.get("battle_loot") or [],
    )
    snapshot = cached_item(conn, item)
    if item in SKIP_NAMES or not any(ch.isalpha() for ch in item):
        return "", "junk name"
    if flags:
        return "", "needs review: " + ", ".join(flags)
    if status == "unchecked":
        return "", "wiki text has not been checked yet"
    if status == "custom":
        return "", "custom wiki article"
    if status == "matches":
        return "", "already matches the wiki"
    if status == "missing":
        if not clean_description(record["description"]) and not (
            record["thumbnail"] and Path(record["thumbnail"]).is_file()
        ):
            return "", "missing page and no grabber description or thumbnail"
        return "creates", ""
    if status == "differs":
        if snapshot and snapshot["wikitext"] and parse_item_page(snapshot["wikitext"])["custom"]:
            return "", "custom wiki article"
        return "updates", ""
    return "", "not ready to publish"


def plan_publish(conn, index: dict[str, str] | None = None) -> dict:
    """List item, shop, location, Pokémon, skill, and move pages that would be created, updated, or skipped."""
    creates = []
    updates = []
    shop_creates = []
    shop_updates = []
    location_updates = []
    pokemon_updates = []
    skill_creates = []
    skill_updates = []
    skills_updates = []
    skips = []
    observations = find_observations(conn, index)
    for row in observations["items"].values():
        name = row["item"]
        record = item_record(conn, name)
        flags = item_review_flags(
            name,
            record["description"],
            has_thumbnail=bool(record["thumbnail"] and Path(record["thumbnail"]).is_file()),
            declined_moves=declined_move_words(conn, "item", name),
        )
        status = wiki_item_status(
            conn,
            name,
            record["description"],
            record["sell_value"],
            record["shops"],
            row.get("found_places") or [],
            row.get("battle_loot") or [],
        )
        snapshot = cached_item(conn, name)
        reason = ""
        if name in SKIP_NAMES or not any(ch.isalpha() for ch in name):
            reason = "junk name"
        elif flags:
            reason = "needs review: " + ", ".join(flags)
        elif status == "unchecked":
            reason = "wiki text has not been checked yet"
        elif status == "custom":
            reason = "custom wiki article"
        elif status == "matches":
            reason = "already matches the wiki"
        elif status == "missing":
            if not clean_description(record["description"]) and not (
                record["thumbnail"] and Path(record["thumbnail"]).is_file()
            ):
                reason = "missing page and no grabber description or thumbnail"
            else:
                creates.append(name)
                continue
        elif status == "differs":
            if snapshot and snapshot["wikitext"] and parse_item_page(snapshot["wikitext"])["custom"]:
                reason = "custom wiki article"
            else:
                updates.append(name)
                continue
        if reason:
            skips.append({"item": name, "reason": reason})
    location_updates, pokemon_updates = _plan_find_updates(conn, observations, skips)
    shop_creates, shop_updates = _plan_shop_updates(conn, skips, observations)
    skill_creates, skill_updates, skills_updates = _plan_skill_updates(conn, skips)
    move_creates, move_updates = _plan_move_updates(conn, skips)
    plan = {
        "creates": creates,
        "updates": updates,
        "shop_creates": shop_creates,
        "shop_updates": shop_updates,
        "location_updates": location_updates,
        "pokemon_updates": pokemon_updates,
        "skill_creates": skill_creates,
        "skill_updates": skill_updates,
        "skills_updates": skills_updates,
        "move_creates": move_creates,
        "move_updates": move_updates,
        "skips": skips,
    }
    plan["spoilers"] = _plan_spoilers(conn, plan)
    return plan


def _plan_spoilers(conn, plan: dict) -> dict[str, list[str]]:
    """Pages that still belong to unencountered imported or starter data."""
    spoilers = {key: [] for key in (
        "creates",
        "updates",
        "shop_creates",
        "shop_updates",
        "location_updates",
        "pokemon_updates",
        "skill_creates",
        "skill_updates",
        "skills_updates",
        "move_creates",
        "move_updates",
    )}
    for key in ("creates", "updates"):
        spoilers[key] = [name for name in plan.get(key) or [] if is_spoiler(conn, "item", name)]
    spoilers["pokemon_updates"] = [
        name for name in plan.get("pokemon_updates") or [] if is_spoiler(conn, "pokemon", name)
    ]
    for key in ("skill_creates", "skill_updates"):
        spoilers[key] = [name for name in plan.get(key) or [] if is_spoiler(conn, "skill", name)]
    if plan.get("skills_updates") and any(
        is_spoiler(conn, "skill", record.get("skill") or "") for record in skill_draft_records(conn)
    ):
        spoilers["skills_updates"] = list(plan.get("skills_updates") or [])
    move_titles = {}
    for record in move_catalog(conn):
        title = record.get("wiki_page") or record.get("name") or ""
        move_titles[title.casefold()] = record
        move_titles[(record.get("name") or "").casefold()] = record
    for key in ("move_creates", "move_updates"):
        held = []
        for title in plan.get(key) or []:
            record = move_titles.get(title.casefold()) or {"name": title}
            if not move_known(conn, record):
                held.append(title)
        spoilers[key] = held
    return spoilers


def _plan_move_updates(conn, skips: list) -> tuple[list[str], list[str]]:
    creates = []
    updates = []
    for record in move_catalog(conn):
        title = record.get("wiki_page") or record["name"]
        flags = move_review_flags(record)
        status = wiki_move_status(conn, title, move_page_text(record, record.get("learners")))
        snapshot = cached_item(conn, title)
        reason = ""
        if flags:
            reason = "needs review: " + ", ".join(flags)
        elif status == "unchecked":
            reason = "wiki text has not been checked yet"
        elif status == "custom":
            reason = "custom wiki article"
        elif status == "matches":
            reason = "already matches the wiki"
        elif status == "missing":
            creates.append(title)
            continue
        elif status == "differs":
            if snapshot and snapshot.get("wikitext") and not is_grabber_move_page(snapshot["wikitext"]):
                reason = "custom wiki article"
            else:
                updates.append(title)
                continue
        if reason:
            skips.append({"item": title, "reason": reason})
    return creates, updates


def _plan_skill_updates(conn, skips: list) -> tuple[list[str], list[str], list[str]]:
    records = skill_draft_records(conn)
    if not records:
        return [], [], []
    titles = ["Skills"] + [record["skill"] for record in records]
    refresh_item_snapshots(conn, titles)
    creates = []
    updates = []
    overview = []
    images = skill_draft_images(records)
    snapshot = cached_item(conn, "Skills")
    current = snapshot["wikitext"] if snapshot and snapshot.get("wikitext") else ""
    proposed = skills_page_text(current, records, images) if current else skills_overview_text(conn, records)
    if snapshot is None or snapshot.get("missing") or not current:
        skips.append({"item": "Skills", "reason": "Skills page is not on the wiki"})
    elif proposed.strip() != current.replace("\r\n", "\n").strip():
        overview.append("Skills")
    else:
        skips.append({"item": "Skills", "reason": "already matches the wiki"})
    for record in records:
        title = record["skill"]
        page = cached_item(conn, title)
        text = skill_page_text(record, images.get(title) or "")
        if page is None or page.get("missing") or not (page.get("wikitext") or "").strip():
            creates.append(title)
            continue
        current_text = (page.get("wikitext") or "").replace("\r\n", "\n")
        if not is_grabber_skill_page(current_text):
            skips.append({"item": title, "reason": "custom skill article"})
            continue
        if text.strip() != current_text.strip():
            updates.append(title)
        else:
            skips.append({"item": title, "reason": "already matches the wiki"})
    return creates, updates, overview


def _plan_shop_updates(conn, skips: list, observations: dict | None = None) -> tuple[list[str], list[str]]:
    shops = shop_catalog(conn, observations=observations)
    titles = [shop_wiki_title(store) for store in shops if shop_wiki_title(store)]
    refresh_item_snapshots(conn, titles)
    creates = []
    updates = []
    for store, rows in shops.items():
        title = shop_wiki_title(store)
        if not title or not rows:
            continue
        if not usable_store_name(store):
            skips.append({"item": title, "reason": "shop name looks unfinished"})
            continue
        snapshot = cached_item(conn, title)
        proposed = shop_page_text(store, rows)
        if snapshot is None or snapshot["missing"] or not snapshot["wikitext"]:
            creates.append(title)
            continue
        if is_grabber_shop_page(snapshot["wikitext"]):
            if proposed.strip() != snapshot["wikitext"].replace("\r\n", "\n").strip():
                updates.append(title)
            else:
                skips.append({"item": title, "reason": "already matches the wiki"})
            continue
        skips.append({"item": title, "reason": "existing shop inventory page"})
    return creates, updates


def _plan_find_updates(conn, observations: dict, skips: list) -> tuple[list[str], list[str]]:
    places = [
        place
        for place, entry in observations["locations"].items()
        if entry["pokemon"] or entry["items"] or entry["battle"]
    ]
    species = [
        name
        for name, entry in observations["pokemon"].items()
        if entry["routes"] or entry["battle"] or entry.get("pokedex")
    ]
    refresh_item_snapshots(conn, places + species)
    location_updates = []
    pokemon_updates = []
    for place in places:
        snapshot = cached_item(conn, place)
        if snapshot is None or snapshot["missing"] or not snapshot["wikitext"]:
            skips.append({"item": place, "reason": "location page is not on the wiki"})
            continue
        entry = observations["locations"][place]
        merged = location_update_text(snapshot["wikitext"], place, entry["pokemon"], entry["items"], entry["battle"])
        if merged.strip() != snapshot["wikitext"].strip():
            location_updates.append(place)
    for name in species:
        snapshot = cached_item(conn, name)
        if snapshot is None or snapshot["missing"] or not snapshot["wikitext"]:
            skips.append({"item": name, "reason": "Pokémon page is not on the wiki"})
            continue
        entry = observations["pokemon"][name]
        merged = pokemon_update_text(
            snapshot["wikitext"],
            name,
            entry["routes"],
            entry["battle"],
            entry.get("pokedex"),
            conn,
        )
        if merged.strip() != snapshot["wikitext"].strip():
            pokemon_updates.append(name)
    return location_updates, pokemon_updates


def _wiki_current_text(conn, title: str) -> str:
    snapshot = cached_item(conn, title)
    if snapshot is None:
        return "Wiki text has not been checked yet. Use Wiki → Update wiki pages."
    if snapshot.get("missing") or not (snapshot.get("wikitext") or "").strip():
        return "No current wiki text to show."
    return snapshot.get("wikitext") or "No current wiki text to show."


def publish_page_preview(conn, key: str, title: str, observations: dict | None = None) -> dict:
    """Return the wiki text a publish would write for one planned page."""
    name = " ".join(str(title or "").split())
    kind = str(key or "")
    if not name or kind not in {
        "creates",
        "updates",
        "shop_creates",
        "shop_updates",
        "location_updates",
        "pokemon_updates",
        "skill_creates",
        "skill_updates",
        "skills_updates",
        "move_creates",
        "move_updates",
    }:
        return {}
    observations = observations if observations is not None else find_observations(conn)
    proposed = ""
    if kind in {"creates", "updates"}:
        record = item_record(conn, name)
        row = (observations.get("items") or {}).get(name) or {}
        if not row:
            row = next(
                (
                    item
                    for item_name, item in (observations.get("items") or {}).items()
                    if item_name.casefold() == name.casefold()
                ),
                {},
            )
        snapshot = cached_item(conn, name)
        current = snapshot["wikitext"] if snapshot and not snapshot.get("missing") else ""
        item_type, wiki_category = publish_item_types(record["category"], current if kind == "updates" else "")
        image = item_image_name(name, record["thumbnail"])
        thumb = Path(record["thumbnail"]) if record["thumbnail"] else None
        if thumb and thumb.is_file():
            image = file_name(name)
        proposed = item_page_text(
            name,
            clean_description(record["description"]),
            item_type,
            record["sell_value"],
            record["shops"],
            image,
            wiki_category,
            row.get("found_places") or [],
            row.get("battle_loot") or [],
            item_skill_unlocks(conn, name),
        )
        if kind == "updates":
            proposed = keep_wiki_item_extras(proposed, current)
    elif kind in {"shop_creates", "shop_updates"}:
        store = shop_store_name(name)
        rows = shop_catalog(conn, observations=observations).get(store) or []
        proposed = shop_page_text(store, rows)
    elif kind == "location_updates":
        entry = (observations.get("locations") or {}).get(name) or {"pokemon": [], "items": [], "battle": []}
        snapshot = cached_item(conn, name)
        current = snapshot["wikitext"] if snapshot else ""
        proposed = location_update_text(current, name, entry["pokemon"], entry["items"], entry["battle"])
    elif kind == "pokemon_updates":
        entry = (observations.get("pokemon") or {}).get(name) or {"routes": [], "battle": []}
        snapshot = cached_item(conn, name)
        current = snapshot["wikitext"] if snapshot else ""
        proposed = pokemon_update_text(
            current,
            name,
            entry["routes"],
            entry["battle"],
            entry.get("pokedex"),
            conn,
        )
    elif kind == "skills_updates":
        snapshot = cached_item(conn, "Skills")
        current = snapshot["wikitext"] if snapshot else ""
        records = skill_draft_records(conn)
        proposed = skills_page_text(current, records, skill_draft_images(records))
    elif kind in {"skill_creates", "skill_updates"}:
        records = {record["skill"]: record for record in skill_draft_records(conn)}
        record = records.get(name) or {"skill": name, "unlocks": []}
        proposed = skill_page_text(record, skill_image_name(name, record.get("thumbnail") or ""))
    else:
        record = move_record(conn, name)
        if not record.get("name"):
            for row in move_catalog(conn):
                if (row.get("wiki_page") or row["name"]) == name:
                    record = row
                    break
        proposed = move_page_text(record, record.get("learners"))
    snapshot = cached_item(conn, name)
    raw_current = snapshot["wikitext"] if snapshot and not snapshot.get("missing") else ""
    return {
        "key": kind,
        "title": name,
        "proposed": proposed,
        "current": _wiki_current_text(conn, name),
        "merge": item_merge_choices(raw_current, proposed) if kind in {"creates", "updates"} else [],
    }


def publish_total(plan: dict) -> int:
    """Count the pages a publish plan will write."""
    return sum(
        len(plan.get(key) or [])
        for key in (
            "creates",
            "updates",
            "shop_creates",
            "shop_updates",
            "location_updates",
            "pokemon_updates",
            "skill_creates",
            "skill_updates",
            "skills_updates",
            "move_creates",
            "move_updates",
        )
    )


def _override_text(overrides: dict | None, key: str, title: str) -> str:
    text = str((overrides or {}).get(f"{key}\n{title}") or "")
    return text if text.strip() else ""


def publish_plan(conn, plan: dict, *, dry_run: bool = False, progress=None, overrides: dict | None = None) -> dict:
    """Create or update the planned item pages. Dry-run returns the plan only."""
    if dry_run:
        return {"created": [], "updated": [], "plan": plan}
    saved = load_login()
    if saved is None:
        raise RuntimeError("Sign in with your own wiki editor account before publishing.")
    wiki = Wiki()
    wiki.login(*saved)
    token = wiki.csrf()
    created = []
    updated = []
    shop_created = []
    shop_updated = []
    copyrighted = _copyright_names()
    total = publish_total(plan)
    done = 0

    def note(current: str = "") -> None:
        if progress is not None:
            progress(done, total, current)

    note()
    for name in plan.get("creates") or []:
        note(name)
        token = _publish_one(wiki, conn, name, token, copyrighted, create=True, text_override=_override_text(overrides, "creates", name))
        created.append(name)
        done += 1
        note(name)
    for name in plan.get("updates") or []:
        note(name)
        token = _publish_one(wiki, conn, name, token, copyrighted, create=False, text_override=_override_text(overrides, "updates", name))
        updated.append(name)
        done += 1
        note(name)
    for title in plan.get("shop_creates") or []:
        note(title)
        token = _publish_shop(wiki, conn, title, token, create=True, text_override=_override_text(overrides, "shop_creates", title))
        shop_created.append(title)
        done += 1
        note(title)
    for title in plan.get("shop_updates") or []:
        note(title)
        token = _publish_shop(wiki, conn, title, token, create=False, text_override=_override_text(overrides, "shop_updates", title))
        shop_updated.append(title)
        done += 1
        note(title)
    location_updated = []
    pokemon_updated = []
    observations = find_observations(conn)
    for place in plan.get("location_updates") or []:
        note(place)
        entry = observations["locations"].get(place) or {"pokemon": [], "items": [], "battle": []}
        token = _publish_section(
            wiki,
            conn,
            place,
            lambda current, entry=entry, place=place: location_update_text(
                current, place, entry["pokemon"], entry["items"], entry["battle"]
            ),
            token,
            "Add PokéForce finds to location page",
            text_override=_override_text(overrides, "location_updates", place),
        )
        location_updated.append(place)
        done += 1
        note(place)
    for name in plan.get("pokemon_updates") or []:
        note(name)
        entry = observations["pokemon"].get(name) or {"routes": [], "battle": []}
        token = _publish_section(
            wiki,
            conn,
            name,
            lambda current, entry=entry, name=name: pokemon_update_text(
                current, name, entry["routes"], entry["battle"], entry.get("pokedex"), conn
            ),
            token,
            "Replace Pokémon page with grabber data",
            text_override=_override_text(overrides, "pokemon_updates", name),
        )
        pokemon_updated.append(name)
        done += 1
        note(name)
    skill_created = []
    skill_updated = []
    skills_updated = []
    records = {record["skill"]: record for record in skill_draft_records(conn)}
    uploaded = set()
    for title in (plan.get("skills_updates") or []) + (plan.get("skill_creates") or []) + (plan.get("skill_updates") or []):
        for record in records.values():
            thumb = Path(record.get("thumbnail") or "")
            if record["skill"] in uploaded or not thumb.is_file():
                continue
            if title == "Skills" or title == record["skill"]:
                token = _ensure_skill_icon(wiki, record["skill"], thumb, token)
                uploaded.add(record["skill"])
    for title in plan.get("skills_updates") or []:
        note(title)
        token = _publish_skills_page(wiki, conn, token, text_override=_override_text(overrides, "skills_updates", title))
        skills_updated.append(title)
        done += 1
        note(title)
    for title in plan.get("skill_creates") or []:
        note(title)
        token = _publish_skill_page(wiki, records.get(title) or {"skill": title, "unlocks": []}, token, create=True, text_override=_override_text(overrides, "skill_creates", title))
        skill_created.append(title)
        done += 1
        note(title)
    for title in plan.get("skill_updates") or []:
        note(title)
        token = _publish_skill_page(wiki, records.get(title) or {"skill": title, "unlocks": []}, token, create=False, text_override=_override_text(overrides, "skill_updates", title))
        skill_updated.append(title)
        done += 1
        note(title)
    move_created = []
    move_updated = []
    for title in plan.get("move_creates") or []:
        note(title)
        token = _publish_move_page(wiki, conn, title, token, create=True, text_override=_override_text(overrides, "move_creates", title))
        move_created.append(title)
        done += 1
        note(title)
    for title in plan.get("move_updates") or []:
        note(title)
        token = _publish_move_page(wiki, conn, title, token, create=False, text_override=_override_text(overrides, "move_updates", title))
        move_updated.append(title)
        done += 1
        note(title)
    refresh_item_snapshots(
        conn,
        created + updated + shop_created + shop_updated + location_updated + pokemon_updated + skill_created + skill_updated + skills_updated + move_created + move_updated,
    )
    return {
        "created": created,
        "updated": updated,
        "shop_created": shop_created,
        "shop_updated": shop_updated,
        "location_updated": location_updated,
        "pokemon_updated": pokemon_updated,
        "skill_created": skill_created,
        "skill_updated": skill_updated,
        "skills_updated": skills_updated,
        "move_created": move_created,
        "move_updated": move_updated,
        "plan": plan,
    }


def _publish_move_page(wiki: Wiki, conn, title: str, token: str, *, create: bool, text_override: str = "") -> str:
    record = move_record(conn, title)
    if not record.get("name"):
        for row in move_catalog(conn):
            if (row.get("wiki_page") or row["name"]) == title:
                record = row
                break
    text = text_override or move_page_text(record, record.get("learners"))
    params = {
        "action": "edit",
        "title": title,
        "text": text,
        "summary": "Create move page from grabber data" if create else "Update move page from grabber data",
        "format": "json",
    }
    if create:
        params["createonly"] = "1"
    else:
        params["nocreate"] = "1"
    result, token = _edit_with_retry(wiki, params, token)
    if "error" in result:
        _log({"action": "page", "title": title, "error": result["error"]})
        raise RuntimeError(f"Wiki edit failed for {title}: {result['error']}")
    edit = result.get("edit", {})
    if edit.get("result") != "Success":
        _log({"action": "page", "title": title, "result": edit})
        raise RuntimeError(f"Wiki edit failed for {title}: {edit}")
    _log({"action": "page", "title": title, "result": "Success", "create": create, "move": True})
    time.sleep(2)
    return wiki.csrf()


def _publish_skills_page(wiki: Wiki, conn, token: str, text_override: str = "") -> str:
    snapshot = cached_item(conn, "Skills")
    current = snapshot["wikitext"] if snapshot else ""
    records = skill_draft_records(conn)
    text = text_override or skills_page_text(current, records, skill_draft_images(records))
    params = {
        "action": "edit",
        "title": "Skills",
        "text": text,
        "summary": "Update Skills list from grabber data",
        "format": "json",
        "nocreate": "1",
    }
    result, token = _edit_with_retry(wiki, params, token)
    if "error" in result:
        _log({"action": "page", "title": "Skills", "error": result["error"]})
        raise RuntimeError(f"Wiki edit failed for Skills: {result['error']}")
    edit = result.get("edit", {})
    if edit.get("result") != "Success":
        _log({"action": "page", "title": "Skills", "result": edit})
        raise RuntimeError(f"Wiki edit failed for Skills: {edit}")
    _log({"action": "page", "title": "Skills", "result": "Success"})
    time.sleep(2)
    return wiki.csrf()


def _publish_skill_page(wiki: Wiki, record: dict, token: str, *, create: bool, text_override: str = "") -> str:
    title = record.get("skill") or ""
    text = text_override or skill_page_text(record, skill_image_name(title, record.get("thumbnail") or ""))
    params = {
        "action": "edit",
        "title": title,
        "text": text,
        "summary": "Create skill page from grabber data" if create else "Update skill page from grabber data",
        "format": "json",
    }
    if create:
        params["createonly"] = "1"
    else:
        params["nocreate"] = "1"
    result, token = _edit_with_retry(wiki, params, token)
    if "error" in result:
        _log({"action": "page", "title": title, "error": result["error"]})
        raise RuntimeError(f"Wiki edit failed for {title}: {result['error']}")
    edit = result.get("edit", {})
    if edit.get("result") != "Success":
        _log({"action": "page", "title": title, "result": edit})
        raise RuntimeError(f"Wiki edit failed for {title}: {edit}")
    _log({"action": "page", "title": title, "result": "Success", "create": create, "skill": True})
    time.sleep(2)
    return wiki.csrf()


def _ensure_skill_icon(wiki: Wiki, skill: str, thumb: Path, token: str) -> str:
    filename = skill_file_name(skill)
    existing = wiki.get({
        "action": "query",
        "titles": f"File:{filename}",
        "format": "json",
        "formatversion": "2",
    })
    pages = existing.get("query", {}).get("pages", [])
    if pages and not pages[0].get("missing"):
        return token
    file_text = _skill_file_text(skill, wiki.username)
    result = {}
    for attempt in range(6):
        result = wiki.upload(
            filename,
            thumb,
            file_text,
            f"Upload skill icon for {skill}",
            token,
        )
        error = result.get("error") or {}
        if error.get("code") == "ratelimited":
            time.sleep(30 * (attempt + 1))
            token = wiki.csrf()
            continue
        break
    if "error" in result:
        _log({"action": "upload", "file": filename, "error": result["error"]})
        raise RuntimeError(f"Wiki upload failed for {filename}: {result['error']}")
    upload = result.get("upload", {})
    if upload.get("result") not in {"Success", "Warning"}:
        _log({"action": "upload", "file": filename, "result": upload})
        raise RuntimeError(f"Wiki upload failed for {filename}: {upload}")
    _log({"action": "upload", "file": filename, "result": upload.get("result")})
    time.sleep(2)
    return wiki.csrf()


def _skill_file_text(skill: str, contributor: str = "") -> str:
    license_info = MEDIA_LICENSES["screenshot"]
    author = license_info["author"].format(contributor=contributor or "wiki editor")
    return (
        "== Summary ==\n"
        "{{Information\n"
        f"| Description = In-game skill icon for {skill}, captured during the PokeForce alpha playtest.\n"
        f"| Source = {license_info['source']}\n"
        "| Date = 2026\n"
        f"| Author = {author}\n"
        f"| Permission = {license_info['permission']}\n"
        "}}\n\n"
        "== Licensing ==\n"
        f"{license_info['tag']}\n"
    )


def _publish_shop(wiki: Wiki, conn, title: str, token: str, *, create: bool, text_override: str = "") -> str:
    store = shop_store_name(title)
    rows = shop_catalog(conn).get(store) or []
    text = text_override or shop_page_text(store, rows)
    params = {
        "action": "edit",
        "title": title,
        "text": text,
        "summary": "Create shop inventory from grabber scans" if create else "Update shop inventory from grabber scans",
        "format": "json",
    }
    if create:
        params["createonly"] = "1"
    else:
        params["nocreate"] = "1"
    result, token = _edit_with_retry(wiki, params, token)
    if "error" in result:
        _log({"action": "page", "title": title, "error": result["error"]})
        raise RuntimeError(f"Wiki edit failed for {title}: {result['error']}")
    edit = result.get("edit", {})
    if edit.get("result") != "Success":
        _log({"action": "page", "title": title, "result": edit})
        raise RuntimeError(f"Wiki edit failed for {title}: {edit}")
    _log({"action": "page", "title": title, "result": "Success", "create": create, "shop": True})
    time.sleep(2)
    return wiki.csrf()


def _publish_section(wiki: Wiki, conn, title: str, builder, token: str, summary: str, text_override: str = "") -> str:
    snapshot = cached_item(conn, title)
    current = snapshot["wikitext"] if snapshot else ""
    text = text_override or builder(current)
    if text.strip() == (current or "").strip():
        return token
    params = {
        "action": "edit",
        "title": title,
        "text": text,
        "summary": summary,
        "format": "json",
        "nocreate": "1",
    }
    result, token = _edit_with_retry(wiki, params, token)
    if "error" in result:
        _log({"action": "page", "title": title, "error": result["error"]})
        raise RuntimeError(f"Wiki edit failed for {title}: {result['error']}")
    edit = result.get("edit", {})
    if edit.get("result") != "Success":
        _log({"action": "page", "title": title, "result": edit})
        raise RuntimeError(f"Wiki edit failed for {title}: {edit}")
    _log({"action": "page", "title": title, "result": "Success", "section": "PokéForce"})
    time.sleep(2)
    return wiki.csrf()


def _publish_one(wiki: Wiki, conn, name: str, token: str, copyrighted: set[str], *, create: bool, text_override: str = "") -> str:
    record = item_record(conn, name)
    catalog = {row["item"]: row for row in confirmed_item_catalog(conn)}
    row = catalog.get(name) or {}
    snapshot = cached_item(conn, name)
    current = snapshot["wikitext"] if snapshot and not snapshot.get("missing") else ""
    item_type, wiki_category = publish_item_types(record["category"], current if not create else "")
    image = item_image_name(name, record["thumbnail"])
    thumb = Path(record["thumbnail"]) if record["thumbnail"] else None
    if thumb and thumb.is_file():
        token = _ensure_icon(wiki, name, thumb, record, copyrighted, token)
        image = file_name(name)
    text = text_override or item_page_text(
        name,
        clean_description(record["description"]),
        item_type,
        record["sell_value"],
        record["shops"],
        image,
        wiki_category,
        row.get("found_places") or [],
        row.get("battle_loot") or [],
        item_skill_unlocks(conn, name),
    )
    if not text_override and not create:
        text = keep_wiki_item_extras(text, current)
    params = {
        "action": "edit",
        "title": name,
        "text": text,
        "summary": "Create item stub from grabber data" if create else "Update item page from grabber data",
        "format": "json",
    }
    if create:
        params["createonly"] = "1"
    else:
        params["nocreate"] = "1"
    result, token = _edit_with_retry(wiki, params, token)
    if "error" in result:
        _log({"action": "page", "title": name, "error": result["error"]})
        raise RuntimeError(f"Wiki edit failed for {name}: {result['error']}")
    edit = result.get("edit", {})
    if edit.get("result") != "Success":
        _log({"action": "page", "title": name, "result": edit})
        raise RuntimeError(f"Wiki edit failed for {name}: {edit}")
    _log({"action": "page", "title": name, "result": "Success", "create": create})
    time.sleep(2)
    return wiki.csrf()


def resolve_media_license(saved: str, item: str, copyrighted: set[str] | None = None) -> str:
    """Return the saved wiki media license, or the default for this item icon."""
    key = (saved or "").strip().casefold()
    if key in MEDIA_LICENSES:
        return key
    label_key = MEDIA_LICENSE_BY_LABEL.get((saved or "").strip())
    if label_key:
        return label_key
    copyrighted_fold = {name.casefold() for name in (copyrighted or set())}
    if item.casefold() in copyrighted_fold:
        return "copyright"
    return "screenshot"


def media_license_label(saved: str, item: str, copyrighted: set[str] | None = None) -> str:
    return MEDIA_LICENSES[resolve_media_license(saved, item, copyrighted)]["label"]


def _ensure_icon(wiki: Wiki, name: str, thumb: Path, record: dict, copyrighted: set[str], token: str) -> str:
    filename = file_name(name)
    existing = wiki.get({
        "action": "query",
        "titles": f"File:{filename}",
        "format": "json",
        "formatversion": "2",
    })
    pages = existing.get("query", {}).get("pages", [])
    if pages and not pages[0].get("missing"):
        return token
    license_key = resolve_media_license(record.get("media_license") or "", name, copyrighted)
    file_text = _file_text(name, license_key, wiki.username)
    if "{{Information" not in file_text or MEDIA_LICENSES[license_key]["tag"] not in file_text:
        raise RuntimeError(f"Item icon for {name} is missing the wiki media license text.")
    result = {}
    for attempt in range(6):
        result = wiki.upload(
            filename,
            thumb,
            file_text,
            f"Upload item icon for {name}",
            token,
        )
        error = result.get("error") or {}
        if error.get("code") == "ratelimited":
            time.sleep(30 * (attempt + 1))
            token = wiki.csrf()
            continue
        break
    if "error" in result:
        _log({"action": "upload", "file": filename, "error": result["error"]})
        raise RuntimeError(f"Wiki upload failed for {filename}: {result['error']}")
    upload = result.get("upload", {})
    if upload.get("result") not in {"Success", "Warning"}:
        _log({"action": "upload", "file": filename, "result": upload})
        raise RuntimeError(f"Wiki upload failed for {filename}: {upload}")
    _log({"action": "upload", "file": filename, "result": upload.get("result")})
    time.sleep(2)
    return wiki.csrf()


def _edit_with_retry(wiki: Wiki, params: dict, token: str) -> tuple[dict, str]:
    result = {}
    for attempt in range(6):
        payload = dict(params)
        payload["token"] = token
        result = wiki.post(payload)
        error = result.get("error") or {}
        if error.get("code") == "ratelimited":
            time.sleep(30 * (attempt + 1))
            token = wiki.csrf()
            continue
        return result, token
    return result, token


def copyright_item_names() -> set[str]:
    path = copyright_matches_path()
    if not path.is_file():
        return set()
    rows = json.loads(path.read_text(encoding="utf-8"))
    return {row["item"] for row in rows if isinstance(row, dict) and row.get("item")}


def _copyright_names() -> set[str]:
    return copyright_item_names()


def _file_text(item: str, license_key: str, contributor: str = "") -> str:
    license_info = MEDIA_LICENSES.get((license_key or "").strip().casefold())
    if license_info is None:
        raise RuntimeError(f"Choose a wiki media license before uploading the icon for {item}.")
    author = license_info["author"].format(contributor=contributor or "wiki editor")
    return (
        "== Summary ==\n"
        "{{Information\n"
        f"| Description = In-game item icon for {item}, captured during the PokeForce alpha playtest.\n"
        f"| Source = {license_info['source']}\n"
        "| Date = 2026\n"
        f"| Author = {author}\n"
        f"| Permission = {license_info['permission']}\n"
        "}}\n\n"
        "== Licensing ==\n"
        f"{license_info['tag']}\n"
    )


def _log(event: dict) -> None:
    with publish_log_path().open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")
