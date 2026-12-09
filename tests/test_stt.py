import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.schemas import Mode
from app.config import Settings
from app.core.stt import STTEngine, STTError, decode_pcm, normalize_medical_terms
from app.main import create_app
from eval.run_stt import edit_distance, words

KEY = "fixture-transkripsi-fiktif-2026"


@pytest.mark.parametrize(
    ("heard", "expected"),
    [
        ("Satu aksi oksigen 94%.", "Saturasi oksigen 94%."),
        ("satu aksi di sembilan puluh enam persen", "saturasi di sembilan puluh enam persen"),
        ("satu aksi 96%", "saturasi 96%"),
        ("Satu aksi lagi.", "Satu aksi lagi."),
        ("fase shock atau denggi sok sindrom", "fase syok atau Dengue Shock Syndrome"),
        ("belum fase syok", "belum fase syok"),
        (
            "Terdapat asitas. Hasil tes darah belum keluar.",
            "Terdapat asites. Hasil tes darah belum keluar.",
        ),
    ],
)
def test_normalize_medical_terms(heard: str, expected: str) -> None:
    assert normalize_medical_terms(heard) == expected


def local_settings(path: Path) -> Settings:
    return Settings(
        ai_service_key=SecretStr(KEY),
        ai_provider="local",
        stt_model_path=path,
        stt_device="cpu",
        stt_compute_type="int8",
        stt_scratch=path,
    )


def make_wave(path: Path, seconds: float) -> bytes:
    with wave.open(str(path), "wb") as handle:
        handle.setparams((2, 2, 8000, 0, "NONE", "not compressed"))
        handle.writeframes(b"\0" * (int(8000 * seconds) * 4))
    return path.read_bytes()


@dataclass
class ModelSegment:
    start: float
    end: float
    text: str


class FixtureWhisper:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[str, int, bool]] = []

    def transcribe(
        self,
        audio: str | BinaryIO,
        *,
        language: str,
        beam_size: int,
        vad_filter: bool,
        initial_prompt: str,
        hotwords: str,
        condition_on_previous_text: bool,
    ) -> tuple[list[ModelSegment], None]:
        with wave.open(audio, "rb") as stream:
            assert (stream.getnchannels(), stream.getframerate()) == (1, 16000)
        assert vad_filter and "HbA1c" in initial_prompt and "amlodipin" in hotwords
        assert "asites" in initial_prompt and "asites" in hotwords
        self.calls.append((language, beam_size, condition_on_previous_text))
        if self.fail:
            raise RuntimeError("teks fiktif yang tidak boleh tampil")
        return [
            ModelSegment(-0.5, 0.25, "  Uji fiktif. "),
            ModelSegment(0.27, 0.3, "   "),
            ModelSegment(0.3, 2.5, "Lanjutan fiktif."),
        ], None


def test_decode_and_transcribe(tmp_path: Path) -> None:
    (tmp_path / "model.bin").write_bytes(b"fixture model fiktif")
    audio = make_wave(tmp_path / "fixture.wav", 1.0)
    fixture = FixtureWhisper()
    engine = STTEngine(local_settings(tmp_path), lambda _path, _settings: fixture)
    assert engine.health().status == "unloaded"
    engine.warmup()
    assert engine.health().status == "loaded"
    assert len(engine.health().digest) == 64
    modes: tuple[Mode, ...] = ("", "1", "p", "r")
    for mode in modes:
        transcript = engine.transcribe(audio, mode)
        assert transcript.language == "id"
        assert [(s.idx, s.start_ms, s.end_ms) for s in transcript.segments] == [
            (0, 0, 250),
            (1, 300, 1000),
        ]
        assert transcript.segments[0].text == "Uji fiktif."
    assert fixture.calls == [("id", 5, True), ("id", 1, False), ("id", 1, False), ("id", 3, False)]
    assert {path.name for path in tmp_path.iterdir()} == {"model.bin", "fixture.wav"}
    engine.unload()
    assert engine.health().status == "unloaded"
    digest = engine.health().digest
    engine.warmup()
    assert engine.health().digest == digest
    engine.unload()
    (tmp_path / "model.bin").write_bytes(b"fixture model fiktif revisi kedua")
    engine.warmup()
    assert engine.health().digest != digest


def test_model_and_inference_errors(tmp_path: Path) -> None:
    audio = make_wave(tmp_path / "fixture.wav", 0.5)
    engine = STTEngine(local_settings(tmp_path), lambda *_: FixtureWhisper(fail=True))
    engine.warmup()
    assert engine.health().status == "error"
    with pytest.raises(STTError, match=r"^stt_model_unavailable$"):
        engine.transcribe(audio, "")
    (tmp_path / "model.bin").write_bytes(b"fixture model fiktif")
    with pytest.raises(STTError, match=r"^stt_inference_failed$"):
        engine.transcribe(audio, "")
    assert engine.health().status == "error"


def test_decoder_rejects_invalid_and_oversize_audio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "fixture.wav"
    target = tmp_path / "pcm.wav"
    source.write_bytes(b"bukan audio")
    with pytest.raises(STTError, match=r"^invalid_audio$"):
        decode_pcm(source, target, "ffmpeg", 10)
    with pytest.raises(STTError, match=r"^audio_decoder_unavailable$"):
        decode_pcm(source, target, str(tmp_path / "absen"), 10)
    monkeypatch.setattr("app.core.stt.MAX_SECONDS", 1)
    make_wave(source, 2.0)
    with pytest.raises(STTError, match=r"^audio_too_long$"):
        decode_pcm(source, target, "ffmpeg", 10)


def test_decoder_timeout_is_sanitized(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def timeout(*_args: object, **_kwargs: object) -> None:
        raise subprocess.TimeoutExpired(cmd="teks fixture", timeout=1)

    monkeypatch.setattr("app.core.stt.subprocess.run", timeout)
    with pytest.raises(STTError, match=r"^audio_decode_timeout$"):
        decode_pcm(tmp_path / "source", tmp_path / "pcm.wav", "ffmpeg", 1)


def test_local_analysis_only_returns_manual(tmp_path: Path) -> None:
    with TestClient(create_app(local_settings(tmp_path))) as client:
        response = client.post(
            "/ai/v1/analyze",
            headers={"X-AI-Service-Key": KEY},
            json={
                "segments": [
                    {
                        "idx": 0,
                        "start_ms": 0,
                        "end_ms": 200,
                        "speaker": "dokter",
                        "text": "Percakapan fiktif.",
                    }
                ]
            },
        )
        assert response.status_code == 200
        assert response.json()["manual"] is True
        assert response.json()["items"] == response.json()["soap"] == response.json()["codes"] == []


def test_benchmark_metrics() -> None:
    assert words("Teks fiktif, SATU.") == ["teks", "fiktif", "satu"]
    assert edit_distance(["satu", "dua"], ["dua", "tiga"]) == 2
    assert edit_distance("kaki", "kaji") == 1


@dataclass
class ModelWord:
    start: float
    end: float
    word: str


@dataclass
class WordSegment:
    start: float
    end: float
    text: str
    words: list[ModelWord]


class WordWhisper(FixtureWhisper):
    def __init__(self) -> None:
        super().__init__()
        self.word_timestamps: list[bool] = []

    def transcribe(  # type: ignore[override]
        self, audio: str | BinaryIO, **options: object
    ) -> tuple[list[WordSegment], None]:
        self.word_timestamps.append(bool(options.get("word_timestamps")))
        spoken = [
            ModelWord(0.0, 1.0, " Ada"),
            ModelWord(1.0, 2.0, " alergi?"),
            ModelWord(9.0, 10.0, " Dulu"),
            ModelWord(10.0, 11.5, " gatal."),
            ModelWord(15.0, 16.0, " Baik"),
        ]
        return [
            WordSegment(0.0, 16.0, " Ada alergi? Dulu gatal. Baik", spoken),
            WordSegment(17.0, 18.0, " Singkat.", [ModelWord(17.0, 18.0, " Singkat.")]),
        ], None


@pytest.mark.parametrize("split", [True, False])
def test_long_segments_split_at_sentence_ends(tmp_path: Path, split: bool) -> None:
    (tmp_path / "model.bin").write_bytes(b"fixture model fiktif")
    audio = make_wave(tmp_path / "fixture.wav", 20.0)
    fixture = WordWhisper()
    settings = local_settings(tmp_path).model_copy(update={"stt_split_sentences": split})
    engine = STTEngine(settings, lambda _path, _settings: fixture)
    final = engine.transcribe(audio, "")
    rows = [(s.start_ms, s.end_ms, s.text) for s in final.segments]
    if split:
        # "Ada alergi? Dulu gatal. Baik" (28 karakter) selama 16 detik.
        assert [text for *_, text in rows] == ["Ada alergi?", "Dulu gatal.", "Baik", "Singkat."]
        assert [start for start, *_ in rows] == [0, 6857, 13714, 17000]
    else:
        assert rows == [(0, 16000, "Ada alergi? Dulu gatal. Baik"), (17000, 18000, "Singkat.")]
    engine.transcribe(audio, "p")
    # Stempel waktu kata tidak pernah diminta karena mengubah decoding.
    assert fixture.word_timestamps == [False, False]


class RepeatWhisper(WordWhisper):
    def transcribe(  # type: ignore[override]
        self, audio: str | BinaryIO, **options: object
    ) -> tuple[list[WordSegment], None]:
        return [
            WordSegment(0.0, 2.0, " Tensinya 158 per 96.", []),
            WordSegment(2.0, 3.0, " Tensinya 158 per 96.", []),
            WordSegment(3.0, 4.0, " Nadi 84.", []),
        ], None


def test_raw_transcript_retains_repeated_measurement_at_a_new_time(tmp_path: Path) -> None:
    (tmp_path / "model.bin").write_bytes(b"fixture model fiktif")
    audio = make_wave(tmp_path / "fixture.wav", 5.0)
    engine = STTEngine(local_settings(tmp_path), lambda _path, _settings: RepeatWhisper())
    recorded = engine.transcribe(audio, "").segments
    assert recorded[0].raw_text == "Tensinya 158 per 96."
    assert [s.text for s in recorded] == [
        "Tensinya 158/96.",
        "Tensinya 158/96.",
        "Nadi 84.",
    ]


def test_near_duplicate_segments_are_detected() -> None:
    from app.api.schemas import Segment
    from app.core.stt import repeated

    first = "Ini di ujung kaki mungkin sudah agak berkurang, nanti kita lakukan pemeriksaan."
    other = "Jadi untuk kaki, ini sudah agak berkurang, nanti kita lakukan pemeriksaan."
    history = [
        Segment(idx=0, start_ms=0, end_ms=1, text=first),
        Segment(idx=1, start_ms=1, end_ms=2, text=other),
    ]
    assert repeated(first, history)
    assert not repeated("Untuk amlodipin, saya naikkan jadi 10 mg.", history)
    assert not repeated("Ya.", [Segment(idx=0, start_ms=0, end_ms=1, text="Ya, dok.")])


@pytest.mark.parametrize(
    "before,after",
    [
        (
            "Dosis obat yang diminum setiap pagi adalah 5 mg.",
            "Dosis obat yang diminum setiap pagi adalah 50 mg.",
        ),
        (
            "Pasien mengatakan ada alergi setelah minum obat.",
            "Pasien mengatakan tidak ada alergi setelah minum obat.",
        ),
        (
            "Nyeri terasa terutama di bagian kaki kiri.",
            "Nyeri terasa terutama di bagian kaki kanan.",
        ),
    ],
)
def test_similar_clinical_corrections_survive(before: str, after: str) -> None:
    from app.api.schemas import Segment
    from app.core.stt import repeated

    assert not repeated(after, [Segment(idx=0, start_ms=0, end_ms=1000, text=before)])


@pytest.mark.parametrize(
    ("second", "expect_change"),
    [
        ("Saturasi oksigen 94%.", True),
        ("Saturasi oksigen 99%.", False),
        ("Satu aksi oksigen 94%.", False),
    ],
)
def test_verification_never_adopts_different_number(
    tmp_path: Path, second: str, expect_change: bool
) -> None:
    from app.core.stt import verify_medical_reading

    class Readback(FixtureWhisper):
        def transcribe(
            self, audio: str | BinaryIO, **options: object
        ) -> tuple[list[ModelSegment], None]:
            assert not options["hotwords"] and not options["condition_on_previous_text"]
            with wave.open(audio, "rb") as source:
                assert source.getnframes() == 4000
            return [ModelSegment(0, 0.5, second)], None

    path = tmp_path / "fixture.wav"
    make_wave(path, 1)
    raw = "Satu aksi oksigen 94%."
    candidate = "Saturasi oksigen 94%."
    assert verify_medical_reading(Readback(), str(path), 0.25, 0.75, raw, candidate) == (
        candidate if expect_change else raw,
        "verified" if expect_change else "confirm",
        second,
    )
