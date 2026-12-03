-- 0015: garis kontur (topografi). Diturunkan dari DEM 1 m (raw/ortho/toporaster1m_*.tif) dengan gdal_contour;
-- diisi ulang oleh data-pipeline/scripts/ortho/olah_kontur.py (baris lama dari sumber yang sama dihapus dulu).
-- Datum tinggi sumber belum dicatat: elevasi apa adanya dari DEM, satuan meter.
CREATE SCHEMA IF NOT EXISTS topografi;

CREATE TABLE topografi.kontur (
    id         bigserial PRIMARY KEY,
    elevasi    numeric(7, 2) NOT NULL,           -- meter, nilai garis kontur
    indeks     boolean NOT NULL DEFAULT false,   -- garis indeks (kelipatan 5 interval)
    interval_m numeric(5, 2) NOT NULL,
    sumber     text NOT NULL,                    -- nama berkas DEM sumber
    geom       geometry(MultiLineString, 32650) NOT NULL
);
CREATE INDEX kontur_geom_gix ON topografi.kontur USING gist (geom);
CREATE INDEX kontur_sumber_idx ON topografi.kontur (sumber);
