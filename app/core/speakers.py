"""Perkiraan penutur untuk audio satu mikrofon.

Pada audio campuran semua segmen berlabel `tidak_diketahui`, sehingga validator tidak dapat
membedakan hasil ukur dokter dari laporan pasien. Modul ini memberi label dokter/pasien dari
isyarat bahasa (pertanyaan, sapaan "dok", kalimat pemeriksaan) dan pergantian giliran.
Label hanya dipakai bila seluruh segmen tidak berlabel; label dari audio dua kanal tidak disentuh.
"""

import re
from collections.abc import Sequence

from app.api.schemas import AnalyzeSegment, Speaker

# Isyarat dokter: bertanya, meminta cerita, memeriksa, menyimpulkan, merencanakan.
DOCTOR_CUES: tuple[tuple[re.Pattern[str], float], ...] = (
    (re.compile(r"\?\s*$"), 1.5),
    (
        re.compile(
            r"\b(?:apakah|kira-kira|sejak kapan|berapa lama|bagaimana|ceritakan|ceritain|"
            r"boleh (?:tahu|minta|tolong|disebutkan|disebutin|diceritakan)|"
            r"coba (?:sebutkan|ceritakan))\b",
            re.I,
        ),
        1.0,
    ),
    (
        re.compile(
            r"\b(?:saya (?:periksa|cek|catat|tulis|naikkan|turunkan|minta|resepkan|berikan|"
            r"sarankan|rujuk|coba periksa|coba naikkan|akan minta)|kita (?:cek|periksa|lakukan|"
            r"rujuk|lihat|mulai|bahas|evaluasi)|setelah saya periksa|pemeriksaan hari ini|"
            r"tensinya|nadinya|suhunya|berat badannya|diagnosis|kemungkinan|rencana|rujukan|"
            r"kontrol (?:lagi|ulang)|jangan lupa|langsung ke igd|diminum|silakan|silahkan|"
            r"selamat (?:pagi|siang|sore|malam)|"
            r"saya (?:mau|ingin) (?:tanya|nanya|nanyain|menanyakan)|"
            r"bapak|ibu|tolong sebutkan|sebutkan|urutkan|tidak apa-apa|tercatat|dicatat|mencatat|"
            r"ruang periksa|pemeriksaan fisik|belum dilakukan|belum dikerjakan)\b",
            re.I,
        ),
        1.0,
    ),
    (re.compile(r"\b(?:pak|bu|dek|adik)\b\s*[,.?!]", re.I), 0.5),
    (re.compile(r"^\s*(?:oke|baik|nah|jadi)\b", re.I), 1.0),
    # Hasil ukur bernilai angka diucapkan oleh pemeriksa.
    (
        re.compile(
            r"\b(?:tekanan darah|tensi|nadi|suhu|saturasi|hemoglobin|hba1c|gula darah|kreatinin|"
            r"berat badan|kekuatan)\b[^.?!]*\d",
            re.I,
        ),
        1.0,
    ),
)
# Isyarat pasien atau pendamping: menyapa "dok", menceritakan keluhan sendiri, jawaban pendek.
PATIENT_CUES: tuple[tuple[re.Pattern[str], float], ...] = (
    (re.compile(r"\bdok\b", re.I), 2.0),
    (
        re.compile(
            r"\b(?:saya|aku|anak saya|dia)\b[^.?!]*\b(?:sakit|nyeri|pusing|kesemutan|demam|batuk|"
            r"lemas|mual|muntah|lupa|terasa|kerasa|merasa|minum|bawa|membawa|ingat|sudah bisa|"
            r"belum|mengalami|tidak tahu|kurang pasti)\b",
            re.I,
        ),
        1.0,
    ),
    (
        re.compile(
            # Jawaban pendek; kalimat yang berakhir tanda tanya tidak dihitung.
            r"^\s*(?:ya|iya|tidak|nggak|ngga|gak|enggak|belum|sudah|boleh|ada|betul|tapi)\b"
            r"(?![^?]*\?\s*$)",
            re.I,
        ),
        0.75,
    ),
    (re.compile(r"\bterima kasih\b", re.I), 0.5),
)
# Pertanyaan atau permintaan bercerita; segmen netral sesudahnya dianggap jawaban.
QUESTION = re.compile(
    r"\?\s*$|\b(?:boleh (?:tolong|disebutkan|disebutin|diceritakan)|coba (?:sebutkan|ceritakan)|"
    r"ceritakan|ceritain)\b",
    re.I,
)


def score(text: str) -> float:
    """Positif condong ke dokter, negatif condong ke pasien."""
    doctor = sum(weight for pattern, weight in DOCTOR_CUES if pattern.search(text))
    patient = sum(weight for pattern, weight in PATIENT_CUES if pattern.search(text))
    return doctor - patient


def infer(texts: Sequence[str]) -> list[Speaker]:
    roles: list[Speaker] = []
    previous: Speaker | None = None
    asked = False
    for text in texts:
        value = score(text)
        role: Speaker
        if value >= 1:
            role = "dokter"
        elif value <= -0.75:
            role = "pasien"
        elif asked:
            # Segmen netral setelah pertanyaan dokter biasanya jawaban.
            role = "pasien"
        else:
            role = previous or "dokter"
        roles.append(role)
        asked = role == "dokter" and bool(QUESTION.search(text))
        previous = role
    return roles


def label_unknown(segments: list[AnalyzeSegment]) -> list[AnalyzeSegment]:
    if not segments or any(segment.speaker != "tidak_diketahui" for segment in segments):
        return segments
    roles = infer([segment.text for segment in segments])
    return [
        segment.model_copy(update={"speaker": role})
        for segment, role in zip(segments, roles, strict=True)
    ]
