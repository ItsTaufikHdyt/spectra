#!/usr/bin/env bash
# DTM (processed/dem/dem_cog.tif, dari olah_dem.sh) -> terrain quantized-mesh (processed/terrain/). Bisa diulang.
#   data-pipeline/scripts/ortho/olah_terrain.sh
# Cesium Terrain Builder lewat Docker (tumgis/ctb-quantized-mesh), tanpa Cesium ion.
# Tinggi = nilai DTM apa adanya (relatif muka laut, TANPA koreksi geoid; sama dengan bangunan z=0 di tile).
# Nodata/di luar cakupan = 0. Tepi cakupan tidak dihaluskan. Level maks 18 (jarak verteks ±1,2 m ≈ resolusi DTM 1 m).
set -euo pipefail
export GDAL_PAM_ENABLED=NO
AKAR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DEM="$AKAR/processed/dem/dem_cog.tif"
KELUAR="$AKAR/processed/terrain"
KERJA="$AKAR/processed/terrain_kerja"
IMAGE="${CTB_IMAGE:-tumgis/ctb-quantized-mesh:latest}"
MAKS="${MAKS_LEVEL:-18}"
[[ -f "$DEM" ]] || { echo "Belum ada $DEM; jalankan olah_dem.sh dulu" >&2; exit 1; }
mkdir -p "$KELUAR" "$KERJA"
find "$KELUAR" -mindepth 1 -delete

echo "[terrain] DTM -> EPSG:4326, nodata -> 0"
gdalwarp -q -overwrite -b 1 -t_srs EPSG:4326 -r bilinear -srcnodata -9999 -dstnodata 0 "$DEM" "$KERJA/dtm4326.tif"
gdal_edit -unsetnodata "$KERJA/dtm4326.tif"

jalankan() { docker run --rm --user "$(id -u):$(id -g)" -v "$KERJA:/in:ro" -v "$KELUAR:/out" "$IMAGE" "$@"; }
echo "[terrain] ctb-tile level 0-$MAKS"
jalankan ctb-tile -q -f Mesh -C -N -s "$MAKS" -e 0 -o /out /in/dtm4326.tif
jalankan ctb-tile -q -f Mesh -C -N -l -s "$MAKS" -e 0 -o /out /in/dtm4326.tif
python3 - "$KELUAR" <<'PY'
import json, sys
from osgeo import gdal
d = sys.argv[1]
c = gdal.Info(f"{d}/../dem/dem_cog.tif", format="json")["wgs84Extent"]["coordinates"][0]
xs, ys = [p[0] for p in c], [p[1] for p in c]
json.dump({"barat": min(xs), "selatan": min(ys), "timur": max(xs), "utara": max(ys), "jenis": "DTM", "tinggi": "relatif muka laut, tanpa koreksi geoid",
           "datum_tinggi": "belum dikonfirmasi", "cakupan": "Kelurahan Api Api", "sumber": "toporaster1m_Api_Api.tif"}, open(f"{d}/cakupan.json", "w"), indent=1)
PY
echo "[terrain] selesai: $(find "$KELUAR" -name '*.terrain' | wc -l) tile, $(du -sh "$KELUAR" | cut -f1)"
