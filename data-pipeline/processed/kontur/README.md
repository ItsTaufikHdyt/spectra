# data-pipeline/processed/kontur/ — kontur Api Api (TIDAK ada di repo, dapat dibuat ulang)

## Isi
- `dem_toporaster1m_Api_Api.tif`: DEM sumber dengan nodata -9999 di area alpha 0, EPSG:32650.
- `dem_toporaster1m_Api_Api.halus4m.tif`: DEM dirata-rata ke 4 m (generalisasi; tanpa ini derau kota membuat garis bergerigi).
- `dem_toporaster1m_Api_Api.kontur.gpkg`: hasil `gdal_contour` (interval 1 m, kolom `elevasi`).
- Ditampilkan sebagai "Garis kontur" (imagery; menempel di Relief 3D bila menyala).
- `tiles/{z}/{x}/{y}.png`: tile XYZ PNG transparan, zoom 16–19 (954 tile, 14 MB). Garis 1 m tipis, garis indeks tiap 5 m tebal,
  label elevasi pada garis indeks di zoom >= 17. SATU set gaya untuk kedua tema: amber dengan tepi gelap tipis, terbaca di peta
  dasar terang, gelap, dan orthofoto.
- `tiles/cakupan.json`: cakupan WGS84, zoom, interval, rentang elevasi, sumber, `datum_tinggi: "belum dicatat"`.

Garis disimpan di PostGIS `topografi.kontur` (migrasi 0015): `elevasi` (m), `indeks`, `interval_m`, `sumber`, `geom`
MultiLineString EPSG:32650; tile dirender dari tabel itu.

## Asal data
`raw/ortho/toporaster1m_Api_Api.tif`: raster Float32 1 m (band 1 tinggi, band 2 alpha), −0,7 s.d. 22,1 m, SRGI2013 / UTM 50N
(dipakai sebagai EPSG:32650; selisih orde cm). Bukan kontur vektor: kontur DIBUAT dari DEM ini. **Datum tinggi, jenis model (DTM atau
DSM), sumber, dan tahun belum dicatat.** Cakupan sama dengan orthofoto (Api Api).

## Cara membuat ulang
`data-pipeline/.venv/bin/python data-pipeline/scripts/ortho/olah_kontur.py [--interval 1] [--zoom 16-19]` (±30 detik; butuh PostGIS
dev hidup dan migrasi 0015). Baris lama dari sumber yang sama dihapus dulu, tile lama dibuang.

## Penyajian
Sama dengan orthofoto (`/lapisan-dasar/kontur/…`, lihat `../ortho/README.md`).
