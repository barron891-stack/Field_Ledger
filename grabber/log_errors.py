"""Find and correct log rows with bad names, nonsense text, or missing harvest loot."""

from __future__ import annotations

import json
import re
import threading
from difflib import SequenceMatcher, get_close_matches
from functools import lru_cache

from grabber.store import delete_events, set_status, update_event

HARVEST_SKILLS = {
    "mining",
    "foraging",
    "woodcutting",
    "fishing",
    "digging",
    "berry farming",
    "apricorn farming",
    "trim",
}
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9'♂♀.-]*")
_NON_WORD = re.compile(r"[^a-z0-9]+")
_CACHE: dict[str, object] = {}
_NAMES_LOCK = threading.Lock()


def log_error_rows(conn, event_ids=None) -> list:
    """Rows the error check looks at. Reading is quick, so callers can release their lock after."""
    query = (
        "SELECT id, kind, subject, summary, fields_json, status FROM events "
        "WHERE status != 'rejected' AND kind IN ('xp', 'battle', 'tracker')"
    )
    if event_ids is None:
        return conn.execute(query + " ORDER BY id DESC").fetchall()
    ids = sorted({int(event_id) for event_id in event_ids})
    rows = []
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        marks = ",".join("?" for _ in chunk)
        rows.extend(conn.execute(f"{query} AND id IN ({marks})", chunk).fetchall())
    rows.sort(key=lambda row: row["id"], reverse=True)
    return rows


def stored_names(conn) -> tuple[list[str], list[str]]:
    """Item and Pokémon names saved in the database."""
    if isinstance(_CACHE.get("names"), tuple):
        return [], []
    items = [str(row["item"] or "") for row in conn.execute("SELECT item FROM item_info")]
    pokemon = []
    if _table(conn, "pokedex_info"):
        pokemon = [str(row["species"] or "") for row in conn.execute("SELECT species FROM pokedex_info")]
    return items, pokemon


def scan_log_errors(rows, names) -> list[dict]:
    """Find suspected mistakes in rows already read from the database."""
    with _NAMES_LOCK:
        items, pokemon = _build_names(*names)
    issues = []
    for row in rows:
        issues.extend(_row_issues(row, items, pokemon))
    return issues


def issue_event_ids(issue_ids) -> set[int]:
    found = set()
    for issue_id in issue_ids:
        head = str(issue_id).split(":", 1)[0]
        if head.isascii() and head.isdigit():
            found.add(int(head))
    return found


def check_log_errors(conn) -> list[dict]:
    """Return suspected log mistakes. Rejected rows are left out."""
    return scan_log_errors(log_error_rows(conn), stored_names(conn))


def apply_log_errors(conn, db_path, issue_ids: list[str], action: str) -> dict:
    """Auto-fix, delete, or reject the chosen log mistakes."""
    if action not in {"fix", "delete", "reject"}:
        raise ValueError(action)
    wanted = {str(issue_id) for issue_id in issue_ids}
    event_ids = issue_event_ids(wanted)
    items, pokemon = _known_names(conn)
    issues = [
        issue
        for row in log_error_rows(conn, event_ids)
        for issue in _row_issues(row, items, pokemon)
        if issue["id"] in wanted
    ]
    stale = sorted(event_ids - {int(issue["event_id"]) for issue in issues})
    fixed = deleted = rejected = 0
    delete_ids = []
    reject_ids = []
    # Name fixes run first because they can also clear a duplicate loot line.
    issues.sort(key=lambda issue: (issue["kind"] == "duplicate_loot", -len(str(issue.get("found") or ""))))
    for issue in issues:
        if action == "delete":
            delete_ids.append(int(issue["event_id"]))
            continue
        if action == "reject":
            reject_ids.append(int(issue["event_id"]))
            continue
        if action == "fix" and issue.get("can_fix"):
            if _fix_issue(conn, issue):
                fixed += 1
    delete_ids = sorted(set(delete_ids))
    reject_ids = sorted(set(reject_ids) - set(delete_ids))
    if delete_ids:
        delete_events(conn, delete_ids)
        conn.commit()
        deleted = len(delete_ids)
        from grabber.screenshot import drop_unreferenced_pictures

        drop_unreferenced_pictures(conn, db_path.parent / "screenshots")
    if reject_ids:
        set_status(conn, reject_ids, "rejected")
        rejected = len(reject_ids)
    conn.commit()
    return {
        "fixed": fixed,
        "deleted": deleted,
        "rejected": rejected,
        "checked": len(issues),
        "changed_ids": sorted(event_ids),
        "stale_ids": stale,
        "remaining": scan_log_errors(log_error_rows(conn, event_ids), ([], [])),
    }


def touches_harvest_sheet(conn, issue_ids) -> bool:
    """True when any chosen row is an XP row the harvest spreadsheet includes."""
    from grabber.store import player_mode

    statuses = ("raw", "confirmed") if player_mode(conn) else ("confirmed",)
    return any(row["kind"] == "xp" and row["status"] in statuses for row in log_error_rows(conn, issue_event_ids(issue_ids)))


def _row_issues(row, items: dict, pokemon: dict) -> list[dict]:
    fields = _fields(row["fields_json"])
    issues = []
    kind = row["kind"]
    if kind == "xp":
        issues.extend(_item_issues(row, fields, items))
        issues.extend(_harvest_issues(row, fields, items))
        note = str(fields.get("note") or "").strip()
        if note and _nonsense_note(note):
            if _has_loot(fields):
                issues.append(_issue(row, "nonsense", note, "", "This harvest note is garbled. The loot can stay.", True))
            else:
                issues.append(_issue(row, "nonsense", note, "", "This harvest note does not read as a failed harvest.", False))
        issues.extend(_summary_double_names(row, items))
        issues.extend(_duplicate_loot_issues(row, fields))
        issues = _unique(issues)
    elif kind == "battle":
        issues.extend(_battle_issues(row, fields, items, pokemon))
    elif kind == "tracker" and row["subject"] != "Shiny log":
        issues.extend(_species_issue(row, str(row["subject"] or ""), pokemon, "Tracker name"))
    return issues


def _item_issues(row, fields: dict, items: dict) -> list[dict]:
    issues = []
    for name in _item_names(fields):
        fixed = _doubled_item(name, items)
        if fixed:
            issues.append(_issue(row, "double_name", name, fixed, f"{name} repeats the item name.", True))
            continue
        suggestion = _intended(name, items, cutoff=0.9)
        if suggestion and _letters(suggestion) != _letters(name):
            issues.append(_issue(row, "spelling", name, suggestion, f"{name} looks like {suggestion}.", True))
        elif suggestion is None and not _known(name, items):
            if _nonsense_name(name):
                issues.append(_issue(row, "nonsense", name, "", f"{name} is not an item name.", True))
            else:
                issues.append(_issue(row, "spelling", name, "", f"{name} is not a known item.", False))
    return _unique(issues)


def _harvest_issues(row, fields: dict, items: dict) -> list[dict]:
    skill = str(fields.get("skill") or row["subject"] or "").strip()
    if skill.casefold() not in HARVEST_SKILLS:
        return []
    if _has_loot(fields):
        return _guessed_crop_issues(row, fields, skill)
    if str(fields.get("note") or "").strip():
        return []
    summary = str(row["summary"] or "")
    recovered = _loot_from_summary(f"{summary} {fields.get('action') or ''}", items, str(fields.get("target") or ""))
    if recovered:
        return [_issue(row, "missing_item", skill, recovered, f"{skill} summary names {recovered}, but the item is not attached.", True)]
    if _planting_only(f"{summary} {fields.get('action') or ''}"):
        return []
    return [_issue(row, "missing_item", skill, "", f"{skill} gained XP with no attached item.", False)]


def _guessed_crop_issues(row, fields: dict, skill: str) -> list[dict]:
    """Catch a crop an earlier check attached to a planting, watering, or failed farm action."""
    summary = str(row["summary"] or "")
    loot = str(fields.get("loot") or "").strip()
    item = str(fields.get("item") or "").strip()
    drops = fields.get("drops") or []
    if (
        not item
        or "," in item
        or fields.get("verb")
        or len(drops) > 1
        or "On screen:" not in summary
        or not re.fullmatch(rf"You gathered \d+ {re.escape(item)}\.", loot)
        or loot in summary
    ):
        return []
    text = f"{summary} {fields.get('action') or ''}"
    care = _FARM_CARE.search(text)
    if not care or not _planting_only(text):
        return []
    return [_issue(
        row, "wrong_item", item, f"Remove the attached {item} and keep the XP row",
        f"{skill} has {item} attached, but the screen said \"{care.group(0)}\", which gives no crop.", True,
    )]


_LOOT_LINE = re.compile(r"\bYou ([A-Za-z]+) (\d[\d,]*)(?: x)?\s+([^.\n]*?)\s*\.(?=\s|$) ?")


def _line_key(quantity, item) -> tuple[str, str]:
    return (str(quantity if quantity is not None else "").replace(",", "").strip(), _norm(str(item or "")))


def _loot_groups(fields: dict, summary: str) -> list[list[tuple[tuple[str, str], str]]]:
    """Loot lines as saved in the drops, in the loot text, and in the summary."""
    groups = [[(_line_key(drop.get("quantity"), drop.get("item")), str(drop.get("item") or "").strip())
               for drop in fields.get("drops") or [] if isinstance(drop, dict)]]
    for text in (str(fields.get("loot") or ""), summary or ""):
        groups.append([(_line_key(qty, item), item) for _verb, qty, item in _LOOT_LINE.findall(text)])
    return groups


def _mixed_loot(fields: dict, summary: str) -> list[str]:
    """Items that have loot lines with different amounts in the same entry."""
    mixed: dict[str, str] = {}
    for group in _loot_groups(fields, summary):
        amounts: dict[str, tuple[str, list[str]]] = {}
        for (quantity, key), item in group:
            if key:
                seen = amounts.setdefault(key, (item, []))[1]
                if quantity not in seen:
                    seen.append(quantity)
        for key, (item, seen) in amounts.items():
            if len(seen) > 1:
                mixed.setdefault(key, f"{item} ({' and '.join(amount or '?' for amount in seen)})")
    return list(mixed.values())


def _duplicate_loot(fields: dict, summary: str) -> list[str]:
    """Labels of loot lines stored or written more than once."""
    repeats: dict[tuple[str, str], str] = {}
    for group in _loot_groups(fields, summary):
        seen: dict[tuple[str, str], str] = {}
        for key, item in group:
            if not key[1]:
                continue
            if key in seen:
                repeats.setdefault(key, f"{key[0]} {seen[key]}".strip())
            seen.setdefault(key, item)
    return list(repeats.values())


def _duplicate_loot_issues(row, fields: dict) -> list[dict]:
    summary = str(row["summary"] or "")
    issues = []
    repeats = _duplicate_loot(fields, summary)
    if repeats:
        found = ", ".join(repeats)
        issues.append(_issue(row, "duplicate_loot", found, f"Keep one line for {found}",
                             f"The loot line for {found} is listed more than once.", True))
    mixed = _mixed_loot(fields, summary)
    if mixed:
        found = ", ".join(mixed)
        issue = _issue(row, "duplicate_loot", found, "",
                       f"{found} is listed more than once with different amounts.", False)
        issue["can_edit"] = True
        issues.append(issue)
    return issues


def _unique_loot_lines(text: str, preferred: str = "") -> str:
    """Drop repeated loot lines, preferring the wording saved with the drops."""
    chosen: dict[tuple[str, str], int] = {}
    for match in _LOOT_LINE.finditer(text):
        key = _line_key(match.group(2), match.group(3))
        if key not in chosen:
            chosen[key] = match.start()
        elif preferred and match.group(0).strip() in preferred:
            earlier = _LOOT_LINE.match(text, chosen[key])
            if earlier and earlier.group(0).strip() not in preferred:
                chosen[key] = match.start()

    def keep(match):
        key = _line_key(match.group(2), match.group(3))
        if not key[1]:
            return ""  # A loot line with no item name.
        return match.group(0) if chosen[key] == match.start() else ""

    return _LOOT_LINE.sub(keep, text).strip()


def _remove_duplicate_loot(fields: dict, summary: str) -> tuple[dict, str]:
    updated = dict(fields)
    drops = updated.get("drops") or []
    kept, seen = [], set()
    for drop in drops:
        if isinstance(drop, dict) and _norm(str(drop.get("item") or "")):
            key = _line_key(drop.get("quantity"), drop.get("item"))
            if key in seen:
                continue
            seen.add(key)
        kept.append(drop)
    if len(kept) != len(drops):
        updated["drops"] = kept
        names = [str(drop.get("item") or "") for drop in kept if isinstance(drop, dict)]
        updated["item"] = ", ".join(names)
        if len(kept) == 1:
            updated["quantity"] = kept[0].get("quantity")
    loot = _unique_loot_lines(str(updated.get("loot") or ""))
    if "loot" in updated:
        updated["loot"] = loot
    return updated, _unique_loot_lines(summary, loot)


def _battle_issues(row, fields: dict, items: dict, pokemon: dict) -> list[dict]:
    issues = []
    subject = str(row["subject"] or "").strip()
    species_row = bool(fields.get("caught") or fields.get("item") or fields.get("post_battle"))
    if subject:
        if species_row and not fields.get("post_battle"):
            issues.extend(_species_issue(row, subject, pokemon, "Battle name"))
        elif fields.get("post_battle"):
            issues.extend(_item_issues(row, {"item": subject}, items))
        else:
            suggestion = _intended(subject, pokemon)
            if suggestion and _letters(suggestion) != _letters(subject):
                issues.append(_issue(row, "spelling", subject, suggestion, f"{subject} looks like {suggestion}.", True))
            elif suggestion is None and _nonsense_name(subject):
                issues.append(_issue(row, "nonsense", subject, "", f"{subject} is not a Pokémon name.", False))
    for key in ("species", "thief"):
        name = str(fields.get(key) or "").strip()
        if name and name != subject:
            issues.extend(_species_issue(row, name, pokemon, "Battle name"))
    for key in ("wild_seen", "wild_species"):
        for name in fields.get(key) or []:
            issues.extend(_species_issue(row, str(name or ""), pokemon, "Wild Pokémon"))
    item = str(fields.get("item") or "").strip()
    if item:
        issues.extend(_item_issues(row, {"item": item}, items))
        from grabber.confirm_match import large_battle_drop

        if large_battle_drop(fields):
            amount = f"{fields['quantity']} {item}"
            issues.append(_issue(row, "large_drop", amount, "", f"{amount} is an unusually large drop for one battle.", False))
    return _unique(issues)


def _species_issue(row, name: str, pokemon: dict, label: str) -> list[dict]:
    name = name.strip()
    if not name:
        return []
    suggestion = _intended(name, pokemon)
    if suggestion and _letters(suggestion) != _letters(name):
        return [_issue(row, "spelling", name, suggestion, f"{label} {name} looks like {suggestion}.", True)]
    if suggestion is None and _gender_forms(name, pokemon):
        return [_issue(row, "spelling", name, "", f"{label} {name} does not say which form.", False)]
    if suggestion is None and not _known(name, pokemon):
        subject = str(row["subject"] or "")
        can_fix = _letters(subject) != _letters(name)
        return [_issue(row, "nonsense", name, "", f"{label} {name} is not a Pokémon name.", can_fix)]
    return []


def _fix_issue(conn, issue: dict) -> bool:
    row = conn.execute(
        "SELECT id, subject, summary, fields_json, evidence FROM events WHERE id = ?",
        (int(issue["event_id"]),),
    ).fetchone()
    if row is None:
        return False
    fields = _fields(row["fields_json"])
    subject = row["subject"] or ""
    summary = row["summary"] or ""
    found = str(issue.get("found") or "")
    suggestion = str(issue.get("suggestion") or "")
    if issue["kind"] == "duplicate_loot":
        if not _duplicate_loot(fields, summary):
            return False
        fields, summary = _remove_duplicate_loot(fields, summary)
    elif issue["kind"] == "wrong_item":
        fields.update({"item": None, "quantity": None, "verb": None, "drops": [], "loot": ""})
    elif issue["kind"] == "missing_item" and suggestion:
        quantity = _summary_quantity(summary, suggestion) or fields.get("quantity") or 1
        fields["item"] = suggestion
        fields["quantity"] = quantity
        fields["loot"] = fields.get("loot") or f"You gathered {quantity} {suggestion}."
        fields["drops"] = fields.get("drops") or [{"item": suggestion, "quantity": quantity, "verb": "gathered"}]
        if suggestion not in re.sub(r"\bTarget:\s*[^.\n]+\.?", "", summary, flags=re.I):
            place = re.search(r"\s*Found at (?:(?:Mt|Mr|St)\.|S\.S\.|[^.])*\.\s*$", summary)
            if place:
                summary = f"{summary[:place.start()]} {fields['loot']} {place.group(0).strip()}".strip()
            else:
                summary = f"{summary} {fields['loot']}".strip()
    elif issue["kind"] == "nonsense" and found:
        if str(fields.get("note") or "") == found and _has_loot(fields):
            fields["note"] = ""
            summary = _drop_summary_name(summary, found)
        else:
            fields = _drop_name(fields, found)
            fields = _drop_item(fields, found)
            summary = _drop_summary_name(summary, found)
            if _letters(subject) == _letters(found):
                return False
    elif suggestion:
        subject = _replace_name(subject, found, suggestion)
        summary = _replace_name(summary, found, suggestion)
        fields = _replace_fields(fields, found, suggestion)
        if fields.get("drops") and _duplicate_loot(fields, summary):
            fields, summary = _remove_duplicate_loot(fields, summary)
    else:
        return False
    update_event(conn, int(row["id"]), subject=subject, summary=summary, fields=fields, evidence=row["evidence"])
    return True


def _known_names(conn) -> tuple[dict, dict]:
    cached = _CACHE.get("names")
    if isinstance(cached, tuple):
        return cached
    names = stored_names(conn)
    with _NAMES_LOCK:
        return _build_names(*names)


def _build_names(stored_items, stored_pokemon) -> tuple[dict, dict]:
    cached = _CACHE.get("names")
    if isinstance(cached, tuple):
        return cached
    items = {}
    pokemon = {}
    try:
        from grabber.item_pack import _item_name
        from grabber.pfck import load_entry, read_pack

        data, entries = read_pack()
        for entry in entries:
            name = entry["name"]
            if name.startswith("definitions/0/"):
                record = load_entry(data, entry)
                if isinstance(record, dict):
                    item = _item_name(record)
                    if item:
                        items[_norm(item)] = item
            elif name.startswith("definitions/26/species/"):
                record = load_entry(data, entry)
                if isinstance(record, dict) and record.get("name"):
                    species = str(record["name"]).strip()
                    pokemon[_norm(species)] = species
    except (OSError, ValueError, RuntimeError):
        pass
    pack_items = dict(items)
    for stored in stored_items:
        item = stored.strip()
        if not item or len(_letters(item)) < 3:
            continue
        key = _norm(item)
        if key in pack_items:
            continue
        close = _intended(item, pack_items, cutoff=0.9) if pack_items else None
        if close and _letters(close) != _letters(item):
            continue
        items.setdefault(key, item)
    for stored in stored_pokemon:
        species = stored.strip()
        if species:
            pokemon.setdefault(_norm(species), species)
    # Build the matching indexes now, while other callers wait on _NAMES_LOCK.
    _index(items)
    _index(pokemon)
    pair = (items, pokemon)
    _CACHE["names"] = pair
    return pair


def _index(known: dict) -> dict:
    """Precomputed spellings and remembered matches for one set of known names."""
    indexes = _CACHE.setdefault("indexes", {})
    index = indexes.get(id(known))
    if index is not None and index["known"] is known and index["size"] == len(known):
        return index
    families: dict[str, list[str]] = {}
    for candidate in known:
        cut = candidate.find(" ")
        while cut >= 0:
            families.setdefault(candidate[:cut], []).append(candidate)
            cut = candidate.find(" ", cut + 1)
    doubled: dict[str, str] = {}
    endings: dict[str, list[tuple[str, str, str]]] = {}
    for item in known.values():
        words = item.split()
        if not words:
            continue
        tail = words[-1]
        twice = f"{item} {tail}"
        doubled.setdefault(twice.casefold(), item)
        if len(_letters(item)) >= 3:
            endings.setdefault(f"{tail} {tail}".casefold(), []).append((twice, twice.casefold(), item))
    index = {
        "known": known,
        "size": len(known),
        "keys": list(known),
        "ocr": [(candidate, _ocr(candidate)) for candidate in known],
        "families": families,
        "doubled": doubled,
        "endings": endings,
        "matches": {},
    }
    indexes[id(known)] = index
    return index


def _intended(name: str, known: dict, cutoff: float = 0.8) -> str | None:
    key = _norm(name)
    if not key:
        return None
    if key in known:
        return known[key]
    index = _index(known)
    memo = index["matches"]
    if (key, cutoff) not in memo:
        memo[(key, cutoff)] = _closest(key, known, index, cutoff)
    return memo[(key, cutoff)]


def _closest(key: str, known: dict, index: dict, cutoff: float) -> str | None:
    for prefix in ("bronze ", "silver ", "gold "):
        if key.startswith(prefix) and key[len(prefix):] in known:
            return known[key[len(prefix):]]
    if len(index["families"].get(key, ())) > 1:
        return None
    folded = _ocr(key)
    matches = get_close_matches(key, index["keys"], n=1, cutoff=cutoff)
    if matches and SequenceMatcher(None, key, matches[0]).ratio() >= cutoff:
        return known[matches[0]]
    if len(key) >= 4:
        prefixed = [candidate for candidate, spelled in index["ocr"] if candidate.startswith(key) or spelled.startswith(folded)]
        if len(prefixed) == 1:
            return known[prefixed[0]]
    if len(folded) < 4:
        return None
    floor = cutoff if cutoff >= 0.9 else 0.74
    # Scores below this cannot be the winner or a runner-up close enough to block it.
    lowest = floor - 0.11
    matcher = SequenceMatcher()
    matcher.set_seq1(folded)
    scored = []
    for candidate, spelled in index["ocr"]:
        if 2.0 * min(len(folded), len(spelled)) / (len(folded) + len(spelled)) < lowest:
            continue
        matcher.set_seq2(spelled)
        if matcher.quick_ratio() >= lowest:
            ratio = matcher.ratio()
            if ratio >= lowest:
                scored.append((ratio, candidate))
    scored.sort(reverse=True)
    if scored:
        best, second = scored[0], scored[1] if len(scored) > 1 else (0.0, "")
        if best[0] >= floor and best[0] - second[0] >= 0.1:
            return known[best[1]]
    return None


def _doubled_item(name: str, items: dict) -> str:
    parts = name.split()
    if len(parts) < 2:
        return ""
    shorter = " ".join(parts[:-1])
    if parts[-1].casefold() == parts[-2].casefold() and _norm(shorter) in items:
        return items[_norm(shorter)]
    return _index(items)["doubled"].get(name.casefold(), "")


def _loot_from_summary(summary: str, items: dict, crop: str = "") -> str:
    found = ""
    if _planting_only(summary):
        return ""
    folded = summary.casefold()
    if re.search(r"\bYou (?:mined|chopped|foraged|fished|caught|gathered|gather|hooked|dug)\b", summary, re.I):
        for key, name in items.items():
            if key and len(name) > len(found) and key in folded:
                found = name
        if found:
            return found
    target = re.search(r"\bTarget:\s*([^.\n]+)", summary or "", re.I)
    crop = target.group(1) if target else crop
    if crop and (re.search(r"You gather", summary or "", re.I) or _SPENT_PLANT.search(summary or "")):
        wanted = _norm(crop)
        if wanted in items:
            return items[wanted]
    return ""


def _nonsense_name(name: str) -> bool:
    text = name.strip()
    if len(text) <= 2:
        return True
    letters = sum(ch.isalpha() for ch in text)
    return letters < 3 or bool(re.search(r"[^A-Za-z0-9' .\-♂♀]", text))


def _nonsense_note(note: str) -> bool:
    text = " ".join(note.split())
    if re.search(r"[^A-Za-zÀ-ÿ0-9\s.,!?'’\-]", text):
        return True
    low = text.casefold()
    if low.startswith(("the ", "your ", "you ", "a ", "an ", "rain ", "bird ", "bug ", "spores ")):
        return False
    return True


def _has_loot(fields: dict) -> bool:
    return bool(_item_names(fields) or str(fields.get("loot") or "").strip())


def _item_names(fields: dict) -> list[str]:
    found = []
    for drop in fields.get("drops") or []:
        if isinstance(drop, dict) and str(drop.get("item") or "").strip():
            found.append(str(drop["item"]).strip())
    item = str(fields.get("item") or "").strip()
    parts = [part.strip() for part in item.split(",") if part.strip()] if "," in item else ([item] if item else [])
    for part in parts:
        if part not in found:
            found.append(part)
    return found


def _replace_fields(fields: dict, found: str, suggestion: str) -> dict:
    updated = dict(fields)
    for key, value in list(updated.items()):
        if isinstance(value, str):
            updated[key] = _replace_name(value, found, suggestion)
        elif isinstance(value, list):
            updated[key] = [
                _replace_name(item, found, suggestion) if isinstance(item, str)
                else ({**item, "item": _replace_name(str(item.get("item") or ""), found, suggestion)} if isinstance(item, dict) else item)
                for item in value
            ]
    return updated


def _summary_double_names(row, items: dict) -> list[dict]:
    summary = str(row["summary"] or "")
    folded = summary.casefold()
    found = []
    for ending, group in _index(items)["endings"].items():
        if ending not in folded:
            continue
        for doubled, needle, item in group:
            start = folded.find(needle)
            if start < 0:
                continue
            before = folded[start - 1] if start else " "
            after_at = start + len(needle)
            after = folded[after_at] if after_at < len(folded) else " "
            if not before.isalpha() and not after.isalpha():
                found.append((doubled, item))
    found.sort(key=lambda pair: len(pair[0]), reverse=True)
    kept = []
    issues = []
    for doubled, item in found:
        if any(doubled.casefold() in longer.casefold() for longer in kept):
            continue
        kept.append(doubled)
        issues.append(_issue(row, "double_name", doubled, item, f"{doubled} repeats the item name.", True))
    return issues


_FARM_CARE = re.compile(
    r"Seed planted|Plot watered|Current stress is relieved|Plant cleared|ready for a new seed|No crop this time",
    re.I,
)


# Text from the panel of a plant that has already been harvested.
_SPENT_PLANT = re.compile(
    r"Harvest complete|plant is spent|\bspent\W{0,4}Watered|(?:On screen:|^)\s*spent\b|Tier\s*\d+\W{0,3}Planting lev",
    re.I,
)


# Help text that stays on a growing plant's panel. It does not report a harvest.
_FARM_HELP = re.compile(r"You gather (?:one|\w+) items?\.?", re.I)


def _planting_only(summary: str) -> bool:
    """True when a farming action that gives no loot explains the XP.

    Standing panel labels such as "No usable items in your bag" do not count. Care messages
    stay on screen for a while, so beside a spent plant they are left over from an earlier action.
    """
    text = _FARM_HELP.sub("", summary or "")
    if re.search(r"You (?:gather|gathered|foraged|mined|chopped|fished|dug)", text, re.I) or _SPENT_PLANT.search(text):
        return False
    return bool(_FARM_CARE.search(text))


def _summary_quantity(summary: str, item: str) -> int:
    match = re.search(rf"You \w+ (\d+)(?: x)? {re.escape(item)}", summary or "", re.I)
    return int(match.group(1)) if match else 0


def _gender_forms(name: str, known: dict) -> list[str]:
    return _index(known)["families"].get(_norm(name), [])


def _ocr(text: str) -> str:
    folded = _norm(text).replace("0", "o").replace("1", "l").replace("5", "s")
    if folded.startswith("i "):
        folded = folded[2:]
    return folded


def _drop_item(fields: dict, found: str) -> dict:
    updated = dict(fields)
    drops = updated.get("drops")
    if isinstance(drops, list):
        updated["drops"] = [
            drop for drop in drops
            if not (isinstance(drop, dict) and _letters(str(drop.get("item") or "")) == _letters(found))
        ]
    names = [str(drop.get("item") or "") for drop in updated.get("drops") or [] if isinstance(drop, dict)]
    if names:
        updated["item"] = ", ".join(names)
    elif _letters(str(updated.get("item") or "")) == _letters(found):
        updated["item"] = ""
    loot = str(updated.get("loot") or "")
    if loot and found.casefold() in loot.casefold() and names:
        kept = [part.strip() for part in re.split(r"(?<=\.)\s+", loot) if part.strip() and found.casefold() not in part.casefold()]
        updated["loot"] = " ".join(kept)
    return updated


def _drop_name(fields: dict, found: str) -> dict:
    updated = dict(fields)
    for key in ("wild_seen", "wild_species"):
        names = updated.get(key)
        if isinstance(names, list):
            updated[key] = [name for name in names if _letters(str(name)) != _letters(found)]
    return updated


def _drop_summary_name(summary: str, found: str) -> str:
    text = re.sub(rf"(?<![A-Za-z]){re.escape(found)},?\s*", "", summary, flags=re.IGNORECASE)
    text = text.replace(", .", ".").replace(" ,", ",")
    return " ".join(text.split())


def _replace_name(text: str, found: str, suggestion: str) -> str:
    if not text or not found:
        return text
    pattern = rf"(?<![A-Za-z]){re.escape(found)}(?![A-Za-z])"
    if suggestion.casefold().startswith(found.casefold()) and len(suggestion) > len(found):
        tail = suggestion[len(found):]
        pattern = rf"(?<![A-Za-z]){re.escape(found)}(?!{re.escape(tail)})(?![A-Za-z])"
    return re.sub(pattern, suggestion, text, flags=re.IGNORECASE)


def _issue(row, kind: str, found: str, suggestion: str, detail: str, can_fix: bool) -> dict:
    labels = {
        "spelling": "Spelling",
        "double_name": "Double name",
        "nonsense": "Nonsense",
        "missing_item": "Missing item",
        "wrong_item": "Wrong item",
        "duplicate_loot": "Duplicate loot",
        "large_drop": "Large drop",
    }
    return {
        "id": f"{row['id']}:{kind}:{found}",
        "event_id": int(row["id"]),
        "status": row["status"],
        "kind": kind,
        "label": labels[kind],
        "found": found,
        "suggestion": suggestion,
        "detail": detail,
        "summary": row["summary"] or "",
        "can_fix": can_fix,
    }


def _unique(issues: list[dict]) -> list[dict]:
    seen = set()
    kept = []
    for issue in issues:
        if issue["id"] in seen:
            continue
        seen.add(issue["id"])
        kept.append(issue)
    return kept


def _known(name: str, known: dict) -> bool:
    return _norm(name) in known


def _norm(text: str) -> str:
    return _normalize(text or "")


@lru_cache(maxsize=50000)
def _normalize(text: str) -> str:
    text = text.replace("é", "e").replace("É", "e")
    text = text.replace("♂", " m").replace("♀", " f").replace("'", "")
    text = _NON_WORD.sub(" ", text.casefold())
    return " ".join(text.split())


def _letters(text: str) -> str:
    return _norm(text)


def _fields(raw: str | None) -> dict:
    try:
        fields = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return fields if isinstance(fields, dict) else {}


def _table(conn, name: str) -> bool:
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone()
    return row is not None
