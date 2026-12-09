import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from hashlib import blake2s
from math import sqrt
from pathlib import Path
from struct import pack, unpack
from typing import Protocol

from rapidfuzz.fuzz import WRatio

from app.api.schemas import (
    Candidate,
    CodeRef,
    CodeReference,
    CodeSystem,
    GuidelineExcerpt,
    KnowledgeCoverage,
    SourceCheck,
    TerminologyStatus,
)
from app.core.lexicon import ICD_SEARCH_TERMS
from app.core.llm import LLMError, OllamaClient
from app.core.validate import normalize

FIXTURE_EMBEDDING = "fixture-trigram-v1"


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class FixtureEmbedder:
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        embeddings = []
        for text in texts:
            vector = [0.0] * 128
            words = f" {normalize(text)} "
            for start in range(len(words) - 2):
                digest = blake2s(words[start : start + 3].encode(), digest_size=2).digest()
                vector[digest[0] % len(vector)] += 1 if digest[1] & 1 else -1
            embeddings.append(vector)
        return embeddings


class VerifiedEmbedder:
    def __init__(self, ollama: OllamaClient, version: str) -> None:
        self.ollama = ollama
        self.version = version

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if self.ollama.identify() != self.version:
            raise LLMError("terminology_embedding_version_mismatch")
        return self.ollama.embed(texts)


def unit_vector(vector: list[float]) -> list[float]:
    magnitude = sqrt(sum(value * value for value in vector))
    return [value / magnitude for value in vector] if magnitude else vector


def encode_embedding(vector: list[float]) -> bytes:
    return pack(f"<{len(vector)}f", *unit_vector(vector))


class Terminology:
    def __init__(self, path: Path, embedder: Embedder) -> None:
        self.path = path.resolve()
        self.embedder = embedder

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        finally:
            connection.close()

    def embedding_model(self) -> str:
        with self.connection() as connection:
            row = connection.execute("SELECT embedding_model FROM metadata").fetchone()
        if row is None:
            raise sqlite3.DatabaseError("terminology_metadata_missing")
        return str(row["embedding_model"])

    def coverage(self) -> KnowledgeCoverage | None:
        with self.connection() as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='source'").fetchone():
                return None
            verified_at = conn.execute("SELECT min(verified_at) FROM source").fetchone()[0]
        path = self.path.with_name("guidelines.sqlite")
        if not path.is_file():
            return None
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            verified, pages, documents = db.execute(
                "SELECT (SELECT count(DISTINCT code) FROM reviews r WHERE decision='approved' "
                "AND NOT EXISTS (SELECT 1 FROM reviews n WHERE n.id>r.id AND n.code=r.code "
                "AND n.digest=r.digest AND n.page=r.page AND n.quote=r.quote)), "
                "(SELECT count(*) FROM pages), (SELECT count(*) FROM documents)"
            ).fetchone()
        checks = []
        monitor = self.path.with_name("source-checks.sqlite")
        if monitor.is_file():
            with closing(sqlite3.connect(monitor.as_uri() + "?mode=ro", uri=True)) as db:
                for name, when, status in db.execute(
                    "SELECT c.source,c.checked_at,c.status FROM checks c JOIN "
                    "(SELECT source,max(id) AS id FROM checks GROUP BY source) latest "
                    "ON latest.id=c.id ORDER BY c.source"
                ):
                    checks.append(SourceCheck(source=name, checked_at=when, status=status))
        return KnowledgeCoverage(
            source_checks=checks,
            verified_diagnoses=verified,
            staged_pages=pages,
            guidelines=documents,
            catalog_verified_at=verified_at,
        )

    def status(self) -> list[TerminologyStatus]:
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT system, version, count(*) AS count FROM entries GROUP BY system, version"
            ).fetchall()
        return [
            TerminologyStatus(code=row["system"], version=row["version"], count=row["count"])
            for row in rows
        ]

    def lookup(self, system: CodeSystem, code: str) -> CodeRef | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT code, display FROM entries WHERE system = ? AND code = ? COLLATE NOCASE",
                (system, code),
            ).fetchone()
        return CodeRef(code=row["code"], display=row["display"]) if row else None

    def exact_term(self, system: CodeSystem, term: str) -> CodeRef | None:
        with self.connection() as connection:
            if not connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'exact_terms'"
            ).fetchone():
                return None  # Indeks lama tetap dapat memberi saran sampai dibangun ulang.
            rows = connection.execute(
                """
                SELECT entries.code, entries.display FROM exact_terms
                JOIN entries ON entries.id = exact_terms.entry_id
                WHERE exact_terms.system = ? AND exact_terms.term = ? LIMIT 2
                """,
                (system, term),
            ).fetchall()
        return CodeRef(code=rows[0]["code"], display=rows[0]["display"]) if len(rows) == 1 else None

    def reference(self, system: CodeSystem, code: str) -> CodeReference | None:
        with self.connection() as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='reference'").fetchone():
                return None
            row = conn.execute(
                "SELECT r.title,r.notation,r.chapter,s.url,s.verified_at FROM reference r "
                "JOIN source s ON s.id=r.source WHERE r.system=? AND r.code=?",
                (system, code),
            ).fetchone()
        if row is None:
            return None
        excerpts = []
        guidelines = self.path.with_name("guidelines.sqlite")
        if system == "ICD10" and guidelines.is_file():
            with closing(sqlite3.connect(guidelines.as_uri() + "?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                records = db.execute(
                    "SELECT r.quote,r.page,d.title,d.url,d.version FROM reviews r "
                    "JOIN documents d ON d.digest=r.digest WHERE r.code=? "
                    "AND r.decision='approved' "
                    "AND NOT EXISTS (SELECT 1 FROM reviews n WHERE n.id>r.id AND n.code=r.code "
                    "AND n.digest=r.digest AND n.page=r.page AND n.quote=r.quote) ORDER BY r.page",
                    (code,),
                )
                excerpts = [GuidelineExcerpt.model_validate(dict(record)) for record in records]
        return CodeReference(**dict(row), guidelines=excerpts)

    def reference_title(self, system: CodeSystem, title: str) -> CodeRef | None:
        with self.connection() as connection:
            if not connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='reference'"
            ).fetchone():
                return None
            rows = connection.execute(
                "SELECT code,title FROM reference WHERE system=? AND terminal=1 "
                "AND title=? COLLATE NOCASE LIMIT 2",
                (system, title.strip()),
            ).fetchall()
        return CodeRef(code=rows[0]["code"], display=rows[0]["title"]) if len(rows) == 1 else None

    def manual_search(self, system: CodeSystem, query: str, limit: int) -> list[Candidate]:
        alternate = ICD_SEARCH_TERMS.get(normalize(query)) if system == "ICD10" else None
        if alternate:
            with self.connection() as conn:
                has_reference = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='reference' AND type='table'"
                ).fetchone()
            if has_reference:
                return self.search(system, alternate, limit)
        return self.search(system, query, limit)

    def search(self, system: CodeSystem, query: str, limit: int) -> list[Candidate]:
        cleaned = normalize(query)
        if len(cleaned) < 2:
            return []
        exact = self.lookup(system, query.strip())
        if exact:
            return [Candidate(**exact.model_dump(), sim=1.0)]
        tokens = " OR ".join(f'"{word}"*' for word in cleaned.split()[:20])
        with self.connection() as connection:
            ranked = connection.execute(
                """
                SELECT entries.id FROM entries_fts
                JOIN entries ON entries.id = entries_fts.rowid
                WHERE entries_fts MATCH ? AND entries.system = ?
                ORDER BY bm25(entries_fts), entries.code LIMIT 100
                """,
                (tokens, system),
            ).fetchall()
            rank = {row["id"]: index for index, row in enumerate(ranked)}
            needle = unit_vector(self.embedder.embed([cleaned])[0])
            decode = f"<{len(needle)}f"
            candidates = []
            for row in connection.execute(
                "SELECT id, code, display, search_text, embedding FROM entries WHERE system = ?",
                (system,),
            ):
                if len(row["embedding"]) != len(needle) * 4:
                    raise sqlite3.DatabaseError("terminology_embedding_mismatch")
                vector = unpack(decode, row["embedding"])
                semantic = max(0, sum(a * b for a, b in zip(needle, vector, strict=True)))
                lexical = WRatio(cleaned, row["search_text"]) / 100
                position = rank.get(row["id"])
                bm25 = 1 / (1 + position * 0.08) if position is not None else 0.0
                if bm25 or lexical >= 0.63 or semantic >= 0.63:
                    score = min(1.0, 0.55 * lexical + 0.25 * semantic + 0.20 * bm25)
                    candidates.append(
                        Candidate(code=row["code"], display=row["display"], sim=score)
                    )
        return sorted(candidates, key=lambda item: (-item.sim, item.code))[:limit]
