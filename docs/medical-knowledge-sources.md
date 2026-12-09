# Sumber dan tata kelola

| Sumber | Rilis dan cakupan lokal | Cara memeriksa |
|---|---|---|
| WHO ICD-10 | Meta dan ClaML Inggris 2010. Arsip pertama berisi kode terminal dan induk, arsip kedua rubrik. | Digest SHA-256 tiap arsip wajib sama dengan nilai dalam importer. |
| CMS ICD-9-CM | Version 28, efektif 1 Oktober 2010. Hanya daftar judul panjang prosedur SG dimuat. | Arsip diambil ulang dari CMS dan cocok dengan checksum lokal. |
| Kemenkes | PNPK infeksi dengue dewasa, KMK HK.01.07/Menkes/9845/2020, 64 halaman. | Digest PDF diperiksa sebelum ekstraksi per halaman. Semua halaman masuk staging. |
| SATUSEHAT | Dokumentasi membedakan ICD-10 dan ICD-9-CM 2010 dari ICD-IM 2026 untuk pembiayaan iDRG. | Periksa ulang lampiran profil spesifik sebelum pertukaran data. |

Pada setiap indeks, tabel source menyimpan penerbit melalui pengenal sumber, URL, digest dan waktu verifikasi. Tabel reference menyimpan baris sumber. Tabel documents dan pages menyimpan versi pedoman dan halaman. Review mencatat kutipan persis, kode diagnosis, pemeriksa dan keputusan per waktu. Penarikan kutipan menambah keputusan baru. Dokumen dengan digest baru membutuhkan pemeriksaan sebelum masuk snapshot. Pemeriksa klinis berwenang harus mengelola akses tulis pada berkas ini.

Unduhan dan hasil ekstraksi disimpan di direktori lokal yang diabaikan Git. Hak integrasi, distribusi dan terjemahan komersial perlu verifikasi per penerbit. SNOMED CT, LOINC dan KFA resmi belum diimpor.

[WHO](https://icdcdn.who.int/icd10/index.html) | [CMS](https://www.cms.gov/medicare/coding-billing/icd-10-codes/icd-9-cm-diagnosis-procedure-codes-abbreviated-and-full-code-titles) | [PNPK](https://jdih.kemkes.go.id/documents/keputusan-menteri-kesehatan-nomor-hk0107menkes98452020) | [SATUSEHAT](https://satusehat.kemkes.go.id/platform/docs/id/terminology/)
