"""Flag item names and descriptions that still need a look before wiki publish."""

from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache

from grabber.national_dex import NATIONAL_DEX
from grabber.pokedex import format_wiki_dex_number, pokedex_has_data
from grabber.pokemon_lexicon import ABILITIES, MOVES, TYPES
from grabber.store import get_setting, set_setting

STATE_LINE = re.compile(
    r"^(Durability:|Attachments$|Reel:|Lure:|Bait:)",
    re.IGNORECASE,
)
OCR_WORDS = re.compile(
    r"\b(doesnt|dont|cant|wont|isnt|wasnt|Berryes|Berrye|pam)\b",
    re.IGNORECASE,
)
JUNK_NAME = re.compile(r"^(300|Bronze x|BronzeBar|Medicinal)$", re.IGNORECASE)
ODD_NAME = re.compile(r"[^\w .()'’+-]", re.UNICODE)
DECLINED_MOVE_FIXES_KEY = "declined_move_fixes"
_TM_NAME = re.compile(r"^(TM|HM)\b", re.IGNORECASE)
_SENTENCE = re.compile(r"[.!?;:\n]+")
_MOVE_WORD = re.compile(r"[A-Za-z][A-Za-z'’.\-]*")
_COMMON_ITEM_WORDS = {
    "attack",
    "attracts",
    "bitter",
    "block",
    "blocks",
    "bronze",
    "catch",
    "confused",
    "confusion",
    "defense",
    "dive",
    "fishing",
    "flash",
    "found",
    "fresh",
    "ground",
    "heal",
    "item",
    "natural",
    "orange",
    "poison",
    "powder",
    "power",
    "recover",
    "recovered",
    "refresh",
    "refreshing",
    "restore",
    "shard",
    "silver",
    "single",
    "species",
    "stone",
    "strength",
    "tackle",
    "thunder",
    "toxic",
    "turns",
}


def clean_description(text: str) -> str:
    """Join tooltip lines the same way a published item page does."""
    lines = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or STATE_LINE.match(line):
            continue
        lines.append(line)
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def item_review_flags(
    name: str,
    description: str,
    *,
    has_thumbnail: bool = True,
    declined_moves: set[str] | None = None,
    check_moves: bool = False,
) -> list[str]:
    """Return short reasons this item still needs a look."""
    flags: list[str] = []
    item = (name or "").strip()
    desc = description or ""
    if not item:
        flags.append("blank name")
    elif item[:1].islower():
        flags.append("name starts lowercase")
    if JUNK_NAME.match(item):
        flags.append("junk name")
    if item and ODD_NAME.search(item):
        flags.append("odd characters in name")
    if not desc.strip():
        flags.append("missing description")
    if not has_thumbnail:
        flags.append("missing thumbnail")
    if desc.strip():
        if _mid_sentence_break(desc):
            flags.append("description split mid-sentence")
        last = desc.strip().splitlines()[-1].strip()
        if last and not last.endswith((".", "!", "?")):
            flags.append("missing final punctuation")
        if any(STATE_LINE.match(line.strip()) for line in desc.splitlines()):
            flags.append("leftover durability or attachment line")
        if OCR_WORDS.search(desc):
            flags.append("possible OCR typo")
        if re.search(r"Iron Reel", desc, re.IGNORECASE):
            flags.append("leftover reel line")
        if re.match(r"^o\s", desc.strip()):
            flags.append("stray leading letter")
        if "  " in desc:
            flags.append("double space")
    if check_moves:
        for issue in misspelled_item_moves(item, desc, declined_moves):
            flags.append(_wrong_name_flag("move", issue["word"], _MOVE_NAMES))
    return flags


_TYPE_SET = {name.casefold() for name in TYPES}
_ABILITY_SET = {name.casefold() for name in ABILITIES}
_MOVE_SET = {name.casefold() for name in MOVES}
_SPECIES_SET = {name.casefold() for name in NATIONAL_DEX}
_SPECIES_SET.update({"nidoranm", "nidoran-m", "nidoran m", "nidoranf", "nidoran-f", "nidoran f"})
_MOVE_NAMES = list(MOVES)
_ABILITY_NAMES = list(ABILITIES)
_SPECIES_NAMES = list(NATIONAL_DEX)
_JUNK_TEXT = re.compile(r"[^\w\s.'’éÉ♀♂/%:+,\-—–()]", re.UNICODE)
_WORD = re.compile(r"[A-Za-z][A-Za-z'’.\-]*")
_STAT_KEYS = ("hp", "attack", "defense", "spatk", "spdef", "speed")


_MOVE_CATEGORIES = {"physical", "special", "status"}


def move_review_flags(record: dict | None, *, check_spelling: bool = False) -> list[str]:
    """Return short reasons this move still needs a look."""
    flags: list[str] = []
    details = record if isinstance(record, dict) else {}
    name = " ".join(str(details.get("name") or "").split())
    move_type = " ".join(str(details.get("type") or "").split())
    category = " ".join(str(details.get("category") or "").split())
    description = str(details.get("description") or "")
    if not name:
        flags.append("blank name")
    elif name[:1].islower():
        flags.append("name starts lowercase")
    if name and ODD_NAME.search(name):
        flags.append("odd characters in name")
    if check_spelling and name and name.casefold() not in _MOVE_SET:
        close = _closest_name(name, _MOVE_NAMES)
        if close:
            flags.append(f"move looks like {close}: {name}")
    if not move_type:
        flags.append("missing type")
    elif move_type.casefold() not in _TYPE_SET:
        flags.append("type is not a real type")
    if not category:
        flags.append("missing category")
    elif category.casefold() not in _MOVE_CATEGORIES:
        flags.append("category is not Physical, Special, or Status")
    if details.get("pp") in (None, ""):
        flags.append("missing PP")
    if details.get("priority") in (None, ""):
        flags.append("missing priority")
    if not description.strip():
        flags.append("missing description")
    elif description.strip():
        last = description.strip().splitlines()[-1].strip()
        if last and not last.endswith((".", "!", "?")):
            flags.append("missing final punctuation")
        if "  " in description:
            flags.append("double space")
        if OCR_WORDS.search(description):
            flags.append("possible OCR typo")
    if details.get("in_pack") is False:
        flags.append("missing from game pack")
    changed = details.get("pack_diff") or []
    if changed:
        flags.append("game pack differs: " + ", ".join(changed))
    return flags


def pokemon_review_flags(
    species: str,
    dex_number: str,
    record: dict | None,
    *,
    declined_moves: set[str] | None = None,
    check_moves: bool = False,
    check_spelling: bool = False,
) -> list[str]:
    """Return short reasons this Pokémon still needs a look."""
    flags: list[str] = []
    name = " ".join(str(species or "").split())
    assigned = format_wiki_dex_number(dex_number)
    declined = {word.casefold() for word in (declined_moves or set())}
    if not assigned:
        flags.append("no Pokédex number")
    if check_spelling and name and _looks_wrong_name(name, _SPECIES_SET, _SPECIES_NAMES):
        flags.append(_wrong_name_flag("species", name, _SPECIES_NAMES))
    pokedex = record if isinstance(record, dict) else {}
    if not pokedex_has_data(pokedex):
        return flags
    scanned = format_wiki_dex_number(pokedex.get("dex_number") or "")
    if not scanned:
        flags.append("Pokédex scan has no number")
    elif assigned and scanned != assigned:
        flags.append(f"Pokédex number {scanned} does not match {assigned}")
    _flag_types(flags, pokedex.get("types") or "")
    _flag_category(flags, pokedex.get("category") or "")
    if check_spelling:
        for key, label in (("ability", "ability"), ("ability2", "ability"), ("hidden_ability", "hidden ability")):
            value = " ".join(str(pokedex.get(key) or "").split())
            if value and _looks_wrong_name(value, _ABILITY_SET, _ABILITY_NAMES):
                flags.append(_wrong_name_flag(label, value, _ABILITY_NAMES))
    _flag_stats(flags, pokedex)
    _flag_description(flags, pokedex.get("description") or "")
    if check_moves:
        moves = pokedex.get("moves") or {}
        for row in list(moves.get("level_up") or []) + list(moves.get("tm") or []):
            if not isinstance(row, dict):
                continue
            move = " ".join(str(row.get("move") or "").split())
            if move and move.casefold() not in declined and _looks_wrong_name(move, _MOVE_SET, _MOVE_NAMES):
                flags.append(_wrong_name_flag("move", move, _MOVE_NAMES))
    for row in pokedex.get("evolution") or []:
        if not isinstance(row, dict):
            continue
        if check_spelling:
            for key in ("from", "to"):
                value = " ".join(str(row.get(key) or "").split())
                if value and _looks_wrong_name(value, _SPECIES_SET, _SPECIES_NAMES):
                    flags.append(_wrong_name_flag("evolution", value, _SPECIES_NAMES))
        condition = " ".join(str(row.get("condition") or "").split())
        if condition and _has_junk(condition):
            flags.append(f"evolution condition looks wrong: {condition}")
    return _unique_flags(flags)


def misspelled_pokemon_moves(record: dict | None, declined_moves: set[str] | None = None) -> list[dict]:
    """Return scanned moves that are not in the move list."""
    declined = {word.casefold() for word in (declined_moves or set())}
    pokedex = record if isinstance(record, dict) else {}
    moves = pokedex.get("moves") or {}
    issues = []
    seen = set()
    for kind in ("level_up", "tm"):
        for row in moves.get(kind) or []:
            if not isinstance(row, dict):
                continue
            move = " ".join(str(row.get("move") or "").split())
            folded = move.casefold()
            if not move or folded in seen or folded in declined:
                continue
            if not _looks_wrong_name(move, _MOVE_SET, _MOVE_NAMES):
                continue
            seen.add(folded)
            issues.append(_move_issue(move, "learnset"))
    return issues


def misspelled_item_moves(
    name: str,
    description: str,
    declined_moves: set[str] | None = None,
) -> list[dict]:
    """Return item name or description phrases that look like misspelled moves."""
    declined_key = tuple(sorted({word.casefold() for word in (declined_moves or set()) if str(word).strip()}))
    return [dict(issue) for issue in _cached_misspelled_item_moves(name or "", description or "", declined_key)]


@lru_cache(maxsize=2048)
def _cached_misspelled_item_moves(name: str, description: str, declined_key: tuple[str, ...]) -> tuple[dict, ...]:
    declined = set(declined_key)
    item = " ".join(str(name or "").split())
    issues = []
    seen = set()
    for field, text in (("name", item), ("description", description or "")):
        for phrase in _candidate_move_phrases(text):
            folded = phrase.casefold()
            if folded in seen or folded in declined:
                continue
            if field == "name" and folded == item.casefold() and not _TM_NAME.match(item):
                continue
            if _known_move(phrase) or _contains_known_move(phrase):
                continue
            if not _looks_like_item_move_phrase(phrase):
                continue
            suggestions = close_move_names(phrase)
            if not suggestions:
                continue
            best = suggestions[0]
            if _move_fold(phrase) == _move_fold(best):
                continue
            if _looks_like_inflection(phrase, best):
                continue
            if abs(len(_move_fold(phrase)) - len(_move_fold(best))) > 1:
                continue
            ratio = difflib.SequenceMatcher(None, folded, best.casefold()).ratio()
            needed = 0.90 if phrase[:1].islower() else 0.86
            if ratio < needed:
                continue
            seen.add(folded)
            issues.append(_move_issue(phrase, field, suggestions))
    return tuple(issues)


def close_move_names(value: str, n: int = 5) -> list[str]:
    """Return nearby move names for a scanned spelling."""
    return list(_cached_close_move_names(" ".join(str(value or "").split()), n))


@lru_cache(maxsize=8192)
def _cached_close_move_names(value: str, n: int) -> tuple[str, ...]:
    folded = _move_fold(value)
    candidates: list[str] = []
    if folded:
        for length in range(max(1, len(folded) - 2), len(folded) + 3):
            candidates.extend(_MOVES_BY_FOLD_LEN.get(length, ()))
    return tuple(_close_names(value, candidates or _MOVE_NAMES, n=n))


def declined_move_list(conn, scope: str, owner: str) -> list[str]:
    """Return declined move spellings for this item or Pokémon, in the order they were declined."""
    name = " ".join(str(owner or "").split())
    saved = _declined_move_map(conn)
    words = ((saved.get(scope) or {}).get(name) or [])
    return [str(word) for word in words if str(word).strip()]


def declined_move_words(conn, scope: str, owner: str) -> set[str]:
    """Return move spellings the user already declined for this item or Pokémon."""
    return set(declined_move_list(conn, scope, owner))


def decline_move_fix(conn, scope: str, owner: str, word: str) -> None:
    """Remember that this scanned move spelling should stay as it is."""
    text = " ".join(str(word or "").split())
    name = " ".join(str(owner or "").split())
    if not text or not name or scope not in {"item", "pokemon"}:
        return
    saved = _declined_move_map(conn)
    owners = saved.setdefault(scope, {})
    words = [str(item) for item in owners.get(name) or [] if str(item).strip()]
    if text not in words:
        words.append(text)
    owners[name] = words
    set_setting(conn, DECLINED_MOVE_FIXES_KEY, json.dumps(saved, ensure_ascii=False))


def forget_declined_move_fix(conn, scope: str, owner: str, word: str) -> None:
    """Drop a declined spelling after that word is corrected."""
    text = " ".join(str(word or "").split())
    name = " ".join(str(owner or "").split())
    saved = _declined_move_map(conn)
    owners = saved.get(scope) or {}
    words = [str(item) for item in owners.get(name) or [] if str(item).strip() and str(item) != text]
    if words:
        owners[name] = words
    else:
        owners.pop(name, None)
    if owners:
        saved[scope] = owners
    else:
        saved.pop(scope, None)
    set_setting(conn, DECLINED_MOVE_FIXES_KEY, json.dumps(saved, ensure_ascii=False))


def apply_pokemon_move_fix(record: dict, old: str, new: str) -> dict:
    """Replace one scanned move spelling in a Pokédex record."""
    updated = dict(record or {})
    moves = dict(updated.get("moves") or {})
    old_name = " ".join(str(old or "").split())
    new_name = " ".join(str(new or "").split())
    for kind in ("level_up", "tm"):
        rows = []
        for row in moves.get(kind) or []:
            if not isinstance(row, dict):
                continue
            current = dict(row)
            move = " ".join(str(current.get("move") or "").split())
            if move == old_name:
                current["move"] = new_name
            rows.append(current)
        moves[kind] = rows
    updated["moves"] = moves
    return updated


def apply_item_move_fix(name: str, description: str, old: str, new: str) -> tuple[str, str]:
    """Replace one misspelled move phrase in an item name or description."""
    old_name = " ".join(str(old or "").split())
    new_name = " ".join(str(new or "").split())
    if not old_name or not new_name:
        return name, description
    pattern = re.compile(rf"(?<!\w){re.escape(old_name)}(?!\w)", re.IGNORECASE)
    return pattern.sub(new_name, name or ""), pattern.sub(new_name, description or "")


def _declined_move_map(conn) -> dict:
    raw = get_setting(conn, DECLINED_MOVE_FIXES_KEY, "")
    from grabber.store import connection_state

    cached = connection_state(conn).get("declined_move_cache")
    if cached and cached[0] == raw:
        return cached[1]
    if not raw:
        saved = {}
    else:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {}
        saved = parsed if isinstance(parsed, dict) else {}
    connection_state(conn)["declined_move_cache"] = (raw, saved)
    return saved


def _move_issue(word: str, field: str, suggestions: list[str] | None = None) -> dict:
    choices = list(suggestions) if suggestions is not None else close_move_names(word)
    return {
        "word": word,
        "field": field,
        "suggestions": choices,
        "suggestion": choices[0] if choices else "",
    }


def _candidate_move_phrases(text: str) -> list[str]:
    phrases = []
    for sentence in _SENTENCE.split(text or ""):
        words = _MOVE_WORD.findall(sentence)
        for size in (1, 2, 3):
            for index in range(len(words) - size + 1):
                phrases.append(" ".join(words[index : index + size]))
    return phrases


def _contains_known_move(phrase: str) -> bool:
    words = phrase.split()
    if len(words) < 2:
        return False
    for size in range(1, len(words)):
        for index in range(len(words) - size + 1):
            if _known_move(" ".join(words[index : index + size])):
                return True
    return False


def _looks_like_item_move_phrase(phrase: str) -> bool:
    words = phrase.split()
    if not words or len(words) > 3:
        return False
    if words[0].casefold() in {"a", "an", "the", "to", "of", "and", "or"}:
        return False
    if any(word.casefold() in _COMMON_ITEM_WORDS for word in words):
        return False
    if len(words) == 1:
        word = words[0]
        if len(word) < 7:
            return False
        return word[:1].isupper() or word.islower()
    return all(word[:1].isupper() or word.islower() for word in words) and any(len(word) >= 4 for word in words)


def _looks_like_inflection(phrase: str, move: str) -> bool:
    left = re.sub(r"[^a-z0-9]+", "", phrase.casefold())
    right = re.sub(r"[^a-z0-9]+", "", move.casefold())
    if not left or not right:
        return False
    if left.startswith(right) or right.startswith(left):
        return abs(len(left) - len(right)) <= 3
    return False


def _move_fold(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


_MOVE_FOLDS = {_move_fold(name): name for name in MOVES}
_MOVES_BY_FOLD_LEN: dict[int, tuple[str, ...]] = {}
for _move_name in MOVES:
    _fold_len = len(_move_fold(_move_name))
    _MOVES_BY_FOLD_LEN[_fold_len] = _MOVES_BY_FOLD_LEN.get(_fold_len, ()) + (_move_name,)


def _known_move(value: str) -> str:
    return _MOVE_FOLDS.get(_move_fold(value), "")


def _flag_types(flags: list[str], raw: str) -> None:
    text = " ".join(str(raw or "").split())
    if not text:
        return
    parts = [part.strip() for part in re.split(r"[/,]", text) if part.strip()]
    if len(parts) > 2:
        flags.append(f"too many types: {text}")
    for part in parts:
        if part.casefold() not in _TYPE_SET:
            flags.append(f"unrecognized type: {part}")
        elif _has_junk(part):
            flags.append(f"type looks wrong: {part}")


def _flag_category(flags: list[str], raw: str) -> None:
    text = " ".join(str(raw or "").split())
    if not text:
        return
    if _has_junk(text):
        flags.append(f"category looks wrong: {text}")
        return
    folded = text.casefold()
    if "pokémon" not in folded and "pokemon" not in folded:
        flags.append(f"category looks wrong: {text}")
        return
    words = _WORD.findall(text)
    if not words or any(len(word) < 2 for word in words):
        flags.append(f"category looks wrong: {text}")


def _flag_stats(flags: list[str], record: dict) -> None:
    for key in _STAT_KEYS:
        raw = str(record.get(key) or "").strip()
        if raw and not raw.isdigit():
            flags.append(f"{key} is not a number: {raw}")
    catch = str(record.get("catch_rate") or "").strip()
    if catch and not catch.isdigit():
        flags.append(f"catch rate is not a number: {catch}")


def _flag_description(flags: list[str], raw: str) -> None:
    text = " ".join(str(raw or "").split())
    if not text:
        return
    if _has_junk(text):
        flags.append("description has odd characters")
    if not text.endswith((".", "!", "?")):
        flags.append("description is missing final punctuation")
    for word in _WORD.findall(text):
        if any(char.isdigit() for char in word):
            flags.append(f"description word looks wrong: {word}")
            break


def _looks_wrong_name(value: str, known: set[str], choices: list[str]) -> bool:
    text = " ".join(str(value or "").split())
    if not text:
        return False
    if text.casefold() in known:
        return False
    return True


def _wrong_name_flag(kind: str, value: str, choices: list[str]) -> str:
    close = _closest_name(value, choices)
    if close:
        return f"{kind} looks like {close}: {value}"
    if _has_junk(value) or not _WORD.search(value):
        return f"{kind} looks wrong: {value}"
    return f"unrecognized {kind}: {value}"


def _closest_name(value: str, choices: list[str]) -> str:
    matches = _close_names(value, choices, n=1)
    return matches[0] if matches else ""


def _close_names(value: str, choices: list[str], n: int = 5) -> list[str]:
    folded = {name.casefold(): name for name in choices}
    matches = difflib.get_close_matches(value.casefold(), list(folded), n=n, cutoff=0.72)
    names = [folded[match] for match in matches]
    folded_value = _move_fold(value)
    if folded_value:
        for name in choices:
            if _move_fold(name) == folded_value and name not in names:
                names.insert(0, name)
    return names[:n]


def _has_junk(text: str) -> bool:
    return bool(_JUNK_TEXT.search(text or ""))


def _unique_flags(flags: list[str]) -> list[str]:
    seen = set()
    unique = []
    for flag in flags:
        if flag in seen:
            continue
        seen.add(flag)
        unique.append(flag)
    return unique


def _mid_sentence_break(text: str) -> bool:
    lines = [line.strip() for line in (text or "").splitlines()]
    for index, line in enumerate(lines[:-1]):
        nxt = lines[index + 1]
        if not line or not nxt:
            continue
        if nxt.lower().startswith("eat:"):
            continue
        if line.endswith((".", "!", "?", ":")):
            continue
        return True
    return False
