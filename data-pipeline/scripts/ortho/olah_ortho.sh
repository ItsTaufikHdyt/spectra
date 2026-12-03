#!/usr/bin/env bash
# Orthofoto raw/ortho/Ortho*.tif -> VRT -> COG -> tile XYZ WebP (processed/ortho/). Bisa diulang (menimpa hasil lama).
#   data-pipeline/scripts/ortho/olah_ortho.sh            # zoom 12..21
#   ZOOM=12-18 data-pipeline/scripts/ortho/olah_ortho.sh # uji cepat
# raw/ BACA-SAJA: GDAL_PAM_ENABLED=NO mencegah GDAL menulis .aux.xml di sebelah sumber.
# Band sumber: 1-3 RGB, 4 = salinan topeng (statistik identik dengan alpha), 5 = alpha -> dipakai 1,2,3,5.
# Zoom 21 (7,5 cm/piksel) adalah zoom terdekat dengan resolusi asli 5 cm; jangan lebih tinggi.
set -euo pipefail
export GDAL_PAM_ENABLED=NO GDAL_CACHEMAX=2048
AKAR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SUMBER="$AKAR/raw/ortho"
KELUAR="$AKAR/processed/ortho"
ZOOM="${ZOOM:-12-21}"
mkdir -p "$KELUAR"

shopt -s nullglob
berkas=("$SUMBER"/Ortho*.tif)
[[ ${#berkas[@]} -gt 0 ]] || { echo "Tidak ada raw/ortho/Ortho*.tif" >&2; exit 1; }

echo "[ortho] VRT dari ${#berkas[@]} berkas"
gdalbuildvrt -overwrite -b 1 -b 2 -b 3 -b 5 "$KELUAR/ortho.vrt" "${berkas[@]}"
python3 - "$KELUAR/ortho.vrt" <<'PY'
import sys; from osgeo import gdal
ds = gdal.Open(sys.argv[1], gdal.GA_Update); ds.GetRasterBand(4).SetColorInterpretation(gdal.GCI_AlphaBand); ds = None
PY

echo "[ortho] COG (WebP q85)"
gdal_translate -of COG -co COMPRESS=WEBP -co QUALITY=85 -co NUM_THREADS=ALL_CPUS -co BIGTIFF=YES \
  "$KELUAR/ortho.vrt" "$KELUAR/ortho_cog.tif"

echo "[ortho] tile XYZ WebP q80 zoom $ZOOM"
# folder tile lama dibuang agar zoom yang tidak lagi dibuat tidak tertinggal
[[ -d "$KELUAR/tiles" ]] && find "$KELUAR/tiles" -mindepth 1 -delete
gdal2tiles --xyz --zoom="$ZOOM" --tiledriver=WEBP --webp-quality=80 --resampling=bilinear \
  --webviewer=none --processes="$(nproc)" --exclude "$KELUAR/ortho_cog.tif" "$KELUAR/tiles"

# Cakupan (WGS84) untuk frontend: rectangle UrlTemplateImageryProvider.
gdalinfo -json "$KELUAR/ortho_cog.tif" | python3 -c "
import json,sys; d=json.load(sys.stdin); c=d['wgs84Extent']['coordinates'][0]
xs=[p[0] for p in c]; ys=[p[1] for p in c]
json.dump({'barat':min(xs),'selatan':min(ys),'timur':max(xs),'utara':max(ys),'zoom':'$ZOOM'}, open('$KELUAR/tiles/cakupan.json','w'), indent=1)"
echo "[ortho] selesai: $(find "$KELUAR/tiles" -name '*.webp' | wc -l) tile, $(du -sh "$KELUAR/tiles" | cut -f1)"
