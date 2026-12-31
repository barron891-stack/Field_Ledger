"""Training tab: track each Pokémon's level from battle logs and plan how to level it."""

from __future__ import annotations

import bisect
import difflib
import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache

from grabber.battle_exp import KNOWN_BONUSES, battle_exp, packed_species, species_key
from grabber.store import get_setting, set_setting

SETTING = "training_prefs"

# The game files name a curve by its level 100 total. In play, Slow and Fluctuating are swapped.
CURVES = {
    1000000: ("medium_fast", "Medium Fast", True),
    1059860: ("medium_slow", "Medium Slow", True),
    1250000: ("fluctuating", "Fluctuating", True),
    1640000: ("slow", "Slow", True),
    800000: ("fast", "Fast", False),
    600000: ("erratic", "Erratic", False),
}


def total_exp(curve: str, n: int) -> int:
    """Total EXP needed to reach level n."""
    if n <= 1:
        return 0
    c = n ** 3
    if curve == "fast":
        return 4 * c // 5
    if curve == "slow":
        return 5 * c // 4
    if curve == "medium_slow":
        return max(0, 6 * c // 5 - 15 * n * n + 100 * n - 140)
    if curve == "erratic":
        if n <= 50:
            return c * (100 - n) // 50
        if n <= 68:
            return c * (150 - n) // 100
        if n <= 98:
            return c * ((1911 - 10 * n) // 3) // 500
        return c * (160 - n) // 100
    if curve == "fluctuating":
        if n <= 15:
            return c * ((n + 1) // 3 + 24) // 50
        if n <= 36:
            return c * (n + 14) // 50
        return c * (n // 2 + 32) // 50
    return c


@lru_cache(maxsize=None)
def curve_table(curve: str) -> tuple[int, ...]:
    return (0, *(total_exp(curve, n) for n in range(1, 101)))


def level_for(curve: str, exp: int) -> int:
    return max(1, bisect.bisect_right(curve_table(curve), exp) - 1)


def mon_key(name: str) -> str:
    return species_key((name or "").replace("♀", "f").replace("♂", "m"))


# ---------------------------------------------------------------- species data

_STATS = (("hp", "hp", "HP"), ("attack", "attack", "Attack"), ("defense", "defense", "Defense"),
          ("spatk", "sp_attack", "Sp. Atk"), ("spdef", "sp_defense", "Sp. Def"), ("speed", "speed", "Speed"))


def _int(value, default=0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _types(value) -> list[str]:
    parts = value if isinstance(value, (list, tuple)) else re.split(r"[/,]", str(value or ""))
    return [str(p).strip().title() for p in parts if str(p).strip()]


def _has_table(conn, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def species_index(conn, packed=None) -> dict[str, dict]:
    index: dict[str, dict] = {}
    for row in packed_species() if packed is None else packed:
        number = _int(row.get("pokedex_number"))
        if number > 649:
            continue
        stats = row.get("base_stats") or {}
        evs = row.get("ev_yield") or {}
        curve, label, checked = CURVES.get(_int(row.get("experience_growth")), CURVES[1000000])
        index.setdefault(mon_key(row["name"]), {
            "name": str(row["name"]), "dex": number, "types": _types(row.get("type")),
            "base": _int(row.get("base_experience")), "curve": curve, "curve_label": label, "curve_checked": checked,
            "stats": {k: _int(stats.get(p)) for k, p, _ in _STATS},
            "ev": ", ".join(f"{evs[p]} {label_}" for _, p, label_ in _STATS if evs.get(p)),
        })
    if _has_table(conn, "pokedex_info"):
        for row in conn.execute("SELECT * FROM pokedex_info"):
            key = mon_key(row["species"])
            entry = index.get(key)
            if entry is None:
                curve, label, _ = CURVES[1000000]
                entry = index[key] = {"name": row["species"], "dex": _int(row["dex_number"]), "types": [], "base": 0,
                                      "curve": curve, "curve_label": label, "curve_checked": False,
                                      "stats": {k: 0 for k, _, _ in _STATS}, "ev": ""}
            entry["name"] = row["species"]
            entry["types"] = _types(row["types"]) or entry["types"]
            entry["ev"] = row["ev_yield"] or entry["ev"]
            for k, _, _ in _STATS:
                entry["stats"][k] = _int(row[k]) or entry["stats"][k]
    return index


class _Names:
    def __init__(self, index: dict[str, dict]):
        self.index = index
        self.cache: dict[str, str] = {}

    def __call__(self, name) -> str:
        key = mon_key(str(name or ""))
        if key in self.index:
            return key
        if key not in self.cache:
            hit = difflib.get_close_matches(key, self.index, n=1, cutoff=0.84) if len(key) >= 4 else []
            self.cache[key] = hit[0] if hit else ""
        return self.cache[key]


# ---------------------------------------------------------------- battle history

def _when(value) -> float:
    try:
        return datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _recent_place(conn, event_id: int, at: float) -> str:
    """For training advice only, borrow the last area entered when a fight's area wasn't confirmed."""
    row = conn.execute(
        "SELECT created_at, subject, summary FROM events WHERE kind='location' AND id<? AND summary LIKE 'Entered %' "
        "ORDER BY id DESC LIMIT 1", (event_id,)).fetchone()
    if row is None or not 0 <= at - _when(row["created_at"]) <= 3600:
        return ""
    # Many areas stamped at the same second were replayed from an old client log.
    burst = conn.execute("SELECT COUNT(*) FROM events WHERE kind='location' AND created_at=?",
                         (row["created_at"],)).fetchone()[0]
    if burst > 6:
        return ""
    from grabber.pokemon import usable_route
    return usable_route(str(row["summary"])[8:].strip())


def load_fights(conn, names: _Names) -> tuple[list[dict], dict[str, dict]]:
    """EXP awards grouped by knockout, plus the latest catch of each species."""
    fights: list[dict] = []
    catches: dict[str, dict] = {}
    recent: list[dict] = []
    for row in conn.execute(
        "SELECT id, created_at, subject, fields_json FROM events "
        "WHERE kind='battle' AND status IN ('raw','confirmed','user') ORDER BY id"
    ):
        try:
            f = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            continue
        if not isinstance(f, dict) or f.get("item"):
            continue
        who = names(row["subject"])
        if not who:
            continue
        if f.get("caught"):
            catches[who] = {"id": row["id"], "level": _int(f.get("level")), "at": row["created_at"]}
            continue
        amount = _int(f.get("amount"))
        if amount <= 0 or amount > 20000:
            continue
        at = _when(row["created_at"])
        wild = [w for w in (f.get("wild_species") or f.get("wild_seen") or []) if w]
        foe = names(f.get("foe")) or (names(wild[0]) if len(wild) == 1 else "")
        if f.get("battle_type") == "trainer":
            foe = ""
        serial = str(f.get("battle_key") or "").split("|")[0]
        # The same line is sometimes logged twice under a new battle key.
        if any(r["who"] == who and r["amount"] == amount and r["foe"] == foe and r["serial"] != serial
               and 0 <= at - r["at"] <= 25 for r in recent):
            continue
        award = {"id": row["id"], "stamp": row["created_at"], "at": at, "who": who, "amount": amount, "foe": foe,
                 "serial": serial, "level": _int(f.get("level")), "grew": _int(f.get("grew_to")),
                 "bonus": f.get("exp_bonus") if isinstance(f.get("exp_bonus"), int) else None,
                 "moves": [str(m) for m in f.get("moves_used") or []]}
        recent = [r for r in recent if at - r["at"] <= 25] + [award]
        place = str(f.get("location") or "")
        if not place and f.get("location_unverified"):
            place = _recent_place(conn, row["id"], at)
        last = fights[-1] if fights else None
        if (last and foe and last["foe"] == foe and 0 <= at - last["awards"][-1]["at"] <= 15
                and all(a["who"] != who for a in last["awards"])):
            last["awards"].append(award)
        else:
            last = {"foe": foe, "base": names.index[foe]["base"] if foe else 0, "awards": [award], "share": 1,
                    "foe_level": 0, "guessed": False, "place": place}
            fights.append(last)
        last["share"] = max(last["share"], len(last["awards"]), _int(f.get("share")))
        if _int(f.get("foe_level")) and not last["foe_level"]:
            last["foe_level"] = _int(f.get("foe_level"))
            last["guessed"] = bool(f.get("foe_level_estimated"))
    return fights, catches


# ---------------------------------------------------------------- level inference

_MAX_FOE = 80
_WINDOW = 70


@lru_cache(maxsize=4096)
def _column(base: int, mine: int, share: int) -> tuple[int, ...]:
    return tuple(battle_exp(base, foe, mine, share) for foe in range(2, _MAX_FOE + 1))


def _with_bonus(value: int, bonus: int) -> int:
    return math.floor(value * (1 + bonus / 100) + 1e-9) if bonus else value


@lru_cache(maxsize=512)
def _inverse(base: int, share: int, bonus: int) -> dict[int, dict[int, int]]:
    """EXP -> {own level: opponent level}."""
    table: dict[int, dict[int, int]] = defaultdict(dict)
    for mine in range(2, 101):
        for i, value in enumerate(_column(base, mine, share)):
            table[_with_bonus(value, bonus)].setdefault(mine, i + 2)
    return table


def _fits(fight: dict, amount: int, bonus: int) -> dict[int, int]:
    if not fight["base"]:
        return {}
    if fight["foe_level"]:
        return {m: fight["foe_level"] for m in range(2, 101)
                if _with_bonus(battle_exp(fight["base"], fight["foe_level"], m, fight["share"]), bonus) == amount}
    return _inverse(fight["base"], fight["share"], bonus).get(amount, {})


def _track(steps: list[tuple[dict, dict]], curve: str, shift: int = 0, ceiling: int = 100):
    """Cheapest nondecreasing level path through one Pokémon's awards."""
    table = curve_table(curve)
    inf = 1e9
    cost = {b: [0.0] * 101 for b in KNOWN_BONUSES}
    back = []
    for fight, award in steps:
        fits = {b: _fits(fight, award["amount"] + shift, b) for b in KNOWN_BONUSES}
        # How many levels this award could plausibly add.
        jump = {}
        new_cost, new_back = {}, {}
        for b in KNOWN_BONUSES:
            row, ptr = [inf] * 101, [None] * 101
            for m in range(2, 101):
                best, src = cost[b][m], (b, m)
                reach = jump.get(m)
                if reach is None:
                    reach = jump[m] = max(1, level_for(curve, table[m] + award["amount"]) - m)
                for k in range(1, min(reach, m - 2) + 1):
                    c = cost[b][m - k] + 0.25
                    if c < best:
                        best, src = c, (b, m - k)
                for other in KNOWN_BONUSES:
                    if other != b and cost[other][m] + 1.5 < best:
                        best, src = cost[other][m] + 1.5, (other, m)
                miss = 0.0 if m in fits[b] else (1.0 if fight["base"] else 0.0)
                row[m], ptr[m] = best + miss, src
            new_cost[b], new_back[b] = row, ptr
        cost = new_cost
        back.append((new_back, fits))
    ends = sorted((cost[b][m], b, m) for b in KNOWN_BONUSES for m in range(2, max(2, ceiling) + 1))
    score, b, m = ends[0]
    rivals = [e for e in ends[1:] if e[0] <= score + 0.01 and abs(e[2] - m) > 1]
    path = []
    for ptr, fits in reversed(back):
        path.append((m, b, fits[b].get(m, 0)))
        b, m = ptr[b][m]
    path.reverse()
    return path, bool(rivals)


def _solve_history(fights: list[dict], index: dict[str, dict]) -> dict[str, dict]:
    """Fill in missing levels. Returns what was learned about each Pokémon."""
    by_mon: dict[str, list] = defaultdict(list)
    for fight in fights:
        for award in fight["awards"]:
            by_mon[award["who"]].append((fight, award))
    learned: dict[str, dict] = {}
    pending = sorted(by_mon, key=lambda k: -len(by_mon[k]))
    for _ in range(2):
        left = []
        for who in pending:
            steps = by_mon[who][-_WINDOW:]
            usable = [s for s in steps if s[0]["base"]]
            if len(usable) < 4:
                left.append(who)
                continue
            curve = index[who]["curve"]
            path, tied = _track(steps, curve)
            hits = sum(1 for p in path if p[2])
            if tied or hits < 4 or hits < 0.6 * len(usable):
                left.append(who)
                continue
            control, _ = _track(steps, curve, shift=3)
            if sum(1 for p in control if p[2]) > hits * 0.6:
                left.append(who)
                continue
            learned[who] = {"hits": hits, "of": len(usable), "bonus": path[-1][1]}
            for (fight, award), (mine, bonus, foe) in zip(steps, path):
                if not award["level"]:
                    award["level"], award["guessed"] = mine, True
                if foe and not fight["foe_level"]:
                    fight["foe_level"], fight["guessed"] = foe, True
        pending = left
    # Older fights fill in opponent levels for more areas.
    for who in learned:
        steps = by_mon[who]
        end = len(steps) - _WINDOW
        while end > 0:
            start = max(0, end - _WINDOW)
            chunk = steps[start:end]
            ceiling = steps[end][1]["level"] or 100
            path, _ = _track(chunk, index[who]["curve"], ceiling=ceiling)
            usable = sum(1 for f, _ in chunk if f["base"])
            hits = sum(1 for p in path if p[2])
            if hits < 4 or hits < 0.6 * usable:
                break
            for (fight, award), (mine, _, foe) in zip(chunk, path):
                if not award["level"]:
                    award["level"], award["guessed"], award["older"] = mine, True, True
                if foe and not fight["foe_level"]:
                    fight["foe_level"], fight["guessed"] = foe, True
            end = start
    return learned


def _advance(curve: str, exp: int, award: dict) -> int:
    """EXP after one award, kept consistent with any level seen in that fight."""
    table = curve_table(curve)
    seen = award["level"]
    if seen and not award.get("guessed") and level_for(curve, exp) != seen:
        exp = table[seen]
    exp += award["amount"]
    grew = award["grew"]
    if grew and level_for(curve, exp) != grew:
        exp = table[grew] if level_for(curve, exp) < grew else table[grew + 1] - 1
    return min(exp, table[100])


def _start_exp(curve: str, steps: list[tuple[dict, dict]]) -> int:
    """Pick a starting EXP inside the first seen level that agrees with later readings."""
    table = curve_table(curve)
    first = steps[0][1]
    low = table[first["level"]]
    high = table[first["level"] + 1] - 1 if first["level"] < 100 else low
    gained = 0
    lo, hi = low, high
    for _, award in steps:
        seen = award["level"]
        if seen and seen < 100:
            lo, hi = max(lo, table[seen] - gained), min(hi, table[seen + 1] - 1 - gained)
        gained += award["amount"]
        grew = award["grew"]
        if grew and grew < 100:
            lo, hi = max(lo, table[grew] - gained), min(hi, table[grew + 1] - 1 - gained)
        if lo > hi:
            return low
    return lo if lo > low else (lo + hi) // 2 if hi < high else low


def estimate(steps, curve: str, manual: dict | None, catch: dict | None, learned: dict | None) -> dict:
    """Current level and EXP for one Pokémon, and where that number came from."""
    table = curve_table(curve)
    anchors = [(i, a) for i, (_, a) in enumerate(steps) if (a["level"] and not a.get("older")) or a["grew"]]
    exact = [(i, a) for i, a in anchors if (a["level"] and not a.get("guessed")) or a["grew"]]
    after_manual = manual and not any(a["id"] > manual.get("after", 0) for _, a in exact)
    if after_manual:
        exp = manual["exp"]
        later = [a for _, a in steps if a["id"] > manual.get("after", 0)]
        for a in later:
            exp = _advance(curve, exp, {**a, "level": 0})
        source = "manual"
        note = f"Set by you, plus {len(later)} later fight{'s' if len(later) != 1 else ''}" if later else "Set by you"
    elif exact:
        # Work from the latest run of readings.
        start = exact[max(0, len(exact) - 15)][0]
        run = steps[start:]
        first = run[0][1]
        if not first["level"] or first.get("guessed"):
            run = [(run[0][0], {**first, "level": max(1, first["grew"] - 1), "guessed": False}), *run[1:]]
        exp = _start_exp(curve, run)
        for _, a in run:
            exp = _advance(curve, exp, a)
        source = "battle"
        note = "From a level-up notice in the battle log" if exact[-1][1]["grew"] else "Read from the battle screen"
    elif anchors:
        run = steps[anchors[0][0]:]
        exp = _start_exp(curve, run)
        for _, a in run:
            exp += a["amount"]
        exp = min(exp, table[100])
        seen = run[-1][1]["level"]
        if seen and level_for(curve, exp) < seen:
            exp = table[seen]
        source = "inferred"
        note = f"Inferred from EXP in {learned['hits']} of {learned['of']} fights" if learned else "Inferred from EXP"
    elif catch and catch.get("level"):
        exp = table[catch["level"]]
        for _, a in steps:
            if a["id"] > catch["id"]:
                exp = _advance(curve, exp, a)
        source, note = "battle", "Level when caught"
    else:
        return {"level": 0, "exp": 0, "to_next": 0, "source": "", "note": "No level found yet"}
    level = level_for(curve, exp)
    return {"level": level, "exp": exp, "to_next": table[level + 1] - exp if level < 100 else 0,
            "source": source, "note": note}


# ---------------------------------------------------------------- cached analysis

_cache: dict = {}


def analyze(conn, packed=None) -> dict:
    mark = tuple(conn.execute(
        "SELECT COUNT(*), MAX(id), TOTAL(LENGTH(fields_json)) FROM events WHERE kind='battle' AND status!='rejected'"
    ).fetchone())
    key = (id(conn), mark, id(packed))
    if _cache.get("key") == key:
        return _cache["value"]
    index = species_index(conn, packed)
    fights, catches = load_fights(conn, _Names(index))
    learned = _solve_history(fights, index)
    by_mon: dict[str, list] = defaultdict(list)
    for fight in fights:
        for award in fight["awards"]:
            by_mon[award["who"]].append((fight, award))
    value = {"index": index, "fights": fights, "catches": catches, "learned": learned, "by_mon": by_mon}
    _cache.update(key=key, value=value)
    return value

# ---------------------------------------------------------------- type matchups

_CHART_ROWS = {
    "Normal": ("", "Rock Steel", "Ghost"),
    "Fire": ("Grass Ice Bug Steel", "Fire Water Rock Dragon", ""),
    "Water": ("Fire Ground Rock", "Water Grass Dragon", ""),
    "Electric": ("Water Flying", "Electric Grass Dragon", "Ground"),
    "Grass": ("Water Ground Rock", "Fire Grass Poison Flying Bug Dragon Steel", ""),
    "Ice": ("Grass Ground Flying Dragon", "Fire Water Ice Steel", ""),
    "Fighting": ("Normal Ice Rock Dark Steel", "Poison Flying Psychic Bug Fairy", "Ghost"),
    "Poison": ("Grass Fairy", "Poison Ground Rock Ghost", "Steel"),
    "Ground": ("Fire Electric Poison Rock Steel", "Grass Bug", "Flying"),
    "Flying": ("Grass Fighting Bug", "Electric Rock Steel", ""),
    "Psychic": ("Fighting Poison", "Psychic Steel", "Dark"),
    "Bug": ("Grass Psychic Dark", "Fire Fighting Poison Flying Ghost Steel Fairy", ""),
    "Rock": ("Fire Ice Flying Bug", "Fighting Ground Steel", ""),
    "Ghost": ("Psychic Ghost", "Dark", "Normal"),
    "Dragon": ("Dragon", "Steel", "Fairy"),
    "Dark": ("Psychic Ghost", "Fighting Dark Fairy", ""),
    "Steel": ("Ice Rock Fairy", "Fire Water Electric Steel", ""),
    "Fairy": ("Fighting Dragon Dark", "Fire Poison Steel", ""),
}
_CHART = {}
for _att, (_good, _bad, _none) in _CHART_ROWS.items():
    for _names, _mult in ((_good, 2.0), (_bad, 0.5), (_none, 0.0)):
        for _d in _names.split():
            _CHART[(_att, _d)] = _mult

# Moves that end the fight badly or need setup, so they don't count as reliable attacks.
_AWKWARD = {"selfdestruct", "explosion", "mistyexplosion", "hyperbeam", "gigaimpact", "solarbeam", "skyattack",
            "razorwind", "skullbash", "focuspunch", "dreameater", "futuresight", "doomdesire", "lastresort",
            "belch", "synchronoise", "fakeout", "snore", "steelbeam", "mindblown", "finalgambit"}


def effectiveness(attack: str, defenders: list[str]) -> float:
    mult = 1.0
    for d in defenders:
        mult *= _CHART.get((attack, d), 1.0)
    return mult


def _matchup(me: dict, attacks: list[dict], foe: dict) -> dict:
    best, score = None, 0.0
    for move in attacks:
        mult = effectiveness(move["type"], foe["types"])
        physical = move["category"] == "Physical"
        off = me["stats"]["attack" if physical else "spatk"] or 60
        dfn = foe["stats"]["defense" if physical else "spdef"] or 60
        value = move["power"] * mult * (1.5 if move["type"] in me["types"] else 1) * off / dfn
        if value > score:
            best, score = {**move, "mult": mult}, value
    if not attacks and me["types"]:
        options = [(effectiveness(t, foe["types"]), t) for t in me["types"]]
        mult, kind = max(options)
        best, score = {"name": f"{kind} moves", "mult": mult}, 60 * 1.5 * mult
    threat = max((effectiveness(t, me["types"]) for t in foe["types"]), default=1.0)
    return {"move": best["name"] if best else "", "mult": best["mult"] if best else 0, "threat": threat,
            "power": score}


# ---------------------------------------------------------------- planning

_CAP = 9999


def fights_needed(curve: str, exp: int, target: int, foes, share: int = 1, bonus: int = 0) -> int:
    """Fights to reach the target. `foes(level)` gives the (base, level) mix faced at that level."""
    table = curve_table(curve)
    total = 0
    level = level_for(curve, exp)
    while level < target:
        mix = foes(level)
        gains = [battle_exp(b, l, level, share, bonus) for b, l in mix]
        cycle = sum(gains)
        if cycle <= 0:
            return _CAP
        need = table[level + 1] - exp
        whole = (need - 1) // cycle
        exp += whole * cycle
        total += whole * len(gains)
        i = 0
        while exp < table[level + 1]:
            exp += gains[i % len(gains)]
            total += 1
            i += 1
        if total >= _CAP:
            return _CAP
        level = level_for(curve, exp)
    return total


def _clamp(level: int) -> int:
    return max(2, min(100, level))


def _spots(fights: list[dict], index: dict[str, dict]) -> list[dict]:
    """Group logged opponents by place, splitting a place into level bands."""
    places: dict[str, list] = defaultdict(list)
    for f in fights:
        if f["place"] and f["foe"] and f["foe_level"] and f["base"]:
            places[f["place"]].append(f)
    spots = []
    for place, rows in places.items():
        rows.sort(key=lambda f: f["foe_level"])
        bands = [[rows[0]]]
        for f in rows[1:]:
            if f["foe_level"] - bands[-1][-1]["foe_level"] > 5 or f["foe_level"] - bands[-1][0]["foe_level"] > 12:
                bands.append([])
            bands[-1].append(f)
        for band in bands:
            if len(band) >= 3:
                spots.append({"place": place, "rows": band, "low": band[0]["foe_level"], "high": band[-1]["foe_level"],
                              "avg": sum(f["foe_level"] for f in band) / len(band)})
    return spots


def _typical_base(level: int) -> int:
    """A typical opponent's base EXP, rising smoothly as evolved Pokémon take over."""
    return round(min(170, 40 + 2.6 * level))


def plan(data: dict, who: str, exp: int, target: int, bonus: int, attacks: list[dict], visible=lambda n: True) -> dict:
    index = data["index"]
    me = index[who]
    curve = me["curve"]
    level = level_for(curve, exp)
    fights = [f for f in data["fights"] if f["foe"] and visible(index[f["foe"]]["name"])]

    def pace(gap):
        return lambda m: [(_typical_base(_clamp(m + gap)), _clamp(m + gap))]

    ladder = []
    top = max([f["foe_level"] for f in fights] + [50])
    for gap in (-5, 0, 5, 10, 15, 20, 30):
        if gap > 10 and level + gap > top + 5:
            break
        foe = _clamp(level + gap)
        if ladder and ladder[-1]["level"] == foe:
            continue
        base = _typical_base(foe)
        ladder.append({"gap": gap, "level": foe, "solo": battle_exp(base, foe, level, 1, bonus),
                       "switch": battle_exp(base, foe, level, 2, bonus),
                       "solo_fights": fights_needed(curve, exp, target, pace(gap), 1, bonus),
                       "switch_fights": fights_needed(curve, exp, target, pace(gap), 2, bonus)})
    even = battle_exp(100, level, level, 1)
    breakeven = next((l for l in range(level, 101) if battle_exp(100, l, level, 2) >= even), 0)

    spots = []
    for spot in _spots(fights, index):
        mix = Counter((f["base"], f["foe_level"]) for f in spot["rows"])
        foes = list(mix.elements())
        kinds = Counter(f["foe"] for f in spot["rows"])
        match = {k: _matchup(me, attacks, index[k]) for k in kinds}
        weight = sum(kinds.values())
        power = sum(match[k]["power"] * n for k, n in kinds.items()) / weight
        threat = sum(match[k]["threat"] * n for k, n in kinds.items()) / weight
        gain = sum(battle_exp(b, l, level, 1, bonus) for b, l in foes) / len(foes)
        # Strong matchups let a Pokémon handle a few extra levels.
        edge = (4 if power >= 150 else 2 if power >= 100 else -3 if power < 50 else 0) - (3 if threat >= 1.8 else 0)
        solo_ok = spot["avg"] <= level + 3 + edge and power >= 30
        share = 1 if solo_ok else 2
        spots.append({
            "place": spot["place"], "low": spot["low"], "high": spot["high"], "avg": round(spot["avg"]),
            "style": "Solo" if solo_ok else "Switch", "seen": len(foes),
            "foes": [index[k]["name"] for k, _ in kinds.most_common(3)],
            "exp": round(gain if solo_ok else gain / 2),
            "fights": fights_needed(curve, exp, target, lambda m, foes=foes: foes, share, bonus),
            "switch_fights": fights_needed(curve, exp, target, lambda m, foes=foes: foes, 2, bonus),
            "switch_exp": round(gain / 2),
        })
    solo_spots = sorted((s for s in spots if s["style"] == "Solo"), key=lambda s: (s["fights"], -s["exp"]))
    switch_spots = sorted((s for s in spots if s["style"] == "Switch"), key=lambda s: s["switch_fights"])

    groups: dict[tuple, list] = defaultdict(list)
    for spot in _spots(fights, index):
        for f in spot["rows"]:
            groups[(f["foe"], spot["place"], spot["low"])].append(f["foe_level"])
    targets = []
    for (foe, place, _), levels in groups.items():
        if len(levels) < 2:
            continue
        info = index[foe]
        avg = round(sum(levels) / len(levels))
        m = _matchup(me, attacks, info)
        edge = (4 if m["power"] >= 150 else 2 if m["power"] >= 100 else -3 if m["power"] < 50 else 0) - (3 if m["threat"] >= 2 else 0)
        solo_ok = avg <= level + 3 + edge and m["power"] >= 30
        targets.append({"name": info["name"], "types": info["types"], "place": place, "low": min(levels),
                        "high": max(levels), "style": "Solo" if solo_ok else "Switch",
                        "exp": battle_exp(info["base"], avg, level, 1 if solo_ok else 2, bonus),
                        "move": m["move"], "mult": m["mult"], "threat": m["threat"], "ev": info["ev"]})
    solo_targets = sorted((t for t in targets if t["style"] == "Solo"), key=lambda t: -t["exp"])[:6]
    switch_targets = sorted((t for t in targets if t["style"] == "Switch"), key=lambda t: -t["exp"])[:6]
    return {"ladder": ladder, "breakeven": breakeven, "solo_spots": solo_spots[:5],
            "switch_spots": switch_spots[:5], "solo_targets": solo_targets, "switch_targets": switch_targets,
            "cap": _CAP}


# ---------------------------------------------------------------- saved choices

def _prefs(conn) -> dict:
    try:
        prefs = json.loads(get_setting(conn, SETTING, "{}") or "{}")
    except json.JSONDecodeError:
        prefs = {}
    return prefs if isinstance(prefs, dict) else {}


def _estimate_for(data: dict, prefs: dict, who: str) -> dict:
    manual = (prefs.get(who) or {}).get("manual")
    return estimate(data["by_mon"].get(who, []), data["index"][who]["curve"], manual,
                    data["catches"].get(who), data["learned"].get(who))


def _bonus_for(data: dict, prefs: dict, who: str) -> tuple[int, bool]:
    chosen = (prefs.get(who) or {}).get("bonus")
    if isinstance(chosen, int):
        return chosen, True
    for _, award in reversed(data["by_mon"].get(who, [])):
        if award["bonus"] is not None:
            return award["bonus"], False
    return (data["learned"].get(who) or {}).get("bonus", 0), False


def save_training(conn, options: dict, packed=None) -> dict:
    data = analyze(conn, packed)
    who = mon_key(str(options.get("species") or ""))
    if who not in data["index"]:
        return {"ok": False, "message": "That Pokémon isn't in the Pokédex."}
    curve = data["index"][who]["curve"]
    table = curve_table(curve)
    prefs = _prefs(conn)
    mine = prefs.setdefault(who, {})
    if options.get("clear_level"):
        mine.pop("manual", None)
    if "level" in options:
        level = _int(options.get("level"))
        if not 1 <= level <= 100:
            return {"ok": False, "message": "Enter a level from 1 to 100."}
        exp = table[level]
        left = str(options.get("to_next") or "").replace(",", "").strip()
        if left and level < 100:
            span = table[level + 1] - table[level]
            if not 1 <= _int(left) <= span:
                return {"ok": False, "message": f"At level {level}, To Next Lv should be between 1 and {span:,}."}
            exp = table[level + 1] - _int(left)
        last = conn.execute("SELECT MAX(id) FROM events").fetchone()[0] or 0
        mine["manual"] = {"exp": exp, "after": last}
    if "target" in options:
        target = _int(options.get("target"))
        if not 2 <= target <= 100:
            return {"ok": False, "message": "Enter a target level from 2 to 100."}
        mine["target"] = target
    if "bonus" in options:
        if str(options.get("bonus")).strip() == "":
            mine.pop("bonus", None)
        else:
            bonus = _int(options.get("bonus"), -1)
            if not 0 <= bonus <= 300:
                return {"ok": False, "message": "Enter a bonus from 0 to 300%."}
            mine["bonus"] = bonus
    set_setting(conn, SETTING, json.dumps(prefs))
    return {"ok": True}


# ---------------------------------------------------------------- payloads

def roster(conn, visible=lambda n: True, packed=None) -> dict:
    data = analyze(conn, packed)
    prefs = _prefs(conn)
    index = data["index"]
    mine = []
    for who in set(data["by_mon"]) | set(data["catches"]) | set(prefs):
        if who not in index:
            continue
        steps = data["by_mon"].get(who, [])
        est = _estimate_for(data, prefs, who)
        last = max(steps[-1][1]["id"] if steps else 0, (data["catches"].get(who) or {}).get("id", 0),
                   ((prefs.get(who) or {}).get("manual") or {}).get("after", 0))
        mine.append({"species": index[who]["name"], "types": index[who]["types"], "level": est["level"],
                     "source": est["source"], "fights": len(steps), "last": last})
    mine.sort(key=lambda r: (not r["fights"] and not r["level"], -r["last"]))
    owned = {r["species"] for r in mine}
    others = [e["name"] for e in sorted(index.values(), key=lambda e: e["dex"] or 9999)
              if e["name"] not in owned and visible(e["name"])]
    return {"roster": mine, "others": others, "has_exp": any(e["base"] for e in index.values())}


def _move_info(conn) -> dict[str, dict]:
    if not _has_table(conn, "move_info"):
        return {}
    return {species_key(r["name"]): {"id": r["identifier"], "name": r["name"], "type": r["type"] or "",
                                     "category": r["category"] or "", "power": _int(r["power"]),
                                     "accuracy": _int(r["accuracy"]), "pp": _int(r["pp"])}
            for r in conn.execute("SELECT identifier, name, type, category, power, accuracy, pp FROM move_info")}


def training_detail(conn, species: str, visible=lambda n: True, packed=None) -> dict:
    from grabber.pokedex import pokedex_record

    data = analyze(conn, packed)
    prefs = _prefs(conn)
    who = mon_key(species)
    info = data["index"].get(who)
    if info is None:
        return {}
    owned = who in data["by_mon"] or who in data["catches"] or who in prefs
    if not owned and not visible(info["name"]):
        return {}
    record = pokedex_record(conn, info["name"])
    steps = data["by_mon"].get(who, [])
    est = _estimate_for(data, prefs, who)
    level = est["level"]
    bonus, bonus_set = _bonus_for(data, prefs, who)
    curve = info["curve"]
    table = curve_table(curve)

    evolutions = []
    for evo in record.get("evolution") or []:
        if not isinstance(evo, dict) or mon_key(evo.get("from")) != who:
            continue
        hit = re.search(r"level\s*(\d+)", str(evo.get("condition") or ""), re.I)
        target_name = str(evo.get("to") or "")
        evolutions.append({"to": target_name if visible(target_name) else "???",
                           "condition": str(evo.get("condition") or ""), "level": int(hit.group(1)) if hit else 0})

    target = _int((prefs.get(who) or {}).get("target"))
    if level and target <= level:
        upcoming = [e["level"] for e in evolutions if e["level"] > level]
        target = min(upcoming) if upcoming else min(100, (level + 10 + 4) // 5 * 5)

    moves_db = _move_info(conn)
    learnset = []
    for entry in (record.get("moves") or {}).get("level_up") or []:
        if not isinstance(entry, dict) or not entry.get("move"):
            continue
        at = _int(entry.get("level"), 0)
        known = moves_db.get(species_key(entry["move"])) or {}
        learnset.append({"level": at, "label": str(entry.get("level") or ""), "name": entry["move"],
                         "id": known.get("id", ""), "type": known.get("type", ""),
                         "category": known.get("category", ""),
                         "power": known.get("power") or _int(entry.get("power")),
                         "accuracy": known.get("accuracy") or _int(entry.get("accuracy")),
                         "pp": known.get("pp") or _int(entry.get("pp"))})
    learnset.sort(key=lambda m: m["level"])

    used: list[dict] = []
    for _, award in reversed(steps):
        for name in award["moves"]:
            key = species_key(name)
            hit = key if key in moves_db else next(iter(difflib.get_close_matches(key, moves_db, n=1, cutoff=0.85)), "")
            if hit and all(u["id"] != moves_db[hit]["id"] for u in used) and len(used) < 4:
                used.append(moves_db[hit])

    def usable(m):
        return m["power"] > 1 and m["type"] and m["category"] in ("Physical", "Special") and species_key(m["name"]) not in _AWKWARD

    attacks = [m for m in used if usable(m)]
    if len(attacks) < 2:
        attacks += [m for m in learnset if m["level"] <= level and usable(m)]

    result = {
        "species": info["name"], "dex": record.get("dex_number") or info["dex"], "types": info["types"],
        "category": record.get("category") or "",
        "abilities": [a for a in (record.get("ability"), record.get("ability2")) if a],
        "hidden_ability": record.get("hidden_ability") or "",
        "stats": [{"label": label, "value": info["stats"][k]} for k, _, label in _STATS],
        "stat_total": sum(info["stats"].values()),
        "curve": info["curve_label"], "curve_checked": info["curve_checked"],
        **est, "span": table[level + 1] - table[level] if 0 < level < 100 else 0,
        "manual": bool((prefs.get(who) or {}).get("manual")),
        "target": target, "bonus": bonus, "bonus_set": bonus_set,
        "needed": max(0, table[target] - est["exp"]) if level and target else 0,
        "evolutions": evolutions, "learnset": learnset, "used": used,
        "fights": len(steps), "earned": sum(a["amount"] for _, a in steps),
        "recent": [{"id": a["id"], "at": a["stamp"], "amount": a["amount"], "level": a["level"],
                    "guessed": bool(a.get("guessed")), "grew": a["grew"],
                    "foe": data["index"][f["foe"]]["name"] if f["foe"] else "", "foe_level": f["foe_level"],
                    "foe_guessed": f["guessed"], "share": f["share"], "place": f["place"]}
                   for f, a in reversed(steps[-10:])],
        "plan": None,
    }
    if 0 < level < 100 and target > level:
        result["plan"] = plan(data, who, est["exp"], target, bonus, attacks, visible)
    return result
