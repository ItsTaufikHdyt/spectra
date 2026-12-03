# ADR-008: Analisis spasial bangunan terdampak

- **Status:** Diusulkan (isi final setelah Tahap 6, 2026-11-29; menunggu penetapan pemilik)
- **Tanggal:** 2026-11-27
- **Terkait:** ADR-001, ADR-003, ADR-006; `docs/rencana/analisis-spasial.md`; migrasi `0006_analisis.sql`

> Sudah ada di dev: skema `analisis`, sinkron katalog, ambil dan versi, perhitungan, API, dan antarmuka (tab
> "Analisis"). Verifikasi akhir: `data-pipeline/reports/analisis_tahap6.md`.

## Konteks
Lapisan bahaya geoportal akan ditumpangsusunkan dengan 51.873 bangunan. Poligon berskala 1:25.000 sampai 1:5.000,
metadatanya lemah, dan dapat berubah sewaktu-waktu. Angka per bangunan mudah dibaca lebih pasti daripada datanya.

## Keputusan (final)
1. **Versi tanpa timpa.** Perubahan isi lapisan (hash berbeda) menjadi versi baru; hasil lama diarsipkan. Admin boleh
   **menghapus hasil permanen** (diubah 2026-11-29; bukan yang sedang terbit atau dihitung), sehingga angka yang pernah
   tampil tidak selalu dapat dilacak lagi. Setiap angka dapat dilacak ke lapisan, versi, waktu ambil, metode, ambang, dan status verifikasi.
2. **Draf → terverifikasi.** Semua hasil baru berstatus draf sampai diverifikasi admin. Kategori lapisan juga usulan
   sampai diverifikasi.
3. **Publik hanya melihat data terverifikasi.** Hasil juga ditarik bila pengaturan lapisannya berubah (diarsipkan) atau
   salah satu proses gabungan tidak lagi terverifikasi ("sedang diperbarui", tanpa angka).
4. **Kejadian dan zona dibedakan.** Kejadian: "Bangunan di area genangan tercatat (periode X)". Zona: "Bangunan di zona
   \<nama lapisan\>". Periode adalah "periode pendataan". Zona berkelas tidak dipakai sebelum arti kelasnya
   dikonfirmasi.
5. **Zona keyakinan dan rentang.** Hitung dengan poligon asli dan penyangga ±toleransi menurut skala: `inti` (kena
   −toleransi), `tepi` (kena asli, tidak −toleransi), `sekitar` (hanya +toleransi). Ringkasan selalu memuat angka utama,
   rentang, dan rincian per zona, dengan catatan bahwa hasil per bangunan bersifat indikatif.
6. **Profil, bukan skor.** Gabungan multi-bahaya menampilkan daftar bahaya, kelas, dan persen; tidak ada skor atau
   indeks risiko.
7. **Label karhutla.** "Rawan Kebakaran Hutan dan Lahan" adalah karhutla, tidak pernah dilabeli kebakaran bangunan.
8. **Hasil terpisah dari data bangunan** (ADR-006): `core.bangunan` dan tile tidak diubah.
9. **Ambang tidak menyembunyikan.** Semua objek yang bersinggungan tetap dikirim dan diwarnai; yang di bawah ambang
   berwarna dan berlabel sendiri. Warna asli hanya untuk yang tidak bersinggungan.
10. **Rentang wajib untuk jumlah bangunan** (utama, per wilayah, gabungan; gabungan: terendah–tertinggi dari tiga
    hitungan). Angka lain dihitung dari poligon asli dan diberi catatan.
11. **Penarikan seketika.** Pengarsipan tidak pernah diantrekan (kecuali baris yang sedang dihitung dan belum publik,
    didahulukan). Halaman yang terbuka memeriksa ulang tiap 30 s; pengganti terverifikasi langsung ditampilkan.
12. **Keterangan mengikuti hasil.** Setiap hasil (layar dan CSV) memuat sumber, periode pendataan, skala, metode,
    waktu, status, label indikatif, dan `catatan_publik` (mengubah catatan tidak membatalkan verifikasi).
13. **Fasilitas titik** dalam toleransi dari tepi geometri lebur per kelas, dan tidak jauh di dalam kelas mana pun,
    ditandai "di tepi, tidak pasti".
14. **Peta** diwarnai di sisi klien lewat lookup `Map` per ID (tanpa daftar ID dalam ekspresi gaya).

Toleransi = 0,0005 × skala. Penyusutan (−toleransi) dihitung dari gabungan fitur per kelas, bukan per fitur, agar tepi
bersama antar-poligon tidak dianggap tepi bahaya; hasil tetap tertaut ke fitur asal.

Kinerja (direvisi 2026-11-27): satu proses < 3 menit (median 3 kali ukur); ringkasan < 300 ms dari tabel ringkasan yang
dihitung di akhir proses.

Celah antar-poligon ≤ 10 cm ditutup (geometri lebur per kelas diperbesar 0,05 m lalu diperkecil 0,05 m, baru disusutkan
sebesar toleransi), **hanya untuk penyangga dalam/zona inti**. Pembanding 1 m berbeda paling banyak 10 bangunan per
periode banjir. Ukuran per objek disimpan saat proses (`hasil_objek`); gabungan hanya dari data bangunan yang sama.

## Terbuka
- Apakah poligon banjir adalah batas genangan atau kawasan terdampak: bandingkan dengan data BPBD sebelum angkanya
  dipakai di laporan.
- Arti `kode_bnjr` 1/2/3 pada Rawan Banjir.
- Autentikasi: token admin dari env hanya sementara. `/api/layers*` dan `/api/sources/inspect` belum berautentikasi
  (penghalang deployment).
- Ambang bawaan: antarmuka memakai 10% (angka utama "bersinggungan" tidak bergantung ambang); perlu ditetapkan pemilik.
- Pembakuan ejaan wilayah terhadap daftar kode wilayah Kemendagri.
- Arti kelas `indkhl` (Karhutla) dan `indls` (Longsor).
- Cek pembaruan otomatis (disiapkan, nonaktif).

## Konsekuensi
- Penyimpanan bertambah setiap versi dan proses.
- Hasil publik tertinggal dari sumber sampai ada verifikasi.
- Pada Banjir 2024 rentangnya lebar (3.065 bersinggungan; 2.020 sampai 4.282), sehingga satu angka tunggal tidak boleh
  ditampilkan tanpa rentang.
