# data-pipeline/processed/dem/ — DTM Api Api (TIDAK ada di repo, dapat dibuat ulang)

Jenis: **DTM (permukaan tanah)**, dikonfirmasi pemilik data. Datum tinggi, sumber, tahun, lisensi: **belum dicatat**.

## Isi
- `dem_cog.tif`: COG Float32 1 m, EPSG:32650, nodata -9999 (area alpha 0 sumber). Dibaca backend `GET /api/elevasi` (gdallocationinfo)
  dan oleh `dasar_dtm.py` / `olah_terrain.sh`. TIDAK dihaluskan.
- `hillshade.tif`, `dem_warna.tif`: perantara warna elevasi.
- `tiles/{z}/{x}/{y}.webp`: "Warna elevasi" (hipsometrik viridis x hillshade multiarah halus), zoom 12–17 (17 ≈ 1,2 m/piksel = setara 1 m), 66 tile, ±0,3 MB.
  Skala warna diregangkan di 0–3 m (pesisir rendah, banjir/rob): titik henti 0/1/2/3/5/10/21 m.
- `tiles/cakupan.json`: cakupan WGS84, zoom, legenda (`m`, posisi palet `p`, warna), jenis, datum.

## Cara membuat ulang
`data-pipeline/scripts/ortho/olah_dem.sh` (GDAL lokal, beberapa detik). Sumber `raw/ortho/toporaster1m_Api_Api.tif` hanya dibaca.
