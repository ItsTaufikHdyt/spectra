-- 0010: versi ditahan yang sudah disusul menjadi 'usang' (tidak bisa diterima); antrean menghitung percobaan.
ALTER TABLE analisis.versi_lapisan DROP CONSTRAINT versi_lapisan_status_check;
ALTER TABLE analisis.versi_lapisan ADD CONSTRAINT versi_lapisan_status_check CHECK (status IN ('aktif', 'ditahan', 'ditolak', 'usang'));
ALTER TABLE analisis.antrean ADD COLUMN percobaan integer NOT NULL DEFAULT 0;
