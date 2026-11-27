"""
Ambil isi lapisan (WFS GetFeature, baca saja), bersihkan, dan simpan sebagai VERSI baru. Versi lama tidak pernah diubah.

Fungsi di sini tidak melakukan commit; transaksi milik pemanggil (antrean).
"""

from __future__ import annotations

import hashlib
import json
from datetime import date

from .. import geoportal
from . import antrean
from .katalog import WFS_URL, ambil_skema

from sources.base import guess_name_field  # noqa: E402 — sys.path disiapkan oleh geoportal
from sources.wfs import Wfs  # noqa: E402

HALAMAN, JEDA_S, TIMEOUT_S = 500, 1.0, 120
DIMENSI = {"titik": 1, "garis": 2, "poligon": 3}  # argumen ST_CollectionExtract


def unduh_wfs(type_name: str) -> list[dict]:
    cfg = {"id": type_name, "layer": None, "url": WFS_URL, "typename": type_name, "srs": "EPSG:4326", "page_size": HALAMAN, "jeda_s": JEDA_S,
           "sort_by": "fid" if any(a.get("name") == "fid" for a in ambil_skema(type_name)) else None}
    adapter = Wfs(cfg, raw_root=None, http_opts={**geoportal.HTTP, "timeout": TIMEOUT_S}, kelurahan_map={})
    halaman = adapter.fetch()
    return verifikasi_unduhan(type_name, [f for h in halaman for f in h["features"]], halaman[-1].get("numberMatched"), halaman=HALAMAN)


class UnduhanTidakSah(ValueError):
    """Hasil paging tidak dapat dipercaya: tidak dibuat versi."""


def verifikasi_unduhan(type_name: str, fitur: list[dict], matched, *, halaman: int) -> list[dict]:
    """Jumlah = numberMatched dan id_asli unik; tanpa kunci hanya boleh bila muat satu halaman."""
    if matched != len(fitur):
        raise UnduhanTidakSah(f"{type_name}: menerima {len(fitur)} fitur, numberMatched={matched}")
    kunci = [k for k in map(id_asli, fitur) if k is not None]
    if len(set(kunci)) != len(kunci):
        raise UnduhanTidakSah(f"{type_name}: id_asli ganda ({len(kunci) - len(set(kunci))}); urutan halaman tidak stabil atau kunci tidak unik")
    if len(fitur) > halaman and len(kunci) != len(fitur):
        raise UnduhanTidakSah(f"{type_name}: lebih dari satu halaman tetapi tidak semua fitur punya kunci")
    return fitur


def _teks(x) -> str:
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def hash_fitur(fitur: list[dict]) -> str:
    """sha256 geometri + atribut, tanpa urutan dan tanpa id fitur GeoServer (bisa acak per permintaan)."""
    return hashlib.sha256("\n".join(sorted(_teks([f.get("geometry"), f.get("properties")]) for f in fitur)).encode()).hexdigest()


def id_asli(fitur: dict) -> str | None:
    v = (fitur.get("properties") or {}).get("fid")
    if v is None and "fid--" not in str(fitur.get("id") or "fid--"):
        v = fitur["id"]
    return None if v is None else str(v)


def _tanggal(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None  # teks bebas tidak diurai; aslinya tetap ada di atribut


class VersiKosong(ValueError):
    """Sumber mendadak kosong padahal versi aktif berisi."""


def versi_aktif(conn, lapisan_id: int):
    """(id, hash, jumlah_fitur) versi aktif terbaru, atau None. Satu-satunya versi yang boleh dipakai proses."""
    return conn.execute("SELECT id, hash, jumlah_fitur FROM analisis.versi_lapisan WHERE lapisan_id = %s AND status = 'aktif' ORDER BY id DESC LIMIT 1",
                        (lapisan_id,)).fetchone()


def _terakhir(conn, lapisan_id: int):
    """Versi terbaru yang belum usang (isi versi usang boleh ditawarkan lagi)."""
    return conn.execute("SELECT id, hash, tanggal_rekaman_csw, waktu_cek < now() - interval '7 days' FROM analisis.versi_lapisan "
                        "WHERE lapisan_id = %s AND status <> 'usang' ORDER BY id DESC LIMIT 1", (lapisan_id,)).fetchone()


def _usangkan(conn, lapisan_id: int, kecuali: int = 0) -> None:
    """Pengambilan yang lebih baru berhasil: versi ditahan sebelumnya tidak boleh lagi diterima."""
    conn.execute("UPDATE analisis.versi_lapisan SET status = 'usang' WHERE lapisan_id = %s AND status = 'ditahan' AND id <> %s", (lapisan_id, kecuali))


def cek(conn, lapisan_id: int, *, unduh=unduh_wfs, paksa: bool = False, terima_kosong: bool = False) -> dict:
    """Unduh hanya bila tanggal rekaman CSW berubah (tanpa tanggal: seminggu sekali); versi baru hanya bila hash beda."""
    type_name, status, tanggal, ada = conn.execute(
        "SELECT type_name, status_wfs, tanggal_rekaman_csw, tersedia_di_katalog FROM analisis.lapisan WHERE id = %s", (lapisan_id,)).fetchone()
    if status != "terbit" or not ada:
        return {"status": "tidak_tersedia"}
    lama = _terakhir(conn, lapisan_id)
    if lama and not (paksa or terima_kosong) and (tanggal == lama[2] if tanggal else not lama[3]):
        return {"status": "tanpa_perubahan"}
    try:
        versi = simpan_versi(conn, lapisan_id, unduh(type_name), terima_kosong=terima_kosong)
    except (VersiKosong, UnduhanTidakSah) as err:  # dilempar sebelum ada tulisan apa pun
        conn.execute("INSERT INTO analisis.upaya_gagal (lapisan_id, alasan) VALUES (%s, %s)", (lapisan_id, str(err)))
        return {"status": "gagal_kosong" if isinstance(err, VersiKosong) else "gagal_verifikasi"}
    if not versi:
        return {"status": "isi_sama"}
    ditahan = conn.execute("SELECT status = 'ditahan' FROM analisis.versi_lapisan WHERE id = %s", (versi,)).fetchone()[0]
    return {"status": "versi_ditahan" if ditahan else "versi_baru", "versi_id": versi}


def simpan_versi(conn, lapisan_id: int, fitur: list[dict], *, terima_kosong: bool = False) -> int | None:
    """Bersihkan dan simpan sebagai versi baru; None bila isinya sama dengan versi terakhir (atau versi aktif).
    Jumlah fitur turun >50% -> versi 'ditahan' sampai diputuskan admin (putuskan_versi)."""
    jenis, peta, tanggal = conn.execute(
        "SELECT jenis_geometri, pemetaan_atribut, tanggal_rekaman_csw FROM analisis.lapisan WHERE id = %s", (lapisan_id,)).fetchone()
    if jenis not in DIMENSI:
        raise ValueError(f"Lapisan {lapisan_id}: jenis geometri belum diketahui")
    lama, aktif, h = _terakhir(conn, lapisan_id), versi_aktif(conn, lapisan_id), hash_fitur(fitur)
    if lama and h in (lama[1], aktif and aktif[1]):
        if aktif and h == aktif[1]:  # sumber pulih ke isi aktif
            _usangkan(conn, lapisan_id)
            lama = _terakhir(conn, lapisan_id)
        conn.execute("UPDATE analisis.versi_lapisan SET tanggal_rekaman_csw = %s, waktu_cek = now() WHERE id = %s", (tanggal, lama[0]))
        return None
    if not fitur and aktif and aktif[2] and not terima_kosong:  # lebih mungkin gangguan server
        raise VersiKosong(f"Geoportal mengembalikan 0 fitur; versi {aktif[0]} ({aktif[2]} fitur) dipertahankan")
    versi = conn.execute("INSERT INTO analisis.versi_lapisan (lapisan_id, hash, jumlah_fitur, tanggal_rekaman_csw) VALUES (%s, %s, 0, %s) RETURNING id",
                         (lapisan_id, h, tanggal)).fetchone()[0]
    kolom_nama = peta.get("nama") or guess_name_field(sorted({k for f in fitur for k in f.get("properties") or {}}))
    masuk = diperbaiki = gagal = 0
    for f in fitur:
        p = f.get("properties") or {}
        if not f.get("geometry"):
            gagal += 1
            continue
        g = json.dumps(f["geometry"])
        x0, y0, x1, y1 = conn.execute("SELECT ST_XMin(g), ST_YMin(g), ST_XMax(g), ST_YMax(g) FROM (SELECT ST_GeomFromGeoJSON(%s) g) s", (g,)).fetchone()
        if x0 is None:
            gagal += 1
            continue
        if not (90 < x0 and x1 <= 180 and -15 <= y0 and y1 <= 15):  # Indonesia, urutan lon/lat
            raise ValueError(f"Lapisan {lapisan_id}: koordinat bukan lon/lat Indonesia (bbox {x0}, {y0}, {x1}, {y1})")
        nilai = lambda k: None if not k or p.get(k) in (None, "") else str(p[k])  # noqa: E731
        baris = conn.execute(
            "WITH a AS (SELECT ST_Transform(ST_SetSRID(ST_Force2D(ST_GeomFromGeoJSON(%s)), 4326), 32650) g), "
            "b AS (SELECT ST_IsValid(g) sah, ST_Multi(ST_CollectionExtract(CASE WHEN ST_IsValid(g) THEN g ELSE ST_MakeValid(g) END, %s)) g FROM a) "
            "INSERT INTO analisis.fitur (versi_id, id_asli, geom, nama, kelas, tanggal, atribut, valid_asli) "
            "SELECT %s, %s, g, %s, %s, %s, %s::jsonb, sah FROM b WHERE NOT ST_IsEmpty(g) RETURNING valid_asli",
            (g, DIMENSI[jenis], versi, id_asli(f), nilai(kolom_nama), nilai(peta.get("kelas")), _tanggal(p.get(peta.get("tanggal"))), json.dumps(p))).fetchone()
        if baris is None:
            gagal += 1
        else:
            masuk += 1
            diperbaiki += not baris[0]
    conn.execute("INSERT INTO analisis.fitur_potong (fitur_id, versi_id, geom) SELECT id, versi_id, geom FROM analisis.fitur WHERE versi_id = %s AND ST_Dimension(geom) = 0 "
                 "UNION ALL SELECT id, versi_id, ST_Subdivide(geom, 256) FROM analisis.fitur WHERE versi_id = %s AND ST_Dimension(geom) > 0", (versi, versi))
    ditahan = bool(aktif) and masuk < aktif[2] / 2 and not (terima_kosong and not fitur)
    conn.execute("UPDATE analisis.versi_lapisan SET jumlah_fitur = %s, jumlah_diperbaiki = %s, jumlah_gagal = %s, ringkasan_perubahan = %s::jsonb, status = %s WHERE id = %s",
                 (masuk, diperbaiki, gagal, json.dumps(_perubahan(conn, aktif[0], versi)) if aktif else None, "ditahan" if ditahan else "aktif", versi))
    _usangkan(conn, lapisan_id, versi)
    if not ditahan:
        _lanjutan(conn, lapisan_id, versi)
    return versi


def _lanjutan(conn, lapisan_id: int, versi: int) -> None:
    """Akibat dari versi yang menjadi aktif."""
    kategori, jenis = conn.execute("SELECT kategori, jenis_geometri FROM analisis.lapisan WHERE id = %s", (lapisan_id,)).fetchone()
    _proses_ulang(conn, lapisan_id, versi)  # tanpa proses terverifikasi: tidak berbuat apa-apa
    if kategori == "wilayah":
        antrean.tambah(conn, "wilayah", {})
    if kategori == "fasilitas" and jenis == "titik":
        antrean.tambah(conn, "kaitan", {"versi_id": versi})


def putuskan_versi(conn, versi_id: int, terima: bool, oleh: str) -> None:
    """Keputusan admin atas versi yang ditahan."""
    baris = conn.execute("SELECT lapisan_id, status FROM analisis.versi_lapisan WHERE id = %s FOR UPDATE", (versi_id,)).fetchone()
    if not baris or baris[1] != "ditahan":
        raise ValueError(f"Versi {versi_id} tidak sedang ditahan")
    aktif = versi_aktif(conn, baris[0])
    terakhir = conn.execute("SELECT max(id) FROM analisis.versi_lapisan WHERE lapisan_id = %s AND status = 'ditahan'", (baris[0],)).fetchone()[0]
    if terima and (versi_id != terakhir or (aktif and aktif[0] > versi_id)):
        raise ValueError(f"Versi {versi_id} sudah usang: ada versi yang lebih baru ({max(terakhir, aktif[0] if aktif else 0)})")
    conn.execute("UPDATE analisis.versi_lapisan SET status = %s, diputuskan_oleh = %s, waktu_keputusan = now() WHERE id = %s",
                 ("aktif" if terima else "ditolak", oleh, versi_id))
    if terima:
        _lanjutan(conn, baris[0], versi_id)


def _perubahan(conn, lama: int, baru: int) -> dict:
    """ditambah/dihapus/berubah menurut id_asli + geometri; fitur tanpa id_asli dikenali dari geometrinya."""
    def isi(versi):
        return dict(conn.execute("SELECT COALESCE(id_asli, md5(ST_AsEWKB(geom))), md5(ST_AsEWKB(geom)) FROM analisis.fitur WHERE versi_id = %s", (versi,)).fetchall())

    a, b = isi(lama), isi(baru)
    return {"ditambah": len(b.keys() - a.keys()), "dihapus": len(a.keys() - b.keys()), "berubah": sum(a[k] != b[k] for k in a.keys() & b.keys())}


def hash_bangunan(conn, tabel: str = "core.bangunan") -> str:
    """Sidik data bangunan yang dipakai sebagai target: ID + geometri tapak (tanpa tapak: LoD2).
    Deterministik: urutan ID biner (COLLATE "C") dan koordinat 3 desimal (1 mm, EPSG:32650)."""
    return conn.execute("SELECT encode(sha256(convert_to(string_agg(id || ':' || COALESCE(md5(ST_AsEWKT(COALESCE(footprint, geometri_lod2), 3)), ''), ',' ORDER BY id COLLATE \"C\"), 'UTF8')), 'hex') "
                        f"FROM {tabel}").fetchone()[0]  # nama tabel dari kode (tes memakai tabel TEMP), bukan masukan


def _proses_ulang(conn, lapisan_id: int, versi: int) -> None:
    """Setiap proses terverifikasi yang memakai lapisan ini mendapat pengganti berstatus antre; proses lama tidak diubah.
    "Sumber sudah diperbarui" diturunkan dari adanya versi yang lebih baru. Perhitungannya: tugas 'hitung' (hitung.py)."""
    from .hitung import VERSI_METODE  # hitung mengimpor modul ini

    baris = conn.execute(
        "SELECT p.id, p.versi_bahaya_id, vb.lapisan_id, p.jenis_target, p.versi_target_id, vt.lapisan_id, p.hash_target, p.toleransi_m "
        "FROM analisis.proses p JOIN analisis.versi_lapisan vb ON vb.id = p.versi_bahaya_id JOIN analisis.lapisan lb ON lb.id = vb.lapisan_id "
        "LEFT JOIN analisis.versi_lapisan vt ON vt.id = p.versi_target_id "
        "WHERE p.status = 'terverifikasi' AND lb.status_kategori = 'terverifikasi' AND (vb.lapisan_id = %s OR vt.lapisan_id = %s) "
        "AND NOT EXISTS (SELECT 1 FROM analisis.proses g WHERE g.menggantikan_proses_id = p.id AND g.status = 'terverifikasi')",
        (lapisan_id, lapisan_id)).fetchall()
    for pid, v_bahaya, l_bahaya, jenis, v_target, l_target, h_target, toleransi in baris:
        if l_bahaya == lapisan_id:
            v_bahaya = versi
        elif l_target == lapisan_id:
            v_target = versi
        if l_bahaya != lapisan_id:
            v_bahaya = versi_aktif(conn, l_bahaya)[0]
        if jenis == "bangunan":
            h_target = hash_bangunan(conn)
        else:
            v_target, h_target = versi_aktif(conn, l_target)[:2]
        # satu pengganti hidup per proses: yang belum diverifikasi diarsipkan
        conn.execute("UPDATE analisis.proses SET status = 'diarsipkan' WHERE menggantikan_proses_id = %s AND status IN ('antre', 'draf', 'gagal')", (pid,))
        baru = conn.execute("INSERT INTO analisis.proses (versi_bahaya_id, jenis_target, versi_target_id, hash_target, toleransi_m, versi_metode, menggantikan_proses_id) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id", (v_bahaya, jenis, v_target, h_target, toleransi, VERSI_METODE, pid)).fetchone()[0]
        antrean.tambah(conn, "hitung", {"proses_id": baru})
