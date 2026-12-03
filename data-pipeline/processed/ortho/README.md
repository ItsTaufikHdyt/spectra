# data-pipeline/processed/ortho/ — orthofoto Api Api (TIDAK ada di repo, dapat dibuat ulang)

## Isi
- `ortho.vrt`: VRT band 1,2,3 (RGB) + 5 (alpha) dari `raw/ortho/Ortho*.tif` (band 4 sumber = salinan topeng, tidak dipakai).
- `ortho_cog.tif`: Cloud Optimized GeoTIFF, WebP q85, EPSG:32650, 5 cm/piksel (±230 MB).
- `tiles/{z}/{x}/{y}.webp`: tile XYZ (Web Mercator), WebP q80 dengan alpha, zoom 12–21 (zoom 21 = ±7,5 cm/piksel, terdekat dengan resolusi asli 5 cm). 8.447 tile, 93 MB (z21: 6.214 tile, 68 MB). Tile tanpa data tidak dibuat.
- `tiles/cakupan.json`: kotak cakupan WGS84 + rentang zoom (dibaca frontend untuk `rectangle`/min-max level).

## Asal data
`raw/ortho/Ortho Clip Api Api.tif`: GeoTIFF 5 band, 49.514 × 30.878 piksel, WGS 84 / UTM 50N (EPSG:32650), 5 cm. Cakupan: hanya
Kelurahan Api Api (±2,5 × 1,5 km). **Sumber, tanggal pemotretan, dan lisensi belum dicatat** di metadata maupun repo.

## Cara membuat ulang
`data-pipeline/scripts/ortho/olah_ortho.sh` (GDAL 3.12 lokal; ±4 menit, 16 inti). `raw/` hanya dibaca (`GDAL_PAM_ENABLED=NO`).

## Penyajian
Dev: middleware Vite (`frontend/vite.config.js`, `lapisanDasarLokal`) melayani `tiles/` di `/lapisan-dasar/ortho/…` langsung dari
folder ini (tidak disalin ke `public/`, tidak ikut build), `Cache-Control: public, max-age=86400`, tile kosong dijawab PNG transparan.
Produksi: alias web server ke folder ini (atau MinIO) dengan header cache yang sama dan fallback tile tak ada ke PNG transparan,
misalnya nginx `location /lapisan-dasar/ortho/ { alias …/tiles/; try_files $uri /lapisan-dasar/kosong.png; expires 1d; }`.
