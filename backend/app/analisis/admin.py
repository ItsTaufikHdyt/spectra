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
from .ambil import hash_bangunan, versi_aktif
from .aturan import alasan_ditolak_sebagai_bahaya
from .hitung import VERSI_METODE, Ditolak


def petakan_kelas(conn, lapisan_id: int, kode: dict[str, str], sumber: str, oleh: str) -> None:
    """Simpan arti kode kelas. Semua kode di versi aktif harus berlabel."""
    kolom = conn.execute("SELECT pemetaan_atribut->>'kelas', pemetaan_kelas->'kode' FROM analisis.lapisan WHERE id = %s AND berkelas", (lapisan_id,)).fetchone()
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
    if kolom[1] is not None and kolom[1] != kode:  # label lama tersimpan di hasil
        arsipkan_lapisan(conn, lapisan_id)


def _bebas(conn, ids: list[int]) -> list[int]:
    """Baris proses yang tidak sedang dikunci pekerja perhitungan."""
    return [r[0] for r in conn.execute("SELECT id FROM analisis.proses WHERE id = ANY(%s) FOR UPDATE SKIP LOCKED", (ids,)).fetchall()]


def arsipkan_lapisan(conn, lapisan_id: int) -> None:
    """Pengaturan lapisan berubah: semua proses yang memakainya (dan gabungannya) tidak boleh tampil lagi."""
    pakai = ("SELECT p.id FROM analisis.proses p JOIN analisis.versi_lapisan v ON v.id IN (p.versi_bahaya_id, p.versi_target_id) "
             "WHERE v.lapisan_id = %s")
    conn.execute(f"UPDATE analisis.gabungan SET status = 'diarsipkan' WHERE proses_ids && ARRAY({pakai})", (lapisan_id,))
    # pengaturan berubah: yang pernah ditarik sendiri pun tidak boleh terbit lagi dengan label lama
    conn.execute(f"UPDATE analisis.proses SET ditarik_manual = false WHERE ditarik_manual AND id IN ({pakai})", (lapisan_id,))
    ids = [r[0] for r in conn.execute(f"SELECT id FROM analisis.proses WHERE status <> 'diarsipkan' AND id IN ({pakai})", (lapisan_id,)).fetchall()]
    if not ids:
        return
    # Penarikan berlaku seketika. Hanya baris yang sedang dihitung (belum pernah publik) yang diarsipkan lewat antrean, didahulukan.
    bebas = _bebas(conn, ids)
    conn.execute("UPDATE analisis.proses SET status = 'diarsipkan' WHERE id = ANY(%s)", (bebas,))
    for i in set(ids) - set(bebas):
        antrean.tambah(conn, "admin", {"aksi": "arsipkan_proses", "id": i, "oleh": None})  # belum pernah publik: tidak bisa terbit lagi


def verifikasi_kategori(conn, lapisan_id: int, oleh: str) -> None:
    if not oleh.strip():
        raise ValueError("Nama admin tidak boleh kosong.")
    cur = conn.execute("SELECT * FROM analisis.lapisan WHERE id = %s", (lapisan_id,))
    lapisan = cur.fetchone()
    if lapisan is None:
        raise ValueError(f"Lapisan {lapisan_id} tidak ada.")
    _periksa_lengkap(dict(zip([k.name for k in cur.description], lapisan)))
    baris = conn.execute("UPDATE analisis.lapisan SET status_kategori = 'terverifikasi', diverifikasi_oleh = %s, waktu_verifikasi = now() "
                         "WHERE id = %s RETURNING kategori", (oleh, lapisan_id)).fetchone()
    if baris[0] == "wilayah":
        antrean.tambah(conn, "wilayah", {})


def _nama(oleh: str) -> str:
    if not oleh.strip():
        raise Ditolak("Nama admin tidak boleh kosong.")
    return oleh.strip()


def verifikasi_proses(conn, proses_id: int, oleh: str) -> None:
    """draf -> terverifikasi. Proses terverifikasi lain atas lapisan dan target yang sama diarsipkan; gabungannya diantrekan ulang."""
    p = conn.execute("SELECT p.status, p.jenis_target, p.versi_bahaya_id, p.versi_target_id, p.hash_target, lb.id, lt.id, lb.status_kategori, "
                     "COALESCE(lt.status_kategori, 'terverifikasi'), p.ditarik_manual AND p.waktu_verifikasi IS NOT NULL AND p.versi_metode = %s FROM analisis.proses p "
                     "JOIN analisis.versi_lapisan vb ON vb.id = p.versi_bahaya_id JOIN analisis.lapisan lb ON lb.id = vb.lapisan_id "
                     "LEFT JOIN analisis.versi_lapisan vt ON vt.id = p.versi_target_id LEFT JOIN analisis.lapisan lt ON lt.id = vt.lapisan_id "
                     "WHERE p.id = %s FOR UPDATE OF p, lb", (VERSI_METODE, proses_id)).fetchone()  # lb: verifikasi serentak berurutan
    if p is None:
        raise Ditolak(f"Proses {proses_id} tidak ada.")
    status, jenis_target, vb, vt, hash_target, lapisan_bahaya, lapisan_target = p[:7]
    if status != "draf" and not (status == "diarsipkan" and p[9]):  # ditarik sendiri: boleh diterbitkan lagi bila datanya masih sama
        raise Ditolak(f"Hanya draf, atau hasil yang Anda tarik sendiri, yang dapat diterbitkan (status sekarang: {status}).")
    if p[7:9] != ("terverifikasi", "terverifikasi"):
        raise Ditolak("Kategori lapisan bahaya atau target tidak lagi terverifikasi.")
    aktif_bahaya, aktif_target = versi_aktif(conn, lapisan_bahaya), vt and versi_aktif(conn, lapisan_target)
    if aktif_bahaya is None or (vt and aktif_target is None):
        raise Ditolak("Lapisan bahaya atau target tidak punya versi aktif; ambil ulang sumbernya lalu jalankan ulang prosesnya.")
    if aktif_bahaya[0] != vb or (vt and aktif_target[0] != vt):
        raise Ditolak("Draf usang: sumber sudah punya versi yang lebih baru. Jalankan ulang prosesnya.")
    if jenis_target == "bangunan" and hash_bangunan(conn) != hash_target:
        raise Ditolak("Draf usang: data bangunan sudah berubah. Jalankan ulang prosesnya.")
    conn.execute("UPDATE analisis.proses SET status = 'terverifikasi', ditarik_manual = false, diverifikasi_oleh = %s, waktu_verifikasi = now() WHERE id = %s", (_nama(oleh), proses_id))
    lama = [r[0] for r in conn.execute(
        "UPDATE analisis.proses p SET status = 'diarsipkan', ditarik_manual = false FROM analisis.versi_lapisan vb WHERE vb.id = p.versi_bahaya_id AND vb.lapisan_id = %s "
        "AND p.status = 'terverifikasi' AND p.id <> %s AND p.jenis_target = %s "
        "AND (SELECT v.lapisan_id FROM analisis.versi_lapisan v WHERE v.id = p.versi_target_id) IS NOT DISTINCT FROM %s::int RETURNING p.id",
        (lapisan_bahaya, proses_id, jenis_target, lapisan_target)).fetchall()]
    for jenis, ids, ambang in conn.execute("SELECT jenis, proses_ids, ambang::float8 FROM analisis.gabungan WHERE proses_ids && %s::int[] AND status <> 'diarsipkan'",
                                           (lama,)).fetchall():
        antrean.tambah(conn, "gabungan", {"jenis": jenis, "proses_ids": [proses_id if i in lama else i for i in ids], "ambang": ambang})


def arsipkan_proses(conn, proses_id: int) -> None:
    """Penarikan manual: gabungan yang memakai proses ini ikut diarsipkan."""
    if not conn.execute("UPDATE analisis.proses SET status = 'diarsipkan', ditarik_manual = true WHERE id = %s AND status <> 'diarsipkan'", (proses_id,)).rowcount:
        raise Ditolak(f"Proses {proses_id} tidak ada atau sudah diarsipkan.")
    conn.execute("UPDATE analisis.gabungan SET status = 'diarsipkan' WHERE %s = ANY(proses_ids)", (proses_id,))


def hapus_proses(conn, proses_id: int) -> None:
    """Hapus PERMANEN satu hasil beserta turunannya (gabungan yang memakainya ikut hilang).
    Yang sedang terbit harus ditarik dulu; yang masih antre/dihitung tidak bisa dihapus."""
    baris = conn.execute("SELECT status FROM analisis.proses WHERE id = %s FOR UPDATE", (proses_id,)).fetchone()
    if baris is None:
        raise Ditolak(f"Proses {proses_id} tidak ada.")
    if baris[0] == "terverifikasi":
        raise Ditolak("Hasil sedang terbit: tarik dulu, baru hapus.")
    if baris[0] in ("antre", "berjalan"):
        raise Ditolak("Hasil masih dihitung; tunggu selesai.")
    gabungan_ = "SELECT id FROM analisis.gabungan WHERE %s = ANY(proses_ids)"
    conn.execute(f"DELETE FROM analisis.profil_bangunan WHERE gabungan_id IN ({gabungan_})", (proses_id,))
    conn.execute(f"DELETE FROM analisis.gabungan WHERE id IN ({gabungan_})", (proses_id,))
    for tabel in ("hasil", "hasil_objek", "ringkasan"):
        conn.execute(f"DELETE FROM analisis.{tabel} WHERE proses_id = %s", (proses_id,))
    conn.execute("UPDATE analisis.proses SET menggantikan_proses_id = NULL WHERE menggantikan_proses_id = %s", (proses_id,))
    conn.execute("DELETE FROM analisis.proses WHERE id = %s", (proses_id,))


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


def jalankan_aksi(conn, aksi: str, id_: int, oleh: str | None = None) -> None:
    """Keputusan admin atas proses/gabungan; dipakai langsung oleh API atau oleh antrean saat barisnya sedang terkunci."""
    {"verifikasi_proses": lambda: verifikasi_proses(conn, id_, oleh), "arsipkan_proses": lambda: arsipkan_proses(conn, id_),
     "verifikasi_gabungan": lambda: verifikasi_gabungan(conn, id_, oleh), "arsipkan_gabungan": lambda: arsipkan_gabungan(conn, id_)}[aksi]()


def _periksa_lengkap(lapisan: dict) -> None:
    """Lapisan bahaya hanya boleh diverifikasi bila sudah bisa dipakai."""
    if lapisan["kategori"] != "bahaya":
        return
    if alasan := alasan_ditolak_sebagai_bahaya({**lapisan, "status_kategori": "terverifikasi"}):
        raise ValueError(alasan)
    if not lapisan["skala"]:
        raise ValueError("Lapisan bahaya belum punya skala.")
    if not lapisan["sifat"]:
        raise ValueError("Lapisan bahaya belum punya sifat (kejadian/zona).")
    if lapisan["sifat"] == "kejadian" and not lapisan["periode_label"]:
        raise ValueError("Lapisan kejadian belum punya label periode.")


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
