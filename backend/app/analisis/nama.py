"""
Nama wilayah baku dan aliasnya (analisis.nama_wilayah). Semua pencocokan nama kelurahan/kecamatan lewat tabel ini.

Nama BAKU: layer resmi Batas Kelurahan geoportal Pemkot Bontang (kolom wadmkd; kecamatan wadmkc), diambil saat seed.
Alias: ejaan lain yang ditemukan di berkas lokal (data batas spectra, config/kelurahan_map.csv) dan di atribut lapisan geoportal
yang sudah terambil (cache Tahap 0 bila ada). Catatan: nama baku dari sumber itu sendiri tidak konsisten ("Berbas Pantai" vs
"Berebas Tengah"); dipakai apa adanya, tidak diperbaiki diam-diam.
"""

from __future__ import annotations

import csv
import json
import pickle
import re
from datetime import date

from .. import geoportal
from ..statistik import BATAS, DP

TYPE_BATAS_AWALAN = "geonode:batas_administrasi_kelurahan_"
CACHE_T0 = DP / "processed" / "analisis" / "tahap0_cache"
KOLOM_NAMA = {"kelurahan": ("kelurahan", "wadmkd"), "kecamatan": ("kecamatan", "wadmkc")}


def kunci(nama: str) -> str:
    """Kunci pencocokan: huruf kecil tanpa spasi/tanda; "Berbas" = "Berebas"."""
    return re.sub(r"[^a-z]", "", str(nama or "").lower()).replace("berbas", "berebas")


def cocokkan(nama: str, baris: list[dict]) -> dict | None:
    """Baris nama_wilayah yang nama baku atau aliasnya cocok; None bila tidak dikenal (jangan ditebak)."""
    k = kunci(nama)
    return next((b for b in baris if k and k in {kunci(x) for x in (b["nama_baku"], *b["alias"])}), None)


def susun(baku: list[str], temuan: list[str]) -> tuple[list[dict], list[str]]:
    """Gabungkan ejaan temuan ke nama baku. -> (baris dengan alias berbeda dari baku, ejaan tak dikenal)."""
    baris = [{"nama_baku": b, "alias": []} for b in sorted(set(baku))]
    tak_dikenal = []
    for t in sorted({x.strip() for x in temuan if x and x.strip()}):
        b = cocokkan(t, baris)
        if b is None:
            tak_dikenal.append(t)
        elif t != b["nama_baku"] and t not in b["alias"]:
            b["alias"].append(t)
    return baris, tak_dikenal


def _baku_dari_geoportal(conn) -> tuple[str, list[dict]]:
    # awalan yang sama dipakai lapisan Batas RT (..._kelurahan_rt_...), jadi dikecualikan
    tn = conn.execute("SELECT type_name FROM analisis.lapisan WHERE type_name LIKE %s AND type_name NOT LIKE %s AND status_wfs = 'terbit'",
                      (TYPE_BATAS_AWALAN + "%", TYPE_BATAS_AWALAN + "rt%")).fetchone()
    if not tn:
        raise RuntimeError("Lapisan Batas Kelurahan belum tersedia di analisis.lapisan; jalankan sinkron katalog dulu.")
    url = "https://geoportal.bontangkota.go.id/geoserver/ows"
    body = geoportal.get(url, {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": tn[0], "outputFormat": "application/json", "count": "100"}, **geoportal.HTTP)[0]
    return tn[0], [f["properties"] for f in json.loads(body)["features"]]


def _temuan_lokal(jenis: str) -> list[str]:
    hasil = []
    if jenis == "kelurahan":
        for f in json.loads(BATAS.read_text(encoding="utf-8"))["features"]:
            hasil += [v for k, v in f["properties"].items() if k in ("nama_normal", "wadmkd", "wadmkd_asli")]
        peta = DP / "config" / "kelurahan_map.csv"
        if peta.exists():
            with peta.open(encoding="utf-8") as fh:
                hasil += [x for r in csv.DictReader(fh) for x in (r.get("nama_geojson"), r.get("nama_normal"))]
    for berkas in sorted(CACHE_T0.glob("*.pkl")) if CACHE_T0.exists() else []:
        lap = pickle.loads(berkas.read_bytes())  # cache buatan analisis_tahap0.py sendiri
        for p in lap.get("_props") or []:
            hasil += [p.get(k) for k in KOLOM_NAMA[jenis] if isinstance(p.get(k), str)]
    return [x for x in hasil if x]


def seed(conn) -> dict:
    type_name, fitur = _baku_dari_geoportal(conn)
    slug = {kunci(f["properties"]["nama_normal"]): f["properties"]["slug"] for f in json.loads(BATAS.read_text(encoding="utf-8"))["features"]}
    ringkas = {}
    for jenis, kolom in (("kelurahan", "wadmkd"), ("kecamatan", "wadmkc")):
        baris, asing = susun([f[kolom] for f in fitur], _temuan_lokal(jenis))
        sumber = f"Batas Kelurahan geoportal Pemkot Bontang ({type_name}), kolom {kolom}, diambil {date.today().isoformat()}"
        for b in baris:
            conn.execute("INSERT INTO analisis.nama_wilayah (jenis, nama_baku, slug, alias, sumber) VALUES (%s, %s, %s, %s, %s) "
                         "ON CONFLICT (jenis, nama_baku) DO UPDATE SET alias = EXCLUDED.alias, slug = EXCLUDED.slug, sumber = EXCLUDED.sumber",
                         (jenis, b["nama_baku"], slug.get(kunci(b["nama_baku"])) if jenis == "kelurahan" else None, b["alias"], sumber))
        ringkas[jenis] = {"jumlah": len(baris), "alias": {b["nama_baku"]: b["alias"] for b in baris if b["alias"]}, "tak_dikenal": asing}
    return ringkas
