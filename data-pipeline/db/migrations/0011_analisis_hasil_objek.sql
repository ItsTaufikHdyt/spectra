-- 0011: ukuran per objek dihitung sekali di akhir proses, sehingga angka tidak bergantung pada data yang berubah sesudahnya.
CREATE TABLE analisis.hasil_objek (
    proses_id       integer NOT NULL REFERENCES analisis.proses (id),
    id_target       text NOT NULL,
    zona_keyakinan  text NOT NULL CHECK (zona_keyakinan IN ('inti', 'tepi', 'sekitar')),
    pusat_di_dalam  boolean NOT NULL,                 -- poligon: pusat di dalam; titik: di dalam
    persen          double precision,                 -- gabungan semua fitur yang mengenai (tanpa hitung ganda)
    luas_tumpang_m2 double precision,
    panjang_tumpang_m double precision,
    kelas           text[] NOT NULL DEFAULT '{}',     -- hanya kelas yang benar-benar menutupi (luas/panjang > 0, atau titik di dalam)
    PRIMARY KEY (proses_id, id_target)
);
