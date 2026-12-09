# Menjalankan demo lokal

Dari direktori ai-backend di workstation ini, jalankan perintah berikut untuk mengaktifkan backend terbaru, model lokal dan halaman review.

~~~powershell
./scripts/demo-up-native.ps1 -RuntimeRoot D:/MedVoice-Tools -SttModel large-v3-turbo -TrainingPort 5190 -RefreshBackend -RefreshAI -RefreshFrontend
./scripts/roleplay-up.ps1
~~~

UI tersedia di http://localhost:5189/ui/. Gunakan sesi manual Poli Umum dengan percakapan fiktif. Pemeriksaan kesehatan Go berada di http://127.0.0.1:28099/readyz. Layanan Fine-tuning memiliki pemeriksaan di http://localhost:5189/local-training/health. Untuk rollback aplikasi gunakan revisi Go/Vue/Python sebelumnya dengan kolom baru yang nullable tetap tersedia.

## Mereproduksi snapshot referensi

Unduh tiga arsip dari URL SOURCES dalam terminology/importers/catalog2010.py. Simpan pada penyimpanan lokal. Dari ai-backend, siapkan snapshot dengan Python lingkungan proyek.

~~~powershell
python -m terminology.importers.catalog2010 --meta .local/icd102010enMeta.zip --claml .local/icd102010en.xml.zip --cms .local/cmsv28.zip --output .local/terminology-who-cms-2010.sqlite
~~~

Importer menolak nama keluaran yang telah ada. Pada pembaruan, buat snapshot bernama baru, periksa jumlah kode, digest dan versi, kemudian arahkan layanan ke snapshot tersebut. Snapshot demo sebelumnya tetap dapat digunakan dengan mengembalikan pilihan TERMINOLOGY_DATABASE dalam konfigurasi peluncuran. Untuk memasukkan PDF PNPK resmi ke staging gunakan Python dengan pypdf 6.14.2.

~~~powershell
python -m terminology.guidelines --db .local/guidelines.sqlite stage .local/pnpk-dengue-dewasa-2020.pdf
python -m terminology.guidelines --db .local/guidelines.sqlite review --help
~~~

Setiap penelaahan mengikat kode, halaman dan kutipan persis. Identitas penelaah dan keputusan penarikan dicatat. Batasi hak tulis basis pedoman pada pemeriksa yang ditunjuk. Untuk snapshot baru, uji API pencarian, lookup, kesehatan, tampilan sumber dan sesi sintetis. Produksi memerlukan [validasi klinis](clinical-validation-report.md) dan [penilaian regulasi](indonesia-healthcare-compliance-matrix.md).

Pemeriksaan terjadwal menggunakan modul terminology.source_check. Task Scheduler Windows saat ini menjalankannya setiap Senin pukul 09.00. Kolom status membedakan checksum sesuai, konten berubah dan sumber gagal diakses. Perubahan isi tidak mengganti indeks aktif.
