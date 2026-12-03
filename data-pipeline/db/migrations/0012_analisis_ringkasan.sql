-- 0012: tabel ringkasan dihitung di akhir proses (endpoint tidak menghitung persen per bangunan saat diminta).
ALTER TABLE analisis.proses ADD COLUMN versi_wilayah_id integer REFERENCES analisis.versi_wilayah (id);
ALTER TABLE analisis.proses ADD COLUMN luas_bahaya_m2 jsonb;   -- {kelas: m2 geometri lebur}; NULL = ringkasan belum ada
CREATE TABLE analisis.ringkasan (
    proses_id       integer NOT NULL REFERENCES analisis.proses (id),
    ambang          smallint NOT NULL,
    tingkat         text NOT NULL CHECK (tingkat IN ('kota', 'kecamatan', 'kelurahan', 'rt')),
    kecamatan       text,
    kelurahan       text,
    rt              text,
    zona_keyakinan  text NOT NULL CHECK (zona_keyakinan IN ('inti', 'tepi', 'sekitar')),
    objek           integer NOT NULL,
    pusat_di_dalam  integer NOT NULL,
    minimal_ambang  integer NOT NULL,                 -- bersinggungan dan persen >= ambang
    luas_tumpang_m2 double precision,                 -- objek yang lolos ambang
    luas_objek_m2   double precision                  -- luas tapak (tanpa tapak: bbox) objek yang lolos ambang
);
CREATE INDEX ringkasan_proses ON analisis.ringkasan (proses_id, ambang);
