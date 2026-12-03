"""Wilayah per bangunan (versi_wilayah) dan kaitan fasilitas titik -> bangunan. core.bangunan hanya DIBACA. Tanpa commit."""

from __future__ import annotations

import json

from .nama import TYPE_BATAS_AWALAN, cocokkan

JARAK_MAKS_M = 15.0
# Titik pusat tapak; tanpa tapak memakai pusat bbox geometri LoD2.
TITIK = "COALESCE(b.pusat_footprint, ST_Centroid(ST_SetSRID(Box2D(b.geometri_lod2)::geometry, 32650)))"


def _versi_batas(conn, rt: bool) -> int | None:
    """Versi terbaru lapisan Batas Kelurahan/RT yang sudah TERVERIFIKASI."""
    awalan = TYPE_BATAS_AWALAN + ("rt" if rt else "")
    baris = conn.execute("SELECT v.id FROM analisis.versi_lapisan v JOIN analisis.lapisan l ON l.id = v.lapisan_id "
                         "WHERE v.status = 'aktif' AND l.status_kategori = 'terverifikasi' AND l.type_name LIKE %s AND (%s OR l.type_name NOT LIKE %s) ORDER BY v.id DESC LIMIT 1",
                         (awalan + "%", rt, TYPE_BATAS_AWALAN + "rt%")).fetchone()
    return baris[0] if baris else None


def susun_wilayah(conn, *, versi_kelurahan_id: int | None = None, versi_rt_id: int | None = None) -> int | None:
    """Buat versi_wilayah (draf) dari versi batas terverifikasi; None bila belum ada batas atau pasangan versinya sudah ada."""
    if versi_kelurahan_id is None:
        versi_kelurahan_id, versi_rt_id = _versi_batas(conn, False), _versi_batas(conn, True)
    if versi_kelurahan_id is None or conn.execute("SELECT 1 FROM analisis.versi_wilayah WHERE versi_kelurahan_id = %s AND versi_rt_id IS NOT DISTINCT FROM %s",
                                                  (versi_kelurahan_id, versi_rt_id)).fetchone():
        return None
    vw = conn.execute("INSERT INTO analisis.versi_wilayah (versi_kelurahan_id, versi_rt_id) VALUES (%s, %s) RETURNING id", (versi_kelurahan_id, versi_rt_id)).fetchone()[0]

    # nama sumber -> nama baku; nama yang tidak dikenal dipakai apa adanya (tidak ditebak)
    def baku(jenis, kolom):
        daftar = [{"nama_baku": n, "alias": a} for n, a in conn.execute("SELECT nama_baku, alias FROM analisis.nama_wilayah WHERE jenis = %s", (jenis,)).fetchall()]
        mentah = [r[0] for r in conn.execute("SELECT DISTINCT atribut->>%s FROM analisis.fitur WHERE versi_id = %s", (kolom, versi_kelurahan_id)).fetchall() if r[0]]
        return json.dumps({m: (cocokkan(m, daftar) or {"nama_baku": m})["nama_baku"] for m in mentah})

    cari = ("LEFT JOIN LATERAL (SELECT f.atribut FROM analisis.fitur_potong p JOIN analisis.fitur f ON f.id = p.fitur_id "
            "WHERE p.versi_id = %s AND ST_Intersects(p.geom, t.titik) ORDER BY f.id LIMIT 1) {a} ON true ")
    conn.execute(
        f"WITH t AS MATERIALIZED (SELECT b.id, {TITIK} AS titik FROM core.bangunan b) "  # TITIK dan cari dari kode
        "INSERT INTO analisis.wilayah_bangunan (versi_wilayah_id, id_bangunan, kelurahan, kecamatan, rt) "
        "SELECT %s, t.id, %s::jsonb->>(k.atribut->>'wadmkd'), %s::jsonb->>(k.atribut->>'wadmkc'), r.atribut->>'rt' FROM t "
        + cari.format(a="k") + cari.format(a="r"),
        (vw, baku("kelurahan", "wadmkd"), baku("kecamatan", "wadmkc"), versi_kelurahan_id, versi_rt_id))
    return vw


def toleransi_m(skala: int | None) -> float:
    """0,5 mm pada skala peta (1:5.000 -> 2,5 m); tanpa skala dianggap 1:5.000."""
    return (skala or 5000) * 0.0005


def putuskan(kandidat: list[tuple[str, float, bool]], toleransi: float) -> tuple[str, str | None, float | None]:
    """kandidat = [(id, jarak_m, tanpa_tapak)] dalam JARAK_MAKS_M, terdekat dulu. -> (status, id_bangunan, jarak_m).
    Setara (selisih <= toleransi) atau terdekat tanpa tapak -> ditinjau manusia. Titik di dalam tapak hanya disaingi tapak lain yang juga memuatnya."""
    if not kandidat:
        return "tinjau", None, None
    (bid, d, tanpa_tapak), lain = kandidat[0], kandidat[1:]
    if tanpa_tapak or (lain and lain[0][1] - d <= (0 if d == 0 else toleransi)):
        return "tinjau", None, d
    return ("tepat" if d == 0 else "perkiraan"), bid, d


def kaitkan_fasilitas(conn, versi_id: int) -> int:
    """Isi analisis.kaitan_fasilitas untuk satu versi lapisan titik. Idempoten.
    Bangunan tanpa tapak ikut sebagai kandidat lewat bbox geometri LoD2, tetapi tidak pernah dikaitkan otomatis."""
    tol = toleransi_m(conn.execute("SELECT l.skala FROM analisis.versi_lapisan v JOIN analisis.lapisan l ON l.id = v.lapisan_id WHERE v.id = %s", (versi_id,)).fetchone()[0])
    titik = conn.execute("SELECT id FROM analisis.fitur WHERE versi_id = %s ORDER BY id", (versi_id,)).fetchall()
    for (fid,) in titik:
        kandidat = conn.execute(
            "WITH f AS (SELECT geom FROM analisis.fitur WHERE id = %(f)s) "
            "SELECT b.id, ST_Distance(b.footprint, f.geom) AS d, false FROM f JOIN core.bangunan b ON ST_DWithin(b.footprint, f.geom, %(m)s) "
            "UNION ALL SELECT b.id, ST_Distance(ST_SetSRID(Box2D(b.geometri_lod2)::geometry, 32650), f.geom), true FROM f JOIN core.bangunan b "
            "ON b.footprint IS NULL AND ST_DWithin(ST_SetSRID(Box2D(b.geometri_lod2)::geometry, 32650), f.geom, %(m)s) "
            "ORDER BY d, id LIMIT 5", {"f": fid, "m": JARAK_MAKS_M}).fetchall()
        status, bid, jarak = putuskan(kandidat, tol)
        rinci = [{"id": i, "jarak_m": round(d, 2), "tanpa_tapak": t} for i, d, t in kandidat]
        conn.execute("INSERT INTO analisis.kaitan_fasilitas (versi_id, fitur_id, id_bangunan, status, jarak_m, kandidat) VALUES (%s, %s, %s, %s, %s, %s::jsonb) "
                     "ON CONFLICT (versi_id, fitur_id) DO NOTHING",
                     (versi_id, fid, bid, status, jarak, json.dumps(rinci) if status == "tinjau" else None))
    return len(titik)
