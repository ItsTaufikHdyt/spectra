#!/usr/bin/env python3
"""Tahap 0 analisis spasial: inventaris rinci lapisan geoportal (BACA-SAJA).

  data-pipeline/.venv/bin/python data-pipeline/scripts/analisis_tahap0.py

Membaca CSW dan WFS geoportal (hanya GET: GetCapabilities, GetRecords, DescribeFeatureType, GetFeature; tidak menyimpan respons mentah),
PostGIS dev (hanya tabel TEMP) dan data-pipeline/processed/geojson/batas-kelurahan.norm.geojson. Menulis HANYA
reports/analisis_tahap0.json (laporan .md ditulis terpisah). Tidak mengubah raw/, registri, tile, atau tabel bangunan.
"""

from __future__ import annotations

import json
import pickle
import re
import signal
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import shapely
from pyproj import CRS, Transformer
from shapely.geometry import shape
from shapely.ops import unary_union

sys.dont_write_bytecode = True
DP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DP / "scripts"))
sys.path.insert(0, str(DP / "db"))
from koneksi import buka_koneksi  # noqa: E402
from sources import ogc_xml, remote_http  # noqa: E402
from sources.csw import Csw  # noqa: E402
from sources.wfs import detect_axis_order  # noqa: E402

CSW_URL = "https://geoportal.bontangkota.go.id/catalogue/csw"
WFS_URL = "https://geoportal.bontangkota.go.id/geoserver/ows"
BATAS_LOKAL = DP / "processed" / "geojson" / "batas-kelurahan.norm.geojson"
JEDA = 0.5  # detik antar permintaan ke geoportal
BATAS_DETIK = int(__import__("os").environ.get("BATAS_DETIK", "120"))  # per lapisan; lebih lambat = dilewati dulu
CACHE = DP / "processed" / "analisis" / "tahap0_cache"  # di-ignore git; hapus untuk mengambil ulang
JUDUL = [
    "Banjir Kota Bontang Tahun 2019 - 2020", "Banjir Kota Bontang Tahun 2021", "Banjir Kota Bontang Tahun 2022", "Banjir Kota Bontang Tahun 2023",
    "Banjir Kota Bontang Tahun 2024", "Banjir Kota Bontang Tahun 2025", "Banjir Kota Bontang Awal Tahun 2026",
    "Rawan Banjir", "Rawan Kebakaran Hutan dan Lahan", "Rawan Tanah Longsor",
    "Sebaran Rumah Sakit di Kota Bontang", "Sebaran Puskesmas di Kota Bontang", "Sebaran Klinik di Kota Bontang", "Peta Bangunan Pemerintahan Kota Bontang",
    "Batas Kelurahan Kota Bontang",
]
to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32650", always_xy=True)


def utm(g):
    return shapely.transform(g, lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1])))


def minta(params, url=WFS_URL):
    time.sleep(JEDA)
    body, _ = remote_http.get(url, params, timeout=45)
    return body


def katalog():
    """CSW penuh: ringkasan record + dateStamp (tanggal metadata) + penyebut skala bila ada."""
    adapter = Csw({"id": "csw_geoportal", "tipe": "csw", "url": CSW_URL}, raw_root=None)
    hasil = []
    for page in adapter.fetch():
        for md in page["records"]:
            r = ogc_xml.parse_iso_record(md)
            xml = ET.tostring(md, encoding="unicode")
            m = re.search(r"dateStamp[^>]*>\s*<[^>]*Date(?:Time)?>([^<]+)<", xml)
            s = re.search(r"denominator[^>]*>\s*<[^>]*Integer>(\d+)<", xml)
            r["date_stamp"] = m.group(1) if m else None
            r["skala_metadata"] = int(s.group(1)) if s else None
            hasil.append(r)
    return hasil


def kapabilitas():
    root = ET.fromstring(minta({"service": "WFS", "version": "2.0.0", "request": "GetCapabilities"}))
    ns = "{http://www.opengis.net/wfs/2.0}"
    return {ft.findtext(f"{ns}Name"): ft.findtext(f"{ns}DefaultCRS") for ft in root.iter(f"{ns}FeatureType")}


def ambil_fitur(typename, atribut):
    params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": typename, "outputFormat": "application/json",
              "srsName": "urn:ogc:def:crs:EPSG::4326", "count": "200"}
    if any(a["name"] == "fid" for a in atribut):
        params["sortBy"] = "fid"
    fitur, start, matched = [], 0, None
    for _ in range(300):
        page = json.loads(minta({**params, "startIndex": str(start)}))
        got = len(page.get("features") or [])
        fitur += page.get("features") or []
        matched = page.get("numberMatched", matched)
        start += got
        if got == 0 or (isinstance(matched, int) and start >= matched):
            break
    return fitur, matched


def profil_atribut(fitur):
    kolom = {}
    for f in fitur:
        for k, v in (f.get("properties") or {}).items():
            c = kolom.setdefault(k, {"terisi": 0, "unik": set()})
            if v not in (None, "", " "):
                c["terisi"] += 1
                c["unik"].add(str(v))
    for c in kolom.values():
        u = sorted(c.pop("unik"))
        c["jumlah_unik"] = len(u)
        c["contoh"] = [x[:60] for x in u[:6]]
    return kolom


def analisis_lapisan(rec, crs_asli, kota_utm, kota_ll):
    tn = rec["layer"][0]
    dft = ogc_xml.parse_describe_feature_type(minta({"service": "WFS", "version": "2.0.0", "request": "DescribeFeatureType", "typeNames": tn}))
    fitur, matched = ambil_fitur(tn, dft)
    ada = [f for f in fitur if f.get("geometry")]
    geoms = [shape(f["geometry"]) for f in ada]
    hasil = {"judul": rec["judul"], "type_name": tn, "csw_id": rec["id"], "date_stamp": rec["date_stamp"], "skala_metadata": rec["skala_metadata"],
             "abstrak": rec["abstrak"], "crs_asli_kapabilitas": crs_asli, "atribut_skema": [{"nama": a["name"], "tipe": a["type"]} for a in dft],
             "numberMatched": matched, "jumlah_fitur": len(fitur), "tanpa_geometri": len(fitur) - len(geoms), "atribut": profil_atribut(fitur)}
    if not geoms:
        return hasil
    order, _ = detect_axis_order(tuple(shapely.total_bounds(geoms)), kota_ll)
    if order == "latlon":
        geoms = list(shapely.transform(geoms, lambda c: c[:, ::-1]))
    g_utm = [utm(g) for g in geoms]
    tipe = {}
    for g in g_utm:
        tipe[g.geom_type] = tipe.get(g.geom_type, 0) + 1
    rusak = [g for g in g_utm if not g.is_valid]
    sudut = shapely.get_num_coordinates(g_utm)
    hasil.update(urutan_sumbu=order, jenis_geometri=tipe, tidak_valid=len(rusak), persen_tidak_valid=round(100 * len(rusak) / len(g_utm), 2),
                 alasan_tidak_valid=sorted({shapely.is_valid_reason(g).split("[")[0].strip() for g in rusak})[:5],
                 titik_sudut_maks=int(sudut.max()), titik_sudut_total=int(sudut.sum()))
    jenis_nama = "titik" if "_pt_" in tn else "area" if "_ar_" in tn else "garis" if "_ln_" in tn else "?"
    nyata = {"Point": "titik", "MultiPoint": "titik", "Polygon": "area", "MultiPolygon": "area", "LineString": "garis", "MultiLineString": "garis"}
    dari_data = sorted({nyata.get(t, t) for t in tipe})
    hasil["nama_vs_geometri"] = {"dari_nama": jenis_nama, "dari_data": dari_data, "cocok": jenis_nama == "?" or dari_data == [jenis_nama]}
    if "area" in dari_data:
        u = unary_union([shapely.make_valid(g) for g in g_utm])
        dalam = u.intersection(kota_utm)
        hasil["cakupan"] = {"luas_fitur_km2": round(sum(g.area for g in g_utm) / 1e6, 3), "luas_gabungan_km2": round(u.area / 1e6, 3),
                            "persen_luas_kota_tertutup": round(100 * dalam.area / kota_utm.area, 2),
                            "persen_lapisan_di_luar_kota": round(100 * (u.area - dalam.area) / u.area, 2) if u.area else 0}
    else:
        hasil["cakupan"] = {"fitur_di_luar_batas_kota": sum(1 for g in g_utm if not g.intersects(kota_utm))}
    hasil["_geoms_utm"] = g_utm
    hasil["_props"] = [f.get("properties") for f in ada]
    return hasil


def norm(s):
    n = re.sub(r"[^a-z]", "", str(s or "").lower())
    return n.replace("berbas", "berebas")  # ejaan "Berbas" = "Berebas"


def banding_kelurahan(lap, lokal):
    """Batas Kelurahan geoportal 2026 vs sumber kelurahan_administratif: nama, luas, bangunan berpindah."""
    nama_lokal = {norm(r["nama"]) for r in lokal}
    skor = {k: len({norm(p.get(k)) for p in lap["_props"]} & nama_lokal) for k in lap["atribut"]}
    kolom = max(skor, key=skor.get)
    if skor[kolom] < 10:
        return {"galat": "kolom nama kelurahan tidak terdeteksi", "skor": skor}
    baru = {}
    for g, p in zip(lap["_geoms_utm"], lap["_props"]):
        baru.setdefault(norm(p[kolom]), {"nama": p[kolom], "geom": []})["geom"].append(shapely.make_valid(g))
    for v in baru.values():
        v["geom"] = unary_union(v["geom"])
    lm = {norm(r["nama"]): r for r in lokal}
    per = []
    for kunci, v in sorted(baru.items()):
        r = lm.get(kunci)
        if not r:
            per.append({"nama_geoportal": v["nama"], "cocok_dengan": None, "luas_geoportal_km2": round(v["geom"].area / 1e6, 3)})
            continue
        v["slug"] = r["slug"]
        per.append({"nama_geoportal": v["nama"], "cocok_dengan": r["slug"], "nama_lokal": r["nama"], "ejaan_beda": v["nama"] != r["nama"],
                    "luas_geoportal_km2": round(v["geom"].area / 1e6, 3), "luas_lokal_km2": round(r["geom"].area / 1e6, 3),
                    "selisih_km2": round((v["geom"].area - r["geom"].area) / 1e6, 3), "beda_simetris_km2": round(v["geom"].symmetric_difference(r["geom"]).area / 1e6, 3)})
    # Bangunan berpindah: pusat footprint (atau pusat kotak geometri bila tanpa footprint) terhadap batas baru
    with buka_koneksi() as c:
        titik = c.execute("""SELECT id, kelurahan_administratif, ST_X(p), ST_Y(p) FROM (
                               SELECT id, kelurahan_administratif, COALESCE(pusat_footprint, ST_Centroid(ST_Envelope(geometri_lod2))) AS p
                               FROM core.bangunan) t""").fetchall()
    pohon = shapely.STRtree(shapely.points([r[2] for r in titik], [r[3] for r in titik]))
    kini = [None] * len(titik)
    for v in baru.values():
        if "slug" in v:
            for i in pohon.query(v["geom"], predicate="intersects"):
                kini[i] = kini[i] or v["slug"]
    pindah, n_pindah, n_keluar, n_masuk = {}, 0, 0, 0
    for (_, lama, _, _), br in zip(titik, kini):
        if lama != br:
            k = f"{lama or 'luar'} -> {br or 'luar'}"
            pindah[k] = pindah.get(k, 0) + 1
            n_pindah += 1
            n_keluar += br is None
            n_masuk += lama is None
    antar = n_pindah - n_keluar - n_masuk
    return {"kolom_nama": kolom, "jumlah_poligon": len(lap["_geoms_utm"]), "per_kelurahan": per, "bangunan_total": len(titik),
            "bangunan_berpindah": n_pindah, "persen_berpindah": round(100 * n_pindah / len(titik), 2), "antar_kelurahan": antar,
            "keluar_batas_baru": n_keluar, "masuk_batas_baru": n_masuk, "perpindahan": dict(sorted(pindah.items(), key=lambda x: -x[1])),
            "butuh_keputusan": 100 * n_pindah / len(titik) > 2}


def kinerja(lap24):
    """ST_Intersects bangunan x Banjir 2024 di PostGIS dev, dengan dan tanpa ST_Subdivide (tabel TEMP, di-rollback)."""
    out = {}
    with buka_koneksi() as c:
        c.execute("CREATE TEMP TABLE t_bahaya (geom geometry(MultiPolygon, 32650))")
        for g in lap24["_geoms_utm"]:
            polys = [p for p in shapely.get_parts(shapely.make_valid(g)) if p.geom_type in ("Polygon", "MultiPolygon")]
            c.execute("INSERT INTO t_bahaya VALUES (ST_Multi(ST_SetSRID(ST_GeomFromWKB(%s), 32650)))", (shapely.to_wkb(unary_union(polys)),))
        c.execute("CREATE INDEX ON t_bahaya USING GIST (geom)")
        c.execute("CREATE TEMP TABLE t_potong AS SELECT ST_Subdivide(geom, 256) AS geom FROM t_bahaya")
        c.execute("CREATE INDEX ON t_potong USING GIST (geom)")
        c.execute("ANALYZE t_bahaya")
        c.execute("ANALYZE t_potong")
        n, maks = c.execute("SELECT count(*), max(ST_NPoints(geom)) FROM t_potong").fetchone()
        out["potongan_subdivide"] = {"jumlah": n, "titik_maks": maks}
        out["indeks_gist_bangunan"] = [r[0] for r in c.execute(
            "SELECT indexname FROM pg_indexes WHERE schemaname = 'core' AND tablename = 'bangunan' AND indexdef ILIKE %s", ("%gist%",)).fetchall()]

        def ukur(sql):
            waktu, nilai = [], None
            for _ in range(3):
                t = time.perf_counter()
                nilai = c.execute(sql).fetchone()[0]
                waktu.append(round(time.perf_counter() - t, 3))
            return {"hasil": round(float(nilai or 0), 1), "detik": waktu, "median_detik": sorted(waktu)[1]}

        out["intersects_tanpa_subdivide"] = ukur("SELECT count(DISTINCT b.id) FROM core.bangunan b JOIN t_bahaya h ON ST_Intersects(b.footprint, h.geom)")
        out["intersects_dengan_subdivide"] = ukur("SELECT count(DISTINCT b.id) FROM core.bangunan b JOIN t_potong h ON ST_Intersects(b.footprint, h.geom)")
        out["luas_tumpang_m2_dengan_subdivide"] = ukur(
            "SELECT sum(ST_Area(ST_Intersection(b.footprint, h.geom))) FROM core.bangunan b JOIN t_potong h ON ST_Intersects(b.footprint, h.geom)")
        for nama, jarak in (("penyangga_luar_12_5m", 12.5), ("penyangga_dalam_12_5m", -12.5)):
            out[nama] = ukur(f"SELECT count(DISTINCT b.id) FROM core.bangunan b JOIN (SELECT ST_Subdivide(ST_Buffer(geom, {jarak}), 256) g FROM t_bahaya) h "
                             "ON ST_Intersects(b.footprint, h.g)")
        c.rollback()
    return out


class Lambat(Exception):
    pass


def _alarm(*_):
    raise Lambat()


def ambil_tersimpan(judul, rec, crs_asli, kota_utm, kota_ll):
    """Hasil per lapisan disimpan begitu selesai; lapisan melewati batas waktu dilewati (bisa diulang dengan BATAS_DETIK lebih besar)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    berkas = CACHE / (re.sub(r"\W+", "_", judul) + ".pkl")
    if berkas.exists():
        return pickle.loads(berkas.read_bytes())  # berkas buatan skrip ini sendiri
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(BATAS_DETIK)
    t = time.time()
    try:
        hasil = analisis_lapisan(rec, crs_asli, kota_utm, kota_ll)
    except Lambat:
        return {"judul": judul, "type_name": rec["layer"][0], "dilewati": f"melewati {BATAS_DETIK} detik (geoportal lambat)"}
    finally:
        signal.alarm(0)
    hasil["detik_ambil"] = round(time.time() - t)
    berkas.write_bytes(pickle.dumps(hasil))
    return hasil


def main():
    mulai = time.time()
    kat = katalog()
    peta = {r["judul"]: r for r in kat}
    hilang = [j for j in JUDUL if j not in peta]
    kap = kapabilitas()
    fitur_lokal = json.loads(BATAS_LOKAL.read_text(encoding="utf-8"))["features"]
    lokal = [{"slug": f["properties"]["slug"], "nama": f["properties"]["nama_normal"], "geom": utm(shapely.make_valid(shape(f["geometry"])))} for f in fitur_lokal]
    kota_utm = unary_union([r["geom"] for r in lokal])
    kota_ll = tuple(shapely.total_bounds([shape(f["geometry"]) for f in fitur_lokal]))
    lapisan = []
    dahulu = ["Batas Kelurahan Kota Bontang", "Banjir Kota Bontang Tahun 2024"]
    urutan = dahulu + sorted((x for x in JUDUL if x not in dahulu), key=lambda x: x.startswith("Rawan"))  # lapisan besar (Rawan) terakhir
    for j in (x for x in urutan if x not in hilang):
        t = time.time()
        try:
            lapisan.append(ambil_tersimpan(j, peta[j], kap.get(peta[j]["layer"][0]), kota_utm, kota_ll))
        except Exception as err:  # noqa: BLE001 — satu lapisan gagal tidak menghentikan inventaris
            lapisan.append({"judul": j, "galat": f"{type(err).__name__}: {err}"})
        print(f"… {j}: {round(time.time() - t)} dtk {lapisan[-1].get('dilewati') or lapisan[-1].get('galat') or lapisan[-1].get('jumlah_fitur')}", file=sys.stderr, flush=True)
    lapisan.sort(key=lambda x: JUDUL.index(x["judul"]))
    per_judul = {x["judul"]: x for x in lapisan}
    bk = banding_kelurahan(per_judul["Batas Kelurahan Kota Bontang"], lokal) if "_props" in per_judul["Batas Kelurahan Kota Bontang"] else {"galat": "Batas Kelurahan belum terambil"}
    kin = kinerja(per_judul["Banjir Kota Bontang Tahun 2024"]) if "_geoms_utm" in per_judul["Banjir Kota Bontang Tahun 2024"] else {"galat": "Banjir 2024 belum terambil"}
    crs = CRS.from_epsg(9480)
    with buka_koneksi() as c:
        di_postgis = c.execute("SELECT count(*) FROM spatial_ref_sys WHERE srid = 9480").fetchone()[0]
        versi = c.execute("SELECT postgis_full_version()").fetchone()[0].split(" LIBXML")[0]
    for x in lapisan:
        x.pop("_geoms_utm", None)
        x.pop("_props", None)
    judul_semua = [r["judul"] for r in kat]
    out = {
        "dibuat_pada": datetime.now(timezone.utc).isoformat(timespec="seconds"), "durasi_detik": round(time.time() - mulai),
        "katalog": {"jumlah": len(kat), "lapisan_tidak_ditemukan": hilang,
                    "tanpa_abstrak": [r["judul"] for r in kat if not r["abstrak"] or r["abstrak"].lower().startswith("no abstract")],
                    "tanpa_date_stamp": [r["judul"] for r in kat if not r["date_stamp"]], "tanpa_skala_di_metadata": sum(1 for r in kat if not r["skala_metadata"]),
                    "judul_ganda": sorted({j for j in judul_semua if judul_semua.count(j) > 1}),
                    "record": [{k: r[k] for k in ("id", "judul", "layer", "date_stamp", "abstrak", "skala_metadata", "bbox_wgs84")} for r in kat]},
        "crs": {"epsg_9480": crs.name, "area": crs.area_of_use.name, "dikenal_proj_lokal": True, "ada_di_postgis_spatial_ref_sys": bool(di_postgis), "postgis": versi},
        "lapisan": lapisan, "banding_kelurahan": bk, "kinerja_banjir_2024": kin,
    }
    (DP / "reports" / "analisis_tahap0.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"katalog": {k: v for k, v in out["katalog"].items() if k != "record"},
                      "lapisan": [[x["judul"][:30], x.get("type_name", "")[8:40], x.get("crs_asli_kapabilitas", "")[-4:], x.get("jumlah_fitur"), x.get("jenis_geometri"), x.get("tidak_valid"), x.get("titik_sudut_maks"), x.get("cakupan"), x.get("nama_vs_geometri", {}).get("cocok"), x.get("galat")] for x in lapisan],
                      "atribut": {x["judul"][:30]: {k: (v["terisi"], v["jumlah_unik"], v["contoh"][:3]) for k, v in x.get("atribut", {}).items()} for x in lapisan},
                      "banding": bk, "kinerja": kin}, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
