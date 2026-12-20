"""Flag item names and descriptions that still need a look before wiki publish."""

from __future__ import annotations

import re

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
    return flags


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
