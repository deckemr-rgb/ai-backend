import json
import re
from collections.abc import Callable
from pathlib import Path
from time import monotonic

from pydantic import Field

from app.api.schemas import (
    Candidate,
    ClinicalField,
    CodeReason,
    CodeSuggestion,
    CodeSystem,
    Contract,
    Item,
)
from app.core.llm import OllamaClient
from app.core.terminology import Terminology
from app.core.validate import NEGATION, PLANNED, UNCERTAIN, negates, normalize

SYSTEM: dict[ClinicalField, CodeSystem] = {
    "diagnosis": "ICD10",
    "tindakan": "ICD9CM",
    "obat": "KFA",
    "penunjang": "LOINC",
}
RERANK_PROMPT = (Path(__file__).resolve().parents[1] / "prompts" / "rerank_v1.md").read_text(
    encoding="utf-8"
)
Ranker = Callable[[str, list[Candidate]], str]
AUTO_FILL_EXCLUDED = re.compile(
    r"\b(?:riwayat|sebelumnya|pernah|banding|ddx|atau|risiko|berisiko|disingkirkan|"
    r"belum (?:pasti|terkonfirmasi|dapat disingkirkan|didiagnosis)|"
    r"pertimbangkan|pertimbangan|evaluasi untuk)\b",
    re.I,
)
COMPLETED_PROCEDURE = re.compile(
    r"\b(?:(?:sudah|telah)\s+(?:(?:saya|kami|kita)\s+)?|selesai\s+)"
    r"(?:dilakukan|melakukan|diberikan|memberikan|dikerjakan|mengerjakan|"
    r"dipasang|memasang|dijalankan|menjalankan)\b",
    re.I,
)
PROCEDURE_PREFIX = re.compile(r"^(?:tindakan|saya|kami|kita)\s+", re.I)
PROCEDURE_NOT_COMPLETED = re.compile(
    r"\b(?:belum|jika|bila|kalau|seandainya|sebelum|dibatalkan|ditunda)\b", re.I
)
CURRENT_DIAGNOSIS = re.compile(
    r"(?:^|[,.;])\s*diagnosis(?:\s+(?:saya|pasien|saat ini))?\s*(?:adalah\b|:)\s*", re.I
)
ASCITES_WITH_ADDITIONAL_FINDING = re.compile(r"^asites\s*,\s*yang disertai\b", re.I)


class Choice(Contract):
    code: str = Field(max_length=80)


def fixture_ranker(_query: str, candidates: list[Candidate]) -> str:
    code = candidates[0].code
    # ICD demo dapat dicari dan dipilih dokter. Pemeringkat fixture hanya menyarankan kode tiruan.
    return code if code.startswith("FAKE-") else ""


def select_with_ollama(client: OllamaClient, query: str, candidates: list[Candidate]) -> str:
    schema = Choice.model_json_schema()
    schema["properties"]["code"]["enum"] = ["", *(candidate.code for candidate in candidates)]
    payload = {
        "query": query,
        "candidates": [candidate.model_dump(exclude={"sim"}) for candidate in candidates],
    }
    raw = client.generate(
        RERANK_PROMPT, json.dumps(payload, ensure_ascii=False), schema, timeout=20
    )
    return Choice.model_validate_json(raw).code


def ineligible(item: Item) -> CodeReason:
    if {"status_tindakan_perlu_tinjauan", "audio_perlu_konfirmasi"}.intersection(item.reasons):
        return "butir_ditandai"
    if item.status == "dinegasi":
        return "dinegasi_tidak_dikodekan"
    if UNCERTAIN.search(item.evidence):
        return "dugaan_tidak_dikodekan"
    if item.status == "direncanakan":
        return "direncanakan_tidak_dikodekan"
    if item.field == "diagnosis" and item.status != "dinyatakan_dokter":
        return "bukan_diagnosis_dokter"
    return "butir_ditandai" if item.verdict == "ditandai" else ""


def completed_procedure_term(item: Item) -> str:
    if item.status != "dinyatakan_dokter":
        return ""
    statement = PROCEDURE_PREFIX.sub("", item.teks.strip(), count=1)
    if match := COMPLETED_PROCEDURE.match(statement):
        statement = PROCEDURE_PREFIX.sub("", statement[match.end() :].strip(), count=1)
    term = normalize(statement)
    if not term:
        return ""
    phrase = rf"\b{re.escape(term)}\b"
    completed = COMPLETED_PROCEDURE.pattern
    confirmation = re.compile(
        rf"(?:{completed}\s+(?:(?:adalah|berupa|yaitu|tindakan)\s+)?{phrase}"
        rf"|{phrase}\s+{completed})",
        re.I,
    )
    for clause in re.split(r"(?<=[.!?;])|[\n,]", item.evidence):
        if (
            confirmation.search(normalize(clause))
            and "?" not in clause
            and not PROCEDURE_NOT_COMPLETED.search(clause)
            and not NEGATION.search(clause)
            and not PLANNED.search(clause)
        ):
            return term
    return ""


def diagnosis_term(item: Item) -> tuple[str, str]:
    quote = item.evidence
    if ASCITES_WITH_ADDITIONAL_FINDING.match(item.teks.strip()):
        explicit = CURRENT_DIAGNOSIS.search(quote)
        if explicit and ASCITES_WITH_ADDITIONAL_FINDING.match(quote[explicit.end() :]):
            return "asites", quote[explicit.end() :]
    return normalize(item.teks), quote


class CodeMappingTimeout(Exception):
    pass


def map_codes(
    index: Terminology, items: list[Item], rank: Ranker, *, max_seconds: float = 70
) -> list[CodeSuggestion]:
    stop = monotonic() + max_seconds
    versions = {table.code: table.version for table in index.status()}
    suggestions = []
    for item_index, item in enumerate(items):
        if monotonic() >= stop:
            raise CodeMappingTimeout
        system = SYSTEM.get(item.field)
        if system is None or item.verdict == "ditolak" or system not in versions:
            continue
        reason = ineligible(item)
        suggestion = CodeSuggestion(
            item_index=item_index,
            system=system,
            system_version=versions[system],
            candidates=[],
            suggested_code="",
            suggested_display="",
            state="kosong",
            reason=reason,
        )
        suggestions.append(suggestion)
        query = (item.nama if system == "KFA" else item.teks).strip()
        if system == "ICD9CM" and reason == "direncanakan_tidak_dikodekan":
            term = normalize(query)
            if (
                f" {term} " in f" {normalize(item.evidence)} "
                and (exact := index.exact_term(system, term)) is not None
            ):
                suggestion.suggested_code = exact.code
                suggestion.suggested_display = exact.display
            continue
        term, quote = (
            diagnosis_term(item)
            if system == "ICD10"
            else (
                completed_procedure_term(item) if system == "ICD9CM" else normalize(query),
                item.evidence,
            )
        )
        corrected_negation = (
            reason == "butir_ditandai"
            and system == "ICD10"
            and item.reasons == ["status_negasi_dikoreksi"]
            and quote != item.evidence
            and item.status == "dinyatakan_dokter"
        )
        if reason and not corrected_negation:
            continue
        if (
            system in {"ICD10", "ICD9CM"}
            and term
            and f" {term} " in f" {normalize(quote)} "
            and not AUTO_FILL_EXCLUDED.search(quote)
            and not negates(item.evidence, item.teks)
            and (exact := index.exact_term(system, term)) is not None
        ):
            suggestion.candidates = [Candidate(**exact.model_dump(), sim=1.0)]
            suggestion.suggested_code = suggestion.final_code = exact.code
            suggestion.suggested_display = exact.display
            suggestion.state = "terisi"
            suggestion.reason = ""
            continue
        if reason:
            continue
        if (
            system in {"ICD10", "ICD9CM"}
            and term
            and f" {term} " in f" {normalize(quote)} "
            and not AUTO_FILL_EXCLUDED.search(quote)
            and not negates(quote, item.teks)
            and (reference := index.reference_title(system, query)) is not None
        ):
            suggestion.candidates = [Candidate(**reference.model_dump(), sim=1.0)]
            suggestion.suggested_code = reference.code
            suggestion.suggested_display = reference.display
            suggestion.state = "saran"
            continue
        suggestion.candidates = index.search(system, query, 5)
        if not suggestion.candidates:
            suggestion.reason = "tidak_ada_kandidat"
            continue
        selected = rank(query, suggestion.candidates)
        if not selected:
            suggestion.reason = "llm_tidak_ada_yang_cocok"
            continue
        allowed = {candidate.code for candidate in suggestion.candidates}
        if selected not in allowed or (entry := index.lookup(system, selected)) is None:
            suggestion.reason = "kode_tidak_ada_di_tabel"
            continue
        suggestion.suggested_code = entry.code
        suggestion.suggested_display = entry.display
        suggestion.state = "saran"
        suggestion.reason = "keyakinan_rendah"
    return suggestions
