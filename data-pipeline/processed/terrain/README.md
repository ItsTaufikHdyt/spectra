# data-pipeline/processed/terrain/ — terrain quantized-mesh DTM Api Api (TIDAK ada di repo, dapat dibuat ulang)

- `layer.json` + `{z}/{x}/{y}.terrain` (ter-gzip, ekstensi `octvertexnormals`), level 0–18 (verteks ±1,2 m ≈ DTM 1 m), 979 tile, ±4 MB.
- `cakupan.json`: cakupan dan keterangan (jenis DTM, relatif muka laut, datum belum dikonfirmasi).
- Tinggi = nilai DTM apa adanya: **relatif muka laut, tanpa koreksi geoid** (konsisten dengan bangunan z=0 di tile; Cesium
  menaruhnya di atas ellipsoid). Di luar cakupan dan nodata = 0. Tepi darat cakupan tidak dihaluskan (bisa tampak sebagai tebing).

## Cara membuat ulang
`data-pipeline/scripts/ortho/olah_terrain.sh` (butuh `processed/dem/dem_cog.tif` dan image Docker `tumgis/ctb-quantized-mesh`,
Cesium Terrain Builder, tanpa Cesium ion). Folder kerja `processed/terrain_kerja/`.

## Penyajian
Dev: middleware Vite `/lapisan-dasar/terrain/…` (header `Content-Encoding: gzip` untuk `.terrain`; tile tak ada = 404, Cesium hanya
meminta tile yang tercantum `available` di `layer.json`). Produksi: alias statis dengan header yang sama.
