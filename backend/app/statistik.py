"""
statistik.py — GET /api/statistik: angka ringkas untuk homepage, dari PostGIS dan data batas administratif.

Semua angka berasal dari query di bawah (tidak ada angka tetap). Hasil di-cache di memori 10 menit (Cache dari terkini.py);
bila PostGIS tidak tersedia, sajikan cache terakhir (stale=true) atau tersedia=false tanpa angka apa pun.
Nama dan kecamatan kelurahan dari data batas administratif (processed/geojson/batas-kelurahan.norm.geojson), jumlah bangunan dari
core.bangunan.kelurahan_administratif (pencocokan spasial terhadap batas yang sama; ADR-007).

shortcut: cache di memori satu worker (lihat registry.py); ganti dengan cache bersama bila backend multi-worker.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter

from . import terkini
from .terkini import Cache, GagalAmbil

DP = Path(__file__).resolve().parents[2] / "data-pipeline"
sys.path.append(str(DP / "db"))
BATAS = DP / "processed" / "geojson" / "batas-kelurahan.norm.geojson"
GEOJSON_DIR = DP / "processed" / "geojson"
MASTER_TILE = DP / "processed" / "3dtiles" / "master-tileset.json"
USER_LAYERS = Path(os.environ.get("SPECTRA_USER_LAYERS_DIR", DP / "processed" / "user_layers"))

TTL = 600  # detik
TINGGI_MIN_TILE = 0.1  # m; bangunan lebih rendah tidak masuk tile (ADR-002, data-pipeline/scripts/citygml/ekspor.py)

Q_REGISTRI = "SELECT count(*), min(diterbitkan_pada), array_agg(DISTINCT batch_id ORDER BY batch_id) FROM core.registri_id"
Q_TILE = "SELECT count(*) FROM core.bangunan WHERE tinggi >= %s AND geometri_lod2 IS NOT NULL"
Q_STAGING = "SELECT count(*), count(DISTINCT sumber_file) FROM staging.bangunan_impor"
Q_KELURAHAN = "SELECT kelurahan_administratif, count(*) FROM core.bangunan GROUP BY 1"

META = {"sumber": "PostGIS spectra (registri ID resmi) dan batas administratif Pemkot Bontang", "ttl_detik": TTL}


def baca_db() -> dict:
    """Jalankan query ke PostGIS dev. Melempar GagalAmbil bila basis data tidak tersedia."""
    try:
        from koneksi import buka_koneksi

        with buka_koneksi() as c:
            n_id, terbit, batch = c.execute(Q_REGISTRI).fetchone()
            n_tile = c.execute(Q_TILE, (TINGGI_MIN_TILE,)).fetchone()[0]
            n_baca, n_berkas = c.execute(Q_STAGING).fetchone()
            kel = {k: n for k, n in c.execute(Q_KELURAHAN).fetchall()}
    except Exception as err:  # noqa: BLE001 — koneksi, kredensial, migrasi belum jalan, dst.
        raise GagalAmbil(f"Basis data spectra tidak dapat dihubungi ({type(err).__name__}).") from None
    return {"ber_id": n_id, "diterbitkan": terbit, "batch": list(batch or []), "di_tile": n_tile, "terbaca": n_baca, "berkas": n_berkas, "kelurahan": kel}


def baca_batas() -> list[dict]:
    try:
        fitur = json.loads(BATAS.read_text(encoding="utf-8"))["features"]
        return [{"slug": f["properties"]["slug"], "nama": f["properties"]["nama_normal"], "kecamatan": f["properties"]["kecamatan"]} for f in fitur]
    except (OSError, ValueError, KeyError) as err:
        raise GagalAmbil(f"Data batas administratif tidak terbaca ({type(err).__name__}).") from None


def hitung_lapisan() -> dict:
    """Lapisan data yang tersedia di peta: bangunan 3D (bila tile ada), berkas batas/sungai GeoJSON, dan lapisan geoportal aktif."""
    batas_sungai = len(list(GEOJSON_DIR.glob("*.geojson")))
    try:
        geoportal = sum(1 for x in json.loads((USER_LAYERS / "registry.json").read_text(encoding="utf-8"))["layers"] if x.get("aktif"))
    except (OSError, ValueError, KeyError):
        geoportal = 0
    bangunan = 1 if MASTER_TILE.exists() else 0
    return {"total": bangunan + batas_sungai + geoportal, "bangunan_3d": bangunan, "batas_dan_sungai": batas_sungai, "geoportal_aktif": geoportal}


def ambil() -> dict:
    db, batas = baca_db(), baca_batas()
    kelurahan = sorted(
        ({**k, "jumlah_bangunan": db["kelurahan"].get(k["slug"], 0)} for k in batas),
        key=lambda k: (k["kecamatan"], k["nama"]),
    )
    terbit = db["diterbitkan"]
    return {
        "bangunan": {
            "ber_id": db["ber_id"], "di_tile": db["di_tile"], "terbaca": db["terbaca"],
            "di_luar_batas_kelurahan": db["kelurahan"].get(None, 0),
        },
        "sumber_citygml": {"berkas": db["berkas"]},
        "wilayah": {"kelurahan": len(batas), "kecamatan": len({k["kecamatan"] for k in batas})},
        "lapisan_aktif": hitung_lapisan(),
        "data": {"batch_id": db["batch"], "diterbitkan_utc": terbit.astimezone(timezone.utc).isoformat(timespec="seconds") if isinstance(terbit, datetime) else None},
        "kelurahan": kelurahan,
    }


CACHE = Cache()
router = APIRouter(prefix="/api")


@router.get("/statistik")
def statistik():
    try:
        data, t, stale = CACHE.ambil("statistik", "statistik", TTL, ambil)
    except GagalAmbil as err:
        return {**META, "tersedia": False, "stale": False, "diambil_pada": None, "galat": str(err)}
    return {**META, "tersedia": True, "stale": stale, "diambil_pada": terkini._iso(t), **data}
