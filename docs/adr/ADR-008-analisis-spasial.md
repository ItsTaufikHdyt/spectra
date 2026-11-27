# ADR-008: Analisis spasial bangunan terdampak

- **Status:** Diusulkan (draf)
- **Tanggal:** 2026-11-27
- **Terkait:** ADR-001, ADR-003, ADR-006; `docs/rencana/analisis-spasial.md`; migrasi `0006_analisis.sql`

> Yang sudah ada: skema `analisis`, sinkron katalog, nama wilayah, dan aturan penolakan lapisan bahaya. Perhitungan,
> API, dan antarmuka **direncanakan**.

## Konteks
Lapisan bahaya geoportal akan ditumpangsusunkan dengan 51.873 bangunan. Poligon berskala 1:25.000 sampai 1:5.000,
metadatanya lemah, dan dapat berubah sewaktu-waktu. Angka per bangunan mudah dibaca lebih pasti daripada datanya.

## Keputusan (final)
1. **Versi tanpa timpa.** Perubahan isi lapisan (hash berbeda) menjadi versi baru; hasil lama diarsipkan, tidak
   dihapus. Setiap angka dapat dilacak ke lapisan, versi, waktu ambil, metode, ambang, dan status verifikasi.
2. **Draf → terverifikasi.** Semua hasil baru berstatus draf sampai diverifikasi admin. Kategori lapisan juga usulan
   sampai diverifikasi.
3. **Publik hanya melihat data terverifikasi.**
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

## Terbuka
- Arti `kode_bnjr` 1/2/3 pada Rawan Banjir.
- Autentikasi: token admin dari env hanya sementara.
- Ambang bawaan untuk angka utama publik (pilihan 1/10/25/50%; contoh API memakai 10%).
- Pembakuan ejaan wilayah terhadap daftar kode wilayah Kemendagri.
- Definisi `hash_target` untuk data bangunan.
- Cek pembaruan otomatis (disiapkan, nonaktif).

## Konsekuensi
- Penyimpanan bertambah setiap versi dan proses.
- Hasil publik tertinggal dari sumber sampai ada verifikasi.
- Pada Banjir 2024 rentangnya lebar (3.065 bersinggungan; 2.020 sampai 4.282), sehingga satu angka tunggal tidak boleh
  ditampilkan tanpa rentang.
