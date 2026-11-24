#!/usr/bin/env python3
"""Paket aset desain homepage, bagian DATA: kelurahan.svg/.geojson, batas-kota SVG, statistik.json, pipeline.json.

  data-pipeline/.venv/bin/python scripts/ekspor_aset_desain/buat_aset_data.py [--keluar DIR]

BACA-SAJA: membaca PostGIS dev (data-pipeline/.env), data-pipeline/processed/geojson/, raw/citygml/ (hanya ukuran/nama berkas),
processed/3dtiles/ dan reports/. Tidak mengubah repo. Semua angka dari data asli; tidak ada perkiraan.
Pembuat render PNG: render_aset.cjs (butuh ./dev.sh berjalan).
"""

from __future__ import annotations

import argparse
import json
import sys

sys.dont_write_bytecode = True  # tidak menulis __pycache__ ke dalam repo
from datetime import datetime, timedelta, timezone
from pathlib import Path

import shapely
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform, unary_union
from shapely.validation import make_valid

REPO = Path(__file__).resolve().parents[2]
DP = REPO / "data-pipeline"
sys.path.insert(0, str(DP / "db"))
from koneksi import buka_koneksi  # noqa: E402

BATAS = DP / "processed" / "geojson" / "batas-kelurahan.norm.geojson"
UTM = "EPSG:32650"
KELUAR_BAWAAN = Path("/mnt/itstaufikhdyt/Programming/Design/spectra/aset-spectra")
BATAS_UKURAN = 300 * 1024
WITA = timezone(timedelta(hours=8))
to_utm = Transformer.from_crs("EPSG:4326", UTM, always_xy=True).transform
to_wgs = Transformer.from_crs(UTM, "EPSG:4326", always_xy=True).transform

Q_ADM = """SELECT kelurahan_administratif, count(*), coalesce(sum(luas_tapak),0), count(luas_tapak),
                  avg(tinggi), count(tinggi), count(*) FILTER (WHERE tinggi < 0.1), max(tinggi)
           FROM core.bangunan GROUP BY 1 ORDER BY 1"""
Q_SUMBER = "SELECT slug, count(*) FROM core.bangunan GROUP BY 1 ORDER BY 1"
Q_REG = "SELECT count(*), min(diterbitkan_pada), max(diterbitkan_pada), array_agg(DISTINCT batch_id), min(id), max(id) FROM core.registri_id"
Q_STG = "SELECT count(*), count(*) FILTER (WHERE keputusan = 'kecualikan'), count(DISTINCT sumber_file) FROM staging.bangunan_impor"
Q_TILE = "SELECT count(*) FROM core.bangunan WHERE tinggi >= 0.1 AND geometri_lod2 IS NOT NULL"


def baca_batas():
    fc = json.loads(BATAS.read_text(encoding="utf-8"))
    out = []
    for f in fc["features"]:
        p = f["properties"]
        g = shape(f["geometry"])
        asli_valid = g.is_valid
        g = transform(to_utm, g if asli_valid else make_valid(g))  # salinan valid untuk tampilan; berkas sumber tidak diubah
        out.append({"slug": p["slug"], "nama": p["nama_normal"], "kecamatan": p["kecamatan"], "kdpumdes": p["kdpumdes"],
                    "geom": g, "geometri_sumber_valid": asli_valid})
    return sorted(out, key=lambda k: k["slug"])


def sederhanakan(kel, tol):
    geoms = shapely.coverage_simplify([k["geom"] for k in kel], tol)  # topologi antar-kelurahan terjaga (tanpa celah baru)
    return list(geoms)


def svg_path(geom, x0, y0):
    """Koordinat UTM -> meter bulat relatif terhadap sudut kiri-atas (sumbu y dibalik)."""
    d = []
    for poly in shapely.get_parts(geom):
        for ring in [poly.exterior, *poly.interiors]:
            pts = [(round(x - x0), round(y0 - y)) for x, y in ring.coords[:-1]]
            d.append("M" + "L".join(f"{x} {y}" for x, y in pts) + "Z")
    return "".join(d)


def tulis_svg(path_ids, bbox, tujuan, judul, deskripsi):
    x0, y0, x1, y1 = bbox
    w, h = round(x1 - x0), round(y1 - y0)
    body = "\n".join(f'  <path id="{i}" data-nama="{n}" d="{d}"/>' for i, n, d in path_ids)
    tujuan.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{judul}">\n'
        f"  <title>{judul}</title><desc>{deskripsi}</desc>\n"
        f'<g fill="#cfd8dc" stroke="#37474f" stroke-width="1.5" stroke-linejoin="round" fill-rule="evenodd" vector-effect="non-scaling-stroke">\n{body}\n</g>\n</svg>\n',
        encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keluar", type=Path, default=KELUAR_BAWAAN)
    a = ap.parse_args(argv)
    if REPO in a.keluar.resolve().parents or a.keluar.resolve() == REPO:
        raise SystemExit("--keluar tidak boleh di dalam repo: skrip ini hanya membaca repo dan menulis paket di luarnya")
    a.keluar.mkdir(parents=True, exist_ok=True)
    kel = baca_batas()

    # --- 1. kelurahan.svg + kelurahan.geojson (< 300 KB masing-masing) ---
    pilih = None
    for tol in (3, 5, 8, 12, 16, 24, 32, 48):
        gs = sederhanakan(kel, tol)
        bbox = (min(g.bounds[0] for g in gs), min(g.bounds[1] for g in gs), max(g.bounds[2] for g in gs), max(g.bounds[3] for g in gs))
        svg_tmp = a.keluar / "kelurahan.svg"
        tulis_svg([(k["slug"], k["nama"], svg_path(g, bbox[0], bbox[3])) for k, g in zip(kel, gs)], bbox, svg_tmp,
                  "Batas 15 kelurahan Kota Bontang", f"EPSG:32650, disederhanakan {tol} m")
        fc = {"type": "FeatureCollection", "name": "kelurahan", "features": [
            {"type": "Feature", "id": k["slug"], "properties": {"id": k["slug"], "slug": k["slug"], "nama": k["nama"], "kecamatan": k["kecamatan"], "kode_kemendagri": k["kdpumdes"]},
             "geometry": mapping(shapely.set_precision(transform(to_wgs, g), 1e-6))} for k, g in zip(kel, gs)]}
        gj = a.keluar / "kelurahan.geojson"
        gj.write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        if svg_tmp.stat().st_size < BATAS_UKURAN and gj.stat().st_size < BATAS_UKURAN:
            pilih = (tol, gs, bbox)
            break
    if not pilih:
        raise SystemExit("Tidak ada toleransi yang membuat kedua berkas < 300 KB")
    tol, gs, bbox = pilih
    print(f"kelurahan: toleransi {tol} m; svg {svg_tmp.stat().st_size / 1024:.0f} KB, geojson {gj.stat().st_size / 1024:.0f} KB")

    # --- batas luar kota (gabungan batas administratif; BUKAN garis pantai) ---
    luar = unary_union(gs)
    tulis_svg([("batas-kota", "Batas luar gabungan 15 kelurahan", svg_path(luar, bbox[0], bbox[3]))], bbox, a.keluar / "batas-kota-bukan-garis-pantai.svg",
              "Batas luar gabungan 15 kelurahan (BUKAN garis pantai)", "Gabungan batas administratif; tidak diturunkan dari data garis pantai karena data itu tidak ada.")

    # --- 2. statistik.json ---
    with buka_koneksi() as c:
        adm = {r[0]: r[1:] for r in c.execute(Q_ADM).fetchall()}
        sumber = dict(c.execute(Q_SUMBER).fetchall())
        reg = c.execute(Q_REG).fetchone()
        stg = c.execute(Q_STG).fetchone()
        n_tile = c.execute(Q_TILE).fetchone()[0]
    per = []
    for k in kel:  # centroid & luas dari batas SUMBER (bukan yang disederhanakan)
        cen = k["geom"].centroid
        lon, lat = to_wgs(cen.x, cen.y)
        n, luas, n_luas, tmean, n_t, n_t0, tmax = adm.get(k["slug"], (0, 0, 0, None, 0, 0, None))
        per.append({
            "slug": k["slug"], "nama": k["nama"], "kecamatan": k["kecamatan"], "kode_kemendagri": k["kdpumdes"],
            "jumlah_bangunan": n, "jumlah_bangunan_folder_sumber": sumber.get(k["slug"], 0),
            "luas_tapak_total_m2": round(float(luas), 2), "bangunan_dengan_luas_tapak": n_luas,
            "tinggi_rata_rata_m": round(float(tmean), 3) if tmean is not None else None, "bangunan_dengan_tinggi": n_t,
            "bangunan_tinggi_kurang_0_1m": n_t0, "tinggi_maks_m": float(tmax) if tmax is not None else None,
            "luas_wilayah_km2": round(k["geom"].area / 1e6, 3), "centroid": {"lon": round(lon, 6), "lat": round(lat, 6)},
        })
    luar_batas = adm.get(None, (0,) * 7)[0]
    tot_n = sum(v[0] for v in adm.values())
    tot_luas = sum(float(v[1]) for v in adm.values())
    tot_t = sum(float(v[3]) * v[4] for v in adm.values() if v[3] is not None)
    dibuat = datetime.now(timezone.utc).isoformat(timespec="seconds")
    stat = {
        "dibuat_pada": dibuat,
        "tanggal_data": {"registri_id_terbit_utc": reg[1].isoformat(), "registri_id_terbit_wita": reg[1].astimezone(WITA).isoformat(), "batch_id": list(reg[3])},
        "catatan": [
            "jumlah_bangunan = bangunan ber-ID resmi per kelurahan administratif (kolom core.bangunan.kelurahan_administratif: pencocokan spasial pusat footprint terhadap batas kelurahan; ADR-007).",
            "jumlah_bangunan_folder_sumber = per kelurahan sumber CityGML (kolom slug), dasar pengelompokan tile; berbeda untuk bangunan di perbatasan.",
            f"{luar_batas} bangunan ber-ID berada di luar semua batas kelurahan (kelurahan_administratif = NULL); ikut dalam total kota, tidak masuk kelurahan mana pun.",
            "luas_tapak_total_m2 = jumlah core.bangunan.luas_tapak (m2); bangunan tanpa footprint tidak punya luas (lihat bangunan_dengan_luas_tapak).",
            "tinggi_rata_rata_m = rata-rata core.bangunan.tinggi (m) atas bangunan yang punya tinggi; bangunan_tinggi_kurang_0_1m tidak masuk tile (ADR-002).",
            "luas_wilayah_km2 dan centroid dihitung dari batas kelurahan sumber di EPSG:32650 (bukan versi yang disederhanakan).",
        ],
        "kota": {"jumlah_kelurahan": len(kel), "jumlah_bangunan": tot_n, "jumlah_bangunan_di_dalam_batas_kelurahan": tot_n - luar_batas, "jumlah_bangunan_di_luar_batas_kelurahan": luar_batas,
                 "luas_tapak_total_m2": round(tot_luas, 2), "tinggi_rata_rata_m": round(tot_t / sum(v[4] for v in adm.values()), 3),
                 "bangunan_tinggi_kurang_0_1m": sum(v[5] for v in adm.values()), "bangunan_di_tile": n_tile,
                 "luas_wilayah_km2": round(sum(k["geom"].area for k in kel) / 1e6, 3)},
        "kelurahan": per,
        "sumber": {"batas": "data-pipeline/processed/geojson/batas-kelurahan.norm.geojson (EPSG:4326; turunan raw/geojson/batas-kelurahan.json, pembuat asli belum dicatat; ekstennya sama dengan layer WFS geoportal Kota Bontang)",
                   "registri": "core.registri_id (batch 1)", "query": {"per_kelurahan_administratif": " ".join(Q_ADM.split()), "per_folder_sumber": Q_SUMBER, "registri": Q_REG, "tile": Q_TILE}},
    }
    (a.keluar / "statistik.json").write_text(json.dumps(stat, ensure_ascii=False, indent=2), encoding="utf-8")
    print("statistik: total", tot_n, "bangunan; di luar batas", luar_batas, "; di tile", n_tile)

    # --- 5. pipeline.json ---
    gml = sorted((DP / "raw" / "citygml").rglob("*.gml"))
    v3 = sum(1 for f in gml if b"citygml/3.0" in f.open("rb").read(8192))
    tile_dir = DP / "processed" / "3dtiles"
    glb = sorted(tile_dir.rglob("*.glb"))
    ver = json.loads((DP / "reports" / "impor_resmi_verifikasi.json").read_text(encoding="utf-8"))
    per_tile: dict[str, list[int]] = {}
    for g in glb:
        per_tile.setdefault(g.relative_to(tile_dir).parts[0], []).append(g.stat().st_size)
    pipe = {
        "dibuat_pada": dibuat,
        "citygml": {"berkas_gml": len(gml), "citygml_2_0": len(gml) - v3, "citygml_3_0": v3, "ukuran_byte": sum(f.stat().st_size for f in gml)},
        "impor": {"bangunan_terbaca_staging": stg[0], "dikecualikan_duplikat_dalam_batch": stg[1], "berkas_sumber_di_staging": stg[2]},
        "id_resmi": {"diterbitkan": reg[0], "id_pertama": reg[4], "id_terakhir": reg[5], "diterbitkan_utc": reg[1].isoformat(), "batch_id": list(reg[3])},
        "tile": {"bangunan_di_tile": ver["total"]["fitur_v2"], "segitiga_total": ver["total"]["segitiga_v2"], "bangunan_tinggi_ge_0_1m_postgis": n_tile, "tidak_masuk_tile_tinggi_kurang_0_1m": ver["total"]["tinggi_kurang_0_1m"], "kelurahan_bertile": len(per_tile),
                 "berkas_glb": len(glb), "ukuran_glb_byte": sum(g.stat().st_size for g in glb),
                 "ukuran_folder_3dtiles_byte": sum(p.stat().st_size for p in tile_dir.rglob("*") if p.is_file()), "glb_per_kelurahan": {k: len(v) for k, v in sorted(per_tile.items())}},
        "sumber_angka": "PostGIS core/staging (query di skrip), data-pipeline/raw/citygml, processed/3dtiles, reports/impor_resmi_verifikasi.json",
    }
    (a.keluar / "pipeline.json").write_text(json.dumps(pipe, ensure_ascii=False, indent=2), encoding="utf-8")
    print("pipeline:", json.dumps({k: pipe[k] for k in ("citygml", "impor", "id_resmi")}, ensure_ascii=False))
    print("tile:", {k: v for k, v in pipe["tile"].items() if k != "glb_per_kelurahan"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
