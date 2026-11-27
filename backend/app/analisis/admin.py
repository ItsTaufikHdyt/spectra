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
