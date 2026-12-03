"""Uji perbaikan hasil review Tahap 2 (#1 versi usang, #8 paging, #10 antrean) dan celah tesnya.
PostGIS dev; semua tulisan di-rollback, kecuali tes advisory lock yang membersihkan barisnya sendiri."""

import json
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.append(str(Path(__file__).resolve().parents[2] / "data-pipeline" / "db"))

from app.analisis import ambil, antrean  # noqa: E402
from sources.remote_http import FetchError  # noqa: E402
from test_analisis_tahap2 import db, f, kotak, kotak_n, lapisan, status_versi  # noqa: E402,F401


# --- #1 versi ditahan usang ---------------------------------------------------------
def test_ditahan_menjadi_usang_saat_sumber_pulih(db):
    lid = lapisan(db)
    v1 = ambil.simpan_versi(db, lid, kotak_n(4))
    tahan = ambil.simpan_versi(db, lid, kotak_n(1))
    assert ambil.simpan_versi(db, lid, kotak_n(4)) is None  # sumber pulih
    assert status_versi(db, tahan) == "usang"
    with pytest.raises(ValueError):
        ambil.putuskan_versi(db, tahan, True, "admin-uji")
    assert ambil.versi_aktif(db, lid)[0] == v1
    lagi = ambil.simpan_versi(db, lid, kotak_n(1))  # gangguan yang sama muncul lagi: ditawarkan lagi
    assert lagi and status_versi(db, lagi) == "ditahan"


def test_hanya_ditahan_terakhir_yang_bisa_diterima(db):
    lid = lapisan(db)
    ambil.simpan_versi(db, lid, kotak_n(8))
    a = ambil.simpan_versi(db, lid, kotak_n(1))
    b = ambil.simpan_versi(db, lid, kotak_n(2))
    assert (status_versi(db, a), status_versi(db, b)) == ("usang", "ditahan")
    with pytest.raises(ValueError):
        ambil.putuskan_versi(db, a, True, "admin-uji")
    c = ambil.simpan_versi(db, lid, kotak_n(6))  # versi aktif baru
    assert status_versi(db, b) == "usang" and status_versi(db, c) == "aktif"


# --- #8 paging ------------------------------------------------------------------------
def test_unduhan_diverifikasi():
    ada = [{"id": "a.1", "properties": {"fid": 1}}, {"id": "a.2", "properties": {"fid": 2}}]
    assert ambil.verifikasi_unduhan("uji", ada, 2, halaman=1) == ada
    with pytest.raises(ambil.UnduhanTidakSah, match="numberMatched"):
        ambil.verifikasi_unduhan("uji", ada, 3, halaman=500)
    with pytest.raises(ambil.UnduhanTidakSah, match="numberMatched"):
        ambil.verifikasi_unduhan("uji", ada, None, halaman=500)
    with pytest.raises(ambil.UnduhanTidakSah, match="ganda"):
        ambil.verifikasi_unduhan("uji", [ada[0], ada[0]], 2, halaman=1)
    tanpa = [{"id": "x.fid--1", "properties": {}}, {"id": "x.fid--2", "properties": {}}]
    assert ambil.verifikasi_unduhan("uji", tanpa, 2, halaman=500) == tanpa  # satu halaman: tidak ada risiko paging
    with pytest.raises(ambil.UnduhanTidakSah, match="kunci"):
        ambil.verifikasi_unduhan("uji", tanpa, 2, halaman=1)


def test_unduh_tanpa_kunci_lebih_dari_satu_halaman_ditolak(monkeypatch):
    class Palsu:
        def __init__(self, cfg, **_):
            self.cfg, self.info = cfg, {}

        def fetch(self):
            assert self.cfg["sort_by"] == "fid"
            return [{"numberMatched": 2, "features": [{"id": "a.1", "properties": {"fid": 1}}]}, {"numberMatched": 2, "features": [{"id": "a.1", "properties": {"fid": 1}}]}]

    monkeypatch.setattr(ambil, "Wfs", Palsu)
    monkeypatch.setattr(ambil, "ambil_skema", lambda tn: [{"name": "fid"}])
    with pytest.raises(ambil.UnduhanTidakSah, match="ganda"):
        ambil.unduh_wfs("geonode:uji")


def test_unduhan_tidak_sah_tidak_membuat_versi(db):
    lid = lapisan(db)

    def rusak(tn):
        raise ambil.UnduhanTidakSah("id ganda")

    assert ambil.cek(db, lid, unduh=rusak)["status"] == "gagal_verifikasi"
    assert db.execute("SELECT count(*) FROM analisis.versi_lapisan WHERE lapisan_id = %s", (lid,)).fetchone()[0] == 0
    assert "ganda" in db.execute("SELECT alasan FROM analisis.upaya_gagal WHERE lapisan_id = %s", (lid,)).fetchone()[0]


# --- #10 antrean ------------------------------------------------------------------------
def tugas_uji(db, jenis="uji"):
    db.execute("DELETE FROM analisis.antrean")  # di-rollback
    antrean.tambah(db, jenis, {})
    return lambda: db.execute("SELECT status, percobaan, galat, jalankan_setelah > now() FROM analisis.antrean").fetchone()


def test_crash_berulang_berhenti_setelah_tiga_percobaan(db):
    baca = tugas_uji(db)
    for n in (1, 2, 3):
        db.execute("UPDATE analisis.antrean SET status = 'berjalan', percobaan = %s", (n,))  # diklaim, lalu proses mati
        antrean.pulihkan(db)
        assert baca()[0] == ("antre" if n < 3 else "gagal")
    assert "3 kali" in baca()[2]


def test_klaim_menghitung_percobaan_dan_galat_sementara_diulang_dengan_jeda(db):
    baca = tugas_uji(db)

    def putus(c, p):
        raise FetchError("GetFeature gagal: timeout", status=None)

    jeda = []
    for n in (1, 2, 3):
        db.execute("UPDATE analisis.antrean SET jalankan_setelah = NULL")
        assert antrean.satu(db, {"uji": putus}, simpan=False)
        status, percobaan, galat, nanti = baca()
        assert percobaan == n and "timeout" in galat
        if n < 3:
            assert status == "antre" and nanti
            jeda.append(db.execute("SELECT extract(epoch FROM jalankan_setelah - now()) FROM analisis.antrean").fetchone()[0])
        else:
            assert status == "gagal"
    assert jeda[1] > jeda[0] > 0


@pytest.mark.parametrize("err, sementara", [
    (FetchError("x", status=None), True), (FetchError("x", status=503), True), (FetchError("x", status=429), True), (FetchError("x", status=400), False),
    (TimeoutError(), True), (ConnectionResetError(), True), (ValueError("data"), False), (ZeroDivisionError(), False),
])
def test_klasifikasi_galat(err, sementara):
    assert antrean.sementara(err) is sementara


# --- celah tes ---------------------------------------------------------------------------
def test_gagal_setelah_sebagian_tulisan_tidak_menyisakan_apa_pun(db):
    lid = lapisan(db)
    baca = tugas_uji(db)
    isi = [f(kotak(117.5, 0.1), fid=1), f(kotak(0.1, 89.0), fid=2)]  # fitur pertama sudah ditulis saat yang kedua ditolak
    antrean.satu(db, {"uji": lambda c, p: ambil.simpan_versi(c, lid, isi)}, simpan=False)
    assert baca()[0] == "gagal"
    for tabel in ("versi_lapisan WHERE lapisan_id = %s", "fitur WHERE versi_id IN (SELECT id FROM analisis.versi_lapisan WHERE lapisan_id = %s)"):
        assert db.execute(f"SELECT count(*) FROM analisis.{tabel}", (lid,)).fetchone()[0] == 0


def test_hash_bangunan_berubah_bila_geometri_berubah(db):
    db.execute("CREATE TEMP TABLE b_uji ON COMMIT DROP AS SELECT id, footprint, geometri_lod2 FROM core.bangunan ORDER BY id LIMIT 20")
    a = ambil.hash_bangunan(db, "b_uji")
    assert a == ambil.hash_bangunan(db, "b_uji")
    db.execute("UPDATE b_uji SET footprint = ST_Translate(footprint, 0.01, 0) WHERE id = (SELECT min(id) FROM b_uji WHERE footprint IS NOT NULL)")
    assert ambil.hash_bangunan(db, "b_uji") != a


def test_pekerja_kedua_tidak_mengerjakan_apa_pun(monkeypatch):
    from koneksi import buka_koneksi

    try:
        pegang = buka_koneksi(autocommit=True)
    except Exception as err:  # noqa: BLE001
        pytest.skip(f"PostGIS dev tidak tersedia: {type(err).__name__}")
    jalan = []
    monkeypatch.setattr(antrean, "penanganan", lambda: {"uji_kunci": lambda c, p: jalan.append(1)})
    hapus = lambda: pegang.execute("DELETE FROM analisis.antrean WHERE jenis_tugas = 'uji_kunci'")  # noqa: E731
    try:
        hapus()
        antrean.tambah(pegang, "uji_kunci", {})
        assert pegang.execute("SELECT pg_try_advisory_lock(%s)", (antrean.KUNCI,)).fetchone()[0], "pekerja sungguhan sedang hidup"
        antrean._jalankan(threading.Event(), sampai_kosong=True)
        assert jalan == []
        pegang.execute("SELECT pg_advisory_unlock(%s)", (antrean.KUNCI,))
        antrean._jalankan(threading.Event(), sampai_kosong=True)
        assert jalan == [1]
    finally:
        hapus()
        pegang.close()
