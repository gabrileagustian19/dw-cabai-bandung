"""ETL data warehouse harga cabai & cuaca Kota Bandung.

Sumber data (BUKAN OLTP):
  1. PIHPS Nasional (Bank Indonesia)  -> endpoint web/JSON publik, harga harian
  2. Open-Meteo                        -> REST API cuaca harian, tanpa API key
"""
import logging
import os
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("DW_PATH", ROOT / "data" / "dw_cabai_bandung.sqlite"))
SCHEMA_PATH = ROOT / "sql" / "schema.sql"

KOTA, PROVINSI = "Bandung", "Jawa Barat"
LAT, LON = -6.9175, 107.6191
LOOKBACK_DAYS = int(os.getenv("LOOKBACK_DAYS", "14"))
PIHPS_URL = os.getenv(
    "PIHPS_URL",
    "https://www.bi.go.id/hargapangan/WebSite/TabelHarga/GetGridDataDaerah",
)
PIHPS_PARAMS = {
    "price_type_id": "1",
    "comcat_id": os.getenv("PIHPS_COMCAT", ""),
    "province_id": os.getenv("PIHPS_PROVINCE", "13"),
    "regency_id": os.getenv("PIHPS_REGENCY", ""),
    "market_id": "",
    "tipe_laporan": "1",
}
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
HEADERS = {"User-Agent": "Mozilla/5.0 (UTS-DW-Project)", "Accept": "application/json"}

NAMA_BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
              "Agustus", "September", "Oktober", "November", "Desember"]
NAMA_HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]

log = logging.getLogger("etl")


def parse_rupiah(nilai):
    if nilai is None:
        return None
    s = re.sub(r"[^\d.,]", "", str(nilai))
    if not s:
        return None
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        return float(s.replace(".", ""))
    return float(s.replace(".", "").replace(",", "."))


def parse_kunci_tanggal(kunci):
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(str(kunci).strip(), fmt).date()
        except ValueError:
            continue
    return None


def extract_harga(mulai: date, akhir: date):
    params = dict(PIHPS_PARAMS, start_date=mulai.isoformat(), end_date=akhir.isoformat())
    r = requests.get(PIHPS_URL, params=params, headers=HEADERS, timeout=60)
    r.raise_for_status()
    payload = r.json()
    baris = payload.get("data", payload) if isinstance(payload, dict) else payload
    hasil = []
    for row in baris:
        nama = str(row.get("name", "")).strip()
        if not nama.lower().startswith("cabai"):
            continue
        for kunci, nilai in row.items():
            tgl = parse_kunci_tanggal(kunci)
            harga = parse_rupiah(nilai) if tgl else None
            if tgl and harga:
                hasil.append((tgl, nama, harga))
    log.info("PIHPS: %d observasi harga", len(hasil))
    return hasil


def extract_cuaca(hari_ke_belakang: int):
    params = {
        "latitude": LAT, "longitude": LON, "timezone": "Asia/Jakarta",
        "daily": "precipitation_sum,temperature_2m_mean,temperature_2m_max",
        "past_days": min(hari_ke_belakang, 92), "forecast_days": 1,
    }
    r = requests.get(OPEN_METEO_URL, params=params, headers=HEADERS, timeout=60)
    r.raise_for_status()
    d = r.json()["daily"]
    hasil = list(zip(
        (date.fromisoformat(x) for x in d["time"]),
        d["precipitation_sum"], d["temperature_2m_mean"], d["temperature_2m_max"],
    ))
    log.info("Open-Meteo: %d hari cuaca", len(hasil))
    return hasil


def init_db(conn):
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))


def upsert_dim_tanggal(conn, tanggal_list):
    for t in set(tanggal_list):
        iso = t.isocalendar()
        conn.execute(
            "INSERT OR IGNORE INTO dim_tanggal VALUES (?,?,?,?,?,?,?,?,?,?)",
            (int(t.strftime("%Y%m%d")), t.isoformat(), t.year, (t.month - 1) // 3 + 1,
             t.month, NAMA_BULAN[t.month - 1], iso[1], t.isoweekday(),
             NAMA_HARI[t.weekday()], int(t.weekday() >= 5)))


def get_wilayah_key(conn):
    conn.execute("INSERT OR IGNORE INTO dim_wilayah (kota, provinsi, latitude, longitude) "
                 "VALUES (?,?,?,?)", (KOTA, PROVINSI, LAT, LON))
    return conn.execute("SELECT wilayah_key FROM dim_wilayah WHERE kota=? AND provinsi=?",
                        (KOTA, PROVINSI)).fetchone()[0]


def get_komoditas_key(conn, nama):
    conn.execute("INSERT OR IGNORE INTO dim_komoditas (nama, kelompok) VALUES (?, 'Cabai')", (nama,))
    return conn.execute("SELECT komoditas_key FROM dim_komoditas WHERE nama=?", (nama,)).fetchone()[0]


def load(conn, harga, cuaca):
    sekarang = datetime.now(timezone.utc).isoformat(timespec="seconds")
    wk = get_wilayah_key(conn)
    upsert_dim_tanggal(conn, [h[0] for h in harga] + [c[0] for c in cuaca])
    for tgl, nama, rp in harga:
        conn.execute(
            """INSERT INTO fact_harga_harian VALUES (?,?,?,?,?)
               ON CONFLICT(tanggal_key, komoditas_key, wilayah_key)
               DO UPDATE SET harga_rp=excluded.harga_rp, diperbarui_pada=excluded.diperbarui_pada""",
            (int(tgl.strftime("%Y%m%d")), get_komoditas_key(conn, nama), wk, rp, sekarang))
    for tgl, hujan, rata, maks in cuaca:
        conn.execute(
            """INSERT INTO fact_cuaca_harian VALUES (?,?,?,?,?,?)
               ON CONFLICT(tanggal_key, wilayah_key)
               DO UPDATE SET curah_hujan_mm=excluded.curah_hujan_mm, suhu_rata_c=excluded.suhu_rata_c,
                             suhu_maks_c=excluded.suhu_maks_c, diperbarui_pada=excluded.diperbarui_pada""",
            (int(tgl.strftime("%Y%m%d")), wk, hujan, rata, maks, sekarang))
    return len(harga), len(cuaca)


def catat_log(conn, n_h, n_c, status, pesan=None):
    conn.execute("INSERT INTO etl_log (jalan_pada,baris_harga,baris_cuaca,status,pesan) VALUES (?,?,?,?,?)",
                 (datetime.now(timezone.utc).isoformat(timespec="seconds"), n_h, n_c, status, pesan))
    conn.commit()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)
    hari_ini = date.today()
    try:
        harga = extract_harga(hari_ini - timedelta(days=LOOKBACK_DAYS), hari_ini)
        cuaca = extract_cuaca(LOOKBACK_DAYS)
        if not harga:
            raise RuntimeError("Tidak ada data harga dari PIHPS; cek endpoint/parameter.")
        n_h, n_c = load(conn, harga, cuaca)
        catat_log(conn, n_h, n_c, "SUKSES")
        log.info("Selesai: %d harga, %d cuaca", n_h, n_c)
    except Exception as exc:
        catat_log(conn, 0, 0, "GAGAL", str(exc)[:500])
        log.error("ETL gagal: %s", exc)
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
