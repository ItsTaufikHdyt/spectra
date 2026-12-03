"""Elevasi DTM di bawah tapak tiap bangunan -> topografi.dasar_bangunan (migrasi 0016). Bisa diulang.

    data-pipeline/.venv/bin/python data-pipeline/scripts/ortho/dasar_dtm.py [--slug api_api]

Butuh processed/dem/dem_cog.tif (olah_dem.sh). Nilai = persentil 10 piksel DTM 1 m yang pusatnya di dalam tapak.
Alasan p10: minimum terlalu peka pada piksel parit/saluran di tepi tapak (bangunan tenggelam), median membuat sisi
hilir bangunan di lereng melayang; p10 menaruh dasar sedikit di bawah hampir seluruh tanah tapak.
Tapak < 1 piksel atau tanpa tapak: nilai piksel di titik pusat (tapak, atau bbox geometri LOD2). Di luar cakupan: NULL.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
from shapely import wkb

ENV = {**os.environ, "GDAL_PAM_ENABLED": "NO"}
AKAR = Path(__file__).resolve().parents[2]
sys.path.append(str(AKAR / "db"))
DEM = AKAR / "processed" / "dem" / "dem_cog.tif"
NODATA = -9999


def baca_raster(src: Path, tmp: Path, nama: str, dtype) -> np.ndarray:
    """Raster -> ENVI mentah -> numpy (venv tanpa osgeo)."""
    out = tmp / f"{nama}.bil"
    subprocess.run(["gdal_translate", "-q", "-b", "1", "-of", "ENVI", str(src), str(out)], check=True, env=ENV)
    return np.fromfile(out, dtype=dtype)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", default="api_api")
    a = ap.parse_args()
    from koneksi import buka_koneksi

    info = json.loads(subprocess.run(["gdalinfo", "-json", str(DEM)], capture_output=True, text=True, check=True, env=ENV).stdout)
    w, h = info["size"]
    gx0, dx, _, gy0, _, dy = info["geoTransform"]
    with buka_koneksi() as c:
        rows = c.execute(
            "SELECT id, ST_AsBinary(footprint), ST_AsBinary(COALESCE(pusat_footprint, ST_Centroid(ST_Envelope(geometri_lod2)))) "
            "FROM core.bangunan WHERE slug = %s ORDER BY id", (a.slug,)).fetchall()
    ids = [r[0] for r in rows]
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        tapak = [(i + 1, wkb.loads(bytes(r[1]))) for i, r in enumerate(rows) if r[1] is not None]
        gpd.GeoDataFrame({"idx": [i for i, _ in tapak]}, geometry=[g for _, g in tapak], crs=32650).to_file(tmp / "tapak.gpkg")
        subprocess.run(["gdal_rasterize", "-q", "-a", "idx", "-ot", "Int32", "-init", "0", "-te", str(gx0), str(gy0 + dy * h),
                        str(gx0 + dx * w), str(gy0), "-ts", str(w), str(h), str(tmp / "tapak.gpkg"), str(tmp / "idx.tif")], check=True, env=ENV)
        z = baca_raster(DEM, tmp, "dem", np.float32)
        idx = baca_raster(tmp / "idx.tif", tmp, "idx", np.int32)
    assert z.size == idx.size == w * h, "raster tapak tidak sejajar DEM"
    sah = (idx > 0) & (z != NODATA)
    urut = np.argsort(idx[sah], kind="stable")
    ki, kz = idx[sah][urut], z[sah][urut]
    batas = np.flatnonzero(np.diff(ki)) + 1
    p10 = {int(g[0]): (float(np.percentile(v, 10)), len(v)) for g, v in zip(np.split(ki, batas), np.split(kz, batas)) if len(g)}
    # Rentang tanah dalam tapak (p90 - p10): bangunan berdasar datar di lereng/tebing pasti terbenam di sisi atasnya.
    rentang = np.array([np.percentile(v, 90) - np.percentile(v, 10) for v in np.split(kz, batas) if len(v)])
    print(f"[dasar_dtm] rentang tanah dalam tapak p90-p10: >0,5 m {int((rentang > 0.5).sum())}, >1 m {int((rentang > 1).sum())}, "
          f">2 m {int((rentang > 2).sum())} dari {len(rentang)} bangunan")

    hasil, z2d = [], z.reshape(h, w)
    for i, (id_, _, pusat) in enumerate(rows, start=1):
        if i in p10:
            hasil.append((id_, round(p10[i][0], 3), "p10_tapak", p10[i][1]))
            continue
        p = wkb.loads(bytes(pusat)) if pusat is not None else None
        col, row = (int((p.x - gx0) / dx), int((p.y - gy0) / dy)) if p is not None else (-1, -1)
        v = float(z2d[row, col]) if 0 <= row < h and 0 <= col < w else NODATA
        hasil.append((id_, round(v, 3), "titik_pusat", 1) if v != NODATA else (id_, None, "luar_cakupan", 0))
    with buka_koneksi() as c:
        c.execute("DELETE FROM topografi.dasar_bangunan WHERE id = ANY(%s)", (ids,))
        with c.cursor() as cur:
            cur.executemany("INSERT INTO topografi.dasar_bangunan (id, sumber_dem, z_dasar_dtm, metode, n_piksel) VALUES (%s, %s, %s, %s, %s)",
                            [(i, "toporaster1m_Api_Api.tif", zz, m, n) for i, zz, m, n in hasil])
        c.commit()
    hitung = {m: sum(1 for x in hasil if x[2] == m) for m in ("p10_tapak", "titik_pusat", "luar_cakupan")}
    nilai = [x[1] for x in hasil if x[1] is not None]
    print(f"[dasar_dtm] {a.slug}: {len(hasil)} bangunan, {hitung}, tanpa tapak: {sum(r[1] is None for r in rows)}, "
          f"z {min(nilai):.2f}..{max(nilai):.2f} m")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
