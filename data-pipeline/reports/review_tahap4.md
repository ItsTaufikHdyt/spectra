# Review independen analisis spasial Tahap 4 (2026-11-27) dan tindak lanjut

Reviewer: agen terpisah, baca-saja (kueri DB hanya dengan ROLLBACK, tanpa geoportal). Tidak ada temuan Critical; tidak
ditemukan injeksi SQL, kebocoran token, atau nama admin di respons publik. Beban serentak, frontend, dan SIGTERM uvicorn
sungguhan tidak diuji.

| # | Temuan | Tindak lanjut |
|---|---|---|
| H1 | Verifikasi ulang lapisan memunculkan hasil lama berlabel baru | Diperbaiki: perubahan pengaturan mengarsipkan proses dan gabungan |
| H2 | Nama wilayah tetap publik setelah batas kembali usulan | Diperbaiki |
| M1 | Dua proses terverifikasi untuk lapisan/target sama | Diperbaiki: yang lama diarsipkan |
| M2 | Gabungan publik walau prosesnya diarsipkan | Diperbaiki (keputusan dibalik): "sedang diperbarui" tanpa angka |
| M3 | Permintaan anonim menghabiskan koneksi DB | Sebagian: pool + `statement_timeout`; rate limit di Nginx saat deployment |
| M4 | Celah SIGTERM | Diperbaiki: klaim vs penghentian dikunci; SIGTERM kedua diabaikan. Celah "cancel tanpa query" **tidak dapat direproduksi** sebagai galat (tugas tetap kembali antre, percobaan 0); ditambah tes |
| L1 | Rumus di tengah sel CSV | Diperbaiki |
| L2 | Field internal di respons publik | Diperbaiki |
| L3 | Aksi admin menunggu kunci selama proses dihitung | Dicatat (Tahap 5: 202 + polling) |
| L4 | Draf usang bisa diverifikasi | Diperbaiki |
| L5 | Verifikasi lapisan tanpa cek kelengkapan | Diperbaiki |
| L6 | `POST /gabungan` tanpa ID | Dicatat |
| L7 | Fitur lama terpakai setelah `type_name` berganti | Diperbaiki: versi lama `usang` |
| L8 | Galat 500 pada keputusan versi | Diperbaiki |
| L9 | Token tanpa panjang minimum | Diperbaiki (< 32 karakter: backend menolak start). Pembatasan percobaan mengikuti rate limit |

Setiap perbaikan direproduksi dengan tes yang gagal lebih dulu. `/api/layers*` dan `/api/sources/inspect` tanpa
autentikasi: penghalang deployment (STATUS.md), sengaja belum diubah.

## Review kedua: diff perbaikan dan tes lama yang disesuaikan

Putusan: **bersih untuk di-commit**; tidak ada tes yang dilemahkan. Lima temuan Low, dicatat dan belum diperbaiki:

| # | Temuan (dari pembacaan kode, tidak direproduksi) |
|---|---|
| R1 | Kemungkinan deadlock: verifikasi proses bersamaan dengan PATCH lapisannya (satu permintaan gagal 503, data tidak rusak) |
| R2 | Permintaan admin bisa menunggu selama `katalog.sinkron` (satu transaksi panjang) bila menyentuh baris yang diarsipkannya |
| R3 | `verifikasi_proses` mengandaikan lapisan punya versi aktif (saat ini selalu terpenuhi) |
| R4 | Ganti `type_name` menimpa status `ditolak` menjadi `usang` (jejak penolakan hilang) |
| R5 | Tidak ada tes bahwa sinkron yang mengembalikan lapisan ke `usulan` mengarsipkan proses dan gabungannya |
