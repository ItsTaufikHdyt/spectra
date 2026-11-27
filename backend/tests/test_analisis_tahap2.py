"""Uji Tahap 2 pada PostGIS dev. Semua tulisan ada di satu transaksi yang selalu di-rollback; core.* hanya dibaca.
Dilewati bila PostGIS tidak hidup."""

import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.append(str(Path(__file__).resolve().parents[2] / "data-pipeline" / "db"))

from app.analisis import ambil, antrean, kaitan  # noqa: E402


@pytest.fixture
def db():
    try:
        from koneksi import buka_koneksi

        conn = buka_koneksi()
    except Exception as err:  # noqa: BLE001
        pytest.skip(f"PostGIS dev tidak tersedia: {type(err).__name__}")
    yield conn
    conn.rollback()
    conn.close()


def lapisan(db, nama="uji", jenis="poligon", kategori="bahaya", status="usulan", tanggal="2026-01-01"):
    return db.execute(
        "INSERT INTO analisis.lapisan (csw_identifier, judul, type_name, jenis_geometri, kategori, status_kategori, status_wfs, tanggal_rekaman_csw) "
        "VALUES (%s, %s, %s, %s, %s, %s, 'terbit', %s) RETURNING id",
        (nama, nama, f"uji:{nama}", jenis, kategori, status, tanggal)).fetchone()[0]


def kotak(x, y, d=0.001):
    return {"type": "Polygon", "coordinates": [[[x, y], [x + d, y], [x + d, y + d], [x, y + d], [x, y]]]}


def f(geom, **p):
    return {"type": "Feature", "id": f"x.fid--{id(geom)}", "geometry": geom, "properties": p}


KUPU = {"type": "Polygon", "coordinates": [[[117.5, 0.1], [117.501, 0.101], [117.501, 0.1], [117.5, 0.101], [117.5, 0.1]]]}  # self-intersection


def test_hash_abaikan_urutan_dan_id_acak():
    a, b = f(kotak(117.5, 0.1), fid=1), f(kotak(117.6, 0.1), fid=2)
    assert ambil.hash_fitur([a, b]) == ambil.hash_fitur([{**b, "id": "lain"}, a])
    assert ambil.hash_fitur([a]) != ambil.hash_fitur([a, b])
    assert ambil.id_asli(a) == "1" and ambil.id_asli(f(kotak(0, 0))) is None


def test_versi_baru_pembersihan_dan_perubahan(db):
    lid = lapisan(db)
    satu = [f(kotak(117.5, 0.1), fid=1, nama="A", kedalaman="10 - 15 cm"), f(KUPU, fid=2), f(None, fid=3)]
    v1 = ambil.simpan_versi(db, lid, satu)
    assert v1 and ambil.simpan_versi(db, lid, satu) is None  # hash sama: tanpa versi baru
    assert db.execute("SELECT jumlah_fitur, jumlah_diperbaiki, jumlah_gagal FROM analisis.versi_lapisan WHERE id = %s", (v1,)).fetchone() == (2, 1, 1)
    baris = db.execute("SELECT GeometryType(geom), ST_SRID(geom), ST_IsValid(geom), valid_asli, nama, atribut->>'kedalaman' FROM analisis.fitur WHERE versi_id = %s ORDER BY id_asli", (v1,)).fetchall()
    assert baris == [("MULTIPOLYGON", 32650, True, True, "A", "10 - 15 cm"), ("MULTIPOLYGON", 32650, True, False, None, None)]
    assert db.execute("SELECT count(*) FROM analisis.fitur_potong WHERE versi_id = %s", (v1,)).fetchone()[0] >= 2

    dua = [f(kotak(117.5, 0.1, 0.002), fid=1), f(kotak(117.7, 0.1), fid=4)]
    v2 = ambil.simpan_versi(db, lid, dua)
    assert db.execute("SELECT ringkasan_perubahan FROM analisis.versi_lapisan WHERE id = %s", (v2,)).fetchone()[0] == {"ditambah": 1, "dihapus": 1, "berubah": 1}
    v3 = ambil.simpan_versi(db, lid, satu)  # isi kembali seperti semula tetap versi baru
    assert v3 and v3 not in (v1, v2)
    assert db.execute("SELECT count(*) FROM analisis.fitur WHERE versi_id = %s", (v1,)).fetchone()[0] == 2  # versi lama utuh


def test_koordinat_tertukar_ditolak(db):
    with pytest.raises(ValueError):
        ambil.simpan_versi(db, lapisan(db), [f(kotak(0.1, 89.0, 5))])


def test_cek_pembaruan_tanpa_unduhan_bila_tanggal_sama(db):
    lid, panggilan = lapisan(db), []
    isi = lambda tn: panggilan.append(tn) or [f(kotak(117.5, 0.1), fid=1)]  # noqa: E731
    assert ambil.cek(db, lid, unduh=isi)["status"] == "versi_baru"
    assert ambil.cek(db, lid, unduh=isi)["status"] == "tanpa_perubahan" and len(panggilan) == 1
    db.execute("UPDATE analisis.lapisan SET tanggal_rekaman_csw = now() WHERE id = %s", (lid,))
    assert ambil.cek(db, lid, unduh=isi)["status"] == "isi_sama" and len(panggilan) == 2
    assert ambil.cek(db, lid, unduh=isi)["status"] == "tanpa_perubahan"
    db.execute("UPDATE analisis.lapisan SET tanggal_rekaman_csw = NULL WHERE id = %s", (lid,))
    assert ambil.cek(db, lid, unduh=isi)["status"] == "tanpa_perubahan"  # tanpa tanggal: hash cukup mingguan
    db.execute("UPDATE analisis.versi_lapisan SET waktu_cek = now() - interval '8 days' WHERE lapisan_id = %s", (lid,))
    assert ambil.cek(db, lid, unduh=isi)["status"] == "isi_sama"


def test_versi_baru_membuat_proses_draf(db):
    lid = lapisan(db, status="terverifikasi")
    v1 = ambil.simpan_versi(db, lid, [f(kotak(117.5, 0.1), fid=1)])
    lama = db.execute("INSERT INTO analisis.proses (versi_bahaya_id, jenis_target, hash_target, toleransi_m, versi_metode, status) "
                      "VALUES (%s, 'bangunan', repeat('0', 64), 12.5, 'uji', 'terverifikasi') RETURNING id", (v1,)).fetchone()[0]
    v2 = ambil.simpan_versi(db, lid, [f(kotak(117.6, 0.1), fid=1)])
    baru = db.execute("SELECT id, versi_bahaya_id, status, length(hash_target), hash_target <> repeat('0', 64) FROM analisis.proses WHERE menggantikan_proses_id = %s", (lama,)).fetchall()
    assert [b[1:] for b in baru] == [(v2, "antre", 64, True)]
    assert db.execute("SELECT status FROM analisis.proses WHERE id = %s", (lama,)).fetchone()[0] == "terverifikasi"
    assert db.execute("SELECT count(*) FROM analisis.antrean WHERE jenis_tugas = 'hitung' AND parameter->>'proses_id' = %s", (str(baru[0][0]),)).fetchone()[0] == 1


def test_kaitan_fasilitas(db):
    # bangunan nyata (hanya dibaca): titik di dalam tapak -> tepat; titik di laut lepas -> tinjau tanpa kandidat
    bid, lon, lat = db.execute("SELECT id, ST_X(p), ST_Y(p) FROM (SELECT id, ST_Transform(ST_PointOnSurface(footprint), 4326) p FROM core.bangunan WHERE footprint IS NOT NULL ORDER BY id LIMIT 1) s").fetchone()
    lid = lapisan(db, jenis="titik", kategori="fasilitas")
    v = ambil.simpan_versi(db, lid, [f({"type": "Point", "coordinates": [lon, lat]}, fid=1), f({"type": "Point", "coordinates": [118.5, 0.1]}, fid=2)])
    kaitan.kaitkan_fasilitas(db, v)
    hasil = db.execute("SELECT k.status, k.id_bangunan FROM analisis.kaitan_fasilitas k JOIN analisis.fitur x ON x.id = k.fitur_id WHERE k.versi_id = %s ORDER BY x.id_asli", (v,)).fetchall()
    assert hasil == [("tepat", bid), ("tinjau", None)]


def test_wilayah(db):
    # satu poligon batas raksasa menutup kota: semua bangunan mendapat nama baku yang dicocokkan lewat nama_wilayah
    besar = kotak(117.0, -0.5, 1.0)
    kel = lapisan(db, "uji-kel", kategori="wilayah", status="terverifikasi")
    vk = ambil.simpan_versi(db, kel, [f(besar, fid=1, wadmkd="Api Api", wadmkc="Bontang Utara")])
    vw = kaitan.susun_wilayah(db, versi_kelurahan_id=vk)
    assert kaitan.susun_wilayah(db, versi_kelurahan_id=vk) is None  # pasangan versi sama: tidak diulang
    n = db.execute("SELECT count(*) FROM core.bangunan").fetchone()[0]
    assert db.execute("SELECT count(*), count(kelurahan), min(kelurahan), min(kecamatan) FROM analisis.wilayah_bangunan WHERE versi_wilayah_id = %s", (vw,)).fetchone()[0::2] == (n, "Api-Api")
    assert db.execute("SELECT status FROM analisis.versi_wilayah WHERE id = %s", (vw,)).fetchone()[0] == "draf"


def test_antrean_urut_jadwal_gagal_dan_pulih(db):
    db.execute("DELETE FROM analisis.antrean")  # di-rollback
    jalan = []
    t = {"uji": lambda c, p: jalan.append(p["n"]), "rusak": lambda c, p: c.execute("SELECT 1/0")}
    antrean.tambah(db, "uji", {"n": 1})
    antrean.tambah(db, "uji", {"n": 1})  # duplikat yang masih antre tidak ditambah
    antrean.tambah(db, "uji", {"n": 2}, setelah=datetime(2999, 1, 1, tzinfo=timezone.utc))
    antrean.tambah(db, "rusak", {})
    antrean.tambah(db, "hitung", {"proses_id": 1})  # belum ada penanganan (Tahap 3): dibiarkan antre
    while antrean.satu(db, t, simpan=False):
        pass
    assert jalan == [1]
    assert db.execute("SELECT jenis_tugas, status, galat IS NOT NULL FROM analisis.antrean ORDER BY id").fetchall() == [
        ("uji", "selesai", False), ("uji", "antre", False), ("rusak", "gagal", True), ("hitung", "antre", False)]
    db.execute("UPDATE analisis.antrean SET status = 'berjalan' WHERE jenis_tugas = 'rusak'")
    antrean.pulihkan(db)
    assert db.execute("SELECT status FROM analisis.antrean WHERE jenis_tugas = 'rusak'").fetchone()[0] == "antre"


def test_jadwal_luar_jam_kerja():
    t = antrean.pukul_dua_wita(datetime(2026, 11, 27, 3, 0, tzinfo=timezone.utc))  # 11.00 WITA
    assert t.astimezone(timezone.utc) == datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)


def test_titik_selalu_punya_potongan(db):
    # ST_Subdivide mengembalikan kosong untuk sebagian MULTIPOINT di dekat khatulistiwa (kasus nyata: Peta Kolam)
    lid = lapisan(db, jenis="titik", kategori="lainnya")
    asli = [[117.45927918, 0.16179161, 0], [117.46401818, 0.15291984, 0], [117.46722203, 0.14322192, 0]]  # lon/lat asli sumber
    v = ambil.simpan_versi(db, lid, [f({"type": "Point", "coordinates": c}, fid=i) for i, c in enumerate(asli)])
    assert db.execute("SELECT count(DISTINCT fitur_id) FROM analisis.fitur_potong WHERE versi_id = %s", (v,)).fetchone()[0] == 3


def kotak_n(n, geser=0.0):
    return [f(kotak(117.5 + i * 0.002 + geser, 0.1), fid=i) for i in range(n)]


def status_versi(db, versi):
    return db.execute("SELECT status FROM analisis.versi_lapisan WHERE id = %s", (versi,)).fetchone()[0]


def test_penurunan_lebih_dari_separuh_ditahan(db):
    lid = lapisan(db, status="terverifikasi")
    v1 = ambil.simpan_versi(db, lid, kotak_n(4))
    assert status_versi(db, ambil.simpan_versi(db, lid, kotak_n(2))) == "aktif"  # tepat 50%: tidak ditahan
    v3 = ambil.simpan_versi(db, lid, kotak_n(4, 0.0001))
    db.execute("INSERT INTO analisis.proses (versi_bahaya_id, jenis_target, hash_target, toleransi_m, versi_metode, status) "
               "VALUES (%s, 'bangunan', repeat('0', 64), 12.5, 'uji', 'terverifikasi')", (v3,))
    ganti = lambda: db.execute("SELECT count(*) FROM analisis.proses WHERE menggantikan_proses_id IS NOT NULL AND versi_bahaya_id > %s", (v1,)).fetchone()[0]  # noqa: E731
    tahan = ambil.simpan_versi(db, lid, kotak_n(1))
    assert status_versi(db, tahan) == "ditahan" and ambil.versi_aktif(db, lid)[0] == v3 and ganti() == 0
    assert ambil.simpan_versi(db, lid, kotak_n(1)) is None  # sama dengan versi terakhir
    assert ambil.simpan_versi(db, lid, kotak_n(4, 0.0001)) is None  # sumber pulih ke isi versi aktif: tanpa duplikat
    ambil.putuskan_versi(db, tahan, True, "admin-uji")
    assert status_versi(db, tahan) == "aktif" and ambil.versi_aktif(db, lid)[0] == tahan and ganti() == 1
    with pytest.raises(ValueError):
        ambil.putuskan_versi(db, tahan, False, "admin-uji")  # sudah diputuskan
    kosongkan = ambil.simpan_versi(db, lid, kotak_n(4))
    tolak = ambil.simpan_versi(db, lid, kotak_n(1, 0.0002))
    ambil.putuskan_versi(db, tolak, False, "admin-uji")
    assert status_versi(db, tolak) == "ditolak" and ambil.versi_aktif(db, lid)[0] == kosongkan


def test_versi_kosong_dicatat_gagal_kecuali_dipaksa(db):
    lid = lapisan(db)
    v1 = ambil.simpan_versi(db, lid, kotak_n(3))
    hasil = ambil.cek(db, lid, unduh=lambda tn: [], paksa=True)
    assert hasil == {"status": "gagal_kosong"} and ambil.versi_aktif(db, lid)[0] == v1
    alasan, waktu = db.execute("SELECT alasan, waktu FROM analisis.upaya_gagal WHERE lapisan_id = %s", (lid,)).fetchone()
    assert "0 fitur" in alasan and waktu
    hasil = ambil.cek(db, lid, unduh=lambda tn: [], terima_kosong=True)
    assert hasil["status"] == "versi_baru" and ambil.versi_aktif(db, lid)[::2] == (hasil["versi_id"], 0)


def test_toleransi_kaitan_menurut_skala():
    assert kaitan.toleransi_m(5000) == 2.5 and kaitan.toleransi_m(25000) == 12.5 and kaitan.toleransi_m(None) == 2.5
    p = kaitan.putuskan
    assert p([("a", 4.0, False), ("b", 6.0, False)], 2.5)[:2] == ("tinjau", None)
    assert p([("a", 4.0, False), ("b", 7.0, False)], 2.5) == ("perkiraan", "a", 4.0)
    assert p([("a", 0.0, True)], 2.5)[:2] == ("tinjau", None) and p([("a", 3.0, True), ("b", 14.0, False)], 2.5)[:2] == ("tinjau", None)
    assert p([("a", 3.0, False), ("b", 14.0, True)], 2.5)[:2] == ("perkiraan", "a")


def test_titik_di_bangunan_tanpa_tapak_ditinjau(db):
    bid, lon, lat = db.execute(
        "SELECT id, ST_X(p), ST_Y(p) FROM (SELECT id, ST_Transform(ST_Centroid(ST_SetSRID(Box2D(geometri_lod2)::geometry, 32650)), 4326) p "
        "FROM core.bangunan WHERE footprint IS NULL ORDER BY id LIMIT 1) s").fetchone()
    lid = lapisan(db, jenis="titik", kategori="fasilitas")
    v = ambil.simpan_versi(db, lid, [f({"type": "Point", "coordinates": [lon, lat]}, fid=1)])
    kaitan.kaitkan_fasilitas(db, v)
    status, idb, kandidat = db.execute("SELECT status, id_bangunan, kandidat FROM analisis.kaitan_fasilitas WHERE versi_id = %s", (v,)).fetchone()
    assert (status, idb) == ("tinjau", None) and kandidat[0]["tanpa_tapak"] is True and bid in [k["id"] for k in kandidat]


def test_hash_target_deterministik(db):
    a = ambil.hash_bangunan(db)
    db.execute("SET LOCAL enable_indexscan = off")  # rencana kueri lain tidak boleh mengubah hasil
    assert a == ambil.hash_bangunan(db) and len(a) == 64


@pytest.fixture
def antrean_uji():
    """Baris antrean SUNGGUHAN (ter-commit) berjenis 'uji_ganda', dihapus lagi setelahnya."""
    from koneksi import buka_koneksi

    try:
        conn = buka_koneksi(autocommit=True)
    except Exception as err:  # noqa: BLE001
        pytest.skip(f"PostGIS dev tidak tersedia: {type(err).__name__}")
    hapus = lambda: conn.execute("DELETE FROM analisis.antrean WHERE jenis_tugas = 'uji_ganda'")  # noqa: E731
    hapus()
    yield conn
    hapus()
    conn.close()


def test_dua_pekerja_tiap_tugas_tepat_sekali(antrean_uji):
    from koneksi import buka_koneksi

    for n in (1, 2, 3):
        antrean.tambah(antrean_uji, "uji_ganda", {"n": n})
    dikerjakan, mulai = [], threading.Barrier(2)

    def pekerja(nama):
        with buka_koneksi() as c:
            tugas = {"uji_ganda": lambda _c, p: (dikerjakan.append((nama, p["n"])), time.sleep(0.3))}
            mulai.wait()
            while antrean.satu(c, tugas):
                pass

    utas = [threading.Thread(target=pekerja, args=(x,)) for x in "AB"]
    [t.start() for t in utas]
    [t.join(10) for t in utas]
    assert sorted(n for _, n in dikerjakan) == [1, 2, 3] and {w for w, _ in dikerjakan} == {"A", "B"}
    assert antrean_uji.execute("SELECT status, count(*) FROM analisis.antrean WHERE jenis_tugas = 'uji_ganda' GROUP BY 1").fetchall() == [("selesai", 3)]
