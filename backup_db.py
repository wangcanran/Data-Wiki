from __future__ import annotations
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

source = Path(sys.argv[1])
destination_dir = Path(sys.argv[2])
destination_dir.mkdir(parents=True, exist_ok=True)
stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
destination = destination_dir / f"wiki-{stamp}.sqlite3"
with sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True) as src:
    with sqlite3.connect(destination) as dst:
        src.backup(dst)
with sqlite3.connect(destination) as check:
    result = check.execute("PRAGMA integrity_check").fetchone()[0]
if result != "ok":
    destination.unlink(missing_ok=True)
    raise SystemExit(f"SQLite backup integrity check failed: {result}")
print(destination)
