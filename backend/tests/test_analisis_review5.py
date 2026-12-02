"""Perbaikan review Tahap 5. PostGIS dev; semua tulisan di-rollback."""

import csv
import io

import psycopg
import pytest

from test_analisis_api import ADMIN, dua_proses_terverifikasi, kerjakan, klien, status  # noqa: F401 — klien = fixture
from test_analisis_tahap3 import BAHAYA, db, jalankan, kotak, lapisan, titik, versi  # noqa: F401 — db = fixture
from test_analisis_tahap5 import bangunan_contoh

from app.analisis import admin, antrean, gabungan, hitung


def separuh(db):  # noqa: F811
    """Bahaya yang hanya menutup sebagian kecil tapak satu bangunan: bersinggungan, di bawah ambang besar."""
    bid, x0, y0, x1, y1 = db.execute("SELECT id, ST_XMin(footprint), ST_YMin(footprint), ST_XMax(footprint), ST_YMax(footprint) FROM core.bangunan "
                                     "WHERE footprint IS NOT NULL ORDER BY id LIMIT 1").fetchone()
    X, Y = 700000, 20000
    return bid, [kotak(x0 - X - 20, y0 - Y - 20, x0 - X + (x1 - x0) * 0.3, y1 - Y + 20)]


@pytest.mark.parametrize("ambang", [1, 10, 25, 50])
def test_t1_semua_bersinggungan_ada_di_warna_objek_csv(klien, db, ambang):  # noqa: F811
    _, geom = separuh(db)
    h, _ = lapisan(db, "h", geom)
    pid = jalankan(db, h)
    admin.verifikasi_proses(db, pid, "a")
    kena = {r[0] for r in db.execute("SELECT id_target FROM analisis.hasil_objek WHERE proses_id = %s AND zona_keyakinan <> 'sekitar'", (pid,))}
    assert db.execute("SELECT count(*) FROM analisis.hasil_objek WHERE proses_id = %s AND zona_keyakinan <> 'sekitar' AND persen < 50", (pid,)).fetchone()[0]
    warna = klien.get(f"/api/analisis/proses/{pid}/warna?ambang={ambang}").json()["objek"]
    assert kena <= warna.keys()
    objek = klien.get(f"/api/analisis/proses/{pid}/objek?ambang={ambang}").json()["objek"]
    assert kena <= {o["id"] for o in objek}
    assert all(o["di_atas_ambang"] == (o["persen"] >= ambang - 1e-9) for o in objek if o["zona"] != "sekitar")
    baris = {r["id"] for r in csv.DictReader(io.StringIO(klien.get(f"/api/analisis/proses/{pid}/csv?ambang={ambang}").text))}
    assert kena <= baris


def test_t1_warna_gabungan_memuat_yang_di_bawah_ambang(klien, db):  # noqa: F811
    bid, geom = separuh(db)
    a, _ = lapisan(db, "a", geom, periode=2023)
    b, _ = lapisan(db, "b", geom, periode=2024)
    ids = [jalankan(db, a), jalankan(db, b)]
    for i in ids:
        admin.verifikasi_proses(db, i, "a")
    g = gabungan.buat(db, "deret_kejadian", ids, 90)
    admin.verifikasi_gabungan(db, g, "a")
    r = klien.get(f"/api/analisis/gabungan/{g}/warna").json()
    assert bid not in r["objek"] and bid in r["di_bawah_ambang"] and r["ambang"] == 90


KOLOM = {"sumber", "periode", "periode_parsial", "skala", "waktu_ambil", "waktu_hitung", "status", "catatan", "catatan_publik"}


def test_s3_csv_proses_dan_gabungan_memuat_keterangan(klien, db):  # noqa: F811
    bid, geom = separuh(db)
    a, _ = lapisan(db, "Banjir A", geom, periode=2023)
    b, _ = lapisan(db, "Banjir B", geom, periode=2024)
    db.execute("UPDATE analisis.lapisan SET catatan_publik = 'catatan uji', periode_parsial = true WHERE id = %s", (a,))
    ids = [jalankan(db, a), jalankan(db, b)]
    for i in ids:
        admin.verifikasi_proses(db, i, "a")
    g = gabungan.buat(db, "deret_kejadian", ids, 1)
    admin.verifikasi_gabungan(db, g, "a")
    for url, nama in ((f"/proses/{ids[0]}/csv", "Banjir A"), (f"/gabungan/{g}/csv", "Banjir B")):
        baris = next(r for r in csv.DictReader(io.StringIO(klien.get("/api/analisis" + url).text)) if r["id"] == bid)
        assert KOLOM <= baris.keys(), KOLOM - baris.keys()
        assert nama in baris["sumber"] and "2023" in baris["periode"] and "25000" in baris["skala"] and "indikatif" in baris["catatan"]
        assert "catatan uji" in baris["catatan_publik"] and "True" in baris["periode_parsial"] and baris["status"] == "terverifikasi"


@pytest.mark.parametrize("cara", ["arsipkan_gabungan", "arsipkan_proses", "lapisan"])
def test_s4_gabungan_diarsipkan_sedang_diperbarui(klien, db, cara):  # noqa: F811
    h, _, a, _, g = dua_proses_terverifikasi(db)
    {"arsipkan_gabungan": lambda: admin.arsipkan_gabungan(db, g), "arsipkan_proses": lambda: admin.arsipkan_proses(db, a),
     "lapisan": lambda: admin.arsipkan_lapisan(db, h)}[cara]()
    harap = {"id": g, "status": "sedang diperbarui", "jenis": "deret_kejadian"}
    for x in ("ringkasan", "warna", "csv"):
        assert klien.get(f"/api/analisis/gabungan/{g}/{x}").json() == harap, x
    assert harap in klien.get("/api/analisis/gabungan").json()["gabungan"]


def test_s4_gabungan_yang_tak_pernah_publik_tetap_tersembunyi(klien, db):  # noqa: F811
    _, _, a, b, _ = dua_proses_terverifikasi(db)
    draf = gabungan.buat(db, "deret_kejadian", [a, b], 25)
    admin.arsipkan_gabungan(db, draf)
    assert klien.get(f"/api/analisis/gabungan/{draf}/ringkasan").status_code == 404
    assert draf not in [x["id"] for x in klien.get("/api/analisis/gabungan").json()["gabungan"]]


def test_pengganti_terverifikasi_ditunjuk(klien, db):  # noqa: F811
    h, _, a, b, g = dua_proses_terverifikasi(db)
    baru = jalankan(db, h)
    admin.verifikasi_proses(db, baru, "a")
    assert klien.get(f"/api/analisis/proses/{a}/ringkasan").json()["pengganti"] == baru
    assert "pengganti" not in klien.get(f"/api/analisis/gabungan/{g}/ringkasan").json()
    g2 = gabungan.buat(db, "deret_kejadian", [baru, b], 10)
    admin.verifikasi_gabungan(db, g2, "a")
    assert klien.get(f"/api/analisis/gabungan/{g}/ringkasan").json()["pengganti"] == g2
    assert g not in [x["id"] for x in klien.get("/api/analisis/gabungan").json()["gabungan"]]


def test_s5_api_gabungan_hanya_rentang_dan_status(klien, db):  # noqa: F811
    _, _, _, _, g = dua_proses_terverifikasi(db)
    r = klien.get(f"/api/analisis/gabungan/{g}/ringkasan").json()
    assert r["status"] == "terverifikasi" and "rentang" in r and not {"per_jumlah", "matriks"} & r.keys()


def test_penarikan_tidak_pernah_diantrekan(klien, db, monkeypatch):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    pid = jalankan(db, h)

    def terkunci(*a):
        raise psycopg.errors.LockNotAvailable("terkunci")

    monkeypatch.setattr(admin, "arsipkan_proses", terkunci)
    r = klien.post(f"/api/analisis/proses/{pid}/arsipkan", headers=ADMIN)
    assert r.status_code == 503
    assert not db.execute("SELECT count(*) FROM analisis.antrean WHERE jenis_tugas = 'admin'").fetchone()[0]


def test_arsip_lapisan_menarik_yang_bebas_seketika_dan_mengantrekan_yang_terkunci(db, monkeypatch):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    publik = jalankan(db, h)
    admin.verifikasi_proses(db, publik, "a")
    dihitung = hitung.buat_proses(db, h, None)
    db.execute("DELETE FROM analisis.antrean")
    monkeypatch.setattr(admin, "_bebas", lambda conn, ids: [i for i in ids if i != dihitung])  # baris dikunci pekerja
    admin.arsipkan_lapisan(db, h)
    assert (status(db, "proses", publik), status(db, "proses", dihitung)) == ("diarsipkan", "antre")
    antrean.tambah(db, "hitung", {"proses_id": 999999999})  # antre lebih dulu daripada apa pun sesudahnya
    urut = []
    tugas = {"admin": lambda c, p: urut.append("admin"), "hitung": lambda c, p: urut.append("hitung")}
    while antrean.satu(db, tugas, simpan=False):
        pass
    assert urut == ["admin", "hitung"]  # pengarsipan didahulukan
    kerjakan(db)


def test_fasilitas_di_tepi_tidak_pasti(klien, db):  # noqa: F811
    bid, x, y = bangunan_contoh(db)
    rx, ry = x - 700000, y - 20000
    h, _ = lapisan(db, "h", [kotak(rx - 100, ry - 100, rx + 100, ry + 100)])  # toleransi 12,5 m
    f, _ = lapisan(db, "f", [titik(rx, ry), titik(rx + 95, ry), titik(rx + 108, ry)], jenis="titik", kategori="fasilitas", sub="kesehatan", sifat=None, skala=5000)
    pid = jalankan(db, h, f)
    admin.verifikasi_proses(db, pid, "a")
    objek = sorted(klien.get(f"/api/analisis/proses/{pid}/objek").json()["objek"], key=lambda o: o["lon"])
    assert [o["di_tepi"] for o in objek] == [False, True, True]


# --- review kedua ----------------------------------------------------------------------
def test_csv_proses_memuat_catatan_target_dan_ya_tidak(klien, db):  # noqa: F811
    bid, geom = separuh(db)
    h, _ = lapisan(db, "h", geom)
    t, _ = lapisan(db, "t", [kotak(90, 90, 100, 100)], kategori="lainnya")
    db.execute("UPDATE analisis.lapisan SET catatan_publik = 'catatan sasaran' WHERE id = %s", (t,))
    pid = jalankan(db, h, t)
    admin.verifikasi_proses(db, pid, "a")
    kepala = klien.get(f"/api/analisis/proses/{pid}/csv").text.splitlines()[0]
    assert kepala.endswith("catatan,catatan_publik,catatan_publik_target")
    bangunan = jalankan(db, h)
    admin.verifikasi_proses(db, bangunan, "a")
    for ambang, harap in ((1, "ya"), (90, "tidak")):
        baris = {r["id"]: r for r in csv.DictReader(io.StringIO(klien.get(f"/api/analisis/proses/{bangunan}/csv?ambang={ambang}").text))}
        assert baris[bid]["di_atas_ambang"] == harap
        assert {r["di_atas_ambang"] for r in baris.values() if r["zona"] == "sekitar"} <= {""}
        assert {r["di_atas_ambang"] for r in baris.values() if r["zona"] != "sekitar"} <= {"ya", "tidak"}


def test_di_tepi_memakai_geometri_lebur_per_kelas(klien, db):  # noqa: F811
    # kelas a: -100..100; kelas b: 8..200 (tumpang tindih). Toleransi 12,5 m.
    h, _ = lapisan(db, "h", [kotak(-100, -100, 100, 100), kotak(8, -100, 200, 100)], sifat="zona", sub="longsor", berkelas=True,
                   pemetaan={"kode": {"a": "rendah", "b": "tinggi"}, "sumber_konfirmasi": "uji", "tanggal": "2026-11-29"}, atribut=[{"k": "a"}, {"k": "b"}])
    letak = [0, 95, -95, 195]  # jauh di dalam a (dekat tepi b); jauh di dalam b (dekat tepi a); tepi a saja; tepi b saja
    f, ids = lapisan(db, "f", [titik(x, 0) for x in letak], jenis="titik", kategori="fasilitas", sub="kesehatan", sifat=None, skala=5000)
    pid = jalankan(db, h, f)
    admin.verifikasi_proses(db, pid, "a")
    objek = {o["id"]: o["di_tepi"] for o in klien.get(f"/api/analisis/proses/{pid}/objek").json()["objek"]}
    assert [objek[str(i)] for i in ids] == [False, False, True, True]


def test_di_tepi_tepi_bersama_satu_kelas_bukan_tepi(klien, db):  # noqa: F811
    h, _ = lapisan(db, "h", [kotak(-100, -100, 0, 100), kotak(0, -100, 100, 100)])
    f, _ = lapisan(db, "f", [titik(0, 0)], jenis="titik", kategori="fasilitas", sub="kesehatan", sifat=None, skala=5000)
    pid = jalankan(db, h, f)
    admin.verifikasi_proses(db, pid, "a")
    assert [o["di_tepi"] for o in klien.get(f"/api/analisis/proses/{pid}/objek").json()["objek"]] == [False]


# --- terbitkan lagi ---------------------------------------------------------------------
def terbit_lalu_tarik(db):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    pid = jalankan(db, h)
    admin.verifikasi_proses(db, pid, "a")
    admin.arsipkan_proses(db, pid)
    return h, pid


def test_hasil_yang_ditarik_sendiri_bisa_diterbitkan_lagi(klien, db):  # noqa: F811
    _, pid = terbit_lalu_tarik(db)
    assert [x["ditarik_manual"] for x in klien.get("/api/analisis/proses", headers=ADMIN).json()["proses"] if x["id"] == pid] == [True]
    assert klien.post(f"/api/analisis/proses/{pid}/verifikasi", json={"oleh": "a"}, headers=ADMIN).status_code == 200
    r = klien.get(f"/api/analisis/proses/{pid}/ringkasan").json()
    assert r["status"] == "terverifikasi" and "ditarik_manual" not in r


@pytest.mark.parametrize("sebab", ["pengaturan_berubah", "digantikan", "draf_dibuang", "data_baru"])
def test_arsip_lain_tidak_bisa_diterbitkan_lagi(klien, db, sebab):  # noqa: F811
    if sebab == "draf_dibuang":
        h, _ = lapisan(db, "h", BAHAYA)
        pid = jalankan(db, h)
        admin.arsipkan_proses(db, pid)
    else:
        h, pid = terbit_lalu_tarik(db)
    if sebab == "pengaturan_berubah":
        admin.arsipkan_lapisan(db, h)
    elif sebab == "digantikan":
        admin.verifikasi_proses(db, pid, "a")
        admin.verifikasi_proses(db, jalankan(db, h), "a")
    elif sebab == "data_baru":
        versi(db, h, [kotak(0, 0, 300, 300)])
    assert klien.post(f"/api/analisis/proses/{pid}/verifikasi", json={"oleh": "a"}, headers=ADMIN).status_code == 422
    assert status(db, "proses", pid) == "diarsipkan"


# --- hapus hasil (aturan diubah pemilik 2026-11-29) -------------------------------------
def sisa(db, pid):  # noqa: F811
    return sum(db.execute(f"SELECT count(*) FROM analisis.{t} WHERE {k} = %s", (pid,)).fetchone()[0]
               for t, k in (("proses", "id"), ("hasil", "proses_id"), ("hasil_objek", "proses_id"), ("ringkasan", "proses_id")))


def test_hapus_hasil_beserta_turunannya(klien, db):  # noqa: F811
    _, _, a, b, g = dua_proses_terverifikasi(db)
    db.execute("UPDATE analisis.proses SET menggantikan_proses_id = %s WHERE id = %s", (a, b))
    admin.arsipkan_proses(db, a)
    assert sisa(db, a) > 0
    r = klien.delete(f"/api/analisis/proses/{a}", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert sisa(db, a) == 0 and status(db, "proses", b) == "terverifikasi"
    assert not db.execute("SELECT 1 FROM analisis.gabungan WHERE id = %s", (g,)).fetchone()
    assert not db.execute("SELECT 1 FROM analisis.profil_bangunan WHERE gabungan_id = %s", (g,)).fetchone()
    assert klien.get(f"/api/analisis/proses/{a}/ringkasan").status_code == 404
    assert klien.delete(f"/api/analisis/proses/{a}", headers=ADMIN).status_code == 422


@pytest.mark.parametrize("keadaan, boleh", [("draf", True), ("gagal", True), ("diarsipkan", True), ("terverifikasi", False), ("antre", False), ("berjalan", False)])
def test_hapus_hanya_yang_tidak_sedang_terbit_atau_dihitung(klien, db, keadaan, boleh):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    pid = jalankan(db, h)
    db.execute("UPDATE analisis.proses SET status = %s WHERE id = %s", (keadaan, pid))
    assert klien.delete(f"/api/analisis/proses/{pid}", headers=ADMIN).status_code == (200 if boleh else 422)
    assert (sisa(db, pid) == 0) is boleh


# --- panel admin sederhana ---------------------------------------------------------------
def test_sinkron_dan_cek_mengembalikan_tugas_dan_gagal_terlihat(klien, db):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    for r in (klien.post("/api/analisis/katalog/sinkron", headers=ADMIN), klien.post(f"/api/analisis/lapisan/{h}/cek-pembaruan", json={"paksa": True}, headers=ADMIN)):
        assert r.status_code == 202 and klien.get(f"/api/analisis/antrean/{r.json()['tugas_id']}", headers=ADMIN).json()["status"] == "antre"
    admin_ = lambda: next(x for x in klien.get("/api/analisis/lapisan", headers=ADMIN).json()["lapisan"] if x["id"] == h)  # noqa: E731
    assert admin_()["gagal_id"] is None
    db.execute("INSERT INTO analisis.upaya_gagal (lapisan_id, alasan) VALUES (%s, 'uji')", (h,))
    assert admin_()["gagal_id"] and "gagal_id" not in next(x for x in klien.get("/api/analisis/lapisan").json()["lapisan"] if x["id"] == h)
