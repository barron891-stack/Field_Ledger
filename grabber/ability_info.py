"""Generation 7 ability descriptions and effects used by the Abilities tab."""

from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from grabber.paths import data_dir, frozen, source_root

CACHE_NAME = "ability_gen7.json"
USER_AGENT = "FieldLedger/1.0 (ability lookup)"
BULBA_API = "https://bulbapedia.bulbagarden.net/w/api.php"
POKEAPI = "https://pokeapi.co/api/v2/ability/"

_LINK = re.compile(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]")
_TEMPLATE = re.compile(r"\{\{([^{}]+)\}\}")
_CACHE: dict[str, dict] | None = None


def ability_key(name: str) -> str:
    return " ".join((name or "").split()).casefold()


def cache_path() -> Path:
    return data_dir() / CACHE_NAME


def bundled_cache_path() -> Path | None:
    """Shipped Generation 7 ability text, if this install includes it."""
    import sys

    candidates = [Path(__file__).resolve().parent / CACHE_NAME]
    if frozen():
        bundle = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        candidates.extend((bundle / "grabber" / CACHE_NAME, bundle / CACHE_NAME))
    candidates.append(source_root() / "data" / CACHE_NAME)
    seen = set()
    for path in candidates:
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        if path.is_file():
            return path
    return None


def ensure_ability_cache() -> Path:
    """Copy the shipped ability text into the local data folder when it is missing."""
    global _CACHE
    dest = cache_path()
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    source = bundled_cache_path()
    if source is not None and source.resolve() != dest.resolve():
        dest.write_bytes(source.read_bytes())
        _CACHE = None
    return dest


def load_ability_info(*, fetch_missing: bool = False, names: list[str] | None = None) -> dict[str, dict]:
    """Return Gen 7 ability text keyed by casefolded ability name."""
    global _CACHE
    ensure_ability_cache()
    if _CACHE is None:
        _CACHE = _read_cache()
    if fetch_missing and names:
        missing = [name for name in names if ability_key(name) not in _CACHE]
        if missing:
            updated = dict(_CACHE)
            for name in missing:
                record = fetch_ability_info(name)
                if record:
                    updated[ability_key(name)] = record
            _write_cache(updated)
            _CACHE = updated
    return _CACHE


def fetch_ability_info(name: str) -> dict:
    """Look up one ability's Generation 7 description and effect."""
    display = _display_name(name)
    bulb = _bulbapedia_info(display)
    description = (bulb.get("description") or "").strip()
    effect = (bulb.get("effect") or "").strip()
    poke = {}
    if not description or not effect:
        poke = _pokeapi_info(display)
        description = description or (poke.get("description") or "").strip()
        effect = effect or (poke.get("effect") or "").strip()
    if not description and not effect:
        return {}
    source = "Bulbapedia Generation VII" if bulb else ""
    if poke and (not bulb or not bulb.get("description") or not bulb.get("effect")):
        source = " and ".join(part for part in (source, poke.get("source") or "") if part)
    return {
        "name": display,
        "description": description,
        "effect": effect,
        "generation": 7,
        "source": source,
    }


def refresh_ability_info(names: list[str], *, force: bool = False) -> dict:
    """Fetch Gen 7 text for the given ability names and save the local cache."""
    found = {} if force else _read_cache()
    saved = 0
    failed = []
    for index, name in enumerate(names, start=1):
        key = ability_key(name)
        if not force and key in found and (found[key].get("description") or found[key].get("effect")):
            saved += 1
            continue
        record = fetch_ability_info(name)
        if record:
            found[key] = record
            saved += 1
            _write_cache(found)
        else:
            failed.append(name)
        print(f"{index}/{len(names)} {name}", flush=True)
        time.sleep(0.12)
    _write_cache(found)
    global _CACHE
    _CACHE = found
    return {"saved": saved, "failed": failed, "path": str(cache_path())}


def _read_cache() -> dict[str, dict]:
    path = cache_path()
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    found = {}
    for key, value in payload.items():
        if isinstance(value, dict):
            found[ability_key(str(value.get("name") or key))] = value
    return found


def _write_cache(payload: dict[str, dict]) -> None:
    path = cache_path()
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _display_name(name: str) -> str:
    text = " ".join((name or "").split())
    if text.casefold() == "rks system":
        return "RKS System"
    return text


def _bulbapedia_info(name: str) -> dict:
    title = f"{name} (Ability)"
    data = _get_json(
        BULBA_API
        + "?"
        + urllib.parse.urlencode(
            {"action": "parse", "page": title, "prop": "wikitext", "format": "json", "redirects": "1"}
        )
    )
    wikitext = (((data or {}).get("parse") or {}).get("wikitext") or {}).get("*") or ""
    if not wikitext:
        return {}
    description = _generation_description(wikitext)
    effect = _generation_effect(wikitext)
    if not description and not effect:
        return {}
    return {"description": description, "effect": effect, "source": "Bulbapedia Generation VII"}


def _generation_description(wikitext: str) -> str:
    raw = _infobox_desc(wikitext, "VII")
    if not raw:
        return ""
    chunks = [chunk.strip() for chunk in re.split(r"<br\s*/?>", raw, flags=re.IGNORECASE) if chunk.strip()]
    chosen = ""
    for chunk in chunks:
        if "USUM" in chunk.upper():
            chosen = chunk
            break
    if not chosen:
        for chunk in chunks:
            if re.search(r"\bSM\b", chunk):
                chosen = chunk
                break
    chosen = chosen or (chunks[-1] if chunks else raw)
    chosen = re.sub(r"\{\{sup/[^}]+\}\}", "", chosen)
    return _clean_wiki(chosen)


def _infobox_desc(wikitext: str, generation: str) -> str:
    marker = "{{AbilityInfobox/desc|" + generation + "|"
    start = wikitext.find(marker)
    if start < 0:
        return ""
    body = _template_body(wikitext, start)
    prefix = "AbilityInfobox/desc|" + generation + "|"
    if body.startswith(prefix):
        return body[len(prefix) :]
    return ""


def _template_body(text: str, start: int) -> str:
    depth = 0
    index = start
    while index < len(text) - 1:
        pair = text[index : index + 2]
        if pair == "{{":
            depth += 1
            index += 2
            continue
        if pair == "}}":
            depth -= 1
            index += 2
            if depth == 0:
                return text[start + 2 : index - 2]
            continue
        index += 1
    return ""


def _generation_effect(wikitext: str) -> str:
    effect = _section(wikitext, "Effect")
    if not effect:
        return ""
    battle = _gen7_section_text(_section(effect, "In battle") or effect)
    outside = _gen7_section_text(_section(effect, "Outside of battle"))
    parts = [_gen7_plain(battle)]
    if outside:
        cleaned = _gen7_plain(outside)
        if cleaned and cleaned.casefold() not in parts[0].casefold():
            parts.append(cleaned)
    return " ".join(part for part in parts if part).strip()


def _gen7_plain(text: str) -> str:
    cleaned = _clean_wiki(text)
    cleaned = re.sub(r"\s*\((?:since|from|starting(?: from)?)\s+Generation\s+(?:VIII|IX|8|9)\)", "", cleaned, flags=re.IGNORECASE)
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    kept = []
    for sentence in sentences:
        if re.search(r"prior to generation (viii|ix|8|9)|before generation (viii|ix|8|9)", sentence, re.IGNORECASE):
            if kept:
                kept.pop()
            rewritten = re.sub(
                r"^Prior to Generation (?:VIII|IX|8|9),\s*",
                "",
                sentence,
                flags=re.IGNORECASE,
            )
            rewritten = re.sub(r"\s+instead\.?$", ".", rewritten, flags=re.IGNORECASE)
            if rewritten:
                rewritten = rewritten[0].upper() + rewritten[1:]
            kept.append(rewritten or sentence)
            continue
        if _later_only(sentence):
            continue
        kept.append(sentence)
    return " ".join(part.strip() for part in kept if part.strip())


def _later_only(sentence: str) -> bool:
    text = sentence or ""
    lowered = text.casefold()
    if "champion" in lowered or "stellar" in lowered:
        return True
    span = _generation_span(text)
    if span and span[0] > 7:
        return True
    if re.search(r"generations?\s+[ivx0-9]+\s+(?:to|and|-)\s+[ivx0-9]+", text, re.IGNORECASE):
        span = _generation_span(text)
        if span and span[0] <= 7 <= span[1]:
            return False
    later = (
        "generation viii",
        "generation ix",
        "generation 8",
        "generation 9",
        "sword and shield",
        "scarlet and violet",
        "terastall",
        "tera type",
        "tera blast",
        "dynamax",
        "max raid",
        "tera raid",
        "zygarde cube",
        "battle tower",
    )
    if any(token in lowered for token in later):
        if "generation vii" in lowered or "generation 7" in lowered:
            return False
        return True
    return False


_HEADING = re.compile(r"^(={2,4})\s*(.+?)\s*\1\s*$", re.MULTILINE)
_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9}


def _gen7_section_text(text: str) -> str:
    """Keep the Effect wording that applied during Generation VII."""
    if not text:
        return ""
    text = _strip_tables(text)
    blocks = _heading_blocks(text)
    if not blocks:
        return text
    chosen = []
    gen_blocks = [(heading, body, _generation_span(heading)) for heading, body in blocks]
    lead = _leading_text(text)
    if lead:
        chosen.append(lead)
    has_gen = any(span for _, _, span in gen_blocks if span)
    for heading, body, span in gen_blocks:
        lowered = heading.casefold()
        if "affected" in lowered or "champion" in lowered or "items received" in lowered:
            continue
        if span:
            if span[0] <= 7 <= span[1]:
                chosen.append(body)
            continue
        if not has_gen and not lead:
            chosen.append(body)
    return "\n".join(part.strip() for part in chosen if part.strip())


def _heading_blocks(text: str) -> list[tuple[str, str]]:
    matches = list(_HEADING.finditer(text))
    if not matches:
        return []
    blocks = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        blocks.append((match.group(2).strip(), text[match.end() : end]))
    return blocks


def _leading_text(text: str) -> str:
    match = _HEADING.search(text)
    return text[: match.start()] if match else text


def _generation_span(heading: str) -> tuple[int, int] | None:
    text = " ".join((heading or "").split())
    lowered = text.casefold()
    if "champion" in lowered:
        return (99, 99)
    match = re.search(
        r"generations?\s+([ivx]+)(?:\s*(?:to|and|-)\s*([ivx]+)|\s+onwards?)?",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    start = _ROMAN.get(match.group(1).upper())
    if start is None:
        return None
    if match.group(2):
        end = _ROMAN.get(match.group(2).upper(), start)
    elif re.search(r"onwards?", text, re.IGNORECASE):
        end = 99
    else:
        end = start
    return (start, end)


def _section(text: str, heading: str) -> str:
    pattern = re.compile(
        rf"^(={{2,4}})\s*{re.escape(heading)}\s*\1\s*$",
        re.IGNORECASE | re.MULTILINE,
    )
    match = pattern.search(text)
    if not match:
        return ""
    level = len(match.group(1))
    rest = text[match.end() :]
    next_heading = re.search(rf"^={{2,{level}}}[^=].*={{2,{level}}}\s*$", rest, re.MULTILINE)
    return rest[: next_heading.start()] if next_heading else rest


def _pokeapi_info(name: str) -> dict:
    slug = ability_key(name).replace(" ", "-")
    data = _get_json(POKEAPI + urllib.parse.quote(slug))
    if not data:
        return {}
    description = ""
    for group in ("ultra-sun-ultra-moon", "sun-moon"):
        for entry in data.get("flavor_text_entries") or []:
            if (entry.get("language") or {}).get("name") != "en":
                continue
            if (entry.get("version_group") or {}).get("name") != group:
                continue
            description = " ".join(str(entry.get("flavor_text") or "").split())
            if description:
                break
        if description:
            break
    effect = ""
    for entry in data.get("effect_entries") or []:
        if (entry.get("language") or {}).get("name") == "en":
            effect = " ".join(str(entry.get("effect") or entry.get("short_effect") or "").split())
            break
    if not description and not effect:
        return {}
    return {"description": description, "effect": effect, "source": "PokéAPI Generation VII"}


def _strip_tables(text: str) -> str:
    cleaned = text or ""
    for _ in range(8):
        updated = re.sub(r"\{\|(?:(?!\{\|).)*?\|\}", " ", cleaned, flags=re.DOTALL)
        if updated == cleaned:
            break
        cleaned = updated
    return cleaned


def _clean_wiki(text: str) -> str:
    cleaned = _strip_tables(text or "")
    cleaned = re.sub(r"<!--.*?-->", " ", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"(\d)\{\{[Ff]rac\|", r"\1 {{frac|", cleaned)
    for _ in range(12):
        updated = _TEMPLATE.sub(_template_text, cleaned)
        if updated == cleaned:
            break
        cleaned = updated
    cleaned = _LINK.sub(r"\1", cleaned)
    cleaned = cleaned.replace("'''", "").replace("''", "")
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"<ref\b[^>]*>.*?</ref>", " ", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"</?(?:br|p|div|span|small|sup|sub|ref|sc)\b[^>]*>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^=+\s*.*?\s*=+$", " ", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.replace("* ", " ")
    return " ".join(cleaned.split())


def _template_text(match: re.Match) -> str:
    body = match.group(1)
    parts = [part.strip() for part in body.split("|")]
    if not parts:
        return ""
    kind = parts[0].casefold()
    if kind in {"abilityresearch", "moveresearch", "main"} or kind.startswith("sup/"):
        return ""
    if kind == "stab":
        return "STAB"
    if kind == "cat" and len(parts) > 1:
        return parts[-1] if len(parts) > 2 else parts[1]
    if kind in {
        "m", "p", "a", "i", "t", "type", "mcolor", "tc", "status", "stat", "gen", "game", "g",
        "tera", "weather", "pkmn", "pkmn2", "scpkmn", "gal", "player",
    } and len(parts) > 1:
        return parts[1]
    if kind == "player":
        return "player"
    if kind in {"frac"} and len(parts) >= 3:
        return f"{parts[1]}/{parts[2]}"
    if kind in {"dl", "obp"} and len(parts) > 2:
        return parts[2]
    if kind.startswith("!") or kind in {"-", "tt"}:
        return parts[1] if len(parts) > 1 else ""
    return ""


def _get_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "FieldLedger/1.0 (https://pokeforce.fandom.com/wiki/Field_Ledger; ability lookup)"},
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return payload if isinstance(payload, dict) else {}
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            time.sleep(0.6 * (attempt + 1))
    return {}
