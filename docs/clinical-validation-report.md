# Validasi MedVoice lokal, 26 November 2026

## Perbandingan transkripsi

Pada pemeriksaan akhir, 186 tes Python lulus dengan cakupan 92,08% pada modul yang diukur. Build frontend berhasil. Uji browser sesi fiktif `590c2ba3-44b9-419a-a7d8-11d8ef1911b9` selesai dalam 9,8 detik. API referensi R18 mengembalikan judul Ascites untuk dokter yang login dan HTTP 401 untuk permintaan tanpa login.

Enam percakapan panjang dari split test sintetis memuat total 2.501 kata referensi setelah normalisasi. Whisper Large V3 Turbo memproses ulang seluruh berkas. Untuk tiap hasil, skrip merekonstruksi pascapemrosesan lama dari teks awal model, lalu menghitung jarak edit berbobot jumlah kata. Perbandingan ini menguji pascapemrosesan pada keluaran decoder yang sama. Angka tersebut tidak mengukur perubahan perangkat keras atau pelatihan model.

| Uji | Aturan lama | Perubahan saat ini |
|---|---:|---:|
| Putaran terakhir, 6 audio | 1.318 edit / 2.501 kata, WER 52,70% | 1.294 edit / 2.501 kata, WER 51,74% |
| Putaran awal sebelum penyempurnaan status audio, 6 audio | 1.254 edit, WER 50,14% | 1.262 edit, WER 50,46% |
| Tiga regresi kalimat mirip berisi perbedaan dosis, negasi dan sisi tubuh | 1 dari 3 perbedaan dipertahankan filter kemiripan sebelumnya | 3 dari 3 perbedaan dipertahankan |

Hasil berubah antarputaran. Pengenalan pada percakapan panjang masih menghasilkan tingkat kesalahan tinggi. Angka ini belum mendukung klaim peningkatan akurasi klinis. Waktu total STT pada putaran terakhir 76,81 detik. Waktu tersebut mencakup antrean lokal sehingga bukan pengukuran latency murni per tahap. [Skor setiap berkas](../eval/reports/2026-11-26-transcript-paired.json)

## Alur konsultasi

Audio sintetis pemeriksaan perut menghasilkan “asites” dan “hasil tes darah”. Keduanya tersimpan di transkrip review. Pada sesi awal, model tidak membuat butir diagnosis tersendiri dari kesimpulan pemeriksaan. Pernyataan eksplisit “Diagnosis saya adalah asites” diuji terpisah pada kanal dokter, pasien dan kanal tak diketahui. Hanya kanal dokter memenuhi syarat jalur ekstraksi deterministik.

Uji browser memakai audio simulasi dokter yang menyatakan transfusi trombosit sudah dilakukan. Jalur lengkap mencakup login, pembuatan sesi, unggah audio, pemrosesan, kode 99.05 yang terisi, sumber CMS, pembukaan editor kode, edit dan persetujuan SOAP, pengiriman internal dan jejak sesi. Satu percobaan awal mengalami kegagalan JSON pada ekstraktor. Setelah penambahan fallback pernyataan eksplisit berbukti dan uji kegagalan model, simulasi sampai selesai. Tidak ada pengiriman ke layanan kesehatan eksternal.

## Kriteria penerimaan

Katalog memuat 10.557 kode diagnosis terminal dan 3.859 tindakan. Tabel referensi menyimpan sumber dan baris untuk tiap kode asli. Uji regresi memeriksa kecocokan angka pada pembacaan ulang, penolakan sumber yang berubah, keputusan review pedoman, status pembatalan, kandidat yang ambigu, konfirmasi dokter dan pemisahan draf dari final.

Belum ada evaluasi independen oleh klinisi mengenai ketepatan entitas, presisi/recall ekstraksi, tingkat kesalahan ICD per kasus, SOAP completeness atau kesalahan klinis kritis. Waktu review dan tingkat koreksi dokter belum terukur. Sampel sintetis belum mencakup variasi aksen, kebisingan, alergi, kegawatdaruratan dan komunikasi pendamping yang representatif untuk penggunaan produksi.
