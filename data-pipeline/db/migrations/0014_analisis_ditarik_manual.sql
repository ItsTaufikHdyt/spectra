-- 0014: menandai proses yang ditarik admin sendiri (boleh diterbitkan lagi bila datanya masih sama).
-- Arsip karena pengaturan lapisan berubah atau karena digantikan tetap false.
ALTER TABLE analisis.proses ADD COLUMN ditarik_manual boolean NOT NULL DEFAULT false;
