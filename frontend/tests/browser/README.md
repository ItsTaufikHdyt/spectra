# Uji browser tema (regresi)

Menguji tema terang/gelap/sistem dan basemap di Chromium headless dengan GPU sungguhan. Tidak ikut `npm test` (butuh browser dan dev server).

## Prasyarat
- Dev server frontend di `http://localhost:3000` (`cd frontend && npm run dev`). Backend tidak wajib (galat 500 `/api/layers` disaring).
- `frontend/public/tiles/` terisi (`04_build_master.py --sync`) agar model 3D termuat.
- Playwright dan Chromium. Atur `PLAYWRIGHT_DIR` dan `CHROME_PATH` bila bukan lokasi bawaan skrip. `GPU_ARGS=swiftshader` untuk perender perangkat lunak.

## Menjalankan (uji tema)
```
node frontend/tests/browser/uji_tema.cjs
SHOT_DIR=/tmp/x node frontend/tests/browser/uji_tema.cjs   # + tangkapan layar
```
Kode keluar 1 bila ada uji gagal.

**Semua uji sekaligus:** `cd frontend && npm run test:browser` (menjalankan `uji_tema.cjs` lalu `uji_tata_letak.cjs`; backend tidak perlu, `/api` dipalsukan 500).

Pengukuran (bukan lulus/gagal): `ukur_performa.cjs` (FPS/GPU, env `TEMA`, `MODE`, `VIEWPORT`, `APP_URL`; `--keluar x.json`) dan `ukur_kontras.cjs` (kontras bangunan vs basemap per kandidat).

## Yang diuji
1. Kontras `edge` terhadap ink/panel/raised, kedua tema, >= 3:1 (dihitung dari `src/assets/main.css`).
2. Tema awal tanpa kedipan (OS terang, OS gelap, pilihan gelap tersimpan di OS terang); mode Sistem mengikuti perubahan OS lewat CDP tanpa reload; pilihan bertahan setelah reload; `localStorage` diblokir tetap jalan.
3. Basemap: Esri terang/gelap termuat; Otomatis mengikuti tema; pilihan manual (satelit) tidak tertimpa; fallback OSM dengan atribusi saat `arcgisonline.com` diblokir; konsol tanpa galat baru.

## Belum tercakup
Uji sorotan bangunan dan warna campuran (klik bangunan, ganti tema, batalkan) serta kontras bangunan terhadap basemap diukur manual di Tahap 2 (bukti: `docs/desain/uji-tema/`); skrip otomatisnya belum ada. Mengandalkan label tombol UI (`Tema terang/gelap/mengikuti perangkat`, `Citra satelit`); ubah skrip bila label berubah.

## Kondisi Terkini
`uji_terkini.cjs` (22 uji: kedua tema, data asli, backend mati, `stale`, FIRMS belum dikonfigurasi, tanpa request langsung ke host luar, kontras teks, GPU diam) **tidak ikut `test:browser`**: butuh backend dengan kode terbaru di balik proxy `/api`, internet di sisi backend, dan `FIRMS_MAP_KEY`. Jalankan: `APP_URL=http://localhost:3001 SHOT_DIR=docs/desain/terkini node frontend/tests/browser/uji_terkini.cjs`.

## Homepage ("/")
`uji_homepage.cjs` (38 uji; ikut `npm run test:browser`): tanpa request Cesium/tile 3D/host luar saat membuka "/", angka = `/api/statistik`, tanpa penanda mockup, heading, alt gambar, meta/og, kontras teks (termasuk teks di atas render hero, diukur dengan teks dibuat transparan lalu piksel latar disampel), tema (render ikut tema, tersinkron ke `/peta`), "Masuk ke Digital Twin", `/peta?kelurahan=<slug>` (3 kelurahan) dan `/peta?panel=lapisan`, HP 360 px dan `prefers-reduced-motion`. Butuh backend (PostGIS hidup). Paling bermakna terhadap build produksi: `npm run build`, `SPECTRA_API_URL=http://127.0.0.1:8100 npm run preview`, lalu `APP_URL=http://localhost:4173 node tests/browser/uji_homepage.cjs`.

`rekam_aset_homepage.cjs [hero|cerita|viewer|og|semua]` merekam render hero/pita cerita/kartu Digital Twin (gelap dan terang) ke `src/assets/homepage/*.webp` (< 400 KB), `hero-anotasi.json` (kamera dan bangunan di tengah frame, atribut dari tile), dan `public/og-image.jpg`. Butuh dev server (`npm run dev`); target bangunan berasal dari PostGIS dan diverifikasi lewat pick.

## Keluaran tangkapan layar
Uji menulis tangkapan layar ke `frontend/tests/browser/hasil/` (di-ignore git; bisa diganti dengan `SHOT_DIR=<folder>`). Jangan menaruh keluaran uji di `docs/`: yang di-commit hanya dokumentasi yang sengaja dipilih (mis. perbandingan dengan mockup).

## Analisis spasial
`uji_analisis.cjs` (kedua tema; desktop dan 360 px; draf tidak bocor ke network publik, "Sedang diperbarui", kartu bangunan, fasilitas, mode admin dan token, keyboard, kontras, FPS pewarnaan) **tidak ikut `test:browser`**: butuh backend sungguhan di atas **salinan** basis data, agar tidak ada yang diverifikasi di DB dev. Perlu PostGIS dev yang sudah berisi versi lapisan geoportal.

1. Salin basis data dev ke basis data baru `spectra_uji` di kontainer `spectra-postgis-dev` (buat basis data, lalu salurkan dump ke dalamnya).
2. `SPECTRA_DB_NAME=spectra_uji backend/.venv/bin/python frontend/tests/browser/siapkan_data_uji_analisis.py data.json`
3. Backend: `SPECTRA_DB_NAME=spectra_uji SPECTRA_ADMIN_TOKEN=... backend/.venv/bin/uvicorn app.main:app --app-dir backend --port 8101` (token minimal 32 karakter; simpan juga di berkas `token`).
4. Frontend: `SPECTRA_API_URL=http://127.0.0.1:8101 npx vite --port 3001 --strictPort`
5. `APP_URL=http://localhost:3001 DATA=data.json TOKEN_FILE=token node frontend/tests/browser/uji_analisis.cjs` (`TANPA_FPS=1` melewati FPS).

`uji_tema.cjs` juga menguji panel Analisis di kedua tema dengan API palsu. `uji_analisis_mock.cjs` (ikut `test:browser`, tanpa backend) menguji muat ulang kartu bangunan, banding, pesan status admin, label gabungan usang, dan pengumuman pembaca layar.

`uji_tata_letak.cjs` juga menjaga render: 0 frame saat diam di pose pemicu, `timeSinceMoved` berjalan, dan jumlah tile di 3 pose sama dengan baseline tanpa `stabilkanKamera.js` (baseline memakai `page.route`, hanya di dev server).

## Lapisan dasar (orthofoto, relief DTM, kontur, warna elevasi)
`uji_lapisan_dasar.cjs` (31 uji; butuh `./dev.sh` dan `data-pipeline/processed/{ortho,kontur,dem,terrain,buildings}`): 0 request saat dibuka, tile hanya di dalam cakupan, tanpa 4xx, legenda dan kredit, kesejajaran ortho vs bangunan (`ukur_geser.py`), Relief 3D menukar Api Api ke varian `api_api_dtm`, 10 sampel bangunan (`sampel_dasar.py`) tidak melayang/terkubur di 1× dan 3×, ketinggian kursor = gdallocationinfo (5 titik), FPS diam 0 dan memutar dengan/tanpa relief (Hemat, Seimbang), tema terang dan 360 px; tangkapan layar `relief-{1,3}x-{ortho,kontur}.png`.
