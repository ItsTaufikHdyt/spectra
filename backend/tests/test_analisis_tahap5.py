"""Langkah 0 dan kebutuhan API Tahap 5. PostGIS dev; semua tulisan di-rollback."""

import psycopg
import pytest

from test_analisis_api import ADMIN, dua_proses_terverifikasi, klien, status  # noqa: F401 — klien = fixture
from test_analisis_tahap3 import BAHAYA, db, jalankan, kotak, lapisan, titik, versi  # noqa: F401 — db = fixture

from app.analisis import admin, gabungan, hitung, kaitan, katalog


@pytest.mark.parametrize("yang", ["bahaya", "target"])
def test_r3_verifikasi_proses_tanpa_versi_aktif_ditolak(klien, db, yang):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    t, _ = lapisan(db, "t", [kotak(90, 90, 100, 100)], kategori="lainnya")
    pid = jalankan(db, h, t)
    db.execute("UPDATE analisis.versi_lapisan SET status = 'usang' WHERE lapisan_id = %s", (h if yang == "bahaya" else t,))
    r = klien.post(f"/api/analisis/proses/{pid}/verifikasi", json={"oleh": "a"}, headers=ADMIN)
    assert r.status_code == 422 and "versi aktif" in r.json()["detail"]


def test_r5_sinkron_yang_mengubah_lapisan_mengarsipkan_hasil(db):  # noqa: F811
    h, _, a, b, g = dua_proses_terverifikasi(db)
    cid, tn = db.execute("SELECT csw_identifier, type_name FROM analisis.lapisan WHERE id = %s", (h,)).fetchone()
    katalog.sinkron(db, rekaman=lambda: [{"id": cid, "judul": "Judul Baru", "abstrak": None, "layer": [tn], "date_stamp": None}],
                    crs=lambda: {tn: "x"}, skema=lambda _: [{"type": "gml:MultiSurfacePropertyType"}])
    assert (status(db, "proses", a), status(db, "gabungan", g), status(db, "proses", b)) == ("diarsipkan", "diarsipkan", "terverifikasi")


def test_catatan_publik_tidak_membatalkan_verifikasi_dan_tampil(klien, db):  # noqa: F811
    h, _, a, _, g = dua_proses_terverifikasi(db)
    patch = lambda body: klien.patch(f"/api/analisis/lapisan/{h}", json={"oleh": "a", **body}, headers=ADMIN)  # noqa: E731
    assert klien.get(f"/api/analisis/proses/{a}/ringkasan").json()["catatan_publik"] is None
    assert patch({"catatan_publik": "Belum dibandingkan dengan data BPBD."}).json()["status_kategori"] == "terverifikasi"
    assert (status(db, "proses", a), status(db, "gabungan", g)) == ("terverifikasi", "terverifikasi")
    assert klien.get(f"/api/analisis/proses/{a}/ringkasan").json()["catatan_publik"] == "Belum dibandingkan dengan data BPBD."
    sumber = klien.get(f"/api/analisis/gabungan/{g}/ringkasan").json()["sumber"]
    assert [s["catatan_publik"] for s in sumber] == ["Belum dibandingkan dengan data BPBD.", None]
    assert klien.get(f"/api/analisis/proses/{a}/csv").text.splitlines()[0].endswith("catatan,catatan_publik,catatan_publik_target")
    assert patch({"catatan_publik": "  "}).status_code == 200
    assert klien.get(f"/api/analisis/proses/{a}/ringkasan").json()["catatan_publik"] is None
    assert patch({"catatan_publik": "x" * 2001}).status_code == 422
    assert patch({"catatan_publik": "c", "skala": 5000}).json()["status_kategori"] == "usulan"


def test_label_karhutla(klien, db):  # noqa: F811
    h, _ = lapisan(db, "Rawan Kebakaran Hutan dan Lahan", BAHAYA, sifat="zona", sub="karhutla")
    r = klien.get(f"/api/analisis/proses/{jalankan(db, h)}/ringkasan", headers=ADMIN).json()
    assert r["label"] == "Bangunan di area rawan kebakaran hutan dan lahan"


@pytest.mark.parametrize("cara", ["diganti_draf", "diarsipkan", "lapisan_usulan"])
def test_hasil_yang_ditarik_menjadi_sedang_diperbarui_tanpa_angka(klien, db, cara):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA, periode=2023)
    pid, draf = jalankan(db, h), None
    admin.verifikasi_proses(db, pid, "a")
    if cara == "lapisan_usulan":
        db.execute("UPDATE analisis.lapisan SET status_kategori = 'usulan' WHERE id = %s", (h,))
    else:
        admin.arsipkan_proses(db, pid)
        if cara == "diganti_draf":
            draf = jalankan(db, h)
    kosong = {"id": pid, "status": "sedang diperbarui", "judul": "Analisis: h × Bangunan 3D"}
    assert klien.get(f"/api/analisis/proses/{pid}/ringkasan").json() == kosong
    daftar = klien.get("/api/analisis/proses").json()["proses"]
    assert kosong in daftar and draf not in [x["id"] for x in daftar]
    for x in ("objek", "warna", "csv"):
        assert klien.get(f"/api/analisis/proses/{pid}/{x}").status_code == 404


def test_sedang_diperbarui_hilang_setelah_pengganti_dan_draf_tidak_pernah_muncul(klien, db):  # noqa: F811
    h, _ = lapisan(db, "h", BAHAYA)
    belum = jalankan(db, h)
    db.execute("UPDATE analisis.proses SET status = 'diarsipkan' WHERE id = %s", (belum,))  # tidak pernah terverifikasi
    assert klien.get(f"/api/analisis/proses/{belum}/ringkasan").status_code == 404
    lama = jalankan(db, h)
    admin.verifikasi_proses(db, lama, "a")
    baru = jalankan(db, h)
    admin.verifikasi_proses(db, baru, "a")
    daftar = [x["id"] for x in klien.get("/api/analisis/proses").json()["proses"]]
    assert baru in daftar and lama not in daftar and belum not in daftar


def test_gabungan_rentang_tiga_skenario(klien, db):  # noqa: F811
    _, _, _, _, g = dua_proses_terverifikasi(db)
    r = klien.get(f"/api/analisis/gabungan/{g}/ringkasan").json()
    assert [m["minimal"] for m in r["rentang"]["minimal"]] == [1, 2]
    for m in r["rentang"]["minimal"] + r["rentang"]["kombinasi"]:
        assert m["bawah"] <= m["nilai"] <= m["atas"]
    assert r["rentang"]["minimal"][0]["nilai"] == db.execute("SELECT count(*) FROM analisis.profil_bangunan WHERE gabungan_id = %s", (g,)).fetchone()[0]
    assert r["jumlah_proses"] == 2


def bangunan_contoh(db):
    return db.execute("SELECT id, ST_X(pusat_footprint), ST_Y(pusat_footprint) FROM core.bangunan WHERE footprint IS NOT NULL ORDER BY id LIMIT 1").fetchone()


def test_target_fasilitas_dan_fasilitas_di_profil_bangunan(klien, db):  # noqa: F811
    bid, x, y = bangunan_contoh(db)
    rel = (x - 700000, y - 20000)
    h, _ = lapisan(db, "h", [kotak(rel[0] - 40, rel[1] - 40, rel[0] + 40, rel[1] + 40)])
    f, _ = lapisan(db, "Klinik uji", [titik(*rel)], jenis="titik", kategori="fasilitas", sub="kesehatan", sifat=None, skala=5000,
                   atribut=[{"namobj": "Klinik A"}])
    db.execute("UPDATE analisis.fitur SET nama = 'Klinik A' WHERE versi_id IN (SELECT id FROM analisis.versi_lapisan WHERE lapisan_id = %s)", (f,))
    kaitan.kaitkan_fasilitas(db, db.execute("SELECT max(id) FROM analisis.versi_lapisan WHERE lapisan_id = %s", (f,)).fetchone()[0])
    pid = jalankan(db, h, f)
    admin.verifikasi_proses(db, pid, "a")
    o = klien.get(f"/api/analisis/proses/{pid}/objek").json()["objek"][0]
    assert (o["nama"], o["kaitan"], o["id_bangunan"]) == ("Klinik A", "tepat", bid)
    assert 100 < o["lon"] < 130 and -2 < o["lat"] < 2
    fas = klien.get(f"/api/analisis/bangunan/{bid}").json()["fasilitas"]
    assert {"nama": "Klinik A", "lapisan": "Klinik uji", "kaitan": "tepat"} in fas
    db.execute("UPDATE analisis.lapisan SET status_kategori = 'usulan' WHERE id = %s", (f,))
    assert not [x for x in klien.get(f"/api/analisis/bangunan/{bid}").json()["fasilitas"] if x["lapisan"] == "Klinik uji"]


def test_pratinjau_lapisan_hanya_admin(klien, db):  # noqa: F811
    h, _ = lapisan(db, "h", [*BAHAYA, kotak(500, 500, 700, 700)], atribut=[{"namobj": "contoh"}, {"namobj": "dua"}])
    assert klien.get(f"/api/analisis/lapisan/{h}/pratinjau").status_code == 401
    r = klien.get(f"/api/analisis/lapisan/{h}/pratinjau", headers=ADMIN).json()
    assert r["viewbox"] and r["lapisan"].startswith("M") and r["contoh"] == [{"namobj": "contoh"}, {"namobj": "dua"}]
    assert r["lapisan"].count("M") == 2 and ";" not in r["lapisan"] + (r["kota"] or "")  # ";" memutus path SVG


@pytest.mark.parametrize("url, tabel, akhir", [("/proses/{p}/verifikasi", "proses", "terverifikasi")])  # penarikan tidak pernah diantrekan
def test_l3_baris_terkunci_menjadi_202_lalu_dikerjakan_antrean(klien, db, monkeypatch, url, tabel, akhir):  # noqa: F811
    from test_analisis_api import kerjakan

    h, _ = lapisan(db, "h", BAHAYA)
    pid = jalankan(db, h)
    nama = "verifikasi_proses" if "verifikasi" in url else "arsipkan_proses"
    asli = getattr(admin, nama)

    def terkunci(*a):
        raise psycopg.errors.LockNotAvailable("terkunci")

    monkeypatch.setattr(admin, nama, terkunci)
    r = klien.post("/api/analisis" + url.format(p=pid), json={"oleh": "a"}, headers=ADMIN)
    assert r.status_code == 202, r.text
    tid = r.json()["tugas_id"]
    assert klien.get(f"/api/analisis/antrean/{tid}", headers=ADMIN).json()["status"] == "antre"
    monkeypatch.setattr(admin, nama, asli)
    kerjakan(db, "admin")
    assert klien.get(f"/api/analisis/antrean/{tid}", headers=ADMIN).json()["status"] == "selesai"
    assert status(db, tabel, pid) == akhir


def test_l6_post_gabungan_mengembalikan_tugas(klien, db):  # noqa: F811
    _, _, a, b, _ = dua_proses_terverifikasi(db)
    r = klien.post("/api/analisis/gabungan", json={"jenis": "deret_kejadian", "proses_ids": [a, b]}, headers=ADMIN)
    assert r.status_code == 202 and klien.get(f"/api/analisis/antrean/{r.json()['tugas_id']}", headers=ADMIN).json()["status"] == "antre"
