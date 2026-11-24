# scripts/ekspor_aset_desain/ — paket aset untuk desainer

Menyusun paket aset (SVG/GeoJSON batas kelurahan, statistik, angka pipeline, render dari aplikasi) untuk desain homepage dan materi lain.
**Hanya membaca repo** (PostGIS dev, `data-pipeline/processed/geojson`, `raw/citygml` hanya ukuran/nama berkas, `processed/3dtiles`, `reports/`) dan
**menulis di luar repo** (bawaan `/mnt/itstaufikhdyt/Programming/Design/spectra/aset-spectra`). Ketiga skrip menolak `--keluar` yang berada di dalam repo.

| Skrip | Fungsi |
|---|---|
| `buat_aset_data.py` | `kelurahan.svg/.geojson` (< 300 KB, EPSG:32650 / 4326), `batas-kota-bukan-garis-pantai.svg`, `statistik.json`, `pipeline.json` |
| `siapkan_kamera.py` | `kamera.json`: bangunan hero dan kotak tampilan tiap kelurahan (dari PostGIS) |
| `render_aset.cjs` | hero, per kelurahan, dan tangkapan UI (gelap/terang) lewat Playwright; butuh `./dev.sh` berjalan |

```
data-pipeline/docker/db.sh naik
data-pipeline/.venv/bin/python scripts/ekspor_aset_desain/buat_aset_data.py [--keluar DIR]
data-pipeline/.venv/bin/python scripts/ekspor_aset_desain/siapkan_kamera.py [--keluar DIR]
./dev.sh                                          # terminal lain
node scripts/ekspor_aset_desain/render_aset.cjs semua [--keluar DIR]
```
Catatan: aset homepage di dalam aplikasi dibuat oleh skrip lain, `frontend/tests/browser/rekam_aset_homepage.cjs`.
