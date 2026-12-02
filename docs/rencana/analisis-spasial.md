# Rencana kerja: analisis spasial bangunan terdampak

Tumpang susun lapisan geoportal × bangunan 3D, deret kejadian banjir, profil multi-bahaya.
Dokumen ini cukup untuk melanjutkan pekerjaan di sesi baru. Rujukan: `docs/adr/ADR-008-analisis-spasial.md` (draf),
`data-pipeline/db/migrations/0006_analisis.sql`, `data-pipeline/reports/analisis_tahap0.{md,json}`, STATUS.md.

Terakhir diperbarui: 2026-11-27.

## Status per tahap

- [x] **Tahap 0** — inventaris rinci (2026-11-26, disetujui)
- [x] **Tahap 1** — skema `analisis` (migrasi 0006), sinkron katalog, nama wilayah, aturan bahaya (disetujui)
- [x] **Tahap 2** — katalog, ambil, bersihkan, versi, antrean (selesai di dev dan disetujui 2026-11-27)
- [x] **Tahap 3** — perhitungan dan pengaman (selesai di dev 2026-11-27, sudah direview: `data-pipeline/reports/review_tahap2_3.md`)
- [x] **Tahap 4** — API (selesai di dev, direview dan diperbaiki: `data-pipeline/reports/review_tahap4.md`)
- [x] **Tahap 5** — frontend (selesai di dev 2026-11-27, direview dua kali: `data-pipeline/reports/review_tahap5.md`)
- [ ] **Tahap 5b** — fitur admin yang masih lewat CLI
- [x] **Tahap 6** — verifikasi, kinerja, dokumen (2026-11-29: `data-pipeline/reports/analisis_tahap6.md`)

**Cara kerja:** branch `feat/analisis-spasial` (dari `main`). Commit lokal boleh (keputusan pemilik 2026-11-29);
**jangan push** tanpa persetujuan. Berikutnya: Tahap 5b dan butir "perlu keputusan pemilik" di bawah.

## Aturan tetap

- Browser tidak memanggil geoportal langsung. Semua lewat backend (allowlist host, hanya GET; operasi OGC baca-saja:
  GetCapabilities, GetRecords, DescribeFeatureType, GetFeature).
- Tabel bangunan di PostGIS dan tile 3D TIDAK diubah. Hasil analisis = data terpisah (ADR-006). Pewarnaan lewat ID di
  slot simulasi `tilesetStyle`.
- Tanpa data palsu. Setiap angka harus bisa dilacak ke: lapisan, versi (hash), waktu ambil, metode, ambang, dan status
  verifikasi.
- Data lama tidak pernah ditimpa. Pembaruan = versi baru. Hasil lama diarsipkan; **admin boleh menghapusnya permanen**
  (diubah pemilik 2026-11-29; hasil yang sedang terbit harus ditarik dulu). Versi lapisan tidak dihapus.
- Semua hasil baru berstatus DRAF sampai diverifikasi admin. Hanya hasil terverifikasi yang tampil untuk umum (panel
  publik, homepage).
- `raw/` dan `config/registri_id.csv` tetap baca-saja. Rahasia hanya di `.env`.
- Label jujur:
  - data kejadian → "Bangunan di area genangan tercatat (periode X)"
  - data zona → "Bangunan di zona \<nama lapisan\>"
  - "Rawan Kebakaran Hutan dan Lahan" = karhutla, **JANGAN** dilabeli kebakaran bangunan
  - selalu ada catatan: "Berdasarkan poligon geoportal skala 1:\<skala\>; per bangunan bersifat indikatif, bukan hasil
    survei lapangan."
  - multi-bahaya = PROFIL, bukan skor/indeks risiko.

## Keputusan bawaan (bisa diubah pemilik)

- Batas agregasi: Batas Kelurahan/Kecamatan/RT geoportal (delineasi LiDAR 2026). Tahap 0: identik dengan sumber
  `kelurahan_administratif` (0 bangunan berpindah), jadi tidak ada keputusan tambahan.
- Verifikasi hanya admin. Backend belum punya autentikasi: sementara token admin dari env `SPECTRA_ADMIN_TOKEN` (header
  `Authorization`) untuk semua endpoint tulis dan verifikasi. Endpoint baca publik hanya mengembalikan hasil
  terverifikasi. Catat di STATUS sebagai hutang: ganti dengan autentikasi sungguhan.
- Cek pembaruan manual (tombol admin). Jadwal otomatis disiapkan tetapi NONAKTIF (`ANALISIS_CEK_OTOMATIS=false`,
  02.00 WITA bila diaktifkan).

## Fakta katalog (sudah dikoreksi Tahap 0 dan 1)

CSW `https://geoportal.bontangkota.go.id/catalogue/csw`, WFS `https://geoportal.bontangkota.go.id/geoserver/ows`.
25 lapisan di CSW; **23 terbit di WFS**, 2 tidak (`pemerintahan_pt_5k`, `kolam_ar_5k`).

- URL WFS di katalog tidak seragam. Jangan dipakai apa adanya; bentuk sendiri: `typeName` dari rekaman,
  `outputFormat=application/json`, `srsName=EPSG:4326`, paging `startIndex`/`count`.
- `GetFeature` dengan `propertyName` ditolak geoportal (HTTP 400).
- Konvensi `_pt_` titik, `_ar_` area, `_ln_` garis (cek silang dengan DescribeFeatureType).
- CRS asli **tidak seragam** (tabel di bawah). EPSG:9480 = SRGI2013 / UTM 50N, tidak ada di `spatial_ref_sys` PostGIS
  dan tidak diperlukan: minta 4326, lalu transform ke 32650.
- **Tidak ada kolom tanggal kejadian** di lapisan banjir mana pun; periode hanya dari judul.
- `kedalaman`/`durasi` berupa **teks bebas** ("10 - 15 cm", "0,5 Jam").
- **Skala tidak ada di metadata mana pun**; diisi dari nama layer (`sumber_skala=nama_layer`). Toleransi tunggal `toleransi_m = 0,0005 × skala`
  (25k → 12,5 m; 10k → 5 m; 5k → 2,5 m), untuk penyangga ketidakpastian dan kandidat setara kaitan fasilitas. Status Jalan dan batas wilayah tanpa skala.
- **Ketidakpastian besar:** Banjir 2024 × bangunan: 3.065 bersinggungan; penyangga −12,5 m 2.020 (−34%); +12,5 m 4.282
  (+40%). Luas tumpang 369.591 m². 73 bangunan tanpa footprint.
- Tanpa abstrak: Banjir 2025, Rawan Banjir, Karhutla, Longsor. Temuan metadata, jangan dikarang.
- Banjir 2025 memakai templat atribut berbeda (`namobj` = jenis).
- Rawan Banjir: 8.297 poligon, 99,64% luas kota, `kode_bnjr` 1/2/3 tanpa arti, 151 geometri tidak valid.
- `dateStamp` CSW ada di semua rekaman tetapi hanya dua nilai: cek kasar saja; hash isi tetap penentu.

| Lapisan | `geonode:` | Geometri | CRS asli | Kategori usulan |
|---|---|---|---|---|
| Banjir 2019–2020 | `banjir_ar_25k_2019_2020_final` | poligon | 32650 | bahaya/banjir/kejadian |
| Banjir 2021 | `banjir_ar_25k_2021_final` | poligon | 32650 | bahaya/banjir/kejadian |
| Banjir 2022 | `banjir_ar_25k_2022_final` | poligon | 32650 | bahaya/banjir/kejadian |
| Banjir 2023 | `banjir_ar_25k_2023_final` | poligon | 32650 | bahaya/banjir/kejadian |
| Banjir 2024 | `banjir_ar_25k_2024_final` | poligon | 32650 | bahaya/banjir/kejadian |
| Banjir 2025 | `banjir_ar_25k_890c6bb9af555d3221c4e453f9f5e32e` | poligon | 32650 | bahaya/banjir/kejadian |
| Banjir awal 2026 (parsial) | `banjir_ar_25k_delineasi2026` | poligon | 32650 | bahaya/banjir/kejadian |
| Rawan Banjir | `rwnbanjir_ar_25k` | poligon | 9480 | bahaya/banjir/zona, berkelas |
| Rawan Kebakaran Hutan dan Lahan | `kebakaranhutla_ar_10k` | poligon | 9480 | bahaya/karhutla/zona |
| Rawan Tanah Longsor | `tanahlongsor_ar_10k` | poligon | 9480 | bahaya/longsor/zona |
| Rumah Sakit | `rumahsakit_pt_5k` | titik | 9480 | fasilitas/kesehatan |
| Puskesmas | `puskesmas_pt_5k` | titik | 9480 | fasilitas/kesehatan |
| Klinik | `klinik_pt_5k` | titik | 9480 | fasilitas/kesehatan |
| Posyandu | `posyandu_pt_5k` | titik | 9480 | fasilitas/kesehatan |
| Unit Transfusi Darah | `unittransfusidarah_pt_5k` | titik | 9480 | fasilitas/kesehatan |
| Puskeswan | `puskeswan_ar_5k` | poligon | 9480 | fasilitas/kesehatan_hewan |
| Sarana Ibadah | `saranaibadah_pt_5k` | titik | 9480 | fasilitas/ibadah |
| Bangunan Pemerintahan | `pemerintahan_pt_5k` | — | — | fasilitas/pemerintahan, **tidak terbit** |
| Status Jalan | `jalan_ln_rdtr` | garis | 32650 | jaringan/jalan |
| Sungai | `sungai_ln_5k` | garis | 32650 | jaringan/air |
| Kolam (titik) | `kolam_pt_5k` | titik | 9480 | lainnya |
| Kolam (area) | `kolam_ar_5k` | — | — | lainnya, **tidak terbit** |
| Batas Kecamatan | `batas_administrasi_kecamatan_13072026` | poligon | 9480 | wilayah |
| Batas Kelurahan | `batas_administrasi_kelurahan_0906202604e2ca2ef6fa` | poligon | 9480 | wilayah |
| Batas RT | `batas_administrasi_kelurahan_rt_08062026` | poligon | 32650 | wilayah |

## Keputusan setelah Tahap 0

1. **Rawan Banjir ditunda** sampai arti `kode_bnjr` dikonfirmasi: tetap `status_kategori=usulan`. Zona berkelas tanpa
   `pemetaan_kelas` terverifikasi (`kode`, `sumber_konfirmasi`, `tanggal`) → HTTP 422.
2. **Karhutla dan Longsor** diinventaris ulang sebagai tugas antrean di Tahap 2: paging 500, timeout per halaman 120 s,
   tanpa batas total, jeda antar halaman, dijadwalkan di luar jam kerja (`antrean.jalankan_setelah`).
3. **Bangunan Pemerintahan dan `kolam_ar_5k` dikeluarkan** (tidak terbit di WFS). `lapisan.status_wfs`
   (`terbit`/`tidak_terbit`/`galat`) diperbarui otomatis oleh sinkron.
4. **CRS:** selalu minta WFS dalam 4326, transform ke 32650 di PostGIS. `crs_asli` diambil dari `DefaultCRS`
   GetCapabilities (instruksi menyebut DescribeFeatureType, tetapi respons itu tidak membawa CRS).
5. **Periode = "periode pendataan"** dari judul: `periode_mulai`, `periode_selesai`, `periode_label`,
   `periode_parsial`, `sumber_periode` (`judul`/`atribut`), diverifikasi admin. Label deret "N periode pendataan",
   panjang tiap periode ditampilkan (2019–2020; awal 2026 parsial).
6. **`zona_keyakinan`:** `inti` = kena penyangga −toleransi; `tepi` = kena poligon asli tetapi tidak −toleransi;
   `sekitar` = hanya kena +toleransi. Ringkasan selalu angka utama + rentang + rincian per zona; peta dan kartu
   bangunan membedakannya.
7. **Peringatan cakupan:** lapisan kejadian tetap >50% luas kota; zona berkelas dinilai **per kelas**, bukan total.
8. **Atribut teks bebas** disimpan mentah, ditampilkan apa adanya berlabel "(teks asli)". JANGAN diurai otomatis.
9. **Nama wilayah** lewat `analisis.nama_wilayah` (`nama_baku`, `slug`, `alias[]`, `sumber`). Nama baku = Batas
   Kelurahan geoportal (`wadmkd`, `wadmkc`). Alias: "Api Api" → Api-Api; "Berebas Pantai" → Berbas Pantai.

## Yang sudah ada (Tahap 1)

- Tabel skema `analisis`: `lapisan`, `versi_lapisan` (UNIQUE `lapisan_id, hash`), `fitur`, `fitur_potong`,
  `nama_wilayah`, `versi_wilayah`, `wilayah_bangunan`, `kaitan_fasilitas`, `proses`, `hasil`, `gabungan`,
  `profil_bangunan`, `antrean`.
- `backend/app/analisis/`: `katalog.py` (`sinkron`; CLI `cd backend && .venv/bin/python -m app.analisis.katalog`),
  `nama.py` (`cocokkan`, `seed`), `aturan.py` (`pemetaan_kelas_sah`, `alasan_ditolak_sebagai_bahaya`).
- Tes `backend/tests/test_analisis_katalog.py`. PostGIS dev: `data-pipeline/docker/db.sh naik` / `mati`.
- Adapter geoportal: `data-pipeline/scripts/sources/` (`Csw`, `Wfs`), HTTP berpengaman di backend (`geoportal.HTTP`,
  `check_url`). Dipakai ulang, jangan disalin.
- Di dev: 25 lapisan, **semuanya `usulan`**; 15 kelurahan + 3 kecamatan di `nama_wilayah`.

### Celah skema yang perlu migrasi 0007+ (migrasi 0006 sudah diterapkan, jangan diubah)

- `proses` dan `gabungan` punya `diverifikasi_oleh` tetapi **tidak punya `waktu_verifikasi`** (diperlukan keterlacakan).
- Tidak ada kolom penanda "sumber sudah diperbarui": turunkan dari adanya `versi_lapisan` yang lebih baru, atau tambah.
- Sinkron menimpa `tanggal_rekaman_csw`: cek pembaruan harus membandingkan dengan `versi_lapisan.waktu_ambil` terakhir
  (atau simpan tanggal rekaman per versi).
- Definisi `proses.hash_target` untuk target bangunan belum ditentukan (kandidat: hash ID + geometri bangunan).

## Tahap 2 — Backend: katalog, ambil, bersihkan, versi

- **Sinkron katalog** (sudah ada): CSW → upsert `analisis.lapisan`. Lapisan hilang → `tersedia_di_katalog=false`
  (jangan hapus). Judul atau jenis geometri berubah → `status_kategori` kembali `usulan`. Hanya metadata berubah →
  perbarui metadata, tanpa versi baru.
- **Cek pembaruan:** bandingkan tanggal rekaman CSW. Berubah, atau tidak ada tanggal (cek hash mingguan saja) → ambil
  WFS → hash (sha256 GeoJSON terurut) → bila beda, versi baru.
- **Pembersihan:** `ST_MakeValid`, transform ke 32650, normalkan ke Multi*, petakan atribut (`pemetaan_atribut`), catat
  `jumlah_diperbaiki`/`jumlah_gagal`, `fitur.valid_asli`, buat `fitur_potong` (`ST_Subdivide`, maks ±256 titik).
- **Ringkasan perubahan** antar versi (`ringkasan_perubahan`): ditambah/dihapus/berubah menurut `id_asli` + geom.
- Versi baru lapisan bahaya/target terverifikasi → otomatis **proses baru (draf)** untuk setiap proses terverifikasi
  yang memakai lapisan itu (`menggantikan_proses_id`), plus gabungan terkait. Proses lama tetap ada, ditandai "sumber
  sudah diperbarui".
- **Wilayah:** `versi_wilayah` + `wilayah_bangunan` dari versi batas terverifikasi (titik pusat footprint; tanpa
  footprint pakai titik/bbox). Batas berubah → versi baru + hitung ulang ringkasan (draf).
- **Kaitan fasilitas** (lapisan titik kategori fasilitas, `kaitan_fasilitas`): titik di dalam footprint = `tepat`; bila
  tidak, bangunan terdekat ≤15 m = `perkiraan`; 0 atau >1 kandidat setara = `tinjau` (`kandidat`).
- **Antrean:** semua tugas berat (ambil, bersihkan, hitung, gabungan) lewat `analisis.antrean`, diproses satu per satu
  oleh pekerja latar di proses backend (tanpa Celery). Tahan restart: tugas `berjalan` yang terputus kembali `antre`.
  Hormati `jalankan_setelah`. Permintaan web tidak boleh menunggu perhitungan.
- **Hormati geoportal:** paging, jeda antar halaman, timeout, tanpa paralel ke host yang sama.
- **Inventaris ulang Karhutla dan Longsor** sebagai tugas antrean (keputusan 2).

### Catatan pelaksanaan Tahap 2

- Migrasi 0007: keunikan `(lapisan_id, hash)` dicabut (isi dibandingkan dengan versi terakhir), tambah
  `versi_lapisan.tanggal_rekaman_csw`/`waktu_cek`, `proses`/`gabungan.waktu_verifikasi`.
- `hash_target` bangunan = sha256 daftar `ID:md5(tapak, atau LoD2)` (`ambil.hash_bangunan`).
- "Kandidat setara" kaitan fasilitas = selisih jarak ≤ toleransi lapisan fasilitas (0,5 mm × skala; 1:5.000 → 2,5 m).
  Kandidat terdekat tanpa tapak (lewat bbox LoD2) → `tinjau`.
- Migrasi 0008: `versi_lapisan.status` (`aktif`/`ditahan`/`ditolak`) dan `analisis.upaya_gagal`. Jumlah fitur turun >50% →
  `ditahan`; sumber kosong padahal versi aktif berisi → upaya gagal. Admin: `python -m app.analisis.antrean
  terima|tolak <versi_id> <nama>` atau `kosong <lapisan_id>` (API menyusul di Tahap 4).
- Karhutla dan Longsor diambil manual 2026-11-27: 79.167 fitur / 159 halaman / 389 s (1,43 juta titik, 116 geometri
  diperbaiki) dan 6.640 fitur / 14 halaman / 32 s (106 diperbaiki), tanpa kegagalan.
- **Tahap 3 wajib** hanya memakai versi aktif (`ambil.versi_aktif`), bukan sekadar versi terbaru.
- **Dibawa ke Tahap 3:** penanganan tugas `hitung` (kini dibiarkan antre); gabungan ulang (hanya mungkin setelah proses
  pengganti diverifikasi).
- **Dibawa ke Tahap 4:** verifikasi lapisan batas wilayah harus mengantrekan tugas `wilayah`.

## Tahap 3 — Backend: perhitungan dan pengaman

- **Validasi sebelum proses** (HTTP 422 + pesan jelas, bukan 500): bahaya wajib poligon (cek silang `_ar_`), kategori
  bahaya TERVERIFIKASI, `status_wfs=terbit`, zona berkelas punya `pemetaan_kelas` (`aturan.py`); target = bangunan atau
  lapisan apa pun yang terverifikasi.
- **Peringatan** (`proses.peringatan`, tidak memblokir): cakupan tidak bersinggungan dengan kota; poligon >50% luas
  kota (keputusan 7); 0 fitur; periode/tahun target berbeda >3 tahun dari bahaya.
- **Ukuran** (`analisis.hasil`):
  - poligon, termasuk bangunan → `luas_tumpang_m2`, `persen`, `pusat_di_dalam`
  - titik → `di_dalam`, `jarak_ke_tepi_m` (negatif di dalam)
  - garis → `panjang_tumpang_m`, `persen`
  - bangunan tanpa footprint → bbox/titik, ditandai `metode_geom`
- **Ketidakpastian:** hitung juga penyangga +toleransi dan −toleransi → `kena_penyangga_luar`/`dalam`,
  `zona_keyakinan`. Hanya objek yang kena penyangga luar disimpan. Ringkasan: angka utama + rentang.
- **Kelas bahaya** dari pemetaan disalin ke `hasil.kelas_bahaya`.
- **Gabungan** (`gabungan`, `profil_bangunan`), hanya dari proses terverifikasi:
  - `deret_kejadian` → per bangunan: jumlah periode terdampak (menurut ambang) + daftar periode
  - `multi_bahaya` → per bangunan: daftar bahaya + kelas + persen; matriks kombinasi
- Atribut teks bebas: keputusan 8. Pencocokan nama wilayah: keputusan 9.

### Catatan pelaksanaan Tahap 3

- `hitung.py` (validasi `Ditolak`, `buat_proses`, `hitung_proses`, `ringkasan`, `persen_per_target`), `gabungan.py`; tugas
  antrean `hitung` dan `gabungan`. Migrasi 0009: Karhutla (`indkhl`) dan Longsor (`indls`) **berkelas**, arti kelas belum
  dikonfirmasi → 422 seperti Rawan Banjir. Cakupan per kelas: Karhutla Rendah 3,2% / Sedang 95,6%; Longsor 22,2% / 69,3% / 6,6%.
- Penyangga dalam dihitung dari **gabungan fitur per kelas**. Tahap 0 menyusutkan per fitur, sehingga inti Banjir 2024
  terlalu kecil (2.020; benar 2.122). Penyangga luar = jarak ≤ toleransi.
- Banjir 2024 utama 3.069 = 3.065 bertapak + 4 tanpa tapak (bbox).
- Luas irisan dijumlah dari potongan `ST_Subdivide` fitur yang sama (Longsor tidak selesai dalam 300 s dengan fitur utuh).
- Persen per objek untuk ambang = gabungan semua fitur yang mengenainya (tanpa hitung ganda).
- **Terukur** (bangunan, dev): banjir 1,7–3,0 s; longsor 23 s; karhutla 59 s (margin 1 s). `ringkasan` banjir ≤0,1 s,
  longsor 13 s, karhutla 28 s → Tahap 4 harus menyimpan/cache persen per objek (target < 300 ms).
- **Dibawa ke Tahap 4:** `Ditolak` → HTTP 422; verifikasi proses pengganti memicu gabungan ulang.

## Tahap 4 — API

**Dari review Tahap 2-3:**

- (#6) perubahan `type_name` harus membatalkan verifikasi (dan memperbarui skala dari nama layer).
- (#9) jangan membuat pengganti untuk proses yang sudah punya pengganti terverifikasi.
- (#11) deret kejadian menolak periode yang tumpang tindih; pesan jelas bila label periode kosong.
- (#12) peringatan cakupan memakai batas wilayah terverifikasi dan tahan versi kosong.
- `jarak_ke_tepi_m` dihitung terhadap geometri lebur per kelas, bukan per fitur asal.
- (#4) peringatan beda periode **belum aktif: target bangunan tidak punya tahun**.
- Tabel ringkasan dibangun dari `analisis.hasil_objek`. Median 3 kali waktu proses belum diukur (Karhutla ±90 s, sekali).

**Keputusan 2026-11-27:**

- Ringkasan tetap < 300 ms lewat **tabel ringkasan yang dihitung di akhir proses**: ambang 1/10/25/50 × kecamatan/
  kelurahan/RT × zona keyakinan (migrasi baru). Endpoint tidak menghitung persen per bangunan saat diminta.
- Karhutla: `pemetaan_kelas` boleh diverifikasi dari nilai atribut (Rendah→rendah, Sedang→sedang,
  `sumber_konfirmasi="label dari nilai atribut indkhl"`), **dijalankan pemilik**, bukan oleh agen. Perintah (dari
  `backend/`, id lapisan dev = 7):
  `.venv/bin/python -m app.analisis.admin kelas 7 "label dari nilai atribut indkhl" "<nama>" Rendah=rendah Sedang=sedang`
  lalu `.venv/bin/python -m app.analisis.admin verifikasi 7 "<nama>"`.
- Longsor dan Rawan Banjir tetap ditunda.
- **Angka banjir belum boleh dipakai di laporan** sampai dibandingkan dengan data BPBD (poligon kemungkinan kawasan
  terdampak, bukan batas genangan). Label tetap "area genangan tercatat".

### Catatan pelaksanaan Tahap 4

- `backend/app/analisis/api.py`; migrasi 0012 (`analisis.ringkasan`, `proses.versi_wilayah_id`, `proses.luas_bahaya_m2`); `versi_metode` 3.
- Publik = proses terverifikasi DAN lapisannya masih terverifikasi; selain itu 404. Token admin juga membuka draf pada endpoint baca.
- Gabungan terverifikasi yang salah satu prosesnya tidak lagi tampak: publik menerima `{"id", "status": "sedang diperbarui"}` tanpa angka (200).
- Perubahan pengaturan lapisan yang memengaruhi angka/label (PATCH, `admin kelas` dengan label lain, judul/type name/geometri dari sinkron) mengarsipkan proses dan gabungannya. Ganti `type_name`: versi lama menjadi `usang`.
- Memverifikasi proses mengarsipkan proses terverifikasi lain atas lapisan dan target yang sama; draf atas versi/data bangunan lama ditolak.
- Verifikasi lapisan bahaya mensyaratkan kelengkapan (poligon, terbit, skala, sifat, periode untuk kejadian, pemetaan kelas bila berkelas).
- Nama wilayah ke publik hanya bila lapisan batasnya masih terverifikasi.
- "awal <tahun>" dianggap sampai akhir tahun **hanya untuk cek tumpang tindih**; tanggal itu tidak disimpan dan tidak ditampilkan.
- `SPECTRA_ADMIN_TOKEN` terisi tetapi < 32 karakter: backend menolak start. Baca publik lewat pool (maks. 8, `statement_timeout` 10 s).
- Tambahan di luar daftar: `POST /versi/{id}/keputusan`, `POST /gabungan/{id}/verifikasi|arsipkan`, `GET /proses`, `GET /gabungan` (+CSV per proses/gabungan).
- **Tanpa cache server**: ringkasan dibaca dari tabel (±10 ms), hasil yang ditarik langsung hilang dari publik.
- PATCH lapisan apa pun membatalkan verifikasi kecuali `verifikasi: true` di permintaan yang sama.
- Rincian wilayah hanya ada bila `versi_wilayah` sudah tersusun saat proses dihitung; bila batas diverifikasi sesudahnya, jalankan ulang proses.
- Penghentian normal (SIGTERM/SIGINT) mengembalikan tugas tanpa menghitung percobaan; crash dideteksi lewat advisory lock saat pekerja mulai.
- **Belum dikerjakan:** `/bangunan/{id}` belum memuat fasilitas terkait; peringatan proses hanya terlihat admin.
- **Blocker deployment:** `/api/layers*` dan `/api/sources/inspect` tanpa autentikasi (lihat atas STATUS.md).
- **Terukur** (dev, 3 kali, di-rollback; median): proses Banjir 2024 1,8 s; Longsor 66,1 s; Karhutla 93,0 s; ringkasan 9–16 ms; warna ≤0,47 s; CSV ≤0,6 s.

**Publik** (hanya terverifikasi; tanpa cache server):

- `GET /api/analisis/lapisan?kategori=&sifat=`
- `GET /api/analisis/proses?status=terverifikasi`
- `GET /api/analisis/proses/{id}/ringkasan?ambang=10` — 3 definisi (bersinggungan / pusat di dalam / persen ≥ ambang)
  + rentang ketidakpastian + rincian zona keyakinan; per kecamatan, kelurahan, RT; luas genangan; luas tapak terdampak;
  sumber, periode, skala, metode, waktu
- `GET /api/analisis/proses/{id}/objek?ambang=&kelurahan=&halaman=` (paging)
- `GET /api/analisis/proses/{id}/warna?ambang=` — daftar ringkas `{id: kelas}` untuk peta
- `GET /api/analisis/gabungan/{id}/ringkasan`, `/warna`
- `GET /api/analisis/bangunan/{id_bangunan}` — profil bahaya bangunan
- `GET /api/analisis/.../csv` — unduhan (streaming)

**Admin** (`SPECTRA_ADMIN_TOKEN`):

- `POST /api/analisis/katalog/sinkron`, `POST /api/analisis/lapisan/{id}/cek-pembaruan`
- `PATCH /api/analisis/lapisan/{id}` — kategori, pemetaan atribut, pemetaan kelas, periode, verifikasi
- `POST /api/analisis/proses` `{bahaya, target}` → antrean
- `GET /api/analisis/proses/{id}/banding/{id_lama}` — perbedaan antar versi
- `POST /api/analisis/proses/{id}/verifikasi` | `/arsipkan`
- `POST /api/analisis/gabungan` `{jenis, proses_ids, ambang}`
- `GET /api/analisis/antrean`

**Pytest, fixture geometri sintetis:** tepat di tepi; di dalam penuh; sebagian; poligon tidak valid; berlubang;
multipolygon; CRS berbeda; bangunan tanpa footprint; titik di dalam/tepi/luar dekat; titik tanpa bangunan ≤15 m; dua
kandidat setara; garis melintas sebagian; bahaya = titik (422); kategori usulan (422); zona berkelas tanpa pemetaan
(422); hash sama (tanpa versi baru); versi baru (proses draf otomatis + proses lama tetap); token salah (401/403);
publik tidak melihat draf.

## Tahap 5 — Frontend

**Dibawa dari review Tahap 4:**

- (L3) aksi admin berat (verifikasi/arsip saat proses sedang dihitung) memakai 202 + polling.
- (L6) `POST /gabungan` perlu mengembalikan ID tugas/gabungan agar bisa dilacak.
- Tangani status `sedang diperbarui` pada gabungan.
- Rate limit dipasang di Nginx saat deployment (bukan di backend).

- **Panel "Analisis"** (token tema dan gaya redesign v2):
  - pilih bahaya: hanya lapisan bahaya terverifikasi, dikelompokkan (Banjir kejadian per periode, Rawan Banjir, Rawan
    Karhutla, Rawan Longsor)
  - pilih target: Bangunan 3D (bawaan) dan/atau lapisan fasilitas/jaringan
  - mode gabungan: "Deret kejadian banjir" dan "Profil multi-bahaya"
  - ambang: 1 / 10 / 25 / 50% tapak
  - **kartu konfirmasi** sebelum menjalankan: judul, kategori + status verifikasi, abstrak atau "tanpa abstrak",
    geometri, jumlah fitur, periode, skala, peta mini cakupan, contoh atribut
  - judul hasil SELALU dari nama lapisan: "Analisis: \<lapisan bahaya\> × \<target\>"
  - ringkasan: 3 definisi + rentang + zona keyakinan, tabel per kecamatan/kelurahan/RT, luas, sumber/skala/metode/
    waktu, label "Draf — belum diverifikasi" bila draf
  - banner bila sumber diperbarui: "Data sumber diperbarui \<tgl\> — hasil baru menunggu verifikasi"
  - unduh CSV
- **Peta 3D:** warna lewat lookup `Map {id → kelas}` yang dimuat sekali dari `/warna`, diterapkan saat tile dimuat dan
  saat analisis/ambang berganti. **DILARANG** ekspresi gaya berisi daftar ID panjang. Tanpa render terus-menerus
  (`requestRender()` saat berubah). Legenda sesuai mode: persen tapak; jumlah periode (0/1/2–3/4+); jumlah bahaya
  (0/1/2/3); kelas satu bahaya. Pewarnaan membedakan inti/tepi/sekitar.
- **Klik bangunan** → kartu profil: setiap bahaya (kelas, persen, lapisan, periode, zona keyakinan), periode banjir
  yang mengenainya, fasilitas terkait, catatan "indikatif".
- **Target fasilitas:** daftar terdampak + status kaitan (tepat/perkiraan/tinjau); klik → sorot bangunan terkait.
- **Mode admin** (token di `sessionStorage`, dengan try/catch): verifikasi kategori, pemetaan atribut, jalankan proses,
  antrean, banding versi (+fitur/−fitur, bangunan masuk/keluar, per kelurahan, di peta), verifikasi/arsipkan.
- Cesium hanya di chunk `/peta` (AGENTS.md §4).

### Catatan pelaksanaan Tahap 5

- Migrasi 0013 (`lapisan.catatan_publik`; PATCH kolom ini tidak membatalkan verifikasi). R3 dan R5 (review Tahap 4) ditutup.
- Hasil yang pernah terverifikasi lalu ditarik (proses dan gabungan): publik menerima `status: "sedang diperbarui"` tanpa angka, plus `pengganti` bila sudah ada hasil terverifikasi pengganti (frontend langsung menampilkannya). `warna`/`objek`/`csv` proses tetap 404. Menggantikan perilaku 404 Tahap 4.
- **Penarikan berlaku seketika** (tidak pernah diantrekan; baris terkunci → 503). `arsipkan_lapisan` menarik semua baris bebas seketika; hanya proses yang sedang dihitung (belum publik) diarsipkan lewat antrean, didahulukan. Verifikasi yang terkunci → 202 + tugas `admin`. L6: `POST /gabungan` mengembalikan `tugas_id`.
- **Ambang tidak menyaring** `objek`/`warna`/`csv`: semua objek dikirim dengan `di_atas_ambang`. Peta mewarnai semua yang bersinggungan; di bawah ambang berwarna sendiri.
- Rentang wajib untuk jumlah bangunan (utama, per wilayah, gabungan; gabungan memakai tiga hitungan). Angka lain memakai catatan kaki.
- Fasilitas titik dengan |jarak ke tepi| ≤ toleransi ditandai "di tepi, tidak pasti".
- Pewarnaan: `setAnalisisStyle` di `tilesetStyle.js` (evaluator kustom + `Map`); chip dan legenda memuat judul, status, ambang; status diperiksa ulang tiap 30 s.
- Diam = 0 frame: `composables/stabilkanKamera.js` (API publik saja; bug sejak redesign v2, bukan dari panel analisis). Tambalan metode privat Cesium yang sempat dicoba **dibuang** (merusak pemuatan tile).
- Kartu bangunan dimuat ulang tiap 30 s dan saat jendela terlihat. Satu wilayah pengumuman pembaca layar.

## Tahap 5b — fitur admin yang masih lewat CLI

Belum ada di UI: arti kode kelas (`app.analisis.admin kelas`), keputusan versi `ditahan` (`app.analisis.antrean terima|tolak`; API ada), ubah periode/skala (`PATCH /lapisan/{id}`; API ada).

## Tahap 6 — Verifikasi, kinerja, dokumen → BERHENTI & LAPOR

- **Ketepatan:** Banjir 2024 × bangunan untuk 3 kelurahan dicocokkan dengan query PostGIS manual yang ditulis terpisah
  (dan QGIS bila bisa). Selisih harus 0.
- **Target kinerja** (ukur dan laporkan; bila gagal laporkan penyebabnya, jangan turunkan target):
  - satu proses bangunan × satu lapisan < 3 menit, median 3 kali ukur (direvisi pemilik 2026-11-27; semula < 60 detik)
  - sinkron katalog + cek pembaruan tanpa perubahan < 1 menit dan tanpa unduhan WFS
  - ringkasan panel < 300 ms (cache hangat)
  - pewarnaan ≥1.000 bangunan tanpa penurunan FPS dibanding baseline mode Hemat/Seimbang
  - memori PostGIS dan backend saat analisis
- Network log: browser tidak pernah memanggil geoportal langsung.
- `npm test`, pytest, `vite build`, uji browser kedua tema lulus.
- **Dokumen:** ADR-008 (finalkan), AGENTS.md (skema, endpoint, antrean, token admin, env), STATUS.md (hutang:
  autentikasi, metadata GeoNode, keputusan batas wilayah), README (cara menjalankan sinkron dan analisis).
- **Laporan akhir:** angka Banjir 2019–2026 (deret kejadian) dan multi-bahaya (sebagai DRAF), tangkapan layar kedua
  tema, hasil kinerja, daftar berkas berubah, usulan commit (migrasi, backend, frontend, tes, dokumen terpisah).
  **Tunggu persetujuan.**

### Catatan pelaksanaan Tahap 6

- Ketepatan Banjir 2024 selisih 0 (per ID, query terpisah). QGIS tidak dipakai.
- Semua target kinerja terpenuhi; angka di `data-pipeline/reports/analisis_tahap6.md` (**semua DRAF**, dari salinan DB).

### Perlu keputusan pemilik

- Tetapkan ADR-008; ambang bawaan antarmuka (kini 10%).
- Verifikasi lapisan di `spectra_dev` (belum satu pun), arti kelas Karhutla/Longsor/Rawan Banjir.
- Bandingkan angka banjir dengan data BPBD sebelum dipakai di laporan.
- Autentikasi sungguhan (penghalang deployment) dan rate limit di Nginx.
