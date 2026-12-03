"""Uji Tahap 3 (perhitungan, validasi, gabungan) pada PostGIS dev dengan geometri sintetis di EPSG:32650.
Semua tulisan di satu transaksi yang di-rollback; core.* hanya dibaca. Dilewati bila PostGIS tidak hidup."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.append(str(Path(__file__).resolve().parents[2] / "data-pipeline" / "db"))

from app.analisis import ambil, antrean, gabungan, hitung  # noqa: E402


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


X, Y = 700000, 20000  # di laut/luar kota: tidak ada bangunan sungguhan di sekitarnya


def kotak(x0, y0, x1, y1):
    return f"POLYGON(({X+x0} {Y+y0},{X+x1} {Y+y0},{X+x1} {Y+y1},{X+x0} {Y+y1},{X+x0} {Y+y0}))"


def titik(x, y):
    return f"POINT({X+x} {Y+y})"


def lapisan(db, nama, wkt, *, jenis="poligon", kategori="bahaya", sifat="kejadian", sub="banjir", status="terverifikasi", skala=25000,
            berkelas=False, pemetaan=None, atribut=None, periode=None):
    """Lapisan + satu versi aktif berisi geometri `wkt` (list). Mengembalikan (lapisan_id, [fitur_id])."""
    lid = db.execute(
        "INSERT INTO analisis.lapisan (csw_identifier, judul, type_name, jenis_geometri, kategori, subkategori, sifat, status_kategori, status_wfs, skala, "
        "berkelas, pemetaan_kelas, pemetaan_atribut, periode_label, periode_mulai) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'terbit',%s,%s,%s::jsonb,%s::jsonb,%s,make_date(%s,1,1)) RETURNING id",
        (nama, nama, f"uji:{nama}", jenis, kategori, sub, sifat, status, skala, berkelas, json.dumps(pemetaan) if pemetaan else None,
         json.dumps({"kelas": "k"} if berkelas else {}), str(periode) if periode else None, periode)).fetchone()[0]
    return lid, versi(db, lid, wkt, atribut)


def versi(db, lid, wkt, atribut=None):
    vid = db.execute("INSERT INTO analisis.versi_lapisan (lapisan_id, hash, jumlah_fitur) VALUES (%s, md5(random()::text) || md5('x'), %s) RETURNING id",
                     (lid, len(wkt))).fetchone()[0]
    ids = [db.execute("INSERT INTO analisis.fitur (versi_id, geom, atribut, valid_asli) VALUES (%s, ST_Multi(ST_GeomFromText(%s, 32650)), %s::jsonb, true) RETURNING id",
                      (vid, g, json.dumps((atribut or [{}] * len(wkt))[i]))).fetchone()[0] for i, g in enumerate(wkt)]
    db.execute("INSERT INTO analisis.fitur_potong (fitur_id, versi_id, geom) SELECT id, versi_id, ST_Subdivide(geom, 5) FROM analisis.fitur WHERE versi_id = %s AND ST_Dimension(geom) = 2 "
               "UNION ALL SELECT id, versi_id, geom FROM analisis.fitur WHERE versi_id = %s AND ST_Dimension(geom) < 2", (vid, vid))
    return ids


def jalankan(db, bahaya, target=None):
    pid = hitung.buat_proses(db, bahaya, target)
    hitung.hitung_proses(db, pid)
    return pid


def baris(db, pid):
    kol = "id_target, fitur_bahaya_id, zona_keyakinan, luas_tumpang_m2, persen, pusat_di_dalam, di_dalam, jarak_ke_tepi_m, panjang_tumpang_m, metode_geom, kelas_bahaya"
    return {(int(r[0]) if r[0].isdigit() else r[0], r[1]): dict(zip(kol.split(", "), r))
            for r in db.execute(f"SELECT {kol} FROM analisis.hasil WHERE proses_id = %s", (pid,)).fetchall()}


def per_target(db, pid):
    return {t: v for (t, _), v in baris(db, pid).items()}


# bahaya 200 x 200 m, toleransi 12,5 m
BAHAYA = [kotak(0, 0, 200, 200)]


def test_poligon_zona_dan_ukuran(db):
    h, _ = lapisan(db, "h", BAHAYA)
    t, ids = lapisan(db, "t", [
        kotak(90, 90, 100, 100),     # jauh di dalam
        kotak(-5, 50, 5, 60),        # separuh, tidak mencapai 12,5 m ke dalam
        kotak(200, 50, 210, 60),     # tepat menempel di tepi
        kotak(205, 80, 215, 90),     # di luar 5 m
        kotak(213, 80, 223, 90),     # di luar 13 m: tidak disimpan
    ], kategori="lainnya")
    pid = jalankan(db, h, t)
    r = per_target(db, pid)
    assert [r[i]["zona_keyakinan"] if i in r else None for i in ids] == ["inti", "tepi", "tepi", "sekitar", None]
    assert [round(r[i]["persen"], 3) for i in ids[:4]] == [100, 50, 0, 0] and round(r[ids[1]]["luas_tumpang_m2"], 3) == 50
    assert r[ids[0]]["pusat_di_dalam"] is True and r[ids[3]]["pusat_di_dalam"] is False and r[ids[0]]["metode_geom"] == "poligon"
    assert db.execute("SELECT status, toleransi_m, durasi_detik IS NOT NULL FROM analisis.proses WHERE id = %s", (pid,)).fetchone() == ("draf", 12.5, True)
    s = hitung.ringkasan(db, pid, ambang=10)
    assert (s["bersinggungan"], s["pusat_di_dalam"], s["persen_minimal_ambang"]) == (3, 2, 2)  # pusat kotak kedua tepat di tepi
    assert s["zona"] == {"inti": 1, "tepi": 2, "sekitar": 1} and s["rentang"] == [1, 4] and s["ambang"] == 10


def test_berlubang_multipolygon_dan_tidak_valid(db):
    donat = f"MULTIPOLYGON((({X} {Y},{X+200} {Y},{X+200} {Y+200},{X} {Y+200},{X} {Y}),({X+50} {Y+50},{X+150} {Y+50},{X+150} {Y+150},{X+50} {Y+150},{X+50} {Y+50})),(({X+400} {Y},{X+500} {Y},{X+500} {Y+100},{X+400} {Y+100},{X+400} {Y})))"
    h, _ = lapisan(db, "h", [donat])
    kupu = f"POLYGON(({X+440} {Y+40},{X+460} {Y+60},{X+460} {Y+40},{X+440} {Y+60},{X+440} {Y+40}))"  # self-intersection
    t, ids = lapisan(db, "t", [kotak(95, 95, 105, 105), kupu], kategori="lainnya")
    r = per_target(db, jalankan(db, h, t))
    assert ids[0] not in r  # di tengah lubang (45 m dari tepi mana pun)
    assert r[ids[1]]["zona_keyakinan"] == "inti" and round(r[ids[1]]["persen"], 3) == 100


def test_poligon_menempel_tidak_menciptakan_tepi_dan_tumpang_tidak_dihitung_dua_kali(db):
    h, f = lapisan(db, "h", [kotak(0, 0, 100, 200), kotak(100, 0, 200, 200), kotak(0, 0, 200, 200)])
    t, ids = lapisan(db, "t", [kotak(95, 90, 105, 100), kotak(-5, 90, 5, 100)], kategori="lainnya")
    pid = jalankan(db, h, t)
    r = baris(db, pid)
    assert {r[(ids[0], i)]["zona_keyakinan"] for i in f} == {"inti"}  # tepi bersama 2 poligon bukan tepi bahaya
    assert hitung.persen_per_target(db, pid) == {str(ids[0]): pytest.approx(100), str(ids[1]): pytest.approx(50)}


def test_titik_dan_garis(db):
    h, _ = lapisan(db, "h", BAHAYA)
    p, ids = lapisan(db, "p", [titik(100, 100), titik(200, 100), titik(210, 100), titik(220, 100)], jenis="titik", kategori="fasilitas")
    r = per_target(db, jalankan(db, h, p))
    assert [(r[i]["di_dalam"], round(r[i]["jarak_ke_tepi_m"], 3), r[i]["zona_keyakinan"]) for i in ids[:3]] == [(True, -100, "inti"), (True, 0, "tepi"), (False, 10, "sekitar")]
    assert ids[3] not in r and r[ids[0]]["persen"] is None and r[ids[0]]["metode_geom"] == "titik"
    g, gid = lapisan(db, "g", [f"LINESTRING({X+100} {Y+100},{X+300} {Y+100})"], jenis="garis", kategori="jaringan")
    r = per_target(db, jalankan(db, h, g))[gid[0]]
    assert (round(r["panjang_tumpang_m"], 3), round(r["persen"], 3), r["zona_keyakinan"], r["metode_geom"]) == (100, 50, "inti", "garis")


def test_kelas_bahaya_dan_penyangga_per_kelas(db):
    sah = {"kode": {"1": "Rendah", "2": "Tinggi"}, "sumber_konfirmasi": "uji", "tanggal": "2026-11-27"}
    h, f = lapisan(db, "h", [kotak(0, 0, 100, 200), kotak(100, 0, 200, 200)], sifat="zona", berkelas=True, pemetaan=sah, atribut=[{"k": "1"}, {"k": "2"}])
    t, ids = lapisan(db, "t", [kotak(95, 90, 105, 100)], kategori="lainnya")
    r = baris(db, jalankan(db, h, t))
    assert [(r[(ids[0], i)]["kelas_bahaya"], r[(ids[0], i)]["zona_keyakinan"]) for i in f] == [("Rendah", "tepi"), ("Tinggi", "tepi")]


def test_bangunan_tanpa_tapak_dan_bertapak(db):
    q = ("SELECT id, ST_X(c), ST_Y(c) FROM (SELECT id, ST_Centroid(ST_SetSRID(Box2D(geometri_lod2)::geometry, 32650)) c FROM core.bangunan "
         "WHERE footprint IS {} ORDER BY id LIMIT 1) s")
    for syarat, metode in (("NULL", "bbox"), ("NOT NULL", "footprint")):
        bid, x, y = db.execute(q.format(syarat)).fetchone()
        h, _ = lapisan(db, "h" + metode, [kotak(x - X - 100, y - Y - 100, x - X + 100, y - Y + 100)])
        pid = jalankan(db, h)
        r = per_target(db, pid)[bid]
        assert r["metode_geom"] == metode and r["zona_keyakinan"] == "inti" and round(r["persen"], 2) == 100
        assert db.execute("SELECT hash_target FROM analisis.proses WHERE id = %s", (pid,)).fetchone()[0] == ambil.hash_bangunan(db)


@pytest.mark.parametrize("ubah, pesan", [
    (dict(jenis="titik"), "poligon"), (dict(status="usulan"), "belum diverifikasi"), (dict(kategori="fasilitas"), "bukan kategori bahaya"),
    (dict(berkelas=True, sifat="zona"), "pemetaan kelas"), (dict(skala=None), "skala"),
    (dict(berkelas=True, sifat="zona", pemetaan={"kode": {"1": "a"}, "sumber_konfirmasi": "x", "tanggal": "2026-01-01"}, atribut=[{"k": "9"}]), "tanpa label"),
])
def test_validasi_ditolak(db, ubah, pesan):
    h, _ = lapisan(db, "h", [titik(0, 0)] if ubah.get("jenis") == "titik" else BAHAYA, **ubah)
    with pytest.raises(hitung.Ditolak, match=pesan):
        hitung.buat_proses(db, h, None)


def test_validasi_target(db):
    h, _ = lapisan(db, "h", BAHAYA)
    t, _ = lapisan(db, "t", BAHAYA, kategori="lainnya", status="usulan")
    with pytest.raises(hitung.Ditolak, match="[Tt]arget"):
        hitung.buat_proses(db, h, t)


def test_peringatan(db):
    db.execute("UPDATE analisis.lapisan SET status_kategori = 'terverifikasi' WHERE kategori = 'wilayah'")  # batas asli dev; di-rollback
    h, _ = lapisan(db, "h", BAHAYA, periode=2019)
    t, _ = lapisan(db, "t", [titik(0, 0)], jenis="titik", kategori="fasilitas", periode=2026)
    pid = jalankan(db, h, t)
    p = " ".join(db.execute("SELECT peringatan FROM analisis.proses WHERE id = %s", (pid,)).fetchone()[0])
    assert "tidak bersinggungan dengan kota" in p and "3 tahun" in p
    sah = {"kode": {"1": "Rendah", "2": "Tinggi"}, "sumber_konfirmasi": "uji", "tanggal": "2026-11-27"}
    kota = [f"POLYGON((400000 -50000,{x1} -50000,{x1} 100000,400000 100000,400000 -50000))" for x1 in (700000,)]
    z, _ = lapisan(db, "z", kota + [BAHAYA[0]], sifat="zona", berkelas=True, pemetaan=sah, atribut=[{"k": "1"}, {"k": "2"}])
    p = db.execute("SELECT peringatan FROM analisis.proses WHERE id = %s", (jalankan(db, z, t),)).fetchone()[0]
    assert any("Rendah" in x and ">50%" in x for x in p) and not any("Tinggi" in x and ">50%" in x for x in p)
    kosong, _ = lapisan(db, "k", [])
    assert any("0 fitur" in x for x in db.execute("SELECT peringatan FROM analisis.proses WHERE id = %s", (jalankan(db, kosong, t),)).fetchone()[0])


def verifikasi(db, *pid):
    db.execute("UPDATE analisis.proses SET status = 'terverifikasi' WHERE id = ANY(%s)", (list(pid),))


def test_gabungan(db):
    bid, x, y = db.execute("SELECT id, ST_X(pusat_footprint), ST_Y(pusat_footprint) FROM core.bangunan WHERE footprint IS NOT NULL ORDER BY id LIMIT 1").fetchone()
    sekitar = [kotak(x - X - 30, y - Y - 30, x - X + 30, y - Y + 30)]
    a, _ = lapisan(db, "a", sekitar, periode=2023)
    b, _ = lapisan(db, "b", sekitar, periode=2024)
    c, _ = lapisan(db, "c", sekitar, sifat="zona", sub="longsor")
    pa, pb, pc = jalankan(db, a), jalankan(db, b), jalankan(db, c)
    with pytest.raises(hitung.Ditolak, match="terverifikasi"):
        gabungan.buat(db, "deret_kejadian", [pa, pb], 10)
    verifikasi(db, pa, pb, pc)
    with pytest.raises(hitung.Ditolak, match="kejadian"):
        gabungan.buat(db, "deret_kejadian", [pa, pc], 10)
    with pytest.raises(hitung.Ditolak, match="satu proses per jenis"):
        gabungan.buat(db, "multi_bahaya", [pa, pb], 10)
    g = gabungan.buat(db, "deret_kejadian", [pb, pa], 10)
    jumlah, rincian = db.execute("SELECT jumlah, rincian FROM analisis.profil_bangunan WHERE gabungan_id = %s AND id_bangunan = %s", (g, bid)).fetchone()
    assert jumlah == 2 and [r["periode"] for r in rincian] == ["2023", "2024"] and rincian[0]["zona"] == "inti"
    m = gabungan.buat(db, "multi_bahaya", [pa, pc], 10)
    assert db.execute("SELECT jumlah FROM analisis.profil_bangunan WHERE gabungan_id = %s AND id_bangunan = %s", (m, bid)).fetchone()[0] == 2
    assert gabungan.matriks(db, m)[("banjir", "longsor")] >= 1
    assert db.execute("SELECT status FROM analisis.gabungan WHERE id = %s", (m,)).fetchone()[0] == "draf"


def test_proses_pengganti_dihitung_lewat_antrean(db):
    db.execute("DELETE FROM analisis.antrean")  # di-rollback
    h, _ = lapisan(db, "h", BAHAYA)
    t, ids = lapisan(db, "t", [kotak(90, 90, 100, 100)], kategori="lainnya")
    lama = jalankan(db, h, t)
    verifikasi(db, lama)
    versi(db, h, [kotak(0, 0, 300, 300)])
    ambil._lanjutan(db, h, db.execute("SELECT max(id) FROM analisis.versi_lapisan WHERE lapisan_id = %s", (h,)).fetchone()[0])
    baru = db.execute("SELECT id FROM analisis.proses WHERE menggantikan_proses_id = %s", (lama,)).fetchone()[0]
    while antrean.satu(db, {"hitung": antrean.penanganan()["hitung"]}, simpan=False):
        pass
    assert db.execute("SELECT status FROM analisis.proses WHERE id = %s", (baru,)).fetchone()[0] == "draf" and per_target(db, baru)[ids[0]]["zona_keyakinan"] == "inti"
    assert db.execute("SELECT status FROM analisis.proses WHERE id = %s", (lama,)).fetchone()[0] == "terverifikasi"


def test_proses_gagal_dicatat(db):
    db.execute("DELETE FROM analisis.antrean")
    h, _ = lapisan(db, "h", BAHAYA)
    pid = hitung.buat_proses(db, h, None)
    db.execute("UPDATE analisis.lapisan SET status_kategori = 'usulan' WHERE id = %s", (h,))  # berubah setelah diantrekan
    while antrean.satu(db, {"hitung": antrean.penanganan()["hitung"]}, simpan=False):
        pass
    status, p = db.execute("SELECT status, peringatan FROM analisis.proses WHERE id = %s", (pid,)).fetchone()
    assert status == "gagal" and "belum diverifikasi" in p[-1]


def test_verifikasi_admin(db):
    from app.analisis import admin

    h, _ = lapisan(db, "h", BAHAYA, sifat="zona", berkelas=True, status="usulan", atribut=[{"k": "Sedang"}])
    with pytest.raises(ValueError, match="tanpa label"):
        admin.petakan_kelas(db, h, {"Rendah": "rendah"}, "label dari nilai atribut", "admin-uji")
    admin.petakan_kelas(db, h, {"Rendah": "rendah", "Sedang": "sedang"}, "label dari nilai atribut", "admin-uji")
    with pytest.raises(hitung.Ditolak, match="belum diverifikasi"):
        hitung.buat_proses(db, h, None)  # pemetaan kelas saja tidak memverifikasi kategori
    admin.verifikasi_kategori(db, h, "admin-uji")
    assert hitung.buat_proses(db, h, None)
    sumber, tgl, oleh = db.execute("SELECT pemetaan_kelas->>'sumber_konfirmasi', pemetaan_kelas->>'tanggal', pemetaan_kelas->>'oleh' FROM analisis.lapisan WHERE id = %s", (h,)).fetchone()
    assert sumber == "label dari nilai atribut" and tgl and oleh == "admin-uji"


# --- perbaikan hasil review (#2, #3, #5, #7) dan celah tes ---------------------------
SAH = {"kode": {"1": "Rendah", "2": "Tinggi"}, "sumber_konfirmasi": "uji", "tanggal": "2026-11-27"}


def bangunan_contoh(db):
    return db.execute("SELECT id, ST_XMin(footprint), ST_YMin(footprint), ST_XMax(footprint), ST_YMax(footprint) FROM core.bangunan "
                      "WHERE footprint IS NOT NULL ORDER BY id LIMIT 1").fetchone()


def rel(x0, y0, x1, y1):
    """kotak() dengan koordinat mutlak."""
    return kotak(x0 - X, y0 - Y, x1 - X, y1 - Y)


def test_kelas_yang_hanya_disentuh_tidak_masuk_profil(db):
    bid, x0, y0, x1, y1 = bangunan_contoh(db)
    # Rendah menutup seluruh bangunan; Tinggi hanya menempel di sisi kanan tapaknya
    h, _ = lapisan(db, "h", [rel(x0 - 50, y0 - 50, x1, y1 + 50), rel(x1, y0 - 50, x1 + 50, y1 + 50)], sifat="zona", berkelas=True, pemetaan=SAH,
                   atribut=[{"k": "1"}, {"k": "2"}], sub="karhutla")
    b, _ = lapisan(db, "b", [rel(x0 - 50, y0 - 50, x1 + 50, y1 + 50)], sub="banjir", periode=2024)
    ph, pb = jalankan(db, h), jalankan(db, b)
    verifikasi(db, ph, pb)
    g = gabungan.buat(db, "multi_bahaya", [ph, pb], 10)
    rinci = db.execute("SELECT rincian FROM analisis.profil_bangunan WHERE gabungan_id = %s AND id_bangunan = %s", (g, bid)).fetchone()[0]
    assert next(r["kelas"] for r in rinci if r["bahaya"] == "karhutla") == ["Rendah"]


def test_ukuran_per_objek_disimpan_saat_proses(db):
    h, _ = lapisan(db, "h", [kotak(0, 0, 100, 200), kotak(100, 0, 200, 200)])
    t, ids = lapisan(db, "t", [kotak(90, 90, 110, 100)], kategori="lainnya")  # kena dua fitur
    g, gid = lapisan(db, "g", [f"LINESTRING({X-100} {Y+50},{X+300} {Y+50})"], jenis="garis", kategori="jaringan")  # garis kena dua fitur
    pid, pg = jalankan(db, h, t), jalankan(db, h, g)
    assert hitung.persen_per_target(db, pid) == {str(ids[0]): pytest.approx(100)}
    assert hitung.persen_per_target(db, pg) == {str(gid[0]): pytest.approx(50)}
    db.execute("UPDATE analisis.fitur SET geom = ST_Multi(ST_Translate(geom, 1000, 0)) WHERE id = %s", (ids[0],))  # data target berubah sesudahnya
    assert hitung.persen_per_target(db, pid) == {str(ids[0]): pytest.approx(100)}
    assert hitung.ringkasan(db, pid)["persen_minimal_ambang"] == 1


def test_gabungan_menolak_hash_target_berbeda(db):
    h, _ = lapisan(db, "h", BAHAYA, periode=2023)
    i, _ = lapisan(db, "i", BAHAYA, periode=2024)
    a, b = jalankan(db, h), jalankan(db, i)
    verifikasi(db, a, b)
    db.execute("UPDATE analisis.proses SET hash_target = repeat('0', 64) WHERE id = %s", (b,))
    with pytest.raises(hitung.Ditolak, match="data bangunan"):
        gabungan.buat(db, "deret_kejadian", [a, b], 10)


def test_ambang_menyaring_bangunan_dan_periode_parsial_ditandai(db):
    bid, x0, y0, x1, y1 = bangunan_contoh(db)
    penuh = rel(x0 - 50, y0 - 50, x1 + 50, y1 + 50)
    sebagian = rel(x0 - 50, y0 - 50, x0 + (x1 - x0) * 0.2, y1 + 50)  # hanya sisi kiri
    a, _ = lapisan(db, "a", [sebagian], periode=2023)
    b, _ = lapisan(db, "b", [penuh], periode=2026)
    db.execute("UPDATE analisis.lapisan SET periode_parsial = true, periode_label = 'awal 2026 (parsial)' WHERE id = %s", (b,))
    pa, pb = jalankan(db, a), jalankan(db, b)
    verifikasi(db, pa, pb)
    persen = hitung.persen_per_target(db, pa)[bid]
    assert 0 < persen < 50
    jumlah = lambda g: db.execute("SELECT jumlah, rincian FROM analisis.profil_bangunan WHERE gabungan_id = %s AND id_bangunan = %s", (g, bid)).fetchone()  # noqa: E731
    assert jumlah(gabungan.buat(db, "deret_kejadian", [pa, pb], persen - 1))[0] == 2
    n, rinci = jumlah(gabungan.buat(db, "deret_kejadian", [pa, pb], persen + 1))
    assert n == 1 and rinci[0]["periode"] == "awal 2026 (parsial)" and rinci[0]["parsial"] is True


@pytest.mark.parametrize("status", ["antre", "berjalan", "gagal"])
def test_ringkasan_proses_belum_selesai_tanpa_angka(db, status):
    h, _ = lapisan(db, "h", BAHAYA)
    pid = hitung.buat_proses(db, h, None)
    db.execute("UPDATE analisis.proses SET status = %s WHERE id = %s", (status, pid))
    assert hitung.ringkasan(db, pid) == {"status": status}


def test_celah_sempit_bukan_tepi_bahaya_tetapi_celah_lebar_tetap(db):
    for nama, celah, harap in (("mm", 0.001, "inti"), ("lebar", 0.5, "tepi")):
        h, _ = lapisan(db, "h" + nama, [kotak(0, 0, 100, 200), kotak(100 + celah, 0, 200, 200)])
        t, ids = lapisan(db, "t" + nama, [kotak(90, 90, 99, 100)], kategori="lainnya")  # 1 m dari celah
        pid = jalankan(db, h, t)
        assert db.execute("SELECT zona_keyakinan FROM analisis.hasil_objek WHERE proses_id = %s AND id_target = %s", (pid, str(ids[0]))).fetchone()[0] == harap


def test_gagal_setelah_hasil_ditulis_tidak_menyisakan_apa_pun(db, monkeypatch):
    h, _ = lapisan(db, "h", BAHAYA)
    t, _ = lapisan(db, "t", BAHAYA, kategori="lainnya")
    pid = hitung.buat_proses(db, h, t)
    terlihat = []

    def meledak(conn, *a):
        terlihat.append(conn.execute("SELECT count(*) FROM analisis.hasil WHERE proses_id = %s", (pid,)).fetchone()[0])
        raise RuntimeError("meledak")

    monkeypatch.setattr(hitung, "_peringatan", meledak)
    hitung.tugas(db, pid)
    assert terlihat == [1]  # sebagian tulisan memang sudah ada saat gagal
    assert db.execute("SELECT status, (SELECT count(*) FROM analisis.hasil WHERE proses_id = %s) FROM analisis.proses WHERE id = %s", (pid, pid)).fetchone() == ("gagal", 0)


def test_galat_sementara_tidak_membuat_proses_gagal(db, monkeypatch):
    import psycopg

    h, _ = lapisan(db, "h", BAHAYA)
    db.execute("DELETE FROM analisis.antrean")
    pid = hitung.buat_proses(db, h, None)
    monkeypatch.setattr(hitung, "hitung_proses", lambda c, p: (_ for _ in ()).throw(psycopg.errors.DeadlockDetected("deadlock")))
    tugas = {"hitung": antrean.penanganan()["hitung"]}
    status = lambda: db.execute("SELECT (SELECT status FROM analisis.proses WHERE id = %s), status FROM analisis.antrean", (pid,)).fetchone()  # noqa: E731
    antrean.satu(db, tugas, simpan=False)
    assert status() == ("antre", "antre")
    for _ in range(2):
        db.execute("UPDATE analisis.antrean SET jalankan_setelah = NULL")
        antrean.satu(db, tugas, simpan=False)
    assert status() == ("gagal", "gagal")
