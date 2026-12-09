"""Check pinned public sources for changes without replacing a reviewed snapshot."""

import argparse
import hashlib
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from terminology.guidelines import DIGEST, URL
from terminology.importers.catalog2010 import SOURCES


def fetch_digest(url: str) -> str:
    request = Request(url, headers={"User-Agent": "MedVoice-local-source-monitor/1.0"})
    checksum = hashlib.sha256()
    with urlopen(request, timeout=30) as response:
        size = 0
        while block := response.read(65536):
            size += len(block)
            if size > 32 * 1024 * 1024:
                raise ValueError("source_too_large")
            checksum.update(block)
    return checksum.hexdigest()


def check(db: sqlite3.Connection, fetch: Callable[[str], str] = fetch_digest) -> int:
    db.execute(
        "CREATE TABLE IF NOT EXISTS checks(id INTEGER PRIMARY KEY, source TEXT, "
        "checked_at TEXT, status TEXT, expected TEXT, received TEXT)"
    )
    failed = 0
    sources = {**SOURCES, "pnpk-dengue": (URL, DIGEST)}
    for source, (url, expected) in sources.items():
        received = ""
        try:
            received = fetch(url)
            status = "unchanged" if received == expected else "changed"
        except (OSError, URLError, ValueError):
            status = "unavailable"
        with db:
            db.execute(
                "INSERT INTO checks(source,checked_at,status,expected,received) VALUES(?,?,?,?,?)",
                (source, datetime.now(UTC).isoformat(), status, expected, received),
            )
        failed += status != "unchanged"
    return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    database = sqlite3.connect(args.db)
    try:
        raise SystemExit(1 if check(database) else 0)
    finally:
        database.close()
