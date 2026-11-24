#!/usr/bin/env python3
"""Parameter kamera untuk render aset (dari PostGIS): bangunan hero dan kotak tampilan tiap kelurahan.

  data-pipeline/.venv/bin/python scripts/ekspor_aset_desain/siapkan_kamera.py [--keluar DIR]

Keluaran: DIR/kamera.json (dibaca render_aset.cjs). Baca-saja. Pusat tiap kelurahan = tengah kotak persentil 5-95 posisi bangunan
(kelurahan_administratif); jarak kamera R = 0,8 x bentang terbesar (x, atau y x 1,5), dibatasi 350-5000 m.
"""

import argparse
import json
import math
import sys

sys.dont_write_bytecode = True  # tidak menulis __pycache__ ke dalam repo
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "data-pipeline" / "db"))
from koneksi import buka_koneksi  # noqa: E402

HERO_ID = "BTG-BLD-021482"  # bangunan paling dekat ke pusat sebaran bangunan Bontang Kuala (tinggi 6-14 m, luas 90-400 m2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keluar", type=Path, default=Path("/mnt/itstaufikhdyt/Programming/Design/spectra/aset-spectra"))
    a = ap.parse_args()
    if REPO in a.keluar.resolve().parents or a.keluar.resolve() == REPO:
        raise SystemExit("--keluar tidak boleh di dalam repo: skrip ini hanya membaca repo dan menulis paket di luarnya")
    with buka_koneksi() as c:
        h = c.execute("""SELECT id, gml_id, slug, kelurahan_administratif, tinggi, jumlah_lantai, luas_tapak, qc_flag, z_dasar_sumber,
                                st_x(st_transform(pusat_footprint,4326)), st_y(st_transform(pusat_footprint,4326))
                         FROM core.bangunan WHERE id = %s""", (HERO_ID,)).fetchone()
        kel = c.execute("""SELECT kelurahan_administratif,
               percentile_cont(0.05) WITHIN GROUP (ORDER BY st_x(st_transform(pusat_footprint,4326))), percentile_cont(0.95) WITHIN GROUP (ORDER BY st_x(st_transform(pusat_footprint,4326))),
               percentile_cont(0.05) WITHIN GROUP (ORDER BY st_y(st_transform(pusat_footprint,4326))), percentile_cont(0.95) WITHIN GROUP (ORDER BY st_y(st_transform(pusat_footprint,4326))),
               count(*) FROM core.bangunan WHERE kelurahan_administratif IS NOT NULL GROUP BY 1 ORDER BY 1""").fetchall()
    out = {"hero": {"id": h[0], "gml_id": h[1], "kelurahan_sumber": h[2], "kelurahan_administratif": h[3], "tinggi_m": float(h[4]), "jumlah_lantai": h[5],
                    "luas_tapak_m2": float(h[6]), "qc_flag": h[7], "z_dasar_sumber_m": float(h[8]) if h[8] is not None else None, "lon": h[9], "lat": h[10],
                    "jarak_kamera_m": 420, "heading_derajat": 300, "pitch_derajat": -35,
                    "sumber": "PostGIS core.bangunan WHERE id = 'BTG-BLD-021482'"}, "kelurahan": {}}
    for slug, x0, x1, y0, y1, n in kel:
        mlat = (y0 + y1) / 2
        ex = (x1 - x0) * 111320 * math.cos(math.radians(mlat))
        ey = (y1 - y0) * 110574
        out["kelurahan"][slug] = {"lon": round((x0 + x1) / 2, 6), "lat": round(mlat, 6), "bentang_x_m": round(ex), "bentang_y_m": round(ey),
                                  "jarak_kamera_m": round(min(5000, max(350, 0.8 * max(ex, ey * 1.5)))), "heading_derajat": 0, "pitch_derajat": -40, "jumlah_bangunan": n}
    a.keluar.mkdir(parents=True, exist_ok=True)
    (a.keluar / "kamera.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out["hero"], ensure_ascii=False)); print({k: v["jarak_kamera_m"] for k, v in out["kelurahan"].items()})


main()
