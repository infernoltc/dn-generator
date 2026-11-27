"""Резервная копия базы: python -m app.backup [папка] [сколько_хранить].

Использует встроенный в SQLite механизм online backup — можно запускать на работающем сервере.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from .config import BASE_DIR


def backup(db_path: str, out_dir: str, keep: int = 14) -> Path:
    src = Path(db_path)
    if not src.is_absolute():
        src = BASE_DIR / src
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"citabot-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.sqlite3"
    with sqlite3.connect(src) as source, sqlite3.connect(target) as dest:
        source.backup(dest)
    old = sorted(out.glob("citabot-*.sqlite3"))[:-keep] if keep > 0 else []
    for f in old:
        f.unlink()
    return target


if __name__ == "__main__":
    db = os.environ.get("DB_PATH", str(BASE_DIR / "data" / "citabot.sqlite3"))
    out_dir = sys.argv[1] if len(sys.argv) > 1 else str(Path(db).parent / "backups")
    keep = int(sys.argv[2]) if len(sys.argv) > 2 else 14
    print(backup(db, out_dir, keep))
