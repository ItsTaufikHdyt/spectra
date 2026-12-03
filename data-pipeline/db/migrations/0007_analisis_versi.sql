-- 0007: celah skema analisis untuk Tahap 2 (0006 tidak diubah).
-- Keunikan (lapisan_id, hash) dicabut: isi dibandingkan dengan versi TERAKHIR; sumber yang kembali ke isi lama (A->B->A)
-- harus menjadi versi baru, bukan ditolak.
ALTER TABLE analisis.versi_lapisan DROP CONSTRAINT versi_lapisan_lapisan_id_hash_key;
ALTER TABLE analisis.versi_lapisan ADD COLUMN tanggal_rekaman_csw timestamptz;      -- tanggal CSW saat isi terakhir dicek
ALTER TABLE analisis.versi_lapisan ADD COLUMN waktu_cek timestamptz NOT NULL DEFAULT now();
CREATE INDEX versi_lapisan_lapisan ON analisis.versi_lapisan (lapisan_id, id);
ALTER TABLE analisis.proses ADD COLUMN waktu_verifikasi timestamptz;
ALTER TABLE analisis.gabungan ADD COLUMN waktu_verifikasi timestamptz;
