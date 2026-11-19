from app.api.schemas import AnalyzeSegment
from app.core.speakers import infer, label_unknown


def test_infer_roles_from_cues_and_turns() -> None:
    texts = [
        "Selamat siang, Bu. Kirana kenapa?",
        "Demam sudah tiga hari, Dok, naik turun.",
        "Ada muntah atau mimisan?",
        "Tidak ada sih.",
        "Suhunya 38,7, nadi 120.",
        "Karena ini demam hari ketiga, kita cek darah lengkap dulu ya.",
        "Oke, baik dok. Terima kasih.",
    ]
    assert infer(texts) == ["dokter", "pasien", "dokter", "pasien", "dokter", "dokter", "pasien"]


def test_neutral_segment_after_request_is_answer() -> None:
    texts = ["Kalau ada keluhan lain, boleh tolong coba sebutkan.", "Tapi tidak mengalaminya."]
    assert infer(texts) == ["dokter", "pasien"]


def test_known_speakers_are_kept() -> None:
    segments = [
        AnalyzeSegment(idx=0, start_ms=0, end_ms=1, speaker="pasien", text="Apakah ada sesak?"),
        AnalyzeSegment(idx=1, start_ms=1, end_ms=2, speaker="tidak_diketahui", text="Tidak."),
    ]
    assert label_unknown(segments) == segments
    unknown = [segment.model_copy(update={"speaker": "tidak_diketahui"}) for segment in segments]
    assert [segment.speaker for segment in label_unknown(unknown)] == ["dokter", "pasien"]
