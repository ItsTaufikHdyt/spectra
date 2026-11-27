-- 0008: perlindungan versi tidak lengkap. Hanya versi 'aktif' yang boleh dipakai proses, wilayah, dan kaitan.
ALTER TABLE analisis.versi_lapisan ADD COLUMN status text NOT NULL DEFAULT 'aktif' CHECK (status IN ('aktif', 'ditahan', 'ditolak'));
ALTER TABLE analisis.versi_lapisan ADD COLUMN diputuskan_oleh text;
ALTER TABLE analisis.versi_lapisan ADD COLUMN waktu_keputusan timestamptz;

CREATE TABLE analisis.upaya_gagal (          -- pengambilan yang tidak menghasilkan versi (mis. sumber mendadak kosong)
    id         bigserial PRIMARY KEY,
    lapisan_id integer NOT NULL REFERENCES analisis.lapisan (id),
    waktu      timestamptz NOT NULL DEFAULT now(),
    alasan     text NOT NULL
);
