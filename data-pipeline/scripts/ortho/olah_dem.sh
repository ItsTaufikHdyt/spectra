#!/usr/bin/env bash
# DTM 1 m raw/ortho/toporaster*.tif -> COG (pembacaan nilai) + tile XYZ WebP warna elevasi x hillshade (processed/dem/). Bisa diulang.
#   data-pipeline/scripts/ortho/olah_dem.sh
# raw/ BACA-SAJA (GDAL_PAM_ENABLED=NO). DEM TIDAK dihaluskan. Zoom maks 17 (±1,2 m/piksel) = setara resolusi 1 m.
# Warna: palet berurutan viridis (bukan pelangi), skala diregangkan di 0-3 m agar beda pesisir rendah (banjir/rob) terlihat.
set -euo pipefail
export GDAL_PAM_ENABLED=NO
AKAR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KELUAR="$AKAR/processed/dem"
ZOOM="${ZOOM:-12-17}"
mkdir -p "$KELUAR"
shopt -s nullglob
sumber=("$AKAR"/raw/ortho/toporaster*.tif)
[[ ${#sumber[@]} -gt 0 ]] || { echo "Tidak ada raw/ortho/toporaster*.tif" >&2; exit 1; }

echo "[dem] COG (nodata -9999 di area alpha 0; SRGI2013 UTM 50N -> EPSG:32650, selisih orde cm)"
gdalwarp -q -overwrite -srcband 1 -srcalpha -dstnodata -9999 -t_srs EPSG:32650 -of COG \
  -co COMPRESS=DEFLATE -co PREDICTOR=FLOATING_POINT "${sumber[@]}" "$KELUAR/dem_cog.tif"

echo "[dem] hillshade multiarah"
gdaldem hillshade -q -multidirectional -compute_edges "$KELUAR/dem_cog.tif" "$KELUAR/hillshade.tif"

echo "[dem] warna x hillshade -> RGBA"
python3 - "$KELUAR" <<'PY'
import json, sys
import numpy as np
from osgeo import gdal
gdal.UseExceptions()
d = sys.argv[1]
VIRIDIS = ["#440154", "#482475", "#414487", "#355f8d", "#2a788e", "#21918c", "#22a884", "#44bf70", "#7ad151", "#bddf26", "#fde725"]
SKALA = [(0, 0.0), (1, 0.2), (2, 0.35), (3, 0.5), (5, 0.62), (10, 0.8), (21, 1.0)]  # meter -> posisi palet
rgb = np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in VIRIDIS], dtype=np.float32)
warna = lambda t: np.stack([np.interp(t, np.linspace(0, 1, len(VIRIDIS)), rgb[:, k]) for k in range(3)], -1)
src = gdal.Open(f"{d}/dem_cog.tif")
z = src.GetRasterBand(1).ReadAsArray()
sah = z != -9999
t = np.interp(z, [m for m, _ in SKALA], [p for _, p in SKALA])
hs_ds = gdal.Open(f"{d}/hillshade.tif")  # simpan referensi: dataset yang dilepas membuat band tidak sah
hs = hs_ds.GetRasterBand(1).ReadAsArray().astype(np.float32)
redup = np.clip(0.6 + 0.4 * hs / 200.0, 0.6, 1.1)  # hillshade halus: relief terbaca tanpa menggelapkan warna
c = np.clip(warna(t) * redup[..., None], 0, 255).astype(np.uint8)
out = gdal.GetDriverByName("GTiff").Create(f"{d}/dem_warna.tif", src.RasterXSize, src.RasterYSize, 4, gdal.GDT_Byte, ["COMPRESS=DEFLATE"])
out.SetGeoTransform(src.GetGeoTransform()); out.SetProjection(src.GetProjection())
for k in range(3):
    out.GetRasterBand(k + 1).WriteArray(c[..., k])
out.GetRasterBand(4).WriteArray(np.where(sah, 255, 0).astype(np.uint8))
out.GetRasterBand(4).SetColorInterpretation(gdal.GCI_AlphaBand)
out = None
leg = [{"m": m, "p": p, "warna": "#%02x%02x%02x" % tuple(int(v) for v in warna(np.array(p)))} for m, p in SKALA]
json.dump({"legenda": leg, "min": float(z[sah].min()), "maks": float(z[sah].max())}, open(f"{d}/legenda.json", "w"))
PY

echo "[dem] tile XYZ WebP zoom $ZOOM"
[[ -d "$KELUAR/tiles" ]] && find "$KELUAR/tiles" -mindepth 1 -delete
gdal2tiles -q --xyz --zoom="$ZOOM" --tiledriver=WEBP --webp-quality=90 --resampling=bilinear --webviewer=none \
  --processes="$(nproc)" --exclude "$KELUAR/dem_warna.tif" "$KELUAR/tiles"

python3 - "$KELUAR" "$ZOOM" "$(basename "${sumber[0]}")" <<'PY'
import json, sys
from osgeo import gdal
d, zoom, sumber = sys.argv[1:4]
c = gdal.Info(f"{d}/dem_cog.tif", format="json")["wgs84Extent"]["coordinates"][0]
xs, ys = [p[0] for p in c], [p[1] for p in c]
leg = json.load(open(f"{d}/legenda.json"))
json.dump({"barat": min(xs), "selatan": min(ys), "timur": max(xs), "utara": max(ys), "zoom": zoom, "jenis": "DTM",
           "datum_tinggi": "belum dikonfirmasi", "sumber": sumber, **leg}, open(f"{d}/tiles/cakupan.json", "w"), indent=1)
PY
echo "[dem] selesai: $(find "$KELUAR/tiles" -name '*.webp' | wc -l) tile, $(du -sh "$KELUAR/tiles" | cut -f1)"
