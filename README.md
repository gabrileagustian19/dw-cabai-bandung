# Data Warehouse Pemantauan Harga Cabai dan Cuaca Kota Bandung
UTS Penambangan dan Pengolahan Data, Semester V, Politeknik Mardira Indonesia

Nama / NIM: Gabrile Agustian Dahmat / 2401010083
Repo GitHub: https://github.com/gabrileagustian19/dw-cabai-bandung

## 1. Industri dan Spesifikasi Proses Bisnis
**Industri:** rantai pasok hortikultura (komoditas cabai) pada pasar tradisional.

**Pelaku:** pedagang grosir/eceran, dinas ketahanan pangan daerah, dan konsumen rumah tangga.

**Proses bisnis:** pemantauan fluktuasi harga harian cabai (rawit merah, rawit hijau, merah keriting, merah besar) dan hubungannya dengan cuaca (curah hujan, suhu). Hujan lebat memengaruhi panen dan distribusi sehingga dapat mendorong kenaikan harga beberapa hari kemudian.

**Pertanyaan bisnis:**
1. Bagaimana tren harga rata-rata 7 hari tiap jenis cabai?
2. Apakah akumulasi hujan 7 hari sebelumnya berkaitan dengan lonjakan harga?
3. Apakah harga cenderung lebih tinggi pada akhir pekan?
4. Jenis cabai mana yang paling volatil per bulan?

**Pembeda spesifik:** **Pembeda spesifik:** Warehouse ini tidak hanya menyimpan harga cabai, tetapi juga menghubungkannya dengan data cuaca dari sumber yang berbeda (API Open-Meteo). Dari dua sumber itu dibuat view analitik yang membandingkan harga rata-rata 7 hari dengan total curah hujan 7 hari sebelumnya, untuk melihat apakah hujan deras berkaitan dengan kenaikan harga cabai. Fokus data hanya pada empat jenis cabai dan diperbarui otomatis setiap pagi lewat GitHub Actions.

## 2. Sumber Data (bukan OLTP)
- PIHPS Nasional, Bank Indonesia: endpoint web/JSON publik, harga harian pasar tradisional.
- Open-Meteo: REST API tanpa API key, curah hujan dan suhu harian dengan koordinat Kota Bandung.

## 3. Model Data
- Dimensi: dim_tanggal, dim_komoditas, dim_wilayah
- fact_harga_harian (grain: satu harga per komoditas per wilayah per hari)
- fact_cuaca_harian (grain: satu catatan cuaca per wilayah per hari)
- Pendukung: etl_log dan view v_harga_vs_hujan
- DDL lengkap di sql/schema.sql. Database: SQLite (data/dw_cabai_bandung.sqlite).

## 4. Alur ETL
1. Extract: ambil harga PIHPS dan cuaca Open-Meteo untuk 14 hari terakhir.
2. Transform: bersihkan format rupiah, parse tanggal, saring komoditas cabai, buat surrogate key tanggal.
3. Load: upsert ke dimensi dan fakta (idempoten).
4. Log: hasil proses dicatat di tabel etl_log.

## 5. Otomatisasi GitHub Actions
Workflow .github/workflows/etl.yml berjalan harian pukul 08:00 WIB dan bisa dijalankan manual. Langkahnya: checkout, setup Python, install dependency, jalankan etl/pipeline.py, commit database terbaru ke repo.

## 6. Hasil Eksekusi
Run pertama (manual) berhasil: 60 observasi harga dan 15 hari data cuaca termuat ke warehouse. File database otomatis ter-commit oleh dw-bot.

## 7. Cara Menjalankan
    pip install -r requirements.txt
    python etl/pipeline.py

Di GitHub: tab Actions, pilih workflow, Run workflow.

## 8. Keterbatasan
- Data harga PIHPS diambil pada tingkat Provinsi Jawa Barat (parameter kota belum diisi), sedangkan data cuaca memakai koordinat Kota Bandung.
- Struktur respons PIHPS dapat berubah, dan data komoditas tertentu kadang kosong pada hari tertentu.
