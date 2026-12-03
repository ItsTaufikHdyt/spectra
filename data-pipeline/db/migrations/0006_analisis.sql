-- 0006: skema analisis spasial bangunan terdampak (docs/adr ADR-008, direncanakan).
-- Aturan: data lama tidak ditimpa (pembaruan = versi baru); hasil terpisah dari core.bangunan (ADR-006);
-- semua hasil baru berstatus draf; hanya yang terverifikasi tampil untuk umum.
CREATE SCHEMA IF NOT EXISTS analisis;

CREATE TABLE analisis.lapisan (
    id                  serial PRIMARY KEY,
    csw_identifier      text NOT NULL UNIQUE,
    judul               text NOT NULL,
    abstrak             text,
    type_name           text,
    url_layanan         text,
    jenis_geometri      text CHECK (jenis_geometri IN ('poligon', 'titik', 'garis')),   -- dari DescribeFeatureType
    crs_asli            text,                                                            -- DefaultCRS GetCapabilities (data selalu diminta 4326)
    skala               integer,                                                         -- penyebut skala
    sumber_skala        text CHECK (sumber_skala IN ('metadata', 'nama_layer', 'admin')),
    kategori            text NOT NULL CHECK (kategori IN ('bahaya', 'fasilitas', 'jaringan', 'wilayah', 'lainnya')),
    subkategori         text,
    sifat               text CHECK (sifat IN ('kejadian', 'zona')),
    berkelas            boolean NOT NULL DEFAULT false,   -- zona yang membagi wilayah per kelas; butuh pemetaan_kelas terkonfirmasi
    pemetaan_kelas      jsonb,                            -- {"kode": {"1": "label"}, "sumber_konfirmasi": "...", "tanggal": "YYYY-MM-DD"}
    periode_mulai       date,
    periode_selesai     date,
    periode_label       text,
    periode_parsial     boolean NOT NULL DEFAULT false,
    sumber_periode      text CHECK (sumber_periode IN ('judul', 'atribut')),
    pemetaan_atribut    jsonb NOT NULL DEFAULT '{}'::jsonb,   -- kolom tanggal, kelas, nama, jenis
    status_kategori     text NOT NULL DEFAULT 'usulan' CHECK (status_kategori IN ('usulan', 'terverifikasi')),
    diverifikasi_oleh   text,
    waktu_verifikasi    timestamptz,
    tersedia_di_katalog boolean NOT NULL DEFAULT true,
    status_wfs          text CHECK (status_wfs IN ('terbit', 'tidak_terbit', 'galat')),
    terakhir_dicek      timestamptz,
    tanggal_rekaman_csw timestamptz,
    CHECK (periode_selesai IS NULL OR periode_mulai IS NULL OR periode_selesai >= periode_mulai)
);

CREATE TABLE analisis.versi_lapisan (
    id                  serial PRIMARY KEY,
    lapisan_id          integer NOT NULL REFERENCES analisis.lapisan (id),
    waktu_ambil         timestamptz NOT NULL DEFAULT now(),
    hash                char(64) NOT NULL,                 -- sha256 GeoJSON terurut
    jumlah_fitur        integer NOT NULL,
    jumlah_diperbaiki   integer NOT NULL DEFAULT 0,
    jumlah_gagal        integer NOT NULL DEFAULT 0,
    ringkasan_perubahan jsonb,
    UNIQUE (lapisan_id, hash)                              -- isi sama = bukan versi baru
);

CREATE TABLE analisis.fitur (
    id         bigserial PRIMARY KEY,
    versi_id   integer NOT NULL REFERENCES analisis.versi_lapisan (id),
    id_asli    text,
    geom       geometry(Geometry, 32650) NOT NULL CHECK (GeometryType(geom) IN ('MULTIPOINT', 'MULTILINESTRING', 'MULTIPOLYGON')),
    nama       text,
    kelas      text,
    tanggal    date,
    atribut    jsonb NOT NULL DEFAULT '{}'::jsonb,         -- teks asli disimpan mentah (tidak diurai)
    valid_asli boolean NOT NULL
);
CREATE INDEX fitur_geom ON analisis.fitur USING GIST (geom);
CREATE INDEX fitur_versi ON analisis.fitur (versi_id);

CREATE TABLE analisis.fitur_potong (                        -- hasil ST_Subdivide, hanya untuk perhitungan
    id       bigserial PRIMARY KEY,
    fitur_id bigint NOT NULL REFERENCES analisis.fitur (id) ON DELETE CASCADE,
    versi_id integer NOT NULL REFERENCES analisis.versi_lapisan (id),
    geom     geometry(Geometry, 32650) NOT NULL
);
CREATE INDEX fitur_potong_geom ON analisis.fitur_potong USING GIST (geom);
CREATE INDEX fitur_potong_versi ON analisis.fitur_potong (versi_id);

CREATE TABLE analisis.nama_wilayah (
    id        serial PRIMARY KEY,
    jenis     text NOT NULL CHECK (jenis IN ('kelurahan', 'kecamatan')),
    nama_baku text NOT NULL,
    slug      text,                                        -- slug data spectra (kelurahan)
    alias     text[] NOT NULL DEFAULT '{}',
    sumber    text NOT NULL,
    UNIQUE (jenis, nama_baku)
);

CREATE TABLE analisis.versi_wilayah (
    id                     serial PRIMARY KEY,
    versi_kelurahan_id     integer NOT NULL REFERENCES analisis.versi_lapisan (id),
    versi_rt_id            integer REFERENCES analisis.versi_lapisan (id),
    waktu_dibuat           timestamptz NOT NULL DEFAULT now(),
    status                 text NOT NULL DEFAULT 'draf' CHECK (status IN ('draf', 'terverifikasi', 'diarsipkan')),
    diverifikasi_oleh      text,
    waktu_verifikasi       timestamptz
);

CREATE TABLE analisis.wilayah_bangunan (
    versi_wilayah_id integer NOT NULL REFERENCES analisis.versi_wilayah (id),
    id_bangunan      text NOT NULL REFERENCES core.registri_id (id),
    kelurahan        text,
    kecamatan        text,
    rt               text,
    PRIMARY KEY (versi_wilayah_id, id_bangunan)
);

CREATE TABLE analisis.kaitan_fasilitas (
    id          bigserial PRIMARY KEY,
    versi_id    integer NOT NULL REFERENCES analisis.versi_lapisan (id),
    fitur_id    bigint NOT NULL REFERENCES analisis.fitur (id),
    id_bangunan text REFERENCES core.registri_id (id),
    status      text NOT NULL CHECK (status IN ('tepat', 'perkiraan', 'tinjau')),
    jarak_m     double precision,
    kandidat    jsonb,
    UNIQUE (versi_id, fitur_id)
);

CREATE TABLE analisis.proses (
    id                    serial PRIMARY KEY,
    versi_bahaya_id       integer NOT NULL REFERENCES analisis.versi_lapisan (id),
    jenis_target          text NOT NULL CHECK (jenis_target IN ('bangunan', 'lapisan')),
    versi_target_id       integer REFERENCES analisis.versi_lapisan (id),
    hash_target           text NOT NULL,                   -- target bangunan: hash data bangunan saat dihitung
    toleransi_m           numeric NOT NULL CHECK (toleransi_m >= 0),
    versi_metode          text NOT NULL,
    status                text NOT NULL DEFAULT 'antre' CHECK (status IN ('antre', 'berjalan', 'draf', 'terverifikasi', 'diarsipkan', 'gagal')),
    peringatan            jsonb NOT NULL DEFAULT '[]'::jsonb,
    dijalankan_oleh       text,
    diverifikasi_oleh     text,
    waktu_dibuat          timestamptz NOT NULL DEFAULT now(),
    waktu_mulai           timestamptz,
    waktu_selesai         timestamptz,
    durasi_detik          double precision,
    menggantikan_proses_id integer REFERENCES analisis.proses (id),
    CHECK ((jenis_target = 'bangunan' AND versi_target_id IS NULL) OR (jenis_target = 'lapisan' AND versi_target_id IS NOT NULL))
);

CREATE TABLE analisis.hasil (                               -- hanya objek yang bersinggungan dengan penyangga luar
    proses_id            integer NOT NULL REFERENCES analisis.proses (id),
    fitur_bahaya_id      bigint NOT NULL REFERENCES analisis.fitur (id),
    id_target            text NOT NULL,                     -- ID bangunan, atau id fitur target
    metode_geom          text NOT NULL CHECK (metode_geom IN ('footprint', 'bbox', 'titik', 'poligon', 'garis')),
    luas_tumpang_m2      double precision,
    persen               double precision,
    pusat_di_dalam       boolean,
    di_dalam             boolean,
    jarak_ke_tepi_m      double precision,
    panjang_tumpang_m    double precision,
    kena_penyangga_luar  boolean NOT NULL,
    kena_penyangga_dalam boolean NOT NULL,
    zona_keyakinan       text NOT NULL CHECK (zona_keyakinan IN ('inti', 'tepi', 'sekitar')),
    kelas_bahaya         text,
    PRIMARY KEY (proses_id, fitur_bahaya_id, id_target),
    CHECK (kena_penyangga_luar),
    CHECK ((zona_keyakinan = 'inti') = kena_penyangga_dalam)   -- inti = kena penyangga −toleransi
);
CREATE INDEX hasil_proses_target ON analisis.hasil (proses_id, id_target);

CREATE TABLE analisis.gabungan (
    id           serial PRIMARY KEY,
    jenis        text NOT NULL CHECK (jenis IN ('deret_kejadian', 'multi_bahaya')),
    judul        text NOT NULL,
    proses_ids   integer[] NOT NULL,
    ambang       numeric NOT NULL CHECK (ambang >= 0 AND ambang <= 100),
    status       text NOT NULL DEFAULT 'draf' CHECK (status IN ('draf', 'terverifikasi', 'diarsipkan')),
    waktu_dibuat timestamptz NOT NULL DEFAULT now(),
    diverifikasi_oleh text
);

CREATE TABLE analisis.profil_bangunan (
    gabungan_id integer NOT NULL REFERENCES analisis.gabungan (id),
    id_bangunan text NOT NULL REFERENCES core.registri_id (id),
    jumlah      integer NOT NULL,
    rincian     jsonb NOT NULL,
    PRIMARY KEY (gabungan_id, id_bangunan)
);
CREATE INDEX profil_gabungan_jumlah ON analisis.profil_bangunan (gabungan_id, jumlah);

CREATE TABLE analisis.antrean (
    id               bigserial PRIMARY KEY,
    jenis_tugas      text NOT NULL,
    parameter        jsonb NOT NULL DEFAULT '{}'::jsonb,
    status           text NOT NULL DEFAULT 'antre' CHECK (status IN ('antre', 'berjalan', 'selesai', 'gagal')),
    dibuat           timestamptz NOT NULL DEFAULT now(),
    jalankan_setelah timestamptz,                          -- mis. tugas berat dijadwalkan di luar jam kerja
    mulai            timestamptz,
    selesai          timestamptz,
    galat            text
);
CREATE INDEX antrean_status ON analisis.antrean (status, jalankan_setelah, id);
