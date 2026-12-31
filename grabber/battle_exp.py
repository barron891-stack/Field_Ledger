"""Battle EXP formula, used to work out an opponent's level from the EXP it gave."""

from __future__ import annotations

import math
import re
from functools import lru_cache

# Percent bonuses seen in play. A Pokémon's own learned bonus is tried first.
KNOWN_BONUSES = (0, 5)


def species_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").casefold().replace("é", "e"))


def _down(value: float) -> int:
    return math.floor(value + 1e-9)


def battle_exp(base: int, foe: int, mine: int, share: int = 1, bonus: int = 0) -> int:
    """EXP one Pokémon earns. Each participant's solo award is split, then its bonus applies."""
    start = _down(base * foe / 5)
    scale = ((2 * foe + 10) / (foe + mine + 10)) ** 2.5
    solo = _down(start * scale) + 1
    return _down(_down(solo / share) * (1 + bonus / 100))


@lru_cache(maxsize=1)
def packed_species() -> tuple[dict, ...]:
    """Species records from the installed game pack. Empty when the pack is missing."""
    from grabber.pfck import load_entry, read_pack

    try:
        data, entries = read_pack()
        rows = [load_entry(data, e) for e in entries if e["name"].startswith("definitions/26/species/")]
    except Exception:  # noqa: BLE001 - levels are optional when the pack can't be read
        return ()
    rows = [r for r in rows if isinstance(r, dict) and r.get("name") and isinstance(r.get("base_experience"), int)]
    rows.sort(key=lambda r: r.get("pokedex_number") if isinstance(r.get("pokedex_number"), int) else 10**6)
    return tuple(rows)


@lru_cache(maxsize=1)
def base_experience() -> dict[str, int]:
    """Base EXP by species from the installed game pack."""
    table: dict[str, int] = {}
    for row in packed_species():
        table.setdefault(species_key(str(row["name"])), row["base_experience"])
    return table


def matching_bonus(base: int, foe: int, mine: int, share: int, amount: int) -> int | None:
    """The bonus that explains an award when both levels are known."""
    hits = [b for b in KNOWN_BONUSES if battle_exp(base, foe, mine, share, b) == amount]
    return hits[0] if len(hits) == 1 else None


@lru_cache(maxsize=2048)
def _levels_for(base: int, mine: int, share: int, bonus: int, amount: int) -> frozenset[int]:
    return frozenset(l for l in range(2, 101) if battle_exp(base, l, mine, share, bonus) == amount)


def infer_level(base: int, awards: list[tuple[int, int, int | None]], share: int) -> int | None:
    """The one opponent level that fits every award, given as (own level, EXP, known bonus)."""
    if not base or not awards or share < 1:
        return None
    for trust_known in (True, False):
        common: set[int] | None = None
        for mine, amount, known in awards:
            bonuses = (known,) if trust_known and known is not None else KNOWN_BONUSES
            fits = set().union(*(_levels_for(base, mine, share, b, amount) for b in bonuses))
            common = fits if common is None else common & fits
        if common:
            return next(iter(common)) if len(common) == 1 else None
        if all(known is None for _, _, known in awards):
            break
    return None
