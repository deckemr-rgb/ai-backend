"""Eksperimen LoRA transkripsi Indonesia dari Dataset-MedVoice-30."""

import argparse
import json
import random
import subprocess
from collections import Counter
from dataclasses import dataclass
from hashlib import file_digest, sha256
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import WhisperForConditionalGeneration, WhisperProcessor

from app.core.numbers import normalize_spoken
from eval.compare_stt import clinical_recall, tokens
from eval.run_stt import edit_distance, words

SAMPLE_RATE = 16_000
SAMPLES_PER_MS = SAMPLE_RATE // 1000
MAX_MS = 29_500
SEED = 42


@dataclass(frozen=True)
class Clip:
    case: str
    audio: np.ndarray
    turns: tuple[str, ...]

    @property
    def text(self) -> str:
        return " ".join(self.turns)


def load_clips(
    root: Path, ffmpeg: str, roleplay: Path | None = None
) -> tuple[dict[str, list[Clip]], list[dict]]:
    rows = [
        (directory, source, json.loads(line))
        for directory, source in (
            [(root, "synthetic_tts"), (roleplay, "human_roleplay")]
            if roleplay is not None
            else [(root, "synthetic_tts")]
        )
        for line in (directory / "manifest.jsonl").read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    subsets: dict[str, list[Clip]] = {"train": [], "validation": [], "test": []}
    cases: set[str] = set()
    inventory = []
    for directory, source, row in rows:
        case, split = row["id"], row["split"]
        if case in cases or split not in subsets or row["source"] != source:
            raise ValueError(f"ID, split, atau sumber tidak valid: {case}")
        if source == "human_roleplay" and (
            split != "train" or row.get("review_status") != "approved"
        ):
            raise ValueError(f"Simulasi manusia harus ditinjau dan masuk split train: {case}")
        cases.add(case)
        path = directory / row["audio"]
        with path.open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        if digest != row["sha256_audio"]:
            raise ValueError(f"Checksum audio tidak cocok: {case}")
        transcript = (directory / row["transcript"]).read_bytes()
        segments = json.loads(transcript)["segments"]
        if not segments:
            raise ValueError(f"Transkrip kosong: {case}")
        decoded = subprocess.run(
            [
                ffmpeg,
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(path),
                "-ac",
                "1",
                "-ar",
                str(SAMPLE_RATE),
                "-f",
                "s16le",
                "pipe:1",
            ],
            capture_output=True,
            check=True,
        )
        audio = np.frombuffer(decoded.stdout, dtype="<i2")
        groups: list[tuple[int, int, list[str]]] = []
        last_end = 0
        for segment in segments:
            start, end = segment["start_ms"], segment["end_ms"]
            if not last_end <= start < end or not segment["text"].strip():
                raise ValueError(f"Segmen transkrip tidak valid: {case}")
            last_end = end
            if groups and end - groups[-1][0] <= MAX_MS:
                group_start, _, texts = groups[-1]
                texts.append(segment["text"])
                groups[-1] = (group_start, end, texts)
            else:
                groups.append((start, end, [segment["text"]]))
        if last_end * SAMPLES_PER_MS > len(audio) + SAMPLES_PER_MS:
            raise ValueError(f"Segmen melebihi durasi audio: {case}")
        compressed = 0
        for start, end, texts in groups:
            signal = audio[start * SAMPLES_PER_MS : end * SAMPLES_PER_MS]
            if end - start > MAX_MS:
                adjusted = subprocess.run(
                    [
                        ffmpeg,
                        "-nostdin",
                        "-v",
                        "error",
                        "-f",
                        "s16le",
                        "-ar",
                        str(SAMPLE_RATE),
                        "-ac",
                        "1",
                        "-i",
                        "pipe:0",
                        "-af",
                        f"atempo={(end - start) / (MAX_MS - 200):.8f}",
                        "-f",
                        "s16le",
                        "pipe:1",
                    ],
                    input=signal.tobytes(),
                    capture_output=True,
                    check=True,
                )
                signal = np.frombuffer(adjusted.stdout, dtype="<i2")
                compressed += 1
            if not 0 < signal.size <= SAMPLE_RATE * 30:
                raise ValueError(f"Durasi klip tidak valid: {case}")
            subsets[split].append(Clip(case, signal, tuple(texts)))
        inventory.append(
            {
                "id": case,
                "split": split,
                "source": source,
                "clips": len(groups),
                "tempo_adjusted": compressed,
                "audio_sha256": digest,
                "transcript_sha256": sha256(transcript).hexdigest(),
            }
        )
    if not all(subsets.values()):
        raise ValueError("Setiap split harus berisi klip")
    return subsets, inventory


def features(processor, batch):
    return processor.feature_extractor(
        [clip.audio.astype(np.float32) / 32768 for clip in batch],
        sampling_rate=SAMPLE_RATE,
        return_attention_mask=True,
        return_tensors="pt",
    ).to("cuda", dtype=torch.float16)


@torch.inference_mode()
def evaluate(model, processor, clips, batch_size, train_turns):
    model.eval()
    started = perf_counter()
    totals: Counter = Counter()
    cases: set[str] = set()
    for offset in range(0, len(clips), batch_size):
        batch = clips[offset : offset + batch_size]
        predictions = processor.batch_decode(
            model.generate(
                **features(processor, batch),
                language="id",
                task="transcribe",
                return_timestamps=False,
                max_new_tokens=192,
                num_beams=1,
            ),
            skip_special_tokens=True,
        )
        for clip, prediction in zip(batch, predictions, strict=True):
            cases.add(clip.case)
            reference, hypothesis = words(clip.text), words(prediction)
            ref_norm, hyp_norm = normalize_spoken(clip.text), normalize_spoken(prediction)
            ref_chars, hyp_chars = "".join(reference), "".join(hypothesis)
            normalized_words = words(ref_norm)
            normalized_errors = edit_distance(normalized_words, words(hyp_norm))
            repeated = sum(tuple(words(turn)) in train_turns for turn in clip.turns)
            totals.update(turns=len(clip.turns), repeated_turns=repeated)
            if not repeated:
                totals.update(
                    unseen_clips=1,
                    unseen_words=len(normalized_words),
                    unseen_errors=normalized_errors,
                )
            totals.update(
                errors=edit_distance(reference, hypothesis),
                words=len(reference),
                char_errors=edit_distance(ref_chars, hyp_chars),
                chars=len(ref_chars),
                errors_norm=normalized_errors,
                words_norm=len(normalized_words),
            )
            for name, (hits, count) in clinical_recall(
                tokens(clip.text), tokens(prediction)
            ).items():
                totals.update({f"{name}_hit": hits, f"{name}_all": count})
    return {
        "cases": len(cases),
        "clips": len(clips),
        "wer": totals["errors"] / totals["words"],
        "wer_norm": totals["errors_norm"] / totals["words_norm"],
        "cer": totals["char_errors"] / totals["chars"],
        "seconds": round(perf_counter() - started, 1),
        "turns": totals["turns"],
        "turns_also_in_train": totals["repeated_turns"],
        "clips_without_repeated_turns": totals["unseen_clips"],
        "wer_norm_without_repeated_turns": (
            totals["unseen_errors"] / totals["unseen_words"] if totals["unseen_words"] else None
        ),
        "clinical_tokens": {
            name: {"hits": totals[f"{name}_hit"], "total": totals[f"{name}_all"]}
            for name in ("angka", "obat", "negasi", "satuan")
        },
    }


def train(model, processor, clips, batch_size, epochs):
    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad],
        lr=1e-4,
    )
    randomizer = random.Random(SEED)
    model.train()
    history = []
    for epoch in range(epochs):
        randomizer.shuffle(clips)
        running_loss = 0.0
        steps = 0
        for offset in range(0, len(clips), batch_size):
            batch = clips[offset : offset + batch_size]
            encoded = processor.tokenizer(
                [clip.text for clip in batch], padding=True, return_tensors="pt"
            ).to("cuda")
            labels = encoded.input_ids[:, 1:].masked_fill(encoded.attention_mask[:, 1:] == 0, -100)
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast(device_type="cuda", dtype=torch.float16):
                loss = model(**features(processor, batch), labels=labels, use_cache=False).loss
            if not torch.isfinite(loss):
                raise RuntimeError("Loss pelatihan tidak terhingga")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(
                [p for p in model.parameters() if p.requires_grad], 1.0, error_if_nonfinite=True
            )
            optimizer.step()
            running_loss += loss.item()
            steps += 1
            if steps == 1 or steps % 20 == 0:
                print(f"epoch={epoch + 1} step={steps} loss_mean={running_loss / steps:.4f}")
        history.append({"epoch": epoch + 1, "steps": steps, "loss_mean": running_loss / steps})
    return history


def load_model(path):
    return WhisperForConditionalGeneration.from_pretrained(
        path,
        dtype=torch.float16,
        use_safetensors=True,
    ).to("cuda")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--roleplay-dataset", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--eval-batch-size", type=int, default=8)
    args = parser.parse_args()
    if min(args.epochs, args.batch_size, args.eval_batch_size) < 1:
        parser.error("Epoch dan ukuran batch harus positif")
    if args.output.exists():
        parser.error("Direktori output sudah ada. Gunakan direktori baru.")
    if not torch.cuda.is_available():
        parser.error("PyTorch dengan CUDA diperlukan")

    torch.manual_seed(SEED)
    torch.set_num_threads(2)
    started = perf_counter()
    subsets, inventory = load_clips(args.dataset, args.ffmpeg, args.roleplay_dataset)
    train_turns = {tuple(words(turn)) for clip in subsets["train"] for turn in clip.turns}
    print("Klip:", {name: len(clips) for name, clips in subsets.items()})
    print("GPU:", torch.cuda.get_device_name())
    processor = WhisperProcessor.from_pretrained(args.model, language="id", task="transcribe")
    base = load_model(args.model)
    baseline_val = evaluate(
        base, processor, subsets["validation"], args.eval_batch_size, train_turns
    )
    print("Baseline validation:", baseline_val)
    adapter = get_peft_model(
        base,
        LoraConfig(
            r=8,
            lora_alpha=16,
            lora_dropout=0.05,
            target_modules=r"model\.decoder\.layers\.\d+\.(self_attn|encoder_attn)\.(q_proj|v_proj)",
        ),
    )
    trainable, total = adapter.get_nb_trainable_parameters()
    adapter.print_trainable_parameters()
    history = train(adapter, processor, subsets["train"], args.batch_size, args.epochs)
    args.output.mkdir(parents=True, exist_ok=False)
    adapter.save_pretrained(args.output / "adapter")
    del adapter, base

    base = load_model(args.model)
    baseline_test = evaluate(base, processor, subsets["test"], args.eval_batch_size, train_turns)
    print("Baseline test:", baseline_test)
    adapter = PeftModel.from_pretrained(base, args.output / "adapter")
    adapted_val = evaluate(
        adapter, processor, subsets["validation"], args.eval_batch_size, train_turns
    )
    print("LoRA validation:", adapted_val)
    adapted_test = evaluate(adapter, processor, subsets["test"], args.eval_batch_size, train_turns)
    print("LoRA test:", adapted_test)
    with (args.model / "model.safetensors").open("rb") as stream:
        model_hash = file_digest(stream, "sha256").hexdigest()
    report = {
        "source": (
            "eSpeak TTS and reviewed fictitious human role-play (train only)"
            if args.roleplay_dataset
            else "eSpeak TTS, synthetic, pending human review"
        ),
        "evaluation": "reference-aligned clips, stereo downmixed, greedy decoding",
        "model_path": str(args.model.resolve()),
        "model_sha256": model_hash,
        "seed": SEED,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "trainable_parameters": trainable,
        "total_parameters": total,
        "train": history,
        "validation": {"baseline": baseline_val, "lora": adapted_val},
        "test": {"baseline": baseline_test, "lora": adapted_test},
        "cases": inventory,
        "seconds": round(perf_counter() - started, 1),
        "peak_gpu_allocated_mib": round(torch.cuda.max_memory_allocated() / 2**20, 1),
    }
    pending_report = args.output / "report.pending.json"
    pending_report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    pending_report.replace(args.output / "report.json")


if __name__ == "__main__":
    main()
