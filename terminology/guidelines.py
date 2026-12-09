"""Local staging for reviewed guideline excerpts. Run with python -m terminology.guidelines."""

import argparse
import hashlib
import sqlite3
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path

DENGUE = "HK.01.07/Menkes/9845/2020"
URL = "https://jdih.kemkes.go.id/storage/documents/pdfs/2020kepmenkes9845.pdf"
DIGEST = "6ad741ee6a1b9c095bec7271004a8e831033ea3161c3d9c5078343324aef698b"
DDL = """
CREATE TABLE IF NOT EXISTS documents(
  digest TEXT PRIMARY KEY, source TEXT, url TEXT, version TEXT, title TEXT,
  effective TEXT, retrieved TEXT, rights TEXT);
CREATE TABLE IF NOT EXISTS pages(
  digest TEXT, page INTEGER, body TEXT, PRIMARY KEY(digest,page),
  FOREIGN KEY(digest) REFERENCES documents(digest));
CREATE TABLE IF NOT EXISTS reviews(
  id INTEGER PRIMARY KEY, digest TEXT, page INTEGER, quote TEXT, code TEXT, reviewer TEXT,
  decision TEXT CHECK(decision IN ('approved','withdrawn')), at TEXT,
  FOREIGN KEY(digest,page) REFERENCES pages(digest,page));
CREATE INDEX IF NOT EXISTS review_code ON reviews(code,digest,page);
"""


def stage(db: sqlite3.Connection, path: Path) -> int:
    PdfReader = import_module("pypdf").PdfReader  # offline ingestion dependency

    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DIGEST:
            raise ValueError("Dokumen berubah. Periksa rilis dan sumber sebelum impor.")
        stream.seek(0)
        pages = [
            (DIGEST, i, page.extract_text() or "")
            for i, page in enumerate(PdfReader(stream).pages, 1)
        ]
    db.execute(
        "INSERT OR IGNORE INTO documents VALUES(?,?,?,?,?,?,?,?)",
        (
            DIGEST,
            "JDIH Kemenkes",
            URL,
            DENGUE,
            "PNPK Infeksi Dengue pada Dewasa",
            "2020-11-30",
            datetime.now(UTC).isoformat(),
            "Lokal; redistribusi belum diperiksa",
        ),
    )
    db.executemany("INSERT OR IGNORE INTO pages VALUES(?,?,?)", pages)
    return len(pages)


def review(
    db: sqlite3.Connection, page: int, code: str, quote: str, reviewer: str, decision: str
) -> None:
    source = db.execute(
        "SELECT body FROM pages WHERE digest=? AND page=?", (DIGEST, page)
    ).fetchone()
    if not source or len(quote.strip()) < 12 or quote not in source[0] or not reviewer.strip():
        raise ValueError("Kutipan harus persis pada halaman sumber dan pemeriksa harus dicatat.")
    db.execute(
        "INSERT INTO reviews(digest,page,quote,code,reviewer,decision,at) VALUES(?,?,?,?,?,?,?)",
        (DIGEST, page, quote, code, reviewer, decision, datetime.now(UTC).isoformat()),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("stage").add_argument("pdf", type=Path)
    r = sub.add_parser("review")
    r.add_argument("--page", required=True, type=int)
    r.add_argument("--code", required=True)
    r.add_argument("--catalog", type=Path, required=True)
    r.add_argument("--quote", required=True)
    r.add_argument("--reviewer", required=True)
    r.add_argument("--decision", choices=["approved", "withdrawn"], required=True)
    args = parser.parse_args()
    db = sqlite3.connect(args.db)
    try:
        with db:
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript(DDL)
            if args.command == "stage":
                print(f"{stage(db, args.pdf)} halaman dalam staging")
            else:
                catalog = sqlite3.connect(args.catalog.resolve().as_uri() + "?mode=ro", uri=True)
                try:
                    if not catalog.execute(
                        "SELECT 1 FROM reference WHERE system='ICD10' AND code=? AND terminal=1",
                        (args.code,),
                    ).fetchone():
                        raise ValueError("Kode diagnosis tidak ditemukan")
                finally:
                    catalog.close()
                review(db, args.page, args.code, args.quote, args.reviewer, args.decision)
    finally:
        db.close()


if __name__ == "__main__":
    main()
