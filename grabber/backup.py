"""Keep a few daily copies of the grabber database."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

KEEP_BACKUPS = 7


def backup_folder(db_path: Path) -> Path:
    return Path(db_path).parent / "backups"


def rotate_backup(db_path: Path, today: date | None = None, keep: int = KEEP_BACKUPS) -> Path | None:
    """Save one copy per day and drop the oldest. Returns the new copy, if any."""
    db_path = Path(db_path)
    if not db_path.is_file():
        return None
    folder = backup_folder(db_path)
    stamp = (today or date.today()).isoformat()
    target = folder / f"{db_path.stem}-{stamp}.sqlite"
    made = None
    if not target.exists():
        folder.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".partial")
        partial.unlink(missing_ok=True)
        try:
            with closing(sqlite3.connect(db_path, timeout=30)) as source, closing(sqlite3.connect(partial)) as copy:
                source.backup(copy)
                copy.execute("PRAGMA journal_mode=DELETE")
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
        made = target
    pattern = f"{db_path.stem}-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].sqlite"
    for old in sorted(folder.glob(pattern))[: -max(1, keep)]:
        old.unlink(missing_ok=True)
    return made
