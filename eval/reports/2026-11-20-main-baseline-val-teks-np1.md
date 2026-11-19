# Evaluasi Dataset-MedVoice-30 — main-baseline-val-teks-np1

> Label: **draf, belum ditinjau klinisi; suara sintesis TTS**. Mode `text`, split validation, 6 kasus.

- Model LLM: qwen2.5:7b-instruct-q4_K_M@845dbda0ea48
- Model STT: referensi
- Hash prompt: 250a55c417e4
- Kasus jatuh ke mode manual: 0
- Observasi: `D:\MedVoice-Tools\eval30-runs\main-baseline-val-teks-np1\observations.json`
- Perintah: `python -m eval.run_eval30 --mode text --splits validation --name main-baseline-val-teks-np1`

## Ringkasan

| Metrik | Semua | validation |
| --- | --- | --- |
| `cases` | 6 | 6 |
| `wer` | 0.000 | 0.000 |
| `cer` | 0.000 | 0.000 |
| `item_precision` | 0.115 | 0.115 |
| `item_recall` | 0.375 | 0.375 |
| `omission_rate` | 0.625 | 0.625 |
| `wer_norm` | 0.000 | 0.000 |
| `cer_norm` | 0.000 | 0.000 |
| `item_precision_norm` | 0.218 | 0.218 |
| `item_recall_norm` | 0.667 | 0.667 |
| `omission_rate_norm` | 0.333 | 0.333 |
| `status_relaxed_norm` | 4 | 4 |
| `items_predicted` | 157 | 157 |
| `soap_unsupported_auto` | 0.000 | 0.000 |
| `soap_unsupported_reviewed` | - | - |
| `missed_recall` | - | - |
| `codes_top_1` | - | - |
| `codes_top_5` | - | - |
| `confidence_ece` | - | - |
| `confidence_count` | 0 | 0 |
| `vram_peak_mib` | - | - |

## Per spesialisasi

| Metrik | anak | penyakit_dalam | saraf |
| --- | --- | --- | --- |
| `wer` | 0.000 | 0.000 | 0.000 |
| `cer` | 0.000 | 0.000 | 0.000 |
| `item_precision` | 0.133 | 0.151 | 0.045 |
| `item_recall` | 0.500 | 0.500 | 0.125 |
| `omission_rate` | 0.500 | 0.500 | 0.875 |
| `wer_norm` | 0.000 | 0.000 | 0.000 |
| `cer_norm` | 0.000 | 0.000 | 0.000 |
| `item_precision_norm` | 0.241 | 0.220 | 0.179 |
| `item_recall_norm` | 0.875 | 0.688 | 0.438 |
| `omission_rate_norm` | 0.125 | 0.312 | 0.562 |
| `soap_unsupported_auto` | 0.000 | 0.000 | 0.000 |
| `soap_unsupported_reviewed` | - | - | - |

## Per kanal

| Metrik | campuran | dua_kanal |
| --- | --- | --- |
| `wer` | 0.000 | 0.000 |
| `cer` | 0.000 | 0.000 |
| `item_precision` | 0.128 | 0.099 |
| `item_recall` | 0.440 | 0.304 |
| `omission_rate` | 0.560 | 0.696 |
| `wer_norm` | 0.000 | 0.000 |
| `cer_norm` | 0.000 | 0.000 |
| `item_precision_norm` | 0.215 | 0.221 |
| `item_recall_norm` | 0.680 | 0.652 |
| `omission_rate_norm` | 0.320 | 0.348 |
| `soap_unsupported_auto` | 0.000 | 0.000 |
| `soap_unsupported_reviewed` | - | - |

## Butir per bidang

| Bidang | Presisi ketat | Recall ketat | Presisi norm | Recall norm |
| --- | --- | --- | --- | --- |
| diagnosis | 0.000 | - | 0.000 | - |
| edukasi | 0.000 | - | 0.000 | - |
| keluhan_lain | 0.111 | 0.571 | 0.129 | 0.643 |
| keluhan_utama | 0.238 | 0.385 | 0.381 | 0.615 |
| obat | 0.000 | - | - | - |
| pemeriksaan_fisik | 0.000 | 0.000 | 0.200 | 0.400 |
| penunjang | 0.000 | 0.000 | 0.000 | 0.000 |
| rencana | 0.000 | 0.000 | 1.000 | 0.667 |
| riwayat | 0.278 | 0.714 | 0.389 | 1.000 |
| tanda_vital | 0.000 | 0.000 | 1.000 | 1.000 |
| tindakan | 0.000 | - | 0.000 | - |

## Latensi (ms)

| Tahap | p50 | p95 |
| --- | --- | --- |
| analyze | 51726 | 58538 |
