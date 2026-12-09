# Batas hasil implementasi

| Lingkup | Syarat yang masih terbuka |
|---|---|
| Katalog | Rilis WHO/CMS Inggris terimpor lokal. Kesesuaian selengkapnya terhadap aturan Indonesia, klasifikasi pembiayaan dan hak distribusi perlu diperiksa. KFA dan LOINC pada demo masih fixture. |
| Pedoman | Satu PNPK di staging, nol diagnosis dengan kutipan disahkan penelaah klinis. Pencarian sumber berkode tersedia. RAG lintas pedoman dengan peringkat semantik, penemuan sumber terjadwal, diagnosis banding dan rekomendasi pasien individual belum tervalidasi. |
| Transkripsi | Belum ada WER per aksen, noise, speaker attribution accuracy pada manusia, kalibrasi ambang medis atau uji klinis independen. Deteksi seluruh variasi asites/hasil tes, obat dan angka belum terukur. |
| Workspace | Teks awal dapat dibandingkan pada sesi baru. Regenerasi per bagian SOAP, undo lintas semua jenis perubahan dan pemutaran audio klinis pascapurge belum tersedia. Simulasi latihan mempunyai pemutaran per segmen. |
| Integrasi | Pengiriman sandbox SATUSEHAT, resource lengkap dan tanda tangan elektronik perlu akses institusi dan pengujian. |
| Evaluasi | Target 95%, keberhasilan pemrosesan 99%, dan tingkat kesalahan kritis belum dibuktikan pada sampel representatif. Waktu review dokter, dampak klinis, dan WER percakapan manusia belum diukur. |
| Operasi | Perlu penilaian dampak, penanggung jawab izin perangkat lunak, uji pemulihan dan audit keamanan independen. |

Pemakaian saat ini adalah simulasi lokal dengan data fiktif. [Laporan validasi](clinical-validation-report.md)
