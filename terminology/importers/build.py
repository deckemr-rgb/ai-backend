import argparse
import csv
import re
import sqlite3
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from app.config import Settings
from app.core.llm import OllamaClient
from app.core.terminology import FIXTURE_EMBEDDING, Embedder, FixtureEmbedder, encode_embedding
from app.core.validate import normalize

ROOT = Path(__file__).resolve().parents[1]
SYSTEMS = {"ICD10", "ICD9CM", "KFA", "LOINC"}
SCHEMA = """
CREATE TABLE metadata (embedding_model TEXT NOT NULL);
CREATE TABLE entries (
    id INTEGER PRIMARY KEY,
    system TEXT NOT NULL CHECK (system IN ('ICD10', 'ICD9CM', 'KFA', 'LOINC')),
    version TEXT NOT NULL,
    code TEXT NOT NULL COLLATE NOCASE,
    display TEXT NOT NULL,
    search_text TEXT NOT NULL,
    embedding BLOB NOT NULL,
    UNIQUE (system, code)
);
CREATE VIRTUAL TABLE entries_fts USING fts5(search_text, tokenize='unicode61');
CREATE TABLE exact_terms (
    system TEXT NOT NULL,
    term TEXT NOT NULL,
    entry_id INTEGER NOT NULL REFERENCES entries(id),
    PRIMARY KEY (system, term, entry_id)
) WITHOUT ROWID;
"""


@dataclass(frozen=True)
class Entry:
    system: str
    version: str
    code: str
    display: str
    search_text: str
    exact_terms: tuple[str, ...] = ()


def read_entries(paths: list[Path], *, fixture: bool) -> list[Entry]:
    entries = []
    versions: dict[str, str] = {}
    for source in paths:
        with source.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if reader.fieldnames != ["system", "version", "code", "display", "aliases"]:
                raise ValueError("Header CSV wajib system,version,code,display,aliases")
            for number, row in enumerate(reader, start=2):
                if None in row or any(value is None for value in row.values()):
                    raise ValueError(f"Jumlah kolom salah pada baris {number}")
                system, version, code, display, aliases = (value.strip() for value in row.values())
                if (
                    system not in SYSTEMS
                    or not 1 <= len(version) <= 100
                    or not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{0,79}", code, re.ASCII | re.I)
                    or not 1 <= len(display) <= 350
                    or not normalize(display)
                    or len(aliases) > 800
                    or fixture != code.upper().startswith("FAKE-")
                ):
                    raise ValueError(f"Terminologi tidak sah pada baris {number}")
                if versions.setdefault(system, version) != version:
                    raise ValueError(f"Versi ganda untuk {system}")
                label = f"CONTOH FIKTIF — {display}" if fixture else display
                entries.append(
                    Entry(
                        system,
                        version,
                        code,
                        label,
                        normalize(f"{display} {aliases}"),
                        ()
                        if fixture
                        else tuple(
                            sorted(
                                {
                                    term
                                    for value in [display, *aliases.split(";")]
                                    if (term := normalize(value))
                                }
                            )
                        ),
                    )
                )
    if not entries:
        raise ValueError("Berkas terminologi kosong")
    return entries


def build(path: Path, entries: list[Entry], model: str, embedder: Embedder) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temporary:
        staged = Path(temporary) / "index.sqlite"
        connection = sqlite3.connect(staged)
        dimension: int | None = None
        try:
            with connection:
                connection.executescript(SCHEMA)
                connection.execute("INSERT INTO metadata VALUES (?)", (model,))
                for start in range(0, len(entries), 16):
                    group = entries[start : start + 16]
                    vectors = embedder.embed([entry.search_text for entry in group])
                    for entry, vector in zip(group, vectors, strict=True):
                        dimension = dimension or len(vector)
                        if not dimension or len(vector) != dimension:
                            raise ValueError("Dimensi embedding terminologi tidak seragam")
                        cursor = connection.execute(
                            """
                            INSERT INTO entries
                                (system, version, code, display, search_text, embedding)
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                entry.system,
                                entry.version,
                                entry.code,
                                entry.display,
                                entry.search_text,
                                encode_embedding(vector),
                            ),
                        )
                        connection.executemany(
                            "INSERT INTO exact_terms VALUES (?, ?, ?)",
                            [(entry.system, term, cursor.lastrowid) for term in entry.exact_terms],
                        )
                connection.execute(
                    "INSERT INTO entries_fts(rowid, search_text) "
                    "SELECT id, search_text FROM entries"
                )
        finally:
            connection.close()
        staged.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Bangun indeks SQLite dari terminologi berlisensi")
    parser.add_argument("--fixture", action="store_true", help="Pakai fixture berkode FAKE-")
    parser.add_argument("--demo-icd", action="store_true", help="Pakai subset ICD untuk demo lokal")
    parser.add_argument("--input", action="append", type=Path, default=[])
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.demo_icd and (args.fixture or args.input):
        parser.error("--demo-icd memakai sumber tetap untuk demo lokal")
    if not (args.fixture or args.demo_icd or args.input):
        parser.error("Pilih --fixture, --demo-icd, atau --input resmi dengan hak penggunaan")
    if args.output.exists():
        parser.error("Pilih nama keluaran baru agar indeks aktif tidak tertimpa")
    embedder: Embedder
    if args.fixture or args.demo_icd:
        model = FIXTURE_EMBEDDING
        embedder = FixtureEmbedder()
    else:
        settings = Settings()  # type: ignore[call-arg]
        ollama = OllamaClient(settings.ollama_url, settings.terminology_embedding_model)
        model = ollama.identify()
        embedder = ollama
    inputs = args.input or [ROOT / "fixtures" / "codes_fiktif.csv"]
    if args.demo_icd:
        subset = read_entries([ROOT / "fixtures" / "icd_demo_2010.csv"], fixture=False)
        demo_versions = {item.system: item.version for item in subset}
        entries = [
            replace(item, version=demo_versions[item.system])
            if item.system in demo_versions
            else item
            for item in read_entries(inputs, fixture=True)
        ]
        entries.extend(subset)
    else:
        entries = read_entries(inputs, fixture=args.fixture)
    build(args.output, entries, model, embedder)
    print(f"Indeks berisi {len(entries)} entri dengan model {model}")


if __name__ == "__main__":
    main()
