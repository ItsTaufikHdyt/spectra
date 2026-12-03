# Analisis spasial — Tahap 0: inventaris rinci (2026-11-26, baca-saja)

Dibuat oleh `data-pipeline/scripts/analisis_tahap0.py` (hanya GET ke geoportal; PostGIS hanya tabel TEMP). Angka rinci per atribut: `analisis_tahap0.json`.
Hasil per lapisan di-cache di `processed/analisis/tahap0_cache/` (di-ignore); batas 120 detik per lapisan (`BATAS_DETIK`).

## Temuan yang memerlukan keputusan
1. **Rawan Banjir menutup 99,64% luas kota** (8.297 poligon, kelas `kode_bnjr` = 1/2/3). "Bangunan di zona Rawan Banjir" tanpa kelas tidak bermakna (hampir semua bangunan). Arti kode 1/2/3 **tidak tercatat** di layer (kolom `rwn_*` kosong, tanpa abstrak): perlu dikonfirmasi pemilik data, jangan ditebak.
2. **Ketidakpastian skala besar.** Banjir 2024 × bangunan (toleransi 12,5 m): bersinggungan 3.065; penyangga −12,5 m 2.020; penyangga +12,5 m 4.282. Ringkasan harus selalu menampilkan rentang.
3. **Rawan Karhutla dan Rawan Longsor belum diinventaris**: melewati 120 detik (geoportal lambat/putus). Perlu diulang sebelum dipakai.
4. **Bangunan Pemerintahan tidak bisa diambil**: `geonode:pemerintahan_pt_5k` ada di CSW tetapi tidak ada di WFS GetCapabilities (HTTP 400).

## Batas Kelurahan geoportal 2026 vs sumber `kelurahan_administratif`
**Identik**: 15 poligon, selisih luas 0,000 km² per kelurahan, **0 bangunan berpindah** (0,00%; ambang keputusan 2% tidak terlampaui). Beda hanya ejaan: geoportal "Api-Api" dan "Berbas Pantai"; data lokal "Api Api" dan "Berebas Pantai". Satu geometri tidak valid (self-intersection); maks 9.491 titik per fitur.

## CRS
- EPSG:9480 = SRGI2013 / UTM zone 50N (dikenal PROJ 9.6 lokal) tetapi **tidak ada** di `spatial_ref_sys` PostGIS (3.5.5). Tidak diperlukan bila WFS diminta `EPSG:4326` lalu ditransformasi ke 32650; bila tetap ingin 9480, tambahkan lewat migrasi.
- Koreksi terhadap asumsi "semua lapisan EPSG:9480": **lapisan banjir (7 buah) ber-CRS asli EPSG:32650**; Rawan Banjir, fasilitas titik, dan Batas Kelurahan EPSG:9480.

## Per lapisan
| Lapisan | Type name (`geonode:`) | Fitur | Geometri | Tidak valid | Titik maks | Luas gabungan / % kota | Atribut penting |
|---|---|---:|---|---:|---:|---|---|
| Banjir 2019-2020 | banjir_ar_25k_2019_2020_final | 41 | MultiPolygon | 0 | 531 | 5,15 km² / 3,18% | `jenisbanji` hanya 8 dari 41; tanpa kedalaman |
| Banjir 2021 | banjir_ar_25k_2021_final | 80 | MultiPolygon | 0 | 214 | 3,53 / 2,16% (0,82% di luar kota) | `tinggi_cm` (termasuk 0), tanpa jenis |
| Banjir 2022 | banjir_ar_25k_2022_final | 206 | MultiPolygon | 0 | 310 | 2,84 / 1,75% | `jenis_banj`; tanpa kedalaman/durasi |
| Banjir 2023 | banjir_ar_25k_2023_final | 144 | MultiPolygon | 0 | 310 | 1,91 / 1,18% | `jenis_banj`, `durasi`, `kedalaman` (teks bebas) |
| Banjir 2024 | banjir_ar_25k_2024_final | 129 | MultiPolygon | 0 | 117 | 1,07 / 0,66% | `jenis_banj`, `durasi`, `kedalaman` |
| Banjir 2025 | banjir_ar_25k_890c6b… | 201 | MultiPolygon | 0 | 149 | 1,26 / 0,78% | templat atribut berbeda (`namobj` = jenis; banyak kolom 0) |
| Banjir awal 2026 | banjir_ar_25k_delineasi2026 | 327 | MultiPolygon | 0 | 171 | 1,93 / 1,19% | `jenis_banj`, `durasi`, `kedalaman`, `tahun_data` (0 atau 2026), `catatan` |
| Rawan Banjir | rwnbanjir_ar_25k | 8.297 | MultiPolygon | 151 (1,82%) | 6.181 | 164,1 / 99,64% (1,71% di luar) | `kode_bnjr` 1/2/3 |
| Rawan Karhutla | kebakaranhutla_ar_10k | — | — | — | — | — | dilewati (lambat) |
| Rawan Longsor | tanahlongsor_ar_10k | — | — | — | — | — | dilewati (lambat) |
| Rumah Sakit | rumahsakit_pt_5k | 5 | Point | 0 | 1 | semua di dalam kota | `nama`, `kelas`, `pemilik`, alamat |
| Puskesmas | puskesmas_pt_5k | 6 | Point | 0 | 1 | semua di dalam kota | `nama`; kolom lain kosong |
| Klinik | klinik_pt_5k | 6 | Point | 0 | 1 | semua di dalam kota | `nama`; kolom lain kosong |
| Bangunan Pemerintahan | pemerintahan_pt_5k | — | — | — | — | — | tidak ada di WFS |
| Batas Kelurahan | batas_administrasi_kelurahan_… | 15 | MultiPolygon | 1 | 9.491 | 161,9 / 100% | `wadmkd`, `wadmkc`, `kdpumdes` |

Nama vs geometri (`_pt_`, `_ar_`) cocok pada semua lapisan yang terambil. **Tidak ada kolom tanggal kejadian** di lapisan banjir mana pun: periode hanya dari judul. Kolom `kedalaman`/`durasi` berupa teks bebas ("10 - 15 cm", "0,5 Jam"), perlu aturan bila akan dipakai.

## Kinerja awal (PostGIS dev, Banjir 2024 × 51.873 bangunan, median 3 kali)
| Kueri | Hasil | Detik |
|---|---|---:|
| ST_Intersects tanpa ST_Subdivide | 3.065 bangunan | 0,031 |
| ST_Intersects dengan ST_Subdivide (129 potongan, maks 117 titik) | 3.065 | 0,032 |
| Luas tumpang (ST_Intersection) | 369.591 m² | 0,161 |
| Penyangga +12,5 m / −12,5 m | 4.282 / 2.020 | 0,140 / 0,115 |

Indeks GIST `footprint` sudah ada. Target < 60 detik per proses sangat longgar untuk lapisan banjir; **belum diukur** untuk Rawan Banjir (8.297 fitur, 74.003 titik), di mana `ST_Subdivide` kemungkinan berpengaruh. 73 bangunan tanpa footprint (perlu bbox/titik).

## Metadata yang perlu diperbaiki di GeoNode
- Tanpa abstrak: Banjir 2025, Rawan Banjir, Rawan Karhutla, Rawan Longsor (juga tanpa sumber kajian).
- **Skala tidak tercantum di metadata mana pun** (0 dari 25); skala hanya tersirat dari nama (`25k`, `10k`, `5k`).
- Judul ganda: "Peta Kolam Kota Bontang" (titik dan area).
- `pemerintahan_pt_5k`: ada di katalog, tidak ada di WFS.
- (Temuan Tahap 1) "Peta Kolam" versi area (`kolam_ar_5k`) juga tidak terbit di WFS (tersedia: versi titik).
- (Temuan Tahap 1) Ejaan di sumber resmi sendiri tidak konsisten: Batas Kelurahan menulis "Berbas Pantai" dan "Berebas Tengah".
- Rawan Banjir: arti kode kelas tidak terdokumentasi; 151 geometri self-intersection; Batas Kelurahan 1 self-intersection.
- Banjir 2025: atribut templat (banyak kolom 0), `remark` berisi nama kelurahan; Banjir 2019-2020: jenis banjir sebagian kosong.
- `dateStamp` rekaman CSW ada di semua rekaman, tetapi hanya dua nilai (2026-09-15, 2026-11-02): bisa dipakai untuk cek pembaruan secara kasar; hash isi tetap diperlukan.
