"""Gabungan proses TERVERIFIKASI ber-target bangunan: deret kejadian banjir dan profil multi-bahaya. Profil, bukan skor. Tanpa commit."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date

from .hitung import Ditolak

JUDUL = {"deret_kejadian": "Deret kejadian banjir", "multi_bahaya": "Profil multi-bahaya"}


def periksa(conn, jenis: str, proses_ids: list[int], ambang: float) -> list[tuple]:
    """Validasi tanpa menulis; baris proses terurut menurut periode."""
    if jenis not in JUDUL or not 0 <= ambang <= 100:
        raise Ditolak("Jenis gabungan atau ambang tidak sah.")
    p = conn.execute(
        "SELECT p.id, p.status, p.jenis_target, l.judul, l.subkategori, l.sifat, l.periode_label, l.periode_parsial, p.hash_target, l.periode_mulai, l.periode_selesai FROM analisis.proses p "
        "JOIN analisis.versi_lapisan v ON v.id = p.versi_bahaya_id JOIN analisis.lapisan l ON l.id = v.lapisan_id "
        "WHERE p.id = ANY(%s) ORDER BY l.periode_mulai NULLS LAST, l.subkategori, p.id", (proses_ids,)).fetchall()
    if len(set(proses_ids)) < 2 or len(p) != len(set(proses_ids)):
        raise Ditolak("Gabungan memerlukan minimal dua proses yang ada.")
    if any(x[1] != "terverifikasi" or x[2] != "bangunan" for x in p):
        raise Ditolak("Hanya proses terverifikasi dengan target bangunan yang dapat digabung.")
    if len({x[8] for x in p}) > 1:
        raise Ditolak("Proses dihitung dari data bangunan yang berbeda (hash_target tidak sama); hitung ulang dulu.")
    if jenis == "deret_kejadian":
        if any((x[4], x[5]) != ("banjir", "kejadian") for x in p):
            raise Ditolak("Deret kejadian hanya menerima lapisan banjir bersifat kejadian, satu proses per periode.")
        if tanpa := [x[3] for x in p if not (x[6] and x[9])]:
            raise Ditolak(f"Periode belum diisi (label dan tanggal mulai) pada lapisan: {', '.join(tanpa)}.")
        # tanpa tanggal selesai (mis. "awal 2026"): dianggap sampai akhir tahun mulainya
        for a, b in zip(p, p[1:]):
            if b[9] <= (a[10] or date(a[9].year, 12, 31)):
                raise Ditolak(f"Periode tumpang tindih: '{a[6]}' dan '{b[6]}'; deret memerlukan satu proses per periode.")
    elif len({x[4] for x in p}) != len(p):
        raise Ditolak("Profil multi-bahaya menerima satu proses per jenis bahaya.")
    return p


def buat(conn, jenis: str, proses_ids: list[int], ambang: float) -> int:
    """Bangunan terhitung pada suatu proses bila bersinggungan dan persen tapak tertutup >= ambang."""
    p = periksa(conn, jenis, proses_ids, ambang)

    profil: dict[str, list[dict]] = {}
    for pid, _, _, judul, sub, _, periode, parsial, *_ in p:  # urutan = urutan periode
        for bid, persen, zona, kelas in conn.execute("SELECT id_target, persen, zona_keyakinan, kelas FROM analisis.hasil_objek "
                                                     "WHERE proses_id = %s AND zona_keyakinan <> 'sekitar' AND persen >= %s", (pid, ambang - 1e-9)).fetchall():
            profil.setdefault(bid, []).append({"proses_id": pid, "bahaya": sub, "lapisan": judul, "periode": periode, "parsial": parsial,
                                               "persen": round(persen, 2), "zona": zona, "kelas": kelas})
    gid = conn.execute("INSERT INTO analisis.gabungan (jenis, judul, proses_ids, ambang) VALUES (%s, %s, %s, %s) RETURNING id",
                       (jenis, JUDUL[jenis], [x[0] for x in p], ambang)).fetchone()[0]
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO analisis.profil_bangunan (gabungan_id, id_bangunan, jumlah, rincian) VALUES (%s, %s, %s, %s::jsonb)",
                        [(gid, bid, len(r), json.dumps(r, ensure_ascii=False)) for bid, r in profil.items()])
    return gid


def matriks(conn, gabungan_id: int) -> dict[tuple, int]:
    """Jumlah bangunan per kombinasi bahaya (multi-bahaya) atau periode (deret)."""
    kunci = "COALESCE(CASE WHEN g.jenis = 'deret_kejadian' THEN e->>'periode' ELSE e->>'bahaya' END, '')"
    baris = conn.execute(f"SELECT k, count(*) FROM (SELECT p.id_bangunan, array_agg({kunci} ORDER BY {kunci}) k FROM analisis.profil_bangunan p "
                         "JOIN analisis.gabungan g ON g.id = p.gabungan_id, jsonb_array_elements(p.rincian) e WHERE g.id = %s GROUP BY 1) s GROUP BY 1",
                         (gabungan_id,)).fetchall()
    return {tuple(k): n for k, n in baris}


def rentang(conn, jenis: str, ambang: float, kunci: dict[int, str]) -> dict:
    """Jumlah bangunan pada tiga skenario ketidakpastian posisi: hanya inti, utama (poligon asli), inti+tepi+sekitar.
    kunci = {proses_id: periode atau bahaya}. Tiap angka: nilai utama beserta bawah/atas lintas skenario."""
    skenario: list[dict[str, set]] = [{}, {}, {}]  # inti, utama, lebar: {id_bangunan: {kunci}}
    for pid, bid, zona, lolos in conn.execute("SELECT proses_id, id_target, zona_keyakinan, COALESCE(persen >= %s::float8 - 1e-9, false) "
                                              "FROM analisis.hasil_objek WHERE proses_id = ANY(%s)", (ambang, list(kunci))).fetchall():
        sekitar = zona == "sekitar"
        for s, masuk in zip(skenario, (zona == "inti" and lolos, not sekitar and lolos, sekitar or lolos)):
            if masuk:
                s.setdefault(bid, set()).add(kunci[pid])

    def angka(hitungan: list[int]) -> dict:
        return {"nilai": hitungan[1], "bawah": min(hitungan), "atas": max(hitungan)}

    batas = [m for m in ((1, 2, 4) if jenis == "deret_kejadian" else (1, 2, 3)) if m <= len(kunci)]
    kombinasi = sorted({tuple(sorted(k)) for s in skenario[1:] for k in s.values()})
    per = [Counter(tuple(sorted(k)) for k in s.values()) for s in skenario]
    return {"minimal": [{"minimal": m, **angka([sum(len(k) >= m for k in s.values()) for s in skenario])} for m in batas],
            "kombinasi": [{"kombinasi": list(k), **angka([p[k] for p in per])} for k in kombinasi]}
