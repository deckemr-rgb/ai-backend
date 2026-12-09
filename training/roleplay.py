"""Studio lokal untuk rekaman simulasi, koreksi transkrip, dan pelatihan STT."""

import argparse
import asyncio
import csv
import hashlib
import json
import os
import subprocess
import tempfile
import wave
from datetime import datetime
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

import httpx
import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.schemas import TranscribeResult

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 32 * 1024 * 1024
MAX_MS = 300_000
SCENARIOS = {
    "latihan-asma": {
        "title": "Sesak setelah membersihkan gudang",
        "role": "Dokter dan pasien dewasa",
        "beats": [
            "Pasien ceritakan kapan sesak dimulai dan paparan debu. Sebutkan apakah ada demam.",
            "Dokter bacakan saturasi awal 94 persen dan pengukuran ulang 97 persen.",
            "Pasien koreksi kapan terakhir memakai inhaler. Dokter konfirmasi dua angka.",
        ],
    },
    "latihan-telinga": {
        "title": "Nyeri telinga setelah berenang",
        "role": "Dokter, orang tua, dan anak (dapat diperankan dua orang dewasa)",
        "beats": [
            "Orang tua sebutkan telinga yang sakit, kapan keluhan mulai, dan apakah ada cairan.",
            "Bandingkan suhu 37,8 derajat di rumah dengan 36,9 derajat di klinik.",
            "Dokter tanya riwayat alergi. Pasien atau orang tua boleh mengoreksi jawaban.",
        ],
    },
    "latihan-migrain": {
        "title": "Sakit kepala berulang saat bekerja",
        "role": "Dokter dan pasien dewasa",
        "beats": [
            "Pasien bandingkan nyeri hari ini dan kemarin. Sebutkan sisi, durasi, dan skala 0-10.",
            "Dokter tanya apakah ada muntah atau pandangan kabur. Jawab dalam kalimat lengkap.",
            "Ulangi nama dan dosis obat fiktif yang diminum. Bedakan dari rencana kontrol.",
        ],
    },
}


class ReviewSegment(BaseModel):
    start_ms: int = Field(ge=0, strict=True)
    end_ms: int = Field(gt=0, strict=True)
    text: str = Field(min_length=1, max_length=1800)


class Review(BaseModel):
    confirmed: bool
    segments: list[ReviewSegment] = Field(min_length=1, max_length=300)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        json.dump(value, file, ensure_ascii=False)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def create_app(args: argparse.Namespace) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    recordings = args.store / "recordings"
    runs = args.store / "runs"
    recordings.mkdir(parents=True, exist_ok=True)
    runs.mkdir(parents=True, exist_ok=True)
    lock = Lock()
    active: tuple[str, subprocess.Popen] | None = None
    transcribing: set[UUID] = set()

    async def require_demo_doctor(authorization: str = Header(default="")) -> dict:
        if not authorization.startswith("Bearer "):
            raise HTTPException(401, "Masuk ke MedVoice untuk membuka Fine-tuning.")
        try:
            async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
                response = await client.get(
                    f"http://127.0.0.1:{args.go_port}/api/v1/me",
                    headers={"Authorization": authorization},
                )
        except httpx.HTTPError as error:
            raise HTTPException(503, "Login MedVoice belum dapat diperiksa.") from error
        if response.status_code == 401:
            raise HTTPException(401, "Sesi login MedVoice telah berakhir.")
        if response.status_code != 200:
            raise HTTPException(403, "Fine-tuning tersedia untuk akun dokter demo.")
        profile = response.json().get("data", {})
        if (
            profile.get("email") != "budi@rs-saya.example"
            or profile.get("scoped")
            or profile.get("must_change_password")
            or "session:record" not in profile.get("permissions", [])
        ):
            raise HTTPException(403, "Fine-tuning tersedia untuk akun dokter demo.")

        return profile

    doctor_profile = Depends(require_demo_doctor)
    local_only = [doctor_profile]
    recovered = next(
        (
            (folder.name, read_json(folder / "process.json")["pid"])
            for folder in sorted(runs.iterdir(), reverse=True)
            if (folder / "process.json").is_file()
            and not (folder / "result" / "report.json").is_file()
            and process_exists(read_json(folder / "process.json")["pid"])
        ),
        None,
    )

    def existing(case: UUID) -> Path:
        folder = recordings / str(case)
        if not (folder / "session.json").is_file():
            raise HTTPException(404, "Rekaman tidak ditemukan.")
        return folder

    def session_summary(folder: Path) -> dict:
        result = read_json(folder / "session.json")
        if (folder / "reviewed.json").is_file():
            result["status"] = "approved"
        elif (folder / "draft.json").is_file():
            result["status"] = "draft"
        else:
            result["status"] = "recorded"
        return result

    def ai_client() -> httpx.Client:
        identity = read_json(args.identity)
        return httpx.Client(
            base_url=f"http://127.0.0.1:{args.ai_port}/ai/v1",
            headers={"X-AI-Service-Key": identity["ai"]},
            timeout=httpx.Timeout(1120, connect=5),
            trust_env=False,
        )

    @app.get("/health")
    def health() -> dict:
        return {"medvoice_fine_tuning": True}

    @app.get("/api/history-archive")
    def history_archive(profile: dict = doctor_profile) -> list:
        file = args.store / "history-archive.json"
        if not file.is_file():
            return []
        archive = read_json(file)
        if archive["owner"] != profile["id"] or profile["client"] != "rs-saya":
            raise HTTPException(403, "Arsip milik akun atau rumah sakit lain.")
        return archive["sessions"]

    @app.get("/api/studio", dependencies=local_only)
    def studio() -> dict:
        return {
            "scenarios": SCENARIOS,
            "training": training_running(),
            "sessions": [
                session_summary(folder)
                for folder in recordings.iterdir()
                if (folder / "session.json").is_file() and not folder.name.startswith(".")
            ],
            "runs": sorted(
                (folder.name for folder in runs.iterdir() if (folder / "manifest.jsonl").is_file()),
                reverse=True,
            ),
        }

    @app.post("/api/recordings/{scenario}", dependencies=local_only, status_code=201)
    async def upload(scenario: str, request: Request) -> dict:
        if scenario not in SCENARIOS:
            raise HTTPException(404, "Skenario tidak ditemukan.")
        if request.headers.get("X-Roleplay-Consent") != "yes":
            raise HTTPException(422, "Konfirmasi bahwa kasus fiktif dan peserta setuju direkam.")
        case = str(uuid4())
        with tempfile.TemporaryDirectory(prefix=f".{case}-", dir=recordings) as temporary:
            staging = Path(temporary)
            raw = staging / "input"
            size = 0
            with raw.open("wb") as file:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise HTTPException(413, "Ukuran rekaman maksimum 32 MB.")
                    file.write(chunk)
            if size == 0:
                raise HTTPException(422, "Rekaman kosong.")
            wav_path = staging / "audio.wav"
            try:
                with raw.open("rb") as source:
                    await normalize_audio(source, wav_path, args.ffmpeg)
                with wave.open(str(wav_path), "rb") as source:
                    duration = round(source.getnframes() * 1000 / source.getframerate())
            except (ValueError, wave.Error, EOFError) as error:
                raise HTTPException(
                    422, "Audio tidak dapat dibaca. Coba WAV, MP3, atau WebM."
                ) from error
            except TimeoutError as error:
                raise HTTPException(504, "Waktu konversi audio habis.") from error
            except OSError as error:
                raise HTTPException(503, "FFmpeg lokal belum dapat dijalankan.") from error
            if not 500 <= duration <= MAX_MS:
                raise HTTPException(422, "Durasi rekaman harus antara 0,5 detik dan 5 menit.")
            raw.unlink()
            result = {
                "id": case,
                "scenario": scenario,
                "duration_ms": duration,
                "created": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
            write_json(staging / "session.json", result)
            staging.rename(recordings / case)
        return result | {"status": "recorded"}

    @app.get("/api/recordings/{case}/audio", dependencies=local_only)
    def audio(case: UUID) -> FileResponse:
        return FileResponse(
            existing(case) / "audio.wav",
            media_type="audio/wav",
            headers={"Cache-Control": "no-store", "Cross-Origin-Resource-Policy": "same-origin"},
        )

    @app.get("/api/recordings/{case}", dependencies=local_only)
    def detail(case: UUID) -> dict:
        folder = existing(case)
        result = session_summary(folder)
        path = folder / ("reviewed.json" if result["status"] == "approved" else "draft.json")
        return result | {"segments": read_json(path)["segments"] if path.exists() else []}

    @app.post("/api/recordings/{case}/transcribe", dependencies=local_only)
    def transcribe(case: UUID) -> dict:
        folder = existing(case)
        with lock:
            if (folder / "reviewed.json").exists():
                raise HTTPException(409, "Transkrip sudah disetujui.")
            if (folder / "draft.json").exists():
                return read_json(folder / "draft.json")
            if case in transcribing or training_running():
                raise HTTPException(409, "Tunggu proses yang sedang berjalan.")
            transcribing.add(case)
        try:
            with ai_client() as client, (folder / "audio.wav").open("rb") as file:
                response = client.post(
                    "/transcribe", files={"file": ("audio.wav", file, "audio/wav")}
                )
                result = TranscribeResult.model_validate(response.raise_for_status().json())
            draft = {
                "model": result.model,
                "segments": [
                    {
                        "start_ms": item.start_ms,
                        "end_ms": item.end_ms,
                        "text": item.text,
                        "raw_text": item.raw_text,
                    }
                    for item in result.segments
                ],
            }
            with lock:
                write_json(folder / "draft.json", draft)
            return draft
        except (httpx.HTTPError, OSError, ValueError, KeyError) as error:
            raise HTTPException(
                502, "Transkripsi belum tersedia. Coba lagi atau isi segmen manual."
            ) from error
        finally:
            with lock:
                transcribing.discard(case)

    @app.post("/api/recordings/{case}/review", dependencies=local_only)
    def approve(case: UUID, review: Review) -> dict:
        if not review.confirmed:
            raise HTTPException(422, "Konfirmasi bahwa audio dan transkrip sudah ditinjau.")
        folder = existing(case)
        last_end = 0
        duration = read_json(folder / "session.json")["duration_ms"]
        segments = []
        for i, segment in enumerate(review.segments, 1):
            text = segment.text.strip()
            if not last_end <= segment.start_ms < segment.end_ms <= duration or not text:
                raise HTTPException(
                    422, f"Segmen {i} perlu teks dan waktu urut dalam durasi audio."
                )
            if segment.end_ms - segment.start_ms > 29_500:
                raise HTTPException(422, f"Pecah segmen {i} agar panjangnya maksimal 29,5 detik.")
            last_end = segment.end_ms
            segments.append(segment.model_dump() | {"text": text})
        with lock:
            if case in transcribing or (folder / "reviewed.json").exists():
                raise HTTPException(409, "Transkrip sedang diproses atau sudah disetujui.")
            write_json(folder / "reviewed.json", {"segments": segments})
        return {"status": "approved"}

    def training_running() -> bool:
        nonlocal recovered
        if active is not None:
            return active[1].poll() is None
        if recovered is not None and not process_exists(recovered[1]):
            recovered = None
        return recovered is not None

    @app.post("/api/runs", dependencies=local_only, status_code=202)
    def start_training() -> dict:
        nonlocal active
        with lock:
            if training_running() or transcribing:
                raise HTTPException(
                    409, "Tunggu proses transkripsi atau fine-tuning yang sedang berjalan."
                )
            folders = sorted(
                folder for folder in recordings.iterdir() if (folder / "reviewed.json").is_file()
            )
            if not folders:
                raise HTTPException(422, "Setujui sedikitnya satu transkrip simulasi dulu.")
            if not args.python.is_file() or not (args.model / "model.safetensors").is_file():
                raise HTTPException(503, "Python atau model dasar untuk pelatihan belum siap.")
            run_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8]
            run = runs / run_id
            run.mkdir()
            rows = []
            for folder in folders:
                session = read_json(folder / "session.json")
                with (folder / "audio.wav").open("rb") as file:
                    digest = hashlib.file_digest(file, "sha256").hexdigest()
                for filename in ("audio.wav", "reviewed.json"):
                    target = run / folder.name / filename
                    target.parent.mkdir(exist_ok=True)
                    os.link(folder / filename, target)
                rows.append(
                    {
                        "id": session["id"],
                        "scenario": session["scenario"],
                        "split": "train",
                        "source": "human_roleplay",
                        "review_status": "approved",
                        "sha256_audio": digest,
                        "audio": f"{folder.name}/audio.wav",
                        "transcript": f"{folder.name}/reviewed.json",
                    }
                )
            (run / "manifest.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
            )
            command = [
                str(args.python),
                "-u",
                "-m",
                "training.train_whisper",
                "--dataset",
                str(args.dataset),
                "--roleplay-dataset",
                str(run),
                "--model",
                str(args.model),
                "--output",
                str(run / "result"),
                "--ffmpeg",
                args.ffmpeg,
            ]
            try:
                with (run / "training.log").open("wb") as log:
                    process = subprocess.Popen(
                        command,
                        cwd=ROOT,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        env=os.environ | {"PYTHONUTF8": "1"},
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
            except OSError as error:
                raise HTTPException(503, "Proses fine-tuning gagal dijalankan.") from error
            active = (run_id, process)
            write_json(run / "process.json", {"pid": process.pid})
        return {"id": run_id, "status": "running", "sessions": len(rows)}

    @app.get("/api/runs/{run_id}", dependencies=local_only)
    def run_status(run_id: str) -> dict:
        run = runs / run_id
        if Path(run_id).name != run_id or not (run / "manifest.jsonl").is_file():
            raise HTTPException(404, "Run tidak ditemukan.")
        report = run / "result" / "report.json"
        log = run / "training.log"
        with lock:
            running = training_running()
            current = active[0] if active else recovered[0] if recovered else None
            status = "running" if running and current == run_id else "incomplete"
        result = read_json(report) if status != "running" and report.is_file() else None
        return {
            "id": run_id,
            "status": "completed" if result else status,
            "running": running,
            "sessions": len((run / "manifest.jsonl").read_text(encoding="utf-8").splitlines()),
            "log": log.read_text(encoding="utf-8", errors="replace").splitlines()[-6:]
            if log.is_file()
            else [],
            "test": result["test"] if result else None,
        }

    return app


async def normalize_audio(source, output: Path, ffmpeg: str) -> None:
    process = await asyncio.create_subprocess_exec(
        ffmpeg,
        "-nostdin",
        "-v",
        "error",
        "-protocol_whitelist",
        "pipe",
        "-i",
        "pipe:0",
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        "-t",
        "301",
        str(output),
        stdin=source,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        if await asyncio.wait_for(process.wait(), 30):
            raise ValueError("decode failed")
    except BaseException:
        if process.returncode is None:
            process.kill()
            await process.wait()
        raise


def process_exists(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True
    result = subprocess.run(
        ["tasklist.exe", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        timeout=5,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return any(
        len(row) >= 2 and row[0].casefold() == "python.exe" and row[1] == str(pid)
        for row in csv.reader(result.stdout.splitlines())
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=ROOT / ".local" / "roleplay")
    parser.add_argument("--dataset", type=Path, default=ROOT.parent / "Dataset-MedVoice-30")
    parser.add_argument("--runtime", type=Path, default=Path("D:/MedVoice-Tools"))
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--port", type=int, default=5190)
    parser.add_argument("--ai-port", type=int, default=28009)
    parser.add_argument("--go-port", type=int, default=28099)
    args = parser.parse_args()
    args.store = args.store.resolve()
    args.dataset = args.dataset.resolve()
    args.python = args.runtime.resolve() / "stt-training-venv" / "Scripts" / "python.exe"
    args.model = args.runtime.resolve() / "stt-training-model" / "whisper-small"
    args.identity = args.runtime.resolve() / "demo-native" / "secrets.json"
    uvicorn.run(create_app(args), host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
