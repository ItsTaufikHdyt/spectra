"""
Keputusan admin atas lapisan (sementara lewat CLI; API menyusul di Tahap 4). Fungsi tidak melakukan commit.

  cd backend
  .venv/bin/python -m app.analisis.admin kelas <lapisan_id> "<sumber konfirmasi>" "<nama admin>" KODE=label [KODE=label ...]
  .venv/bin/python -m app.analisis.admin verifikasi <lapisan_id> "<nama admin>"       # kategori lapisan
"""

from __future__ import annotations

import json
import sys
from datetime import date

from ..statistik import DP  # noqa: F401 — menambahkan data-pipeline/db ke sys.path
from . import antrean
from .hitung import Ditolak


def petakan_kelas(conn, lapisan_id: int, kode: dict[str, str], sumber: str, oleh: str) -> None:
    """Simpan arti kode kelas. Semua kode di versi aktif harus berlabel."""
    kolom = conn.execute("SELECT pemetaan_atribut->>'kelas' FROM analisis.lapisan WHERE id = %s AND berkelas", (lapisan_id,)).fetchone()
    if not kolom or not kolom[0]:
        raise ValueError(f"Lapisan {lapisan_id} bukan lapisan berkelas dengan kolom kelas.")
    if not (sumber.strip() and oleh.strip() and kode and all(v.strip() for v in kode.values())):
        raise ValueError("Sumber konfirmasi, nama admin, dan label tidak boleh kosong.")
    asing = [r[0] for r in conn.execute(
        "SELECT DISTINCT f.atribut->>%s FROM analisis.fitur f JOIN analisis.versi_lapisan v ON v.id = f.versi_id "
        "WHERE v.lapisan_id = %s AND v.id = (SELECT max(id) FROM analisis.versi_lapisan WHERE lapisan_id = %s AND status = 'aktif')",
        (kolom[0], lapisan_id, lapisan_id)).fetchall() if r[0] not in kode]
    if asing:
        raise ValueError(f"Nilai kelas tanpa label: {sorted(map(str, asing))}.")
    pemetaan = {"kode": kode, "sumber_konfirmasi": sumber, "tanggal": date.today().isoformat(), "oleh": oleh}
    conn.execute("UPDATE analisis.lapisan SET pemetaan_kelas = %s::jsonb WHERE id = %s", (json.dumps(pemetaan, ensure_ascii=False), lapisan_id))


def verifikasi_kategori(conn, lapisan_id: int, oleh: str) -> None:
    if not oleh.strip():
        raise ValueError("Nama admin tidak boleh kosong.")
    baris = conn.execute("UPDATE analisis.lapisan SET status_kategori = 'terverifikasi', diverifikasi_oleh = %s, waktu_verifikasi = now() "
                         "WHERE id = %s RETURNING kategori", (oleh, lapisan_id)).fetchone()
    if baris is None:
        raise ValueError(f"Lapisan {lapisan_id} tidak ada.")
    if baris[0] == "wilayah":
        antrean.tambah(conn, "wilayah", {})


def _nama(oleh: str) -> str:
    if not oleh.strip():
        raise Ditolak("Nama admin tidak boleh kosong.")
    return oleh.strip()


def verifikasi_proses(conn, proses_id: int, oleh: str) -> None:
    """draf -> terverifikasi. Proses yang digantikan diarsipkan dan gabungan yang memakainya diantrekan ulang."""
    p = conn.execute("SELECT p.status, p.menggantikan_proses_id, lb.status_kategori, COALESCE(lt.status_kategori, 'terverifikasi') FROM analisis.proses p "
                     "JOIN analisis.versi_lapisan vb ON vb.id = p.versi_bahaya_id JOIN analisis.lapisan lb ON lb.id = vb.lapisan_id "
                     "LEFT JOIN analisis.versi_lapisan vt ON vt.id = p.versi_target_id LEFT JOIN analisis.lapisan lt ON lt.id = vt.lapisan_id "
                     "WHERE p.id = %s FOR UPDATE OF p", (proses_id,)).fetchone()
    if p is None:
        raise Ditolak(f"Proses {proses_id} tidak ada.")
    if p[0] != "draf":
        raise Ditolak(f"Hanya proses berstatus draf yang dapat diverifikasi (status sekarang: {p[0]}).")
    if p[2:] != ("terverifikasi", "terverifikasi"):
        raise Ditolak("Kategori lapisan bahaya atau target tidak lagi terverifikasi.")
    conn.execute("UPDATE analisis.proses SET status = 'terverifikasi', diverifikasi_oleh = %s, waktu_verifikasi = now() WHERE id = %s", (_nama(oleh), proses_id))
    lama = p[1]
    if lama and conn.execute("UPDATE analisis.proses SET status = 'diarsipkan' WHERE id = %s AND status = 'terverifikasi'", (lama,)).rowcount:
        for jenis, ids, ambang in conn.execute("SELECT jenis, proses_ids, ambang::float8 FROM analisis.gabungan WHERE %s = ANY(proses_ids) AND status <> 'diarsipkan'",
                                               (lama,)).fetchall():
            antrean.tambah(conn, "gabungan", {"jenis": jenis, "proses_ids": [proses_id if i == lama else i for i in ids], "ambang": ambang})


def arsipkan_proses(conn, proses_id: int) -> None:
    """Penarikan manual: gabungan yang memakai proses ini ikut diarsipkan."""
    if not conn.execute("UPDATE analisis.proses SET status = 'diarsipkan' WHERE id = %s AND status <> 'diarsipkan'", (proses_id,)).rowcount:
        raise Ditolak(f"Proses {proses_id} tidak ada atau sudah diarsipkan.")
    conn.execute("UPDATE analisis.gabungan SET status = 'diarsipkan' WHERE %s = ANY(proses_ids)", (proses_id,))


def verifikasi_gabungan(conn, gabungan_id: int, oleh: str) -> None:
    g = conn.execute("SELECT status, jenis, ambang, proses_ids FROM analisis.gabungan WHERE id = %s FOR UPDATE", (gabungan_id,)).fetchone()
    if g is None or g[0] != "draf":
        raise Ditolak("Hanya gabungan berstatus draf yang dapat diverifikasi.")
    if conn.execute("SELECT 1 FROM analisis.proses WHERE id = ANY(%s) AND status <> 'terverifikasi'", (g[3],)).fetchone():
        raise Ditolak("Semua proses dalam gabungan harus masih terverifikasi.")
    conn.execute("UPDATE analisis.gabungan SET status = 'terverifikasi', diverifikasi_oleh = %s, waktu_verifikasi = now() WHERE id = %s", (_nama(oleh), gabungan_id))
    # gabungan lama atas lapisan bahaya yang sama digantikan
    lapisan = ("(SELECT array_agg(DISTINCT v.lapisan_id ORDER BY v.lapisan_id) FROM analisis.proses p "
               "JOIN analisis.versi_lapisan v ON v.id = p.versi_bahaya_id WHERE p.id = ANY({}))")
    conn.execute("UPDATE analisis.gabungan g SET status = 'diarsipkan' WHERE g.status = 'terverifikasi' AND g.id <> %s AND g.jenis = %s AND g.ambang = %s "
                 f"AND {lapisan.format('g.proses_ids')} = {lapisan.format('%s::int[]')}", (gabungan_id, g[1], g[2], g[3]))


def arsipkan_gabungan(conn, gabungan_id: int) -> None:
    if not conn.execute("UPDATE analisis.gabungan SET status = 'diarsipkan' WHERE id = %s AND status <> 'diarsipkan'", (gabungan_id,)).rowcount:
        raise Ditolak(f"Gabungan {gabungan_id} tidak ada atau sudah diarsipkan.")


def main(argv: list[str]) -> int:
    from koneksi import buka_koneksi

    if len(argv) >= 5 and argv[0] == "kelas" and all("=" in x for x in argv[4:]):
        aksi = lambda c: petakan_kelas(c, int(argv[1]), dict(x.split("=", 1) for x in argv[4:]), argv[2], argv[3])  # noqa: E731
    elif len(argv) == 3 and argv[0] == "verifikasi":
        aksi = lambda c: verifikasi_kategori(c, int(argv[1]), argv[2])  # noqa: E731
    else:
        print(__doc__)
        return 2
    with buka_koneksi() as conn:
        aksi(conn)
        print(conn.execute("SELECT id, judul, kategori, status_kategori, diverifikasi_oleh, pemetaan_kelas FROM analisis.lapisan WHERE id = %s", (int(argv[1]),)).fetchone())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
