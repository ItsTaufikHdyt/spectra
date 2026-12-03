# Review independen analisis spasial Tahap 2 dan 3 (2026-11-27) dan tindak lanjut

Reviewer: agen terpisah, baca-saja (kueri DB hanya dengan ROLLBACK, tanpa geoportal). Saat direview: 83 tes lulus.
Tidak ditemukan injeksi SQL, kebocoran rahasia, atau salah SRID/satuan. Tidak diuji reviewer: kinerja ulang, CLI, geoportal.

## Temuan dan keputusan pemilik

| # | Temuan | Keputusan / tindak lanjut |
|---|---|---|
| 1 | Versi `ditahan` yang usang masih bisa diterima setelah sumber pulih | **Diperbaiki**: status `usang` (migrasi 0010); `terima` hanya untuk ditahan terakhir |
| 2 | Kelas yang hanya disentuh (luas 0) masuk profil gabungan | **Diperbaiki**: hanya luas/panjang > 0 atau titik di dalam (`hasil_objek.kelas`) |
| 3 | Persen dihitung ulang dari data terkini | **Diperbaiki**: `analisis.hasil_objek` diisi di akhir proses (0011); gabungan menolak `hash_target` berbeda |
| 4 | Peringatan beda periode tidak pernah muncul | Dicatat **belum aktif**: target bangunan tidak punya tahun |
| 5 | Celah sempit antar-poligon dianggap tepi bahaya | **Diperbaiki**: celah ≤10 cm ditutup, hanya untuk penyangga dalam |
| 6 | Ganti `type_name` tidak membatalkan verifikasi | Tahap 4 |
| 7 | Ringkasan proses antre/gagal bernilai nol | **Diperbaiki**: status saja, tanpa angka |
| 8 | Paging WFS tanpa kunci urut | **Diperbaiki**: verifikasi jumlah = numberMatched dan `id_asli` unik. Ke-23 lapisan terbit punya `fid` |
| 9 | Proses pengganti bisa berlipat | Tahap 4 |
| 10 | Tugas yang crash diulang tanpa batas; galat sementara jadi permanen | **Diperbaiki**: maks 3 percobaan; galat sementara diulang dengan jeda 60 s lalu 300 s |
| 11 | Deret menerima periode tumpang tindih | Tahap 4 |
| 12 | Peringatan cakupan memakai batas belum diverifikasi; galat bila kosong | Tahap 4 |
| — | `jarak_ke_tepi_m` per fitur asal | Tahap 4: hitung terhadap geometri lebur per kelas |
| — | Celah tes | **Ditambah**: atomisitas, ambang, garis kena >1 fitur, periode parsial, hash geometri, advisory lock |

Tiap perbaikan direproduksi dengan tes yang gagal lebih dulu; tes celah sempit dan ambang dibuktikan lewat mutasi kode.

## Pengukuran penutupan celah (bangunan zona `inti`, 7 periode banjir, dihitung lalu di-rollback)

| Periode | Tanpa | 10 cm (dipakai) | 1 m |
|---|---:|---:|---:|
| 2019–2020 | 11.507 | 11.507 | 11.505 |
| 2021 | 7.260 | 7.261 | 7.262 |
| 2022 | 5.257 | 5.262 | 5.265 |
| 2023 | 3.154 | 3.154 | 3.164 |
| 2024 | 2.122 | 2.122 | 2.131 |
| 2025 | 2.694 | 2.709 | 2.710 |
| awal 2026 (parsial) | 4.190 | 4.239 | 4.241 |

Selisih turun 2 pada 1 m (2019–2020) berasal dari pendekatan busur `ST_Buffer`. Penyusutan harus tiga langkah
(+0,05, −0,05, −toleransi): menggabungkan dua langkah menyusut membuat inti 10 cm turun pada beberapa periode.
Angka utama, rentang atas, dan persen per bangunan tidak berubah.

Waktu proses Karhutla naik dari ±59 s menjadi ±90 s (satu kali ukur) karena persen per objek kini dihitung di dalam
proses; ringkasan turun dari 28 s menjadi 0,05 s. Median 3 kali ukur belum dilakukan.

## Pengambilan ulang dengan aturan paging baru (2026-11-27, dev)

| Lapisan | Fitur | Hash | Waktu |
|---|---:|---|---:|
| Banjir 2023 | 144 → 144 | sama | 1 s |
| Banjir 2024 | 129 → 129 | sama | <1 s |
| Rawan Tanah Longsor | 6.640 → 6.640 | sama | 21 s |
| Rawan Karhutla | 79.167 → 79.167 | sama | 302 s |

Keempatnya lolos verifikasi; tidak ada versi baru.
