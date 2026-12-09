# Arsitektur lokal

Browser Vue memulai sesi manual dan merekam kanal audio. API Go memeriksa persetujuan dan izin pengguna, menyimpan audio sementara dan mengantrekan pemrosesan. Worker menghubungi FastAPI dengan kredensial antarlayanan. Whisper memproses PCM lokal. Ollama mengekstrak butir dengan kutipan dan indeks segmen. Validator menghasilkan status untuk tiap butir dan penyusun SOAP menghubungkan kalimat ke butir sumber.

PostgreSQL menyimpan sesi, segmen dengan stempel waktu, versi SOAP, saran kode dan audit. SQLite menyimpan katalog terbitan dan staging pedoman secara terpisah. API Go meneruskan permintaan sumber kode yang terautorisasi ke layanan AI. Layanan simulasi menyimpan audio latihan yang disetujui. Opsi hasil formulir persetujuan dokter dikirim melalui adapter SIMRS. Mode lokal memakai adapter demo. [Arsitektur awal](00-PEMAHAMAN.md)
