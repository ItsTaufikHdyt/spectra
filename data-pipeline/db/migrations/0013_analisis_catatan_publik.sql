-- 0013: catatan admin yang selalu ikut tampil pada hasil publik (mengubahnya tidak membatalkan verifikasi).
ALTER TABLE analisis.lapisan ADD COLUMN catatan_publik text;
