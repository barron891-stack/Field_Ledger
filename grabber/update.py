"""Check GitHub for a newer grabber installer."""

from __future__ import annotations

import json
import urllib.request
from urllib.error import HTTPError, URLError

from grabber import __version__

REPO = "barron891-stack/PokeForce_Grabber"
VERSION_URL = f"https://raw.githubusercontent.com/{REPO}/master/release/version.json"
INSTALLER_URL = f"https://github.com/{REPO}/raw/master/release/PokeForceWikiGrabberSetup.exe"
PAGE_URL = f"https://github.com/{REPO}"
USER_AGENT = "PokeForceWikiGrabber/0.2 (update check)"


def current_version() -> str:
    return __version__


def parse_version(text: str) -> tuple[int, ...]:
    cleaned = (text or "").strip().lstrip("vV")
    parts: list[int] = []
    for bit in cleaned.split("."):
        digits = "".join(ch for ch in bit if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts or (0,))


def is_newer(remote: str, local: str) -> bool:
    left = parse_version(remote)
    right = parse_version(local)
    width = max(len(left), len(right))
    left += (0,) * (width - len(left))
    right += (0,) * (width - len(right))
    return left > right


def fetch_latest() -> dict:
    """Read the published version file from GitHub."""
    request = urllib.request.Request(
        VERSION_URL,
        headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 404:
            raise RuntimeError("GitHub does not have a published version file yet.") from exc
        raise RuntimeError(f"GitHub returned HTTP {exc.code}.") from exc
    except URLError as exc:
        raise RuntimeError(f"Could not reach GitHub: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("GitHub returned an unreadable version file.") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("GitHub returned an unreadable version file.")
    version = str(payload.get("version") or "").strip()
    if not version:
        raise RuntimeError("The GitHub version file has no version.")
    installer = str(payload.get("installer") or INSTALLER_URL).strip() or INSTALLER_URL
    page = str(payload.get("page") or PAGE_URL).strip() or PAGE_URL
    notes = str(payload.get("notes") or "").strip()
    return {"version": version, "installer": installer, "page": page, "notes": notes}


def check_for_update(latest: dict | None = None) -> dict | None:
    """Return the newer GitHub version, or None when this copy is current."""
    info = latest if latest is not None else fetch_latest()
    if is_newer(info["version"], current_version()):
        return info
    return None
