"""
Antrean tugas berat di analisis.antrean: satu per satu, satu pekerja (dijaga advisory lock), tahan restart.

  cd backend
  .venv/bin/python -m app.analisis.antrean semua        # antrekan sinkron + cek semua lapisan, lalu proses
  .venv/bin/python -m app.analisis.antrean inventaris   # antrekan Karhutla + Longsor untuk 02.00 WITA
  .venv/bin/python -m app.analisis.antrean jalan        # proses yang sudah jatuh tempo, lalu keluar
  .venv/bin/python -m app.analisis.antrean terima|tolak <versi_id> <nama admin>   # versi yang ditahan
  .venv/bin/python -m app.analisis.antrean kosong <lapisan_id>                    # terima lapisan yang memang dikosongkan

Backend menjalankan pekerja yang sama di thread latar. Tugas tanpa penanganan dibiarkan antre.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import sys
import threading
from datetime import datetime, timedelta, timezone

import psycopg

from ..statistik import DP  # menambahkan data-pipeline/db ke sys.path

log = logging.getLogger("analisis")
WITA = timezone(timedelta(hours=8))
KUNCI = 7_241_008  # nomor advisory lock pekerja
JEDA_KOSONG_S = 10
MAKS_PERCOBAAN = 3
_aktif: tuple | None = None  # (koneksi, id tugas) yang sedang dikerjakan pekerja
_dilepas: int | None = None
_gembok = threading.Lock()  # klaim tugas dan penghentian tidak boleh berselang-seling
JEDA_ULANG_S = 60  # percobaan ke-n gagal sementara -> tunggu 60 x 5^(n-1) detik


def sementara(err: Exception) -> bool:
    """Galat yang layak dicoba lagi: jaringan/timeout/5xx/429, koneksi atau konflik database."""
    from sources.remote_http import FetchError, ResponseTooLarge

    if isinstance(err, FetchError):
        return not isinstance(err, ResponseTooLarge) and (err.status is None or err.status == 429 or err.status >= 500)
    return isinstance(err, (TimeoutError, ConnectionError, psycopg.OperationalError))


def _gagal(conn, tid: int, alasan: str) -> None:
    jenis, p = conn.execute("UPDATE analisis.antrean SET status = 'gagal', selesai = clock_timestamp(), galat = %s WHERE id = %s RETURNING jenis_tugas, parameter",
                            (alasan[:2000], tid)).fetchone()
    if jenis == "hitung":
        conn.execute("UPDATE analisis.proses SET status = 'gagal', peringatan = peringatan || %s::jsonb WHERE id = %s AND status = 'antre'",
                     (json.dumps([f"Gagal: {alasan}"[:2000]]), p["proses_id"]))


def pukul_dua_wita(kini: datetime | None = None) -> datetime:
    kini = (kini or datetime.now(timezone.utc)).astimezone(WITA)
    t = kini.replace(hour=2, minute=0, second=0, microsecond=0)
    return t if t > kini else t + timedelta(days=1)


def tambah(conn, jenis: str, parameter: dict, *, setelah: datetime | None = None) -> int:
    """Tambah tugas, kecuali tugas yang sama persis masih antre. Kembalikan ID tugasnya."""
    p = json.dumps(parameter)
    sama = "SELECT id FROM analisis.antrean WHERE status = 'antre' AND jenis_tugas = %s AND parameter = %s::jsonb"
    baris = conn.execute(f"INSERT INTO analisis.antrean (jenis_tugas, parameter, jalankan_setelah) SELECT %s, %s::jsonb, %s WHERE NOT EXISTS ({sama}) RETURNING id",
                         (jenis, p, setelah, jenis, p)).fetchone()
    return (baris or conn.execute(sama, (jenis, p)).fetchone())[0]


def pulihkan(conn) -> None:
    """Dipanggil pemegang kunci saat mulai: 'berjalan' berarti terputus. Terputus MAKS_PERCOBAAN kali -> gagal."""
    for (tid,) in conn.execute("SELECT id FROM analisis.antrean WHERE status = 'berjalan' AND percobaan >= %s", (MAKS_PERCOBAAN,)).fetchall():
        _gagal(conn, tid, f"Proses terhenti saat mengerjakan tugas ini {MAKS_PERCOBAAN} kali.")
    conn.execute("UPDATE analisis.antrean SET status = 'antre', mulai = NULL WHERE status = 'berjalan'")


def lepaskan(conn, tid: int) -> None:
    """Penghentian normal: tugas kembali antre dan percobaannya tidak dihitung (crash dihitung oleh pulihkan)."""
    conn.execute("UPDATE analisis.antrean SET status = 'antre', mulai = NULL, percobaan = percobaan - 1 WHERE id = %s AND status = 'berjalan'", (tid,))


def hentikan(stop: threading.Event) -> None:
    """Dipanggil saat backend dimatikan (SIGTERM/SIGINT -> lifespan)."""
    global _dilepas
    with _gembok:  # menunggu klaim yang sedang berlangsung, agar tugasnya terlihat di _aktif
        stop.set()
        aktif = _aktif
        if aktif is None:
            return
        conn, tid = aktif
        _dilepas = tid
    from koneksi import buka_koneksi

    try:
        with buka_koneksi() as lain:
            lepaskan(lain, tid)
        conn.cancel()  # query berjalan dibatalkan agar advisory lock cepat lepas
    except psycopg.Error as err:
        log.warning("tugas %s tidak dapat dikembalikan: %s", tid, type(err).__name__)


def _berhenti_cli(*_):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)  # SIGTERM kedua tidak memotong pengembalian tugas
    raise KeyboardInterrupt


def _cek_semua(conn, p):
    for (lid,) in conn.execute("SELECT id FROM analisis.lapisan WHERE status_wfs = 'terbit' AND tersedia_di_katalog ORDER BY id").fetchall():
        # Karhutla dan Longsor sangat berat di geoportal: hanya di luar jam kerja.
        berat = conn.execute("SELECT subkategori IN ('karhutla', 'longsor') FROM analisis.lapisan WHERE id = %s", (lid,)).fetchone()[0]
        tambah(conn, "cek", {"lapisan_id": lid}, setelah=pukul_dua_wita() if berat else None)


def penanganan() -> dict:
    from . import admin, ambil, gabungan, hitung, kaitan, katalog

    return {
        "sinkron": lambda c, p: katalog.sinkron(c),
        "cek_semua": _cek_semua,
        "cek": lambda c, p: ambil.cek(c, p["lapisan_id"], paksa=p.get("paksa", False), terima_kosong=p.get("kosong", False)),
        "wilayah": lambda c, p: kaitan.susun_wilayah(c),
        "kaitan": lambda c, p: kaitan.kaitkan_fasilitas(c, p["versi_id"]),
        "hitung": lambda c, p: hitung.tugas(c, p["proses_id"]),
        "gabungan": lambda c, p: gabungan.buat(c, p["jenis"], p["proses_ids"], p["ambang"]),
        "admin": lambda c, p: admin.jalankan_aksi(c, p["aksi"], p["id"], p.get("oleh")),
    }


def satu(conn, tugas: dict, *, simpan: bool = True, stop: threading.Event | None = None) -> bool:
    """Kerjakan satu tugas jatuh tempo. False bila tidak ada. simpan=False (tes): tanpa commit."""
    global _aktif
    commit = conn.commit if simpan else lambda: None
    with _gembok:
        if stop is not None and stop.is_set():
            return False
        baris = conn.execute(
        "UPDATE analisis.antrean SET status = 'berjalan', mulai = now(), galat = NULL, percobaan = percobaan + 1 WHERE id = ("
        "SELECT id FROM analisis.antrean WHERE status = 'antre' AND jenis_tugas = ANY(%s) AND (jalankan_setelah IS NULL OR jalankan_setelah <= now()) "
        "ORDER BY (jenis_tugas = 'admin') DESC, id LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING id, jenis_tugas, parameter, percobaan", (list(tugas),)).fetchone()
        commit()
        if baris is None:
            return False
        tid, jenis, parameter, percobaan = baris
        _aktif = (conn, tid) if simpan else None
    try:
        with conn.transaction():  # hasil tugas dan status 'selesai' tersimpan bersama, atau tidak sama sekali
            tugas[jenis](conn, parameter)
            conn.execute("UPDATE analisis.antrean SET status = 'selesai', selesai = clock_timestamp() WHERE id = %s", (tid,))
    except KeyboardInterrupt:  # SIGINT/SIGTERM pada CLI
        lepaskan(conn, tid)
        commit()
        raise
    except Exception as err:  # noqa: BLE001 — dicatat di antrean; pekerja tetap jalan
        if tid == _dilepas:
            return False
        log.warning("tugas %s (%s) gagal: %s", tid, jenis, err)
        if sementara(err) and percobaan < MAKS_PERCOBAAN:
            conn.execute("UPDATE analisis.antrean SET status = 'antre', mulai = NULL, galat = %s, jalankan_setelah = now() + make_interval(secs => %s) WHERE id = %s",
                         (str(err)[:2000], JEDA_ULANG_S * 5 ** (percobaan - 1), tid))
        else:
            _gagal(conn, tid, str(err) or type(err).__name__)
    finally:
        _aktif = None
    commit()
    return True


def _jalankan(stop: threading.Event, *, sampai_kosong: bool) -> None:
    from koneksi import buka_koneksi

    with buka_koneksi() as conn:
        if not conn.execute("SELECT pg_try_advisory_lock(%s)", (KUNCI,)).fetchone()[0]:
            log.info("pekerja antrean lain sedang aktif")
            return
        pulihkan(conn)
        conn.commit()
        tugas = penanganan()
        while not stop.is_set():
            if os.environ.get("ANALISIS_CEK_OTOMATIS", "false").lower() == "true":
                tambah(conn, "sinkron", {"otomatis": True}, setelah=pukul_dua_wita())
                tambah(conn, "cek_semua", {"otomatis": True}, setelah=pukul_dua_wita())
                conn.commit()
            if not satu(conn, tugas, stop=stop):
                if sampai_kosong:
                    return
                stop.wait(JEDA_KOSONG_S)


def mulai_pekerja() -> threading.Event:
    """Thread latar untuk backend; kembalikan event untuk menghentikannya. DB mati -> coba lagi, backend tetap hidup."""
    stop = threading.Event()

    def putar():
        while not stop.is_set():
            try:
                _jalankan(stop, sampai_kosong=False)
            except Exception as err:  # noqa: BLE001
                log.warning("pekerja antrean: %s", type(err).__name__)
            stop.wait(60)

    threading.Thread(target=putar, daemon=True, name="antrean-analisis").start()
    return stop


def main(argv: list[str]) -> int:
    from koneksi import buka_koneksi

    perintah = argv[0] if argv else "jalan"
    if perintah in ("terima", "tolak") and len(argv) == 3:
        from .ambil import putuskan_versi

        with buka_koneksi() as conn:
            putuskan_versi(conn, int(argv[1]), perintah == "terima", argv[2])
        return 0
    if perintah == "kosong" and len(argv) == 2:
        with buka_koneksi() as conn:
            tambah(conn, "cek", {"lapisan_id": int(argv[1]), "kosong": True})
        perintah = "jalan"
    if perintah not in ("semua", "inventaris", "jalan"):
        print(__doc__)
        return 2
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    signal.signal(signal.SIGTERM, _berhenti_cli)
    if perintah != "jalan":
        with buka_koneksi() as conn:
            if perintah == "semua":
                tambah(conn, "sinkron", {})
                tambah(conn, "cek_semua", {})
            else:
                for (lid,) in conn.execute("SELECT id FROM analisis.lapisan WHERE subkategori IN ('karhutla', 'longsor') ORDER BY id").fetchall():
                    tambah(conn, "cek", {"lapisan_id": lid, "paksa": True}, setelah=pukul_dua_wita())
    if perintah != "inventaris":
        _jalankan(threading.Event(), sampai_kosong=True)
    with buka_koneksi() as conn:
        for r in conn.execute("SELECT status, jenis_tugas, count(*), min(jalankan_setelah) FROM analisis.antrean GROUP BY 1, 2 ORDER BY 1, 2").fetchall():
            print(*r)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
