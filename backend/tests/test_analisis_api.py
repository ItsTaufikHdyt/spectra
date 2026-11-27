"""Uji Tahap 4 (API analisis) dan butir review yang dibawa. Tulisan di satu transaksi yang di-rollback (kecuali uji antrean_henti)."""

import logging
import threading
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from test_analisis_tahap3 import BAHAYA, db, jalankan, kotak, lapisan, titik, versi, verifikasi  # noqa: F401 — db = fixture

from app.analisis import admin, ambil, antrean, api, gabungan, hitung, kaitan, katalog
from app.main import app

TOKEN = "token-uji-rahasia"
ADMIN = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def klien(db, monkeypatch):  # noqa: F811
    @contextmanager
    def buka():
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
         ("post", "/gabungan/1/arsipkan", None), ("get", "/antrean", None)]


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
    assert klien.get(f"/api/analisis/proses/{pid}/ringkasan").status_code == 404 and pid not in publik("/proses", "proses")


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
    assert klien.get(f"/api/analisis/bangunan/{bid}").json()["bahaya"] == []
    for i in ids:
        assert post(f"/proses/{i}/verifikasi", {"oleh": "a"}).status_code == 200
        assert post(f"/proses/{i}/verifikasi", {"oleh": "a"}).status_code == 422
    assert [e["proses_id"] for e in klien.get(f"/api/analisis/bangunan/{bid}").json()["bahaya"]] == ids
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
    assert r["per_jumlah"]["2"] >= 1 and r["matriks"]
    assert bid in klien.get(f"/api/analisis/gabungan/{gid}/csv").text
    assert post(f"/proses/{ids[0]}/arsipkan").status_code == 200  # ditarik: gabungannya ikut hilang
    assert klien.get(f"/api/analisis/gabungan/{gid}/warna").status_code == 404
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
    assert db.execute("SELECT tanggal_rekaman_csw FROM analisis.versi_lapisan WHERE lapisan_id = %s", (lid,)).fetchone()[0] is None  # diunduh ulang saat cek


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
