"""Folders the grabber reads and writes, including a packaged install."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Field Ledger"
OLD_APP_NAME = "PokeForce Wiki Grabber"


def frozen() -> bool:
    """True when the grabber is running from the packaged Windows app."""
    return bool(getattr(sys, "frozen", False))


def source_root() -> Path:
    """Project folder used when the grabber is started with Python."""
    return Path(__file__).resolve().parent.parent


def default_client() -> Path:
    """Godot user folder for the current Windows account."""
    roaming = os.environ.get("APPDATA")
    if roaming:
        return Path(roaming) / "Godot" / "app_userdata" / "game-client"
    return Path.home() / "AppData" / "Roaming" / "Godot" / "app_userdata" / "game-client"


def user_home() -> Path:
    """Writable folder for a packaged install."""
    local = os.environ.get("LOCALAPPDATA")
    root = Path(local) if local else Path.home() / "AppData" / "Local"
    path = root / APP_NAME
    old = root / OLD_APP_NAME
    if not path.exists() and old.exists():
        try:
            old.rename(path)
        except OSError:
            return old
    return path


def data_dir() -> Path:
    """Database, screenshots, and item thumbnails."""
    path = user_home() / "data" if frozen() else source_root() / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def out_dir() -> Path:
    """Export packs, spreadsheet, and confirmed-log zips."""
    path = user_home() / "out" if frozen() else source_root() / "out"
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "grabber.sqlite"


def readme_path() -> Path | None:
    """Plain-text readme beside the source folder or the installed app."""
    candidates = []
    if frozen():
        candidates.append(Path(sys.executable).resolve().parent / "README.txt")
        packed = getattr(sys, "_MEIPASS", None)
        if packed:
            candidates.append(Path(packed) / "README.txt")
    candidates.append(source_root() / "README.txt")
    for path in candidates:
        if path.is_file():
            return path
    return None
