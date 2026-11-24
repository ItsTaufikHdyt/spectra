"""Uji GET /api/statistik tanpa DB/jaringan: normalisasi, cache/stale, DB tidak tersedia, rahasia tidak bocor, hitung lapisan.

Jalankan: backend/.venv/bin/pytest backend -q
"""

import json
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import statistik  # noqa: E402
from app.main import app  # noqa: E402
from app.terkini import Cache, GagalAmbil  # noqa: E402

BATAS = [
    {"slug": "bontang_kuala", "nama": "Bontang Kuala", "kecamatan": "Bontang Utara"},
    {"slug": "api_api", "nama": "Api Api", "kecamatan": "Bontang Utara"},
    {"slug": "kanaan", "nama": "Kanaan", "kecamatan": "Bontang Barat"},
]
DB = {"ber_id": 100, "diterbitkan": datetime(2026, 11, 19, 23, 58, tzinfo=timezone.utc), "batch": [1], "di_tile": 98, "terbaca": 103, "berkas": 3,
      "kelurahan": {"bontang_kuala": 40, "api_api": 30, "kanaan": 25, None: 5}}


@pytest.fixture(autouse=True)
def bersih(monkeypatch, tmp_path):
    statistik.CACHE = Cache()
    (tmp_path / "geo").mkdir()
    for n in ("a", "b", "c"):
        (tmp_path / "geo" / f"{n}.geojson").write_text("{}")
    monkeypatch.setattr(statistik, "GEOJSON_DIR", tmp_path / "geo")
    monkeypatch.setattr(statistik, "MASTER_TILE", tmp_path / "master.json")
    monkeypatch.setattr(statistik, "USER_LAYERS", tmp_path / "ul")


def pasang(monkeypatch, db=DB, batas=BATAS):
    monkeypatch.setattr(statistik, "baca_db", lambda: db)
    monkeypatch.setattr(statistik, "baca_batas", lambda: batas)


def test_normalisasi(monkeypatch):
    pasang(monkeypatch)
    j = TestClient(app).get("/api/statistik").json()
    assert j["tersedia"] and not j["stale"] and j["ttl_detik"] == 600
    assert j["bangunan"] == {"ber_id": 100, "di_tile": 98, "terbaca": 103, "di_luar_batas_kelurahan": 5}
    assert j["sumber_citygml"] == {"berkas": 3} and j["wilayah"] == {"kelurahan": 3, "kecamatan": 2}
    assert j["data"] == {"batch_id": [1], "diterbitkan_utc": "2026-11-19T23:58:00+00:00"}
    # urut kecamatan lalu nama; jumlah dari DB; kelurahan tanpa baris di DB = 0 (bukan angka karangan)
    assert [k["slug"] for k in j["kelurahan"]] == ["kanaan", "api_api", "bontang_kuala"]  # Bontang Barat, lalu Bontang Utara (Api Api, Bontang Kuala)
    assert {k["slug"]: k["jumlah_bangunan"] for k in j["kelurahan"]} == {"bontang_kuala": 40, "api_api": 30, "kanaan": 25}
    assert j["lapisan_aktif"] == {"total": 3, "bangunan_3d": 0, "batas_dan_sungai": 3, "geoportal_aktif": 0}


def test_kelurahan_tanpa_baris_db_nol(monkeypatch):
    pasang(monkeypatch, db={**DB, "kelurahan": {"kanaan": 7}})
    ks = {k["slug"]: k["jumlah_bangunan"] for k in TestClient(app).get("/api/statistik").json()["kelurahan"]}
    assert ks == {"bontang_kuala": 0, "api_api": 0, "kanaan": 7}


def test_db_tidak_tersedia_tanpa_angka(monkeypatch):
    def mati():
        raise GagalAmbil("Basis data spectra tidak dapat dihubungi (OperationalError).")

    monkeypatch.setattr(statistik, "baca_db", mati)
    monkeypatch.setattr(statistik, "baca_batas", lambda: BATAS)
    j = TestClient(app).get("/api/statistik").json()
    assert j["tersedia"] is False and "galat" in j and "bangunan" not in j and "kelurahan" not in j


def test_koneksi_gagal_tidak_membocorkan_rahasia(monkeypatch):
    def buka():
        raise RuntimeError("connection to host=10.1.2.3 password=RAHASIA failed")

    monkeypatch.setitem(sys.modules, "koneksi", types.SimpleNamespace(buka_koneksi=buka))
    with pytest.raises(GagalAmbil) as e:
        statistik.baca_db()
    assert "RAHASIA" not in str(e.value) and "10.1.2.3" not in str(e.value) and "RuntimeError" in str(e.value)


def test_cache_dan_stale(monkeypatch):
    jam = [1000.0]
    statistik.CACHE = Cache(clock=lambda: jam[0])
    n = {"n": 0}

    def db():
        n["n"] += 1
        return DB

    monkeypatch.setattr(statistik, "baca_db", db)
    monkeypatch.setattr(statistik, "baca_batas", lambda: BATAS)
    cl = TestClient(app)
    assert cl.get("/api/statistik").json()["stale"] is False
    jam[0] = 1500.0
    cl.get("/api/statistik")
    assert n["n"] == 1  # 10 menit: tanpa query baru
    jam[0] = 1700.0
    monkeypatch.setattr(statistik, "baca_db", lambda: (_ for _ in ()).throw(GagalAmbil("mati")))
    j = cl.get("/api/statistik").json()  # TTL lewat + DB mati -> cache lama berlabel stale
    assert j["tersedia"] and j["stale"] is True and j["bangunan"]["ber_id"] == 100 and j["diambil_pada"] == "1970-01-01T00:16:40+00:00"


def test_hitung_lapisan(monkeypatch, tmp_path):
    (tmp_path / "master.json").write_text("{}")
    (tmp_path / "ul").mkdir()
    (tmp_path / "ul" / "registry.json").write_text(json.dumps({"versi": 1, "layers": [{"aktif": True}, {"aktif": False}, {"aktif": True}]}))
    assert statistik.hitung_lapisan() == {"total": 1 + 3 + 2, "bangunan_3d": 1, "batas_dan_sungai": 3, "geoportal_aktif": 2}


def test_batas_tidak_terbaca(monkeypatch, tmp_path):
    monkeypatch.setattr(statistik, "BATAS", tmp_path / "tidak-ada.geojson")
    with pytest.raises(GagalAmbil):
        statistik.baca_batas()
