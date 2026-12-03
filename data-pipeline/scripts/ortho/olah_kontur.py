"""Kontur dari DEM 1 m -> PostGIS topografi.kontur -> tile PNG transparan XYZ (processed/kontur/tiles/). Bisa diulang.

    data-pipeline/.venv/bin/python data-pipeline/scripts/ortho/olah_kontur.py [--interval 1] [--zoom 16-19]

Sumber: raw/ortho/toporaster1m_*.tif (band 1 = tinggi Float32 meter, band 2 = alpha). raw/ BACA-SAJA (GDAL_PAM_ENABLED=NO).
CRS sumber SRGI2013 / UTM 50N; dipakai sebagai EPSG:32650 (selisih kedua kerangka orde sentimeter).
Datum tinggi belum dicatat di metadata sumber: nilai elevasi disimpan apa adanya.

Gaya tile: SATU set untuk kedua tema. Garis amber dengan tepi gelap tipis (casing) terbaca di atas peta dasar terang,
gelap, maupun orthofoto, sehingga tidak perlu dua set tile (dua kali ukuran dan dua jalur cache).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

import subprocess

import numpy as np
import pyogrio
from PIL import Image, ImageDraw, ImageFont
from pyproj import Transformer
from shapely import wkb
from shapely.geometry import LineString, MultiLineString, box
from shapely.ops import transform as sh_transform
from shapely.strtree import STRtree

ENV = {**os.environ, "GDAL_PAM_ENABLED": "NO"}  # raw/ baca-saja: GDAL tidak boleh menulis .aux.xml
AKAR = Path(__file__).resolve().parents[2]  # data-pipeline/
sys.path.append(str(AKAR / "db"))
SUMBER_DIR = AKAR / "raw" / "ortho"
KELUAR = AKAR / "processed" / "kontur"
R = 20037508.342789244
UKURAN = 256
SS = 2  # supersampling agar garis halus
INDEKS_KALI = 5
HALUS_M = 4  # resolusi DEM yang dikonturkan (m)
WARNA = (245, 158, 11, 235)  # amber, garis indeks
WARNA_TIPIS = (245, 158, 11, 170)  # garis biasa lebih tipis dan sedikit transparan
CASING = (13, 24, 32, 150)
LABEL = (255, 247, 230, 255)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def dem_bertopeng(src: Path, dst: Path) -> None:
    """Salin DEM ke processed/ dengan nodata -9999 di area alpha 0 (gdal_contour mengikuti nodata, bukan alpha)."""
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-srcband", "1", "-srcalpha", "-dstnodata", "-9999",
                    "-t_srs", "EPSG:32650", "-co", "COMPRESS=DEFLATE", str(src), str(dst)], check=True, env=ENV)


def buat_kontur(dem: Path, interval: float) -> list[tuple[float, MultiLineString]]:
    # Generalisasi kartografis: DEM 1 m dirata-rata ke 4 m sebelum dikonturkan; tanpa ini derau permukaan kota
    # (bangunan/vegetasi kecil) membuat garis bergerigi dan lingkaran kecil yang tidak terbaca.
    halus = dem.with_suffix(".halus4m.tif")
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-tr", str(HALUS_M), str(HALUS_M), "-r", "average", str(dem), str(halus)], check=True, env=ENV)
    gpkg = dem.with_suffix(".kontur.gpkg")
    gpkg.unlink(missing_ok=True)
    subprocess.run(["gdal_contour", "-q", "-a", "elevasi", "-i", str(interval), "-nln", "kontur", str(halus), str(gpkg)], check=True, env=ENV)
    df = pyogrio.read_dataframe(gpkg)
    hasil = []
    for e, g in zip(df["elevasi"], df.geometry):
        g = g.simplify(1.0)
        if g.is_empty or g.length < 60:  # derau DEM: lingkaran kecil
            continue
        hasil.append((round(float(e), 2), g if isinstance(g, MultiLineString) else MultiLineString([g])))
    return hasil


def simpan_postgis(baris, interval: float, sumber: str) -> None:
    from koneksi import buka_koneksi

    with buka_koneksi() as c:
        c.execute("DELETE FROM topografi.kontur WHERE sumber = %s", (sumber,))
        with c.cursor() as cur:
            cur.executemany(
                "INSERT INTO topografi.kontur (elevasi, indeks, interval_m, sumber, geom) VALUES (%s, %s, %s, %s, ST_GeomFromWKB(%s, 32650))",
                [(e, adalah_indeks(e, interval), interval, sumber, g.wkb) for e, g in baris],
            )
        c.commit()


def adalah_indeks(e: float, interval: float) -> bool:
    return abs(e / (interval * INDEKS_KALI) - round(e / (interval * INDEKS_KALI))) < 1e-6


def baca_postgis(sumber: list[str]):
    from koneksi import buka_koneksi

    with buka_koneksi() as c:
        rows = c.execute("SELECT elevasi, indeks, ST_AsBinary(geom) FROM topografi.kontur WHERE sumber = ANY(%s)", (sumber,)).fetchall()
    ke3857 = Transformer.from_crs(32650, 3857, always_xy=True).transform
    return [(float(e), i, sh_transform(ke3857, wkb.loads(bytes(g)))) for e, i, g in rows]


def batas_tile(z: int, x: int, y: int):
    n = 2**z
    lebar = 2 * R / n
    return (-R + x * lebar, R - (y + 1) * lebar, -R + (x + 1) * lebar, R - y * lebar)


def tile_dari(xm: float, ym: float, z: int):
    n = 2**z
    return int((xm + R) / (2 * R) * n), int((R - ym) / (2 * R) * n)


def render(garis, zoom: tuple[int, int], keluar: Path) -> int:
    pohon = STRtree([g for _, _, g in garis])
    bs = np.array([g.bounds for _, _, g in garis])
    minx, miny, maxx, maxy = bs[:, 0].min(), bs[:, 1].min(), bs[:, 2].max(), bs[:, 3].max()
    font = ImageFont.truetype(FONT, 11 * SS)
    jumlah = 0
    for z in range(zoom[0], zoom[1] + 1):
        x0, y0 = tile_dari(minx, maxy, z)
        x1, y1 = tile_dari(maxx, miny, z)
        hanya_indeks = z <= 15
        tebal = 1.0 if z <= 16 else 1.3
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                bx = batas_tile(z, x, y)
                skala = UKURAN * SS / (bx[2] - bx[0])
                kotak = box(*bx).buffer((bx[2] - bx[0]) * 0.05)
                idx = pohon.query(kotak)
                pilih = [garis[i] for i in idx if not (hanya_indeks and not garis[i][1])]
                if not pilih:
                    continue
                img = Image.new("RGBA", (UKURAN * SS, UKURAN * SS), (0, 0, 0, 0))
                d = ImageDraw.Draw(img)

                def px(c):
                    return [((cx - bx[0]) * skala, (bx[3] - cy) * skala) for cx, cy in c]

                bagian = []
                for e, indeks, g in pilih:
                    for ls in getattr(g.intersection(kotak), "geoms", [g.intersection(kotak)]):
                        if isinstance(ls, LineString) and not ls.is_empty:
                            bagian.append((e, indeks, ls))
                lebar = lambda indeks: (2.6 if indeks else tebal * 0.8) * SS  # noqa: E731
                for _, indeks, ls in bagian:  # tepi gelap dulu, garis di atasnya
                    d.line(px(ls.coords), fill=CASING, width=int(round(lebar(indeks) + (2 if indeks else 1.4) * SS)), joint="curve")
                for _, indeks, ls in sorted(bagian, key=lambda b: b[1]):  # garis indeks digambar terakhir
                    d.line(px(ls.coords), fill=WARNA if indeks else WARNA_TIPIS, width=int(round(lebar(indeks))), joint="curve")
                if z >= 17:  # label elevasi hanya pada garis indeks
                    terpakai = []
                    for e, indeks, ls in bagian:
                        if not indeks or ls.length * skala < 120 * SS:
                            continue
                        p = ls.interpolate(0.5, normalized=True)
                        cx, cy = px([(p.x, p.y)])[0]
                        teks = f"{e:g} m"
                        w, h = d.textbbox((0, 0), teks, font=font)[2:]
                        kot = (cx - w / 2 - 2, cy - h / 2 - 2, cx + w / 2 + 2, cy + h / 2 + 2)
                        if kot[0] < 0 or kot[1] < 0 or kot[2] > UKURAN * SS or kot[3] > UKURAN * SS:
                            continue  # label terpotong tepi tile: lewati
                        if any(not (kot[2] < a[0] or kot[0] > a[2] or kot[3] < a[1] or kot[1] > a[3]) for a in terpakai):
                            continue
                        terpakai.append(kot)
                        d.text((cx - w / 2, cy - h / 2), teks, font=font, fill=LABEL, stroke_width=3 * SS // 2, stroke_fill=CASING[:3] + (230,))
                out = keluar / str(z) / str(x)
                out.mkdir(parents=True, exist_ok=True)
                img.resize((UKURAN, UKURAN), Image.LANCZOS).save(out / f"{y}.png", optimize=True)
                jumlah += 1
    return jumlah, (minx, miny, maxx, maxy)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--zoom", default="16-19")  # di bawah 16 garis 1 m terlalu rapat dan tile diperbesar menjadi gumpalan
    a = ap.parse_args()
    zoom = tuple(int(v) for v in a.zoom.split("-"))
    KELUAR.mkdir(parents=True, exist_ok=True)
    sumber = sorted(SUMBER_DIR.glob("toporaster*.tif"))
    if not sumber:
        print("Tidak ada raw/ortho/toporaster*.tif", file=sys.stderr)
        return 1
    elevasi = []
    for s in sumber:
        dem = KELUAR / f"dem_{s.stem}.tif"
        dem_bertopeng(s, dem)
        baris = buat_kontur(dem, a.interval)
        simpan_postgis(baris, a.interval, s.name)
        elevasi += [e for e, _ in baris]
        print(f"[kontur] {s.name}: {len(baris)} garis, elevasi {min(elevasi):g}..{max(elevasi):g} m")
    garis = baca_postgis([s.name for s in sumber])
    tiles = KELUAR / "tiles"
    for p in sorted(tiles.rglob("*"), key=lambda q: len(q.parts), reverse=True) if tiles.exists() else []:
        p.unlink() if p.is_file() else p.rmdir()  # tile lama dibuang, termasuk zoom yang tidak lagi dibuat
    n, (minx, miny, maxx, maxy) = render(garis, zoom, tiles)
    ke4326 = Transformer.from_crs(3857, 4326, always_xy=True).transform
    (b, s_), (t, u) = ke4326(minx, miny), ke4326(maxx, maxy)
    (tiles / "cakupan.json").write_text(json.dumps({
        "barat": b, "selatan": s_, "timur": t, "utara": u, "zoom": a.zoom, "interval_m": a.interval,
        "indeks_tiap_m": a.interval * INDEKS_KALI, "elevasi_min": min(elevasi), "elevasi_maks": max(elevasi),
        "sumber": [s.name for s in sumber], "datum_tinggi": "belum dicatat",
    }, indent=1))
    print(f"[kontur] {n} tile PNG zoom {a.zoom}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
