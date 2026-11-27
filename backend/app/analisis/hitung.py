"""
Validasi dan perhitungan satu proses: bahaya (poligon) x target (bangunan atau lapisan). core.bangunan hanya DIBACA.

Per pasangan (fitur bahaya, objek target), dengan toleransi = 0,0005 x skala bahaya:
  kena asli   = bersinggungan dengan fitur
  luar        = jarak <= toleransi (hanya pasangan ini yang disimpan)
  inti        = kena asli DAN objek bersinggungan dengan gabungan bahaya (per kelas) yang disusutkan sebesar toleransi
  tepi        = kena asli tetapi bukan inti;  sekitar = hanya luar
Penyusutan dihitung dari GABUNGAN fitur: tepi bersama antar-poligon bukan tepi bahaya. Ukuran tetap per fitur asal.

Fungsi di sini tidak melakukan commit.
"""

from __future__ import annotations

import json

from . import antrean
from .ambil import hash_bangunan, versi_aktif
from .aturan import alasan_ditolak_sebagai_bahaya
from .kaitan import TITIK, _versi_batas, toleransi_m

VERSI_METODE = "3"
TUTUP_CELAH_M = 0.05  # celah <= 2 x nilai ini ditutup, hanya untuk penyangga dalam (zona inti)
BEDA_TAHUN_MAKS = 3
AMBANG = (1, 10, 25, 50)  # persen; dihitung di akhir proses ke analisis.ringkasan
SELESAI = ("draf", "terverifikasi", "diarsipkan")


class Ditolak(ValueError):
    """Permintaan tidak sah; API (Tahap 4) mengirimnya sebagai HTTP 422."""


def _lapisan(conn, lapisan_id: int) -> dict:
    cur = conn.execute("SELECT * FROM analisis.lapisan WHERE id = %s", (lapisan_id,))
    baris = cur.fetchone()
    if baris is None:
        raise Ditolak(f"Lapisan {lapisan_id} tidak ada.")
    return dict(zip([k.name for k in cur.description], baris))


def _periksa_bahaya(conn, lapisan: dict, versi_id: int) -> None:
    if alasan := alasan_ditolak_sebagai_bahaya(lapisan):
        raise Ditolak(alasan)
    if not lapisan["skala"]:
        raise Ditolak("Lapisan bahaya belum punya skala, sehingga toleransi tidak dapat ditentukan.")
    if lapisan["berkelas"]:
        kolom = lapisan["pemetaan_atribut"].get("kelas")
        if not kolom:
            raise Ditolak("Lapisan zona berkelas: kolom kelas belum ditentukan.")
        asing = [r[0] for r in conn.execute("SELECT DISTINCT atribut->>%s FROM analisis.fitur WHERE versi_id = %s", (kolom, versi_id)).fetchall()
                 if r[0] not in lapisan["pemetaan_kelas"]["kode"]]
        if asing:
            raise Ditolak(f"Kode kelas tanpa label di pemetaan kelas: {sorted(map(str, asing))}.")


def _periksa_target(lapisan: dict) -> None:
    if lapisan["status_kategori"] != "terverifikasi":
        raise Ditolak("Kategori lapisan target belum diverifikasi admin.")
    if lapisan["status_wfs"] != "terbit" or not lapisan["jenis_geometri"]:
        raise Ditolak("Lapisan target tidak tersedia di WFS geoportal.")


def _versi(conn, lapisan_id: int) -> tuple:
    v = versi_aktif(conn, lapisan_id)
    if v is None:
        raise Ditolak(f"Lapisan {lapisan_id} belum punya versi aktif.")
    return v


def buat_proses(conn, bahaya_id: int, target_id: int | None, *, oleh: str | None = None) -> int:
    """Validasi lalu antrekan proses. target_id None = bangunan."""
    bahaya = _lapisan(conn, bahaya_id)
    if alasan := alasan_ditolak_sebagai_bahaya(bahaya):
        raise Ditolak(alasan)
    vb = _versi(conn, bahaya_id)[0]
    _periksa_bahaya(conn, bahaya, vb)
    if target_id is None:
        jenis, vt, hash_target = "bangunan", None, hash_bangunan(conn)
    else:
        _periksa_target(_lapisan(conn, target_id))
        jenis, (vt, hash_target) = "lapisan", _versi(conn, target_id)[:2]
    pid = conn.execute("INSERT INTO analisis.proses (versi_bahaya_id, jenis_target, versi_target_id, hash_target, toleransi_m, versi_metode, dijalankan_oleh) "
                       "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                       (vb, jenis, vt, hash_target, toleransi_m(bahaya["skala"]), VERSI_METODE, oleh)).fetchone()[0]
    antrean.tambah(conn, "hitung", {"proses_id": pid})
    return pid


def sql_target(versi_target_id: int | None) -> tuple[str, tuple]:
    """SELECT (id text, g, pusat, metode) untuk objek target; geometri tidak valid diperbaiki hanya untuk perhitungan."""
    sah = "CASE WHEN ST_IsValid({0}) THEN {0} ELSE ST_MakeValid({0}) END"
    if versi_target_id is None:
        g = "COALESCE(b.footprint, ST_SetSRID(Box2D(b.geometri_lod2)::geometry, 32650))"
        return (f"SELECT b.id::text AS id, {sah.format(g)} AS g, {TITIK} AS pusat, CASE WHEN b.footprint IS NULL THEN 'bbox' ELSE 'footprint' END AS metode "
                "FROM core.bangunan b", ())
    return (f"SELECT f.id::text AS id, {sah.format('f.geom')} AS g, ST_Centroid(f.geom) AS pusat, "
            "(ARRAY['titik', 'garis', 'poligon'])[ST_Dimension(f.geom) + 1] AS metode FROM analisis.fitur f WHERE f.versi_id = %s", (versi_target_id,))


def hitung_proses(conn, proses_id: int) -> bool:
    """Hitung proses berstatus 'antre' menjadi 'draf'. False bila tidak sedang antre."""
    p = conn.execute("SELECT versi_bahaya_id, versi_target_id, jenis_target, toleransi_m::float8 FROM analisis.proses WHERE id = %s AND status = 'antre' FOR UPDATE",
                     (proses_id,)).fetchone()
    if p is None:
        return False
    vb, vt, jenis, tol = p
    mulai = conn.execute("SELECT clock_timestamp()").fetchone()[0]
    bahaya = _lapisan(conn, conn.execute("SELECT lapisan_id FROM analisis.versi_lapisan WHERE id = %s", (vb,)).fetchone()[0])
    _periksa_bahaya(conn, bahaya, vb)  # pengaturan lapisan bisa berubah sejak diantrekan
    target = None
    if vt is not None:
        target = _lapisan(conn, conn.execute("SELECT lapisan_id FROM analisis.versi_lapisan WHERE id = %s", (vt,)).fetchone()[0])
        _periksa_target(target)
    kolom = bahaya["pemetaan_atribut"]["kelas"] if bahaya["berkelas"] else None
    label = json.dumps(bahaya["pemetaan_kelas"]["kode"] if bahaya["berkelas"] else {})

    conn.execute("DROP TABLE IF EXISTS a_target, a_pasang, a_lebur, a_tutup, a_dalam, a_inti")
    q, par = sql_target(vt)
    conn.execute(f"CREATE TEMP TABLE a_target ON COMMIT DROP AS {q}", par)
    conn.execute("CREATE INDEX ON a_target USING GIST (g)")
    conn.execute("ANALYZE a_target")
    conn.execute("CREATE TEMP TABLE a_pasang ON COMMIT DROP AS SELECT t.id, p.fitur_id, bool_or(ST_Intersects(t.g, p.geom)) AS kena, "
                 "bool_or(ST_Intersects(t.pusat, p.geom)) AS pusat, "
                 # luas dijumlah dari potongan fitur yang sama (tidak saling tumpang): irisan dengan fitur utuh terlalu mahal
                 "sum(CASE WHEN ST_Dimension(t.g) = 2 AND ST_Intersects(t.g, p.geom) THEN "
                 "CASE WHEN ST_CoveredBy(t.g, p.geom) THEN ST_Area(t.g) ELSE ST_Area(ST_Intersection(t.g, p.geom)) END ELSE 0 END) AS luas FROM a_target t JOIN analisis.fitur_potong p ON p.versi_id = %s AND ST_DWithin(t.g, p.geom, %s) "
                 "GROUP BY 1, 2", (vb, tol))
    conn.execute("ANALYZE a_pasang")  # autovacuum tidak menyentuh tabel TEMP
    conn.execute("CREATE TEMP TABLE a_lebur ON COMMIT DROP AS SELECT COALESCE(atribut->>%s, '') AS kelas, ST_Union(geom) AS g FROM analisis.fitur "
                 "WHERE versi_id = %s GROUP BY 1", (kolom, vb))
    # geometri lebur per kelas bercelah tertutup: dasar zona inti DAN jarak ke tepi
    conn.execute("CREATE TEMP TABLE a_tutup ON COMMIT DROP AS SELECT kelas, ST_Buffer(ST_Buffer(g, %s), %s) AS g FROM a_lebur", (TUTUP_CELAH_M, -TUTUP_CELAH_M))
    conn.execute("CREATE TEMP TABLE a_dalam ON COMMIT DROP AS SELECT kelas, ST_Subdivide(ST_Buffer(g, %s), 256) AS g FROM a_tutup", (-tol,))
    conn.execute("CREATE INDEX ON a_dalam USING GIST (g)")
    conn.execute("ANALYZE a_dalam")
    conn.execute("CREATE TEMP TABLE a_inti ON COMMIT DROP AS SELECT DISTINCT t.id, d.kelas FROM a_target t JOIN a_dalam d ON ST_Intersects(t.g, d.g)")
    conn.execute("CREATE INDEX ON a_inti (id, kelas)")
    conn.execute("ANALYZE a_inti")
    conn.execute(
        "INSERT INTO analisis.hasil (proses_id, fitur_bahaya_id, id_target, metode_geom, luas_tumpang_m2, persen, pusat_di_dalam, di_dalam, jarak_ke_tepi_m, "
        "panjang_tumpang_m, kena_penyangga_luar, kena_penyangga_dalam, zona_keyakinan, kelas_bahaya) "
        "SELECT %(pid)s, x.fitur_id, x.id, t.metode, u.luas, 100 * COALESCE(u.luas / NULLIF(ST_Area(t.g), 0), u.panjang / NULLIF(ST_Length(t.g), 0)), "
        "CASE WHEN ST_Dimension(t.g) = 2 THEN x.pusat END, CASE WHEN ST_Dimension(t.g) = 0 THEN x.kena END, "
        "CASE WHEN ST_Dimension(t.g) = 0 THEN ST_Distance(t.g, ST_Boundary(w.g)) * CASE WHEN ST_Intersects(t.g, w.g) THEN -1 ELSE 1 END END, u.panjang, true, "
        "x.kena AND i.id IS NOT NULL, CASE WHEN x.kena AND i.id IS NOT NULL THEN 'inti' WHEN x.kena THEN 'tepi' ELSE 'sekitar' END, "
        "%(label)s::jsonb ->> (f.atribut->>%(kolom)s::text) "
        "FROM a_pasang x JOIN a_target t ON t.id = x.id JOIN analisis.fitur f ON f.id = x.fitur_id "
        "JOIN a_tutup w ON w.kelas = COALESCE(f.atribut->>%(kolom)s::text, '') "
        "LEFT JOIN a_inti i ON i.id = x.id AND i.kelas = COALESCE(f.atribut->>%(kolom)s::text, '') "
        "CROSS JOIN LATERAL (SELECT "
        "  CASE WHEN ST_Dimension(t.g) = 2 THEN x.luas END AS luas, "
        "  CASE WHEN ST_Dimension(t.g) = 1 THEN CASE WHEN x.kena THEN ST_Length(ST_Intersection(t.g, f.geom)) ELSE 0 END END AS panjang) u",
        {"pid": proses_id, "label": label, "kolom": kolom})
    _simpan_objek(conn, proses_id, vt, vb)
    peringatan = _peringatan(conn, bahaya, target, label)
    vw = _versi_wilayah(conn) if jenis == "bangunan" else None
    if jenis == "bangunan":
        peringatan.append("Pemeriksaan beda periode belum aktif: target bangunan tidak punya tahun.")
        if vw is None:
            peringatan.append("Belum ada wilayah dari batas terverifikasi; rincian per wilayah tidak dihitung.")
    _simpan_ringkasan(conn, proses_id, vw)
    h_target = hash_bangunan(conn) if jenis == "bangunan" else conn.execute("SELECT hash FROM analisis.versi_lapisan WHERE id = %s", (vt,)).fetchone()[0]
    conn.execute("UPDATE analisis.proses SET status = 'draf', hash_target = %s, peringatan = %s::jsonb, waktu_mulai = %s, waktu_selesai = clock_timestamp(), "
                 "durasi_detik = extract(epoch FROM clock_timestamp() - %s), versi_wilayah_id = %s, "
                 "luas_bahaya_m2 = (SELECT COALESCE(jsonb_object_agg(kelas, ST_Area(g)), '{}') FROM a_lebur) WHERE id = %s", (h_target, json.dumps(peringatan), mulai, mulai, vw, proses_id))
    return True


def _peringatan(conn, bahaya: dict, target: dict | None, label: str) -> list[str]:
    """Tidak memblokir. Memakai a_lebur (gabungan per kelas) dari hitung_proses."""
    hasil = []
    if not conn.execute("SELECT count(*) FROM a_lebur").fetchone()[0]:
        hasil.append("Lapisan bahaya berisi 0 fitur.")
    batas = _versi_batas(conn, False)
    kota = batas and conn.execute("SELECT sum(ST_Area(geom)) FROM analisis.fitur WHERE versi_id = %s", (batas,)).fetchone()[0]
    if not kota:
        hasil.append("Batas wilayah terverifikasi belum tersedia; pemeriksaan cakupan dilewati.")
    else:
        # potongan gabungan tidak saling tumpang, demikian pula poligon kelurahan: luas irisannya bisa dijumlahkan
        baris = conn.execute(
            "WITH h AS (SELECT kelas, ST_Subdivide(g, 256) g FROM a_lebur) "
            "SELECT h.kelas, 100 * sum(ST_Area(ST_Intersection(h.g, k.geom))) / %s FROM h JOIN analisis.fitur_potong k ON k.versi_id = %s AND ST_Intersects(h.g, k.geom) "
            "GROUP BY 1 ORDER BY 1", (kota, batas)).fetchall()
        if not any(p > 0 for _, p in baris):
            hasil.append("Cakupan bahaya tidak bersinggungan dengan kota.")
        for kelas, persen in baris:
            if persen > 50:
                nama = f"Kelas {json.loads(label).get(kelas, kelas)}" if bahaya["berkelas"] else "Poligon bahaya"
                hasil.append(f"{nama} menutup {persen:.1f}% luas kota (>50%).")
    a, b = bahaya["periode_mulai"], target and target["periode_mulai"]
    if a and b and abs(a.year - b.year) > BEDA_TAHUN_MAKS:
        hasil.append(f"Periode target ({b.year}) berbeda lebih dari {BEDA_TAHUN_MAKS} tahun dari periode bahaya ({a.year}).")
    return hasil


def tugas(conn, proses_id: int) -> None:
    """Penanganan antrean: kegagalan dicatat pada proses, tanpa sisa hasil setengah jadi."""
    try:
        with conn.transaction():
            hitung_proses(conn, proses_id)
    except Exception as err:  # noqa: BLE001
        if antrean.sementara(err):
            raise  # antrean mencoba lagi; setelah percobaan habis antrean menandai proses gagal
        antrean.log.warning("proses %s gagal: %s", proses_id, err)
        conn.execute("UPDATE analisis.proses SET status = 'gagal', peringatan = peringatan || %s::jsonb WHERE id = %s AND status = 'antre'",
                     (json.dumps([f"Gagal: {err}"[:2000]]), proses_id))


def _simpan_objek(conn, proses_id: int, versi_target_id: int | None, versi_bahaya_id: int) -> None:
    """Satu baris per objek di analisis.hasil_objek. Objek yang kena >1 fitur: gabungan irisannya (tanpa hitung ganda)."""
    q, par = sql_target(versi_target_id)
    conn.execute(
        "INSERT INTO analisis.hasil_objek (proses_id, id_target, zona_keyakinan, pusat_di_dalam, persen, luas_tumpang_m2, panjang_tumpang_m, kelas) "
        "SELECT proses_id, id_target, CASE WHEN bool_or(zona_keyakinan = 'inti') THEN 'inti' WHEN bool_or(zona_keyakinan = 'tepi') THEN 'tepi' ELSE 'sekitar' END, "
        "bool_or(COALESCE(pusat_di_dalam, di_dalam, false)), max(persen), max(luas_tumpang_m2), max(panjang_tumpang_m), "
        "COALESCE(array_agg(DISTINCT kelas_bahaya) FILTER (WHERE kelas_bahaya IS NOT NULL AND (luas_tumpang_m2 > 0 OR panjang_tumpang_m > 0 OR di_dalam)), '{}') "
        "FROM analisis.hasil WHERE proses_id = %s GROUP BY 1, 2", (proses_id,))
    conn.execute(
        "WITH k AS (SELECT id_target, array_agg(fitur_bahaya_id) AS fitur FROM analisis.hasil WHERE proses_id = %s AND zona_keyakinan <> 'sekitar' "
        "GROUP BY 1 HAVING count(*) > 1), "
        f"u AS (SELECT k.id_target, t.g AS t, i.g FROM k JOIN ({q}) t ON t.id = k.id_target CROSS JOIN LATERAL ("  # q dari kode
        "SELECT ST_Union(ST_Intersection(t.g, p.geom)) AS g FROM analisis.fitur_potong p WHERE p.versi_id = %s AND p.fitur_id = ANY(k.fitur) AND ST_Intersects(p.geom, t.g)) i) "
        "UPDATE analisis.hasil_objek o SET luas_tumpang_m2 = CASE WHEN ST_Dimension(u.t) = 2 THEN ST_Area(u.g) END, "
        "panjang_tumpang_m = CASE WHEN ST_Dimension(u.t) = 1 THEN ST_Length(u.g) END, "
        "persen = 100 * COALESCE(ST_Area(u.g) / NULLIF(ST_Area(u.t), 0), ST_Length(u.g) / NULLIF(ST_Length(u.t), 0)) "
        "FROM u WHERE o.proses_id = %s AND o.id_target = u.id_target", (proses_id, *par, versi_bahaya_id, proses_id))


def persen_per_target(conn, proses_id: int) -> dict[str, float]:
    """Persen tertutup per objek yang kena asli (dibaca dari hasil_objek)."""
    return dict(conn.execute("SELECT id_target, persen FROM analisis.hasil_objek WHERE proses_id = %s AND zona_keyakinan <> 'sekitar'", (proses_id,)).fetchall())


def _versi_wilayah(conn) -> int | None:
    baris = conn.execute("SELECT w.id FROM analisis.versi_wilayah w JOIN analisis.versi_lapisan v ON v.id = w.versi_kelurahan_id "
                         "JOIN analisis.lapisan l ON l.id = v.lapisan_id WHERE l.status_kategori = 'terverifikasi' AND w.status <> 'diarsipkan' ORDER BY w.id DESC LIMIT 1").fetchone()
    return baris[0] if baris else None


def _simpan_ringkasan(conn, proses_id: int, vw: int | None) -> None:
    """Dari hasil_objek + a_target: ambang x tingkat wilayah x zona. Tanpa versi wilayah hanya tingkat kota."""
    kelompok = "()" if vw is None else "GROUPING SETS ((), (w.kecamatan), (w.kecamatan, w.kelurahan), (w.kecamatan, w.kelurahan, w.rt))"
    kolom = "'kota', NULL, NULL, NULL" if vw is None else (
        "CASE GROUPING(w.kecamatan, w.kelurahan, w.rt) WHEN 7 THEN 'kota' WHEN 3 THEN 'kecamatan' WHEN 1 THEN 'kelurahan' ELSE 'rt' END, w.kecamatan, w.kelurahan, w.rt")
    conn.execute(
        "INSERT INTO analisis.ringkasan (proses_id, ambang, tingkat, kecamatan, kelurahan, rt, zona_keyakinan, objek, pusat_di_dalam, minimal_ambang, luas_tumpang_m2, luas_objek_m2) "
        f"SELECT %(pid)s, a.ambang, {kolom}, o.zona_keyakinan, count(*), count(*) FILTER (WHERE o.pusat_di_dalam), count(*) FILTER (WHERE m.lolos), "  # kolom dari kode
        "sum(o.luas_tumpang_m2) FILTER (WHERE m.lolos), sum(ST_Area(t.g)) FILTER (WHERE m.lolos) "
        "FROM analisis.hasil_objek o JOIN a_target t ON t.id = o.id_target "
        "LEFT JOIN analisis.wilayah_bangunan w ON w.versi_wilayah_id = %(vw)s::int AND w.id_bangunan = o.id_target "
        "CROSS JOIN unnest(%(ambang)s::int[]) a(ambang) "
        "CROSS JOIN LATERAL (SELECT o.zona_keyakinan <> 'sekitar' AND COALESCE(o.persen >= a.ambang - 1e-9, false) AS lolos) m "
        f"WHERE o.proses_id = %(pid)s GROUP BY a.ambang, o.zona_keyakinan, {kelompok}",
        {"pid": proses_id, "vw": vw, "ambang": list(AMBANG)})


def _angka(baris: list[tuple], titik: bool) -> dict:
    """Satukan baris per zona (zona, objek, pusat, minimal, luas_tumpang, luas_objek) menjadi tiga definisi + rentang."""
    zona = dict.fromkeys(("inti", "tepi", "sekitar"), 0)
    for r in baris:
        zona[r[0]] = r[1]
    return {"bersinggungan": zona["inti"] + zona["tepi"], "pusat_di_dalam": sum(r[2] for r in baris),
            "persen_minimal_ambang": None if titik else sum(r[3] for r in baris),  # titik tidak punya persen
            "rentang": [zona["inti"], sum(zona.values())], "zona": zona,
            "luas_tumpang_m2": sum(r[4] or 0 for r in baris), "luas_objek_terdampak_m2": sum(r[5] or 0 for r in baris)}


def ringkasan(conn, proses_id: int, *, ambang: int = 10) -> dict:
    """Dibaca dari analisis.ringkasan. Proses yang belum selesai atau belum punya ringkasan: status saja, TANPA angka."""
    p = conn.execute("SELECT p.status, p.luas_bahaya_m2, l.jenis_geometri FROM analisis.proses p LEFT JOIN analisis.versi_lapisan v ON v.id = p.versi_target_id "
                     "LEFT JOIN analisis.lapisan l ON l.id = v.lapisan_id WHERE p.id = %s", (proses_id,)).fetchone()
    if p is None:
        raise Ditolak(f"Proses {proses_id} tidak ada.")
    status, luas, geom_target = p
    if status not in SELESAI or luas is None:
        return {"status": status}
    if ambang not in AMBANG:
        raise Ditolak(f"Ambang ringkasan harus salah satu dari {AMBANG}.")
    kelompok: dict[tuple, list] = {("kota", None, None, None): []}
    for r in conn.execute("SELECT tingkat, kecamatan, kelurahan, rt, zona_keyakinan, objek, pusat_di_dalam, minimal_ambang, luas_tumpang_m2, luas_objek_m2 "
                          "FROM analisis.ringkasan WHERE proses_id = %s AND ambang = %s ORDER BY tingkat, kecamatan, kelurahan, rt", (proses_id, ambang)).fetchall():
        kelompok.setdefault(r[:4], []).append(r[4:])
    titik = geom_target == "titik"
    wilayah = {t: [] for t in ("kecamatan", "kelurahan", "rt")}
    for (tingkat, kec, kel, rt), baris in kelompok.items():
        if tingkat != "kota":
            wilayah[tingkat].append({"kecamatan": kec, "kelurahan": kel, "rt": rt, **_angka(baris, titik)})
    return {"status": status, "ambang": ambang, **_angka(kelompok[("kota", None, None, None)], titik), "luas_bahaya_m2": sum(luas.values()),
            "luas_bahaya_per_kelas_m2": {k: v for k, v in luas.items() if k}, "wilayah": wilayah}
