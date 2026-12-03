"""
API analisis (/api/analisis/*). Publik hanya melihat data TERVERIFIKASI; yang lain 404. Dengan token admin
(header "Authorization: Bearer <SPECTRA_ADMIN_TOKEN>") semua status terlihat dan endpoint tulis terbuka.
Pekerjaan berat hanya diantrekan. Token tidak pernah dicatat atau dikembalikan.

Tanpa cache server: angka dibaca dari tabel yang sudah jadi, sehingga hasil yang ditarik langsung hilang dari publik.
"""

from __future__ import annotations

import csv
import hmac
import io
import json
import os
import re
import threading
from contextlib import contextmanager
from datetime import date
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from ..statistik import DP  # noqa: F401 — menambahkan data-pipeline/db ke sys.path
from . import admin, ambil, antrean, gabungan, hitung

HALAMAN = 500
POOL_MAKS, BATAS_QUERY, TUNGGU_POOL_S = 8, "10s", 5
_pool = None
_gembok_pool = threading.Lock()


def _kolam():
    """Pool untuk permintaan publik: koneksi ke database terbatas dan tiap query dibatasi waktunya."""
    global _pool
    with _gembok_pool:
        if _pool is None:
            from koneksi import parameter
            from psycopg_pool import ConnectionPool

            _pool = ConnectionPool(kwargs={**parameter(), "options": f"-c statement_timeout={BATAS_QUERY}"}, min_size=0, max_size=POOL_MAKS,
                                   timeout=TUNGGU_POOL_S, check=ConnectionPool.check_connection, open=True)
        return _pool


def tutup_pool() -> None:
    global _pool
    with _gembok_pool:
        if _pool is not None:
            _pool.close()
            _pool = None


@contextmanager
def buka(admin_: bool = True):
    """Satu transaksi per permintaan (diganti di tes). Publik memakai pool; admin koneksi sendiri tanpa batas waktu."""
    from koneksi import buka_koneksi

    with (buka_koneksi() if admin_ else _kolam().connection()) as conn:
        yield conn


def _baris(cur) -> list[dict]:
    nama = [k.name for k in cur.description]
    return [dict(zip(nama, r)) for r in cur.fetchall()]


TOKEN_MIN = 32


def periksa_token() -> None:
    """Dipanggil saat start. Kosong = endpoint admin tertutup; terisi tetapi pendek = backend menolak start."""
    token = os.environ.get("SPECTRA_ADMIN_TOKEN", "")
    if token and len(token) < TOKEN_MIN:
        raise RuntimeError(f"SPECTRA_ADMIN_TOKEN minimal {TOKEN_MIN} karakter. Buat: python3 -c 'import secrets; print(secrets.token_urlsafe(32))' "
                           "lalu isi di backend/.env, atau kosongkan untuk mematikan endpoint admin.")


# --- otorisasi -----------------------------------------------------------------------
_bearer = HTTPBearer(auto_error=False)


def peran(kred: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> bool:
    """True = admin, False = publik tanpa kredensial. Token salah tidak diam-diam menjadi publik."""
    if kred is None:
        return False
    token = os.environ.get("SPECTRA_ADMIN_TOKEN", "")
    if not token:
        raise HTTPException(503, "Token admin belum dikonfigurasi di server.")
    if not hmac.compare_digest(kred.credentials.encode(), token.encode()):
        raise HTTPException(403, "Token admin salah.")
    return True


def wajib_admin(ya: Annotated[bool, Depends(peran)]) -> None:
    if not ya:
        raise HTTPException(401, "Perlu token admin.", headers={"WWW-Authenticate": "Bearer"})


Peran = Annotated[bool, Depends(peran)]
Id = Annotated[int, Path(ge=1, le=2**31 - 1)]
Ambang = Annotated[float, Query(ge=0, le=100)]

publik = APIRouter(prefix="/api/analisis", tags=["analisis"])
tulis = APIRouter(prefix="/api/analisis", tags=["analisis (admin)"], dependencies=[Depends(wajib_admin)])


# --- keterlihatan --------------------------------------------------------------------
_PROSES = """
SELECT p.id, p.status, p.jenis_target, p.versi_bahaya_id, p.versi_target_id, p.versi_wilayah_id, p.toleransi_m::float8 AS toleransi_m, p.versi_metode,
       p.peringatan, p.waktu_selesai, p.waktu_verifikasi, p.menggantikan_proses_id, p.hash_target, p.ditarik_manual,
       lb.id AS lapisan_id, lb.judul AS lapisan, lb.subkategori, lb.sifat, lb.skala, lb.periode_label, lb.periode_parsial,
       lb.catatan_publik, lt.catatan_publik AS catatan_publik_target, lt.id AS lapisan_target_id,
       vb.hash AS versi_hash, vb.waktu_ambil, lt.judul AS target,
       (SELECT max(n.waktu_ambil) FROM analisis.versi_lapisan n WHERE n.lapisan_id = lb.id AND n.status = 'aktif' AND n.id > vb.id) AS sumber_diperbarui
FROM analisis.proses p
JOIN analisis.versi_lapisan vb ON vb.id = p.versi_bahaya_id JOIN analisis.lapisan lb ON lb.id = vb.lapisan_id
LEFT JOIN analisis.versi_lapisan vt ON vt.id = p.versi_target_id LEFT JOIN analisis.lapisan lt ON lt.id = vt.lapisan_id
"""
_TAMPAK = "p.status = 'terverifikasi' AND lb.status_kategori = 'terverifikasi' AND (p.versi_target_id IS NULL OR lt.status_kategori = 'terverifikasi')"


def _judul(p: dict) -> str:
    return f"Analisis: {p['lapisan']} × {p['target'] or 'Bangunan 3D'}"


def _ditarik(conn, *, pid: int | None = None) -> list[dict]:
    """Hasil yang pernah terverifikasi tetapi tidak lagi boleh tampil: hanya judul dan status, TANPA angka.
    Tanpa pid (daftar): hanya bila belum ada pengganti yang tampak untuk lapisan dan target yang sama."""
    baris = _baris(conn.execute(f"{_PROSES} WHERE p.waktu_verifikasi IS NOT NULL AND NOT ({_TAMPAK}) AND (%(p)s::int IS NULL OR p.id = %(p)s) ORDER BY p.id DESC", {"p": pid}))
    kunci = lambda x: (x["lapisan_id"], x["lapisan_target_id"])  # noqa: E731
    ada = {kunci(x): x["id"] for x in _baris(conn.execute(f"{_PROSES} WHERE {_TAMPAK} ORDER BY p.id"))}
    if pid is None:
        baris = list({kunci(x): x for x in reversed(baris) if kunci(x) not in ada}.values())
    return [{"id": x["id"], "status": DIPERBARUI, "judul": _judul(x), **({"pengganti": ada[kunci(x)]} if kunci(x) in ada else {})} for x in baris]


def _label(p: dict) -> dict:
    objek = "Bangunan" if p["jenis_target"] == "bangunan" else p["target"]
    if p["sifat"] == "kejadian":
        label = f"{objek} di area genangan tercatat (periode {p['periode_label']})"
    elif p["subkategori"] == "karhutla":  # kebakaran hutan dan lahan, bukan kebakaran bangunan
        label = f"{objek} di area rawan kebakaran hutan dan lahan"
    else:
        label = f"{objek} di zona {p['lapisan']}"
    skala = f"{p['skala']:,}".replace(",", ".") if p["skala"] else "tidak diketahui"
    return {"judul": _judul(p), "label": label,
            "catatan": f"Berdasarkan poligon geoportal skala 1:{skala}; per bangunan bersifat indikatif, bukan hasil survei lapangan."}


_INTERNAL = ("ditarik_manual", "peringatan", "hash_target", "versi_bahaya_id", "versi_target_id", "versi_wilayah_id", "menggantikan_proses_id")


def _keluar(p: dict, admin_: bool) -> dict:
    return p if admin_ else {k: v for k, v in p.items() if k not in _INTERNAL}


def _proses(conn, pid: int, admin_: bool, *, selesai: bool = False) -> dict:
    baris = _baris(conn.execute(f"{_PROSES} WHERE p.id = %s" + ("" if admin_ else f" AND {_TAMPAK}"), (pid,)))
    if not baris:
        raise HTTPException(404, "Proses tidak ditemukan.")
    p = baris[0]
    if selesai and not conn.execute("SELECT 1 FROM analisis.proses WHERE id = %s AND status = ANY(%s) AND luas_bahaya_m2 IS NOT NULL",
                                    (pid, list(hitung.SELESAI))).fetchone():
        raise HTTPException(422, f"Proses belum punya hasil (status: {p['status']}).")
    return {**p, **_label(p)}


# publik: gabungan terverifikasi yang semua prosesnya tampak; selain itu hanya status "sedang diperbarui", tanpa angka
_UTUH = ("NOT EXISTS (SELECT 1 FROM analisis.proses p JOIN analisis.versi_lapisan v ON v.id = p.versi_bahaya_id JOIN analisis.lapisan l ON l.id = v.lapisan_id "
         "WHERE p.id = ANY(g.proses_ids) AND (p.status <> 'terverifikasi' OR l.status_kategori <> 'terverifikasi'))")
DIPERBARUI = "sedang diperbarui"
_GABUNGAN = ("SELECT g.id, g.jenis, g.judul, g.proses_ids, g.ambang::float8 AS ambang, g.status, g.waktu_dibuat, g.waktu_verifikasi, "
             "(SELECT array_agg(DISTINCT v.lapisan_id ORDER BY v.lapisan_id) FROM analisis.proses p JOIN analisis.versi_lapisan v ON v.id = p.versi_bahaya_id "
             f"WHERE p.id = ANY(g.proses_ids)) AS lapisan_ids, {_UTUH} AS utuh FROM analisis.gabungan g ")


def _daftar(conn, admin_: bool, gid: int | None = None) -> list[dict]:
    """Publik: gabungan yang tampak; yang pernah terverifikasi tetapi ditarik hanya {id, status, jenis[, pengganti]}, tanpa angka."""
    semua = _baris(conn.execute(_GABUNGAN + ("" if admin_ else "WHERE g.waktu_verifikasi IS NOT NULL ") + "ORDER BY g.id DESC"))
    kunci = lambda x: (x["jenis"], x["ambang"], tuple(x["lapisan_ids"] or ()))  # noqa: E731
    tampak = {kunci(x): x["id"] for x in reversed(semua) if x["status"] == "terverifikasi" and x["utuh"]}
    hasil, sudah = [], set()
    for x in semua:
        if gid is not None and x["id"] != gid:
            continue
        k = kunci(x)
        if admin_ or (x["status"] == "terverifikasi" and x["utuh"]):
            hasil.append({n: v for n, v in x.items() if n not in ("lapisan_ids", *(() if admin_ else ("utuh",)))})
        elif gid is not None or (k not in tampak and k not in sudah):
            sudah.add(k)
            hasil.append({"id": x["id"], "status": DIPERBARUI, "jenis": x["jenis"], **({"pengganti": tampak[k]} if k in tampak else {})})
    return hasil


def _gabungan(conn, gid: int, admin_: bool) -> dict:
    baris = _daftar(conn, admin_, gid)
    if not baris:
        raise HTTPException(404, "Gabungan tidak ditemukan.")
    return baris[0]


def _wilayah_tampak(conn, vw: int | None, admin_: bool) -> tuple[bool, bool]:
    """(kelurahan/kecamatan boleh tampil, RT boleh tampil): publik hanya bila lapisan batasnya MASIH terverifikasi."""
    if admin_:
        return True, True
    baris = conn.execute("SELECT lk.status_kategori = 'terverifikasi', COALESCE(lr.status_kategori = 'terverifikasi', false) FROM analisis.versi_wilayah w "
                         "JOIN analisis.versi_lapisan k ON k.id = w.versi_kelurahan_id JOIN analisis.lapisan lk ON lk.id = k.lapisan_id "
                         "LEFT JOIN analisis.versi_lapisan r ON r.id = w.versi_rt_id LEFT JOIN analisis.lapisan lr ON lr.id = r.lapisan_id WHERE w.id = %s",
                         (vw,)).fetchone()
    kel, rt = baris or (False, False)
    return kel, kel and rt


# --- baca ----------------------------------------------------------------------------
@publik.get("/lapisan")
def daftar_lapisan(admin_: Peran, kategori: Annotated[str | None, Query(max_length=30)] = None, sifat: Annotated[str | None, Query(max_length=30)] = None):
    with buka(admin_) as c:
        lapisan = _baris(c.execute(
            "SELECT l.id, l.judul, l.abstrak, l.type_name, l.kategori, l.subkategori, l.sifat, l.berkelas, l.jenis_geometri, l.skala, l.periode_label, "
            "l.periode_mulai, l.periode_selesai, l.periode_parsial, l.status_kategori, l.status_wfs, l.pemetaan_kelas->'kode' AS kelas, "
            "l.pemetaan_atribut, l.catatan_publik, v.id AS versi_id, v.hash AS versi_hash, v.waktu_ambil, v.jumlah_fitur, "
            "(SELECT max(h.id) FROM analisis.versi_lapisan h WHERE h.lapisan_id = l.id AND h.status = 'ditahan') AS versi_ditahan_id, "
            "(SELECT max(u.id) FROM analisis.upaya_gagal u WHERE u.lapisan_id = l.id) AS gagal_id "
            "FROM analisis.lapisan l LEFT JOIN LATERAL (SELECT * FROM analisis.versi_lapisan v WHERE v.lapisan_id = l.id AND v.status = 'aktif' "
            "ORDER BY v.id DESC LIMIT 1) v ON true "
            "WHERE (%(k)s::text IS NULL OR l.kategori = %(k)s) AND (%(s)s::text IS NULL OR l.sifat = %(s)s) "
            "AND (%(a)s OR l.status_kategori = 'terverifikasi') ORDER BY l.kategori, l.periode_mulai, l.judul", {"k": kategori, "s": sifat, "a": admin_}))
    if not admin_:
        for x in lapisan:
            del x["pemetaan_atribut"], x["versi_ditahan_id"], x["versi_id"], x["gagal_id"]
    return {"lapisan": lapisan}


@publik.get("/proses")
def daftar_proses(admin_: Peran, status: Literal["antre", "berjalan", "draf", "terverifikasi", "diarsipkan", "gagal"] | None = None):
    with buka(admin_) as c:
        q = f"{_PROSES} WHERE (%(s)s::text IS NULL OR p.status = %(s)s)" + ("" if admin_ else f" AND {_TAMPAK}") + " ORDER BY p.id DESC"
        isi = [_keluar({**p, **_label(p)}, admin_) for p in _baris(c.execute(q, {"s": status}))]
        if not admin_ and status in (None, "terverifikasi"):
            isi += _ditarik(c)
        return {"proses": isi}


@publik.get("/proses/{pid}/ringkasan")
def ringkasan(pid: Id, admin_: Peran, ambang: Literal["1", "10", "25", "50"] = "10"):
    with buka(admin_) as c:
        if not admin_ and (lama := _ditarik(c, pid=pid)):
            return lama[0]
        p = _proses(c, pid, admin_)
        angka = hitung.ringkasan(c, pid, ambang=int(ambang))
        kel_ok, rt_ok = _wilayah_tampak(c, p["versi_wilayah_id"], admin_)
    if "wilayah" in angka:
        for tingkat, boleh in (("kecamatan", kel_ok), ("kelurahan", kel_ok), ("rt", rt_ok)):
            if not boleh:
                angka["wilayah"][tingkat] = []
    if "bersinggungan" not in angka:  # antre/gagal: status saja, tanpa angka
        return {"id": pid, "status": p["status"], "judul": p["judul"], "catatan_publik": p["catatan_publik"], **({"peringatan": p["peringatan"]} if admin_ else {})}
    return {**_keluar(p, admin_), **angka}


def _objek_sql(*, kelurahan: bool = False) -> str:
    return ("SELECT o.id_target AS id, o.zona_keyakinan AS zona, o.persen, o.luas_tumpang_m2, o.panjang_tumpang_m, o.pusat_di_dalam, o.kelas, "
            "CASE WHEN %(kel_ok)s THEN w.kelurahan END AS kelurahan, CASE WHEN %(kel_ok)s THEN w.kecamatan END AS kecamatan, CASE WHEN %(rt_ok)s THEN w.rt END AS rt, "
            "CASE WHEN o.zona_keyakinan <> 'sekitar' THEN o.persen >= %(ambang)s::float8 - 1e-9 END AS di_atas_ambang "  # penanda, bukan penyaring
            "FROM analisis.hasil_objek o LEFT JOIN analisis.wilayah_bangunan w ON w.versi_wilayah_id = %(vw)s::int AND w.id_bangunan = o.id_target "
            "WHERE o.proses_id = %(pid)s "
            + ("AND %(kel_ok)s AND w.kelurahan = %(kel)s " if kelurahan else "") + "ORDER BY o.id_target")


def _par_objek(conn, p: dict, ambang: float, admin_: bool) -> dict:
    kel_ok, rt_ok = _wilayah_tampak(conn, p["versi_wilayah_id"], admin_)
    return {"vw": p["versi_wilayah_id"], "pid": p["id"], "ambang": ambang, "kel_ok": kel_ok, "rt_ok": rt_ok}


def _semua_objek(conn, p: dict, ambang: float, admin_: bool) -> list[tuple]:
    return conn.execute(_objek_sql(), _par_objek(conn, p, ambang, admin_)).fetchall()


@publik.get("/proses/{pid}/objek")
def objek(pid: Id, admin_: Peran, ambang: Ambang = 10, kelurahan: Annotated[str | None, Query(max_length=100)] = None,
          halaman: Annotated[int, Query(ge=1, le=100_000)] = 1):
    with buka(admin_) as c:
        p = _proses(c, pid, admin_, selesai=True)
        q = _objek_sql(kelurahan=kelurahan is not None)
        par = {**_par_objek(c, p, ambang, admin_), "kel": kelurahan, "n": HALAMAN, "o": (halaman - 1) * HALAMAN}
        total = c.execute(f"SELECT count(*) FROM ({q}) s", par).fetchone()[0]
        isi = _baris(c.execute(q + " LIMIT %(n)s OFFSET %(o)s", par))
        if p["jenis_target"] == "lapisan":
            _lengkapi_fasilitas(c, isi)
            tepi = _di_tepi(c, p)
            for o in isi:
                o["di_tepi"] = o["id"] in tepi
    return {"proses_id": pid, "status": p["status"], "ambang": ambang, "halaman": halaman, "per_halaman": HALAMAN, "total": total, "objek": isi}


@publik.get("/proses/{pid}/warna")
def warna(pid: Id, admin_: Peran, ambang: Ambang = 10):
    """{id: [zona, persen, [kelas]]} — SEMUA objek; ambang tidak menyaring (klien mewarnai yang di bawah ambang tersendiri)."""
    with buka(admin_) as c:
        p = _proses(c, pid, admin_, selesai=True)
        baris = _semua_objek(c, p, ambang, admin_)
    return {"proses_id": pid, "status": p["status"], "ambang": ambang, "objek": {r[0]: [r[1], r[2], r[6]] for r in baris}}


def _di_tepi(conn, p: dict) -> set[str]:
    """Titik yang statusnya tidak pasti: dalam toleransi dari tepi, dan tidak jauh di dalam kelas mana pun.
    jarak_ke_tepi_m dihitung terhadap geometri lebur per kelas (negatif = di dalam), jadi tepi bersama antar-poligon sekelas bukan tepi."""
    return {r[0] for r in conn.execute("SELECT id_target FROM analisis.hasil WHERE proses_id = %(pid)s AND jarak_ke_tepi_m IS NOT NULL "
                                       "GROUP BY 1 HAVING min(abs(jarak_ke_tepi_m)) <= %(tol)s AND min(jarak_ke_tepi_m) >= -%(tol)s::float8",
                                       {"pid": p["id"], "tol": p["toleransi_m"]}).fetchall()}


def _lengkapi_fasilitas(conn, isi: list[dict]) -> None:
    """Target lapisan: nama fitur, kaitan ke bangunan (bila fasilitas titik), dan posisi untuk diterbangi."""
    info = {str(r["fid"]): r for r in _baris(conn.execute(
        "SELECT f.id AS fid, f.nama, k.status AS kaitan, k.id_bangunan, ST_X(t.g) AS lon, ST_Y(t.g) AS lat FROM analisis.fitur f "
        "LEFT JOIN analisis.kaitan_fasilitas k ON k.fitur_id = f.id AND k.versi_id = f.versi_id LEFT JOIN core.bangunan b ON b.id = k.id_bangunan "
        "CROSS JOIN LATERAL (SELECT ST_Transform(COALESCE(b.pusat_footprint, ST_PointOnSurface(f.geom)), 4326) AS g) t WHERE f.id = ANY(%s)",
        ([int(o["id"]) for o in isi],)))}
    for o in isi:
        o.update({k: v for k, v in info[o["id"]].items() if k != "fid"})


_RUMUS = re.compile(r"(^ *|; *)(?=[=+\-@\t\r])")


def _aman(v):
    """Cegah injeksi rumus spreadsheet dari teks sumber."""
    if isinstance(v, list):
        v = ";".join(map(str, v))
    # tiap potongan setelah ';' juga diperiksa: Excel berlocale Indonesia memisah di ';'
    return _RUMUS.sub(r"\1'", v) if isinstance(v, str) else v


def _csv(nama: str, kolom: list[str], baris: list[tuple]) -> StreamingResponse:
    def alir():
        buf = io.StringIO()
        tulis_ = csv.writer(buf)
        tulis_.writerow(kolom)
        for i, r in enumerate(baris, 1):
            tulis_.writerow([_aman(v) for v in r])
            if i % 1000 == 0:
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate()
        yield buf.getvalue()

    # shortcut: baris dibaca penuh sebelum dialirkan (maks. ~52 ribu); pakai kursor server bila data membesar
    return StreamingResponse(alir(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{nama}.csv"'})


@publik.get("/proses/{pid}/csv")
def csv_proses(pid: Id, admin_: Peran, ambang: Ambang = 10):
    with buka(admin_) as c:
        p = _proses(c, pid, admin_, selesai=True)
        isi = _semua_objek(c, p, ambang, admin_)
        tepi = _di_tepi(c, p)
    kolom = ["id", "zona", "persen", "luas_tumpang_m2", "panjang_tumpang_m", "pusat_di_dalam", "kelas", "kelurahan", "kecamatan", "rt", "di_atas_ambang", "di_tepi",
             "proses_id", "status", "lapisan", "versi_hash", "waktu_ambil", "ambang", "sumber", "periode", "periode_parsial", "skala", "waktu_hitung", "catatan", "catatan_publik", "catatan_publik_target"]
    asal = (pid, p["status"], p["lapisan"], p["versi_hash"], p["waktu_ambil"].isoformat(), ambang, f"{p['lapisan']}, geoportal Kota Bontang", p["periode_label"],
            p["periode_parsial"], p["skala"], p["waktu_selesai"].isoformat(), p["catatan"], p["catatan_publik"], p["catatan_publik_target"])
    ya_tidak = {True: "ya", False: "tidak", None: ""}  # kolom terakhir dari _objek_sql = di_atas_ambang
    return _csv(f"analisis-proses-{pid}", kolom, [(*r[:-1], ya_tidak[r[-1]], r[0] in tepi, *asal) for r in isi])


@publik.get("/gabungan")
def daftar_gabungan(admin_: Peran):
    with buka(admin_) as c:
        return {"gabungan": _daftar(c, admin_)}


@publik.get("/gabungan/{gid}/ringkasan")
def ringkasan_gabungan(gid: Id, admin_: Peran):
    with buka(admin_) as c:
        g = _gabungan(c, gid, admin_)
        if g["status"] == DIPERBARUI:
            return g
        sumber = _sumber_gabungan(c, g)
        kunci = {x["id"]: (x["periode_label"] if g["jenis"] == "deret_kejadian" else x["subkategori"]) or "" for x in sumber}
        rentang = gabungan.rentang(c, g["jenis"], g["ambang"], kunci)
    return {**g, "jumlah_proses": len(sumber), "rentang": rentang, "sumber": [{k: x[k] for k in _SUMBER} for x in sumber],
            "catatan": "Profil, bukan skor risiko; per bangunan bersifat indikatif."}


_SUMBER = ("id", "lapisan", "subkategori", "sifat", "periode_label", "periode_parsial", "skala", "toleransi_m", "versi_metode",
           "versi_hash", "waktu_ambil", "waktu_selesai", "catatan_publik", "sumber_diperbarui")


def _sumber_gabungan(conn, g: dict) -> list[dict]:
    urut = {x["id"]: x for x in _baris(conn.execute(f"{_PROSES} WHERE p.id = ANY(%s)", (g["proses_ids"],)))}
    return [urut[i] for i in g["proses_ids"]]


def _profil(conn, gid: int) -> list[tuple]:
    return conn.execute("SELECT id_bangunan, jumlah, rincian FROM analisis.profil_bangunan WHERE gabungan_id = %s ORDER BY id_bangunan", (gid,)).fetchall()


def _di_bawah_ambang(conn, g: dict) -> list[str]:
    """Bersinggungan dengan salah satu bahaya tetapi tidak satu pun mencapai ambang gabungan."""
    return [r[0] for r in conn.execute("SELECT id_target FROM analisis.hasil_objek WHERE proses_id = ANY(%s) AND zona_keyakinan <> 'sekitar' "
                                       "EXCEPT SELECT id_bangunan FROM analisis.profil_bangunan WHERE gabungan_id = %s ORDER BY 1", (g["proses_ids"], g["id"])).fetchall()]


@publik.get("/gabungan/{gid}/warna")
def warna_gabungan(gid: Id, admin_: Peran):
    """{id: jumlah periode/bahaya yang mencapai ambang} + yang bersinggungan tetapi di bawah ambang."""
    with buka(admin_) as c:
        g = _gabungan(c, gid, admin_)
        if g["status"] == DIPERBARUI:
            return g
        return {"gabungan_id": gid, "status": g["status"], "ambang": g["ambang"], "objek": {r[0]: r[1] for r in _profil(c, gid)},
                "di_bawah_ambang": _di_bawah_ambang(c, g)}


@publik.get("/gabungan/{gid}/csv")
def csv_gabungan(gid: Id, admin_: Peran):
    with buka(admin_) as c:
        g = _gabungan(c, gid, admin_)
        if g["status"] == DIPERBARUI:
            return g
        isi = _profil(c, gid) + [(b, 0, []) for b in _di_bawah_ambang(c, g)]
        s = _sumber_gabungan(c, g)
    kolom = ["id", "jumlah", "bahaya", "periode", "gabungan_id", "jenis", "status", "ambang", "proses_ids", "sumber", "periode_pendataan", "periode_parsial",
             "skala", "waktu_ambil", "waktu_hitung", "catatan", "catatan_publik"]
    asal = (gid, g["jenis"], g["status"], g["ambang"], g["proses_ids"], [f"{x['lapisan']}, geoportal Kota Bontang" for x in s],
            [x["periode_label"] or "" for x in s], [x["periode_parsial"] for x in s], [x["skala"] for x in s], [x["waktu_ambil"].isoformat() for x in s],
            [x["waktu_selesai"].isoformat() for x in s], "Per bangunan bersifat indikatif, bukan hasil survei lapangan. Profil, bukan skor risiko.",
            list(dict.fromkeys(x["catatan_publik"] for x in s if x["catatan_publik"])))
    return _csv(f"analisis-gabungan-{gid}", kolom, [(b, n, [e["bahaya"] for e in r], [e["periode"] or "" for e in r], *asal) for b, n, r in isi])


@publik.get("/bangunan/{id_bangunan}")
def profil_bangunan(id_bangunan: Annotated[str, Path(pattern=r"^BTG-BLD-\d{6}$")], admin_: Peran, ambang: Ambang = 0):
    with buka(admin_) as c:
        if not c.execute("SELECT 1 FROM core.registri_id WHERE id = %s", (id_bangunan,)).fetchone():
            raise HTTPException(404, "ID bangunan tidak dikenal.")
        dalam = f"{_PROSES} WHERE p.jenis_target = 'bangunan' AND p.luas_bahaya_m2 IS NOT NULL" + (" AND p.status <> 'diarsipkan'" if admin_ else f" AND {_TAMPAK}")
        q = (f"SELECT x.*, o.zona_keyakinan AS zona, o.persen, o.kelas FROM ({dalam}) x JOIN analisis.hasil_objek o ON o.proses_id = x.id AND o.id_target = %s "
             "WHERE o.zona_keyakinan = 'sekitar' OR o.persen >= %s::float8 - 1e-9 ORDER BY x.id")
        bahaya = [{**{k: p[k] for k in ("zona", "persen", "kelas", "status", *_SUMBER[1:])}, "proses_id": p["id"], **_label(p)}
                  for p in _baris(c.execute(q, (id_bangunan, ambang)))]
        jumlah = c.execute(f"SELECT count(*) FROM ({dalam}) x").fetchone()[0]
        tertarik = [] if admin_ else [x["judul"] for x in _ditarik(c) if x["judul"].endswith("× Bangunan 3D")]
        fasilitas = _baris(c.execute(
            "SELECT f.nama, l.judul AS lapisan, k.status AS kaitan FROM analisis.kaitan_fasilitas k JOIN analisis.fitur f ON f.id = k.fitur_id "
            "JOIN analisis.versi_lapisan v ON v.id = k.versi_id JOIN analisis.lapisan l ON l.id = v.lapisan_id "
            "WHERE k.id_bangunan = %s AND (%s OR l.status_kategori = 'terverifikasi') "
            "AND v.id = (SELECT max(n.id) FROM analisis.versi_lapisan n WHERE n.lapisan_id = l.id AND n.status = 'aktif') ORDER BY l.judul, f.nama", (id_bangunan, admin_)))
    return {"id": id_bangunan, "bahaya": bahaya, "fasilitas": fasilitas, "jumlah_analisis": jumlah, "diperbarui": tertarik}


# --- admin ---------------------------------------------------------------------------
class _Ketat(BaseModel):
    model_config = ConfigDict(extra="forbid")


Nama = Annotated[str, Field(min_length=1, max_length=100, pattern=r"\S")]
Pendek = Annotated[str, Field(min_length=1, max_length=100)]
IdBadan = Annotated[int, Field(ge=1, le=2**31 - 1)]


class Oleh(_Ketat):
    oleh: Nama


class Keputusan(Oleh):
    terima: bool


class CekIn(_Ketat):
    paksa: bool = False
    kosong: bool = False  # terima lapisan yang memang dikosongkan


class KelasIn(_Ketat):
    kode: Annotated[dict[Pendek, Pendek], Field(min_length=1, max_length=50)]
    sumber_konfirmasi: Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]


class LapisanPatch(Oleh):
    kategori: Literal["bahaya", "fasilitas", "jaringan", "wilayah", "lainnya"] | None = None
    subkategori: Pendek | None = None
    sifat: Literal["kejadian", "zona"] | None = None
    berkelas: bool | None = None
    skala: Annotated[int, Field(ge=100, le=10_000_000)] | None = None
    periode_mulai: date | None = None
    periode_selesai: date | None = None
    periode_label: Pendek | None = None
    periode_parsial: bool | None = None
    pemetaan_atribut: dict[Literal["nama", "kelas", "tanggal", "jenis"], Pendek] | None = None
    pemetaan_kelas: KelasIn | None = None
    catatan_publik: Annotated[str, Field(max_length=2000)] | None = None
    verifikasi: bool = False


class ProsesIn(Oleh):
    bahaya: IdBadan
    target: IdBadan | None = None  # None = bangunan


class GabunganIn(_Ketat):
    jenis: Literal["deret_kejadian", "multi_bahaya"]
    proses_ids: Annotated[list[IdBadan], Field(min_length=2, max_length=20)]
    ambang: Annotated[float, Field(ge=0, le=100)] = 10


def _ada_lapisan(conn, lid: int) -> None:
    if not conn.execute("SELECT 1 FROM analisis.lapisan WHERE id = %s", (lid,)).fetchone():
        raise HTTPException(404, "Lapisan tidak ditemukan.")


@tulis.post("/katalog/sinkron", status_code=202)
def sinkron():
    with buka() as c:
        tid = antrean.tambah(c, "sinkron", {})
    return {"status": "antre", "tugas_id": tid}


@tulis.post("/lapisan/{lid}/cek-pembaruan", status_code=202)
def cek_pembaruan(lid: Id, body: CekIn | None = None):
    with buka() as c:
        _ada_lapisan(c, lid)
        tid = antrean.tambah(c, "cek", {"lapisan_id": lid, **{k: v for k, v in (body or CekIn()).model_dump().items() if v}})
    return {"status": "antre", "tugas_id": tid}


def _pengaturan(conn, lid: int) -> tuple:
    """Kolom yang memengaruhi angka atau label hasil."""
    return conn.execute("SELECT kategori, subkategori, sifat, berkelas, skala, periode_mulai, periode_selesai, periode_label, periode_parsial, "
                        "pemetaan_atribut, pemetaan_kelas->'kode' FROM analisis.lapisan WHERE id = %s", (lid,)).fetchone()


@tulis.patch("/lapisan/{lid}")
def ubah_lapisan(lid: Id, body: LapisanPatch):
    """Perubahan apa pun membatalkan verifikasi, kecuali diverifikasi ulang dalam permintaan yang sama.
    Bila nilainya benar-benar berubah, proses dan gabungan yang memakai lapisan ini diarsipkan."""
    ubah = body.model_dump(exclude_unset=True, exclude={"oleh", "verifikasi", "pemetaan_kelas", "catatan_publik"})
    if "pemetaan_atribut" in ubah:
        ubah["pemetaan_atribut"] = json.dumps(ubah["pemetaan_atribut"] or {})
    if "skala" in ubah:
        ubah["sumber_skala"] = "admin"
    with buka() as c:
        c.execute(KUNCI_TUNGGU)
        _ada_lapisan(c, lid)
        if "catatan_publik" in body.model_fields_set:  # hanya keterangan: tidak membatalkan verifikasi
            c.execute("UPDATE analisis.lapisan SET catatan_publik = %s WHERE id = %s", ((body.catatan_publik or "").strip() or None, lid))
        sebelum = _pengaturan(c, lid)
        if ubah or body.pemetaan_kelas:
            kolom = "".join(f"{k} = %s, " for k in ubah)  # nama kolom dari model, bukan masukan
            c.execute(f"UPDATE analisis.lapisan SET {kolom}status_kategori = 'usulan', diverifikasi_oleh = NULL, waktu_verifikasi = NULL WHERE id = %s",
                      (*ubah.values(), lid))
        try:
            if k := body.pemetaan_kelas:
                admin.petakan_kelas(c, lid, k.kode, k.sumber_konfirmasi, body.oleh)
            if body.verifikasi:
                admin.verifikasi_kategori(c, lid, body.oleh)
        except ValueError as err:
            raise hitung.Ditolak(str(err)) from None
        if _pengaturan(c, lid) != sebelum:
            admin.arsipkan_lapisan(c, lid)
        status = c.execute("SELECT status_kategori FROM analisis.lapisan WHERE id = %s", (lid,)).fetchone()[0]
    return {"id": lid, "status_kategori": status}


@tulis.post("/versi/{vid}/keputusan")
def keputusan_versi(vid: Id, body: Keputusan):
    with buka() as c:
        try:
            ambil.putuskan_versi(c, vid, body.terima, body.oleh)
        except ValueError as err:
            raise hitung.Ditolak(str(err)) from None
    return {"id": vid, "status": "aktif" if body.terima else "ditolak"}


@tulis.post("/proses", status_code=202)
def jalankan_proses(body: ProsesIn):
    with buka() as c:
        pid = hitung.buat_proses(c, body.bahaya, body.target, oleh=body.oleh)
    return {"id": pid, "status": "antre"}


@tulis.get("/proses/{pid}/banding/{lama}")
def banding(pid: Id, lama: Id, ambang: Ambang = 10):
    with buka() as c:
        a, b = _proses(c, lama, True, selesai=True), _proses(c, pid, True, selesai=True)
        if (a["lapisan_id"], a["jenis_target"]) != (b["lapisan_id"], b["jenis_target"]):
            raise hitung.Ditolak("Hanya proses atas lapisan bahaya dan jenis target yang sama yang dapat dibandingkan.")
        kena = "SELECT id_target FROM analisis.hasil_objek WHERE proses_id = %s AND zona_keyakinan <> 'sekitar' AND (persen IS NULL OR persen >= %s::float8 - 1e-9)"
        sebelum = {r[0] for r in c.execute(kena, (lama, ambang)).fetchall()}
        sesudah = {r[0] for r in c.execute(kena, (pid, ambang)).fetchall()}
        masuk, keluar = sorted(sesudah - sebelum), sorted(sebelum - sesudah)
        wil = dict(c.execute("SELECT id_bangunan, kelurahan FROM analisis.wilayah_bangunan WHERE versi_wilayah_id = %s AND id_bangunan = ANY(%s)",
                             (b["versi_wilayah_id"], masuk + keluar)).fetchall())
        fitur = c.execute("SELECT ringkasan_perubahan FROM analisis.versi_lapisan WHERE id = %s", (b["versi_bahaya_id"],)).fetchone()[0]
    per: dict[str, dict] = {}
    for nama, daftar in (("masuk", masuk), ("keluar", keluar)):
        for i in daftar:
            per.setdefault(wil.get(i) or "(tanpa wilayah)", {"masuk": 0, "keluar": 0})[nama] += 1
    return {"proses_id": pid, "dibandingkan_dengan": lama, "ambang": ambang, "versi": [a["versi_bahaya_id"], b["versi_bahaya_id"]],
            "perubahan_fitur_versi_baru": fitur, "jumlah": [len(sebelum), len(sesudah)], "masuk": masuk, "keluar": keluar, "per_kelurahan": per}


KUNCI_TUNGGU = "SET LOCAL lock_timeout = '3s'"


def _aksi(aksi: str, id_: int, hasil: str, oleh: str | None = None):
    """Langsung bila bisa. Verifikasi yang barisnya terkunci: masuk antrean, 202 + tugas_id. Penarikan TIDAK pernah diantrekan (503 bila terkunci)."""
    try:
        with buka() as c:
            c.execute(KUNCI_TUNGGU)
            admin.jalankan_aksi(c, aksi, id_, oleh)
    except psycopg.errors.LockNotAvailable:
        if aksi.startswith("arsipkan"):
            raise
        with buka() as c:
            tid = antrean.tambah(c, "admin", {"aksi": aksi, "id": id_, "oleh": oleh})
        return JSONResponse(status_code=202, content={"id": id_, "status": "antre", "tugas_id": tid})
    return {"id": id_, "status": hasil}


@tulis.post("/proses/{pid}/verifikasi")
def verifikasi_proses(pid: Id, body: Oleh):
    return _aksi("verifikasi_proses", pid, "terverifikasi", body.oleh)


@tulis.post("/proses/{pid}/arsipkan")
def arsipkan_proses(pid: Id):
    return _aksi("arsipkan_proses", pid, "diarsipkan")


@tulis.delete("/proses/{pid}")
def hapus_proses(pid: Id):
    """Permanen: tidak bisa dibatalkan."""
    with buka() as c:
        c.execute(KUNCI_TUNGGU)
        admin.hapus_proses(c, pid)
    return {"id": pid, "status": "dihapus"}


@tulis.post("/gabungan", status_code=202)
def buat_gabungan(body: GabunganIn):
    with buka() as c:
        gabungan.periksa(c, body.jenis, body.proses_ids, body.ambang)  # penolakan langsung 422; perhitungan di antrean
        tid = antrean.tambah(c, "gabungan", body.model_dump())
    return {"status": "antre", "tugas_id": tid}


@tulis.post("/gabungan/{gid}/verifikasi")
def verifikasi_gabungan(gid: Id, body: Oleh):
    return _aksi("verifikasi_gabungan", gid, "terverifikasi", body.oleh)


@tulis.post("/gabungan/{gid}/arsipkan")
def arsipkan_gabungan(gid: Id):
    return _aksi("arsipkan_gabungan", gid, "diarsipkan")


@tulis.get("/antrean/{tid}")
def status_tugas(tid: Id):
    with buka() as c:
        baris = _baris(c.execute("SELECT id, jenis_tugas, status, galat FROM analisis.antrean WHERE id = %s", (tid,)))
    if not baris:
        raise HTTPException(404, "Tugas tidak ditemukan.")
    return baris[0]


@tulis.get("/lapisan/{lid}/pratinjau")
def pratinjau(lid: Id):
    """Bahan kartu konfirmasi: peta mini cakupan (path SVG, EPSG:32650, y dibalik) dan contoh atribut."""
    with buka() as c:
        _ada_lapisan(c, lid)
        v = ambil.versi_aktif(c, lid)
        if v is None:
            raise hitung.Ditolak("Lapisan belum punya versi aktif.")
        batas = c.execute("SELECT v.id FROM analisis.versi_lapisan v JOIN analisis.lapisan l ON l.id = v.lapisan_id WHERE v.status = 'aktif' "
                          "AND l.type_name LIKE 'geonode:batas_administrasi_kelurahan%%' AND l.type_name NOT LIKE 'geonode:batas_administrasi_kelurahan_rt%%' "
                          "ORDER BY v.id DESC LIMIT 1").fetchone()
        ids = [v[0], batas[0] if batas else v[0]]
        x0, y0, x1, y1 = c.execute("SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM (SELECT ST_Extent(geom) e FROM analisis.fitur WHERE versi_id = ANY(%s)) s",
                                   (ids,)).fetchone()
        if x0 is None:
            raise hitung.Ditolak("Lapisan berisi 0 fitur.")
        halus = max(x1 - x0, y1 - y0, 1) / 400  # kira-kira satu piksel peta mini
        # shortcut: seluruh fitur dikirim sebagai satu path yang disederhanakan; rasterkan di server bila terlalu berat
        jalur = ("SELECT ST_AsSVG(ST_Collect(CASE WHEN ST_Dimension(geom) = 2 THEN ST_Simplify(geom, %(h)s, true) ELSE ST_Envelope(ST_Expand(geom, %(h)s * 2)) END), 0, 0) "
                 "FROM analisis.fitur WHERE versi_id = %(v)s")
        lapisan = c.execute(jalur, {"h": halus, "v": v[0]}).fetchone()[0]
        kota = c.execute(jalur, {"h": halus, "v": batas[0]}).fetchone()[0] if batas else None
        contoh = [r[0] for r in c.execute("SELECT atribut FROM analisis.fitur WHERE versi_id = %s ORDER BY id LIMIT 3", (v[0],)).fetchall()]
    # ST_AsSVG memisahkan anggota kumpulan dengan ";", yang tidak sah di path SVG
    return {"viewbox": f"{x0:.0f} {-y1:.0f} {max(x1 - x0, 1):.0f} {max(y1 - y0, 1):.0f}", "lapisan": (lapisan or "").replace(";", " "),
            "kota": kota and kota.replace(";", " "), "contoh": contoh}


@tulis.get("/antrean")
def daftar_antrean():
    with buka() as c:
        return {"antrean": _baris(c.execute("SELECT id, jenis_tugas, parameter, status, percobaan, dibuat, jalankan_setelah, mulai, selesai, galat "
                                            "FROM analisis.antrean ORDER BY id DESC LIMIT 200"))}


def pasang(app: FastAPI) -> None:
    app.include_router(publik)
    app.include_router(tulis)

    def jawab(status: int, pesan: str | None = None):
        return lambda _req, err: JSONResponse(status_code=status, content={"detail": pesan or str(err)})

    app.add_exception_handler(hitung.Ditolak, jawab(422))
    app.add_exception_handler(psycopg.IntegrityError, jawab(422, "Nilai melanggar aturan basis data (mis. periode selesai sebelum mulai)."))
    app.add_exception_handler(psycopg.DataError, jawab(422, "Nilai tidak sah."))
    app.add_exception_handler(psycopg.errors.LockNotAvailable, jawab(503, "Data sedang dipakai proses lain; coba lagi sebentar."))
    app.add_exception_handler(psycopg.OperationalError, jawab(503, "Basis data analisis tidak tersedia atau permintaan melewati batas waktu."))
