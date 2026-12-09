import sqlite3
from pathlib import Path

import pytest

from terminology.guidelines import DDL, DIGEST, review
from terminology.importers.catalog2010 import checked_member
from terminology.source_check import check


def test_catalog_rejects_changed_archive_before_parsing(tmp_path: Path) -> None:
    archive = tmp_path / "changed.zip"
    archive.write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="Arsip berbeda"):
        checked_member("cms", archive, "CMS28_DESC_LONG_SG.txt")


def test_guidelines_require_real_excerpt_and_keep_reviewer_decisions() -> None:
    db = sqlite3.connect(":memory:")
    try:
        db.executescript(DDL)
        quote = "Cuplikan fiktif untuk penelaahan"
        db.execute("INSERT INTO pages VALUES(?,?,?)", (DIGEST, 3, quote))
        with pytest.raises(ValueError):
            review(db, 3, "R18", "Cuplikan dari halaman berbeda", "penelaah fiktif", "approved")
        for decision in ("approved", "withdrawn"):
            review(db, 3, "R18", quote, "penelaah fiktif", decision)
        assert db.execute("SELECT decision FROM reviews ORDER BY id").fetchall() == [
            ("approved",),
            ("withdrawn",),
        ]
    finally:
        db.close()


def test_monitor_records_changed_and_unavailable_sources() -> None:
    db = sqlite3.connect(":memory:")

    def fetch(url: str) -> str:
        if "who.int" in url:
            raise OSError
        return "new"

    try:
        assert check(db, fetch) == 4
        assert dict(db.execute("SELECT status,count(*) FROM checks GROUP BY status")) == {
            "changed": 2,
            "unavailable": 2,
        }
    finally:
        db.close()
