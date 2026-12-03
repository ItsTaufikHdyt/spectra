"""
Sinkron katalog geoportal -> analisis.lapisan (operasi baca saja: GetRecords, GetCapabilities, DescribeFeatureType).

  backend/.venv/bin/python -m app.analisis.katalog          # dari folder backend/ (PostGIS dev hidup); idempoten

Aturan: lapisan baru mendapat USULAN kategori (status 'usulan'); judul atau jenis geometri berubah -> kembali 'usulan';
hanya metadata berubah -> metadata diperbarui saja (kategori, periode, pemetaan milik admin tidak ditimpa); lapisan hilang dari
katalog -> tersedia_di_katalog=false (tidak dihapus). Data fitur tidak diambil di sini.
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date

from .. import geoportal  # menyiapkan sys.path ke data-pipeline/scripts dan HTTP berpengaman (https, allowlist)
from ..statistik import DP

from sources import ogc_xml, remote_http  # noqa: E402
from sources.csw import Csw  # noqa: E402

CSW_URL = "https://geoportal.bontangkota.go.id/catalogue/csw"
WFS_URL = "https://geoportal.bontangkota.go.id/geoserver/ows"

# Usulan kategori per type name (menunggu verifikasi admin). (kategori, subkategori, sifat, berkelas)
_T = {
    "rwnbanjir_ar_25k": ("bahaya", "banjir", "zona", True),
    "kebakaranhutla_ar_10k": ("bahaya", "karhutla", "zona", True),
    "tanahlongsor_ar_10k": ("bahaya", "longsor", "zona", True),
    "rumahsakit_pt_5k": ("fasilitas", "kesehatan", None, False),
    "puskesmas_pt_5k": ("fasilitas", "kesehatan", None, False),
    "klinik_pt_5k": ("fasilitas", "kesehatan", None, False),
    "posyandu_pt_5k": ("fasilitas", "kesehatan", None, False),
    "unittransfusidarah_pt_5k": ("fasilitas", "kesehatan", None, False),
    "puskeswan_ar_5k": ("fasilitas", "kesehatan_hewan", None, False),
    "pemerintahan_pt_5k": ("fasilitas", "pemerintahan", None, False),
    "saranaibadah_pt_5k": ("fasilitas", "ibadah", None, False),
    "jalan_ln_rdtr": ("jaringan", "jalan", None, False),
    "sungai_ln_5k": ("jaringan", "air", None, False),
}

# Kolom kelas lapisan berkelas (arti nilainya belum dikonfirmasi).
_KOLOM_KELAS = {"rwnbanjir_ar_25k": "kode_bnjr", "kebakaranhutla_ar_10k": "indkhl", "tanahlongsor_ar_10k": "indls"}


def usulan(type_name: str | None) -> dict:
    nama = (type_name or "").split(":")[-1]
    if nama.startswith("banjir_ar"):
        kat = ("bahaya", "banjir", "kejadian", False)
    elif nama.startswith("batas_administrasi"):
        kat = ("wilayah", None, None, False)
    else:
        kat = _T.get(nama, ("lainnya", None, None, False))
    return dict(zip(("kategori", "subkategori", "sifat", "berkelas"), kat))


def skala_dari_nama(type_name: str | None) -> int | None:
    """'..._25k_...' -> 25000. Skala tidak ada di metadata geoportal (Tahap 0), jadi hanya dari nama layer."""
    m = re.search(r"_(\d+)k(?=_|$)", type_name or "")
    return int(m.group(1)) * 1000 if m else None


def periode_dari_judul(judul: str) -> dict:
    """Usulan periode kejadian dari judul ("... Tahun 2019 - 2020", "... Awal Tahun 2026"); tidak ada kolom tanggal di data."""
    m = re.search(r"(Awal\s+)?Tahun\s+(\d{4})(?:\s*-\s*(\d{4}))?", judul or "", re.I)
    if not m:
        return {}
    awal, a, b = m.group(1), int(m.group(2)), m.group(3)
    b = int(b) if b else a
    if awal:  # akhir periode tidak diketahui; parsial
        return {"periode_mulai": date(a, 1, 1), "periode_selesai": None, "periode_label": f"awal {a} (parsial)", "periode_parsial": True, "sumber_periode": "judul"}
    return {"periode_mulai": date(a, 1, 1), "periode_selesai": date(b, 12, 31), "periode_label": str(a) if a == b else f"{a}–{b}",
            "periode_parsial": False, "sumber_periode": "judul"}


def geometri_dari_dft(atribut: list[dict]) -> str | None:
    for a in atribut:
        t = (a.get("type") or "").lower()
        if t.startswith("gml:"):
            if "surface" in t or "polygon" in t:
                return "poligon"
            if "point" in t:
                return "titik"
            if "curve" in t or "line" in t:
                return "garis"
    return None


def kembali_usulan(lama: dict, judul: str, jenis: str | None, type_name: str | None = None) -> bool:
    """Judul, type name, atau jenis geometri berubah -> kategori harus diverifikasi ulang. Jenis yang tidak terbaca bukan perubahan."""
    ganti_layer = "type_name" in lama and lama["type_name"] != type_name
    return ganti_layer or lama["judul"] != judul or (jenis is not None and lama["jenis_geometri"] not in (None, jenis))


# --- pengambil (diganti di tes) ----------------------------------------------------
def ambil_rekaman() -> list[dict]:
    adapter = Csw({"id": "csw_geoportal", "tipe": "csw", "url": CSW_URL}, raw_root=None, http_opts=geoportal.HTTP)
    hasil = []
    for halaman in adapter.fetch():
        for md in halaman["records"]:
            r = ogc_xml.parse_iso_record(md)
            m = re.search(r"dateStamp[^>]*>\s*<[^>]*Date(?:Time)?>([^<]+)<", ET.tostring(md, encoding="unicode"))
            r["date_stamp"] = m.group(1) if m else None
            hasil.append(r)
    return hasil


def _get(params: dict) -> bytes:
    return remote_http.get(WFS_URL, {"service": "WFS", "version": "2.0.0", **params}, **geoportal.HTTP)[0]


def ambil_crs() -> dict[str, str]:
    """type name -> DefaultCRS (DescribeFeatureType tidak membawa CRS)."""
    ns = "{http://www.opengis.net/wfs/2.0}"
    return {ft.findtext(f"{ns}Name"): ft.findtext(f"{ns}DefaultCRS") for ft in ET.fromstring(_get({"request": "GetCapabilities"})).iter(f"{ns}FeatureType")}


def ambil_skema(type_name: str) -> list[dict]:
    return ogc_xml.parse_describe_feature_type(_get({"request": "DescribeFeatureType", "typeNames": type_name}))


# --- sinkron -------------------------------------------------------------------------
def sinkron(conn, *, rekaman=ambil_rekaman, crs=ambil_crs, skema=ambil_skema) -> dict:
    """Upsert analisis.lapisan. Mengembalikan ringkasan jumlah. Pemanggil mengelola commit."""
    from . import admin  # admin -> ambil -> katalog

    daftar, peta_crs = rekaman(), crs()
    hitung = {"baru": 0, "diperbarui": 0, "kembali_usulan": 0, "tidak_terbit": 0, "galat": 0, "hilang": 0}
    for r in daftar:
        tn = next(iter(r.get("layer") or []), None)
        jenis, status = None, "tidak_terbit"
        if tn in peta_crs:
            try:
                jenis, status = geometri_dari_dft(skema(tn)), "terbit"
            except Exception as err:  # noqa: BLE001 — satu lapisan bermasalah tidak menghentikan sinkron
                status = "galat"
                print(f"DescribeFeatureType {tn}: {err}", file=sys.stderr)
        hitung["tidak_terbit" if status == "tidak_terbit" else "galat"] += status != "terbit"
        meta = {"judul": r["judul"], "abstrak": r["abstrak"], "type_name": tn, "url_layanan": WFS_URL if tn else None,
                "crs_asli": peta_crs.get(tn), "status_wfs": status, "tanggal_rekaman_csw": r.get("date_stamp")}
        cur = conn.execute("SELECT judul, jenis_geometri, type_name, id, sumber_skala FROM analisis.lapisan WHERE csw_identifier = %s", (r["id"],)).fetchone()
        if cur is None:
            baris = {"csw_identifier": r["id"], "jenis_geometri": jenis, **meta, **usulan(tn), **periode_dari_judul(r["judul"] if usulan(tn)["sifat"] == "kejadian" else "")}
            if kolom_kelas := _KOLOM_KELAS.get((tn or "").split(":")[-1]):
                baris["pemetaan_atribut"] = json.dumps({"kelas": kolom_kelas})
            if (skala := skala_dari_nama(tn)) is not None:
                baris.update(skala=skala, sumber_skala="nama_layer")
            kolom = ", ".join(baris)
            conn.execute(f"INSERT INTO analisis.lapisan ({kolom}, terakhir_dicek) VALUES ({', '.join(['%s'] * len(baris))}, now())", list(baris.values()))  # kolom dari kode, bukan masukan
            hitung["baru"] += 1
            continue
        if jenis is not None:
            meta["jenis_geometri"] = jenis
        ulang = kembali_usulan({"judul": cur[0], "jenis_geometri": cur[1], "type_name": cur[2]}, r["judul"], jenis, tn)
        if cur[2] != tn:  # layer lain: skala dari nama baru (kecuali isian admin) dan isi wajib diunduh ulang
            if cur[4] != "admin":
                skala = skala_dari_nama(tn)
                meta.update(skala=skala, sumber_skala="nama_layer" if skala else None)
            conn.execute("UPDATE analisis.versi_lapisan SET status = 'usang' WHERE lapisan_id = %s", (cur[3],))
        set_ = ", ".join(f"{k} = %s" for k in meta)
        if ulang:
            set_ += ", status_kategori = 'usulan', diverifikasi_oleh = NULL, waktu_verifikasi = NULL"
            hitung["kembali_usulan"] += 1
            admin.arsipkan_lapisan(conn, cur[3])
        conn.execute(f"UPDATE analisis.lapisan SET {set_}, tersedia_di_katalog = true, terakhir_dicek = now() WHERE csw_identifier = %s", [*meta.values(), r["id"]])
        hitung["diperbarui"] += 1
    if daftar:  # katalog kosong lebih mungkin gangguan daripada penghapusan massal
        hitung["hilang"] = conn.execute("UPDATE analisis.lapisan SET tersedia_di_katalog = false, terakhir_dicek = now() "
                                        "WHERE tersedia_di_katalog AND NOT (csw_identifier = ANY(%s))", ([r["id"] for r in daftar],)).rowcount
    return hitung


def main() -> int:
    sys.path.append(str(DP / "db"))
    from koneksi import buka_koneksi

    from . import nama

    with buka_koneksi() as conn:
        print("katalog:", sinkron(conn))
        conn.commit()  # katalog tersimpan walau seed nama gagal
        print("nama wilayah:", nama.seed(conn))
        conn.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
