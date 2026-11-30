-- Data Warehouse: Pemantauan Harga Cabai & Cuaca, Kota Bandung
-- Model: fact constellation (2 tabel fakta, berbagi dimensi tanggal & wilayah)

CREATE TABLE IF NOT EXISTS dim_tanggal (
    tanggal_key   INTEGER PRIMARY KEY,
    tanggal       TEXT NOT NULL,
    tahun         INTEGER NOT NULL,
    kuartal       INTEGER NOT NULL,
    bulan         INTEGER NOT NULL,
    nama_bulan    TEXT NOT NULL,
    minggu_ke     INTEGER NOT NULL,
    hari_ke       INTEGER NOT NULL,
    nama_hari     TEXT NOT NULL,
    akhir_pekan   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_komoditas (
    komoditas_key INTEGER PRIMARY KEY AUTOINCREMENT,
    nama          TEXT NOT NULL UNIQUE,
    kelompok      TEXT NOT NULL,
    satuan        TEXT NOT NULL DEFAULT 'kg'
);

CREATE TABLE IF NOT EXISTS dim_wilayah (
    wilayah_key   INTEGER PRIMARY KEY AUTOINCREMENT,
    kota          TEXT NOT NULL,
    provinsi      TEXT NOT NULL,
    latitude      REAL NOT NULL,
    longitude     REAL NOT NULL,
    UNIQUE (kota, provinsi)
);

CREATE TABLE IF NOT EXISTS fact_harga_harian (
    tanggal_key   INTEGER NOT NULL REFERENCES dim_tanggal(tanggal_key),
    komoditas_key INTEGER NOT NULL REFERENCES dim_komoditas(komoditas_key),
    wilayah_key   INTEGER NOT NULL REFERENCES dim_wilayah(wilayah_key),
    harga_rp      REAL NOT NULL,
    diperbarui_pada TEXT NOT NULL,
    PRIMARY KEY (tanggal_key, komoditas_key, wilayah_key)
);

CREATE TABLE IF NOT EXISTS fact_cuaca_harian (
    tanggal_key     INTEGER NOT NULL REFERENCES dim_tanggal(tanggal_key),
    wilayah_key     INTEGER NOT NULL REFERENCES dim_wilayah(wilayah_key),
    curah_hujan_mm  REAL,
    suhu_rata_c     REAL,
    suhu_maks_c     REAL,
    diperbarui_pada TEXT NOT NULL,
    PRIMARY KEY (tanggal_key, wilayah_key)
);

CREATE TABLE IF NOT EXISTS etl_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    jalan_pada    TEXT NOT NULL,
    baris_harga   INTEGER NOT NULL,
    baris_cuaca   INTEGER NOT NULL,
    status        TEXT NOT NULL,
    pesan         TEXT
);

CREATE VIEW IF NOT EXISTS v_harga_vs_hujan AS
SELECT
    t.tanggal,
    k.nama AS komoditas,
    w.kota,
    h.harga_rp,
    ROUND(AVG(h.harga_rp) OVER (
        PARTITION BY h.komoditas_key, h.wilayah_key
        ORDER BY h.tanggal_key ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 0) AS harga_rata_7hari,
    ROUND((SELECT SUM(c.curah_hujan_mm) FROM fact_cuaca_harian c
           WHERE c.wilayah_key = h.wilayah_key
             AND c.tanggal_key BETWEEN CAST(strftime('%Y%m%d', t.tanggal, '-7 day') AS INTEGER)
                                   AND h.tanggal_key - 1), 1) AS hujan_7hari_sebelumnya_mm
FROM fact_harga_harian h
JOIN dim_tanggal   t ON t.tanggal_key   = h.tanggal_key
JOIN dim_komoditas k ON k.komoditas_key = h.komoditas_key
JOIN dim_wilayah   w ON w.wilayah_key   = h.wilayah_key;
