# Perubahan implementasi, 26 November 2026

| Komponen | Berkas pemilik perubahan | Dampak di aplikasi lokal |
|---|---|---|
| Audio dan bukti | ai-backend/app/core/stt.py, app/api/schemas.py | Simpan ucapan mentah, hasil koreksi, pembacaan ulang dan status pemeriksaan. Bandingkan koreksi yang memerlukan pemeriksaan audio. |
| Penutur, ekstraksi, SOAP dan kode | app/lexicon/pencarian_icd.json, app/core/lexicon.py, speakers.py, analyze.py, validate.py, codes.py, terminology.py, app/main.py | Deklarasi diagnosis eksplisit pada kanal dokter mempunyai jalur ekstraksi tambahan. Bukti penutur yang belum pasti serta ambiguitas audio menahan autofill. Status rencana/pembatalan dipertahankan. |
| Referensi | terminology/importers/catalog2010.py, terminology/guidelines.py, terminology/source_check.py | Importer ber-digest, pedoman berhalaman, keputusan penelaah yang dapat ditarik serta pemeriksaan perubahan sumber berkala. |
| Penyimpanan | BE-MEDVOICE/migrations/000010_segment_raw dan 000011_segment_verification (up/down), internal/pkg/aiclient/aiclient.go dan internal/features/consult/consult.{domain,dto,pipeline,repository,service}.go | Teks awal, alternatif audio dan status tersedia melalui review API. Penyimpanan SOAP, perubahan kode dan approval mengunci sesi yang sama. Approval memeriksa versi terbaru dalam transaksi. Alasan koreksi kode bersifat opsional. |
| Review | FE-MEDVOICE/src/views/ResultPanel.vue dan TrainingView.vue, src/components/CodesPanel.vue dan ClinicalItems.vue | Membandingkan transkrip, membuka sumber kode, memberi alasan, menerima, mengganti, menolak atau menghapus kode. Hasil pencarian terlambat tidak boleh muncul pada butir berikutnya. |
| Status admin | FE-MEDVOICE/src/views/admin/SystemStatus.vue | Jumlah kode per sistem, jumlah diagnosis dengan kutipan disetujui, halaman dalam staging, waktu snapshot dan kondisi sumber. |
| Simulasi dan operasi | ai-backend/training/roleplay.py dan scripts/demo-up-native.ps1 | Referensi berbasis kode melalui API Go dan layanan AI, rekam versi model pada draf latihan, dukungan refresh Go dan migrasi lokal. |
| Regresi | ai-backend/tests/test_stt.py, test_analysis.py, test_terminology.py, test_knowledge.py, e2e/demo.spec.js, eval/paired_transcript.py | Pengujian koreksi angka, label penutur, keputusan ekstraktor, kode judul resmi, provenance, staging pedoman dan browser. |

Arsip lokal resmi beserta katalog disimpan di ai-backend/.local. Snapshot yang diaktifkan adalah terminology-who-cms-2010.sqlite. Task Scheduler Windows memeriksa checksum setiap Senin pukul 09.00 waktu workstation dengan nama “MedVoice - Cek sumber terminologi lokal”. Hasil masuk source-checks.sqlite. Perubahan sumber menunggu keputusan manusia.

[Audit sistem](medvoice-system-audit.md) · [Hasil evaluasi](clinical-validation-report.md) · [Keterbatasan](known-limitations.md)
