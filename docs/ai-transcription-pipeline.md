# Pemrosesan audio dan koreksi

FFmpeg menghasilkan WAV 16 kHz mono untuk tiap kanal. Whisper menyimpan potongan teks sebelum normalisasi, teks hasil pemrosesan, waktu dan identitas model. Untuk koreksi kamus yang mengubah teks pada jalur final, sistem membaca ulang potongan maksimum 30 detik dengan beam 3 tanpa hotwords. Hasil pemeriksaan hanya boleh menguatkan kandidat awal. Perbedaan angka, kata, atau kegagalan membaca ulang mempertahankan teks awal.

Normalisasi bilangan lisan yang sudah ada berjalan setelah pemeriksaan istilah. Perbandingan teks tersedia pada tab Transkrip ketika kedua versi berbeda. Migrasi 000010 membiarkan kolom lama kosong untuk rekaman terdahulu. Purge segmen menghapus kedua teks dalam baris yang sama. Pratinjau satu mikrofon, versi koreksi dokter untuk setiap segmen klinis, dan evaluasi aksen masih memiliki batas yang dirinci dalam laporan validasi.

Segmen yang memiliki dua nilai alternatif, misalnya “5 atau 50 mg”, memerlukan konfirmasi walaupun model kedua menghasilkan kata yang sama. Migrasi 000011 menyimpan status pemeriksaan dan pembacaan alternatif pada segmen. Validator menahan butir dari segmen yang belum pasti agar isinya tidak otomatis disalin ke SOAP atau kode.
