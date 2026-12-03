-- Elevasi tanah (DTM) di bawah tiap bangunan, untuk tileset varian <slug>_dtm. Geometri asli core.bangunan TIDAK diubah.
CREATE TABLE topografi.dasar_bangunan (
    id          text PRIMARY KEY REFERENCES core.registri_id (id),
    sumber_dem  text NOT NULL,
    z_dasar_dtm numeric(7, 3),          -- m, relatif muka laut tanpa koreksi geoid; NULL = di luar cakupan DTM
    metode      text NOT NULL CHECK (metode IN ('p10_tapak', 'titik_pusat', 'luar_cakupan')),
    n_piksel    integer NOT NULL,
    dihitung_pada timestamptz NOT NULL DEFAULT now()
);
