# Eksperimen fine-tuning transkripsi MedVoice

Eksperimen melatih adapter LoRA pada proyeksi query dan value di decoder Whisper Small multibahasa. Bobot dasar dibekukan. Skrip memakai pembagian kasus 18 train, 6 validation, dan 6 test dari manifest Dataset-MedVoice-30. Seluruh audio adalah eSpeak sintetis dengan transkrip berstatus `pending_human_review`.

## Fine-tuning di MedVoice

Untuk menyalakan MedVoice lokal dengan menu Fine-tuning, jalankan dari `ai-backend`.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/roleplay-up.ps1
```

Masuk ke [Fine-tuning di MedVoice](http://localhost:5189/ui/#/fine-tuning) sebagai dokter demo `budi@rs-saya.example`. Pilih skenario, konfirmasi persetujuan pemeran dan penggunaan kasus fiktif, lalu rekam dari mikrofon atau unggah audio. MedVoice menerima rekaman sampai 5 menit dan 32 MB. Pilih **Buat draf transkrip** untuk memakai Whisper demo yang berjalan di komputer ini.

Putar setiap segmen dan cocokkan teks dengan ucapan. Koreksi teks dan waktu segmen, termasuk angka, satuan, obat, dan negasi. Segmen harus berurutan, bebas tumpang tindih, dan maksimal 29,5 detik. Pilih **Setujui untuk data latih** setelah semua segmen ditinjau.

**Jalankan fine-tuning** membuat run baru dengan data latih sintetis dan semua rekaman simulasi yang disetujui saat tombol dipilih. Run dimulai dari Whisper Small dasar dan menyimpan adapter baru. Pengukuran validation dan test tetap memakai kasus sintetis yang sama. Rekaman yang baru disetujui ketika run sedang berjalan dapat masuk ke run berikutnya. Hasil evaluasi hanya mencakup transkripsi. Konfigurasi model aplikasi demo bersifat terpisah.

Rekaman dan transkrip tersimpan di `.local/roleplay/recordings/`. Manifest, log, bobot, dan laporan setiap run ada di `.local/roleplay/runs/<id>/`. Halaman dan API pelatihan memakai login dokter demo. Gunakan kasus dan identitas rekaan serta pemeran yang menyetujui penggunaan rekamannya untuk pelatihan.

## Menyiapkan lingkungan pelatihan

Siapkan Python 3.11, FFmpeg, dan GPU NVIDIA. Jalankan dari direktori `ai-backend`. Lingkungan pelatihan disimpan terpisah dari lingkungan layanan.

```powershell
$trainingRoot = 'D:/MedVoice-Tools'
$trainingEnv = "$trainingRoot/stt-training-venv"
$trainingPython = "$trainingEnv/Scripts/python.exe"
$env:UV_CACHE_DIR = "$trainingRoot/uv-cache"
uv venv --python 3.11 $trainingEnv
uv pip install --python $trainingPython --index https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match 'torch==2.8.0+cu128' 'transformers==4.57.6' 'peft==0.17.1' 'rapidfuzz==3.14.3' 'httpx==0.28.1' 'pydantic-settings>=2.8,<3'
```

Siapkan snapshot lokal [OpenAI Whisper Small](https://huggingface.co/openai/whisper-small/tree/973afd24965f72e36ca33b3055d56a652f456b4d).

```powershell
$modelPath = "$trainingRoot/stt-training-model/whisper-small"
New-Item -ItemType Directory -Force -Path $modelPath | Out-Null
$modelUrl = 'https://huggingface.co/openai/whisper-small/resolve/973afd24965f72e36ca33b3055d56a652f456b4d'
$modelFiles = 'config.json','generation_config.json','preprocessor_config.json','tokenizer.json','tokenizer_config.json','special_tokens_map.json','vocab.json','merges.txt','added_tokens.json','normalizer.json','model.safetensors'
foreach ($modelFile in $modelFiles) {
    curl.exe -fLsS --retry 2 --output "$modelPath/$modelFile" "$modelUrl/$modelFile"
    if ($LASTEXITCODE -ne 0) { throw "Gagal mengambil $modelFile" }
}
$expected = '1d7734884874f1a1513ed9aa760a4f8e97aaa02fd6d93a3a85d27b2ae9ca596b'
if ((Get-FileHash "$modelPath/model.safetensors").Hash -ine $expected) {
    throw 'Checksum model tidak cocok'
}
```

```powershell
& $trainingPython -u -m training.train_whisper `
    --dataset ../Dataset-MedVoice-30 `
    --model $modelPath `
    --output .local/stt-training/whisper-small-lora-v1
```

Untuk GPU dengan ruang memori lebih kecil, turunkan `--batch-size` dan `--eval-batch-size`. Setiap eksekusi memerlukan direktori keluaran baru.

## Membaca hasil

`adapter/` berisi bobot LoRA dan konfigurasinya. `report.json` mencatat loss, word error rate (WER) mentah dan ternormalisasi, character error rate (CER), hitungan token angka, obat, negasi, dan satuan, serta checksum audio, transkrip dan bobot dasar. Pengukuran memakai model dasar dan adapter yang dimuat kembali dari disk, dengan konfigurasi decoding yang sama.

Setiap split validasi dan uji memuat 48 dari 96 giliran yang identik dengan data latih setelah tanda baca dan kapitalisasi diabaikan. Laporan juga menghitung WER ternormalisasi pada klip yang semua gilirannya berbeda dari data latih. Seluruh split tetap memakai dua suara eSpeak yang sama.

FFmpeg menjadikan audio mono 16 kHz. Klip menggabungkan giliran yang berurutan hingga sekitar 30 detik. Untuk giliran yang melampaui batas itu, tempo dipercepat sedikit agar referensi tetap mencakup seluruh ucapan. Metrik token menghitung kemunculan kata per klip. Pengukuran SOAP, validasi klinis, dan pengujian inferensi rekaman utuh berada di luar lingkup eksperimen ini. Layanan MedVoice memakai konfigurasi sebelumnya.
