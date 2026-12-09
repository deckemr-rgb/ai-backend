"""Replay the previous segment filter on the same recognized audio for a paired comparison."""

import argparse
import json
import os
from pathlib import Path
from time import monotonic

import httpx
from rapidfuzz.fuzz import ratio

from app.api.schemas import TranscribeResult
from app.core.numbers import normalize_spoken
from app.core.stt import normalize_medical_terms
from eval.run_stt import edit_distance, words


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--port", type=int, default=28009)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    records = [
        json.loads(line)
        for line in (args.dataset / "manifest.jsonl").read_text(encoding="utf-8-sig").splitlines()
    ]
    rows = []
    with httpx.Client(
        base_url=f"http://127.0.0.1:{args.port}/ai/v1",
        timeout=600,
        headers={"X-AI-Service-Key": os.environ["AI_SERVICE_KEY"]},
        trust_env=False,
    ) as client:
        for row in records:
            if row["split"] != "test" or row["source"] != "synthetic_tts":
                continue
            reference = json.loads(
                (args.dataset / row["transcript"]).read_text(encoding="utf-8-sig")
            )
            expected = words(normalize_spoken(" ".join(x["text"] for x in reference["segments"])))
            start = monotonic()
            with (args.dataset / row["audio"]).open("rb") as audio:
                response = client.post(
                    "/transcribe", files={"file": ("synthetic.wav", audio, "audio/wav")}
                )
            result = TranscribeResult.model_validate(response.raise_for_status().json())
            old: list[str] = []
            for seg in result.segments:
                if seg.raw_text is None:
                    raise ValueError("Raw transcript unavailable")
                text = normalize_spoken(normalize_medical_terms(seg.raw_text)).casefold()
                if not any(
                    prev == text or (len(text) >= 25 and ratio(prev, text) >= 92)
                    for prev in old[-3:]
                ):
                    old.append(text)
            rows.append(
                {
                    "id": row["id"],
                    "model": result.model,
                    "words": len(expected),
                    "previous_edits": edit_distance(expected, words(" ".join(old))),
                    "current_edits": edit_distance(
                        expected, words(" ".join(s.text for s in result.segments))
                    ),
                    "stt_seconds": round(monotonic() - start, 2),
                }
            )
            print(row["id"], flush=True)
    if not rows:
        raise ValueError("No synthetic test split")
    args.report.write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
