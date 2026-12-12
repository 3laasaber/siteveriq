"""Back up and restore the data folder (database, scan pictures, logos) as one .tar.gz.

    python -m siteveriq.backup create  DEST_DIR [--keep 14]     # safe while the service is running
    python -m siteveriq.backup restore ARCHIVE  EMPTY_DATA_DIR  # with the service stopped

The database is copied with SQLite's own backup, so a write in progress cannot tear it, and the copy is checked
before it is kept. Archives contain customers' data and password hashes: store them encrypted and off the server.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import tarfile
import tempfile
import time
from contextlib import closing
from pathlib import Path

from .config import load_settings

DB = "siteveriq.sqlite3"
FOLDERS = ("artifacts", "logos")


def check(path: Path) -> None:
    with closing(sqlite3.connect(str(path))) as c:
        result = c.execute("PRAGMA integrity_check").fetchone()[0]
        c.execute("SELECT COUNT(*) FROM users")
    if result != "ok":
        raise SystemExit(f"The database copy is damaged: {result}")


def create(data_dir: Path, dest: Path, keep: int = 14) -> Path:
    if not (data_dir / DB).is_file():
        raise SystemExit(f"No database in {data_dir}.")
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / f"ironeye-{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}.tar.gz"
    part = archive.with_suffix(".part")
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / DB
        with closing(sqlite3.connect(str(data_dir / DB))) as src, closing(sqlite3.connect(str(copy))) as dst:
            src.backup(dst)
        check(copy)
        # Private from the first byte: it holds password hashes.
        with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as raw, \
                tarfile.open(fileobj=raw, mode="w:gz") as tar:
            tar.add(copy, DB)
            for name in FOLDERS:
                if (data_dir / name).is_dir():
                    tar.add(data_dir / name, name)
    part.replace(archive)
    for old in sorted(dest.glob("ironeye-*.tar.gz"))[:-max(1, keep)]:
        old.unlink()
    return archive


def restore(archive: Path, data_dir: Path) -> None:
    if data_dir.exists() and any(data_dir.iterdir()):
        raise SystemExit(f"{data_dir} is not empty. Restore into an empty folder, then switch to it.")
    data_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(data_dir, filter="data")
    check(data_dir / DB)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("dest", type=Path)
    c.add_argument("--keep", type=int, default=14)
    r = sub.add_parser("restore")
    r.add_argument("archive", type=Path)
    r.add_argument("data_dir", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "create":
        print(create(load_settings().data_dir, a.dest, a.keep))
    else:
        restore(a.archive, a.data_dir)
        print(f"Restored and checked: {a.data_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
