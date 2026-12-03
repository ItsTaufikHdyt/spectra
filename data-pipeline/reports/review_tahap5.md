# Review independen analisis spasial Tahap 5 (frontend) dan tindak lanjut

Tiap review dilakukan agen terpisah, baca-saja (kueri DB hanya dengan ROLLBACK, tanpa geoportal), terhadap backend uji
di atas **salinan** basis data (`spectra_uji`). Setiap perbaikan direproduksi dengan tes yang gagal lebih dulu.

## Review 1 (2026-11-27)

| # | Temuan | Tindak lanjut (keputusan pemilik) |
|---|---|---|
| T1 (Tinggi) | Bangunan bersinggungan di bawah ambang tampil berwarna asli ("tidak tercatat") | `objek`/`warna`/`csv` memuat semua objek dengan `di_atas_ambang`; di bawah ambang berwarna dan berlabel sendiri; kartu menyebut persen tapak dan posisinya terhadap ambang |
| S1 | Warna basi/draf menempel tanpa judul | Legenda memuat judul, status, ambang; chip "Pewarnaan aktif"; status diperiksa berkala |
| S2 | Banding menimpa peta di bawah judul hasil lain | Mode banding berspanduk; angka hasil lain disembunyikan |
| S3 | CSV gabungan tanpa keterangan wajib | CSV proses dan gabungan memuat sumber, periode, skala, waktu, status, catatan |
| S4 | Gabungan diarsipkan hilang | "Sedang diperbarui", sama dengan proses |
| S5 | Angka tanpa rentang | Rentang wajib untuk jumlah bangunan; angka lain bercatatan kaki; API gabungan tanpa angka mentah |
| R1–R7 (Rendah) | Timer bocor, sisa banding, angka basi, pengganti, penarikan lewat antrean, judul gabungan, aksesibilitas | Semua diperbaiki; penarikan berlaku seketika; pengganti terverifikasi langsung ditampilkan |
| — | Fasilitas di tepi poligon | "di tepi, tidak pasti" |
| — | Peta diam terus merender pada orientasi kamera tertentu (sejak redesign v2) | Diperbaiki; lihat H1 |

## Review 2 (2026-11-28): putusan "belum bersih"

| # | Temuan | Tindak lanjut |
|---|---|---|
| H1 (Tinggi) | Perbaikan FPS pertama menimpa metode privat `camera._updateCameraChanged`: `timeSinceMoved` selalu 0, tile tertunda tidak pernah dimuat | **Tambalan dibuang.** Fungsi Cesium asli utuh; lihat "Render saat diam" |
| M1 | Kartu bangunan bisa terus menampilkan hasil yang sudah ditarik | Kartu dimuat ulang tiap 30 s dan saat jendela terlihat, tanpa dikosongkan; `segarkan()` lewat `periksa()` agar pemberitahuan tidak hilang |
| Rendah | Admin: pesan "Pewarnaan dihapus" padahal warna tampil | Pesan menyebut status baru |
| Rendah | Gabungan usang tanpa tanda bagi admin | Label "usang" di pilihan, lencana, dan daftar admin |
| Rendah | CSV proses tanpa `catatan_publik_target` | Ditambahkan; `di_atas_ambang` ditulis "ya"/"tidak" |
| Rendah | "Di tepi" terlalu hati-hati lintas kelas | Jarak terhadap geometri lebur per kelas; tidak ditandai bila jauh di dalam salah satu kelas |
| Rendah | Judul banding tanpa nama lapisan; kartu tetap berangka saat banding | Judul memuat lapisan; kartu menyembunyikan angka selama banding |
| Rendah | Pemberitahuan dibacakan berulang | Satu wilayah `role="status"` di `MapOverlay` |
| Rendah | Biaya pemeriksaan berkala gabungan belum diukur | Diukur (dev, 5 kali): deret 7 periode 112–180 ms; multi-bahaya ±50 ribu objek 179–203 ms. Di bawah 300 ms, jadi tetap dihitung saat diminta |

## Render saat diam (H1)

- **Gejala:** di pose tertentu (`uji_tata_letak.cjs`, `POSE_PEMICU`) peta diam merender ±7 frame/detik.
- **Akar masalah (bukan di kode spectra):** pada Cesium 1.146.0, pendengar `camera.changed` apa pun membuat Cesium
  memanggil getter `camera.heading` tiap tick; getter itu menggeser `camera.up` ±1,4e-15 (ambang Cesium 1e-15).
  `viewer.entities` bawaan setiap `Viewer` sudah memasang satu pendengar (`EntityCluster`). Dibuktikan: pendengar
  spectra dilepas, lalu semua data source dibuang: tetap merender; `requestRender` tidak pernah dipanggil.
- **Perbaikan:** `composables/stabilkanKamera.js`, hanya API publik: pada `scene.preUpdate`, orientasi yang berbeda
  sebesar derau (≤ 1e-12) dikembalikan. Bergantung pada urutan frame Cesium; periksa saat upgrade.
- **Penjaga:** diam 0 frame di pose pemicu; `timeSinceMoved` bertambah; tile di 3 pose sama dengan baseline tanpa
  perbaikan; putaran 1e-7 rad per frame tetap terjadi. Uji mutasi: menyelipkan tambalan lama membuat tes tile gagal.
- Reviewer 2 tidak berhasil memunculkan render terus-menerus pada percobaannya; gejalanya bergantung orientasi.

## Review 3 (2026-11-29, diff perbaikan dan Tahap 6): **bersih**, tanpa temuan Tinggi atau Sedang

Dipersingkat atas permintaan pemilik. Dibuktikan reviewer: di pose pemicu 22 frame per 3 s tanpa perbaikan, 0 dengan
perbaikan; 24 pose acak 0 dengan perbaikan; geser, miring, putar, roda, tombol, `flyTo`, dan putaran sangat pelan tetap
bekerja; `timeSinceMoved` dan jumlah tile sama dengan baseline di 27 pose; tidak ada penimpaan anggota privat.

| Temuan Rendah | Tindak lanjut |
|---|---|
| Kartu bangunan menyusul sampai 30 s setelah keputusan admin | Diperbaiki (tes gagal dulu) |
| Bila backend tak terjangkau, kartu tetap menampilkan data lama berlabel "belum dapat diperiksa ulang" | Dicatat di STATUS (disengaja) |
| Dua `periksa()` bersamaan bisa sesaat menampilkan pesan yang salah | Dicatat |
| `lookAtTransform` menetap tetap merender saat diam (sama tanpa perbaikan) | Dicatat; tidak dipakai aplikasi |
| Setelah morph 2D/3D buatan, `timeSinceMoved` terbaca 0 | Dicatat; aplikasi tidak menyediakan morph |

Tidak diperiksa reviewer: `uji_analisis.cjs`, pytest penuh, `vite build`, perangkat sentuh, GPU lain.
