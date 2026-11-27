-- 0009: Rawan Karhutla (indkhl) dan Rawan Longsor (indls) membagi hampir seluruh kota per kelas yang artinya tidak
-- terdokumentasi: diperlakukan seperti Rawan Banjir (berkelas; ditolak sampai pemetaan_kelas dikonfirmasi).
UPDATE analisis.lapisan SET berkelas = true, pemetaan_atribut = pemetaan_atribut || '{"kelas": "indkhl"}' WHERE type_name = 'geonode:kebakaranhutla_ar_10k';
UPDATE analisis.lapisan SET berkelas = true, pemetaan_atribut = pemetaan_atribut || '{"kelas": "indls"}' WHERE type_name = 'geonode:tanahlongsor_ar_10k';
UPDATE analisis.lapisan SET pemetaan_atribut = pemetaan_atribut || '{"kelas": "kode_bnjr"}' WHERE type_name = 'geonode:rwnbanjir_ar_25k';
