# Pemeriksaan keamanan lokal

Pemeriksaan statis mencakup middleware izin Go, batas HTTP internal AI, penyimpanan transkrip, pemrosesan sumber, role-play dan adapter keluaran. Indeks sumber membaca anggota arsip yang ditentukan setelah verifikasi SHA-256. Query referensi memakai parameter terikat dan sambungan read-only. UI merender kutipan sebagai teks. Staging PNPK tidak disisipkan ke prompt klinis. Akses referensi memerlukan izin baca sesi pada API Go dan autentikasi antarlayanan pada FastAPI. Arsip sumber tidak mengandung data pasien.

Teks awal membawa tingkat sensitivitas yang sama dengan transkrip. Keduanya mengikuti retensi segmen, dan role-play tersimpan terpisah. Review pedoman via CLI memerlukan pengaturan akses sistem operasi dan verifikasi identitas penelaah sebelum penggunaan bersama. Kata sandi demo, HTTP loopback dan direktori lokal hanya sesuai untuk simulasi ini.

Bukti produksi masih diperlukan untuk TLS dan enkripsi media/cadangan, simulasi pemulihan, pemisahan tenant menyeluruh, pengujian hak akses endpoint dan rotasi kredensial, kebijakan incident response, pengelolaan hak pasien dan bukti penghapusan semua salinan. [Inventaris data dan masa simpan](DATA-GOVERNANCE.md)
