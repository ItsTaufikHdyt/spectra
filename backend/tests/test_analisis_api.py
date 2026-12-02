"""Uji Tahap 4 (API analisis) dan butir review yang dibawa. Tulisan di satu transaksi yang di-rollback (kecuali uji antrean_henti)."""

import logging
import threading
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from test_analisis_tahap3 import BAHAYA, db, jalankan, kotak, lapisan, titik, versi, verifikasi  # noqa: F401 — db = fixture

from app.analisis import admin, ambil, antrean, api, gabungan, hitung, kaitan, katalog
from app.main import app

TOKEN = "token-uji-rahasia-minimal-32-karakter"
ADMIN = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def klien(db, monkeypatch):  # noqa: F811
    @contextmanager
    def buka(admin_=True):
        with db.transaction():
            yield db

    monkeypatch.setattr(api, "buka", buka)
    monkeypatch.setenv("SPECTRA_ADMIN_TOKEN", TOKEN)
    db.execute("DELETE FROM analisis.antrean")
    return TestClient(app)


def kerjakan(db, *jenis):  # noqa: F811
    tugas = {j: antrean.penanganan()[j] for j in jenis}
    while antrean.satu(db, tugas, simpan=False):
        pass


def status(db, tabel, i):  # noqa: F811
    return db.execute(f"SELECT status FROM analisis.{tabel} WHERE id = %s", (i,)).fetchone()[0]


TULIS = [("post", "/katalog/sinkron", None), ("post", "/lapisan/1/cek-pembaruan", None), ("patch", "/lapisan/1", {"oleh": "x"}),
         ("post", "/versi/1/keputusan", {"oleh": "x", "terima": True}), ("post", "/proses", {"oleh": "x", "bahaya": 1}), ("get", "/proses/1/banding/2", None),
         ("post", "/proses/1/verifikasi", {"oleh": "x"}), ("post", "/proses/1/arsipkan", None),
         ("post", "/gabungan", {"jenis": "multi_bahaya", "proses_ids": [1, 2]}), ("post", "/gabungan/1/verifikasi", {"oleh": "x"}),
         ("post", "/gabungan/1/arsipkan", None), ("get", "/antrean", None), ("get", "/antrean/1", None), ("get", "/lapisan/1/pratinjau", None), ("delete", "/proses/1", None)]


def test_semua_rute_admin_diuji():
    assert len(api.tulis.routes) == len(TULIS)


@pytest.mark.parametrize("metode, url, body", TULIS)
def test_admin_401_403_503(klien, monkeypatch, metode, url, body, caplog):
    caplog.set_level(logging.DEBUG)
    panggil = lambda h: klien.request(metode, "/api/analisis" + url, json=body, headers=h)  # noqa: E731
    assert panggil({}).status_code == 401
    assert panggil({"Authorization": "Basic " + TOKEN}).status_code == 401
    r = panggil({"Authorization": "Bearer salah"})
    assert r.status_code == 403 and TOKEN not in r.text
    monkeypatch.setenv("SPECTRA_ADMIN_TOKEN", "")
    assert panggil(ADMIN).status_code == 503
    assert TOKEN not in caplog.text


def test_token_salah_di_endpoint_baca_403(klien):
    assert klien.get("/api/analisis/proses", headers={"Authorization": "Bearer salah"}).status_code == 403


def test_publik_tidak_melihat_draf(klien, db):  # noqa: F811
    h, _ = lapisan(db, "rahasia", BAHAYA, periode=2023)
    u, _ = lapisan(db, "usulan", BAHAYA, status="usulan")
    pid = jalankan(db, h)
    gid = db.execute("INSERT INTO analisis.gabungan (jenis, judul, proses_ids, ambang) VALUES ('multi_bahaya', 'g', %s, 10) RETURNING id", ([pid],)).fetchone()[0]
    jalur = [f"/proses/{pid}/{x}" for x in ("ringkasan", "objek", "warna", "csv")] + [f"/gabungan/{gid}/{x}" for x in ("ringkasan", "warna", "csv")]
    for url in jalur:
        assert klien.get("/api/analisis" + url).status_code == 404, url
        assert klien.get("/api/analisis" + url, headers=ADMIN).status_code == 200, url
    publik = lambda url, kunci: [x["id"] for x in klien.get("/api/analisis" + url).json()[kunci]]  # noqa: E731
    assert pid not in publik("/proses", "proses") and pid not in publik("/proses?status=draf", "proses") and gid not in publik("/gabungan", "gabungan")
    daftar = klien.get("/api/analisis/lapisan").json()["lapisan"]
    assert u not in [x["id"] for x in daftar] and h in [x["id"] for x in daftar]
    assert not {"diverifikasi_oleh", "pemetaan_atribut", "versi_ditahan_id"} & daftar[0].keys()
    assert u in [x["id"] for x in klien.get("/api/analisis/lapisan", headers=ADMIN).json()["lapisan"]]

    # setelah diverifikasi: tampil, tanpa nama admin; lapisan kembali usulan: hilang lagi
    assert klien.post(f"/api/analisis/proses/{pid}/verifikasi", json={"oleh": "Admin Uji"}, headers=ADMIN).status_code == 200
    r = klien.get(f"/api/analisis/proses/{pid}/ringkasan")
    assert r.status_code == 200 and "Admin Uji" not in r.text and r.json()["label"] == "Bangunan di area genangan tercatat (periode 2023)"
    assert pid in publik("/proses", "proses")
    db.execute("UPDATE analisis.lapisan SET status_kategori = 'usulan' WHERE id = %s", (h,))
    assert klien.get(f"/api/analisis/proses/{pid}/ringkasan").json().keys() == {"id", "status", "judul"}  # pernah publik: status saja, tanpa angka
    assert [x.keys() for x in klien.get("/api/analisis/proses").json()["proses"] if x["id"] == pid] == [{"id", "status", "judul"}]
    assert klien.get(f"/api/analisis/proses/{pid}/warna").status_code == 404


@pytest.mark.parametrize("keadaan", ["antre", "berjalan", "gagal"])
def test_ringkasan_belum_selesai_tidak_pernah_nol(klien, db, keadaan):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    pid = hitung.buat_proses(db, h, None)
    db.execute("UPDATE analisis.proses SET status = %s WHERE id = %s", (keadaan, pid))
    r = klien.get(f"/api/analisis/proses/{pid}/ringkasan", headers=ADMIN).json()
    angka = {"bersinggungan", "zona", "rentang", "wilayah", "luas_bahaya_m2"}
    assert r["status"] == keadaan and not angka & r.keys()
    assert klien.get(f"/api/analisis/proses/{pid}/ringkasan").status_code == 404
    for x in ("objek", "warna", "csv"):
        assert klien.get(f"/api/analisis/proses/{pid}/{x}", headers=ADMIN).status_code == 422
    db.execute("UPDATE analisis.proses SET status = 'diarsipkan' WHERE id = %s", (pid,))  # diarsipkan tanpa pernah dihitung
    assert not angka & klien.get(f"/api/analisis/proses/{pid}/ringkasan", headers=ADMIN).json().keys()


def test_penolakan_422_dan_masukan_tidak_sah(klien, db):  # noqa: F811
    post = lambda url, body: klien.post("/api/analisis" + url, json=body, headers=ADMIN)  # noqa: E731
    for nama, ubah, pesan in (("t", dict(jenis="titik"), "poligon"), ("u", dict(status="usulan"), "belum diverifikasi"),
                              ("z", dict(berkelas=True, sifat="zona"), "pemetaan kelas")):
        h, _ = lapisan(db, nama, [titik(0, 0)] if nama == "t" else BAHAYA, **ubah)
        r = post("/proses", {"bahaya": h, "oleh": "a"})
        assert r.status_code == 422 and pesan in r.json()["detail"], r.text
    assert post("/proses", {"bahaya": 2**40, "oleh": "a"}).status_code == 422
    assert post("/proses", {"bahaya": 999999, "oleh": "a"}).status_code == 422
    assert post("/proses", {"bahaya": h, "oleh": "  "}).status_code == 422
    assert post("/proses/999999/verifikasi", {"oleh": "a"}).status_code == 422
    assert klien.get(f"/api/analisis/proses/{2**40}/ringkasan").status_code == 422
    assert klien.get("/api/analisis/proses/999999/ringkasan").status_code == 404
    assert klien.get("/api/analisis/proses/1/ringkasan?ambang=7").status_code == 422
    assert klien.get("/api/analisis/bangunan/1;drop").status_code == 422
    assert klien.get("/api/analisis/bangunan/BTG-BLD-999999").status_code == 404
    assert klien.get("/api/analisis/lapisan?kategori=%00").status_code == 422
    patch = lambda body: klien.patch(f"/api/analisis/lapisan/{h}", json={"oleh": "a", **body}, headers=ADMIN)  # noqa: E731
    assert patch({"status_kategori": "terverifikasi"}).status_code == 422
    assert patch({"kategori": None}).status_code == 422
    assert patch({"periode_mulai": "2025-01-01", "periode_selesai": "2024-01-01"}).status_code == 422


def test_patch_membatalkan_verifikasi_dan_memetakan_kelas(klien, db):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA, sifat="zona", berkelas=True, status="usulan", atribut=[{"k": "Sedang"}])
    patch = lambda body: klien.patch(f"/api/analisis/lapisan/{h}", json={"oleh": "a", **body}, headers=ADMIN)  # noqa: E731
    assert patch({"pemetaan_kelas": {"kode": {"Rendah": "rendah"}, "sumber_konfirmasi": "s"}}).status_code == 422
    r = patch({"pemetaan_kelas": {"kode": {"Sedang": "sedang"}, "sumber_konfirmasi": "s"}, "verifikasi": True})
    assert r.json() == {"id": h, "status_kategori": "terverifikasi"}, r.text
    assert patch({"skala": 10000}).json()["status_kategori"] == "usulan"
    assert db.execute("SELECT sumber_skala, diverifikasi_oleh FROM analisis.lapisan WHERE id = %s", (h,)).fetchone() == ("admin", None)


def test_alur_proses_gabungan_dan_bangunan(klien, db):  # noqa: F811
    bid, x, y = db.execute("SELECT id, ST_X(pusat_footprint), ST_Y(pusat_footprint) FROM core.bangunan WHERE footprint IS NOT NULL ORDER BY id LIMIT 1").fetchone()
    X, Y = 700000, 20000
    sekitar = [kotak(x - X - 30, y - Y - 30, x - X + 30, y - Y + 30)]
    a, _ = lapisan(db, "a", sekitar, periode=2023)
    b, _ = lapisan(db, "b", sekitar, periode=2024)
    post = lambda url, body=None: klien.post("/api/analisis" + url, json=body, headers=ADMIN)  # noqa: E731
    ids = []
    for h in (a, b):
        r = post("/proses", {"bahaya": h, "oleh": "a"})
        assert r.status_code == 202 and r.json()["status"] == "antre"
        ids.append(r.json()["id"])
    assert post("/gabungan", {"jenis": "deret_kejadian", "proses_ids": ids}).status_code == 422  # belum terverifikasi
    kerjakan(db, "hitung")
    # basis data dev bisa berisi hasil terbit sungguhan: lihat hanya lapisan uji
    punya_uji = lambda: [e["proses_id"] for e in klien.get(f"/api/analisis/bangunan/{bid}").json()["bahaya"] if e["lapisan"] in ("a", "b")]  # noqa: E731
    assert punya_uji() == []
    for i in ids:
        assert post(f"/proses/{i}/verifikasi", {"oleh": "a"}).status_code == 200
        assert post(f"/proses/{i}/verifikasi", {"oleh": "a"}).status_code == 422
    assert punya_uji() == ids
    assert klien.get(f"/api/analisis/proses/{ids[0]}/warna").json()["objek"][bid][0] == "inti"
    o = klien.get(f"/api/analisis/proses/{ids[0]}/objek").json()
    assert o["total"] >= 1 and bid in [r["id"] for r in o["objek"]]
    assert klien.get(f"/api/analisis/proses/{ids[0]}/objek?halaman=99").json()["objek"] == []
    assert klien.get(f"/api/analisis/proses/{ids[0]}/objek?kelurahan=tidak-ada").json()["total"] == 0
    teks = klien.get(f"/api/analisis/proses/{ids[0]}/csv").text
    assert teks.startswith("id,zona,persen") and bid in teks
    banding = klien.get(f"/api/analisis/proses/{ids[0]}/banding/{ids[0]}", headers=ADMIN).json()
    assert banding["masuk"] == banding["keluar"] == []
    assert klien.get(f"/api/analisis/proses/{ids[1]}/banding/{ids[0]}", headers=ADMIN).status_code == 422  # lapisan berbeda

    assert post("/gabungan", {"jenis": "deret_kejadian", "proses_ids": ids}).status_code == 202
    kerjakan(db, "gabungan")
    gid = db.execute("SELECT max(id) FROM analisis.gabungan").fetchone()[0]
    assert klien.get(f"/api/analisis/gabungan/{gid}/warna").status_code == 404
    assert post(f"/gabungan/{gid}/verifikasi", {"oleh": "a"}).status_code == 200
    assert klien.get(f"/api/analisis/gabungan/{gid}/warna").json()["objek"][bid] == 2
    r = klien.get(f"/api/analisis/gabungan/{gid}/ringkasan").json()
    assert r["rentang"]["minimal"][-1]["nilai"] >= 1 and r["rentang"]["kombinasi"]
    assert bid in klien.get(f"/api/analisis/gabungan/{gid}/csv").text
    assert post(f"/proses/{ids[0]}/arsipkan").status_code == 200  # ditarik: gabungannya ikut hilang
    assert klien.get(f"/api/analisis/gabungan/{gid}/warna").json()["status"] == "sedang diperbarui"
    assert klien.get(f"/api/analisis/proses/{ids[0]}/warna").status_code == 404
    assert post(f"/gabungan/{gid}/arsipkan").status_code == 422  # sudah diarsipkan


def test_endpoint_antrean_dan_keputusan(klien, db):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    assert klien.post("/api/analisis/katalog/sinkron", headers=ADMIN).status_code == 202
    assert klien.post(f"/api/analisis/lapisan/{h}/cek-pembaruan", json={"paksa": True}, headers=ADMIN).status_code == 202
    assert klien.post("/api/analisis/lapisan/999999/cek-pembaruan", headers=ADMIN).status_code == 404
    assert klien.post("/api/analisis/versi/999999/keputusan", json={"oleh": "a", "terima": True}, headers=ADMIN).status_code == 422
    isi = klien.get("/api/analisis/antrean", headers=ADMIN).json()["antrean"]
    assert [(x["jenis_tugas"], x["parameter"]) for x in isi] == [("cek", {"lapisan_id": h, "paksa": True}), ("sinkron", {})]


def test_csv_menetralkan_rumus():
    assert api._aman("=1+1") == "'=1+1" and api._aman(["a", "b"]) == "a;b" and api._aman(-1.5) == -1.5


def test_ringkasan_per_wilayah_dan_ambang(db):  # noqa: F811
    db.execute("UPDATE analisis.lapisan SET status_kategori = 'terverifikasi' WHERE type_name LIKE 'geonode:batas_administrasi_%%'")
    kaitan.susun_wilayah(db)
    if hitung._versi_wilayah(db) is None:
        pytest.skip("batas wilayah belum terambil di dev")
    x, y = db.execute("SELECT ST_X(pusat_footprint), ST_Y(pusat_footprint) FROM core.bangunan WHERE footprint IS NOT NULL ORDER BY id LIMIT 1").fetchone()
    h, _ = lapisan(db, "h", [kotak(x - 700000 - 200, y - 20000 - 200, x - 700000 + 200, y - 20000 + 200)])
    pid = jalankan(db, h)
    for ambang in hitung.AMBANG:
        s = hitung.ringkasan(db, pid, ambang=ambang)
        langsung = db.execute("SELECT count(*) FROM analisis.hasil_objek WHERE proses_id = %s AND zona_keyakinan <> 'sekitar' AND persen >= %s", (pid, ambang)).fetchone()[0]
        assert s["persen_minimal_ambang"] == langsung > 0
        for tingkat in ("kecamatan", "kelurahan", "rt"):
            for k in ("bersinggungan", "pusat_di_dalam", "persen_minimal_ambang"):
                assert sum(w[k] for w in s["wilayah"][tingkat]) == s[k], (tingkat, k)
    assert s["luas_bahaya_m2"] == pytest.approx(160000) and s["luas_objek_terdampak_m2"] > 0


# --- butir review yang dibawa --------------------------------------------------------
def test_ganti_type_name_membatalkan_verifikasi(db):  # noqa: F811
    rek = lambda tn: lambda: [{"id": "uji-ganti", "judul": "J", "abstrak": None, "layer": [tn], "date_stamp": "2026-01-01"}]  # noqa: E731
    crs = lambda: {"geonode:x_ar_25k": "EPSG:4326", "geonode:x_ar_5k": "EPSG:4326"}  # noqa: E731
    skema = lambda tn: [{"type": "gml:MultiSurfacePropertyType"}]  # noqa: E731
    sinkron = lambda tn: katalog.sinkron(db, rekaman=rek(tn), crs=crs, skema=skema)  # noqa: E731
    sinkron("geonode:x_ar_25k")
    lid = db.execute("SELECT id FROM analisis.lapisan WHERE csw_identifier = 'uji-ganti'").fetchone()[0]
    admin.verifikasi_kategori(db, lid, "a")
    versi(db, lid, BAHAYA)
    db.execute("UPDATE analisis.versi_lapisan SET tanggal_rekaman_csw = '2026-01-01' WHERE lapisan_id = %s", (lid,))
    sinkron("geonode:x_ar_5k")
    assert db.execute("SELECT status_kategori, diverifikasi_oleh, skala, sumber_skala FROM analisis.lapisan WHERE id = %s", (lid,)).fetchone() == ("usulan", None, 5000, "nama_layer")
    # L7: isi layer lama tidak boleh dipakai; cek berikutnya mengunduh ulang walau tanggal CSW sama
    assert ambil.versi_aktif(db, lid) is None and ambil._terakhir(db, lid) is None


def test_pengganti_tidak_berlipat_dan_memicu_gabungan(db):  # noqa: F811
    db.execute("DELETE FROM analisis.antrean")
    h, _ = lapisan(db, "h", BAHAYA, periode=2023)
    i, _ = lapisan(db, "i", BAHAYA, periode=2024)
    lama, lain = jalankan(db, h), jalankan(db, i)
    verifikasi(db, lama, lain)
    gabungan.buat(db, "deret_kejadian", [lama, lain], 10)

    def baru(lebar):
        versi(db, h, [kotak(0, 0, lebar, 200)])
        ambil._lanjutan(db, h, db.execute("SELECT max(id) FROM analisis.versi_lapisan WHERE lapisan_id = %s", (h,)).fetchone()[0])
        return db.execute("SELECT max(id) FROM analisis.proses WHERE menggantikan_proses_id = %s", (lama,)).fetchone()[0]

    pertama, kedua = baru(300), baru(400)
    assert (status(db, "proses", pertama), status(db, "proses", kedua), status(db, "proses", lama)) == ("diarsipkan", "antre", "terverifikasi")
    kerjakan(db, "hitung")
    assert status(db, "proses", pertama) == "diarsipkan" and status(db, "proses", kedua) == "draf"
    admin.verifikasi_proses(db, kedua, "a")
    assert status(db, "proses", lama) == "diarsipkan"
    assert db.execute("SELECT parameter->'proses_ids' FROM analisis.antrean WHERE jenis_tugas = 'gabungan'").fetchone()[0] == [kedua, lain]
    kerjakan(db, "gabungan")
    assert db.execute("SELECT count(*) FROM analisis.gabungan WHERE %s = ANY(proses_ids)", (kedua,)).fetchone()[0] == 1


@pytest.mark.parametrize("a, b, pesan", [
    (("2019–2020", "2019-01-01", "2020-12-31"), ("2020", "2020-01-01", "2020-12-31"), "tumpang tindih"),
    (("awal 2026", "2026-01-01", None), ("2026", "2026-06-01", "2026-12-31"), "tumpang tindih"),
    (("2023", "2023-01-01", "2023-12-31"), (None, "2024-01-01", "2024-12-31"), "Periode belum diisi"),
    (("2023", "2023-01-01", "2023-12-31"), ("tanpa tanggal", None, None), "Periode belum diisi"),
])
def test_deret_menolak_periode(db, a, b, pesan):  # noqa: F811
    ids = []
    for n, (label, mulai, selesai) in enumerate((a, b)):
        h, _ = lapisan(db, f"p{n}", BAHAYA)
        db.execute("UPDATE analisis.lapisan SET periode_label = %s, periode_mulai = %s, periode_selesai = %s WHERE id = %s", (label, mulai, selesai, h))
        ids.append(jalankan(db, h))
    verifikasi(db, *ids)
    with pytest.raises(hitung.Ditolak, match=pesan):
        gabungan.buat(db, "deret_kejadian", ids, 10)


@pytest.mark.parametrize("keadaan", ["usulan", "kosong"])
def test_cakupan_tanpa_batas_terverifikasi_dilewati(db, keadaan):  # noqa: F811
    db.execute("UPDATE analisis.lapisan SET status_kategori = 'usulan' WHERE kategori = 'wilayah'")
    if keadaan == "kosong":
        w, _ = lapisan(db, "batas", [], kategori="wilayah")
        db.execute("UPDATE analisis.lapisan SET type_name = 'geonode:batas_administrasi_kelurahan_uji' WHERE id = %s", (w,))
    h, _ = lapisan(db, "h", BAHAYA)
    pid = jalankan(db, h)
    st, p = db.execute("SELECT status, peringatan FROM analisis.proses WHERE id = %s", (pid,)).fetchone()
    p = " ".join(p)
    assert st == "draf" and "pemeriksaan cakupan dilewati" in p and "beda periode belum aktif" in p


def test_jarak_ke_tepi_terhadap_geometri_lebur_per_kelas(db):  # noqa: F811
    h, _ = lapisan(db, "h", [kotak(0, 0, 100, 200), kotak(100, 0, 200, 200)])
    t, ids = lapisan(db, "t", [titik(99, 100)], jenis="titik", kategori="fasilitas")
    pid = jalankan(db, h, t)
    jarak = [r[0] for r in db.execute("SELECT jarak_ke_tepi_m FROM analisis.hasil WHERE proses_id = %s", (pid,)).fetchall()]
    assert jarak == [pytest.approx(-99, abs=0.01)] * 2  # tepi bersama (1 m) bukan tepi bahaya
    assert db.execute("SELECT zona_keyakinan FROM analisis.hasil_objek WHERE proses_id = %s AND id_target = %s", (pid, str(ids[0]))).fetchone()[0] == "inti"
    assert hitung.ringkasan(db, pid)["persen_minimal_ambang"] is None


# --- antrean: penghentian normal -----------------------------------------------------
def test_interupsi_cli_tidak_dihitung_percobaan(db):  # noqa: F811
    db.execute("DELETE FROM analisis.antrean")
    antrean.tambah(db, "uji", {})

    def putus(c, p):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        antrean.satu(db, {"uji": putus}, simpan=False)
    assert db.execute("SELECT status, percobaan FROM analisis.antrean").fetchone() == ("antre", 0)


def test_hentikan_mengembalikan_tugas_berjalan():
    from koneksi import buka_koneksi

    try:
        cek = buka_koneksi(autocommit=True)
    except Exception as err:  # noqa: BLE001
        pytest.skip(f"PostGIS dev tidak tersedia: {type(err).__name__}")
    hapus = lambda: cek.execute("DELETE FROM analisis.antrean WHERE jenis_tugas = 'uji_henti'")  # noqa: E731
    hapus()
    antrean.tambah(cek, "uji_henti", {})
    mulai, stop = threading.Event(), threading.Event()

    def lama(c, p):
        mulai.set()
        c.execute("SELECT pg_sleep(30)")

    def pekerja():
        with buka_koneksi() as c:
            antrean.satu(c, {"uji_henti": lama})

    utas = threading.Thread(target=pekerja)
    utas.start()
    try:
        assert mulai.wait(10)
        threading.Event().wait(0.3)  # biarkan pg_sleep berjalan
        antrean.hentikan(stop)
        utas.join(10)
        assert stop.is_set() and not utas.is_alive()
        assert cek.execute("SELECT status, percobaan FROM analisis.antrean WHERE jenis_tugas = 'uji_henti'").fetchone() == ("antre", 0)
    finally:
        hapus()
        cek.close()
        antrean._dilepas = None


# --- perbaikan review Tahap 4: visibilitas dan konsistensi verifikasi ------------------
def dua_proses_terverifikasi(db):
    h, _ = lapisan(db, "h", BAHAYA, periode=2023)
    i, _ = lapisan(db, "i", BAHAYA, periode=2024)
    a, b = jalankan(db, h), jalankan(db, i)
    for p in (a, b):
        admin.verifikasi_proses(db, p, "a")
    g = gabungan.buat(db, "deret_kejadian", [a, b], 10)
    admin.verifikasi_gabungan(db, g, "a")
    return h, i, a, b, g


@pytest.mark.parametrize("ubah", [{"skala": 1000}, {"periode_label": "lain"}, {"subkategori": "lain"}])
def test_h1_ubah_lapisan_mengarsipkan_hasil_lama(klien, db, ubah):  # noqa: F811
    h, _, a, b, g = dua_proses_terverifikasi(db)
    r = klien.patch(f"/api/analisis/lapisan/{h}", json={"oleh": "a", "verifikasi": True, **ubah}, headers=ADMIN)
    assert r.status_code == 200, r.text
    assert (status(db, "proses", a), status(db, "gabungan", g), status(db, "proses", b)) == ("diarsipkan", "diarsipkan", "terverifikasi")
    assert klien.get(f"/api/analisis/proses/{a}/ringkasan").json().keys() == {"id", "status", "judul"}
    assert klien.get(f"/api/analisis/proses/{a}/warna").status_code == 404


def test_h1_verifikasi_tanpa_perubahan_tidak_mengarsipkan(klien, db):  # noqa: F811
    h, _, a, _, g = dua_proses_terverifikasi(db)
    r = klien.patch(f"/api/analisis/lapisan/{h}", json={"oleh": "a", "verifikasi": True, "skala": 25000}, headers=ADMIN)
    assert r.status_code == 200, r.text
    assert (status(db, "proses", a), status(db, "gabungan", g)) == ("terverifikasi", "terverifikasi")


def test_h1_ganti_pemetaan_kelas_lewat_cli_mengarsipkan(db):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA, sifat="zona", berkelas=True, status="usulan", atribut=[{"k": "Sedang"}])
    admin.petakan_kelas(db, h, {"Sedang": "sedang"}, "s", "a")
    admin.verifikasi_kategori(db, h, "a")
    pid = jalankan(db, h)
    admin.petakan_kelas(db, h, {"Sedang": "sedang"}, "sumber lain", "b")
    assert status(db, "proses", pid) == "draf"
    admin.petakan_kelas(db, h, {"Sedang": "tinggi"}, "s", "a")
    assert status(db, "proses", pid) == "diarsipkan"


@pytest.mark.parametrize("rt", [False, True])
def test_h2_nama_wilayah_hanya_bila_batas_terverifikasi(klien, db, rt):  # noqa: F811
    db.execute("UPDATE analisis.lapisan SET status_kategori = 'terverifikasi' WHERE type_name LIKE 'geonode:batas_administrasi_%%'")
    kaitan.susun_wilayah(db)
    if hitung._versi_wilayah(db) is None:
        pytest.skip("batas wilayah belum terambil di dev")
    x, y = db.execute("SELECT ST_X(pusat_footprint), ST_Y(pusat_footprint) FROM core.bangunan WHERE footprint IS NOT NULL ORDER BY id LIMIT 1").fetchone()
    h, _ = lapisan(db, "h", [kotak(x - 700000 - 200, y - 20000 - 200, x - 700000 + 200, y - 20000 + 200)])
    pid = jalankan(db, h)
    admin.verifikasi_proses(db, pid, "a")
    url = f"/api/analisis/proses/{pid}"
    kel = klien.get(url + "/objek").json()["objek"][0]["kelurahan"]
    assert kel and klien.get(url + "/ringkasan").json()["wilayah"]["rt"]
    awalan = "geonode:batas_administrasi_kelurahan_" + ("rt%%" if rt else "%%")
    kecuali = "" if rt else " AND l.type_name NOT LIKE 'geonode:batas_administrasi_kelurahan_rt%%'"
    db.execute(f"UPDATE analisis.lapisan l SET status_kategori = 'usulan' WHERE l.type_name LIKE '{awalan}'{kecuali}")
    w = klien.get(url + "/ringkasan").json()["wilayah"]
    o = klien.get(url + "/objek").json()["objek"][0]
    assert w["rt"] == [] and o["rt"] is None
    if rt:
        assert w["kelurahan"] and o["kelurahan"] == kel
    else:
        assert w["kelurahan"] == w["kecamatan"] == [] and o["kelurahan"] is None and o["kecamatan"] is None
        assert klien.get(url + "/objek", params={"kelurahan": kel}).json()["total"] == 0
        assert kel not in klien.get(url + "/csv").text
        assert klien.get(url + "/objek", headers=ADMIN).json()["objek"][0]["kelurahan"] == kel


def test_m1_verifikasi_proses_baru_mengarsipkan_yang_lama(klien, db):  # noqa: F811
    db.execute("DELETE FROM analisis.antrean")
    h, _, a, b, _ = dua_proses_terverifikasi(db)
    t, _ = lapisan(db, "t", [kotak(90, 90, 100, 100)], kategori="lainnya")
    lain_target = jalankan(db, h, t)
    admin.verifikasi_proses(db, lain_target, "a")
    assert status(db, "proses", a) == "terverifikasi"  # target berbeda tidak saling mengganti
    ulang = jalankan(db, h)  # manual, tanpa menggantikan_proses_id
    admin.verifikasi_proses(db, ulang, "a")
    assert (status(db, "proses", a), status(db, "proses", ulang), status(db, "proses", lain_target)) == ("diarsipkan", "terverifikasi", "terverifikasi")
    assert db.execute("SELECT parameter->'proses_ids' FROM analisis.antrean WHERE jenis_tugas = 'gabungan'").fetchone()[0] == [ulang, b]


def test_m2_gabungan_dengan_proses_tidak_terverifikasi_sedang_diperbarui(klien, db):  # noqa: F811
    h, _, a, _, g = dua_proses_terverifikasi(db)
    admin.verifikasi_proses(db, jalankan(db, h), "a")  # a diarsipkan karena diganti
    for x in ("ringkasan", "warna", "csv"):
        r = klien.get(f"/api/analisis/gabungan/{g}/{x}")
        assert r.status_code == 200 and r.json() == {"id": g, "status": "sedang diperbarui", "jenis": "deret_kejadian"}, (x, r.text[:200])
    daftar = [x for x in klien.get("/api/analisis/gabungan").json()["gabungan"] if x["id"] == g]
    assert daftar == [{"id": g, "status": "sedang diperbarui", "jenis": "deret_kejadian"}]
    assert "objek" in klien.get(f"/api/analisis/gabungan/{g}/warna", headers=ADMIN).json()


def test_l4_draf_usang_ditolak(db):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    lama = jalankan(db, h)
    versi(db, h, [kotak(0, 0, 300, 300)])
    with pytest.raises(hitung.Ditolak, match="versi"):
        admin.verifikasi_proses(db, lama, "a")
    t, _ = lapisan(db, "t", BAHAYA, kategori="lainnya")
    dengan_target = jalankan(db, h, t)
    versi(db, t, [kotak(0, 0, 50, 50)])
    with pytest.raises(hitung.Ditolak, match="versi"):
        admin.verifikasi_proses(db, dengan_target, "a")
    bangunan = jalankan(db, h)
    db.execute("UPDATE analisis.proses SET hash_target = repeat('0', 64) WHERE id = %s", (bangunan,))
    with pytest.raises(hitung.Ditolak, match="[Dd]ata bangunan"):
        admin.verifikasi_proses(db, bangunan, "a")


@pytest.mark.parametrize("ubah, pesan", [
    (dict(berkelas=True, sifat="zona"), "pemetaan kelas"), (dict(skala=None), "skala"), (dict(jenis="titik"), "poligon"),
    (dict(sifat=None), "sifat"), (dict(sifat="kejadian"), "periode"),
])
def test_l5_verifikasi_lapisan_bahaya_harus_lengkap(db, ubah, pesan):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA, status="usulan", **ubah)
    with pytest.raises(ValueError, match=pesan):
        admin.verifikasi_kategori(db, h, "a")
    assert db.execute("SELECT status_kategori FROM analisis.lapisan WHERE id = %s", (h,)).fetchone()[0] == "usulan"


# --- perbaikan review Tahap 4: keamanan dan ketahanan -----------------------------------
def test_l1_rumus_di_tengah_sel_dinetralkan():
    assert api._aman(["2019", "=HYPERLINK(1)"]) == "2019;'=HYPERLINK(1)"
    assert api._aman("a; +1;@x") == "a; '+1;'@x" and api._aman("Bontang - Utara") == "Bontang - Utara"


def test_l2_field_internal_tidak_dikirim_ke_publik(klien, db):  # noqa: F811
    _, _, a, _, _ = dua_proses_terverifikasi(db)
    internal = {"peringatan", "hash_target", "versi_bahaya_id", "versi_target_id", "versi_wilayah_id", "menggantikan_proses_id"}
    for isi in (klien.get(f"/api/analisis/proses/{a}/ringkasan").json(), klien.get("/api/analisis/proses").json()["proses"][0]):
        assert not internal & isi.keys() and {"versi_hash", "waktu_ambil", "versi_metode", "toleransi_m"} <= isi.keys()
    assert "versi_id" not in klien.get("/api/analisis/lapisan").json()["lapisan"][0]
    assert internal <= klien.get(f"/api/analisis/proses/{a}/ringkasan", headers=ADMIN).json().keys()


def test_l8_keputusan_versi_usang_tanpa_versi_aktif(db):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    db.execute("UPDATE analisis.versi_lapisan SET status = 'ditahan' WHERE lapisan_id = %s", (h,))
    pertama = db.execute("SELECT max(id) FROM analisis.versi_lapisan WHERE lapisan_id = %s", (h,)).fetchone()[0]
    versi(db, h, BAHAYA)
    db.execute("UPDATE analisis.versi_lapisan SET status = 'ditahan' WHERE lapisan_id = %s", (h,))
    with pytest.raises(ValueError, match="usang"):
        ambil.putuskan_versi(db, pertama, True, "a")


@pytest.mark.parametrize("token, boleh", [("", True), ("x" * 31, False), ("x" * 32, True)])
def test_l9_token_pendek_menolak_start(monkeypatch, token, boleh):
    monkeypatch.setenv("SPECTRA_ADMIN_TOKEN", token)
    monkeypatch.setenv("ANALISIS_PEKERJA", "false")
    if boleh:
        with TestClient(app):
            pass
    else:
        with pytest.raises(RuntimeError, match="32 karakter") as galat, TestClient(app):
            pass
        assert token not in str(galat.value)


def test_m3_endpoint_publik_memakai_pool_dengan_statement_timeout(monkeypatch):
    import psycopg

    monkeypatch.setattr(api, "BATAS_QUERY", "200ms")
    api.tutup_pool()
    try:
        with api.buka(False) as c:
            assert c.execute("SELECT current_setting('statement_timeout')").fetchone()[0] == "200ms"
        with pytest.raises(psycopg.errors.QueryCanceled), api.buka(False) as c:
            c.execute("SELECT pg_sleep(2)")
        stat = api._pool.get_stats()
        assert (stat["pool_min"], stat["pool_max"]) == (0, 8) and stat["connections_num"] == 1  # satu koneksi dipakai ulang
        with api.buka(True) as c:
            assert c.execute("SELECT current_setting('statement_timeout')").fetchone()[0] == "0"
    except psycopg.OperationalError as err:
        if isinstance(err, psycopg.errors.QueryCanceled):
            raise
        pytest.skip(f"PostGIS dev tidak tersedia: {type(err).__name__}")
    finally:
        api.tutup_pool()


def test_m3_setiap_baca_publik_lewat_pool(klien, db, monkeypatch):  # noqa: F811
    dipakai = []

    @contextmanager
    def buka(admin_=True):
        dipakai.append(admin_)
        with db.transaction():
            yield db

    monkeypatch.setattr(api, "buka", buka)
    for url in ("/lapisan", "/proses", "/gabungan", "/proses/999999/ringkasan", "/proses/999999/objek", "/proses/999999/warna", "/proses/999999/csv",
                "/gabungan/999999/ringkasan", "/gabungan/999999/warna", "/gabungan/999999/csv", "/bangunan/BTG-BLD-999999"):
        dipakai.clear()
        klien.get("/api/analisis" + url)
        assert dipakai == [False], url


def _antrean_nyata(jenis):
    from koneksi import buka_koneksi

    try:
        cek = buka_koneksi(autocommit=True)
    except Exception as err:  # noqa: BLE001
        pytest.skip(f"PostGIS dev tidak tersedia: {type(err).__name__}")
    cek.execute("DELETE FROM analisis.antrean WHERE jenis_tugas = %s", (jenis,))
    antrean.tambah(cek, jenis, {})
    return cek


def test_m4_hentikan_saat_tugas_baru_diklaim():
    """Penghentian di antara klaim (sudah commit) dan pencatatan tugas aktif tidak boleh terlewat."""
    from koneksi import buka_koneksi

    cek = _antrean_nyata("uji_klaim")
    stop, lanjut, penghenti = threading.Event(), threading.Event(), []

    class Sela:
        def __init__(self, c):
            self.c = c

        def __getattr__(self, nama):
            return getattr(self.c, nama)

        def commit(self):
            self.c.commit()
            if not penghenti:
                penghenti.append(threading.Thread(target=antrean.hentikan, args=(stop,)))
                penghenti[0].start()
                penghenti[0].join(1)  # tanpa kunci: hentikan sudah selesai tanpa melihat tugas

    def pekerja():
        with buka_koneksi() as c:
            antrean.satu(Sela(c), {"uji_klaim": lambda _c, _p: lanjut.wait(10)}, stop=stop)

    utas = threading.Thread(target=pekerja)
    utas.start()
    try:
        threading.Event().wait(2)
        penghenti[0].join(5)
        assert cek.execute("SELECT status, percobaan FROM analisis.antrean WHERE jenis_tugas = 'uji_klaim'").fetchone() == ("antre", 0)
    finally:
        lanjut.set()
        utas.join(10)
        cek.execute("DELETE FROM analisis.antrean WHERE jenis_tugas = 'uji_klaim'")
        cek.close()
        antrean._dilepas = None


def test_m4_tidak_mengklaim_setelah_diminta_berhenti(db):  # noqa: F811
    db.execute("DELETE FROM analisis.antrean")
    antrean.tambah(db, "uji", {})
    stop = threading.Event()
    stop.set()
    assert antrean.satu(db, {"uji": lambda c, p: None}, simpan=False, stop=stop) is False
    assert db.execute("SELECT status, percobaan FROM analisis.antrean").fetchone() == ("antre", 0)


def test_m4_sigterm_kedua_tidak_memotong_pengembalian(monkeypatch):
    import signal

    terpasang = {}
    monkeypatch.setattr(antrean.signal, "signal", lambda n, f: terpasang.__setitem__(n, f))
    with pytest.raises(KeyboardInterrupt):
        antrean._berhenti_cli()
    assert terpasang[signal.SIGTERM] == signal.SIG_IGN


def test_m4_hentikan_saat_tidak_ada_query_berjalan():
    """cancel() tidak berpengaruh saat tugas sibuk di Python (mis. unduh WFS): tugas tetap dikembalikan; gagal sesudahnya tidak dicatat."""
    from koneksi import buka_koneksi

    cek = _antrean_nyata("uji_sibuk")
    mulai, lanjut, stop = threading.Event(), threading.Event(), threading.Event()

    def sibuk(c, p):
        mulai.set()
        lanjut.wait(10)
        raise TimeoutError("terputus saat mati")

    def pekerja():
        with buka_koneksi() as c:
            antrean.satu(c, {"uji_sibuk": sibuk}, stop=stop)

    utas = threading.Thread(target=pekerja)
    utas.start()
    try:
        assert mulai.wait(10)
        antrean.hentikan(stop)
        lanjut.set()
        utas.join(10)
        assert cek.execute("SELECT status, percobaan FROM analisis.antrean WHERE jenis_tugas = 'uji_sibuk'").fetchone() == ("antre", 0)
    finally:
        lanjut.set()
        cek.execute("DELETE FROM analisis.antrean WHERE jenis_tugas = 'uji_sibuk'")
        cek.close()
        antrean._dilepas = None
