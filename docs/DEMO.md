# Demo MedVoice lokal

Gunakan lingkungan dan pasien fiktif. Tumpukan demo memakai adapter SIMRS internal untuk antrean, review, audit, dan pengiriman simulasi. Persiapan Docker, direktori model, dan opsi tanpa internet dijelaskan di [panduan deployment](DEPLOY.md).

## Skenario A

1. Masuk sebagai dokter seed dan buka Ahmad Fauzi (fiktif) dari antrean. Catat persetujuan sebelum membuka mikrofon.
2. Mulai merekam percakapan kontrol. Transkrip sementara tampil ketika layanan pratinjau siap. Satu mikrofon memakai label `Suara`. Dua kanal memakai label `Dokter` dan `Pasien`.
3. Pilih **Selesai & Proses**. Periksa status review, buka item klinis, dan klik sumbernya. Periksa `Terlewat` serta saran kode berawalan `FAKE-`. Panel Terlewat hanya muncul bila ada sebutan yang terdeteksi belum tercakup.
4. Buka SOAP dan sunting satu kalimat. Tinjau bagian bertanda `Perlu dicek`, lalu centang pernyataan selesai meninjau. Pilih **Setujui & Kirim ke SIMRS** dan konfirmasi.
5. Pada **Lihat catatan**, buka **Jejak Sesi** dan periksa entri sunting, persetujuan, dan pengiriman.

## Latihan dan rekaman cadangan

```powershell
Set-Location e2e
npm ci
$env:MEDVOICE_DEMO_ORIGIN = 'http://localhost:5189'
$env:MEDVOICE_FAKE_MIC_WAV = '<WAV fiktif skenario A>'
$env:MEDVOICE_RECORD_SECONDS = '66'
$env:MEDVOICE_SAVE_VIDEO = '1'
npm test
```

Contoh di atas memakai port demo native. Demo Compose memakai port 5188. Tes membutuhkan browser Playwright yang telah tersedia atau `MEDVOICE_BROWSER_CHANNEL=msedge` untuk Edge lokal. Video browser tersimpan di `e2e/test-results`. Latihan memerlukan rekaman yang memuat sebutan Terlewat dan sedikitnya satu kode fixture. Jika sesi dari antrean sudah dikirim, tetapkan `MEDVOICE_FIXTURE_NO_RAWAT` ke nomor rawat fiktif A untuk mengulang lewat Sesi Manual. Tiga latihan native lulus dengan WAV fiktif berdurasi 64 detik yang sama. Video latihan pertama tersedia di `.local/demo-backup-native-fiktif.webm` pada mesin demo. Hasil audio fiktif lima menit menunjukkan latensi masih melampaui target 90 detik. [Kartu model](MODEL-CARD.md)

Skenario B menekankan persetujuan wali, satu mikrofon, dan penunjang yang masih direncanakan. Skenario C berisi kontrol saraf fiktif dan memerlukan tinjauan dokter sebelum dipakai. Riwayat lulus dan gagal serta kesiapan video dicatat pada [progres](PROGRESS.md).
