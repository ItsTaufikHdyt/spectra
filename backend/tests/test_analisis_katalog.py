"""Uji katalog analisis tanpa jaringan dan tanpa DB: usulan kategori, skala, periode, geometri, nama, aturan, sinkron."""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.analisis import aturan, katalog, nama  # noqa: E402


def test_usulan_kategori():
    assert katalog.usulan("geonode:banjir_ar_25k_2024_final") == {"kategori": "bahaya", "subkategori": "banjir", "sifat": "kejadian", "berkelas": False}
    assert katalog.usulan("geonode:rwnbanjir_ar_25k")["berkelas"] is True and katalog.usulan("geonode:rwnbanjir_ar_25k")["sifat"] == "zona"
    assert katalog.usulan("geonode:kebakaranhutla_ar_10k")["subkategori"] == "karhutla"
    assert katalog.usulan("geonode:batas_administrasi_kecamatan_13072026")["kategori"] == "wilayah"
    assert katalog.usulan(None)["kategori"] == "lainnya"


def test_skala_dari_nama():
    assert katalog.skala_dari_nama("geonode:banjir_ar_25k_delineasi2026") == 25000
    assert katalog.skala_dari_nama("geonode:puskesmas_pt_5k") == 5000
    assert katalog.skala_dari_nama("geonode:jalan_ln_rdtr") is None


def test_periode_dari_judul():
    p = katalog.periode_dari_judul("Banjir Kota Bontang Tahun 2019 - 2020")
    assert (p["periode_mulai"], p["periode_selesai"], p["periode_label"], p["periode_parsial"]) == (date(2019, 1, 1), date(2020, 12, 31), "2019–2020", False)
    p = katalog.periode_dari_judul("Banjir Kota Bontang Awal Tahun 2026")
    assert p["periode_selesai"] is None and p["periode_parsial"] and p["periode_label"] == "awal 2026 (parsial)" and p["sumber_periode"] == "judul"
    assert katalog.periode_dari_judul("Rawan Banjir") == {}


def test_geometri_dari_dft():
    assert katalog.geometri_dari_dft([{"type": "xsd:string"}, {"type": "gml:MultiSurfacePropertyType"}]) == "poligon"
    assert katalog.geometri_dari_dft([{"type": "gml:PointPropertyType"}]) == "titik"
    assert katalog.geometri_dari_dft([{"type": "gml:MultiCurvePropertyType"}]) == "garis"
    assert katalog.geometri_dari_dft([{"type": "xsd:string"}]) is None


def test_kembali_usulan():
    lama = {"judul": "A", "jenis_geometri": "poligon"}
    assert not katalog.kembali_usulan(lama, "A", "poligon") and not katalog.kembali_usulan(lama, "A", None)
    assert katalog.kembali_usulan(lama, "B", "poligon") and katalog.kembali_usulan(lama, "A", "titik")


def test_nama_baku_dan_alias():
    baris, asing = nama.susun(["Api-Api", "Berbas Pantai", "Berebas Tengah", "Loktuan"], ["Api Api", "Berebas Pantai", "Berbas Tengah", "Lok Tuan", "Api-Api", "Marangkayu"])
    alias = {b["nama_baku"]: b["alias"] for b in baris}
    assert alias["Api-Api"] == ["Api Api"] and alias["Berbas Pantai"] == ["Berebas Pantai"] and alias["Berebas Tengah"] == ["Berbas Tengah"] and alias["Loktuan"] == ["Lok Tuan"]
    assert asing == ["Marangkayu"] and nama.cocokkan("lok tuan", baris)["nama_baku"] == "Loktuan" and nama.cocokkan("", baris) is None


def test_aturan_bahaya():
    ok = {"kategori": "bahaya", "status_kategori": "terverifikasi", "status_wfs": "terbit", "jenis_geometri": "poligon", "type_name": "geonode:banjir_ar_25k", "berkelas": False}
    assert aturan.alasan_ditolak_sebagai_bahaya(ok) is None
    assert "belum diverifikasi" in aturan.alasan_ditolak_sebagai_bahaya({**ok, "status_kategori": "usulan"})
    assert "bukan kategori bahaya" in aturan.alasan_ditolak_sebagai_bahaya({**ok, "kategori": "fasilitas"})
    assert "poligon" in aturan.alasan_ditolak_sebagai_bahaya({**ok, "jenis_geometri": "titik"})
    assert "WFS" in aturan.alasan_ditolak_sebagai_bahaya({**ok, "status_wfs": "tidak_terbit"})
    berkelas = {**ok, "berkelas": True}
    assert "pemetaan kelas" in aturan.alasan_ditolak_sebagai_bahaya(berkelas)
    assert "pemetaan kelas" in aturan.alasan_ditolak_sebagai_bahaya({**berkelas, "pemetaan_kelas": {"kode": {"1": "tinggi"}}})
    sah = {"kode": {"1": "tinggi"}, "sumber_konfirmasi": "BPBD", "tanggal": "2026-11-26"}
    assert aturan.alasan_ditolak_sebagai_bahaya({**berkelas, "pemetaan_kelas": sah}) is None


class DbPalsu:
    """Meniru bagian psycopg yang dipakai sinkron()."""

    def __init__(self, ada=None):
        self.ada, self.sql = ada or {}, []

    def execute(self, sql, params=()):
        self.sql.append((sql, list(params)))
        baris = self.ada.get(params[0]) if sql.startswith("SELECT") else None
        return type("C", (), {"fetchone": lambda s: baris, "fetchall": lambda s: [], "rowcount": 1})()


def test_sinkron_status_wfs_baru_dan_berubah():
    rek = [
        {"id": "a", "judul": "Banjir Kota Bontang Tahun 2024", "abstrak": "x", "layer": ["geonode:banjir_ar_25k_2024_final"], "date_stamp": "2026-09-15T00:00:00Z"},
        {"id": "b", "judul": "Pemerintahan", "abstrak": None, "layer": ["geonode:pemerintahan_pt_5k"], "date_stamp": None},
        {"id": "c", "judul": "Judul Baru", "abstrak": None, "layer": ["geonode:klinik_pt_5k"], "date_stamp": None},
    ]
    db = DbPalsu(ada={"c": ("Judul Lama", "titik", "geonode:klinik_pt_5k", 1, "nama_layer")})
    r = katalog.sinkron(db, rekaman=lambda: rek, crs=lambda: {"geonode:banjir_ar_25k_2024_final": "urn:ogc:def:crs:EPSG::32650", "geonode:klinik_pt_5k": "urn:ogc:def:crs:EPSG::9480"},
                        skema=lambda tn: [{"type": "gml:MultiSurfacePropertyType" if "banjir" in tn else "gml:PointPropertyType"}])
    assert r == {"baru": 2, "diperbarui": 1, "kembali_usulan": 1, "tidak_terbit": 1, "galat": 0, "hilang": 1}
    sisip = [p for s, p in db.sql if s.startswith("INSERT")]
    assert "urn:ogc:def:crs:EPSG::32650" in sisip[0] and "terbit" in sisip[0] and 25000 in sisip[0] and date(2024, 1, 1) in sisip[0]
    assert "tidak_terbit" in sisip[1]
    assert any(s.startswith("UPDATE") and "status_kategori = 'usulan'" in s for s, _ in db.sql)


def test_sinkron_katalog_kosong_tidak_menandai_hilang():
    db = DbPalsu()
    assert katalog.sinkron(db, rekaman=lambda: [], crs=lambda: {}, skema=lambda tn: [])["hilang"] == 0 and not db.sql
