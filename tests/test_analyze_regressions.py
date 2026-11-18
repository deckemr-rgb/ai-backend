import json
import time
from typing import Any

from app.api.schemas import AnalyzeRequest, AnalyzeSegment, Speaker
from app.core.analyze import analyze


def segment(idx: int, text: str, speaker: Speaker = "dokter") -> AnalyzeSegment:
    return AnalyzeSegment(
        idx=idx, start_ms=idx * 1000, end_ms=(idx + 1) * 1000, speaker=speaker, text=text
    )


class QuotePicker:
    """LLM tiruan: memilih kutipan yang teksnya persis sama dengan `quote`."""

    def __init__(self, picks: list[dict[str, str]]) -> None:
        self.picks = picks

    def identify(self) -> str:
        return "tiruan-fiktif"

    def unload(self) -> None:
        return None

    def generate(self, prompt: str, data: str, schema: dict[str, Any]) -> str:
        quotes = {row["text"]: row["quote_id"] for row in json.loads(data)}
        items = []
        for pick in self.picks:
            if pick["quote"] in quotes:
                fields = {key: value for key, value in pick.items() if key != "quote"}
                items.append({"quote_id": quotes[pick["quote"]], **fields})
        return json.dumps({"items": items})


def test_bp_quote_points_to_answer() -> None:
    # Model menunjuk kalimat sebelum angka tekanan darah; layanan harus menjangkar ulang.
    source = segment(
        0,
        "Baik, saya periksa dulu ya. Tensinya seratus lima puluh delapan per sembilan puluh "
        "enam, nadi delapan puluh empat kali per menit.",
        "tidak_diketahui",
    )
    llm = QuotePicker(
        [
            {
                "quote": "Baik, saya periksa dulu ya.",
                "field": "tanda_vital",
                "status": "dilaporkan_pasien",
                "teks": "Tensinya 158/96",
            }
        ]
    )
    result = analyze(AnalyzeRequest(segments=[source]), llm, "uji")
    [item] = result.items
    assert "158/96" in item.evidence
    assert "angka_tidak_didukung" not in item.reasons
    assert "teks_tidak_didukung" not in item.reasons
    assert any("158/96" in sentence.text for sentence in result.soap)


def test_negation_across_turns() -> None:
    question = segment(0, "Ada nyeri dada?")
    answer = segment(1, "Tidak.", "pasien")
    for quote in ("Ada nyeri dada? Tidak.", "Tidak."):
        llm = QuotePicker(
            [
                {
                    "quote": quote,
                    "field": "keluhan_lain",
                    "status": "dinegasi",
                    "teks": "tidak ada nyeri dada",
                }
            ]
        )
        result = analyze(AnalyzeRequest(segments=[question, answer]), llm, "uji")
        [item] = result.items
        assert item.status == "dinegasi"
        assert item.evidence == "Ada nyeri dada? Tidak"
        assert item.segment_idxs == [0, 1]
        assert item.verdict == "diterima", item.reasons


def test_allergy_fact_in_second_answer_sentence() -> None:
    question = segment(0, "Ada alergi obat, Pak?")
    answer = segment(1, "Ada, Dok. Dulu gatal-gatal setelah minum amoksisilin.", "pasien")
    llm = QuotePicker(
        [
            {
                "quote": "Ada alergi obat, Pak? Ada, Dok.",
                "field": "alergi",
                "status": "dilaporkan_pasien",
                "teks": "gatal-gatal setelah minum amoksisilin",
            }
        ]
    )
    result = analyze(AnalyzeRequest(segments=[question, answer]), llm, "uji")
    [item] = result.items
    assert "amoksisilin" in item.evidence
    assert item.verdict == "diterima", item.reasons


def test_reanchor_keeps_supported_choice() -> None:
    # Kutipan yang sudah mendukung butir tidak dipindah walau ada kutipan lain yang mirip.
    first = segment(0, "Tensinya 158 per 96. Target tensinya di bawah 130 per 80.")
    llm = QuotePicker(
        [
            {
                "quote": "Target tensinya di bawah 130/80.",
                "field": "rencana",
                "status": "direncanakan",
                "teks": "target tensinya di bawah 130/80",
            }
        ]
    )
    result = analyze(AnalyzeRequest(segments=[first]), llm, "uji")
    [item] = result.items
    assert item.evidence == "Target tensinya di bawah 130/80"


def test_unsupported_item_without_better_quote_stays_flagged() -> None:
    source = segment(0, "Pasien datang kontrol rutin.", "pasien")
    llm = QuotePicker(
        [
            {
                "quote": "Pasien datang kontrol rutin.",
                "field": "tanda_vital",
                "status": "dilaporkan_pasien",
                "teks": "suhu 39 derajat",
            }
        ]
    )
    result = analyze(AnalyzeRequest(segments=[source]), llm, "uji")
    [item] = result.items
    assert "angka_tidak_didukung" in item.reasons


class HeldOllama(QuotePicker):
    """LLM tiruan yang menahan respons seperti Ollama dingin atau macet."""

    def __init__(self, hold: float) -> None:
        super().__init__([])
        self.hold = hold
        self.released = False

    def generate(self, prompt: str, data: str, schema: dict[str, Any]) -> str:
        time.sleep(self.hold)
        return json.dumps({"items": []})

    def unload(self) -> None:
        self.released = True


def test_ollama_timeout_falls_back_to_manual() -> None:
    llm = HeldOllama(hold=5)
    started = time.monotonic()
    result = analyze(
        AnalyzeRequest(segments=[segment(0, "Pasien demam tiga hari.", "pasien")]),
        llm,
        "uji",
        budget_seconds=0.5,
    )
    elapsed = time.monotonic() - started
    assert result.manual and not result.items
    assert elapsed < 1.5
    assert llm.released
