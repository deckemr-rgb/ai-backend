"""Build a pinned, local-only 2010 reference index from WHO and CMS releases."""

import argparse
import hashlib
import sqlite3
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from app.core.terminology import FIXTURE_EMBEDDING, FixtureEmbedder
from app.core.validate import normalize
from terminology.importers.build import ROOT, Entry, build, read_entries

SOURCES = {
    "who-meta": (
        "https://icdcdn.who.int/icd10/meta/icd102010enMeta.zip",
        "9527c5fbbd2fb28935e915573212b2f28bc81b409e89d3b5c92b062f4880c350",
    ),
    "who-claml": (
        "https://icdcdn.who.int/icd10/claml/icd102010en.xml.zip",
        "b13b4ffe44140c30b176ae91de76aba9465d4ce0c9f183ab9ced506f0bff9ad1",
    ),
    "cms": (
        "https://www.cms.gov/medicare/coding/icd9providerdiagnosticcodes/downloads/cmsv28_master_descriptions.zip",
        "48e984f0d915ee0aea0aaf576d1af18806c391e4959b77251d640dfed8da5da9",
    ),
}


def checked_member(source: str, path: Path, member: str) -> bytes:
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SOURCES[source][1]:
            raise ValueError(f"Arsip berbeda dari rilis yang diperiksa: {source}")
        stream.seek(0)
        with ZipFile(stream) as archive:
            return archive.read(member)


def import_catalog(meta: Path, claml: Path, cms: Path, output: Path) -> None:
    local = {
        (r.system, r.code): r
        for r in read_entries([ROOT / "fixtures/icd_demo_2010.csv"], fixture=False)
    }
    entries = read_entries([ROOT / "fixtures/codes_fiktif.csv"], fixture=True)
    entries = [entry for entry in entries if entry.system not in {"ICD10", "ICD9CM"}]
    references = []
    xml = ET.fromstring(checked_member("who-claml", claml, "icd102010en.xml"))
    titles = checked_member("who-meta", meta, "codes.txt").decode("cp1252")
    procedures = checked_member("cms", cms, "CMS28_DESC_LONG_SG.txt").decode("cp1252")

    def add(
        system: str,
        code: str,
        title: str,
        source: str,
        line: int,
        chapter: str,
        terminal: bool,
        notation: str,
    ) -> None:
        references.append((system, code, title, source, line, chapter, terminal, notation))
        if not terminal:
            return
        overlay = local.get((system, code))
        entries.append(
            Entry(
                system,
                "2010",
                code,
                overlay.display if overlay else title,
                normalize(title + " " + (overlay.search_text if overlay else "")),
                overlay.exact_terms if overlay else (),
            )
        )

    for line, row in enumerate(titles.splitlines(), 1):
        fields = row.split(";")
        add("ICD10", fields[6], fields[8], "who-meta", line, fields[3], fields[1] == "T", fields[5])
    for line, row in enumerate(procedures.splitlines(), 1):
        digits, title = row.split(None, 1)
        add("ICD9CM", digits[:2] + "." + digits[2:], title, "cms", line, "", True, digits)
    notes = [
        (node.attrib["code"], rubric.attrib["kind"], " ".join("".join(label.itertext()).split()))
        for node in xml.findall("Class")
        for rubric in node.findall("Rubric")
        for label in rubric.findall("Label")
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        db = Path(temp) / "catalog.sqlite"
        build(db, entries, FIXTURE_EMBEDDING, FixtureEmbedder())
        conn = sqlite3.connect(db)
        try:
            with conn:
                conn.executescript("""
                    CREATE TABLE source(id TEXT PRIMARY KEY,url TEXT,sha256 TEXT,verified_at TEXT);
                    CREATE TABLE reference(system TEXT,code TEXT,title TEXT,source TEXT,
                      line INTEGER,
                      chapter TEXT,terminal INTEGER,notation TEXT,PRIMARY KEY(system,code));
                    CREATE TABLE rubric(code TEXT,kind TEXT,label TEXT);
                    CREATE INDEX rubric_code ON rubric(code);
                """)
                stamp = datetime.now(UTC).isoformat()
                conn.executemany(
                    "INSERT INTO source VALUES (?,?,?,?)",
                    [(key, *value, stamp) for key, value in SOURCES.items()],
                )
                conn.executemany("INSERT INTO reference VALUES (?,?,?,?,?,?,?,?)", references)
                conn.executemany("INSERT INTO rubric VALUES (?,?,?)", notes)
        finally:
            conn.close()
        db.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("meta", "claml", "cms", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Pilih snapshot baru agar indeks sebelumnya dapat dipulihkan")
    import_catalog(args.meta, args.claml, args.cms, args.output)
