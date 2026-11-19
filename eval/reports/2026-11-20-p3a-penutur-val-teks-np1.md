# Evaluasi Dataset-MedVoice-30 — p3a-penutur-val-teks-np1

> Label: **draf, belum ditinjau klinisi; suara sintesis TTS**. Mode `text`, split validation, 6 kasus.

- Model LLM: qwen2.5:7b-instruct-q4_K_M@845dbda0ea48
- Model STT: referensi
- Hash prompt: 250a55c417e4
- Kasus jatuh ke mode manual: 0
- Observasi: `D:\MedVoice-Tools\eval30-runs\p3a-penutur-val-teks-np1\observations.json`
- Perintah: `python -m eval.run_eval30 --mode text --splits validation --name p3a-penutur-val-teks-np1`

## Ringkasan

| Metrik | Semua | validation |
| --- | --- | --- |
| `cases` | 6 | 6 |
| `wer` | 0.000 | 0.000 |
| `cer` | 0.000 | 0.000 |
| `item_precision` | 0.126 | 0.126 |
| `item_recall` | 0.438 | 0.438 |
| `omission_rate` | 0.562 | 0.562 |
| `wer_norm` | 0.000 | 0.000 |
| `cer_norm` | 0.000 | 0.000 |
| `item_precision_norm` | 0.219 | 0.219 |
| `item_recall_norm` | 0.729 | 0.729 |
| `omission_rate_norm` | 0.271 | 0.271 |
| `status_relaxed_norm` | 0 | 0 |
| `items_predicted` | 167 | 167 |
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
| `item_precision` | 0.127 | 0.140 | 0.106 |
| `item_recall` | 0.500 | 0.500 | 0.312 |
| `omission_rate` | 0.500 | 0.500 | 0.688 |
| `wer_norm` | 0.000 | 0.000 | 0.000 |
| `cer_norm` | 0.000 | 0.000 | 0.000 |
| `item_precision_norm` | 0.226 | 0.204 | 0.227 |
| `item_recall_norm` | 0.875 | 0.688 | 0.625 |
| `omission_rate_norm` | 0.125 | 0.312 | 0.375 |
| `soap_unsupported_auto` | 0.000 | 0.000 | 0.000 |
| `soap_unsupported_reviewed` | - | - | - |

## Per kanal

| Metrik | campuran | dua_kanal |
| --- | --- | --- |
| `wer` | 0.000 | 0.000 |
| `cer` | 0.000 | 0.000 |
| `item_precision` | 0.146 | 0.099 |
| `item_recall` | 0.560 | 0.304 |
| `omission_rate` | 0.440 | 0.696 |
| `wer_norm` | 0.000 | 0.000 |
| `cer_norm` | 0.000 | 0.000 |
| `item_precision_norm` | 0.217 | 0.221 |
| `item_recall_norm` | 0.800 | 0.652 |
| `omission_rate_norm` | 0.200 | 0.348 |
| `soap_unsupported_auto` | 0.000 | 0.000 |
| `soap_unsupported_reviewed` | - | - |

## Butir per bidang

| Bidang | Presisi ketat | Recall ketat | Presisi norm | Recall norm |
| --- | --- | --- | --- | --- |
| diagnosis | 0.000 | - | 0.000 | - |
| edukasi | 0.000 | - | 0.000 | - |
| keluhan_lain | 0.143 | 0.786 | 0.160 | 0.857 |
| keluhan_utama | 0.312 | 0.385 | 0.438 | 0.538 |
| obat | 0.000 | - | - | - |
| pemeriksaan_fisik | 0.000 | 0.000 | 0.214 | 0.600 |
| penunjang | 0.000 | 0.000 | 0.000 | 0.000 |
| rencana | 0.000 | 0.000 | 1.000 | 0.667 |
| riwayat | 0.263 | 0.714 | 0.368 | 1.000 |
| tanda_vital | 0.000 | 0.000 | 1.000 | 1.000 |
| tindakan | 0.000 | - | 0.000 | - |

## Latensi (ms)

| Tahap | p50 | p95 |
| --- | --- | --- |
| analyze | 44664 | 54398 |
