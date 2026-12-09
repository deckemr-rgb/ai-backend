# Audit MedVoice, 26 November 2026

Lingkup pemeriksaan mencakup tiga repositori lokal, migrasi, kontrak antarservice, UI antrean dan review, penyimpanan latihan, katalog, serta jalur pengiriman. Demo berjalan di Windows dengan data sintetis.

| Area | Temuan pada jalur yang diperiksa | Tindak lanjut |
|---|---|---|
| Antrean dan identitas | Vue memakai token pengguna dan API Go. Izin membedakan perekaman, pemeriksaan, pengeditan, persetujuan dan pengiriman. | Uji tenant dan proteksi produksi secara independen. |
| Audio | MediaRecorder mengunggah kanal dokter/pasien atau campuran. FFmpeg mengubah format ke PCM. Whisper memakai VAD, konteks dan kosakata lokal. | Periksa ulang segmen yang dipengaruhi koreksi istilah. |
| Transkrip | Filter kemiripan 92 pada kalimat panjang dapat membuang perubahan dosis atau negasi. Kolom segmen hanya menyimpan hasil setelah normalisasi. | Pertahankan perubahan, simpan teks awal dan sediakan perbandingan. |
| Ekstraksi | Ollama memilih kutipan per jendela. Validator independen memeriksa kutipan, angka, negasi dan penutur. Model dapat melewatkan deklarasi eksplisit. | Tambah ekstraksi terbatas untuk deklarasi dokter, lindungi status tindakan dan penutur. |
| Pengodean | Katalog lokal sebelumnya memuat 5 diagnosis dan 5 tindakan nyata. Pencarian memindai embedding per sistem. | Impor sumber asli dan ukur jumlah node terminal, pisahkan judul resmi dan alias lokal. |
| SOAP | Editor menyimpan revisi dokter. Informasi status dapat hilang bila teks tindakan disingkat model. | Pertahankan kata rencana dan kutipan pembatalan di Plan. |
| Pengiriman | Go menyusun payload yang disetujui dan memilih adapter per faskes. Bundle FHIR yang ada mencakup Condition dan Composition. | Uji terhadap profil rawat jalan sandbox dan identitas faskes. |
| Evaluasi | Fixture, uji kontrak, pengujian browser, laporan WER dan validasi berbasis teks sudah tersedia. | Tambahkan regresi keselamatan dan uji audio dokter ke review lokal. |

Urutan pengerjaan mengikuti risiko kehilangan fakta, jejak audit, impor referensi, pengisian draf, lalu pengujian. [Perubahan dan berkas](implementation-changelog.md) | [Celah yang masih terbuka](known-limitations.md)
