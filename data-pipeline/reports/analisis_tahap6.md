# Analisis spasial Tahap 6: verifikasi akhir (2026-11-29, dev)

Semua perhitungan dan angka di bawah berasal dari **salinan** basis data (`spectra_uji`). Di `spectra_dev` tidak ada
lapisan atau hasil yang diverifikasi: itu keputusan pemilik.

> **Semua angka berstatus DRAF.** Angka banjir belum boleh dipakai di laporan sebelum dibandingkan dengan data BPBD
> (poligon geoportal kemungkinan kawasan terdampak, bukan batas genangan). Per bangunan bersifat indikatif.

## Ketepatan: Banjir 2024 × bangunan

Query ditulis terpisah dari pipeline: fitur asli `analisis.fitur` (bukan `fitur_potong`), `ST_Intersects` per tapak
(tanpa tapak: bbox), persen dari `ST_Union` fitur yang mengenai, kelurahan dari poligon batas yang memuat titik pusat.
Dibandingkan **per ID** dengan `analisis.hasil_objek`.

| Kelurahan | Query manual | Hasil proses | Beda ID | ≥10% manual / proses | Selisih persen maks | Beda wilayah |
|---|---|---|---|---|---|---|
| Seluruh kota | 3.069 | 3.069 | 0 | 2.879 / 2.879 | 0 | 0 |
| Bontang Kuala | 873 | 873 | 0 | 850 / 850 | 0 | 0 |
| Api-Api | 602 | 602 | 0 | 567 / 567 | 0 | 0 |
| Tanjung Laut Indah | 516 | 516 | 0 | 480 / 480 | 0 | 0 |

Selisih 0. Pencocokan dengan QGIS **tidak dilakukan**.

## Kinerja

| Target | Hasil |
|---|---|
| Satu proses bangunan × satu lapisan < 3 menit (median 3) | Banjir 2024 **2,1 s**; Rawan Longsor **56,3 s**; Karhutla **95,8 s** |
| Sinkron katalog + cek tanpa perubahan < 1 menit, tanpa unduhan WFS | **7,2 s**; 23 lapisan "tanpa perubahan"; 0 `GetFeature` (hanya 3 `GetRecords`, 1 `GetCapabilities`, 23 `DescribeFeatureType`); 0 versi baru |
| Ringkasan panel < 300 ms (hangat) | Proses 17–20 ms; deret 7 periode 112–180 ms; multi-bahaya 179–203 ms |
| Pewarnaan ≥ 1.000 bangunan tanpa penurunan FPS | 50.709 objek. Memutar: Hemat 30 → 30; Seimbang 55,6 → 55,8. Diam: 0 → 0 |
| Memori saat analisis | PostGIS 387 MiB sebelum; puncak 432 (banjir), 502 (longsor), 650 MiB (karhutla). Proses perhitungan Python puncak 129 MiB; backend uji 213 MiB (puncak 229) |

Arti kelas Longsor belum dikonfirmasi: untuk ukur waktu, nilai atribut dipakai sebagai label di dalam transaksi yang
di-rollback.

## Network dan uji

- Browser tidak pernah memanggil geoportal (`uji_analisis.cjs`, kedua tema); draf tidak pernah ada di respons publik.
- `npm test` 58; pytest 207; `vite build` lolos.
- Browser: analisis 101/101, tema 23/23, homepage 38/38, tata letak 58/58, analisis (API palsu) 12/12.
- Tangkapan layar kedua tema (desktop, HP) di `frontend/tests/browser/hasil/` (tidak di-commit).

## Angka (DRAF): banjir per periode pendataan, ambang 10%

Bersinggungan memakai rentang ketidakpastian posisi (zona inti saja – inti, tepi, sekitar). Kolom lain dari poligon asli.

| Periode pendataan | Bersinggungan (rentang) | Tapak tertutup ≥ 10% | Titik pusat di dalam | Luas poligon |
|---|---|---|---|---|
| 2019–2020 | 12.511 (11.507–13.863) | 12.352 | 12.128 | 515,3 ha |
| 2021 | 8.333 (7.261–9.525) | 8.161 | 7.815 | 352,7 ha |
| 2022 | 6.827 (5.262–8.659) | 6.400 | 6.074 | 283,8 ha |
| 2023 | 4.289 (3.154–5.846) | 4.027 | 3.824 | 190,8 ha |
| 2024 | 3.069 (2.122–4.288) | 2.879 | 2.718 | 106,9 ha |
| 2025 | 4.053 (2.709–5.871) | 3.738 | 3.526 | 126,2 ha |
| awal 2026 (parsial) | 5.899 (4.239–8.117) | 5.540 | 5.331 | 192,7 ha |

### Deret kejadian, 7 periode pendataan (ambang 10%)

| Bangunan | Jumlah (rentang) |
|---|---|
| minimal 1 periode | 15.394 (13.833–17.714) |
| minimal 2 periode | 10.049 (8.574–12.338) |
| minimal 4 periode | 4.300 (3.404–6.042) |
| bersinggungan, tidak pernah mencapai 10% | 372 |

Kombinasi terbanyak: hanya 2019–2020: 3.908 (3.700–4.055); 2019–2020 + 2021: 2.006 (1.698–2.049); 2019–2020 + 2021 +
2022: 1.443 (1.310–1.482); ketujuh periode: 1.263 (922–1.814).

## Angka (DRAF): profil multi-bahaya (Banjir 2024 + Rawan Kebakaran Hutan dan Lahan)

| Bangunan | Jumlah (rentang) |
|---|---|
| minimal 1 jenis bahaya | 50.694 (50.649–50.806) |
| area rawan kebakaran hutan dan lahan saja | 47.815 (46.708–48.527) |
| banjir dan area rawan kebakaran hutan dan lahan | 2.801 (2.070–3.971) |
| banjir saja | 78 (52–127) |
| bersinggungan, tidak mencapai 10% | 43 |

Karhutla sendiri: 50.646 (50.598–50.709) bangunan; luas kelas Rendah 535,1 ha, Sedang 15.590,3 ha. Hampir seluruh kota
berada di poligonnya, jadi angka ini tidak membedakan apa pun. Label kelas diambil dari nilai atribut (di salinan);
Longsor dan Rawan Banjir tidak disertakan karena arti kelasnya belum dikonfirmasi. Ini profil, bukan skor risiko.
